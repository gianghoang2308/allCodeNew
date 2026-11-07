package com.senkutech.smstool

import java.text.Normalizer

/** Port của sms_templates.py: điền biến {tên cột Excel}, đếm số tin, bỏ dấu tiếng Việt. */
data class Template(val name: String, val text: String)

object Tpl {
    val PLACEHOLDER_RE = Regex("\\{([^{}\\n]+)\\}")
    const val PLACEHOLDER_HINT = "Gõ {tên cột Excel} để điền thông tin khách, ví dụ {hoten} {mahd} {sotien} {han}"

    /** Biến chuẩn -> các tên cột Excel chấp nhận (viết thường). */
    val FIELD_ALIASES: Map<String, List<String>> = mapOf(
        "hoten" to listOf("hoten", "tên khách", "ten khach", "họ tên khách hàng", "ho ten khach hang", "họ tên", "ho ten", "họ và tên", "ho va ten",
            "tên người nhận", "ten nguoi nhan", "tên khách hàng", "khách hàng", "name"),
        "sdt" to listOf("sdt", "t24_mobile", "mobile", "sđt", "số điện thoại", "so dien thoai", "phone", "phone number", "điện thoại"),
        "mahd" to listOf("mahd", "thông tin khoản vay", "thong tin khoan vay", "số khoản vay", "mã hợp đồng", "ma hop dong", "mã hồ sơ", "ma ho so", "mã hđ", "số hợp đồng", "case id"),
        "han" to listOf("han", "hanthanhtoan", "hạn thanh toán", "han thanh toan", "hạn tt", "hạn", "ngày đến hạn", "due date"),
        "sotien" to listOf("sotien", "od", "số tiền", "so tien", "số tiền thanh toán", "so tien thanh toan", "số tiền cần thanh toán", "amount"),
        "songay" to listOf("songay", "dpd ld", "dpd_ld", "số ngày quá hạn", "so ngay qua han", "số ngày quá hạ", "so ngay qua ha", "số ngày", "dpd"),
        "email" to listOf("email", "t24_email", "e-mail", "địa chỉ email"),
        "noidung" to listOf("noidung", "nội dung", "noi dung", "nội dung tin nhắn", "noi dung tin nhan", "tin nhắn", "tin nhan", "message", "sms"),
    )
    /** Cột không phải thông tin khách (không thành biến {…}). */
    val IGNORED_COLUMNS = setOf("stt", "trạng thái", "trang thai")

    /** Mẫu Excel chuẩn dùng chung cho các tool. */
    val STANDARD_HEADERS = listOf("Họ và tên", "Mã hợp đồng", "Số ngày quá hạn", "Số tiền thanh toán", "Số điện thoại",
        "Email", "Hạn thanh toán", "Nội dung")
    /** File kết quả: mẫu chuẩn + cột Trạng thái. */
    val EXPORT_HEADERS = STANDARD_HEADERS + "Trạng thái"
    val PLACEHOLDER_LABELS: Map<String, String> = linkedMapOf(
        "hoten" to "Tên khách", "mahd" to "Số hợp đồng", "han" to "Hạn thanh toán", "sotien" to "Số tiền", "songay" to "Số ngày quá hạn",
        "sdt" to "SĐT",
    )
    val SAMPLE_VALUES = mapOf(
        "hoten" to "Nguyễn Văn A", "mahd" to "HD000123", "han" to "20/11/2026", "sotien" to "2.000.000", "songay" to "15", "sdt" to "0901234567",
    )
    val DEFAULT_CHIPS: List<Pair<String, String>> = PLACEHOLDER_LABELS.toList()

    val DEFAULT_TEMPLATES = listOf(
        Template("Nhắc trước hạn",
            "Kinh gui {hoten}, HD {mahd} se den han thanh toan ngay {han}, so tien {sotien}d. " +
                "Quy khach vui long thanh toan dung han. Tran trong!"),
        Template("Đến hạn",
            "Kinh gui {hoten}, hom nay {han} la ngay den han thanh toan HD {mahd}, so tien {sotien}d. " +
                "Neu da thanh toan xin bo qua tin nay. Tran trong!"),
        Template("Quá hạn",
            "Kinh gui {hoten}, HD {mahd} da qua han thanh toan tu ngay {han}, so tien {sotien}d. " +
                "De nghi Quy khach thanh toan som hoac lien he lai de duoc ho tro."),
        Template("Quá hạn kéo dài",
            "Kinh gui {hoten}, HD {mahd} van chua duoc thanh toan du da qua han tu {han} (so tien {sotien}d). " +
                "Vui long thanh toan hoac lien he de thong nhat ke hoach tra no."),
        Template("Thông báo cuối",
            "Kinh gui {hoten}, chung toi chua nhan duoc phan hoi ve khoan qua han {sotien}d cua HD {mahd}. " +
                "De nghi Quy khach lien he va thanh toan theo hop dong da ky."),
        Template("Cảm ơn đã thanh toán",
            "Cam on Quy khach {hoten} da thanh toan HD {mahd}. Chuc Quy khach mot ngay tot lanh!"),
        // Mẫu theo số ngày quá hạn (soạn từ dữ liệu Book1)
        Template("Quá hạn 1-10 ngày",
            "Kinh gui {hoten}, HD {mahd} qua han {songay} ngay, so tien {sotien}d. Vui long thanh toan som de tranh phat sinh phi phat. Tran trong!"),
        Template("Quá hạn 11-20 ngày",
            "Kinh gui {hoten}, HD {mahd} qua han {songay} ngay, so tien {sotien}d. De nghi thanh toan trong hom nay de khong anh huong lich su tin dung."),
        Template("Quá hạn 21-30 ngày",
            "Kinh gui {hoten}, HD {mahd} qua han {songay} ngay, so tien {sotien}d. Vui long thanh toan ngay de tranh chuyen sang no qua han tren 30 ngay."),
        Template("Quá hạn trên 30 ngày",
            "Kinh gui {hoten}, HD {mahd} qua han {songay} ngay, so tien {sotien}d. De nghi thanh toan ngay de tranh anh huong lich su tin dung (CIC)."),
        Template("Hẹn ngày thanh toán",
            "Kinh gui {hoten}, HD {mahd} con {sotien}d qua han {songay} ngay. Vui long tra loi tin nhan nay de hen ngay thanh toan. Tran trong!"),
        Template("Không liên lạc được",
            "Kinh gui {hoten}, chung toi chua lien lac duoc ve khoan qua han {sotien}d cua HD {mahd}. Vui long goi lai som. Tran trong!"),
        Template("Nhắc giữ cam kết",
            "Kinh gui {hoten}, Quy khach da cam ket thanh toan HD {mahd}. Vui long thanh toan {sotien}d dung hen de tranh phat sinh phi. Tran trong!"),
        Template("Đã thanh toán một phần",
            "Cam on {hoten} da thanh toan mot phan HD {mahd}. So tien qua han con lai {sotien}d, vui long hoan tat som. Tran trong!"),
        // Mẫu VPB (Phòng Xử lý nợ)
        Template("VPB - Thông báo đến hạn",
            "THÔNG BÁO: Ông/Bà {hoten}, hợp đồng {mahd} đã đến hạn thanh toán ngày {han}. Số tiền cần thanh toán: {sotien} VNĐ. Đề nghị nghiêm túc thực hiện nghĩa vụ thanh toán đúng hạn, tránh phát sinh tình trạng quá hạn.\nPhòng Xử lý nợ - Ngân hàng VPBank"),
        Template("VPB - Cảnh báo quá hạn",
            "CẢNH BÁO: Ông/Bà {hoten}, hợp đồng {mahd} đã quá hạn {songay} ngày. Số tiền chưa thanh toán: {sotien} VNĐ. Yêu cầu khẩn trương xử lý khoản quá hạn và phản hồi kế hoạch thanh toán ngay trong hôm nay.\nPhòng Xử lý nợ - Ngân hàng VPBank"),
        Template("VPB - Quá hạn ảnh hưởng tín dụng",
            "Ông/Bà {hoten}, tình trạng quá hạn {songay} ngày của hợp đồng {mahd} vẫn chưa được xử lý. Việc tiếp tục chậm thanh toán có thể ảnh hưởng đến lịch sử tín dụng. Đề nghị thanh toán {sotien} VNĐ ngay và chủ động liên hệ bộ phận quản lý khoản vay.\nPhòng Xử lý nợ - Ngân hàng VPBank"),
        Template("VPB - Chưa ghi nhận thanh toán",
            "Ông/Bà {hoten}, bộ phận quản lý khoản vay chưa ghi nhận thanh toán hợp đồng {mahd}. Đề nghị Quý khách không tiếp tục trì hoãn, chủ động phản hồi tình trạng thanh toán và phương án xử lý khoản tiền {sotien} VNĐ. Hotline: 0964.599.199.\nPhòng Xử lý nợ - Ngân hàng VPBank"),
        Template("VPB - Thông báo cuối",
            "THÔNG BÁO CUỐI: Ông/Bà {hoten}, hợp đồng {mahd} đang quá hạn {songay} ngày, số tiền cần thanh toán {sotien} VNĐ. Đề nghị khẩn trương hoàn thành nghĩa vụ thanh toán hoặc liên hệ để được hướng dẫn. Trường hợp tiếp tục không thực hiện, khoản vay sẽ được xem xét xử lý theo hợp đồng và quy định hiện hành.\nPhòng Xử lý nợ - Ngân hàng VPBank"),
        Template("VPB - Nhắc trước hạn",
            "NHẮC HẠN: Ông/Bà {hoten}, hợp đồng {mahd} sẽ đến hạn thanh toán ngày {han}, số tiền {sotien} VNĐ. Đề nghị chuẩn bị và thanh toán đúng hạn để tránh phát sinh phí phạt chậm trả.\nPhòng Xử lý nợ - Ngân hàng VPBank"),
        Template("VPB - Quá hạn 1-10 ngày",
            "Ông/Bà {hoten}, hợp đồng {mahd} đã quá hạn {songay} ngày, số tiền chưa thanh toán {sotien} VNĐ. Đề nghị thanh toán ngay để tránh phát sinh phí phạt và lãi chậm trả.\nPhòng Xử lý nợ - Ngân hàng VPBank"),
        Template("VPB - Vi phạm cam kết",
            "Ông/Bà {hoten}, đến nay chưa ghi nhận khoản thanh toán {sotien} VNĐ của hợp đồng {mahd} theo cam kết. Đề nghị thực hiện ngay trong hôm nay và phản hồi kết quả thanh toán.\nPhòng Xử lý nợ - Ngân hàng VPBank"),
        Template("VPB - Không liên lạc được",
            "Ông/Bà {hoten}, bộ phận quản lý khoản vay đã nhiều lần liên hệ về hợp đồng {mahd} (quá hạn {songay} ngày, {sotien} VNĐ) nhưng chưa liên lạc được. Đề nghị Quý khách chủ động liên hệ lại ngay.\nPhòng Xử lý nợ - Ngân hàng VPBank"),
        Template("VPB - Thanh toán một phần",
            "Ông/Bà {hoten}, đã ghi nhận một phần thanh toán hợp đồng {mahd}. Số tiền còn lại {sotien} VNĐ cần được thanh toán sớm để chấm dứt tình trạng quá hạn.\nPhòng Xử lý nợ - Ngân hàng VPBank"),
        Template("VPB - Xác nhận đã thanh toán",
            "Ông/Bà {hoten}, đã ghi nhận thanh toán hợp đồng {mahd}. Cảm ơn Quý khách đã hợp tác.\nPhòng Xử lý nợ - Ngân hàng VPBank"),
    )

    // Bảng chữ GSM 7-bit (tin không dấu): 160 ký tự/tin. Có ký tự ngoài bảng -> 70 ký tự/tin.
    private val GSM_BASIC: Set<Char> = ("@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?" +
        "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà").toSet()
    private val GSM_EXT: Set<Char> = "^{}\\[~]|€\u000C".toSet()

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

    /** Thay {tên} bằng resolve(tên); null (không có cột) thì giữ nguyên {tên}. */
    fun fill(text: String, resolve: (String) -> String?): String =
        PLACEHOLDER_RE.replace(text) { m -> resolve(m.groupValues[1]) ?: m.value }

    fun unresolved(text: String, resolve: (String) -> String?): List<String> =
        PLACEHOLDER_RE.findAll(text).filter { resolve(it.groupValues[1]) == null }.map { it.value }.toList()

    private val MARKS = Regex("\\p{Mn}+")
    fun removeAccents(text: String): String =
        Normalizer.normalize(text.replace('đ', 'd').replace('Đ', 'D'), Normalizer.Form.NFD).replace(MARKS, "")

    data class SmsInfo(val length: Int, val parts: Int, val unicode: Boolean)

    fun smsInfo(text: String): SmsInfo {
        if (text.all { it in GSM_BASIC || it in GSM_EXT }) {
            val len = text.sumOf { if (it in GSM_EXT) 2L else 1L }.toInt()
            return SmsInfo(len, if (len <= 160) 1 else (len + 152) / 153, false)
        }
        val len = text.length   // UTF-16: ký tự ngoài BMP đã tính 2
        return SmsInfo(len, if (len <= 70) 1 else (len + 66) / 67, true)
    }

    /** Số ngày quá hạn: lấy cột Số ngày quá hạn, trống thì tính từ Hạn thanh toán (dd/MM/yyyy). Âm = chưa đến hạn. */
    fun daysOverdue(songay: String?, han: String?): Int? {
        Regex("""^\s*(-?\d+)(?:\.0+)?\s*$""").find(songay ?: "")?.let { return it.groupValues[1].toInt() }
        val m = Regex("""^\s*(\d{1,2})/(\d{1,2})/(\d{4})""").find(han ?: "") ?: return null
        val due = runCatching {
            java.time.LocalDate.of(m.groupValues[3].toInt(), m.groupValues[2].toInt(), m.groupValues[1].toInt())
        }.getOrNull() ?: return null
        return java.time.temporal.ChronoUnit.DAYS.between(due, java.time.LocalDate.now()).toInt()
    }

    /** Tên mẫu tự gán theo số ngày quá hạn (ô Nội dung trống). Ưu tiên mẫu VPB, chưa có thì dùng mẫu cũ. */
    fun autoTemplateNames(days: Int?): List<String> = when {
        days == null -> emptyList()
        days < 0 -> listOf("VPB - Nhắc trước hạn", "Nhắc trước hạn")
        days == 0 -> listOf("VPB - Thông báo đến hạn", "Đến hạn")
        days <= 10 -> listOf("VPB - Quá hạn 1-10 ngày", "Quá hạn")
        days <= 30 -> listOf("VPB - Cảnh báo quá hạn", "Quá hạn")
        days <= 90 -> listOf("VPB - Quá hạn ảnh hưởng tín dụng", "Quá hạn kéo dài")
        else -> listOf("VPB - Thông báo cuối", "Thông báo cuối")
    }

    fun autoTemplate(templates: List<Template>, days: Int?): Template? =
        autoTemplateNames(days).firstNotNullOfOrNull { findTemplate(templates, it) }

    fun findTemplate(templates: List<Template>, name: String?): Template? {
        val n = norm(name)
        return if (n.isEmpty()) null else templates.firstOrNull { norm(it.name) == n }
    }

    fun smsInfoText(text: String): String {
        val i = smsInfo(text)
        val kind = if (i.unicode) "có dấu: 70 ký tự/tin" else "không dấu: 160 ký tự/tin"
        return "${i.length} ký tự · ${i.parts} tin ($kind)"
    }
}
