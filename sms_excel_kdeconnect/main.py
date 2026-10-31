import sys
import csv
import sqlite3
import subprocess
import shutil
import re
import os
from datetime import datetime, timedelta
from pathlib import Path

# Import thư viện giao diện
from qtshadcn import setTheme, setThemeMode
from openpyxl import load_workbook, Workbook
from openpyxl.styles import Font, PatternFill, Alignment

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QFileDialog, QTableWidget, QTableWidgetItem, QMessageBox, QLineEdit,
    QCheckBox, QSpinBox, QGroupBox, QHeaderView, QProgressBar, QComboBox
)
from PySide6.QtCore import Qt, QThread, QTimer, Signal

from license_gate import LICENSE, change_key, ensure_license
from license_client import days_left

APP_DIR = Path.home() / "SMSExcelKDEConnect"
APP_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = APP_DIR / "history.sqlite3"

# ==========================================
# ALIAS CỘT EXCEL
# ==========================================
PHONE_ALIASES   = {"sđt", "sdt", "số điện thoại", "so dien thoai", "phone", "phone number"}
NAME_ALIASES    = {"họ tên khách hàng", "ho ten khach hang", "họ tên", "ho ten", "tên người nhận", "ten nguoi nhan", "name"}
CASE_ALIASES    = {"mã hợp đồng", "ma hop dong", "mã hồ sơ", "ma ho so", "case id"}
DUE_ALIASES     = {"hạn thanh toán", "han thanh toan", "hạn tt", "due date"}
AMOUNT_ALIASES  = {"số tiền", "so tien", "amount"}
MESSAGE_ALIASES = {"nội dung", "noi dung", "nội dung tin nhắn", "noi dung tin nhan", "tin nhắn", "tin nhan", "message", "sms"}


def norm(value):
    return str(value or "").strip().lower()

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
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO sms_history(created_at, phone, recipient_name, case_code, message, status, details) VALUES(?,?,?,?,?,?,?)",
            (datetime.now().isoformat(timespec="seconds"), row["phone"], row["name"], row["case"], row["message"], status, details)
        )

# ==========================================
# ĐỌC EXCEL
# ==========================================
def load_excel(path):
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    rows = ws.iter_rows(values_only=True)
    try:
        headers = [norm(x) for x in next(rows)]
    except StopIteration:
        wb.close()
        raise ValueError("File Excel không có dữ liệu.")

    def find_col(aliases):
        for i, h in enumerate(headers):
            if h in aliases:
                return i
        return None

    pcol = find_col(PHONE_ALIASES)
    ncol = find_col(NAME_ALIASES)
    ccol = find_col(CASE_ALIASES)
    dcol = find_col(DUE_ALIASES)
    acol = find_col(AMOUNT_ALIASES)
    mcol = find_col(MESSAGE_ALIASES)
    
    missing = []
    if pcol is None: missing.append("Số điện thoại")
    if ncol is None: missing.append("Họ tên khách hàng")
    if ccol is None: missing.append("Mã hợp đồng")
    if mcol is None: missing.append("Nội dung")
    if missing:
        wb.close()
        raise ValueError("Thiếu cột bắt buộc: " + ", ".join(missing))

    result = []
    for excel_row, values in enumerate(rows, start=2):
        if not values or not any(v is not None and str(v).strip() for v in values):
            continue
        def cell(idx):
            return "" if idx >= len(values) or values[idx] is None else str(values[idx]).strip()
        
        phone = cell(pcol)
        if phone.endswith(".0"): phone = phone[:-2]
        name = cell(ncol)
        case = cell(ccol)
        message = cell(mcol)
        due = cell(dcol) if dcol is not None else ""
        amount = cell(acol) if acol is not None else ""

        result.append({
            "excel_row": excel_row, "phone": phone, "name": name,
            "case": case, "due": due, "amount": amount, "message": message, 
            "selected": True, "status": "Chờ xác nhận", 
            "error": validate_row(phone, name, case, message, due, amount)
        })
    wb.close()
    return result

def validate_row(phone, name, case, message, due="", amount=""):
    problems = []
    digits = re.sub(r"\D", "", phone)
    if not phone: problems.append("Thiếu SĐT")
    elif len(digits) < 9 or len(digits) > 15: problems.append("SĐT sai định dạng")
    if not name: problems.append("Thiếu tên")
    if not case: problems.append("Thiếu mã HĐ")
    if not message: problems.append("Thiếu nội dung")
    return "; ".join(problems)

# ==========================================
# KDE CONNECT SERVICE
# ==========================================
def find_kdeconnect_cli():
    for name in ("kdeconnect-cli.exe", "kdeconnect-cli"):
        found = shutil.which(name)
        if found: return found
    common = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/KDE Connect/bin/kdeconnect-cli.exe",
        Path("C:/Program Files/KDE Connect/bin/kdeconnect-cli.exe"),
        Path("C:/Program Files/KDE Connect/kdeconnect-cli.exe"),
    ]
    for p in common:
        if p.exists(): return str(p)
    return None

def get_devices():
    cli = find_kdeconnect_cli()
    if not cli: return None, []
    try:
        proc = subprocess.run([cli, "--list-devices"], capture_output=True, text=True, encoding="utf-8", timeout=10)
        output = (proc.stdout or "")
        devices = []
        for line in output.splitlines():
            if line.startswith("- "):
                try:
                    left_part, right_part = line.split(": ", 1)
                    name = left_part.replace("- ", "").strip()
                    dev_id = right_part.split(" (")[0].strip()
                    status = right_part.split(" (")[1].replace(")", "").strip()
                    devices.append({"name": name, "id": dev_id, "paired": "paired" in status.lower()})
                except Exception: continue
        return cli, devices
    except Exception: return cli, []

# ==========================================
# THREAD GỬI SMS
# ==========================================
class SMSWorker(QThread):
    progress_signal = Signal(int, str, str) 
    finished_signal = Signal()

    def __init__(self, cli, device_id, rows, delay_seconds):
        super().__init__()
        self.cli = cli
        self.device_id = device_id
        self.rows = rows
        self.delay_seconds = delay_seconds
        self.is_running = True

    def run(self):
        for idx, r in enumerate(self.rows):
            if not self.is_running: break
            
            cmd = [self.cli, "-d", self.device_id, "--send-sms", r["message"], "--destination", r["phone"]]
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
                out = (proc.stdout or "").strip()
                err = (proc.stderr or "").strip()
                full_log = f"STDOUT: {out} | STDERR: {err}"
                
                if proc.returncode == 0 and "failed" not in err.lower():
                    self.progress_signal.emit(idx, "Thành công", full_log)
                else:
                    self.progress_signal.emit(idx, "Thất bại", full_log)
            except Exception as e:
                self.progress_signal.emit(idx, "Lỗi", str(e))

            if idx < len(self.rows) - 1 and self.is_running:
                self.msleep(self.delay_seconds * 1000)
                
        self.finished_signal.emit()

# ==========================================
# GIAO DIỆN CHÍNH
# ==========================================
class MainWindow(QMainWindow):
    def __init__(self, license_info):
        super().__init__()
        self.license_info = license_info
        self.setWindowTitle("SMS Excel • KDE Connect")
        self.resize(1280, 780)
        self.rows = []
        self.cli = None
        self.device_id = None
        self.worker = None

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)

        # Thông báo key đang dùng + hạn sử dụng
        license_bar = QHBoxLayout()
        self.license_label = QLabel()
        self.license_label.setWordWrap(True)
        license_bar.addWidget(self.license_label, 1)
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
        
        self.refresh_btn = QPushButton("Tải lại thiết bị")
        self.refresh_btn.clicked.connect(self.load_devices)

        self.device_combo = QComboBox()
        self.device_combo.setMinimumWidth(250)
        self.device_combo.currentIndexChanged.connect(self.on_device_changed)

        self.history_btn = QPushButton("Xem lịch sử")
        self.history_btn.clicked.connect(self.show_history)

        self.export_btn = QPushButton("Xuất Excel")
        self.export_btn.clicked.connect(self.export_to_excel)

        top.addWidget(self.import_btn)
        top.addWidget(self.refresh_btn)
        top.addWidget(QLabel("Thiết bị gửi:"))
        top.addWidget(self.device_combo)
        top.addWidget(self.history_btn)
        top.addWidget(self.export_btn)
        top.addStretch()
        self.file_label = QLabel("Chưa chọn file")
        top.addWidget(self.file_label)
        layout.addLayout(top)

        # Info
        info = QLabel("Excel: Số điện thoại | Họ tên | Mã HĐ | Hạn thanh toán | Số tiền | Nội dung.")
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
        layout.addWidget(self.table, 1)

        # Controls
        controls = QHBoxLayout()
        self.select_all = QPushButton("Chọn tất cả")
        self.select_all.clicked.connect(lambda: self.set_all_selected(True))
        self.select_none = QPushButton("Bỏ chọn")
        self.select_none.clicked.connect(lambda: self.set_all_selected(False))
        controls.addWidget(self.select_all)
        controls.addWidget(self.select_none)
        controls.addStretch()
        
        controls.addWidget(QLabel("Khoảng cách (giây):"))
        self.delay = QSpinBox()
        self.delay.setRange(5, 300)
        self.delay.setValue(30)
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

        self.load_devices()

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

    def load_devices(self):
        self.device_combo.clear()
        cli, devices = get_devices()
        self.cli = cli
        
        if not cli:
            self.device_combo.addItem("Không tìm thấy KDE Connect CLI", None)
            return
        if not devices:
            self.device_combo.addItem("Không có thiết bị nào kết nối", None)
            return

        for dev in devices:
            status_text = "Đã ghép đôi" if dev["paired"] else "Chưa ghép đôi"
            self.device_combo.addItem(f"{dev['name']} ({status_text})", dev["id"])
        self.device_combo.setCurrentIndex(0)

    def on_device_changed(self, index):
        if index >= 0:
            self.device_id = self.device_combo.itemData(index)
            if self.device_id:
                self.status_label.setText(f"Đã chọn thiết bị ID: {self.device_id}")

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Chọn file Excel", "", "Excel (*.xlsx)")
        if not path: return
        try:
            self.rows = load_excel(path)
            self.file_label.setText(Path(path).name)
            self.render_table()
            invalid = sum(1 for r in self.rows if r["error"])
            QMessageBox.information(self, "Đã import", f"Đọc được {len(self.rows)} dòng.\n{invalid} dòng lỗi.")
        except Exception as e:
            QMessageBox.critical(self, "Lỗi", str(e))

    def render_table(self):
        query = norm(self.search.text())
        visible = [(i, r) for i, r in enumerate(self.rows)
                   if not query or query in " ".join([r["phone"], r["name"], r["case"], r["message"], r["status"]]).lower()]
        self.table.setRowCount(len(visible))
        for display_row, (idx, r) in enumerate(visible):
            cb = QCheckBox()
            cb.setChecked(r["selected"])
            cb.stateChanged.connect(lambda state, i=idx: self.set_selected(i, state == Qt.Checked.value))
            holder = QWidget()
            h = QHBoxLayout(holder)
            h.setContentsMargins(5, 0, 0, 0)
            h.addWidget(cb)
            h.addStretch()
            self.table.setCellWidget(display_row, 0, holder)
            
            vals = [r["phone"], r["name"], r["case"], r["due"], 
                    r["amount"], r["message"], r["error"] or "OK", r["status"]]
            for col, value in enumerate(vals, start=1):
                item = QTableWidgetItem(str(value))
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(display_row, col, item)
                
            if r["error"]:
                for col in range(1, 9):
                    self.table.item(display_row, col).setBackground(Qt.GlobalColor.yellow)

    def set_selected(self, idx, selected):
        if 0 <= idx < len(self.rows):
            self.rows[idx]["selected"] = selected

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
            text.append(f"{i}. {r['name']} - {r['phone']}\nNội dung: {r['message']}")
        QMessageBox.information(self, "Xem trước", "\n\n".join(text))

    def show_history(self):
        with sqlite3.connect(DB_PATH) as conn:
            rows = conn.execute("SELECT created_at, phone, recipient_name, status FROM sms_history ORDER BY id DESC LIMIT 200").fetchall()
        if not rows:
            QMessageBox.information(self, "Lịch sử", "Chưa có lịch sử.")
            return
        text = "\n".join(" | ".join(str(x or "") for x in row) for row in rows)
        QMessageBox.information(self, "Lịch sử", text)

    def export_to_excel(self):
        if not self.rows:
            QMessageBox.warning(self, "Lỗi", "Không có dữ liệu để xuất.")
            return
        export_dir = Path("D:/CustomerInfo")
        export_dir.mkdir(parents=True, exist_ok=True)
        
        # Dùng ký tự đặc biệt để lách luật Windows
        timestamp = datetime.now().strftime("%d∕%m∕%Y_%H∶%M∶%S")
        file_path = export_dir / f"KetQua_SMS_{timestamp}.xlsx"

        try:
            wb = Workbook()
            ws = wb.active
            ws.append(["SĐT", "Họ tên", "Mã HĐ", "Hạn TT", "Số tiền", "Nội dung", "Kiểm tra", "Trạng thái"])
            
            header_fill = PatternFill(start_color="D3D3D3", end_color="D3D3D3", fill_type="solid")
            for cell in ws[1]:
                cell.font = Font(bold=True)
                cell.fill = header_fill
                cell.alignment = Alignment(horizontal="center")

            for r in self.rows:
                ws.append([r["phone"], r["name"], r["case"], r["due"], r["amount"], r["message"], r["error"] or "OK", r["status"]])

            for col in ws.columns:
                max_length = max(len(str(cell.value or "")) for cell in col)
                ws.column_dimensions[col[0].column_letter].width = min(max_length + 2, 50)

            wb.save(file_path)
            os.startfile(export_dir)
            QMessageBox.information(self, "Thành công", f"Đã xuất file tại:\n{file_path}")
        except Exception as e:
            QMessageBox.critical(self, "Lỗi", f"Lỗi xuất file: {str(e)}")

    def confirm_send(self):
        if self.worker and self.worker.isRunning(): return
        if not self.device_id:
            QMessageBox.warning(self, "Lỗi", "Chưa chọn thiết bị nhận lệnh.")
            return
        chosen = self.selected_rows()
        if not chosen:
            QMessageBox.warning(self, "Lỗi", "Chưa chọn dòng nào.")
            return
        invalid = [r for r in chosen if r["error"]]
        if invalid:
            QMessageBox.warning(self, "Lỗi", "Có dòng bị lỗi dữ liệu.")
            return
        cli = find_kdeconnect_cli()
        if not cli:
            QMessageBox.warning(self, "Lỗi", "Không tìm thấy KDE Connect CLI.")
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
        self.progress.setMaximum(len(chosen))
        self.progress.setValue(0)
        
        self.worker = SMSWorker(cli, self.device_id, chosen, self.delay.value())
        self.worker.progress_signal.connect(self.on_sms_result)
        self.worker.finished_signal.connect(self.on_sms_finished)
        self.worker.start()

    def on_sms_result(self, row_index, status, details):
        self.progress.setValue(self.progress.value() + 1)
        self.status_label.setText(f"Đang gửi... {self.progress.value()}/{self.progress.maximum()}")
        chosen = self.selected_rows()
        if row_index < len(chosen):
            r = chosen[row_index]
            r["status"] = status
            log_sms(r, status, details)
        self.render_table()

    def on_sms_finished(self):
        self.send_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.status_label.setText("Đã hoàn tất gửi SMS.")
        QMessageBox.information(self, "Hoàn tất", "Quá trình gửi SMS đã kết thúc.")

    def stop_sending(self):
        if self.worker:
            self.worker.is_running = False
            self.status_label.setText("Đang dừng...")

# ==========================================
# KHỞI CHẠY
# ==========================================
if __name__ == "__main__":
    init_db()
    app = QApplication(sys.argv)
    
    # KÍCH HOẠT GIAO DIỆN QTSHADCN
    try:
        setThemeMode("dark", save=False)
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
