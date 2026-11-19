"""Điều khiển Zalo Web bằng Playwright. Chỉ biết về Zalo, không biết Excel/GUI.

Lưu ý: Playwright sync API phải dùng trong CÙNG một thread với nơi khởi tạo,
nên hãy tạo ZaloClient bên trong thread gửi (BatchSender.run làm đúng việc này).
"""
import logging
import random
import threading
import time

from playwright.sync_api import TimeoutError as PWTimeout
from playwright.sync_api import sync_playwright

import config as cfg

log = logging.getLogger(__name__)


class ContactNotFound(Exception):
    pass


class LoginCancelled(Exception):
    """Bấm Dừng trong lúc chờ cửa sổ quét QR của tài khoản khác đóng lại."""


class PartialSend(Exception):
    """Khách đã nhận phần đầu tin, phần sau không gửi được: KHÔNG gửi lại cả tin (khách nhận trùng đoạn đầu)."""


def _letters(s: str) -> str:
    """Chỉ giữ chữ + số (bỏ khoảng trắng, nbsp, dấu câu, emoji) để so nội dung ô soạn với tin cần gửi:
    Zalo đổi khoảng trắng thành nbsp, ':)' thành ảnh emoji... nên so nguyên chuỗi dễ báo sai."""
    return "".join(ch for ch in s.lower() if ch.isalnum())


def _marks(text: str) -> tuple[str, str]:
    """(đầu, cuối) tin: 20 chữ/số đầu và cuối, dùng để biết tin đã vào ô soạn đủ / đã rời ô soạn."""
    t = _letters(text)
    return t[:20], t[-20:]


# Cả chương trình chỉ 1 cửa sổ quét QR mỗi lúc (nhiều cửa sổ QR cùng lúc dễ quét nhầm điện thoại).
# Trình duyệt có cửa sổ luôn mở NGOÀI màn hình; đã đăng nhập thì đưa cửa sổ ra ngay (không chờ ai), cần quét QR
# thì phải giữ cổng này mới được đưa cửa sổ ra. qr_owner() = tài khoản đang hiện cửa sổ QR (GUI đọc để báo/chặn).
_QR_GATE = threading.Lock()
_qr_owner: str | None = None
# Đã thử thật 10/11/2026 với Chrome và Edge trên Windows 11: cửa sổ ở (-26214,-26214), trạng thái "normal" (không bị
# coi là thu nhỏ), Browser.setWindowBounds đưa ra (60,40) được.
_OFFSCREEN = "--window-position=-32000,-32000"


def qr_owner() -> str | None:
    """Profile của tài khoản đang hiện cửa sổ quét QR; None nếu không có."""
    return _qr_owner


def _acquire_qr_gate(owner: str, on_wait_qr, should_stop) -> bool:
    """Chờ tới lượt hiện cửa sổ QR; trả về True nếu đã phải chờ. Bấm Dừng -> raise LoginCancelled."""
    global _qr_owner
    if should_stop():
        raise LoginCancelled()
    waited = False
    if not _QR_GATE.acquire(blocking=False):
        waited = True
        log.info("Đang có cửa sổ quét QR của tài khoản khác, chờ...")
        if on_wait_qr:
            on_wait_qr()
        while not _QR_GATE.acquire(timeout=0.5):
            if should_stop():
                raise LoginCancelled()
    if should_stop():   # bấm Dừng đúng lúc vừa tới lượt
        _QR_GATE.release()
        raise LoginCancelled()
    _qr_owner = owner
    return waited


def _release_qr_gate() -> None:
    global _qr_owner
    _qr_owner = None
    _QR_GATE.release()


class ZaloClient:
    def __init__(self, profile_dir: str = cfg.PROFILE_DIR, headless: bool = False):
        self.profile_dir = profile_dir
        self.headless = headless
        self._pw = None
        self._ctx = None
        self.page = None

    # ---------- vòng đời ----------
    def __enter__(self):
        self._pw = sync_playwright().start()
        self._launch(self.headless)
        return self

    def _launch(self, headless: bool, offscreen: bool = True) -> None:
        self._ctx = self._pw.chromium.launch_persistent_context(
            user_data_dir=self.profile_dir,
            headless=headless,
            channel=cfg.BROWSER_CHANNEL,
            viewport={"width": 1280, "height": 800},
            # có cửa sổ: mở ngoài màn hình, chỉ đưa ra khi đã đăng nhập hoặc tới lượt quét QR (xem _show_window)
            args=["--disable-blink-features=AutomationControlled"] + ([_OFFSCREEN] if offscreen and not headless else []),
        )
        self.page = self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page()

    def __exit__(self, *exc):
        try:
            if self._ctx:
                self._ctx.close()
        finally:
            if self._pw:
                self._pw.stop()

    def open_and_login(self, on_login_needed=None, on_wait_qr=None, should_stop=None) -> None:
        """Vào Zalo; chưa đăng nhập thì hiện cửa sổ quét QR (khi tới lượt) và chờ quét xong.
        on_wait_qr(): gọi khi phải chờ cửa sổ QR của tài khoản khác. should_stop() -> True: hủy ở bất kỳ bước nào
        (raise LoginCancelled). Tài khoản còn phiên đăng nhập không bao giờ phải chờ cổng QR."""
        stop = should_stop or (lambda: False)
        self._goto_zalo()
        if self._wait_logged_in(30_000 if self.headless else 8_000, stop):
            self._show_window(stop, logged_in=True)
            return
        if self.headless:
            # Chạy ẩn thì không quét QR được. Mở lại có cửa sổ (ngoài màn hình) cùng profile: vào được ngay thì
            # phiên vẫn còn, chỉ là Zalo không chạy được ở chế độ ẩn -> tiếp tục với cửa sổ.
            log.info("Chạy ẩn không vào được Zalo, mở lại trình duyệt có cửa sổ...")
            self._relaunch(headless=False)
            self._goto_zalo()
            if self._wait_logged_in(15_000, stop):
                log.warning("Phiên còn hạn nhưng Zalo không chạy ở chế độ ẩn, tiếp tục với cửa sổ")
                self._show_window(stop, logged_in=True)
                return
        # Cần quét QR: cửa sổ vẫn ở ngoài màn hình cho tới khi tới lượt
        waited = _acquire_qr_gate(self.profile_dir, on_wait_qr, stop)
        try:
            reopened = self._show_window(stop, logged_in=False)
            if waited and not reopened:
                self._goto_zalo()   # QR mới: QR cũ có thể đã hết hạn trong lúc chờ lượt
            if self._wait_logged_in(3_000, stop):   # vừa đăng nhập ở chỗ khác trong lúc chờ
                return
            log.info("Chưa đăng nhập, chờ quét QR...")
            if on_login_needed:
                on_login_needed()
            if not self._wait_logged_in(cfg.LOGIN_TIMEOUT_MS, stop):
                raise TimeoutError("Hết thời gian chờ quét QR")
        finally:
            _release_qr_gate()

    def _goto_zalo(self) -> None:
        """Mở trang Zalo; chỉ chờ tới lúc trang bắt đầu tải (phần chờ đăng nhập dùng _wait_logged_in để Dừng được)."""
        self.page.goto(cfg.ZALO_URL, wait_until="commit", timeout=60_000)

    def _wait_logged_in(self, timeout_ms: int, stop) -> bool:
        """Chờ vào được Zalo tối đa timeout_ms; chờ từng giây để nút Dừng có tác dụng (raise LoginCancelled)."""
        deadline = time.monotonic() + timeout_ms / 1000
        while True:
            if stop():
                raise LoginCancelled()
            left = deadline - time.monotonic()
            if left <= 0:
                return False
            try:
                self.page.wait_for_selector(cfg.SEL_SEARCH_INPUT, timeout=max(1, min(1000, int(left * 1000))))
                return True
            except PWTimeout:
                pass

    def _relaunch(self, headless: bool) -> None:
        self._ctx.close()
        self._launch(headless)
        self.headless = headless

    def _show_window(self, stop, logged_in: bool) -> bool:
        """Đưa cửa sổ trình duyệt (đang ở ngoài màn hình) ra màn hình; chạy ẩn thì bỏ qua.
        Không đưa ra được -> mở lại trình duyệt có cửa sổ bình thường và vào lại Zalo (đã đăng nhập thì chờ vào
        xong). Trả về True nếu đã phải mở lại."""
        if self.headless:
            return False
        try:
            cdp = self._ctx.new_cdp_session(self.page)
            wid = cdp.send("Browser.getWindowForTarget")["windowId"]
            cdp.send("Browser.setWindowBounds", {"windowId": wid, "bounds": {"left": 60, "top": 40}})
            self.page.bring_to_front()
            return False
        except Exception as e:
            log.warning("Không đưa được cửa sổ ra màn hình (%s), mở lại trình duyệt", e)
        self._ctx.close()
        self._launch(False, offscreen=False)
        self._goto_zalo()
        if logged_in and not self._wait_logged_in(30_000, stop):
            raise RuntimeError("Mở lại trình duyệt nhưng không vào được Zalo")
        return True

    def open_zalo(self, timeout_ms: int = 30_000) -> bool:
        """Mở Zalo Web, trả về True nếu đã đăng nhập sẵn."""
        self.page.goto(cfg.ZALO_URL, timeout=60_000)
        try:
            self.page.wait_for_selector(cfg.SEL_SEARCH_INPUT, timeout=timeout_ms)
            return True
        except PWTimeout:
            return False

    def get_profile(self) -> dict:
        """Tài khoản đang đăng nhập: {"zalo_name", "uid", "avatar": bytes ảnh (nếu có)}. Lỗi thì trả {}."""
        page = self.page
        try:
            nav = page.locator(cfg.SEL_NAV_PROFILE).first
            nav.wait_for(state="attached", timeout=10_000)
            info = {"zalo_name": nav.get_attribute("title") or "",
                    "uid": page.evaluate("localStorage.getItem('sh_zlast_uid')") or ""}
        except Exception as e:
            log.warning("Không đọc được thông tin tài khoản: %s", e)
            return {}
        try:   # chưa đặt ảnh đại diện thì Zalo hiện chữ cái, không có <img>
            src = page.locator(cfg.SEL_NAV_AVATAR).first.get_attribute("src", timeout=3000)
            if src and src.startswith("http"):
                resp = page.request.get(src)
                if resp.ok:
                    info["avatar"] = resp.body()
        except Exception:
            pass
        return info

    # ---------- gửi tin ----------
    def send_message(self, phone: str, message: str) -> bool:
        """Gửi 1 tin. Trả về True nếu người nhận là người lạ (chưa kết bạn).
        Raise ContactNotFound nếu không tìm thấy, lỗi khác thì raise tiếp."""
        try:
            stranger = self._open_chat(phone)
            self._type_and_send(message)
            return stranger
        finally:
            self._clear_search()

    def _open_chat(self, phone: str) -> bool:
        page = self.page
        box = page.locator(cfg.SEL_SEARCH_INPUT).first
        box.click()
        box.fill("")
        box.fill(phone)
        time.sleep(random.uniform(1.6, 2.4))

        # Chỉ bấm vào kết quả chứa đúng SĐT. KHÔNG dùng "kết quả đầu tiên" làm dự phòng:
        # danh sách có thể là hội thoại cũ/được ghim -> gửi nhầm người.
        target = page.get_by_text(phone).first
        try:
            target.wait_for(state="visible", timeout=2500)
        except PWTimeout:
            raise ContactNotFound(phone) from None
        target.click(force=True)

        # Người chưa kết bạn: Zalo hiện popup hồ sơ có nút "Nhắn tin".
        # Lần tìm đầu tiên sau khi mở Zalo popup hiện chậm -> chờ ô soạn tin, chưa có thì thử lại.
        btn = page.get_by_role("button", name=cfg.TEXT_MESSAGE_BUTTON).first
        msg_box = page.locator(cfg.SEL_MESSAGE_BOX).last
        stranger = False
        for wait_ms in (2000, 6000):
            try:
                btn.wait_for(state="visible", timeout=wait_ms)
                btn.click()
                stranger = True
            except PWTimeout:
                pass
            try:
                msg_box.wait_for(state="visible", timeout=wait_ms)
                break
            except PWTimeout:
                continue
        else:
            raise RuntimeError(f"Không mở được khung chat của {phone}")

        time.sleep(random.uniform(1.3, 2.1))
        return stranger

    def _type_and_send(self, message: str) -> None:
        page = self.page
        # Giữ đúng ô soạn tìm được lúc đầu: dán tin dài có thể làm Zalo mở thêm ô nhập khác (chú thích, xem trước
        # link), lúc đó locator(...).last trỏ sang ô khác và kiểm tra nhầm ô.
        box = page.locator(cfg.SEL_MESSAGE_BOX).last.element_handle(timeout=5000)
        box.click()
        self._clear_box()   # bản nháp / phần tin còn kẹt từ lần trước không được nối vào tin này
        text = message.replace("\r\n", "\n")
        head, tail = _marks(text)

        # Dán cả tin 1 lần (sự kiện paste giả, không đụng clipboard của máy). Gõ từng dòng + Shift+Enter
        # làm Zalo đôi khi gửi tin đi giữa chừng ở chỗ dòng trống -> người nhận chỉ thấy đoạn đầu.
        if not self._paste(box, text, head, tail):
            log.info("Không dán được tin, chuyển sang gõ từng dòng")
            box.click()
            self._clear_box()
            # Bỏ dòng trống (chỗ Zalo hay gửi tin đi giữa chừng), các dòng có chữ vẫn xuống dòng như cũ
            lines = [l for l in text.split("\n") if l.strip()]
            for i, line in enumerate(lines):
                page.keyboard.insert_text(line)
                if i < len(lines) - 1:
                    page.keyboard.press("Shift+Enter")   # xuống dòng, không gửi
            if not self._box_has(box, head, tail, wait=2.0):
                self._clear_box()
                raise RuntimeError("Không nhập được tin vào ô soạn Zalo")
        time.sleep(random.uniform(0.5, 0.9))
        page.keyboard.press("Enter")
        self._confirm_sent(head, tail, len(message))

    def _confirm_sent(self, head: str, tail: str, length: int) -> None:
        """Zalo không gửi (vd. tin quá dài) hoặc gửi thiếu (phần sau còn kẹt lại) thì chữ vẫn nằm trong ô soạn
        -> báo lỗi thay vì ghi "Đã gửi". Phần sau còn kẹt thì bấm Enter gửi nốt (khách nhận đủ, thành 2 tin)."""
        if not head and not tail:
            return
        left = self._wait_box_cleared(head, tail)
        if left is None:
            return
        if head and head in left:
            log.warning("Tin vẫn nằm trong ô soạn sau khi bấm Enter (%d ký tự)", length)
            self._clear_box()
            raise RuntimeError(f"Zalo không gửi tin ({length} ký tự) - có thể tin quá dài")
        log.warning("Phần cuối tin còn kẹt trong ô soạn, bấm Enter gửi nốt: %r", left[:200])
        self.page.keyboard.press("Enter")
        if self._wait_box_cleared(head, tail) is None:
            return
        self._clear_box()   # không để phần kẹt bị nối vào tin của khách sau
        raise PartialSend("Đã gửi 1 phần tin, phần sau không gửi được - kiểm tra Zalo trước khi gửi lại")

    def _wait_box_cleared(self, head: str, tail: str) -> str | None:
        """Chờ tin rời ô soạn (~3 giây). None nếu đã rời; còn kẹt thì trả về chữ (đã lọc) đang nằm trong ô."""
        marks = [m for m in (head, tail) if m]
        left = ""
        for _ in range(7):
            time.sleep(0.5)
            try:
                raw = self.page.locator(cfg.SEL_MESSAGE_BOX).last.inner_text(timeout=1000) or ""
            except PWTimeout:
                return None   # ô soạn đã được thay mới sau khi gửi
            left = _letters(raw)
            if not any(m in left for m in marks):
                return None
        return left

    def _clear_box(self) -> None:
        self.page.keyboard.press("Control+A")
        self.page.keyboard.press("Delete")

    @staticmethod
    def _box_has(box, head: str, tail: str, wait: float) -> bool:
        """Ô soạn đã chứa cả đầu lẫn cuối tin chưa (chờ tối đa `wait` giây: tin dài hiện ra chậm)."""
        end = time.monotonic() + wait
        while True:
            try:
                now = _letters(box.inner_text() or "")
                if head in now and tail in now:
                    return True
            except Exception:   # ô soạn đang vẽ lại: thử lại tới hết giờ chờ
                pass
            if time.monotonic() >= end:
                return False
            time.sleep(0.3)

    def _paste(self, box, text: str, head: str, tail: str) -> bool:
        """Dán `text` vào ô soạn bằng sự kiện paste; True nếu cả tin đã nằm trong ô soạn."""
        try:
            box.evaluate(
                """(el, text) => {
                    el.focus();
                    const dt = new DataTransfer();
                    dt.setData('text/plain', text);
                    el.dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true}));
                }""",
                text,
            )
        except Exception as e:   # trình duyệt không hỗ trợ / ô soạn đổi -> quay về cách gõ
            log.info("Dán tin lỗi: %s", e)
            return False
        # Chờ đủ lâu (tin dài hiện chậm) để khỏi xóa đi gõ lại trong khi tin dán vẫn đang hiện ra -> tin bị đôi
        return self._box_has(box, head, tail, wait=3.0)

    def _clear_search(self) -> None:
        try:
            box = self.page.locator(cfg.SEL_SEARCH_INPUT).first
            box.click()
            box.fill("")
        except Exception:
            pass
