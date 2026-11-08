"""Gửi SMS qua app "SMS Gateway for Android" (https://sms-gate.app) — điện thoại và máy tính không cần chung mạng.

Điện thoại cài app, bật Cloud server -> app hiện Username/Password. Tool gọi API của máy chủ (mặc định
https://api.sms-gate.app/3rdparty/v1, hoặc máy chủ riêng) bằng HTTP Basic:
  POST /messages          {"textMessage": {"text"}, "phoneNumbers": [...], "withDeliveryReport": true, "deviceId"?}
  GET  /messages/{id}     -> {"id", "state", "recipients": [{"phoneNumber", "state", "error"?}]}
  GET  /devices           -> [{"id", "name", "lastSeen", ...}]
Trạng thái: Pending -> Processed -> Sent -> Delivered | Failed (Cancelled/Cancelling nếu bị hủy).

Cài đặt lưu ở ~/SMSExcelKDEConnect/gateway.json; mật khẩu mã hóa bằng Windows DPAPI (chỉ đúng user trên đúng máy
giải mã được).
"""
import base64
import ctypes
import ctypes.wintypes as wt
import json
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_SERVER = "https://api.sms-gate.app/3rdparty/v1"
APP_DIR = Path.home() / "SMSExcelKDEConnect"
SETTINGS_FILE = APP_DIR / "gateway.json"
TIMEOUT = 20

FINAL_STATES = {"Delivered", "Failed", "Cancelled"}
STATE_LABELS = {
    "Pending": "Đang chờ điện thoại",
    "Processed": "Điện thoại đang gửi",
    "Sent": "Đã gửi",
    "Delivered": "Đã nhận",
    "Failed": "Thất bại",
    "Cancelling": "Đang hủy",
    "Cancelled": "Đã hủy",
}
SUCCESS_LABELS = {STATE_LABELS["Sent"], STATE_LABELS["Delivered"]}


class GatewayError(Exception):
    def __init__(self, message: str, fatal: bool = False):
        super().__init__(message)
        self.fatal = fatal   # True: sai tài khoản / mất mạng -> dừng cả lượt gửi


# ---------------------------------------------------------------- DPAPI
class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data: bytes, encrypt: bool) -> bytes:
    buf = ctypes.create_string_buffer(data, len(data))
    src = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = _Blob()
    fn = ctypes.windll.crypt32.CryptProtectData if encrypt else ctypes.windll.crypt32.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 0x1, ctypes.byref(out)):   # 0x1 = UI_FORBIDDEN
        raise OSError("DPAPI lỗi")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


# ---------------------------------------------------------------- Cài đặt
def load_settings() -> dict:
    """{'server', 'username', 'password', 'device_id', 'device_name'}; chuỗi rỗng nếu chưa cài."""
    s = {"server": DEFAULT_SERVER, "username": "", "password": "", "device_id": "", "device_name": ""}
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        s.update({k: data.get(k, s[k]) for k in ("server", "username", "device_id", "device_name")})
        if data.get("password"):
            s["password"] = _dpapi(base64.b64decode(data["password"]), False).decode("utf-8")
    except (OSError, ValueError, KeyError):
        pass
    return s


def save_settings(s: dict) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    data = {k: s.get(k, "") for k in ("server", "username", "device_id", "device_name")}
    data["password"] = base64.b64encode(_dpapi(s["password"].encode("utf-8"), True)).decode("ascii")
    SETTINGS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def is_configured(s: dict | None = None) -> bool:
    s = s or load_settings()
    return bool(s["username"] and s["password"])


# ---------------------------------------------------------------- Số điện thoại
def to_e164(phone: str, country: str = "84") -> str:
    """0912345678 / 84912345678 / +84 912 345 678 -> +84912345678 (mặc định Việt Nam)."""
    phone = (phone or "").strip()
    digits = re.sub(r"\D", "", phone)
    if phone.startswith("+"):
        return "+" + digits
    if digits.startswith("00"):
        return "+" + digits[2:]
    if digits.startswith("0"):
        return f"+{country}{digits[1:]}"
    if digits.startswith(country) and len(digits) >= 11:
        return "+" + digits
    return f"+{country}{digits}"


def last_seen_text(device: dict) -> str:
    raw = device.get("lastSeen") or device.get("updatedAt") or ""
    try:
        t = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return ""
    if t.tzinfo is None:   # máy chủ trả giờ không kèm múi giờ -> coi là UTC (tránh lỗi trừ giờ có/không múi giờ)
        t = t.replace(tzinfo=timezone.utc)
    mins = int((datetime.now(timezone.utc) - t).total_seconds() // 60)
    if mins < 2:
        return "vừa hoạt động"
    if mins < 60:
        return f"hoạt động {mins} phút trước"
    if mins < 48 * 60:
        return f"hoạt động {mins // 60} giờ trước"
    return f"hoạt động {mins // 1440} ngày trước"


# ---------------------------------------------------------------- API
class GatewayClient:
    def __init__(self, s: dict):
        self.base = (s.get("server") or DEFAULT_SERVER).rstrip("/")
        self.device_id = s.get("device_id") or ""
        token = base64.b64encode(f"{s['username']}:{s['password']}".encode("utf-8")).decode("ascii")
        self.headers = {"Authorization": f"Basic {token}", "Content-Type": "application/json",
                        "Accept": "application/json", "User-Agent": "SMSTool"}

    def _call(self, method: str, path: str, body: dict | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=self.headers)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:300]
            if e.code == 401:
                raise GatewayError("Sai Username / Password của app SMS Gateway.", fatal=True) from None
            if e.code == 404:
                raise GatewayError(f"Không tìm thấy ({path}). Kiểm tra lại địa chỉ máy chủ.", fatal=True) from None
            raise GatewayError(f"Máy chủ báo lỗi {e.code}: {detail}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            reason = getattr(e, "reason", e)
            raise GatewayError(f"Không kết nối được máy chủ SMS Gateway ({reason}). Kiểm tra Internet.",
                               fatal=True) from None

    def devices(self) -> list[dict]:
        data = self._call("GET", "/devices")
        return data if isinstance(data, list) else []

    def send(self, phone: str, text: str) -> dict:
        body = {"textMessage": {"text": text}, "phoneNumbers": [to_e164(phone)], "withDeliveryReport": True}
        if self.device_id:
            body["deviceId"] = self.device_id
        data = self._call("POST", "/messages", body) or {}
        if not data.get("id"):
            raise GatewayError(f"Máy chủ không trả về mã tin nhắn: {data}")
        return data

    def state(self, msg_id: str) -> dict:
        return self._call("GET", f"/messages/{msg_id}") or {}


def describe(msg: dict) -> tuple[str, str, bool]:
    """(nhãn hiển thị, chi tiết lỗi, đã kết thúc?) từ kết quả POST/GET message."""
    state = msg.get("state", "Pending")
    recipients = msg.get("recipients") or []
    if recipients:
        state = recipients[0].get("state", state)
    error = next((r.get("error") for r in recipients if r.get("error")), "") or ""
    label = STATE_LABELS.get(state, state)
    return label, error, state in FINAL_STATES
