package com.senkutech.smstool

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Đồng bộ với sms_templates.py / render_message của tool SMS máy tính. */
class TemplatesTest {
    @Test
    fun noBuiltinTemplates() {
        assertTrue(Tpl.DEFAULT_TEMPLATES.isEmpty())
        assertEquals(listOf("Thông báo", "Đề nghị", "Cảnh báo"), Tpl.GROUPS.values.toList())
        assertTrue(Tpl.DEFAULT_CHIPS.isNotEmpty())
    }

    @Test
    fun sampleTemplatesFitOneGsmSms() {
        for (t in SAMPLE_TEMPLATES) assertEquals(1, Tpl.worstCaseInfo(t.text).second)
        assertTrue(Tpl.worstCaseInfo("Kinh gui {hoten} ".repeat(5)).second > 1)
    }

    @Test
    fun autoAssignPicksFirstUserTemplateOfGroup() {
        assertEquals("Mẫu TB 1", Tpl.autoTemplate(SAMPLE_TEMPLATES, 5)?.name)
        assertEquals("Mẫu TB 1", Tpl.autoTemplate(SAMPLE_TEMPLATES, 10)?.name)
        assertEquals("Mẫu TB 1", Tpl.autoTemplate(SAMPLE_TEMPLATES, -3)?.name)
        assertEquals("Mẫu ĐN", Tpl.autoTemplate(SAMPLE_TEMPLATES, 11)?.name)
        assertEquals("Mẫu ĐN", Tpl.autoTemplate(SAMPLE_TEMPLATES, 30)?.name)
        assertEquals("Mẫu CB", Tpl.autoTemplate(SAMPLE_TEMPLATES, 31)?.name)
        assertNull(Tpl.autoTemplate(SAMPLE_TEMPLATES, null))
        // Nhóm chưa có mẫu / chưa có mẫu nào -> null
        val onlyNotice = SAMPLE_TEMPLATES.filter { it.group == "notice" }
        assertNull(Tpl.autoTemplate(onlyNotice, 20))
        assertNull(Tpl.autoTemplate(onlyNotice, 45))
        assertNull(Tpl.autoTemplate(emptyList(), 5))
        assertEquals("request", Tpl.groupForDays(30))
        assertNull(Tpl.groupForDays(null))
    }

    @Test
    fun columnsAndDefaultContact() {
        assertEquals("tongduno", Tpl.fieldFor("Tổng tiền quá hạn"))
        assertEquals("makh", Tpl.fieldFor("Mã khách hàng"))
        assertEquals("sotien", Tpl.fieldFor("Số tiền thanh toán tối thiểu"))
        assertEquals("lh", Tpl.fieldFor("lh"))
        assertEquals("0964.598.194", Tpl.DEFAULT_CONTACT_PHONE)
    }

    @Test
    fun renderKeepsFullNameUnlessNoAccentIsSelected() {
        val fields = mapOf("hoten" to "Nguyễn Thị Thanh Hương", "mahd" to "HD1", "sotien" to "2.000.000", "songay" to "5")
        val r = Tpl.renderMessage("{hoten} HD {mahd} qua han {songay} ngay, no {sotien}d",
            value = { fields[Tpl.fieldFor(it) ?: it] })
        assertEquals("Nguyễn Thị Thanh Hương HD HD1 qua han 5 ngay, no 2.000.000d", r)
        assertTrue(Tpl.smsInfo(r).unicode)

        val text = "Kinh gui {hoten}, " + "x".repeat(120)
        val long = mapOf("hoten" to "Nguyễn Thị Thanh Hương Lan Anh Bảo")
        val r2 = Tpl.renderMessage(text, value = { long[Tpl.fieldFor(it) ?: it] })
        assertEquals("Kinh gui Nguyễn Thị Thanh Hương Lan Anh Bảo, " + "x".repeat(120), r2)
        assertTrue(Tpl.smsInfo(r2).parts > 1)
        assertEquals("Kinh gui Nguyen Thi Thanh Huong Lan Anh Bao, " + "x".repeat(120),
            Tpl.renderMessage(text, value = { long[Tpl.fieldFor(it) ?: it] }, noAccent = true))
    }

    @Test
    fun loadingDropsOldBuiltinsKeepsCustom() {
        val saved = listOf(
            Template("Thông báo khoản vay", "mẫu có sẵn đã sửa"),           // mẫu có sẵn bản trước (đã sửa)
            Template("Cảnh báo khoản vay", "x", "warning"),
            Template("Nhắc trước hạn", "cũ"), Template("VPB TB", "x"),      // mẫu có sẵn bản rất cũ
            Template("Đánh dấu có sẵn", "x", builtin = true),
            Template("Của tôi", "abc", "request"),
            Template(" của TÔI ", "trùng tên", "warning"),
            Template("Mẫu riêng 2", "xyz", "warning"),
        )
        val user = Tpl.userTemplates(saved)
        assertEquals(listOf("Của tôi", "Mẫu riêng 2"), user.map { it.name })
        assertEquals(listOf("request", "warning"), user.map { it.group })
        assertTrue(user.none { it.builtin })
        assertTrue(Tpl.userTemplates(emptyList()).isEmpty())
        assertEquals("notice", Tpl.groupOf("abc"))
        assertEquals("request", Tpl.groupOf("request"))
    }

    @Test
    fun importUsesSingleSmsTemplateRendering() {
        AppState.templates.value = SAMPLE_TEMPLATES
        AppState.importTable("t.xlsx", listOf(
            listOf("STT", "Số hợp đồng", "Mã khách hàng", "Tên khách hàng", "Tổng tiền quá hạn", "Số ngày quá hạn",
                "Số tiền thanh toán tối thiểu", "Số điện thoại", "Email"),
            listOf("1", "HD9", "KH1", "Đặng Văn Bình", "5000000", "7", "1500000", "0901234567", "a@b.c"),
            listOf("2", "HD8", "KH2", "Lê Thị Cúc", "1000", "40", "1000", "0901234568", ""),
        ))
        val r = AppState.rows.value
        assertEquals("Mẫu TB 1 (tự động)", r[0].template)
        assertEquals("", r[0].error)
        assertTrue("LH 0964.598.194" in r[0].rendered)
        assertTrue("du no 5.000.000" in r[0].rendered && "min 1.500.000" in r[0].rendered)
        assertEquals("Mẫu CB (tự động)", r[1].template)
        assertFalse(Tpl.smsInfo(r[1].rendered).unicode)
        assertEquals(1, Tpl.smsInfo(r[1].rendered).parts)
    }

    @Test
    fun importWithoutTemplatesLeavesRowsUnassigned() {
        val header = listOf("Họ và tên", "Mã hợp đồng", "Số ngày quá hạn", "Số điện thoại")
        val data = listOf(header, listOf("A", "HD1", "5", "0901234567"), listOf("B", "HD2", "45", "0901234568"))
        AppState.templates.value = emptyList()
        val r = AppState.importTable("t.xlsx", data)
        assertEquals(2, r.count)
        assertEquals(0, r.auto)
        assertEquals(2, r.empty)
        for (c in AppState.rows.value) {
            assertEquals("", c.template)
            assertEquals("", c.message)
            assertTrue(c.error.contains("Chưa có nội dung"))
        }
        // Chỉ có mẫu Thông báo: dòng 45 ngày (Cảnh báo) không có mẫu
        AppState.templates.value = SAMPLE_TEMPLATES.filter { it.group == "notice" }
        AppState.importTable("t.xlsx", data)
        val rows = AppState.rows.value
        assertEquals("Mẫu TB 1 (tự động)", rows[0].template)
        assertEquals("", rows[1].template)
        assertEquals("", rows[1].message)
    }
}
