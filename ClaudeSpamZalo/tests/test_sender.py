"""BatchSender với ZaloClient giả: không mở trình duyệt, không gửi tin thật."""
import json
import time

import pandas as pd
import pytest

import config as cfg
import sender
from data_store import ContactStore
from zalo_client import ContactNotFound


class FakeClient:
    instances = []

    def __init__(self, profile_dir, headless=True):
        self.profile_dir, self.headless = profile_dir, headless
        self.sent = []
        self.login_called = False
        FakeClient.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def open_and_login(self, on_login_needed=None, on_wait_qr=None, should_stop=None):
        self.login_called = True

    def get_profile(self):
        return {"zalo_name": "Fake", "uid": "1"}

    def send_message(self, phone, message):
        if phone.endswith("404"):
            raise ContactNotFound(phone)
        if phone.endswith("500"):
            raise RuntimeError("boom")
        self.sent.append((phone, message, time.time()))
        return False


@pytest.fixture(autouse=True)
def fake_client(monkeypatch):
    FakeClient.instances = []
    monkeypatch.setattr(sender, "ZaloClient", FakeClient)
    monkeypatch.setattr(cfg, "DELAY_JITTER", 0)


def make_store(tmp_path, phones, statuses=None):
    path = tmp_path / "ds.xlsx"
    data = {"sdt": phones, "hoten": [f"KH{i}" for i in range(len(phones))],
            "noidung": ["Chào {hoten}"] * len(phones)}
    if statuses:
        data["Trạng thái"] = statuses
    pd.DataFrame(data).to_excel(path, index=False)
    s = ContactStore()
    s.load(str(path))
    return s


def test_run_counts_and_statuses(tmp_path):
    store = make_store(tmp_path, ["0900000001", "0900000404", "0900000500", "123", "0900000002"])
    profile = tmp_path / "prof"
    profile.mkdir()
    seen, quota, profiles = [], [], []
    bs = sender.BatchSender(store, on_status=lambda i, s: seen.append((i, s)), profile_dir=str(profile),
                            on_quota=quota.append, on_profile=profiles.append, max_per_hour=100)
    ok, fail = bs.run(store.indices(), delay=0)
    assert (ok, fail) == (2, 3)
    client = FakeClient.instances[0]
    assert client.login_called and profiles == [{"zalo_name": "Fake", "uid": "1"}]
    assert [m for _, m, _ in client.sent] == ["Chào KH0", "Chào KH4"]
    assert store.status(0) == cfg.STATUS_OK and store.status(4) == cfg.STATUS_OK
    assert store.status_text(1).endswith(f"({cfg.STATUS_NOT_FOUND})")
    assert store.status_text(2).endswith(f"({cfg.STATUS_ERROR})")
    assert store.status_text(3).endswith(f"({cfg.STATUS_INVALID})")
    assert quota == [0, 1, 2]
    hist = json.loads((profile / cfg.SEND_HISTORY_FILE).read_text())
    assert len(hist) == 2
    # KHÔNG tự ghi file Excel (gửi xong GUI hỏi người dùng có lưu không)
    s2 = ContactStore()
    s2.load(str(store.path))
    assert s2.status(0) != cfg.STATUS_OK


def test_skip_done_and_limit(tmp_path):
    store = make_store(tmp_path, ["0900000001", "0900000002", "0900000003"],
                       statuses=["Đã gửi", "", ""])
    bs = sender.BatchSender(store, profile_dir=str(tmp_path), max_per_hour=100)
    ok, fail = bs.run(store.indices(), delay=0, skip_done=True, limit=1)
    assert (ok, fail) == (1, 0)
    assert [p for p, _, _ in FakeClient.instances[0].sent] == ["0900000002"]


def test_rate_limit_waits_for_window(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "RATE_WINDOW", 1.2)
    store = make_store(tmp_path, ["0900000001", "0900000002", "0900000003"])
    waits = []
    bs = sender.BatchSender(store, profile_dir=str(tmp_path), max_per_hour=2,
                            on_wait=lambda secs, remaining: waits.append((secs, remaining)))
    t0 = time.time()
    ok, fail = bs.run(store.indices(), delay=0)
    assert (ok, fail) == (3, 0)
    sent = [t for _, _, t in FakeClient.instances[0].sent]
    assert sent[2] - sent[0] >= 1.2 - 0.05   # tin thứ 3 chỉ gửi khi tin 1 ra khỏi khung 1 "giờ"
    assert waits and all(r == 1 for _, r in waits) and all(0 < s <= 1.2 for s, _ in waits)
    assert time.time() - t0 < 5


def test_existing_history_counts(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "RATE_WINDOW", 1.0)
    now = time.time()
    (tmp_path / cfg.SEND_HISTORY_FILE).write_text(json.dumps([now - 5, now - 0.2, "bad"]))
    assert sender.load_history(str(tmp_path)) == [now - 0.2]   # tin cũ/rác bị bỏ
    store = make_store(tmp_path, ["0900000001"])
    waits = []
    bs = sender.BatchSender(store, profile_dir=str(tmp_path), max_per_hour=1,
                            on_wait=lambda s, r: waits.append(s))
    assert bs.run(store.indices(), delay=0) == (1, 0)
    assert waits   # đã đủ 1 tin trong khung -> phải chờ trước khi gửi


def test_stop_during_quota_wait(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "RATE_WINDOW", 60)
    (tmp_path / cfg.SEND_HISTORY_FILE).write_text(json.dumps([time.time()]))
    store = make_store(tmp_path, ["0900000001", "0900000002"])
    bs = sender.BatchSender(store, profile_dir=str(tmp_path), max_per_hour=1,
                            on_wait=lambda s, r: bs.stop())
    t0 = time.time()
    assert bs.run(store.indices(), delay=0) == (0, 0)
    assert time.time() - t0 < 3
    assert store.status(0) == cfg.STATUS_PENDING


def test_save_history_missing_dir_does_not_raise(tmp_path):
    sender.save_history(str(tmp_path / "nope"), [1.0])
    assert sender.load_history(str(tmp_path / "nope")) == []


def test_stop_while_sending_finishes_current_message(tmp_path, monkeypatch):
    """Bấm Dừng lúc tin 1 đang gửi: tin 1 vẫn gửi xong và có kết quả, tin 2 không gửi."""
    store = make_store(tmp_path, ["0900000001", "0900000002"])
    bs = sender.BatchSender(store, profile_dir=str(tmp_path), max_per_hour=100)
    original = FakeClient.send_message

    def send_and_press_stop(self, phone, message):
        bs.stop()   # bấm Dừng giữa lúc đang gửi
        return original(self, phone, message)
    monkeypatch.setattr(FakeClient, "send_message", send_and_press_stop)
    assert not bs.stopped
    ok, fail = bs.run(store.indices(), delay=0)
    assert (ok, fail) == (1, 0) and bs.stopped
    assert store.status(0) == cfg.STATUS_OK and store.status(1) != cfg.STATUS_OK
