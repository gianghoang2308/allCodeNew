"""Đổi giao diện sáng/tối mượt cho tool SMS (Qt/PySide6 + qtshadcn).
Cùng kiểu với tool Zalo/Email (theme_fx.py bên đó dùng customtkinter):

- ThemeSwitch: thanh trượt, núm tròn trượt từ mặt trăng (tối, trái) sang mặt trời (sáng, phải).
- ThemeTransition: bấm là đổi màu NGAY, không nháy, không mất chữ:
  1. Vẽ giao diện hiện tại ra ảnh (widget.grab(), trong chương trình, không chụp màn hình).
  2. Phủ ảnh đó lên trên, đổi theme bên dưới, vẽ giao diện mới ra ảnh (chưa hiện lên màn hình).
  3. Giao diện mới LAN TRÒN từ thanh trượt ra cả cửa sổ + núm trượt + thanh tiêu đề đổi dần.
     Không làm mờ chéo: ảnh sáng và ảnh tối trộn 50/50 thì chữ và nền cùng xám -> mất hết chữ giữa chừng.
"""
import ctypes
import json
import math
import sys

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QWidget

THEME_ICONS = {"light": "☀", "dark": "☾"}   # mặt trời = sáng, mặt trăng = tối
SLIDE_MS = 600      # núm trượt
REVEAL_MS = 900     # giao diện mới lan tròn ra cả cửa sổ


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
        pass   # không lưu được thì lần sau về mặc định, không ảnh hưởng gửi tin


class ThemeSwitch(QWidget):
    """Thanh trượt chọn giao diện. on_toggle(target_mode) được gọi khi bấm."""
    TRACK = {"dark": QColor("#0f172a"), "light": QColor("#fcd34d")}
    ICON_ON_TRACK = {"dark": QColor("#fcd34d"), "light": QColor("#78350f")}   # biểu tượng mờ ở đầu bên kia
    ICON_ON_KNOB = {"dark": QColor("#1e293b"), "light": QColor("#d97706")}

    def __init__(self, mode: str, on_toggle, parent=None):
        super().__init__(parent)
        self.setFixedSize(62, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Đổi giao diện sáng / tối")
        self.mode, self.on_toggle = mode, on_toggle
        self.locked = False   # khóa trong lúc đang chuyển màu, tránh bấm chồng
        self.pos_t = 0.0 if mode == "dark" else 1.0   # 0 = trái (tối), 1 = phải (sáng)
        self.anim = QVariantAnimation(self, duration=SLIDE_MS, easingCurve=QEasingCurve.Type.InOutCubic)
        self.anim.valueChanged.connect(self._on_anim)

    def _on_anim(self, value):
        self.pos_t = float(value)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not self.locked \
                and self.anim.state() != QVariantAnimation.State.Running:
            self.on_toggle("light" if self.mode == "dark" else "dark")

    def slide(self, target: str):
        self.anim.stop()
        self.anim.setStartValue(self.pos_t)
        self.anim.setEndValue(1.0 if target == "light" else 0.0)
        self.mode = target
        self.anim.start()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h, pad = self.width(), self.height(), 3
        shown = "light" if self.pos_t > 0.5 else "dark"   # đổi màu rãnh/biểu tượng khi núm qua nửa đường
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self.TRACK[shown])
        p.drawRoundedRect(QRectF(0, 0, w, h), h / 2, h / 2)
        d = h - 2 * pad
        font = QFont("Segoe UI Symbol")
        font.setPixelSize(13)
        p.setFont(font)
        p.setPen(self.ICON_ON_TRACK[shown])
        p.drawText(QRectF(pad, pad, d, d), Qt.AlignmentFlag.AlignCenter, THEME_ICONS["dark"])
        p.drawText(QRectF(w - pad - d, pad, d, d), Qt.AlignmentFlag.AlignCenter, THEME_ICONS["light"])
        x = pad + (w - 2 * pad - d) * self.pos_t
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(x, pad, d, d))
        p.setPen(self.ICON_ON_KNOB[shown])
        p.drawText(QRectF(x, pad, d, d), Qt.AlignmentFlag.AlignCenter, THEME_ICONS[shown])


class RevealOverlay(QWidget):
    """Phủ khít root: vẽ ảnh cũ, rồi ảnh mới bên trong vòng tròn bán kính radius quanh center."""

    def __init__(self, root: QWidget, old: QPixmap):
        super().__init__(root)
        self.old, self.new, self.center, self.radius = old, None, QPointF(), 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)   # không chặn chuột
        self.setGeometry(root.rect())

    def paintEvent(self, event):
        p = QPainter(self)
        p.drawPixmap(0, 0, self.old)
        if self.new is not None and self.radius > 0:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)   # mép vòng tròn mịn
            path = QPainterPath()
            path.addEllipse(self.center, self.radius, self.radius)
            p.setClipPath(path)
            p.drawPixmap(0, 0, self.new)


class ThemeTransition:
    """window: QMainWindow; root: widget phủ hiệu ứng (thường centralWidget); apply(mode): đổi theme thật
    (setThemeMode + tô lại phần tự vẽ màu)."""
    TEXT = {"dark": (255, 255, 255), "light": (0, 0, 0)}

    def __init__(self, window, root: QWidget, switch: ThemeSwitch, settings_path, apply):
        self.window, self.root, self.switch, self.settings_path, self.apply = window, root, switch, settings_path, apply
        self.overlay = None
        self.anim = None

    def set_theme(self, mode: str):
        sw = self.switch
        sw.locked = True
        save_theme(self.settings_path, mode)
        old_mode = "light" if mode == "dark" else "dark"
        old = self.root.grab()
        overlay = RevealOverlay(self.root, old)
        overlay.show()
        overlay.raise_()
        sw.raise_()   # núm trượt nằm trên lớp phủ -> vẫn thấy trượt
        # Đổi theme bên dưới lớp phủ. Màn hình chỉ vẽ lại khi về vòng lặp sự kiện -> không lộ cảnh đang vẽ dở
        self.apply(mode)
        overlay.hide()   # vẽ giao diện mới ra ảnh, không dính lớp phủ
        new = self.root.grab()
        overlay.show()
        overlay.raise_()
        sw.raise_()
        old_bg, new_bg = self._bg(old), self._bg(new)
        center = QPointF(sw.mapTo(self.root, sw.rect().center()))
        r_max = max(math.hypot(center.x() - x, center.y() - y)
                    for x in (0, self.root.width()) for y in (0, self.root.height())) + 2
        overlay.new, overlay.center = new, center
        sw.slide(mode)

        anim = QVariantAnimation(self.root, startValue=0.0, endValue=1.0, duration=REVEAL_MS,
                                 easingCurve=QEasingCurve.Type.InOutSine)

        def frame(k):
            k = float(k)
            overlay.radius = r_max * k
            overlay.update()
            self.set_titlebar(self._mix(old_bg, new_bg, k), self._mix(self.TEXT[old_mode], self.TEXT[mode], k),
                              dark=(mode if k >= 0.5 else old_mode) == "dark")

        def finished():
            overlay.deleteLater()
            self.overlay = self.anim = None
            sw.locked = False

        anim.valueChanged.connect(frame)
        anim.finished.connect(finished)
        self.overlay, self.anim = overlay, anim   # giữ tham chiếu
        anim.start()

    def init_titlebar(self, mode: str):
        """Tô thanh tiêu đề theo màu nền giao diện lúc mở tool."""
        try:
            bg = self._bg(self.root.grab())
        except Exception:
            bg = (36, 36, 36) if mode == "dark" else (235, 235, 235)
        self.set_titlebar(bg, self.TEXT[mode], dark=mode == "dark")

    @staticmethod
    def _bg(pm: QPixmap):
        c = pm.toImage().pixelColor(2, 2)   # góc trên trái = nền cửa sổ
        return c.red(), c.green(), c.blue()

    @staticmethod
    def _mix(a, b, k):
        return tuple(round(x + (y - x) * k) for x, y in zip(a, b))

    def set_titlebar(self, bg, fg, dark: bool):
        """Thanh tiêu đề + viền cửa sổ Windows 11 cùng màu nền app (DWM); Windows 10 chỉ đổi sáng/tối."""
        if not sys.platform.startswith("win"):
            return
        try:
            dwm = ctypes.windll.dwmapi
            hwnd = int(self.window.winId())

            def ref(rgb):
                r, g, b = rgb
                return ctypes.c_uint(r | g << 8 | b << 16)   # COLORREF

            for attr, val in ((35, ref(bg)), (34, ref(bg)), (36, ref(fg))):   # CAPTION, BORDER, TEXT
                dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val))
            v = ctypes.c_int(1 if dark else 0)
            for attr in (20, 19):   # DWMWA_USE_IMMERSIVE_DARK_MODE, bản Windows 10 cũ dùng 19
                if dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v)) == 0:
                    break
        except Exception:
            pass
