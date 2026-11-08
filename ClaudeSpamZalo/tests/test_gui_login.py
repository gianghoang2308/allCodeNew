"""Logic đăng nhập / hàng đợi trong gui.py, chạy với đối tượng giả (không tạo cửa sổ Tk, không mở trình duyệt)."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import gui


class FakeThread:
    started = []

    def __init__(self, target=None, args=(), daemon=None):
        self.target, self.args = target, args

    def start(self):
        FakeThread.started.append(self)


@pytest.fixture(autouse=True)
def no_threads_no_popups(monkeypatch):
    FakeThread.started = []
    monkeypatch.setattr(gui.threading, "Thread", FakeThread)
    mb = MagicMock()
    monkeypatch.setattr(gui, "messagebox", mb)
    return mb


class FakeApp:
    def __init__(self):
        self.tabs = {}
        self.max_accounts = 5
        self.accounts = []
        self.selected = []
        self.scheduled = []

    qr_login_tab = gui.ZaloSenderApp.qr_login_tab
    _login_next = gui.ZaloSenderApp._login_next

    def select(self, tab):
        self.selected.append(tab.name)

    def after(self, ms, fn, *args):
        self.scheduled.append((ms, fn, args))

    def limit_message(self):
        return "limit"

    def refresh_card(self, tab):
        pass


def make_tab(app, name, zalo_name=None, running=False, logging_in=False):
    acc = {"name": name, "profile": f"zalo_profiles/{name}"}
    if zalo_name:
        acc["zalo_name"] = zalo_name
    tab = SimpleNamespace(app=app, account=acc, name=name, is_running=running, logging_in=logging_in,
                          sender=None, statuses=[])
    tab.over_limit = lambda: app.accounts.index(acc) >= app.max_accounts
    tab._status = lambda text, color="gray": tab.statuses.append(text)

    def set_running(r):
        tab.is_running = r
    tab._set_running = set_running
    tab._login_worker = lambda check_only: None
    tab.pending = []
    tab.after = lambda ms, fn, *args: tab.pending.append((fn, args))   # chạy sau, như Tk mainloop
    tab.login = lambda on_done=None: gui.AccountTab.login(tab, on_done)
    tab.check_login = lambda on_done=None: gui.AccountTab.check_login(tab, on_done)
    tab._login_finished = lambda: gui.AccountTab._login_finished(tab)
    app.accounts.append(acc)
    app.tabs[name] = tab
    return tab


def flush(tab):
    """Chạy các callback after() SAU khi worker đã thoát khối except (đúng như Tk)."""
    while tab.pending:
        fn, args = tab.pending.pop(0)
        fn(*args)


# ---------------- AccountTab.login / check_login ----------------
def test_login_starts_worker_and_sets_flag():
    app = FakeApp()
    a = make_tab(app, "A")
    a.login()
    assert a.logging_in and a.is_running
    assert len(FakeThread.started) == 1 and FakeThread.started[0].args == (False,)


def test_login_blocked_while_running_calls_on_done():
    app = FakeApp()
    a = make_tab(app, "A", running=True)
    done = MagicMock()
    a.login(on_done=done)
    done.assert_called_once()
    assert FakeThread.started == [] and not a.logging_in


def test_only_one_qr_window(no_threads_no_popups):
    app = FakeApp()
    a = make_tab(app, "A")
    b = make_tab(app, "B")
    a.login()
    b.login()   # bấm tay khi A đang mở QR -> báo, không mở cửa sổ thứ 2
    assert len(FakeThread.started) == 1 and not b.logging_in and not b.is_running
    no_threads_no_popups.showinfo.assert_called_once()
    assert "A" in no_threads_no_popups.showinfo.call_args[0][1]


def test_login_over_limit():
    app = FakeApp()
    app.max_accounts = 1
    make_tab(app, "A")
    b = make_tab(app, "B")
    done = MagicMock()
    b.login(on_done=done)
    done.assert_called_once()
    assert FakeThread.started == [] and not b.logging_in


def test_check_login_running_calls_on_done_and_does_not_set_logging_in():
    app = FakeApp()
    a = make_tab(app, "A", running=True)
    done = MagicMock()
    a.check_login(on_done=done)
    done.assert_called_once()
    b = make_tab(app, "B")
    b.check_login()
    assert b.is_running and not b.logging_in and FakeThread.started[0].args == (True,)


def test_login_finished_resets_and_calls_callback_once():
    app = FakeApp()
    a = make_tab(app, "A")
    done = MagicMock()
    a.login(on_done=done)
    a._login_finished()
    assert not a.logging_in and not a.is_running
    done.assert_called_once()
    a._login_finished()
    done.assert_called_once()


# ---------------- ZaloSenderApp._login_next ----------------
def test_login_next_waits_while_qr_open():
    app = FakeApp()
    make_tab(app, "A", logging_in=True)
    b = make_tab(app, "B")
    queue = [b]
    app._login_next(queue)
    assert app.scheduled and app.scheduled[0][0] == 1000 and queue == [b]
    assert FakeThread.started == []


def test_login_next_skips_logged_in_removed_running():
    app = FakeApp()
    a = make_tab(app, "A", zalo_name="Đã đăng nhập bằng nút riêng")
    b = make_tab(app, "B", running=True)
    removed = make_tab(app, "R")
    del app.tabs["R"]
    c = make_tab(app, "C")
    queue = [a, b, removed, c]
    app._login_next(queue)
    assert app.selected == ["C"] and c.logging_in and queue == []


def test_login_all_chain_runs_sequentially():
    app = FakeApp()
    tabs = [make_tab(app, n) for n in "ABC"]
    queue = list(tabs)
    app._login_next(queue)
    order = []
    for _ in range(3):
        cur = app.qr_login_tab()
        assert cur is not None
        assert sum(t.logging_in for t in tabs) == 1   # luôn chỉ 1 cửa sổ QR
        order.append(cur.name)
        cur.account["zalo_name"] = "Z" + cur.name
        cur._login_finished()   # xong -> on_done gọi tài khoản kế tiếp
    assert order == ["A", "B", "C"] and app.qr_login_tab() is None


def test_login_all_chain_continues_after_failure():
    app = FakeApp()
    a, b = make_tab(app, "A"), make_tab(app, "B")
    app._login_next([a, b])
    a._login_finished()   # đăng nhập thất bại (không có zalo_name)
    assert b.logging_in


# ---------------- _login_worker: lỗi phải hiện popup (trước đây lambda dùng e đã bị xóa -> NameError) ----------------
def test_login_worker_error_shows_popup(monkeypatch, no_threads_no_popups):
    class Boom:
        def __init__(self, *a, **k):
            raise RuntimeError("không mở được trình duyệt")
    monkeypatch.setattr(gui, "ZaloClient", Boom)
    app = FakeApp()
    a = make_tab(app, "A")
    a.login()
    gui.AccountTab._login_worker(a, False)
    flush(a)
    no_threads_no_popups.showerror.assert_called_once()
    assert "không mở được trình duyệt" in no_threads_no_popups.showerror.call_args[0][1]
    assert a.statuses[-1] == "Đăng nhập thất bại"
    assert not a.logging_in and not a.is_running


def test_send_worker_error_shows_popup(no_threads_no_popups):
    app = FakeApp()
    a = make_tab(app, "A")
    a.sender = SimpleNamespace(run=MagicMock(side_effect=RuntimeError("mất kết nối")))
    gui.AccountTab._worker(a, [0], 5)
    flush(a)
    no_threads_no_popups.showerror.assert_called_once()
    assert "mất kết nối" in no_threads_no_popups.showerror.call_args[0][1]
    assert a.statuses[-1] == "Lỗi kết nối" and not a.is_running


# ---------------- AccountCard.refresh: nút Đăng nhập trên thẻ ----------------
@pytest.mark.parametrize("zalo,running,shown", [(None, False, True), ("Z", False, False), (None, True, False)])
def test_card_login_button_visibility(zalo, running, shown):
    app = FakeApp()
    tab = make_tab(app, "A", zalo_name=zalo, running=running)
    tab.state_text, tab.state_color = "Đang mở Zalo...", "y"
    card = SimpleNamespace(tab=tab, _set_avatar=lambda: None, lbl_title=MagicMock(), lbl_zalo=MagicMock(),
                           lbl_state=MagicMock(), btn_login=MagicMock(), configure=MagicMock())
    gui.AccountCard.refresh(card)
    assert card.btn_login.grid.called is shown
    assert card.btn_login.grid_remove.called is (not shown)


# ---------------- Nút Đăng xuất trên thanh tab: chỉ xóa tài khoản đó ----------------
def test_tab_logout_only_this_account(monkeypatch, no_threads_no_popups):
    app = FakeApp()
    a, b = make_tab(app, "A", zalo_name="ZA"), make_tab(app, "B", zalo_name="ZB")
    deleted = []
    monkeypatch.setattr(gui.accounts, "delete_profile", lambda acc: (deleted.append(acc["name"]), acc.pop("zalo_name")))
    monkeypatch.setattr(gui.accounts, "save", lambda accs: None)
    no_threads_no_popups.askyesno.return_value = True
    gui.AccountTab.logout(a)
    assert deleted == ["A"]
    assert "zalo_name" not in a.account and b.account["zalo_name"] == "ZB"
    assert a.statuses[-1] == "Đã đăng xuất"


def test_logout_blocked_while_running(monkeypatch, no_threads_no_popups):
    app = FakeApp()
    tab = make_tab(app, "A", zalo_name="Z", running=True)
    deleted = []
    monkeypatch.setattr(gui.accounts, "delete_profile", lambda acc: deleted.append(acc))
    gui.AccountTab.logout(tab)
    assert not deleted and no_threads_no_popups.showwarning.called
    assert not no_threads_no_popups.askyesno.called


def test_card_login_button_selects_and_logs_in():
    app = FakeApp()
    tab = make_tab(app, "A")
    gui.AccountCard._login(SimpleNamespace(tab=tab))
    assert app.selected == ["A"] and tab.logging_in
