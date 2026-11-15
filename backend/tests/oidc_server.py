"""Disposable loopback-only OIDC issuer for browser tests. Never deploy this service."""

import secrets, time
from urllib.parse import urlencode
from authlib.jose import JsonWebKey, jwt
from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse

app = FastAPI()
issuer = "http://127.0.0.1:9101"
key = JsonWebKey.generate_key("RSA", 2048, is_private=True, options={"kid": "test-key"})
codes = {}


@app.get("/.well-known/openid-configuration")
def config():
    return {
        "issuer": issuer,
        "authorization_endpoint": issuer + "/authorize",
        "token_endpoint": issuer + "/token",
        "jwks_uri": issuer + "/jwks",
        "response_types_supported": ["code"],
        "subject_types_supported": ["public"],
        "id_token_signing_alg_values_supported": ["RS256"],
        "token_endpoint_auth_methods_supported": ["client_secret_basic"],
    }


@app.get("/jwks")
def jwks():
    return {"keys": [key.as_dict(is_private=False)]}


@app.get("/authorize")
def authorize(request: Request):
    args = dict(request.query_params)
    # Only the local test application may receive redirects.
    if args.get("redirect_uri") != "http://127.0.0.1:9100/api/auth/callback":
        return {"error": "invalid_redirect_uri"}
    code = secrets.token_urlsafe()
    codes[code] = args
    return RedirectResponse(
        args["redirect_uri"] + "?" + urlencode({"code": code, "state": args["state"]})
    )


@app.post("/token")
async def token(request: Request):
    form = await request.form()
    args = codes.pop(str(form.get("code")), None)
    if args is None:
        return {"error": "invalid_grant"}
    claims = {
        "iss": issuer,
        "sub": "browser-test-user",
        "aud": args["client_id"],
        "iat": int(time.time()),
        "exp": int(time.time()) + 300,
        "nonce": args["nonce"],
        "email": "browser@example.test",
        "email_verified": True,
    }
    encoded = jwt.encode({"alg": "RS256", "kid": "test-key"}, claims, key).decode()
    return {
        "access_token": secrets.token_urlsafe(),
        "token_type": "Bearer",
        "expires_in": 300,
        "id_token": encoded,
    }
