"""Tài khoản Gmail gửi thư — mỗi máy tự nhập, lưu ở %APPDATA%/SpamEmail/smtp.json.

Mật khẩu ứng dụng được mã hóa bằng Windows DPAPI (CryptProtectData): chỉ đúng user Windows trên đúng máy
đó giải mã được, chép file sang máy khác là vô dụng.
Máy dev chưa có smtp.json thì lấy tạm từ .env (SMTP_USER / SMTP_PASS / FROM_NAME) nếu có.
"""
import base64
import ctypes
import ctypes.wintypes as wt
import json
import os
import smtplib
import ssl
import threading
import webbrowser
from tkinter import messagebox

import customtkinter as ctk

from email_templates import APP_DATA_DIR

SETTINGS_FILE = APP_DATA_DIR / "smtp.json"
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465
APP_PASSWORD_URL = "https://myaccount.google.com/apppasswords"


# ---------------------------------------------------------------- DPAPI
class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> _Blob:
    buf = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))


def _dpapi(data: bytes, encrypt: bool) -> bytes:
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    src, out = _blob(data), _Blob()
    fn = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 0x1, ctypes.byref(out)):  # 0x1 = UI_FORBIDDEN
        raise OSError("DPAPI lỗi")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def _protect(text: str) -> str:
    return base64.b64encode(_dpapi(text.encode("utf-8"), True)).decode("ascii")


def _unprotect(token: str) -> str:
    return _dpapi(base64.b64decode(token), False).decode("utf-8")


# ---------------------------------------------------------------- Load / save
def load() -> dict:
    """{'user', 'password', 'from_name'}; chuỗi rỗng nếu chưa cài."""
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return {"user": data.get("user", ""), "password": _unprotect(data["password"]) if data.get("password") else "",
                "from_name": data.get("from_name", "")}
    except (OSError, ValueError, KeyError):
        pass
    # Máy dev: dùng tạm .env nếu có
    return {"user": os.getenv("SMTP_USER", ""), "password": os.getenv("SMTP_PASS", ""),
            "from_name": os.getenv("FROM_NAME", "")}


def save(user: str, password: str, from_name: str) -> None:
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps({"user": user, "password": _protect(password), "from_name": from_name},
                                        ensure_ascii=False, indent=2), encoding="utf-8")


def is_configured(s: dict | None = None) -> bool:
    s = s or load()
    return bool(s["user"] and s["password"])


def connect(user: str, password: str) -> smtplib.SMTP_SSL:
    server = smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=ssl.create_default_context(), timeout=30)
    try:
        server.login(user, password)
    except Exception:
        server.close()
        raise
    return server


# ---------------------------------------------------------------- Dialog
class SmtpDialog(ctk.CTkToplevel):
    """Nhập Gmail + Mật khẩu ứng dụng, bấm 'Kiểm tra & Lưu' -> đăng nhập thử rồi mới lưu.
    on_saved(settings) được gọi khi lưu thành công."""

    def __init__(self, master, on_saved=None):
        super().__init__(master)
        self.title("Cài đặt Gmail gửi thư")
        self.geometry("520x430")
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())
        self.on_saved = on_saved
        s = load()

        ctk.CTkLabel(self, text="Gmail dùng để gửi email", font=("Arial", 18, "bold")).pack(pady=(18, 4))
        ctk.CTkLabel(self, text="Mỗi máy tự nhập Gmail của mình. Mật khẩu được mã hóa, chỉ lưu trên máy này.",
                     text_color="gray", wraplength=470).pack(pady=(0, 12))

        form = ctk.CTkFrame(self, fg_color="transparent")
        form.pack(fill="x", padx=28)
        self.e_user = self._field(form, "Địa chỉ Gmail", s["user"])
        self.e_pass = self._field(form, "Mật khẩu ứng dụng (16 ký tự, KHÔNG phải mật khẩu Gmail)", s["password"],
                                  show="•")
        self.e_name = self._field(form, "Tên người gửi (hiện trong hộp thư người nhận)", s["from_name"])

        link = ctk.CTkLabel(self, text="Cách lấy Mật khẩu ứng dụng: bật xác minh 2 bước → mở trang App Passwords ↗",
                            text_color="#4ea1ff", cursor="hand2")
        link.pack(pady=(4, 0))
        link.bind("<Button-1>", lambda _e: webbrowser.open(APP_PASSWORD_URL))

        self.lbl = ctk.CTkLabel(self, text="", wraplength=470)
        self.lbl.pack(pady=(8, 0))

        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(pady=12)
        ctk.CTkButton(row, text="Hủy", width=100, fg_color="#7f8c8d", hover_color="#95a5a6",
                      command=self.destroy).pack(side="left", padx=6)
        self.btn = ctk.CTkButton(row, text="Kiểm tra & Lưu", width=160, fg_color="#27ae60", hover_color="#2ecc71",
                                 command=self.check_and_save)
        self.btn.pack(side="left", padx=6)

        self.after(150, self._focus)

    def _field(self, parent, label, value, show=None):
        ctk.CTkLabel(parent, text=label, anchor="w").pack(fill="x", pady=(6, 2))
        e = ctk.CTkEntry(parent, show=show) if show else ctk.CTkEntry(parent)
        e.pack(fill="x")
        if value:
            e.insert(0, value)
        return e

    def _focus(self):
        self.lift()
        self.grab_set()
        (self.e_user if not self.e_user.get() else self.e_pass).focus_set()

    def check_and_save(self):
        user = self.e_user.get().strip()
        password = self.e_pass.get().replace(" ", "")   # Google hiển thị dạng "abcd efgh ijkl mnop"
        name = self.e_name.get().strip()
        if "@" not in user or not password:
            self.lbl.configure(text="Nhập đủ địa chỉ Gmail và Mật khẩu ứng dụng.", text_color="#f44336")
            return
        self.btn.configure(state="disabled", text="Đang kiểm tra...")
        self.lbl.configure(text="Đang đăng nhập thử vào Gmail...", text_color="orange")

        def work():
            try:
                connect(user, password).quit()
                err = None
            except smtplib.SMTPAuthenticationError:
                err = "Gmail từ chối đăng nhập: sai địa chỉ hoặc Mật khẩu ứng dụng (không dùng mật khẩu Gmail thường)."
            except Exception as e:  # noqa: BLE001
                err = f"Không kết nối được Gmail: {e}"
            self.after(0, lambda: self._done(user, password, name, err))

        threading.Thread(target=work, daemon=True).start()

    def _done(self, user, password, name, err):
        if not self.winfo_exists():
            return
        if err:
            self.btn.configure(state="normal", text="Kiểm tra & Lưu")
            self.lbl.configure(text=err, text_color="#f44336")
            return
        save(user, password, name)
        messagebox.showinfo("Đã lưu", f"Đăng nhập Gmail thành công.\nTool sẽ gửi email bằng {user}.", parent=self)
        if self.on_saved:
            self.on_saved(load())
        self.destroy()
