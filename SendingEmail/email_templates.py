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

from email_notice_templates import DEFAULT_EMAIL_TEMPLATES, EMAIL_GROUPS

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

_SIGN = "\n\nTrân trọng,\nPHÒNG KẾ TOÁN"
_IGNORE = "\n\nNếu Quý khách đã thanh toán, xin vui lòng bỏ qua thông báo này."
_LEGACY_DEFAULT_TEMPLATES = [
    {"name": "Nhắc trước hạn",
     "subject": "Thông báo sắp đến hạn thanh toán hợp đồng {mahd}",
     "text": "Kính gửi Quý khách {hoten},\n\n"
             "Chúng tôi xin thông báo hợp đồng số {mahd} của Quý khách sẽ đến hạn thanh toán vào ngày {han}, "
             "với số tiền {sotien} đồng.\n\n"
             "Quý khách vui lòng sắp xếp thanh toán đúng hạn để tránh phát sinh phí phạt chậm trả. "
             "Xin chân thành cảm ơn Quý khách đã đồng hành cùng chúng tôi." + _SIGN},
    {"name": "Đến hạn thanh toán",
     "subject": "Hợp đồng {mahd} đến hạn thanh toán ngày {han}",
     "text": "Kính gửi Quý khách {hoten},\n\n"
             "Hôm nay ({han}) là ngày đến hạn thanh toán của hợp đồng số {mahd}. "
             "Số tiền cần thanh toán: {sotien} đồng.\n\n"
             "Kính đề nghị Quý khách hoàn tất thanh toán trong ngày. Trường hợp cần hỗ trợ, "
             "Quý khách vui lòng phản hồi email này để được hướng dẫn." + _IGNORE + _SIGN},
    {"name": "Quá hạn (lần 1)",
     "subject": "Thông báo khoản thanh toán quá hạn - hợp đồng {mahd}",
     "text": "Kính gửi Quý khách {hoten},\n\n"
             "Theo ghi nhận của chúng tôi, hợp đồng số {mahd} đã quá hạn thanh toán từ ngày {han}, "
             "số tiền chưa thanh toán là {sotien} đồng.\n\n"
             "Đề nghị Quý khách thanh toán sớm để hạn chế phát sinh phí phạt và lãi chậm trả theo hợp đồng. "
             "Nếu gặp khó khăn tạm thời, Quý khách vui lòng liên hệ lại để được tư vấn phương án thanh toán phù hợp."
             + _IGNORE + _SIGN},
    {"name": "Quá hạn kéo dài",
     "subject": "Đề nghị thanh toán khoản quá hạn - hợp đồng {mahd}",
     "text": "Kính gửi Quý khách {hoten},\n\n"
             "Hợp đồng số {mahd} đến nay vẫn chưa được thanh toán dù đã quá hạn từ ngày {han}. "
             "Tổng số tiền cần thanh toán: {sotien} đồng.\n\n"
             "Việc chậm thanh toán kéo dài có thể ảnh hưởng tới lịch sử tín dụng của Quý khách. "
             "Kính đề nghị Quý khách thanh toán hoặc liên hệ với chúng tôi trong thời gian sớm nhất "
             "để thống nhất kế hoạch trả nợ." + _IGNORE + _SIGN},
    {"name": "Thông báo cuối",
     "subject": "Thông báo lần cuối về nghĩa vụ thanh toán - hợp đồng {mahd}",
     "text": "Kính gửi Quý khách {hoten},\n\n"
             "Chúng tôi đã nhiều lần thông báo về khoản thanh toán quá hạn của hợp đồng số {mahd} "
             "(hạn thanh toán {han}, số tiền {sotien} đồng) nhưng chưa nhận được phản hồi.\n\n"
             "Kính đề nghị Quý khách liên hệ và thực hiện nghĩa vụ thanh toán theo hợp đồng. "
             "Trường hợp không nhận được phản hồi, chúng tôi buộc phải xử lý khoản nợ theo các điều khoản "
             "của hợp đồng đã ký và quy định của pháp luật." + _IGNORE + _SIGN},
    # --- Mẫu theo số ngày quá hạn (soạn từ dữ liệu Book1) ---
    {"name": "Quá hạn 1-10 ngày",
     "subject": "Nhắc thanh toán khoản quá hạn - hợp đồng {mahd}",
     "text": "Kính gửi Quý khách {hoten},\n\nHợp đồng số {mahd} của Quý khách hiện đã quá hạn thanh toán {songay} ngày, số tiền cần thanh toán là {sotien} đồng.\n\nQuý khách vui lòng thanh toán sớm để tránh phát sinh phí phạt và lãi chậm trả theo hợp đồng.\n\nNếu Quý khách đã thanh toán, xin vui lòng bỏ qua thông báo này.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"},
    {"name": "Quá hạn 11-20 ngày",
     "subject": "Đề nghị thanh toán khoản quá hạn {songay} ngày - hợp đồng {mahd}",
     "text": "Kính gửi Quý khách {hoten},\n\nHợp đồng số {mahd} đã quá hạn thanh toán {songay} ngày với số tiền {sotien} đồng.\n\nKính đề nghị Quý khách hoàn tất thanh toán trong ngày để không ảnh hưởng đến lịch sử tín dụng. Nếu cần hỗ trợ, Quý khách vui lòng phản hồi email này.\n\nNếu Quý khách đã thanh toán, xin vui lòng bỏ qua thông báo này.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"},
    {"name": "Quá hạn 21-30 ngày",
     "subject": "Khoản vay sắp chuyển nhóm nợ quá hạn trên 30 ngày - hợp đồng {mahd}",
     "text": "Kính gửi Quý khách {hoten},\n\nHợp đồng số {mahd} đã quá hạn {songay} ngày, số tiền chưa thanh toán là {sotien} đồng.\n\nKhi quá hạn trên 30 ngày, khoản vay sẽ bị chuyển sang nhóm nợ quá hạn và có thể ảnh hưởng đến khả năng vay vốn của Quý khách sau này. Kính đề nghị Quý khách thanh toán ngay để tránh trường hợp trên.\n\nNếu Quý khách đã thanh toán, xin vui lòng bỏ qua thông báo này.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"},
    {"name": "Quá hạn trên 30 ngày",
     "subject": "Thông báo nợ quá hạn trên 30 ngày - hợp đồng {mahd}",
     "text": "Kính gửi Quý khách {hoten},\n\nHợp đồng số {mahd} đã quá hạn {songay} ngày, tổng số tiền quá hạn là {sotien} đồng.\n\nKhoản nợ quá hạn có thể ảnh hưởng đến lịch sử tín dụng (CIC) của Quý khách. Kính đề nghị Quý khách thanh toán ngay hoặc liên hệ với chúng tôi để thống nhất kế hoạch trả nợ.\n\nNếu Quý khách đã thanh toán, xin vui lòng bỏ qua thông báo này.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"},
    {"name": "Hẹn ngày thanh toán",
     "subject": "Đề nghị xác nhận ngày thanh toán - hợp đồng {mahd}",
     "text": "Kính gửi Quý khách {hoten},\n\nHợp đồng số {mahd} hiện còn {sotien} đồng đã quá hạn {songay} ngày.\n\nQuý khách vui lòng phản hồi email này để xác nhận ngày thanh toán, chúng tôi sẽ ghi nhận và hỗ trợ Quý khách.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"},
    {"name": "Không liên lạc được",
     "subject": "Chưa liên lạc được với Quý khách - hợp đồng {mahd}",
     "text": "Kính gửi Quý khách {hoten},\n\nChúng tôi đã nhiều lần gọi điện về khoản thanh toán quá hạn {sotien} đồng của hợp đồng số {mahd} nhưng chưa liên lạc được với Quý khách.\n\nQuý khách vui lòng gọi lại hoặc phản hồi email này trong thời gian sớm nhất.\n\nNếu Quý khách đã thanh toán, xin vui lòng bỏ qua thông báo này.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"},
    {"name": "Nhắc giữ cam kết",
     "subject": "Nhắc lịch thanh toán đã cam kết - hợp đồng {mahd}",
     "text": "Kính gửi Quý khách {hoten},\n\nCảm ơn Quý khách đã cam kết thanh toán hợp đồng số {mahd}. Chúng tôi xin nhắc Quý khách thanh toán số tiền {sotien} đồng đúng hẹn để tránh phát sinh thêm phí.\n\nNếu Quý khách đã thanh toán, xin vui lòng bỏ qua thông báo này.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"},
    {"name": "Đã thanh toán một phần",
     "subject": "Xác nhận thanh toán một phần - hợp đồng {mahd}",
     "text": "Kính gửi Quý khách {hoten},\n\nChúng tôi đã nhận được khoản thanh toán một phần cho hợp đồng số {mahd}. Số tiền quá hạn còn lại là {sotien} đồng.\n\nQuý khách vui lòng hoàn tất phần còn lại sớm để tránh phát sinh phí chậm trả. Xin cảm ơn Quý khách.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"},
    # --- Mẫu VPB (Phòng Xử lý nợ) ---
    {"name": "VPB - Thông báo đến hạn",
     "subject": "Thông báo đến hạn thanh toán hợp đồng {mahd}",
     "text": "THÔNG BÁO: Ông/Bà {hoten}, hợp đồng {mahd} đã đến hạn thanh toán ngày {han}. Số tiền cần thanh toán: {sotien} VNĐ. Đề nghị nghiêm túc thực hiện nghĩa vụ thanh toán đúng hạn, tránh phát sinh tình trạng quá hạn."},
    {"name": "VPB - Cảnh báo quá hạn",
     "subject": "Cảnh báo quá hạn {songay} ngày - hợp đồng {mahd}",
     "text": "CẢNH BÁO: Ông/Bà {hoten}, hợp đồng {mahd} đã quá hạn {songay} ngày. Số tiền chưa thanh toán: {sotien} VNĐ. Yêu cầu khẩn trương xử lý khoản quá hạn và phản hồi kế hoạch thanh toán ngay trong hôm nay."},
    {"name": "VPB - Quá hạn ảnh hưởng tín dụng",
     "subject": "Khoản quá hạn ảnh hưởng lịch sử tín dụng - hợp đồng {mahd}",
     "text": "Ông/Bà {hoten}, tình trạng quá hạn {songay} ngày của hợp đồng {mahd} vẫn chưa được xử lý. Việc tiếp tục chậm thanh toán có thể ảnh hưởng đến lịch sử tín dụng. Đề nghị thanh toán {sotien} VNĐ ngay và chủ động liên hệ bộ phận quản lý khoản vay."},
    {"name": "VPB - Chưa ghi nhận thanh toán",
     "subject": "Chưa ghi nhận thanh toán - hợp đồng {mahd}",
     "text": "Ông/Bà {hoten}, bộ phận quản lý khoản vay chưa ghi nhận thanh toán hợp đồng {mahd}. Đề nghị Quý khách không tiếp tục trì hoãn, chủ động phản hồi tình trạng thanh toán và phương án xử lý khoản tiền {sotien} VNĐ. Hotline: 0964.599.199."},
    {"name": "VPB - Thông báo cuối",
     "subject": "THÔNG BÁO CUỐI - hợp đồng {mahd} quá hạn {songay} ngày",
     "text": "THÔNG BÁO CUỐI: Ông/Bà {hoten}, hợp đồng {mahd} đang quá hạn {songay} ngày, số tiền cần thanh toán {sotien} VNĐ. Đề nghị khẩn trương hoàn thành nghĩa vụ thanh toán hoặc liên hệ để được hướng dẫn. Trường hợp tiếp tục không thực hiện, khoản vay sẽ được xem xét xử lý theo hợp đồng và quy định hiện hành."},
    {"name": "VPB - Nhắc trước hạn",
     "subject": "Nhắc lịch thanh toán ngày {han} - hợp đồng {mahd}",
     "text": "NHẮC HẠN: Ông/Bà {hoten}, hợp đồng {mahd} sẽ đến hạn thanh toán ngày {han}, số tiền {sotien} VNĐ. Đề nghị chuẩn bị và thanh toán đúng hạn để tránh phát sinh phí phạt chậm trả."},
    {"name": "VPB - Quá hạn 1-10 ngày",
     "subject": "Hợp đồng {mahd} đã quá hạn {songay} ngày",
     "text": "Ông/Bà {hoten}, hợp đồng {mahd} đã quá hạn {songay} ngày, số tiền chưa thanh toán {sotien} VNĐ. Đề nghị thanh toán ngay để tránh phát sinh phí phạt và lãi chậm trả."},
    {"name": "VPB - Vi phạm cam kết",
     "subject": "Chưa thực hiện cam kết thanh toán - hợp đồng {mahd}",
     "text": "Ông/Bà {hoten}, đến nay chưa ghi nhận khoản thanh toán {sotien} VNĐ của hợp đồng {mahd} theo cam kết. Đề nghị thực hiện ngay trong hôm nay và phản hồi kết quả thanh toán."},
    {"name": "VPB - Không liên lạc được",
     "subject": "Đề nghị liên hệ lại về hợp đồng {mahd}",
     "text": "Ông/Bà {hoten}, bộ phận quản lý khoản vay đã nhiều lần liên hệ về hợp đồng {mahd} (quá hạn {songay} ngày, {sotien} VNĐ) nhưng chưa liên lạc được. Đề nghị Quý khách chủ động liên hệ lại ngay."},
    {"name": "VPB - Thanh toán một phần",
     "subject": "Ghi nhận thanh toán một phần - hợp đồng {mahd}",
     "text": "Ông/Bà {hoten}, đã ghi nhận một phần thanh toán hợp đồng {mahd}. Số tiền còn lại {sotien} VNĐ cần được thanh toán sớm để chấm dứt tình trạng quá hạn."},
]
# Mẫu cảm ơn đã thanh toán đã bỏ: xóa luôn khỏi file mẫu đã lưu của khách khi đọc
REMOVED_TEMPLATES = {"Cảm ơn đã thanh toán", "VPB - Xác nhận đã thanh toán"}
LEGACY_DEFAULT_NAMES = {t["name"] for t in _LEGACY_DEFAULT_TEMPLATES} | REMOVED_TEMPLATES
GROUPS = EMAIL_GROUPS
DEFAULT_TEMPLATES = [dict(t, html=False) for t in DEFAULT_EMAIL_TEMPLATES]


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
    """Tự chọn nhóm mẫu theo số ngày quá hạn."""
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


def _defaults() -> list[dict]:
    return [dict(t) for t in DEFAULT_TEMPLATES]


def load() -> list[dict]:
    try:
        data = json.loads(TEMPLATES_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return _defaults()
    if not isinstance(data, list):
        return _defaults()
    # Mẫu có sẵn đã bị người dùng xóa: lưu dạng {"deleted_builtin": id} (bản cũ đọc file sẽ tự bỏ qua dòng này)
    hidden = {item["deleted_builtin"] for item in data if isinstance(item, dict) and item.get("deleted_builtin")}
    custom = []
    for item in data:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) \
                or item["name"] in LEGACY_DEFAULT_NAMES or item.get("builtin_id"):
            continue
        if "text" in item:
            custom.append({"name": item["name"], "subject": str(item.get("subject", "")),
                           "text": str(item["text"]), "html": bool(item.get("html")),
                           "group": item.get("group") if isinstance(item.get("group"), str)
                           and item["group"] in GROUPS else "notice"})
        elif "body" in item:
            custom.append({**_from_legacy(item), "group": "notice"})
    return [t for t in _defaults() if t["builtin_id"] not in hidden] + custom


def deleted_builtins(templates: list[dict]) -> list[str]:
    """Id các mẫu có sẵn không còn trong danh sách (người dùng đã xóa)."""
    kept = {t.get("builtin_id") for t in templates}
    return [t["builtin_id"] for t in DEFAULT_TEMPLATES if t["builtin_id"] not in kept]


def restore_builtins(templates: list[dict]) -> list[dict]:
    """Đưa lại các mẫu có sẵn đã xóa (giữ nguyên mẫu tự nhập)."""
    return _defaults() + [t for t in templates if not t.get("builtin_id")]


def save(templates: list[dict]) -> None:
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = TEMPLATES_FILE.with_suffix(".tmp")
    custom = [{k: v for k, v in t.items() if k != "builtin_id"} for t in templates if not t.get("builtin_id")]
    custom += [{"deleted_builtin": i} for i in deleted_builtins(templates)]
    tmp.write_text(json.dumps(custom, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, TEMPLATES_FILE)
