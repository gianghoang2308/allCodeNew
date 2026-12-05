"""Giao diện. Cột trái: danh sách tài khoản Zalo. Bên phải: mỗi tài khoản 1 tab riêng
(Excel, bảng, trình duyệt, luồng gửi riêng). Dữ liệu lấy từ ContactStore, không đọc ngược từ Treeview."""
import os
import random
import threading
from collections import Counter
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk
from PIL import Image, ImageDraw

import accounts
import config as cfg
import licensing
import templates
import theme_fx
from data_store import (PLACEHOLDER_LABELS, PLACEHOLDER_RE, ContactStore, fill_placeholders,
                        sample_value)
from sender import BatchSender, load_history
import zalo_client
from zalo_client import LoginCancelled, ZaloClient

# Giao diện sáng/tối: thanh trượt + hiệu ứng chuyển màu dùng chung với tool Email (theme_fx.py)
ctk.set_appearance_mode(theme_fx.load_theme(cfg.UI_SETTINGS_FILE))
ctk.set_default_color_theme("blue")

CHECKED, UNCHECKED = "☑", "☐"
AVATAR_SIZE = 44
# Màu dạng (sáng, tối): customtkinter tự đổi theo giao diện đang chọn
COLOR_OK, COLOR_WARN, COLOR_ERR, COLOR_BUSY = ("#1e8449", "#2ecc71"), "#e67e22", "#e74c3c", ("#b7950b", "#f1c40f")
BORDER_IDLE, BORDER_SELECTED = ("#c8c8c8", "#3a3a3a"), "#1a73e8"
TEXT_MAIN, TEXT_DIM = ("gray10", "white"), ("gray35", "#cfcfcf")
FAIL_BG = "#c62828"   # nền đỏ cho dòng không gửi được (giống tool SMS / Email)
LICENSE_BAR_COLOR = "#14532d"   # thanh bản quyền giữ nguyên màu ở cả 2 giao diện

PREVIEW_CHARS = 28   # cột Nội dung chỉ hiện đoạn đầu, kích đúp để xem/sửa đầy đủ
PLACEHOLDER_HINT = "Gõ {tên cột Excel} để điền thông tin khách, ví dụ {hoten} {mahd} {địa chỉ}"
DEFAULT_CHIPS = list(PLACEHOLDER_LABELS.items())   # khi chưa import Excel
CHIPS_PER_ROW = 6

# (id, tiêu đề, độ rộng, căn lề)
COLUMNS = [
    ("check", "☑", 32, "center"),
    ("stt", "STT", 40, "center"),
    ("mahd", "Số hợp đồng", 110, "w"),
    ("makh", "Mã khách hàng", 100, "w"),
    ("hoten", "Tên khách hàng", 150, "w"),
    ("songay", "Số ngày quá hạn", 75, "center"),
    ("tongduno", "Tổng tiền quá hạn", 105, "e"),
    ("sotien", "Số tiền thanh toán tối thiểu", 105, "e"),
    ("sdt", "Số điện thoại", 100, "center"),
    ("email", "Email", 110, "w"),
    ("noidung", "Nội dung (kích đúp để sửa)", 160, "w"),
    ("trangthai", "Trạng thái", 170, "center"),
]


def preview(text: str) -> str:
    one_line = " ".join(text.split())
    return one_line if len(one_line) <= PREVIEW_CHARS else one_line[:PREVIEW_CHARS] + "…"


def round_avatar(path) -> ctk.CTkImage | None:
    try:
        img = Image.open(path).convert("RGBA").resize((AVATAR_SIZE * 2, AVATAR_SIZE * 2))
    except Exception:
        return None
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).ellipse((0, 0, *img.size), fill=255)
    img.putalpha(mask)
    return ctk.CTkImage(img, size=(AVATAR_SIZE, AVATAR_SIZE))


class TextDialog(ctk.CTkToplevel):
    """Popup soạn nội dung. Dùng cho sửa tin nhắn 1 dòng và nhập mẫu (có ô tên).
    resolve(tên biến) -> giá trị để xem trước, None nếu biến không khớp cột nào (tô đỏ).
    chips: [(tên biến, nhãn nút)] để chèn nhanh. on_save(name, text): name là None nếu không có ô tên."""

    def __init__(self, master, title: str, header: str, text: str, on_save, resolve,
                 chips: list[tuple[str, str]], preview_label: str,
                 name: str | None = None, readonly: bool = False, templates_list: list[dict] | None = None):
        super().__init__(master)
        self.title(title)
        self.geometry("720x640")
        self.transient(master.winfo_toplevel())
        self.after(100, self._focus)   # CTkToplevel trên Windows cần trễ mới grab/focus được
        self.on_save = on_save
        self.resolve = resolve

        if header:
            ctk.CTkLabel(self, text=header, justify="left", anchor="w").pack(fill="x", padx=15, pady=(12, 4))
        self.name_entry = None
        if name is not None:
            ctk.CTkLabel(self, text="Tên mẫu:", anchor="w").pack(fill="x", padx=15, pady=(8, 0))
            self.name_entry = ctk.CTkEntry(self)
            self.name_entry.insert(0, name)
            self.name_entry.pack(fill="x", padx=15, pady=(2, 6))
        # Nút chèn biến: bấm là chèn {hoten}... vào vị trí con trỏ, khi gửi tự thay bằng dữ liệu khách
        if templates_list and not readonly:   # lấy nhanh 1 mẫu làm nội dung riêng cho khách này
            by_name = {t["name"]: t["text"] for t in templates_list}
            pick = ctk.CTkFrame(self, fg_color="transparent")
            pick.pack(fill="x", padx=15, pady=(6, 0))
            ctk.CTkLabel(pick, text="Dùng mẫu:", text_color="gray").pack(side="left", padx=(0, 6))
            ctk.CTkOptionMenu(pick, values=list(by_name), width=260,
                              variable=ctk.StringVar(value="— Chọn mẫu —"),
                              command=lambda n: self._set_text(by_name[n])).pack(side="left")
        box = ctk.CTkFrame(self, fg_color="transparent")
        box.pack(fill="x", padx=15, pady=(6, 0))
        ctk.CTkLabel(box, text="Chèn:", text_color="gray").grid(row=0, column=0, padx=(0, 4), sticky="w")
        for i, (key, label) in enumerate(chips):
            ctk.CTkButton(box, text=f"+ {label}", width=40, height=26, fg_color="#1f4e79", hover_color="#2a6aa5",
                          font=ctk.CTkFont(size=12), state="disabled" if readonly else "normal",
                          command=lambda k=key: self._insert_placeholder(k)
                          ).grid(row=i // CHIPS_PER_ROW, column=1 + i % CHIPS_PER_ROW, padx=2, pady=2, sticky="ew")
        ctk.CTkLabel(self, text=PLACEHOLDER_HINT + "\n(chữ xanh = đã nối dữ liệu khách, chữ đỏ = file không có cột này)",
                     text_color="gray", font=ctk.CTkFont(size=11), anchor="w", justify="left").pack(fill="x", padx=15)
        self.txt = ctk.CTkTextbox(self, wrap="word", height=160)
        self.txt.pack(fill="both", expand=True, padx=15, pady=4)
        self.txt.insert("1.0", text)
        self.txt.tag_config("ph", foreground="#5dade2")
        self.txt.tag_config("ph_bad", foreground="#ff6b6b")
        self.txt.bind("<KeyRelease>", lambda e: self._refresh())

        prow = ctk.CTkFrame(self, fg_color="transparent")
        prow.pack(fill="x", padx=15)
        ctk.CTkLabel(prow, text=preview_label, anchor="w", text_color="gray").pack(side="left")
        self.lbl_count = ctk.CTkLabel(prow, text="", anchor="e")
        self.lbl_count.pack(side="right")
        self.preview = ctk.CTkTextbox(self, wrap="word", height=130, fg_color=("gray95", "#1f1f1f"))
        self.preview.pack(fill="both", expand=True, padx=15, pady=4)
        self._refresh()

        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=15, pady=10)
        ctk.CTkButton(row, text="Hủy", width=90, fg_color="#7f8c8d", hover_color="#95a5a6",
                      command=self.destroy).pack(side="right", padx=(5, 0))
        if readonly:
            self.txt.configure(state="disabled")
            ctk.CTkLabel(row, text="Đang gửi tin - chỉ xem, không sửa được", text_color=COLOR_WARN).pack(side="left")
        else:
            ctk.CTkButton(row, text="Lưu", width=90, fg_color="#27ae60", hover_color="#2ecc71",
                          command=self._save).pack(side="right")

    def _focus(self):
        self.grab_set()
        self.lift()
        (self.name_entry or self.txt).focus_set()

    def _text(self) -> str:
        return self.txt.get("1.0", "end-1c").strip()

    def _set_text(self, text: str):
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", text)
        self._refresh()

    def _insert_placeholder(self, key: str):
        self.txt.insert("insert", "{%s}" % key)
        self.txt.focus_set()
        self._refresh()

    def _refresh(self):
        """Tô màu các biến {…} và cập nhật ô xem trước."""
        for tag in ("ph", "ph_bad"):
            self.txt.tag_remove(tag, "1.0", "end")
        content = self.txt.get("1.0", "end-1c")
        for m in PLACEHOLDER_RE.finditer(content):
            tag = "ph" if self.resolve(m.group(1)) is not None else "ph_bad"
            self.txt.tag_add(tag, f"1.0+{m.start()}c", f"1.0+{m.end()}c")
        self._update_preview()

    def _update_preview(self):
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        filled = fill_placeholders(self._text(), self.resolve)
        self.preview.insert("1.0", filled)
        self.preview.configure(state="disabled")
        n = len(filled)
        self.lbl_count.configure(text=f"{n} ký tự" + (" - tin dài, nên rút gọn" if n > cfg.LONG_MESSAGE_CHARS else ""),
                                 text_color=COLOR_WARN if n > cfg.LONG_MESSAGE_CHARS else "gray")

    def _save(self):
        text = self._text()
        name = self.name_entry.get().strip() if self.name_entry else None
        if not text or (self.name_entry and not name):
            messagebox.showwarning("Cảnh báo", "Chưa nhập đủ nội dung", parent=self)
            return
        if self.on_save(name, text) is False:   # vd tên mẫu không hợp lệ -> giữ popup mở để sửa
            return
        self.destroy()


class AccountTab(ctk.CTkFrame):
    """Toàn bộ chức năng gửi tin cho 1 tài khoản Zalo."""

    def __init__(self, master, app: "ZaloSenderApp", account: dict):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.account = account
        self.store = ContactStore()
        self.unsaved = False   # có thay đổi (trạng thái gửi / nội dung) chưa ghi ra file Excel
        self.sender: BatchSender | None = None
        self.is_running = False   # đang gửi / đăng nhập / kiểm tra (trình duyệt đang giữ profile)
        self.logging_in = False   # đang chạy nút Đăng nhập (cửa sổ QR thật thì xem zalo_client.qr_owner())
        self._login_cancel = threading.Event()   # nút Dừng khi đang đăng nhập (chờ lượt QR / chờ quét QR)
        self.state_text, self.state_color = "", "gray"

        self._build_top()
        self._build_table()
        self._build_bottom()

    @property
    def name(self) -> str:
        return self.account["name"]

    # ================== DỰNG GIAO DIỆN ==================
    def _build_top(self):
        f = ctk.CTkFrame(self)
        f.pack(fill="x", padx=5, pady=(0, 8))
        # Pack các nút TRƯỚC nhãn: Tk ưu tiên chỗ cho widget pack trước, nên tên file / trạng thái dài
        # chỉ bị cắt bớt chứ không đẩy nút "Đăng nhập Zalo" ra khỏi khung.
        self.btn_import = ctk.CTkButton(f, text="Import Excel", width=120, command=self.import_excel)
        self.btn_import.pack(side="left", padx=5)
        ctk.CTkButton(f, text="Xuất Excel", width=100, fg_color="#217346", hover_color="#185C37",
                      command=self.export_excel).pack(side="right", padx=5)
        self.btn_logout = ctk.CTkButton(f, text="Đăng xuất", width=100, fg_color="#c0392b",
                                        hover_color="#922b21", command=self.logout)
        self.btn_logout.pack(side="right", padx=5)
        self.btn_login = ctk.CTkButton(f, text="Đăng nhập Zalo", width=130, fg_color="#1f6aa5",
                                       hover_color="#174f7e", command=self.login)
        self.btn_login.pack(side="right", padx=5)
        self.lbl_file = ctk.CTkLabel(f, text="Chưa chọn file Excel", text_color="gray")
        self.lbl_file.pack(side="left", padx=10)
        self.lbl_status = ctk.CTkLabel(f, text="Sẵn sàng", text_color="gray")
        self.lbl_status.pack(side="left", padx=15)

    def _build_table(self):
        f = ctk.CTkFrame(self)
        f.pack(fill="both", expand=True, padx=5, pady=5)

        ids = [c[0] for c in COLUMNS]
        self.tree = ttk.Treeview(f, columns=ids, show="headings", selectmode="extended")
        for cid, title, width, anchor in COLUMNS:
            self.tree.heading(cid, text=title)
            # Cột ☑ / STT giữ cố định độ rộng, không bị kéo giãn hay ép nhỏ mất
            self.tree.column(cid, width=width, anchor=anchor, minwidth=width if cid in ("check", "stt") else 20,
                             stretch=cid not in ("check", "stt"))

        sy = ttk.Scrollbar(f, orient="vertical", command=self.tree.yview)
        sx = ttk.Scrollbar(f, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        f.grid_rowconfigure(0, weight=1)
        f.grid_columnconfigure(0, weight=1)

        self.tree.tag_configure("fail", background=FAIL_BG, foreground="white")   # tin không gửi được
        self.tree.bind("<Button-1>", self.on_click_check)
        self.tree.bind("<Double-1>", self.on_double_click)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.app.on_customer_change())

    def _build_bottom(self):
        f = ctk.CTkFrame(self)
        f.pack(fill="x", padx=5, pady=8)
        ctk.CTkButton(f, text="Chọn tất cả", width=100, command=lambda: self._set_all(CHECKED)).pack(side="left", padx=5)
        ctk.CTkButton(f, text="Bỏ chọn", width=90, command=lambda: self._set_all(UNCHECKED)).pack(side="left", padx=5)

        ctk.CTkLabel(f, text="Khoảng cách (giây):").pack(side="left", padx=(20, 5))
        self.delay_var = ctk.StringVar(value=str(cfg.DEFAULT_DELAY))
        self.entry_delay = ctk.CTkEntry(f, width=60, textvariable=self.delay_var)   # khóa khi đang gửi
        self.entry_delay.pack(side="left")
        # Đếm ngược số giây còn phải chờ trước tin kế tiếp: "⏱ còn 12s"
        self.lbl_countdown = ctk.CTkLabel(f, text="", width=110, text_color=COLOR_BUSY,
                                          font=ctk.CTkFont(size=14, weight="bold"))
        self.lbl_countdown.pack(side="left", padx=(8, 0))

        self.headless_var = ctk.BooleanVar(value=self.account.get("headless", cfg.DEFAULT_HEADLESS))
        ctk.CTkCheckBox(f, text="Chạy ẩn", variable=self.headless_var,
                        command=self._save_headless).pack(side="left", padx=(20, 5))

        self.btn_stop = ctk.CTkButton(f, text="Dừng", width=90, fg_color="#c0392b",
                                      hover_color="#e74c3c", state="disabled", command=self.stop_sending)
        self.btn_stop.pack(side="right", padx=5)
        self.btn_start = ctk.CTkButton(f, text="Gửi Zalo", width=110, fg_color="#27ae60",
                                       hover_color="#2ecc71", command=self.start_sending)
        self.btn_start.pack(side="right", padx=5)

        # Giới hạn số tin / giờ (BatchSender đếm tin thành công trong 60 phút gần nhất, đủ thì tự chờ)
        red_bold = dict(text_color=COLOR_ERR, font=ctk.CTkFont(size=14, weight="bold"))
        r = ctk.CTkFrame(self, fg_color="transparent")
        r.pack(fill="x", padx=10, pady=(0, 8))
        ctk.CTkLabel(r, text="⚠ TỐI ĐA GỬI", **red_bold).pack(side="left")
        self.max_var = ctk.StringVar(value=str(self.account.get("max_per_hour", cfg.DEFAULT_MAX_PER_HOUR)))
        self.entry_max = ctk.CTkEntry(r, width=60, textvariable=self.max_var, justify="center",
                                      border_color=COLOR_ERR, **red_bold)
        self.entry_max.pack(side="left", padx=6)
        self.entry_max.bind("<FocusOut>", lambda e: self._read_max_per_hour(quiet=True))
        self.entry_max.bind("<Return>", lambda e: self._read_max_per_hour(quiet=True))
        ctk.CTkLabel(r, text="TIN NHẮN TRONG 1 GIỜ", **red_bold).pack(side="left")
        ctk.CTkLabel(r, text="(đủ số tin sẽ tự dừng chờ, hết 1 giờ tự gửi tiếp)",
                     text_color="gray", font=ctk.CTkFont(size=12)).pack(side="left", padx=10)
        self.lbl_quota = ctk.CTkLabel(r, text="", font=ctk.CTkFont(size=13, weight="bold"))
        self.lbl_quota.pack(side="right", padx=5)
        self._show_quota(len(load_history(accounts.profile_dir(self.account))))

    def _read_max_per_hour(self, quiet: bool = False) -> int | None:
        """Đọc + lưu giới hạn tin/giờ của tài khoản. Sai thì báo lỗi (hoặc trả ô về giá trị cũ nếu quiet)."""
        old = self.account.get("max_per_hour", cfg.DEFAULT_MAX_PER_HOUR)
        try:
            value = int(self.max_var.get().strip())
            if value < 1:
                raise ValueError
        except ValueError:
            if quiet:
                self.max_var.set(str(old))
            else:
                messagebox.showerror("Lỗi", "Số tin tối đa trong 1 giờ phải là số nguyên ≥ 1")
            return None
        if value != old:
            self.account["max_per_hour"] = value
            accounts.save(self.app.accounts)
        self._show_quota(len(load_history(accounts.profile_dir(self.account))))
        return value

    def _show_quota(self, sent: int):
        limit = self.account.get("max_per_hour", cfg.DEFAULT_MAX_PER_HOUR)
        self.lbl_quota.configure(text=f"1 giờ qua đã gửi: {sent}/{limit} tin",
                                 text_color=COLOR_ERR if sent >= limit else COLOR_OK)

    def _show_countdown(self, elapsed: int, total: int):
        """elapsed=total=0 -> ẩn bộ đếm (đang gửi tin / đã xong)."""
        self.lbl_countdown.configure(text=f"⏱ còn {total - elapsed}s" if total else "")

    def _show_waiting(self, seconds: float, remaining: int):
        m, s = divmod(int(seconds) + 1, 60)
        limit = self.sender.max_per_hour if self.sender else ""
        self._status(f"Đủ {limit} tin/giờ - còn {remaining} người, gửi đợt tiếp sau {m:02d}:{s:02d}", COLOR_ERR)

    # ================== BẢNG ==================
    def _populate(self):
        self.tree.delete(*self.tree.get_children())
        for idx in self.store.indices():
            f = self.store.field
            self.tree.insert("", "end", iid=str(idx), values=(
                CHECKED, f(idx, "stt") or idx + 1, f(idx, "mahd"), f(idx, "makh"), f(idx, "hoten"),
                f(idx, "songay"), f(idx, "tongduno"), f(idx, "sotien"), f(idx, "sdt"), f(idx, "email"),
                preview(self.store.message(idx)), self.store.status_text(idx),
            ), tags=self._row_tags(idx))
        first = self.tree.get_children()
        if first:   # chọn sẵn khách đầu tiên để cột mẫu tin nhắn hiện nội dung đã điền
            self.tree.selection_set(first[0])
            self.tree.focus(first[0])
        self.app.on_customer_change()
        self._show_check_column()

    def _show_check_column(self):
        """Cuộn bảng về sát trái để luôn thấy cột tích ☑ (bảng rộng hơn khung thì dễ bị cuộn ngang mất cột này)."""
        self.tree.xview_moveto(0)

    def on_double_click(self, event):
        item = self.tree.identify_row(event.y)
        if not item or self.tree.identify_column(event.x) == "#1":   # cột tích chọn: chỉ tích/bỏ tích
            return
        idx = int(item)
        f = self.store.field
        info = (f"Khách hàng: {f(idx, 'hoten') or '-'}    SĐT: {f(idx, 'sdt') or '-'}\n"
                f"Mã HĐ: {f(idx, 'mahd') or '-'}    Hạn TT: {f(idx, 'han') or '-'}    Số tiền: {f(idx, 'sotien') or '-'}")
        TextDialog(self, f"Nội dung tin nhắn - dòng {idx + 1}", info, self.store.message(idx),
                   on_save=lambda _name, text: self._save_messages([idx], text),
                   resolve=lambda name: self.store.value(idx, name), chips=self.store.placeholder_chips(),
                   preview_label="Xem trước tin sẽ gửi:",
                   templates_list=self.app.template_panel.templates,
                   readonly=self.is_running)

    def apply_template(self, name: str, text: str):
        """Gán 1 mẫu cho TẤT CẢ người nhận đang tích ☑ (mỗi người tự điền {biến} theo dữ liệu của mình).
        Muốn nội dung riêng cho 1 người thì kích đúp vào dòng đó."""
        if not self.store.loaded:
            messagebox.showwarning("Cảnh báo", f"[{self.name}] Chưa import file Excel")
            return
        if self.is_running:
            messagebox.showwarning("Cảnh báo", f"[{self.name}] Đang chạy, hãy dừng trước khi đổi nội dung")
            return
        rows = self._selected_indices()
        if not rows:
            messagebox.showwarning("Cảnh báo", "Chưa tích ☑ người nhận nào (bấm \"Chọn tất cả\" để tích hết)")
            return
        if not messagebox.askyesno("Áp dụng mẫu", f"Áp dụng mẫu \"{name}\" cho {len(rows)} người nhận đã tích ☑?\n"
                                                  "Nội dung hiện tại của các dòng này sẽ bị thay."):
            return
        self._save_messages(rows, text)
        self._status(f"Đã áp dụng mẫu \"{name}\" cho {len(rows)} người nhận", COLOR_OK)
        self.app.on_customer_change()

    def random_templates(self, templates_list: list[dict]):
        """Mỗi người nhận (dòng đang tích ☑) được gán ngẫu nhiên 1 mẫu."""
        if not self.store.loaded:
            messagebox.showwarning("Cảnh báo", f"[{self.name}] Chưa import file Excel")
            return
        if self.is_running:
            messagebox.showwarning("Cảnh báo", f"[{self.name}] Đang chạy, hãy dừng trước khi đổi nội dung")
            return
        if not templates_list:
            messagebox.showwarning("Cảnh báo", "Chưa có mẫu nào")
            return
        rows = self._selected_indices()
        if not rows:
            messagebox.showwarning("Cảnh báo", "Chưa tích ☑ người nhận nào")
            return
        picks = {idx: random.choice(templates_list) for idx in rows}
        self._save_messages(rows, {idx: t["text"] for idx, t in picks.items()})
        counts = Counter(t["name"] for t in picks.values())
        self._status("Random: " + ", ".join(f"{n} ×{c}" for n, c in counts.most_common()), COLOR_OK)
        self.app.on_customer_change()

    def _save_messages(self, rows: list[int], text: str | dict[int, str]):
        """text: 1 nội dung cho mọi dòng, hoặc dict {dòng: nội dung riêng}."""
        for idx in rows:
            msg = text[idx] if isinstance(text, dict) else text
            self.store.set_message(idx, msg)
            self.tree.set(str(idx), "noidung", preview(msg))
        # Nội dung đã gán chỉ dùng khi gửi, không ghi vào file Excel -> không đánh dấu "chưa lưu"
        self._status(f"Đã gán nội dung {len(rows)} dòng", COLOR_OK)

    def on_click_check(self, event):
        if self.tree.identify("region", event.x, event.y) != "cell":
            return
        if self.tree.identify_column(event.x) != "#1":
            return
        item = self.tree.identify_row(event.y)
        if item:
            cur = self.tree.set(item, "check")
            self.tree.set(item, "check", UNCHECKED if cur == CHECKED else CHECKED)

    def _set_all(self, mark):
        for item in self.tree.get_children():
            self.tree.set(item, "check", mark)

    def _selected_indices(self) -> list[int]:
        return [int(i) for i in self.tree.get_children() if self.tree.set(i, "check") == CHECKED]

    # ================== IMPORT / EXPORT ==================
    def import_excel(self):
        if not self.confirm_unsaved("mở file khác"):
            return
        path = filedialog.askopenfilename(filetypes=[("Excel files", "*.xlsx *.xls")])
        if not path:
            return
        other = self.app.tab_using_file(path, exclude=self)
        if other and not messagebox.askyesno(
                "Cảnh báo", f"File này đang mở ở tab \"{other.name}\".\n"
                            "Hai tab cùng ghi 1 file sẽ ghi đè trạng thái của nhau. Vẫn mở?"):
            return
        try:
            self.store.load(path)
        except Exception as e:
            messagebox.showerror("Lỗi", f"Không đọc được file Excel:\n{e}")
            return
        auto = self.store.auto_assign(self.app.template_panel.templates)
        self.unsaved = False
        self._populate()
        self.lbl_file.configure(text=f"Excel: {os.path.basename(path)} ({len(self.store)} dòng)")
        self._status(f"Đã tải {len(self.store)} dòng, tự gán mẫu cho {auto} dòng", COLOR_OK)

    def export_excel(self):
        if not self.store.loaded:
            messagebox.showwarning("Cảnh báo", "Không có dữ liệu để xuất")
            return
        self._save_as()

    def _save_as(self) -> bool:
        """Hộp thoại Lưu (mặc định đúng file Excel đang mở) rồi ghi. True nếu đã lưu."""
        kw = {}
        if self.store.path:
            kw = {"initialdir": str(self.store.path.parent), "initialfile": self.store.path.name}
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel files", "*.xlsx")], **kw)
        if not path:
            return False
        if self.store.save(path):
            self.unsaved = False
            messagebox.showinfo("Thành công", f"Đã lưu file:\n{path}")
            return True
        messagebox.showwarning(
            "Chưa lưu được Excel",
            "Không ghi được file. Hãy kiểm tra quyền ghi và đóng file nếu đang mở trong Excel, "
            "rồi bấm Xuất Excel để lưu lại.",
        )
        return False

    def confirm_unsaved(self, action: str, can_cancel: bool = True) -> bool:
        """Còn kết quả gửi chưa lưu -> hỏi lưu trước khi <action>. False = người dùng hủy (đừng làm tiếp)."""
        if not self.store.loaded or not self.unsaved:
            return True
        msg = (f"[{self.name}] Có kết quả gửi chưa lưu vào file Excel.\n"
               f"Lưu trước khi {action}? (Không lưu thì lần sau mở file vẫn thấy \"Chưa gửi\" và có thể gửi trùng.)")
        if not can_cancel:
            if messagebox.askyesno("Lưu kết quả", msg):
                self._save_as()
            return True
        answer = messagebox.askyesnocancel("Lưu kết quả", msg)
        if answer is None:
            return False
        if answer:
            return self._save_as()   # bấm Hủy ở hộp thoại Lưu / lưu lỗi -> không làm tiếp, tránh mất kết quả
        return True

    def _offer_save(self, summary: str):
        """Gửi xong: hỏi có lưu kết quả ra file Excel không (không còn tự ghi file sau mỗi tin)."""
        if not self.store.loaded or not self.unsaved:
            return
        if messagebox.askyesno("Lưu kết quả", f"{summary}\n\nBạn có muốn lưu kết quả gửi vào file Excel không?"):
            self._save_as()
        else:
            self._status(f"{summary} (chưa lưu file — bấm Xuất Excel nếu cần)", "gray")

    # ================== ĐĂNG NHẬP / THÔNG TIN TÀI KHOẢN ==================
    def login(self, on_done=None):
        """Kiểm tra ngầm trước; chưa đăng nhập thì hiện trình duyệt để quét QR. Xong tự đóng, phiên được lưu.
        on_done(): gọi khi xong (dù thành công hay không) - dùng cho "Đăng nhập tất cả"."""
        if self.is_running:   # trình duyệt đang giữ profile này (bấm đúp / gọi từ nhiều nút)
            if on_done:   # để hàng đợi "Đăng nhập tất cả" không bị kẹt
                on_done()
            return
        if self.over_limit():
            self._status(self.app.limit_message(), COLOR_ERR)
            if on_done:
                on_done()
            else:
                messagebox.showwarning("Bản quyền", self.app.limit_message())
            return
        self._on_login_done = on_done
        self._login_cancel.clear()
        self.logging_in = True
        self._set_running(True)
        self._status("Đang mở Zalo...", COLOR_BUSY)
        threading.Thread(target=self._login_worker, args=(False,), daemon=True).start()

    def check_login(self, on_done=None):
        """Chỉ kiểm tra ngầm (không bao giờ hiện trình duyệt) để cập nhật tên/ảnh ở cột trái."""
        if self.is_running:
            if on_done:
                on_done()
            return
        if self.over_limit():
            self._status(self.app.limit_message(), COLOR_ERR)
            if on_done:
                on_done()
            return
        self._on_login_done = on_done
        self._set_running(True)
        self._status("Đang kiểm tra...", COLOR_BUSY)
        threading.Thread(target=self._login_worker, args=(True,), daemon=True).start()

    def _login_worker(self, check_only: bool):
        # Chưa từng đăng nhập thì mở thẳng cửa sổ QR, khỏi chờ kiểm tra ngầm 30 giây
        headless = check_only or bool(self.account.get("zalo_name"))
        try:
            with ZaloClient(accounts.profile_dir(self.account), headless=headless) as client:
                if check_only:
                    if not client.open_zalo():
                        self.after(0, self._mark_session_unverified)
                        return
                else:
                    client.open_and_login(lambda: self.after(0, self._need_login),
                                          on_wait_qr=lambda: self.after(0, self._wait_qr),
                                          should_stop=self._login_cancel.is_set)
                if self._login_cancel.is_set():   # bấm Dừng lúc vừa vào được Zalo
                    raise LoginCancelled()
                info = client.get_profile()
            self.after(0, self._apply_profile, info, not check_only)
        except LoginCancelled:
            self.after(0, self._status, "Đã hủy đăng nhập", "gray")
        except Exception as e:
            if not check_only:   # không dùng lambda: Python xóa biến e khi ra khỏi except -> NameError lúc after() chạy
                self.after(0, messagebox.showerror, "Lỗi", f"[{self.name}] {e}")
            self.after(0, self._status, "Đăng nhập thất bại" if not check_only else "Không kiểm tra được", COLOR_ERR)
        finally:
            self.after(0, self._login_finished)

    def _login_finished(self):
        self.logging_in = False
        self._set_running(False)
        callback, self._on_login_done = getattr(self, "_on_login_done", None), None
        if callback:
            callback()

    def _apply_profile(self, info: dict, announce: bool = False):
        if not info:
            return
        accounts.apply_profile(self.account, info)
        accounts.save(self.app.accounts)
        self._status(f"Đã đăng nhập: {self.account['zalo_name']}", COLOR_OK)
        self.app.refresh_card(self)
        dup = self.app.tab_with_uid(self.account.get("uid"), exclude=self)
        if dup:
            messagebox.showwarning(
                "Trùng tài khoản",
                f"\"{self.name}\" và \"{dup.name}\" đang đăng nhập CÙNG 1 Zalo ({self.account['zalo_name']}).\n"
                f"Hãy bấm Đăng xuất ở 1 tab rồi đăng nhập lại bằng tài khoản Zalo khác.")
        elif announce:
            messagebox.showinfo("Đăng nhập", f"[{self.name}] Đã đăng nhập Zalo: {self.account['zalo_name']}")

    def _mark_logged_out(self):
        accounts.clear_profile(self.account)
        accounts.save(self.app.accounts)
        self._status("Chưa đăng nhập", "gray")

    def _mark_session_unverified(self):
        """Không xóa profile khi kiểm tra ngầm không vào được Zalo.

        Headless browser hoặc mạng có thể tạm thời không tải được Zalo Web. Profile Chromium vẫn
        chứa phiên đăng nhập; open_and_login() sẽ chỉ yêu cầu QR nếu phiên thực sự đã hết hạn.
        """
        if self.account.get("zalo_name"):
            self._status("Phiên đã lưu — sẽ tự kết nối khi gửi", COLOR_WARN)
        else:
            self._status("Chưa kiểm tra được phiên đã lưu", COLOR_WARN)

    def logout(self):
        """Xóa phiên đăng nhập đã lưu của tài khoản này (giữ lại tab), lần sau phải quét QR lại."""
        if self.is_running:   # trình duyệt đang mở thì profile bị khóa, không xóa được
            messagebox.showwarning("Không thể đăng xuất", f"Hãy dừng \"{self.name}\" trước khi đăng xuất.")
            return
        if not messagebox.askyesno("Đăng xuất", f"Đăng xuất Zalo của \"{self.name}\"?\n"
                                                "Lần gửi sau sẽ phải quét QR lại."):
            return
        accounts.delete_profile(self.account)
        accounts.save(self.app.accounts)
        self._status("Đã đăng xuất", "gray")

    # ================== GỬI TIN ==================
    def over_limit(self) -> bool:
        """Tài khoản nằm ngoài số lượng cho phép của gói bản quyền (vd: gói Basic chỉ dùng 5 tài khoản đầu)."""
        return self.app.accounts.index(self.account) >= self.app.max_accounts

    def start_sending(self):
        if self.over_limit():
            messagebox.showwarning("Bản quyền", self.app.limit_message())
            return
        selected = self._selected_indices()
        if not selected:
            messagebox.showwarning("Cảnh báo", "Chưa chọn dòng nào để gửi")
            return
        try:
            delay = int(self.delay_var.get())
        except ValueError:
            messagebox.showerror("Lỗi", "Delay phải là số nguyên")
            return
        if delay < cfg.MIN_DELAY:
            messagebox.showwarning("Cảnh báo", f"Delay nên >= {cfg.MIN_DELAY} giây")
            return
        max_per_hour = self._read_max_per_hour()
        if max_per_hour is None:
            return
        bad = {idx + 1: self.store.unresolved(idx) for idx in selected}
        bad = {row: names for row, names in bad.items() if names}
        if bad:
            lines = "\n".join(f"  Dòng {row}: {' '.join(names)}" for row, names in list(bad.items())[:8])
            more = f"\n  ... và {len(bad) - 8} dòng khác" if len(bad) > 8 else ""
            messagebox.showerror("Thiếu dữ liệu bắt buộc",
                                 f"Không thể gửi khi thiếu cột hoặc giá trị cho các biến:\n{lines}{more}\n\n"
                                 "Hãy bổ sung dữ liệu Excel rồi thử lại.")
            return

        self.sender = BatchSender(
            self.store,
            on_status=lambda i, s: self.after(0, self._row_status, i, s),
            on_login_needed=lambda: self.after(0, self._need_login),
            on_profile=lambda info: self.after(0, self._apply_profile, info),
            on_wait_qr=lambda: self.after(0, self._wait_qr),
            profile_dir=accounts.profile_dir(self.account),
            headless=self.headless_var.get(),
            max_per_hour=max_per_hour,
            on_quota=lambda sent: self.after(0, self._show_quota, sent),
            on_wait=lambda secs, remaining: self.after(0, self._show_waiting, secs, remaining),
            on_delay=lambda elapsed, total: self.after(0, self._show_countdown, elapsed, total),
        )
        self._set_running(True)
        self._status("Đang gửi...", COLOR_BUSY)
        threading.Thread(target=self._worker, args=(selected, delay), daemon=True).start()

    def _worker(self, selected, delay):
        summary = None
        try:
            ok, fail = self.sender.run(selected, delay, skip_done=False)
            head = "Đã dừng" if self.sender.stopped else "Hoàn thành"
            summary = f"{head}: {ok} thành công, {fail} thất bại"
            self.after(0, self._status, summary, COLOR_OK if fail == 0 else COLOR_WARN)
        except LoginCancelled:
            self.after(0, self._status, "Đã dừng (chưa gửi tin nào)", "gray")
        except Exception as e:
            summary = "Gửi bị dừng do lỗi"
            self.after(0, messagebox.showerror, "Lỗi", f"[{self.name}] {e}")
            self.after(0, self._status, "Lỗi kết nối", COLOR_ERR)
        finally:
            self.after(0, self._set_running, False)
            if summary:
                self.after(0, self._offer_save, summary)

    def stop_sending(self):
        if self.sender:
            self.sender.stop()   # tin đang gửi dở được gửi xong và báo thành công / lỗi rồi mới dừng hẳn
            self._status("Đang dừng... (chờ tin đang gửi xong và có kết quả)", COLOR_WARN)
            return
        if self.logging_in:
            self._login_cancel.set()   # hủy lúc đang chờ tới lượt mở QR hoặc đang chờ quét QR
        self._status("Đang dừng...", COLOR_WARN)

    # ================== CALLBACK TỪ THREAD (đã qua self.after) ==================
    def _row_status(self, idx, status):
        iid = str(idx)
        self.unsaved = True
        if self.tree.exists(iid):
            self.tree.set(iid, "trangthai", self.store.status_text(idx))   # Đã gửi / Đang gửi... / Chưa gửi (kèm lý do lỗi)
            if status == cfg.STATUS_OK:   # gửi xong tự bỏ tích -> bấm Gửi lần nữa chỉ gửi các dòng lỗi còn tích, không gửi trùng
                self.tree.set(iid, "check", UNCHECKED)
            self.tree.item(iid, tags=self._row_tags(idx))

    def _row_tags(self, idx) -> tuple:
        return ("fail",) if self.store.failed(idx) else ()

    def _wait_qr(self):
        other = self.app.qr_login_tab()
        who = f" của \"{other.name}\"" if other is not None and other is not self else " của tài khoản khác"
        self._status(f"Chờ cửa sổ quét QR{who} đóng...", COLOR_WARN)

    def _need_login(self):
        self._status("Chờ quét QR trong trình duyệt", COLOR_ERR)
        self.app.select(self)
        messagebox.showinfo("Đăng nhập", f"[{self.name}] Hãy quét QR đăng nhập Zalo trong cửa sổ trình duyệt vừa mở.\n"
                                         "Chương trình sẽ tự chạy tiếp sau khi đăng nhập xong.")

    # ================== TIỆN ÍCH ==================
    def _save_headless(self):
        self.account["headless"] = self.headless_var.get()
        accounts.save(self.app.accounts)

    def _status(self, text, color="gray"):
        self.state_text, self.state_color = text, color
        self.lbl_status.configure(text=text, text_color=color)
        self.app.refresh_card(self)

    def _set_running(self, running: bool):
        self.is_running = running
        state = "disabled" if running else "normal"
        self.btn_start.configure(state=state)
        self.btn_import.configure(state=state)
        self.btn_login.configure(state=state)
        self.btn_logout.configure(state=state)   # trình duyệt đang mở thì profile bị khóa, không xóa được
        self.entry_max.configure(state=state)    # giới hạn tin/giờ cố định trong suốt lượt gửi
        self.entry_delay.configure(state=state)  # số giây chờ cố định trong lượt gửi; dừng hẳn mới chỉnh lại được
        if not running:
            self._show_check_column()   # gửi xong: cuộn về đầu bảng để thấy cột ☑
        # Nút Dừng: dừng gửi, hoặc hủy đăng nhập
        self.btn_stop.configure(state="normal" if running and (self.sender or self.logging_in) else "disabled")
        if not running:
            self.sender = None
            self._show_countdown(0, 0)
        self.app.refresh_card(self)


class AccountCard(ctk.CTkFrame):
    """1 dòng ở cột trái: ảnh đại diện, tên tab, tên Zalo, trạng thái. Bấm vào để chuyển tab."""

    def __init__(self, master, tab: AccountTab):
        super().__init__(master, corner_radius=8, border_width=2, border_color=BORDER_IDLE)
        self.tab = tab
        self.grid_columnconfigure(1, weight=1)
        self.lbl_avatar = None
        self.lbl_title = ctk.CTkLabel(self, font=ctk.CTkFont(weight="bold"), anchor="w")
        self.lbl_zalo = ctk.CTkLabel(self, anchor="w", font=ctk.CTkFont(size=12))
        self.lbl_state = ctk.CTkLabel(self, anchor="w", font=ctk.CTkFont(size=11))
        self.lbl_title.grid(row=0, column=1, sticky="ew", padx=(8, 6), pady=(6, 0))
        self.lbl_zalo.grid(row=1, column=1, sticky="ew", padx=(8, 6))
        self.lbl_state.grid(row=2, column=1, sticky="ew", padx=(8, 6), pady=(0, 6))
        # Đăng nhập riêng tài khoản này ngay từ cột trái (không cần "Đăng nhập tất cả")
        self.btn_login = ctk.CTkButton(self, text="Đăng nhập", width=78, height=26, fg_color="#1f6aa5",
                                       hover_color="#174f7e", font=ctk.CTkFont(size=12),
                                       command=self._login)
        self._avatar_key = None
        for w in (self, self.lbl_title, self.lbl_zalo, self.lbl_state):
            self._bind_click(w)
        self.refresh()

    def _bind_click(self, widget):
        widget.bind("<Button-1>", lambda e: self.tab.app.select(self.tab))

    def _login(self):
        self.tab.app.select(self.tab)
        self.tab.login()   # login() tự chặn khi tab đang chạy hoặc tab khác đang mở cửa sổ QR

    def _set_avatar(self):
        acc = self.tab.account
        path = accounts.avatar_path(acc)
        key = (acc.get("zalo_name"), path.stat().st_mtime if path.exists() else None)
        if key == self._avatar_key:
            return
        self._avatar_key = key
        if self.lbl_avatar:
            self.lbl_avatar.destroy()
        image = round_avatar(path) if path.exists() and acc.get("zalo_name") else None
        if image:
            self.lbl_avatar = ctk.CTkLabel(self, image=image, text="")
        else:   # chưa có ảnh: vòng tròn chữ cái đầu
            initial = (acc.get("zalo_name") or acc["name"]).strip()[:1].upper() or "?"
            self.lbl_avatar = ctk.CTkLabel(self, text=initial, width=AVATAR_SIZE, height=AVATAR_SIZE,
                                           corner_radius=AVATAR_SIZE // 2, fg_color="#34495e",
                                           font=ctk.CTkFont(size=18, weight="bold"))
        self.lbl_avatar.grid(row=0, column=0, rowspan=3, padx=(8, 0), pady=6)
        self._bind_click(self.lbl_avatar)

    def refresh(self, selected: bool = False):
        tab, acc = self.tab, self.tab.account
        self._set_avatar()
        self.lbl_title.configure(text=acc["name"])
        zalo = acc.get("zalo_name")
        self.lbl_zalo.configure(text=zalo or "Chưa đăng nhập", text_color=TEXT_MAIN if zalo else "gray")
        if tab.is_running and tab.state_text:
            state, color = tab.state_text, tab.state_color
        elif zalo:
            if tab.state_text == "Phiên đã lưu — sẽ tự kết nối khi gửi":
                state, color = f"● {tab.state_text}", tab.state_color
            else:
                state, color = "● Đã đăng nhập", COLOR_OK
        else:
            state, color = "○ Chưa đăng nhập", "gray"
        self.lbl_state.configure(text=state, text_color=color)
        if zalo or tab.is_running:
            self.btn_login.grid_remove()
        else:
            self.btn_login.grid(row=0, column=2, rowspan=3, padx=(0, 8))
        self.configure(border_color=BORDER_SELECTED if selected else BORDER_IDLE)


class TemplatePanel(ctk.CTkFrame):
    """Cột phải: mẫu nội dung tin nhắn - sao chép, áp dụng cho dòng đã tích, thêm/sửa/xóa."""

    def __init__(self, master, app: "ZaloSenderApp"):
        super().__init__(master, width=290)
        self.pack_propagate(False)
        self.app = app
        self.templates = templates.load()

        ctk.CTkLabel(self, text="Mẫu tin nhắn", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(10, 0))
        ctk.CTkLabel(self, text=PLACEHOLDER_HINT, text_color="gray", font=ctk.CTkFont(size=11),
                     wraplength=260).pack(padx=8, pady=(0, 5))
        self.lbl_customer = ctk.CTkLabel(self, text="", wraplength=260, justify="left", anchor="w",
                                         font=ctk.CTkFont(size=12))
        self.lbl_customer.pack(fill="x", padx=10, pady=(0, 5))
        self.group = "notice"
        self.group_buttons = {}
        group_row = ctk.CTkFrame(self, fg_color="transparent")
        group_row.pack(fill="x", padx=5, pady=(0, 5))
        for key, title in templates.GROUPS.items():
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
                      command=self.random_pick).pack(fill="x", padx=10, pady=(4, 10))
        self.random_names: set[str] | None = None   # mẫu đã tích ở lần Random trước (nhớ trong phiên)
        self.render()

    def random_pick(self):
        tab = self.app.current_tab()
        if not tab.store.loaded:
            messagebox.showwarning("Cảnh báo", f"[{tab.name}] Chưa import file Excel")
            return
        if not self.templates:
            messagebox.showwarning("Cảnh báo", "Chưa có mẫu nào")
            return
        RandomPickDialog(self, self.templates, self.group, self.random_names, tab, self._do_random)

    def _do_random(self, tab: "AccountTab", chosen: list[dict]):
        self.random_names = {t["name"] for t in chosen}
        tab.random_templates(chosen)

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
            ctk.CTkLabel(card, text=t["name"], font=ctk.CTkFont(weight="bold"), anchor="w").pack(fill="x", padx=8, pady=(6, 0))
            body = ctk.CTkLabel(card, anchor="w", justify="left", wraplength=235, font=ctk.CTkFont(size=12))
            body.pack(fill="x", padx=8)
            self.bodies.append((body, t))
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=6, pady=6)
            actions = [("Sao chép", "#1f6aa5", self.copy), ("Áp dụng", "#27ae60", self.apply),
                       ("Sửa", "#34495e", self.edit), ("Xóa", "#7f8c8d", self.remove)]
            for text, color, cmd in actions:
                ctk.CTkButton(row, text=text, width=52, height=26, fg_color=color, font=ctk.CTkFont(size=12),
                              command=lambda c=cmd, n=i: c(n)).pack(side="left", padx=2, expand=True, fill="x")
        self.update_customer()

    def _filled(self, text: str) -> str:
        """Mẫu đã điền thông tin khách đang chọn; chưa chọn khách thì giữ nguyên {…}."""
        row = self.app.selected_customer()
        if not row:
            return text
        tab, idx = row
        return tab.store.render_message(idx, text)

    def update_customer(self):
        row = self.app.selected_customer()
        if row:
            tab, idx = row
            f = tab.store.field
            self.lbl_customer.configure(
                text=f"Khách đang chọn (dòng {idx + 1}): {f(idx, 'hoten') or '-'}\n"
                     f"HĐ {f(idx, 'mahd') or '-'} · tối thiểu {f(idx, 'sotien') or '-'}đ · "
                     f"dư nợ {f(idx, 'tongduno') or '-'}đ · hạn {f(idx, 'han') or '-'}",
                text_color=COLOR_OK)
        else:
            self.lbl_customer.configure(text="Chưa chọn khách - bấm vào 1 dòng trong bảng để điền thông tin vào mẫu",
                                        text_color=COLOR_WARN)
        for label, t in self.bodies:
            text = self._filled(t["text"])
            if row:
                missing = tab.store.unresolved(idx, t["text"])
                if missing:
                    text += "\n\nThiếu dữ liệu: " + ", ".join(dict.fromkeys(missing))
            label.configure(text=text if len(text) <= 220 else text[:220] + "…",
                            text_color=TEXT_MAIN if row else TEXT_DIM)

    def _save(self):
        templates.save(self.templates)
        self.render()

    def copy(self, i: int):
        t = self.templates[i]
        self.clipboard_clear()
        self.clipboard_append(self._filled(t["text"]))
        row = self.app.selected_customer()
        who = f" cho {row[0].store.field(row[1], 'hoten')}" if row else ""
        self.app.flash(f"Đã sao chép mẫu \"{t['name']}\"{who}")

    def apply(self, i: int):
        self.app.current_tab().apply_template(self.templates[i]["name"], self.templates[i]["text"])

    @staticmethod
    def _retired_name(name: str) -> bool:
        """Tên mẫu có sẵn của bản cũ: lúc mở tool sẽ bị bỏ khi đọc file -> không cho đặt (mẫu sẽ tự biến mất)."""
        if name in templates.LEGACY_DEFAULT_NAMES:
            messagebox.showwarning("Tên mẫu", "Tên này trùng tên mẫu cũ đã bỏ. Hãy đặt tên khác.")
            return True
        return False

    def add(self):
        def save(name, text):
            if self._retired_name(name):
                return False
            self.templates.append({"name": name, "text": text, "group": self.group})
            self._save()
        TextDialog(self, "Nhập mẫu mới", "", "", name=f"Mẫu {len(self.templates) + 1}",
                   **self.app.template_context(), on_save=save)

    def edit(self, i: int):
        t = self.templates[i]

        def save(name, text):
            if self._retired_name(name):
                return False
            t.update(name=name, text=text)
            self._save()
        TextDialog(self, "Sửa mẫu", "", t["text"], name=t["name"], **self.app.template_context(), on_save=save)

    def remove(self, i: int):
        if messagebox.askyesno("Xóa mẫu", f"Xóa mẫu \"{self.templates[i]['name']}\"?"):
            del self.templates[i]
            self._save()


class RandomPickDialog(ctk.CTkToplevel):
    """Chọn những mẫu được phép random (tích ☑), rồi gán ngẫu nhiên trong các mẫu đó cho người nhận đã tích."""

    def __init__(self, master, templates_list: list[dict], group: str, remembered: set[str] | None,
                 tab: "AccountTab", on_ok):
        super().__init__(master)
        self.title("Random mẫu - chọn mẫu được dùng")
        self.geometry("520x560")
        self.transient(master.winfo_toplevel())
        self.after(100, lambda: (self.grab_set(), self.lift()))
        self.tab, self.on_ok = tab, on_ok
        n = len(tab._selected_indices())
        ctk.CTkLabel(self, text=f"Tích các mẫu muốn random cho {n} người nhận đã tích ☑ ở \"{tab.name}\".\n"
                                "Mỗi người nhận sẽ được gán ngẫu nhiên 1 trong các mẫu đã tích.",
                     justify="left", anchor="w").pack(fill="x", padx=15, pady=(12, 6))
        box = ctk.CTkScrollableFrame(self)
        box.pack(fill="both", expand=True, padx=15, pady=4)
        self.vars: list[tuple[ctk.BooleanVar, dict]] = []
        for key, title in templates.GROUPS.items():
            items = [t for t in templates_list if t.get("group", "notice") == key]
            if not items:
                continue
            ctk.CTkLabel(box, text=title, font=ctk.CTkFont(weight="bold"), anchor="w").pack(fill="x", pady=(8, 2))
            for t in items:
                on = t["name"] in remembered if remembered is not None else key == group
                var = ctk.BooleanVar(value=on)
                ctk.CTkCheckBox(box, text=t["name"], variable=var).pack(anchor="w", padx=10, pady=2)
                self.vars.append((var, t))
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=15, pady=10)
        ctk.CTkButton(row, text="Chọn hết", width=80, command=lambda: self._set_all(True)).pack(side="left")
        ctk.CTkButton(row, text="Bỏ hết", width=80, fg_color="#7f8c8d", hover_color="#95a5a6",
                      command=lambda: self._set_all(False)).pack(side="left", padx=6)
        ctk.CTkButton(row, text="Hủy", width=80, fg_color="#7f8c8d", hover_color="#95a5a6",
                      command=self.destroy).pack(side="right", padx=(6, 0))
        ctk.CTkButton(row, text="🎲 Random", width=110, fg_color="#d35400", hover_color="#e67e22",
                      command=self._ok).pack(side="right")

    def _set_all(self, value: bool):
        for var, _ in self.vars:
            var.set(value)

    def _ok(self):
        chosen = [t for var, t in self.vars if var.get()]
        if not chosen:
            messagebox.showwarning("Cảnh báo", "Tích ít nhất 1 mẫu", parent=self)
            return
        self.destroy()
        self.on_ok(self.tab, chosen)


class LicenseWindow(ctk.CTk):
    """Màn hình nhập key bản quyền - phải kích hoạt thành công mới vào được tool."""

    def __init__(self, message: str = ""):
        super().__init__()
        self.title("Kích hoạt bản quyền - Zalo Sender")
        self.geometry("460x330")
        self.resizable(False, False)
        self.info: dict | None = None

        ctk.CTkLabel(self, text="🔑 Kích hoạt bản quyền", font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(24, 4))
        ctk.CTkLabel(self, text="Nhập key do quản trị viên cấp để sử dụng tool",
                     text_color="gray").pack()
        self.key_var = ctk.StringVar(value=licensing.saved_key() or "")
        self.entry = ctk.CTkEntry(self, textvariable=self.key_var, width=320, height=40, justify="center",
                                  placeholder_text="XXXX-XXXX-XXXX-XXXX",
                                  font=ctk.CTkFont(family="Consolas", size=18, weight="bold"))
        self.entry.pack(pady=(20, 8))
        self.entry.bind("<Return>", lambda e: self._activate())
        self.lbl_msg = ctk.CTkLabel(self, text=message, text_color=COLOR_ERR, wraplength=400)
        self.lbl_msg.pack(pady=4)
        self.btn = ctk.CTkButton(self, text="Kích hoạt", width=320, height=38, command=self._activate)
        self.btn.pack(pady=(4, 8))
        ctk.CTkLabel(self, text=f"Mã máy: {licensing.machine_id()}", text_color="gray",
                     font=ctk.CTkFont(size=11)).pack(side="bottom", pady=10)
        self.after(100, self.entry.focus_set)

    def _activate(self):
        key = self.key_var.get().strip()
        if len(licensing.normalize_key(key)) != 19:
            self.lbl_msg.configure(text="Key gồm 16 ký tự, dạng XXXX-XXXX-XXXX-XXXX", text_color=COLOR_ERR)
            return
        self.btn.configure(state="disabled", text="Đang kiểm tra...")
        self.lbl_msg.configure(text="")
        threading.Thread(target=self._worker, args=(key,), daemon=True).start()

    def _worker(self, key: str):
        try:
            info = licensing.activate(key)
            self.after(0, self._done, info, None)
        except licensing.LicenseFullError as e:
            self.after(0, self._done, None, str(e), True)
        except licensing.LicenseError as e:
            self.after(0, self._done, None, str(e))
        except Exception as e:   # lỗi bất ngờ: không để nút kẹt ở "Đang kiểm tra..."
            self.after(0, self._done, None, f"Lỗi kích hoạt: {e}")

    def _done(self, info: dict | None, error: str | None, full: bool = False):
        self.btn.configure(state="normal", text="Kích hoạt")
        if error:
            self.lbl_msg.configure(text=error, text_color=COLOR_ERR)
            if full:
                messagebox.showwarning("Đã đủ số máy", error, parent=self)
            return
        self.info = info
        messagebox.showinfo("Kích hoạt thành công", "Kích hoạt bản quyền thành công!\n\n" + licensing.describe(info))
        self.destroy()


class ZaloSenderApp(ctk.CTk):
    def __init__(self, license_info: dict):
        super().__init__()
        self.title(f"Zalo Sender - Pro Connect  |  Gói {licensing.PLAN_LABELS.get(license_info['plan'], '').upper()}")
        self.geometry("1680x800")
        self.minsize(1450, 680)

        self._setup_style()
        self.license_info = license_info
        self.max_accounts = license_info["max_accounts"]
        self.change_key = False   # True -> đóng app và mở lại màn hình nhập key
        self.accounts = accounts.load(self.max_accounts)
        self.tabs: dict[str, AccountTab] = {}
        self.cards: dict[int, AccountCard] = {}   # id(tab) -> card

        self._build_license_bar()
        self._build_sidebar()
        self.template_panel = TemplatePanel(self, self)
        self.template_panel.pack(side="right", fill="y", padx=(0, 10), pady=8)
        self.tabview = ctk.CTkTabview(self, command=self._on_tab_change)
        self.tabview.pack(side="left", fill="both", expand=True, padx=(0, 10), pady=8)
        for acc in self.accounts:
            self._add_tab(acc)
        self._on_tab_change()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        # Thanh bản quyền giữ nguyên màu ở cả 2 giao diện -> ảnh phủ lúc chuyển màu chỉ phủ phần bên dưới,
        # vẫn thấy núm trượt. Thanh tiêu đề Windows do theme_fx tự tô, không để ctk ẩn/hiện cửa sổ.
        self.theme = theme_fx.ThemeTransition(self, self.theme_switch, cfg.UI_SETTINGS_FILE,
                                              below=self.theme_switch.master, restyle=lambda m: self._setup_style())
        # Tài khoản đã có phiên lưu -> tự kết nối ngầm để hiện tên/ảnh Zalo ở cột trái.
        # Nếu Zalo Web hoặc mạng chưa sẵn sàng, vẫn giữ profile để lần gửi sau tự dùng lại phiên đó.
        self.after(500, self.check_all)
        self.after(cfg.LICENSE_RECHECK_MS, self._recheck_license)
        if len(self.accounts) > self.max_accounts:
            self.after(800, lambda: messagebox.showwarning("Bản quyền", self.limit_message()))

    # ================== BẢN QUYỀN ==================
    def _build_license_bar(self):
        bar = ctk.CTkFrame(self, height=36, fg_color=LICENSE_BAR_COLOR, corner_radius=0)
        bar.pack(side="top", fill="x")
        self.lbl_license = ctk.CTkLabel(bar, text="", text_color="white", font=ctk.CTkFont(size=13, weight="bold"))
        self.lbl_license.pack(side="left", padx=14, pady=6)
        ctk.CTkButton(bar, text="⎋ Đăng xuất", width=100, height=26, fg_color="#b91c1c", hover_color="#dc2626",
                      command=self._logout_license).pack(side="right", padx=10)
        self.theme_switch = theme_fx.ThemeSwitch(bar, ctk.get_appearance_mode().lower(), bg=LICENSE_BAR_COLOR,
                                                 command=lambda m: self.theme.set_theme(m))
        self.theme_switch.pack(side="right", padx=(10, 0))
        self._show_license()

    def _show_license(self):
        info = self.license_info
        text = f"✔ Đã kích hoạt bản quyền  |  Key {info['license_key']}  |  " + licensing.describe(info)
        if info.get("offline"):
            text += "  (chưa kết nối được máy chủ, đang dùng tạm)"
        self.lbl_license.configure(text=text)

    def limit_message(self) -> str:
        plan = licensing.PLAN_LABELS.get(self.license_info["plan"], "").upper()
        return (f"Gói {plan} chỉ cho phép dùng {self.max_accounts} tài khoản Zalo đầu tiên trong danh sách.\n"
                "Nâng cấp gói hoặc xóa bớt tài khoản để dùng tài khoản này.")

    def _recheck_license(self):
        def worker():
            try:
                info = licensing.refresh(self.license_info["license_key"])   # cache còn hạn thì không gọi server
                self.after(0, self._license_ok, info)
            except licensing.LicenseNetworkError as e:
                # refresh() chỉ báo lỗi mạng khi đã quá LICENSE_OFFLINE_HOURS không kiểm tra được key -> khóa tool,
                # nhưng giữ key đã lưu (key không bị thu hồi), có mạng lại là mở dùng tiếp
                msg = (f"Không kiểm tra được bản quyền quá {cfg.LICENSE_OFFLINE_HOURS} giờ ({e}).\n"
                       "Hãy kết nối Internet rồi mở lại tool.")
                self.after(0, self._license_lost, msg, False)
            except licensing.LicenseError as e:
                self.after(0, self._license_lost, str(e))
            except Exception:   # lỗi bất ngờ: không để vòng kiểm tra hằng giờ dừng hẳn
                self.after(0, lambda: self.after(cfg.LICENSE_RECHECK_MS, self._recheck_license))
        threading.Thread(target=worker, daemon=True).start()

    def _license_ok(self, info: dict):
        self.license_info = info
        self.max_accounts = info["max_accounts"]   # admin có thể nâng/hạ gói trong lúc đang chạy
        self._show_license()
        self.after(cfg.LICENSE_RECHECK_MS, self._recheck_license)

    def _license_lost(self, reason: str, revoked: bool = True):
        """revoked=False: chỉ mất mạng quá lâu -> báo lỗi và đóng tool, không xóa key đã lưu."""
        for t in self.tabs.values():
            if t.is_running and t.sender:
                t.sender.stop()
        if not revoked:
            messagebox.showerror("Bản quyền", reason)
            self.confirm_all_unsaved("đóng tool", can_cancel=False)
            self.destroy()
            return
        messagebox.showerror("Bản quyền", f"Bản quyền không còn hiệu lực: {reason}\nVui lòng nhập key mới.")
        self.confirm_all_unsaved("đóng tool", can_cancel=False)
        licensing.clear()
        self.change_key = True
        self.destroy()

    def _logout_license(self):
        """Xóa key đã lưu trên máy -> quay về màn hình nhập key. Phiên Zalo của các tài khoản vẫn giữ nguyên."""
        running = [t for t in self.tabs.values() if t.is_running]
        if running:
            # Lúc mở app, tool tự kiểm tra đăng nhập ngầm LẦN LƯỢT từng tài khoản -> nói rõ đang chờ cái gì
            lines = "\n".join(f"  • {t.name}: {t.state_text or 'Đang chạy'}" for t in running)
            messagebox.showwarning("Cảnh báo", f"Chưa đăng xuất được, các tài khoản sau đang chạy:\n{lines}\n\n"
                                               "Đang gửi thì bấm Dừng; đang kiểm tra/đăng nhập thì đợi xong "
                                               "rồi bấm Đăng xuất lại.")
            return
        if not messagebox.askyesno("Đăng xuất", "Đăng xuất bản quyền?\nMáy này sẽ nhả slot để key dùng được trên "
                                                 "máy khác. Lần sau phải nhập lại key mới dùng được tool."):
            return
        if not self.confirm_all_unsaved("đăng xuất"):
            return
        try:
            licensing.deactivate(self.license_info["license_key"])
        except licensing.LicenseNetworkError as e:
            if not messagebox.askyesno("Đăng xuất", f"{e}\n\nChưa nhả được slot của máy này trên server "
                                                    "(cần admin gỡ máy thủ công). Vẫn đăng xuất trên máy này?"):
                return
            licensing.clear()
        except licensing.LicenseError:
            licensing.clear()   # key đã bị xóa/thu hồi trên server -> không còn slot để nhả
        self.change_key = True
        self.destroy()

    def _setup_style(self):
        style = ttk.Style()
        if style.theme_use() != "clam":   # nạp lại theme làm mọi widget ttk vẽ lại -> chỉ nạp 1 lần
            style.theme_use("clam")
        if ctk.get_appearance_mode() == "Light":
            bg, fg, head = "white", "black", "#e5e5e5"
        else:
            bg, fg, head = "#2b2b2b", "white", "#1f1f1f"
        style.configure("Treeview", background=bg, foreground=fg, fieldbackground=bg, rowheight=28)
        style.configure("Treeview.Heading", background=head, foreground=fg, relief="flat")
        style.map("Treeview", background=[("selected", "#1a73e8")])

    def _build_sidebar(self):
        f = ctk.CTkFrame(self, width=250)
        f.pack(side="left", fill="y", padx=10, pady=8)
        f.pack_propagate(False)
        ctk.CTkLabel(f, text="Tài khoản Zalo", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(10, 5))
        self.card_list = ctk.CTkScrollableFrame(f, fg_color="transparent")
        self.card_list.pack(fill="both", expand=True, padx=5)

        ctk.CTkButton(f, text="+ Thêm tài khoản", command=self.add_account).pack(fill="x", padx=10, pady=(8, 4))
        ctk.CTkButton(f, text="Đăng nhập tất cả", fg_color="#1f6aa5", hover_color="#174f7e",
                      command=self.login_all).pack(fill="x", padx=10, pady=4)
        ctk.CTkButton(f, text="Thoát tất cả tài khoản Zalo", fg_color="#c0392b", hover_color="#922b21",
                      command=self.logout_all).pack(fill="x", padx=10, pady=4)
        row = ctk.CTkFrame(f, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=4)
        ctk.CTkButton(row, text="Đổi tên", width=70, command=self.rename_account).pack(side="left", expand=True, fill="x", padx=(0, 3))
        ctk.CTkButton(row, text="Xóa", width=70, fg_color="#7f8c8d", hover_color="#95a5a6",
                      command=self.remove_account).pack(side="left", expand=True, fill="x", padx=3)
        ctk.CTkButton(row, text="Làm mới", width=70, fg_color="#34495e", hover_color="#4a6278",
                      command=self.check_all).pack(side="left", expand=True, fill="x", padx=(3, 0))
        ctk.CTkLabel(f, text="Thêm tài khoản → quét QR bằng\nđiện thoại của tài khoản Zalo mới",
                     text_color="gray", font=ctk.CTkFont(size=11)).pack(pady=(4, 10))

    # ================== CỘT TRÁI ==================
    def refresh_card(self, tab: AccountTab):
        card = self.cards.get(id(tab))
        if card:
            card.refresh(selected=self.tabview.get() == tab.name)

    def _on_tab_change(self):
        for tab in self.tabs.values():
            self.refresh_card(tab)
        self.on_customer_change()

    def selected_customer(self) -> tuple[AccountTab, int] | None:
        """Khách đang được chọn (dòng tô xanh) trong bảng của tab đang mở."""
        tab = self.tabs.get(self.tabview.get()) if self.tabs else None
        if not tab or not tab.store.loaded:
            return None
        sel = tab.tree.selection()
        return (tab, int(sel[0])) if sel else None

    def on_customer_change(self):
        if hasattr(self, "template_panel"):
            self.template_panel.update_customer()

    def current_tab(self) -> AccountTab:
        return self.tabs[self.tabview.get()]

    def _preview_row(self) -> tuple[AccountTab, int] | None:
        """Dòng dùng để xem trước mẫu: khách đang chọn, không có thì dòng tích đầu tiên / dòng đầu."""
        if self.selected_customer():
            return self.selected_customer()
        tab = self.current_tab()
        if not tab.store.loaded or not len(tab.store):
            return None
        rows = tab._selected_indices() or tab.store.indices()
        return tab, rows[0]

    def template_context(self) -> dict:
        """resolve/chips/preview_label cho popup soạn mẫu, theo file Excel của tab đang mở."""
        row = self._preview_row()
        if not row:
            return dict(resolve=sample_value, chips=DEFAULT_CHIPS,
                        preview_label="Xem trước (dữ liệu mẫu - import Excel để dùng mọi cột của file):")
        tab, idx = row
        return dict(resolve=lambda name: tab.store.value(idx, name), chips=tab.store.placeholder_chips(),
                    preview_label=f"Xem trước với khách dòng {idx + 1} ({tab.store.field(idx, 'hoten')}):")

    def flash(self, text: str):
        self.current_tab()._status(text, COLOR_OK)

    def select(self, tab: AccountTab):
        self.tabview.set(tab.name)
        self._on_tab_change()

    def login_all(self):
        """Mở cửa sổ quét QR LẦN LƯỢT cho các tài khoản chưa đăng nhập (mở cùng lúc dễ quét nhầm cửa sổ)."""
        queue = [t for t in self.tabs.values() if not t.is_running and not t.account.get("zalo_name")]
        if not queue:
            messagebox.showinfo("Đăng nhập", "Tất cả tài khoản đã đăng nhập (hoặc đang chạy)")
            return
        names = "\n".join(f"  • {t.name}" for t in queue)
        if messagebox.askyesno("Đăng nhập tất cả",
                               f"Sẽ mở cửa sổ quét QR lần lượt cho {len(queue)} tài khoản:\n{names}\n\n"
                               "Mỗi cửa sổ hãy quét bằng 1 tài khoản Zalo KHÁC NHAU.\n"
                               "Quét xong cửa sổ tự đóng và chuyển sang tài khoản tiếp theo."):
            self._login_next(queue)

    def logout_all(self):
        running = [tab.name for tab in self.tabs.values() if tab.is_running]
        if running:
            messagebox.showwarning(
                "Không thể đăng xuất",
                "Hãy dừng các tài khoản đang chạy trước khi đăng xuất tất cả.",
            )
            return
        if not messagebox.askyesno(
            "Thoát tất cả tài khoản Zalo",
            f"Đăng xuất {len(self.accounts)} tài khoản Zalo?\n"
            "Các phiên đăng nhập đã lưu sẽ bị xóa; lần sau cần quét QR lại.",
        ):
            return
        for tab in self.tabs.values():
            accounts.delete_profile(tab.account)
            tab._status("Đã đăng xuất", "gray")
            self.refresh_card(tab)
        accounts.save(self.accounts)

    def qr_login_tab(self) -> "AccountTab | None":
        """Tab đang giữ cửa sổ quét QR (khi Đăng nhập hoặc Gửi); None nếu không có."""
        owner = zalo_client.qr_owner()
        if owner is None:
            return None
        return next((t for t in self.tabs.values() if accounts.profile_dir(t.account) == owner), None)

    def _login_next(self, queue: list[AccountTab]):
        # Lần lượt từng tài khoản (on_done gọi tài khoản kế tiếp); đang có cửa sổ QR khác thì cổng QR tự xếp hàng
        while queue:
            tab = queue.pop(0)
            # có thể đã bị xóa / đang chạy / vừa đăng nhập bằng nút riêng trong lúc chờ
            if tab in self.tabs.values() and not tab.is_running and not tab.account.get("zalo_name"):
                self.select(tab)
                tab.login(on_done=lambda: self._login_next(queue))
                return

    def check_all(self):
        """Kiểm tra LẦN LƯỢT (mỗi lần 1 Chromium) - chạy cùng lúc 5 trình duyệt dễ làm máy hết RAM."""
        queue = [t for t in self.tabs.values() if not t.is_running and accounts.has_profile(t.account)]
        self._check_next(queue)

    def _check_next(self, queue: list[AccountTab]):
        while queue:
            tab = queue.pop(0)
            if tab in self.tabs.values() and not tab.is_running:
                tab.check_login(on_done=lambda: self._check_next(queue))
                return

    # ================== QUẢN LÝ TÀI KHOẢN ==================
    def _add_tab(self, acc: dict):
        self.tabview.add(acc["name"])
        tab = AccountTab(self.tabview.tab(acc["name"]), self, acc)
        tab.pack(fill="both", expand=True)
        self.tabs[acc["name"]] = tab
        card = AccountCard(self.card_list, tab)
        card.pack(fill="x", pady=4)
        self.cards[id(tab)] = card

    def _ask_name(self, title: str, initial: str = "") -> str | None:
        dlg = ctk.CTkInputDialog(title=title, text="Tên tài khoản (hiển thị trên tab):")
        if initial:   # CTkInputDialog không có giá trị mặc định và tạo ô nhập trễ 10ms
            dlg.after(50, lambda: dlg._entry.insert(0, initial))
        name = (dlg.get_input() or "").strip()
        if not name:
            return None
        if accounts.find(self.accounts, name):
            messagebox.showwarning("Cảnh báo", f"Đã có tài khoản tên \"{name}\"")
            return None
        return name

    def add_account(self):
        if len(self.accounts) >= self.max_accounts:
            plan = licensing.PLAN_LABELS.get(self.license_info["plan"], "").upper()
            messagebox.showwarning("Bản quyền", f"Gói {plan} tối đa {self.max_accounts} tài khoản Zalo.\n"
                                                "Mua thêm key để mở khóa.")
            return
        name = self._ask_name("Thêm tài khoản", f"Tài khoản {len(self.accounts) + 1}")
        if not name:
            return
        acc = accounts.new_account(name)
        self.accounts.append(acc)
        accounts.save(self.accounts)
        self._add_tab(acc)
        self.select(self.tabs[name])
        self.tabs[name].login()   # mở trình duyệt để quét QR luôn

    def rename_account(self):
        old = self.tabview.get()
        tab = self.tabs[old]
        if tab.is_running:
            messagebox.showwarning("Cảnh báo", "Tài khoản đang chạy, hãy dừng trước")
            return
        new = self._ask_name("Đổi tên tài khoản", old)
        if not new:
            return
        self.tabview.rename(old, new)
        tab.account["name"] = new
        self.tabs[new] = self.tabs.pop(old)
        accounts.save(self.accounts)
        self.select(tab)

    def remove_account(self):
        name = self.tabview.get()
        tab = self.tabs[name]
        if tab.is_running:
            messagebox.showwarning("Cảnh báo", "Tài khoản đang chạy, hãy dừng trước")
            return
        if len(self.accounts) == 1:
            messagebox.showwarning("Cảnh báo", "Phải giữ lại ít nhất 1 tài khoản")
            return
        if not messagebox.askyesno("Xóa tài khoản", f"Xóa tài khoản \"{name}\"?"):
            return
        if not tab.confirm_unsaved("xóa tài khoản"):
            return
        wipe = messagebox.askyesno("Xóa tài khoản", "Xóa luôn dữ liệu đăng nhập (lần sau phải quét QR lại)?")
        acc = tab.account
        self.tabview.delete(name)
        del self.tabs[name]
        self.cards.pop(id(tab)).destroy()
        self.accounts.remove(acc)
        accounts.save(self.accounts)
        if wipe:
            accounts.delete_profile(acc)
        self._on_tab_change()

    def tab_using_file(self, path: str, exclude: AccountTab) -> AccountTab | None:
        target = os.path.normcase(os.path.abspath(path))
        for tab in self.tabs.values():
            if tab is not exclude and tab.store.path and os.path.normcase(os.path.abspath(tab.store.path)) == target:
                return tab
        return None

    def tab_with_uid(self, uid: str | None, exclude: AccountTab) -> AccountTab | None:
        if not uid:
            return None
        return next((t for t in self.tabs.values() if t is not exclude and t.account.get("uid") == uid), None)

    def _on_close(self):
        running = [t for t in self.tabs.values() if t.is_running]
        if running:
            names = ", ".join(t.name for t in running)
            if not messagebox.askyesno("Thoát", f"Đang chạy ở: {names}.\nBạn có chắc muốn thoát?"):
                return
            for t in running:
                if t.sender:
                    t.sender.stop()
        if not self.confirm_all_unsaved("thoát"):
            return
        self.destroy()

    def confirm_all_unsaved(self, action: str, can_cancel: bool = True) -> bool:
        return all(t.confirm_unsaved(action, can_cancel) for t in list(self.tabs.values()))


def main():
    cfg.setup_logging(console=True)
    info = licensing.check_saved()
    message = "" if info or not licensing.saved_key() else "Key đã lưu không còn hiệu lực, vui lòng nhập lại"
    while True:
        if info is None:
            win = LicenseWindow(message)
            win.mainloop()
            info = win.info
            if info is None:   # đóng cửa sổ mà không kích hoạt
                return
        app = ZaloSenderApp(info)
        app.mainloop()
        if not app.change_key:
            return
        info, message = None, ""


if __name__ == "__main__":
    main()
