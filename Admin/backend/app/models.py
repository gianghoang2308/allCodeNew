"""Model khop voi schema Supabase (supabase/migrations). Cau truc DB do migration quan ly, khong dung create_all."""
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, TypeDecorator, func
from sqlalchemy.dialects.postgresql import INET as PG_INET
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Mapped, mapped_column, relationship

from . import config
from .database import Base

class UTCDateTime(TypeDecorator):
    """timestamptz. Postgres tra ve datetime co mui gio; SQLite (dev/test) tra ve naive (luu UTC)
    -> gan UTC de so sanh voi datetime.now(timezone.utc) khong bi TypeError."""
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None and value.tzinfo is not None and dialect.name == "sqlite":
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value


TZ = UTCDateTime()
INET = String(45) if make_url(config.DATABASE_URL).get_backend_name().startswith("sqlite") else PG_INET


class Admin(Base):
    __tablename__ = "admins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(128))  # chi luu bcrypt hash
    email: Mapped[str | None] = mapped_column(String(255))  # email khoi phuc (quen mat khau)
    # Tang moi lan doi/dat lai mat khau -> JWT mang "ver" cu bi tu choi
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    password_changed_at: Mapped[datetime | None] = mapped_column(TZ)
    full_name: Mapped[str | None] = mapped_column(String(128))
    # superadmin: tao key + quan ly admin; admin thuong: chi quan ly key
    is_superadmin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("admins.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(TZ)


class AdminPasswordReset(Base):
    """Yeu cau dat lai mat khau: chi luu SHA-256 cua token, het han sau 15 phut, dung 1 lan."""
    __tablename__ = "admin_password_resets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    admin_id: Mapped[int] = mapped_column(ForeignKey("admins.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(TZ)
    used_at: Mapped[datetime | None] = mapped_column(TZ)
    request_ip: Mapped[str | None] = mapped_column(INET)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())

    admin: Mapped[Admin] = relationship()


class User(Base):
    """Khach hang so huu key (khong dang nhap, chi nhap key trong tool)."""
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(128))
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), default="active")  # active | blocked
    note: Mapped[str | None] = mapped_column(Text)
    is_test: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("admins.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())

    licenses: Mapped[list["License"]] = relationship(back_populates="user")


class License(Base):
    __tablename__ = "licenses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    license_key: Mapped[str] = mapped_column(String(19), unique=True)  # XXXX-XXXX-XXXX-XXXX
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    product: Mapped[str] = mapped_column(String(16), default="zalo")  # zalo | sms | email
    plan: Mapped[str] = mapped_column(String(16))  # zalo: basic | bronze | silver | gold; sms/email: standard
    max_accounts: Mapped[int] = mapped_column(Integer)
    max_devices: Mapped[int] = mapped_column(Integer, default=3)
    duration_days: Mapped[int | None] = mapped_column(Integer)  # 30/90/180/365, NULL = vinh vien
    # active | locked (mo lai duoc) | revoked (vinh vien, trigger tu go het may)
    status: Mapped[str] = mapped_column(String(16), default="active")
    # Trigger tu tinh = created_at + duration_days khi tao key
    expires_at: Mapped[datetime | None] = mapped_column(TZ)
    activated_at: Mapped[datetime | None] = mapped_column(TZ)
    # sms/email: may duoc gan vinh vien tu lan kich hoat dau (RPC tu ghi); NULL = chua kich hoat
    bound_machine_id: Mapped[str | None] = mapped_column(String(128))
    bound_at: Mapped[datetime | None] = mapped_column(TZ)
    last_check_at: Mapped[datetime | None] = mapped_column(TZ)
    locked_at: Mapped[datetime | None] = mapped_column(TZ)
    lock_reason: Mapped[str | None] = mapped_column(Text)
    revoked_at: Mapped[datetime | None] = mapped_column(TZ)
    revoke_reason: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    is_test: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("admins.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())

    user: Mapped[User] = relationship(back_populates="licenses", lazy="joined")
    created_by: Mapped[Admin | None] = relationship(lazy="joined")
    devices: Mapped[list["LicenseDevice"]] = relationship(
        back_populates="license", cascade="all, delete-orphan", passive_deletes=True, lazy="selectin",
        order_by="LicenseDevice.activated_at")


class LicenseDevice(Base):
    """May dang dung key (toi da licenses.max_devices, trigger trong DB chan may thu 4)."""
    __tablename__ = "license_devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    license_id: Mapped[int] = mapped_column(ForeignKey("licenses.id", ondelete="CASCADE"))
    machine_id: Mapped[str] = mapped_column(String(128))
    device_name: Mapped[str | None] = mapped_column(String(128))
    activated_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())
    last_seen_at: Mapped[datetime | None] = mapped_column(TZ)
    last_ip: Mapped[str | None] = mapped_column(INET)

    license: Mapped[License] = relationship(back_populates="devices")


class LicenseLog(Base):
    """Lich su kich hoat / dang nhap / khoa / thu hoi (RPC va trigger tu ghi)."""
    __tablename__ = "license_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    license_id: Mapped[int | None] = mapped_column(ForeignKey("licenses.id", ondelete="SET NULL"))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    license_key: Mapped[str | None] = mapped_column(String(32))
    machine_id: Mapped[str | None] = mapped_column(String(128))
    event: Mapped[str] = mapped_column(String(16))
    success: Mapped[bool] = mapped_column(Boolean)
    message: Mapped[str | None] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(INET)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())
