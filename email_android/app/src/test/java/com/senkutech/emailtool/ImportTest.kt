package com.senkutech.emailtool

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.File
import java.time.LocalDate

/** Chạy: EMAIL_TEST_XLSX=đường_dẫn_file.xlsx ./gradlew testDebugUnitTest */
class ImportTest {
    @Test
    fun importRealFile() {
        val path = System.getenv("EMAIL_TEST_XLSX") ?: return
        AppState.templates.value = SAMPLE_TEMPLATES
        val table = File(path).inputStream().use { Xlsx.read(it) }
        val r = AppState.importTable(File(path).name, table)
        val out = StringBuilder("RESULT $r\nCHIPS ${AppState.chips.value}\n")
        AppState.rows.value.forEach { out.append("${it.email} | ${it.days} | ${it.due} | ${it.amount} | ${it.template} | ${it.subject} | ${it.error}\n") }
        File(System.getenv("EMAIL_TEST_OUT") ?: "build/import_test.txt").writeText(out.toString())
    }

    @Test
    fun writeThenRead() {
        val bos = ByteArrayOutputStream()
        Xlsx.write(bos, listOf("Email", "Tên"), listOf(listOf("a@b.vn", "Nguyễn <A> & B")))
        val back = Xlsx.read(ByteArrayInputStream(bos.toByteArray()))
        assertEquals(listOf(listOf("Email", "Tên"), listOf("a@b.vn", "Nguyễn <A> & B")), back)
    }

    @Test
    fun importRules() {
        AppState.templates.value = SAMPLE_TEMPLATES
        val r = AppState.importTable("t.xlsx", listOf(
            listOf("Họ và tên", "Mã hợp đồng", "Số ngày quá hạn", "Số tiền thanh toán", "T24_EMAIL", "Nội dung", "Trạng thái", "Địa chỉ"),
            listOf("A", "HD1", "5", "2000000", "A@X.VN", "", "Đã gửi", "Hà Nội"),
            listOf("B", "HD2", "45", "1000", "b@x.vn", "", "", "HCM"),
            listOf("C", "HD3", "", "1000", "c@x.vn", "Mẫu ĐN", "", ""),
            listOf("D", "HD4", "", "1000", "d@x.vn", "Xin chào {hoten}, {Địa chỉ}", "", "Huế"),
            listOf("E", "HD5", "3", "1000", "khong-phai-email", "", "", ""),
            listOf("F", "HD6", "3", "1000", "f@x.vn", "", "Chưa xác nhận", ""),
        ))
        val rows = AppState.rows.value
        assertEquals(6, r.count)
        assertEquals("a@x.vn", rows[0].email)
        assertEquals(listOf(false, true, true, true, true, false), rows.map { it.selected })
        assertEquals(listOf("Đã gửi", "Chưa gửi", "Chưa gửi", "Chưa gửi", "Chưa gửi", "Chưa xác nhận"), rows.map { Status.label(it.status) })
        assertEquals("Chưa xác nhận", AppState.exportRows().second[5].last())
        assertEquals("Mẫu TB 1 (tự động)", rows[0].template)
        assertEquals("Mẫu CB (tự động)", rows[1].template)
        assertEquals("Mẫu ĐN", rows[2].template)
        assertEquals(Tpl.CUSTOM_NAME, rows[3].template)
        assertEquals("Xin chào D, Huế", rows[3].body)
        assertEquals("Thông báo thanh toán hợp đồng HD4", rows[3].subject)
        assertTrue(rows[0].body.contains("2.000.000"))
        assertEquals("Không có cột: {dn}", rows[1].error)
        assertTrue(rows[4].error.contains("Email không hợp lệ"))
        assertTrue(AppState.chips.value.any { it.first == "Địa chỉ" })
        assertTrue(AppState.chips.value.none { it.first.contains("Trạng", ignoreCase = true) })
        assertEquals("Đã gửi", AppState.exportRows().second[0].last())
    }

    @Test
    fun customerColumns() {
        AppState.templates.value = SAMPLE_TEMPLATES
        AppState.importTable("t.xlsx", listOf(
            listOf("STT", "Số hợp đồng", "Mã khách hàng", "Tên khách hàng", "Tổng tiền quá hạn", "Số ngày quá hạn",
                "Số tiền thanh toán tối thiểu", "Số điện thoại", "Email"),
            listOf("1", "HD9", "KH9", "Lê A", "5000000", "5", "300000", "0901234567", "a@x.vn"),
        ))
        val c = AppState.rows.value[0]
        assertEquals("", c.error)
        assertTrue(c.body.contains("0964.598.194") && c.body.contains("5.000.000") && c.body.contains("300000".let { "300.000" }))
        assertTrue(c.body.contains("Lê A") && c.body.contains("HD9"))
    }

    @Test
    fun missingEmailColumn() {
        AppState.templates.value = SAMPLE_TEMPLATES
        val e = runCatching { AppState.importTable("t.xlsx", listOf(listOf("Họ và tên", "SĐT"), listOf("A", "0901"))) }.exceptionOrNull()
        assertTrue(e?.message.orEmpty().contains("Email"))
    }

    @Test
    fun importSkipsRowsWithoutCustomerDataAndDefaultsMinimumAmount() {
        AppState.templates.value = SAMPLE_TEMPLATES
        AppState.importTable("t.xlsx", listOf(
            listOf("Email", "Họ và tên", "Mã hợp đồng", "Số ngày quá hạn", "Số tiền thanh toán tối thiểu", "Nội dung", "Ghi chú"),
            listOf("", "", "", "", "", "", "Dòng ghi chú thừa"),
            listOf("a@x.vn", "An", "HD1", "5", "", "Tối thiểu {min}, hạn {han}", ""),
        ))

        assertEquals(1, AppState.rows.value.size)
        val row = AppState.rows.value.single()
        assertEquals("0", row.amount)
        assertEquals("Tối thiểu 0, hạn ${Tpl.deriveDue("5")}", row.body)
        assertEquals("", row.error)
    }

    @Test
    fun templates() {
        assertTrue(Tpl.DEFAULT_TEMPLATES.isEmpty())
        assertEquals(setOf("notice", "request", "warning"), Tpl.GROUPS.keys)
        assertEquals("2.000.000", Tpl.formatMoney("2000000.0"))
        assertEquals("500.000", Tpl.formatMoney("500.000"))
        assertEquals("Mẫu CB", Tpl.autoTemplate(SAMPLE_TEMPLATES, 60)?.name)
        assertEquals(10, Tpl.daysOverdue("", "01/11/2026", LocalDate.of(2026, 11, 11)))
        assertEquals(-2, Tpl.daysOverdue("-2", "", LocalDate.of(2026, 11, 11)))
        val t = EmailTemplate("x", "Tiêu đề {hoten}", "Dòng 1\nDòng 2\n\n<b>{hoten}</b>")
        val resolve: (String) -> String? = { if (it == "hoten") "A & B\nC" else null }
        assertEquals("Tiêu đề A & B C", Tpl.renderSubject(t, resolve))
        val html = Tpl.textToHtml(Tpl.fill(t.text, resolve))
        assertTrue(html.contains("Dòng 1<br>Dòng 2"))
        assertTrue(html.contains("&lt;b&gt;A &amp; B<br>C&lt;/b&gt;"))
        assertEquals("Xin chào A", Tpl.fill("Xin chào {{ hoten }}") { if (it == "hoten") "A" else null })
        assertTrue(Tpl.isEmail("a.b@c.vn"))
        assertFalse(Tpl.isEmail("a@b"))
        val legacy = EmailTemplate("h", "s", "<p>Chào {hoten}</p><p>OK</p>", html = true)
        assertEquals("<p>Chào A &amp; B</p><p>OK</p>", Tpl.renderHtml(legacy) { "A & B" })
        assertEquals("Chào A & B OK", Tpl.renderPlain(legacy) { "A & B" })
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
        val onlyNotice = SAMPLE_TEMPLATES.filter { it.group == "notice" }
        assertNull(Tpl.autoTemplate(onlyNotice, 20))
        assertNull(Tpl.autoTemplate(onlyNotice, 45))
        assertNull(Tpl.autoTemplate(emptyList(), 5))
        assertEquals("request", Tpl.groupForDays(30))
        assertNull(Tpl.groupForDays(null))
    }

    @Test
    fun loadingDropsOldBuiltinsKeepsCustom() {
        val saved = listOf(
            EmailTemplate("Thông báo khoản vay", "s", "mẫu có sẵn đã sửa"),      // mẫu có sẵn bản trước (đã sửa)
            EmailTemplate("Cảnh báo khoản vay", "s", "x", group = "warning"),
            EmailTemplate("VPB - Thông báo cuối", "s", "<p>x</p>", html = true),  // mẫu có sẵn bản rất cũ
            EmailTemplate("Cảm ơn đã thanh toán", "s", "x"),
            EmailTemplate("Đánh dấu có sẵn", "s", "x", builtin = true),
            EmailTemplate("Của tôi", "Tiêu đề", "abc", group = "request"),
            EmailTemplate(" của TÔI ", "s", "trùng tên"),
            EmailTemplate("Mẫu riêng 2", "s", "xyz", group = "warning"),
        )
        val user = Tpl.userTemplates(saved)
        assertEquals(listOf("Của tôi", "Mẫu riêng 2"), user.map { it.name })
        assertEquals(listOf("request", "warning"), user.map { it.group })
        assertTrue(user.none { it.builtin })
        assertTrue(Tpl.userTemplates(emptyList()).isEmpty())
    }

    @Test
    fun importWithoutTemplatesLeavesRowsUnassigned() {
        val data = listOf(listOf("Họ và tên", "Mã hợp đồng", "Số ngày quá hạn", "Email"),
            listOf("A", "HD1", "5", "a@x.vn"), listOf("B", "HD2", "45", "b@x.vn"))
        AppState.templates.value = emptyList()
        val r = AppState.importTable("t.xlsx", data)
        assertEquals(2, r.count)
        assertEquals(0, r.auto)
        assertEquals(2, r.empty)
        for (c in AppState.rows.value) {
            assertNull(c.tpl)
            assertEquals("", c.template)
            assertEquals("", AppState.html(c))
            assertTrue(c.error.contains("Chưa gán mẫu"))
        }
        // Chỉ có mẫu Thông báo: dòng 45 ngày (Cảnh báo) không có mẫu
        AppState.templates.value = SAMPLE_TEMPLATES.filter { it.group == "notice" }
        AppState.importTable("t.xlsx", data)
        val rows = AppState.rows.value
        assertEquals("Mẫu TB 1 (tự động)", rows[0].template)
        assertNull(rows[1].tpl)
        assertEquals("", rows[1].template)
    }
}
