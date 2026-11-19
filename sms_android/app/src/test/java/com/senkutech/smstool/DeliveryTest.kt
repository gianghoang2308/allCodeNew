package com.senkutech.smstool

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Before
import org.junit.Test

/** Trạng thái sau khi gửi: đã gửi đi / đã tới máy / không tới máy, kể cả tin nhiều phần và báo nhận về trễ. */
class DeliveryTest {
    private fun customer(id: Int) = Customer(id, "0901234567", "A", "HD$id", "", "", "", "", emptyMap(), "x", "")

    @Before
    fun setUp() {
        AppState.rows.value = listOf(customer(1), customer(2))
    }

    private fun row(id: Int) = AppState.rows.value.first { it.id == id }

    private fun sendOk(id: Int, seq: Long, parts: Int) {
        AppState.track(id, seq, parts)
        repeat(parts) { AppState.onSent(id, seq, true, "") }
    }

    @Test
    fun sentIsNotDeliveredUntilCarrierConfirms() {
        sendOk(1, 10, 1)
        assertEquals(Status.SENT, row(1).status)
        assertEquals("Đã gửi đi", Status.label(row(1).status))
        AppState.onDelivered(1, 10, true)
        assertEquals(Status.DELIVERED, row(1).status)
        assertEquals("Đã tới máy", Status.label(row(1).status))
    }

    @Test
    fun multipartNeedsAllPartsDelivered() {
        sendOk(1, 11, 3)
        AppState.onDelivered(1, 11, true)
        AppState.onDelivered(1, 11, true)
        assertEquals(Status.SENT, row(1).status)
        AppState.onDelivered(1, 11, true)
        assertEquals(Status.DELIVERED, row(1).status)
    }

    @Test
    fun oneFailedPartMarksNotDeliveredImmediately() {
        sendOk(1, 12, 5)
        AppState.onDelivered(1, 12, false)   // các phần khác không bao giờ báo về
        assertEquals(Status.NOT_DELIVERED, row(1).status)
        AppState.onDelivered(1, 12, true)    // phần sau báo tới cũng không đổi lại thành "tới máy"
        assertEquals(Status.NOT_DELIVERED, row(1).status)
    }

    @Test
    fun lateReportAfterAppRestartUsesSavedRow() {
        sendOk(1, 13, 2)
        // App bị tắt: mất Track trong RAM, danh sách đọc lại từ session.json
        val saved = Session.encode(Session.Data("f.xlsx", emptyList(), AppState.rows.value))
        AppState.rows.value = Session.decode(saved)!!.rows
        assertEquals(13L, row(1).seq)
        AppState.onDelivered(1, 13, true)
        AppState.onDelivered(1, 13, true)
        assertEquals(Status.DELIVERED, row(1).status)
    }

    @Test
    fun reportForOlderSendIsIgnored() {
        sendOk(1, 14, 1)
        sendOk(1, 15, 1)   // gửi lại
        AppState.onDelivered(1, 14, false)
        assertEquals(Status.SENT, row(1).status)
    }

    @Test
    fun tpStatusMapping() {
        assertEquals(true, deliveryResult(0))
        assertEquals(true, deliveryResult(1))     // đã chuyển tiếp, không xác nhận được: vẫn là tới
        assertNull(deliveryResult(32))            // nhà mạng còn đang thử
        assertEquals(false, deliveryResult(72))   // 0x48: lỗi vĩnh viễn
        assertEquals(false, deliveryResult(96))
    }

    @Test
    fun historyShowsOneLinePerSendWithLatestStatus() {
        val c = customer(1)
        val lines = listOf(
            AppState.historyLine("t1", c, Status.SENT, "", 20),
            AppState.historyLine("t2", customer(2), Status.SENT, "", 21),
            AppState.historyLine("t3", c, Status.NOT_DELIVERED, "", 20),
            """{"time":"old","phone":"1","status":"Đã gửi"}""",   // dòng bản cũ, không có seq
        )
        val h = AppState.mergeHistory(lines, 300)
        assertEquals(listOf("old", "t2", "t1"), h.map { it.optString("time") })
        assertEquals(Status.NOT_DELIVERED, h[2].optString("status"))
    }
}
