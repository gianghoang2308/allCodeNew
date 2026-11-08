"""Lưu / đọc lựa chọn giao diện sáng tối của tool SMS."""
import theme_fx_qt as tfx


def test_theme_saved_and_loaded(tmp_path):
    path = tmp_path / "SMSExcelKDEConnect" / "ui_settings.json"
    assert tfx.load_theme(path) == "dark"            # chưa có file -> mặc định tối (như trước đây)
    tfx.save_theme(path, "light")                    # tự tạo thư mục
    assert tfx.load_theme(path) == "light"
    path.write_text("{hỏng", encoding="utf-8")
    assert tfx.load_theme(path) == "dark"            # file hỏng không làm crash tool
    path.write_text('{"theme": "tím"}', encoding="utf-8")
    assert tfx.load_theme(path) == "dark"


def test_mix_colors():
    assert tfx.ThemeTransition._mix((0, 0, 0), (200, 100, 50), 0.5) == (100, 50, 25)
