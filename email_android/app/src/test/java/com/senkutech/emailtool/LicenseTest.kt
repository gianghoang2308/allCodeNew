package com.senkutech.emailtool

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** Ánh xạ phản hồi server bản quyền giống license_client.py (không gọi server thật). */
class LicenseTest {
    private fun err(code: Int, body: String?): LicenseException =
        runCatching { LicenseClient.parseResponse(code, body) }.exceptionOrNull() as LicenseException

    @Test
    fun okResponse() {
        val d = LicenseClient.parseResponse(200, """{"valid":true,"expires_at":null}""")
        assertEquals(true, d.opt("valid"))
    }

    @Test
    fun invalidKeyIsLicenseError() {
        val e = err(200, """{"valid":false,"code":"NOT_FOUND","message":"Key không tồn tại"}""")
        assertTrue(e !is LicenseNetworkException)
        assertEquals("NOT_FOUND", e.code)
        assertEquals("Key không tồn tại", e.message)
        assertEquals("ERROR", err(200, """{"valid":"true"}""").code)
        assertEquals("ERROR", err(200, "[1,2]").code)
    }

    @Test
    fun nonJsonOrTruncatedIsNetwork() {
        assertTrue(err(200, "<html><body>Hotel Wi-Fi login</body></html>") is LicenseNetworkException)
        assertTrue(err(200, """{"valid":tr""") is LicenseNetworkException)
        assertTrue(err(200, """{"valid":true""") is LicenseNetworkException)
        assertTrue(err(200, "") is LicenseNetworkException)
        assertTrue(err(200, null) is LicenseNetworkException)
    }

    @Test
    fun serverSideHttpErrorsAreNetworkBusy() {
        for (code in listOf(401, 403, 408, 429, 500, 502, 503)) {
            val e = err(code, "<html>bad gateway</html>")
            assertTrue("mã $code", e is LicenseNetworkException)
            assertTrue((e as LicenseNetworkException).busy)
            assertEquals("NETWORK", e.code)
        }
        assertEquals("Máy chủ bản quyền đang bận", LicenseClient.errorPopup(err(503, null), "m:X").first)
        assertEquals("Không kết nối được máy chủ",
            LicenseClient.errorPopup(LicenseNetworkException("x"), "m:X").first)
    }

    @Test
    fun postgrestTriggerMessages() {
        val e = err(400, """{"code":"P0001","message":"DEVICE_LIMIT: key đã dùng trên máy khác"}""")
        assertEquals("DEVICE_LIMIT", e.code)
        assertEquals("MACHINE_LOCKED", err(409, """{"message":"MACHINE_LOCKED"}""").code)
        // message trigger ưu tiên hơn mã 5xx
        assertEquals("MACHINE_LOCKED", err(500, """{"message":"MACHINE_LOCKED x"}""").code)
        val other = err(404, """{"message":"function not found"}""")
        assertEquals("HTTP_404", other.code)
        assertTrue(other.message!!.contains("function not found"))
        assertEquals("HTTP_400", err(400, "not json").code)
    }

    @Test
    fun normalizeKeyUndoesTelexMerge() {
        assertEquals("6B29-C31D-DB5E-42C5", LicenseClient.normalizeKey("6b29-c31Đ-B5E-42C5"))   // "D-D" -> "Đ"
        assertEquals("AA12-EE34-DD56-7890", LicenseClient.normalizeKey("Â12-Ê34-đ56-7890"))
        assertEquals("6B29-C31D-DB5E-42C5", LicenseClient.normalizeKey(" 6b29 c31d db5e 42c5 "))
    }
}
