"""Kiểm tra giao diện chạy offscreen (không hiện cửa sổ, mọi hộp thoại được giả lập)."""
import json
import pathlib

import pytest
from PySide6.QtWidgets import QMessageBox

import main
import sms_gateway as gw
import sms_templates as st

LICENSE_INFO = {"license_key": "ABCD-EFGH-IJKL-MNOP", "expires_at": None}
# Không còn mẫu dựng sẵn: mỗi nhóm 2 mẫu do "người dùng" tạo
SAMPLE_TEMPLATES = [{"name": f"{g} {i}", "text": f"{g} {i} {{hoten}} {{mahd}}", "group": g}
                    for g in ("notice", "request", "warning") for i in (1, 2)]


@pytest.fixture
def win(qapp, monkeypatch, tmp_path):
    monkeypatch.setattr(st, "APP_DIR", tmp_path)
    monkeypatch.setattr(st, "TEMPLATES_FILE", tmp_path / "sms_templates.json")
    st.TEMPLATES_FILE.write_text(json.dumps(SAMPLE_TEMPLATES), encoding="utf-8")
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "h.sqlite3")
    monkeypatch.setattr(main, "SEND_SETTINGS_FILE", tmp_path / "send_settings.json")
    monkeypatch.setattr(gw, "load_settings", lambda: {"server": "", "username": "", "password": "",
                                                      "device_id": "", "device_name": ""})
    calls = {"warning": [], "information": [], "question": []}
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: calls["warning"].append(a) or QMessageBox.Ok)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: calls["information"].append(a) or QMessageBox.Ok)
    monkeypatch.setattr(QMessageBox, "critical", lambda *a, **k: calls["warning"].append(a) or QMessageBox.Ok)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: calls["question"].append(a) or QMessageBox.Yes)
    main.init_db()
    w = main.MainWindow(LICENSE_INFO)
    w.calls = calls
    yield w
    w.worker = None
    w.is_sending = lambda: False
    w.close()


def load_rows(win, n=3):
    rows = []
    for i in range(n):
        r = {"excel_row": i + 2, "phone": f"09{i:08d}", "name": f"Khach {i}", "case": f"HD{i}", "due": "",
             "amount": "100", "days": "5", "message": "", "fields": {"hoten": f"Khach {i}", "mahd": f"HD{i}",
             "sotien": "100", "songay": "5", "sdt": f"09{i:08d}"}, "template": "", "selected": True,
             "status": "Chưa gửi", "detail": ""}
        main.update_row_check(r)
        rows.append(r)
    win.rows = rows
    win.render_table()


def test_tabs_filter_cards(win):
    p = win.template_panel
    assert p.group == "notice"
    assert {t["group"] for _, t in p.bodies} == {"notice"} and len(p.bodies) == 2
    assert p.group_btns["notice"].isChecked() and not p.group_btns["warning"].isChecked()
    p.group_btns["warning"].click()
    assert p.group == "warning"
    assert {t["group"] for _, t in p.bodies} == {"warning"} and len(p.bodies) == 2
    assert p.group_btns["warning"].isChecked() and not p.group_btns["notice"].isChecked()


def test_random_only_current_tab(win, monkeypatch):
    load_rows(win, 20)
    win.template_panel.set_group("warning")
    warning_names = {t["name"] for t in SAMPLE_TEMPLATES if t["group"] == "warning"}
    rnd = next(b for b in win.template_panel.findChildren(main.QPushButton) if "Random" in b.text())
    rnd.click()
    assert {r["template"] for r in win.rows} <= warning_names
    assert all(r["rendered"] for r in win.rows)


def test_empty_template_list(win):
    """Không có mẫu nào: panel trống, Random báo "Chưa có mẫu nào"."""
    st.TEMPLATES_FILE.unlink()
    assert st.load() == []
    p = win.template_panel
    p.templates = st.load()
    p.render()
    assert p.templates == [] and p.bodies == []
    for key in st.GROUPS:
        p.set_group(key)
        assert p.bodies == []
    load_rows(win, 2)
    rnd = next(b for b in p.findChildren(main.QPushButton) if "Random" in b.text())
    rnd.click()
    assert any("Chưa có mẫu nào" in str(a) for a in win.calls["warning"])
    assert all(r["template"] == "" and r["message"] == "" for r in win.rows)


def test_card_buttons_use_real_index(win):
    """Nút Áp dụng ở tab Cảnh báo phải gán đúng mẫu trong danh sách đầy đủ."""
    load_rows(win, 2)
    win.template_panel.set_group("warning")
    win.table.selectRow(0)
    body, tpl = win.template_panel.bodies[0]
    card = body.parentWidget()
    apply_btn = next(b for b in card.findChildren(main.QPushButton) if b.text() == "Áp dụng")
    apply_btn.click()
    assert win.rows[0]["template"] == tpl["name"]


def test_add_stores_current_group(win, monkeypatch):
    def fake_dialog(parent, title, header, text, on_save, **kw):
        class D:
            def exec(self_inner):
                on_save("Mau moi canh bao", "Tra no {hoten}")
        return D()
    monkeypatch.setattr(main, "SmsTextDialog", fake_dialog)
    win.template_panel.set_group("warning")
    win.template_panel.add()
    t = next(t for t in win.template_panel.templates if t["name"] == "Mau moi canh bao")
    assert t["group"] == "warning"
    assert any(x["name"] == "Mau moi canh bao" for x in st.load())   # đã lưu file
    assert any(t2["name"] == "Mau moi canh bao" for _, t2 in win.template_panel.bodies)


def test_no_accent_is_required_for_one_sms(win):
    assert main.SEND_OPTIONS["no_accent"] is True
    assert win.no_accent.isChecked() and not win.no_accent.isEnabled()


def test_send_button_requires_valid_selected_sms(win):
    load_rows(win, 1)
    row = win.rows[0]
    row["fields"].update({"han": "1/1", "tongduno": "1000"})
    row["message"] = "{ten} {hd} {dpd} {han} {min} {dn} {sdt}"
    main.update_row_check(row)
    win.render_table()
    assert win.send_btn.isEnabled()
    row["message"] = "x" * 161   # tin dài (2 SMS) vẫn được gửi
    main.update_row_check(row)
    win.render_table()
    assert win.send_btn.isEnabled()
    row["phone"] = ""   # thiếu SĐT -> chặn gửi
    main.update_row_check(row)
    win.render_table()
    assert not win.send_btn.isEnabled()


def test_import_blocked_while_sending(win, monkeypatch):
    monkeypatch.setattr(win, "is_sending", lambda: True)
    opened = []
    monkeypatch.setattr(main.QFileDialog, "getOpenFileName", lambda *a, **k: opened.append(1) or ("", ""))
    win.import_file()
    assert opened == [] and win.calls["warning"]


def test_on_sms_result_unticks_delivered_rows(win):
    load_rows(win, 3)

    class W:
        rows = win.rows
    win.worker = W()
    win.counted = set()
    win.sending_idx = [0, 1, 2]
    win.progress.setMaximum(3)
    win.progress.setValue(0)
    win.on_sms_result(0, "Đã gửi", "id=a", True)
    win.on_sms_result(1, "Lỗi", "x", True)
    win.on_sms_result(2, main.UNCONFIRMED, "id=c", True)
    assert [r["selected"] for r in win.rows] == [False, True, False]
    assert win.progress.value() == 3
    assert win.table.item(0, 8).text() == "Đã gửi đi"
    # Báo tới máy về sau: chỉ đổi trạng thái (không tính thêm tiến trình, không tích lại)
    win.on_sms_result(0, "Đã nhận", "id=a", False)
    assert win.table.item(0, 8).text() == "Đã tới máy"
    win.on_sms_result(2, main.NOT_DELIVERED, "x", False)
    assert win.progress.value() == 3 and win.rows[2]["selected"] is False


def test_sms_text_dialog_allows_multiple_segments(win):
    on_save_calls = []
    d = main.SmsTextDialog(win, "t", "", "", lambda n, t: on_save_calls.append((n, t)),
                           resolve=st.sample_value, chips=st.DEFAULT_CHIPS, preview_label="p", name="X")
    long_text = "{hoten} " + "x" * 150
    d.txt.setPlainText(long_text)
    assert "2 SMS" in d.counter.text() and "tin dài" in d.counter.text()
    d._save()
    assert on_save_calls == [("X", long_text)]
    d.txt.setPlainText("Chao {hoten}")
    assert "Hợp lệ" in d.counter.text() and "GSM-7" in d.counter.text()


def test_gateway_dialog_ignores_result_after_cancel(win, monkeypatch):
    saved = []
    monkeypatch.setattr(gw, "save_settings", lambda s: saved.append(s))
    d = main.GatewayDialog(win)
    d.e_user.setText("u")
    d.e_pass.setText("p")
    d._checked([{"id": "dev1", "name": "Phone"}], "")   # hộp thoại không hiển thị = đã Hủy
    assert saved == []


def test_export_falls_back_to_documents(win, monkeypatch, tmp_path):
    load_rows(win, 2)
    real_mkdir = pathlib.Path.mkdir

    def mkdir(self, *a, **k):
        if str(self).replace("\\", "/").upper().startswith("D:/CUSTOMERINFO"):
            raise OSError("no drive D")
        return real_mkdir(self, *a, **k)
    monkeypatch.setattr(pathlib.Path, "mkdir", mkdir)
    monkeypatch.setattr(main.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setattr(main.os, "startfile", lambda p: None, raising=False)
    win.export_to_excel()
    files = list((tmp_path / "Documents" / "CustomerInfo").glob("KetQua_SMS_*.xlsx"))
    assert not win.calls["warning"], win.calls["warning"]
    assert len(files) == 1
    from openpyxl import load_workbook
    ws = load_workbook(files[0]).active
    assert [c.value for c in ws[1]] == main.EXPORT_HEADERS
    assert ws.max_row == 3


def test_close_while_sending_stops_worker(win, monkeypatch):
    class FakeWorker:
        is_running = True
        waited = False

        def isRunning(self):
            return not self.waited

        def wait(self):
            self.waited = True
    fw = FakeWorker()
    win.worker = fw
    win.close()
    assert fw.is_running is False and fw.waited and win.closing


def test_name_taken_blocks_retired_builtin_names(win, monkeypatch):
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: warned.append(a))
    panel = win.findChild(main.TemplatePanel)
    retired = next(iter(st.LEGACY_DEFAULT_NAMES))
    assert panel._name_taken(retired)   # tên mẫu cũ: đọc lại sẽ bị bỏ -> không cho đặt
    assert not panel._name_taken("Tên chưa ai dùng 123")
    assert len(warned) == 1


def test_delay_defaults_to_5_locked_until_fully_stopped(win):
    assert win.delay.value() == 5 and win.delay.isEnabled()
    win.delay.setEnabled(False)   # như lúc đang gửi
    class W:
        is_running = True
        rows = []
    win.worker = W()
    win.stop_sending()
    # bấm Dừng: chưa mở khóa, phải chờ tin đang gửi có kết quả
    assert win.worker.is_running is False and not win.delay.isEnabled()
    win.on_sms_finished()
    assert win.delay.isEnabled()
    win.worker = None


def test_delay_is_remembered(win):
    win.delay.setValue(42)
    assert main.load_delay() == 42
    main.SEND_SETTINGS_FILE.write_text('{"delay": 9999}', encoding="utf-8")
    assert main.load_delay() == main.MAX_DELAY
    main.SEND_SETTINGS_FILE.write_text("hỏng", encoding="utf-8")
    assert main.load_delay() == main.DEFAULT_DELAY


def test_countdown_text(win):
    class W:
        is_running = True
    win.worker = W()
    win.progress.setMaximum(10)
    win.progress.setValue(3)
    win.on_countdown(4)
    assert win.status_label.text() == "Đang gửi... 3/10 · tin tiếp theo sau 4 giây"
    win.on_countdown(0)
    assert "tin tiếp theo" not in win.status_label.text()
    win.worker.is_running = False
    win.on_stopping(2)
    assert "chờ điện thoại báo kết quả 2 tin" in win.status_label.text()
    win.worker = None
