"""Cô lập test: mọi file dữ liệu (accounts, templates, license, log, profile) trỏ vào thư mục tạm,
mạng bị chặn (gọi urlopen thật -> lỗi ngay), không bao giờ chạm Zalo / Supabase / zalo_profiles thật."""
import sys
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config as cfg  # noqa: E402


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    base = tmp_path / "base"
    base.mkdir()
    appdata = tmp_path / "appdata"
    monkeypatch.setattr(cfg, "BASE_DIR", base)
    monkeypatch.setattr(cfg, "DATA_DIR", appdata)
    monkeypatch.setattr(cfg, "LEGACY_DATA_DIR", base)
    monkeypatch.setattr(cfg, "PROFILE_DIR", str(appdata / "zalo_profile"))
    monkeypatch.setattr(cfg, "ACCOUNTS_FILE", appdata / "accounts.json")
    monkeypatch.setattr(cfg, "TEMPLATES_FILE", base / "templates.json")
    monkeypatch.setattr(cfg, "LOG_FILE", base / "zalo_sender.log")
    monkeypatch.setattr(cfg, "EXPORT_DIR", base / "File Excel")
    monkeypatch.setattr(cfg, "APPDATA_DIR", appdata)
    monkeypatch.setattr(cfg, "LICENSE_FILE", appdata / "license.json")
    monkeypatch.setattr(cfg, "LEGACY_LICENSE_FILE", base / "license.json")

    def no_network(*a, **k):
        raise AssertionError("Test không được gọi mạng thật")
    monkeypatch.setattr(urllib.request, "urlopen", no_network)

    import licensing
    monkeypatch.setattr(licensing, "_offline_until", 0.0)
    return base
