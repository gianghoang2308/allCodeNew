import json

import accounts
import config as cfg
import templates
from data_store import PLACEHOLDER_RE, PLACEHOLDER_LABELS


# ---------------- templates ----------------
def test_load_defaults_when_missing():
    data = templates.load()
    assert len(data) == len(templates.DEFAULT_TEMPLATES)
    data[0]["text"] = "changed"   # bản sao, không sửa mẫu gốc
    assert templates.DEFAULT_TEMPLATES[0]["text"] != "changed"


def test_save_load_roundtrip_unicode():
    items = [{"name": "Mẫu Ư", "text": "Chào {hoten}\nDòng 2"}]
    templates.save(items)
    assert templates.load() == items
    assert "Mẫu Ư" in cfg.TEMPLATES_FILE.read_text(encoding="utf-8")


def test_corrupt_or_wrong_type_falls_back():
    cfg.TEMPLATES_FILE.write_text("{oops", encoding="utf-8")
    assert len(templates.load()) == len(templates.DEFAULT_TEMPLATES)
    cfg.TEMPLATES_FILE.write_text('{"a": 1}', encoding="utf-8")
    assert len(templates.load()) == len(templates.DEFAULT_TEMPLATES)


def test_empty_list_is_respected():
    templates.save([])
    assert templates.load() == []


def test_default_templates_valid():
    names = [t["name"] for t in templates.DEFAULT_TEMPLATES]
    assert len(names) == len(set(names))
    for t in templates.DEFAULT_TEMPLATES:
        assert t["text"].strip()
        for m in PLACEHOLDER_RE.finditer(t["text"]):
            assert m.group(1) in PLACEHOLDER_LABELS, (t["name"], m.group(0))


def test_shipped_templates_json_parses():
    shipped = cfg.Path(__file__).resolve().parent.parent / "templates.json"
    data = json.loads(shipped.read_text(encoding="utf-8"))
    assert isinstance(data, list) and all({"name", "text"} <= set(t) for t in data)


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
    cfg.ACCOUNTS_FILE.write_text(json.dumps(data), encoding="utf-8")
    assert accounts.load(3) == data


def test_find_case_insensitive_and_profile_paths():
    accs = [{"name": "Tài Khoản X", "profile": "zalo_profiles/acc_1"}]
    assert accounts.find(accs, "tài khoản x") is accs[0]
    assert accounts.find(accs, "nope") is None
    assert accounts.profile_dir(accs[0]).startswith(str(cfg.BASE_DIR))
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
