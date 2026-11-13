import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import config, mailer
from ..database import get_db
from ..models import Admin, AdminPasswordReset
from ..ratelimit import (change_fail_limiter, client_ip, forgot_email_limiter, forgot_ip_limiter, login_fail_limiter,
                         reset_ip_limiter, too_many)
from ..schemas import (AdminOut, ChangePasswordIn, ForgotPasswordIn, LoginIn, MessageOut, MyEmailIn, ResetPasswordIn,
                       ResetTokenIn, TokenOut)
from ..security import (check_new_password, create_token, get_current_admin, hash_password, hash_reset_token,
                        new_reset_token, set_password, verify_password)

router = APIRouter(prefix="/api/auth", tags=["auth"])

FORGOT_MESSAGE = ("Nếu tài khoản Admin tồn tại và có email nhận thư, chúng tôi đã gửi liên kết đặt lại mật khẩu tới email đó. "
                  f"Liên kết có hiệu lực trong {config.RESET_TOKEN_MINUTES} phút — hãy kiểm tra cả hộp thư Spam.")
RESETS_PER_HOUR = 3        # toi da 3 email dat lai / gio / admin (luu trong DB)
RESEND_COOLDOWN = 60       # giay giua 2 email cho cung 1 admin
_DUMMY_HASH = hash_password("dummy-password-for-timing-1")


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _reset_recipient(admin: Admin) -> str | None:
    """Email nhan link dat lai: email khoi phuc; chua cai ma ten dang nhap la email thi dung ten dang nhap."""
    if admin.email:
        return admin.email.lower()
    if _EMAIL_RE.match(admin.username):
        return admin.username.lower()
    return None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _commit_email(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        if "ux_admins_email" in str(e.orig):
            raise HTTPException(409, "Email này đã được dùng cho tài khoản Admin khác")
        raise


# ---------------------------------------------------------------- Dang nhap
@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    key = f"{client_ip(request)}|{body.username.lower()}"
    if login_fail_limiter.blocked(key):
        raise too_many("Đăng nhập sai quá nhiều lần", login_fail_limiter.retry_after(key))
    admin = db.scalar(select(Admin).where(Admin.username == body.username))
    # Luon chay bcrypt (ke ca khi sai ten dang nhap) de thoi gian phan hoi nhu nhau
    if not verify_password(body.password, admin.password_hash if admin else _DUMMY_HASH) or admin is None:
        login_fail_limiter.hit(key)
        raise HTTPException(401, "Sai tên đăng nhập hoặc mật khẩu")
    if not admin.is_active:
        raise HTTPException(403, "Tài khoản đã bị khóa")
    login_fail_limiter.reset(key)
    admin.last_login_at = _now()
    db.commit()
    return TokenOut(access_token=create_token(admin), admin=AdminOut.model_validate(admin))


@router.get("/me", response_model=AdminOut)
def me(admin: Admin = Depends(get_current_admin)):
    return admin


# ---------------------------------------------------------------- Doi mat khau (da dang nhap)
def _check_current_password(admin: Admin, password: str) -> None:
    key = f"admin:{admin.id}"
    if change_fail_limiter.blocked(key):
        raise too_many("Nhập sai mật khẩu hiện tại quá nhiều lần", change_fail_limiter.retry_after(key))
    if not verify_password(password, admin.password_hash):
        change_fail_limiter.hit(key)
        raise HTTPException(400, "Mật khẩu hiện tại không đúng")
    change_fail_limiter.reset(key)


@router.post("/change-password", response_model=TokenOut)
def change_password(body: ChangePasswordIn, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    """Doi mat khau -> moi phien dang nhap khac bi dang xuat; tra token moi cho phien hien tai."""
    if body.new_password != body.confirm_password:
        raise HTTPException(400, "Mật khẩu mới và xác nhận không khớp")
    _check_current_password(admin, body.current_password)
    if verify_password(body.new_password, admin.password_hash):
        raise HTTPException(400, "Mật khẩu mới phải khác mật khẩu hiện tại")
    check_new_password(body.new_password, admin.username)
    set_password(admin, body.new_password)
    # Link dat lai mat khau dang cho cung het hieu luc
    db.execute(update(AdminPasswordReset).where(AdminPasswordReset.admin_id == admin.id,
                                                AdminPasswordReset.used_at.is_(None)).values(used_at=_now()))
    db.commit()
    return TokenOut(access_token=create_token(admin), admin=AdminOut.model_validate(admin))


@router.post("/me/email", response_model=AdminOut)
def set_my_email(body: MyEmailIn, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    """Doi email khoi phuc cua chinh minh (can mat khau hien tai vi email nay dung de dat lai mat khau)."""
    _check_current_password(admin, body.current_password)
    admin.email = body.email
    _commit_email(db)
    return admin


# ---------------------------------------------------------------- Quen mat khau
@router.post("/forgot-password", response_model=MessageOut)
def forgot_password(body: ForgotPasswordIn, request: Request, background: BackgroundTasks,
                    db: Session = Depends(get_db)):
    """Luon tra ve cung 1 thong bao: khong tiet lo email co ton tai hay khong."""
    ip = client_ip(request)
    forgot_ip_limiter.check(ip, "Bạn đã gửi quá nhiều yêu cầu")
    ident = body.username.strip()
    if not forgot_email_limiter.hit(ident.lower()):
        return MessageOut(message=FORGOT_MESSAGE)

    # Tim theo ten dang nhap truoc; khong thay thi tim theo email khoi phuc
    admin = db.scalar(select(Admin).where(Admin.username == ident, Admin.is_active))
    if admin is None and _EMAIL_RE.match(ident):
        admin = db.scalar(select(Admin).where(func.lower(Admin.email) == ident.lower(), Admin.is_active))
    to = _reset_recipient(admin) if admin is not None else None
    if to is not None and body.email is not None and body.email != to:
        to = None   # gui kem email nhung khong khop -> im lang nhu khong tim thay
    if to is not None:
        now = _now()
        recent = db.scalars(select(AdminPasswordReset.created_at)
                            .where(AdminPasswordReset.admin_id == admin.id,
                                   AdminPasswordReset.created_at > now - timedelta(hours=1))
                            .order_by(AdminPasswordReset.created_at.desc())).all()
        if len(recent) < RESETS_PER_HOUR and (not recent or recent[0] < now - timedelta(seconds=RESEND_COOLDOWN)):
            # Chi link moi nhat dung duoc: vo hieu hoa cac link cu chua dung
            db.execute(update(AdminPasswordReset).where(AdminPasswordReset.admin_id == admin.id,
                                                        AdminPasswordReset.used_at.is_(None)).values(used_at=now))
            token, token_hash = new_reset_token()
            db.add(AdminPasswordReset(admin_id=admin.id, token_hash=token_hash, request_ip=ip,
                                      expires_at=now + timedelta(minutes=config.RESET_TOKEN_MINUTES)))
            db.commit()
            # Token nam trong fragment (#) -> khong bi gui len server/log khi mo link
            link = f"{config.FRONTEND_URL}/#reset-password={token}"
            background.add_task(mailer.send_password_reset, to,admin.full_name or admin.username, link)
    return MessageOut(message=FORGOT_MESSAGE)


def _valid_reset(db: Session, token: str, lock: bool = False) -> AdminPasswordReset:
    stmt = select(AdminPasswordReset).where(AdminPasswordReset.token_hash == hash_reset_token(token))
    reset = db.scalar(stmt.with_for_update() if lock else stmt)
    if reset is None or not reset.admin.is_active:
        raise HTTPException(400, "Liên kết đặt lại mật khẩu không hợp lệ. Hãy yêu cầu liên kết mới.")
    if reset.used_at is not None:
        raise HTTPException(410, "Liên kết này đã được sử dụng hoặc đã bị thay bằng liên kết mới hơn. Hãy yêu cầu liên kết mới.")
    if reset.expires_at <= _now():
        raise HTTPException(410, f"Liên kết đã hết hạn (chỉ có hiệu lực {config.RESET_TOKEN_MINUTES} phút). Hãy yêu cầu liên kết mới.")
    return reset


@router.post("/reset-password/verify", response_model=MessageOut)
def verify_reset_token(body: ResetTokenIn, request: Request, db: Session = Depends(get_db)):
    """Trang dat lai mat khau goi truoc de bao som link het han / da dung."""
    reset_ip_limiter.check(client_ip(request), "Bạn đã thử quá nhiều lần")
    _valid_reset(db, body.token)
    return MessageOut(message="Liên kết hợp lệ")


@router.post("/reset-password", response_model=MessageOut)
def reset_password(body: ResetPasswordIn, request: Request, db: Session = Depends(get_db)):
    reset_ip_limiter.check(client_ip(request), "Bạn đã thử quá nhiều lần")
    reset = _valid_reset(db, body.token, lock=True)
    admin = reset.admin
    if body.new_password != body.confirm_password:
        raise HTTPException(400, "Mật khẩu mới và xác nhận không khớp")
    if verify_password(body.new_password, admin.password_hash):
        raise HTTPException(400, "Mật khẩu mới phải khác mật khẩu cũ")
    check_new_password(body.new_password, admin.username)
    now = _now()
    set_password(admin, body.new_password)   # tang token_version -> moi phien dang nhap cu bi dang xuat
    db.execute(update(AdminPasswordReset).where(AdminPasswordReset.admin_id == admin.id,
                                                AdminPasswordReset.used_at.is_(None)).values(used_at=now))
    db.commit()
    login_fail_limiter.reset(f"{client_ip(request)}|{admin.username.lower()}")
    return MessageOut(message="Đặt lại mật khẩu thành công. Hãy đăng nhập bằng mật khẩu mới.")
