import csv
import io
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, joinedload

from .. import config
from ..database import get_db
from ..models import Admin, License, LicenseDevice, LicenseLog, User
from ..schemas import LicenseCreate, LicenseOut, LicenseUpdate, LogOut, ReasonIn, RenewIn
from ..security import generate_license_key, get_current_admin
from .users import create_user

router = APIRouter(prefix="/api/licenses", tags=["licenses"])
logs_router = APIRouter(prefix="/api/logs", tags=["logs"])

STATUS_LABEL = {"active": "Đang hoạt động", "locked": "Đang khóa", "revoked": "Đã thu hồi"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def duration_label(lic: License) -> str:
    """Nhan cot "Thoi han" (web + CSV): "N ngày" khi han van dung = ngay tao + goi N ngay; "Tự đặt" khi admin da
    doi han (sua ngay / gia han, ke ca key sua truoc khi co quy tac nay); "Vĩnh viễn" khi khong co han."""
    if lic.expires_at is None:
        return "Vĩnh viễn"
    if lic.duration_days and lic.created_at is not None:
        aware = lambda d: d if d.tzinfo else d.replace(tzinfo=timezone.utc)  # noqa: E731  (SQLite tra ve naive)
        expected = aware(lic.created_at) + timedelta(days=lic.duration_days)
        # lech vai giay giua gio may chu va gio DB luc tao key; admin sua tay (ke ca chi lech vai gio) -> "Tự đặt"
        if abs((aware(lic.expires_at) - expected).total_seconds()) < 600:
            return f"{lic.duration_days} ngày"
    return "Tự đặt"


def _out(lic: License) -> LicenseOut:
    out = LicenseOut.model_validate(lic)
    out.created_by_username = lic.created_by.username if lic.created_by else None
    out.duration_label = duration_label(lic)
    return out


def _not_expired():
    return or_(License.expires_at.is_(None), License.expires_at > _now())


def _single(lic: License) -> bool:
    """Key sms/email: 1 may co dinh, khong chuyen may."""
    return lic.product in config.SINGLE_MACHINE_PRODUCTS


def _query(search: str | None, plan: str | None, status: str | None, user_id: int | None,
           product: str | None = None):
    stmt = select(License).join(License.user)
    if product:
        stmt = stmt.where(License.product == product)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(
            License.license_key.ilike(like),
            User.full_name.ilike(like),
            User.email.ilike(like),
            User.phone.ilike(like),
            License.note.ilike(like),
            License.devices.any(or_(LicenseDevice.machine_id.ilike(like), LicenseDevice.device_name.ilike(like))),
        ))
    if plan:
        stmt = stmt.where(License.plan == plan)
    if user_id:
        stmt = stmt.where(License.user_id == user_id)
    if status == "active":
        stmt = stmt.where(License.status == "active", _not_expired())
    elif status == "unused":
        stmt = stmt.where(License.status == "active", _not_expired(), ~License.devices.any())
    elif status == "expired":
        stmt = stmt.where(License.status == "active", ~_not_expired())
    elif status in ("locked", "revoked"):
        stmt = stmt.where(License.status == status)
    return stmt


def _get(db: Session, license_id: int) -> License:
    lic = db.get(License, license_id)
    if lic is None:
        raise HTTPException(404, "Không tìm thấy key")
    return lic


def _commit(db: Session) -> None:
    """Loi tu trigger/CHECK trong DB (vd mo lai key da thu hoi) -> HTTP 400 kem thong bao."""
    try:
        db.commit()
    except DBAPIError as e:
        db.rollback()
        diag = getattr(e.orig, "diag", None)
        raise HTTPException(400, getattr(diag, "message_primary", None) or str(e.orig))


def _save(db: Session, lic: License) -> LicenseOut:
    _commit(db)
    db.refresh(lic)
    return _out(lic)


def _log(db: Session, lic: License, event: str, message: str, machine_id: str | None = None) -> None:
    db.add(LicenseLog(license_id=lic.id, user_id=lic.user_id, license_key=lic.license_key,
                      machine_id=machine_id, event=event, success=True, message=message))


@router.get("/plans")
def plans(_: Admin = Depends(get_current_admin)):
    return [{"name": k, "max_accounts": v} for k, v in config.PLANS.items()]


@router.get("/stats")
def stats(product: str | None = None, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    """Tat ca so lieu trong 1 cau SQL (COUNT ... FILTER): DB o xa (Supabase Singapore) thi moi cau them 1 vong mang,
    truoc day 16 cau chay noi tiep lam the "Quan ly Key" tai rat cham."""
    scope = [License.product == product] if product else []

    def count(*where):
        conds = [*scope, *where]
        return func.count().filter(and_(*conds)) if conds else func.count()

    cols = {
        "total": count(),
        "active": count(License.status == "active", _not_expired()),
        "unused": count(License.status == "active", _not_expired(), ~License.devices.any()),
        "expired": count(License.status == "active", ~_not_expired()),
        "locked": count(License.status == "locked"),
        "revoked": count(License.status == "revoked"),
        "devices": select(func.count()).select_from(LicenseDevice).join(License).where(*scope).scalar_subquery(),
        "users": select(func.count()).select_from(User).scalar_subquery(),
        **{f"plan_{p}": count(License.plan == p) for p in config.PLANS},
        **{f"product_{p}": func.count().filter(License.product == p) for p in config.PRODUCTS},   # khong theo scope
    }
    row = db.execute(select(*(c.label(k) for k, c in cols.items())).select_from(License)).one()._mapping
    out = {k: row[k] for k in ("total", "active", "unused", "expired", "locked", "revoked", "devices", "users")}
    out["by_plan"] = {p: row[f"plan_{p}"] for p in config.PLANS}
    out["by_product"] = {p: row[f"product_{p}"] for p in config.PRODUCTS}
    return out


@router.get("", response_model=list[LicenseOut])
def list_licenses(search: str | None = None, plan: str | None = None, status: str | None = None,
                  user_id: int | None = None, product: str | None = None,
                  db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    # joinedload: lay luon danh sach may trong cung 1 cau SQL (mac dinh selectin = them 1 vong goi DB)
    stmt = _query(search, plan, status, user_id, product).options(joinedload(License.devices))
    rows = db.scalars(stmt.order_by(License.id.desc())).unique().all()
    return [_out(r) for r in rows]


@router.get("/export")
def export_csv(search: str | None = None, plan: str | None = None, status: str | None = None,
               user_id: int | None = None, product: str | None = None,
               db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    rows = db.scalars(_query(search, plan, status, user_id, product).order_by(License.id.desc())).unique().all()
    fmt = lambda d: d.astimezone().strftime("%d/%m/%Y %H:%M") if d else ""  # noqa: E731
    buf = io.StringIO()
    buf.write("﻿")  # BOM de Excel doc dung tieng Viet
    w = csv.writer(buf)
    w.writerow(["Key", "Sản phẩm", "Gói", "Số TK", "Khách hàng", "Email", "SĐT", "Trạng thái", "Thời hạn", "Hết hạn",
                "Số máy", "Machine ID", "Kích hoạt lúc", "Người tạo", "Ngày tạo", "Ghi chú"])
    for r in rows:
        single = _single(r)
        w.writerow([r.license_key, config.PRODUCTS.get(r.product, r.product),
                    "1 máy cố định" if single else r.plan, "" if single else r.max_accounts, r.user.full_name, r.user.email or "", r.user.phone or "",
                    STATUS_LABEL.get(r.status, r.status),
                    duration_label(r),
                    fmt(r.expires_at) or "Vĩnh viễn", f"{len(r.devices)}/{r.max_devices}",
                    " ; ".join(d.machine_id for d in r.devices), fmt(r.activated_at),
                    r.created_by.username if r.created_by else "", fmt(r.created_at), r.note or ""])
    filename = f"licenses_{datetime.now():%Y%m%d_%H%M%S}.csv"
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.post("", response_model=list[LicenseOut], status_code=201)
def create_licenses(body: LicenseCreate, db: Session = Depends(get_db), me: Admin = Depends(get_current_admin)):
    if body.new_user:
        user = create_user(db, body.new_user, me)
    elif body.user_id:
        user = db.get(User, body.user_id)
        if user is None:
            raise HTTPException(404, "Không tìm thấy khách hàng")
    else:
        raise HTTPException(400, "Chọn khách hàng hoặc nhập khách hàng mới")
    if user.status == "blocked":
        raise HTTPException(400, "Khách hàng đang bị khóa, không thể cấp key mới")
    duration_days = body.duration_days
    if body.product in config.SINGLE_MACHINE_PRODUCTS:
        # sms/email: 1 goi duy nhat, 1 may co dinh (max_accounts khong dung, dat 1 cho qua CHECK > 0)
        plan, max_accounts, max_devices = config.SINGLE_MACHINE_PLAN, 1, 1
    elif body.plan in config.ZALO_PLANS:
        # goi moi: thoi han va so tai khoan di theo goi; vinh vien thi admin tu nhap so tai khoan
        duration_days, max_accounts = config.ZALO_PLANS[body.plan]
        if max_accounts is None:
            if not body.max_accounts:
                raise HTTPException(400, "Nhập số tài khoản Zalo cho gói vĩnh viễn")
            max_accounts = body.max_accounts
        plan, max_devices = body.plan, config.MAX_MACHINES_PER_KEY
    elif body.plan:
        plan, max_accounts, max_devices = body.plan, config.PLANS[body.plan], config.MAX_MACHINES_PER_KEY
    else:
        raise HTTPException(400, "Chọn gói cho key Zalo")
    created = []
    for _ in range(body.quantity):
        key = generate_license_key()
        while db.scalar(select(License.id).where(License.license_key == key)):
            key = generate_license_key()
        # han = luc tao + duration_days (trigger Supabase cung tinh y vay khi expires_at con trong; dat san o day de
        # moi DB - ca SQLite khi test - cho cung ket qua)
        # 1 dong ho cho ca ngay tao lan han (duration_label so sanh 2 gia tri nay)
        made_at = _now()
        expires = made_at + timedelta(days=duration_days) if duration_days else None
        lic = License(license_key=key, user_id=user.id, product=body.product, plan=plan, max_accounts=max_accounts,
                      max_devices=max_devices, duration_days=duration_days, expires_at=expires, created_at=made_at,
                      note=body.note, created_by_id=me.id)
        db.add(lic)
        created.append(lic)
    _commit(db)
    for lic in created:
        db.refresh(lic)
    return [_out(c) for c in created]


@router.patch("/{license_id}", response_model=LicenseOut)
def update_license(license_id: int, body: LicenseUpdate, db: Session = Depends(get_db),
                   _: Admin = Depends(get_current_admin)):
    lic = _get(db, license_id)
    if body.plan is not None and body.plan != lic.plan:
        if _single(lic):
            raise HTTPException(400, f"Key {config.PRODUCTS[lic.product]} không có gói để đổi")
        if body.plan == "lifetime" and not body.max_accounts:
            raise HTTPException(400, "Nhập số tài khoản Zalo cho gói vĩnh viễn")
        lic.plan = body.plan
        # doi goi chi doi so tai khoan; han dung admin tu sua (o "Hết hạn") de khong mat ngay khach da tra
        lic.max_accounts = config.PLANS[body.plan] or body.max_accounts
    if body.max_accounts is not None and lic.plan == "lifetime":
        lic.max_accounts = body.max_accounts
    if body.user_id is not None and body.user_id != lic.user_id:
        if db.get(User, body.user_id) is None:
            raise HTTPException(404, "Không tìm thấy khách hàng")
        lic.user_id = body.user_id
    if body.note is not None:
        lic.note = body.note
    if body.clear_expiry:
        lic.expires_at = None
        lic.duration_days = None
    elif body.expires_at is not None:
        lic.expires_at = body.expires_at   # giu duration_days (goi da ban); nhan "Tự đặt" do duration_label tinh
    return _save(db, lic)


@router.post("/{license_id}/lock", response_model=LicenseOut)
def lock(license_id: int, body: ReasonIn, db: Session = Depends(get_db), me: Admin = Depends(get_current_admin)):
    lic = _get(db, license_id)
    if lic.status != "active":
        raise HTTPException(400, f"Chỉ khóa được key đang hoạt động (key đang: {STATUS_LABEL[lic.status]})")
    lic.status = "locked"
    lic.lock_reason = (body.reason or "").strip() or f"Khóa bởi {me.username}"
    return _save(db, lic)


@router.post("/{license_id}/unlock", response_model=LicenseOut)
def unlock(license_id: int, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    lic = _get(db, license_id)
    if lic.status != "locked":
        raise HTTPException(400, "Key không ở trạng thái khóa")
    lic.status = "active"
    return _save(db, lic)


@router.post("/{license_id}/revoke", response_model=LicenseOut)
def revoke(license_id: int, body: ReasonIn, db: Session = Depends(get_db), me: Admin = Depends(get_current_admin)):
    """Thu hoi vinh vien: trigger go het may, khong mo lai duoc."""
    lic = _get(db, license_id)
    if lic.status == "revoked":
        raise HTTPException(400, "Key đã bị thu hồi")
    lic.status = "revoked"
    lic.revoke_reason = (body.reason or "").strip() or f"Thu hồi bởi {me.username}"
    return _save(db, lic)


@router.post("/{license_id}/renew", response_model=LicenseOut)
def renew(license_id: int, body: RenewIn, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    """Gia han: cong them so ngay tu han cu (hoac tu hom nay neu da het han)."""
    lic = _get(db, license_id)
    if lic.status == "revoked":
        raise HTTPException(400, "Key đã bị thu hồi, không gia hạn được")
    if lic.expires_at is None:
        raise HTTPException(400, "Key vĩnh viễn, không cần gia hạn")
    lic.expires_at = max(lic.expires_at, _now()) + timedelta(days=body.days)
    return _save(db, lic)


@router.delete("/{license_id}/devices/{device_id}", response_model=LicenseOut)
def remove_device(license_id: int, device_id: int, db: Session = Depends(get_db), me: Admin = Depends(get_current_admin)):
    """Go 1 may (khach mat may / cai lai Win, khong dang xuat duoc) -> nha slot.
    Key sms/email: moi admin deu go duoc, go luon gan may de key kich hoat duoc tren may moi."""
    lic = _get(db, license_id)
    device = next((d for d in lic.devices if d.id == device_id), None)
    if device is None:
        raise HTTPException(404, "Không tìm thấy máy")
    lic.devices.remove(device)
    if _single(lic):
        lic.bound_machine_id = lic.bound_at = None
    _log(db, lic, "deactivate", f"Admin {me.username} gỡ máy {device.device_name or ''}".strip(), device.machine_id)
    return _save(db, lic)


@router.post("/{license_id}/unbind", response_model=LicenseOut)
def unbind_machine(license_id: int, db: Session = Depends(get_db), me: Admin = Depends(get_current_admin)):
    """Admin go gan may cua key sms/email (ke ca khi may da bi go khoi danh sach)."""
    lic = _get(db, license_id)
    if not _single(lic):
        raise HTTPException(400, "Chỉ áp dụng cho key SMS/Email")
    old = lic.bound_machine_id
    if old is None and not lic.devices:
        raise HTTPException(400, "Key chưa gắn với máy nào")
    lic.devices.clear()
    lic.bound_machine_id = lic.bound_at = None
    _log(db, lic, "deactivate", f"Admin {me.username} gỡ gắn máy, key kích hoạt lại được trên máy mới", old)
    return _save(db, lic)


@router.post("/{license_id}/reset-devices", response_model=LicenseOut)
def reset_devices(license_id: int, db: Session = Depends(get_db), me: Admin = Depends(get_current_admin)):
    """Go tat ca may de khach kich hoat lai tren may khac."""
    lic = _get(db, license_id)
    n = len(lic.devices)
    lic.devices.clear()
    if _single(lic):
        lic.bound_machine_id = lic.bound_at = None
    _log(db, lic, "deactivate", f"Admin {me.username} gỡ tất cả {n} máy")
    return _save(db, lic)


@router.get("/{license_id}/logs", response_model=list[LogOut])
def license_logs(license_id: int, limit: int = Query(200, ge=1, le=1000), db: Session = Depends(get_db),
                 _: Admin = Depends(get_current_admin)):
    lic = _get(db, license_id)
    return db.scalars(select(LicenseLog).where(or_(LicenseLog.license_id == lic.id,
                                                   LicenseLog.license_key == lic.license_key))
                      .order_by(LicenseLog.id.desc()).limit(min(limit, 1000))).all()


@router.delete("/{license_id}")
def delete_license(license_id: int, db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    """Xoa han key (lich su van giu, license_id trong log thanh NULL)."""
    db.delete(_get(db, license_id))
    _commit(db)
    return {"ok": True}


def _logs_with_product(stmt, db: Session) -> list[LogOut]:
    out = []
    for log, product in db.execute(stmt).all():
        item = LogOut.model_validate(log)
        item.product = product
        out.append(item)
    return out


@logs_router.get("", response_model=list[LogOut])
def all_logs(search: str | None = None, event: str | None = None, success: bool | None = None,
             product: str | None = None, limit: int = Query(300, ge=1, le=1000),
             db: Session = Depends(get_db), _: Admin = Depends(get_current_admin)):
    stmt = select(LicenseLog, License.product).outerjoin(License, License.id == LicenseLog.license_id)
    if product:
        stmt = stmt.where(License.product == product)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(LicenseLog.license_key.ilike(like), LicenseLog.machine_id.ilike(like),
                              LicenseLog.message.ilike(like)))
    if event:
        stmt = stmt.where(LicenseLog.event == event)
    if success is not None:
        stmt = stmt.where(LicenseLog.success == success)
    return _logs_with_product(stmt.order_by(LicenseLog.id.desc()).limit(min(limit, 1000)), db)
