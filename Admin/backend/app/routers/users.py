"""Quan ly khach hang (bang users) - moi key thuoc 1 khach."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Admin, License, User
from ..schemas import UserCreate, UserOut, UserUpdate
from ..security import get_current_admin

router = APIRouter(prefix="/api/users", tags=["users"])


def _counts(db: Session, user_ids: list[int]) -> dict[int, tuple[int, int]]:
    if not user_ids:
        return {}
    rows = db.execute(
        select(License.user_id, func.count(), func.count().filter(License.status == "active"))
        .where(License.user_id.in_(user_ids)).group_by(License.user_id)).all()
    return {uid: (total, active) for uid, total, active in rows}


def _out(user: User, counts: dict[int, tuple[int, int]]) -> UserOut:
    out = UserOut.model_validate(user)
    out.license_count, out.active_license_count = counts.get(user.id, (0, 0))
    return out


def _get(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "Không tìm thấy khách hàng")
    return user


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(400, f"Dữ liệu không hợp lệ: {e.orig}")


def create_user(db: Session, body: UserCreate, me: Admin) -> User:
    """Tên, email, SĐT được phép trùng với khách khác (1 người mua nhiều lần / nhiều người dùng chung email)."""
    user = User(full_name=body.full_name.strip(), email=body.email, phone=body.phone, note=body.note,
                created_by_id=me.id)
    db.add(user)
    db.flush()
    return user


@router.get("", response_model=list[UserOut])
def list_users(search: str | None = None, status: str | None = None,
               db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    # Dem key cua tung khach ngay trong cung 1 cau SQL (truoc day them 1 cau rieng = them 1 vong goi DB)
    agg = (select(License.user_id, func.count().label("total"),
                  func.count().filter(License.status == "active").label("active"))
           .group_by(License.user_id).subquery())
    stmt = select(User, agg.c.total, agg.c.active).outerjoin(agg, agg.c.user_id == User.id)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(User.full_name.ilike(like), User.email.ilike(like), User.phone.ilike(like)))
    if status:
        stmt = stmt.where(User.status == status)
    rows = db.execute(stmt.order_by(User.id.desc())).all()
    return [_out(u, {u.id: (total or 0, active or 0)}) for u, total, active in rows]


@router.post("", response_model=UserOut, status_code=201)
def create(body: UserCreate, db: Session = Depends(get_db), me: Admin = Depends(get_current_admin)):
    user = create_user(db, body, me)
    _commit(db)
    return _out(user, {})


@router.patch("/{user_id}", response_model=UserOut)
def update(user_id: int, body: UserUpdate, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    user = _get(db, user_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        if field in ("full_name", "status") and value is None:
            continue
        setattr(user, field, value.strip() if field == "full_name" else value)
    _commit(db)
    db.refresh(user)
    return _out(user, _counts(db, [user.id]))


@router.delete("/{user_id}")
def delete(user_id: int, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    user = _get(db, user_id)
    if db.scalar(select(func.count()).select_from(License).where(License.user_id == user.id)):
        raise HTTPException(409, "Khách hàng đang có key — hãy xóa hoặc chuyển key sang khách khác trước")
    db.delete(user)
    db.commit()
    return {"ok": True}
