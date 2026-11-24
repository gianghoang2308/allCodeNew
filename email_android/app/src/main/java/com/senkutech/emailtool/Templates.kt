package com.senkutech.emailtool

/** Mẫu email: tiêu đề + nội dung chữ thường (html = true: mẫu HTML cũ chép từ bản PC). */
data class EmailTemplate(
    val name: String,
    val subject: String,
    val text: String,
    val html: Boolean = false,
    val group: String = "notice",
    val builtin: Boolean = false,
)

/** Port của email_templates.py (bản PC): biến {tên cột Excel}, nội dung -> HTML Times New Roman 12pt. */
object Tpl {
    val PLACEHOLDER_RE = Regex("\\{([^{}\\n]+)\\}")
    const val PLACEHOLDER_HINT = "Gõ {tên cột Excel} để điền thông tin khách, ví dụ {ten} {hd} {dpd} {han} {min} {dn} {lh}"
    private const val FONT_STYLE = "font-family:'Times New Roman',Times,serif; font-size:12pt; line-height:1.5; color:#000000;"

    /** Biến chuẩn -> các tên cột Excel chấp nhận (viết thường). */
    val FIELD_ALIASES: Map<String, List<String>> = linkedMapOf(
        "email" to listOf("email", "t24_email", "e-mail", "thư điện tử", "địa chỉ email"),
        "hoten" to listOf("hoten", "tên khách", "họ tên", "họ tên khách hàng", "họ và tên", "tên khách hàng", "khách hàng", "tên"),
        "mahd" to listOf("mahd", "thông tin khoản vay", "số khoản vay", "mã hợp đồng", "mã hđ", "số hợp đồng", "hợp đồng"),
        "makh" to listOf("makh", "mã khách hàng", "mã kh", "cif"),
        "han" to listOf("han", "hanthanhtoan", "hạn thanh toán", "hạn", "ngày đến hạn", "ngày thanh toán", "hạn tt"),
        "sotien" to listOf("sotien", "od", "số tiền", "số tiền thanh toán", "số tiền cần thanh toán", "số tiền thanh toán tối thiểu", "tiền"),
        "tongduno" to listOf("tongduno", "tổng dư nợ", "dư nợ", "tổng tiền quá hạn", "tổng nợ"),
        "noidung" to listOf("noidung", "nội dung", "ghi chú"),
        "songay" to listOf("songay", "dpd ld", "dpd_ld", "số ngày quá hạn", "số ngày quá hạ", "so ngay qua han", "dpd", "số ngày"),
        "sdt" to listOf("sdt", "t24_mobile", "mobile", "sđt", "số điện thoại", "điện thoại", "phone"),
        "lh" to listOf("lh", "sđt liên hệ", "sdt liên hệ", "số điện thoại liên hệ", "sđt người nhận liên lạc", "liên hệ"),
    )

    const val DEFAULT_CONTACT_PHONE = "0964.598.194"
    /** Tên ngắn dùng trong mẫu (giống tool máy tính). */
    val SHORT_FIELD_ALIASES = mapOf("ten" to "hoten", "hd" to "mahd", "dpd" to "songay", "min" to "sotien", "dn" to "tongduno")

    /** Hạn thanh toán suy ra từ số ngày quá hạn (hôm nay - số ngày), dd/MM/yyyy; null nếu không phải số. */
    fun deriveDue(songay: String?, today: java.time.LocalDate = java.time.LocalDate.now()): String? {
        val m = Regex("""^\s*(\d+)(?:[.,]0+)?\s*$""").find(songay ?: "") ?: return null
        return today.minusDays(m.groupValues[1].toLong()).format(java.time.format.DateTimeFormatter.ofPattern("dd/MM/yyyy"))
    }

    /** Khớp gần đúng tên cột khi không trùng tên chuẩn (chạy sau khi đã khớp đúng mọi cột) — như bản PC. */
    val LOOSE_MATCH: Map<String, (String) -> Boolean> = mapOf(
        "email" to { h -> "email" in h || "thư" in h },
        "songay" to { h -> "số ngày" in h || "quá hạn" in h },
        "hoten" to { h -> "tên" in h },
        "mahd" to { h -> "hợp đồng" in h || "mã hđ" in h },
        "han" to { h -> "hạn" in h && "quá hạ" !in h && "số ngày" !in h },
        "sotien" to { h -> "tiền" in h },
        "noidung" to { h -> "nội dung" in h },
        "sdt" to { h -> "điện thoại" in h && "liên hệ" !in h },
        "makh" to { h -> "mã khách" in h || "mã kh" in h },
        "tongduno" to { h -> "dư nợ" in h || "tổng tiền" in h },
        "lh" to { h -> "liên hệ" in h || "liên lạc" in h },
    )

    val PLACEHOLDER_LABELS: Map<String, String> = linkedMapOf(
        "hoten" to "Tên khách", "mahd" to "Số hợp đồng", "han" to "Hạn thanh toán", "sotien" to "Số tiền",
        "songay" to "Số ngày quá hạn", "email" to "Email", "sdt" to "Số điện thoại", "noidung" to "Nội dung (Excel)",
        "makh" to "Mã khách hàng", "tongduno" to "Tổng tiền quá hạn", "lh" to "SĐT liên hệ",
    )
    val SAMPLE_VALUES = mapOf(
        "hoten" to "Nguyễn Văn A", "mahd" to "HD000123", "han" to "20/11/2026", "sotien" to "2.000.000",
        "email" to "khachhang@example.com", "noidung" to "Ghi chú mẫu", "songay" to "15", "sdt" to "0901234567",
        "makh" to "KH0001", "tongduno" to "5.000.000", "lh" to DEFAULT_CONTACT_PHONE,
    )
    /** Cột chỉ để quản lý, không thành biến/nút chèn. */
    val IGNORED_COLUMNS = setOf("stt", "tt", "trạng thái", "trang thai", "trangthai")
    /** Tiêu đề khi ô Nội dung là email riêng (không phải tên mẫu). */
    const val CUSTOM_SUBJECT = "Thông báo thanh toán hợp đồng {mahd}"
    const val CUSTOM_NAME = "Nội dung riêng (Excel)"

    /** Mẫu Excel chuẩn dùng chung cho các tool. */
    val STANDARD_HEADERS = listOf("STT", "Số hợp đồng", "Mã khách hàng", "Tên khách hàng", "Tổng tiền quá hạn", "Số ngày quá hạn",
        "Số tiền thanh toán tối thiểu", "Số điện thoại", "Email")
    val EXPORT_HEADERS = STANDARD_HEADERS + "Trạng thái"
    val DEFAULT_CHIPS: List<Pair<String, String>> = PLACEHOLDER_LABELS.toList()

    val GROUPS: Map<String, String> = linkedMapOf("notice" to "Thông báo", "request" to "Đề nghị thanh toán", "warning" to "Cảnh báo thanh toán")
    const val DEFAULT_GROUP = "notice"
    fun groupOf(g: String?): String = if (g != null && g in GROUPS) g else DEFAULT_GROUP

    /** Không có mẫu có sẵn: app bắt đầu trống, người dùng tự thêm mẫu của mình. */
    val DEFAULT_TEMPLATES: List<EmailTemplate> = emptyList()

    /**
     * Tên các mẫu có sẵn của các bản trước (đã bỏ). Chỉ dùng để nhận ra và xóa chúng (kể cả bản đã sửa nội dung)
     * khỏi file mẫu đã lưu; mẫu người dùng tự tạo với tên khác được giữ nguyên.
     */
    val RETIRED_BUILTIN_NAMES: Set<String> by lazy { setOf(
        "Thông báo khoản vay", "Cập nhật hợp đồng", "Thông tin quá hạn", "Chi tiết khoản vay", "Kiểm tra thanh toán",
        "Đề nghị thanh toán", "Khắc phục quá hạn", "Nhắc nghĩa vụ thanh toán", "Phản hồi kế hoạch thanh toán", "Ưu tiên xử lý nghĩa vụ",
        "Cảnh báo khoản vay", "Lưu ý tình trạng quá hạn", "Khẩn trương khắc phục", "Phản hồi tình trạng thanh toán", "Thông báo nghĩa vụ thanh toán",
        "Cảm ơn đã thanh toán", "VPB - Xác nhận đã thanh toán",
        "Nhắc trước hạn", "Đến hạn thanh toán", "Quá hạn (lần 1)", "Quá hạn kéo dài", "Thông báo cuối",
        "Quá hạn 1-10 ngày", "Quá hạn 11-20 ngày", "Quá hạn 21-30 ngày", "Quá hạn trên 30 ngày",
        "Hẹn ngày thanh toán", "Không liên lạc được", "Nhắc giữ cam kết", "Đã thanh toán một phần",
        "VPB - Thông báo đến hạn", "VPB - Cảnh báo quá hạn", "VPB - Quá hạn ảnh hưởng tín dụng", "VPB - Chưa ghi nhận thanh toán",
        "VPB - Thông báo cuối", "VPB - Nhắc trước hạn", "VPB - Quá hạn 1-10 ngày", "VPB - Vi phạm cam kết",
        "VPB - Không liên lạc được", "VPB - Thanh toán một phần",
    ).map { norm(it) }.toSet() }

    fun isRetiredBuiltin(name: String): Boolean = norm(name) in RETIRED_BUILTIN_NAMES

    /** Mẫu đọc từ file đã lưu: chỉ giữ mẫu người dùng tự tạo, bỏ mẫu có sẵn của bản cũ (kể cả bản đã sửa) và tên trùng. */
    fun userTemplates(items: List<EmailTemplate>): List<EmailTemplate> {
        val seen = HashSet<String>()
        return items.filter { !it.builtin && !isRetiredBuiltin(it.name) && norm(it.name).isNotEmpty() && seen.add(norm(it.name)) }
            .map { it.copy(builtin = false) }
    }

    private val SPACES = Regex("\\s+")
    fun norm(value: String?): String = (value ?: "").lowercase().trim().split(SPACES).filter { it.isNotEmpty() }.joinToString(" ")

    fun fieldFor(name: String): String? {
        val n = norm(name)
        if (n in FIELD_ALIASES) return n
        SHORT_FIELD_ALIASES[n]?.let { return it }
        return FIELD_ALIASES.entries.firstOrNull { n in it.value }?.key
    }

    fun sampleValue(name: String): String? = fieldFor(name)?.let { SAMPLE_VALUES[it] }

    /** 2000000 / 2000000.0 -> 2.000.000; 528.97 -> 529. Ô đã định dạng sẵn (2.000.000) giữ nguyên. */
    fun formatMoney(text: String): String {
        val t = text.trim()
        // Không nhận ".000": "500.000" là ô chữ đã định dạng (500 nghìn), không phải số thập phân 500.0
        if (!Regex("""\d+(\.\d{1,2}|\.\d{4,})?""").matches(t)) return text
        val n = java.math.BigDecimal(t).setScale(0, java.math.RoundingMode.HALF_UP).toPlainString()
        return n.reversed().chunked(3).joinToString(".").reversed()
    }

    /** Mẫu cũ dùng {{hoten}} -> {hoten}. */
    private val LEGACY = Regex("""\{\{\s*([^{}\n]+?)\s*\}\}""")
    fun legacyBraces(text: String): String = LEGACY.replace(text) { "{${it.groupValues[1]}}" }

    /** Thay {tên} bằng resolve(tên); null (không có cột) thì giữ nguyên {tên}. */
    fun fill(text: String, resolve: (String) -> String?): String =
        PLACEHOLDER_RE.replace(legacyBraces(text)) { m -> resolve(m.groupValues[1]) ?: m.value }

    fun unresolved(text: String, resolve: (String) -> String?): List<String> =
        PLACEHOLDER_RE.findAll(legacyBraces(text)).filter { resolve(it.groupValues[1]) == null }.map { it.value }.distinct().toList()

    fun missingValues(text: String, resolve: (String) -> String?): List<String> =
        PLACEHOLDER_RE.findAll(legacyBraces(text)).filter { resolve(it.groupValues[1]).isNullOrBlank() }
            .map { it.value }.distinct().toList()

    fun escapeHtml(s: String): String = buildString(s.length) {
        for (c in s) when (c) {
            '&' -> append("&amp;"); '<' -> append("&lt;"); '>' -> append("&gt;")
            '"' -> append("&quot;"); '\'' -> append("&#x27;"); else -> append(c)
        }
    }

    /** Nội dung chữ thường -> HTML: dòng trống tách đoạn, xuống dòng giữ nguyên; Times New Roman 12pt. */
    fun textToHtml(text: String): String {
        val paragraphs = text.replace("\r\n", "\n").trim().split(Regex("\n\\s*\n")).filter { it.isNotBlank() }
        val body = paragraphs.joinToString("\n") {
            "<p style=\"margin:0 0 12pt 0;\">" + escapeHtml(it.trim()).replace("\n", "<br>") + "</p>"
        }
        return "<!DOCTYPE html><html lang=\"vi\"><head><meta charset=\"UTF-8\"></head>" +
            "<body style=\"margin:0; padding:16px; background:#ffffff;\"><div style=\"$FONT_STYLE\">$body</div></body></html>"
    }

    fun renderHtml(t: EmailTemplate, resolve: (String) -> String?): String =
        if (t.html) fill(t.text) { n -> resolve(n)?.let(::escapeHtml) } else textToHtml(fill(t.text, resolve))

    fun renderPlain(t: EmailTemplate, resolve: (String) -> String?): String {
        var text = fill(t.text, resolve)
        if (t.html) {
            text = text.replace(Regex("(?is)<(head|style|script)\\b.*?</\\1>"), "").replace(Regex("<[^>]+>"), " ")
                .replace("&nbsp;", " ").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", "\"")
                .replace("&#x27;", "'").replace("&amp;", "&")
                .replace(Regex("[ \\t]+"), " ").replace(Regex("\\n\\s*\\n+"), "\n\n").trim()
        }
        return text
    }

    /** Tiêu đề đã điền biến, gộp xuống dòng thành dấu cách (ô Excel có Alt+Enter không làm hỏng email). */
    fun renderSubject(t: EmailTemplate, resolve: (String) -> String?): String =
        fill(t.subject, resolve).split(SPACES).filter { it.isNotEmpty() }.joinToString(" ")

    /** Số ngày quá hạn: lấy cột songay; không có thì (hôm nay - hạn thanh toán). null nếu không tính được. */
    fun daysOverdue(songay: String?, han: String?, today: java.time.LocalDate = java.time.LocalDate.now()): Int? {
        Regex("""^\s*(-?\d+)(?:[.,]0+)?\s*$""").find(songay ?: "")?.let { return it.groupValues[1].toInt() }
        val text = (han ?: "").trim()
        val due: java.time.LocalDate? = if (Regex("""\d{5}(?:\.0+)?""").matches(text)) {
            java.time.LocalDate.of(1899, 12, 30).plusDays(text.toDouble().toLong())   // số serial ngày của Excel
        } else {
            listOf("dd/MM/yyyy", "d/M/yyyy", "dd-MM-yyyy", "yyyy-MM-dd", "dd/MM/yy").firstNotNullOfOrNull { f ->
                runCatching { java.time.LocalDate.parse(text.take(10), java.time.format.DateTimeFormatter.ofPattern(f)) }.getOrNull()
            }
        }
        return due?.let { java.time.temporal.ChronoUnit.DAYS.between(it, today).toInt() }
    }

    /** Nhóm mẫu theo tuổi nợ: ≤10 ngày Thông báo, ≤30 Đề nghị, còn lại Cảnh báo. null nếu không biết số ngày. */
    fun groupForDays(days: Int?): String? = when {
        days == null -> null
        days <= 10 -> "notice"
        days <= 30 -> "request"
        else -> "warning"
    }

    /** Mẫu tự gán theo số ngày quá hạn (ô Nội dung trống): mẫu đầu tiên (người dùng tạo) thuộc nhóm tương ứng; nhóm chưa có mẫu -> null. */
    fun autoTemplate(templates: List<EmailTemplate>, days: Int?): EmailTemplate? {
        val group = groupForDays(days) ?: return null
        return templates.firstOrNull { it.group == group }
    }

    fun findTemplate(templates: List<EmailTemplate>, name: String?): EmailTemplate? {
        val n = norm(name)
        return if (n.isEmpty()) null else templates.firstOrNull { norm(it.name) == n }
    }

    private val EMAIL_RE = Regex("""^[^@\s]+@[^@\s]+\.[^@\s]+$""")
    fun isEmail(s: String) = EMAIL_RE.matches(s)
}
