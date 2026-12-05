import http.client
import io
import json
import urllib.error
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import license_client as lc

KEY = "ABCD-EFGH-IJKL-MNOP"


class Resp:
    def __init__(self, body: bytes, exc=None):
        self.body, self.exc = body, exc

    def read(self):
        if self.exc:
            raise self.exc
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture
def client(tmp_path):
    c = lc.LicenseClient("sms", "TestApp")
    c.file = tmp_path / "license.json"
    return c


def urlopen_returning(body=None, http_code=None, http_body=b"", exc=None, read_exc=None, counter=None):
    def f(req, timeout=None):
        if counter is not None:
            counter.append(req.full_url)
        if http_code:
            raise urllib.error.HTTPError(req.full_url, http_code, "err", {}, io.BytesIO(http_body))
        if exc:
            raise exc
        return Resp(body if isinstance(body, bytes) else json.dumps(body).encode(), read_exc)
    return f


@pytest.mark.parametrize("code", [500, 502, 503, 401, 403, 408, 429])
def test_server_side_http_errors_are_network(client, monkeypatch, code):
    monkeypatch.setattr(lc.urllib.request, "urlopen", urlopen_returning(http_code=code, http_body=b"<html>"))
    with pytest.raises(lc.LicenseNetworkError) as e:
        client.verify(KEY)
    assert e.value.busy and e.value.code == "NETWORK"


def test_http_404_is_license_error(client, monkeypatch):
    monkeypatch.setattr(lc.urllib.request, "urlopen",
                        urlopen_returning(http_code=404, http_body=b'{"message":"function not found"}'))
    with pytest.raises(lc.LicenseError) as e:
        client.verify(KEY)
    assert not isinstance(e.value, lc.LicenseNetworkError)
    assert e.value.code == "HTTP_404" and "function not found" in str(e.value)


@pytest.mark.parametrize("code", ["DEVICE_LIMIT", "MACHINE_LOCKED"])
def test_postgrest_trigger_messages(client, monkeypatch, code):
    body = json.dumps({"code": "P0001", "message": f"{code}: key da gan may khac"}).encode()
    monkeypatch.setattr(lc.urllib.request, "urlopen", urlopen_returning(http_code=400, http_body=body))
    with pytest.raises(lc.LicenseError) as e:
        client.activate(KEY)
    assert e.value.code == code
    assert lc.error_popup(e.value)[0] == "Key đã được dùng trên máy khác"


def test_trigger_message_wins_even_on_5xx(client, monkeypatch):
    body = json.dumps({"message": "DEVICE_LIMIT"}).encode()
    monkeypatch.setattr(lc.urllib.request, "urlopen", urlopen_returning(http_code=500, http_body=body))
    with pytest.raises(lc.LicenseError) as e:
        client.activate(KEY)
    assert e.value.code == "DEVICE_LIMIT"


@pytest.mark.parametrize("kw", [
    {"exc": urllib.error.URLError("no route")},
    {"exc": TimeoutError()},
    {"exc": ConnectionResetError()},
    {"body": b"<html>captive portal</html>"},
    {"body": b"", "read_exc": http.client.IncompleteRead(b"{")},
    {"body": b"\xff\xfe"},
])
def test_transport_problems_are_network(client, monkeypatch, kw):
    monkeypatch.setattr(lc.urllib.request, "urlopen", urlopen_returning(**kw))
    with pytest.raises(lc.LicenseNetworkError):
        client.verify(KEY)


def test_invalid_key_codes(client, monkeypatch):
    monkeypatch.setattr(lc.urllib.request, "urlopen",
                        urlopen_returning({"valid": False, "code": "EXPIRED", "message": "Het han"}))
    with pytest.raises(lc.LicenseError) as e:
        client.verify(KEY)
    assert e.value.code == "EXPIRED" and not isinstance(e.value, lc.LicenseNetworkError)
    monkeypatch.setattr(lc.urllib.request, "urlopen", urlopen_returning([1, 2]))
    with pytest.raises(lc.LicenseError) as e:
        client.verify(KEY)
    assert e.value.code == "ERROR"


def test_success_converts_expiry_and_caches(client, monkeypatch):
    monkeypatch.setattr(lc.urllib.request, "urlopen",
                        urlopen_returning({"valid": True, "expires_at": "2099-01-01T00:00:00+00:00"}))
    info = client.activate("abcd efgh ijkl mnop")
    assert info["license_key"] == KEY
    assert datetime.fromisoformat(info["expires_at"]).tzinfo is None
    assert client.saved_key() == KEY
    assert lc.days_left(info) > 0
    assert "ngoại tuyến" not in client.status_text(info)


def test_trial_key_label(client):
    trial = {"license_key": KEY, "expires_at": "2099-01-01T00:00:00", "duration_days": 1}
    assert lc.is_trial(trial) and "dùng thử 1 ngày" in client.status_text(trial)
    assert client.describe(trial).startswith("Dùng thử ")
    paid = dict(trial, duration_days=30)
    assert not lc.is_trial(paid) and "dùng thử" not in client.status_text(paid)
    assert client.describe(paid).startswith("Bản quyền ")


def write_cache(client, hours_ago, info=None):
    info = info or {"valid": True, "expires_at": None}
    client._save(KEY, info)
    data = json.loads(client.file.read_text(encoding="utf-8"))
    data["verified_at"] = (datetime.now() - timedelta(hours=hours_ago)).isoformat()
    data["sig"] = client._sign(KEY, data["info"], data["verified_at"])
    client.file.write_text(json.dumps(data), encoding="utf-8")


def test_fresh_cache_does_not_call_server(client, monkeypatch):
    write_cache(client, 1)
    calls = []
    monkeypatch.setattr(lc.urllib.request, "urlopen", urlopen_returning(exc=OSError(), counter=calls))
    assert client.check()["license_key"] == KEY
    assert calls == []


def test_offline_grace_and_backoff(client, monkeypatch):
    write_cache(client, 30)   # quá 24h, chưa quá 72h
    calls = []
    monkeypatch.setattr(lc.urllib.request, "urlopen", urlopen_returning(exc=urllib.error.URLError("x"), counter=calls))
    now = [1000.0]
    monkeypatch.setattr(lc.time, "monotonic", lambda: now[0])
    info = client.check()
    assert info["offline"] is True and len(calls) == 1
    now[0] += 60
    assert client.check()["offline"] is True and len(calls) == 1   # trong 5 phút không gọi lại
    now[0] += lc.RETRY_OFFLINE_SECONDS
    client.check()
    assert len(calls) == 2
    # mạng có lại -> verify thành công, hết chế độ offline
    monkeypatch.setattr(lc.urllib.request, "urlopen", urlopen_returning({"valid": True}, counter=calls))
    now[0] += lc.RETRY_OFFLINE_SECONDS + 1
    info = client.check()
    assert not info.get("offline") and client._offline_until == 0.0


def test_offline_too_long_raises(client, monkeypatch):
    write_cache(client, 80)
    monkeypatch.setattr(lc.urllib.request, "urlopen", urlopen_returning(exc=urllib.error.URLError("x")))
    with pytest.raises(lc.LicenseNetworkError):
        client.check()


def test_tampered_cache_not_used(client, monkeypatch):
    write_cache(client, 1)
    data = json.loads(client.file.read_text(encoding="utf-8"))
    data["info"]["expires_at"] = "2999-01-01T00:00:00"
    client.file.write_text(json.dumps(data), encoding="utf-8")
    calls = []
    monkeypatch.setattr(lc.urllib.request, "urlopen", urlopen_returning({"valid": True}, counter=calls))
    client.check()
    assert len(calls) == 1


def test_server_rejects_fills_expiry_from_cache(client, monkeypatch):
    write_cache(client, 30, {"valid": True, "expires_at": "2026-01-01T00:00:00"})
    monkeypatch.setattr(lc.urllib.request, "urlopen", urlopen_returning({"valid": False, "code": "EXPIRED"}))
    with pytest.raises(lc.LicenseError) as e:
        client.check()
    assert e.value.expires_at == "2026-01-01T00:00:00"
    assert "01/01/2026" in lc.error_popup(e.value)[1]


def test_no_cache_returns_none(client):
    assert client.check() is None


def test_license_client_identical_in_both_tools():
    here = Path(__file__).resolve().parents[1] / "license_client.py"
    other = Path(__file__).resolve().parents[2] / "SendingEmail" / "license_client.py"
    assert here.read_bytes() == other.read_bytes()


def test_normalize_key():
    assert lc.normalize_key("abcd-efgh ijkl_mnopqrs") == KEY
