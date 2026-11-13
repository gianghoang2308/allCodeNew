from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Admin
from ..schemas import AdminCreate, AdminOut, AdminUpdate
from ..security import check_new_password, require_superadmin, set_password

router = APIRouter(prefix="/api/admins", tags=["admins"])


def _active_superadmins(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(Admin).where(Admin.is_superadmin, Admin.is_active))


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        if "ux_admins_email" in str(e.orig):
            raise HTTPException(409, "Email này đã được dùng cho tài khoản Admin khác")
        raise


@router.get("", response_model=list[AdminOut])
def list_admins(db: Session = Depends(get_db), _: Admin = Depends(require_superadmin)):
    return db.scalars(select(Admin).order_by(Admin.id)).all()


@router.post("", response_model=AdminOut, status_code=201)
def create_admin(body: AdminCreate, db: Session = Depends(get_db), me: Admin = Depends(require_superadmin)):
    if db.scalar(select(Admin).where(Admin.username == body.username)):
        raise HTTPException(409, "Tên đăng nhập đã tồn tại")
    check_new_password(body.password, body.username)
    admin = Admin(
        username=body.username,
        email=body.email,
        full_name=body.full_name,
        is_superadmin=body.is_superadmin,
        created_by_id=me.id,
    )
    set_password(admin, body.password)
    db.add(admin)
    _commit(db)
    db.refresh(admin)
    return admin


@router.patch("/{admin_id}", response_model=AdminOut)
def update_admin(admin_id: int, body: AdminUpdate, db: Session = Depends(get_db), me: Admin = Depends(require_superadmin)):
    admin = db.get(Admin, admin_id)
    if admin is None:
        raise HTTPException(404, "Không tìm thấy admin")
    if admin.id == me.id and (body.is_active is False or body.is_superadmin is False):
        raise HTTPException(400, "Không thể tự khóa hoặc tự hạ quyền chính mình")
    if admin.id == me.id and body.password:
        raise HTTPException(400, "Đổi mật khẩu của chính mình tại mục Đổi mật khẩu")
    losing_super = (body.is_superadmin is False or body.is_active is False) and admin.is_superadmin and admin.is_active
    if losing_super and _active_superadmins(db) <= 1:
        raise HTTPException(400, "Phải còn ít nhất 1 Super Admin đang hoạt động")
    fields = body.model_dump(exclude_unset=True)
    if "full_name" in fields:
        admin.full_name = body.full_name
    if "email" in fields:
        if body.email is None:
            raise HTTPException(400, "Email khôi phục là bắt buộc (dùng cho Quên mật khẩu) — chỉ có thể đổi sang email khác")
        admin.email = body.email
    if body.is_superadmin is not None:
        admin.is_superadmin = body.is_superadmin
    if body.is_active is not None:
        admin.is_active = body.is_active
    if body.password:
        check_new_password(body.password, admin.username)
        set_password(admin, body.password)   # admin do bi dang xuat khoi moi phien
    _commit(db)
    db.refresh(admin)
    return admin


@router.delete("/{admin_id}")
def delete_admin(admin_id: int, db: Session = Depends(get_db), me: Admin = Depends(require_superadmin)):
    admin = db.get(Admin, admin_id)
    if admin is None:
        raise HTTPException(404, "Không tìm thấy admin")
    if admin.id == me.id:
        raise HTTPException(400, "Không thể tự xóa chính mình")
    if admin.is_superadmin and admin.is_active and _active_superadmins(db) <= 1:
        raise HTTPException(400, "Phải còn ít nhất 1 Super Admin đang hoạt động")
    db.delete(admin)
    db.commit()
    return {"ok": True}
