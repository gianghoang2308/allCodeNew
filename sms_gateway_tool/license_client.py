"""Bản quyền cho tool SMS / Email: 1 key = 1 máy tính cố định.

- Lần kích hoạt đầu tiên, server gắn key vĩnh viễn vào máy này (licenses.bound_machine_id).
  Máy khác nhập cùng key -> bị từ chối, phải mua key mới.
- Gọi thẳng Supabase RPC bằng publishable key (giống tool Zalo): activate_product_license / verify_product_license.
- Kết quả verify được lưu (có chữ ký gắn với máy) ở %APPDATA%/<thư mục app>/license.json:
  trong CACHE_HOURS dùng cache, quá hạn thì gọi lại server; mất mạng vẫn dùng tiếp tới OFFLINE_HOURS.

File này giống hệt nhau ở tool SMS và tool Email, chỉ khác tham số khi tạo LicenseClient.
"""
import hashlib
import http.client
import json
import time
import os
import platform
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta
from functools import cache
from pathlib import Path

SUPABASE_URL = "https://xwnnwaoauynqszgcmnyz.supabase.co"
SUPABASE_KEY = "sb_publishable_veYhYiqRwkKCuNrcpoADbA_Xag5qWR0"   # publishable key, chỉ gọi được RPC
TIMEOUT = 10            # giây chờ server
CACHE_HOURS = 24        # trong 24h kể từ lần verify thành công thì không gọi server
OFFLINE_HOURS = 72      # quá hạn cache mà mất mạng -> dùng tiếp tới 72h kể từ lần verify gần nhất
RETRY_OFFLINE_SECONDS = 300   # vừa mất mạng -> 5 phút sau mới gọi lại server (bấm Gửi không bị treo 10s mỗi lần)
_SIGN_SALT = "spam-single-machine-v1"
PRODUCT_LABELS = {"sms": "SMS", "email": "Email"}


class LicenseError(Exception):
    """Server từ chối key (sai, hết hạn, khóa, đã gắn với máy khác...).
    code: mã lỗi server (NOT_FOUND, EXPIRED, MACHINE_LOCKED, ...); expires_at: hạn của key nếu biết."""

    def __init__(self, message: str, code: str = "ERROR", expires_at: str | None = None):
        super().__init__(message)
        self.code = code
        self.expires_at = expires_at


class LicenseNetworkError(LicenseError):
    """Không kết nối được server bản quyền (busy=True: có kết nối nhưng máy chủ lỗi / bảo trì)."""

    def __init__(self, message: str, busy: bool = False):
        super().__init__(message, "NETWORK")
        self.busy = busy


def fmt_date(iso: str | None) -> str:
    return datetime.fromisoformat(iso).strftime("%d/%m/%Y %H:%M") if iso else ""


def is_trial(info: dict) -> bool:
    """Key dùng thử (admin tạo với thời hạn 1 ngày)."""
    return info.get("duration_days") == 1


def days_left(info: dict) -> int | None:
    """Số ngày còn lại (làm tròn lên); None = vĩnh viễn."""
    if not info.get("expires_at"):
        return None
    seconds = (datetime.fromisoformat(info["expires_at"]) - datetime.now()).total_seconds()
    return max(0, -int(-seconds // 86400))


def error_popup(err: LicenseError) -> tuple[str, str]:
    """(tiêu đề, nội dung) cho pop-up cảnh báo theo mã lỗi."""
    if err.code in ("NOT_FOUND", "INVALID_INPUT"):
        return ("Sai License Key",
                "Key không đúng hoặc không tồn tại.\n\n"
                "Vui lòng kiểm tra lại key (dạng XXXX-XXXX-XXXX-XXXX) hoặc liên hệ người bán để được hỗ trợ.")
    if err.code == "EXPIRED":
        when = f" vào {fmt_date(err.expires_at)}" if err.expires_at else ""
        return ("Key đã hết hạn",
                f"License Key đã hết hạn{when}.\n\nVui lòng liên hệ người bán để gia hạn hoặc mua key mới.")
    if err.code in ("MACHINE_LOCKED", "DEVICE_LIMIT"):
        return ("Key đã được dùng trên máy khác",
                "Mỗi License Key chỉ được dùng cho 1 máy tính và key này đã kích hoạt trên máy khác.\n\n"
                "Muốn dùng tool trên máy hiện tại, bạn cần MUA KEY MỚI.\n\n"
                f"Mã máy hiện tại: {machine_id()}")
    if err.code == "WRONG_PRODUCT":
        return "Key không đúng tool", str(err)
    if err.code == "LOCKED":
        return "Key đang bị khóa", f"{err}\n\nVui lòng liên hệ người bán."
    if err.code == "REVOKED":
        return "Key đã bị thu hồi", "Key đã bị thu hồi và không dùng được nữa. Vui lòng mua key mới."
    if err.code == "USER_BLOCKED":
        return "Tài khoản bị khóa", "Tài khoản khách hàng của key này đã bị khóa. Vui lòng liên hệ người bán."
    if err.code == "NOT_ACTIVATED":
        return "Cần kích hoạt lại", "Máy này chưa được kích hoạt key. Vui lòng nhập lại key."
    if err.code == "NETWORK":
        title = "Máy chủ bản quyền đang bận" if getattr(err, "busy", False) else "Không kết nối được máy chủ"
        return title, str(err)
    return "Lỗi bản quyền", str(err)


@cache
def machine_id() -> str:
    """Mã máy cố định. Ưu tiên MachineGuid của Windows (không đổi khi đổi tên máy / card mạng / VPN);
    chỉ khi không đọc được mới dùng MAC + tên máy."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography",
                            0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            raw = "guid|" + winreg.QueryValueEx(k, "MachineGuid")[0]
    except OSError:
        raw = f"node|{platform.node()}|{uuid.getnode():x}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32].upper()


def normalize_key(key: str) -> str:
    raw = "".join(ch for ch in key.upper() if ch.isalnum())[:16]
    return "-".join(raw[i:i + 4] for i in range(0, len(raw), 4))


class LicenseClient:
    def __init__(self, product: str, app_folder: str):
        assert product in PRODUCT_LABELS
        self.product = product
        self.file = Path(os.environ.get("APPDATA") or Path.home()) / app_folder / "license.json"
        self._offline_until = 0.0   # time.monotonic(): trước mốc này dùng luôn cache offline, không gọi server

    # ---------- server ----------
    def _call(self, fn: str, params: dict) -> dict:
        req = urllib.request.Request(
            f"{SUPABASE_URL}/rest/v1/rpc/{fn}", data=json.dumps(params).encode("utf-8"), method="POST",
            headers={"Content-Type": "application/json", "apikey": SUPABASE_KEY})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as res:
                data = json.loads(res.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                body = json.loads(e.read().decode("utf-8", "replace") or "{}")
            except (ValueError, OSError, http.client.HTTPException):
                body = {}
            finally:
                e.close()
            message = str(body.get("message") or "") if isinstance(body, dict) else ""
            for code in ("DEVICE_LIMIT", "MACHINE_LOCKED"):   # lỗi raise từ trigger SQL (vd 2 máy kích hoạt cùng lúc)
                if message.startswith(code):
                    raise LicenseError(message, code) from None
            if e.code >= 500 or e.code in (401, 403, 408, 429):
                # máy chủ bảo trì / quá tải / đổi key API: lỗi phía máy chủ, không phải key của khách -> dùng cache offline
                raise LicenseNetworkError(
                    f"Máy chủ bản quyền tạm thời không phản hồi đúng (mã {e.code}). Thử lại sau.", busy=True) from None
            raise LicenseError(f"Máy chủ bản quyền báo lỗi (mã {e.code}){': ' + message if message else ''}",
                               f"HTTP_{e.code}") from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise LicenseNetworkError("Không kết nối được máy chủ bản quyền. Kiểm tra mạng rồi thử lại.") from None
        except (ValueError, http.client.HTTPException):
            # trả về không phải JSON (Wi-Fi khách sạn / proxy chèn trang HTML) hoặc bị cắt giữa chừng
            raise LicenseNetworkError("Máy chủ bản quyền trả về dữ liệu lỗi (mạng bị chặn hoặc chập chờn). "
                                      "Kiểm tra mạng rồi thử lại.") from None
        if not isinstance(data, dict) or data.get("valid") is not True:
            data = data if isinstance(data, dict) else {}
            raise LicenseError(data.get("message") or "Key không hợp lệ", data.get("code") or "ERROR")
        if data.get("expires_at"):
            # giờ UTC có múi giờ -> giờ máy (không múi giờ) để so với datetime.now()
            data["expires_at"] = datetime.fromisoformat(data["expires_at"]).astimezone().replace(tzinfo=None).isoformat()
        return data

    def activate(self, key: str) -> dict:
        """Kích hoạt key trên máy này (gắn cố định). Lỗi -> LicenseError kèm thông báo tiếng Việt."""
        key = normalize_key(key)
        info = self._call("activate_product_license", {
            "p_product": self.product, "p_license_key": key,
            "p_machine_id": machine_id(), "p_device_name": platform.node()})
        return self._save(key, info)

    def verify(self, key: str, event: str = "verify") -> dict:
        key = normalize_key(key)
        info = self._call("verify_product_license", {
            "p_product": self.product, "p_license_key": key, "p_machine_id": machine_id(), "p_event": event})
        return self._save(key, info)

    # ---------- cache trên máy ----------
    def _sign(self, key: str, info: dict, verified_at: str) -> str:
        raw = "|".join([_SIGN_SALT, self.product, machine_id(), key, verified_at,
                        json.dumps(info, sort_keys=True, ensure_ascii=False)])
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _save(self, key: str, info: dict) -> dict:
        verified_at = datetime.now().isoformat()
        data = {"license_key": key, "info": info, "verified_at": verified_at, "sig": self._sign(key, info, verified_at)}
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            self.file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass   # không ghi được cache thì lần sau verify lại, không chặn người dùng
        return info | {"license_key": key}

    def _load(self) -> dict | None:
        try:
            data = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) and data.get("license_key") else None

    def _usable(self, data: dict, max_hours: float) -> bool:
        """Cache đúng chữ ký (đúng máy, không sửa tay), chưa quá max_hours và key chưa hết hạn."""
        try:
            if data.get("sig") != self._sign(data["license_key"], data["info"], data["verified_at"]):
                return False
            age = datetime.now() - datetime.fromisoformat(data["verified_at"])
            if not timedelta(0) <= age < timedelta(hours=max_hours):   # age < 0: đồng hồ bị chỉnh lùi
                return False
            expires_at = data["info"].get("expires_at")
            return not expires_at or datetime.fromisoformat(expires_at) > datetime.now()
        except (KeyError, TypeError, ValueError):
            return False

    def saved_key(self) -> str | None:
        data = self._load()
        return data["license_key"] if data else None

    def clear(self) -> None:
        """Chỉ xóa key lưu trên máy. Key vẫn gắn với máy này trên server (không chuyển máy được)."""
        try:
            self.file.unlink(missing_ok=True)
        except OSError:
            pass

    def check(self, event: str = "verify") -> dict | None:
        """Key đã lưu còn dùng được không. None -> cần nhập key.
        Server từ chối (hết hạn, khóa, thu hồi...) -> LicenseError (để báo lý do cho người dùng)."""
        data = self._load()
        if data is None:
            return None
        if self._usable(data, CACHE_HOURS):
            return data["info"] | {"license_key": data["license_key"]}
        # cache quá hạn hoặc key đã hết hạn theo giờ máy -> hỏi server (hết hạn thì server trả EXPIRED)
        offline = data["info"] | {"license_key": data["license_key"], "offline": True}
        if time.monotonic() < self._offline_until and self._usable(data, OFFLINE_HOURS):
            return offline   # vừa thử server và mất mạng -> chưa gọi lại
        try:
            info = self.verify(data["license_key"], event)
            self._offline_until = 0.0
            return info
        except LicenseNetworkError:
            self._offline_until = time.monotonic() + RETRY_OFFLINE_SECONDS
            if self._usable(data, OFFLINE_HOURS):
                return offline
            raise
        except LicenseError as e:
            e.expires_at = e.expires_at or (data.get("info") or {}).get("expires_at")   # để báo "hết hạn vào ..."
            raise

    def status_text(self, info: dict) -> str:
        """Dòng hiển thị trong tool, vd: Key ABCD-…-WXYZ đang dùng · hạn đến 30/11/2026 23:59 (còn 29 ngày)"""
        key = info.get("license_key", "")
        left = days_left(info)
        expiry = "vĩnh viễn" if left is None else f"hạn đến {fmt_date(info['expires_at'])} (còn {left} ngày)"
        if is_trial(info):
            expiry = "dùng thử 1 ngày, " + expiry
        text = f"🔑 Key {key} đang dùng trên máy này · {expiry}"
        if info.get("customer_name"):
            text += f" · {info['customer_name']}"
        if info.get("offline"):
            text += " · ngoại tuyến"
        return text

    def describe(self, info: dict) -> str:
        """Vd: Nguyễn Văn A · Bản quyền SMS — 1 máy — hết hạn 30/11/2026 23:59"""
        if info.get("expires_at"):
            expiry = "hết hạn " + datetime.fromisoformat(info["expires_at"]).strftime("%d/%m/%Y %H:%M")
        else:
            expiry = "vĩnh viễn"
        kind = "Dùng thử" if is_trial(info) else "Bản quyền"
        text = f"{kind} {PRODUCT_LABELS[self.product]} — 1 máy — {expiry}"
        if info.get("offline"):
            text += " (ngoại tuyến)"
        if info.get("customer_name"):
            text = f"{info['customer_name']} · " + text
        return text
