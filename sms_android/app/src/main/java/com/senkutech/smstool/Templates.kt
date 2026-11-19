package com.senkutech.smstool

import java.text.Normalizer

/** Port của sms_templates.py: điền biến {tên cột Excel}, đếm số tin, bỏ dấu tiếng Việt. */
data class Template(val name: String, val text: String, val group: String = "notice", val builtin: Boolean = false)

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
        "sotien" to listOf("sotien", "od", "số tiền", "so tien", "số tiền thanh toán", "so tien thanh toan", "số tiền thanh toán tối thiểu", "so tien thanh toan toi thieu", "số tiền cần thanh toán", "amount"),
        "songay" to listOf("songay", "dpd ld", "dpd_ld", "số ngày quá hạn", "so ngay qua han", "số ngày quá hạ", "so ngay qua ha", "số ngày", "dpd"),
        "email" to listOf("email", "t24_email", "e-mail", "địa chỉ email"),
        "noidung" to listOf("noidung", "nội dung", "noi dung", "nội dung tin nhắn", "noi dung tin nhan", "tin nhắn", "tin nhan", "message", "sms"),
        "tongduno" to listOf("tongduno", "tổng tiền quá hạn", "tong tien qua han", "tổng dư nợ", "tong du no", "dư nợ", "du no", "total debt", "outstanding balance"),
        "makh" to listOf("makh", "mã khách hàng", "ma khach hang", "mã kh", "cif"),
        "lh" to listOf("lh", "sđt liên hệ", "sdt liên hệ", "sdt lien he", "số điện thoại liên hệ", "số điện thoại người nộp tiền"),
    )
    /** SĐT người nộp tiền liên hệ (biến {lh}): mặc định khi file Excel không có cột SĐT liên hệ. */
    const val DEFAULT_CONTACT_PHONE = "0964.598.194"
    val SHORT_FIELD_ALIASES = mapOf("ten" to "hoten", "hd" to "mahd", "dpd" to "songay", "min" to "sotien", "dn" to "tongduno")
    /** Cột không phải thông tin khách (không thành biến {…}). */
    val IGNORED_COLUMNS = setOf("stt", "trạng thái", "trang thai")

    /** Mẫu Excel chuẩn dùng chung cho các tool. */
    val STANDARD_HEADERS = listOf("STT", "Số hợp đồng", "Mã khách hàng", "Tên khách hàng", "Tổng tiền quá hạn", "Số ngày quá hạn",
        "Số tiền thanh toán tối thiểu", "Số điện thoại", "Email")
    /** File kết quả: mẫu chuẩn + cột Trạng thái. */
    val EXPORT_HEADERS = STANDARD_HEADERS + "Trạng thái"
    val PLACEHOLDER_LABELS: Map<String, String> = linkedMapOf(
        "hoten" to "Tên khách", "mahd" to "Số hợp đồng", "han" to "Hạn thanh toán", "sotien" to "Số tiền thanh toán tối thiểu",
        "songay" to "Số ngày quá hạn", "sdt" to "SĐT", "tongduno" to "Tổng tiền quá hạn", "makh" to "Mã khách hàng", "lh" to "SĐT liên hệ",
    )
    val SAMPLE_VALUES = mapOf(
        "hoten" to "Nguyễn Văn A", "mahd" to "HD000123", "han" to "20/11/2026", "sotien" to "2.000.000", "songay" to "15", "sdt" to "0901234567",
        "tongduno" to "10.000.000", "makh" to "KH000123", "lh" to DEFAULT_CONTACT_PHONE,
    )
    val DEFAULT_CHIPS: List<Pair<String, String>> = PLACEHOLDER_LABELS.toList()

    /** Nhóm mẫu (3 tab giống tool máy tính). */
    val GROUPS: Map<String, String> = linkedMapOf("notice" to "Thông báo", "request" to "Đề nghị", "warning" to "Cảnh báo")
    const val DEFAULT_GROUP = "notice"
    fun groupOf(g: String?): String = if (g != null && g in GROUPS) g else DEFAULT_GROUP

    /** Mẫu GSM-7 gọn: đủ dữ liệu nhưng nằm trong một SMS với dữ liệu dài thông thường. */
    private fun t(group: String, name: String, kind: String) =
        Template(name, "VPBank $kind: {ten}, HD {hd} QH {dpd}ng. Han {han}; min {min}; du no {dn}. LH {lh}.", group, builtin = true)

    val DEFAULT_TEMPLATES = listOf(
        t("notice", "Thông báo khoản vay", "thong bao"),
        t("notice", "Cập nhật hợp đồng", "cap nhat"),
        t("notice", "Thông tin quá hạn", "thong tin"),
        t("notice", "Chi tiết khoản vay", "chi tiet"),
        t("notice", "Kiểm tra thanh toán", "kiem tra"),
        t("request", "Đề nghị thanh toán", "de nghi"),
        t("request", "Khắc phục quá hạn", "yeu cau"),
        t("request", "Nhắc nghĩa vụ thanh toán", "nhac nho"),
        t("request", "Phản hồi kế hoạch thanh toán", "phan hoi"),
        t("request", "Ưu tiên xử lý nghĩa vụ", "uu tien"),
        t("warning", "Cảnh báo khoản vay", "canh bao"),
        t("warning", "Lưu ý tình trạng quá hạn", "luu y"),
        t("warning", "Khẩn trương khắc phục", "khan truong"),
        t("warning", "Phản hồi tình trạng thanh toán", "canh bao"),
        t("warning", "Thông báo nghĩa vụ thanh toán", "nhac no"),
    )
    val LEGACY_DEFAULT_NAMES = setOf(
        "Thông báo ngắn", "Nhắc trước hạn", "Đến hạn hôm nay", "Quá hạn nhẹ nhàng", "Hỗ trợ khách khó khăn",
        "Yêu cầu thanh toán", "Cảnh báo phí phạt", "Cảnh báo nợ xấu CIC", "Vi phạm cam kết", "Thông báo cuối",
        "VPB TB", "VPB nhac", "VPB bao", "VPB cap nhat", "VPB luu y", "VPB de nghi", "VPB yeu cau",
        "VPB de nghi TT", "VPB de nghi xu ly", "VPB de nghi hoan tat", "VPB canh bao", "VPB canh bao QH",
        "VPB yeu cau xu ly", "VPB canh bao nghia vu", "VPB canh bao khoan vay",
    )

    /** Giá trị dài nhất thường gặp, dùng để kiểm tra mẫu có luôn vừa 1 tin không. */
    val WORST_VALUES = mapOf("hoten" to "X".repeat(30), "mahd" to "X".repeat(15), "sotien" to "1.999.999.999", "songay" to "999",
        "han" to "30/11/2026", "sdt" to "0901234567", "lh" to DEFAULT_CONTACT_PHONE, "tongduno" to "1.999.999.999", "makh" to "X".repeat(12))
    val WORST_OTHER = "X".repeat(20)   // cột Excel khác (không phải biến chuẩn)

    // Bảng chữ GSM 7-bit (tin không dấu): 160 ký tự/tin. Có ký tự ngoài bảng -> 70 ký tự/tin.
    private val GSM_BASIC: Set<Char> = ("@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?" +
        "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà").toSet()
    private val GSM_EXT: Set<Char> = "^{}\\[~]|€\u000C".toSet()

    private val SPACES = Regex("\\s+")
    fun norm(value: String?): String = (value ?: "").lowercase().trim().split(SPACES).filter { it.isNotEmpty() }.joinToString(" ")

    fun fieldFor(name: String): String? {
        val n = norm(name)
        SHORT_FIELD_ALIASES[n]?.let { return it }
        if (n in FIELD_ALIASES) return n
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

    /** Thay {tên} bằng resolve(tên); null (không có cột) thì giữ nguyên {tên}. */
    fun fill(text: String, resolve: (String) -> String?): String =
        PLACEHOLDER_RE.replace(text) { m -> resolve(m.groupValues[1]) ?: m.value }

    fun unresolved(text: String, resolve: (String) -> String?): List<String> =
        PLACEHOLDER_RE.findAll(text).filter { resolve(it.groupValues[1]) == null }.map { it.value }.toList()

    fun missingValues(text: String, resolve: (String) -> String?): List<String> =
        PLACEHOLDER_RE.findAll(text).filter { resolve(it.groupValues[1]).isNullOrBlank() }.map { it.value }.distinct().toList()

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

    /** Tên mẫu tự gán theo nhóm tuổi nợ: ≤10 ngày Thông báo, ≤30 Đề nghị, còn lại Cảnh báo. */
    fun autoTemplateNames(days: Int?): List<String> {
        if (days == null) return emptyList()
        val group = if (days <= 10) "notice" else if (days <= 30) "request" else "warning"
        return DEFAULT_TEMPLATES.filter { it.group == group }.map { it.name }
    }

    /** File không có cột hạn thanh toán: suy ra từ số ngày quá hạn (hôm nay - số ngày), dd/MM/yyyy. */
    fun deriveDue(songay: String?): String {
        val d = daysOverdue(songay, null) ?: return ""
        return java.time.LocalDate.now().minusDays(d.toLong()).format(java.time.format.DateTimeFormatter.ofPattern("dd/MM/yyyy"))
    }

    /** Mẫu tự gán theo số ngày quá hạn; mẫu mặc định đã bị sửa tên / xóa thì lấy mẫu đầu tiên cùng nhóm. */
    fun autoTemplate(templates: List<Template>, days: Int?): Template? {
        if (days == null) return null
        val group = if (days <= 10) "notice" else if (days <= 30) "request" else "warning"
        return autoTemplateNames(days).firstNotNullOfOrNull { findTemplate(templates, it) }
            ?: templates.firstOrNull { it.group == group }
    }

    fun findTemplate(templates: List<Template>, name: String?): Template? {
        val n = norm(name)
        return if (n.isEmpty()) null else templates.firstOrNull { norm(it.name) == n }
    }

    /** Số ký tự tối đa của 1 SMS: 160 (không dấu) / 70 (có dấu). */
    fun smsLimit(i: SmsInfo) = if (i.unicode) 70 else 160

    /** Bộ đếm "5/160 ký tự · còn 155 ký tự là đủ 1 SMS" hoặc "1114/160 ký tự · = 8 SMS (tính tiền 8 tin)". Chỉ để báo, không chặn gửi. */
    fun smsInfoText(text: String): String {
        val i = smsInfo(text)
        val limit = smsLimit(i)
        val kind = if (i.unicode) "có dấu" else "không dấu"
        return if (i.length <= limit) "${i.length}/$limit ký tự ($kind) · còn ${limit - i.length} ký tự là đủ 1 SMS"
        else "${i.length}/$limit ký tự ($kind) · = ${i.parts} SMS (tính tiền ${i.parts} tin)"
    }

    fun overOneSms(text: String) = smsInfo(text).let { it.length > smsLimit(it) }

    /**
     * Danh sách mẫu đọc từ file. File bản cũ (chưa có "group" ở mẫu nào): thêm 1 lần các mẫu 1 tin mới còn thiếu;
     * lần lưu sau đã có "group" nên không thêm lại.
     */
    /** Mẫu mặc định (cố định) + mẫu tự tạo đọc từ file; mẫu cũ của bản trước bị bỏ. */
    @Suppress("UNUSED_PARAMETER")
    fun mergeLoaded(items: List<Template>, anyGroup: Boolean): List<Template> =
        DEFAULT_TEMPLATES + items.filter { it.name !in LEGACY_DEFAULT_NAMES && findTemplate(DEFAULT_TEMPLATES, it.name) == null }

    /** (số ký tự, số tin) của mẫu khi điền giá trị dài nhất. */
    fun worstCaseInfo(text: String, noAccent: Boolean = true): Pair<Int, Int> {
        val raw = fill(text) { n -> WORST_VALUES[fieldFor(n) ?: ""] ?: WORST_OTHER }
        val filled = if (noAccent) removeAccents(raw) else raw
        val i = smsInfo(filled)
        return i.length to i.parts
    }

    /** Điền dữ liệu; chỉ bỏ dấu khi người dùng đã chọn tùy chọn đó. */
    fun renderMessage(text: String, value: (String) -> String?, noAccent: Boolean = false): String {
        val rendered = fill(text, value)
        return if (noAccent) removeAccents(rendered) else rendered
    }
}
