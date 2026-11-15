import os

os.environ.setdefault(
    "SESSION_SECRET", "integration-test-secret-not-for-production-0123456789"
)
os.environ.setdefault("AI_MODE", "mock")
import base64, json
import pytest
from itsdangerous import TimestampSigner
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.db import Base, engine, Session, User, Workspace, Member
from app.main import app, redis


@pytest.fixture(autouse=True)
def clean_database():
    if not engine.url.database.endswith("_test"):
        raise RuntimeError("Tests require an isolated DATABASE_URL ending in _test")
    with engine.begin() as c:
        c.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        Base.metadata.drop_all(c)
        Base.metadata.create_all(c)
    if redis.connection_pool.connection_kwargs.get("db") != 15:
        raise RuntimeError("Tests require isolated Redis database 15")
    redis.flushdb()
    yield


@pytest.fixture
def identities():
    with Session.begin() as s:
        a = User(subject="test|alice", email="alice@example.test")
        b = User(subject="test|bob", email="bob@example.test")
        s.add_all([a, b])
        s.flush()
        x = Workspace(name="Alpha")
        y = Workspace(name="Beta")
        s.add_all([x, y])
        s.flush()
        s.add_all(
            [
                Member(workspace_id=x.id, user_id=a.id, role="admin"),
                Member(workspace_id=y.id, user_id=b.id, role="admin"),
            ]
        )
        return a.id, b.id, x.id, y.id


def signed_session(uid):
    data = base64.b64encode(json.dumps({"uid": uid, "csrf": "test-csrf"}).encode())
    return TimestampSigner(os.environ["SESSION_SECRET"]).sign(data).decode()


@pytest.fixture
def client(identities):
    c = TestClient(app)
    c.cookies.set("session", signed_session(identities[0]))
    c.headers["x-csrf-token"] = "test-csrf"
    return c
