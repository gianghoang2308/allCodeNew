package com.senkutech.emailtool

/** Mẫu dùng trong test (app không còn mẫu có sẵn: người dùng tự tạo). 2 mẫu Thông báo, 1 Đề nghị, 1 Cảnh báo. */
private const val SAMPLE_BODY = "Kinh gui Quy khach {ten},\n\nHop dong {hd} qua han {dpd} ngay, han {han}.\n" +
    "So tien toi thieu: {min} VND. Tong tien qua han: {dn} VND.\n\nLien he: {lh}.\n\nTran trong,\nVPBank"

val SAMPLE_TEMPLATES = listOf(
    EmailTemplate("Mẫu TB 1", "Thong bao hop dong {hd}", SAMPLE_BODY, group = "notice"),
    EmailTemplate("Mẫu TB 2", "Cap nhat hop dong {hd}", SAMPLE_BODY, group = "notice"),
    EmailTemplate("Mẫu ĐN", "De nghi thanh toan hop dong {hd}", SAMPLE_BODY, group = "request"),
    EmailTemplate("Mẫu CB", "Canh bao qua han hop dong {hd}", SAMPLE_BODY, group = "warning"),
)
