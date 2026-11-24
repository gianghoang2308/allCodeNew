"""Mẫu tin nhắn do người dùng tự tạo (không còn mẫu dựng sẵn).

File templates.json cũ có thể còn mục của mẫu mặc định trước đây (có builtin_id, deleted...):
các mục đó bị bỏ qua khi đọc và không được ghi lại."""
import json
import sys
from pathlib import Path

import config as cfg

_ROOT = str(Path(__file__).resolve().parents[1])
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from shared_notice_templates import NOTICE_GROUPS

GROUPS = NOTICE_GROUPS
DEFAULT_TEMPLATES: list[dict] = []   # không có mẫu dựng sẵn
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

    return [
        {"name": str(t["name"]), "text": str(t["text"]), "group": _group(t)}
        for t in data if isinstance(t.get("name"), str) and "text" in t
        and not any(t.get(k) for k in ("builtin_id", "deleted", "deleted_builtin")) and t["name"] not in LEGACY_DEFAULT_NAMES
    ]


def save(templates: list[dict]) -> None:
    cfg.TEMPLATES_FILE.parent.mkdir(parents=True, exist_ok=True)
    out = [{k: v for k, v in t.items() if k not in ("builtin_id", "deleted", "deleted_builtin")}
           for t in templates if not t.get("builtin_id")]
    cfg.TEMPLATES_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

