import os
import re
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

class EmailAppPro(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Email Sender • Pro Connect")
        self.geometry("1100x700")
        
        # Biến lưu trữ
        self.data_rows = [] 
        self.is_running = False
        self.stop_flag = False
        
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

        ctk.CTkLabel(top_frame, text="Excel: Số điện thoại | Họ tên | Mã HĐ | Hạn thanh toán | Số tiền | Nội dung", text_color="gray").pack(side="left", padx=10)

        self.btn_export = ctk.CTkButton(top_frame, text="Xuất Excel", command=self.export_excel, width=100, fg_color="#444444", hover_color="#555555")
        self.btn_export.pack(side="right", padx=5)

        # --- SEARCH BAR ---
        search_frame = ctk.CTkFrame(self, fg_color="transparent")
        search_frame.pack(fill="x", padx=10, pady=(0, 10))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", self.filter_table)
        self.entry_search = ctk.CTkEntry(search_frame, placeholder_text="Tìm kiếm...", textvariable=self.search_var)
        self.entry_search.pack(fill="x")

        # --- TABLE FRAME ---
        table_frame = ctk.CTkFrame(self)
        table_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        style = tk.ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", background="#2b2b2b", foreground="white", fieldbackground="#2b2b2b", borderwidth=0, rowheight=30)
        style.configure("Treeview.Heading", background="#1f1f1f", foreground="white", relief="flat")
        style.map("Treeview", background=[('selected', '#1f538d')])

        columns = ("select", "sdt", "hoten", "mahd", "han", "sotien", "noidung", "check", "status")
        self.tree = tk.ttk.Treeview(table_frame, columns=columns, show="headings", selectmode="extended")
        
        self.tree.heading("select", text="☑")
        self.tree.column("select", width=40, anchor="center")
        self.tree.heading("sdt", text="SĐT")
        self.tree.column("sdt", width=100)
        self.tree.heading("hoten", text="Họ tên")
        self.tree.column("hoten", width=150)
        self.tree.heading("mahd", text="Mã hợp đồng")
        self.tree.column("mahd", width=100, anchor="center")
        self.tree.heading("han", text="Hạn thanh toán")
        self.tree.column("han", width=100, anchor="center")
        self.tree.heading("sotien", text="Số tiền")
        self.tree.column("sotien", width=120, anchor="e")
        self.tree.heading("noidung", text="Nội dung")
        self.tree.column("noidung", width=250)
        self.tree.heading("check", text="Kiểm tra")
        self.tree.column("check", width=80, anchor="center")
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
                "sdt": next((i for i, h in enumerate(header) if "điện thoại" in h or "sđt" in h), -1),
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
                    "sdt": get_val("sdt"),
                    "hoten": get_val("hoten"),
                    "mahd": get_val("mahd"),
                    "han": get_val("han"),
                    "sotien": get_val("sotien"),
                    "noidung": get_val("noidung"),
                    "check": "Hợp lệ" if EMAIL_RE.match(email) else "Lỗi Email",
                    "status": "Chưa gửi",
                    "selected": True
                })
            self.update_table()
            self.lbl_status.configure(text=f"Đã tải {len(self.data_rows)} dòng dữ liệu.", text_color="#4caf50")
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
            
            self.tree.insert("", "end", values=(
                chk_text, row["sdt"], row["hoten"], row["mahd"], row["han"], 
                row["sotien"], row["noidung"], row["check"], row["status"]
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
                    idx = self.tree.index(item)
                    self.data_rows[idx]["selected"] = not self.data_rows[idx]["selected"]
                    self.update_table()

    def select_all(self):
        for r in self.data_rows: r["selected"] = True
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
                self.tree.insert("", "end", values=(
                    chk_text, row["sdt"], row["hoten"], row["mahd"], row["han"], 
                    row["sotien"], row["noidung"], row["check"], row["status"]
                ))

    def export_excel(self):
        if not self.data_rows: return
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel files", "*.xlsx")])
        if not path: return
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.append(["Email", "SĐT", "Họ tên", "Mã HĐ", "Hạn thanh toán", "Số tiền", "Nội dung", "Trạng thái"])
        for r in self.data_rows:
            ws.append([r["email"], r["sdt"], r["hoten"], r["mahd"], r["han"], r["sotien"], r["noidung"], r["status"]])
        wb.save(path)
        messagebox.showinfo("Thành công", "Đã xuất file Excel!")

    def preview_email(self):
        selected_row = next((r for r in self.data_rows if r["selected"]), None)
        if not selected_row:
            messagebox.showwarning("Chú ý", "Vui lòng chọn 1 dòng để xem trước.")
            return
        template_path = "template.html"
        if os.path.exists(template_path):
            html = Path(template_path).read_text(encoding="utf-8")
            for k, v in selected_row.items():
                html = html.replace(f"{{{{{k}}}}}", str(v))
        else:
            html = f"<h3>Xem trước Email gửi đến: {selected_row['email']}</h3>"
            html += f"<p>Xin chào {selected_row['hoten']},</p>"
            html += f"<p>{selected_row['noidung']}</p>"
        preview_win = ctk.CTkToplevel(self)
        preview_win.title("Xem trước Email")
        preview_win.geometry("600x500")
        textbox = ctk.CTkTextbox(preview_win)
        textbox.pack(fill="both", expand=True, padx=10, pady=10)
        textbox.insert("1.0", html)
        textbox.configure(state="disabled")

    def start_sending(self):
        if self.is_running: return
        
        try:
            delay = int(self.entry_delay.get())
        except:
            delay = 5
            
        to_send = [r for r in self.data_rows if r["selected"] and r["check"] == "Hợp lệ" and r["status"] != "Thành công"]
        if not to_send:
            messagebox.showinfo("Thông báo", "Không có email hợp lệ nào được chọn để gửi.")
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
        try:
            template_path = "template.html"
            template = Path(template_path).read_text(encoding="utf-8") if os.path.exists(template_path) else "Nội dung: {{noidung}}"

            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=context, timeout=30) as server:
                server.login(SMTP_USER, SMTP_PASS)
                
                for i, r in enumerate(to_send):
                    if self.stop_flag:
                        self.lbl_status.configure(text="Đã dừng theo yêu cầu.", text_color="red")
                        break

                    email_to = r["email"]
                    self.lbl_status.configure(text=f"Đang gửi {i+1}/{len(to_send)}: {email_to}")
                    
                    html_content = template
                    for k, v in r.items():
                        html_content = html_content.replace(f"{{{{{k}}}}}", str(v))

                    subject = f"Thông báo thanh toán hợp đồng {r['mahd']}" if r['mahd'] else "Thông báo thanh toán"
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
        app.deiconify()
        app.mainloop()
