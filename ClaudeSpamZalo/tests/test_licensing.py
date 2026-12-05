import http.client
import io
import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta

import pytest

import config as cfg
import licensing

KEY = "ABCD-EFGH-IJKL-MNOP"
GOOD = {"valid": True, "plan": "silver", "max_accounts": 15, "expires_at": None,
        "license_key": KEY, "machines_used": 1, "max_machines": 3}


class FakeResponse:
    def __init__(self, body: bytes, exc: Exception | None = None):
        self.body, self.exc = body, exc

    def read(self):
        if self.exc:
            raise self.exc
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Server:
    """Thay urllib.request.urlopen: trả lần lượt các kết quả (bytes / dict / Exception)."""

    def __init__(self, monkeypatch, *results):
        self.results = list(results)
        self.calls = []
        monkeypatch.setattr(urllib.request, "urlopen", self)

    def __call__(self, req, timeout=None):
        self.calls.append(json.loads(req.data))
        r = self.results.pop(0) if len(self.results) > 1 else self.results[0]
        if isinstance(r, Exception):
            raise r
        if isinstance(r, FakeResponse):
            return r
        return FakeResponse(r if isinstance(r, bytes) else json.dumps(r).encode())


def http_error(code: int, body: bytes = b""):
    return urllib.error.HTTPError("https://x/rpc", code, "err", {}, io.BytesIO(body))


# ---------------- ánh xạ lỗi ----------------
@pytest.mark.parametrize("code", [401, 403, 408, 429, 500, 502, 503])
def test_server_side_http_errors_are_network_errors(monkeypatch, code):
    Server(monkeypatch, http_error(code, b'{"message": "boom"}'))
    with pytest.raises(licensing.LicenseNetworkError):
        licensing.verify(KEY)


def test_http_400_is_license_error_with_message(monkeypatch):
    Server(monkeypatch, http_error(400, b'{"message": "bad input"}'))
    with pytest.raises(licensing.LicenseError) as ei:
        licensing.verify(KEY)
    assert not isinstance(ei.value, licensing.LicenseNetworkError)
    assert "400" in str(ei.value) and "bad input" in str(ei.value)


def test_postgrest_device_limit_body_maps_to_full_error(monkeypatch):
    body = json.dumps({"code": "23514", "message": "DEVICE_LIMIT: key đã kích hoạt đủ 3/3 máy"}).encode()
    Server(monkeypatch, http_error(400, body))
    with pytest.raises(licensing.LicenseFullError) as ei:
        licensing.activate(KEY)
    assert str(ei.value) == "Key đã kích hoạt đủ 3/3 máy"


def test_postgrest_device_limit_wins_even_on_5xx(monkeypatch):
    Server(monkeypatch, http_error(500, b'{"message": "DEVICE_LIMIT: full"}'))
    with pytest.raises(licensing.LicenseFullError):
        licensing.activate(KEY)


def test_machine_locked_body(monkeypatch):
    Server(monkeypatch, http_error(400, b'{"message": "MACHINE_LOCKED: other machine"}'))
    with pytest.raises(licensing.LicenseError) as ei:
        licensing.activate(KEY)
    assert not isinstance(ei.value, (licensing.LicenseNetworkError, licensing.LicenseFullError))


def test_http_error_is_closed(monkeypatch):
    err = http_error(503, b"<html>")
    closed = []
    orig = err.close
    monkeypatch.setattr(err, "close", lambda: (closed.append(1), orig()))
    Server(monkeypatch, err)
    with pytest.raises(licensing.LicenseNetworkError):
        licensing.verify(KEY)
    assert closed


@pytest.mark.parametrize("result", [
    b"<html>captive portal</html>",
    b"",
    b"\xff\xfe\x00garbage",
    FakeResponse(b"", http.client.IncompleteRead(b'{"val')),
    urllib.error.URLError("no route"),
    TimeoutError(),
    ConnectionResetError(),
])
def test_bad_transport_is_network_error(monkeypatch, result):
    Server(monkeypatch, result)
    with pytest.raises(licensing.LicenseNetworkError):
        licensing.verify(KEY)


def test_valid_false_device_limit_code(monkeypatch):
    Server(monkeypatch, {"valid": False, "code": "DEVICE_LIMIT", "message": "Đủ 3/3 máy"})
    with pytest.raises(licensing.LicenseFullError, match="3/3"):
        licensing.activate(KEY)


def test_valid_false_other_code(monkeypatch):
    Server(monkeypatch, {"valid": False, "code": "EXPIRED", "message": "Key đã hết hạn"})
    with pytest.raises(licensing.LicenseError, match="hết hạn") as ei:
        licensing.verify(KEY)
    assert not isinstance(ei.value, licensing.LicenseNetworkError)


@pytest.mark.parametrize("payload", [[1, 2], "ok", {"plan": "gold"}])
def test_non_dict_or_missing_valid_rejected(monkeypatch, payload):
    Server(monkeypatch, payload)
    with pytest.raises(licensing.LicenseError):
        licensing.verify(KEY)


def test_deactivate_accepts_ok_payload_and_clears(monkeypatch):
    licensing._save(KEY, dict(GOOD))
    srv = Server(monkeypatch, {"ok": True, "removed": True})
    licensing.deactivate(KEY)
    assert not cfg.LICENSE_FILE.exists()
    assert srv.calls[0]["p_license_key"] == KEY


def test_deactivate_network_error_keeps_key(monkeypatch):
    licensing._save(KEY, dict(GOOD))
    Server(monkeypatch, http_error(503))
    with pytest.raises(licensing.LicenseNetworkError):
        licensing.deactivate(KEY)
    assert cfg.LICENSE_FILE.exists()


def test_verify_success_saves_cache_and_converts_expiry(monkeypatch):
    Server(monkeypatch, GOOD | {"expires_at": "2030-01-01T00:00:00+00:00"})
    info = licensing.verify(KEY.lower().replace("-", ""))
    assert info["license_key"] == KEY
    assert datetime.fromisoformat(info["expires_at"]).tzinfo is None
    assert licensing.saved_key() == KEY


def test_save_ignores_unwritable_cache(monkeypatch):
    monkeypatch.setattr(cfg, "LICENSE_FILE", cfg.BASE_DIR)   # là thư mục -> write_text lỗi OSError
    assert licensing._save(KEY, dict(GOOD))["license_key"] == KEY


# ---------------- cache / offline grace / backoff ----------------
def write_cache(hours_old: float, info=None):
    info = dict(GOOD) if info is None else info
    verified_at = (datetime.now() - timedelta(hours=hours_old)).isoformat()
    data = {"license_key": KEY, "info": info, "verified_at": verified_at,
            "sig": licensing._sign(KEY, info, verified_at)}
    cfg.LICENSE_FILE.parent.mkdir(parents=True, exist_ok=True)
    cfg.LICENSE_FILE.write_text(json.dumps(data), encoding="utf-8")


def test_fresh_cache_no_server_call(monkeypatch):
    write_cache(1)
    srv = Server(monkeypatch, AssertionError("must not call"))
    info = licensing.check_saved()
    assert info["plan"] == "silver" and not info.get("offline")
    assert srv.calls == []


def test_stale_cache_network_down_uses_offline_and_backs_off(monkeypatch):
    write_cache(30)
    srv = Server(monkeypatch, urllib.error.URLError("down"))
    info = licensing.check_saved()
    assert info["offline"] is True
    assert len(srv.calls) == 1
    # trong 5 phút sau: không gọi lại server (không treo 10s mỗi lần kiểm tra)
    info2 = licensing.refresh(KEY)
    assert info2["offline"] is True
    assert len(srv.calls) == 1
    # hết thời gian chờ -> gọi lại
    monkeypatch.setattr(licensing, "_offline_until", time.monotonic() - 1)
    licensing.refresh(KEY)
    assert len(srv.calls) == 2


@pytest.mark.parametrize("code", [401, 403, 500])
def test_server_misconfig_does_not_lock_out_customer(monkeypatch, code):
    write_cache(30)
    Server(monkeypatch, http_error(code))
    info = licensing.check_saved()
    assert info is not None and info["offline"] is True
    assert cfg.LICENSE_FILE.exists()


def test_captive_portal_uses_offline(monkeypatch):
    write_cache(30)
    Server(monkeypatch, b"<html>login wifi</html>")
    assert licensing.check_saved()["offline"] is True


def test_offline_grace_expired(monkeypatch):
    write_cache(cfg.LICENSE_OFFLINE_HOURS + 1)
    Server(monkeypatch, urllib.error.URLError("down"))
    assert licensing.check_saved() is None
    with pytest.raises(licensing.LicenseNetworkError):
        licensing.refresh(KEY)


def test_rejected_key_returns_none(monkeypatch):
    write_cache(30)
    Server(monkeypatch, {"valid": False, "code": "REVOKED", "message": "Thu hồi"})
    assert licensing.check_saved() is None
    with pytest.raises(licensing.LicenseError):
        licensing.refresh(KEY)


def test_success_after_offline_resets_backoff(monkeypatch):
    write_cache(30)
    Server(monkeypatch, urllib.error.URLError("down"))
    licensing.check_saved()
    assert licensing._offline_until > time.monotonic()
    monkeypatch.setattr(licensing, "_offline_until", time.monotonic() - 1)
    Server(monkeypatch, GOOD)
    info = licensing.refresh(KEY)
    assert not info.get("offline")
    assert licensing._offline_until == 0.0


def test_tampered_cache_not_used_offline(monkeypatch):
    write_cache(30)
    data = json.loads(cfg.LICENSE_FILE.read_text(encoding="utf-8"))
    data["info"]["max_accounts"] = 999
    cfg.LICENSE_FILE.write_text(json.dumps(data), encoding="utf-8")
    Server(monkeypatch, urllib.error.URLError("down"))
    assert licensing.check_saved() is None


def test_expired_key_cache_not_used_offline(monkeypatch):
    write_cache(30, dict(GOOD, expires_at=(datetime.now() - timedelta(hours=1)).isoformat()))
    Server(monkeypatch, urllib.error.URLError("down"))
    assert licensing.check_saved() is None


def test_refresh_other_key_ignores_cache(monkeypatch):
    write_cache(1)
    srv = Server(monkeypatch, GOOD | {"license_key": "ZZZZ-ZZZZ-ZZZZ-ZZZZ"})
    licensing.refresh("ZZZZ-ZZZZ-ZZZZ-ZZZZ")
    assert len(srv.calls) == 1


def test_corrupt_or_unreadable_cache():
    cfg.LICENSE_FILE.parent.mkdir(parents=True, exist_ok=True)
    cfg.LICENSE_FILE.write_text("{not json", encoding="utf-8")
    assert licensing.check_saved() is None
    cfg.LICENSE_FILE.unlink()
    cfg.LICENSE_FILE.mkdir()   # đọc thư mục -> OSError
    assert licensing.check_saved() is None


def test_describe_and_normalize():
    assert licensing.normalize_key("abcd efgh-ijkl_mnop") == KEY
    text = licensing.describe(dict(GOOD, customer_name="A"))
    assert text.startswith("A · Gói BẠC") and "15 tài khoản" in text and "1/3 máy" in text
    trial = licensing.describe(dict(GOOD, plan="trial", max_accounts=1))
    assert trial.startswith("Gói DÙNG THỬ") and "tối đa 1 tài khoản" in trial
    assert licensing.describe(dict(GOOD, plan="month6", max_accounts=15)).startswith("Gói 6 THÁNG")


def test_machine_id_ignores_mac_and_hostname(monkeypatch):
    """Mã máy chỉ theo MachineGuid: cắm/rút card mạng, bật VPN, đổi tên máy không được đổi mã (tránh tốn slot key)."""
    import platform
    import uuid
    licensing.machine_id.cache_clear()
    first = licensing.machine_id()
    licensing.machine_id.cache_clear()
    monkeypatch.setattr(uuid, "getnode", lambda: 0x0A0B0C0D0E0F)
    monkeypatch.setattr(platform, "node", lambda: "MAY-KHAC")
    try:
        assert licensing.machine_id() == first
    finally:
        licensing.machine_id.cache_clear()
