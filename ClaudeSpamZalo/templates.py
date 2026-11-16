"""Shared SMS/Zalo notice templates plus optional local custom templates.

Mẫu mặc định (có builtin_id) giờ sửa/xóa được: templates.json lưu thêm
  {"builtin_id": ..., "name", "text", "group"}  -> mẫu mặc định đã sửa
  {"builtin_id": ..., "deleted": true}          -> mẫu mặc định đã xóa
Mẫu tự tạo lưu như cũ (không có builtin_id)."""
import json
import sys
from pathlib import Path

import config as cfg

_ROOT = str(Path(__file__).resolve().parents[1])
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from shared_notice_templates import DEFAULT_NOTICE_TEMPLATES, NOTICE_GROUPS

GROUPS = NOTICE_GROUPS
DEFAULT_TEMPLATES = [dict(t) for t in DEFAULT_NOTICE_TEMPLATES]
LEGACY_DEFAULT_NAMES = {
    "Mẫu 3", "Mẫu 5", "Mẫu 6",
    "Nhắc thanh toán", "Sắp đến hạn", "Quá hạn", "Quá hạn kéo dài", "Thông báo cuối",
    "Cảm ơn đã thanh toán", "Quá hạn 1-10 ngày", "Quá hạn 11-20 ngày", "Quá hạn 21-30 ngày",
    "Quá hạn trên 30 ngày", "Hẹn ngày thanh toán", "Không liên lạc được", "Nhắc giữ cam kết",
    "Đã thanh toán một phần", "VPB - Thông báo đến hạn", "VPB - Cảnh báo quá hạn",
    "VPB - Quá hạn ảnh hưởng tín dụng", "VPB - Chưa ghi nhận thanh toán", "VPB - Thông báo cuối",
    "VPB - Nhắc trước hạn", "VPB - Quá hạn 1-10 ngày", "VPB - Vi phạm cam kết",
    "VPB - Không liên lạc được", "VPB - Thanh toán một phần", "VPB - Xác nhận đã thanh toán",
}


def _group(t: dict) -> str:
    g = t.get("group")
    return g if isinstance(g, str) and g in GROUPS else "notice"


def load() -> list[dict]:
    try:
        data = json.loads(cfg.TEMPLATES_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        data = []
    if not isinstance(data, list):
        data = []
    data = [t for t in data if isinstance(t, dict)]

    overrides = {t["builtin_id"]: t for t in data if isinstance(t.get("builtin_id"), str)}
    result = []
    for d in DEFAULT_TEMPLATES:
        o = overrides.get(d["builtin_id"])
        if o and o.get("deleted"):
            continue
        t = dict(d)
        if o and isinstance(o.get("name"), str) and "text" in o:
            t.update(name=o["name"], text=str(o["text"]), group=_group(o))
        result.append(t)

    result += [
        {"name": str(t["name"]), "text": str(t["text"]), "group": _group(t)}
        for t in data if isinstance(t.get("name"), str) and "text" in t
        and not t.get("builtin_id") and t["name"] not in LEGACY_DEFAULT_NAMES
    ]
    return result


def save(templates: list[dict]) -> None:
    cfg.TEMPLATES_FILE.parent.mkdir(parents=True, exist_ok=True)
    defaults = {d["builtin_id"]: d for d in DEFAULT_TEMPLATES}
    present = {t["builtin_id"] for t in templates if t.get("builtin_id") in defaults}
    out = []
    for t in templates:
        bid = t.get("builtin_id")
        if bid in defaults:
            d = defaults[bid]
            if (t["name"], t["text"], _group(t)) != (d["name"], d["text"], _group(d)):   # chỉ lưu mẫu đã sửa
                out.append({"builtin_id": bid, "name": t["name"], "text": t["text"], "group": _group(t)})
        else:
            out.append({k: v for k, v in t.items() if k != "builtin_id"})
    out += [{"builtin_id": bid, "deleted": True} for bid in defaults if bid not in present]
    cfg.TEMPLATES_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")


def restore_defaults(templates: list[dict]) -> list[dict]:
    """Đưa lại các mẫu mặc định (bản gốc) lên đầu, giữ nguyên mẫu tự tạo."""
    return [dict(d) for d in DEFAULT_TEMPLATES] + [t for t in templates if not t.get("builtin_id")]
