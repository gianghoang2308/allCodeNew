from openpyxl import Workbook
import pytest

import main
import sms_templates as st


def make_xlsx(path, header, rows):
    wb = Workbook()
    ws = wb.active
    ws.append(header)
    for r in rows:
        ws.append(r)
    wb.save(path)
    return path


# Không còn mẫu dựng sẵn: test tự định nghĩa mẫu mẫu.
TPLS = [
    {"name": "TB 1", "text": "VPBank thong bao: {ten}, HD {hd}. LH {lh}.", "group": "notice"},
    {"name": "DN 1", "text": "VPBank de nghi: {ten}, HD {hd}. LH {lh}.", "group": "request"},
    {"name": "CB 1", "text": "VPBank canh bao: {ten}, HD {hd}. LH {lh}.", "group": "warning"},
]
LONG_TEXT = "VPBank khan truong: {ten}, HD {hd} QH {dpd}ng. Han {han}; min {min}; du no {dn}. LH {lh}."


def test_aliases_phone_zero_and_formats(tmp_path):
    p = make_xlsx(tmp_path / "a.xlsx",
                  ["STT", "Họ và tên", "Số khoản vay", "T24_MOBILE", "DPD LD", "OD", "Địa chỉ", "Nội dung"],
                  [[1, "Nguyễn Văn An", "HD1", 912345678, 5, 2000000, "Ha Noi", "Chao {hoten} o {Địa chỉ}"],
                   [None, None, None, None, None, None, None, None],
                   [2, "Bình", "HD2", "0987654321", None, None, None, None]])
    rows, chips = main.load_excel(p, TPLS)
    assert len(rows) == 2
    a, b = rows
    assert a["phone"] == "0912345678" and a["name"] == "Nguyễn Văn An" and a["case"] == "HD1"
    assert a["amount"] == "2.000.000" and a["days"] == "5"
    assert a["template"] == "Excel"
    assert a["rendered"] == "Chao Nguyen Van An o Ha Noi"
    assert a["error"] == ""
    assert ("Địa chỉ", "Địa chỉ") in chips and not any(k == "STT" for k, _ in chips)
    assert b["phone"] == "0987654321"
    # không có số ngày / hạn -> không tự gán được mẫu -> lỗi chưa có nội dung
    assert b["message"] == "" and "Chưa có nội dung" in b["error"]


def test_load_skips_rows_without_customer_data_and_defaults_minimum_amount(tmp_path):
    p = make_xlsx(
        tmp_path / "blank.xlsx",
        ["Họ tên", "Mã hợp đồng", "Số điện thoại", "Số ngày quá hạn", "Số tiền thanh toán tối thiểu",
         "Nội dung", "Ghi chú"],
        [
            [None, None, None, None, None, None, "Dòng ghi chú thừa"],
            ["An", "HD1", "0912345678", 5, None, "Tối thiểu {min}, hạn {han}", None],
        ],
    )

    rows, _ = main.load_excel(p, TPLS)

    assert len(rows) == 1
    assert rows[0]["amount"] == "0"
    assert rows[0]["rendered"] == f"Toi thieu 0, han {st.derive_due('5')}"
    assert rows[0]["error"] == ""


def test_missing_required_columns(tmp_path):
    p = make_xlsx(tmp_path / "b.xlsx", ["Họ tên", "Email"], [["A", "a@b.c"]])
    with pytest.raises(ValueError, match="Số điện thoại"):
        main.load_excel(p, TPLS)
    p2 = make_xlsx(tmp_path / "c.xlsx", [], [])
    with pytest.raises(ValueError):
        main.load_excel(p2, TPLS)


def test_done_marks_and_auto_template(tmp_path):
    p = make_xlsx(tmp_path / "d.xlsx",
                  ["Họ tên", "Mã hợp đồng", "Số điện thoại", "Số ngày quá hạn", "Nội dung", "Trạng thái"],
                  [["A", "H1", "0911111111", 3, None, "Đã gửi"],
                   ["B", "H2", "0911111112", -2, None, "da gui"],
                   ["C", "H3", "0911111113", 0, None, "Chưa xác nhận"],
                   ["D", "H4", "0911111114", 10, "Cảnh báo phí phạt", "Chưa gửi"],
                   ["E", "H5", "0911111115", 10, None, "Đang gửi"],
                   ["F", "H6", "0911111116", 10, None, "Đã tới máy"],
                   ["G", "H7", "0911111117", 10, None, "Đã gửi đi"]])
    rows, _ = main.load_excel(p, TPLS)
    assert [r["status"] for r in rows[:3]] == ["Đã gửi", "Đã gửi", main.UNCONFIRMED]
    assert [r["selected"] for r in rows[:4]] == [False, False, False, True]
    assert [r["template"] for r in rows[:3]] == ["TB 1 (tự động)"] * 3
    assert rows[3]["template"] == "Excel"
    # file xuất giữa lúc đang gửi: "Đang gửi" = đã giao cho điện thoại -> không tự tích gửi lại
    assert rows[4]["status"] == main.UNCONFIRMED and rows[4]["selected"] is False
    # file kết quả bản mới: "Đã tới máy" / "Đã gửi đi" đọc lại đúng, không bị chọn gửi lại
    assert [main.sent_label(r["status"]) for r in rows[5:]] == ["Đã tới máy", "Đã gửi đi"]
    assert [r["selected"] for r in rows[5:]] == [False, False]
    assert all(r["rendered"] for r in rows)


def test_no_templates_leaves_rows_without_template(tmp_path):
    p = make_xlsx(tmp_path / "e.xlsx", ["Họ tên", "Mã hợp đồng", "Số điện thoại", "Số ngày quá hạn", "Nội dung"],
                  [["A", "H1", "0911111111", 3, None], ["B", "H2", "0911111112", 45, None],
                   ["C", "H3", "0911111113", 15, "Tin riêng"]])
    rows, _ = main.load_excel(p, [])
    assert [r["template"] for r in rows] == ["", "", "Excel"]
    assert rows[0]["message"] == "" and "Chưa có nội dung" in rows[0]["error"]
    # chỉ có mẫu Thông báo: dòng 45 ngày (Cảnh báo) để trống
    rows, _ = main.load_excel(p, TPLS[:1])
    assert [r["template"] for r in rows] == ["TB 1 (tự động)", "", "Excel"]


def make_row(name="Nguyễn Thị Thanh Hương", message=None, **fields):
    f = {"hoten": name, "mahd": "HD000000000123", "sotien": "1.999.999.999", "songay": "999", "sdt": "0912345678"}
    f.update(fields)
    return {"excel_row": 2, "phone": f["sdt"], "name": name, "case": f["mahd"], "due": "", "amount": f["sotien"],
            "days": f["songay"], "message": message, "fields": f, "template": "", "selected": True,
            "status": "Chưa gửi", "detail": ""}


def test_render_allows_messages_over_one_sms():
    name = "Nguyễn Thị Thanh Hương Lan Anh Phương Thảo Bảo Ngọc"   # tên rất dài
    r = make_row(name=name, message=LONG_TEXT, han="20/11/2026", tongduno="10.000.000")
    full = st.remove_accents(st.fill(r["message"], lambda n: main.row_value(r, n)))
    text = main.render_message(r)
    assert text == full
    assert "Bao Ngoc" in text
    assert st.sms_info(text)[1] > 1
    main.update_row_check(r)
    assert r["error"] == ""   # tin dài vẫn gửi được (máy tự ghép nhiều SMS)
    assert text == full


def test_render_keeps_full_name_when_fits():
    r = make_row(name="Trần Văn Bình", message="Chao {hoten}")
    assert main.render_message(r) == "Chao Tran Van Binh"


def test_update_row_check():
    r = make_row(message="Chao {hoten} {Địa chỉ}")
    main.update_row_check(r)
    assert "Không có cột: {Địa chỉ}" in r["error"]
    r = make_row(name="", message="x", sdt="123")
    r["phone"] = "123"
    main.update_row_check(r)
    assert "SĐT sai định dạng" in r["error"] and "Thiếu tên" in r["error"]


def test_sent_label():
    assert main.sent_label("Đã gửi") == "Đã gửi đi"
    assert main.sent_label("Đã nhận") == "Đã tới máy"
    assert main.sent_label(main.NOT_DELIVERED) == "Không tới máy"
    assert main.sent_label(main.UNCONFIRMED) == main.UNCONFIRMED
    assert main.sent_label("Đang chờ điện thoại") == "Đang gửi"
    assert main.sent_label("Thất bại") == "Chưa gửi"


def test_preview_text_matches_sent_text():
    """Khung xem trước dùng render_text giống hệt nội dung gửi."""
    r = make_row(name="Nguyễn Thị Thanh Hương Lan Anh Phương Thảo Bảo Ngọc", message=LONG_TEXT,
                 han="20/11/2026", tongduno="10.000.000")
    preview = main.render_text(LONG_TEXT, lambda n: main.row_value(r, n))
    assert preview == main.render_message(r) and st.sms_info(preview)[1] > 1


def test_sms_guard_allows_unicode_and_multiple_segments():
    assert main.validate_row("0912345678", "An", "HD1", "Xin chào bạn") == ""
    assert main.validate_row("0912345678", "An", "HD1", "x" * 161) == ""
