import hashlib
import re
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import event, inspect
from sqlalchemy.orm import Session, make_transient_to_detached

from . import config
from .database import get_db
from .models import Admin

_bearer = HTTPBearer(auto_error=False)

PASSWORD_RULE = "Mật khẩu phải dài 8–72 ký tự, gồm cả chữ và số"


# CPU server hostless yeu (do 24/11/2026: bcrypt cost 12 ~2,2 s moi lan dang nhap) -> cost 10 (~4 lan nhanh hon).
# Hash cu cost 12 van dung duoc; dang nhap dung se tu luu lai bang cost nay (needs_rehash).
BCRYPT_ROUNDS = 10


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(BCRYPT_ROUNDS)).decode()


def needs_rehash(hashed: str) -> bool:
    """Hash bcrypt dang '$2b$12$...' -> True neu cost khac BCRYPT_ROUNDS."""
    try:
        return int(hashed.split("$")[2]) != BCRYPT_ROUNDS
    except (IndexError, ValueError):
        return False


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode())
    except ValueError:
        return False


def password_problem(password: str, username: str | None = None) -> str | None:
    """Chinh sach mat khau moi; tra ve thong bao loi hoac None neu hop le."""
    # bcrypt chi dung 72 byte dau -> chan mat khau dai hon de khong bi cat ngam
    if len(password) < 8 or len(password.encode("utf-8")) > 72:
        return PASSWORD_RULE
    if not re.search(r"[^\W\d_]", password) or not re.search(r"\d", password):
        return PASSWORD_RULE
    if password.strip() != password:
        return "Mật khẩu không được bắt đầu hoặc kết thúc bằng khoảng trắng"
    if username and username.lower() in password.lower():
        return "Mật khẩu không được chứa tên đăng nhập"
    return None


def check_new_password(password: str, username: str | None = None) -> None:
    problem = password_problem(password, username)
    if problem:
        raise HTTPException(400, problem)


def set_password(admin: Admin, password: str) -> None:
    """Chi luu bcrypt hash; tang token_version -> moi JWT cu cua admin nay het hieu luc."""
    admin.password_hash = hash_password(password)
    admin.token_version = (admin.token_version or 0) + 1
    admin.password_changed_at = datetime.now(timezone.utc)


def create_token(admin: Admin) -> str:
    payload = {
        "sub": str(admin.id),
        "ver": admin.token_version or 0,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=config.JWT_EXPIRE_MINUTES),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, config.JWT_SECRET, algorithm="HS256")


def new_reset_token() -> tuple[str, str]:
    """(token gui qua email, SHA-256 hex luu vao DB). Token 256 bit ngau nhien."""
    token = secrets.token_urlsafe(32)
    return token, hash_reset_token(token)


def hash_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_license_key() -> str:
    """Key 16 ky tu lay tu UUID4, dinh dang XXXX-XXXX-XXXX-XXXX."""
    raw = uuid.uuid4().hex.upper()[:16]
    return "-".join(raw[i:i + 4] for i in range(0, 16, 4))


def normalize_key(key: str) -> str:
    raw = "".join(ch for ch in key.upper() if ch.isalnum())
    return "-".join(raw[i:i + 4] for i in range(0, len(raw), 4))


# Moi request deu can thong tin admin -> nho tam ADMIN_CACHE_SECONDS giay de khong phai hoi DB (o xa) moi lan.
# Sua admin qua app (doi mat khau -> token_version, khoa, doi quyen...) xoa cache NGAY (su kien after_update);
# chi khi sua thang trong database moi mat toi da ADMIN_CACHE_SECONDS giay de co hieu luc.
ADMIN_CACHE_SECONDS = 30
_admin_cache: dict[int, tuple[float, Admin]] = {}


def clear_admin_cache() -> None:
    _admin_cache.clear()


@event.listens_for(Admin, "after_update")
@event.listens_for(Admin, "after_delete")
def _invalidate_admin(_mapper, _conn, target: Admin) -> None:
    _admin_cache.pop(target.id, None)


def _cached_admin(db: Session, admin_id: int) -> Admin | None:
    hit = _admin_cache.get(admin_id)
    if hit and time.monotonic() - hit[0] < ADMIN_CACHE_SECONDS:
        return db.merge(hit[1], load=False)   # gan ban sao vao session, khong chay SELECT
    admin = db.get(Admin, admin_id)
    if admin is not None:
        snap = Admin(**{c.key: getattr(admin, c.key) for c in inspect(Admin).column_attrs})
        make_transient_to_detached(snap)
        _admin_cache[admin_id] = (time.monotonic(), snap)
    return admin


def get_current_admin(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> Admin:
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, "Phiên đăng nhập không hợp lệ hoặc đã hết hạn")
    if creds is None:
        raise unauthorized
    try:
        payload = jwt.decode(creds.credentials, config.JWT_SECRET, algorithms=["HS256"],
                             options={"require": ["exp", "sub"]})
        admin_id = int(payload.get("sub", 0))
    except (jwt.PyJWTError, ValueError, TypeError):
        raise unauthorized
    admin = _cached_admin(db, admin_id)
    # Token phat hanh truoc lan doi/dat lai mat khau gan nhat -> bi tu choi
    if admin is None or not admin.is_active or payload.get("ver") != (admin.token_version or 0):
        raise unauthorized
    return admin


def require_superadmin(admin: Admin = Depends(get_current_admin)) -> Admin:
    if not admin.is_superadmin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Chỉ Super Admin mới có quyền này")
    return admin
