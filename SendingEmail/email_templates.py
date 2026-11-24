"""Mẫu email (tiêu đề + nội dung chữ thường) và chuyển nội dung sang HTML Times New Roman 12pt.

Biến trong mẫu viết dạng {tên cột Excel}, ví dụ {hoten} {mahd} {sotien} {han} {Địa chỉ}.
Mẫu lưu ở %APPDATA%/SpamEmail/email_templates.json, riêng cho tool Email.
"""
import html
import json
import os
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from email_notice_templates import EMAIL_GROUPS

APP_DATA_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "SpamEmail"
TEMPLATES_FILE = APP_DATA_DIR / "email_templates.json"

FONT_STYLE = "font-family:'Times New Roman',Times,serif; font-size:12pt; line-height:1.5; color:#000000;"

# {bất kỳ tên cột Excel nào}
PLACEHOLDER_RE = re.compile(r"\{([^{}\n]+)\}")

# Trường chuẩn -> các tên cột Excel chấp nhận (viết thường)
FIELD_ALIASES = {
    "email": ["email", "t24_email", "e-mail", "thư điện tử", "địa chỉ email"],
    "hoten": ["hoten", "ten", "tên khách", "họ tên", "họ tên khách hàng", "họ và tên", "tên khách hàng", "khách hàng", "tên"],
    "mahd": ["mahd", "hd", "thông tin khoản vay", "số khoản vay", "mã hợp đồng", "mã hđ", "số hợp đồng", "hợp đồng"],
    "han": ["han", "hanthanhtoan", "hạn thanh toán", "hạn", "ngày đến hạn", "ngày thanh toán", "hạn tt"],
    "sotien": ["sotien", "min", "od", "số tiền", "số tiền thanh toán", "số tiền thanh toán tối thiểu", "số tiền cần thanh toán", "tiền"],
    "noidung": ["noidung", "nội dung", "ghi chú"],
    "songay": ["songay", "dpd", "dpd ld", "dpd_ld", "số ngày quá hạn", "số ngày quá hạ", "so ngay qua han", "số ngày"],
    "sdt": ["sdt", "t24_mobile", "mobile", "sđt", "số điện thoại", "điện thoại", "phone"],
    "tongduno": ["tongduno", "dn", "tổng tiền quá hạn", "tong tien qua han", "tổng dư nợ", "tong du no", "dư nợ", "du no", "total debt", "outstanding balance"],
    "makh": ["makh", "mã khách hàng", "ma khach hang", "mã kh", "cif"],
    "lh": ["lh", "sđt liên hệ", "sdt liên hệ", "sdt lien he", "số điện thoại liên hệ", "số điện thoại người nộp tiền"],
}
# SĐT người nộp tiền liên hệ (biến {lh}): mặc định khi file Excel không có cột SĐT liên hệ
DEFAULT_CONTACT_PHONE = "0964.598.194"
PLACEHOLDER_LABELS = {"hoten": "Tên khách", "mahd": "Số hợp đồng", "han": "Hạn thanh toán",
                      "sotien": "Số tiền thanh toán tối thiểu", "songay": "Số ngày quá hạn", "email": "Email",
                      "sdt": "Số điện thoại", "noidung": "Nội dung (Excel)", "tongduno": "Tổng tiền quá hạn",
                      "makh": "Mã khách hàng", "lh": "SĐT liên hệ"}
SAMPLE_VALUES = {"hoten": "Nguyễn Văn A", "mahd": "HD000123", "han": "20/11/2026",
                 "sotien": "2.000.000", "email": "khachhang@example.com", "noidung": "Ghi chú mẫu",
                 "songay": "15", "sdt": "0901234567", "tongduno": "10.000.000",
                 "makh": "KH000123", "lh": DEFAULT_CONTACT_PHONE}
# Cột chỉ để quản lý, không thành biến/nút chèn
STT_COLUMNS = {"stt", "tt", "số thứ tự", "so thu tu"}
IGNORED_COLUMNS = STT_COLUMNS | {"trạng thái", "trangthai"}
# Tiêu đề khi ô Nội dung là email riêng (không phải tên mẫu)
CUSTOM_SUBJECT = "Thông báo thanh toán hợp đồng {mahd}"
# Thứ tự cột chuẩn khi xuất Excel
EXPORT_HEADER = ["STT", "Họ và tên", "Mã hợp đồng", "Số ngày quá hạn", "Số tiền thanh toán tối thiểu", "Tổng tiền quá hạn", "Số điện thoại",
                 "Email", "Hạn thanh toán", "Nội dung", "Trạng thái"]
DEFAULT_CHIPS = [(k, v) for k, v in PLACEHOLDER_LABELS.items()]

# Tên các mẫu có sẵn ở bản cũ (từng được lưu vào file mẫu): bỏ qua khi đọc
_LEGACY_DEFAULT_NAMES = {
    "Nhắc trước hạn", "Đến hạn thanh toán", "Quá hạn (lần 1)", "Quá hạn kéo dài", "Thông báo cuối",
    "Quá hạn 1-10 ngày", "Quá hạn 11-20 ngày", "Quá hạn 21-30 ngày", "Quá hạn trên 30 ngày",
    "Hẹn ngày thanh toán", "Không liên lạc được", "Nhắc giữ cam kết", "Đã thanh toán một phần",
    "VPB - Thông báo đến hạn", "VPB - Cảnh báo quá hạn", "VPB - Quá hạn ảnh hưởng tín dụng",
    "VPB - Chưa ghi nhận thanh toán", "VPB - Thông báo cuối", "VPB - Nhắc trước hạn", "VPB - Quá hạn 1-10 ngày",
    "VPB - Vi phạm cam kết", "VPB - Không liên lạc được", "VPB - Thanh toán một phần",
}
# Mẫu cảm ơn đã thanh toán đã bỏ: xóa luôn khỏi file mẫu đã lưu của khách khi đọc
REMOVED_TEMPLATES = {"Cảm ơn đã thanh toán", "VPB - Xác nhận đã thanh toán"}
LEGACY_DEFAULT_NAMES = _LEGACY_DEFAULT_NAMES | REMOVED_TEMPLATES
GROUPS = EMAIL_GROUPS
# Không còn mẫu có sẵn: người dùng tự thêm mẫu
DEFAULT_TEMPLATES: list[dict] = []


def norm(value) -> str:
    return " ".join(str(value or "").lower().split())


def field_for(name: str) -> str | None:
    """Tên biến -> trường chuẩn (hoten, mahd...) nếu là tên ngắn hoặc tên cột quen thuộc."""
    n = norm(name)
    if n in FIELD_ALIASES:
        return n
    return next((f for f, names in FIELD_ALIASES.items() if n in names), None)


def days_overdue(songay: str, han: str, today: date | None = None) -> int | None:
    """Số ngày quá hạn: lấy cột songay; không có thì (hôm nay - hạn thanh toán). None nếu không tính được."""
    m = re.fullmatch(r"\s*(-?\d+)(?:[.,]0+)?\s*", str(songay or ""))
    if m:
        return int(m.group(1))
    text = str(han or "").strip()
    due = None
    if re.fullmatch(r"\d{5}(?:\.0+)?", text):   # số serial ngày của Excel
        due = date(1899, 12, 30) + timedelta(days=int(float(text)))
    else:
        for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y"):
            try:
                due = datetime.strptime(text[:10], fmt).date()
                break
            except ValueError:
                pass
    return None if due is None else ((today or date.today()) - due).days


def derive_due(songay: str) -> str:
    """File không có cột hạn thanh toán: suy ra từ số ngày quá hạn (hôm nay - số ngày), dd/mm/yyyy."""
    days = days_overdue(songay, "")
    return "" if days is None else (date.today() - timedelta(days=days)).strftime("%d/%m/%Y")


def template_for_days(days: int | None, templates: list[dict]) -> dict | None:
    """Tự chọn mẫu theo số ngày quá hạn: mẫu đầu tiên (do người dùng tạo) thuộc nhóm tương ứng; không có thì None."""
    if days is None:
        return None
    group = "notice" if days <= 10 else "request" if days <= 30 else "warning"
    return next((t for t in templates if t.get("group") == group), None)


def find_template(name: str, templates: list[dict]) -> dict | None:
    n = norm(name)
    return next((t for t in templates if norm(t.get("name")) == n), None) if n else None


def sample_value(name: str) -> str | None:
    field = field_for(name)
    return SAMPLE_VALUES[field] if field else None


def format_cell(value) -> str:
    """Ngày -> dd/mm/yyyy, số -> 2.000.000, số nguyên dạng 12.0 -> 12."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (int, float)):
        return str(int(value)) if float(value).is_integer() else str(value)
    text = str(value).strip()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:[ T]00:00:00)?$", text)
    return f"{m.group(3)}/{m.group(2)}/{m.group(1)}" if m else text


def format_money(text: str) -> str:
    """"2500000" / "2500000.0" -> "2.500.000". Ô đã có chữ/định dạng sẵn thì giữ nguyên."""
    t = text.strip()   # 528.97 -> 529; ô đã định dạng sẵn (2.000.000) giữ nguyên
    # Không nhận ".000": "500.000" là ô chữ đã định dạng (500 nghìn), không phải số thập phân 500.0
    if re.fullmatch(r"\d+(\.\d{1,2}|\.\d{4,})?", t):
        return f"{round(float(t)):,}".replace(",", ".")
    return text


def legacy_braces(text: str) -> str:
    """Mẫu cũ dùng {{hoten}} -> {hoten}."""
    return re.sub(r"\{\{\s*([^{}\n]+?)\s*\}\}", r"{\1}", text or "")


def fill(text: str, resolve) -> str:
    """Thay {tên} bằng resolve(tên); resolve trả None (không có cột) thì giữ nguyên {tên}."""
    def sub(m):
        val = resolve(m.group(1))
        return m.group(0) if val is None else val
    return PLACEHOLDER_RE.sub(sub, legacy_braces(text))


def unresolved(text: str, resolve) -> list[str]:
    return [m.group(0) for m in PLACEHOLDER_RE.finditer(legacy_braces(text)) if resolve(m.group(1)) is None]


def missing_values(text: str, resolve) -> list[str]:
    return list(dict.fromkeys(
        m.group(0) for m in PLACEHOLDER_RE.finditer(legacy_braces(text))
        if not str(resolve(m.group(1)) or "").strip()
    ))


def text_to_html(text: str) -> str:
    """Nội dung chữ thường -> HTML: dòng trống tách đoạn, xuống dòng giữ nguyên; Times New Roman 12pt."""
    paragraphs = [p for p in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()) if p.strip()]
    body = "\n".join(
        f'<p style="margin:0 0 12pt 0;">{html.escape(p.strip()).replace(chr(10), "<br>")}</p>' for p in paragraphs
    )
    return (f'<!DOCTYPE html><html lang="vi"><head><meta charset="UTF-8"></head>'
            f'<body style="margin:0; padding:16px; background:#ffffff;">'
            f'<div style="{FONT_STYLE}">{body}</div></body></html>')


def render_html(tpl: dict, resolve) -> str:
    """Mẫu thường -> HTML Times New Roman 12pt. Mẫu HTML cũ (html=True) -> thay biến, escape giá trị."""
    if tpl.get("html"):
        return fill(tpl["text"], lambda n: None if resolve(n) is None else html.escape(resolve(n), quote=True))
    return text_to_html(fill(tpl["text"], resolve))


def render_plain(tpl: dict, resolve) -> str:
    text = fill(tpl["text"], resolve)
    if tpl.get("html"):
        text = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(head|style|script)\b.*?</\1>", "", text)))
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    return text


def _from_legacy(item: dict) -> dict:
    """{name, subject, body(HTML, {{biến}})} -> {name, subject, text, html}."""
    body = re.sub(r"^\s*```(?:html)?\s*|\s*```\s*$", "", item.get("body", ""))
    return {"name": item["name"], "subject": legacy_braces(item.get("subject", "")),
            "text": legacy_braces(body), "html": bool(re.search(r"<\w+[^>]*>", body))}


def load() -> list[dict]:
    """Chỉ trả về các mẫu người dùng tự tạo; bỏ mẫu có sẵn / dấu xóa mẫu có sẵn của bản cũ."""
    try:
        data = json.loads(TEMPLATES_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    custom = []
    for item in data:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) \
                or item["name"] in LEGACY_DEFAULT_NAMES or item.get("builtin_id") or "deleted_builtin" in item:
            continue
        if "text" in item:
            custom.append({"name": item["name"], "subject": str(item.get("subject", "")),
                           "text": str(item["text"]), "html": bool(item.get("html")),
                           "group": item.get("group") if isinstance(item.get("group"), str)
                           and item["group"] in GROUPS else "notice"})
        elif "body" in item:
            custom.append({**_from_legacy(item), "group": "notice"})
    return custom


def save(templates: list[dict]) -> None:
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = TEMPLATES_FILE.with_suffix(".tmp")
    custom = [{k: v for k, v in t.items() if k != "builtin_id"} for t in templates if not t.get("builtin_id")]
    tmp.write_text(json.dumps(custom, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, TEMPLATES_FILE)
