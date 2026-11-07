package com.senkutech.emailtool

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.net.ServerSocket
import java.util.Base64
import java.util.Collections
import kotlin.concurrent.thread

/** Kiểm tra SmtpClient với 1 máy chủ SMTP giả (không SSL, chạy trong máy). */
class SmtpTest {
    private class FakeServer(private val password: String = "good") {
        val server = ServerSocket(0)
        val port get() = server.localPort
        val messages: MutableList<String> = Collections.synchronizedList(ArrayList())
        val commands: MutableList<String> = Collections.synchronizedList(ArrayList())

        init {
            thread(isDaemon = true) {
                while (!server.isClosed) {
                    val s = runCatching { server.accept() }.getOrNull() ?: break
                    thread(isDaemon = true) {
                        s.use {
                            val r = it.getInputStream().bufferedReader()
                            val w = it.getOutputStream().bufferedWriter()
                            fun say(x: String) { w.write(x + "\r\n"); w.flush() }
                            say("220 fake ready")
                            var stage = ""
                            while (true) {
                                val line = r.readLine() ?: break
                                commands += line
                                when {
                                    line.startsWith("EHLO") -> { say("250-fake"); say("250 AUTH LOGIN PLAIN") }
                                    line == "AUTH LOGIN" -> { stage = "user"; say("334 VXNlcm5hbWU6") }
                                    stage == "user" -> { stage = "pass"; say("334 UGFzc3dvcmQ6") }
                                    stage == "pass" -> {
                                        stage = ""
                                        if (String(Base64.getDecoder().decode(line)) == password) say("235 ok")
                                        else say("535 5.7.8 Username and Password not accepted")
                                    }
                                    line.startsWith("MAIL FROM") -> say("250 ok")
                                    line.startsWith("RCPT TO") -> if ("bad@" in line) say("550 5.1.1 no such user") else say("250 ok")
                                    line == "RSET" -> say("250 ok")
                                    line == "DATA" -> {
                                        say("354 go")
                                        val sb = StringBuilder()
                                        while (true) { val l = r.readLine() ?: break; if (l == ".") break; sb.append(l).append("\n") }
                                        messages += sb.toString()
                                        say("250 queued")
                                    }
                                    line == "QUIT" -> { say("221 bye"); break }
                                    else -> say("500 ?")
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    private fun decodePart(msg: String, type: String): String {
        val part = msg.substringAfter("Content-Type: $type").substringAfter("\n\n").substringBefore("\n--")
        return String(Base64.getMimeDecoder().decode(part.trim()), Charsets.UTF_8)
    }

    @Test
    fun sendsUtf8MultipartAndSurvivesBadRecipient() {
        val fake = FakeServer()
        SmtpClient("me@gmail.com", "good", "127.0.0.1", fake.port, ssl = false).use { c ->
            c.sendMail("Phòng Kế Toán", "a@x.vn", "Thông báo hợp đồng HD1 — quá hạn 15 ngày, số tiền 2.000.000 đồng cần thanh toán", "Kính gửi Nguyễn Văn A\n.\nHết", "<p>Kính gửi</p>")
            val err = runCatching { c.sendMail("", "bad@x.vn", "s", "b", "<p>b</p>") }.exceptionOrNull() as SmtpException
            assertEquals(550, err.code)
            assertFalse(err.fatal); assertFalse(err.connection); assertFalse(c.dataSent)
            c.sendMail("", "b@x.vn", "Plain subject", "Body 2", "<p>2</p>")   // kết nối vẫn dùng tiếp được
        }
        Thread.sleep(200)
        assertEquals(2, fake.messages.size)
        val m = fake.messages[0]
        assertTrue(m.contains("To: <a@x.vn>"))
        assertTrue(m.contains("Subject: =?UTF-8?B?"))
        val subjectWords = Regex("=\\?UTF-8\\?B\\?([^?]+)\\?=").findAll(m.substringAfter("Subject:").substringBefore("Message-ID"))
            .map { String(Base64.getDecoder().decode(it.groupValues[1]), Charsets.UTF_8) }.joinToString("")
        assertEquals("Thông báo hợp đồng HD1 — quá hạn 15 ngày, số tiền 2.000.000 đồng cần thanh toán", subjectWords)
        m.substringAfter("Subject:").substringBefore("Message-ID").lines().forEach { assertTrue(it.length <= 78) }
        assertTrue(m.contains("From: =?UTF-8?B?"))
        assertEquals("Kính gửi Nguyễn Văn A\n.\nHết", decodePart(m, "text/plain"))
        assertEquals("<p>Kính gửi</p>", decodePart(m, "text/html"))
        assertTrue(fake.messages[1].contains("Subject: Plain subject"))
        assertTrue(fake.messages[1].contains("From: \"me@gmail.com\" <me@gmail.com>"))
        assertTrue(fake.commands.contains("RSET"))
        fake.server.close()
    }

    @Test
    fun wrongPasswordIsAuthError() {
        val fake = FakeServer()
        val e = runCatching { SmtpClient("me@gmail.com", "wrong", "127.0.0.1", fake.port, ssl = false).use { it.connect() } }
            .exceptionOrNull() as SmtpException
        assertTrue(e.auth); assertTrue(e.fatal)
        assertTrue(e.message!!.contains("Mật khẩu ứng dụng"))
        fake.server.close()
    }

    @Test
    fun noServerIsConnectionError() {
        val port = ServerSocket(0).use { it.localPort }
        val e = runCatching { SmtpClient("me@gmail.com", "x", "127.0.0.1", port, ssl = false).use { it.connect() } }
            .exceptionOrNull() as SmtpException
        assertTrue(e.connection); assertFalse(e.auth)
    }
}
