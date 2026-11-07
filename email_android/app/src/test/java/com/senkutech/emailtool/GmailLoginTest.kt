package com.senkutech.emailtool

import org.junit.Test

/** Đăng nhập thử Gmail thật (không gửi thư). Chạy: GMAIL_USER=... GMAIL_PASS=... ./gradlew testDebugUnitTest */
class GmailLoginTest {
    @Test
    fun loginOnly() {
        val user = System.getenv("GMAIL_USER") ?: return
        val pass = System.getenv("GMAIL_PASS") ?: return
        SmtpClient(user, pass).use { it.connect() }
    }
}
