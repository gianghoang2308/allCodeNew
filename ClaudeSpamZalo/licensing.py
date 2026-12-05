"""Bản quyền: kích hoạt key qua Supabase RPC, gắn key với máy, lưu key vào license.json."""
import hashlib
import http.client
import json
import platform
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta
from functools import cache

import config as cfg

PLAN_LABELS = {"trial": "Dùng thử", "month1": "1 tháng", "month3": "3 tháng", "month6": "6 tháng", "year1": "1 năm",
               "lifetime": "Vĩnh viễn", "basic": "Basic", "bronze": "Đồng", "silver": "Bạc", "gold": "Vàng"}
_SIGN_SALT = "zs-license-cache-v3"   # đổi version khi info từ server thêm trường mới -> cache cũ tự verify lại
_RPC = {"activate": "activate_license", "verify": "verify_license", "deactivate": "deactivate_device"}
_offline_until = 0.0   # time.monotonic(): trước mốc này dùng luôn cache offline, không gọi lại server


class LicenseError(Exception):
    """Server từ chối key (sai, hết hạn, thu hồi, đã dùng ở máy khác...)."""


class LicenseNetworkError(LicenseError):
    """Không kết nối được server bản quyền."""


class LicenseFullError(LicenseError):
    """Key đã đăng nhập đủ số máy cho phép (vd 3/3), máy này không kích hoạt thêm được."""


@cache
def machine_id() -> str:
    """Mã máy cố định. Chỉ dùng MachineGuid của Windows (không đổi khi cắm/rút card mạng, bật VPN, đổi tên máy);
    chỉ khi không đọc được mới dùng MAC + tên máy. Trước đây luôn trộn MAC vào -> MAC đổi là ra mã máy mới,
    1 máy chiếm hết slot của key. Giống SendingEmail/sms_gateway_tool license_client.machine_id."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography",
                            0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            raw = "guid|" + winreg.QueryValueEx(k, "MachineGuid")[0]
    except OSError:
        raw = f"node|{platform.node()}|{uuid.getnode():x}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32].upper()


def normalize_key(key: str) -> str:
    raw = "".join(ch for ch in key.upper() if ch.isalnum())
    return "-".join(raw[i:i + 4] for i in range(0, len(raw), 4))


def _call(endpoint: str, key: str, event: str | None = None) -> dict:
    """Gọi hàm RPC trên Supabase (POST /rest/v1/rpc/<tên hàm>). Key bị từ chối -> LicenseError."""
    params = {"p_license_key": normalize_key(key), "p_machine_id": machine_id()}
    if endpoint == "activate":
        params["p_device_name"] = platform.node()
    if event:
        params["p_event"] = event
    req = urllib.request.Request(f"{cfg.SUPABASE_URL}/rest/v1/rpc/{_RPC[endpoint]}",
                                 data=json.dumps(params).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", "apikey": cfg.SUPABASE_KEY})
    try:
        with urllib.request.urlopen(req, timeout=cfg.LICENSE_TIMEOUT) as res:
            data = json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode("utf-8", "replace") or "{}")
        except (ValueError, OSError, http.client.HTTPException):
            body = {}
        finally:
            e.close()
        message = str(body.get("message") or "") if isinstance(body, dict) else ""
        # Lỗi raise từ trigger SQL (vd 2 máy kích hoạt cùng lúc khi key còn 1 slot) -> PostgREST trả 4xx + message
        if message.startswith("DEVICE_LIMIT"):
            raise LicenseFullError(_strip_code(message)) from None
        if message.startswith("MACHINE_LOCKED"):
            raise LicenseError(_strip_code(message)) from None
        if e.code >= 500 or e.code in (401, 403, 408, 429):
            # máy chủ bảo trì / quá tải / đổi key API: lỗi phía máy chủ, không phải key của khách -> dùng cache offline
            raise LicenseNetworkError(f"Máy chủ bản quyền tạm thời không phản hồi đúng (mã {e.code}). Thử lại sau.") from None
        raise LicenseError(f"Máy chủ bản quyền báo lỗi (mã {e.code}){': ' + message if message else ''}") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise LicenseNetworkError("Không kết nối được máy chủ bản quyền") from None
    except (ValueError, http.client.HTTPException):
        # trả về không phải JSON (Wi-Fi khách sạn / proxy chèn trang HTML) hoặc bị cắt giữa chừng (IncompleteRead)
        raise LicenseNetworkError("Máy chủ bản quyền trả về dữ liệu lỗi (mạng bị chặn hoặc chập chờn)") from None
    if not isinstance(data, dict):
        raise LicenseError("Máy chủ bản quyền trả về dữ liệu không hợp lệ")
    # activate/verify thành công luôn có valid=true; deactivate trả {"ok": ...} không có valid
    if data.get("valid") is False or (endpoint != "deactivate" and data.get("valid") is not True):
        raise (LicenseFullError if data.get("code") == "DEVICE_LIMIT" else LicenseError)(
            data.get("message") or "Key không hợp lệ")
    if data.get("expires_at"):
        # Server trả giờ UTC có múi giờ -> đổi về giờ máy (không múi giờ) để so với datetime.now()
        data["expires_at"] = datetime.fromisoformat(data["expires_at"]).astimezone().replace(tzinfo=None).isoformat()
    return data


def _strip_code(message: str) -> str:
    """"DEVICE_LIMIT: key đã kích hoạt đủ 3/3 máy" -> "Key đã kích hoạt đủ 3/3 máy"."""
    text = message.split(":", 1)[1].strip() if ":" in message else message
    return text[:1].upper() + text[1:]


def _sign(key: str, info: dict, verified_at: str) -> str:
    """Chữ ký cache gắn với máy này: sửa tay verified_at/info hoặc chép file sang máy khác -> cache mất hiệu lực."""
    raw = "|".join([_SIGN_SALT, machine_id(), key, verified_at, json.dumps(info, sort_keys=True, ensure_ascii=False)])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _save(key: str, info: dict) -> dict:
    key = normalize_key(key)
    verified_at = datetime.now().isoformat()
    data = {"license_key": key, "info": info, "verified_at": verified_at, "sig": _sign(key, info, verified_at)}
    try:
        cfg.LICENSE_FILE.parent.mkdir(parents=True, exist_ok=True)
        cfg.LICENSE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass   # không ghi được cache thì lần sau verify lại, không chặn người dùng
    return info | {"license_key": key}


def _load() -> dict | None:
    """Đọc license.json; file ở vị trí cũ (cạnh tool) thì chuyển sang APPDATA_DIR."""
    if not cfg.LICENSE_FILE.exists() and cfg.LEGACY_LICENSE_FILE.exists():
        try:
            cfg.LICENSE_FILE.parent.mkdir(parents=True, exist_ok=True)
            # replace() không chuyển được giữa 2 ổ đĩa (tool ở D:, APPDATA ở C:) -> chép rồi xóa
            cfg.LICENSE_FILE.write_bytes(cfg.LEGACY_LICENSE_FILE.read_bytes())
            cfg.LEGACY_LICENSE_FILE.unlink()
        except OSError:
            return None
    try:
        data = json.loads(cfg.LICENSE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("license_key") else None


def _age(data: dict) -> timedelta | None:
    """Thời gian từ lần verify thành công gần nhất; None nếu cache không hợp lệ (sai chữ ký, thiếu dữ liệu)."""
    try:
        if data.get("sig") != _sign(data["license_key"], data["info"], data["verified_at"]):
            return None
        return datetime.now() - datetime.fromisoformat(data["verified_at"])
    except (KeyError, TypeError, ValueError):
        return None


def _usable(data: dict, max_hours: float) -> bool:
    age = _age(data)
    if age is None or not timedelta(0) <= age < timedelta(hours=max_hours):   # age < 0: đồng hồ máy bị chỉnh lùi
        return False
    expires_at = data["info"].get("expires_at")
    return not expires_at or datetime.fromisoformat(expires_at) > datetime.now()


def saved_key() -> str | None:
    data = _load()
    return data["license_key"] if data else None


def clear() -> None:
    cfg.LICENSE_FILE.unlink(missing_ok=True)
    cfg.LEGACY_LICENSE_FILE.unlink(missing_ok=True)


def activate(key: str) -> dict:
    """Kích hoạt key lần đầu trên máy này. Lỗi -> LicenseError (thông báo tiếng Việt từ server)."""
    return _save(key, _call("activate", key))


def verify(key: str, event: str = "verify") -> dict:
    """Kiểm tra lại key đã kích hoạt. event="login" khi mở tool (ghi vào lịch sử đăng nhập)."""
    return _save(key, _call("verify", key, event))


def deactivate(key: str) -> None:
    """Đăng xuất key trên máy này: báo server nhả slot (mỗi key dùng tối đa 3 máy) rồi xóa key đã lưu.
    Không kết nối được server -> LicenseNetworkError, key vẫn giữ nguyên trên máy."""
    _call("deactivate", key)
    clear()


def cached_info() -> dict | None:
    """Kết quả verify đã lưu nếu còn trong cfg.LICENSE_CACHE_HOURS và key chưa hết hạn -> không cần gọi server."""
    data = _load()
    if data and _usable(data, cfg.LICENSE_CACHE_HOURS):
        return data["info"] | {"license_key": data["license_key"]}
    return None


def refresh(key: str, event: str = "verify") -> dict:
    """Dùng cache nếu còn trong cfg.LICENSE_CACHE_HOURS, hết thì verify với server.
    Mất mạng / máy chủ lỗi -> dùng tiếp cache trong cfg.LICENSE_OFFLINE_HOURS kể từ lần verify thành công gần nhất
    (info có "offline": True) và chờ cfg.LICENSE_RETRY_OFFLINE_SECONDS mới gọi lại server, để mỗi lần kiểm tra
    không phải chờ timeout. Quá hạn offline -> LicenseNetworkError; server từ chối key -> LicenseError."""
    global _offline_until
    key = normalize_key(key)
    data = _load()
    if data and data["license_key"] != key:
        data = None   # cache của key khác -> không dùng
    if data and _usable(data, cfg.LICENSE_CACHE_HOURS):
        return data["info"] | {"license_key": key}
    if data and time.monotonic() < _offline_until and _usable(data, cfg.LICENSE_OFFLINE_HOURS):
        return data["info"] | {"license_key": key, "offline": True}   # vừa thử server và mất mạng -> chưa gọi lại
    try:
        info = verify(key, event)
    except LicenseNetworkError:
        _offline_until = time.monotonic() + cfg.LICENSE_RETRY_OFFLINE_SECONDS
        if data and _usable(data, cfg.LICENSE_OFFLINE_HOURS):
            return data["info"] | {"license_key": key, "offline": True}
        raise
    _offline_until = 0.0
    return info


def check_saved() -> dict | None:
    """Key đã lưu còn dùng được không (cache / server / ngoại tuyến như refresh()).
    Trả về None nếu cần nhập key lại."""
    data = _load()
    if data is None:
        return None
    try:
        return refresh(data["license_key"], "login")
    except LicenseError:   # gồm cả LicenseNetworkError khi đã quá hạn dùng ngoại tuyến
        return None


def describe(info: dict) -> str:
    """Dòng thông báo gói đang dùng, ví dụ: Gói BẠC — tối đa 15 tài khoản Zalo — hết hạn 30/11/2026."""
    plan = PLAN_LABELS.get(info["plan"], info["plan"]).upper()
    if info.get("expires_at"):
        expiry = "hết hạn " + datetime.fromisoformat(info["expires_at"]).strftime("%d/%m/%Y %H:%M")
    else:
        expiry = "vĩnh viễn"
    text = f"Gói {plan} — tối đa {info['max_accounts']} tài khoản Zalo — {expiry}"
    if info.get("max_machines"):
        text += f" — {info['machines_used']}/{info['max_machines']} máy đăng nhập"
    if info.get("customer_name"):
        text = f"{info['customer_name']} · " + text
    return text
