"""Xử lý dữ liệu Excel (đọc, ghi, quản lý trạng thái)."""
import logging
import os
import re
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

import config as cfg

log = logging.getLogger(__name__)


def is_valid_phone(phone: str) -> bool:
    if not phone:
        return False
    phone_str = str(phone).strip()
    clean_phone = re.sub(r'\D', '', phone_str)
    return len(clean_phone) >= 10

def normalize_phone(phone: str) -> str:
    """Excel lưu SĐT dạng số sẽ mất số 0 đầu ("328296951") hoặc thành "328296951.0"."""
    phone = re.sub(r'\.0+$', '', str(phone).strip())
    digits = re.sub(r'\D', '', phone)
    if len(digits) == 9 and not digits.startswith('0'):
        return '0' + digits
    return phone

def format_date(value: str) -> str:
    """Ô ngày trong Excel đọc ra "2026-11-20 00:00:00" -> "20/11/2026". Ô dạng chữ giữ nguyên."""
    m = re.match(r'^(\d{4}-\d{2}-\d{2})', value)
    if m:
        return datetime.strptime(m.group(1), "%Y-%m-%d").strftime("%d/%m/%Y")
    return value

def format_money(value: str) -> str:
    """"2000000" / "2000000.0" -> "2.000.000". Ô đã có chữ/định dạng sẵn thì giữ nguyên."""
    t = value.strip()   # 528.97 -> 529; ô đã định dạng sẵn (2.000.000) giữ nguyên
    # Không nhận ".000": "500.000" là ô chữ đã định dạng (500 nghìn), không phải số thập phân 500.0
    if re.fullmatch(r'\d+(\.\d{1,2}|\.\d{4,})?', t):
        return f"{round(float(t)):,}".replace(",", ".")
    return value

def _norm(header) -> str:
    return " ".join(str(header).lower().split())

# Tên cột do app quản lý: tên nội bộ -> tiêu đề ghi ra Excel (đọc vào chấp nhận cả 2 kiểu)
APP_COLUMNS = {'trangthai': 'Trạng thái', 'thongbao': 'Thông báo'}

# Trường dữ liệu -> các tên cột Excel chấp nhận (đã viết thường)
FIELD_ALIASES = {
    'sdt': ['sdt', 't24_mobile', 'mobile', 'sđt', 'số điện thoại', 'điện thoại', 'phone'],
    'hoten': ['hoten', 'tên khách', 'họ tên', 'họ tên khách hàng', 'họ và tên', 'tên khách hàng', 'khách hàng', 'tên'],
    'mahd': ['mahd', 'thông tin khoản vay', 'số khoản vay', 'mã hợp đồng', 'mã hđ', 'số hợp đồng', 'hợp đồng'],
    'han': ['han', 'hanthanhtoan', 'hạn thanh toán', 'hạn', 'ngày đến hạn', 'ngày thanh toán'],
    'sotien': ['sotien', 'od', 'số tiền', 'số tiền thanh toán', 'số tiền thanh toán tối thiểu', 'số tiền cần thanh toán', 'tiền'],
    'tongduno': ['tongduno', 'tổng tiền quá hạn', 'tong tien qua han', 'tổng dư nợ', 'tong du no', 'dư nợ', 'du no', 'total debt', 'outstanding balance'],
    'makh': ['makh', 'mã khách hàng', 'ma khach hang', 'mã kh', 'cif'],
    'lh': ['lh', 'sđt liên hệ', 'sdt liên hệ', 'sdt lien he', 'số điện thoại liên hệ', 'số điện thoại người nộp tiền'],
    'noidung': ['noidung', 'nội dung', 'message', 'tin nhắn'],
    'songay': ['songay', 'dpd ld', 'dpd_ld', 'số ngày quá hạn', 'số ngày quá hạ', 'so ngay qua han', 'dpd', 'số ngày'],
    'email': ['email', 'e-mail', 'mail', 'địa chỉ email', 'thư điện tử'],
    'stt': ['stt', 'tt', 'số thứ tự'],
}
FORMATTERS = {'sdt': normalize_phone, 'han': format_date, 'sotien': format_money, 'tongduno': format_money,
              'songay': lambda v: re.sub(r'\.0+$', '', v), 'stt': lambda v: re.sub(r'\.0+$', '', v)}
# Cột chỉ để đánh số, không thành nút chèn biến
IGNORED_COLUMNS = {'stt', 'tt'}

# Biến dùng được trong nội dung tin nhắn, ví dụ "Kính gửi {hoten}" -> nhãn hiện trên nút chèn
PLACEHOLDER_LABELS = {'hoten': 'Tên khách', 'mahd': 'Số hợp đồng', 'han': 'Hạn thanh toán',
                      'sotien': 'Số tiền thanh toán tối thiểu', 'songay': 'Số ngày quá hạn', 'sdt': 'SĐT',
                      'tongduno': 'Tổng tiền quá hạn', 'makh': 'Mã khách hàng', 'lh': 'SĐT liên hệ',
                      'email': 'Email'}
# SĐT người nộp tiền liên hệ (biến {lh}): mặc định khi file Excel không có cột SĐT liên hệ
DEFAULT_CONTACT_PHONE = '0964.598.194'
PLACEHOLDERS = list(PLACEHOLDER_LABELS)
# Dữ liệu giả để xem trước mẫu khi chưa import Excel
SAMPLE_VALUES = {'hoten': 'Nguyễn Văn A', 'mahd': 'HD000123', 'han': '20/11/2026',
                 'sotien': '2.000.000', 'songay': '15', 'sdt': '0901234567', 'tongduno': '10.000.000',
                 'makh': 'KH000123', 'lh': DEFAULT_CONTACT_PHONE, 'email': 'nguyenvana@gmail.com'}
SHORT_FIELD_ALIASES = {'ten': 'hoten', 'hd': 'mahd', 'dpd': 'songay', 'min': 'sotien', 'dn': 'tongduno'}


# {bất kỳ tên cột Excel nào}, ví dụ {hoten}, {Họ tên khách hàng}, {địa chỉ}
PLACEHOLDER_RE = re.compile(r'\{([^{}\n]+)\}')


def field_for(name: str) -> str | None:
    """Tên biến -> trường chuẩn (hoten, mahd...) nếu là tên ngắn hoặc 1 tên cột quen thuộc."""
    n = _norm(name)
    if n in SHORT_FIELD_ALIASES:
        return SHORT_FIELD_ALIASES[n]
    if n in PLACEHOLDER_LABELS:
        return n
    return next((f for f in PLACEHOLDERS if n in FIELD_ALIASES[f]), None)


def sample_value(name: str) -> str | None:
    field = field_for(name)
    return SAMPLE_VALUES[field] if field else None


def days_overdue(songay: str, han: str, today: date | None = None) -> int | None:
    """Số ngày quá hạn: lấy cột songay; không có thì (hôm nay - hạn thanh toán). None nếu không tính được."""
    m = re.fullmatch(r'\s*(-?\d+)(?:[.,]0+)?\s*', str(songay or ''))
    if m:
        return int(m.group(1))
    text = str(han or '').strip()
    due = None
    if re.fullmatch(r'\d{5}(?:\.0+)?', text):   # số serial ngày của Excel
        due = date(1899, 12, 30) + timedelta(days=int(float(text)))
    else:
        for fmt in ('%d/%m/%Y', '%d-%m-%Y', '%Y-%m-%d', '%d/%m/%y'):
            try:
                due = datetime.strptime(text[:10], fmt).date()
                break
            except ValueError:
                pass
    return None if due is None else ((today or date.today()) - due).days


def find_template(name: str, templates: list[dict]) -> dict | None:
    n = _norm(name or '')
    return next((t for t in templates if _norm(t.get('name', '')) == n), None) if n else None


def template_for_days(days: int | None, templates: list[dict]) -> dict | None:
    """Tự chọn nhóm mẫu theo số ngày quá hạn."""
    if days is None:
        return None
    group = 'notice' if days <= 10 else 'request' if days <= 30 else 'warning'
    return next((t for t in templates if t.get('group') == group), None)


def fill_placeholders(text: str, get) -> str:
    """Thay {tên} bằng get(tên). get trả None (không có cột đó) thì giữ nguyên {tên}."""
    def sub(m):
        val = get(m.group(1))
        return m.group(0) if val is None else val
    return PLACEHOLDER_RE.sub(sub, text)

class ContactStore:
    def __init__(self):
        self.df = None
        self.path = None
        self.loaded = False
        self._headers = {}   # tên nội bộ -> tiêu đề gốc trong file, để ghi lại y nguyên
        self._cols = {}      # trường (FIELD_ALIASES) -> tên cột thực tế trong df
        self._original = {}  # cột Nội dung / Thông báo có sẵn trong file gốc -> giá trị gốc

    def load(self, filepath: str):
        self.path = Path(filepath)
        self.df = pd.read_excel(self.path, dtype=str)
        aliases = {title.lower(): key for key, title in APP_COLUMNS.items()}
        originals = [str(c).strip() for c in self.df.columns]
        keys = [aliases.get(_norm(c), _norm(c)) for c in originals]
        self._headers = dict(zip(keys, originals))
        self._headers.update(APP_COLUMNS)
        self.df.columns = keys
        self._cols = {field: next((a for a in names if a in self.df.columns), None)
                      for field, names in FIELD_ALIASES.items()}
        self._drop_blank_rows()
        # Giá trị gốc của cột Nội dung / Thông báo (nếu file có sẵn) -> lúc lưu ghi lại y nguyên, không ghi tin đã gán
        self._original = {c: self.df[c].copy() for c in (self._cols.get('noidung'), 'thongbao')
                          if c and c in self.df.columns}
        if 'trangthai' not in self.df.columns:
            self.df['trangthai'] = cfg.STATUS_PENDING
        else:   # file chuẩn có sẵn cột Trạng thái nhưng ô trống
            self.df['trangthai'] = self.df['trangthai'].fillna(cfg.STATUS_PENDING)
        if 'thongbao' not in self.df.columns:
            self.df['thongbao'] = ""
        self.loaded = True
        # File cũ ghi "Thành công" / "Không tìm thấy"...: đổi về Đã gửi / Chưa gửi, lý do chuyển sang cột Thông báo
        for idx in self.df.index:
            raw = str(self.df.at[idx, 'trangthai']).strip()
            if raw not in (cfg.STATUS_OK, cfg.STATUS_PENDING):
                note = self.df.at[idx, 'thongbao']
                status = self.status(idx)
                if status == cfg.STATUS_SENDING:   # đang gửi dở lúc tắt tool -> chưa chắc đã gửi
                    status, raw = cfg.STATUS_PENDING, "Bị dừng giữa chừng"
                self.df.at[idx, 'trangthai'] = status
                if status != cfg.STATUS_OK and raw and (pd.isna(note) or not str(note).strip()):
                    self.df.at[idx, 'thongbao'] = raw

    def _drop_blank_rows(self):
        """Bỏ dòng thừa (không có tên, số hợp đồng lẫn SĐT) để không chặn gửi vì thiếu dữ liệu."""
        cols = [self._cols.get(f) for f in ('hoten', 'mahd', 'sdt')]
        cols = [c for c in cols if c]
        if not cols:
            return
        blank = self.df[cols].apply(lambda s: s.isna() | (s.astype(str).str.strip() == "")).all(axis=1)
        self.df = self.df[~blank]

    def __len__(self):
        return len(self.df) if self.loaded else 0

    def indices(self) -> list[int]:
        if not self.loaded:
            return []
        return list(self.df.index)

    def field(self, idx: int, field: str) -> str:
        """Giá trị đã định dạng để hiển thị/điền vào tin nhắn (ngày dd/mm/yyyy, tiền 2.000.000)."""
        col = self._cols.get(field)
        if not col:
            if field == 'lh':
                return DEFAULT_CONTACT_PHONE
            if field == 'han':   # file không có hạn: suy ra từ số ngày quá hạn
                days = days_overdue(self.field(idx, 'songay'), '')
                return '' if days is None else (date.today() - timedelta(days=days)).strftime('%d/%m/%Y')
            return ""
        val = self.df.at[idx, col]
        val = "" if pd.isna(val) else str(val).strip()
        if field == 'sotien' and not val:   # ô số tiền tối thiểu để trống = không có khoản tối thiểu
            return "0"
        if not val:
            return ""
        return FORMATTERS[field](val) if field in FORMATTERS else val

    def value(self, idx: int, name: str) -> str | None:
        """Giá trị của biến {name} cho dòng idx; None nếu file không có cột tương ứng."""
        field = field_for(name)
        if field:
            if self._cols.get(field) or field == 'lh' or (field == 'han' and self._cols.get('songay')):
                return self.field(idx, field)
            return None
        col = _norm(name)
        if col not in self.df.columns or col in APP_COLUMNS or col == self._cols.get('noidung'):
            return None
        val = self.df.at[idx, col]
        if pd.isna(val):
            return ""
        return format_date(re.sub(r'\.0$', '', str(val).strip()))   # số "12.0" -> "12", ngày -> dd/mm/yyyy

    def placeholder_chips(self) -> list[tuple[str, str]]:
        """(tên biến để chèn, nhãn nút) cho mọi cột thông tin khách trong file."""
        chips = [(f, PLACEHOLDER_LABELS[f]) for f in PLACEHOLDERS
                 if self._cols.get(f) or f == 'lh' or (f == 'han' and self._cols.get('songay'))]
        mapped = set(self._cols.values())
        for col in self.df.columns:
            if col not in mapped and col not in APP_COLUMNS and col not in IGNORED_COLUMNS:
                chips.append((self._headers.get(col, col), self._headers.get(col, col)))
        return chips

    def phone(self, idx: int) -> str:
        return self.field(idx, 'sdt')

    def message(self, idx: int) -> str:
        """Nội dung gốc (chưa thay biến)."""
        return self.field(idx, 'noidung')

    def render_message(self, idx: int, text: str | None = None) -> str:
        """Nội dung sẽ gửi: thay {hoten}, {mahd}... và {tên cột bất kỳ} bằng dữ liệu của dòng."""
        text = self.message(idx) if text is None else text
        return fill_placeholders(text, lambda name: self.value(idx, name))

    def unresolved(self, idx: int, text: str | None = None) -> list[str]:
        """Các biến {…} không có cột tương ứng hoặc chưa có giá trị."""
        message = self.message(idx) if text is None else text
        return list(dict.fromkeys(
            m.group(0) for m in PLACEHOLDER_RE.finditer(message)
            if not str(self.value(idx, m.group(1)) or '').strip()
        ))

    def auto_assign(self, templates: list[dict]) -> int:
        """Sau khi import: ô Nội dung trùng tên mẫu -> thay bằng nội dung mẫu; chữ khác -> giữ nguyên;
        trống -> tự chọn mẫu theo số ngày quá hạn. Trả về số dòng được gán mẫu."""
        count = 0
        for idx in self.indices():
            note = self.message(idx).strip()
            if note:
                tpl = find_template(note, templates)
            else:
                tpl = template_for_days(days_overdue(self.field(idx, 'songay'), self.field(idx, 'han')), templates)
            if tpl:
                self.set_message(idx, tpl['text'])
                count += 1
        return count

    def set_message(self, idx: int, text: str):
        if not self._cols.get('noidung'):
            self.df['noidung'] = ""
            self._headers['noidung'] = 'Nội dung'
            self._cols['noidung'] = 'noidung'
        self.df.at[idx, self._cols['noidung']] = text

    def status(self, idx: int) -> str:
        """Đã gửi / Đang gửi... / Chưa gửi (file cũ ghi "Thành công" vẫn tính là đã gửi)."""
        if 'trangthai' in self.df.columns:
            val = self.df.at[idx, 'trangthai']
            val = str(val).strip() if pd.notna(val) else ''
            if _norm(val) in ('đã gửi', 'da gui', 'thành công', 'thanh cong'):
                return cfg.STATUS_OK
            if val == cfg.STATUS_SENDING:
                return val
        return cfg.STATUS_PENDING

    def failed(self, idx: int) -> bool:
        """Đã thử gửi nhưng không gửi được: còn 'Chưa gửi' mà có lý do lỗi (không tìm thấy, SĐT sai, lỗi...)."""
        if self.status(idx) != cfg.STATUS_PENDING or 'thongbao' not in self.df.columns:
            return False
        note = self.df.at[idx, 'thongbao']
        return bool(pd.notna(note) and str(note).strip())

    def status_text(self, idx: int) -> str:
        """Trạng thái hiện trên bảng: 'Chưa gửi' kèm lý do (cột Thông báo) để phân biệt tin lỗi với tin chưa gửi lần nào."""
        status = self.status(idx)
        if status == cfg.STATUS_PENDING and 'thongbao' in self.df.columns:
            note = self.df.at[idx, 'thongbao']
            if pd.notna(note) and str(note).strip():
                return f"{status} ({str(note).strip()})"
        return status

    def set_status(self, idx: int, status: str):
        """Cột Trạng thái chỉ ghi Đã gửi / Chưa gửi; lý do lỗi (không tìm thấy, SĐT sai...) ghi vào cột Thông báo."""
        if self.loaded and 'trangthai' in self.df.columns:
            if status in (cfg.STATUS_OK, cfg.STATUS_SENDING, cfg.STATUS_PENDING):
                self.df.at[idx, 'trangthai'] = status
                if status == cfg.STATUS_OK:
                    self.set_note(idx, "")
            else:
                self.df.at[idx, 'trangthai'] = cfg.STATUS_PENDING
                self.set_note(idx, status)

    def set_note(self, idx: int, note: str):
        if self.loaded:
            self.df.at[idx, 'thongbao'] = note

    def _export_frame(self) -> pd.DataFrame:
        """Bảng để ghi file: chỉ thêm trạng thái Đã gửi / Chưa gửi. KHÔNG ghi nội dung tin nhắn và lý do lỗi;
        cột Nội dung / Thông báo có sẵn trong file gốc thì giữ nguyên giá trị gốc, cột tool tự thêm thì bỏ."""
        out = self.df.copy()
        for col in (self._cols.get('noidung'), 'thongbao'):
            if not col or col not in out.columns:
                continue
            if col in self._original:
                out[col] = self._original[col].reindex(out.index)
                if col == 'thongbao':   # dòng nay đã gửi: bỏ lý do lỗi cũ (vd "Không tìm thấy" cạnh "Đã gửi")
                    out.loc[out['trangthai'] == cfg.STATUS_OK, col] = ""
            else:
                out = out.drop(columns=col)
        if 'trangthai' in out.columns:
            out['trangthai'] = out['trangthai'].where(out['trangthai'] == cfg.STATUS_OK, cfg.STATUS_PENDING)
        return out

    def save(self, filepath: str | None = None) -> bool:
        """Trả về False nếu không ghi được (thường do file đang mở trong Excel)."""
        if not self.loaded:
            return False
        save_path = Path(filepath) if filepath else self.path
        temp_path = None
        try:
            fd, temp_name = tempfile.mkstemp(
                prefix=f".{save_path.stem}.",
                suffix=save_path.suffix or ".xlsx",
                dir=save_path.parent,
            )
            os.close(fd)
            temp_path = Path(temp_name)
            self._export_frame().rename(columns=self._headers).to_excel(temp_path, index=False)
            os.replace(temp_path, save_path)
            return True
        except OSError as e:
            log.warning("Không lưu được %s: %s", save_path, e)
            return False
        finally:
            if temp_path and temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError as e:
                    log.warning("Không xóa được file tạm %s: %s", temp_path, e)
