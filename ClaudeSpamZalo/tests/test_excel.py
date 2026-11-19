from datetime import date, datetime

import pandas as pd
import pytest

import config as cfg
import templates
from data_store import (ContactStore, days_overdue, format_date, format_money, is_valid_phone,
                        normalize_phone, template_for_days)


@pytest.fixture
def xlsx(tmp_path):
    path = tmp_path / "ds.xlsx"
    pd.DataFrame({
        "STT": [1, 2, 3],
        "SĐT": [912345678, "0987654321", "123"],
        "Họ tên": ["Nguyễn A", "Trần B", "Lê C"],
        "Mã hợp đồng": ["HD1", "HD2", "HD3"],
        "Hạn thanh toán": [datetime(2026, 11, 20), datetime(2026, 11, 1), "05/10/2026"],
        "Số tiền": [2000000, "500.000", 528.97],
        "Tổng dư nợ": [10000000, 2000000, 1000000],
        "Địa chỉ": ["Hà Nội", "HCM", None],
        "Nội dung": ["VPB TB", "", "Tin riêng {hoten} ở {Địa chỉ} {khongco}"],
    }).to_excel(path, index=False)
    return path


def test_load_formats_fields(xlsx):
    s = ContactStore()
    s.load(str(xlsx))
    assert len(s) == 3
    assert s.phone(0) == "0912345678"   # mất số 0 đầu khi Excel lưu dạng số
    assert s.field(0, "han") == "20/11/2026"
    assert s.field(0, "sotien") == "2.000.000"
    assert s.field(1, "sotien") == "500.000"   # ô chữ đã định dạng: giữ nguyên (trước đây thành "500")
    assert s.field(2, "sotien") == "529"
    assert s.field(0, "tongduno") == "10.000.000"
    assert s.value(0, "dn") == "10.000.000"
    assert s.status(0) == cfg.STATUS_PENDING
    assert s.value(0, "Địa chỉ") == "Hà Nội"
    assert s.value(2, "Địa chỉ") == ""
    assert s.value(0, "khongco") is None


def test_render_and_unresolved(xlsx):
    s = ContactStore()
    s.load(str(xlsx))
    assert s.render_message(2) == "Tin riêng Lê C ở  {khongco}"
    assert s.unresolved(2) == ["{Địa chỉ}", "{khongco}"]
    chips = dict(s.placeholder_chips())
    assert "hoten" in chips and "Địa chỉ" in chips and "STT" not in chips


def test_auto_assign(xlsx):
    s = ContactStore()
    s.load(str(xlsx))
    # Không phụ thuộc templates.json người dùng đang có (mẫu trong đó đổi/xóa được): mẫu mặc định + 1 mẫu "VPB TB"
    tpls = [dict(t) for t in templates.DEFAULT_TEMPLATES] + [{"name": "VPB TB", "text": "Mẫu VPB {hoten}", "group": "notice"}]
    n = s.auto_assign(tpls)
    # dòng 0 ghi tên mẫu "VPB TB" -> nội dung mẫu; dòng 1 trống -> theo tuổi nợ; dòng 2 chữ riêng giữ nguyên
    assert n == 2
    assert s.message(0) == next(t["text"] for t in tpls if t["name"] == "VPB TB")
    assert s.message(1) != ""
    assert s.message(2).startswith("Tin riêng")


def test_status_save_reload(xlsx):
    s = ContactStore()
    s.load(str(xlsx))
    s.set_status(0, cfg.STATUS_OK)
    s.set_status(1, cfg.STATUS_NOT_FOUND)
    s.set_status(2, cfg.STATUS_SENDING)
    s.set_message(1, "Mới {hoten}")
    assert s.save()
    s2 = ContactStore()
    s2.load(str(xlsx))
    assert s2.status(0) == cfg.STATUS_OK
    assert s2.status(1) == cfg.STATUS_PENDING
    assert s2.status_text(1) == f"{cfg.STATUS_PENDING} ({cfg.STATUS_NOT_FOUND})"
    # đang gửi dở lúc tắt tool -> Chưa gửi + lý do
    assert s2.status(2) == cfg.STATUS_PENDING and "Bị dừng" in s2.status_text(2)
    assert s2.message(1) == "Mới {hoten}"
    headers = list(pd.read_excel(xlsx, dtype=str).columns)
    assert "Họ tên" in headers and "Trạng thái" in headers and "Thông báo" in headers
    assert "SĐT" in headers   # tiêu đề gốc giữ nguyên


def test_export_to_other_path_and_failure(xlsx, tmp_path):
    s = ContactStore()
    s.load(str(xlsx))
    out = tmp_path / "out" / "x.xlsx"
    out.parent.mkdir()
    assert s.save(str(out)) and out.exists()
    assert s.path == xlsx   # xuất file khác không đổi file đang làm việc
    assert not s.save(str(tmp_path / "missing_dir" / "y.xlsx"))
    assert not list(out.parent.glob(".x.*"))   # không để lại file tạm


def test_legacy_status_values(tmp_path):
    path = tmp_path / "old.xlsx"
    pd.DataFrame({"sdt": ["0901234567", "0901234568", "0901234569"],
                  "Trạng thái": ["Thành công", "Không tìm thấy", None]}).to_excel(path, index=False)
    s = ContactStore()
    s.load(str(path))
    assert s.status(0) == cfg.STATUS_OK
    assert s.status_text(1) == f"{cfg.STATUS_PENDING} (Không tìm thấy)"
    assert s.status(2) == cfg.STATUS_PENDING


@pytest.mark.parametrize("value,expected", [
    ("2000000", "2.000.000"), ("2000000.0", "2.000.000"), ("528.97", "529"),
    ("500.000", "500.000"), ("2.000.000", "2.000.000"), ("1.5", "2"), ("abc", "abc"),
])
def test_format_money(value, expected):
    assert format_money(value) == expected


def test_small_helpers():
    assert is_valid_phone("090 123 4567") and not is_valid_phone("12345") and not is_valid_phone("")
    assert normalize_phone("912345678.0") == "0912345678"
    assert format_date("2026-11-20 00:00:00") == "20/11/2026" and format_date("abc") == "abc"
    assert days_overdue("15", "") == 15
    assert days_overdue("", "01/11/2026", today=date(2026, 11, 8)) == 7
    assert days_overdue("", "46000", today=date(1899, 12, 30)) == -46000
    assert days_overdue("", "") is None
    tpls = templates.load()
    assert template_for_days(-3, tpls)["group"] == "notice"
    assert template_for_days(45, tpls)["group"] == "warning"
    assert template_for_days(None, tpls) is None
