import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def _require_env(name: str, default: str | None = None) -> str:
    value = os.getenv(name, default)
    if value is None or value == "":
        if default is None:
            raise RuntimeError(
                f"Missing required environment variable: {name}. "
                "Copy Admin/backend/.env.example to .env and fill in the values before starting the app."
            )
        return default
    return value


# PostgreSQL (Supabase: Connect -> Connection string -> URI -> Session pooler)
# Prefer an env file; a local SQLite fallback is allowed only for development.
DATABASE_URL = _require_env("DATABASE_URL").strip()
# SQLite chi dung cho dev/test (khong co trigger/RPC cua Supabase) va phai bat ro rang ALLOW_SQLITE=1
_ALLOW_SQLITE = os.getenv("ALLOW_SQLITE", "") == "1" and DATABASE_URL.startswith("sqlite")
if not _ALLOW_SQLITE and not DATABASE_URL.startswith(("postgres://", "postgresql://", "postgresql+psycopg://")):
    raise RuntimeError("DATABASE_URL must point to PostgreSQL (SQLite only for dev/test with ALLOW_SQLITE=1).")
# Supabase uses postgres:// or postgresql://; normalize for psycopg 3.
for _prefix in ("postgres://", "postgresql://"):
    if DATABASE_URL.startswith(_prefix):
        DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len(_prefix):]
        break

JWT_SECRET = _require_env("JWT_SECRET")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "720"))

DEFAULT_ADMIN_USERNAME = os.getenv("DEFAULT_ADMIN_USERNAME", "admin")
DEFAULT_ADMIN_PASSWORD = _require_env("DEFAULT_ADMIN_PASSWORD")

APP_NAME = os.getenv("APP_NAME", "License Admin — ClaudeSpamZalo")
# Dia chi trang admin (React) - dung tao link dat lai mat khau trong email
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")
RESET_TOKEN_MINUTES = 15

# SMTP gui email dat lai mat khau (chi cau hinh qua bien moi truong, khong hardcode)
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))   # 587 = STARTTLS, 465 = SSL
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM_EMAIL = os.getenv("SMTP_FROM_EMAIL", "")
SMTP_TLS = os.getenv("SMTP_TLS", "1") != "0"   # tat STARTTLS (chi dung cho SMTP test noi bo)

CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]

# So may tinh toi da dung chung 1 key Zalo (may dang xuat thi nha slot cho may khac)
MAX_MACHINES_PER_KEY = int(os.getenv("MAX_MACHINES_PER_KEY", "3"))

# San pham: zalo (nhieu goi, toi da MAX_MACHINES_PER_KEY may) | sms, email (goi standard, 1 may co dinh)
PRODUCTS = {"zalo": "Zalo", "sms": "SMS máy tính", "sms_mobile": "SMS điện thoại",
            "email": "Email máy tính", "email_mobile": "Email điện thoại"}
SINGLE_MACHINE_PRODUCTS = {"sms", "sms_mobile", "email", "email_mobile"}
SINGLE_MACHINE_PLAN = "standard"

# Goi Zalo ban tu 12/2026: goi -> (so ngay, so tai khoan Zalo toi da). Thoi han di theo goi.
# lifetime: vinh vien, admin tu nhap so tai khoan (max_accounts None = tuy chinh)
ZALO_PLANS = {
    "trial": (1, 1),      # dung thu 1 ngay, 1 tai khoan
    "month1": (30, 3),
    "month3": (90, 5),
    "month6": (180, 15),
    "year1": (365, 20),
    "lifetime": (None, None),
}
# Goi cu (key da ban van dung binh thuong, trang admin khong tao moi): goi -> so tai khoan
LEGACY_PLANS = {
    "basic": 5,
    "bronze": 10,   # Dong
    "silver": 15,   # Bac
    "gold": 20,     # Vang
}
# Moi goi Zalo -> so tai khoan mac dinh (None = tuy chinh)
PLANS = {**{k: v[1] for k, v in ZALO_PLANS.items()}, **LEGACY_PLANS}
# Thoi han dung thu (ngay) - ca key SMS / Email cung tao duoc key dung thu
TRIAL_DAYS = 1
