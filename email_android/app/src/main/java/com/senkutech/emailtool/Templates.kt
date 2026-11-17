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

    /** Bộ mẫu cũ (bản trước): chỉ dùng để nhận ra và bỏ các mẫu mặc định cũ khi đọc file đã lưu. */
    private val LEGACY_TEMPLATES = listOf(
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
    )

    /** Mẫu cảm ơn đã thanh toán đã bỏ: xóa luôn khỏi file mẫu đã lưu khi đọc. */
    val REMOVED_TEMPLATES = setOf("Cảm ơn đã thanh toán", "VPB - Xác nhận đã thanh toán") + LEGACY_TEMPLATES.map { it.name }

    val GROUPS: Map<String, String> = linkedMapOf("notice" to "Thông báo", "request" to "Đề nghị thanh toán", "warning" to "Cảnh báo thanh toán")
    const val DEFAULT_GROUP = "notice"
    fun groupOf(g: String?): String = if (g != null && g in GROUPS) g else DEFAULT_GROUP

    private fun t(group: String, name: String, subject: String, text: String) =
        EmailTemplate(name, subject, text.replace(Regex(" {2,}"), " "), group = group, builtin = true)

    private const val SIGN = "Tran trong,\nVPBank"
    private const val HEAD = "Kinh gui Quy khach {ten},\n\n"

    // Giữ giống hệt email_notice_templates.py (tool Email máy tính).
    val DEFAULT_TEMPLATES = listOf(
        t("notice", "Thông báo khoản vay", "Thong bao thanh toan hop dong {hd}",
            HEAD + "VPBank thong bao thong tin khoan vay cua Quy khach:\n- Ho ten: {ten}\n- Ma hop dong: {hd}\n- So ngay qua han: {dpd} ngay\n" +
                "- Han thanh toan: {han}\n- So tien thanh toan toi thieu: {min}\n- Tong du no: {dn}\n" +
                "De nghi Quy khach kiem tra thong tin va chu dong thuc hien nghia vu thanh toan theo hop dong.\n\n" +
                "Moi thong tin can ho tro, Quy khach vui long lien he: {lh}.\n\n$SIGN"),
        t("notice", "Cập nhật hợp đồng", "Cap nhat hop dong vay {hd}",
            HEAD + "VPBank gui den Quy khach thong tin cap nhat ve hop dong vay {hd}.\n\n" +
                "Tinh trang hien tai: Qua han {dpd} ngay.\nHan thanh toan: {han}.\nSo tien thanh toan toi thieu: {min}.\nTong du no: {dn}.\n\n" +
                "Quy khach vui long chu dong kiem tra va sap xep thanh toan.\n\nLien he ho tro: {lh}.\n\n$SIGN"),
        t("notice", "Thông tin quá hạn", "Thong tin qua han hop dong {hd}",
            HEAD + "VPBank thong tin khoan vay theo hop dong {hd} hien dang ghi nhan {dpd} ngay qua han.\n\n" +
                "Thong tin thanh toan:\n- Han thanh toan: {han}\n- So tien toi thieu: {min}\n- Tong du no: {dn}\n" +
                "De nghi Quy khach chu dong theo doi nghia vu thanh toan va lien he {lh} neu can ho tro.\n\n$SIGN"),
        t("notice", "Chi tiết khoản vay", "Chi tiet khoan vay hop dong {hd}",
            HEAD + "VPBank gui thong tin chi tiet hop dong vay:\n\n" +
                "Ma hop dong: {hd}\nSo ngay qua han: {dpd}\nHan thanh toan: {han}\nSo tien toi thieu can thanh toan: {min}\nTong du no: {dn}\n\n" +
                "Quy khach vui long kiem tra thong tin va thuc hien thanh toan theo nghia vu hop dong.\n\nHotline ho tro: {lh}.\n\n$SIGN"),
        t("notice", "Kiểm tra thanh toán", "Kiem tra thanh toan hop dong {hd}",
            HEAD + "VPBank de nghi Quy khach kiem tra tinh trang thanh toan cua hop dong {hd}.\n\n" +
                "Khoan vay hien qua han {dpd} ngay.\nHan thanh toan: {han}.\nThanh toan toi thieu: {min}.\nTong du no: {dn}.\n\n" +
                "Neu da thanh toan, Quy khach vui long doi soat giao dich. Neu can ho tro, vui long lien he {lh}.\n\n$SIGN"),
        t("request", "Đề nghị thanh toán", "De nghi thanh toan hop dong {hd}",
            HEAD + "VPBank de nghi Quy khach chu dong thuc hien nghia vu thanh toan doi voi hop dong {hd}.\n\n" +
                "Tinh trang qua han: {dpd} ngay.\nHan thanh toan: {han}.\nSo tien toi thieu: {min}.\nTong du no: {dn}.\n\n" +
                "Quy khach vui long uu tien sap xep thanh toan trong thoi gian som nhat.\n\nLien he ho tro: {lh}.\n\n$SIGN"),
        t("request", "Khắc phục quá hạn", "Khac phuc qua han hop dong {hd}",
            HEAD + "VPBank ghi nhan hop dong {hd} dang qua han {dpd} ngay.\n\nDe nghi Quy khach kiem tra va khac phuc tinh trang qua han.\n\n" +
                "So tien thanh toan toi thieu: {min}.\nTong du no: {dn}.\nHan thanh toan: {han}.\n\n" +
                "Neu gap kho khan trong qua trinh thanh toan, Quy khach vui long lien he {lh} de duoc huong dan.\n\n$SIGN"),
        t("request", "Nhắc nghĩa vụ thanh toán", "Nhac nghia vu thanh toan hop dong {hd}",
            HEAD + "VPBank gui email nhac lai nghia vu thanh toan theo hop dong {hd}.\n\n" +
                "So ngay qua han: {dpd}.\nHan thanh toan: {han}.\nSo tien toi thieu can thanh toan: {min}.\nTong du no: {dn}.\n\n" +
                "De nghi Quy khach chu dong kiem tra va hoan thanh nghia vu thanh toan.\n\nThong tin ho tro: {lh}.\n\n$SIGN"),
        t("request", "Phản hồi kế hoạch thanh toán", "Phan hoi ke hoach thanh toan hop dong {hd}",
            HEAD + "VPBank de nghi Quy khach phan hoi ve ke hoach thanh toan doi voi hop dong {hd} dang qua han {dpd} ngay.\n\n" +
                "Han thanh toan: {han}.\nSo tien toi thieu: {min}.\nTong du no: {dn}.\n\n" +
                "Truong hop chua the thanh toan, Quy khach vui long lien he {lh} de trao doi va tim hieu phuong an ho tro phu hop.\n\n$SIGN"),
        t("request", "Ưu tiên xử lý nghĩa vụ", "Uu tien xu ly nghia vu hop dong {hd}",
            HEAD + "VPBank de nghi Quy khach uu tien xu ly nghia vu thanh toan cua hop dong {hd}.\n\n" +
                "Khoan vay da qua han {dpd} ngay.\nHan thanh toan: {han}.\nThanh toan toi thieu: {min}.\nTong du no: {dn}.\n\n" +
                "Quy khach vui long chu dong thanh toan va lien he {lh} neu can ho tro.\n\n$SIGN"),
        t("warning", "Cảnh báo khoản vay", "Canh bao qua han hop dong {hd}",
            HEAD + "VPBank thong bao hop dong {hd} hien dang qua han {dpd} ngay.\n\n" +
                "Thong tin cong no:\n- Han thanh toan: {han}\n- So tien toi thieu: {min}\n- Tong du no: {dn}\n" +
                "Viec cham thanh toan co the lam phat sinh lai, phi theo hop dong va anh huong den lich su tin dung theo quy dinh.\n\n" +
                "De nghi Quy khach chu dong xu ly.\n\nLien he: {lh}.\n\n$SIGN"),
        t("warning", "Lưu ý tình trạng quá hạn", "Luu y qua han hop dong {hd}",
            HEAD + "VPBank luu y Quy khach ve tinh trang qua han cua hop dong {hd}.\n\n" +
                "So ngay qua han: {dpd}.\nHan thanh toan: {han}.\nSo tien toi thieu: {min}.\nTong du no: {dn}.\n\n" +
                "Tinh trang cham tra co the anh huong den lich su tin dung theo quy dinh hien hanh.\n\n" +
                "De nghi Quy khach kiem tra va chu dong thanh toan.\n\nHo tro: {lh}.\n\n$SIGN"),
        t("warning", "Khẩn trương khắc phục", "Khan truong khac phuc qua han hop dong {hd}",
            HEAD + "VPBank de nghi Quy khach khan truong khac phuc tinh trang qua han cua hop dong {hd}.\n\n" +
                "Tinh trang qua han: {dpd} ngay.\nHan thanh toan: {han}.\nThanh toan toi thieu: {min}.\nTong du no: {dn}.\n\n" +
                "Vui long chu dong thuc hien nghia vu thanh toan hoac lien he {lh} de duoc huong dan.\n\n$SIGN"),
        t("warning", "Phản hồi tình trạng thanh toán", "Phan hoi tinh trang thanh toan hop dong {hd}",
            HEAD + "VPBank ghi nhan hop dong {hd} chua duoc khac phuc tinh trang qua han {dpd} ngay.\n\n" +
                "Thong tin thanh toan:\n- Han thanh toan: {han}\n- So tien toi thieu: {min}\n- Tong du no: {dn}\n" +
                "De nghi Quy khach chu dong kiem tra va phan hoi tinh trang thanh toan.\n\nLien he: {lh}.\n\n$SIGN"),
        t("warning", "Thông báo nghĩa vụ thanh toán", "Thong bao nghia vu thanh toan hop dong {hd}",
            HEAD + "VPBank de nghi Quy khach nghiem tuc thuc hien nghia vu thanh toan theo hop dong {hd}.\n\n" +
                "Khoan vay dang qua han {dpd} ngay.\nHan thanh toan: {han}.\nSo tien toi thieu: {min}.\nTong du no: {dn}.\n\n" +
                "Truong hop khong khac phuc, ngan hang co the xem xet cac bien phap xu ly theo hop dong va quy dinh phap luat.\n\n" +
                "Lien he ho tro: {lh}.\n\n$SIGN"),
    )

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

    /** Tên mẫu tự gán theo số ngày quá hạn (ô Nội dung trống): ≤10 ngày Thông báo, ≤30 Đề nghị, còn lại Cảnh báo. */
    fun autoTemplateNames(days: Int?): List<String> = when {
        days == null -> emptyList()
        days <= 10 -> listOf("Thông báo khoản vay")
        days <= 30 -> listOf("Đề nghị thanh toán")
        else -> listOf("Cảnh báo khoản vay")
    }

    /** Mẫu tự gán theo số ngày quá hạn; mẫu mặc định đã bị sửa tên / xóa thì lấy mẫu đầu tiên cùng nhóm. */
    fun autoTemplate(templates: List<EmailTemplate>, days: Int?): EmailTemplate? {
        if (days == null) return null
        val group = if (days <= 10) "notice" else if (days <= 30) "request" else "warning"
        return autoTemplateNames(days).firstNotNullOfOrNull { findTemplate(templates, it) }
            ?: templates.firstOrNull { it.group == group }
    }

    fun findTemplate(templates: List<EmailTemplate>, name: String?): EmailTemplate? {
        val n = norm(name)
        return if (n.isEmpty()) null else templates.firstOrNull { norm(it.name) == n }
    }

    private val EMAIL_RE = Regex("""^[^@\s]+@[^@\s]+\.[^@\s]+$""")
    fun isEmail(s: String) = EMAIL_RE.matches(s)
}
