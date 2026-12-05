import pytest

import main
import sms_gateway as gw

SETTINGS = {"server": "https://example.invalid", "username": "u", "password": "p", "device_id": "", "device_name": ""}


class FakeClient:
    """send() trả lần lượt theo send_results; state() trả theo states[msg_id] (list, lấy dần, giữ phần tử cuối)."""

    def __init__(self, send_results, states=None, on_send=None):
        self.send_results = list(send_results)
        self.states = states or {}
        self.sent = []
        self.on_send = on_send

    def send(self, phone, text):
        self.sent.append((phone, text))
        if self.on_send:
            self.on_send(len(self.sent))
        res = self.send_results.pop(0)
        if isinstance(res, Exception):
            raise res
        return res

    def state(self, msg_id):
        seq = self.states.get(msg_id, [{"id": msg_id, "state": "Pending"}])
        return seq.pop(0) if len(seq) > 1 else seq[0]


def msg(mid, state):
    return {"id": mid, "state": state, "recipients": [{"phoneNumber": "+84", "state": state}]}


def run_worker(qapp, client, n_rows=2):
    rows = [{"phone": f"09{i:08d}", "rendered": f"tin {i}"} for i in range(n_rows)]
    w = main.SMSWorker(SETTINGS, rows, 6)
    w.client = client
    w.msleep = lambda ms: None   # không chờ thật
    events, finished = [], []
    w.progress_signal.connect(lambda *a: events.append(a))
    w.finished_signal.connect(lambda: finished.append(True))
    w.run()   # chạy đồng bộ trong luồng test
    assert finished == [True]
    return w, events


def finals(events):
    out = {}
    for idx, label, _detail, final in events:
        if final:
            assert idx not in out, f"dòng {idx} chốt 2 lần"
            out[idx] = label
    return out


def test_pending_then_sent(qapp):
    c = FakeClient([msg("a", "Pending"), msg("b", "Pending")],
                   {"a": [msg("a", "Processed"), msg("a", "Sent")], "b": [msg("b", "Sent")]})
    w, ev = run_worker(qapp, c)
    assert finals(ev) == {0: "Đã gửi", 1: "Đã gửi"}
    assert ("Điện thoại đang gửi" in [e[1] for e in ev if not e[3]])
    assert w.pending == {}


def test_failed_state(qapp):
    failed = {"id": "a", "state": "Failed", "recipients": [{"state": "Failed", "error": "RESULT_ERROR_GENERIC"}]}
    c = FakeClient([msg("a", "Pending")], {"a": [failed]})
    _, ev = run_worker(qapp, c, n_rows=1)
    assert finals(ev) == {0: "Thất bại"}
    assert [e[2] for e in ev if e[3]] == ["RESULT_ERROR_GENERIC"]


def test_nonfatal_error_continues(qapp):
    c = FakeClient([gw.GatewayError("Máy chủ báo lỗi 400"), msg("b", "Sent")])
    _, ev = run_worker(qapp, c)
    assert finals(ev) == {0: "Lỗi", 1: "Đã gửi"}
    assert len(c.sent) == 2


def test_fatal_error_stops(qapp):
    c = FakeClient([gw.GatewayError("Sai Username", fatal=True), msg("b", "Sent")])
    _, ev = run_worker(qapp, c, n_rows=3)
    assert finals(ev) == {0: "Lỗi"}
    assert len(c.sent) == 1


def test_stop_flag(qapp):
    holder = {}
    c = FakeClient([msg("a", "Pending"), msg("b", "Pending")],
                   on_send=lambda n: setattr(holder["w"], "is_running", False) if n == 1 else None)
    rows = [{"phone": "0900000001", "rendered": "x"}, {"phone": "0900000002", "rendered": "y"}]
    w = main.SMSWorker(SETTINGS, rows, 6)
    holder["w"] = w
    w.client = c
    w.msleep = lambda ms: None
    ev = []
    w.progress_signal.connect(lambda *a: ev.append(a))
    w.run()
    assert len(c.sent) == 1
    assert finals(ev) == {0: main.UNCONFIRMED}


def test_stop_waits_for_result_of_sent_message(qapp):
    """Bấm Dừng sau tin 1: không gửi tin 2, nhưng chờ điện thoại báo tin 1 gửi được rồi mới kết thúc."""
    holder = {}
    c = FakeClient([msg("a", "Pending"), msg("b", "Pending")],
                   {"a": [msg("a", "Processed"), msg("a", "Sent")]},
                   on_send=lambda n: setattr(holder["w"], "is_running", False) if n == 1 else None)
    rows = [{"phone": "0900000001", "rendered": "x"}, {"phone": "0900000002", "rendered": "y"}]
    w = main.SMSWorker(SETTINGS, rows, 6)
    holder["w"] = w
    w.client = c
    w.msleep = lambda ms: None
    ev, stopping = [], []
    w.progress_signal.connect(lambda *a: ev.append(a))
    w.stopping_signal.connect(stopping.append)
    w.run()
    assert len(c.sent) == 1
    assert finals(ev) == {0: "Đã gửi"} and stopping and stopping[0] == 1


def test_abort_skips_final_wait(qapp):
    holder = {}
    def stop(n):
        holder["w"].is_running = False
        holder["w"].abort = True
    c = FakeClient([msg("a", "Pending")], {"a": [msg("a", "Sent")]}, on_send=stop)
    w = main.SMSWorker(SETTINGS, [{"phone": "0900000001", "rendered": "x"}], 6)
    holder["w"] = w
    w.client = c
    w.msleep = lambda ms: None
    ev = []
    w.progress_signal.connect(lambda *a: ev.append(a))
    w.run()
    assert finals(ev) == {0: main.UNCONFIRMED}   # đóng tool: không chờ


def test_countdown_between_messages(qapp):
    c = FakeClient([msg("a", "Sent"), msg("b", "Sent")])
    rows = [{"phone": "0900000001", "rendered": "x"}, {"phone": "0900000002", "rendered": "y"}]
    w = main.SMSWorker(SETTINGS, rows, 4)
    w.client = c
    w.msleep = lambda ms: None
    ticks = []
    w.countdown_signal.connect(ticks.append)
    w.run()
    assert ticks == [4, 3, 2, 1, 0]


def test_never_confirmed_becomes_unconfirmed(qapp):
    c = FakeClient([msg("a", "Pending")], {"a": [msg("a", "Processed")]})
    _, ev = run_worker(qapp, c, n_rows=1)
    assert finals(ev) == {0: main.UNCONFIRMED}


def test_poll_network_error_is_retried(qapp):
    class Flaky(FakeClient):
        calls = 0

        def state(self, msg_id):
            Flaky.calls += 1
            if Flaky.calls == 1:
                raise gw.GatewayError("mất mạng", fatal=True)
            return msg(msg_id, "Delivered")

    _, ev = run_worker(qapp, Flaky([msg("a", "Pending")]), n_rows=1)
    assert finals(ev) == {0: "Đã nhận"}


def test_describe_sent_is_final():
    assert main.SMSWorker._describe(msg("a", "Sent"))[2] is True
    assert main.SMSWorker._describe(msg("a", "Processed"))[2] is False


def test_to_e164():
    assert gw.to_e164("0912345678") == "+84912345678"
    assert gw.to_e164("84912345678") == "+84912345678"
    assert gw.to_e164("+84 912 345 678") == "+84912345678"
    assert gw.to_e164("0084912345678") == "+84912345678"


def test_gateway_http_errors(monkeypatch):
    import io
    import urllib.error
    client = gw.GatewayClient(SETTINGS)

    def raiser(code):
        def f(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, code, "x", {}, io.BytesIO(b"detail"))
        return f

    monkeypatch.setattr(gw.urllib.request, "urlopen", raiser(401))
    with pytest.raises(gw.GatewayError) as e:
        client.devices()
    assert e.value.fatal
    monkeypatch.setattr(gw.urllib.request, "urlopen", raiser(400))
    with pytest.raises(gw.GatewayError) as e:
        client.send("0912345678", "x")
    assert not e.value.fatal

    def offline(req, timeout=None):
        raise urllib.error.URLError("no route")
    monkeypatch.setattr(gw.urllib.request, "urlopen", offline)
    with pytest.raises(gw.GatewayError) as e:
        client.state("a")
    assert e.value.fatal


def updates(events):
    return [(idx, label) for idx, label, _d, final in events if not final]


def test_sent_then_delivered_updates_status(qapp):
    c = FakeClient([msg("a", "Sent")], {"a": [msg("a", "Sent"), msg("a", "Delivered")]})
    w, ev = run_worker(qapp, c, n_rows=1)
    assert finals(ev) == {0: "Đã gửi"}            # chốt ngay lúc gửi đi (tiến trình, bỏ tích, lịch sử)
    assert (0, "Đã nhận") in updates(ev)          # sau đó nhà mạng báo tới máy
    assert w.delivery == {}


def test_sent_then_failed_is_not_delivered(qapp):
    failed = {"id": "a", "state": "Failed", "recipients": [{"state": "Failed", "error": "DELIVERY_FAILED"}]}
    c = FakeClient([msg("a", "Pending")], {"a": [msg("a", "Sent"), failed]})
    _, ev = run_worker(qapp, c, n_rows=1)
    assert finals(ev) == {0: "Đã gửi"}
    assert (0, main.NOT_DELIVERED) in updates(ev)


def test_no_delivery_report_stays_sent(qapp):
    c = FakeClient([msg("a", "Sent")], {"a": [msg("a", "Sent")]})
    w, ev = run_worker(qapp, c, n_rows=1)
    assert finals(ev) == {0: "Đã gửi"}
    assert updates(ev) == []
