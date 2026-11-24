import json

import pytest

import sms_templates as st


def test_no_builtin_templates():
    assert st.DEFAULT_TEMPLATES == []
    assert not hasattr(st, "DEFAULT_AUTO_TEMPLATE")
    assert st.GROUPS == {"notice": "Thông báo", "request": "Đề nghị", "warning": "Cảnh báo"}


def test_sms_templates_fit_one_gsm_segment_and_map_seven_fields():
    short = "VPBank thong bao: {ten}, HD {hd} QH {dpd}ng. Han {han}; min {min}; du no {dn}. LH {lh}."
    assert st.worst_case_info(short)[1] == 1
    assert {name: st.field_for(name) for name in ("ten", "hd", "dpd", "han", "min", "dn", "sdt")} == {
        "ten": "hoten", "hd": "mahd", "dpd": "songay", "han": "han",
        "min": "sotien", "dn": "tongduno", "sdt": "sdt",
    }


@pytest.mark.parametrize("text,expected", [
    ("a" * 160, (160, 1, False)),
    ("a" * 161, (161, 2, False)),
    ("a" * 306, (306, 2, False)),
    ("a" * 307, (307, 3, False)),
    ("ă" * 70, (70, 1, True)),
    ("ă" * 71, (71, 2, True)),
    ("[" * 80, (160, 1, False)),     # ký tự mở rộng GSM tính 2
    ("[" * 81, (162, 2, False)),
])
def test_sms_info(text, expected):
    assert st.sms_info(text) == expected


def test_worst_case_counts_unknown_columns():
    assert st.worst_case_info("{Địa chỉ}")[0] == len(st.WORST_OTHER)
    assert st.worst_case_info("{hoten}")[0] == 30
    assert st.worst_case_info("{Họ và tên}")[0] == 30   # alias cột Excel
    assert st.worst_case_info("Chào bạn")[0] == len("Chào bạn")


def test_auto_template():
    tpls = [{"name": "TB", "text": "a", "group": "notice"},
            {"name": "CB 1", "text": "b", "group": "warning"},
            {"name": "CB 2", "text": "c", "group": "warning"}]
    assert st.auto_template(tpls, 5)["name"] == "TB"
    assert st.auto_template(tpls, -3)["name"] == "TB"
    assert st.auto_template(tpls, 15) is None          # chưa có mẫu Đề nghị -> để trống
    assert st.auto_template(tpls, 45)["name"] == "CB 1"   # mẫu đầu tiên của nhóm
    assert st.auto_template(tpls, None) is None
    assert st.auto_template([], 5) is None
    assert [st.auto_group(d) for d in (None, -1, 10, 11, 30, 31)] == [None, "notice", "notice", "request",
                                                                       "request", "warning"]


def test_days_overdue():
    assert st.days_overdue("12", "") == 12
    assert st.days_overdue("12.0", "") == 12
    assert st.days_overdue("-3", "") == -3
    assert st.days_overdue("", "31/02/2026") is None
    assert st.days_overdue("", "") is None
    assert isinstance(st.days_overdue("", "01/01/2026"), int)


def test_format_cell_and_money():
    from datetime import datetime
    assert st.format_cell(datetime(2026, 11, 20)) == "20/11/2026"
    assert st.format_cell(912345678.0) == "912345678"
    assert st.format_cell("2026-11-20 00:00:00") == "20/11/2026"
    assert st.format_cell(None) == ""
    assert st.format_money("2000000") == "2.000.000"
    assert st.format_money("2000000.0") == "2.000.000"
    assert st.format_money("528.97") == "529"
    assert st.format_money("2.000.000") == "2.000.000"
    assert st.format_money("abc") == "abc"
    assert st.format_money("500.000") == "500.000"   # ô chữ đã định dạng, không phải 500.0


def test_fill_and_unresolved():
    resolve = {"hoten": "An"}.get
    assert st.fill("Chao {hoten} {x}", resolve) == "Chao An {x}"
    assert st.unresolved("Chao {hoten} {x}", resolve) == ["{x}"]


def test_load_old_file_keeps_only_custom(tmp_path, monkeypatch):
    f = tmp_path / "sms_templates.json"
    monkeypatch.setattr(st, "TEMPLATES_FILE", f)
    monkeypatch.setattr(st, "APP_DIR", tmp_path)
    f.write_text(json.dumps([{"name": "Cu", "text": "abc"},
                             {"builtin_id": "sms-notice-1", "name": "Sua", "text": "x", "group": "notice"},
                             {"builtin_id": "sms-notice-2", "deleted": True},
                             {"deleted_builtin": "sms-warning-1"},
                             {"name": "Thông báo cuối", "text": "mau cu"}]), encoding="utf-8")
    items = st.load()
    assert items == [{"name": "Cu", "text": "abc", "group": "notice"}]
    st.save(items + [{"name": "B", "text": "y", "builtin_id": "z"}])
    saved = json.loads(f.read_text(encoding="utf-8"))
    assert saved == items and not any("builtin_id" in t or "deleted" in t for t in saved)


def test_load_bad_group_and_missing_file(tmp_path, monkeypatch):
    f = tmp_path / "sms_templates.json"
    monkeypatch.setattr(st, "TEMPLATES_FILE", f)
    assert st.load() == []
    f.write_text(json.dumps([{"name": "A", "text": "x", "group": "weird"}, "junk"]), encoding="utf-8")
    assert st.load() == [{"name": "A", "text": "x", "group": "notice"}]
    f.write_text("not json", encoding="utf-8")
    assert st.load() == []
    f.write_text('{"a": 1}', encoding="utf-8")
    assert st.load() == []
