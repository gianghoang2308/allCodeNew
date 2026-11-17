import json
import math
import smtplib
from types import SimpleNamespace

import pytest

import app_gui_pro as app
import email_templates as et
import smtp_settings

TPLS = et._defaults()


def rows_with(*data, header=("Email", "Họ tên", "Mã hợp đồng", "Số tiền", "Số ngày quá hạn", "Nội dung", "Trạng thái")):
    return [list(header), *[list(d) for d in data]]


def test_parse_excel_aliases_and_marks():
    parsed = app.parse_excel_rows(rows_with(
        ["A@X.COM", "An", "H1", 2000000, 5, None, None],
        ["b@x.com", "Binh", "H2", "1.000", -2, "Cập nhật hợp đồng", "Đã gửi"],
        ["bad-email", "C", "H3", 1, 0, "Nội dung riêng {hoten}", None],
        [None, None, None, None, None, None, None],
    ), TPLS)
    data, chips, auto = parsed
    assert len(data) == 3
    a, b, c = data
    assert a["email"] == "a@x.com" and a["sotien"] == "2.000.000" and a["selected"]
    assert a["tpl"]["name"] == "Thông báo khoản vay"
    assert b["status"] == "Thành công" and not b["selected"] and b["tpl"]["name"] == "Cập nhật hợp đồng"
    assert c["status"] == "Lỗi Email" and not c["selected"] and c["tpl"]["name"] == app.CUSTOM_NAME
    assert auto == 2
    assert app.eligible_email_rows(data) == [a]


def test_parse_missing_email_column():
    assert app.parse_excel_rows([["Họ tên"], ["A"]], TPLS) is None


def test_parse_phone_leading_zero_and_extra_columns():
    data, chips, _ = app.parse_excel_rows(
        [["Email", "Họ tên", "Số điện thoại", "Địa chỉ"], ["a@b.co", "A", 912345678, "HN"]], TPLS)
    assert data[0]["fields"]["sdt"] == "0912345678"
    assert ("Địa chỉ", "Địa chỉ") in chips
    assert app.row_value(data[0], "Địa chỉ") == "HN"


def test_export_rows():
    data, _, _ = app.parse_excel_rows(rows_with(["a@b.co", "An", "H1", 100, 5, None, None]), TPLS)
    data[0]["status"] = "Thành công"
    out = app.export_rows(data)
    assert out[0] == et.EXPORT_HEADER
    assert out[0][0] == "STT" and out[1][0] == "1"
    assert out[1][1] == "An" and out[1][-1] == "Đã gửi" and "H1" in out[1][9]


def test_render_html_escapes_values():
    tpl = {"name": "x", "subject": "s", "text": "Chao {hoten}", "html": False}
    html = et.render_html(tpl, {"hoten": "<b>A</b>"}.get)
    assert "&lt;b&gt;A&lt;/b&gt;" in html


def test_template_for_days():
    assert et.template_for_days(-1, TPLS)["group"] == "notice"
    assert et.template_for_days(0, TPLS)["group"] == "notice"
    assert et.template_for_days(15, TPLS)["group"] == "request"
    assert et.template_for_days(45, TPLS)["group"] == "warning"
    assert et.template_for_days(None, TPLS) is None


def test_email_library_has_15_grouped_templates_with_all_required_fields():
    assert len(TPLS) == 15
    assert et.GROUPS == {
        "notice": "Thông báo",
        "request": "Đề nghị",
        "warning": "Cảnh báo",
    }
    assert {g: sum(t["group"] == g for t in TPLS) for g in et.GROUPS} == {
        "notice": 5, "request": 5, "warning": 5,
    }
    required = ("ten", "hd", "dpd", "han", "min", "dn", "lh")
    for template in TPLS:
        assert template["subject"].strip()
        assert all("{" + field + "}" in template["text"] for field in required)


def test_total_debt_mapping_and_missing_value_detection():
    rows = rows_with(["a@b.co", "An", "H1", 100, 5, None, None],
                     header=("Email", "Họ tên", "Mã hợp đồng", "Số tiền", "Số ngày quá hạn",
                             "Nội dung", "Trạng thái", "Tổng dư nợ"))
    rows[1].append(1000)
    data, _, _ = app.parse_excel_rows(rows, TPLS)
    assert app.row_value(data[0], "dn") == "1.000"
    assert "{sdt}" in et.missing_values("{sdt} {dn}", lambda name: app.row_value(data[0], name))


def test_missing_required_email_data_blocks_send(monkeypatch):
    row = make_rows(1)[0]
    shown = []
    monkeypatch.setattr(smtp_settings, "is_configured", lambda: True)
    monkeypatch.setattr(app.messagebox, "showerror", lambda *a, **k: shown.append(a))
    fake = SimpleNamespace(is_running=False, entry_delay=SimpleNamespace(get=lambda: "0"), data_rows=[row])
    app.EmailAppPro.start_sending(fake)
    assert shown and "Thiếu dữ liệu bắt buộc" in shown[0][0]
    assert "{dn}" in shown[0][1] and "{lh}" not in shown[0][1]


# ---------------------------------------------------------------- gửi (SMTP giả)
class FakeSMTP:
    def __init__(self, plan=None, log=None):
        self.plan = list(plan or [])   # mỗi phần tử: None = gửi được, Exception = lỗi
        self.sent = [] if log is None else log
        self.closed = False

    def send_message(self, msg):
        if self.closed:
            raise smtplib.SMTPServerDisconnected("closed")
        res = self.plan.pop(0) if self.plan else None
        if isinstance(res, Exception):
            if isinstance(res, smtplib.SMTPServerDisconnected):
                self.closed = True
            raise res
        self.sent.append(msg)
        if res == "drop":   # gửi được, rồi Gmail ngắt phiên lúc chờ thư sau (idle)
            self.closed = True

    def noop(self):
        if self.closed:
            raise smtplib.SMTPServerDisconnected("closed")
        return 250, b"OK"

    def quit(self):
        if self.closed:
            raise smtplib.SMTPServerDisconnected("closed")
        self.closed = True

    def close(self):
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *a):
        try:
            self.quit()
        except smtplib.SMTPServerDisconnected:
            pass
        self.close()


def fake_app(rows):
    btn = SimpleNamespace(configure=lambda **k: None)
    fa = SimpleNamespace(data_rows=rows, stop_flag=False, is_running=True, statuses=[],
                         set_status=lambda text, color="gray": None,
                         after=lambda ms, fn=None: None, refresh_rows=lambda idx: None,
                         btn_send=btn, btn_stop=btn, _show_countdown=lambda secs: None)
    fa._wait_until = lambda deadline: app.EmailAppPro._wait_until(fa, deadline)
    return fa


def make_rows(n):
    data, _, _ = app.parse_excel_rows(rows_with(*[[f"k{i}@x.com", f"K{i}", f"H{i}", 100, 5, None, None]
                                                 for i in range(n)]), TPLS)
    return data


@pytest.fixture
def smtp(monkeypatch):
    monkeypatch.setattr(smtp_settings, "load", lambda: {"user": "me@gmail.com", "password": "pw", "from_name": "Ke toan"})
    clock = [0.0]   # đồng hồ giả: sleep(x) làm thời gian trôi đúng x giây, test chạy tức thì
    monkeypatch.setattr(app, "_now", lambda: clock[0])
    monkeypatch.setattr(app.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    state = {"servers": [], "log": [], "plans": [], "clock": clock}

    def connect(user, password):
        if state["plans"] and isinstance(state["plans"][0], Exception):
            raise state["plans"].pop(0)
        s = FakeSMTP(state["plans"].pop(0) if state["plans"] else None, state["log"])
        state["servers"].append(s)
        return s
    monkeypatch.setattr(smtp_settings, "connect", connect)
    return state


def test_send_all_ok(smtp):
    rows = make_rows(3)
    fa = fake_app(rows)
    app.EmailAppPro.process_sending(fa, rows, 2)
    assert [r["status"] for r in rows] == ["Thành công"] * 3
    msg = smtp["log"][0]
    assert msg["To"] == "k0@x.com" and "Ke toan" in msg["From"] and msg.is_multipart()
    assert fa.is_running is False


def test_one_failure_does_not_stop(smtp):
    smtp["plans"] = [[None, smtplib.SMTPRecipientsRefused({"k1@x.com": (550, b"no")}), None]]
    rows = make_rows(3)
    app.EmailAppPro.process_sending(fake_app(rows), rows, 0)
    assert [r["status"] for r in rows] == ["Thành công", "Thất bại", "Thành công"]
    # dòng thất bại vẫn được chọn -> bấm Gửi lần nữa gửi lại đúng dòng đó
    assert app.eligible_email_rows(rows) == [rows[1]]


def test_reconnect_after_idle_disconnect(smtp):
    """Gmail ngắt phiên lúc chờ giữa 2 thư -> phát hiện trước khi gửi, kết nối lại, không thư nào Thất bại."""
    smtp["plans"] = [[None, "drop"], None]
    rows = make_rows(4)
    app.EmailAppPro.process_sending(fake_app(rows), rows, 0)
    assert [r["status"] for r in rows] == ["Thành công"] * 4
    assert len(smtp["servers"]) == 2 and len(smtp["log"]) == 4


def test_disconnect_during_send_not_resent(smtp):
    """Mất kết nối ngay lúc gửi (Gmail có thể đã nhận thư) -> không tự gửi lại thư đó, thư sau vẫn gửi tiếp."""
    smtp["plans"] = [[None, smtplib.SMTPServerDisconnected("Connection unexpectedly closed")], None]
    rows = make_rows(4)
    app.EmailAppPro.process_sending(fake_app(rows), rows, 0)
    assert [r["status"] for r in rows] == ["Thành công", "Thất bại", "Thành công", "Thành công"]
    assert len(smtp["servers"]) == 2 and len(smtp["log"]) == 3


def test_reconnect_failure_stops(smtp):
    smtp["plans"] = [[smtplib.SMTPServerDisconnected("closed")], OSError("network down")]
    rows = make_rows(3)
    fa = fake_app(rows)
    app.EmailAppPro.process_sending(fa, rows, 0)
    assert rows[0]["status"] == "Thất bại"
    assert [r["status"] for r in rows[1:]] == ["Chưa gửi", "Chưa gửi"]
    assert fa.stop_flag is True and fa.is_running is False


def test_auth_error(smtp):
    smtp["plans"] = [smtplib.SMTPAuthenticationError(535, b"bad")]
    rows = make_rows(2)
    fa = fake_app(rows)
    app.EmailAppPro.process_sending(fa, rows, 0)
    assert [r["status"] for r in rows] == ["Chưa gửi"] * 2
    assert fa.stop_flag is True and fa.is_running is False


def test_stop_flag(smtp):
    rows = make_rows(3)
    fa = fake_app(rows)
    real = FakeSMTP.send_message

    def send_then_stop(self, msg):
        real(self, msg)
        fa.stop_flag = True
    FakeSMTP.send_message = send_then_stop
    try:
        app.EmailAppPro.process_sending(fa, rows, 5)
    finally:
        FakeSMTP.send_message = real
    assert [r["status"] for r in rows] == ["Thành công", "Chưa gửi", "Chưa gửi"]


def test_no_delay_after_last_email(smtp, monkeypatch):
    rows = make_rows(2)
    app.EmailAppPro.process_sending(fake_app(rows), rows, 3)
    assert smtp["clock"][0] == 3   # chỉ chờ giữa 2 email (đúng 3s), không chờ thêm sau email cuối


def test_bad_subject_only_fails_that_row(smtp):
    rows = make_rows(2)
    rows[0]["tpl"] = dict(rows[0]["tpl"], subject="Bad\r\nBcc: evil@x.com {hoten}")
    app.EmailAppPro.process_sending(fake_app(rows), rows, 0)
    assert rows[1]["status"] == "Thành công"
    assert all("evil" not in (m.get("Bcc") or "") for m in smtp["log"])


def test_gui_smoke_withdrawn(monkeypatch, tmp_path):
    """Dựng cửa sổ chính (ẩn ngay, không mainloop) để kiểm tra bảng / áp dụng mẫu / xuất Excel."""
    monkeypatch.setattr(smtp_settings, "load", lambda: {"user": "", "password": "", "from_name": ""})
    monkeypatch.setattr(et, "TEMPLATES_FILE", tmp_path / "t.json")
    shown = []
    for name in ("showinfo", "showwarning", "showerror"):
        monkeypatch.setattr(app.messagebox, name, lambda *a, n=name, **k: shown.append((n, a)))
    monkeypatch.setattr(app.messagebox, "askyesno", lambda *a, **k: True)
    try:
        w = app.EmailAppPro()
    except Exception as e:   # máy không có màn hình
        pytest.skip(f"Tk không khởi tạo được: {e}")
    try:
        w.withdraw()
        w.data_rows = make_rows(3)
        w.update_table()
        assert len(w.tree.get_children()) == 3
        assert w.template_panel.group == "notice" and len(w.template_panel.bodies) == 5
        w.template_panel.set_group("warning")
        assert len(w.template_panel.bodies) == 5
        assert all(t["group"] == "warning" for _, t in w.template_panel.bodies)
        w.template_panel.set_group("notice")
        w.tree.selection_set("0")
        w.update()
        tpl = next(t for t in w.template_panel.templates if t["name"] == "Thông báo khoản vay")
        w.data_rows[2]["selected"] = False
        w.apply_template(tpl)   # click 1 dòng rồi Áp dụng -> áp cho toàn bộ dòng (kể cả dòng bỏ tích)
        assert [r["tpl"]["name"] for r in w.data_rows] == ["Thông báo khoản vay"] * 3
        assert all(w.tree.set(str(i), "mau") == "Thông báo khoản vay" for i in range(3))
        # Xóa được mẫu có sẵn (có nút Xóa), khôi phục lại được
        panel = w.template_panel
        n_before = len(panel.templates)
        builtin = next(i for i, t in enumerate(panel.templates) if t.get("builtin_id") and t["group"] == "notice")
        name = panel.templates[builtin]["name"]
        panel.remove(builtin)
        assert len(panel.templates) == n_before - 1 and name not in [t["name"] for t in et.load()]
        assert panel.btn_restore.winfo_manager() == "pack"
        panel.restore()
        assert len(panel.templates) == n_before and name in [t["name"] for t in et.load()]
        assert panel.btn_restore.winfo_manager() == ""
        w.search_var.set("k2@")
        assert w.tree.get_children() == ("2",)
        # xuất Excel vào file đang bị khóa -> báo lỗi, không văng exception
        monkeypatch.setattr(app.filedialog, "asksaveasfilename", lambda **k: str(tmp_path / "out.xlsx"))
        w.export_excel()
        assert (tmp_path / "out.xlsx").exists() and shown[-1][0] == "showinfo"
        monkeypatch.setattr(app.filedialog, "asksaveasfilename", lambda **k: str(tmp_path / "nodir" / "x" / "out.xlsx"))
        w.export_excel()
        assert shown[-1][0] == "showerror"
    finally:
        w.destroy()


def test_thank_you_templates_removed(monkeypatch, tmp_path):
    """Mẫu cảm ơn đã thanh toán: không còn trong mẫu mặc định, và bị lọc khỏi file mẫu đã lưu."""
    assert not any(t["name"] in et.REMOVED_TEMPLATES for t in et.DEFAULT_TEMPLATES)
    f = tmp_path / "t.json"
    f.write_text(json.dumps([{"name": n, "subject": "s", "text": "x"} for n in
                             ["Nhắc trước hạn", "Cảm ơn đã thanh toán", "VPB - Xác nhận đã thanh toán"]]),
                 encoding="utf-8")
    monkeypatch.setattr(et, "TEMPLATES_FILE", f)
    loaded = et.load()
    assert len(loaded) == len(et.DEFAULT_TEMPLATES)
    assert not any(t["name"] in et.LEGACY_DEFAULT_NAMES for t in loaded)


def test_format_money_keeps_preformatted_thousands():
    assert et.format_money("2000000.0") == "2.000.000"
    assert et.format_money("500.000") == "500.000"   # ô chữ đã định dạng, không phải 500.0


def test_tick_untick_before_and_after_send(smtp):
    """Giống Zalo: lần 1 bỏ tích A -> không gửi A; gửi xong tự bỏ tích; lần 2 tích lại A -> gửi A;
    tích lại dòng đã gửi -> gửi lại được; dòng thất bại vẫn giữ tích."""
    smtp["plans"] = [[None, smtplib.SMTPRecipientsRefused({"k2@x.com": (550, b"no")})], None, None]
    rows = make_rows(3)
    rows[0]["selected"] = False                       # lần 1: bỏ tích A
    app.EmailAppPro.process_sending(fake_app(rows), app.eligible_email_rows(rows), 0)
    assert [m["To"] for m in smtp["log"]] == ["k1@x.com"]          # A không bị gửi
    assert [r["status"] for r in rows] == ["Chưa gửi", "Thành công", "Thất bại"]
    assert [r["selected"] for r in rows] == [False, False, True]   # gửi OK bỏ tích, dòng lỗi giữ tích

    rows[0]["selected"], rows[2]["selected"] = True, False         # lần 2: tích A, bỏ tích dòng lỗi
    app.EmailAppPro.process_sending(fake_app(rows), app.eligible_email_rows(rows), 0)
    assert smtp["log"][-1]["To"] == "k0@x.com" and len(smtp["log"]) == 2

    rows[1]["selected"] = True                                     # lần 3: tích lại dòng đã gửi -> gửi lại
    assert app.eligible_email_rows(rows) == [rows[1]]
    app.EmailAppPro.process_sending(fake_app(rows), app.eligible_email_rows(rows), 0)
    assert smtp["log"][-1]["To"] == "k1@x.com" and not rows[1]["selected"]


def test_disconnect_during_send_unticks(smtp):
    smtp["plans"] = [[None, smtplib.SMTPServerDisconnected("closed")], None]
    rows = make_rows(3)
    app.EmailAppPro.process_sending(fake_app(rows), rows, 0)
    assert rows[1]["status"] == "Thất bại" and not rows[1]["selected"]


def test_stt_from_excel_or_auto():
    # Có cột STT trong Excel -> lấy đúng số đó (bỏ đuôi .0), không thành biến chèn
    data, chips, _ = app.parse_excel_rows(
        [["STT", "Email", "Họ tên"], [7, "a@b.co", "A"], [9.0, "c@d.co", "C"]], TPLS)
    assert [r["stt"] for r in data] == ["7", "9"]
    assert all(k != "STT" for k, _ in chips)
    assert app.export_rows(data)[2][0] == "9"
    # Không có cột STT -> tự đánh 1, 2 (bỏ qua dòng trống)
    data, _, _ = app.parse_excel_rows([["Email"], ["a@b.co"], [None], ["c@d.co"]], TPLS)
    assert [r["stt"] for r in data] == ["1", "2"]


def test_exported_file_reimports_with_stt():
    data, _, _ = app.parse_excel_rows([["STT", "Email", "Họ tên"], [5, "a@b.co", "A"]], TPLS)
    again, _, _ = app.parse_excel_rows(app.export_rows(data), TPLS)
    assert again[0]["stt"] == "5" and again[0]["email"] == "a@b.co" and again[0]["hoten"] == "A"


def test_delete_builtin_template_persists(monkeypatch, tmp_path):
    monkeypatch.setattr(et, "TEMPLATES_FILE", tmp_path / "t.json")
    tpls = et.load()
    gone = tpls[0]
    custom = {"name": "Riêng", "subject": "s", "text": "x", "html": False, "group": "notice"}
    et.save([t for t in tpls if t is not gone] + [custom])
    loaded = et.load()
    assert gone["name"] not in [t["name"] for t in loaded] and "Riêng" in [t["name"] for t in loaded]
    assert et.deleted_builtins(loaded) == [gone["builtin_id"]]
    restored = et.restore_builtins(loaded)
    assert len(restored) == len(et.DEFAULT_TEMPLATES) + 1 and et.deleted_builtins(restored) == []


@pytest.mark.parametrize("delay,send_cost", [(5, 0.0), (5, 1.7), (10, 3.2), (5, 6.0)])
def test_interval_is_exact(smtp, monkeypatch, delay, send_cost):
    """Khoảng cách giữa 2 lần gửi = đúng số giây đã chỉnh, thời gian gửi KHÔNG cộng thêm
    (gửi lâu hơn khoảng cách thì gửi thư sau ngay)."""
    clock, starts, shown = smtp["clock"], [], []
    real_connect = smtp_settings.connect

    def connect(user, password):
        server = real_connect(user, password)
        orig = server.send_message

        def slow_send(msg):
            starts.append(clock[0])
            clock[0] += send_cost
            return orig(msg)
        server.send_message = slow_send
        return server
    monkeypatch.setattr(smtp_settings, "connect", connect)
    rows = make_rows(4)
    fa = fake_app(rows)
    fa.after = lambda ms, fn=None: fn and fn()
    fa._show_countdown = shown.append
    app.EmailAppPro.process_sending(fa, rows, delay)
    gaps = [round(b - a, 6) for a, b in zip(starts, starts[1:])]
    assert gaps == [max(delay, send_cost)] * 3
    if send_cost < delay:   # bộ đếm hiện số giây nguyên giảm dần, kết thúc bằng 0 (ẩn)
        first = shown[:shown.index(0) + 1]
        assert first[0] == math.ceil(delay - send_cost) and first[-2] == 1 and first[-1] == 0
        assert first[:-1] == sorted(first[:-1], reverse=True)


def test_stop_during_countdown(smtp):
    rows = make_rows(3)
    fa = fake_app(rows)
    fa._show_countdown = lambda s: setattr(fa, "stop_flag", True) if s == 3 else None
    fa.after = lambda ms, fn=None: fn and fn()
    app.EmailAppPro.process_sending(fa, rows, 5)
    assert [r["status"] for r in rows] == ["Thành công", "Chưa gửi", "Chưa gửi"]
    assert smtp["clock"][0] < 5
