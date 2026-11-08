"""Mẫu tin nhắn SMS: lưu/đọc, điền biến {tên cột Excel}, đếm số tin, bỏ dấu tiếng Việt.

Mẫu lưu ở ~/SMSExcelKDEConnect/sms_templates.json, riêng cho tool SMS.
"""
import json
import os
import re
import unicodedata
from datetime import datetime
from pathlib import Path

APP_DIR = Path.home() / "SMSExcelKDEConnect"
TEMPLATES_FILE = APP_DIR / "sms_templates.json"

PLACEHOLDER_RE = re.compile(r"\{([^{}\n]+)\}")
PLACEHOLDER_HINT = "Gõ {tên cột Excel} để điền thông tin khách, ví dụ {hoten} {mahd} {sotien} {han}"

# Biến chuẩn -> khóa trong dòng dữ liệu + các tên cột Excel chấp nhận (viết thường)
FIELD_ALIASES = {
    "hoten": ["hoten", "tên khách", "ten khach", "họ tên khách hàng", "ho ten khach hang", "họ tên", "ho ten", "họ và tên", "ho va ten",
              "tên người nhận", "ten nguoi nhan", "tên khách hàng", "khách hàng", "name"],
    "sdt": ["sdt", "t24_mobile", "mobile", "sđt", "số điện thoại", "so dien thoai", "phone", "phone number", "điện thoại"],
    "mahd": ["mahd", "thông tin khoản vay", "thong tin khoan vay", "số khoản vay", "mã hợp đồng", "ma hop dong", "mã hồ sơ", "ma ho so", "mã hđ", "số hợp đồng", "case id"],
    "han": ["han", "hanthanhtoan", "hạn thanh toán", "han thanh toan", "hạn tt", "hạn", "ngày đến hạn", "due date"],
    "sotien": ["sotien", "od", "số tiền", "so tien", "số tiền thanh toán", "so tien thanh toan", "số tiền cần thanh toán", "amount"],
    "songay": ["songay", "dpd ld", "dpd_ld", "số ngày quá hạn", "so ngay qua han", "số ngày quá hạ", "so ngay qua ha", "số ngày", "dpd"],
}
# Cột không phải thông tin khách (không thành biến {…})
IGNORED_COLUMNS = {"stt", "trạng thái", "trang thai"}
PLACEHOLDER_LABELS = {"hoten": "Tên khách", "mahd": "Số hợp đồng", "han": "Hạn thanh toán",
                      "sotien": "Số tiền", "songay": "Số ngày quá hạn", "sdt": "SĐT"}
SAMPLE_VALUES = {"hoten": "Nguyễn Văn A", "mahd": "HD000123", "han": "20/11/2026",
                 "sotien": "2.000.000", "songay": "15", "sdt": "0901234567"}
DEFAULT_CHIPS = list(PLACEHOLDER_LABELS.items())

# Nhóm mẫu (2 tab trong cột "Mẫu tin nhắn")
GROUPS = {"normal": "Bình thường", "strict": "Gay gắt"}

# Mẫu mặc định: KHÔNG DẤU, mỗi mẫu đã tính để vừa 1 tin (≤160 ký tự) kể cả khi điền giá trị dài nhất
# (WORST_VALUES: tên 30 ký tự, mã HĐ 15, số tiền hàng tỷ, 999 ngày). Kiểm tra: worst_case_info(text).
SHORT_TEMPLATE = {"name": "Thông báo ngắn", "group": "normal",
                  "text": "{hoten} HD {mahd} qua han {songay} ngay, no {sotien}d"}
SHORT_MAX_CHARS = 70

DEFAULT_TEMPLATES = [
    # --- Bình thường (mềm mỏng) ---
    SHORT_TEMPLATE,
    {"name": "Nhắc trước hạn", "group": "normal",
     "text": "Kinh gui {hoten}, HD {mahd} den han ngay {han}, so tien {sotien}d. Vui long thanh toan dung han. Tran trong!"},
    {"name": "Đến hạn hôm nay", "group": "normal",
     "text": "Kinh gui {hoten}, hom nay la han thanh toan HD {mahd}, so tien {sotien}d. Neu da thanh toan xin bo qua tin nay."},
    {"name": "Quá hạn nhẹ nhàng", "group": "normal",
     "text": "Kinh gui {hoten}, HD {mahd} da qua han {songay} ngay, so tien {sotien}d. Mong Quy khach thanh toan som. Cam on!"},
    {"name": "Hỗ trợ khách khó khăn", "group": "normal",
     "text": "{hoten} oi, HD {mahd} con {sotien}d qua han {songay} ngay. Neu gap kho khan, vui long phan hoi de duoc ho tro."},
    # --- Gay gắt ---
    {"name": "Yêu cầu thanh toán", "group": "strict",
     "text": "YEU CAU: {hoten}, HD {mahd} qua han {songay} ngay, no {sotien}d. De nghi thanh toan ngay trong hom nay."},
    {"name": "Cảnh báo phí phạt", "group": "strict",
     "text": "CANH BAO: {hoten}, HD {mahd} qua han {songay} ngay, no {sotien}d. Cham tra tiep se phat sinh phi phat va lai."},
    {"name": "Cảnh báo nợ xấu CIC", "group": "strict",
     "text": "{hoten}, HD {mahd} qua han {songay} ngay, no {sotien}d. Khong thanh toan ngay se bi ghi nhan no xau CIC."},
    {"name": "Vi phạm cam kết", "group": "strict",
     "text": "{hoten} da vi pham cam ket tra no HD {mahd}. Yeu cau thanh toan {sotien}d ngay hom nay, khong tri hoan."},
    {"name": "Thông báo cuối", "group": "strict",
     "text": "THONG BAO CUOI: {hoten}, HD {mahd} qua han {songay} ngay, no {sotien}d. Khong thanh toan se xu ly theo hop dong."},
]

# Giá trị dài nhất thường gặp, dùng để kiểm tra mẫu có luôn vừa 1 tin không
WORST_VALUES = {"hoten": "X" * 30, "mahd": "X" * 15, "sotien": "1.999.999.999", "songay": "999",
                "han": "30/11/2026", "sdt": "0901234567"}
WORST_OTHER = "X" * 20   # cột Excel khác (không phải biến chuẩn)


# Bảng chữ GSM 7-bit (tin không dấu): 160 ký tự/tin. Có ký tự ngoài bảng (chữ có dấu...) -> 70 ký tự/tin.
_GSM_BASIC = set("@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
                 "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà")
_GSM_EXT = set("^{}\\[~]|€\f")


def norm(value) -> str:
    return " ".join(str(value or "").lower().split())


def field_for(name: str) -> str | None:
    n = norm(name)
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


def auto_template_names(days: int | None) -> list[str]:
    """Tên mẫu tự gán theo số ngày quá hạn (dùng khi ô Nội dung trong Excel để trống).
    Ưu tiên mẫu ngắn 1 tin; chưa có (bị xóa / đổi tên) thì dùng mẫu cũ."""
    if days is None:
        return []
    if days > 0:   # quá hạn: thông báo ngắn (rẻ nhất)
        return [SHORT_TEMPLATE["name"], "Quá hạn nhẹ nhàng", "VPB - Quá hạn 1-10 ngày", "Quá hạn"]
    if days < 0:
        return ["Nhắc trước hạn", "VPB - Nhắc trước hạn"]
    return ["Đến hạn hôm nay", "VPB - Thông báo đến hạn", "Đến hạn"]


def auto_template(templates: list[dict], days: int | None) -> dict | None:
    return next((t for t in (find_template(templates, n) for n in auto_template_names(days)) if t), None)


def find_template(templates: list[dict], name: str | None) -> dict | None:
    n = norm(name)
    return next((t for t in templates if norm(t["name"]) == n), None) if n else None


def load() -> list[dict]:
    try:
        data = json.loads(TEMPLATES_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list):
            items = [{"name": str(t["name"]), "text": str(t["text"]),
                      "group": t.get("group") if t.get("group") in GROUPS else "normal"}
                     for t in data if isinstance(t, dict) and "name" in t and "text" in t]
            if not any(isinstance(t, dict) and "group" in t for t in data):
                # file mẫu bản cũ (chưa chia nhóm): thêm 1 lần các mẫu 1 tin mới; lần lưu sau có "group" nên không thêm lại
                items += [dict(t) for t in DEFAULT_TEMPLATES if not find_template(items, t["name"])]
            return items
    except (FileNotFoundError, ValueError):
        pass
    return [dict(t) for t in DEFAULT_TEMPLATES]


def worst_case_info(text: str) -> tuple[int, int]:
    """(số ký tự, số tin) của mẫu khi điền giá trị dài nhất, gửi không dấu."""
    filled = remove_accents(fill(text, lambda name: WORST_VALUES.get(field_for(name) or "", WORST_OTHER)))
    length, parts, _ = sms_info(filled)
    return length, parts


def short_names(name: str) -> list[str]:
    """Tên rút gọn dần để tin vừa 1 tin: 'Nguyen Thi Thanh Huong' -> ['Thanh Huong', 'Huong']."""
    words = name.split()
    return [" ".join(words[-n:]) for n in (2, 1) if len(words) > n]


def save(templates: list[dict]) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    tmp = TEMPLATES_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(templates, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, TEMPLATES_FILE)
