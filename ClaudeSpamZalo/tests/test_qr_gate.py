"""Cả chương trình chỉ 1 cửa sổ quét QR mỗi lúc - kể cả khi bấm Gửi trên tài khoản chưa đăng nhập.
Cửa sổ trình duyệt mở ngoài màn hình; chỉ đưa ra (_show_window) khi đã đăng nhập hoặc khi giữ cổng QR."""
import threading
import time

import pytest

import zalo_client
from zalo_client import LoginCancelled, ZaloClient


class FakePage:
    """Zalo giả: logged_in = phiên còn hạn; scanned (Event) set = người dùng vừa quét QR xong."""

    url = "https://chat.zalo.me/"

    def __init__(self, logged_in, scanned, works_headless=True, client=None):
        self.logged_in, self.scanned, self.works_headless, self.client = logged_in, scanned, works_headless, client

    def goto(self, url, **k):
        pass

    def wait_for_selector(self, sel, timeout=0):
        ok = self.logged_in and (self.works_headless or not self.client.headless)
        if ok or self.scanned.is_set():
            return
        if self.scanned.wait(timeout / 1000):
            return
        raise zalo_client.PWTimeout("not logged in")


def make_client(logged_in, scanned=None, headless=False, works_headless=True):
    c = ZaloClient("p" + str(id(object())), headless=headless)
    c.launches, c.shown = [], []
    c.page = FakePage(logged_in, scanned or threading.Event(), works_headless, c)
    c._ctx = type("Ctx", (), {"close": lambda self: None})()
    c._launch = lambda h, offscreen=True: c.launches.append(h)   # giữ FakePage khi mở lại
    c._show_window = lambda stop, logged_in: c.shown.append(zalo_client.qr_owner() if not c.headless else "hidden")
    return c


@pytest.fixture(autouse=True)
def free_gate():
    yield
    if zalo_client._QR_GATE.locked():
        zalo_client._release_qr_gate()


def wait_until(cond, timeout=20):
    end = time.monotonic() + timeout
    while not cond():
        assert time.monotonic() < end, "hết thời gian chờ"
        time.sleep(0.05)


def run(fn, *args, **kwargs):
    out = {}

    def target():
        try:
            fn(*args, **kwargs)
        except BaseException as e:   # noqa: BLE001 - test đọc lại
            out["error"] = e
    t = threading.Thread(target=target, daemon=True)
    t.start()
    return t, out


def test_second_qr_waits_until_first_done():
    scan_a, scan_b = threading.Event(), threading.Event()
    events = []
    a = make_client(False, scan_a)
    b = make_client(False, scan_b)
    ta, _ = run(a.open_and_login, lambda: events.append("A qr"))
    wait_until(lambda: events == ["A qr"])   # A: 8 giây kiểm tra rồi tới cửa sổ QR
    tb, _ = run(b.open_and_login, lambda: events.append("B qr"), lambda: events.append("B wait"))
    wait_until(lambda: "B wait" in events)
    time.sleep(1)
    assert events == ["A qr", "B wait"]
    assert b.shown == []   # cửa sổ B vẫn ở ngoài màn hình (không thấy QR thứ 2)
    assert a.shown == [a.profile_dir] and zalo_client.qr_owner() == a.profile_dir
    scan_a.set()
    ta.join(5)
    wait_until(lambda: "B qr" in events)
    assert events == ["A qr", "B wait", "B qr"] and b.shown == [b.profile_dir]
    scan_b.set()
    tb.join(5)
    assert not zalo_client._QR_GATE.locked() and zalo_client.qr_owner() is None


@pytest.mark.parametrize("headless", [False, True])
def test_logged_in_never_waits_for_gate(headless):
    zalo_client._QR_GATE.acquire()   # tài khoản khác đang hiện QR
    c = make_client(True, headless=headless)
    c.open_and_login(on_wait_qr=lambda: pytest.fail("không được chờ cổng QR"))
    assert c.launches == []   # chỉ mở trình duyệt 1 lần
    assert c.shown == (["hidden"] if headless else [None])   # có cửa sổ thì đưa ra luôn, không phải cửa sổ QR


def test_session_ok_but_zalo_not_headless_does_not_wait():
    zalo_client._QR_GATE.acquire()
    c = make_client(True, headless=True, works_headless=False)
    c.open_and_login(on_wait_qr=lambda: pytest.fail("không được chờ cổng QR"))
    assert c.launches == [False] and c.headless is False and c.shown == [None]


def test_expired_headless_opens_qr_window_with_gate():
    scan = threading.Event()
    c = make_client(False, scan, headless=True)
    seen = []
    t, out = run(c.open_and_login, lambda: seen.append(zalo_client.qr_owner()))
    wait_until(lambda: seen, timeout=60)   # 30 giây kiểm tra ẩn + 15 giây có cửa sổ rồi mới tới QR
    scan.set()
    t.join(10)
    assert "error" not in out and seen == [c.profile_dir] and c.shown == [c.profile_dir]
    assert zalo_client.qr_owner() is None


def test_stop_while_waiting_for_gate():
    zalo_client._QR_GATE.acquire()
    stop = threading.Event()
    threading.Timer(9, stop.set).start()
    c = make_client(False)
    with pytest.raises(LoginCancelled):
        c.open_and_login(should_stop=stop.is_set)
    assert c.shown == []


def test_stop_while_scanning_own_qr_releases_gate():
    stop = threading.Event()
    c = make_client(False)
    t, out = run(c.open_and_login, should_stop=stop.is_set)
    wait_until(lambda: zalo_client.qr_owner() == c.profile_dir)
    stop.set()
    t.join(5)
    assert isinstance(out.get("error"), LoginCancelled)
    assert not zalo_client._QR_GATE.locked() and zalo_client.qr_owner() is None


def test_stop_during_session_check():
    stop = threading.Event()
    c = make_client(False, headless=True)
    t, out = run(c.open_and_login, should_stop=stop.is_set)
    time.sleep(1.5)
    stop.set()   # đang kiểm tra phiên 30 giây
    t.join(5)
    assert not t.is_alive() and isinstance(out.get("error"), LoginCancelled)
    assert c.shown == [] and not zalo_client._QR_GATE.locked()


def test_stop_pressed_before_turn_never_shows_qr():
    stop = threading.Event()
    stop.set()
    c = make_client(False)
    with pytest.raises(LoginCancelled):
        c.open_and_login(should_stop=stop.is_set)
    assert c.shown == [] and not zalo_client._QR_GATE.locked()


def test_qr_timeout_raises_and_releases(monkeypatch):
    monkeypatch.setattr(zalo_client.cfg, "LOGIN_TIMEOUT_MS", 3_000)
    c = make_client(False)
    with pytest.raises(TimeoutError):
        c.open_and_login()
    assert not zalo_client._QR_GATE.locked() and zalo_client.qr_owner() is None


def test_show_window_fallback_reopens_and_waits_for_zalo():
    """CDP lỗi: mở lại trình duyệt có cửa sổ bình thường, vào lại Zalo và (đã đăng nhập) chờ vào xong."""
    c = make_client(True)
    del c._show_window   # dùng hàm thật
    calls = []
    c._ctx = type("Ctx", (), {"close": lambda self: calls.append("close"),
                              "new_cdp_session": lambda self, page: (_ for _ in ()).throw(RuntimeError("no cdp"))})()
    c._launch = lambda h, offscreen=True: calls.append(("launch", h, offscreen))
    assert c._show_window(lambda: False, logged_in=True) is True
    assert calls == ["close", ("launch", False, False)]


def test_waited_turn_reloads_qr_but_immediate_turn_does_not():
    gotos = []
    scan = threading.Event()
    c = make_client(False, scan)
    c.page.goto = lambda url, **k: gotos.append(url)
    t, _ = run(c.open_and_login, lambda: scan.set())
    t.join(30)
    assert len(gotos) == 1   # tới lượt ngay: không tải lại trang QR
