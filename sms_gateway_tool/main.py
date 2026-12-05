import sys
import csv
import json
import sqlite3
import re
import os
import time
import random
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

# Import thư viện giao diện
from qtshadcn import isDarkTheme, setTheme, setThemeMode
from openpyxl import load_workbook, Workbook
from openpyxl.styles import Font, PatternFill, Alignment

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QFileDialog, QTableWidget, QTableWidgetItem, QMessageBox, QLineEdit,
    QCheckBox, QSpinBox, QGroupBox, QHeaderView, QProgressBar, QComboBox,
    QDialog, QPlainTextEdit, QScrollArea, QFrame, QAbstractItemView, QGridLayout
)
from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QIcon, QSyntaxHighlighter, QTextCharFormat, QColor

import sms_templates as st
import sms_gateway as gw
import theme_fx_qt as tfx

from license_gate import LICENSE, change_key, ensure_license
from license_client import days_left

ICON_PATH = Path(__file__).with_name("icon.ico")
APP_DIR = Path.home() / "SMSExcelKDEConnect"
APP_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = APP_DIR / "history.sqlite3"
UI_SETTINGS_FILE = APP_DIR / "ui_settings.json"   # giao diện sáng/tối người dùng chọn
SEND_SETTINGS_FILE = APP_DIR / "send_settings.json"   # số giây chờ giữa 2 tin (nhớ giữa các lần mở tool, như bản Android)
DEFAULT_DELAY, MIN_DELAY, MAX_DELAY = 5, 5, 300


def load_delay() -> int:
    try:
        value = int(json.loads(SEND_SETTINGS_FILE.read_text(encoding="utf-8"))["delay"])
    except (OSError, ValueError, KeyError, TypeError):
        return DEFAULT_DELAY
    return min(max(value, MIN_DELAY), MAX_DELAY)


def save_delay(value: int) -> None:
    try:
        SEND_SETTINGS_FILE.write_text(json.dumps({"delay": int(value)}), encoding="utf-8")
    except OSError:
        pass

# ==========================================
# ALIAS CỘT EXCEL
# ==========================================
# Cột thông tin khách (hoten, sdt, mahd, han, sotien, songay) lấy từ st.FIELD_ALIASES để khớp với biến {…} trong mẫu
EMAIL_ALIASES   = {"email", "e-mail", "t24_email", "địa chỉ email"}
MESSAGE_ALIASES = {"nội dung", "noi dung", "nội dung tin nhắn", "noi dung tin nhan", "tin nhắn", "tin nhan", "message", "sms"}


# Mẫu Excel chuẩn (dùng chung cho các tool)
EXPORT_HEADERS = ["Họ và tên", "Mã hợp đồng", "Số ngày quá hạn", "Số tiền thanh toán", "Số điện thoại",
                  "Email", "Hạn thanh toán", "Nội dung", "Trạng thái"]


norm = st.norm   # viết thường + gộp khoảng trắng (dùng chung với sms_templates)

# ==========================================
# DATABASE
# ==========================================
def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sms_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                phone TEXT NOT NULL,
                recipient_name TEXT,
                case_code TEXT,
                message TEXT NOT NULL,
                status TEXT NOT NULL,
                details TEXT
            )
        """)

def log_sms(row, status, details=""):
    """Ghi 1 dòng lịch sử, trả về id dòng (để báo 'tới máy' về sau sửa đúng dòng đó thay vì thêm dòng thứ 2)."""
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "INSERT INTO sms_history(created_at, phone, recipient_name, case_code, message, status, details) VALUES(?,?,?,?,?,?,?)",
            (datetime.now().isoformat(timespec="seconds"), row["phone"], row["name"], row["case"], row.get("rendered", row["message"]), status, details)
        )
        return cur.lastrowid


def update_log(log_id, status, details=""):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("UPDATE sms_history SET status = ?, details = ? WHERE id = ?", (status, details, log_id))

# ==========================================
# ĐỌC EXCEL
# ==========================================
def row_value(row, name):
    """Giá trị biến {name} của 1 dòng; None nếu file Excel không có cột tương ứng."""
    field = st.field_for(name)
    value = row["fields"].get(field if field else st.norm(name))
    return st.DEFAULT_CONTACT_PHONE if value is None and field == "lh" else value


SEND_OPTIONS = {"no_accent": True}


def render_text(template: str, value):
    """Điền dữ liệu; gửi GSM-7 không dấu cho ít SMS nhất (tin dài máy tự ghép nhiều SMS)."""
    text = st.fill(template, value)
    return st.remove_accents(text) if SEND_OPTIONS["no_accent"] else text


def render_message(row):
    """Nội dung sẽ gửi: thay {hoten}, {mahd}... và {tên cột bất kỳ} bằng dữ liệu của dòng."""
    return render_text(row["message"], lambda name: row_value(row, name))


def load_excel(path, templates=()):
    """Đọc Excel. Ô Nội dung trống -> tự gán mẫu theo số ngày quá hạn; ô ghi đúng tên mẫu -> dùng mẫu đó."""
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    rows = ws.iter_rows(values_only=True)
    try:
        originals = [str(x).strip() if x is not None else "" for x in next(rows)]
    except StopIteration:
        wb.close()
        raise ValueError("File Excel không có dữ liệu.")
    headers = [norm(x) for x in originals]

    def find_col(aliases):
        for i, h in enumerate(headers):
            if h in aliases:
                return i
        return None

    canon = {f: find_col(set(names)) for f, names in st.FIELD_ALIASES.items()}
    canon["email"] = find_col(EMAIL_ALIASES)
    mcol = find_col(MESSAGE_ALIASES)
    tcol = find_col({"trạng thái", "trang thai"})

    missing = [label for f, label in (("sdt", "Số điện thoại"), ("hoten", "Họ tên khách hàng"),
                                      ("mahd", "Mã hợp đồng")) if canon[f] is None]
    if missing:
        wb.close()
        raise ValueError("Thiếu cột bắt buộc: " + ", ".join(missing))

    canon = {k: v for k, v in canon.items() if v is not None}
    skip = set(canon.values()) | ({mcol} if mcol is not None else set())
    skip |= {i for i, h in enumerate(headers) if h in st.IGNORED_COLUMNS}
    chips = [(k, st.PLACEHOLDER_LABELS[k]) for k in st.PLACEHOLDER_LABELS
             if k in canon or k == "lh" or (k == "han" and "songay" in canon)]
    chips += [(originals[i], originals[i]) for i, h in enumerate(headers) if h and i not in skip]

    result = []
    for excel_row, values in enumerate(rows, start=2):
        if not values or not any(v is not None and str(v).strip() for v in values):
            continue
        def cell(idx):
            return "" if idx is None or idx >= len(values) else st.format_cell(values[idx])

        fields = {h: cell(i) for i, h in enumerate(headers) if h and i not in skip}
        for key, i in canon.items():
            fields[key] = cell(i)
        if not any(fields.get(field, "").strip() for field in ("hoten", "mahd", "sdt")):
            continue
        if not fields.get("lh"):
            fields["lh"] = st.DEFAULT_CONTACT_PHONE
        if "han" not in canon and "songay" in canon:
            fields["han"] = st.derive_due(fields["songay"])
        for money_field in ("sotien", "tongduno"):
            if money_field in fields:
                fields[money_field] = st.format_money(fields[money_field])
        if "sotien" in fields and not fields["sotien"]:
            fields["sotien"] = "0"
        phone = fields["sdt"]
        if len(re.sub(r"\D", "", phone)) == 9 and phone.isdigit():   # Excel bỏ mất số 0 đầu
            phone = fields["sdt"] = "0" + phone

        message, template = cell(mcol), ""
        if message:
            tpl = st.find_template(templates, message)
        else:
            days = st.days_overdue(fields.get("songay", ""), fields.get("han", ""))
            tpl = st.auto_template(templates, days)
        if tpl:
            template = tpl["name"] + ("" if message else " (tự động)")
            message = tpl["text"]
        elif message:
            template = "Excel"

        row = {
            "excel_row": excel_row, "phone": phone, "name": fields["hoten"],
            "case": fields["mahd"], "due": fields.get("han", ""), "amount": fields.get("sotien", ""),
            "days": fields.get("songay", ""),
            "message": message, "fields": fields, "template": template,
            "selected": True, "status": "Chưa gửi", "detail": "",
        }
        mark = norm(cell(tcol))
        if mark in DONE_MARKS:   # file kết quả lần trước: đã gửi thì không gửi lại
            row["status"] = gw.STATE_LABELS["Delivered"] if mark in DELIVERED_MARKS else gw.STATE_LABELS["Sent"]
            row["selected"] = False
        elif mark in UNCONFIRMED_MARKS:   # chưa rõ đã tới khách chưa -> bỏ tích, kiểm tra trước khi gửi lại
            row["status"], row["selected"] = UNCONFIRMED, False
        update_row_check(row)
        result.append(row)
    wb.close()
    return result, chips


def update_row_check(row):
    """Tính lại nội dung gửi + lỗi của 1 dòng (sau khi import / gán mẫu / sửa nội dung)."""
    row["rendered"] = render_message(row)
    row["error"] = validate_row(row["phone"], row["name"], row["case"], row["rendered"])
    missing = st.unresolved(row["message"], lambda name: row_value(row, name))
    if missing:
        row["error"] = "; ".join(filter(None, [row["error"], "Không có cột: " + ", ".join(missing)]))
    empty = [p for p in st.missing_values(row["message"], lambda name: row_value(row, name)) if p not in missing]
    if empty:
        row["error"] = "; ".join(filter(None, [row["error"], "Thiếu dữ liệu: " + ", ".join(empty)]))


def validate_row(phone, name, case, message, due="", amount=""):
    problems = []
    digits = re.sub(r"\D", "", phone)
    if not phone: problems.append("Thiếu SĐT")
    elif len(digits) < 9 or len(digits) > 15: problems.append("SĐT sai định dạng")
    if not name: problems.append("Thiếu tên")
    if not case: problems.append("Thiếu mã HĐ")
    if not message: problems.append("Chưa có nội dung (gán mẫu)")
    return "; ".join(problems)

DELIVERED_MARKS = {"đã nhận", "da nhan", "đã tới máy", "da toi may"}
DONE_MARKS = {"đã gửi", "da gui", "đã gửi đi", "da gui di", "thành công", "thanh cong"} | DELIVERED_MARKS
SENDING_LABELS = {"Đang chờ điện thoại", "Điện thoại đang gửi", "Đang hủy"}


UNCONFIRMED = "Chưa xác nhận"   # đã giao cho điện thoại nhưng chưa biết kết quả -> có thể khách đã nhận
NOT_DELIVERED = "Không tới máy"   # đã gửi đi nhưng nhà mạng báo không tới máy khách
RETRY_STATUSES = {"Lỗi", "Thất bại", "Đã hủy"}   # chắc chắn chưa gửi -> giữ tích để gửi lại
# Đọc lại file kết quả: "Đang gửi" (xuất Excel giữa lúc gửi) = đã giao cho điện thoại -> coi như chưa xác nhận
UNCONFIRMED_MARKS = {"chưa xác nhận", "chua xac nhan", "đang gửi", "dang gui"}


ROW_BG, ROW_FG = "#000000", "#ffffff"
FAIL_BG = "#c62828"   # nền đỏ cho dòng không gửi được (giống tool Zalo / Email)


def row_bg(r):
    """Dòng gửi lỗi / thất bại / bị hủy (chắc chắn chưa gửi) -> nền đỏ."""
    return FAIL_BG if r.get("status") in RETRY_STATUSES or r.get("status") == NOT_DELIVERED else ROW_BG


def status_display(status):
    """Chữ hiện trên bảng: như sent_label, dòng lỗi thêm lý do -> 'Chưa gửi (Thất bại)'. Excel vẫn ghi sent_label."""
    label = sent_label(status)
    return f"{label} ({status})" if status in RETRY_STATUSES else label


def sent_label(status):
    """Trạng thái hiện cho người dùng / ghi ra Excel (giống app điện thoại): Đã gửi đi (SIM đã gửi, CHƯA chắc
    khách nhận) / Đã tới máy / Không tới máy / Đang gửi / Chưa xác nhận / Chưa gửi."""
    if status == gw.STATE_LABELS["Delivered"]:
        return "Đã tới máy"
    if status == gw.STATE_LABELS["Sent"]:
        return "Đã gửi đi"
    if status in (UNCONFIRMED, NOT_DELIVERED):
        return status
    return "Đang gửi" if status in SENDING_LABELS else "Chưa gửi"


# ==========================================
# SMS GATEWAY (điện thoại & máy tính không cần chung mạng)
# ==========================================
GATEWAY_APP_URL = "https://sms-gate.app"
POLL_SECONDS = 3          # bao lâu hỏi lại trạng thái tin 1 lần
FINAL_WAIT_SECONDS = 60   # gửi xong tin cuối, chờ thêm tối đa bấy nhiêu giây để nhận trạng thái
DELIVERY_POLL_SECONDS = 15     # tin đã gửi đi: bao lâu hỏi lại 1 lần xem đã tới máy khách chưa
DELIVERY_TRACK_SECONDS = 600   # quá bấy nhiêu giây chưa có báo tới máy thì thôi theo dõi (vẫn là "Đã gửi đi")


class SMSWorker(QThread):
    # (chỉ số dòng, trạng thái, chi tiết, đã chốt?) — mỗi dòng nhận đúng 1 lần final=True
    progress_signal = Signal(int, str, str, bool)
    finished_signal = Signal()
    countdown_signal = Signal(int)   # số giây còn chờ trước tin kế tiếp (0 = hết chờ)
    stopping_signal = Signal(int)    # đã bấm Dừng: còn bấy nhiêu tin chờ điện thoại báo kết quả

    def __init__(self, settings, rows, delay_seconds):
        super().__init__()
        self.client = gw.GatewayClient(settings)
        self.rows = rows
        self.delay_seconds = delay_seconds
        self.is_running = True   # False = bấm Dừng: không gửi tin mới, nhưng vẫn chờ kết quả tin đã gửi
        self.abort = False       # True = đóng tool: thoát ngay, không chờ kết quả
        self.pending = {}   # chỉ số dòng -> (mã tin, nhãn hiện tại)
        self.delivery = {}  # dòng đã chốt "Đã gửi", còn chờ báo tới máy: chỉ số dòng -> (mã tin, lúc bắt đầu chờ)
        self._clock = 0     # số giây đã chờ trong lượt gửi (không dùng giờ thật: test chạy không chờ)
        self._last_delivery_poll = None

    @staticmethod
    def _describe(msg):
        """Như gw.describe nhưng 'Đã gửi' (Sent) cũng là chốt: không chờ báo 'Đã nhận' (nhiều nhà mạng không
        trả báo cáo) để danh sách chờ không phình ra làm chậm nhịp gửi."""
        label, error, final = gw.describe(msg)
        return label, error, final or label in gw.SUCCESS_LABELS

    def _poll(self):
        for idx, (msg_id, _label) in list(self.pending.items()):
            if self.abort:
                return
            try:
                label, error, final = self._describe(self.client.state(msg_id))
            except gw.GatewayError:
                continue   # lỗi mạng tạm thời -> lần sau hỏi lại
            if final:
                del self.pending[idx]
                self._watch_delivery(idx, msg_id, label)
                self.progress_signal.emit(idx, label, error or f"id={msg_id}", True)
            elif label != self.pending[idx][1]:
                self.pending[idx] = (msg_id, label)
                self.progress_signal.emit(idx, label, f"id={msg_id}", False)

    def _watch_delivery(self, idx, msg_id, label):
        if label == gw.STATE_LABELS["Sent"]:
            self.delivery[idx] = (msg_id, self._clock)

    def _poll_delivery(self):
        """Tin đã gửi đi: hỏi thưa (mỗi DELIVERY_POLL_SECONDS) xem nhà mạng báo tới / không tới máy khách.
        Dòng đã chốt lúc "Đã gửi" nên ở đây chỉ cập nhật trạng thái (final=False)."""
        if self._last_delivery_poll is not None and self._clock - self._last_delivery_poll < DELIVERY_POLL_SECONDS:
            return
        self._last_delivery_poll = self._clock
        for idx, (msg_id, since) in list(self.delivery.items()):
            if self.abort:
                return
            if self._clock - since > DELIVERY_TRACK_SECONDS:
                del self.delivery[idx]
                continue
            try:
                label, error, _final = gw.describe(self.client.state(msg_id))
            except gw.GatewayError:
                continue
            if label == gw.STATE_LABELS["Delivered"]:
                del self.delivery[idx]
                self.progress_signal.emit(idx, label, f"id={msg_id}", False)
            elif label == gw.STATE_LABELS["Failed"]:
                del self.delivery[idx]
                self.progress_signal.emit(idx, NOT_DELIVERED, error or "Nhà mạng báo tin không tới máy khách", False)

    def _wait(self, seconds, final=False):
        """Chờ (từng giây, để đếm ngược), cứ POLL_SECONDS giây hỏi trạng thái các tin đã gửi 1 lần.
        Chờ giữa 2 tin: bấm Dừng là thôi chờ. Chờ cuối (final): dừng sớm khi đã có kết quả; nếu đã bấm Dừng thì
        chỉ chờ các tin chưa biết gửi được hay lỗi, không chờ báo tới máy khách."""
        waited = since_poll = 0
        while waited < seconds and not self.abort and (final or self.is_running):
            if final:
                if not self.pending and (not self.is_running or not self.delivery):
                    return
                if not self.is_running:
                    self.stopping_signal.emit(len(self.pending))
            else:
                self.countdown_signal.emit(seconds - waited)
            step = min(1, seconds - waited)
            self.msleep(int(step * 1000))
            waited += step
            since_poll += step
            self._clock += step
            if since_poll >= POLL_SECONDS or waited >= seconds:
                since_poll = 0
                self._poll()
                self._poll_delivery()
        if not final:
            self.countdown_signal.emit(0)

    def run(self):
        for idx, r in enumerate(self.rows):
            if not self.is_running:
                break
            try:
                msg = self.client.send(r["phone"], r["rendered"])
                label, error, final = self._describe(msg)
                if final:
                    self._watch_delivery(idx, msg["id"], label)
                    self.progress_signal.emit(idx, label, error or f"id={msg['id']}", True)
                else:
                    self.pending[idx] = (msg["id"], label)
                    self.progress_signal.emit(idx, label, f"id={msg['id']}", False)
            except gw.GatewayError as e:
                self.progress_signal.emit(idx, "Lỗi", str(e), True)
                if e.fatal:   # sai tài khoản / mất mạng -> các tin sau cũng sẽ lỗi
                    break
            if idx < len(self.rows) - 1 and self.is_running:
                self._wait(self.delay_seconds)

        # Chờ thêm để biết kết quả các tin đã gửi (dừng sớm nếu đã có hết). Bấm Dừng cũng chờ: tin đã giao cho
        # điện thoại phải báo gửi được / lỗi rồi tool mới dừng hẳn. Chỉ đóng tool (abort) mới bỏ qua.
        self._wait(FINAL_WAIT_SECONDS, final=True)
        for idx, (msg_id, label) in self.pending.items():
            if label not in gw.SUCCESS_LABELS:
                label = UNCONFIRMED   # điện thoại chưa báo lại: kiểm tra trước khi gửi lại để tránh trùng
            self.progress_signal.emit(idx, label, f"id={msg_id}", True)
        self.pending.clear()
        self.finished_signal.emit()


class GatewayCheckWorker(QThread):
    """Gọi /devices ngoài luồng giao diện (mạng chậm không làm treo tool)."""
    done = Signal(object, str)   # (danh sách thiết bị | None, lỗi)

    def __init__(self, settings):
        super().__init__()
        self.settings = settings

    def run(self):
        try:
            self.done.emit(gw.GatewayClient(self.settings).devices(), "")
        except gw.GatewayError as e:
            self.done.emit(None, str(e))


class GatewayDialog(QDialog):
    """Nhập Username/Password của app SMS Gateway, bấm 'Kiểm tra & Lưu' -> gọi thử máy chủ rồi mới lưu."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Kết nối điện thoại (SMS Gateway)")
        self.setMinimumWidth(560)
        self.worker = None
        s = gw.load_settings()

        lay = QVBoxLayout(self)
        guide = QLabel(
            "<b>Cài 1 lần trên điện thoại Android:</b><br>"
            f"1. Cài app <b>SMS Gateway for Android</b> (<a href='{GATEWAY_APP_URL}'>{GATEWAY_APP_URL}</a>), "
            "cấp quyền gửi SMS.<br>"
            "2. Trong app bật <b>Cloud server</b> → bấm <b>Online</b>. App hiện <b>Username</b> và <b>Password</b>.<br>"
            "3. Nhập 2 thông tin đó vào đây. Điện thoại và máy tính <b>không cần chung Wi-Fi</b>.<br>"
            "4. Trên điện thoại: tắt <b>tối ưu hóa pin</b> cho app để app luôn chạy nền.")
        guide.setOpenExternalLinks(True)
        guide.setWordWrap(True)
        lay.addWidget(guide)

        grid = QGridLayout()
        self.e_user = QLineEdit(s["username"])
        self.e_pass = QLineEdit(s["password"])
        self.e_pass.setEchoMode(QLineEdit.Password)
        self.e_server = QLineEdit(s["server"])
        self.e_server.setToolTip("Để mặc định nếu dùng Cloud server. Chỉ đổi khi tự dựng máy chủ riêng.")
        grid.addWidget(QLabel("Username:"), 0, 0)
        grid.addWidget(self.e_user, 0, 1)
        grid.addWidget(QLabel("Password:"), 1, 0)
        grid.addWidget(self.e_pass, 1, 1)
        grid.addWidget(QLabel("Máy chủ:"), 2, 0)
        grid.addWidget(self.e_server, 2, 1)
        lay.addLayout(grid)

        self.device_combo = QComboBox()
        self.device_combo.setVisible(False)
        lay.addWidget(self.device_combo)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        lay.addWidget(self.msg)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("Hủy")
        cancel.clicked.connect(self.reject)
        self.check_btn = QPushButton("Kiểm tra && Lưu")
        self.check_btn.clicked.connect(self.check)
        btns.addWidget(cancel)
        btns.addWidget(self.check_btn)
        lay.addLayout(btns)
        self.devices = None
        for e in (self.e_user, self.e_pass, self.e_server):
            e.textEdited.connect(self._reset_devices)

    def _reset_devices(self):
        """Sửa tài khoản / máy chủ sau khi đã tải danh sách điện thoại -> phải kiểm tra lại từ đầu."""
        if self.devices is not None:
            self.devices = None
            self.device_combo.clear()
            self.device_combo.setVisible(False)
            self.msg.setText("Thông tin đã đổi - bấm 'Kiểm tra & Lưu' để kiểm tra lại.")

    def _settings(self):
        dev = self.device_combo.currentData() if self.device_combo.isVisible() else None
        return {"server": self.e_server.text().strip() or gw.DEFAULT_SERVER,
                "username": self.e_user.text().strip(), "password": self.e_pass.text().strip(),
                "device_id": (dev or {}).get("id", ""), "device_name": (dev or {}).get("name", "")}

    def check(self):
        s = self._settings()
        if not s["username"] or not s["password"]:
            self.msg.setText("<span style='color:#f44336'>Nhập đủ Username và Password.</span>")
            return
        # Đã kiểm tra & đang chọn điện thoại (tài khoản có nhiều máy) -> lưu luôn
        if self.devices and self.device_combo.isVisible():
            self._save(s)
            return
        self.check_btn.setEnabled(False)
        self.msg.setText("Đang kết nối máy chủ…")
        self.worker = GatewayCheckWorker(s)
        self.worker.done.connect(self._checked)
        self.worker.start()

    def _checked(self, devices, error):
        if not self.isVisible():   # đã bấm Hủy trong lúc đang kiểm tra -> không tự lưu / hiện thông báo
            return
        self.check_btn.setEnabled(True)
        if devices is None:
            self.msg.setText(f"<span style='color:#f44336'>{error}</span>")
            return
        if not devices:
            self.msg.setText("<span style='color:#f0ad4e'>Đăng nhập được nhưng chưa thấy điện thoại nào. "
                             "Mở app trên điện thoại, bấm Online rồi thử lại.</span>")
            return
        self.devices = devices
        if len(devices) > 1:
            self.device_combo.clear()
            for d in devices:
                self.device_combo.addItem(f"{d.get('name') or d.get('id')} — {gw.last_seen_text(d)}", d)
            self.device_combo.setVisible(True)
            self.msg.setText("Tài khoản có nhiều điện thoại: chọn máy dùng để gửi rồi bấm 'Kiểm tra & Lưu'.")
            return
        s = self._settings()
        s["device_id"], s["device_name"] = devices[0].get("id", ""), devices[0].get("name", "")
        self._save(s)

    def _save(self, s):
        try:
            gw.save_settings(s)
        except OSError as e:
            self.msg.setText(f"<span style='color:#f44336'>Không lưu được cài đặt: {e}</span>")
            return
        QMessageBox.information(self, "Kết nối thành công",
                                f"Đã kết nối điện thoại: {s['device_name'] or s['device_id'] or 'mặc định'}.\n"
                                "Từ giờ mở tool là gửi được, không phải kết nối lại.")
        self.accept()


# ==========================================
# MẪU TIN NHẮN
# ==========================================
COLOR_OK, COLOR_WARN = "#4caf50", "#f0ad4e"
CHIPS_PER_ROW = 4


class PlaceholderHighlighter(QSyntaxHighlighter):
    """Tô xanh biến {…} có dữ liệu, đỏ nếu file Excel không có cột đó."""

    def __init__(self, document, resolve):
        super().__init__(document)
        self.resolve = resolve
        self.ok = QTextCharFormat()
        self.ok.setForeground(QColor("#5dade2"))
        self.bad = QTextCharFormat()
        self.bad.setForeground(QColor("#ff6b6b"))

    def highlightBlock(self, text):
        for m in st.PLACEHOLDER_RE.finditer(text):
            value = self.resolve(m.group(1))
            fmt = self.ok if value is not None and str(value).strip() else self.bad
            self.setFormat(m.start(), m.end() - m.start(), fmt)


class SmsTextDialog(QDialog):
    """Popup soạn tin: nhập/sửa mẫu (có ô tên) hoặc sửa nội dung riêng 1 khách (có ô 'Dùng mẫu').
    on_save(name, text) trả False để giữ popup mở (vd trùng tên)."""

    def __init__(self, parent, title, header, text, on_save, resolve, chips, preview_label,
                 name=None, readonly=False, templates_list=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(720, 640)
        self.on_save = on_save
        self.resolve = resolve
        self.picked = None   # tên mẫu chọn qua ô "Dùng mẫu"
        lay = QVBoxLayout(self)

        if header:
            lay.addWidget(QLabel(header))
        self.name_edit = None
        if name is not None:
            lay.addWidget(QLabel("Tên mẫu:"))
            self.name_edit = QLineEdit(name)
            self.name_edit.setPlaceholderText("Để trống: mẫu mới tự đặt tên, mẫu cũ giữ tên cũ")
            lay.addWidget(self.name_edit)
        if templates_list and not readonly:
            pick = QHBoxLayout()
            pick.addWidget(QLabel("Dùng mẫu:"))
            self.combo = QComboBox()
            self.combo.addItem("— Chọn mẫu —", None)
            for t in templates_list:
                self.combo.addItem(t["name"], t["text"])
            self.combo.currentIndexChanged.connect(self._pick)
            pick.addWidget(self.combo, 1)
            lay.addLayout(pick)

        grid = QGridLayout()
        grid.addWidget(QLabel("Chèn:"), 0, 0)
        for i, (key, label) in enumerate(chips):
            b = QPushButton(f"+ {label}")
            b.setEnabled(not readonly)
            b.clicked.connect(lambda _=False, k=key: self._insert("{%s}" % k))
            grid.addWidget(b, i // CHIPS_PER_ROW, 1 + i % CHIPS_PER_ROW)
        lay.addLayout(grid)
        hint = QLabel(st.PLACEHOLDER_HINT + "\n(chữ xanh = đã nối dữ liệu khách, chữ đỏ = file không có cột này)")
        hint.setStyleSheet("color: gray; font-size: 11px;")
        lay.addWidget(hint)

        self.txt = QPlainTextEdit(text)
        self.txt.setReadOnly(readonly)
        self.highlighter = PlaceholderHighlighter(self.txt.document(), resolve)
        self.txt.textChanged.connect(self._update_preview)
        lay.addWidget(self.txt, 1)

        tools = QHBoxLayout()
        self.counter = QLabel()
        tools.addWidget(self.counter, 1)
        if not readonly:
            strip = QPushButton("Bỏ dấu")
            strip.setToolTip("Bỏ dấu tiếng Việt trong nội dung.")
            strip.clicked.connect(lambda: self.txt.setPlainText(st.remove_accents(self.txt.toPlainText())))
            tools.addWidget(strip)
        lay.addLayout(tools)

        lay.addWidget(QLabel(preview_label))
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        lay.addWidget(self.preview, 1)

        buttons = QHBoxLayout()
        if readonly:
            warn = QLabel("Đang gửi tin - chỉ xem, không sửa được")
            warn.setStyleSheet(f"color: {COLOR_WARN};")
            buttons.addWidget(warn)
        buttons.addStretch()
        if not readonly:
            save = QPushButton("Lưu")
            save.clicked.connect(self._save)
            buttons.addWidget(save)
        cancel = QPushButton("Hủy")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        lay.addLayout(buttons)
        self._update_preview()

    def _pick(self, i):
        text = self.combo.itemData(i)
        if text is not None:
            self.txt.setPlainText(text)
            self.picked = self.combo.itemText(i)

    def _insert(self, text):
        self.txt.insertPlainText(text)
        self.txt.setFocus()

    def _update_preview(self):
        raw = self.txt.toPlainText().strip()
        filled = render_text(raw, self.resolve)
        self.preview.setPlainText(filled)
        missing = st.missing_values(raw, self.resolve)
        chars, parts, unicode = st.sms_info(filled)
        ok = not missing
        state = "Hợp lệ" if ok else "Chưa hợp lệ"
        detail = f"{chars} ký tự · {parts} SMS · {'Unicode' if unicode else 'GSM-7'}"
        if parts > 1:
            detail += " · tin dài, tính phí nhiều SMS"
        if missing:
            detail += " · thiếu " + ", ".join(dict.fromkeys(missing))
        self.counter.setText(f"{state}: {detail}")
        self.counter.setStyleSheet("" if ok and parts == 1 else f"color: {COLOR_WARN};")

    def _save(self):
        text = self.txt.toPlainText().strip()
        name = self.name_edit.text().strip() if self.name_edit else self.picked
        if not text:   # ô tên mẫu để trống: on_save tự đặt tên (mẫu mới) hoặc giữ tên cũ (sửa mẫu)
            QMessageBox.warning(self, "Cảnh báo", "Chưa nhập nội dung tin nhắn")
            return
        if self.on_save(name, text) is False:
            return
        self.accept()


class TemplatePanel(QFrame):
    """Cột phải: mẫu tin nhắn - sao chép, áp dụng cho khách đang chọn, random, thêm/sửa/xóa."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.templates = st.load()
        self.bodies = []
        self.setFixedWidth(340)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 0, 0, 0)
        title = QLabel("Mẫu tin nhắn")
        title.setStyleSheet("font-size: 16px; font-weight: bold;")
        title.setAlignment(Qt.AlignCenter)
        lay.addWidget(title)
        hint = QLabel(st.PLACEHOLDER_HINT)
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray; font-size: 11px;")
        lay.addWidget(hint)
        self.customer = QLabel()
        self.customer.setWordWrap(True)
        lay.addWidget(self.customer)

        self.group = "notice"
        tabs = QHBoxLayout()
        self.group_btns = {}
        for key, label in st.GROUPS.items():
            b = QPushButton(label)
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, k=key: self.set_group(k))
            tabs.addWidget(b)
            self.group_btns[key] = b
        lay.addLayout(tabs)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        lay.addWidget(self.scroll, 1)

        add = QPushButton("+ Nhập mẫu mới")
        add.clicked.connect(self.add)
        lay.addWidget(add)
        rnd = QPushButton("🎲 Random mẫu cho người nhận")
        rnd.setStyleSheet("background:#d35400; color:white;")
        rnd.clicked.connect(lambda: self.win.random_templates(   # chỉ random trong tab đang mở
            [t for t in self.templates if t.get("group", "normal") == self.group]))
        lay.addWidget(rnd)
        self.render()

    def set_group(self, key):
        self.group = key
        self.render()

    def render(self):
        for key, b in self.group_btns.items():
            active = key == self.group
            b.setChecked(active)
            color = {"notice": "#1f6aa5", "request": "#b7791f", "warning": "#c0392b"}[key]
            b.setStyleSheet(f"background:{color}; color:white; font-weight:bold;" if active else "")
        holder = QWidget()
        v = QVBoxLayout(holder)
        v.setContentsMargins(2, 2, 2, 2)
        self.bodies = []
        for i, t in enumerate(self.templates):
            if t.get("group", "normal") != self.group:
                continue
            card = QFrame()
            card.setObjectName("card")
            card.setStyleSheet("#card { border: 1px solid rgba(128, 128, 128, 110); border-radius: 8px; }")   # hợp cả sáng/tối
            c = QVBoxLayout(card)
            name = QLabel(t["name"])
            name.setStyleSheet("font-weight: bold;")
            c.addWidget(name)
            body = QLabel()
            body.setWordWrap(True)
            body.setStyleSheet("font-size: 12px;")
            c.addWidget(body)
            self.bodies.append((body, t))
            row = QHBoxLayout()
            actions = [("Sao chép", self.copy), ("Áp dụng", self.apply), ("Sửa", self.edit), ("Xóa", self.remove)]
            for text, cmd in actions:
                b = QPushButton(text)
                b.setMinimumWidth(10)
                b.setStyleSheet("padding: 3px 4px;")
                b.clicked.connect(lambda _=False, f=cmd, n=i: f(n))
                row.addWidget(b)
            c.addLayout(row)
            v.addWidget(card)
        v.addStretch()
        self.scroll.setWidget(holder)
        self.update_customer()

    def _resolve(self):
        r = self.win.current_customer()
        return (lambda name: row_value(r, name)) if r else (lambda name: None)

    def update_customer(self):
        r = self.win.current_customer()
        if r:
            self.customer.setText(f"Khách đang chọn (dòng {r['excel_row']}): {r['name'] or '-'}\n"
                                  f"HĐ {r['case'] or '-'} · tối thiểu {r['amount'] or '-'}đ · "
                                  f"dư nợ {row_value(r, 'dn') or '-'}đ · hạn {r['due'] or '-'}")
            self.customer.setStyleSheet(f"color: {COLOR_OK};")
        else:
            self.customer.setText("Chưa chọn khách - bấm vào 1 dòng trong bảng để điền thông tin vào mẫu")
            self.customer.setStyleSheet(f"color: {COLOR_WARN};")
        resolve = self._resolve()
        for label, t in self.bodies:
            text = st.fill(t["text"], resolve)
            if SEND_OPTIONS["no_accent"]:
                text = st.remove_accents(text)
            chars, parts, unicode = st.sms_info(text)
            encoding = "Unicode" if unicode else "GSM-7"
            missing = st.missing_values(t["text"], resolve)
            validity = f"{chars} ký tự · {parts} SMS · {encoding}"
            if parts > 1:
                validity += " · cảnh báo nhiều SMS"
            if missing:
                validity += " · thiếu " + ", ".join(dict.fromkeys(missing))
            label.setText((text if len(text) <= 220 else text[:220] + "…")
                          + f"\n[{validity}]")

    def _save(self):
        try:
            st.save(self.templates)
        except OSError as e:
            QMessageBox.critical(self, "Lỗi lưu mẫu", f"Không lưu được mẫu:\n{e}")
        self.render()

    def _name_taken(self, name, skip=None):
        if any(t is not skip and t["name"] == name for t in self.templates):
            QMessageBox.warning(self, "Trùng tên", "Tên mẫu đã tồn tại. Hãy chọn tên khác.")
            return True
        if name in st.LEGACY_DEFAULT_NAMES:   # tên mẫu cũ đã bỏ: lúc đọc file sẽ bị bỏ -> mẫu tự biến mất
            QMessageBox.warning(self, "Trùng tên", "Tên này trùng tên mẫu cũ đã bỏ. Hãy chọn tên khác.")
            return True
        return False

    def copy(self, i):
        t = self.templates[i]
        text = st.fill(t["text"], self._resolve())
        QApplication.clipboard().setText(st.remove_accents(text) if SEND_OPTIONS["no_accent"] else text)
        r = self.win.current_customer()
        self.win.status_label.setText(f"Đã sao chép mẫu \"{t['name']}\"" + (f" cho {r['name']}" if r else ""))

    def apply(self, i):
        self.win.apply_template(self.templates[i])

    def add(self):
        def on_save(name, text):
            name = name or st.auto_name(self.templates, self.group)   # để trống -> "<nhóm> N" (giống bản Android)
            if self._name_taken(name):
                return False
            self.templates.append({"name": name, "text": text, "group": self.group})
            self._save()

        SmsTextDialog(self, f"Nhập mẫu mới ({st.GROUPS[self.group]})", "", "", on_save, name="", **self.win.template_context()).exec()

    def edit(self, i):
        t = self.templates[i]

        def on_save(name, text):
            name = name or t["name"]   # xóa trống tên khi sửa -> giữ tên cũ
            if self._name_taken(name, skip=t):
                return False
            t.update(name=name, text=text)
            self._save()

        SmsTextDialog(self, "Sửa mẫu", "", t["text"], on_save, name=t["name"], **self.win.template_context()).exec()

    def remove(self, i):
        if QMessageBox.question(self, "Xóa mẫu", f"Xóa mẫu \"{self.templates[i]['name']}\"?") == QMessageBox.Yes:
            del self.templates[i]
            self._save()


# ==========================================
# GIAO DIỆN CHÍNH
# ==========================================
class MainWindow(QMainWindow):
    def __init__(self, license_info):
        super().__init__()
        self.license_info = license_info
        self.setWindowTitle("SMS Excel • SMS Gateway")
        self.setWindowIcon(QIcon(str(ICON_PATH)))
        self.resize(1280, 780)
        self.rows = []
        self.visible = []   # dòng hiển thị trong bảng -> chỉ số trong self.rows
        self.display_pos = {}   # chỉ số trong self.rows -> dòng hiển thị
        self.chips = list(st.DEFAULT_CHIPS)
        self.check_worker = None
        self.worker = None
        self.closing = False

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)

        # Thông báo key đang dùng + hạn sử dụng
        license_bar = QHBoxLayout()
        self.license_label = QLabel()
        self.license_label.setWordWrap(True)
        license_bar.addWidget(self.license_label, 1)
        # Thanh trượt sáng/tối (☾ trái = tối, ☀ phải = sáng), chuyển màu lan tròn từ đây ra cả cửa sổ
        self.theme_switch = tfx.ThemeSwitch("dark" if isDarkTheme() else "light", lambda m: self.theme.set_theme(m))
        license_bar.addWidget(self.theme_switch)
        self.change_key_btn = QPushButton("🔑 Nhập key mới")
        self.change_key_btn.setToolTip("Nhập key khác cho máy này (vd key gia hạn mới mua)")
        self.change_key_btn.clicked.connect(self.on_change_key)
        license_bar.addWidget(self.change_key_btn)
        layout.addLayout(license_bar)
        self.set_license(license_info)
        self.license_timer = QTimer(self)   # mỗi giờ cập nhật số ngày còn lại / kiểm tra lại key
        self.license_timer.timeout.connect(self.recheck_license)
        self.license_timer.start(60 * 60 * 1000)

        # Top controls
        top = QHBoxLayout()
        self.import_btn = QPushButton("Import Excel…")
        self.import_btn.clicked.connect(self.import_file)
        
        self.phone_btn = QPushButton("📱 Kết nối điện thoại")
        self.phone_btn.setToolTip("Nhập Username/Password của app SMS Gateway trên điện thoại (chỉ cần làm 1 lần)")
        self.phone_btn.clicked.connect(self.open_gateway_settings)
        self.phone_label = QLabel("")

        self.history_btn = QPushButton("Xem lịch sử")
        self.history_btn.clicked.connect(self.show_history)

        self.export_btn = QPushButton("Xuất Excel")
        self.export_btn.clicked.connect(self.export_to_excel)

        top.addWidget(self.import_btn)
        top.addWidget(self.phone_btn)
        top.addWidget(self.phone_label)
        top.addWidget(self.history_btn)
        top.addWidget(self.export_btn)
        top.addStretch()
        self.file_label = QLabel("Chưa chọn file")
        top.addWidget(self.file_label)
        layout.addLayout(top)

        # Info
        info = QLabel("Excel: Số điện thoại | Họ tên | Mã HĐ | Hạn thanh toán | Số tiền | Nội dung (không bắt buộc - dùng mẫu bên phải). Bấm 1 dòng (Ctrl/Shift chọn nhiều) rồi 'Áp dụng' mẫu · Nhấp đúp để sửa tin riêng.")
        layout.addWidget(info)

        # Search
        self.search = QLineEdit()
        self.search.setPlaceholderText("Tìm kiếm…")
        self.search.textChanged.connect(self.render_table)
        layout.addWidget(self.search)

        # Table
        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels([
            "Gửi", "SĐT", "Họ tên", "Mã hợp đồng", "Hạn thanh toán", 
            "Số tiền", "Nội dung", "Kiểm tra", "Trạng thái"
        ])
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(6, QHeaderView.Stretch)
        for c in (0, 1, 2, 3, 4, 5, 7, 8):
            hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.table.verticalHeader().setDefaultSectionSize(54)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setStyleSheet(
            "QTableWidget { background-color: #000000; color: #ffffff; }"
            "QTableWidget::item { background-color: #000000; color: #ffffff; }"
        )
        self.table.itemSelectionChanged.connect(lambda: self.template_panel.update_customer())
        self.table.cellDoubleClicked.connect(self.on_double_click)
        body = QHBoxLayout()
        body.addWidget(self.table, 1)
        self.template_panel = TemplatePanel(self)
        body.addWidget(self.template_panel)
        layout.addLayout(body, 1)

        # Controls
        controls = QHBoxLayout()
        self.select_all = QPushButton("Chọn tất cả")
        self.select_all.clicked.connect(lambda: self.set_all_selected(True))
        self.select_none = QPushButton("Bỏ chọn")
        self.select_none.clicked.connect(lambda: self.set_all_selected(False))
        controls.addWidget(self.select_all)
        controls.addWidget(self.select_none)
        controls.addStretch()
        self.no_accent = QCheckBox("Gửi không dấu (GSM-7, ít SMS nhất)")
        self.no_accent.setToolTip("Bắt buộc gửi không dấu (GSM-7) để ít SMS nhất. Tin dài vẫn gửi được, tính phí nhiều SMS.")
        self.no_accent.setChecked(True)
        self.no_accent.setEnabled(False)
        controls.addWidget(self.no_accent)

        controls.addWidget(QLabel("Khoảng cách (giây):"))
        self.delay = QSpinBox()
        self.delay.setRange(MIN_DELAY, MAX_DELAY)
        self.delay.setValue(load_delay())
        self.delay.valueChanged.connect(save_delay)
        self.delay.setToolTip("Số giây chờ giữa 2 tin. Khóa khi đang gửi; dừng hẳn (đã có kết quả tin đang gửi) "
                              "thì chỉnh lại được.")
        controls.addWidget(self.delay)
        
        self.preview_btn = QPushButton("Xem trước")
        self.preview_btn.clicked.connect(self.preview_selected)
        self.send_btn = QPushButton("Gửi SMS")
        self.send_btn.clicked.connect(self.confirm_send)
        self.stop_btn = QPushButton("Dừng")
        self.stop_btn.clicked.connect(self.stop_sending)
        self.stop_btn.setEnabled(False)
        
        controls.addWidget(self.preview_btn)
        controls.addWidget(self.send_btn)
        controls.addWidget(self.stop_btn)
        layout.addLayout(controls)

        self.progress = QProgressBar()
        layout.addWidget(self.progress)
        self.status_label = QLabel("Sẵn sàng.")
        layout.addWidget(self.status_label)

        self.update_send_button_state()
        self.refresh_phone_status()

    def _apply_theme(self, mode):
        setThemeMode(mode, save=False)

    def showEvent(self, event):
        super().showEvent(event)
        if not getattr(self, "theme", None):
            self.theme = tfx.ThemeTransition(self, self.centralWidget(), self.theme_switch, UI_SETTINGS_FILE,
                                             apply=self._apply_theme)
            QTimer.singleShot(0, lambda: self.theme.init_titlebar("dark" if isDarkTheme() else "light"))

    def set_license(self, info):
        self.license_info = info
        left = days_left(info)
        if left is None or left > 7:
            bg, fg = "#14532d", "#dcfce7"     # còn hạn
        elif left > 0:
            bg, fg = "#78350f", "#fef3c7"     # sắp hết hạn
        else:
            bg, fg = "#7f1d1d", "#fee2e2"
        self.license_label.setText(LICENSE.status_text(info))
        self.license_label.setStyleSheet(f"background:{bg}; color:{fg}; padding:6px 10px; border-radius:6px;")

    def on_change_key(self):
        if self.worker and self.worker.isRunning():
            QMessageBox.warning(self, "Đang gửi", "Hãy dừng gửi SMS trước khi đổi key.")
            return
        info = change_key(self)
        if info:
            self.set_license(info)

    def recheck_license(self):
        if self.worker and self.worker.isRunning():
            return   # đang gửi thì để lần gửi sau kiểm tra
        info = ensure_license("verify", self)
        if not info:
            self.close()
            return
        self.set_license(info)

    def refresh_phone_status(self):
        """Hiện điện thoại đang kết nối + lần cuối online (gọi máy chủ ngoài luồng giao diện)."""
        s = gw.load_settings()
        if not gw.is_configured(s):
            self.phone_label.setText("<span style='color:#f0ad4e'>Chưa kết nối điện thoại</span>")
            self.status_label.setText("Bấm '📱 Kết nối điện thoại' để nhập tài khoản app SMS Gateway (chỉ 1 lần).")
            return
        self.phone_label.setText("Đang kiểm tra điện thoại…")
        # Lần kiểm tra cũ (cài đặt cũ) còn chạy thì vẫn kiểm tra mới; kết quả cũ về sau sẽ bị bỏ qua
        self.check_gen = getattr(self, "check_gen", 0) + 1
        worker = GatewayCheckWorker(s)
        worker.done.connect(lambda devices, error, s=s, g=self.check_gen:
                            g == self.check_gen and self._phone_checked(s, devices, error))
        self.old_checks = [w for w in getattr(self, "old_checks", []) if w.isRunning()]
        if self.check_worker and self.check_worker.isRunning():
            self.old_checks.append(self.check_worker)   # giữ tham chiếu tới khi luồng cũ chạy xong
        self.check_worker = worker
        worker.start()

    def _phone_checked(self, s, devices, error):
        if devices is None:
            self.phone_label.setText(f"<span style='color:#f44336'>⚠ {error}</span>")
            return
        if s["device_id"]:
            dev = next((d for d in devices if d.get("id") == s["device_id"]), None)
            if not dev and devices:   # vd cài lại app -> điện thoại có mã mới, tool vẫn gửi bằng mã cũ
                self.phone_label.setText("<span style='color:#f44336'>⚠ Điện thoại đã lưu không còn trong tài khoản "
                                         "(cài lại app?) - bấm '📱 Kết nối điện thoại' để chọn lại</span>")
                return
        else:
            dev = devices[0] if devices else None
        if not dev:
            self.phone_label.setText("<span style='color:#f0ad4e'>Chưa thấy điện thoại: mở app SMS Gateway, "
                                     "bấm Online</span>")
            return
        self.phone_label.setText(f"<span style='color:#4caf50'>📱 {dev.get('name') or dev.get('id')}</span> "
                                 f"· {gw.last_seen_text(dev)}")

    def open_gateway_settings(self):
        if self.is_sending():
            QMessageBox.warning(self, "Đang gửi", "Hãy dừng gửi SMS trước khi đổi kết nối điện thoại.")
            return
        if GatewayDialog(self).exec():
            self.refresh_phone_status()

    def import_file(self):
        if self.is_sending():   # thay danh sách khi đang gửi -> bảng hiện file mới mà điện thoại vẫn gửi file cũ
            QMessageBox.warning(self, "Đang gửi", "Hãy dừng gửi SMS trước khi import file khác.")
            return
        path, _ = QFileDialog.getOpenFileName(self, "Chọn file Excel", "", "Excel (*.xlsx)")
        if not path: return
        try:
            self.rows, self.chips = load_excel(path, self.template_panel.templates)
            self.file_label.setText(Path(path).name)
            self.render_table()
            if self.rows:
                self.table.selectRow(0)
            invalid = sum(1 for r in self.rows if r["error"])
            auto = sum(1 for r in self.rows if r["template"].endswith("(tự động)"))
            empty = sum(1 for r in self.rows if not r["message"])
            QMessageBox.information(self, "Đã import",
                                    f"Đọc được {len(self.rows)} dòng.\n"
                                    f"{auto} dòng tự gán mẫu theo số ngày quá hạn.\n"
                                    + (f"{empty} dòng chưa có nội dung (chưa có mẫu thuộc nhóm tuổi nợ, hoặc thiếu số ngày quá hạn / hạn thanh toán).\n" if empty else "")
                                    + f"{invalid} dòng lỗi.")
        except Exception as e:
            QMessageBox.critical(self, "Lỗi", str(e))

    def render_table(self):
        query = norm(self.search.text())
        keep = set(self.selected_indices())
        self.visible = [i for i, r in enumerate(self.rows)
                        if not query or query in " ".join([r["phone"], r["name"], r["case"], r["rendered"],
                                                          r["template"], r["status"]]).lower()]
        self.display_pos = {idx: n for n, idx in enumerate(self.visible)}
        self.table.blockSignals(True)
        self.table.clearSelection()
        self.table.setRowCount(len(self.visible))
        for display_row, idx in enumerate(self.visible):
            r = self.rows[idx]
            cb = QCheckBox()
            cb.setChecked(r["selected"])
            cb.stateChanged.connect(lambda state, i=idx: self.set_selected(i, state == Qt.Checked.value))
            holder = QWidget()
            bg = row_bg(r)
            holder.setStyleSheet(f"background-color: {bg};")
            h = QHBoxLayout(holder)
            h.setContentsMargins(5, 0, 0, 0)
            h.addWidget(cb)
            h.addStretch()
            self.table.setCellWidget(display_row, 0, holder)

            chars, parts, unicode = st.sms_info(r["rendered"])
            check = r["error"] or (
                f"OK · {chars} ký tự · {parts} SMS{' (tin dài)' if parts > 1 else ''} · "
                f"{'Unicode' if unicode else 'GSM-7'}"
            )
            content = (f"[{r['template']}] " if r["template"] else "") + r["rendered"]
            vals = [r["phone"], r["name"], r["case"], r["due"], r["amount"], content, check, status_display(r["status"])]
            for col, value in enumerate(vals, start=1):
                item = QTableWidgetItem(str(value))
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                item.setBackground(QColor(bg))
                item.setForeground(QColor(ROW_FG))
                if col == 6:
                    item.setToolTip(r["rendered"])
                if col == 8:   # rê chuột vào trạng thái: xem chi tiết / lý do lỗi
                    item.setToolTip(" · ".join(filter(None, [r["status"], r.get("detail", "")])))
                self.table.setItem(display_row, col, item)
        sm = self.table.selectionModel()
        for display_row, idx in enumerate(self.visible):
            if idx in keep:
                sm.select(self.table.model().index(display_row, 0),
                          sm.SelectionFlag.Select | sm.SelectionFlag.Rows)
        self.table.blockSignals(False)
        self.template_panel.update_customer()
        self.update_send_button_state()

    def update_send_button_state(self):
        if not hasattr(self, "send_btn"):
            return
        chosen = [r for r in self.rows if r["selected"]]
        self.send_btn.setEnabled(bool(chosen) and not any(r["error"] for r in chosen) and not self.is_sending())

    def selected_indices(self):
        """Chỉ số (trong self.rows) của các dòng đang tô chọn trong bảng."""
        if not hasattr(self, "table") or self.table.selectionModel() is None:
            return []
        rows = sorted({ix.row() for ix in self.table.selectionModel().selectedRows()})
        return [self.visible[r] for r in rows if r < len(self.visible)]

    def current_customer(self):
        sel = self.selected_indices()
        return self.rows[sel[0]] if sel else None

    def template_context(self):
        """resolve/chips/preview_label cho popup soạn mẫu: khách đang chọn, chưa có thì dữ liệu mẫu."""
        r = self.current_customer() or (self.rows[0] if self.rows else None)
        if not r:
            return dict(resolve=st.sample_value, chips=st.DEFAULT_CHIPS,
                        preview_label="Xem trước (dữ liệu mẫu - import Excel để dùng mọi cột của file):")
        return dict(resolve=lambda name: row_value(r, name), chips=self.chips,
                    preview_label=f"Xem trước với khách dòng {r['excel_row']} ({r['name']}):")

    def is_sending(self):
        return bool(self.worker and self.worker.isRunning())

    def _can_edit(self):
        if not self.rows:
            QMessageBox.warning(self, "Cảnh báo", "Chưa import file Excel")
            return False
        if self.is_sending():
            QMessageBox.warning(self, "Cảnh báo", "Đang gửi, hãy dừng trước khi đổi nội dung")
            return False
        return True

    def _set_message(self, idx, text, template_name):
        r = self.rows[idx]
        r["message"] = text
        r["template"] = template_name or ""
        update_row_check(r)

    def apply_template(self, tpl):
        """Gán mẫu cho khách đang chọn (dòng tô xanh; Ctrl/Shift để chọn nhiều)."""
        if not self._can_edit():
            return
        rows = self.selected_indices()
        if not rows:
            QMessageBox.warning(self, "Cảnh báo", "Bấm chọn 1 khách trong bảng trước (Ctrl/Shift để chọn nhiều khách)")
            return
        if len(rows) > 1 and QMessageBox.question(
                self, "Áp dụng mẫu", f"Áp dụng mẫu \"{tpl['name']}\" cho {len(rows)} khách đang chọn?") != QMessageBox.Yes:
            return
        for i in rows:
            self._set_message(i, tpl["text"], tpl["name"])
        who = self.rows[rows[0]]["name"] if len(rows) == 1 else f"{len(rows)} khách"
        self.render_table()
        if len(rows) == 1:   # chuyển sang khách kế tiếp để chọn mẫu cho từng người liên tục
            pos = self.visible.index(rows[0]) if rows[0] in self.visible else -1
            if 0 <= pos < len(self.visible) - 1:
                self.table.selectRow(pos + 1)
                self.table.scrollToItem(self.table.item(pos + 1, 1))
        self.status_label.setText(f"Đã áp dụng mẫu \"{tpl['name']}\" cho {who}")

    def random_templates(self, templates_list):
        """Mỗi người nhận (dòng đang tích Gửi) được gán ngẫu nhiên 1 mẫu."""
        if not self._can_edit():
            return
        if not templates_list:
            QMessageBox.warning(self, "Cảnh báo", "Chưa có mẫu nào")
            return
        rows = [i for i, r in enumerate(self.rows) if r["selected"]]
        if not rows:
            QMessageBox.warning(self, "Cảnh báo", "Chưa tích 'Gửi' cho người nhận nào")
            return
        if QMessageBox.question(self, "Random mẫu",
                                f"Gán ngẫu nhiên 1 trong {len(templates_list)} mẫu cho {len(rows)} người nhận đã tích?\n"
                                "Nội dung hiện tại của các dòng này sẽ bị thay.") != QMessageBox.Yes:
            return
        picks = {i: random.choice(templates_list) for i in rows}
        for i, t in picks.items():
            self._set_message(i, t["text"], t["name"])
        self.render_table()
        counts = Counter(t["name"] for t in picks.values())
        self.status_label.setText("Random: " + ", ".join(f"{n} ×{c}" for n, c in counts.most_common()))

    def on_double_click(self, display_row, column):
        if column == 0 or display_row >= len(self.visible):
            return
        idx = self.visible[display_row]
        r = self.rows[idx]
        info = (f"Khách hàng: {r['name'] or '-'}    SĐT: {r['phone'] or '-'}\n"
                f"Mã HĐ: {r['case'] or '-'}    Hạn TT: {r['due'] or '-'}    Số tiền: {r['amount'] or '-'}")

        def on_save(picked, text):
            if picked:
                name = picked if text == next((t["text"] for t in self.template_panel.templates
                                               if t["name"] == picked), None) else picked + " (đã sửa)"
            else:
                name = r["template"] if text == r["message"] else "Sửa riêng"
            self._set_message(idx, text, name)
            self.render_table()

        SmsTextDialog(self, f"Nội dung tin nhắn - dòng {r['excel_row']}", info, r["message"], on_save,
                      resolve=lambda name: row_value(r, name), chips=self.chips,
                      preview_label="Xem trước tin sẽ gửi:", readonly=self.is_sending(),
                      templates_list=self.template_panel.templates).exec()

    def on_no_accent(self, checked):
        if self.is_sending():
            self.no_accent.blockSignals(True)
            self.no_accent.setChecked(not checked)
            self.no_accent.blockSignals(False)
            QMessageBox.warning(self, "Đang gửi", "Hãy dừng gửi trước khi đổi cách gửi.")
            return
        SEND_OPTIONS["no_accent"] = checked
        for r in self.rows:
            update_row_check(r)
        self.render_table()

    def set_selected(self, idx, selected):
        if 0 <= idx < len(self.rows):
            self.rows[idx]["selected"] = selected
        self.update_send_button_state()

    def set_all_selected(self, value):
        for r in self.rows:
            r["selected"] = value
        self.render_table()

    def selected_rows(self):
        return [r for r in self.rows if r["selected"]]

    def preview_selected(self):
        chosen = self.selected_rows()
        if not chosen:
            QMessageBox.information(self, "Chưa chọn", "Hãy chọn ít nhất một dòng.")
            return
        text = []
        for i, r in enumerate(chosen[:20], start=1):
            text.append(f"{i}. {r['name']} - {r['phone']} ({st.sms_info_text(r['rendered'])})\n"
                        f"Nội dung: {r['rendered']}")
        QMessageBox.information(self, "Xem trước", "\n\n".join(text))

    def show_history(self):
        with sqlite3.connect(DB_PATH) as conn:
            rows = conn.execute("SELECT created_at, phone, recipient_name, status FROM sms_history ORDER BY id DESC LIMIT 200").fetchall()
        rows = [(*row[:3], status_display(row[3])) for row in rows]
        if not rows:
            QMessageBox.information(self, "Lịch sử", "Chưa có lịch sử.")
            return
        text = "\n".join(" | ".join(str(x or "") for x in row) for row in rows)
        QMessageBox.information(self, "Lịch sử", text)

    def export_to_excel(self):
        if not self.rows:
            QMessageBox.warning(self, "Lỗi", "Không có dữ liệu để xuất.")
            return
        # Dùng ký tự đặc biệt (∕ ∶) để lách luật Windows. Thay SAU strftime: strftime của Windows đổi ∕ -> / và
        # ∶ -> : (theo bảng mã máy) làm tên file sai -> lỗi "Invalid argument", không xuất được file.
        timestamp = datetime.now().strftime("%d/%m/%Y_%H:%M:%S").replace("/", "∕").replace(":", "∶")

        try:
            export_dir = Path("D:/CustomerInfo")
            try:
                export_dir.mkdir(parents=True, exist_ok=True)
            except OSError:   # máy không có ổ D (hoặc ổ D là ổ đĩa CD) -> lưu vào Documents
                export_dir = Path.home() / "Documents" / "CustomerInfo"
                export_dir.mkdir(parents=True, exist_ok=True)
            file_path = export_dir / f"KetQua_SMS_{timestamp}.xlsx"
            wb = Workbook()
            ws = wb.active
            ws.append(EXPORT_HEADERS)
            
            header_fill = PatternFill(start_color="D3D3D3", end_color="D3D3D3", fill_type="solid")
            for cell in ws[1]:
                cell.font = Font(bold=True)
                cell.fill = header_fill
                cell.alignment = Alignment(horizontal="center")

            for n, r in enumerate(self.rows, start=1):
                ws.append([r["name"], r["case"], r.get("days", ""), r["amount"], r["phone"],
                           r["fields"].get("email", ""), r["due"], r["rendered"], sent_label(r["status"])])

            for col in ws.columns:
                max_length = max(len(str(cell.value or "")) for cell in col)
                ws.column_dimensions[col[0].column_letter].width = min(max_length + 2, 50)

            wb.save(file_path)
            os.startfile(export_dir)
            QMessageBox.information(self, "Thành công", f"Đã xuất file tại:\n{file_path}")
        except Exception as e:
            QMessageBox.critical(self, "Lỗi", f"Lỗi xuất file: {str(e)}")

    def confirm_send(self):
        if self.is_sending(): return
        settings = gw.load_settings()
        if not gw.is_configured(settings):
            QMessageBox.information(self, "Chưa kết nối điện thoại",
                                    "Hãy kết nối điện thoại (app SMS Gateway) trước khi gửi.")
            self.open_gateway_settings()
            return
        chosen = self.selected_rows()
        if not chosen:
            QMessageBox.warning(self, "Lỗi", "Chưa chọn dòng nào.")
            return
        invalid = [r for r in chosen if r["error"]]
        if invalid:
            QMessageBox.warning(self, "Lỗi", f"Có {len(invalid)} dòng bị lỗi dữ liệu (tô vàng), ví dụ dòng "
                                f"{invalid[0]['excel_row']}: {invalid[0]['error']}.\n"
                                "Sửa lại, gán mẫu, hoặc bỏ tích các dòng này rồi gửi lại.")
            return
        # Kiểm tra lại bản quyền (dùng cache 24h, quá hạn mới gọi server)
        info = ensure_license("verify", self)
        if not info:
            return
        self.set_license(info)

        reply = QMessageBox.question(self, "Xác nhận", f"Bạn có chắc muốn gửi {len(chosen)} SMS?", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.No: return

        self.send_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.delay.setEnabled(False)   # số giây chờ đọc 1 lần lúc bắt đầu -> khóa để không hiểu nhầm là đổi được giữa chừng
        self.progress.setMaximum(len(chosen))
        self.progress.setValue(0)
        
        self.counted = set()
        self.sending_idx = [i for i, r in enumerate(self.rows) if r["selected"]]   # cùng thứ tự với chosen
        self.worker = SMSWorker(settings, chosen, self.delay.value())
        self.worker.progress_signal.connect(self.on_sms_result)
        self.worker.finished_signal.connect(self.on_sms_finished)
        self.worker.countdown_signal.connect(self.on_countdown)
        self.worker.stopping_signal.connect(self.on_stopping)
        self.next_in = 0
        self.worker.start()

    def on_sms_result(self, row_index, status, details, final):
        if row_index not in self.counted:   # mỗi tin chỉ tính 1 lần vào thanh tiến trình
            self.counted.add(row_index)
            self.progress.setValue(self.progress.value() + 1)
            self._show_sending()
        rows = self.worker.rows if self.worker else []
        if row_index < len(rows):
            r = rows[row_index]
            r["status"] = status
            r["detail"] = "" if status in gw.SUCCESS_LABELS else details
            if final:
                r["log_id"] = log_sms(r, status, details)
                # Đã giao cho điện thoại (gửi được / chưa xác nhận) -> bỏ tích để bấm Gửi lần nữa không gửi trùng
                if status not in RETRY_STATUSES:
                    r["selected"] = False
            elif status in (gw.STATE_LABELS["Delivered"], NOT_DELIVERED) and r.get("log_id"):
                update_log(r["log_id"], status, details)   # lịch sử: 1 dòng mỗi tin, sửa thành trạng thái mới nhất
            self._refresh_row(self.sending_idx[row_index])

    def _refresh_row(self, idx):
        """Cập nhật ô tích + cột Trạng thái của 1 dòng (không dựng lại cả bảng mỗi lần có trạng thái mới)."""
        display_row = self.display_pos.get(idx)
        if display_row is None:
            return
        r = self.rows[idx]
        holder = self.table.cellWidget(display_row, 0)
        cb = holder.findChild(QCheckBox) if holder else None
        if cb and cb.isChecked() != r["selected"]:
            cb.blockSignals(True)
            cb.setChecked(r["selected"])
            cb.blockSignals(False)
        bg = row_bg(r)
        if holder:
            holder.setStyleSheet(f"background-color: {bg};")
        for col in range(1, self.table.columnCount()):   # tô cả dòng (đỏ nếu không gửi được)
            cell = self.table.item(display_row, col)
            if cell:
                cell.setBackground(QColor(bg))
                cell.setForeground(QColor(ROW_FG))
        item = self.table.item(display_row, 8)
        if item:
            item.setText(status_display(r["status"]))
            item.setToolTip(" · ".join(filter(None, [r["status"], r.get("detail", "")])))

    def _show_sending(self):
        if self.worker and not getattr(self.worker, "is_running", True):
            return   # đang dừng: on_stopping hiện trạng thái
        text = f"Đang gửi... {self.progress.value()}/{self.progress.maximum()}"
        if getattr(self, "next_in", 0) > 0:
            text += f" · tin tiếp theo sau {self.next_in} giây"
        self.status_label.setText(text)

    def on_countdown(self, seconds):
        self.next_in = seconds
        self._show_sending()

    def on_stopping(self, waiting):
        self.status_label.setText(f"Đang dừng... chờ điện thoại báo kết quả {waiting} tin đã gửi "
                                  "(gửi thành công / lỗi) rồi mới dừng hẳn")

    def on_sms_finished(self):
        self.send_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.delay.setEnabled(True)
        rows = self.worker.rows if self.worker else []
        stopped = bool(self.worker and not self.worker.is_running)
        counts = Counter(sent_label(r["status"]) for r in rows if r.get("status"))
        summary = ", ".join(f"{k}: {v}" for k, v in counts.most_common())
        unconfirmed = sum(1 for r in rows if r.get("status") == UNCONFIRMED)
        self.render_table()
        if self.closing:   # đóng tool giữa chừng: closeEvent đã chờ luồng gửi dừng, không hiện thông báo
            return
        head = "Đã dừng gửi SMS." if stopped else "Đã hoàn tất gửi SMS."
        self.status_label.setText(f"{head} {summary}")
        QMessageBox.information(self, "Đã dừng" if stopped else "Hoàn tất", f"{head}\n\n{summary}"
                                + "\n\nDòng đã giao cho điện thoại được tự bỏ tích: bấm Gửi lần nữa chỉ gửi các dòng "
                                  "còn tích (gửi lỗi / chưa tới lượt)."
                                + (f"\n\n{unconfirmed} tin 'Chưa xác nhận': điện thoại đã nhận lệnh nhưng chưa báo kết quả "
                                   "(có thể vẫn đang gửi). Kiểm tra trên điện thoại trước khi tích gửi lại để khách "
                                   "không nhận 2 lần." if unconfirmed else "")
                                + "\n\nRê chuột vào cột Trạng thái để xem lý do tin chưa gửi được.")
        self.refresh_phone_status()

    def stop_sending(self):
        if self.worker:
            self.worker.is_running = False   # không gửi tin mới; số giây mở khóa khi dừng hẳn (on_sms_finished)
            self.stop_btn.setEnabled(False)
            self.status_label.setText("Đang dừng... (chờ tin đang gửi xong và có kết quả)")

    def closeEvent(self, event):
        """Đóng tool khi đang gửi: hỏi lại, dừng luồng gửi và chờ nó thoát (tránh crash
        'QThread destroyed while running' và mất kết quả chưa ghi vào lịch sử)."""
        if self.is_sending():
            if QMessageBox.question(self, "Đang gửi SMS",
                                    "Đang gửi SMS. Dừng gửi và thoát tool?") != QMessageBox.Yes:
                event.ignore()
                return
            self.closing = True
            self.worker.is_running = False
            self.worker.abort = True   # thoát tool: không chờ kết quả tin cuối
            self.status_label.setText("Đang dừng gửi để thoát...")
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                self.worker.wait()   # tối đa ~1 lần gọi máy chủ (20s) + 1 nhịp hỏi trạng thái (3s)
            finally:
                QApplication.restoreOverrideCursor()
            QApplication.processEvents()   # nhận các trạng thái cuối -> ghi lịch sử
        for w in [self.check_worker, *getattr(self, "old_checks", [])]:
            if w and w.isRunning():
                w.wait()
        super().closeEvent(event)

# ==========================================
# KHỞI CHẠY
# ==========================================
if __name__ == "__main__":
    init_db()
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(ICON_PATH)))
    
    # KÍCH HOẠT GIAO DIỆN QTSHADCN
    try:
        setThemeMode(tfx.load_theme(UI_SETTINGS_FILE), save=False)   # nhớ lựa chọn sáng/tối lần trước
        # Bạn cần tạo file my_theme.xml theo tài liệu của qtshadcn, 
        # hoặc xóa dòng dưới đi để dùng theme mặc định của nó.
        # setTheme("my_theme.xml", save=False) 
    except Exception as e:
        print(f"Không thể load theme QtShadcn: {e}")

    license_info = ensure_license("login")
    if not license_info:
        sys.exit(0)

    window = MainWindow(license_info)
    window.show()
    sys.exit(app.exec())
