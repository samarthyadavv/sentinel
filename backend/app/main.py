import asyncio, hashlib, io, json, logging, re, secrets, time, uuid
from datetime import timedelta
from pathlib import Path
from typing import Annotated
from authlib.integrations.starlette_client import OAuth
from fastapi import FastAPI, Depends, HTTPException, Request, UploadFile, File
from fastapi.responses import (
    RedirectResponse,
    StreamingResponse,
    FileResponse,
    JSONResponse,
)
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pypdf import PdfReader
from redis import Redis
from rq import Queue, Retry
from sqlalchemy import select, delete, text, update
from sqlalchemy.orm import Session as DBSession
from sqlalchemy.exc import IntegrityError
from starlette.middleware.sessions import SessionMiddleware
from .config import settings
from .db import (
    db,
    Session,
    User,
    Workspace,
    Member,
    Document,
    Chunk,
    APIKey,
    Audit,
    now,
)
from .provider import embed, stream_answer

cfg = settings()
app = FastAPI(
    title="Sentinel API", docs_url=None, redoc_url=None, openapi_url="/api/openapi.json"
)
redis = Redis.from_url(cfg.redis_url)
queue = Queue("ingest", connection=redis, default_timeout=600)
oauth = OAuth()
if cfg.oidc_metadata_url:
    oauth.register(
        "identity",
        server_metadata_url=cfg.oidc_metadata_url,
        client_id=cfg.oidc_client_id,
        client_secret=cfg.oidc_client_secret,
        client_kwargs={"scope": "openid email profile"},
    )
logger = logging.getLogger("sentinel")
logging.basicConfig(level=logging.INFO)
DB = Annotated[DBSession, Depends(db)]


@app.middleware("http")
async def protection(request: Request, call_next):
    request.state.request_id = str(uuid.uuid4())
    started = time.monotonic()
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        origin = request.headers.get("origin")
        if origin and origin != cfg.base_url:
            return JSONResponse({"detail": "Untrusted origin"}, status_code=403)
        try:
            if (
                int(request.headers.get("content-length", "0"))
                > cfg.max_upload_bytes + 20000
            ):
                return JSONResponse({"detail": "Request too large"}, status_code=413)
        except ValueError:
            return JSONResponse({"detail": "Invalid content length"}, status_code=400)
        parts = []
        size = 0
        async for part in request.stream():
            size += len(part)
            if size > cfg.max_upload_bytes + 20000:
                return JSONResponse({"detail": "Request too large"}, status_code=413)
            parts.append(part)
        request._body = b"".join(parts)
        if request.session.get("uid") and not secrets.compare_digest(
            request.headers.get("x-csrf-token", ""), request.session.get("csrf", "!")
        ):
            return JSONResponse({"detail": "Invalid CSRF token"}, status_code=403)
    response = await call_next(request)
    for name, value in {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        "Cache-Control": "no-store",
        "X-Request-ID": request.state.request_id,
    }.items():
        response.headers[name] = value
    if cfg.environment == "production":
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains"
        )
    logger.info(
        json.dumps(
            {
                "request_id": request.state.request_id,
                "method": request.method,
                "status": response.status_code,
                "duration_ms": round((time.monotonic() - started) * 1000),
            }
        )
    )
    return response


# Added last so session parsing wraps the CSRF middleware.
app.add_middleware(
    SessionMiddleware,
    secret_key=cfg.session_secret,
    https_only=cfg.environment == "production",
    same_site="lax",
    max_age=28800,
)


def hash_key(value):
    return hashlib.sha256(value.encode()).hexdigest()


def actor(request: Request, s: DBSession, scope="read"):
    token = request.headers.get("authorization", "")
    if token.startswith("Bearer "):
        key = s.scalar(
            select(APIKey).where(
                APIKey.digest == hash_key(token[7:]),
                APIKey.revoked == False,
                APIKey.expires_at > now(),
            )
        )
        if not key or scope not in key.scopes:
            raise HTTPException(403, "Invalid key or insufficient scope")
        request.state.key = key
        return key.user_id
    uid = request.session.get("uid")
    if not uid:
        raise HTTPException(401, "Sign in required")
    return uid


def access(request, s, wid, scope="read", admin=False):
    uid = actor(request, s, scope)
    key = getattr(request.state, "key", None)
    member = s.get(Member, (wid, uid))
    if not member or (key and key.workspace_id != wid):
        if s.get(Workspace, wid):
            audit(s, request, wid, uid, "access.denied", wid, "denied")
            s.commit()
        raise HTTPException(404, "Workspace not found")
    if admin and (member.role != "admin" or key):
        raise HTTPException(403, "Administrator session required")
    return uid


def audit(s, request, wid, uid, action, resource, outcome="success"):
    s.add(
        Audit(
            workspace_id=wid,
            actor=uid,
            action=action,
            resource_id=resource,
            outcome=outcome,
            request_id=request.state.request_id,
        )
    )


def doc_in(s, wid, did):
    doc = s.scalar(
        select(Document).where(Document.id == did, Document.workspace_id == wid)
    )
    if not doc:
        raise HTTPException(404, "Document not found")
    return doc


@app.get("/api/docs", include_in_schema=False)
def api_docs():
    return RedirectResponse("/api/openapi.json")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready(s: DB):
    try:
        s.execute(text("SELECT 1"))
        redis.ping()
        if not s.scalar(
            text("SELECT count(*) FROM pg_extension WHERE extname='vector'")
        ):
            raise RuntimeError()
        s.execute(select(Workspace.id).limit(1))
    except Exception:
        raise HTTPException(503, "Dependencies not ready")
    return {"status": "ready"}


@app.get("/api/auth/login")
async def login(request: Request):
    if not cfg.oidc_metadata_url:
        raise HTTPException(503, "Configure an OIDC provider to sign in")
    return await oauth.identity.authorize_redirect(
        request, cfg.base_url + "/api/auth/callback"
    )


@app.get("/api/auth/callback")
async def callback(request: Request, s: DB):
    try:
        token = await oauth.identity.authorize_access_token(request)
        info = token["userinfo"]
        subject = info["iss"] + "|" + info["sub"]
        if not info.get("email_verified") or not info.get("email"):
            raise ValueError("Verified email required")
    except Exception:
        raise HTTPException(401, "Identity verification failed")
    user = s.scalar(select(User).where(User.subject == subject))
    if not user:
        if s.scalar(select(User).where(User.email == info["email"])):
            raise HTTPException(
                409, "Email is already associated with another identity"
            )
        user = User(subject=subject, email=info.get("email", ""))
        s.add(user)
        s.commit()
    request.session.clear()
    request.session.update(uid=user.id, csrf=secrets.token_urlsafe(32))
    return RedirectResponse("/")


@app.post("/api/auth/logout")
def logout(request: Request):
    request.session.clear()
    return {"ok": True}


@app.get("/api/me")
def me(request: Request, s: DB):
    uid = actor(request, s)
    user = s.get(User, uid)
    workspaces = s.execute(
        select(Workspace, Member.role)
        .join(Member, Member.workspace_id == Workspace.id)
        .where(Member.user_id == uid)
    ).all()
    key = getattr(request.state, "key", None)
    return {
        "email": user.email,
        "csrf": request.session.get("csrf"),
        "ai_mode": cfg.ai_mode,
        "workspaces": [
            {"id": w.id, "name": w.name, "role": role}
            for w, role in workspaces
            if not key or w.id == key.workspace_id
        ],
    }


class Name(BaseModel):
    name: str = Field(min_length=1, max_length=100)


@app.post("/api/workspaces", status_code=201)
def create_workspace(body: Name, request: Request, s: DB):
    uid = actor(request, s, "write")
    if getattr(request.state, "key", None):
        raise HTTPException(403, "Session required")
    w = Workspace(name=body.name, budget=cfg.budget_default)
    s.add(w)
    s.flush()
    s.add(Member(workspace_id=w.id, user_id=uid, role="admin"))
    audit(s, request, w.id, uid, "workspace.created", w.id)
    s.commit()
    return {"id": w.id, "name": w.name}


@app.get("/api/w/{wid}/documents")
def documents(wid: str, request: Request, s: DB):
    access(request, s, wid)
    return [
        {
            "id": d.id,
            "name": d.name,
            "status": d.status,
            "error": d.error,
            "created_at": d.created_at,
        }
        for d in s.scalars(
            select(Document)
            .where(Document.workspace_id == wid)
            .order_by(Document.created_at.desc())
            .limit(200)
        )
    ]


@app.post("/api/w/{wid}/documents", status_code=202)
def upload(wid: str, request: Request, s: DB, file: UploadFile = File()):
    uid = access(request, s, wid, "write")
    data = file.file.read(cfg.max_upload_bytes + 1)
    if len(data) > cfg.max_upload_bytes:
        raise HTTPException(413, "File too large (2 MB maximum)")
    name = (file.filename or "document")[:180]
    ext = Path(name).suffix.lower()
    try:
        if ext == ".pdf":
            if not data.startswith(b"%PDF-"):
                raise ValueError()
            pdf = PdfReader(io.BytesIO(data))
            if pdf.is_encrypted or len(pdf.pages) > 100:
                raise ValueError()
            content = "\n".join(p.extract_text() or "" for p in pdf.pages)
        elif ext in (".txt", ".md"):
            content = data.decode("utf-8")
        else:
            raise ValueError()
        if not content.strip() or len(content) > 200000 or "\x00" in content:
            raise ValueError()
    except Exception:
        raise HTTPException(
            422,
            "Use valid UTF-8 text/Markdown or an unencrypted PDF, up to 100 pages and 200,000 extracted characters",
        )
    digest = hash_key(content)
    existing = s.scalar(
        select(Document).where(Document.workspace_id == wid, Document.digest == digest)
    )
    if existing:
        return {"id": existing.id, "status": existing.status, "duplicate": True}
    doc = Document(workspace_id=wid, name=name, digest=digest, content=content)
    s.add(doc)
    try:
        s.flush()
    except IntegrityError:
        s.rollback()
        raise HTTPException(409, "Duplicate upload; refresh documents")
    audit(s, request, wid, uid, "document.uploaded", doc.id)
    s.commit()
    try:
        queue.enqueue("app.jobs.ingest", doc.id, retry=Retry(max=2, interval=[10, 30]))
    except Exception:
        doc.status = "failed"
        doc.error = "Queue unavailable; retry processing."
        s.commit()
    return {"id": doc.id, "status": doc.status}


@app.post("/api/w/{wid}/documents/{did}/retry")
def retry(wid: str, did: str, request: Request, s: DB):
    uid = access(request, s, wid, "write")
    doc = doc_in(s, wid, did)
    if doc.status != "failed":
        raise HTTPException(409, "Only failed documents can be retried")
    doc.status = "queued"
    doc.error = None
    audit(s, request, wid, uid, "document.retried", did)
    s.commit()
    try:
        queue.enqueue("app.jobs.ingest", doc.id, retry=Retry(max=2, interval=[10, 30]))
    except Exception:
        doc.status = "failed"
        doc.error = "Queue unavailable; retry processing."
        s.commit()
        raise HTTPException(503, "Queue unavailable")
    return {"ok": True}


@app.get("/api/w/{wid}/documents/{did}")
def document(wid: str, did: str, request: Request, s: DB):
    access(request, s, wid)
    d = doc_in(s, wid, did)
    return {"id": d.id, "name": d.name, "status": d.status}


@app.delete("/api/w/{wid}/documents/{did}")
def remove(wid: str, did: str, request: Request, s: DB):
    uid = access(request, s, wid, "write")
    doc = doc_in(s, wid, did)
    s.delete(doc)
    audit(s, request, wid, uid, "document.deleted", did)
    s.commit()
    return {"ok": True}


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=2000)


RATE_SCRIPT = """
local n = redis.call('INCR', KEYS[1]); if n == 1 then redis.call('EXPIRE', KEYS[1], 60) end
return n
"""
LOCK_SCRIPT = """
if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) end
return 0
"""
RESERVATION = 32768


def reserve(s, wid):
    result = s.execute(
        update(Workspace)
        .where(Workspace.id == wid, Workspace.used + RESERVATION <= Workspace.budget)
        .values(used=Workspace.used + RESERVATION)
    )
    if not result.rowcount:
        s.rollback()
        raise HTTPException(429, "Workspace token budget exhausted")
    s.commit()


@app.post("/api/w/{wid}/ask")
def ask(wid: str, body: Question, request: Request, s: DB):
    uid = access(request, s, wid, "ask")
    lock = secrets.token_hex(16)
    lockname = "concurrency:" + wid
    try:
        if (
            redis.eval(
                RATE_SCRIPT, 1, "rate:" + wid + ":" + str(int(time.time() // 60))
            )
            > 20
        ):
            raise HTTPException(429, "Rate limit exceeded")
        if not redis.set(lockname, lock, nx=True, ex=300):
            raise HTTPException(429, "A request is already running in this workspace")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, "Gateway controls unavailable")
    try:
        reserve(s, wid)
        vector = embed(body.question)
        rows = s.execute(
            select(
                Chunk,
                Document.name,
                Chunk.embedding.cosine_distance(vector).label("distance"),
            )
            .join(Document, Document.id == Chunk.document_id)
            .where(
                Chunk.workspace_id == wid,
                Document.workspace_id == wid,
                Document.status == "ready",
            )
            .order_by(Chunk.embedding.cosine_distance(vector))
            .limit(4)
        ).all()
        rows = [row for row in rows if row[2] is not None and row[2] < 0.85]
        passages = [
            {
                "id": c.id,
                "document_id": c.document_id,
                "name": name,
                "text": c.text,
                "number": i + 1,
            }
            for i, (c, name, distance) in enumerate(rows)
        ]
    except Exception:
        try:
            redis.eval(LOCK_SCRIPT, 1, lockname, lock)
        except Exception:
            pass
        raise
    request_id = request.state.request_id

    async def stream():
        result = ""
        tokens = 0
        measured = False
        completed = False
        try:
            yield json.dumps(
                {
                    "type": "sources",
                    "sources": [],
                    "mode": cfg.ai_mode,
                    "tokens": 0,
                    "usage_kind": "pending",
                }
            ) + "\n"
            async with asyncio.timeout(90):
                async for event in stream_answer(body.question, passages):
                    if await request.is_disconnected():
                        return
                    if event["type"] == "delta":
                        result += event["text"]
                        yield json.dumps(event) + "\n"
                    elif event["type"] == "usage":
                        tokens = event["tokens"]
                        measured = event["measured"]
            used_numbers = {int(x) for x in re.findall(r"\[(\d+)\]", result)}
            allowed = {p["number"] for p in passages}
            if not used_numbers.issubset(allowed) or (passages and not used_numbers):
                yield json.dumps(
                    {
                        "type": "replace",
                        "text": "The provider did not return valid citations. Please try another question.",
                    }
                ) + "\n"
                passages.clear()
            citations = [p for p in passages if p["number"] in used_numbers]
            actual = (
                tokens if measured else (0 if cfg.ai_mode == "mock" else RESERVATION)
            )
            with Session.begin() as tx:
                tx.execute(
                    update(Workspace)
                    .where(Workspace.id == wid)
                    .values(used=Workspace.used - RESERVATION + actual)
                )
                tx.add(
                    Audit(
                        workspace_id=wid,
                        actor=uid,
                        action="answer.generated",
                        resource_id=wid,
                        request_id=request_id,
                    )
                )
            completed = True
            yield json.dumps(
                {
                    "type": "sources",
                    "sources": citations,
                    "mode": cfg.ai_mode,
                    "tokens": actual,
                    "usage_kind": (
                        "measured"
                        if measured
                        else (
                            "mock"
                            if cfg.ai_mode == "mock"
                            else "conservative reservation"
                        )
                    ),
                }
            ) + "\n"
            yield json.dumps({"type": "done"}) + "\n"
        except Exception:
            yield json.dumps(
                {
                    "type": "error",
                    "message": "Response interrupted. A conservative budget reservation was retained.",
                }
            ) + "\n"
        finally:
            if not completed:
                with Session.begin() as tx:
                    tx.add(
                        Audit(
                            workspace_id=wid,
                            actor=uid,
                            action="answer.interrupted",
                            resource_id=wid,
                            outcome="failure",
                            request_id=request_id,
                        )
                    )
            try:
                redis.eval(LOCK_SCRIPT, 1, lockname, lock)
            except Exception:
                pass

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@app.get("/api/w/{wid}/activity")
def activity(wid: str, request: Request, s: DB):
    access(request, s, wid, admin=True)
    return [
        {
            "id": a.id,
            "actor": a.actor,
            "action": a.action,
            "resource_id": a.resource_id,
            "outcome": a.outcome,
            "created_at": a.created_at,
            "request_id": a.request_id,
        }
        for a in s.scalars(
            select(Audit)
            .where(Audit.workspace_id == wid)
            .order_by(Audit.created_at.desc())
            .limit(200)
        )
    ]


@app.get("/api/w/{wid}/settings")
def workspace_settings(wid: str, request: Request, s: DB):
    access(request, s, wid, admin=True)
    w = s.get(Workspace, wid)
    members = s.execute(
        select(User, Member.role)
        .join(Member, Member.user_id == User.id)
        .where(Member.workspace_id == wid)
    ).all()
    keys = s.scalars(select(APIKey).where(APIKey.workspace_id == wid)).all()
    return {
        "budget": w.budget,
        "used": w.used,
        "mode": cfg.ai_mode,
        "members": [{"id": u.id, "email": u.email, "role": r} for u, r in members],
        "keys": [
            {
                "id": k.id,
                "name": k.name,
                "scopes": k.scopes,
                "expires_at": k.expires_at,
                "revoked": k.revoked,
            }
            for k in keys
        ],
    }


class Budget(BaseModel):
    budget: int = Field(ge=0, le=100000000)


@app.patch("/api/w/{wid}/budget")
def budget(wid: str, body: Budget, request: Request, s: DB):
    uid = access(request, s, wid, admin=True)
    s.execute(update(Workspace).where(Workspace.id == wid).values(budget=body.budget))
    audit(s, request, wid, uid, "budget.updated", wid)
    s.commit()
    return {"ok": True}


class KeyInput(Name):
    scopes: list[str] = Field(min_length=1, max_length=3)
    days: int = Field(default=30, ge=1, le=90)


@app.post("/api/w/{wid}/keys", status_code=201)
def make_key(wid: str, body: KeyInput, request: Request, s: DB):
    uid = access(request, s, wid, admin=True)
    if not set(body.scopes) <= {"read", "write", "ask"}:
        raise HTTPException(422, "Unknown scope")
    secret = "snt_" + secrets.token_urlsafe(32)
    key = APIKey(
        workspace_id=wid,
        user_id=uid,
        name=body.name,
        digest=hash_key(secret),
        scopes=body.scopes,
        expires_at=now() + timedelta(days=body.days),
    )
    s.add(key)
    s.flush()
    audit(s, request, wid, uid, "key.created", key.id)
    s.commit()
    return {"id": key.id, "secret": secret}


@app.delete("/api/w/{wid}/keys/{kid}")
def revoke(wid: str, kid: str, request: Request, s: DB):
    uid = access(request, s, wid, admin=True)
    key = s.scalar(select(APIKey).where(APIKey.id == kid, APIKey.workspace_id == wid))
    if not key:
        raise HTTPException(404, "Key not found")
    key.revoked = True
    audit(s, request, wid, uid, "key.revoked", kid)
    s.commit()
    return {"ok": True}


class MemberInput(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    role: str = "member"


@app.post("/api/w/{wid}/members")
def add_member(wid: str, body: MemberInput, request: Request, s: DB):
    uid = access(request, s, wid, admin=True)
    if body.role not in ("admin", "member"):
        raise HTTPException(422, "Invalid role")
    user = s.scalar(select(User).where(User.email == body.email))
    if not user:
        raise HTTPException(404, "User must sign in before being added")
    if s.get(Member, (wid, user.id)):
        raise HTTPException(409, "Already a member")
    s.add(Member(workspace_id=wid, user_id=user.id, role=body.role))
    audit(s, request, wid, uid, "member.added", user.id)
    s.commit()
    return {"ok": True}


frontend = Path(__file__).resolve().parents[2] / "frontend/dist"
if frontend.exists():
    app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="assets")

    @app.get("/")
    def index():
        return FileResponse(frontend / "index.html")
