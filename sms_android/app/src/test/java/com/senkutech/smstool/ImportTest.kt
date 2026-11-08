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
        AppState.templates.value = Tpl.DEFAULT_TEMPLATES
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
        assertEquals("Đã gửi", Status.label(Status.DELIVERED))
        assertEquals("Đã gửi", Status.label(Status.SENT))
        assertEquals("Chưa gửi", Status.label(Status.FAILED))
        assertEquals("Chưa xác nhận", Status.label(Status.UNCONFIRMED))
        assertEquals("Chưa gửi", Status.label(Status.WAITING))
        AppState.templates.value = Tpl.DEFAULT_TEMPLATES
        AppState.importTable("t.xlsx", listOf(
            listOf("Họ và tên", "Mã hợp đồng", "Số ngày quá hạn", "Số tiền thanh toán", "Số điện thoại", "Trạng thái"),
            listOf("A", "HD1", "5", "1000", "0901234567", "Đã gửi"),
            listOf("B", "HD2", "5", "1000", "0901234568", "Thành công"),
            listOf("C", "HD3", "5", "1000", "0901234569", ""),
            listOf("D", "HD4", "5", "1000", "0901234570", "Chưa xác nhận"),
        ))
        val r = AppState.rows.value
        assertEquals(listOf("Đã gửi", "Đã gửi", "Chưa gửi", "Chưa xác nhận"), r.map { Status.label(it.status) })
        assertEquals(listOf(false, false, true, false), r.map { it.selected })
        assertEquals("Chưa xác nhận", AppState.exportRows().second[3].last())
        assertEquals("Đã gửi", AppState.exportRows().second[0].last())
        assertTrue(AppState.chips.value.none { it.first.contains("Trạng", ignoreCase = true) })
    }

    @Test
    fun rules() {
        assertEquals("Thông báo ngắn", Tpl.autoTemplate(Tpl.DEFAULT_TEMPLATES, Tpl.daysOverdue("45", ""))?.name)
        assertEquals("Nhắc trước hạn", Tpl.autoTemplate(Tpl.DEFAULT_TEMPLATES, -2)?.name)
        assertEquals("2.000.000", Tpl.formatMoney("2000000"))
        assertEquals("500.000", Tpl.formatMoney("500.000"))
        assertEquals("Ha Manh Cuong Dang", Tpl.removeAccents("Hà Mạnh Cường Đặng"))
        assertTrue(Tpl.smsInfo("Hạ").unicode)
        assertEquals("songay", Tpl.fieldFor("Số ngày quá hạ"))
    }
}
