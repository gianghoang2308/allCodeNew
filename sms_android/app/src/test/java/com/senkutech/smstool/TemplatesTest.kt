package com.senkutech.smstool

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Đồng bộ với sms_templates.py / render_message của tool SMS máy tính. */
class TemplatesTest {
    @Test
    fun defaultsMatchPcTool() {
        assertEquals(10, Tpl.DEFAULT_TEMPLATES.size)
        assertEquals(
            listOf("Thông báo ngắn", "Nhắc trước hạn", "Đến hạn hôm nay", "Quá hạn nhẹ nhàng", "Hỗ trợ khách khó khăn"),
            Tpl.DEFAULT_TEMPLATES.filter { it.group == "normal" }.map { it.name })
        assertEquals(
            listOf("Yêu cầu thanh toán", "Cảnh báo phí phạt", "Cảnh báo nợ xấu CIC", "Vi phạm cam kết", "Thông báo cuối"),
            Tpl.DEFAULT_TEMPLATES.filter { it.group == "strict" }.map { it.name })
        assertEquals(listOf("Bình thường", "Gay gắt"), Tpl.GROUPS.values.toList())
    }

    @Test
    fun everyDefaultFitsOneSmsWorstCase() {
        for (t in Tpl.DEFAULT_TEMPLATES) {
            assertEquals("mẫu không dấu: ${t.name}", t.text, Tpl.removeAccents(t.text))
            val (chars, parts) = Tpl.worstCaseInfo(t.text)
            assertEquals("${t.name}: $chars ký tự", 1, parts)
            assertTrue(chars <= 160)
        }
        // mẫu dài -> cảnh báo
        assertTrue(Tpl.worstCaseInfo("Kinh gui {hoten} ".repeat(5)).second > 1)
    }

    @Test
    fun autoAssign() {
        assertEquals("Thông báo ngắn", Tpl.autoTemplate(Tpl.DEFAULT_TEMPLATES, 5)?.name)
        assertEquals("Nhắc trước hạn", Tpl.autoTemplate(Tpl.DEFAULT_TEMPLATES, -3)?.name)
        assertEquals("Đến hạn hôm nay", Tpl.autoTemplate(Tpl.DEFAULT_TEMPLATES, 0)?.name)
        assertEquals(null, Tpl.autoTemplate(Tpl.DEFAULT_TEMPLATES, null))
        // bị xóa mẫu ngắn -> fallback
        assertEquals("Quá hạn nhẹ nhàng", Tpl.autoTemplate(Tpl.DEFAULT_TEMPLATES.drop(1), 40)?.name)
        assertEquals("Quá hạn", Tpl.autoTemplate(listOf(Template("Quá hạn", "x")), 40)?.name)
        assertEquals("VPB - Nhắc trước hạn", Tpl.autoTemplate(listOf(Template("VPB - Nhắc trước hạn", "x")), -1)?.name)
    }

    @Test
    fun shortNames() {
        assertEquals(listOf("Thanh Huong", "Huong"), Tpl.shortNames("Nguyen Thi Thanh Huong"))
        assertEquals(listOf("Huong"), Tpl.shortNames("Thanh Huong"))
        assertEquals(emptyList<String>(), Tpl.shortNames("Huong"))
        assertEquals(emptyList<String>(), Tpl.shortNames(""))
    }

    @Test
    fun renderAlwaysNoAccentAndShortensName() {
        val fields = mapOf("hoten" to "Nguyễn Thị Thanh Hương", "mahd" to "HD1", "sotien" to "2.000.000", "songay" to "5")
        val r = Tpl.renderMessage(Tpl.SHORT_TEMPLATE.text) { fields[Tpl.fieldFor(it) ?: it] }
        assertEquals("Nguyen Thi Thanh Huong HD HD1 qua han 5 ngay, no 2.000.000d", r)
        assertFalse(Tpl.smsInfo(r).unicode)

        // tên rất dài làm tin vượt 1 tin -> rút còn 2 chữ cuối
        val text = "Kinh gui {hoten}, " + "x".repeat(120)
        val long = mapOf("hoten" to "Nguyễn Thị Thanh Hương Lan Anh Bảo")
        val r2 = Tpl.renderMessage(text) { long[Tpl.fieldFor(it) ?: it] }
        assertEquals("Kinh gui Anh Bao, " + "x".repeat(120), r2)
        assertEquals(1, Tpl.smsInfo(r2).parts)
        // 2 chữ cuối vẫn dài -> chữ cuối
        val text3 = "Kinh gui {hoten}, " + "x".repeat(145)
        val r3 = Tpl.renderMessage(text3) { long[Tpl.fieldFor(it) ?: it] }
        assertEquals("Kinh gui Bao, " + "x".repeat(145), r3)
        // không rút được cho vừa -> giữ tên đầy đủ (không dấu)
        val r4 = Tpl.renderMessage("{hoten} " + "x".repeat(170)) { long[Tpl.fieldFor(it) ?: it] }
        assertTrue(r4.startsWith("Nguyen Thi Thanh Huong Lan Anh Bao "))
    }

    @Test
    fun mergeLoadedOldFileAddsNewDefaultsOnce() {
        val old = listOf(Template("Nhắc trước hạn", "cũ"), Template("Của tôi", "abc"))
        val merged = Tpl.mergeLoaded(old, anyGroup = false)
        assertEquals("cũ", merged.first { it.name == "Nhắc trước hạn" }.text)   // giữ mẫu người dùng
        assertEquals(old.size + Tpl.DEFAULT_TEMPLATES.size - 1, merged.size)
        assertEquals(1, merged.count { it.name == "Nhắc trước hạn" })
        assertEquals("strict", merged.first { it.name == "Thông báo cuối" }.group)
        // file mới (đã có group) -> không thêm lại mẫu đã xóa
        assertEquals(old, Tpl.mergeLoaded(old, anyGroup = true))
        assertEquals("normal", Tpl.groupOf("abc"))
        assertEquals("strict", Tpl.groupOf("strict"))
    }

    @Test
    fun importUsesNoAccentRendering() {
        AppState.templates.value = Tpl.DEFAULT_TEMPLATES
        AppState.importTable("t.xlsx", listOf(
            listOf("Họ và tên", "Mã hợp đồng", "Số ngày quá hạn", "Số tiền thanh toán", "Số điện thoại"),
            listOf("Đặng Văn Bình", "HD9", "7", "1500000", "0901234567"),
            listOf("Lê Thị Cúc", "HD8", "-2", "1000", "0901234568"),
        ))
        val r = AppState.rows.value
        assertEquals("Thông báo ngắn (tự động)", r[0].template)
        assertEquals("Dang Van Binh HD HD9 qua han 7 ngay, no 1.500.000d", r[0].rendered)
        assertEquals("Nhắc trước hạn (tự động)", r[1].template)
        assertFalse(Tpl.smsInfo(r[1].rendered).unicode)
    }
}
