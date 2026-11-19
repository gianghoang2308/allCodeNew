"""Kiểm tra ô soạn tin Zalo: dán, gửi, gửi thiếu (không cần trình duyệt thật)."""
import pytest

import zalo_client
from zalo_client import PartialSend, ZaloClient, _letters, _marks


class FakeBox:
    """Ô soạn giả: giữ chữ đang có; Enter gửi đi theo kịch bản `on_enter`."""

    def __init__(self, page):
        self.page = page

    def click(self):
        pass

    def inner_text(self, timeout=None):
        return self.page.content

    def evaluate(self, script, text):
        if self.page.paste_raises:
            raise RuntimeError("paste not supported")
        self.page.content += self.page.paste_transform(text)


class FakeKeyboard:
    def __init__(self, page):
        self.page = page

    def press(self, key):
        p = self.page
        p.keys.append(key)
        if key == "Delete" and p.keys[-2:] == ["Control+A", "Delete"]:
            p.content = ""
        elif key == "Enter":
            p.content = p.on_enter.pop(0)(p.content) if p.on_enter else ""
            p.enters += 1

    def insert_text(self, text):
        self.page.content += text


class FakeLocator:
    def __init__(self, page):
        self.page = page

    @property
    def last(self):
        return self

    def element_handle(self, timeout=None):
        return self.page.box

    def inner_text(self, timeout=None):
        return self.page.content


class FakePage:
    def __init__(self, content="", on_enter=None, paste_raises=False, paste_transform=lambda t: t):
        self.content = content
        self.on_enter = list(on_enter or [])
        self.paste_raises = paste_raises
        self.paste_transform = paste_transform
        self.keys = []
        self.enters = 0
        self.box = FakeBox(self)
        self.keyboard = FakeKeyboard(self)

    def locator(self, sel):
        return FakeLocator(self)


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(zalo_client.time, "sleep", lambda s: None)
    t = [0.0]

    def mono():
        t[0] += 0.5
        return t[0]
    monkeypatch.setattr(zalo_client.time, "monotonic", mono)


def client(page):
    c = ZaloClient.__new__(ZaloClient)
    c.page = page
    return c


MSG = "Chào anh A\n\nVui lòng thanh toán trước ngày 20/11 :)"


def test_letters_ignores_spaces_nbsp_and_emoji():
    assert _letters("Chào anh  A :)") == "chàoanha"
    head, tail = _marks(MSG)
    assert head == _letters(MSG)[:20] and tail == _letters(MSG)[-20:]


def test_old_draft_is_cleared_before_paste():
    page = FakePage(content="phần tin cũ còn kẹt")
    client(page)._type_and_send(MSG)
    assert page.enters == 1
    assert page.keys[:2] == ["Control+A", "Delete"]


def test_paste_with_nbsp_and_emoji_is_not_retyped():
    # Zalo đổi khoảng trắng thành nbsp và ':)' thành ảnh: vẫn coi là dán thành công
    page = FakePage(paste_transform=lambda t: t.replace(" ", " ").replace(":)", ""))
    client(page)._type_and_send(MSG)
    assert page.keys.count("Shift+Enter") == 0


def test_fallback_typing_skips_blank_lines():
    page = FakePage(paste_raises=True)
    client(page)._type_and_send(MSG)
    assert page.keys.count("Shift+Enter") == 1   # 2 dòng có chữ -> 1 lần xuống dòng, bỏ dòng trống


def test_stuck_tail_is_sent_with_second_enter():
    tail_only = lambda c: c.split("\n")[-1]   # Zalo gửi đoạn đầu, đoạn cuối còn kẹt
    page = FakePage(on_enter=[tail_only])
    client(page)._type_and_send(MSG)
    assert page.enters == 2 and page.content == ""


def test_stuck_tail_that_wont_send_raises_partial_and_clears_box():
    tail_only = lambda c: c.split("\n")[-1]
    page = FakePage(on_enter=[tail_only, lambda c: c])
    with pytest.raises(PartialSend):
        client(page)._type_and_send(MSG)
    assert page.content == ""


def test_whole_message_stuck_is_not_sent_error():
    page = FakePage(on_enter=[lambda c: c])
    with pytest.raises(RuntimeError, match="không gửi tin"):
        client(page)._type_and_send(MSG)
    assert page.content == ""
