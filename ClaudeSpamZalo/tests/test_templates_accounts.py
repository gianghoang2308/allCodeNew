import json

import accounts
import config as cfg
import data_store
import templates
from data_store import PLACEHOLDER_RE, PLACEHOLDER_LABELS


# ---------------- templates ----------------
def test_load_defaults_when_missing():
    data = templates.load()
    assert len(data) == len(templates.DEFAULT_TEMPLATES)
    data[0]["text"] = "changed"   # bản sao, không sửa mẫu gốc
    assert templates.DEFAULT_TEMPLATES[0]["text"] != "changed"


def test_save_load_roundtrip_unicode():
    items = templates.load() + [{"name": "Mẫu Ư", "text": "Chào {hoten}\nDòng 2"}]
    templates.save(items)
    loaded = templates.load()
    assert loaded[:len(templates.DEFAULT_TEMPLATES)] == templates.DEFAULT_TEMPLATES
    assert loaded[-1] == {"name": "Mẫu Ư", "text": "Chào {hoten}\nDòng 2", "group": "notice"}
    assert "Mẫu Ư" in cfg.TEMPLATES_FILE.read_text(encoding="utf-8")


def test_corrupt_or_wrong_type_falls_back():
    cfg.TEMPLATES_FILE.write_text("{oops", encoding="utf-8")
    assert len(templates.load()) == len(templates.DEFAULT_TEMPLATES)
    cfg.TEMPLATES_FILE.write_text('{"a": 1}', encoding="utf-8")
    assert len(templates.load()) == len(templates.DEFAULT_TEMPLATES)


def test_unchanged_defaults_roundtrip():
    templates.save(templates.load())
    assert templates.load() == templates.DEFAULT_TEMPLATES


def test_default_templates_can_be_deleted_and_restored():
    templates.save([])   # xóa hết, kể cả mẫu mặc định
    assert templates.load() == []
    custom = {"name": "Riêng", "text": "x", "group": "notice"}
    templates.save(templates.restore_defaults([custom]))
    assert templates.load() == templates.DEFAULT_TEMPLATES + [custom]


def test_default_template_can_be_edited():
    items = templates.load()
    del items[1]
    items[0].update(name="Đã sửa", text="Nội dung mới {hoten}")
    templates.save(items)
    loaded = templates.load()
    assert len(loaded) == len(templates.DEFAULT_TEMPLATES) - 1
    assert loaded[0]["name"] == "Đã sửa" and loaded[0]["text"] == "Nội dung mới {hoten}"
    assert loaded[0]["builtin_id"] == templates.DEFAULT_TEMPLATES[0]["builtin_id"]
    assert templates.DEFAULT_TEMPLATES[1]["name"] not in [t["name"] for t in loaded]


def test_default_templates_valid():
    names = [t["name"] for t in templates.DEFAULT_TEMPLATES]
    assert len(names) == len(set(names)) == 15
    assert templates.GROUPS == {
        "notice": "Thông báo",
        "request": "Đề nghị",
        "warning": "Cảnh báo",
    }
    assert {g: sum(t["group"] == g for t in templates.DEFAULT_TEMPLATES) for g in templates.GROUPS} == {
        "notice": 5, "request": 5, "warning": 5,
    }
    for t in templates.DEFAULT_TEMPLATES:
        assert t["text"].strip() and "\n" in t["text"]
        assert "VPB TB" not in t["text"]
        for m in PLACEHOLDER_RE.finditer(t["text"]):
            assert data_store.field_for(m.group(1)) in PLACEHOLDER_LABELS, (t["name"], m.group(0))


def test_sms_zalo_use_the_same_source_templates():
    from shared_notice_templates import DEFAULT_NOTICE_TEMPLATES
    assert templates.DEFAULT_TEMPLATES == [dict(t) for t in DEFAULT_NOTICE_TEMPLATES]


def test_shipped_templates_json_parses():
    shipped = cfg.Path(__file__).resolve().parent.parent / "templates.json"
    data = json.loads(shipped.read_text(encoding="utf-8"))
    # Mỗi mục là mẫu (name + text) hoặc dấu "đã xóa mẫu mặc định" ({builtin_id, deleted})
    assert isinstance(data, list) and data
    assert all({"name", "text"} <= set(t) or (t.get("builtin_id") and t.get("deleted")) for t in data)
    cfg.TEMPLATES_FILE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    loaded = templates.load()
    assert loaded and all(t["name"] and t["text"] for t in loaded)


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
