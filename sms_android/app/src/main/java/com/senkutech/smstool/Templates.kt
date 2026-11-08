package com.senkutech.smstool

import java.text.Normalizer

/** Port của sms_templates.py: điền biến {tên cột Excel}, đếm số tin, bỏ dấu tiếng Việt. */
data class Template(val name: String, val text: String, val group: String = "normal")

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

    /** Nhóm mẫu (2 tab "Bình thường" / "Gay gắt"). */
    val GROUPS: Map<String, String> = linkedMapOf("normal" to "Bình thường", "strict" to "Gay gắt")
    const val DEFAULT_GROUP = "normal"
    fun groupOf(g: String?): String = if (g != null && g in GROUPS) g else DEFAULT_GROUP

    // Mẫu mặc định: KHÔNG DẤU, mỗi mẫu vừa 1 tin (≤160 ký tự) kể cả khi điền giá trị dài nhất (WORST_VALUES).
    // Giữ giống hệt DEFAULT_TEMPLATES trong sms_templates.py (tool SMS máy tính).
    val SHORT_TEMPLATE = Template("Thông báo ngắn", "{hoten} HD {mahd} qua han {songay} ngay, no {sotien}d", "normal")
    const val SHORT_MAX_CHARS = 70

    val DEFAULT_TEMPLATES = listOf(
        // --- Bình thường (mềm mỏng) ---
        SHORT_TEMPLATE,
        Template("Nhắc trước hạn",
            "Kinh gui {hoten}, HD {mahd} den han ngay {han}, so tien {sotien}d. Vui long thanh toan dung han. Tran trong!", "normal"),
        Template("Đến hạn hôm nay",
            "Kinh gui {hoten}, hom nay la han thanh toan HD {mahd}, so tien {sotien}d. Neu da thanh toan xin bo qua tin nay.", "normal"),
        Template("Quá hạn nhẹ nhàng",
            "Kinh gui {hoten}, HD {mahd} da qua han {songay} ngay, so tien {sotien}d. Mong Quy khach thanh toan som. Cam on!", "normal"),
        Template("Hỗ trợ khách khó khăn",
            "{hoten} oi, HD {mahd} con {sotien}d qua han {songay} ngay. Neu gap kho khan, vui long phan hoi de duoc ho tro.", "normal"),
        // --- Gay gắt ---
        Template("Yêu cầu thanh toán",
            "YEU CAU: {hoten}, HD {mahd} qua han {songay} ngay, no {sotien}d. De nghi thanh toan ngay trong hom nay.", "strict"),
        Template("Cảnh báo phí phạt",
            "CANH BAO: {hoten}, HD {mahd} qua han {songay} ngay, no {sotien}d. Cham tra tiep se phat sinh phi phat va lai.", "strict"),
        Template("Cảnh báo nợ xấu CIC",
            "{hoten}, HD {mahd} qua han {songay} ngay, no {sotien}d. Khong thanh toan ngay se bi ghi nhan no xau CIC.", "strict"),
        Template("Vi phạm cam kết",
            "{hoten} da vi pham cam ket tra no HD {mahd}. Yeu cau thanh toan {sotien}d ngay hom nay, khong tri hoan.", "strict"),
        Template("Thông báo cuối",
            "THONG BAO CUOI: {hoten}, HD {mahd} qua han {songay} ngay, no {sotien}d. Khong thanh toan se xu ly theo hop dong.", "strict"),
    )

    /** Giá trị dài nhất thường gặp, dùng để kiểm tra mẫu có luôn vừa 1 tin không. */
    val WORST_VALUES = mapOf("hoten" to "X".repeat(30), "mahd" to "X".repeat(15), "sotien" to "1.999.999.999", "songay" to "999",
        "han" to "30/11/2026", "sdt" to "0901234567")
    val WORST_OTHER = "X".repeat(20)   // cột Excel khác (không phải biến chuẩn)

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

    /** Tên mẫu tự gán theo số ngày quá hạn (ô Nội dung trống). Ưu tiên mẫu ngắn 1 tin; chưa có (bị xóa / đổi tên) thì dùng mẫu cũ. */
    fun autoTemplateNames(days: Int?): List<String> = when {
        days == null -> emptyList()
        days > 0 -> listOf(SHORT_TEMPLATE.name, "Quá hạn nhẹ nhàng", "VPB - Quá hạn 1-10 ngày", "Quá hạn")   // quá hạn: thông báo ngắn (rẻ nhất)
        days < 0 -> listOf("Nhắc trước hạn", "VPB - Nhắc trước hạn")
        else -> listOf("Đến hạn hôm nay", "VPB - Thông báo đến hạn", "Đến hạn")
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

    /**
     * Danh sách mẫu đọc từ file. File bản cũ (chưa có "group" ở mẫu nào): thêm 1 lần các mẫu 1 tin mới còn thiếu;
     * lần lưu sau đã có "group" nên không thêm lại.
     */
    fun mergeLoaded(items: List<Template>, anyGroup: Boolean): List<Template> =
        if (anyGroup) items
        else items + DEFAULT_TEMPLATES.filter { findTemplate(items, it.name) == null }

    /** (số ký tự, số tin) của mẫu khi điền giá trị dài nhất, gửi không dấu. */
    fun worstCaseInfo(text: String): Pair<Int, Int> {
        val filled = removeAccents(fill(text) { n -> WORST_VALUES[fieldFor(n) ?: ""] ?: WORST_OTHER })
        val i = smsInfo(filled)
        return i.length to i.parts
    }

    /** Tên rút gọn dần để tin vừa 1 tin: "Nguyen Thi Thanh Huong" -> ["Thanh Huong", "Huong"]. */
    fun shortNames(name: String): List<String> {
        val words = name.trim().split(SPACES).filter { it.isNotEmpty() }
        return listOf(2, 1).filter { words.size > it }.map { words.takeLast(it).joinToString(" ") }
    }

    /**
     * Nội dung sẽ gửi (giống render_message của tool máy tính): điền biến, LUÔN bỏ dấu toàn bộ tin;
     * tên khách dài làm tin vượt 1 tin -> rút gọn tên (2 chữ cuối, rồi chữ cuối), lấy bản đầu tiên vừa 1 tin.
     */
    fun renderMessage(text: String, value: (String) -> String?): String {
        fun build(nameOverride: String?): String = removeAccents(fill(text) { n ->
            if (nameOverride != null && fieldFor(n) == "hoten") nameOverride else value(n)
        })
        val full = build(null)
        if (smsInfo(full).parts > 1) {
            for (short in shortNames(value("hoten") ?: "")) {
                val candidate = build(short)
                if (smsInfo(candidate).parts == 1) return candidate
            }
        }
        return full
    }
}
