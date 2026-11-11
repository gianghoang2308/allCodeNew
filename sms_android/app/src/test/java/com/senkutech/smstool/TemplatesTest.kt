package com.senkutech.smstool

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Đồng bộ với sms_templates.py / render_message của tool SMS máy tính. */
class TemplatesTest {
    @Test
    fun defaultsMatchPcTool() {
        assertEquals(15, Tpl.DEFAULT_TEMPLATES.size)
        for (g in listOf("notice", "request", "warning")) assertEquals(5, Tpl.DEFAULT_TEMPLATES.count { it.group == g })
        assertEquals("Thông báo khoản vay", Tpl.DEFAULT_TEMPLATES.first().name)
        assertEquals(listOf("Thông báo", "Đề nghị", "Cảnh báo"), Tpl.GROUPS.values.toList())
        assertTrue(Tpl.DEFAULT_TEMPLATES.all { "{lh}" in it.text && "{dn}" in it.text })
        assertTrue(Tpl.DEFAULT_TEMPLATES.all { it.builtin })
    }

    @Test
    fun defaultsFitOneGsmSms() {
        for (t in Tpl.DEFAULT_TEMPLATES) {
            assertTrue(t.text.isNotBlank())
            assertEquals(1, Tpl.worstCaseInfo(t.text).second)
        }
        assertTrue(Tpl.worstCaseInfo("Kinh gui {hoten} ".repeat(5)).second > 1)
    }

    @Test
    fun autoAssign() {
        assertEquals("notice", Tpl.autoTemplate(Tpl.DEFAULT_TEMPLATES, 5)?.group)
        assertEquals("notice", Tpl.autoTemplate(Tpl.DEFAULT_TEMPLATES, -3)?.group)
        assertEquals("request", Tpl.autoTemplate(Tpl.DEFAULT_TEMPLATES, 30)?.group)
        assertEquals("warning", Tpl.autoTemplate(Tpl.DEFAULT_TEMPLATES, 31)?.group)
        assertEquals(null, Tpl.autoTemplate(Tpl.DEFAULT_TEMPLATES, null))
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
    fun mergeLoadedKeepsDefaultsAndCustomOnly() {
        val old = listOf(Template("Nhắc trước hạn", "cũ"), Template("Của tôi", "abc", "request"), Template("VPB TB", "x"))
        val merged = Tpl.mergeLoaded(old, anyGroup = true)
        assertEquals(Tpl.DEFAULT_TEMPLATES.size + 1, merged.size)
        assertEquals("request", merged.last().group)
        assertEquals("notice", Tpl.groupOf("abc"))
        assertEquals("request", Tpl.groupOf("request"))
    }

    @Test
    fun importUsesSingleSmsTemplateRendering() {
        AppState.templates.value = Tpl.DEFAULT_TEMPLATES
        AppState.importTable("t.xlsx", listOf(
            listOf("STT", "Số hợp đồng", "Mã khách hàng", "Tên khách hàng", "Tổng tiền quá hạn", "Số ngày quá hạn",
                "Số tiền thanh toán tối thiểu", "Số điện thoại", "Email"),
            listOf("1", "HD9", "KH1", "Đặng Văn Bình", "5000000", "7", "1500000", "0901234567", "a@b.c"),
            listOf("2", "HD8", "KH2", "Lê Thị Cúc", "1000", "40", "1000", "0901234568", ""),
        ))
        val r = AppState.rows.value
        assertEquals("notice", Tpl.findTemplate(Tpl.DEFAULT_TEMPLATES, r[0].template.removeSuffix(" (tự động)"))?.group)
        assertEquals("", r[0].error)
        assertTrue("LH 0964.598.194" in r[0].rendered)
        assertTrue("du no 5.000.000" in r[0].rendered && "min 1.500.000" in r[0].rendered)
        assertEquals("warning", Tpl.findTemplate(Tpl.DEFAULT_TEMPLATES, r[1].template.removeSuffix(" (tự động)"))?.group)
        assertFalse(Tpl.smsInfo(r[1].rendered).unicode)
        assertEquals(1, Tpl.smsInfo(r[1].rendered).parts)
    }
}
