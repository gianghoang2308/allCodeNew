"""Hộp nhập key bản quyền cho tool Email (customtkinter). Mỗi key chỉ dùng trên 1 máy tính.

Pop-up cảnh báo khi: sai key, key hết hạn, key đã dùng trên máy khác (phải mua key mới), key bị khóa/thu hồi...
Pop-up nhắc khi key sắp hết hạn (≤ WARN_DAYS ngày).
"""
from tkinter import messagebox

import customtkinter as ctk

from license_client import (
    LicenseClient, LicenseError, days_left, error_popup, fmt_date, machine_id, normalize_key,
)

LICENSE = LicenseClient("email", "SpamEmail")
WARN_DAYS = 7


def show_error(parent, err: LicenseError) -> None:
    title, text = error_popup(err)
    (messagebox.showwarning if err.code == "NETWORK" else messagebox.showerror)(title, text, parent=parent)


def warn_if_expiring(parent, info: dict) -> None:
    left = days_left(info)
    if left is not None and left <= WARN_DAYS:
        messagebox.showwarning("Key sắp hết hạn",
                               f"License Key sẽ hết hạn vào {fmt_date(info['expires_at'])} (còn {left} ngày).\n\n"
                               "Vui lòng liên hệ người bán để gia hạn trước khi hết hạn.", parent=parent)


def banner_colors(info: dict) -> tuple[str, str]:
    """(nền, chữ) cho dòng thông báo key: xanh = còn hạn, vàng = sắp hết, đỏ = hết."""
    left = days_left(info)
    if left is None or left > WARN_DAYS:
        return "#14532d", "#dcfce7"
    return ("#78350f", "#fef3c7") if left > 0 else ("#7f1d1d", "#fee2e2")


class LicenseDialog(ctk.CTkToplevel):
    def __init__(self, master, message: str = "", key: str = "", cancel_text: str = "Thoát",
                 title: str = "Kích hoạt bản quyền • Email"):
        super().__init__(master)
        self.info = None
        self.title(title)
        self.geometry("520x300")
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        ctk.CTkLabel(self, text="Nhập License Key để sử dụng tool",
                     font=("Arial", 16, "bold")).pack(anchor="w", padx=20, pady=(18, 4))
        ctk.CTkLabel(self, justify="left", wraplength=480, text_color="gray",
                     text="Mỗi key chỉ kích hoạt trên 1 máy tính. Sau khi kích hoạt, key gắn cố định với máy này — "
                          "dùng trên máy khác phải mua key mới.").pack(anchor="w", padx=20)

        self.entry = ctk.CTkEntry(self, placeholder_text="XXXX-XXXX-XXXX-XXXX", width=480)
        if key:
            self.entry.insert(0, key)
        self.entry.pack(padx=20, pady=(12, 6))
        self.entry.bind("<Return>", lambda _: self.activate())

        mid = machine_id()
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=20)
        ctk.CTkLabel(row, text=f"Mã máy: {mid}", text_color="gray").pack(side="left")
        ctk.CTkButton(row, text="Copy", width=60, fg_color="#444444", hover_color="#555555",
                      command=lambda: (self.clipboard_clear(), self.clipboard_append(mid))).pack(side="left", padx=8)

        self.msg = ctk.CTkLabel(self, text=message, text_color="#f44336", wraplength=480, justify="left")
        self.msg.pack(anchor="w", padx=20, pady=6)

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=20, pady=(0, 16), side="bottom")
        self.ok_btn = ctk.CTkButton(btns, text="Kích hoạt", width=120, command=self.activate,
                                    fg_color="#2e7d32", hover_color="#1b5e20")
        self.ok_btn.pack(side="right")
        ctk.CTkButton(btns, text=cancel_text, width=90, fg_color="#444444", hover_color="#555555",
                      command=self.destroy).pack(side="right", padx=8)

        self.after(100, self._focus)

    def _focus(self):
        self.lift()
        self.grab_set()
        self.entry.focus_set()

    def activate(self):
        key = normalize_key(self.entry.get())
        if len(key) != 19:
            show_error(self, LicenseError("Key sai định dạng", "INVALID_INPUT"))
            return
        self.ok_btn.configure(state="disabled")
        self.msg.configure(text="Đang kiểm tra key...", text_color="gray")
        self.update_idletasks()
        try:
            self.info = LICENSE.activate(key)
        except LicenseError as e:
            self.msg.configure(text=error_popup(e)[0], text_color="#f44336")
            self.ok_btn.configure(state="normal")
            show_error(self, e)
            return
        messagebox.showinfo("Kích hoạt thành công",
                            "Đã kích hoạt key trên máy này.\n\n" + LICENSE.status_text(self.info), parent=self)
        warn_if_expiring(self, self.info)
        self.destroy()


def change_key(master) -> dict | None:
    """Nút "Nhập key mới" trong tool: kích hoạt key khác trên máy này (vd key gia hạn mới mua).
    Thành công -> key mới thay key cũ; bấm Hủy hoặc key mới lỗi -> giữ nguyên key đang dùng (trả None)."""
    dlg = LicenseDialog(master, cancel_text="Hủy", title="Nhập key mới • Email")
    master.wait_window(dlg)
    return dlg.info


def ensure_license(master, event: str = "login") -> dict | None:
    """Thông tin key nếu dùng được; không thì báo lỗi (pop-up) rồi mở hộp nhập key.
    None = người dùng bấm Thoát."""
    try:
        info = LICENSE.check(event)
        if info:
            if event == "login":
                warn_if_expiring(master, info)
            return info
        message = ""
    except LicenseError as e:
        show_error(master, e)
        message = error_popup(e)[0]
    dlg = LicenseDialog(master, message, LICENSE.saved_key() or "")
    master.wait_window(dlg)
    return dlg.info
