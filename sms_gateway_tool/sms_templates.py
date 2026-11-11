"""Mẫu tin nhắn SMS: lưu/đọc, điền biến {tên cột Excel}, đếm số tin, bỏ dấu tiếng Việt.

Mẫu lưu ở ~/SMSExcelKDEConnect/sms_templates.json, riêng cho tool SMS.
"""
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

APP_DIR = Path.home() / "SMSExcelKDEConnect"
TEMPLATES_FILE = APP_DIR / "sms_templates.json"
_ROOT = str(Path(__file__).resolve().parents[1])
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from shared_notice_templates import NOTICE_GROUPS

PLACEHOLDER_RE = re.compile(r"\{([^{}\n]+)\}")
PLACEHOLDER_HINT = "Gõ {tên cột Excel} để điền thông tin khách, ví dụ {hoten} {mahd} {sotien} {han}"

# Biến chuẩn -> khóa trong dòng dữ liệu + các tên cột Excel chấp nhận (viết thường)
FIELD_ALIASES = {
    "hoten": ["hoten", "tên khách", "ten khach", "họ tên khách hàng", "ho ten khach hang", "họ tên", "ho ten", "họ và tên", "ho va ten",
              "tên người nhận", "ten nguoi nhan", "tên khách hàng", "khách hàng", "name"],
    "sdt": ["sdt", "t24_mobile", "mobile", "sđt", "số điện thoại", "so dien thoai", "phone", "phone number", "điện thoại"],
    "mahd": ["mahd", "thông tin khoản vay", "thong tin khoan vay", "số khoản vay", "mã hợp đồng", "ma hop dong", "mã hồ sơ", "ma ho so", "mã hđ", "số hợp đồng", "case id"],
    "han": ["han", "hanthanhtoan", "hạn thanh toán", "han thanh toan", "hạn tt", "hạn", "ngày đến hạn", "due date"],
    "sotien": ["sotien", "od", "số tiền", "so tien", "số tiền thanh toán", "so tien thanh toan", "số tiền thanh toán tối thiểu", "so tien thanh toan toi thieu", "số tiền cần thanh toán", "amount"],
    "songay": ["songay", "dpd ld", "dpd_ld", "số ngày quá hạn", "so ngay qua han", "số ngày quá hạ", "so ngay qua ha", "số ngày", "dpd"],
    "tongduno": ["tongduno", "tổng tiền quá hạn", "tong tien qua han", "tổng dư nợ", "tong du no", "dư nợ", "du no", "total debt", "outstanding balance"],
    "makh": ["makh", "mã khách hàng", "ma khach hang", "mã kh", "cif"],
    "lh": ["lh", "sđt liên hệ", "sdt liên hệ", "sdt lien he", "số điện thoại liên hệ", "số điện thoại người nộp tiền"],
}
# SĐT người nộp tiền liên hệ (biến {lh}): mặc định khi file Excel không có cột SĐT liên hệ
DEFAULT_CONTACT_PHONE = "0964.598.194"
# Cột không phải thông tin khách (không thành biến {…})
IGNORED_COLUMNS = {"stt", "trạng thái", "trang thai"}
PLACEHOLDER_LABELS = {"hoten": "Tên khách", "mahd": "Số hợp đồng", "han": "Hạn thanh toán",
                      "sotien": "Số tiền thanh toán tối thiểu", "songay": "Số ngày quá hạn", "sdt": "SĐT",
                      "tongduno": "Tổng tiền quá hạn", "makh": "Mã khách hàng", "lh": "SĐT liên hệ"}
SAMPLE_VALUES = {"hoten": "Nguyễn Văn A", "mahd": "HD000123", "han": "20/11/2026",
                 "sotien": "2.000.000", "songay": "15", "sdt": "0901234567", "tongduno": "10.000.000",
                 "makh": "KH000123", "lh": DEFAULT_CONTACT_PHONE}
DEFAULT_CHIPS = list(PLACEHOLDER_LABELS.items())

GROUPS = NOTICE_GROUPS
def _template(group: str, index: int, name: str, kind: str) -> dict:
    return {
        "builtin_id": f"sms-{group}-{index}",
        "group": group,
        "name": name,
        "text": f"VPBank {kind}: {{ten}}, HD {{hd}} QH {{dpd}}ng. Han {{han}}; min {{min}}; du no {{dn}}. LH {{lh}}.",
    }


# SMS dùng GSM-7, tối đa 160 ký tự. Các mẫu giữ đủ trường dữ liệu nhưng được rút gọn để
# ngay cả tên/mã HĐ/số tiền dài thường gặp vẫn nằm trong một tin.
DEFAULT_TEMPLATES = [
    _template("notice", 1, "Thông báo khoản vay", "thong bao"),
    _template("notice", 2, "Cập nhật hợp đồng", "cap nhat"),
    _template("notice", 3, "Thông tin quá hạn", "thong tin"),
    _template("notice", 4, "Chi tiết khoản vay", "chi tiet"),
    _template("notice", 5, "Kiểm tra thanh toán", "kiem tra"),
    _template("request", 1, "Đề nghị thanh toán", "de nghi"),
    _template("request", 2, "Khắc phục quá hạn", "yeu cau"),
    _template("request", 3, "Nhắc nghĩa vụ thanh toán", "nhac nho"),
    _template("request", 4, "Phản hồi kế hoạch thanh toán", "phan hoi"),
    _template("request", 5, "Ưu tiên xử lý nghĩa vụ", "uu tien"),
    _template("warning", 1, "Cảnh báo khoản vay", "canh bao"),
    _template("warning", 2, "Lưu ý tình trạng quá hạn", "luu y"),
    _template("warning", 3, "Khẩn trương khắc phục", "khan truong"),
    _template("warning", 4, "Phản hồi tình trạng thanh toán", "canh bao"),
    _template("warning", 5, "Thông báo nghĩa vụ thanh toán", "nhac no"),
]
DEFAULT_AUTO_TEMPLATE = DEFAULT_TEMPLATES[0]
SMS_MAX_CHARS = 160
LEGACY_DEFAULT_NAMES = {
    "Thông báo ngắn", "Nhắc trước hạn", "Đến hạn hôm nay", "Quá hạn nhẹ nhàng", "Hỗ trợ khách khó khăn",
    "Yêu cầu thanh toán", "Cảnh báo phí phạt", "Cảnh báo nợ xấu CIC", "Vi phạm cam kết", "Thông báo cuối",
}
SHORT_FIELD_ALIASES = {"ten": "hoten", "hd": "mahd", "dpd": "songay", "min": "sotien", "dn": "tongduno"}

# Dữ liệu dài để phân tích độ dài trong kiểm thử; tin thật luôn được kiểm tra sau khi điền biến.
WORST_VALUES = {"hoten": "X" * 30, "mahd": "X" * 15, "sotien": "1.999.999.999", "songay": "999",
                "han": "30/11/2026", "sdt": "0901234567", "lh": DEFAULT_CONTACT_PHONE, "tongduno": "1.999.999.999",
                "makh": "X" * 12}
WORST_OTHER = "X" * 20   # cột Excel khác (không phải biến chuẩn)


# Bảng chữ GSM 7-bit (tin không dấu): 160 ký tự/tin. Có ký tự ngoài bảng (chữ có dấu...) -> 70 ký tự/tin.
_GSM_BASIC = set("@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
                 "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà")
_GSM_EXT = set("^{}\\[~]|€\f")


def norm(value) -> str:
    return " ".join(str(value or "").lower().split())


def field_for(name: str) -> str | None:
    n = norm(name)
    if n in SHORT_FIELD_ALIASES:
        return SHORT_FIELD_ALIASES[n]
    if n in FIELD_ALIASES:
        return n
    return next((f for f, names in FIELD_ALIASES.items() if n in names), None)


def sample_value(name: str) -> str | None:
    field = field_for(name)
    return SAMPLE_VALUES[field] if field else None


def format_cell(value) -> str:
    """Ngày -> dd/mm/yyyy, số tiền -> 2.000.000, 12.0 -> 12, SĐT mất số 0 đầu giữ nguyên để xử lý riêng."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (int, float)):
        if float(value).is_integer():
            return str(int(value))
        return str(value)
    text = str(value).strip()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:[ T]00:00:00)?$", text)
    return f"{m.group(3)}/{m.group(2)}/{m.group(1)}" if m else text


def format_money(text: str) -> str:
    """2000000 / 2000000.0 -> 2.000.000; 528.97 -> 529. Ô đã định dạng sẵn (2.000.000) giữ nguyên."""
    t = text.strip()
    # Không nhận ".000": "500.000" là ô chữ đã định dạng (500 nghìn), không phải số thập phân 500.0
    if re.fullmatch(r"\d+(\.\d{1,2}|\.\d{4,})?", t):
        return f"{round(float(t)):,}".replace(",", ".")
    return text


def fill(text: str, resolve) -> str:
    """Thay {tên} bằng resolve(tên); None (không có cột) thì giữ nguyên {tên}."""
    def sub(m):
        val = resolve(m.group(1))
        return m.group(0) if val is None else val
    return PLACEHOLDER_RE.sub(sub, text or "")


def unresolved(text: str, resolve) -> list[str]:
    return [m.group(0) for m in PLACEHOLDER_RE.finditer(text or "") if resolve(m.group(1)) is None]


def missing_values(text: str, resolve) -> list[str]:
    return list(dict.fromkeys(
        m.group(0) for m in PLACEHOLDER_RE.finditer(text or "")
        if not str(resolve(m.group(1)) or "").strip()
    ))


def remove_accents(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def sms_info(text: str) -> tuple[int, int, bool]:
    """(số ký tự tính phí, số tin, có dấu/Unicode?)."""
    if all(c in _GSM_BASIC or c in _GSM_EXT for c in text):
        length = sum(2 if c in _GSM_EXT else 1 for c in text)
        return length, (1 if length <= 160 else -(-length // 153)), False
    length = sum(2 if ord(c) > 0xFFFF else 1 for c in text)
    return length, (1 if length <= 70 else -(-length // 67)), True


def sms_info_text(text: str) -> str:
    length, parts, unicode = sms_info(text)
    kind = "có dấu: 70 ký tự/tin" if unicode else "không dấu: 160 ký tự/tin"
    return f"{length} ký tự · {parts} tin ({kind})"


def days_overdue(songay: str, han: str) -> int | None:
    """Số ngày quá hạn: lấy cột Số ngày quá hạn, trống thì tính từ Hạn thanh toán (dd/mm/yyyy). Âm = chưa đến hạn."""
    m = re.match(r"^\s*(-?\d+)(?:\.0+)?\s*$", songay or "")
    if m:
        return int(m.group(1))
    m = re.match(r"^\s*(\d{1,2})/(\d{1,2})/(\d{4})", han or "")
    if m:
        try:
            due = datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
        return (datetime.now().date() - due.date()).days
    return None


def derive_due(songay: str) -> str:
    """File không có cột hạn thanh toán: suy ra từ số ngày quá hạn (hôm nay - số ngày), dd/mm/yyyy."""
    days = days_overdue(songay, "")
    return "" if days is None else (datetime.now().date() - timedelta(days=days)).strftime("%d/%m/%Y")


def auto_template_names(days: int | None) -> list[str]:
    """Tên mẫu tự gán theo nhóm tuổi nợ."""
    if days is None:
        return []
    group = "notice" if days <= 10 else "request" if days <= 30 else "warning"
    return [t["name"] for t in DEFAULT_TEMPLATES if t["group"] == group]


def auto_template(templates: list[dict], days: int | None) -> dict | None:
    return next((t for t in (find_template(templates, n) for n in auto_template_names(days)) if t), None)


def find_template(templates: list[dict], name: str | None) -> dict | None:
    n = norm(name)
    return next((t for t in templates if norm(t["name"]) == n), None) if n else None


def load() -> list[dict]:
    try:
        data = json.loads(TEMPLATES_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list):
            custom = [
                {"name": str(t["name"]), "text": str(t["text"]),
                 "group": t.get("group") if isinstance(t.get("group"), str) and t["group"] in GROUPS else "notice"}
                for t in data if isinstance(t, dict) and isinstance(t.get("name"), str) and "text" in t
                and not t.get("builtin_id") and t["name"] not in LEGACY_DEFAULT_NAMES
            ]
            return [dict(t) for t in DEFAULT_TEMPLATES] + custom
    except (FileNotFoundError, ValueError):
        pass
    return [dict(t) for t in DEFAULT_TEMPLATES]


def worst_case_info(text: str) -> tuple[int, int]:
    """(số ký tự, số tin) của mẫu khi điền giá trị dài nhất, gửi GSM-7 không dấu."""
    filled = remove_accents(fill(text, lambda name: WORST_VALUES.get(field_for(name) or "", WORST_OTHER)))
    length, parts, _ = sms_info(filled)
    return length, parts


def save(templates: list[dict]) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    tmp = TEMPLATES_FILE.with_suffix(".tmp")
    custom = [{k: v for k, v in t.items() if k != "builtin_id"} for t in templates if not t.get("builtin_id")]
    tmp.write_text(json.dumps(custom, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, TEMPLATES_FILE)
