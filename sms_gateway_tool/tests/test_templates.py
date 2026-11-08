import json

import pytest

import sms_templates as st


def test_default_templates_fit_one_sms_and_have_group():
    names = [t["name"] for t in st.DEFAULT_TEMPLATES]
    assert len(names) == len(set(names)) == 10
    for t in st.DEFAULT_TEMPLATES:
        assert t["group"] in st.GROUPS, t["name"]
        assert st.remove_accents(t["text"]) == t["text"], f"mẫu có dấu: {t['name']}"
        chars, parts = st.worst_case_info(t["text"])
        assert parts == 1 and chars <= 160, (t["name"], chars)
    groups = [t["group"] for t in st.DEFAULT_TEMPLATES]
    assert groups.count("normal") == 5 and groups.count("strict") == 5


def test_short_template_is_short():
    worst = st.worst_case_info(st.SHORT_TEMPLATE["text"])[0]
    assert worst == min(st.worst_case_info(t["text"])[0] for t in st.DEFAULT_TEMPLATES)
    assert st.SHORT_TEMPLATE in st.DEFAULT_TEMPLATES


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
    assert st.worst_case_info("Chào bạn")[0] == len("Chao ban")   # tính theo bản đã bỏ dấu


def test_short_names():
    assert st.short_names("Nguyen Thi Thanh Huong") == ["Thanh Huong", "Huong"]
    assert st.short_names("Thanh Huong") == ["Huong"]
    assert st.short_names("Huong") == []
    assert st.short_names("") == []


def test_auto_template():
    tpls = [dict(t) for t in st.DEFAULT_TEMPLATES]
    assert st.auto_template(tpls, 5)["name"] == st.SHORT_TEMPLATE["name"]
    assert st.auto_template(tpls, -3)["name"] == "Nhắc trước hạn"
    assert st.auto_template(tpls, 0)["name"] == "Đến hạn hôm nay"
    assert st.auto_template(tpls, None) is None
    no_short = [t for t in tpls if t["name"] != st.SHORT_TEMPLATE["name"]]
    assert st.auto_template(no_short, 5)["name"] == "Quá hạn nhẹ nhàng"
    assert st.auto_template([], 5) is None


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


def test_load_old_file_adds_defaults_once(tmp_path, monkeypatch):
    f = tmp_path / "sms_templates.json"
    monkeypatch.setattr(st, "TEMPLATES_FILE", f)
    monkeypatch.setattr(st, "APP_DIR", tmp_path)
    f.write_text(json.dumps([{"name": "Cu", "text": "abc"}]), encoding="utf-8")
    items = st.load()
    assert items[0] == {"name": "Cu", "text": "abc", "group": "normal"}
    assert len(items) == 1 + len(st.DEFAULT_TEMPLATES)
    st.save(items)
    assert len(st.load()) == len(items)   # lần sau có "group" -> không thêm lại


def test_load_bad_group_and_missing_file(tmp_path, monkeypatch):
    f = tmp_path / "sms_templates.json"
    monkeypatch.setattr(st, "TEMPLATES_FILE", f)
    assert len(st.load()) == len(st.DEFAULT_TEMPLATES)
    f.write_text(json.dumps([{"name": "A", "text": "x", "group": "weird"}, "junk"]), encoding="utf-8")
    assert st.load() == [{"name": "A", "text": "x", "group": "normal"}]
    f.write_text("not json", encoding="utf-8")
    assert len(st.load()) == len(st.DEFAULT_TEMPLATES)
