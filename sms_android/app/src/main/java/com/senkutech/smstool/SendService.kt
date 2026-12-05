package com.senkutech.smstool

import android.app.Activity
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import android.telephony.SmsManager
import android.telephony.SmsMessage
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * Gửi lần lượt các tin đã chọn bằng SIM của máy, giãn cách [delay] giây giữa 2 tin.
 * Chạy dạng foreground service để tắt màn hình / chuyển app vẫn gửi tiếp.
 */
class SendService : Service() {
    companion object {
        const val ACTION_SENT = "com.senkutech.smstool.SENT"
        const val ACTION_DELIVERED = "com.senkutech.smstool.DELIVERED"
        private const val CHANNEL = "sending"
        private const val NOTIF_ID = 1
        private const val FINAL_WAIT_MS = 60_000L

        @Volatile var stopRequested = false

        fun start(ctx: Context, ids: List<Int>, delaySeconds: Int, subId: Int) {
            stopRequested = false
            val i = Intent(ctx, SendService::class.java)
                .putExtra("ids", ids.toIntArray()).putExtra("delay", delaySeconds).putExtra("sub", subId)
            ContextCompat.startForegroundService(ctx, i)
        }
    }

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private var wakeLock: PowerManager.WakeLock? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val ids = intent?.getIntArrayExtra("ids")
        AppState.init(this)
        createChannel()
        // startForegroundService bắt buộc gọi startForeground mỗi lần, kể cả khi thoát sớm (không thì Android đóng app)
        val (done, total) = if (ids != null && !AppState.sending.value) 0 to ids.size else AppState.progress.value
        ServiceCompat.startForeground(this, NOTIF_ID, notification(done, total),
            if (Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE else 0)
        if (ids == null || AppState.sending.value) {   // đang gửi lượt khác / lệnh lỗi: bỏ qua
            if (!AppState.sending.value) {
                ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
                stopSelf()
            }
            return START_NOT_STICKY
        }
        AppState.sending.value = true
        AppState.progress.value = 0 to ids.size
        wakeLock = (getSystemService(POWER_SERVICE) as PowerManager)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "SMSTool:send").apply { acquire(6 * 60 * 60 * 1000L) }
        val delayMs = intent.getIntExtra("delay", 5) * 1000L
        val subId = intent.getIntExtra("sub", -1)
        scope.launch { run(ids.toList(), delayMs, subId) }
        return START_NOT_STICKY
    }

    private suspend fun run(ids: List<Int>, delayMs: Long, subId: Int) {
        val sms = smsManager(subId)
        for ((n, id) in ids.withIndex()) {
            if (stopRequested) break
            val c = AppState.rows.value.firstOrNull { it.id == id } ?: continue
            try {
                send(sms, c)
            } catch (e: Exception) {
                AppState.untrack(id)
                // Lỗi trước khi kịp đánh dấu lần gửi mới thì không gắn mã lần gửi cũ (lịch sử gộp nhầm vào lần trước)
                val cur = AppState.rows.value.firstOrNull { it.id == id } ?: c
                val seq = if (cur.status == Status.SENDING) cur.seq else 0L
                AppState.update(id) { it.copy(status = Status.FAILED, detail = e.message ?: e.toString(), selected = true) }
                AppState.log(cur, Status.FAILED, e.message ?: e.toString(), seq)
            }
            AppState.progress.value = (n + 1) to ids.size
            notify(n + 1, ids.size)
            if (n < ids.size - 1) waitStep(delayMs)
        }
        // Chờ điện thoại báo kết quả các tin cuối
        var waited = 0L
        while (AppState.hasPendingSent() && waited < FINAL_WAIT_MS) { delay(1000); waited += 1000 }
        AppState.markUnconfirmed()

        val idSet = ids.toSet()
        val counts = AppState.rows.value.filter { it.id in idSet }.groupingBy { Status.label(it.status) }.eachCount()
        val summary = counts.entries.sortedByDescending { it.value }.joinToString(", ") { "${it.key}: ${it.value}" }
        AppState.finishedSummary.value = (if (stopRequested) "Đã dừng giữa chừng.\n" else "") + summary
        AppState.sending.value = false
        finish()
    }

    private suspend fun waitStep(ms: Long) {
        var left = ms
        try {
            while (left > 0 && !stopRequested) {
                AppState.nextInSec.value = ((left + 999) / 1000).toInt()   // làm tròn lên: 30, 29, ... 1
                val s = minOf(500L, left); delay(s); left -= s
            }
        } finally {
            AppState.nextInSec.value = 0
        }
    }

    @Suppress("DEPRECATION")
    private fun smsManager(subId: Int): SmsManager {
        if (Build.VERSION.SDK_INT >= 31) {
            val base = getSystemService(SmsManager::class.java)
            return if (subId >= 0) base.createForSubscriptionId(subId) else base
        }
        return if (subId >= 0) SmsManager.getSmsManagerForSubscriptionId(subId) else SmsManager.getDefault()
    }

    private fun send(sms: SmsManager, c: Customer) {
        val phone = c.phone.filter { it.isDigit() || it == '+' }
        val parts = sms.divideMessage(c.rendered)
        val seq = AppState.nextSeq()
        val flags = PendingIntent.FLAG_UPDATE_CURRENT or (if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0)
        fun pi(action: String, part: Int) = PendingIntent.getBroadcast(
            this, ((seq * 64 + part) * 2 + if (action == ACTION_SENT) 0 else 1).toInt(),
            Intent(this, SmsResultReceiver::class.java).setAction(action).putExtra("row", c.id).putExtra("seq", seq),
            flags)
        val sent = ArrayList(parts.indices.map { pi(ACTION_SENT, it) })
        val delivered = ArrayList(parts.indices.map { pi(ACTION_DELIVERED, it) })
        AppState.track(c.id, seq, parts.size)
        AppState.saveNow()   // "Đang gửi" + bỏ tích nằm trong file trước khi tin đi: app bị tắt cũng không gửi trùng
        if (parts.size == 1) sms.sendTextMessage(phone, null, parts[0], sent[0], delivered[0])
        else sms.sendMultipartTextMessage(phone, null, parts, sent, delivered)
    }

    private fun createChannel() {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CHANNEL, "Đang gửi SMS", NotificationManager.IMPORTANCE_LOW))
    }

    private fun notification(done: Int, total: Int): Notification {
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        return NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(android.R.drawable.stat_notify_chat)
            .setContentTitle("Đang gửi SMS")
            .setContentText("$done/$total tin")
            .setProgress(total, done, false)
            .setOngoing(true)
            .setContentIntent(open)
            .build()
    }

    private fun notify(done: Int, total: Int) {
        runCatching { getSystemService(NotificationManager::class.java).notify(NOTIF_ID, notification(done, total)) }
    }

    private fun finish() {
        wakeLock?.let { if (it.isHeld) it.release() }
        ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    override fun onDestroy() {
        scope.cancel()
        wakeLock?.let { if (it.isHeld) it.release() }
        if (AppState.sending.value) {   // bị hệ thống dừng giữa chừng
            AppState.markUnconfirmed()
            AppState.sending.value = false
        }
        super.onDestroy()
    }
}

/** Nhận kết quả "đã gửi" / "đã tới máy khách" do hệ thống báo về cho từng phần tin. */
class SmsResultReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val id = intent.getIntExtra("row", -1)
        val seq = intent.getLongExtra("seq", -1)
        val code = resultCode
        // Báo tới máy khách có thể về sau nhiều phút/giờ, lúc Android đã tắt app: mở lại AppState, chờ đọc xong danh
        // sách đã lưu rồi mới cập nhật, ghi file ngay (process có thể bị tắt tiếp ngay sau đó).
        AppState.init(context)
        val pending = goAsync()
        CoroutineScope(Dispatchers.Default).launch {
            try {
                AppState.awaitLoaded()
                when (intent.action) {
                    SendService.ACTION_SENT -> {
                        val ok = code == Activity.RESULT_OK
                        AppState.onSent(id, seq, ok, if (ok) "" else errorText(code, intent.getIntExtra("errorCode", -1)))
                    }
                    SendService.ACTION_DELIVERED -> {
                        val pdu = intent.getByteArrayExtra("pdu")
                        val status = pdu?.let { runCatching { SmsMessage.createFromPdu(it, intent.getStringExtra("format"))?.status }.getOrNull() }
                        when (deliveryResult(status)) {
                            true -> AppState.onDelivered(id, seq, true)
                            false -> AppState.onDelivered(id, seq, false)
                            null -> Unit   // nhà mạng đang thử gửi lại, chờ báo cáo tiếp
                        }
                    }
                }
                AppState.saveNow()
            } finally {
                pending.finish()
            }
        }
    }

    private fun errorText(code: Int, extra: Int): String = when (code) {
        SmsManager.RESULT_ERROR_GENERIC_FAILURE -> "Lỗi gửi (hết tiền, SIM bị chặn gửi tin hoặc số không hợp lệ)"
        SmsManager.RESULT_ERROR_RADIO_OFF -> "Đang tắt sóng / chế độ máy bay"
        SmsManager.RESULT_ERROR_NULL_PDU -> "Lỗi tạo tin nhắn"
        SmsManager.RESULT_ERROR_NO_SERVICE -> "Không có sóng"
        SmsManager.RESULT_ERROR_LIMIT_EXCEEDED -> "Vượt giới hạn gửi của Android"
        SmsManager.RESULT_ERROR_SHORT_CODE_NOT_ALLOWED, SmsManager.RESULT_ERROR_SHORT_CODE_NEVER_ALLOWED -> "Không cho gửi tới đầu số ngắn"
        else -> "Lỗi gửi (mã $code${if (extra >= 0) "/$extra" else ""})"
    } + if (code == SmsManager.RESULT_ERROR_GENERIC_FAILURE && extra >= 0) " [mã $extra]" else ""
}

/**
 * TP-Status của báo cáo tới máy (3GPP 23.040): 0x00-0x1F đã tới (0x01/0x02 = đã chuyển tiếp / đã thay thế cũng là tới),
 * 0x20-0x3F nhà mạng còn đang thử (chưa kết luận) -> null, còn lại (0x40+) = không tới. Không đọc được -> coi là tới.
 */
internal fun deliveryResult(status: Int?): Boolean? = when {
    status == null -> true
    status in 0..31 -> true
    status in 32..63 -> null
    else -> false
}
