package com.senkutech.emailtool

/** Mẫu email: tiêu đề + nội dung chữ thường (html = true: mẫu HTML cũ chép từ bản PC). */
data class EmailTemplate(val name: String, val subject: String, val text: String, val html: Boolean = false)

/** Port của email_templates.py (bản PC): biến {tên cột Excel}, nội dung -> HTML Times New Roman 12pt. */
object Tpl {
    val PLACEHOLDER_RE = Regex("\\{([^{}\\n]+)\\}")
    const val PLACEHOLDER_HINT = "Gõ {tên cột Excel} để điền thông tin khách, ví dụ {hoten} {mahd} {sotien} {han}"
    private const val FONT_STYLE = "font-family:'Times New Roman',Times,serif; font-size:12pt; line-height:1.5; color:#000000;"

    /** Biến chuẩn -> các tên cột Excel chấp nhận (viết thường). */
    val FIELD_ALIASES: Map<String, List<String>> = linkedMapOf(
        "email" to listOf("email", "t24_email", "e-mail", "thư điện tử", "địa chỉ email"),
        "hoten" to listOf("hoten", "tên khách", "họ tên", "họ tên khách hàng", "họ và tên", "tên khách hàng", "khách hàng", "tên"),
        "mahd" to listOf("mahd", "thông tin khoản vay", "số khoản vay", "mã hợp đồng", "mã hđ", "số hợp đồng", "hợp đồng"),
        "han" to listOf("han", "hanthanhtoan", "hạn thanh toán", "hạn", "ngày đến hạn", "ngày thanh toán", "hạn tt"),
        "sotien" to listOf("sotien", "od", "số tiền", "số tiền thanh toán", "số tiền cần thanh toán", "tiền"),
        "noidung" to listOf("noidung", "nội dung", "ghi chú"),
        "songay" to listOf("songay", "dpd ld", "dpd_ld", "số ngày quá hạn", "số ngày quá hạ", "so ngay qua han", "dpd", "số ngày"),
        "sdt" to listOf("sdt", "t24_mobile", "mobile", "sđt", "số điện thoại", "điện thoại", "phone"),
    )

    /** Khớp gần đúng tên cột khi không trùng tên chuẩn (chạy sau khi đã khớp đúng mọi cột) — như bản PC. */
    val LOOSE_MATCH: Map<String, (String) -> Boolean> = mapOf(
        "email" to { h -> "email" in h || "thư" in h },
        "songay" to { h -> "số ngày" in h || "quá hạn" in h },
        "hoten" to { h -> "tên" in h },
        "mahd" to { h -> "hợp đồng" in h || "mã hđ" in h },
        "han" to { h -> "hạn" in h && "quá hạ" !in h && "số ngày" !in h },
        "sotien" to { h -> "tiền" in h },
        "noidung" to { h -> "nội dung" in h },
        "sdt" to { h -> "điện thoại" in h },
    )

    val PLACEHOLDER_LABELS: Map<String, String> = linkedMapOf(
        "hoten" to "Tên khách", "mahd" to "Số hợp đồng", "han" to "Hạn thanh toán", "sotien" to "Số tiền",
        "songay" to "Số ngày quá hạn", "email" to "Email", "sdt" to "Số điện thoại", "noidung" to "Nội dung (Excel)",
    )
    val SAMPLE_VALUES = mapOf(
        "hoten" to "Nguyễn Văn A", "mahd" to "HD000123", "han" to "20/11/2026", "sotien" to "2.000.000",
        "email" to "khachhang@example.com", "noidung" to "Ghi chú mẫu", "songay" to "15", "sdt" to "0901234567",
    )
    /** Cột chỉ để quản lý, không thành biến/nút chèn. */
    val IGNORED_COLUMNS = setOf("stt", "tt", "trạng thái", "trang thai", "trangthai")
    /** Tiêu đề khi ô Nội dung là email riêng (không phải tên mẫu). */
    const val CUSTOM_SUBJECT = "Thông báo thanh toán hợp đồng {mahd}"
    const val CUSTOM_NAME = "Nội dung riêng (Excel)"

    /** Mẫu Excel chuẩn dùng chung cho các tool. */
    val STANDARD_HEADERS = listOf("Họ và tên", "Mã hợp đồng", "Số ngày quá hạn", "Số tiền thanh toán", "Số điện thoại",
        "Email", "Hạn thanh toán", "Nội dung")
    val EXPORT_HEADERS = STANDARD_HEADERS + "Trạng thái"
    val DEFAULT_CHIPS: List<Pair<String, String>> = PLACEHOLDER_LABELS.toList()

    val DEFAULT_TEMPLATES = listOf(
        EmailTemplate("Nhắc trước hạn",
            "Thông báo sắp đến hạn thanh toán hợp đồng {mahd}",
            "Kính gửi Quý khách {hoten},\n\nChúng tôi xin thông báo hợp đồng số {mahd} của Quý khách sẽ đến hạn thanh toán vào ngày {han}, với số tiền {sotien} đồng.\n\nQuý khách vui lòng sắp xếp thanh toán đúng hạn để tránh phát sinh phí phạt chậm trả. Xin chân thành cảm ơn Quý khách đã đồng hành cùng chúng tôi.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"),
        EmailTemplate("Đến hạn thanh toán",
            "Hợp đồng {mahd} đến hạn thanh toán ngày {han}",
            "Kính gửi Quý khách {hoten},\n\nHôm nay ({han}) là ngày đến hạn thanh toán của hợp đồng số {mahd}. Số tiền cần thanh toán: {sotien} đồng.\n\nKính đề nghị Quý khách hoàn tất thanh toán trong ngày. Trường hợp cần hỗ trợ, Quý khách vui lòng phản hồi email này để được hướng dẫn.\n\nNếu Quý khách đã thanh toán, xin vui lòng bỏ qua thông báo này.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"),
        EmailTemplate("Quá hạn (lần 1)",
            "Thông báo khoản thanh toán quá hạn - hợp đồng {mahd}",
            "Kính gửi Quý khách {hoten},\n\nTheo ghi nhận của chúng tôi, hợp đồng số {mahd} đã quá hạn thanh toán từ ngày {han}, số tiền chưa thanh toán là {sotien} đồng.\n\nĐề nghị Quý khách thanh toán sớm để hạn chế phát sinh phí phạt và lãi chậm trả theo hợp đồng. Nếu gặp khó khăn tạm thời, Quý khách vui lòng liên hệ lại để được tư vấn phương án thanh toán phù hợp.\n\nNếu Quý khách đã thanh toán, xin vui lòng bỏ qua thông báo này.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"),
        EmailTemplate("Quá hạn kéo dài",
            "Đề nghị thanh toán khoản quá hạn - hợp đồng {mahd}",
            "Kính gửi Quý khách {hoten},\n\nHợp đồng số {mahd} đến nay vẫn chưa được thanh toán dù đã quá hạn từ ngày {han}. Tổng số tiền cần thanh toán: {sotien} đồng.\n\nViệc chậm thanh toán kéo dài có thể ảnh hưởng tới lịch sử tín dụng của Quý khách. Kính đề nghị Quý khách thanh toán hoặc liên hệ với chúng tôi trong thời gian sớm nhất để thống nhất kế hoạch trả nợ.\n\nNếu Quý khách đã thanh toán, xin vui lòng bỏ qua thông báo này.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"),
        EmailTemplate("Thông báo cuối",
            "Thông báo lần cuối về nghĩa vụ thanh toán - hợp đồng {mahd}",
            "Kính gửi Quý khách {hoten},\n\nChúng tôi đã nhiều lần thông báo về khoản thanh toán quá hạn của hợp đồng số {mahd} (hạn thanh toán {han}, số tiền {sotien} đồng) nhưng chưa nhận được phản hồi.\n\nKính đề nghị Quý khách liên hệ và thực hiện nghĩa vụ thanh toán theo hợp đồng. Trường hợp không nhận được phản hồi, chúng tôi buộc phải xử lý khoản nợ theo các điều khoản của hợp đồng đã ký và quy định của pháp luật.\n\nNếu Quý khách đã thanh toán, xin vui lòng bỏ qua thông báo này.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"),
        EmailTemplate("Cảm ơn đã thanh toán",
            "Xác nhận thanh toán hợp đồng {mahd}",
            "Kính gửi Quý khách {hoten},\n\nChúng tôi đã nhận được khoản thanh toán cho hợp đồng số {mahd}. Xin chân thành cảm ơn Quý khách và chúc Quý khách nhiều sức khỏe, thành công.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"),
        EmailTemplate("Quá hạn 1-10 ngày",
            "Nhắc thanh toán khoản quá hạn - hợp đồng {mahd}",
            "Kính gửi Quý khách {hoten},\n\nHợp đồng số {mahd} của Quý khách hiện đã quá hạn thanh toán {songay} ngày, số tiền cần thanh toán là {sotien} đồng.\n\nQuý khách vui lòng thanh toán sớm để tránh phát sinh phí phạt và lãi chậm trả theo hợp đồng.\n\nNếu Quý khách đã thanh toán, xin vui lòng bỏ qua thông báo này.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"),
        EmailTemplate("Quá hạn 11-20 ngày",
            "Đề nghị thanh toán khoản quá hạn {songay} ngày - hợp đồng {mahd}",
            "Kính gửi Quý khách {hoten},\n\nHợp đồng số {mahd} đã quá hạn thanh toán {songay} ngày với số tiền {sotien} đồng.\n\nKính đề nghị Quý khách hoàn tất thanh toán trong ngày để không ảnh hưởng đến lịch sử tín dụng. Nếu cần hỗ trợ, Quý khách vui lòng phản hồi email này.\n\nNếu Quý khách đã thanh toán, xin vui lòng bỏ qua thông báo này.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"),
        EmailTemplate("Quá hạn 21-30 ngày",
            "Khoản vay sắp chuyển nhóm nợ quá hạn trên 30 ngày - hợp đồng {mahd}",
            "Kính gửi Quý khách {hoten},\n\nHợp đồng số {mahd} đã quá hạn {songay} ngày, số tiền chưa thanh toán là {sotien} đồng.\n\nKhi quá hạn trên 30 ngày, khoản vay sẽ bị chuyển sang nhóm nợ quá hạn và có thể ảnh hưởng đến khả năng vay vốn của Quý khách sau này. Kính đề nghị Quý khách thanh toán ngay để tránh trường hợp trên.\n\nNếu Quý khách đã thanh toán, xin vui lòng bỏ qua thông báo này.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"),
        EmailTemplate("Quá hạn trên 30 ngày",
            "Thông báo nợ quá hạn trên 30 ngày - hợp đồng {mahd}",
            "Kính gửi Quý khách {hoten},\n\nHợp đồng số {mahd} đã quá hạn {songay} ngày, tổng số tiền quá hạn là {sotien} đồng.\n\nKhoản nợ quá hạn có thể ảnh hưởng đến lịch sử tín dụng (CIC) của Quý khách. Kính đề nghị Quý khách thanh toán ngay hoặc liên hệ với chúng tôi để thống nhất kế hoạch trả nợ.\n\nNếu Quý khách đã thanh toán, xin vui lòng bỏ qua thông báo này.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"),
        EmailTemplate("Hẹn ngày thanh toán",
            "Đề nghị xác nhận ngày thanh toán - hợp đồng {mahd}",
            "Kính gửi Quý khách {hoten},\n\nHợp đồng số {mahd} hiện còn {sotien} đồng đã quá hạn {songay} ngày.\n\nQuý khách vui lòng phản hồi email này để xác nhận ngày thanh toán, chúng tôi sẽ ghi nhận và hỗ trợ Quý khách.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"),
        EmailTemplate("Không liên lạc được",
            "Chưa liên lạc được với Quý khách - hợp đồng {mahd}",
            "Kính gửi Quý khách {hoten},\n\nChúng tôi đã nhiều lần gọi điện về khoản thanh toán quá hạn {sotien} đồng của hợp đồng số {mahd} nhưng chưa liên lạc được với Quý khách.\n\nQuý khách vui lòng gọi lại hoặc phản hồi email này trong thời gian sớm nhất.\n\nNếu Quý khách đã thanh toán, xin vui lòng bỏ qua thông báo này.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"),
        EmailTemplate("Nhắc giữ cam kết",
            "Nhắc lịch thanh toán đã cam kết - hợp đồng {mahd}",
            "Kính gửi Quý khách {hoten},\n\nCảm ơn Quý khách đã cam kết thanh toán hợp đồng số {mahd}. Chúng tôi xin nhắc Quý khách thanh toán số tiền {sotien} đồng đúng hẹn để tránh phát sinh thêm phí.\n\nNếu Quý khách đã thanh toán, xin vui lòng bỏ qua thông báo này.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"),
        EmailTemplate("Đã thanh toán một phần",
            "Xác nhận thanh toán một phần - hợp đồng {mahd}",
            "Kính gửi Quý khách {hoten},\n\nChúng tôi đã nhận được khoản thanh toán một phần cho hợp đồng số {mahd}. Số tiền quá hạn còn lại là {sotien} đồng.\n\nQuý khách vui lòng hoàn tất phần còn lại sớm để tránh phát sinh phí chậm trả. Xin cảm ơn Quý khách.\n\nTrân trọng,\nPHÒNG KẾ TOÁN"),
        EmailTemplate("VPB - Thông báo đến hạn",
            "Thông báo đến hạn thanh toán hợp đồng {mahd}",
            "THÔNG BÁO: Ông/Bà {hoten}, hợp đồng {mahd} đã đến hạn thanh toán ngày {han}. Số tiền cần thanh toán: {sotien} VNĐ. Đề nghị nghiêm túc thực hiện nghĩa vụ thanh toán đúng hạn, tránh phát sinh tình trạng quá hạn."),
        EmailTemplate("VPB - Cảnh báo quá hạn",
            "Cảnh báo quá hạn {songay} ngày - hợp đồng {mahd}",
            "CẢNH BÁO: Ông/Bà {hoten}, hợp đồng {mahd} đã quá hạn {songay} ngày. Số tiền chưa thanh toán: {sotien} VNĐ. Yêu cầu khẩn trương xử lý khoản quá hạn và phản hồi kế hoạch thanh toán ngay trong hôm nay."),
        EmailTemplate("VPB - Quá hạn ảnh hưởng tín dụng",
            "Khoản quá hạn ảnh hưởng lịch sử tín dụng - hợp đồng {mahd}",
            "Ông/Bà {hoten}, tình trạng quá hạn {songay} ngày của hợp đồng {mahd} vẫn chưa được xử lý. Việc tiếp tục chậm thanh toán có thể ảnh hưởng đến lịch sử tín dụng. Đề nghị thanh toán {sotien} VNĐ ngay và chủ động liên hệ bộ phận quản lý khoản vay."),
        EmailTemplate("VPB - Chưa ghi nhận thanh toán",
            "Chưa ghi nhận thanh toán - hợp đồng {mahd}",
            "Ông/Bà {hoten}, bộ phận quản lý khoản vay chưa ghi nhận thanh toán hợp đồng {mahd}. Đề nghị Quý khách không tiếp tục trì hoãn, chủ động phản hồi tình trạng thanh toán và phương án xử lý khoản tiền {sotien} VNĐ. Hotline: 0964.599.199."),
        EmailTemplate("VPB - Thông báo cuối",
            "THÔNG BÁO CUỐI - hợp đồng {mahd} quá hạn {songay} ngày",
            "THÔNG BÁO CUỐI: Ông/Bà {hoten}, hợp đồng {mahd} đang quá hạn {songay} ngày, số tiền cần thanh toán {sotien} VNĐ. Đề nghị khẩn trương hoàn thành nghĩa vụ thanh toán hoặc liên hệ để được hướng dẫn. Trường hợp tiếp tục không thực hiện, khoản vay sẽ được xem xét xử lý theo hợp đồng và quy định hiện hành."),
        EmailTemplate("VPB - Nhắc trước hạn",
            "Nhắc lịch thanh toán ngày {han} - hợp đồng {mahd}",
            "NHẮC HẠN: Ông/Bà {hoten}, hợp đồng {mahd} sẽ đến hạn thanh toán ngày {han}, số tiền {sotien} VNĐ. Đề nghị chuẩn bị và thanh toán đúng hạn để tránh phát sinh phí phạt chậm trả."),
        EmailTemplate("VPB - Quá hạn 1-10 ngày",
            "Hợp đồng {mahd} đã quá hạn {songay} ngày",
            "Ông/Bà {hoten}, hợp đồng {mahd} đã quá hạn {songay} ngày, số tiền chưa thanh toán {sotien} VNĐ. Đề nghị thanh toán ngay để tránh phát sinh phí phạt và lãi chậm trả."),
        EmailTemplate("VPB - Vi phạm cam kết",
            "Chưa thực hiện cam kết thanh toán - hợp đồng {mahd}",
            "Ông/Bà {hoten}, đến nay chưa ghi nhận khoản thanh toán {sotien} VNĐ của hợp đồng {mahd} theo cam kết. Đề nghị thực hiện ngay trong hôm nay và phản hồi kết quả thanh toán."),
        EmailTemplate("VPB - Không liên lạc được",
            "Đề nghị liên hệ lại về hợp đồng {mahd}",
            "Ông/Bà {hoten}, bộ phận quản lý khoản vay đã nhiều lần liên hệ về hợp đồng {mahd} (quá hạn {songay} ngày, {sotien} VNĐ) nhưng chưa liên lạc được. Đề nghị Quý khách chủ động liên hệ lại ngay."),
        EmailTemplate("VPB - Thanh toán một phần",
            "Ghi nhận thanh toán một phần - hợp đồng {mahd}",
            "Ông/Bà {hoten}, đã ghi nhận một phần thanh toán hợp đồng {mahd}. Số tiền còn lại {sotien} VNĐ cần được thanh toán sớm để chấm dứt tình trạng quá hạn."),
        EmailTemplate("VPB - Xác nhận đã thanh toán",
            "Xác nhận thanh toán - hợp đồng {mahd}",
            "Ông/Bà {hoten}, đã ghi nhận thanh toán hợp đồng {mahd}. Cảm ơn Quý khách đã hợp tác."),
    )

    private val SPACES = Regex("\\s+")
    fun norm(value: String?): String = (value ?: "").lowercase().trim().split(SPACES).filter { it.isNotEmpty() }.joinToString(" ")

    fun fieldFor(name: String): String? {
        val n = norm(name)
        if (n in FIELD_ALIASES) return n
        return FIELD_ALIASES.entries.firstOrNull { n in it.value }?.key
    }

    fun sampleValue(name: String): String? = fieldFor(name)?.let { SAMPLE_VALUES[it] }

    /** 2000000 / 2000000.0 -> 2.000.000; 528.97 -> 529. Ô đã định dạng sẵn (2.000.000) giữ nguyên. */
    fun formatMoney(text: String): String {
        val t = text.trim()
        if (!Regex("""\d+(\.\d{1,2}|\.\d{4,}|\.0+)?""").matches(t)) return text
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

    /** Tên mẫu tự gán theo số ngày quá hạn (ô Nội dung trống). Ưu tiên mẫu VPB, chưa có thì dùng mẫu cũ. */
    fun autoTemplateNames(days: Int?): List<String> = when {
        days == null -> emptyList()
        days < 0 -> listOf("VPB - Nhắc trước hạn", "Nhắc trước hạn")
        days == 0 -> listOf("VPB - Thông báo đến hạn", "Đến hạn thanh toán")
        days <= 10 -> listOf("VPB - Quá hạn 1-10 ngày", "Quá hạn (lần 1)")
        days <= 30 -> listOf("VPB - Cảnh báo quá hạn", "Quá hạn (lần 1)")
        days <= 90 -> listOf("VPB - Quá hạn ảnh hưởng tín dụng", "Quá hạn kéo dài")
        else -> listOf("VPB - Thông báo cuối", "Thông báo cuối")
    }

    fun autoTemplate(templates: List<EmailTemplate>, days: Int?): EmailTemplate? =
        autoTemplateNames(days).firstNotNullOfOrNull { findTemplate(templates, it) }

    fun findTemplate(templates: List<EmailTemplate>, name: String?): EmailTemplate? {
        val n = norm(name)
        return if (n.isEmpty()) null else templates.firstOrNull { norm(it.name) == n }
    }

    private val EMAIL_RE = Regex("""^[^@\s]+@[^@\s]+\.[^@\s]+$""")
    fun isEmail(s: String) = EMAIL_RE.matches(s)
}
