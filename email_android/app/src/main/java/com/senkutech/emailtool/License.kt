package com.senkutech.emailtool

import android.annotation.SuppressLint
import android.content.Context
import android.os.Build
import android.provider.Settings
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.time.Duration
import java.time.Instant
import java.time.LocalDateTime
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter

/**
 * Port của license_client.py: 1 key = 1 thiết bị cố định (key dùng trên PC không dùng được trên điện thoại).
 * Gọi Supabase RPC activate_product_license / verify_product_license, cache kết quả 24h, mất mạng dùng tiếp tới 72h.
 */
open class LicenseException(message: String, val code: String = "ERROR", var expiresAt: String? = null) : Exception(message)
class LicenseNetworkException(message: String) : LicenseException(message, "NETWORK")

data class LicenseInfo(val key: String, val json: JSONObject, val offline: Boolean = false) {
    val expiresAt: String? get() = json.optString("expires_at").takeIf { it.isNotEmpty() && it != "null" }
    val customerName: String? get() = json.optString("customer_name").takeIf { it.isNotEmpty() && it != "null" }
}

class LicenseClient(context: Context) {
    companion object {
        private const val SUPABASE_URL = "https://xwnnwaoauynqszgcmnyz.supabase.co"
        private const val SUPABASE_KEY = "sb_publishable_veYhYiqRwkKCuNrcpoADbA_Xag5qWR0"   // publishable key, chỉ gọi được RPC
        private const val PRODUCT = "email_mobile"   // key Email điện thoại (khác key Email máy tính, không dùng lẫn)
        private const val CACHE_HOURS = 24L
        private const val OFFLINE_HOURS = 72L
        private const val SIGN_SALT = "spam-single-machine-v1"
        const val WARN_DAYS = 7
        private val FMT = DateTimeFormatter.ofPattern("dd/MM/yyyy HH:mm")

        fun parseInstant(iso: String): Instant = try {
            OffsetDateTime.parse(iso).toInstant()
        } catch (e: Exception) {
            LocalDateTime.parse(iso).atZone(ZoneId.systemDefault()).toInstant()
        }

        fun fmtDate(iso: String?): String = iso?.let { parseInstant(it).atZone(ZoneId.systemDefault()).format(FMT) } ?: ""

        /** Số ngày còn lại (làm tròn lên); null = vĩnh viễn. */
        fun daysLeft(info: LicenseInfo): Long? {
            val exp = info.expiresAt ?: return null
            val sec = Duration.between(Instant.now(), parseInstant(exp)).seconds
            return maxOf(0, (sec + 86399) / 86400)
        }

        fun normalizeKey(key: String): String =
            key.uppercase().filter { it.isLetterOrDigit() }.take(16).chunked(4).joinToString("-")

        fun errorPopup(e: LicenseException, machineId: String): Pair<String, String> = when (e.code) {
            "NOT_FOUND", "INVALID_INPUT" -> "Sai License Key" to
                "Key không đúng hoặc không tồn tại.\n\nVui lòng kiểm tra lại key (dạng XXXX-XXXX-XXXX-XXXX) hoặc liên hệ người bán."
            "EXPIRED" -> "Key đã hết hạn" to
                "License Key đã hết hạn${e.expiresAt?.let { " vào " + fmtDate(it) } ?: ""}.\n\nVui lòng liên hệ người bán để gia hạn hoặc mua key mới."
            "MACHINE_LOCKED", "DEVICE_LIMIT" -> "Key đã được dùng trên điện thoại khác" to
                "Mỗi License Key Email điện thoại chỉ dùng cho 1 điện thoại, và key này đã kích hoạt trên một điện thoại khác.\n\n" +
                "Muốn dùng trên điện thoại này, bạn cần MUA KEY MỚI.\n\nMã máy: $machineId"
            "WRONG_PRODUCT" -> "Key không đúng loại" to ((e.message ?: "") +
                "\n\nApp điện thoại cần key EMAIL ĐIỆN THOẠI. Key Email máy tính không dùng được trên điện thoại.")
            "LOCKED" -> "Key đang bị khóa" to "${e.message}\n\nVui lòng liên hệ người bán."
            "REVOKED" -> "Key đã bị thu hồi" to "Key đã bị thu hồi và không dùng được nữa. Vui lòng mua key mới."
            "USER_BLOCKED" -> "Tài khoản bị khóa" to "Tài khoản khách hàng của key này đã bị khóa. Vui lòng liên hệ người bán."
            "NOT_ACTIVATED" -> "Cần kích hoạt lại" to "Máy này chưa được kích hoạt key. Vui lòng nhập lại key."
            "NETWORK" -> "Không kết nối được máy chủ" to (e.message ?: "")
            else -> "Lỗi bản quyền" to (e.message ?: "")
        }
    }

    private val prefs = context.getSharedPreferences("license", Context.MODE_PRIVATE)

    /**
     * Mã máy cố định theo ANDROID_ID (không đổi trừ khi khôi phục cài đặt gốc).
     * Tiền tố "m:" để server biết đây là điện thoại: chỉ key điện thoại (sms_mobile, email_mobile) nhận mã này.
     */
    @SuppressLint("HardwareIds")
    val machineId: String = "m:" + sha256("android|" + deviceSeed(context)).take(32).uppercase()

    /** ANDROID_ID; máy không có thì dùng mã ngẫu nhiên tạo 1 lần (không dùng tên đời máy vì nhiều máy trùng nhau). */
    @SuppressLint("HardwareIds")
    private fun deviceSeed(context: Context): String =
        Settings.Secure.getString(context.contentResolver, Settings.Secure.ANDROID_ID)?.takeIf { it.isNotBlank() }
            ?: prefs.getString("install_id", null)
            ?: ("install:" + java.util.UUID.randomUUID()).also { prefs.edit().putString("install_id", it).apply() }

    private fun sha256(s: String) = MessageDigest.getInstance("SHA-256").digest(s.toByteArray()).joinToString("") { "%02x".format(it) }

    private fun call(fn: String, params: JSONObject): JSONObject {
        val data: JSONObject
        try {
            val conn = URL("$SUPABASE_URL/rest/v1/rpc/$fn").openConnection() as HttpURLConnection
            conn.requestMethod = "POST"
            conn.connectTimeout = 10_000
            conn.readTimeout = 10_000
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/json")
            conn.setRequestProperty("apikey", SUPABASE_KEY)
            conn.outputStream.use { it.write(params.toString().toByteArray()) }
            val code = conn.responseCode
            if (code >= 500 || code == 429)   // máy chủ bảo trì / quá tải: coi như mất mạng tạm thời (dùng tiếp 72h)
                throw LicenseNetworkException("Máy chủ bản quyền đang bận hoặc bảo trì (mã $code). Thử lại sau.")
            if (code !in 200..299) throw LicenseException("Máy chủ bản quyền báo lỗi (mã $code)", "HTTP_$code")
            data = JSONObject(conn.inputStream.bufferedReader().readText())
        } catch (e: LicenseException) {
            throw e
        } catch (e: IOException) {
            throw LicenseNetworkException("Không kết nối được máy chủ bản quyền. Kiểm tra mạng rồi thử lại.")
        } catch (e: Exception) {
            throw LicenseException("Máy chủ bản quyền trả dữ liệu lạ: ${e.message}")
        }
        if (data.optBoolean("valid") != true) {
            throw LicenseException(data.optString("message").ifEmpty { "Key không hợp lệ" }, data.optString("code").ifEmpty { "ERROR" })
        }
        return data
    }

    fun activate(rawKey: String): LicenseInfo {
        val key = normalizeKey(rawKey)
        val info = call("activate_product_license", JSONObject()
            .put("p_product", PRODUCT).put("p_license_key", key)
            .put("p_machine_id", machineId).put("p_device_name", "${Build.MANUFACTURER} ${Build.MODEL}"))
        return save(key, info)
    }

    fun verify(key: String, event: String = "verify"): LicenseInfo {
        val info = call("verify_product_license", JSONObject()
            .put("p_product", PRODUCT).put("p_license_key", normalizeKey(key))
            .put("p_machine_id", machineId).put("p_event", event))
        return save(normalizeKey(key), info)
    }

    private fun sign(key: String, info: String, verifiedAt: String) =
        sha256(listOf(SIGN_SALT, PRODUCT, machineId, key, verifiedAt, info).joinToString("|"))

    private fun save(key: String, info: JSONObject): LicenseInfo {
        val at = Instant.now().toString()
        val s = info.toString()
        prefs.edit().putString("key", key).putString("info", s).putString("at", at).putString("sig", sign(key, s, at)).apply()
        return LicenseInfo(key, info)
    }

    fun savedKey(): String? = prefs.getString("key", null)

    private fun usable(maxHours: Long): LicenseInfo? = try {
        val key = prefs.getString("key", null)!!
        val info = prefs.getString("info", null)!!
        val at = prefs.getString("at", null)!!
        if (prefs.getString("sig", null) != sign(key, info, at)) null
        else {
            val age = Duration.between(Instant.parse(at), Instant.now())
            val li = LicenseInfo(key, JSONObject(info))
            when {
                age.isNegative || age.toHours() >= maxHours -> null   // âm: đồng hồ bị chỉnh lùi
                li.expiresAt?.let { parseInstant(it).isBefore(Instant.now()) } == true -> null
                else -> li
            }
        }
    } catch (e: Exception) {
        null
    }

    /** Key đã lưu còn dùng được không. null -> cần nhập key. Server từ chối -> LicenseException. Gọi ngoài main thread. */
    fun check(event: String = "verify"): LicenseInfo? {
        val key = savedKey() ?: return null
        usable(CACHE_HOURS)?.let { return it }
        return try {
            verify(key, event)
        } catch (e: LicenseNetworkException) {
            usable(OFFLINE_HOURS)?.copy(offline = true) ?: throw e
        } catch (e: LicenseException) {
            e.expiresAt = e.expiresAt ?: runCatching { LicenseInfo(key, JSONObject(prefs.getString("info", "{}")!!)).expiresAt }.getOrNull()
            throw e
        }
    }

    fun statusText(info: LicenseInfo): String {
        val left = daysLeft(info)
        val expiry = if (left == null) "vĩnh viễn" else "hạn đến ${fmtDate(info.expiresAt)} (còn $left ngày)"
        return buildString {
            append("🔑 ${info.key} · $expiry")
            info.customerName?.let { append(" · $it") }
            if (info.offline) append(" · ngoại tuyến")
        }
    }
}
