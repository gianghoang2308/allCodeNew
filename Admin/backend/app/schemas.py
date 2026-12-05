import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

PlanName = Literal["trial", "month1", "month3", "month6", "year1", "lifetime", "basic", "bronze", "silver", "gold"]
ProductName = Literal["zalo", "sms", "sms_mobile", "email", "email_mobile"]
DurationDays = Literal[1, 30, 90, 180, 365]   # 1 = dung thu
# Cot INET tra ve ipaddress.IPv4Address -> doi sang chuoi
IpStr = Annotated[str | None, BeforeValidator(lambda v: None if v is None else str(v))]
# Khop voi CHECK users_email_check trong DB (frontend gui null khi bo trong)
Email = Annotated[str, BeforeValidator(lambda v: v.strip().lower() if isinstance(v, str) else v),
                  Field(max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]


PHONE_ERROR = "Số điện thoại không hợp lệ: cần 10 số, bắt đầu bằng 03, 05, 07, 08 hoặc 09 (vd 0912 345 678)"
EMAIL_ERROR = "Email không hợp lệ (vd ten@gmail.com)"
_PHONE_SEPARATORS = re.compile(r"[\s.\-()]")
_PHONE_RE = re.compile(r"0[35789]\d{8}")
_EMAIL_RE = re.compile(r"[a-z0-9._%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}")


def _customer_phone(v):
    """SĐT di động VN: bỏ dấu cách . - ( ), đổi +84/84 -> 0, lưu dạng 0xxxxxxxxx. Trống -> None."""
    if not isinstance(v, str):
        return v
    s = _PHONE_SEPARATORS.sub("", v)
    if not s:
        return None
    if s.startswith("+84"):
        s = "0" + s[3:]
    elif s.startswith("84") and len(s) == 11:
        s = "0" + s[2:]
    if not _PHONE_RE.fullmatch(s):
        raise ValueError(PHONE_ERROR)
    return s


def _customer_email(v):
    if not isinstance(v, str):
        return v
    s = v.strip().lower()
    if not s:
        return None
    if len(s) > 255 or not _EMAIL_RE.fullmatch(s):
        raise ValueError(EMAIL_ERROR)
    return s


# SĐT / email của khách hàng (form Khách hàng và Tạo key cho khách mới)
CustomerPhone = Annotated[str | None, BeforeValidator(_customer_phone)]
CustomerEmail = Annotated[str | None, BeforeValidator(_customer_email)]


Password = Annotated[str, Field(min_length=1, max_length=128)]


class LoginIn(BaseModel):
    username: str = Field(max_length=64)
    password: Password


class AdminOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str | None
    full_name: str | None
    is_superadmin: bool
    is_active: bool
    created_at: datetime | None
    last_login_at: datetime | None
    password_changed_at: datetime | None


class TokenOut(BaseModel):
    access_token: str
    admin: AdminOut


class AdminCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    password: Password   # chinh sach mat khau kiem tra trong security.check_new_password
    email: Email   # bat buoc: dung cho "Quen mat khau" (ten dang nhap + email)
    full_name: str | None = Field(default=None, max_length=128)
    is_superadmin: bool = False


class AdminUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=128)
    email: Email | None = None
    is_superadmin: bool | None = None
    is_active: bool | None = None
    password: Password | None = None


# ---------- Mat khau ----------
class ChangePasswordIn(BaseModel):
    current_password: Password
    new_password: Password
    confirm_password: Password


class ForgotPasswordIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    email: Email


class ResetTokenIn(BaseModel):
    token: str = Field(min_length=20, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")


class ResetPasswordIn(ResetTokenIn):
    new_password: Password
    confirm_password: Password


class MyEmailIn(BaseModel):
    email: Email   # bat buoc: khong cho bo trong email khoi phuc (chi doi sang email khac)
    current_password: Password


class MessageOut(BaseModel):
    message: str


# ---------- Khach hang ----------
class UserCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=128)
    email: CustomerEmail = None
    phone: CustomerPhone = None
    note: str | None = None


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=128)
    email: CustomerEmail = None
    phone: CustomerPhone = None
    note: str | None = None
    status: Literal["active", "blocked"] | None = None


class UserBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: str | None
    phone: str | None
    status: str


class UserOut(UserBrief):
    note: str | None
    is_test: bool
    created_at: datetime | None
    license_count: int = 0
    active_license_count: int = 0


# ---------- License ----------
class LicenseCreate(BaseModel):
    product: ProductName = "zalo"
    plan: PlanName | None = None               # bat buoc voi zalo; sms/email luon la goi standard
    quantity: int = Field(default=1, ge=1, le=100)
    duration_days: DurationDays | None = None  # None = vinh vien; han tinh tu luc tao key. Goi Zalo moi: theo goi
    max_accounts: int | None = Field(default=None, ge=1, le=1000)   # chi goi Zalo "lifetime" (tuy chinh so TK)
    user_id: int | None = None                 # khach co san
    new_user: UserCreate | None = None         # hoac tao khach moi cung luc
    note: str | None = None


class LicenseUpdate(BaseModel):
    plan: PlanName | None = None
    max_accounts: int | None = Field(default=None, ge=1, le=1000)   # chi goi Zalo "lifetime"
    user_id: int | None = None
    note: str | None = None
    expires_at: datetime | None = None
    clear_expiry: bool = False  # True -> chuyen thanh vinh vien


class ReasonIn(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class RenewIn(BaseModel):
    days: DurationDays


class DeviceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    machine_id: str
    device_name: str | None
    activated_at: datetime | None
    last_seen_at: datetime | None
    last_ip: IpStr = None


class LicenseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    license_key: str
    product: str
    plan: str
    max_accounts: int
    max_devices: int
    duration_days: int | None
    status: str
    expires_at: datetime | None
    activated_at: datetime | None
    bound_machine_id: str | None
    bound_at: datetime | None
    last_check_at: datetime | None
    locked_at: datetime | None
    lock_reason: str | None
    revoked_at: datetime | None
    revoke_reason: str | None
    note: str | None
    is_test: bool
    created_at: datetime | None
    user: UserBrief
    devices: list[DeviceOut] = []
    created_by_username: str | None = None
    duration_label: str = ""   # "N ngày" / "Tự đặt" / "Vĩnh viễn" - giong cot "Thời hạn" trong CSV


class LogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    license_id: int | None
    user_id: int | None
    license_key: str | None
    product: str | None = None
    machine_id: str | None
    event: str
    success: bool
    message: str | None
    ip: IpStr = None
    created_at: datetime
