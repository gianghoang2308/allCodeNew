"""Smoke/regression test cho backend Admin (SQLite tam, xem conftest.py). Chay: .venv\\Scripts\\python -m pytest tests"""
import csv
import io
import re
import typing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from starlette.requests import Request

from app import config, ratelimit, schemas
from app.database import SessionLocal
from app.models import Admin, AdminPasswordReset, License, LicenseDevice
from tests.conftest import ADMIN_PW, login

SINGLE = ["sms", "sms_mobile", "email", "email_mobile"]
ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------- health / HEAD
def test_health_get_and_head(client):
    assert client.get("/api/health").json() == {"ok": True}
    r = client.head("/api/health")
    assert r.status_code == 200 and r.content == b""


def test_root_get_and_head(client):
    assert client.get("/").status_code == 200
    assert client.head("/").status_code == 200


def test_unknown_api_404(client, auth):
    assert client.get("/api/does-not-exist", headers=auth).status_code == 404


# ---------------------------------------------------------------- auth
def test_login_ok_and_me(client):
    h = login(client)
    me = client.get("/api/auth/me", headers=h).json()
    assert me["username"] == "admin" and me["is_superadmin"] is True


def test_login_rehashes_old_bcrypt_cost(client):
    import bcrypt
    from app import security
    with SessionLocal() as db:
        a = db.query(Admin).filter_by(username="admin").one()
        a.password_hash = bcrypt.hashpw(ADMIN_PW.encode(), bcrypt.gensalt(12)).decode()
        ver = a.token_version
        db.commit()
    old = login(client)
    with SessionLocal() as db:
        a = db.query(Admin).filter_by(username="admin").one()
        assert a.password_hash.startswith(f"$2b${security.BCRYPT_ROUNDS:02d}$")
        assert a.token_version == ver   # chi doi cost, khong dang xuat
    assert client.get("/api/auth/me", headers=old).status_code == 200
    login(client)   # mat khau cu van dung sau khi luu lai


@pytest.mark.parametrize("username,password", [("admin", "wrong-pass1"), ("nobody", ADMIN_PW)])
def test_login_wrong(client, username, password):
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 401


def test_login_validation(client):
    assert client.post("/api/auth/login", json={"username": "admin", "password": ""}).status_code == 422
    assert client.post("/api/auth/login", json={"username": "a" * 65, "password": "x"}).status_code == 422


def test_login_inactive_admin(client, auth):
    r = client.post("/api/admins", headers=auth, json={"username": "bob", "password": "Kiwi12345y", "email": "bob@x.vn"})
    assert r.status_code == 201
    client.patch(f"/api/admins/{r.json()['id']}", headers=auth, json={"is_active": False})
    assert client.post("/api/auth/login", json={"username": "bob", "password": "Kiwi12345y"}).status_code == 403


def test_login_rate_limit(client):
    for _ in range(10):
        assert client.post("/api/auth/login", json={"username": "admin", "password": "bad-pass1"}).status_code == 401
    r = client.post("/api/auth/login", json={"username": "admin", "password": ADMIN_PW})
    assert r.status_code == 429 and "Retry-After" in r.headers


def test_me_requires_valid_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
    no_exp = jwt.encode({"sub": "1", "ver": 1}, config.JWT_SECRET, algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {no_exp}"}).status_code == 401
    expired = jwt.encode({"sub": "1", "ver": 1, "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
                         config.JWT_SECRET, algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401
    other_key = jwt.encode({"sub": "1", "ver": 1, "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
                           "another-secret-another-secret-123", algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {other_key}"}).status_code == 401


def test_change_password_invalidates_old_token(client, auth):
    body = {"current_password": ADMIN_PW, "new_password": "Newpass999", "confirm_password": "Newpass999"}
    r = client.post("/api/auth/change-password", headers=auth, json=body)
    assert r.status_code == 200, r.text
    assert client.get("/api/auth/me", headers=auth).status_code == 401
    new = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/auth/me", headers=new).status_code == 200


def test_change_password_rules(client, auth):
    def change(new, cur=ADMIN_PW):
        return client.post("/api/auth/change-password", headers=auth,
                           json={"current_password": cur, "new_password": new, "confirm_password": new})
    assert change("short1").status_code == 400
    assert change("onlyletters").status_code == 400
    assert change("myadmin123").status_code == 400          # chua ten dang nhap
    assert change("Valid1234", cur="wrong-pw1").status_code == 400


def test_forgot_and_reset_password(client, auth, mails):
    r = client.post("/api/auth/me/email", headers=auth, json={"email": "Admin@Example.com", "current_password": ADMIN_PW})
    assert r.status_code == 200 and r.json()["email"] == "admin@example.com"
    r = client.post("/api/auth/forgot-password", json={"username": "admin", "email": "admin@example.com"})
    assert r.status_code == 200 and len(mails) == 1
    to, _name, link = mails[0]
    assert to == "admin@example.com" and link.startswith("https://admin.example.test/#reset-password=")
    token = link.split("=", 1)[1]
    assert client.post("/api/auth/reset-password/verify", json={"token": token}).status_code == 200
    body = {"token": token, "new_password": "Reset12345", "confirm_password": "Reset12345"}
    assert client.post("/api/auth/reset-password", json=body).status_code == 200
    assert client.get("/api/auth/me", headers=auth).status_code == 401      # phien cu bi dang xuat
    assert client.post("/api/auth/reset-password", json=body).status_code == 410   # dung 1 lan
    login(client, password="Reset12345")


def test_forgot_password_cooldown(client, auth, mails):
    client.post("/api/auth/me/email", headers=auth, json={"email": "a@b.cc", "current_password": ADMIN_PW})
    for _ in range(2):
        assert client.post("/api/auth/forgot-password", json={"username": "admin", "email": "a@b.cc"}).status_code == 200
    assert len(mails) == 1   # lan 2 trong 60 giay -> khong gui them


def test_forgot_password_unknown_is_silent(client, mails):
    r = client.post("/api/auth/forgot-password", json={"username": "admin", "email": "x@y.zz"})
    assert r.status_code == 200 and mails == []


def test_reset_token_expired(client, auth, mails):
    client.post("/api/auth/me/email", headers=auth, json={"email": "a@b.cc", "current_password": ADMIN_PW})
    client.post("/api/auth/forgot-password", json={"username": "admin", "email": "a@b.cc"})
    token = mails[0][2].split("=", 1)[1]
    with SessionLocal() as db:
        for r in db.query(AdminPasswordReset):
            r.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    assert client.post("/api/auth/reset-password/verify", json={"token": token}).status_code == 410
    assert client.post("/api/auth/reset-password/verify", json={"token": "x" * 43}).status_code == 400


# ---------------------------------------------------------------- client IP / TRUSTED_PROXY_HOPS
def _req(xff=None, client=("10.0.0.9", 1234)):
    headers = [(b"x-forwarded-for", xff.encode())] if xff is not None else []
    return Request({"type": "http", "headers": headers, "client": client})


def test_client_ip_no_proxy(monkeypatch):
    monkeypatch.setattr(ratelimit, "TRUSTED_PROXY_HOPS", 0)
    assert ratelimit.client_ip(_req("1.2.3.4")) == "10.0.0.9"


def test_client_ip_trusted_proxies(monkeypatch):
    monkeypatch.setattr(ratelimit, "TRUSTED_PROXY_HOPS", 1)
    assert ratelimit.client_ip(_req("6.6.6.6, 5.5.5.5")) == "5.5.5.5"   # phan tu dau do client tu gia
    assert ratelimit.client_ip(_req("5.5.5.5")) == "5.5.5.5"
    assert ratelimit.client_ip(_req()) == "10.0.0.9"
    monkeypatch.setattr(ratelimit, "TRUSTED_PROXY_HOPS", 2)
    assert ratelimit.client_ip(_req("6.6.6.6, 5.5.5.5, 172.16.0.1")) == "5.5.5.5"


def test_rate_limit_uses_forwarded_ip(client, monkeypatch):
    monkeypatch.setattr(ratelimit, "TRUSTED_PROXY_HOPS", 1)
    for i in range(10):
        client.post("/api/auth/login", json={"username": "admin", "password": "bad-pass1"},
                    headers={"X-Forwarded-For": f"9.9.9.{i}, 7.7.7.7"})
    blocked = client.post("/api/auth/login", json={"username": "admin", "password": ADMIN_PW},
                          headers={"X-Forwarded-For": "1.1.1.1, 7.7.7.7"})
    assert blocked.status_code == 429      # gia phan tu dau khong lach duoc
    other = client.post("/api/auth/login", json={"username": "admin", "password": ADMIN_PW},
                        headers={"X-Forwarded-For": "8.8.8.8"})
    assert other.status_code == 200


# ---------------------------------------------------------------- products consistency
def test_product_lists_consistent():
    assert set(typing.get_args(schemas.ProductName)) == set(config.PRODUCTS)
    assert config.SINGLE_MACHINE_PRODUCTS == set(config.PRODUCTS) - {"zalo"}
    assert set(typing.get_args(schemas.PlanName)) == set(config.PLANS)
    api_js = (ROOT / "frontend" / "src" / "api.js").read_text(encoding="utf-8")
    block = api_js.split("export const PRODUCTS = [", 1)[1].split("]\n", 1)[0]
    assert dict(re.findall(r"\['(\w+)', '([^']+)'\]", block)) == config.PRODUCTS
    single = re.search(r"isSingleMachine = \(product\) => \[([^\]]+)\]", api_js).group(1)
    assert set(re.findall(r"'(\w+)'", single)) == config.SINGLE_MACHINE_PRODUCTS
    last_check = None
    for m in sorted((ROOT / "supabase" / "migrations").glob("*.sql")):
        text = m.read_text(encoding="utf-8")
        for found in re.findall(r"licenses_product_check\s+check \(product in \(([^)]*)\)\)", text):
            last_check = found
    assert set(re.findall(r"'(\w+)'", last_check)) == set(config.PRODUCTS)


# ---------------------------------------------------------------- licenses
def _create(client, auth, **body):
    body.setdefault("new_user", {"full_name": "Khach A", "email": "khach@a.vn", "phone": "0912345678"})
    return client.post("/api/licenses", headers=auth, json=body)


def test_create_zalo_requires_plan(client, auth):
    assert _create(client, auth, product="zalo").status_code == 400


def test_create_zalo(client, auth):
    r = _create(client, auth, product="zalo", plan="silver", quantity=3, duration_days=30)
    assert r.status_code == 201, r.text
    keys = r.json()
    assert len(keys) == 3 and len({k["license_key"] for k in keys}) == 3
    for k in keys:
        assert re.fullmatch(r"[0-9A-F]{4}(-[0-9A-F]{4}){3}", k["license_key"])
        assert (k["plan"], k["max_accounts"], k["max_devices"]) == ("silver", 15, config.MAX_MACHINES_PER_KEY)
        assert k["created_by_username"] == "admin"


@pytest.mark.parametrize("plan,days,accounts", [
    ("trial", 1, 1), ("month1", 30, 3), ("month3", 90, 5), ("month6", 180, 15), ("year1", 365, 20),
])
def test_create_zalo_duration_plans(client, auth, plan, days, accounts):
    # thoi han di theo goi, bo qua duration_days admin gui len
    r = _create(client, auth, product="zalo", plan=plan, duration_days=365 if days != 365 else 30)
    assert r.status_code == 201, r.text
    k = r.json()[0]
    assert (k["plan"], k["max_accounts"], k["duration_days"]) == (plan, accounts, days)
    assert k["duration_label"] == f"{days} ngày"


def test_create_zalo_lifetime_custom_accounts(client, auth):
    assert _create(client, auth, product="zalo", plan="lifetime").status_code == 400   # thieu so tai khoan
    assert _create(client, auth, product="zalo", plan="lifetime", max_accounts=0).status_code == 422
    k = _create(client, auth, product="zalo", plan="lifetime", max_accounts=42, duration_days=30).json()[0]
    assert (k["plan"], k["max_accounts"], k["expires_at"], k["duration_label"]) == ("lifetime", 42, None, "Vĩnh viễn")
    url = f"/api/licenses/{k['id']}"
    assert client.patch(url, headers=auth, json={"max_accounts": 50}).json()["max_accounts"] == 50
    # doi sang goi co dinh -> so tai khoan theo goi; khong phai lifetime thi bo qua max_accounts
    r = client.patch(url, headers=auth, json={"plan": "month3", "max_accounts": 99}).json()
    assert (r["plan"], r["max_accounts"]) == ("month3", 5)
    assert client.patch(url, headers=auth, json={"plan": "lifetime"}).status_code == 400
    assert client.patch(url, headers=auth, json={"plan": "lifetime", "max_accounts": 7}).json()["max_accounts"] == 7


@pytest.mark.parametrize("product", SINGLE)
def test_create_single_machine_trial(client, auth, product):
    k = _create(client, auth, product=product, duration_days=config.TRIAL_DAYS).json()[0]
    assert (k["duration_days"], k["duration_label"]) == (1, "1 ngày")


@pytest.mark.parametrize("product", SINGLE)
def test_create_single_machine_products(client, auth, product):
    r = _create(client, auth, product=product, plan="gold")
    assert r.status_code == 201, r.text
    k = r.json()[0]
    assert (k["product"], k["plan"], k["max_accounts"], k["max_devices"]) == (product, "standard", 1, 1)
    assert client.patch(f"/api/licenses/{k['id']}", headers=auth, json={"plan": "gold"}).status_code == 400


@pytest.mark.parametrize("body", [
    {"product": "telegram", "plan": "basic"},
    {"product": "zalo", "plan": "vip"},
    {"product": "zalo", "plan": "basic", "duration_days": 45},
    {"product": "zalo", "plan": "basic", "quantity": 0},
    {"product": "zalo", "plan": "basic", "quantity": 101},
])
def test_create_invalid(client, auth, body):
    assert _create(client, auth, **body).status_code == 422


def test_create_needs_customer(client, auth):
    assert client.post("/api/licenses", headers=auth, json={"product": "sms"}).status_code == 400
    assert client.post("/api/licenses", headers=auth, json={"product": "sms", "user_id": 999}).status_code == 404


def test_create_blocked_customer(client, auth):
    u = client.post("/api/users", headers=auth, json={"full_name": "Bi khoa"}).json()
    client.patch(f"/api/users/{u['id']}", headers=auth, json={"status": "blocked"})
    assert client.post("/api/licenses", headers=auth, json={"product": "sms", "user_id": u["id"]}).status_code == 400


def test_list_filter_and_stats(client, auth):
    for p in ["zalo", *SINGLE]:
        _create(client, auth, product=p, plan="basic")
    for p in ["zalo", *SINGLE]:
        rows = client.get(f"/api/licenses?product={p}", headers=auth).json()
        assert len(rows) == 1 and rows[0]["product"] == p
    st = client.get("/api/licenses/stats?product=sms", headers=auth).json()
    assert st["total"] == 1 and st["unused"] == 1
    assert st["by_product"] == {p: 1 for p in config.PRODUCTS}
    assert len(client.get("/api/licenses?search=khach@a", headers=auth).json()) == 5
    assert len(client.get("/api/licenses?status=unused", headers=auth).json()) == 5
    assert client.get("/api/licenses?status=locked", headers=auth).json() == []
    assert [p["name"] for p in client.get("/api/licenses/plans", headers=auth).json()] == list(config.PLANS)


def test_lock_unlock_revoke(client, auth):
    k = _create(client, auth, product="zalo", plan="basic").json()[0]
    url = f"/api/licenses/{k['id']}"
    assert client.post(url + "/unlock", headers=auth).status_code == 400
    r = client.post(url + "/lock", headers=auth, json={"reason": "  Chua thanh toan "})
    assert r.json()["status"] == "locked" and r.json()["lock_reason"] == "Chua thanh toan"
    assert client.post(url + "/lock", headers=auth, json={}).status_code == 400
    assert client.post(url + "/unlock", headers=auth).json()["status"] == "active"
    r = client.post(url + "/revoke", headers=auth, json={"reason": None})
    assert r.json()["status"] == "revoked" and r.json()["revoke_reason"] == "Thu hồi bởi admin"
    assert client.post(url + "/revoke", headers=auth, json={}).status_code == 400
    assert client.post(url + "/renew", headers=auth, json={"days": 30}).status_code == 400


def test_update_and_renew(client, auth):
    k = _create(client, auth, product="zalo", plan="basic").json()[0]
    url = f"/api/licenses/{k['id']}"
    assert client.post(url + "/renew", headers=auth, json={"days": 30}).status_code == 400   # vinh vien
    exp = datetime.now(timezone.utc) + timedelta(days=10)
    r = client.patch(url, headers=auth, json={"plan": "gold", "note": "vip", "expires_at": exp.isoformat()})
    assert r.status_code == 200, r.text
    assert (r.json()["plan"], r.json()["max_accounts"], r.json()["note"]) == ("gold", 20, "vip")
    r = client.post(url + "/renew", headers=auth, json={"days": 90})
    assert r.status_code == 200, r.text
    new_exp = datetime.fromisoformat(r.json()["expires_at"])
    assert abs((new_exp - exp) - timedelta(days=90)) < timedelta(seconds=2)
    assert client.post(url + "/renew", headers=auth, json={"days": 7}).status_code == 422
    assert client.patch(url, headers=auth, json={"clear_expiry": True}).json()["expires_at"] is None
    assert client.patch(url, headers=auth, json={"user_id": 999}).status_code == 404


def test_renew_expired_counts_from_now(client, auth):
    k = _create(client, auth, product="sms").json()[0]
    url = f"/api/licenses/{k['id']}"
    past = datetime.now(timezone.utc) - timedelta(days=5)
    client.patch(url, headers=auth, json={"expires_at": past.isoformat()})
    assert len(client.get("/api/licenses?status=expired", headers=auth).json()) == 1
    r = client.post(url + "/renew", headers=auth, json={"days": 30})
    assert r.status_code == 200, r.text
    new_exp = datetime.fromisoformat(r.json()["expires_at"])
    assert abs(new_exp - (datetime.now(timezone.utc) + timedelta(days=30))) < timedelta(seconds=5)


def _add_device(license_id, machine_id="machine-0001", bind=False):
    with SessionLocal() as db:
        d = LicenseDevice(license_id=license_id, machine_id=machine_id, device_name="PC1")
        db.add(d)
        if bind:
            lic = db.get(License, license_id)
            lic.bound_machine_id, lic.bound_at = machine_id, datetime.now(timezone.utc)
        db.commit()
        return d.id


def _staff(client, auth):
    client.post("/api/admins", headers=auth, json={"username": "staff", "password": "Kiwi12345x", "email": "staff@x.vn"})
    return login(client, "staff", "Kiwi12345x")


def test_devices_single_machine_rights(client, auth):
    staff = _staff(client, auth)
    k = _create(client, auth, product="sms_mobile").json()[0]
    dev = _add_device(k["id"], "m:phone-123", bind=True)
    url = f"/api/licenses/{k['id']}"
    # Admin thuong (khong phai Super Admin) cung go may key sms/email duoc
    r = client.delete(f"{url}/devices/{dev}", headers=staff)
    assert r.status_code == 200 and r.json()["devices"] == [] and r.json()["bound_machine_id"] is None
    assert client.post(url + "/unbind", headers=staff).status_code == 400   # da go roi
    _add_device(k["id"], "m:phone-456", bind=True)
    r = client.post(url + "/reset-devices", headers=staff)
    assert r.status_code == 200 and r.json()["bound_machine_id"] is None
    assert client.get(url + "/logs", headers=auth).json()[0]["event"] == "deactivate"


def test_unbind_bound_without_device(client, auth):
    k = _create(client, auth, product="email").json()[0]
    dev = _add_device(k["id"], "machine-0009", bind=True)
    with SessionLocal() as db:
        db.delete(db.get(LicenseDevice, dev))
        db.commit()
    staff = _staff(client, auth)
    r = client.post(f"/api/licenses/{k['id']}/unbind", headers=staff)
    assert r.status_code == 200 and r.json()["bound_machine_id"] is None


def test_devices_zalo(client, auth):
    staff = _staff(client, auth)
    k = _create(client, auth, product="zalo", plan="basic").json()[0]
    url = f"/api/licenses/{k['id']}"
    d1 = _add_device(k["id"], "machine-0001")
    _add_device(k["id"], "machine-0002")
    assert client.post(url + "/unbind", headers=auth).status_code == 400   # chi sms/email
    r = client.delete(f"{url}/devices/{d1}", headers=staff)
    assert r.status_code == 200 and len(r.json()["devices"]) == 1
    assert client.delete(f"{url}/devices/99999", headers=staff).status_code == 404
    assert client.post(url + "/reset-devices", headers=staff).json()["devices"] == []
    assert len(client.get(f"/api/licenses?search=machine-0002", headers=auth).json()) == 0


def test_logs_endpoints(client, auth):
    k = _create(client, auth, product="email").json()[0]
    _add_device(k["id"], "machine-0001")
    client.post(f"/api/licenses/{k['id']}/reset-devices", headers=auth)
    assert client.get(f"/api/licenses/{k['id']}/logs?limit=0", headers=auth).status_code == 422
    assert client.get("/api/logs?limit=-1", headers=auth).status_code == 422
    rows = client.get("/api/logs?product=email", headers=auth).json()
    assert rows and rows[0]["product"] == "email"
    assert client.get("/api/logs?product=zalo", headers=auth).json() == []


def test_export_csv(client, auth):
    _create(client, auth, product="email_mobile", duration_days=30)
    r = client.get("/api/licenses/export?product=email_mobile", headers=auth)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "Email điện thoại" in r.text and "1 máy cố định" in r.text


def test_delete_license_and_user(client, auth):
    k = _create(client, auth, product="sms").json()[0]
    uid = k["user"]["id"]
    assert client.delete(f"/api/users/{uid}", headers=auth).status_code == 409
    assert client.delete(f"/api/licenses/{k['id']}", headers=auth).status_code == 200
    assert client.delete(f"/api/licenses/{k['id']}", headers=auth).status_code == 404
    assert client.delete(f"/api/users/{uid}", headers=auth).status_code == 200


def test_requires_auth(client):
    for method, path in [("get", "/api/licenses"), ("post", "/api/licenses"), ("get", "/api/users"),
                         ("get", "/api/logs"), ("get", "/api/admins"), ("get", "/api/licenses/stats")]:
        assert getattr(client, method)(path).status_code == 401


# ---------------------------------------------------------------- users / admins
def test_users_crud(client, auth):
    r = client.post("/api/users", headers=auth, json={"full_name": " An ", "email": "AN@X.VN"})
    assert r.status_code == 201 and r.json()["full_name"] == "An" and r.json()["email"] == "an@x.vn"
    assert client.post("/api/users", headers=auth, json={"full_name": "B", "email": "bad"}).status_code == 422
    uid = r.json()["id"]
    r = client.patch(f"/api/users/{uid}", headers=auth, json={"phone": "0911222333", "full_name": None})
    assert r.json()["phone"] == "0911222333" and r.json()["full_name"] == "An"
    assert len(client.get("/api/users?search=091", headers=auth).json()) == 1


def test_admins_permissions(client, auth):
    r = client.post("/api/admins", headers=auth, json={"username": "staff", "password": "Kiwi12345x", "email": "staff@x.vn"})
    assert r.status_code == 201
    assert client.post("/api/admins", headers=auth, json={"username": "staff", "password": "Kiwi12345x", "email": "staff2@x.vn"}).status_code == 409
    assert client.post("/api/admins", headers=auth, json={"username": "weak", "password": "weakweak", "email": "weak@x.vn"}).status_code == 400
    # thieu email -> khong tao duoc
    assert client.post("/api/admins", headers=auth, json={"username": "noemail", "password": "Kiwi12345z"}).status_code == 422
    # khong cho xoa trong email khoi phuc (Super Admin sua / admin tu doi), nhung doi sang email khac thi duoc
    sid = r.json()["id"]
    assert client.patch(f"/api/admins/{sid}", headers=auth, json={"email": None}).status_code == 400
    assert client.patch(f"/api/admins/{sid}", headers=auth, json={"email": "new@x.vn"}).json()["email"] == "new@x.vn"
    assert client.post("/api/auth/me/email", headers=auth, json={"email": None, "current_password": ADMIN_PW}).status_code == 422
    staff = login(client, "staff", "Kiwi12345x")
    assert client.get("/api/admins", headers=staff).status_code == 403
    with SessionLocal() as db:
        me_id = db.query(Admin).filter_by(username="admin").one().id
    assert client.delete(f"/api/admins/{me_id}", headers=auth).status_code == 400
    assert client.patch(f"/api/admins/{me_id}", headers=auth, json={"is_superadmin": False}).status_code == 400
    sid = r.json()["id"]
    client.patch(f"/api/admins/{sid}", headers=auth, json={"password": "Changed123"})
    assert client.get("/api/auth/me", headers=staff).status_code == 401   # bi dang xuat
    assert client.delete(f"/api/admins/{sid}", headers=auth).status_code == 200


def test_export_duration_column(client, auth):
    """Cột "Thời hạn" trong CSV + duration_days: admin tự đặt ngày hết hạn -> "Tự đặt" (cả key vĩnh viễn lẫn key
    theo gói N ngày); sửa ghi chú / chọn Vĩnh viễn / gia hạn không làm sai nhãn."""
    perm = _create(client, auth, product="sms").json()[0]
    edited = _create(client, auth, product="email").json()[0]
    monthly = _create(client, auth, product="zalo", plan="basic", duration_days=30).json()[0]
    pkg_edited = _create(client, auth, product="zalo", plan="basic", duration_days=30).json()[0]
    to_perm = _create(client, auth, product="zalo", plan="basic", duration_days=90).json()[0]
    exp = datetime.now(timezone.utc) + timedelta(days=365)
    for k in (edited, pkg_edited):
        r = client.patch(f"/api/licenses/{k['id']}", headers=auth, json={"expires_at": exp.isoformat()})
        assert r.status_code == 200 and r.json()["duration_label"] == "Tự đặt", r.text
    r = client.patch(f"/api/licenses/{monthly['id']}", headers=auth, json={"note": "chi sua ghi chu"})
    assert r.json()["duration_days"] == 30   # khong gui han moi -> giu goi
    r = client.patch(f"/api/licenses/{to_perm['id']}", headers=auth, json={"clear_expiry": True})
    assert r.json()["duration_days"] is None and r.json()["expires_at"] is None
    r = client.get("/api/licenses/export", headers=auth)
    assert r.status_code == 200
    rows = {row[0]: row for row in csv.reader(io.StringIO(r.text.lstrip("﻿")))}
    col = lambda k: rows[k["license_key"]][8]  # noqa: E731
    assert col(perm) == "Vĩnh viễn" and col(to_perm) == "Vĩnh viễn"
    assert col(edited) == "Tự đặt" and col(pkg_edited) == "Tự đặt"
    assert col(monthly) == "30 ngày"
    # web hien cung nhan voi CSV
    labels = {k["license_key"]: k["duration_label"] for k in client.get("/api/licenses", headers=auth).json()}
    assert labels[monthly["license_key"]] == "30 ngày" and labels[edited["license_key"]] == "Tự đặt"
    assert labels[perm["license_key"]] == "Vĩnh viễn"


def test_duration_label_renew_and_legacy(client, auth):
    """Gia hạn -> "Tự đặt". Key sửa ngày trước khi có quy tắc (còn duration_days nhưng hạn lệch gói) -> "Tự đặt"."""
    from app.models import License
    from app.routers.licenses import duration_label
    k = _create(client, auth, product="zalo", plan="basic", duration_days=30).json()[0]
    r = client.post(f"/api/licenses/{k['id']}/renew", headers=auth, json={"days": 365})
    assert r.status_code == 200 and r.json()["duration_label"] == "Tự đặt", r.text
    assert r.json()["duration_days"] == 30   # vẫn giữ gói đã bán
    now = datetime.now(timezone.utc)
    legacy = License(duration_days=30, created_at=now, expires_at=now + timedelta(days=400))
    assert duration_label(legacy) == "Tự đặt"
    pkg = License(duration_days=90, created_at=now.replace(tzinfo=None), expires_at=now + timedelta(days=90))
    assert duration_label(pkg) == "90 ngày"
    assert duration_label(License(duration_days=None, created_at=now, expires_at=None)) == "Vĩnh viễn"
    # sửa tay chỉ lệch vài giờ (vd: chọn 00:00 cùng ngày) vẫn là "Tự đặt"
    assert duration_label(License(duration_days=30, created_at=now, expires_at=now + timedelta(days=30, hours=-5))) == "Tự đặt"


# ---------------------------------------------------------------- validate SĐT / email khách hàng
@pytest.mark.parametrize("raw,stored", [
    ("0912345678", "0912345678"), ("0912 345 678", "0912345678"), ("0912.345.678", "0912345678"),
    ("+84912345678", "0912345678"), ("84912345678", "0912345678"), ("", None), ("   ", None),
])
def test_customer_phone_normalized(client, auth, raw, stored):
    r = client.post("/api/licenses", headers=auth,
                    json={"product": "sms", "new_user": {"full_name": "K", "phone": raw}})
    assert r.status_code == 201, r.text
    assert r.json()[0]["user"]["phone"] == stored


@pytest.mark.parametrize("phone", ["096", "0123456789", "09123456789", "abc", "0912-34567x", "+8412345678"])
def test_customer_phone_invalid(client, auth, phone):
    r = client.post("/api/licenses", headers=auth,
                    json={"product": "sms", "new_user": {"full_name": "K", "phone": phone}})
    assert r.status_code == 422
    assert "Số điện thoại không hợp lệ" in r.text
    assert client.post("/api/users", headers=auth, json={"full_name": "K", "phone": phone}).status_code == 422


@pytest.mark.parametrize("email", ["abc", "a@b", "a@@b.vn", "a b@c.vn", "a@b.c", "@b.vn", "a@.vn"])
def test_customer_email_invalid(client, auth, email):
    r = client.post("/api/licenses", headers=auth,
                    json={"product": "sms", "new_user": {"full_name": "K", "email": email}})
    assert r.status_code == 422
    assert "Email không hợp lệ" in r.text


def test_customer_email_normalized_and_update(client, auth):
    r = client.post("/api/users", headers=auth, json={"full_name": "K", "email": "  Ten.Ho+1@Gmail.COM ", "phone": ""})
    assert r.status_code == 201 and r.json()["email"] == "ten.ho+1@gmail.com" and r.json()["phone"] is None
    uid = r.json()["id"]
    assert client.patch(f"/api/users/{uid}", headers=auth, json={"phone": "096"}).status_code == 422
    assert client.patch(f"/api/users/{uid}", headers=auth, json={"phone": "0964 598 194"}).json()["phone"] == "0964598194"
