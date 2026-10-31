"""Màn hình nhập key bản quyền cho tool SMS (PySide6). Mỗi key chỉ dùng trên 1 máy tính.

Pop-up cảnh báo khi: sai key, key hết hạn, key đã dùng trên máy khác (phải mua key mới), key bị khóa/thu hồi...
Pop-up nhắc khi key sắp hết hạn (≤ WARN_DAYS ngày).
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout,
)

from license_client import (
    LicenseClient, LicenseError, days_left, error_popup, fmt_date, machine_id, normalize_key,
)

LICENSE = LicenseClient("sms", "SpamSMS")
WARN_DAYS = 7


def show_error(parent, err: LicenseError) -> None:
    title, text = error_popup(err)
    box = QMessageBox(QMessageBox.Critical if err.code != "NETWORK" else QMessageBox.Warning, title, text,
                      QMessageBox.Ok, parent)
    box.setTextInteractionFlags(Qt.TextSelectableByMouse)   # copy được mã máy
    box.exec()


def warn_if_expiring(parent, info: dict) -> None:
    left = days_left(info)
    if left is not None and left <= WARN_DAYS:
        QMessageBox.warning(parent, "Key sắp hết hạn",
                            f"License Key sẽ hết hạn vào {fmt_date(info['expires_at'])} (còn {left} ngày).\n\n"
                            "Vui lòng liên hệ người bán để gia hạn trước khi hết hạn.")


class LicenseDialog(QDialog):
    def __init__(self, message: str = "", key: str = "", cancel_text: str = "Thoát", parent=None):
        super().__init__(parent)
        self.info = None
        self.setWindowTitle("Kích hoạt bản quyền • SMS")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setMinimumWidth(480)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<b style='font-size:15px'>Nhập License Key để sử dụng tool</b>"))
        note = QLabel("Mỗi key chỉ kích hoạt trên <b>1 máy tính</b>. Sau khi kích hoạt, key gắn cố định "
                      "với máy này — dùng trên máy khác phải mua key mới.")
        note.setWordWrap(True)
        layout.addWidget(note)

        self.key_edit = QLineEdit(key)
        self.key_edit.setPlaceholderText("XXXX-XXXX-XXXX-XXXX")
        self.key_edit.returnPressed.connect(self.activate)
        layout.addWidget(self.key_edit)

        mid = machine_id()
        row = QHBoxLayout()
        row.addWidget(QLabel(f"Mã máy: <code>{mid}</code>"))
        copy_btn = QPushButton("Copy")
        copy_btn.clicked.connect(lambda: QGuiApplication.clipboard().setText(mid))
        row.addWidget(copy_btn)
        row.addStretch()
        layout.addLayout(row)

        self.msg = QLabel(message)
        self.msg.setWordWrap(True)
        self.msg.setStyleSheet("color: #ef4444;")
        layout.addWidget(self.msg)

        btns = QHBoxLayout()
        btns.addStretch()
        quit_btn = QPushButton(cancel_text)
        quit_btn.clicked.connect(self.reject)
        self.ok_btn = QPushButton("Kích hoạt")
        self.ok_btn.setDefault(True)
        self.ok_btn.clicked.connect(self.activate)
        btns.addWidget(quit_btn)
        btns.addWidget(self.ok_btn)
        layout.addLayout(btns)

    def activate(self):
        key = normalize_key(self.key_edit.text())
        if len(key) != 19:
            show_error(self, LicenseError("Key sai định dạng", "INVALID_INPUT"))
            return
        self.ok_btn.setEnabled(False)
        self.msg.setStyleSheet("color: gray;")
        self.msg.setText("Đang kiểm tra key...")
        self.repaint()
        try:
            self.info = LICENSE.activate(key)
        except LicenseError as e:
            self.msg.setStyleSheet("color: #ef4444;")
            self.msg.setText(error_popup(e)[0])
            self.ok_btn.setEnabled(True)
            show_error(self, e)
            return
        QMessageBox.information(self, "Kích hoạt thành công",
                                "Đã kích hoạt key trên máy này.\n\n" + LICENSE.status_text(self.info))
        warn_if_expiring(self, self.info)
        self.accept()


def change_key(parent=None) -> dict | None:
    """Nút "Nhập key mới" trong tool: kích hoạt key khác trên máy này (vd key gia hạn mới mua).
    Thành công -> key mới thay key cũ; bấm Hủy hoặc key mới lỗi -> giữ nguyên key đang dùng (trả None)."""
    dlg = LicenseDialog("", "", cancel_text="Hủy", parent=parent)
    dlg.setWindowTitle("Nhập key mới • SMS")
    return dlg.info if dlg.exec() == QDialog.Accepted else None


def ensure_license(event: str = "login", parent=None) -> dict | None:
    """Thông tin key nếu dùng được; không thì báo lỗi (pop-up) rồi mở hộp nhập key.
    None = người dùng bấm Thoát."""
    try:
        info = LICENSE.check(event)
        if info:
            if event == "login":
                warn_if_expiring(parent, info)
            return info
        message = ""
    except LicenseError as e:
        show_error(parent, e)
        message = error_popup(e)[0]
    dlg = LicenseDialog(message, LICENSE.saved_key() or "")
    return dlg.info if dlg.exec() == QDialog.Accepted else None
