import math
import os
import re
import random
import smtplib
import ssl
import time
import threading
import webbrowser
import tkinter as tk
from collections import Counter
from tkinter import filedialog, messagebox
from email.message import EmailMessage
from email.utils import formataddr
import customtkinter as ctk
from openpyxl import load_workbook
from dotenv import load_dotenv

import email_templates as et
import smtp_settings
import theme_fx
from license_gate import LICENSE, banner_colors, change_key, ensure_license

# Chỉ dùng trên máy dev: smtp_settings lấy tạm SMTP_USER/SMTP_PASS từ .env khi chưa cài Gmail trong tool
load_dotenv()

# Giao diện sáng/tối: nhớ lựa chọn của người dùng (thanh trượt ☾/☀ ở ô bản quyền)
UI_SETTINGS_FILE = et.APP_DATA_DIR / "ui_settings.json"
ctk.set_appearance_mode(theme_fx.load_theme(UI_SETTINGS_FILE))
ctk.set_default_color_theme("blue")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

COLOR_OK, COLOR_WARN, COLOR_ERR = "#4caf50", "#f0ad4e", "#f44336"
BORDER_IDLE = ("#c8c8c8", "#3a3a3a")   # (sáng, tối): ctk tự đổi theo giao diện
TEXT_MAIN, TEXT_DIM = ("gray10", "white"), ("gray35", "#cfcfcf")
CHIPS_PER_ROW = 4
PLACEHOLDER_HINT = "Gõ {tên cột Excel} để điền thông tin khách, ví dụ {hoten} {mahd} {sotien} {han}"
NO_TEMPLATE = "(chưa gán mẫu)"
LICENSE_BOX_COLOR = "#14532d"   # màu ô bản quyền trước khi biết hạn key (= còn hạn)


def eligible_email_rows(rows):
    return [
        row for row in rows
        # Giống Zalo: gửi mọi dòng đang tích (tích lại dòng đã gửi = gửi lại). Gửi xong tự bỏ tích nên không gửi trùng.
        if row.get("selected") and EMAIL_RE.match(row.get("email", ""))
    ]


def row_value(row: dict, name: str) -> str | None:
    """Giá trị biến {name} của 1 khách; None nếu file Excel không có cột tương ứng."""
    field = et.field_for(name)
    value = row["fields"].get(field if field else et.norm(name))
    return et.DEFAULT_CONTACT_PHONE if value is None and field == "lh" else value


CUSTOM_NAME = "Nội dung riêng (Excel)"
# Khớp gần đúng tên cột khi không trùng tên chuẩn (chạy sau khi đã khớp đúng mọi cột)
LOOSE_MATCH = {
    "email": lambda h: "email" in h or "thư" in h,
    "songay": lambda h: "số ngày" in h or "quá hạn" in h,
    "hoten": lambda h: "tên" in h,
    "mahd": lambda h: "hợp đồng" in h or "mã hđ" in h,
    "han": lambda h: "hạn" in h and "quá hạ" not in h and "số ngày" not in h,
    "sotien": lambda h: "tiền" in h,
    "tongduno": lambda h: "dư nợ" in h or "du no" in h,
    "noidung": lambda h: "nội dung" in h,
    "sdt": lambda h: "điện thoại" in h and "liên hệ" not in h,
    "makh": lambda h: "mã khách" in h,
    "lh": lambda h: "liên hệ" in h,
}


DONE_MARKS = {"đã gửi", "da gui", "thành công", "thanh cong"}


FAILED_STATUSES = ("Thất bại", "Lỗi Email")


def status_display(status: str) -> str:
    """Chữ hiện trên bảng: dòng lỗi thêm lý do -> 'Chưa gửi (Thất bại)'. Excel vẫn ghi sent_label."""
    label = sent_label(status)
    return f"{label} ({status})" if status in FAILED_STATUSES else label


def sent_label(status: str) -> str:
    """Trạng thái hiện cho người dùng / ghi ra Excel: Đã gửi / Đang gửi / Chưa gửi."""
    if status == "Thành công":
        return "Đã gửi"
    return "Đang gửi" if status == "Đang gửi" else "Chưa gửi"


def parse_excel_rows(rows, templates: list[dict]):
    """Dòng Excel (dòng 1 = tiêu đề) -> (data_rows, chips, số dòng tự gán mẫu); None nếu thiếu cột Email.

    Ô Nội dung trùng tên mẫu -> gán mẫu đó; chữ khác -> email riêng; trống -> tự chọn mẫu theo số ngày quá hạn.
    """
    originals = [str(c).strip() if c is not None else "" for c in rows[0]]
    header = [et.norm(h) for h in originals]
    # Cột chuẩn: khớp đúng tên trước cho mọi trường, sau đó mới khớp gần đúng như bản cũ
    col_map = {}
    for key, names in et.FIELD_ALIASES.items():
        idx = next((i for i, h in enumerate(header) if h in names and i not in col_map.values()), None)
        if idx is not None:
            col_map[key] = idx
    for key in et.FIELD_ALIASES:
        if key not in col_map:
            idx = next((i for i, h in enumerate(header) if h and h not in et.IGNORED_COLUMNS
                        and LOOSE_MATCH[key](h) and i not in col_map.values()), None)
            if idx is not None:
                col_map[key] = idx
    if "email" not in col_map:
        return None

    mapped = set(col_map.values())
    extra = [i for i, h in enumerate(header) if h and i not in mapped and h not in et.IGNORED_COLUMNS]
    chips = [(k, et.PLACEHOLDER_LABELS[k]) for k in et.PLACEHOLDER_LABELS
             if k in col_map or k == "lh" or (k == "han" and "songay" in col_map)]
    chips += [(originals[i], originals[i]) for i in extra]

    tcol = next((i for i, h in enumerate(header) if h in ("trạng thái", "trang thai", "trangthai")), None)
    scol = next((i for i, h in enumerate(header) if h in et.STT_COLUMNS), None)
    data_rows, auto = [], 0
    for row in rows[1:]:
        if not row or all(c is None or str(c).strip() == "" for c in row): continue
        fields = {header[i]: et.format_cell(row[i] if i < len(row) else None) for i in extra}
        for key, i in col_map.items():
            fields[key] = et.format_cell(row[i] if i < len(row) else None)
        fields["email"] = fields["email"].lower()
        if not fields.get("lh"):
            fields["lh"] = et.DEFAULT_CONTACT_PHONE
        if "han" not in col_map and fields.get("songay"):
            fields["han"] = et.derive_due(fields["songay"])
        for money_field in ("sotien", "tongduno"):
            if money_field in fields:
                fields[money_field] = et.format_money(fields[money_field])
        for h in ["sdt"] + [header[i] for i in extra if "điện thoại" in header[i]]:   # Excel bỏ mất số 0 đầu của SĐT
            if fields.get(h, "").isdigit() and len(fields[h]) == 9:
                fields[h] = "0" + fields[h]
        note = fields.get("noidung", "").strip()
        if note:
            tpl = et.find_template(note, templates)
            if tpl is None:
                tpl = {"name": CUSTOM_NAME, "subject": et.CUSTOM_SUBJECT, "text": note, "html": False}
            else:
                auto += 1
        else:
            tpl = et.template_for_days(et.days_overdue(fields.get("songay"), fields.get("han")), templates)
            auto += tpl is not None
        email = fields["email"]
        done = tcol is not None and tcol < len(row) and et.norm(row[tcol]) in DONE_MARKS
        # STT: lấy theo cột STT của Excel nếu có, không có thì tự đánh 1, 2, 3...
        stt = et.format_cell(row[scol]) if scol is not None and scol < len(row) else ""
        stt = re.sub(r"\.0+$", "", stt) or str(len(data_rows) + 1)
        data_rows.append({
            "stt": stt,
            "email": email,
            **{k: fields.get(k, "") for k in ("hoten", "mahd", "han", "sotien", "noidung")},
            "fields": fields,
            "tpl": dict(tpl) if tpl else None,
            "status": "Thành công" if done else "Chưa gửi" if EMAIL_RE.match(email) else "Lỗi Email",
            "selected": bool(EMAIL_RE.match(email)) and not done,
        })
    return data_rows, chips, auto


def export_rows(data_rows) -> list[list]:
    """Tiêu đề chuẩn + mỗi khách 1 dòng; Nội dung = email đã điền biến, Trạng thái = kết quả gửi."""
    out = [list(et.EXPORT_HEADER)]
    for n, r in enumerate(data_rows, 1):
        tpl, f = r["tpl"], r["fields"]
        body = et.render_plain(tpl, lambda name, r=r: row_value(r, name)) if tpl else ""
        out.append([r.get("stt") or str(n), r["hoten"], r["mahd"], f.get("songay", ""), r["sotien"], f.get("tongduno", ""), f.get("sdt", ""),
                    r["email"], r["han"], body, sent_label(r["status"])])
    return out


def _now() -> float:
    """Đồng hồ đo khoảng cách giữa 2 thư (monotonic: không bị lệch khi đổi giờ máy)."""
    return time.monotonic()


def smtp_alive(server) -> bool:
    """Phiên SMTP còn dùng được không (NOOP). Gmail hay ngắt phiên để lâu giữa 2 thư."""
    if server is None:
        return False
    try:
        return server.noop()[0] == 250
    except (smtplib.SMTPException, OSError):
        return False


def short(text: str, limit: int = 60) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit] + "…"


def open_html_preview(html_text: str):
    path = et.APP_DATA_DIR / "xem_truoc_email.html"
    et.APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(html_text, encoding="utf-8")
    webbrowser.open(path.as_uri())


class EmailTextDialog(ctk.CTkToplevel):
    """Popup soạn email (tiêu đề + nội dung). Dùng cho nhập/sửa mẫu (có ô tên) và sửa email riêng 1 khách.
    resolve(tên biến) -> giá trị để xem trước, None nếu không khớp cột nào (tô đỏ).
    on_save(dict mẫu {name, subject, text, html})."""

    def __init__(self, master, title: str, header: str, tpl: dict, on_save, resolve,
                 chips: list[tuple[str, str]], preview_label: str, with_name: bool = False,
                 readonly: bool = False, templates_list: list[dict] | None = None):
        super().__init__(master)
        self.title(title)
        self.geometry("760x720")
        self.transient(master.winfo_toplevel())
        self.after(100, self._focus)
        self.on_save = on_save
        self.resolve = resolve
        self.is_html = bool(tpl.get("html"))

        if header:
            ctk.CTkLabel(self, text=header, justify="left", anchor="w").pack(fill="x", padx=15, pady=(12, 4))
        self.name_entry = None
        if with_name:
            ctk.CTkLabel(self, text="Tên mẫu:", anchor="w").pack(fill="x", padx=15, pady=(8, 0))
            self.name_entry = ctk.CTkEntry(self)
            self.name_entry.insert(0, tpl.get("name", ""))
            self.name_entry.pack(fill="x", padx=15, pady=(2, 6))
        if templates_list and not readonly:   # lấy nhanh 1 mẫu làm email riêng cho khách này
            by_name = {t["name"]: t for t in templates_list}
            pick = ctk.CTkFrame(self, fg_color="transparent")
            pick.pack(fill="x", padx=15, pady=(6, 0))
            ctk.CTkLabel(pick, text="Dùng mẫu:", text_color="gray").pack(side="left", padx=(0, 6))
            ctk.CTkOptionMenu(pick, values=list(by_name), width=280,
                              variable=ctk.StringVar(value="— Chọn mẫu —"),
                              command=lambda n: self._set_tpl(by_name[n])).pack(side="left")
        self.tpl_name = tpl.get("name", "")

        ctk.CTkLabel(self, text="Tiêu đề email:", anchor="w").pack(fill="x", padx=15, pady=(8, 0))
        self.subject_entry = ctk.CTkEntry(self)
        self.subject_entry.insert(0, tpl.get("subject", ""))
        self.subject_entry.pack(fill="x", padx=15, pady=(2, 4))
        self.subject_entry.bind("<KeyRelease>", lambda e: self._update_preview())

        box = ctk.CTkFrame(self, fg_color="transparent")
        box.pack(fill="x", padx=15, pady=(6, 0))
        ctk.CTkLabel(box, text="Chèn:", text_color="gray").grid(row=0, column=0, padx=(0, 4), sticky="w")
        for i, (key, label) in enumerate(chips):
            ctk.CTkButton(box, text=f"+ {label}", width=40, height=26, fg_color="#1f4e79", hover_color="#2a6aa5",
                          font=ctk.CTkFont(size=12), state="disabled" if readonly else "normal",
                          command=lambda k=key: self._insert_placeholder(k)
                          ).grid(row=i // CHIPS_PER_ROW, column=1 + i % CHIPS_PER_ROW, padx=2, pady=2, sticky="ew")
        note = PLACEHOLDER_HINT + "\n(chữ xanh = đã nối dữ liệu khách, chữ đỏ = file không có cột này)"
        note += ("\nĐây là mẫu HTML cũ - nội dung là mã HTML." if self.is_html
                 else "\nEmail gửi đi dùng chữ Times New Roman cỡ 12. Để 1 dòng trống giữa các đoạn văn.")
        ctk.CTkLabel(self, text=note, text_color="gray", font=ctk.CTkFont(size=11), anchor="w",
                     justify="left").pack(fill="x", padx=15)
        self.txt = ctk.CTkTextbox(self, wrap="word", height=200, font=ctk.CTkFont(family="Times New Roman", size=15))
        self.txt.pack(fill="both", expand=True, padx=15, pady=4)
        self.txt.insert("1.0", tpl.get("text", ""))
        self.txt.tag_config("ph", foreground="#5dade2")
        self.txt.tag_config("ph_bad", foreground="#ff6b6b")
        self.txt.bind("<KeyRelease>", lambda e: self._refresh())

        ctk.CTkLabel(self, text=preview_label, anchor="w", text_color="gray").pack(fill="x", padx=15)
        self.preview = ctk.CTkTextbox(self, wrap="word", height=150, fg_color=("gray95", "#1f1f1f"),
                                      font=ctk.CTkFont(family="Times New Roman", size=15))
        self.preview.pack(fill="both", expand=True, padx=15, pady=4)
        self._refresh()

        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=15, pady=10)
        ctk.CTkButton(row, text="Hủy", width=90, fg_color="#7f8c8d", hover_color="#95a5a6",
                      command=self.destroy).pack(side="right", padx=(5, 0))
        ctk.CTkButton(row, text="Xem như email thật", width=150, fg_color="#444444", hover_color="#555555",
                      command=lambda: open_html_preview(et.render_html(self._tpl(), self.resolve))
                      ).pack(side="left")
        if readonly:
            self.txt.configure(state="disabled")
            self.subject_entry.configure(state="disabled")
            ctk.CTkLabel(row, text="Đang gửi - chỉ xem, không sửa được", text_color=COLOR_WARN).pack(side="left", padx=10)
        else:
            ctk.CTkButton(row, text="Lưu", width=90, fg_color="#27ae60", hover_color="#2ecc71",
                          command=self._save).pack(side="right")

    def _focus(self):
        self.grab_set()
        self.lift()
        (self.name_entry or self.subject_entry).focus_set()

    def _tpl(self) -> dict:
        name = self.name_entry.get().strip() if self.name_entry else self.tpl_name
        return {"name": name, "subject": self.subject_entry.get().strip(),
                "text": self.txt.get("1.0", "end-1c").strip(), "html": self.is_html}

    def _set_tpl(self, tpl: dict):
        self.tpl_name = tpl["name"]
        self.is_html = bool(tpl.get("html"))
        self.subject_entry.delete(0, "end")
        self.subject_entry.insert(0, tpl["subject"])
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", tpl["text"])
        self._refresh()

    def _insert_placeholder(self, key: str):
        widget = self.focus_get()
        if widget is not None and str(widget).startswith(str(self.subject_entry)):
            self.subject_entry.insert("insert", "{%s}" % key)
        else:
            self.txt.insert("insert", "{%s}" % key)
            self.txt.focus_set()
        self._refresh()

    def _refresh(self):
        for tag in ("ph", "ph_bad"):
            self.txt.tag_remove(tag, "1.0", "end")
        content = self.txt.get("1.0", "end-1c")
        for m in et.PLACEHOLDER_RE.finditer(content):
            value = self.resolve(m.group(1))
            tag = "ph" if value is not None and str(value).strip() else "ph_bad"
            self.txt.tag_add(tag, f"1.0+{m.start()}c", f"1.0+{m.end()}c")
        self._update_preview()

    def _update_preview(self):
        tpl = self._tpl()
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("1.0", f"Tiêu đề: {et.fill(tpl['subject'], self.resolve)}\n\n"
                                   f"{et.render_plain(tpl, self.resolve)}")
        self.preview.configure(state="disabled")

    def _save(self):
        tpl = self._tpl()
        if not tpl["subject"] or not tpl["text"] or (self.name_entry and not tpl["name"]):
            messagebox.showwarning("Cảnh báo", "Chưa nhập đủ tên mẫu, tiêu đề và nội dung", parent=self)
            return
        if self.on_save(tpl) is False:
            return
        self.destroy()


class TemplatePanel(ctk.CTkFrame):
    """Cột phải: mẫu email - sao chép, áp dụng cho toàn bộ dòng, random, thêm/sửa/xóa (xóa được cả mẫu có sẵn)."""

    def __init__(self, master, app: "EmailAppPro"):
        super().__init__(master, width=320)
        self.pack_propagate(False)
        self.app = app
        self.templates = et.load()

        ctk.CTkLabel(self, text="Mẫu Email", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(10, 0))
        ctk.CTkLabel(self, text=PLACEHOLDER_HINT, text_color="gray", font=ctk.CTkFont(size=11),
                     wraplength=290).pack(padx=8, pady=(0, 5))
        self.lbl_customer = ctk.CTkLabel(self, text="", wraplength=290, justify="left", anchor="w",
                                         font=ctk.CTkFont(size=12))
        self.lbl_customer.pack(fill="x", padx=10, pady=(0, 5))
        self.group = "notice"
        self.group_buttons = {}
        group_row = ctk.CTkFrame(self, fg_color="transparent")
        group_row.pack(fill="x", padx=5, pady=(0, 5))
        for key, title in et.GROUPS.items():
            button = ctk.CTkButton(group_row, text=title, height=28, font=ctk.CTkFont(size=11),
                                   command=lambda k=key: self.set_group(k))
            button.grid(row=0, column=len(self.group_buttons), sticky="ew", padx=2)
            self.group_buttons[key] = button
        for column in range(len(self.group_buttons)):
            group_row.grid_columnconfigure(column, weight=1, uniform="template-group")
        self.bodies: list[tuple[ctk.CTkLabel, dict]] = []
        self.list = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.list.pack(fill="both", expand=True, padx=5)
        ctk.CTkButton(self, text="+ Nhập mẫu mới", command=self.add).pack(fill="x", padx=10, pady=(8, 4))
        ctk.CTkButton(self, text="🎲 Random mẫu cho người nhận", fg_color="#d35400", hover_color="#e67e22",
                      command=lambda: self.app.random_templates(
                          [t for t in self.templates if t.get("group", "notice") == self.group])
                      ).pack(fill="x", padx=10, pady=(4, 4))
        # Chỉ hiện khi đã xóa bớt mẫu có sẵn
        self.btn_restore = ctk.CTkButton(self, text="↺ Khôi phục mẫu có sẵn đã xóa", fg_color="#7f8c8d",
                                         hover_color="#95a5a6", command=self.restore)
        self.render()

    def set_group(self, key: str):
        self.group = key
        self.render()

    def render(self):
        for w in self.list.winfo_children():
            w.destroy()
        self.bodies = []
        for key, button in self.group_buttons.items():
            active = key == self.group
            button.configure(fg_color="#1f6aa5" if active else ("#34495e" if key == "notice" else
                                                                "#b7791f" if key == "request" else "#c0392b"))
        for i, t in enumerate(self.templates):
            if t.get("group", "notice") != self.group:
                continue
            card = ctk.CTkFrame(self.list, corner_radius=8, border_width=1, border_color=BORDER_IDLE)
            card.pack(fill="x", pady=4)
            title = t["name"] + ("  (HTML)" if t.get("html") else "")
            ctk.CTkLabel(card, text=title, font=ctk.CTkFont(weight="bold"), anchor="w").pack(fill="x", padx=8, pady=(6, 0))
            body = ctk.CTkLabel(card, anchor="w", justify="left", wraplength=265, font=ctk.CTkFont(size=12))
            body.pack(fill="x", padx=8)
            self.bodies.append((body, t))
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=6, pady=6)
            actions = [("Sao chép", "#1f6aa5", self.copy), ("Áp dụng", "#27ae60", self.apply)]
            if not t.get("builtin_id"):
                actions.append(("Sửa", "#34495e", self.edit))
            actions.append(("Xóa", "#c0392b", self.remove))   # mẫu nào cũng xóa được, kể cả mẫu có sẵn
            for text, color, cmd in actions:
                ctk.CTkButton(row, text=text, width=58, height=26, fg_color=color, font=ctk.CTkFont(size=12),
                              command=lambda c=cmd, n=i: c(n)).pack(side="left", padx=2, expand=True, fill="x")
        if et.deleted_builtins(self.templates):
            self.btn_restore.pack(fill="x", padx=10, pady=(0, 10))
        else:
            self.btn_restore.pack_forget()
        self.update_customer()

    def update_customer(self):
        row = self.app.selected_customer()
        if row:
            idx, r = row
            self.lbl_customer.configure(
                text=f"Khách đang chọn (dòng {idx + 1}): {r['hoten'] or '-'}\n"
                     f"HĐ {r['mahd'] or '-'} · tối thiểu {r['sotien'] or '-'}đ · "
                     f"dư nợ {r['fields'].get('tongduno') or '-'}đ · hạn {r['han'] or '-'}",
                text_color=COLOR_OK)
            resolve = lambda name: row_value(r, name)
        else:
            self.lbl_customer.configure(text="Chưa chọn khách - bấm vào 1 dòng trong bảng để điền thông tin vào mẫu",
                                        text_color=COLOR_WARN)
            resolve = lambda name: None
        for label, t in self.bodies:
            text = f"✉ {et.fill(t['subject'], resolve)}\n{et.render_plain(t, resolve)}"
            missing = et.missing_values(t["subject"] + "\n" + t["text"], resolve)
            if row and missing:
                text += "\n\nThiếu dữ liệu: " + ", ".join(dict.fromkeys(missing))
            label.configure(text=text if len(text) <= 240 else text[:240] + "…",
                            text_color=TEXT_MAIN if row else TEXT_DIM)

    def _save(self):
        try:
            et.save(self.templates)
        except OSError as e:
            messagebox.showerror("Lỗi lưu mẫu", f"Không lưu được mẫu Email:\n{e}")
        self.render()

    def _name_taken(self, name: str, skip: dict | None = None) -> bool:
        if any(t is not skip and t["name"] == name for t in self.templates):
            messagebox.showwarning("Trùng tên", "Tên mẫu đã tồn tại. Hãy chọn tên khác.")
            return True
        return False

    def copy(self, i: int):
        t = self.templates[i]
        row = self.app.selected_customer()
        resolve = (lambda name: row_value(row[1], name)) if row else (lambda name: None)
        self.clipboard_clear()
        self.clipboard_append(f"{et.fill(t['subject'], resolve)}\n\n{et.render_plain(t, resolve)}")
        who = f" cho {row[1]['hoten']}" if row else ""
        self.app.set_status(f"Đã sao chép mẫu \"{t['name']}\"{who}", COLOR_OK)

    def apply(self, i: int):
        self.app.apply_template(self.templates[i])

    def add(self):
        name = f"Mẫu {len(self.templates) + 1}"
        while any(t["name"] == name for t in self.templates):
            name += " mới"

        def on_save(tpl):
            if self._name_taken(tpl["name"]):
                return False
            self.templates.append({**tpl, "group": self.group})
            self._save()

        EmailTextDialog(self, "Nhập mẫu mới", "", {"name": name, "subject": "", "text": ""},
                        with_name=True, on_save=on_save, **self.app.template_context())

    def edit(self, i: int):
        t = self.templates[i]

        def on_save(tpl):
            if self._name_taken(tpl["name"], skip=t):
                return False
            t.update(tpl)
            self._save()

        EmailTextDialog(self, "Sửa mẫu", "", t, with_name=True, on_save=on_save, **self.app.template_context())

    def remove(self, i: int):
        t = self.templates[i]
        note = "\n(Mẫu có sẵn: lấy lại bằng nút \"Khôi phục mẫu có sẵn đã xóa\")" if t.get("builtin_id") else ""
        if messagebox.askyesno("Xóa mẫu", f"Xóa mẫu \"{t['name']}\"?{note}"):
            del self.templates[i]
            self._save()

    def restore(self):
        n = len(et.deleted_builtins(self.templates))
        if n and messagebox.askyesno("Khôi phục mẫu", f"Khôi phục {n} mẫu có sẵn đã xóa?"):
            self.templates = et.restore_builtins(self.templates)
            self._save()


class EmailAppPro(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Email Sender • Pro Connect")
        self.geometry("1550x800")

        # Biến lưu trữ
        self.data_rows = []
        self.chips = list(et.DEFAULT_CHIPS)
        self.is_running = False
        self.stop_flag = False

        self.setup_ui()
        # Khoét chừa đúng thanh trượt (nền = màu ô bản quyền, cố định) để thấy núm trượt lúc chuyển màu
        self.theme = theme_fx.ThemeTransition(self, self.theme_switch, UI_SETTINGS_FILE, hole=self.theme_switch,
                                              restyle=self._style_tree)

    def _style_tree(self, mode: str):
        """Bảng ttk.Treeview không thuộc customtkinter -> tự đổi màu theo giao diện."""
        style = tk.ttk.Style()
        if style.theme_use() != "clam":   # nạp lại theme làm mọi widget ttk vẽ lại -> chỉ nạp 1 lần
            style.theme_use("clam")
        bg, fg, head = ("white", "black", "#e5e5e5") if mode == "light" else ("#2b2b2b", "white", "#1f1f1f")
        style.configure("Treeview", background=bg, foreground=fg, fieldbackground=bg, borderwidth=0, rowheight=30)
        style.configure("Treeview.Heading", background=head, foreground=fg, relief="flat")
        style.map("Treeview", background=[('selected', '#1f538d')])

    def setup_ui(self):
        # --- THÔNG BÁO KEY ĐANG DÙNG + HẠN SỬ DỤNG ---
        license_bar = ctk.CTkFrame(self, fg_color="transparent")
        license_bar.pack(fill="x", padx=10, pady=(10, 0))
        ctk.CTkButton(license_bar, text="🔑 Nhập key mới", width=130, height=32, fg_color="#444444",
                      hover_color="#555555", command=self.on_change_key).pack(side="right", padx=(8, 0))
        self.btn_gmail = ctk.CTkButton(license_bar, text="", width=220, height=32, fg_color="#1f4e79",
                                       hover_color="#2a6aa5", command=self.open_smtp_settings)
        self.btn_gmail.pack(side="right", padx=(8, 0))
        self.update_gmail_button()
        # Ô bản quyền có màu cố định (xanh/vàng/đỏ theo hạn key) ở cả 2 giao diện -> đặt thanh trượt sáng/tối ở đây
        self.license_box = ctk.CTkFrame(license_bar, corner_radius=6, height=32, fg_color=LICENSE_BOX_COLOR)
        self.license_box.pack(side="left", fill="x", expand=True)
        self.lbl_license = ctk.CTkLabel(self.license_box, text="", anchor="w", height=32, fg_color="transparent",
                                        font=("Arial", 13, "bold"))
        self.lbl_license.pack(side="left", fill="x", expand=True)
        self.theme_switch = theme_fx.ThemeSwitch(self.license_box, ctk.get_appearance_mode().lower(),
                                                 bg=LICENSE_BOX_COLOR, command=lambda m: self.theme.set_theme(m))
        self.theme_switch.pack(side="right", padx=(6, 4))

        # --- TOP FRAME ---
        top_frame = ctk.CTkFrame(self, fg_color="transparent")
        top_frame.pack(fill="x", padx=10, pady=10)

        self.btn_import = ctk.CTkButton(top_frame, text="Import Excel...", command=self.import_excel, width=120)
        self.btn_import.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(
            top_frame,
            text="Excel: Email | Họ tên | Mã HĐ | Hạn thanh toán | Số tiền (+ cột bất kỳ, dùng làm {biến} trong mẫu)",
            text_color="gray",
        ).pack(side="left", padx=10)

        self.btn_export = ctk.CTkButton(top_frame, text="Xuất Excel", command=self.export_excel, width=100, fg_color="#444444", hover_color="#555555")
        self.btn_export.pack(side="right", padx=5)

        # --- SEARCH BAR ---
        search_frame = ctk.CTkFrame(self, fg_color="transparent")
        search_frame.pack(fill="x", padx=10, pady=(0, 10))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *a: self.update_table())
        self.entry_search = ctk.CTkEntry(search_frame, placeholder_text="Tìm kiếm...", textvariable=self.search_var)
        self.entry_search.pack(fill="x")

        # --- TABLE + EMAIL TEMPLATE PANEL ---
        content_frame = ctk.CTkFrame(self, fg_color="transparent")
        content_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.template_panel = TemplatePanel(content_frame, self)
        self.template_panel.pack(side="right", fill="y", padx=(10, 0))

        table_frame = ctk.CTkFrame(content_frame)
        table_frame.pack(side="left", fill="both", expand=True)

        self._style_tree(ctk.get_appearance_mode().lower())

        columns = ("select", "stt", "email", "hoten", "mahd", "han", "sotien", "mau", "tieude", "status")
        self.tree = tk.ttk.Treeview(table_frame, columns=columns, show="headings", selectmode="extended")
        for col, text, width, anchor in (
            ("select", "☑", 40, "center"), ("stt", "STT", 45, "center"), ("email", "Email khách hàng", 190, "center"),
            ("hoten", "Họ tên", 150, "center"), ("mahd", "Mã hợp đồng", 100, "center"),
            ("han", "Hạn thanh toán", 100, "center"), ("sotien", "Số tiền", 110, "center"),
            ("mau", "Mẫu", 130, "w"), ("tieude", "Tiêu đề email", 240, "w"), ("status", "Trạng thái", 100, "center"),
        ):
            self.tree.heading(col, text=text)
            # Cột ☑ / STT cố định độ rộng (giống Zalo), không bị kéo giãn hay ép nhỏ mất
            fixed = col in ("select", "stt")
            self.tree.column(col, width=width, anchor=anchor, minwidth=width if fixed else 20, stretch=not fixed)
        self.tree.tag_configure("success", foreground=COLOR_OK)
        # Thư không gửi được (thất bại / email sai): cả dòng nền đỏ chữ trắng, giống tool Zalo / SMS
        self.tree.tag_configure("fail", background="#c62828", foreground="white")
        self.tree.tag_configure("notpl", foreground="#cfcfcf")

        scrollbar = ctk.CTkScrollbar(table_frame, command=self.tree.yview)
        self.tree.configure(yscroll=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.tree.bind("<Button-1>", self.on_tree_click)
        self.tree.bind("<Double-1>", self.on_double_click)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.template_panel.update_customer())

        # --- BOTTOM FRAME ---
        bottom_frame = ctk.CTkFrame(self, fg_color="transparent")
        bottom_frame.pack(fill="x", padx=10, pady=10)

        ctk.CTkButton(bottom_frame, text="Chọn tất cả", command=self.select_all, width=100).pack(side="left", padx=5)
        ctk.CTkButton(bottom_frame, text="Bỏ chọn", command=self.deselect_all, width=100).pack(side="left", padx=5)
        ctk.CTkLabel(bottom_frame, text="Bấm 1 dòng (Ctrl/Shift chọn nhiều) rồi 'Áp dụng' mẫu · Nhấp đúp để sửa email riêng",
                     text_color="gray").pack(side="left", padx=10)

        self.btn_stop = ctk.CTkButton(bottom_frame, text="Dừng", command=self.stop_sending, width=80, fg_color="#d32f2f", hover_color="#b71c1c", state="disabled")
        self.btn_stop.pack(side="right", padx=5)

        self.btn_send = ctk.CTkButton(bottom_frame, text="Gửi Email", command=self.start_sending, width=120, fg_color="#2e7d32", hover_color="#1b5e20", font=("Arial", 14, "bold"))
        self.btn_send.pack(side="right", padx=5)

        self.btn_preview = ctk.CTkButton(bottom_frame, text="Xem trước", command=self.preview_email, width=100, fg_color="#444444", hover_color="#555555")
        self.btn_preview.pack(side="right", padx=5)

        delay_frame = ctk.CTkFrame(bottom_frame, fg_color="transparent")
        delay_frame.pack(side="right", padx=15)
        ctk.CTkLabel(delay_frame, text="Khoảng cách (giây):").pack(side="left", padx=5)
        self.entry_delay = ctk.CTkEntry(delay_frame, width=60)
        self.entry_delay.insert(0, "5")
        self.entry_delay.pack(side="left")
        self.lbl_countdown = ctk.CTkLabel(delay_frame, text="", width=170, text_color=COLOR_WARN,
                                          font=ctk.CTkFont(size=13, weight="bold"))
        self.lbl_countdown.pack(side="left", padx=(8, 0))

        # --- STATUS BAR ---
        self.lbl_status = ctk.CTkLabel(self, text="Sẵn sàng...", anchor="w", text_color="gray")
        self.lbl_status.pack(fill="x", padx=10, pady=(0, 5))

    def update_gmail_button(self):
        s = smtp_settings.load()
        if smtp_settings.is_configured(s):
            self.btn_gmail.configure(text=f"📧 {short(s['user'], 26)}", fg_color="#1f4e79")
        else:
            self.btn_gmail.configure(text="📧 Cài đặt Gmail gửi thư", fg_color="#d35400")

    def open_smtp_settings(self, then=None):
        if self.is_running:
            messagebox.showinfo("Đang gửi", "Hãy dừng gửi trước khi đổi Gmail.")
            return

        def on_saved(_s):
            self.update_gmail_button()
            if then:
                self.after(100, then)
        smtp_settings.SmtpDialog(self, on_saved)

    def set_status(self, text, color="gray"):
        """An toàn khi gọi từ luồng gửi."""
        self.after(0, lambda: self.lbl_status.configure(text=text, text_color=color))

    def set_license(self, info):
        self.license_info = info
        bg, fg = banner_colors(info)
        self.license_box.configure(fg_color=bg)
        self.lbl_license.configure(text="   " + LICENSE.status_text(info), text_color=fg)
        self.theme_switch.configure(bg=bg)

    def on_change_key(self):
        if self.is_running:
            messagebox.showwarning("Đang gửi", "Hãy dừng gửi email trước khi đổi key.")
            return
        info = change_key(self)
        if info:
            self.set_license(info)

    def recheck_license(self):
        """Mỗi giờ cập nhật số ngày còn lại / kiểm tra lại key (cache 24h, quá hạn mới gọi server)."""
        if not self.is_running:
            info = ensure_license(self, "verify")
            if not info:
                self.destroy()
                return
            self.set_license(info)
        self.after(60 * 60 * 1000, self.recheck_license)

    # ================== EXCEL ==================
    def import_excel(self):
        if self.is_running:
            messagebox.showwarning("Đang gửi", "Hãy dừng gửi trước khi import file khác.")
            return
        file_path = filedialog.askopenfilename(filetypes=[("Excel files", "*.xlsx *.xls")])
        if not file_path: return
        try:
            wb = load_workbook(file_path, data_only=True)
            sheet = wb.active
            rows = list(sheet.iter_rows(values_only=True))
            if not rows: return

            parsed = parse_excel_rows(rows, self.template_panel.templates)
            if parsed is None:
                messagebox.showerror("Lỗi", "Không tìm thấy cột 'Email' trong file Excel!")
                return
            self.data_rows, self.chips, auto = parsed
            self.update_table()
            first = self.tree.get_children()
            if first:   # chọn sẵn khách đầu tiên để cột mẫu hiện nội dung đã điền
                self.tree.selection_set(first[0])
                self.tree.focus(first[0])
            own = sum(1 for item in self.data_rows if item["tpl"] and item["tpl"]["name"] == CUSTOM_NAME)
            no_tpl = sum(1 for item in self.data_rows if not item["tpl"])
            valid = sum(1 for item in self.data_rows if item["selected"])
            invalid = len(self.data_rows) - valid
            self.lbl_status.configure(
                text=f"Đã tải {len(self.data_rows)} dòng; {valid} email hợp lệ đã được chọn"
                     + (f", {invalid} email sai định dạng." if invalid else ".")
                     + f" Tự gán mẫu cho {auto} dòng"
                     + (f", {own} dòng dùng nội dung riêng trong Excel" if own else "")
                     + (f", {no_tpl} dòng chưa có mẫu (Áp dụng / Random)." if no_tpl else "."),
                text_color=COLOR_OK if not invalid else COLOR_WARN,
            )
            self.template_panel.update_customer()
        except Exception as e:
            messagebox.showerror("Lỗi đọc file", str(e))

    def export_excel(self):
        if not self.data_rows: return
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel files", "*.xlsx")])
        if not path: return
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        for values in export_rows(self.data_rows):
            ws.append(values)
        try:
            wb.save(path)
        except OSError as e:   # vd file cùng tên đang mở trong Excel -> báo cho người dùng thay vì im lặng
            messagebox.showerror("Lỗi", f"Không lưu được file Excel (file đang mở?):\n{e}")
            return
        messagebox.showinfo("Thành công", "Đã xuất file Excel!")

    # ================== BẢNG ==================
    def _row_values(self, r):
        tpl = r["tpl"]
        subject = et.fill(tpl["subject"], lambda name: row_value(r, name)) if tpl else ""
        return ("☑" if r["selected"] else "☐", r.get("stt", ""), r["email"], r["hoten"], r["mahd"], r["han"], r["sotien"],
                tpl["name"] if tpl else NO_TEMPLATE, short(subject), status_display(r["status"]))

    def _row_tag(self, i, r):
        if r["status"] == "Thành công": return "success"
        if r["status"] in FAILED_STATUSES: return "fail"
        return "notpl" if not r["tpl"] else ("even" if i % 2 == 0 else "odd")

    def update_table(self):
        keyword = self.search_var.get().lower().strip()
        selected = set(self.tree.selection())
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self.data_rows):
            values = self._row_values(r)
            if keyword and keyword not in " ".join(map(str, values)).lower():
                continue
            self.tree.insert("", "end", iid=str(i), values=values, tags=(self._row_tag(i, r),))
        keep = [iid for iid in selected if self.tree.exists(iid)]
        if keep:
            self.tree.selection_set(keep)

    def refresh_rows(self, indices):
        for i in indices:
            if self.tree.exists(str(i)):
                r = self.data_rows[i]
                self.tree.item(str(i), values=self._row_values(r), tags=(self._row_tag(i, r),))

    def on_tree_click(self, event):
        region = self.tree.identify("region", event.x, event.y)
        if region == "cell":
            col = self.tree.identify_column(event.x)
            if col == "#1":
                item = self.tree.identify_row(event.y)
                if item:
                    row = self.data_rows[int(item)]
                    row["selected"] = not row["selected"]
                    self.tree.set(item, "select", "☑" if row["selected"] else "☐")
                    return "break"

    def on_double_click(self, event):
        item = self.tree.identify_row(event.y)
        if not item or self.tree.identify_column(event.x) == "#1":
            return
        idx = int(item)
        r = self.data_rows[idx]
        info = (f"Khách hàng: {r['hoten'] or '-'}    Email: {r['email'] or '-'}\n"
                f"Mã HĐ: {r['mahd'] or '-'}    Hạn TT: {r['han'] or '-'}    Số tiền: {r['sotien'] or '-'}")

        def on_save(tpl):
            r["tpl"] = tpl
            self.refresh_rows([idx])
            self.set_status(f"Đã lưu email riêng cho {r['hoten'] or r['email']}", COLOR_OK)

        EmailTextDialog(self, f"Email cho dòng {idx + 1}", info,
                        r["tpl"] or {"name": "Email riêng", "subject": "", "text": ""},
                        on_save=on_save, resolve=lambda name: row_value(r, name), chips=self.chips,
                        preview_label="Xem trước email sẽ gửi:",
                        templates_list=self.template_panel.templates, readonly=self.is_running)

    def selected_customer(self):
        """(chỉ số, dòng) của khách đang chọn (dòng tô xanh) trong bảng."""
        sel = self.tree.selection() if hasattr(self, "tree") else ()
        if not sel:
            return None
        idx = int(sel[0])
        return idx, self.data_rows[idx]

    def template_context(self) -> dict:
        """resolve/chips/preview_label cho popup soạn mẫu: theo khách đang chọn, chưa có thì dữ liệu mẫu."""
        row = self.selected_customer()
        if not row and self.data_rows:
            row = 0, self.data_rows[0]
        if not row:
            return dict(resolve=et.sample_value, chips=et.DEFAULT_CHIPS,
                        preview_label="Xem trước (dữ liệu mẫu - import Excel để dùng mọi cột của file):")
        idx, r = row
        return dict(resolve=lambda name: row_value(r, name), chips=self.chips,
                    preview_label=f"Xem trước với khách dòng {idx + 1} ({r['hoten']}):")

    def _can_edit(self) -> bool:
        if not self.data_rows:
            messagebox.showwarning("Cảnh báo", "Chưa import file Excel")
            return False
        if self.is_running:
            messagebox.showwarning("Cảnh báo", "Đang gửi, hãy dừng trước khi đổi mẫu")
            return False
        return True

    def apply_template(self, tpl: dict):
        """Bấm Áp dụng: gán mẫu cho TOÀN BỘ các dòng trong bảng (mỗi người tự điền {biến} theo dữ liệu của mình)."""
        if not self._can_edit():
            return
        rows = list(range(len(self.data_rows)))
        for i in rows:
            self.data_rows[i]["tpl"] = dict(tpl)
        self.refresh_rows(rows)
        self.set_status(f"Đã áp dụng mẫu \"{tpl['name']}\" cho toàn bộ {len(rows)} dòng", COLOR_OK)
        self.template_panel.update_customer()

    def random_templates(self, templates_list: list[dict]):
        """Mỗi người nhận (dòng đang tích ☑) được gán ngẫu nhiên 1 mẫu."""
        if not self._can_edit():
            return
        if not templates_list:
            messagebox.showwarning("Cảnh báo", "Chưa có mẫu nào")
            return
        rows = [i for i, r in enumerate(self.data_rows) if r["selected"]]
        if not rows:
            messagebox.showwarning("Cảnh báo", "Chưa tích ☑ người nhận nào")
            return
        if not messagebox.askyesno("Random mẫu", f"Gán ngẫu nhiên 1 trong {len(templates_list)} mẫu cho "
                                                 f"{len(rows)} người nhận đã tích?\n"
                                                 "Mẫu đang gán của các dòng này sẽ bị thay."):
            return
        picks = {i: random.choice(templates_list) for i in rows}
        for i, t in picks.items():
            self.data_rows[i]["tpl"] = dict(t)
        self.refresh_rows(rows)
        counts = Counter(t["name"] for t in picks.values())
        self.set_status("Random: " + ", ".join(f"{n} ×{c}" for n, c in counts.most_common()), COLOR_OK)
        self.template_panel.update_customer()

    def select_all(self):
        for r in self.data_rows:
            r["selected"] = bool(EMAIL_RE.match(r["email"]))
        self.update_table()

    def deselect_all(self):
        for r in self.data_rows: r["selected"] = False
        self.update_table()

    # ================== GỬI ==================
    def preview_email(self):
        row = self.selected_customer()
        if not row:
            first = next(((i, r) for i, r in enumerate(self.data_rows) if r["selected"]), None)
            row = first
        if not row:
            messagebox.showwarning("Chú ý", "Vui lòng bấm chọn 1 khách để xem trước.")
            return
        idx, r = row
        if not r["tpl"]:
            messagebox.showwarning("Chú ý", f"Khách dòng {idx + 1} chưa được gán mẫu email.")
            return
        open_html_preview(et.render_html(r["tpl"], lambda name: row_value(r, name)))

    def start_sending(self):
        if self.is_running: return

        if not smtp_settings.is_configured():
            messagebox.showinfo("Chưa cài Gmail", "Hãy nhập Gmail và Mật khẩu ứng dụng dùng để gửi email trước.")
            self.open_smtp_settings(then=self.start_sending)
            return

        try:
            delay = int(self.entry_delay.get())
        except ValueError:
            delay = 5

        to_send = eligible_email_rows(self.data_rows)
        if not to_send:
            messagebox.showinfo(
                "Thông báo",
                "Chưa tích ☑ email nào để gửi (hoặc các email đã tích sai định dạng).",
            )
            return
        no_tpl = [r for r in to_send if not r["tpl"]]
        if no_tpl:
            messagebox.showwarning(
                "Chưa gán mẫu",
                f"Có {len(no_tpl)} người nhận chưa được gán mẫu email (ví dụ: {no_tpl[0]['hoten'] or no_tpl[0]['email']}).\n"
                "Hãy bấm 'Áp dụng' hoặc '🎲 Random mẫu cho người nhận' trước khi gửi.")
            return
        missing = {}
        for r in to_send:
            tpl = r["tpl"]
            resolve = lambda name, r=r: row_value(r, name)
            fields = et.missing_values(tpl["subject"], resolve) + et.missing_values(tpl["text"], resolve)
            for ph in dict.fromkeys(fields):
                missing.setdefault(ph, 0)
                missing[ph] += 1
        if missing:
            messagebox.showerror(
                "Thiếu dữ liệu bắt buộc",
                "Không thể gửi khi các biến sau thiếu cột hoặc giá trị trong Excel:\n"
                + "\n".join(f"  {ph}: {n} email" for ph, n in missing.items())
                + "\n\nHãy bổ sung dữ liệu rồi thử lại.")
            return

        if not messagebox.askyesno("Xác nhận", f"Bạn có chắc muốn gửi {len(to_send)} email?"):
            return

        # Kiểm tra lại bản quyền (dùng cache 24h, quá hạn mới gọi server)
        info = ensure_license(self, "verify")
        if not info:
            return
        self.set_license(info)

        self.is_running = True
        self.stop_flag = False
        self.btn_send.configure(state="disabled", text="ĐANG GỬI...")
        self.btn_stop.configure(state="normal")
        self.lbl_status.configure(text="Đang kết nối SMTP...", text_color="orange")

        threading.Thread(target=self.process_sending, args=(to_send, delay), daemon=True).start()

    def process_sending(self, to_send, delay):
        s = smtp_settings.load()
        sender = s["user"]
        from_name = s["from_name"] or sender
        # vị trí dòng theo đối tượng (không dùng list.index: chậm và nhầm khi 2 dòng giống hệt nhau)
        row_pos = {id(r): n for n, r in enumerate(self.data_rows)}

        def refresh(r):
            idx = row_pos.get(id(r))
            if idx is not None:
                self.after(0, lambda idx=idx: self.refresh_rows([idx]))

        server = None
        try:
            server = smtp_settings.connect(sender, s["password"])
            for i, r in enumerate(to_send):
                if self.stop_flag:
                    self.set_status("Đã dừng theo yêu cầu.", "red")
                    break
                # Mốc bắt đầu gửi thư này: thư sau gửi đúng `delay` giây sau mốc này
                # (thời gian gửi nằm TRONG số giây đã chỉnh, không cộng thêm)
                started = _now()

                email_to = r["email"]
                self.set_status(f"Đang gửi {i+1}/{len(to_send)}: {email_to}", "orange")

                resolve = lambda name, r=r: row_value(r, name)
                if not smtp_alive(server):
                    # Gmail ngắt phiên lúc chờ giữa 2 thư (idle / quá số thư 1 phiên) -> kết nối lại TRƯỚC khi gửi,
                    # không thì mọi thư sau đều "Thất bại". Kết nối lại lỗi -> báo lỗi kết nối và dừng.
                    if server is not None:
                        server.close()
                    server = None
                    server = smtp_settings.connect(sender, s["password"])
                try:
                    # Lỗi dữ liệu 1 dòng (vd ô Excel có xuống dòng lọt vào tiêu đề) chỉ làm hỏng email đó
                    msg = EmailMessage()
                    msg["Subject"] = " ".join(et.fill(r["tpl"]["subject"], resolve).split())
                    msg["From"] = formataddr((from_name, sender))
                    msg["To"] = email_to
                    msg.set_content(et.render_plain(r["tpl"], resolve))
                    msg.add_alternative(et.render_html(r["tpl"], resolve), subtype="html")
                    server.send_message(msg)
                    r["status"] = "Thành công"
                    r["selected"] = False   # gửi xong tự bỏ tích -> bấm Gửi lần nữa không gửi trùng
                except smtplib.SMTPServerDisconnected:
                    # Mất kết nối NGAY LÚC gửi: có thể Gmail đã nhận thư rồi mới ngắt -> KHÔNG tự gửi lại (tránh khách
                    # nhận 2 thư). Đánh Thất bại để người dùng tự xem lại; thư sau sẽ kết nối lại ở đầu vòng lặp.
                    r["status"] = "Thất bại"
                    r["selected"] = False   # có thể đã gửi rồi -> bỏ tích, người dùng xem Gmail rồi tự tích lại nếu cần
                    server.close()
                    server = None
                except Exception:
                    r["status"] = "Thất bại"

                refresh(r)

                if i < len(to_send) - 1:   # chờ giữa 2 thư, không chờ sau thư cuối
                    self._wait_until(started + delay)

        except smtplib.SMTPAuthenticationError:
            # HIỂN THỊ LỖI SAI MẬT KHẨU
            self.after(0, lambda: messagebox.showerror("Lỗi Đăng Nhập", "Gmail từ chối đăng nhập: sai địa chỉ hoặc Mật khẩu ứng dụng.\nBấm nút 📧 phía trên để nhập lại."))
            self.set_status("Lỗi xác thực tài khoản!", "red")
            self.stop_flag = True
        except Exception as e:
            # HIỂN THỊ CÁC LỖI KHÁC (Mất mạng, chặn cổng...)
            err = str(e)
            self.after(0, lambda: messagebox.showerror("Lỗi Kết Nối", f"Không thể kết nối tới Gmail:\n{err}"))
            self.set_status(f"Lỗi kết nối: {err}", "red")
            self.stop_flag = True
        finally:
            if server is not None:
                try:
                    server.quit()
                except Exception:   # phiên đã bị ngắt -> chỉ cần đóng socket
                    server.close()
            self.is_running = False
            self.after(0, lambda: self.btn_send.configure(state="normal", text="Gửi Email"))
            self.after(0, lambda: self.btn_stop.configure(state="disabled"))
            if not self.stop_flag:
                self.set_status("Hoàn tất gửi!", COLOR_OK)

    def _wait_until(self, deadline: float):
        """Đếm ngược tới đúng mốc `deadline` (giây nguyên, cập nhật mỗi lần qua 1 giây), bấm Dừng thì thôi chờ."""
        while not self.stop_flag:
            remaining = deadline - _now()
            if remaining <= 0:
                break
            secs = math.ceil(remaining)
            self.after(0, lambda secs=secs: self._show_countdown(secs))
            time.sleep(remaining - (secs - 1))   # ngủ tới lúc số giây hiển thị giảm 1
        self.after(0, lambda: self._show_countdown(0))

    def _show_countdown(self, secs: int):
        """secs=0 -> ẩn bộ đếm (đang gửi thư / đã xong)."""
        self.lbl_countdown.configure(text=f"⏱ thư tiếp theo sau {secs}s" if secs else "")

    def stop_sending(self):
        self.stop_flag = True
        self.lbl_status.configure(text="Đang dừng lại...", text_color="orange")

if __name__ == "__main__":
    app = EmailAppPro()
    app.withdraw()   # ẩn cửa sổ chính cho tới khi có key hợp lệ
    license_info = ensure_license(app, "login")
    if not license_info:
        app.destroy()
    else:
        app.set_license(license_info)
        app.after(60 * 60 * 1000, app.recheck_license)
        # customtkinter: withdraw() truoc mainloop -> mainloop() an lai cua so khi to mau thanh tieu de (Windows).
        # Hien cua so sau khi mainloop da chay de khong bi an mat.
        app.after(0, app.deiconify)
        app.mainloop()
