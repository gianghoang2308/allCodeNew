import os
import re
import json
import html
import smtplib
import ssl
import time
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path
from datetime import datetime
import customtkinter as ctk
from openpyxl import load_workbook
from dotenv import load_dotenv

from license_gate import LICENSE, banner_colors, change_key, ensure_license

# Load biến môi trường
load_dotenv()

# Cấu hình màu sắc (Dark Mode)
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
SMTP_USER = os.getenv("SMTP_USER")
SMTP_PASS = os.getenv("SMTP_PASS")
FROM_NAME = os.getenv("FROM_NAME", "Hệ thống")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
APP_DATA_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "SpamEmail"
EMAIL_TEMPLATES_FILE = APP_DATA_DIR / "email_templates.json"
def eligible_email_rows(rows):
    return [
        row for row in rows
        if row.get("selected") and EMAIL_RE.match(row.get("email", ""))
        and row.get("status") != "Thành công"
    ]


def render_template(template, row, escape_html=False):
    for key in ("email", "hoten", "mahd", "han", "sotien", "noidung"):
        value = str(row.get(key) or "")
        if escape_html:
            value = html.escape(value, quote=True)
        template = template.replace("{{" + key + "}}", value)
    return template


def load_email_templates():
    if EMAIL_TEMPLATES_FILE.exists():
        templates = json.loads(EMAIL_TEMPLATES_FILE.read_text(encoding="utf-8"))
        if not isinstance(templates, list) or not templates or not all(
            isinstance(item, dict) and isinstance(item.get("name"), str)
            and isinstance(item.get("subject"), str) and isinstance(item.get("body"), str)
            for item in templates
        ):
            raise ValueError("Danh sách mẫu Email không đúng định dạng.")
        return templates

    template_path = Path(__file__).with_name("template.html")
    body = template_path.read_text(encoding="utf-8") if template_path.exists() else (
        "<p>Kính gửi {{hoten}},</p><p>{{noidung}}</p>"
    )
    return [{"name": "Mẫu mặc định", "subject": "Thông báo thanh toán hợp đồng {{mahd}}", "body": body}]


def save_email_templates(templates):
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    temp_path = EMAIL_TEMPLATES_FILE.with_suffix(".tmp")
    temp_path.write_text(json.dumps(templates, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp_path, EMAIL_TEMPLATES_FILE)

class EmailAppPro(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Email Sender • Pro Connect")
        self.geometry("1500x800")
        
        # Biến lưu trữ
        self.data_rows = [] 
        self.is_running = False
        self.stop_flag = False
        self.email_templates = load_email_templates()
        self.active_template_index = 0
        
        self.setup_ui()

    def setup_ui(self):
        # --- THÔNG BÁO KEY ĐANG DÙNG + HẠN SỬ DỤNG ---
        license_bar = ctk.CTkFrame(self, fg_color="transparent")
        license_bar.pack(fill="x", padx=10, pady=(10, 0))
        ctk.CTkButton(license_bar, text="🔑 Nhập key mới", width=130, height=32, fg_color="#444444",
                      hover_color="#555555", command=self.on_change_key).pack(side="right", padx=(8, 0))
        self.lbl_license = ctk.CTkLabel(license_bar, text="", anchor="w", corner_radius=6, height=32,
                                        font=("Arial", 13, "bold"))
        self.lbl_license.pack(side="left", fill="x", expand=True)

        # --- TOP FRAME ---
        top_frame = ctk.CTkFrame(self, fg_color="transparent")
        top_frame.pack(fill="x", padx=10, pady=10)

        self.btn_import = ctk.CTkButton(top_frame, text="Import Excel...", command=self.import_excel, width=120)
        self.btn_import.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(
            top_frame,
            text="Excel: Email | Họ tên | Mã HĐ | Hạn thanh toán | Số tiền | Nội dung",
            text_color="gray",
        ).pack(side="left", padx=10)

        self.btn_export = ctk.CTkButton(top_frame, text="Xuất Excel", command=self.export_excel, width=100, fg_color="#444444", hover_color="#555555")
        self.btn_export.pack(side="right", padx=5)

        # --- SEARCH BAR ---
        search_frame = ctk.CTkFrame(self, fg_color="transparent")
        search_frame.pack(fill="x", padx=10, pady=(0, 10))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", self.filter_table)
        self.entry_search = ctk.CTkEntry(search_frame, placeholder_text="Tìm kiếm...", textvariable=self.search_var)
        self.entry_search.pack(fill="x")

        # --- TABLE + EMAIL TEMPLATE PANEL ---
        content_frame = ctk.CTkFrame(self, fg_color="transparent")
        content_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        template_panel = ctk.CTkFrame(content_frame, width=320)
        template_panel.pack(side="right", fill="y", padx=(10, 0))
        template_panel.pack_propagate(False)
        ctk.CTkLabel(template_panel, text="Mẫu Email", font=("Arial", 16, "bold")).pack(pady=(10, 4))
        self.template_picker = ctk.CTkOptionMenu(
            template_panel,
            values=[item["name"] for item in self.email_templates],
            command=self.select_email_template,
        )
        self.template_picker.pack(fill="x", padx=10, pady=4)
        self.template_name_entry = ctk.CTkEntry(template_panel, placeholder_text="Tên mẫu")
        self.template_name_entry.pack(fill="x", padx=10, pady=4)
        self.template_subject_entry = ctk.CTkEntry(template_panel, placeholder_text="Tiêu đề email")
        self.template_subject_entry.pack(fill="x", padx=10, pady=4)
        ctk.CTkLabel(
            template_panel,
            text="Nội dung hỗ trợ {{hoten}}, {{mahd}}, {{han}}, {{sotien}}, {{noidung}}, {{email}}",
            text_color="gray",
            wraplength=285,
            justify="left",
        ).pack(fill="x", padx=10, pady=(4, 2))
        self.template_body_editor = ctk.CTkTextbox(template_panel, wrap="word")
        self.template_body_editor.pack(fill="both", expand=True, padx=10, pady=4)
        template_buttons = ctk.CTkFrame(template_panel, fg_color="transparent")
        template_buttons.pack(fill="x", padx=8, pady=(4, 10))
        ctk.CTkButton(template_buttons, text="Lưu mẫu", command=self.save_current_template).pack(
            side="left", expand=True, fill="x", padx=2
        )
        ctk.CTkButton(template_buttons, text="Mẫu mới", command=self.add_email_template).pack(
            side="left", expand=True, fill="x", padx=2
        )
        ctk.CTkButton(
            template_buttons, text="Xóa", fg_color="#7f8c8d", hover_color="#95a5a6",
            command=self.delete_email_template,
        ).pack(side="left", expand=True, fill="x", padx=2)
        self.template_picker.set(self.email_templates[0]["name"])
        self.load_template_into_editor(0)

        table_frame = ctk.CTkFrame(content_frame)
        table_frame.pack(side="left", fill="both", expand=True)

        style = tk.ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", background="#2b2b2b", foreground="white", fieldbackground="#2b2b2b", borderwidth=0, rowheight=30)
        style.configure("Treeview.Heading", background="#1f1f1f", foreground="white", relief="flat")
        style.map("Treeview", background=[('selected', '#1f538d')])

        columns = ("select", "email", "hoten", "mahd", "han", "sotien", "noidung", "status")
        self.tree = tk.ttk.Treeview(table_frame, columns=columns, show="headings", selectmode="extended")
        
        self.tree.heading("select", text="☑")
        self.tree.column("select", width=40, anchor="center")
        self.tree.heading("email", text="Email khách hàng")
        self.tree.column("email", width=190, anchor="center")
        self.tree.heading("hoten", text="Họ tên", anchor="center")
        self.tree.column("hoten", width=150, anchor="center")
        self.tree.heading("mahd", text="Mã hợp đồng")
        self.tree.column("mahd", width=100, anchor="center")
        self.tree.heading("han", text="Hạn thanh toán")
        self.tree.column("han", width=100, anchor="center")
        self.tree.heading("sotien", text="Số tiền", anchor="center")
        self.tree.column("sotien", width=120, anchor="center")
        self.tree.heading("noidung", text="Nội dung")
        self.tree.column("noidung", width=250)
        self.tree.heading("status", text="Trạng thái")
        self.tree.column("status", width=100, anchor="center")

        scrollbar = ctk.CTkScrollbar(table_frame, command=self.tree.yview)
        self.tree.configure(yscroll=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.tree.bind("<Button-1>", self.on_tree_click)

        # --- BOTTOM FRAME ---
        bottom_frame = ctk.CTkFrame(self, fg_color="transparent")
        bottom_frame.pack(fill="x", padx=10, pady=10)

        ctk.CTkButton(bottom_frame, text="Chọn tất cả", command=self.select_all, width=100).pack(side="left", padx=5)
        ctk.CTkButton(bottom_frame, text="Bỏ chọn", command=self.deselect_all, width=100).pack(side="left", padx=5)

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

        # --- STATUS BAR ---
        self.lbl_status = ctk.CTkLabel(self, text="Sẵn sàng...", anchor="w", text_color="gray")
        self.lbl_status.pack(fill="x", padx=10, pady=(0, 5))

    def set_license(self, info):
        self.license_info = info
        bg, fg = banner_colors(info)
        self.lbl_license.configure(text="   " + LICENSE.status_text(info), fg_color=bg, text_color=fg)

    def load_template_into_editor(self, index):
        self.active_template_index = index
        template = self.email_templates[index]
        self.template_name_entry.delete(0, "end")
        self.template_name_entry.insert(0, template["name"])
        self.template_subject_entry.delete(0, "end")
        self.template_subject_entry.insert(0, template["subject"])
        self.template_body_editor.delete("1.0", "end")
        self.template_body_editor.insert("1.0", template["body"])

    def select_email_template(self, name):
        index = next((i for i, item in enumerate(self.email_templates) if item["name"] == name), None)
        if index is not None:
            self.load_template_into_editor(index)

    def save_current_template(self):
        name = self.template_name_entry.get().strip()
        subject = self.template_subject_entry.get().strip()
        body = self.template_body_editor.get("1.0", "end-1c")
        if not name or not subject or not body.strip():
            messagebox.showwarning("Thiếu thông tin", "Tên mẫu, tiêu đề và nội dung không được để trống.")
            return
        if any(i != self.active_template_index and item["name"] == name
               for i, item in enumerate(self.email_templates)):
            messagebox.showwarning("Trùng tên", "Tên mẫu đã tồn tại. Hãy chọn tên khác.")
            return
        self.email_templates[self.active_template_index] = {"name": name, "subject": subject, "body": body}
        try:
            save_email_templates(self.email_templates)
        except OSError as e:
            messagebox.showerror("Lỗi lưu mẫu", f"Không lưu được mẫu Email:\n{e}")
            return
        self.template_picker.configure(values=[item["name"] for item in self.email_templates])
        self.template_picker.set(name)
        self.lbl_status.configure(text=f"Đã lưu mẫu “{name}”.", text_color="#4caf50")

    def add_email_template(self):
        name = f"Mẫu {len(self.email_templates) + 1}"
        while any(item["name"] == name for item in self.email_templates):
            name += " mới"
        self.email_templates.append({
            "name": name,
            "subject": "Tiêu đề email",
            "body": "<p>Kính gửi {{hoten}},</p>\n<p>{{noidung}}</p>",
        })
        self.active_template_index = len(self.email_templates) - 1
        self.template_picker.configure(values=[item["name"] for item in self.email_templates])
        self.template_picker.set(name)
        self.load_template_into_editor(self.active_template_index)
        self.save_current_template()

    def delete_email_template(self):
        if len(self.email_templates) <= 1:
            messagebox.showinfo("Mẫu Email", "Cần giữ lại ít nhất một mẫu.")
            return
        template = self.email_templates[self.active_template_index]
        if not messagebox.askyesno("Xóa mẫu", f"Xóa mẫu “{template['name']}”?"):
            return
        del self.email_templates[self.active_template_index]
        self.active_template_index = min(self.active_template_index, len(self.email_templates) - 1)
        try:
            save_email_templates(self.email_templates)
        except OSError as e:
            messagebox.showerror("Lỗi lưu mẫu", f"Không lưu được thay đổi:\n{e}")
            return
        self.template_picker.configure(values=[item["name"] for item in self.email_templates])
        self.template_picker.set(self.email_templates[self.active_template_index]["name"])
        self.load_template_into_editor(self.active_template_index)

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

    def import_excel(self):
        file_path = filedialog.askopenfilename(filetypes=[("Excel files", "*.xlsx *.xls")])
        if not file_path: return
        try:
            wb = load_workbook(file_path, data_only=True)
            sheet = wb.active
            rows = list(sheet.iter_rows(values_only=True))
            if not rows: return
            
            header = [str(c).strip().lower() if c else "" for c in rows[0]]
            col_map = {
                "email": next((i for i, h in enumerate(header) if "email" in h or "thư" in h), -1),
                "hoten": next((i for i, h in enumerate(header) if "tên" in h), -1),
                "mahd": next((i for i, h in enumerate(header) if "hợp đồng" in h or "mã hđ" in h), -1),
                "han": next((i for i, h in enumerate(header) if "hạn" in h), -1),
                "sotien": next((i for i, h in enumerate(header) if "tiền" in h), -1),
                "noidung": next((i for i, h in enumerate(header) if "nội dung" in h), -1),
            }
            if col_map["email"] == -1:
                messagebox.showerror("Lỗi", "Không tìm thấy cột 'Email' trong file Excel!")
                return

            self.data_rows = []
            for row in rows[1:]:
                if not row or all(c is None or str(c).strip() == "" for c in row): continue
                email_val = row[col_map["email"]]
                email = str(email_val).strip().lower() if email_val else ""
                
                def get_val(key):
                    idx = col_map[key]
                    if idx == -1 or idx >= len(row) or row[idx] is None: return ""
                    val = row[idx]
                    if key == "han" and isinstance(val, datetime): return val.strftime("%d/%m/%Y")
                    if key == "sotien" and isinstance(val, (int, float)): return f"{val:,.0f}"
                    return str(val).strip()

                self.data_rows.append({
                    "email": email,
                    "hoten": get_val("hoten"),
                    "mahd": get_val("mahd"),
                    "han": get_val("han"),
                    "sotien": get_val("sotien"),
                    "noidung": get_val("noidung"),
                    "status": "Chưa gửi" if EMAIL_RE.match(email) else "Lỗi Email",
                    "selected": bool(EMAIL_RE.match(email)),
                })
            self.update_table()
            valid = sum(1 for item in self.data_rows if item["selected"])
            invalid = len(self.data_rows) - valid
            self.lbl_status.configure(
                text=f"Đã tải {len(self.data_rows)} dòng; {valid} email hợp lệ đã được chọn"
                     + (f", {invalid} email sai định dạng." if invalid else "."),
                text_color="#4caf50" if not invalid else "#f0ad4e",
            )
        except Exception as e:
            messagebox.showerror("Lỗi đọc file", str(e))

    def update_table(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for i, row in enumerate(self.data_rows):
            chk_text = "☑" if row["selected"] else "☐"
            tag = "even" if i % 2 == 0 else "odd"
            if row["status"] == "Thành công": tag = "success"
            elif row["status"] == "Thất bại": tag = "fail"
            
            self.tree.insert("", "end", iid=str(i), values=(
                chk_text, row["email"], row["hoten"], row["mahd"], row["han"],
                row["sotien"], row["noidung"], row["status"]
            ), tags=(tag,))
        self.tree.tag_configure("success", foreground="#4caf50")
        self.tree.tag_configure("fail", foreground="#f44336")

    def on_tree_click(self, event):
        region = self.tree.identify("region", event.x, event.y)
        if region == "cell":
            col = self.tree.identify_column(event.x)
            if col == "#1":
                item = self.tree.identify_row(event.y)
                if item:
                    idx = int(item)   # iid cua moi dong = chi so trong self.data_rows
                    row = self.data_rows[idx]
                    row["selected"] = not row["selected"]
                    # Chi doi o tick cua dong nay -> giu nguyen bo loc tim kiem va vi tri cuon
                    self.tree.set(item, "select", "☑" if row["selected"] else "☐")
                    return "break"

    def select_all(self):
        for r in self.data_rows:
            r["selected"] = bool(EMAIL_RE.match(r["email"]))
        self.update_table()

    def deselect_all(self):
        for r in self.data_rows: r["selected"] = False
        self.update_table()

    def filter_table(self, *args):
        keyword = self.search_var.get().lower()
        for item in self.tree.get_children():
            self.tree.delete(item)
        for i, row in enumerate(self.data_rows):
            if keyword in str(row).lower():
                chk_text = "☑" if row["selected"] else "☐"
                self.tree.insert("", "end", iid=str(i), values=(
                    chk_text, row["email"], row["hoten"], row["mahd"], row["han"],
                    row["sotien"], row["noidung"], row["status"]
                ))

    def export_excel(self):
        if not self.data_rows: return
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel files", "*.xlsx")])
        if not path: return
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.append(["Email", "Họ tên", "Mã HĐ", "Hạn thanh toán", "Số tiền", "Nội dung", "Trạng thái"])
        for r in self.data_rows:
            ws.append([r["email"], r["hoten"], r["mahd"], r["han"], r["sotien"], r["noidung"], r["status"]])
        wb.save(path)
        messagebox.showinfo("Thành công", "Đã xuất file Excel!")

    def preview_email(self):
        selected_row = next((r for r in self.data_rows if r["selected"]), None)
        if not selected_row:
            messagebox.showwarning("Chú ý", "Vui lòng chọn 1 dòng để xem trước.")
            return
        template = self.current_email_template()
        subject = render_template(template["subject"], selected_row)
        body = render_template(template["body"], selected_row, escape_html=True)
        preview_win = ctk.CTkToplevel(self)
        preview_win.title("Xem trước Email")
        preview_win.geometry("600x500")
        textbox = ctk.CTkTextbox(preview_win)
        textbox.pack(fill="both", expand=True, padx=10, pady=10)
        textbox.insert("1.0", f"Tiêu đề: {subject}\n\n{body}")
        textbox.configure(state="disabled")

    def current_email_template(self):
        return {
            "name": self.template_name_entry.get().strip(),
            "subject": self.template_subject_entry.get().strip(),
            "body": self.template_body_editor.get("1.0", "end-1c"),
        }

    def start_sending(self):
        if self.is_running: return
        
        try:
            delay = int(self.entry_delay.get())
        except:
            delay = 5
            
        to_send = eligible_email_rows(self.data_rows)
        if not to_send:
            messagebox.showinfo(
                "Thông báo",
                "Chưa chọn email nào để gửi (hoặc các email đã chọn sai định dạng / đã gửi thành công).",
            )
            return

        if not messagebox.askyesno("Xác nhận", f"Bạn có chắc muốn gửi {len(to_send)} email?"):
            return

        # Kiểm tra lại bản quyền (dùng cache 24h, quá hạn mới gọi server)
        info = ensure_license(self, "verify")
        if not info:
            return
        self.set_license(info)

        template = self.current_email_template()
        if not template["subject"] or not template["body"].strip():
            messagebox.showwarning("Thiếu mẫu", "Tiêu đề và nội dung mẫu email không được để trống.")
            return

        self.is_running = True
        self.stop_flag = False
        self.btn_send.configure(state="disabled", text="ĐANG GỬI...")
        self.btn_stop.configure(state="normal")
        self.lbl_status.configure(text="Đang kết nối SMTP...", text_color="orange")

        threading.Thread(target=self.process_sending, args=(to_send, delay, template), daemon=True).start()

    def process_sending(self, to_send, delay, email_template=None):
        to_send = eligible_email_rows(to_send)
        if not to_send:
            self.after(0, lambda: self.lbl_status.configure(
                text="Không gửi: chưa chọn email hợp lệ nào.",
                text_color="#f0ad4e",
            ))
            return
        try:
            template = email_template or self.current_email_template()

            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=context, timeout=30) as server:
                server.login(SMTP_USER, SMTP_PASS)
                
                for i, r in enumerate(to_send):
                    if self.stop_flag:
                        self.lbl_status.configure(text="Đã dừng theo yêu cầu.", text_color="red")
                        break

                    email_to = r["email"]
                    self.lbl_status.configure(text=f"Đang gửi {i+1}/{len(to_send)}: {email_to}")
                    
                    html_content = render_template(template["body"], r, escape_html=True)
                    subject = render_template(template["subject"], r)
                    msg = EmailMessage()
                    msg["Subject"] = subject
                    msg["From"] = formataddr((FROM_NAME, SMTP_USER))
                    msg["To"] = email_to
                    msg.set_content(f"Xin chào {r['hoten']}, vui lòng xem email dưới dạng HTML.")
                    msg.add_alternative(html_content, subtype="html")

                    try:
                        server.send_message(msg)
                        r["status"] = "Thành công"
                    except Exception as e:
                        r["status"] = "Thất bại"
                    
                    self.after(0, self.update_table)
                    
                    for _ in range(delay):
                        if self.stop_flag: break
                        time.sleep(1)
                        
        except smtplib.SMTPAuthenticationError:
            # HIỂN THỊ LỖI SAI MẬT KHẨU
            self.after(0, lambda: messagebox.showerror("Lỗi Đăng Nhập", "Sai tài khoản hoặc Mật khẩu ứng dụng (SMTP_PASS).\nVui lòng kiểm tra lại file .env!"))
            self.lbl_status.configure(text="Lỗi xác thực tài khoản!", text_color="red")
        except Exception as e:
            # HIỂN THỊ CÁC LỖI KHÁC (Mất mạng, chặn cổng...)
            self.after(0, lambda: messagebox.showerror("Lỗi Kết Nối", f"Không thể kết nối tới Gmail:\n{str(e)}"))
            self.lbl_status.configure(text=f"Lỗi kết nối: {e}", text_color="red")
        finally:
            self.is_running = False
            self.after(0, lambda: self.btn_send.configure(state="normal", text="Gửi Email"))
            self.after(0, lambda: self.btn_stop.configure(state="disabled"))
            if not self.stop_flag:
                self.lbl_status.configure(text="Hoàn tất gửi!", text_color="#4caf50")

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
