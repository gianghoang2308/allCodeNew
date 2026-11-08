"""Cô lập test: HOME/APPDATA trỏ vào thư mục tạm TRƯỚC khi import tool (không đụng gateway.json, license.json thật),
chặn mọi kết nối mạng thật, Qt chạy offscreen."""
import os
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="smstool_test_"))
os.environ["USERPROFILE"] = str(_TMP)
os.environ["HOME"] = str(_TMP)
os.environ["APPDATA"] = str(_TMP / "AppData")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import urllib.request  # noqa: E402
import pytest  # noqa: E402


def _no_network(*_a, **_k):
    raise AssertionError("Test không được gọi mạng thật")


urllib.request.urlopen = _no_network


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])
