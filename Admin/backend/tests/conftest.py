"""Test dung SQLite tam (khong bao gio cham Supabase). Bien moi truong dat TRUOC khi import app;
load_dotenv khong ghi de bien da co nen file .env that khong duoc dung."""
import os
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = tempfile.mkdtemp(prefix="license_admin_test_")
os.environ.update({
    "DATABASE_URL": "sqlite:///" + str(Path(_TMP) / "test.db").replace("\\", "/"),
    "ALLOW_SQLITE": "1",
    "JWT_SECRET": "test-secret-not-used-anywhere-else-0123456789",
    "DEFAULT_ADMIN_USERNAME": "admin",
    "DEFAULT_ADMIN_PASSWORD": "Admin12345",
    "FRONTEND_URL": "https://admin.example.test",
    "CORS_ORIGINS": "http://localhost:5173",
    "SMTP_HOST": "", "SMTP_USER": "", "SMTP_PASSWORD": "", "SMTP_FROM_EMAIL": "",
    "TRUSTED_PROXY_HOPS": "0",
    "FRONTEND_DIST": str(Path(_TMP) / "no-static"),
})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app import mailer, ratelimit, security  # noqa: E402
from app.database import Base, engine  # noqa: E402
from app.main import app, seed_default_admin  # noqa: E402

ADMIN_PW = "Admin12345"


@pytest.fixture(autouse=True)
def fresh_db(monkeypatch):
    assert engine.dialect.name == "sqlite"
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    seed_default_admin()
    security.clear_admin_cache()   # DB tao lai moi test, id admin lap lai
    for name in dir(ratelimit):
        obj = getattr(ratelimit, name)
        if isinstance(obj, ratelimit.RateLimiter):
            obj._hits.clear()
    sent = []
    monkeypatch.setattr(mailer, "send_password_reset", lambda *a: sent.append(a))
    yield sent


@pytest.fixture
def mails(fresh_db):
    return fresh_db


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def login(client, username="admin", password=ADMIN_PW):
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def auth(client):
    return login(client)
