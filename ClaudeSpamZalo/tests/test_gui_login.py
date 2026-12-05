"""Logic đăng nhập / hàng đợi trong gui.py, chạy với đối tượng giả (không tạo cửa sổ Tk, không mở trình duyệt)."""
import threading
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
                          sender=None, statuses=[], _login_cancel=threading.Event(), offers=[])
    tab._offer_save = lambda summary: tab.offers.append(summary)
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


def hold_qr(monkeypatch, tab):
    """Giả lập: tab đang giữ cửa sổ quét QR (cổng QR trong zalo_client)."""
    monkeypatch.setattr(gui.zalo_client, "qr_owner", lambda: gui.accounts.profile_dir(tab.account))


def test_login_while_other_qr_open_is_queued_by_gate(no_threads_no_popups, monkeypatch):
    """Bấm Đăng nhập khi A đang mở QR: không popup từ chối nữa - worker chạy, cổng QR trong zalo_client tự xếp
    hàng (cửa sổ B ở ngoài màn hình tới lượt mới hiện) và báo "Chờ cửa sổ quét QR của A"."""
    app = FakeApp()
    a = make_tab(app, "A")
    b = make_tab(app, "B")
    a.login()
    hold_qr(monkeypatch, a)
    b.login()
    assert len(FakeThread.started) == 2 and b.logging_in and b.is_running
    no_threads_no_popups.showinfo.assert_not_called()
    gui.AccountTab._wait_qr(b)
    assert b.statuses[-1] == 'Chờ cửa sổ quét QR của "A" đóng...'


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


def test_unverified_background_check_keeps_saved_session():
    app = FakeApp()
    tab = make_tab(app, "A", zalo_name="Zalo A")
    gui.AccountTab._mark_session_unverified(tab)
    assert tab.account["zalo_name"] == "Zalo A"
    assert tab.statuses[-1] == "Phiên đã lưu — sẽ tự kết nối khi gửi"


# ---------------- ZaloSenderApp._login_next ----------------
def test_login_next_starts_even_while_qr_open(monkeypatch):
    """Hàng đợi không tự chờ nữa: tab kế tiếp bắt đầu ngay, cổng QR giữ cửa sổ của nó ngoài màn hình tới lượt."""
    app = FakeApp()
    hold_qr(monkeypatch, make_tab(app, "A", running=True))   # A mở QR khi bấm Gửi
    b = make_tab(app, "B")
    queue = [b]
    app._login_next(queue)
    assert app.scheduled == [] and queue == [] and b.logging_in
    assert len(FakeThread.started) == 1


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
        running = [t for t in tabs if t.logging_in]
        assert len(running) == 1   # luôn chỉ 1 tài khoản đăng nhập mỗi lúc
        cur = running[0]
        order.append(cur.name)
        cur.account["zalo_name"] = "Z" + cur.name
        cur._login_finished()   # xong -> on_done gọi tài khoản kế tiếp
    assert order == ["A", "B", "C"] and not any(t.logging_in for t in tabs)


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


# ---------------- Cửa sổ QR: 1 nguồn duy nhất (zalo_client.qr_owner) ----------------
def test_qr_login_tab_follows_gate_owner(monkeypatch):
    app = FakeApp()
    a, b = make_tab(app, "A"), make_tab(app, "B")
    monkeypatch.setattr(gui.zalo_client, "qr_owner", lambda: None)
    a.logging_in = True   # đang đăng nhập nhưng chưa mở QR (vd: phiên còn hạn) -> không chặn tab khác
    assert app.qr_login_tab() is None
    hold_qr(monkeypatch, b)   # B mở QR khi bấm Gửi
    assert app.qr_login_tab() is b


def test_stop_cancels_login_waiting_for_qr():
    app = FakeApp()
    a = make_tab(app, "A")
    a.login()
    assert not a._login_cancel.is_set()
    gui.AccountTab.stop_sending(a)   # nút Dừng khi đăng nhập đang chờ cửa sổ QR của tab khác
    assert a._login_cancel.is_set()
    a._login_finished()
    a.login()   # lần đăng nhập sau không bị hủy sẵn
    assert not a._login_cancel.is_set()


def test_login_worker_cancelled_status(monkeypatch):
    class Cancelled:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def open_and_login(self, *a, **k):
            raise gui.LoginCancelled()
    monkeypatch.setattr(gui, "ZaloClient", Cancelled)
    app = FakeApp()
    a = make_tab(app, "A")
    a.login()
    gui.AccountTab._login_worker(a, False)
    flush(a)
    assert a.statuses[-1] == "Đã hủy đăng nhập" and not a.is_running and not a.logging_in


def test_send_cancelled_while_waiting_qr_not_reported_as_done(no_threads_no_popups):
    app = FakeApp()
    a = make_tab(app, "A")
    a.sender = SimpleNamespace(run=MagicMock(side_effect=gui.LoginCancelled()))
    gui.AccountTab._worker(a, [0], 5)
    flush(a)
    assert a.statuses[-1] == "Đã dừng (chưa gửi tin nào)"
    assert not any(s.startswith("Hoàn thành") for s in a.statuses)
    no_threads_no_popups.showerror.assert_not_called()
    assert a.offers == []   # chưa gửi tin nào -> không hỏi lưu


# ---------------- Gửi xong: KHÔNG tự ghi Excel, hiện popup hỏi có lưu không ----------------
def test_send_done_offers_save_after_running_off(no_threads_no_popups):
    app = FakeApp()
    a = make_tab(app, "A")
    a.sender = SimpleNamespace(run=MagicMock(return_value=(3, 1)), stopped=False)
    gui.AccountTab._worker(a, [0], 5)
    flush(a)
    assert a.offers == ["Hoàn thành: 3 thành công, 1 thất bại"] and not a.is_running


def test_send_stopped_summary(no_threads_no_popups):
    a = make_tab(FakeApp(), "A")
    a.sender = SimpleNamespace(run=MagicMock(return_value=(1, 0)), stopped=True)
    gui.AccountTab._worker(a, [0], 5)
    flush(a)
    assert a.offers == ["Đã dừng: 1 thành công, 0 thất bại"] and not a.is_running


def test_send_error_still_offers_save(no_threads_no_popups):
    app = FakeApp()
    a = make_tab(app, "A")
    a.sender = SimpleNamespace(run=MagicMock(side_effect=RuntimeError("x")))
    gui.AccountTab._worker(a, [0], 5)
    flush(a)
    assert a.offers == ["Gửi bị dừng do lỗi"]


def _save_tab(tmp_path, unsaved=True):
    store = SimpleNamespace(loaded=True, unsaved=unsaved, path=tmp_path / "ds.xlsx", saved=[])
    store.save = lambda p=None: store.saved.append(p) or True
    tab = SimpleNamespace(store=store, unsaved=unsaved, statuses=[])
    tab._status = lambda text, color="gray": tab.statuses.append(text)
    tab._save_as = lambda: gui.AccountTab._save_as(tab)
    return tab


def test_offer_save_yes_saves_to_chosen_file(monkeypatch, tmp_path, no_threads_no_popups):
    tab = _save_tab(tmp_path)
    no_threads_no_popups.askyesno.return_value = True
    asked = {}
    monkeypatch.setattr(gui.filedialog, "asksaveasfilename",
                        lambda **kw: asked.update(kw) or str(tmp_path / "ds.xlsx"))
    gui.AccountTab._offer_save(tab, "Hoàn thành: 1 thành công, 0 thất bại")
    assert tab.store.saved == [str(tmp_path / "ds.xlsx")] and tab.unsaved is False
    assert asked["initialfile"] == "ds.xlsx"   # mặc định đúng file đang mở


def test_offer_save_no_does_not_write(monkeypatch, tmp_path, no_threads_no_popups):
    tab = _save_tab(tmp_path)
    no_threads_no_popups.askyesno.return_value = False
    monkeypatch.setattr(gui.filedialog, "asksaveasfilename", MagicMock())
    gui.AccountTab._offer_save(tab, "Hoàn thành: 1 thành công, 0 thất bại")
    assert tab.store.saved == [] and tab.unsaved is True
    gui.filedialog.asksaveasfilename.assert_not_called()


def test_offer_save_skipped_when_nothing_changed(tmp_path, no_threads_no_popups):
    tab = _save_tab(tmp_path, unsaved=False)
    gui.AccountTab._offer_save(tab, "x")
    no_threads_no_popups.askyesno.assert_not_called()


def _unsaved_tab(tmp_path, save_ok=True):
    tab = _save_tab(tmp_path)
    tab.name = "A"
    tab._save_as = MagicMock(return_value=save_ok)
    return tab


@pytest.mark.parametrize("answer,save_ok,expected,saved", [
    (None, True, False, False),    # Hủy -> không thoát / không mở file khác
    (False, True, True, False),    # Không lưu -> làm tiếp
    (True, True, True, True),      # Lưu được -> làm tiếp
    (True, False, False, True),    # Bấm Hủy ở hộp thoại Lưu / lưu lỗi -> dừng lại, không mất kết quả
])
def test_confirm_unsaved(tmp_path, no_threads_no_popups, answer, save_ok, expected, saved):
    tab = _unsaved_tab(tmp_path, save_ok)
    no_threads_no_popups.askyesnocancel.return_value = answer
    assert gui.AccountTab.confirm_unsaved(tab, "thoát") is expected
    assert tab._save_as.called is saved


def test_confirm_unsaved_skips_when_saved(tmp_path, no_threads_no_popups):
    tab = _unsaved_tab(tmp_path)
    tab.unsaved = False
    assert gui.AccountTab.confirm_unsaved(tab, "thoát") is True
    no_threads_no_popups.askyesnocancel.assert_not_called()


def test_close_asks_to_save_unsaved_tabs(tmp_path, no_threads_no_popups):
    tab = _unsaved_tab(tmp_path)
    tab.is_running, tab.sender = False, None
    tab.confirm_unsaved = lambda action, can_cancel=True: gui.AccountTab.confirm_unsaved(tab, action, can_cancel)
    app = SimpleNamespace(tabs={"A": tab}, destroy=MagicMock())
    app.confirm_all_unsaved = lambda action, can_cancel=True: gui.ZaloSenderApp.confirm_all_unsaved(app, action, can_cancel)
    no_threads_no_popups.askyesnocancel.return_value = None
    gui.ZaloSenderApp._on_close(app)
    app.destroy.assert_not_called()              # Hủy -> không thoát
    no_threads_no_popups.askyesnocancel.return_value = False
    gui.ZaloSenderApp._on_close(app)
    app.destroy.assert_called_once()


def test_import_asks_before_replacing_unsaved(monkeypatch, tmp_path, no_threads_no_popups):
    tab = _unsaved_tab(tmp_path)
    tab.confirm_unsaved = MagicMock(return_value=False)
    opened = MagicMock()
    monkeypatch.setattr(gui.filedialog, "askopenfilename", opened)
    gui.AccountTab.import_excel(tab)
    tab.confirm_unsaved.assert_called_once()
    opened.assert_not_called()


def test_assigning_messages_is_not_unsaved(no_threads_no_popups):
    tab = SimpleNamespace(store=SimpleNamespace(set_message=MagicMock()), tree=MagicMock(), unsaved=False,
                          statuses=[])
    tab._status = lambda text, color="gray": tab.statuses.append(text)
    gui.AccountTab._save_messages(tab, [0, 1], "Chào")
    assert tab.unsaved is False   # nội dung không ghi vào file -> không hỏi lưu


def test_sender_does_not_write_excel_per_message():
    import sender
    store = SimpleNamespace(set_status=MagicMock(), save=MagicMock())
    bs = SimpleNamespace(store=store, on_status=None)
    sender.BatchSender._set(bs, 0, "ok")
    store.save.assert_not_called()
