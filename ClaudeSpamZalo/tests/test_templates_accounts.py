import json

import accounts
import config as cfg
import data_store
import templates
from data_store import PLACEHOLDER_RE, PLACEHOLDER_LABELS


# ---------------- templates ----------------
SAMPLE = [
    {"name": "TB riêng", "text": "Chào {hoten}, HĐ {mahd}\nDòng 2", "group": "notice"},
    {"name": "ĐN riêng", "text": "Đề nghị {hoten} trả {sotien}", "group": "request"},
    {"name": "CB riêng", "text": "Cảnh báo {hoten}", "group": "warning"},
]


def test_no_builtin_templates():
    from shared_notice_templates import DEFAULT_NOTICE_TEMPLATES, NOTICE_GROUPS
    assert templates.DEFAULT_TEMPLATES == [] and DEFAULT_NOTICE_TEMPLATES == ()
    assert not hasattr(templates, "restore_defaults")
    assert templates.GROUPS == NOTICE_GROUPS == {
        "notice": "Thông báo",
        "request": "Đề nghị",
        "warning": "Cảnh báo",
    }


def test_load_empty_when_missing():
    assert templates.load() == []


def test_save_load_roundtrip_unicode():
    items = [dict(t) for t in SAMPLE] + [{"name": "Mẫu Ư", "text": "Chào {hoten}\nDòng 2"}]
    templates.save(items)
    loaded = templates.load()
    assert loaded[:3] == SAMPLE
    assert loaded[-1] == {"name": "Mẫu Ư", "text": "Chào {hoten}\nDòng 2", "group": "notice"}
    assert "Mẫu Ư" in cfg.TEMPLATES_FILE.read_text(encoding="utf-8")
    templates.save([])
    assert templates.load() == []


def test_corrupt_or_wrong_type_gives_empty():
    cfg.TEMPLATES_FILE.write_text("{oops", encoding="utf-8")
    assert templates.load() == []
    cfg.TEMPLATES_FILE.write_text('{"a": 1}', encoding="utf-8")
    assert templates.load() == []


def test_old_builtin_entries_are_dropped():
    old = [
        {"builtin_id": "notice-1", "deleted": True},
        {"builtin_id": "notice-2", "name": "Đã sửa", "text": "x", "group": "notice"},
        {"deleted_builtin": "warning-1"},
        {"name": "Quá hạn", "text": "mẫu cũ"},   # LEGACY_DEFAULT_NAMES
        "junk",
        {"name": "Riêng", "text": "y", "group": "weird"},
    ]
    cfg.TEMPLATES_FILE.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    loaded = templates.load()
    assert loaded == [{"name": "Riêng", "text": "y", "group": "notice"}]
    templates.save(loaded + [{"name": "Lạ", "text": "z", "builtin_id": "x-1"}])
    saved = json.loads(cfg.TEMPLATES_FILE.read_text(encoding="utf-8"))
    assert saved == [{"name": "Riêng", "text": "y", "group": "notice"}]
    assert not any("builtin_id" in t or "deleted" in t for t in saved)


def test_template_placeholders_known():
    for t in SAMPLE:
        for m in PLACEHOLDER_RE.finditer(t["text"]):
            assert data_store.field_for(m.group(1)) in PLACEHOLDER_LABELS, (t["name"], m.group(0))


def test_shipped_templates_json_is_empty():
    shipped = cfg.Path(__file__).resolve().parent.parent / "templates.json"
    data = json.loads(shipped.read_text(encoding="utf-8"))
    assert data == []
    cfg.TEMPLATES_FILE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert templates.load() == []


# ---------------- accounts ----------------
def test_load_fills_defaults_and_saves():
    accs = accounts.load(5)
    assert [a["name"] for a in accs] == [f"Tài khoản {i}" for i in range(1, 6)]
    assert accs[0]["profile"] == "zalo_profile"
    profiles = [a["profile"] for a in accs]
    assert len(set(profiles)) == 5
    assert json.loads(cfg.ACCOUNTS_FILE.read_text(encoding="utf-8")) == accs


def test_fill_defaults_skips_existing_names():
    accs = [{"name": "Tài khoản 2", "profile": "p2"}]
    assert accounts.fill_defaults(accs, 3)
    assert len(accs) == 3
    assert len({a["name"].lower() for a in accs}) == 3


def test_load_keeps_existing_and_does_not_shrink():
    data = [{"name": f"A{i}", "profile": f"p{i}"} for i in range(7)]
    cfg.ACCOUNTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    cfg.ACCOUNTS_FILE.write_text(json.dumps(data), encoding="utf-8")
    assert accounts.load(3) == data


def test_migrate_legacy_copies_accounts_and_profiles():
    base = cfg.LEGACY_DATA_DIR
    data = [{"name": "Tài khoản 1", "profile": "zalo_profile", "uid": "123"},
            {"name": "Tài khoản 2", "profile": "zalo_profiles/acc_2"},
            {"name": "Xấu", "profile": "../ngoai"}]
    (base / "accounts.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    (base / "zalo_profile" / "Default").mkdir(parents=True)
    (base / "zalo_profile" / "Default" / "Cookies").write_text("c")
    (base / "zalo_profile" / "lockfile").write_text("")
    loaded = accounts.load(2)
    assert loaded == data
    assert (cfg.DATA_DIR / "zalo_profile" / "Default" / "Cookies").read_text() == "c"
    assert not (cfg.DATA_DIR / "zalo_profile" / "lockfile").exists()
    assert accounts.has_profile(loaded[0]) and not accounts.has_profile(loaded[1])
    assert (base / "zalo_profile" / "Default" / "Cookies").exists()   # chép, không xóa bản cũ
    # Lần sau không chuyển lại (đã có accounts.json ở DATA_DIR)
    assert not accounts.migrate_legacy()


def test_migrate_legacy_only_old_profile_dir():
    (cfg.LEGACY_DATA_DIR / "zalo_profile").mkdir()
    accs = accounts.load(1)
    assert accs[0]["profile"] == "zalo_profile" and accounts.has_profile(accs[0])


def test_migrate_legacy_nothing_to_move():
    assert not accounts.migrate_legacy()


def test_find_case_insensitive_and_profile_paths():
    accs = [{"name": "Tài Khoản X", "profile": "zalo_profiles/acc_1"}]
    assert accounts.find(accs, "tài khoản x") is accs[0]
    assert accounts.find(accs, "nope") is None
    assert accounts.profile_dir(accs[0]).startswith(str(cfg.DATA_DIR))
    assert not accounts.has_profile(accs[0])


def test_apply_and_delete_profile():
    acc = accounts.new_account("B")
    accounts.apply_profile(acc, {"zalo_name": "Zalo B", "uid": "1", "avatar": None})
    assert acc["zalo_name"] == "Zalo B"
    import os
    os.makedirs(accounts.profile_dir(acc))
    accounts.apply_profile(acc, {"zalo_name": "Zalo B", "uid": "1", "avatar": b"\xff\xd8"})
    assert accounts.avatar_path(acc).read_bytes() == b"\xff\xd8"
    accounts.delete_profile(acc)
    assert not accounts.has_profile(acc) and "zalo_name" not in acc and "uid" not in acc


def test_placeholder_name_keeps_real_name():
    acc = accounts.new_account("C")
    accounts.apply_profile(acc, {"zalo_name": "Nguyễn Văn C", "uid": "123456"})
    # Lần sau không đọc được tên thật -> giữ tên cũ
    accounts.apply_profile(acc, {"zalo_name": "Zalo 123456", "uid": "123456", "name_known": False})
    assert acc["zalo_name"] == "Nguyễn Văn C"
    # Tài khoản khác (uid khác) -> dùng tên tạm, không giữ tên của người cũ
    accounts.apply_profile(acc, {"zalo_name": "Zalo 999999", "uid": "999999", "name_known": False})
    assert acc["zalo_name"] == "Zalo 999999"
    # Chưa có tên -> tên tạm vẫn được ghi để biết là đã đăng nhập
    acc2 = accounts.new_account("D")
    accounts.apply_profile(acc2, {"zalo_name": "Zalo (không rõ tên)", "uid": "", "name_known": False})
    assert acc2["zalo_name"] == "Zalo (không rõ tên)"


def test_empty_uid_keeps_saved_uid():
    acc = accounts.new_account("E")
    accounts.apply_profile(acc, {"zalo_name": "Nguyễn Văn E", "uid": "555"})
    accounts.apply_profile(acc, {"zalo_name": "Zalo (không rõ tên)", "uid": "", "name_known": False})
    assert (acc["uid"], acc["zalo_name"]) == ("555", "Nguyễn Văn E")
