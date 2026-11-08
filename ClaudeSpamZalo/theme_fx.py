"""Đổi giao diện sáng/tối mượt cho cửa sổ customtkinter (cùng cách làm với tool Zalo - ClaudeSpamZalo/gui.py).

- ThemeSwitch: thanh trượt, núm tròn trượt từ mặt trăng (tối, trái) sang mặt trời (sáng, phải).
- ThemeTransition: bấm là đổi màu NGAY, không nháy, không khựng, không mất chữ:
  1. Chụp cửa sổ + tạo ẢNH GIẢ LẬP màu mới từ ảnh chụp (vài chục ms; ctk vẽ lại thật mất ~0,4s).
  2. Phủ 2 lớp (dưới = ảnh giả lập, trên = ảnh cũ). Màu mới LAN TRÒN từ thanh trượt ra cả cửa sổ
     (khoét lỗ tròn lớn dần trên ảnh cũ) + núm trượt + thanh tiêu đề đổi dần.
     Không làm mờ chéo 2 ảnh: ảnh sáng và ảnh tối trộn 50/50 thì chữ và nền cùng xám -> mất hết chữ giữa chừng.
  3. Xong mới vẽ lại giao diện thật bên dưới rồi làm mờ nhẹ ảnh giả lập để lộ giao diện thật
     (2 ảnh cùng sáng/tối nên mờ chéo không mất chữ).
"""
import ctypes
import json
import math
import sys
import threading
import time
import tkinter as tk

import customtkinter as ctk
from PIL import Image, ImageGrab, ImageTk

THEME_ICONS = {"light": "☀", "dark": "☾"}   # mặt trời = sáng, mặt trăng = tối
FRAME_MS = 15                # ~60 khung hình/giây
REVEAL_SECONDS = 0.9         # màu mới lan tròn từ thanh trượt ra cả cửa sổ
SETTLE_SECONDS = 0.25        # ảnh giả lập -> giao diện thật (gần giống nhau, chỉ 'lắng' lại)


def load_theme(path) -> str:
    try:
        mode = json.loads(path.read_text(encoding="utf-8")).get("theme")
    except (OSError, ValueError, AttributeError):
        mode = None
    return mode if mode in THEME_ICONS else "dark"


def save_theme(path, mode: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"theme": mode}), encoding="utf-8")
    except OSError:
        pass   # không lưu được thì lần sau về mặc định, không ảnh hưởng gửi thư


def ease_in_out(t: float) -> float:
    """0..1 -> 0..1, chậm ở đầu và cuối, nhanh ở giữa."""
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def ease_sine(t: float) -> float:
    """Chuyển màu: êm hơn ease_in_out (giữa chặng chỉ nhanh gấp ~1,6 lần trung bình)."""
    return 0.5 - 0.5 * math.cos(math.pi * t)


# ================== ẢNH GIẢ LẬP MÀU MỚI ==================
try:
    import numpy as _np
except ImportError:   # thiếu numpy -> synth_theme_image lỗi, ThemeTransition tự đổi màu kiểu thường
    _np = None
_INVERT_TABLE = [min(255, max(0, 271 - v)) for v in range(256)]   # bảng tra đảo sáng tối (1 kênh)


def synth_theme_image(image: Image.Image) -> Image.Image:
    """Ảnh GIẢ LẬP giao diện màu ngược lại. Vùng xám (nền, khung, chữ) đảo sáng tối quanh 271/2:
    nền tối 36 -> 235, nền sáng 235 -> 36, chữ trắng 220 -> 51... khớp gần đúng bảng màu sáng/tối của ctk.
    Vùng có màu (nút, viền chọn, avatar) và chữ trắng trên nút giữ nguyên. Đảo 2 lần ra lại ảnh cũ."""
    np = _np
    a = np.asarray(image.convert("RGB"))
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    # Độ đậm màu = max - min theo kênh (tính từng kênh nhanh hơn a.max(axis=2) ~10 lần)
    sat = np.maximum(np.maximum(r, g), b).astype(np.int16) - np.minimum(np.minimum(r, g), b)
    # Chỉ giữ vùng màu chạy LIÊN TỤC >= 15 điểm theo chiều ngang hoặc dọc (nút, viền khung chọn).
    # Viền màu ClearType quanh chữ chỉ dài bằng nét chữ: nếu giữ lại thì lõi chữ bị giữ theo -> chữ vỡ nét.
    colored = long_runs(sat >= 40, r=7)
    # Chữ trắng trên nút: điểm xám có vùng màu ở CẢ 2 phía trong bán kính r là nằm BÊN TRONG nút -> giữ.
    # Khe nền giữa 2 nút sát nhau cũng có màu 2 bên nhưng là dải xám dài liên tục (chữ thì ngắn) -> vẫn đảo.
    keep = colored | (inside_colored(colored, r=9) & ~long_runs(~colored, r=8))
    # Đảo màu + ghép bằng PIL (C thuần) nhanh hơn np.where + bảng tra ~4 lần
    rgb = image.convert("RGB")
    inverted = rgb.point(_INVERT_TABLE * 3)
    return Image.composite(rgb, inverted, Image.fromarray(keep.astype(np.uint8) * 255))


def long_runs(mask, r: int):
    """Điểm thuộc một đoạn mask liên tục dài >= 2r+1 theo chiều ngang HOẶC dọc."""
    def opening(axis):
        def shift(m, keep_and):
            out = m.copy()
            for k in range(1, r + 1):
                if axis == 1:
                    a1, b1, a2, b2 = (slice(None), slice(k, None)), (slice(None), slice(None, -k)), \
                                     (slice(None), slice(None, -k)), (slice(None), slice(k, None))
                else:
                    a1, b1, a2, b2 = slice(k, None), slice(None, -k), slice(None, -k), slice(k, None)
                if keep_and:
                    out[a1] &= m[b1]
                    out[a2] &= m[b2]
                else:
                    out[a1] |= m[b1]
                    out[a2] |= m[b2]
            return out
        return shift(shift(mask, True), False)   # co lại (tâm đoạn đủ dài) rồi nở lại đúng chiều dài
    return (opening(0) | opening(1)) & mask


def inside_colored(colored, r: int):
    """Điểm có vùng màu ở cả trái+phải hoặc trên+dưới trong bán kính r."""
    np = _np
    left, right, up, down = (np.zeros_like(colored) for _ in range(4))
    for d in range(1, r + 1):
        left[:, d:] |= colored[:, :-d]
        right[:, :-d] |= colored[:, d:]
        up[d:] |= colored[:-d]
        down[:-d] |= colored[d:]
    return (left & right) | (up & down)


# ================== THANH TRƯỢT ==================
class ThemeSwitch(tk.Canvas):
    """Thanh trượt chọn giao diện: núm tròn trượt từ mặt trăng (tối, bên trái) sang mặt trời (sáng, bên phải)."""
    W, H, PAD = 62, 28, 3
    SLIDE_SECONDS = 0.6
    TRACK = {"dark": "#0f172a", "light": "#fcd34d"}
    ICON_ON_TRACK = {"dark": "#fcd34d", "light": "#78350f"}   # biểu tượng mờ ở đầu bên kia

    def __init__(self, master, mode: str, bg: str, command):
        self.s = ctk.ScalingTracker.get_widget_scaling(master)
        w, h = round(self.W * self.s), round(self.H * self.s)
        super().__init__(master, width=w, height=h, bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self.w, self.h, self.mode, self.command, self.animating = w, h, mode, command, False
        self.locked = False   # khóa trong lúc đang chuyển màu, tránh bấm chồng
        r, pad = h / 2, self.PAD * self.s
        self.knob_d = h - 2 * pad
        self.x_left, self.x_right = pad, w - pad - self.knob_d
        font = ("Segoe UI Symbol", max(9, round(11 * self.s)))
        # Rãnh bo tròn 2 đầu = 2 hình tròn + 1 hình chữ nhật
        self.track = [self.create_oval(0, 0, h, h, width=0), self.create_oval(w - h, 0, w, h, width=0),
                      self.create_rectangle(r, 0, w - r, h, width=0)]
        self.icon_moon = self.create_text(pad + self.knob_d / 2, r, text=THEME_ICONS["dark"], font=font)
        self.icon_sun = self.create_text(w - pad - self.knob_d / 2, r, text=THEME_ICONS["light"], font=font)
        self.knob = self.create_oval(0, 0, self.knob_d, self.knob_d, fill="white", outline="")
        self.knob_icon = self.create_text(0, 0, font=font)
        self.bind("<Button-1>", lambda e: self.toggle())
        self._paint(mode, self.x_left if mode == "dark" else self.x_right)

    def _paint(self, mode: str, x: float):
        for item in self.track:
            self.itemconfigure(item, fill=self.TRACK[mode])
        self.itemconfigure(self.icon_moon, fill=self.ICON_ON_TRACK[mode])
        self.itemconfigure(self.icon_sun, fill=self.ICON_ON_TRACK[mode])
        y = self.PAD * self.s
        self.coords(self.knob, x, y, x + self.knob_d, y + self.knob_d)
        self.coords(self.knob_icon, x + self.knob_d / 2, self.h / 2)
        self.itemconfigure(self.knob_icon, text=THEME_ICONS[mode],
                           fill="#1e293b" if mode == "dark" else "#d97706")

    def toggle(self):
        """Bấm: giao ngay cho app đổi màu; app gọi slide() để núm trượt CÙNG LÚC với màu chuyển."""
        if self.animating or self.locked:
            return
        self.animating = True
        self.command("light" if self.mode == "dark" else "dark")

    def slide(self, target: str):
        start, end = (self.x_left, self.x_right) if target == "light" else (self.x_right, self.x_left)
        t0 = time.perf_counter()

        def step():
            # Tính theo thời gian thật: khung hình nào trễ thì núm nhảy đúng chỗ, không bị chậm dồn
            t = min(1.0, (time.perf_counter() - t0) / self.SLIDE_SECONDS)
            self._paint(target if t > 0.5 else self.mode, start + (end - start) * ease_in_out(t))
            if t < 1:
                self.after(FRAME_MS, step)
            else:
                self.mode, self.animating = target, False
        step()


# ================== CHUYỂN MÀU CẢ CỬA SỔ ==================
class ThemeTransition:
    """Gắn vào cửa sổ ctk.CTk.
    hole: widget có màu cố định ở cả 2 giao diện (thường là thanh trượt) -> ảnh phủ khoét chừa để thấy núm trượt.
    below: widget có màu cố định nằm trên cùng cửa sổ (vd thanh bản quyền) -> ảnh phủ chỉ phủ phần bên dưới nó.
    restyle(mode): đổi màu phần không thuộc ctk (ttk.Treeview...)."""
    # Màu thanh tiêu đề + viền cửa sổ = màu nền app (gray14 / gray92 của ctk), đổi dần cùng nhịp (Windows 11)
    TITLEBAR_BG = {"dark": (0x24, 0x24, 0x24), "light": (0xEB, 0xEB, 0xEB)}
    TITLEBAR_FG = {"dark": (0xFF, 0xFF, 0xFF), "light": (0x00, 0x00, 0x00)}

    def __init__(self, root: ctk.CTk, switch: ThemeSwitch, settings_path, hole=None, below=None, restyle=None):
        self.root, self.switch, self.settings_path = root, switch, settings_path
        self.hole, self.below = hole, below
        self.restyle = restyle or (lambda mode: None)
        # ctk đổi màu thanh tiêu đề bằng cách ẨN rồi HIỆN lại cả cửa sổ -> cửa sổ trồi lên đè ảnh phủ,
        # lộ cảnh đang vẽ dở (nháy sáng) và rất chậm. Tắt cách đó; thanh tiêu đề do set_titlebar tự tô.
        root._deactivate_windows_window_header_manipulation = True
        root.after(50, self.set_titlebar, ctk.get_appearance_mode().lower())
        # Chạy thử tạo ảnh giả lập 1 lần lúc rảnh: lần đầu numpy/PIL nạp code chậm ~0,2s, để không dồn vào cú bấm đầu
        root.after(1500, self._warm_up)

    def _warm_up(self):
        """Chạy thử đúng cỡ cửa sổ (ảnh nhỏ không đủ: lần đầu cấp bộ nhớ lớn mới chậm), ở luồng phụ."""
        w, h = max(64, self.root.winfo_width()), max(64, self.root.winfo_height())

        def run():
            try:
                synth_theme_image(Image.new("RGB", (w, h), (36, 36, 36)))
                ImageGrab.grab(bbox=(0, 0, 8, 8))
            except Exception:
                pass
        threading.Thread(target=run, daemon=True).start()

    def set_theme(self, mode: str):
        sw = self.switch
        sw.locked = True
        save_theme(self.settings_path, mode)
        old_mode = "light" if mode == "dark" else "dark"
        shot = self._grab()
        result = {}
        worker = None
        if shot:
            # Tính ảnh giả lập ở luồng phụ (numpy/PIL nhả GIL) trong lúc luồng chính dựng lớp ảnh cũ -> bớt trễ
            def compute():
                try:
                    result["synth"] = synth_theme_image(shot[0])
                except Exception:   # thiếu numpy / ảnh lạ -> đổi kiểu thường
                    pass
            worker = threading.Thread(target=compute, daemon=True)
            worker.start()
            over = self._overlay(shot[0], shot[1])   # ảnh cũ = đúng thứ đang thấy trên màn hình
            worker.join()
        synth = result.get("synth")
        if synth is None:   # cửa sổ đang thu nhỏ, khóa máy, thiếu numpy... -> đổi thẳng, chỉ kém mượt
            if worker:
                over.destroy()
            self._apply(mode)
            self.set_titlebar(mode)
            sw.slide(mode)
            sw.locked = False
            return
        image, box = shot
        under = self._overlay(synth, box)
        over.lift()   # ảnh cũ nằm trên ảnh giả lập
        sw.slide(mode)

        def real_ui():
            self._apply(mode)
            self.root.update()   # vẽ xong hẳn giao diện thật dưới ảnh giả lập
            self.set_titlebar(mode)
            self._fade(under, SETTLE_SECONDS, done=lambda: setattr(sw, "locked", False))

        # Tâm vòng tròn = giữa thanh trượt, tính trong tọa độ của ảnh phủ; bán kính cuối = tới góc xa nhất
        x, y, w, h = box
        cx = sw.winfo_rootx() + sw.winfo_width() / 2 - x
        cy = sw.winfo_rooty() + sw.winfo_height() / 2 - y
        r_max = max(math.hypot(cx - px, cy - py) for px in (0, w) for py in (0, h)) + 2
        self._reveal(over, (cx, cy, r_max), on_frame=lambda k: self.set_titlebar(mode, k, old_mode), done=real_ui)

    def _apply(self, mode: str):
        ctk.set_appearance_mode(mode)
        self.restyle(mode)

    def _grab(self):
        """Ảnh chụp vùng sẽ phủ (cả cửa sổ, hoặc phần dưới self.below) + vị trí (x, y, w, h)."""
        root = self.root
        if root.state() not in ("normal", "zoomed"):
            return None
        try:
            x, w = root.winfo_rootx(), root.winfo_width()
            y = self.below.winfo_rooty() + self.below.winfo_height() if self.below else root.winfo_rooty()
            h = root.winfo_rooty() + root.winfo_height() - y
            return ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True), (x, y, w, h)
        except Exception:
            return None

    def _overlay(self, image: Image.Image, box) -> tk.Toplevel:
        """Cửa sổ không viền hiện đúng ảnh, đè khít lên box, khoét chừa vùng self.hole."""
        x, y, w, h = box
        root = self.root
        overlay = tk.Toplevel(root, bg=root._apply_appearance_mode(root._fg_color))
        overlay.attributes("-alpha", 0.0)   # hiện trong suốt trước: nền mặc định chưa có ảnh không lóe lên
        overlay.overrideredirect(True)
        overlay.geometry(f"{w}x{h}+{x}+{y}")
        overlay.attributes("-topmost", True)
        overlay.image = ImageTk.PhotoImage(image)   # giữ tham chiếu, không thì ảnh bị thu hồi
        tk.Label(overlay, image=overlay.image, bd=0).pack()
        overlay.update_idletasks()
        overlay.box = box
        self._set_region(overlay)
        overlay.attributes("-alpha", 1.0)   # ảnh đã vẽ xong mới hiện rõ
        overlay.lift()
        return overlay

    def _set_region(self, overlay: tk.Toplevel, circle=None) -> bool:
        """Vùng hiển thị của overlay = cả ảnh, trừ self.hole, trừ vòng tròn circle=(cx, cy, r) nếu có.
        Trả về False nếu không đặt được (không phải Windows / lỗi)."""
        if not sys.platform.startswith("win"):
            return False
        try:
            u32, gdi = ctypes.windll.user32, ctypes.windll.gdi32
            x, y, w, h = overlay.box
            region = gdi.CreateRectRgn(0, 0, w, h)
            cuts = []
            if self.hole is not None:
                hx, hy = self.hole.winfo_rootx() - x, self.hole.winfo_rooty() - y
                cuts.append(gdi.CreateRectRgn(hx, hy, hx + self.hole.winfo_width(), hy + self.hole.winfo_height()))
            if circle:
                cx, cy, r = circle
                cuts.append(gdi.CreateEllipticRgn(round(cx - r), round(cy - r), round(cx + r), round(cy + r)))
            for cut in cuts:
                gdi.CombineRgn(region, region, cut, 4)   # RGN_DIFF
                gdi.DeleteObject(cut)
            u32.SetWindowRgn(u32.GetParent(overlay.winfo_id()), region, True)   # Windows giữ region, không xóa
            return True
        except Exception:
            return False

    def _reveal(self, overlay: tk.Toplevel, circle, on_frame=None, done=None, t0: float | None = None):
        """Khoét lỗ tròn lớn dần trên ảnh cũ -> màu mới (ảnh giả lập bên dưới) lan ra từ thanh trượt.
        Không đặt được vùng (không phải Windows) -> làm mờ dần như cũ."""
        t0 = time.perf_counter() if t0 is None else t0
        t = (time.perf_counter() - t0) / REVEAL_SECONDS
        k = ease_sine(min(t, 1.0))
        if on_frame:
            on_frame(k)
        if t >= 1:
            overlay.destroy()
            if done:
                done()
            return
        cx, cy, r_max = circle
        if not self._set_region(overlay, (cx, cy, r_max * k)):
            overlay.attributes("-alpha", 1 - k)
        self.root.after(FRAME_MS, self._reveal, overlay, circle, on_frame, done, t0)

    def _fade(self, overlay: tk.Toplevel, seconds: float, on_frame=None, done=None, t0: float | None = None):
        """Làm mờ dần overlay theo thời gian thật rồi hủy; on_frame(k) chạy mỗi khung hình với k = 0..1."""
        t0 = time.perf_counter() if t0 is None else t0
        t = (time.perf_counter() - t0) / seconds
        k = ease_sine(min(t, 1.0))
        if on_frame:
            on_frame(k)
        if t >= 1:
            overlay.destroy()
            if done:
                done()
            return
        overlay.attributes("-alpha", 1 - k)
        self.root.after(FRAME_MS, self._fade, overlay, seconds, on_frame, done, t0)

    def set_titlebar(self, mode: str, k: float = 1.0, from_mode: str | None = None):
        """Tô thanh tiêu đề + viền cửa sổ Windows, k = 0..1 là tiến độ từ from_mode sang mode.
        Không gọi SetWindowPos/ẩn cửa sổ (vẽ lại cả khung = nháy viền)."""
        if not sys.platform.startswith("win"):
            return
        try:
            dwm = ctypes.windll.dwmapi
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())

            def mix(table):
                a, b = table[from_mode or mode], table[mode]
                r, g, bl = (round(p + (q - p) * k) for p, q in zip(a, b))
                return ctypes.c_uint(r | g << 8 | bl << 16)   # COLORREF

            bg, fg = mix(self.TITLEBAR_BG), mix(self.TITLEBAR_FG)
            for attr, val in ((35, bg), (34, bg), (36, fg)):   # CAPTION_COLOR, BORDER_COLOR, TEXT_COLOR
                dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val))
            # Nút thu nhỏ/phóng to/đóng theo sáng tối: đổi khi đã qua nửa chặng
            dark = ctypes.c_int(1 if (mode if k >= 0.5 else (from_mode or mode)) == "dark" else 0)
            for attr in (20, 19):   # DWMWA_USE_IMMERSIVE_DARK_MODE, bản Windows 10 cũ dùng 19
                if dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(dark), ctypes.sizeof(dark)) == 0:
                    break
        except Exception:
            pass   # không đổi được thì thanh tiêu đề giữ màu cũ, phần còn lại vẫn đổi
