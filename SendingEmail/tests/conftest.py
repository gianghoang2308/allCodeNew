"""Cô lập test: HOME/APPDATA trỏ vào thư mục tạm TRƯỚC khi import tool (không đụng smtp.json, license.json thật),
chặn mọi kết nối mạng / SMTP thật."""
import os
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="emailtool_test_"))
os.environ["USERPROFILE"] = str(_TMP)
os.environ["HOME"] = str(_TMP)
os.environ["APPDATA"] = str(_TMP / "AppData")
for k in ("SMTP_USER", "SMTP_PASS", "FROM_NAME"):
    os.environ.pop(k, None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import smtplib  # noqa: E402
import urllib.request  # noqa: E402


def _blocked(*_a, **_k):
    raise AssertionError("Test không được gọi mạng / SMTP thật")


urllib.request.urlopen = _blocked
smtplib.SMTP_SSL = _blocked
smtplib.SMTP = _blocked
