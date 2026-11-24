package com.senkutech.smstool

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Test

/** Danh sách khách lưu ra file phải đọc lại y nguyên (app bị Android tắt khi chạy nền). */
class SessionTest {
    @Test
    fun roundTripKeepsEditsSelectionAndStatus() {
        AppState.templates.value = SAMPLE_TEMPLATES
        AppState.importTable("kh.xlsx", listOf(
            listOf("Họ và tên", "Mã hợp đồng", "Số ngày quá hạn", "Số tiền thanh toán", "Số điện thoại", "Chi nhánh"),
            listOf("Nguyễn Văn A", "HD1", "5", "1500000", "0901234567", "Hà Nội"),
            listOf("Trần Thị B", "HD2", "40", "200000", "0912345678", "HCM"),
            listOf("Lê C", "HD3", "1", "100", "0987654321", ""),
        ))
        val ids = AppState.rows.value.map { it.id }
        AppState.setMessage(listOf(ids[0]), "Chào {Họ và tên} - {Chi nhánh}", "Sửa riêng")
        AppState.update(ids[1]) { it.copy(selected = false, status = Status.DELIVERED, detail = "1 tin") }
        AppState.update(ids[2]) { it.copy(status = Status.SENDING) }
        val before = Session.Data(AppState.fileName.value, AppState.chips.value, AppState.rows.value)

        val back = Session.decode(Session.encode(before))!!
        assertEquals("kh.xlsx", back.fileName)
        assertEquals(before.chips, back.chips)
        assertEquals(before.rows.take(2), back.rows.take(2))
        // đang gửi dở lúc app bị tắt -> không biết khách nhận chưa: bỏ tích, "Chưa xác nhận"
        assertEquals(Status.UNCONFIRMED, back.rows[2].status)
        assertFalse(back.rows[2].selected)
    }

    @Test
    fun encodeAlwaysSavesLatestChanges() {
        AppState.templates.value = SAMPLE_TEMPLATES
        AppState.importTable("a.xlsx", listOf(
            listOf("Họ và tên", "Mã hợp đồng", "Số ngày quá hạn", "Số điện thoại", "Email"),
            listOf("A", "HD1", "5", "0901234567", "a@x.com"),
            listOf("B", "HD2", "6", "0901234568", "b@x.com"),
        ))
        fun snap() = Session.Data(AppState.fileName.value, AppState.chips.value, AppState.rows.value)
        Session.encode(snap())
        val id = AppState.rows.value[1].id
        AppState.update(id) { it.copy(status = Status.DELIVERED).copy(selected = false) }
        val back = Session.decode(Session.encode(snap()))!!
        assertEquals(AppState.rows.value, back.rows)   // dòng vừa đổi được ghi bản mới
        AppState.importTable("b.xlsx", listOf(listOf("Họ và tên", "Mã hợp đồng", "Số điện thoại", "Email"),
            listOf("C", "HD9", "0901234569", "c@x.com")))
        assertEquals(listOf("C"), Session.decode(Session.encode(snap()))!!.rows.map { it.name })
    }

    @Test
    fun putTemplateRejectsRetiredBuiltinName() {
        AppState.templates.value = SAMPLE_TEMPLATES
        val n = AppState.templates.value.size
        // tên mẫu có sẵn của bản cũ: đọc lại file sẽ bị bỏ -> phải từ chối ngay, không để mẫu tự biến mất
        assertFalse(AppState.putTemplate(null, AppState.templates.value[0].copy(name = "Đề nghị thanh toán")))
        assertFalse(AppState.putTemplate(0, AppState.templates.value[0].copy(name = "thông báo khoản vay")))
        assertEquals(n, AppState.templates.value.size)
    }

    @Test
    fun putTemplateRejectsDuplicateName() {
        AppState.templates.value = SAMPLE_TEMPLATES
        val first = AppState.templates.value[0]
        val n = AppState.templates.value.size
        // không gọi saveTemplates thật (cần Context) khi trùng tên -> chỉ kiểm tra nhánh từ chối
        assertFalse(AppState.putTemplate(null, AppState.templates.value[1].copy(name = " " + first.name.uppercase())))
        assertFalse(AppState.putTemplate(1, AppState.templates.value[1].copy(name = first.name)))
        assertEquals(n, AppState.templates.value.size)
    }

    @Test
    fun brokenFileIgnored() {
        assertNull(Session.decode("{not json"))
        assertNull(Session.decode("""{"v":1}"""))
    }
}
