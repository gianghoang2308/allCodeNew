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

DEFAULT_TEMPLATES = [
    {"name": "Nhắc trước hạn",
     "text": "Kinh gui {hoten}, HD {mahd} se den han thanh toan ngay {han}, so tien {sotien}d. "
             "Quy khach vui long thanh toan dung han. Tran trong!"},
    {"name": "Đến hạn",
     "text": "Kinh gui {hoten}, hom nay {han} la ngay den han thanh toan HD {mahd}, so tien {sotien}d. "
             "Neu da thanh toan xin bo qua tin nay. Tran trong!"},
    {"name": "Quá hạn",
     "text": "Kinh gui {hoten}, HD {mahd} da qua han thanh toan tu ngay {han}, so tien {sotien}d. "
             "De nghi Quy khach thanh toan som hoac lien he lai de duoc ho tro."},
    {"name": "Quá hạn kéo dài",
     "text": "Kinh gui {hoten}, HD {mahd} van chua duoc thanh toan du da qua han tu {han} (so tien {sotien}d). "
             "Vui long thanh toan hoac lien he de thong nhat ke hoach tra no."},
    {"name": "Thông báo cuối",
     "text": "Kinh gui {hoten}, chung toi chua nhan duoc phan hoi ve khoan qua han {sotien}d cua HD {mahd}. "
             "De nghi Quy khach lien he va thanh toan theo hop dong da ky."},
    {"name": "Cảm ơn đã thanh toán",
     "text": "Cam on Quy khach {hoten} da thanh toan HD {mahd}. Chuc Quy khach mot ngay tot lanh!"},
    # --- Mẫu theo số ngày quá hạn (soạn từ dữ liệu Book1) ---
    {"name": "Quá hạn 1-10 ngày",
     "text": "Kinh gui {hoten}, HD {mahd} qua han {songay} ngay, so tien {sotien}d. Vui long thanh toan som de tranh phat sinh phi phat. Tran trong!"},
    {"name": "Quá hạn 11-20 ngày",
     "text": "Kinh gui {hoten}, HD {mahd} qua han {songay} ngay, so tien {sotien}d. De nghi thanh toan trong hom nay de khong anh huong lich su tin dung."},
    {"name": "Quá hạn 21-30 ngày",
     "text": "Kinh gui {hoten}, HD {mahd} qua han {songay} ngay, so tien {sotien}d. Vui long thanh toan ngay de tranh chuyen sang no qua han tren 30 ngay."},
    {"name": "Quá hạn trên 30 ngày",
     "text": "Kinh gui {hoten}, HD {mahd} qua han {songay} ngay, so tien {sotien}d. De nghi thanh toan ngay de tranh anh huong lich su tin dung (CIC)."},
    {"name": "Hẹn ngày thanh toán",
     "text": "Kinh gui {hoten}, HD {mahd} con {sotien}d qua han {songay} ngay. Vui long tra loi tin nhan nay de hen ngay thanh toan. Tran trong!"},
    {"name": "Không liên lạc được",
     "text": "Kinh gui {hoten}, chung toi chua lien lac duoc ve khoan qua han {sotien}d cua HD {mahd}. Vui long goi lai som. Tran trong!"},
    {"name": "Nhắc giữ cam kết",
     "text": "Kinh gui {hoten}, Quy khach da cam ket thanh toan HD {mahd}. Vui long thanh toan {sotien}d dung hen de tranh phat sinh phi. Tran trong!"},
    {"name": "Đã thanh toán một phần",
     "text": "Cam on {hoten} da thanh toan mot phan HD {mahd}. So tien qua han con lai {sotien}d, vui long hoan tat som. Tran trong!"},
    # --- Mẫu VPB (Phòng Xử lý nợ) ---
    {"name": "VPB - Thông báo đến hạn",
     "text": "THÔNG BÁO: Ông/Bà {hoten}, hợp đồng {mahd} đã đến hạn thanh toán ngày {han}. Số tiền cần thanh toán: {sotien} VNĐ. Đề nghị nghiêm túc thực hiện nghĩa vụ thanh toán đúng hạn, tránh phát sinh tình trạng quá hạn.\nPhòng Xử lý nợ - Ngân hàng VPBank"},
    {"name": "VPB - Cảnh báo quá hạn",
     "text": "CẢNH BÁO: Ông/Bà {hoten}, hợp đồng {mahd} đã quá hạn {songay} ngày. Số tiền chưa thanh toán: {sotien} VNĐ. Yêu cầu khẩn trương xử lý khoản quá hạn và phản hồi kế hoạch thanh toán ngay trong hôm nay.\nPhòng Xử lý nợ - Ngân hàng VPBank"},
    {"name": "VPB - Quá hạn ảnh hưởng tín dụng",
     "text": "Ông/Bà {hoten}, tình trạng quá hạn {songay} ngày của hợp đồng {mahd} vẫn chưa được xử lý. Việc tiếp tục chậm thanh toán có thể ảnh hưởng đến lịch sử tín dụng. Đề nghị thanh toán {sotien} VNĐ ngay và chủ động liên hệ bộ phận quản lý khoản vay.\nPhòng Xử lý nợ - Ngân hàng VPBank"},
    {"name": "VPB - Chưa ghi nhận thanh toán",
     "text": "Ông/Bà {hoten}, bộ phận quản lý khoản vay chưa ghi nhận thanh toán hợp đồng {mahd}. Đề nghị Quý khách không tiếp tục trì hoãn, chủ động phản hồi tình trạng thanh toán và phương án xử lý khoản tiền {sotien} VNĐ. Hotline: 0964.599.199.\nPhòng Xử lý nợ - Ngân hàng VPBank"},
    {"name": "VPB - Thông báo cuối",
     "text": "THÔNG BÁO CUỐI: Ông/Bà {hoten}, hợp đồng {mahd} đang quá hạn {songay} ngày, số tiền cần thanh toán {sotien} VNĐ. Đề nghị khẩn trương hoàn thành nghĩa vụ thanh toán hoặc liên hệ để được hướng dẫn. Trường hợp tiếp tục không thực hiện, khoản vay sẽ được xem xét xử lý theo hợp đồng và quy định hiện hành.\nPhòng Xử lý nợ - Ngân hàng VPBank"},
    {"name": "VPB - Nhắc trước hạn",
     "text": "NHẮC HẠN: Ông/Bà {hoten}, hợp đồng {mahd} sẽ đến hạn thanh toán ngày {han}, số tiền {sotien} VNĐ. Đề nghị chuẩn bị và thanh toán đúng hạn để tránh phát sinh phí phạt chậm trả.\nPhòng Xử lý nợ - Ngân hàng VPBank"},
    {"name": "VPB - Quá hạn 1-10 ngày",
     "text": "Ông/Bà {hoten}, hợp đồng {mahd} đã quá hạn {songay} ngày, số tiền chưa thanh toán {sotien} VNĐ. Đề nghị thanh toán ngay để tránh phát sinh phí phạt và lãi chậm trả.\nPhòng Xử lý nợ - Ngân hàng VPBank"},
    {"name": "VPB - Vi phạm cam kết",
     "text": "Ông/Bà {hoten}, đến nay chưa ghi nhận khoản thanh toán {sotien} VNĐ của hợp đồng {mahd} theo cam kết. Đề nghị thực hiện ngay trong hôm nay và phản hồi kết quả thanh toán.\nPhòng Xử lý nợ - Ngân hàng VPBank"},
    {"name": "VPB - Không liên lạc được",
     "text": "Ông/Bà {hoten}, bộ phận quản lý khoản vay đã nhiều lần liên hệ về hợp đồng {mahd} (quá hạn {songay} ngày, {sotien} VNĐ) nhưng chưa liên lạc được. Đề nghị Quý khách chủ động liên hệ lại ngay.\nPhòng Xử lý nợ - Ngân hàng VPBank"},
    {"name": "VPB - Thanh toán một phần",
     "text": "Ông/Bà {hoten}, đã ghi nhận một phần thanh toán hợp đồng {mahd}. Số tiền còn lại {sotien} VNĐ cần được thanh toán sớm để chấm dứt tình trạng quá hạn.\nPhòng Xử lý nợ - Ngân hàng VPBank"},
    {"name": "VPB - Xác nhận đã thanh toán",
     "text": "Ông/Bà {hoten}, đã ghi nhận thanh toán hợp đồng {mahd}. Cảm ơn Quý khách đã hợp tác.\nPhòng Xử lý nợ - Ngân hàng VPBank"},
]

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
    if re.fullmatch(r"\d+(\.\d{1,2}|\.\d{4,}|\.0+)?", t):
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
    Ưu tiên mẫu VPB; chưa có (bị xóa / đổi tên) thì dùng mẫu cũ."""
    if days is None:
        return []
    if days < 0:
        return ["VPB - Nhắc trước hạn", "Nhắc trước hạn"]
    if days == 0:
        return ["VPB - Thông báo đến hạn", "Đến hạn"]
    if days <= 10:
        return ["VPB - Quá hạn 1-10 ngày", "Quá hạn"]
    if days <= 30:
        return ["VPB - Cảnh báo quá hạn", "Quá hạn"]
    if days <= 90:
        return ["VPB - Quá hạn ảnh hưởng tín dụng", "Quá hạn kéo dài"]
    return ["VPB - Thông báo cuối", "Thông báo cuối"]


def auto_template(templates: list[dict], days: int | None) -> dict | None:
    return next((t for t in (find_template(templates, n) for n in auto_template_names(days)) if t), None)


def find_template(templates: list[dict], name: str | None) -> dict | None:
    n = norm(name)
    return next((t for t in templates if norm(t["name"]) == n), None) if n else None


def load() -> list[dict]:
    try:
        data = json.loads(TEMPLATES_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [{"name": str(t["name"]), "text": str(t["text"])}
                    for t in data if isinstance(t, dict) and "name" in t and "text" in t]
    except (FileNotFoundError, ValueError):
        pass
    return [dict(t) for t in DEFAULT_TEMPLATES]


def save(templates: list[dict]) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    tmp = TEMPLATES_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(templates, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, TEMPLATES_FILE)
