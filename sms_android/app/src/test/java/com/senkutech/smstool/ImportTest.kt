package com.senkutech.smstool

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.File

/** Chạy: SMS_TEST_XLSX=đường_dẫn_file.xlsx ./gradlew testDebugUnitTest */
class ImportTest {
    @Test
    fun importRealFile() {
        val path = System.getenv("SMS_TEST_XLSX") ?: return
        AppState.templates.value = SAMPLE_TEMPLATES
        val table = File(path).inputStream().use { Xlsx.read(it) }
        val r = AppState.importTable(File(path).name, table)
        val out = StringBuilder("RESULT $r\nCHIPS ${AppState.chips.value}\n")
        AppState.rows.value.forEach { out.append("${it.phone} | ${it.days} | ${it.due} | ${it.amount} | ${it.template} | ${it.rendered} | ${it.error}\n") }
        File(System.getenv("SMS_TEST_OUT") ?: "build/import_test.txt").writeText(out.toString())
    }

    @Test
    fun writeThenRead() {
        val bos = ByteArrayOutputStream()
        Xlsx.write(bos, listOf("SĐT", "Tên"), listOf(listOf("0901234567", "Nguyễn <A> & B")))
        val back = Xlsx.read(ByteArrayInputStream(bos.toByteArray()))
        assertEquals(listOf(listOf("SĐT", "Tên"), listOf("0901234567", "Nguyễn <A> & B")), back)
    }

    @Test
    fun statusLabels() {
        assertEquals("Đã tới máy", Status.label(Status.DELIVERED))
        assertEquals("Đã gửi đi", Status.label(Status.SENT))
        assertEquals("Gửi lỗi", Status.label(Status.FAILED))
        assertEquals("Không tới máy", Status.label(Status.NOT_DELIVERED))
        assertEquals("Chưa xác nhận", Status.label(Status.UNCONFIRMED))
        assertEquals("Chưa gửi", Status.label(Status.WAITING))
        AppState.templates.value = SAMPLE_TEMPLATES
        AppState.importTable("t.xlsx", listOf(
            listOf("Họ và tên", "Mã hợp đồng", "Số ngày quá hạn", "Số tiền thanh toán", "Số điện thoại", "Trạng thái"),
            listOf("A", "HD1", "5", "1000", "0901234567", "Đã gửi"),
            listOf("B", "HD2", "5", "1000", "0901234568", "Thành công"),
            listOf("C", "HD3", "5", "1000", "0901234569", ""),
            listOf("D", "HD4", "5", "1000", "0901234570", "Chưa xác nhận"),
            listOf("E", "HD5", "5", "1000", "0901234571", "Đã tới máy"),
            listOf("F", "HD6", "5", "1000", "0901234572", "Không tới máy"),
        ))
        val r = AppState.rows.value
        assertEquals(listOf("Đã gửi đi", "Đã gửi đi", "Chưa gửi", "Chưa xác nhận", "Đã tới máy", "Chưa gửi"),
            r.map { Status.label(it.status) })
        assertEquals(listOf(false, false, true, false, false, true), r.map { it.selected })
        assertEquals("Chưa xác nhận", AppState.exportRows().second[3].last())
        assertEquals("Đã gửi đi", AppState.exportRows().second[0].last())
        assertEquals("Đã tới máy", AppState.exportRows().second[4].last())
        assertTrue(AppState.chips.value.none { it.first.contains("Trạng", ignoreCase = true) })
    }

    @Test
    fun exportColumnsMatchHeaders() {
        AppState.templates.value = SAMPLE_TEMPLATES
        AppState.importTable("t.xlsx", listOf(
            listOf("Tên khách hàng", "Số hợp đồng", "Mã khách hàng", "Tổng tiền quá hạn", "Số ngày quá hạn",
                "Số tiền thanh toán tối thiểu", "Số điện thoại", "Email", "Trạng thái"),
            listOf("Nguyen A", "HD1", "KH1", "5000000", "5", "1000000", "0901234567", "a@x.vn", "Đã gửi"),
        ))
        val (h, data) = AppState.exportRows()
        val row = h.zip(data[0]).toMap()
        assertEquals(h.size, data[0].size)
        assertEquals("1", row["STT"])
        assertEquals("HD1", row["Số hợp đồng"])
        assertEquals("KH1", row["Mã khách hàng"])
        assertEquals("Nguyen A", row["Tên khách hàng"])
        assertEquals("0901234567", row["Số điện thoại"])
        assertEquals("a@x.vn", row["Email"])
        assertEquals("Đã gửi đi", row["Trạng thái"])
        // Nhập lại file vừa xuất: dòng đã gửi vẫn giữ trạng thái, không bị chọn gửi lại.
        AppState.importTable("out.xlsx", listOf(h) + data)
        assertEquals("Đã gửi đi", Status.label(AppState.rows.value[0].status))
        assertEquals(false, AppState.rows.value[0].selected)
    }

    @Test
    fun rules() {
        assertEquals("warning", Tpl.autoTemplate(SAMPLE_TEMPLATES, Tpl.daysOverdue("45", ""))?.group)
        assertEquals("notice", Tpl.autoTemplate(SAMPLE_TEMPLATES, -2)?.group)
        assertEquals(null, Tpl.autoTemplate(emptyList(), 45))
        assertEquals("2.000.000", Tpl.formatMoney("2000000"))
        assertEquals("500.000", Tpl.formatMoney("500.000"))
        assertEquals("Ha Manh Cuong Dang", Tpl.removeAccents("Hà Mạnh Cường Đặng"))
        assertTrue(Tpl.smsInfo("Hạ").unicode)
        assertEquals("songay", Tpl.fieldFor("Số ngày quá hạ"))
    }

    @Test
    fun importSkipsRowsWithoutCustomerDataAndDefaultsMinimumAmount() {
        AppState.templates.value = SAMPLE_TEMPLATES
        AppState.importTable("t.xlsx", listOf(
            listOf("Họ và tên", "Mã hợp đồng", "Số điện thoại", "Số ngày quá hạn", "Số tiền thanh toán tối thiểu", "Nội dung", "Ghi chú"),
            listOf("", "", "", "", "", "", "Dòng ghi chú thừa"),
            listOf("An", "HD1", "0912345678", "5", "", "Tối thiểu {min}, hạn {han}", ""),
        ))

        assertEquals(1, AppState.rows.value.size)
        val row = AppState.rows.value.single()
        assertEquals("0", row.amount)
        assertEquals("Toi thieu 0, han ${Tpl.deriveDue("5")}", row.rendered)
        assertEquals("", row.error)
    }
}
