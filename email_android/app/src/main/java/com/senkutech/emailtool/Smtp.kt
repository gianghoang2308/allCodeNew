package com.senkutech.emailtool

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.net.Socket
import java.io.BufferedReader
import java.io.IOException
import java.io.InputStreamReader
import java.io.OutputStream
import java.net.InetSocketAddress
import java.security.KeyStore
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter
import java.util.Locale
import java.util.UUID
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import javax.net.ssl.SSLSocket
import javax.net.ssl.SSLSocketFactory

/**
 * Lỗi SMTP. code = mã trả lời của máy chủ (0 = lỗi mạng). auth = sai Gmail / Mật khẩu ứng dụng.
 * limit = Gmail báo hết hạn mức gửi trong ngày.
 */
class SmtpException(message: String, val code: Int = 0, val auth: Boolean = false, val limit: Boolean = false) : IOException(message) {
    /** Mất kết nối (mạng chập chờn / máy chủ ngắt) -> nên kết nối lại rồi gửi lại 1 lần. */
    val connection: Boolean get() = code == 0 || code == 421
    /** Không gửi tiếp được email nào nữa -> dừng cả lượt. */
    val fatal: Boolean get() = auth || limit
}

/**
 * Client SMTP tối giản cho Gmail (smtp.gmail.com:465, SSL), giống smtplib.SMTP_SSL bản PC:
 * đăng nhập bằng Mật khẩu ứng dụng, gửi email multipart/alternative (chữ thường + HTML), UTF-8.
 */
class SmtpClient(
    private val user: String,
    private val password: String,
    private val host: String = HOST,
    private val port: Int = PORT,
    private val ssl: Boolean = true,   // false: chỉ dùng cho test với máy chủ giả
) : AutoCloseable {
    companion object {
        const val HOST = "smtp.gmail.com"
        const val PORT = 465
        private const val TIMEOUT_MS = 30_000
    }

    private var socket: Socket? = null
    private lateinit var reader: BufferedReader
    private lateinit var out: OutputStream

    val isOpen: Boolean get() = socket?.let { it.isConnected && !it.isClosed } == true

    /** Đã đẩy xong nội dung email lên Gmail, đang chờ Gmail xác nhận (lỗi lúc này = chưa chắc đã gửi hay chưa). */
    var dataSent = false
        private set

    fun connect() {
        close()
        val s = if (ssl) SSLSocketFactory.getDefault().createSocket() else Socket()
        try {
            s.connect(InetSocketAddress(host, port), TIMEOUT_MS)
            s.soTimeout = TIMEOUT_MS
            (s as? SSLSocket)?.startHandshake()
        } catch (e: IOException) {
            runCatching { s.close() }
            throw SmtpException("Không kết nối được Gmail (${e.message ?: e.javaClass.simpleName}). Kiểm tra mạng.")
        }
        socket = s
        reader = BufferedReader(InputStreamReader(s.inputStream, Charsets.UTF_8))
        out = s.outputStream
        expect(220)
        command("EHLO emailtool.local", 250)
        command("AUTH LOGIN", 334)
        command(b64(user), 334)
        val (code, text) = send(b64(password))
        if (code != 235) {
            close()
            throw SmtpException(
                if (code == 535) "Gmail từ chối đăng nhập: sai địa chỉ Gmail hoặc Mật khẩu ứng dụng (không dùng mật khẩu Gmail thường)."
                else "Gmail báo lỗi đăng nhập ($code): $text", code, auth = code == 535)
        }
    }

    /** Gửi 1 email. Ném SmtpException: perMessage = chỉ email này lỗi; còn lại = mất kết nối / tài khoản. */
    fun sendMail(fromName: String, to: String, subject: String, plain: String, html: String) {
        dataSent = false
        if (!isOpen) connect()
        command("MAIL FROM:<$user>", 250)
        command("RCPT TO:<$to>", 250, 251)
        command("DATA", 354)
        val boundary = "=_" + UUID.randomUUID().toString().replace("-", "")
        val msg = buildString {
            append("Date: ").append(ZonedDateTime.now().format(DateTimeFormatter.RFC_1123_DATE_TIME.withLocale(Locale.US))).append("\r\n")
            append("From: ").append(address(fromName.ifBlank { user }, user)).append("\r\n")
            append("To: <").append(to).append(">\r\n")
            append("Subject: ").append(encodeHeader(subject)).append("\r\n")
            append("Message-ID: <").append(UUID.randomUUID()).append("@").append(user.substringAfter('@', "gmail.com")).append(">\r\n")
            append("MIME-Version: 1.0\r\n")
            append("Content-Type: multipart/alternative; boundary=\"").append(boundary).append("\"\r\n\r\n")
            for ((type, body) in listOf("text/plain" to plain, "text/html" to html)) {
                append("--").append(boundary).append("\r\n")
                append("Content-Type: ").append(type).append("; charset=\"utf-8\"\r\n")
                append("Content-Transfer-Encoding: base64\r\n\r\n")
                append(java.util.Base64.getMimeEncoder().encodeToString(body.toByteArray(Charsets.UTF_8)))
                append("\r\n")
            }
            append("--").append(boundary).append("--\r\n")
        }
        // Base64 không có dòng bắt đầu bằng "." nên không cần dot-stuffing
        try {
            out.write(msg.toByteArray(Charsets.US_ASCII))
        } catch (e: IOException) {
            close()
            throw SmtpException("Mất kết nối Gmail (${e.message ?: "lỗi mạng"})")
        }
        dataSent = true
        command(".", 250)
    }

    override fun close() {
        socket?.let { s ->
            runCatching { if (!s.isClosed) { out.write("QUIT\r\n".toByteArray()); out.flush() } }
            runCatching { s.close() }
        }
        socket = null
    }

    private fun b64(s: String) = java.util.Base64.getEncoder().encodeToString(s.toByteArray(Charsets.UTF_8))

    /** Tiêu đề có dấu -> =?UTF-8?B?...?= (chia nhỏ để mỗi đoạn ≤ 75 ký tự). */
    private fun encodeHeader(s: String): String {
        if (s.all { it.code in 32..126 }) return s
        val words = ArrayList<String>()
        val sb = StringBuilder()
        for (ch in s.codePoints().toArray()) {
            val next = sb.toString() + String(Character.toChars(ch))
            if (next.toByteArray(Charsets.UTF_8).size > 45) { words += b64(sb.toString()); sb.clear() }
            sb.appendCodePoint(ch)
        }
        if (sb.isNotEmpty()) words += b64(sb.toString())
        return words.joinToString("\r\n ") { "=?UTF-8?B?$it?=" }
    }

    private fun address(name: String, email: String) = encodeHeader(name.replace("\"", "'")).let {
        if (it == name) "\"$name\" <$email>" else "$it <$email>"
    }

    private fun send(line: String): Pair<Int, String> {
        try {
            out.write((line + "\r\n").toByteArray(Charsets.UTF_8))
            out.flush()
        } catch (e: IOException) {
            close()
            throw SmtpException("Mất kết nối Gmail (${e.message ?: "lỗi mạng"})")
        }
        return reply()
    }

    private fun reply(): Pair<Int, String> {
        val text = StringBuilder()
        while (true) {
            val l = try { reader.readLine() } catch (e: IOException) { null }
            if (l == null) { close(); throw SmtpException("Mất kết nối Gmail") }
            text.append(l.drop(4)).append(' ')
            if (l.length < 4 || l[3] != '-') return (l.take(3).toIntOrNull() ?: 0) to text.toString().trim()
        }
    }

    private fun expect(vararg ok: Int) {
        val (code, text) = reply()
        if (code !in ok) { close(); throw SmtpException("Gmail báo lỗi ($code): $text", code) }
    }

    private fun command(line: String, vararg ok: Int) {
        val (code, text) = send(line)
        if (code !in ok) {
            // lỗi của riêng email này: báo lại cho máy chủ để dùng tiếp kết nối
            if (code in 400..599 && code != 421) runCatching { send("RSET") } else close()
            val limit = "limit" in text.lowercase() || "5.4.5" in text
            throw SmtpException(when {
                limit -> "Gmail báo đã hết hạn mức gửi trong ngày ($code): $text"
                line.startsWith("RCPT") -> "Gmail từ chối địa chỉ người nhận ($code): $text"
                code == 421 -> "Gmail ngắt kết nối ($code): $text"
                else -> "Gmail báo lỗi ($code): $text"
            }, code, limit = limit)
        }
    }
}

/** Tài khoản Gmail gửi thư — mỗi điện thoại tự nhập. Mật khẩu ứng dụng mã hóa bằng Android Keystore (chỉ máy này giải mã được). */
object GmailSettings {
    const val APP_PASSWORD_URL = "https://myaccount.google.com/apppasswords"
    private const val KEY_ALIAS = "gmail_app_password"

    data class Account(val user: String, val password: String, val fromName: String) {
        val configured: Boolean get() = user.isNotEmpty() && password.isNotEmpty()
    }

    private fun prefs(ctx: Context) = ctx.getSharedPreferences("gmail", Context.MODE_PRIVATE)

    fun load(ctx: Context): Account {
        val p = prefs(ctx)
        val pass = p.getString("password", null)?.let { runCatching { decrypt(it) }.getOrNull() } ?: ""
        return Account(p.getString("user", "") ?: "", pass, p.getString("from_name", "") ?: "")
    }

    fun save(ctx: Context, a: Account) {
        prefs(ctx).edit().putString("user", a.user).putString("password", encrypt(a.password))
            .putString("from_name", a.fromName).apply()
    }

    private fun key(): SecretKey {
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (ks.getKey(KEY_ALIAS, null) as? SecretKey)?.let { return it }
        val gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        gen.init(KeyGenParameterSpec.Builder(KEY_ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
        return gen.generateKey()
    }

    private fun encrypt(text: String): String {
        val c = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE, key()) }
        return Base64.encodeToString(c.iv + c.doFinal(text.toByteArray(Charsets.UTF_8)), Base64.NO_WRAP)
    }

    private fun decrypt(token: String): String {
        val data = Base64.decode(token, Base64.NO_WRAP)
        val c = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, data, 0, 12)) }
        return String(c.doFinal(data, 12, data.size - 12), Charsets.UTF_8)
    }
}
