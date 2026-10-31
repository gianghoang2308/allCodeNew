import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# PostgreSQL (Supabase: Connect -> Connection string -> URI -> Session pooler)
# Test nhanh khong can Postgres: DATABASE_URL=sqlite:///test.db
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@127.0.0.1:5432/zalo_license").strip()
# Supabase cho chuoi postgres:// hoac postgresql:// -> dung driver psycopg 3
for _prefix in ("postgres://", "postgresql://"):
    if DATABASE_URL.startswith(_prefix):
        DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len(_prefix):]
        break

JWT_SECRET = os.getenv("JWT_SECRET", "change-me")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "720"))

DEFAULT_ADMIN_USERNAME = os.getenv("DEFAULT_ADMIN_USERNAME", "admin")
DEFAULT_ADMIN_PASSWORD = os.getenv("DEFAULT_ADMIN_PASSWORD", "")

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
PRODUCTS = {"zalo": "Zalo", "sms": "SMS", "email": "Email"}
SINGLE_MACHINE_PRODUCTS = {"sms", "email"}
SINGLE_MACHINE_PLAN = "standard"

# Goi ban quyen -> so tai khoan Zalo toi da
PLANS = {
    "basic": 5,
    "bronze": 10,   # Dong
    "silver": 15,   # Bac
    "gold": 20,     # Vang
}
