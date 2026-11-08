"""Chuyển giao diện sáng/tối (theme_fx): lưu lựa chọn, ảnh giả lập màu mới."""
import pytest
import numpy as np
from PIL import Image

import theme_fx


def test_theme_saved_and_loaded(tmp_path):
    path = tmp_path / "ZaloTool" / "ui_settings.json"
    assert theme_fx.load_theme(path) == "dark"            # chưa có file -> mặc định tối
    theme_fx.save_theme(path, "light")                    # tự tạo thư mục
    assert theme_fx.load_theme(path) == "light"
    path.write_text("{hỏng", encoding="utf-8")
    assert theme_fx.load_theme(path) == "dark"            # file hỏng không làm crash tool
    path.write_text('{"theme": "tím"}', encoding="utf-8")
    assert theme_fx.load_theme(path) == "dark"


def test_synth_inverts_gray_keeps_buttons_and_button_text():
    a = np.full((50, 120, 3), 36, np.uint8)           # nền tối
    a[5:35, 5:55] = (31, 106, 165)                    # nút xanh
    a[5:35, 59:115] = (39, 174, 96)                   # nút xanh lá sát bên, khe 4 điểm
    a[14:26, 20:28] = 235                             # 1 chữ trắng trên nút
    a[40:44, 5:20] = 220                              # chữ trắng trên nền
    out = np.asarray(theme_fx.synth_theme_image(Image.fromarray(a)))
    assert out[2, 2].tolist() == [235, 235, 235]      # nền tối -> sáng
    assert out[30, 10].tolist() == [31, 106, 165]     # nút giữ màu
    assert out[20, 24].tolist() == [235, 235, 235]    # chữ trên nút vẫn trắng
    assert out[20, 57].tolist() == [235, 235, 235]    # khe nền giữa 2 nút vẫn đảo
    assert out[42, 10].tolist() == [51, 51, 51]       # chữ trên nền -> tối
    back = np.asarray(theme_fx.synth_theme_image(Image.fromarray(out)))
    assert back[2, 2].tolist() == [36, 36, 36]        # đảo 2 lần ra lại ảnh cũ


def test_synth_cleartype_text_fully_inverted():
    a = np.full((20, 40, 3), 36, np.uint8)
    a[8:12, 10:30] = 220                              # nét chữ trắng
    a[8:12, 9] = (220, 120, 60)                       # viền màu ClearType 1 điểm 2 bên
    a[8:12, 30] = (60, 120, 220)
    out = np.asarray(theme_fx.synth_theme_image(Image.fromarray(a)))
    assert out[10, 20].tolist() == [51, 51, 51]       # lõi chữ đảo thành tối
    assert out[10, 9].tolist() != [220, 120, 60]      # viền mỏng cũng đảo


def test_theme_fx_same_as_email_tool():
    """theme_fx.py dùng chung cho tool Zalo và Email (2 bản copy): sửa 1 bên thì phải chép sang bên kia."""
    from pathlib import Path
    here = Path(__file__).resolve().parents[1]
    other = here.parent / "SendingEmail" / "theme_fx.py"
    if not other.exists():
        pytest.skip("không có thư mục SendingEmail cạnh ClaudeSpamZalo")
    assert (here / "theme_fx.py").read_bytes() == other.read_bytes(), \
        "ClaudeSpamZalo/theme_fx.py và SendingEmail/theme_fx.py đã lệch nhau"
