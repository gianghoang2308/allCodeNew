package com.senkutech.smstool

/** Mẫu dùng trong test (app không còn mẫu có sẵn: người dùng tự tạo). 2 mẫu Thông báo, 1 Đề nghị, 1 Cảnh báo. */
val SAMPLE_TEMPLATES = listOf(
    Template("Mẫu TB 1", "VPBank thong bao: {ten}, HD {hd} QH {dpd}ng. Han {han}; min {min}; du no {dn}. LH {lh}.", "notice"),
    Template("Mẫu TB 2", "VPBank cap nhat: {ten}, HD {hd} QH {dpd}ng. Han {han}; min {min}; du no {dn}. LH {lh}.", "notice"),
    Template("Mẫu ĐN", "VPBank de nghi: {ten}, HD {hd} QH {dpd}ng. Han {han}; min {min}; du no {dn}. LH {lh}.", "request"),
    Template("Mẫu CB", "VPBank canh bao: {ten}, HD {hd} QH {dpd}ng. Han {han}; min {min}; du no {dn}. LH {lh}.", "warning"),
)
