"""Source-owned Gmail notice templates, independent from the SMS/Zalo library."""

EMAIL_GROUPS = {
    "notice": "Thông báo",
    "request": "Đề nghị",
    "warning": "Cảnh báo",
}


# Không còn mẫu có sẵn: người dùng tự thêm mẫu trong tool
DEFAULT_EMAIL_TEMPLATES: tuple[dict[str, str], ...] = ()
