"""Bản quyền: kích hoạt key qua Supabase RPC, gắn key với máy, lưu key vào license.json."""
import hashlib
import json
import platform
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta
from functools import cache

import config as cfg

PLAN_LABELS = {"basic": "Basic", "bronze": "Đồng", "silver": "Bạc", "gold": "Vàng"}
_SIGN_SALT = "zs-license-cache-v3"   # đổi version khi info từ server thêm trường mới -> cache cũ tự verify lại
_RPC = {"activate": "activate_license", "verify": "verify_license", "deactivate": "deactivate_device"}


class LicenseError(Exception):
    """Server từ chối key (sai, hết hạn, thu hồi, đã dùng ở máy khác...)."""


class LicenseNetworkError(LicenseError):
    """Không kết nối được server bản quyền."""


class LicenseFullError(LicenseError):
    """Key đã đăng nhập đủ số máy cho phép (vd 3/3), máy này không kích hoạt thêm được."""


@cache
def machine_id() -> str:
    """Mã máy cố định: MachineGuid của Windows (+ MAC, tên máy) băm SHA-256."""
    parts = [platform.node(), hex(uuid.getnode())]
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as k:
            parts.insert(0, winreg.QueryValueEx(k, "MachineGuid")[0])
    except OSError:
        pass
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:32].upper()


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
        if e.code >= 500 or e.code == 429:   # máy chủ bảo trì / quá tải: coi như mất mạng tạm thời
            raise LicenseNetworkError(f"Máy chủ bản quyền đang bận hoặc bảo trì (mã {e.code})")
        raise LicenseError(f"Máy chủ bản quyền báo lỗi (mã {e.code})")
    except (urllib.error.URLError, TimeoutError, OSError):
        raise LicenseNetworkError("Không kết nối được máy chủ bản quyền")
    if data.get("valid") is False:
        raise (LicenseFullError if data.get("code") == "DEVICE_LIMIT" else LicenseError)(data.get("message"))
    if data.get("expires_at"):
        # Server trả giờ UTC có múi giờ -> đổi về giờ máy (không múi giờ) để so với datetime.now()
        data["expires_at"] = datetime.fromisoformat(data["expires_at"]).astimezone().replace(tzinfo=None).isoformat()
    return data


def _sign(key: str, info: dict, verified_at: str) -> str:
    """Chữ ký cache gắn với máy này: sửa tay verified_at/info hoặc chép file sang máy khác -> cache mất hiệu lực."""
    raw = "|".join([_SIGN_SALT, machine_id(), key, verified_at, json.dumps(info, sort_keys=True, ensure_ascii=False)])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _save(key: str, info: dict) -> dict:
    key = normalize_key(key)
    verified_at = datetime.now().isoformat()
    data = {"license_key": key, "info": info, "verified_at": verified_at, "sig": _sign(key, info, verified_at)}
    cfg.LICENSE_FILE.parent.mkdir(parents=True, exist_ok=True)
    cfg.LICENSE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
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
    except (FileNotFoundError, ValueError):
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
    """Dùng cache nếu còn hạn, hết hạn thì verify với server (lỗi -> LicenseError/LicenseNetworkError)."""
    info = cached_info()
    if info and info["license_key"] == normalize_key(key):
        return info
    return verify(key, event)


def check_saved() -> dict | None:
    """Key đã lưu còn dùng được không. Chỉ gọi server khi cache quá cfg.LICENSE_CACHE_HOURS; lúc đó mất mạng
    thì cho dùng tiếp trong cfg.LICENSE_OFFLINE_HOURS kể từ lần verify thành công gần nhất.
    Trả về None nếu cần nhập key lại."""
    data = _load()
    if data is None:
        return None
    key = data["license_key"]
    try:
        return refresh(key, "login")
    except LicenseNetworkError:
        if _usable(data, cfg.LICENSE_OFFLINE_HOURS):
            return data["info"] | {"license_key": key, "offline": True}
        return None
    except LicenseError:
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
