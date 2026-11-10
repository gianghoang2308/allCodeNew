package com.senkutech.emailtool

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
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
 * Gửi lần lượt các email đã chọn qua Gmail (SMTP), giãn cách [delay] giây giữa 2 email.
 * Chạy dạng foreground service để tắt màn hình / chuyển app vẫn gửi tiếp.
 */
class SendService : Service() {
    companion object {
        private const val CHANNEL = "sending"
        private const val NOTIF_ID = 1

        @Volatile var stopRequested = false

        fun start(ctx: Context, ids: List<Int>, delaySeconds: Int) {
            stopRequested = false
            val i = Intent(ctx, SendService::class.java).putExtra("ids", ids.toIntArray()).putExtra("delay", delaySeconds)
            ContextCompat.startForegroundService(ctx, i)
        }
    }

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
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
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "EmailTool:send").apply { acquire(6 * 60 * 60 * 1000L) }
        val delayMs = intent.getIntExtra("delay", 10) * 1000L
        scope.launch { run(ids.toList(), delayMs) }
        return START_NOT_STICKY
    }

    private suspend fun run(ids: List<Int>, delayMs: Long) {
        val acc = GmailSettings.load(this)
        var stopReason: String? = null
        SmtpClient(acc.user, acc.password).use { smtp ->
            for ((n, id) in ids.withIndex()) {
                if (stopRequested) break
                val c = AppState.rows.value.firstOrNull { it.id == id } ?: continue
                AppState.update(id) { it.copy(status = Status.SENDING, detail = "") }
                AppState.saveNow()   // "Đang gửi" nằm trong file trước khi email đi: app bị tắt cũng không gửi trùng
                stopReason = sendOne(smtp, acc, c)
                AppState.progress.value = (n + 1) to ids.size
                notify(n + 1, ids.size)
                if (stopReason != null) break
                if (n < ids.size - 1) waitStep(delayMs)
            }
        }

        val idSet = ids.toSet()
        val counts = AppState.rows.value.filter { it.id in idSet && it.status != Status.WAITING }
            .groupingBy { Status.label(it.status) }.eachCount()
        val summary = counts.entries.sortedByDescending { it.value }.joinToString(", ") { "${it.key}: ${it.value}" }
        AppState.finishedSummary.value = buildString {
            if (stopReason != null) append("Đã dừng: ").append(stopReason).append("\n\n")
            else if (stopRequested) append("Đã dừng giữa chừng.\n")
            append(summary.ifEmpty { "Chưa gửi email nào." })
        }
        AppState.sending.value = false
        finish()
    }

    /** Gửi 1 email; trả về lý do phải dừng cả lượt (sai tài khoản, hết hạn mức, mất mạng) hoặc null. */
    private fun sendOne(smtp: SmtpClient, acc: GmailSettings.Account, c: Customer): String? {
        val html = AppState.html(c)
        var attempt = 0
        while (true) {
            try {
                smtp.sendMail(acc.fromName, c.email, c.subject, c.body, html)
                // Đã gửi -> bỏ tích để bấm Gửi lần nữa không gửi trùng
                AppState.update(c.id) { it.copy(status = Status.SENT, detail = "", selected = false) }
                AppState.log(c, Status.SENT, "")
                return null
            } catch (e: SmtpException) {
                val msg = e.message ?: "Lỗi gửi"
                if (e.connection && smtp.dataSent) {
                    // Gmail có thể đã nhận email: không gửi lại tự động, bỏ tích để người dùng kiểm tra trước
                    AppState.update(c.id) { it.copy(status = Status.UNCONFIRMED, detail = "Mất kết nối lúc Gmail đang nhận email: " +
                        "xem mục Đã gửi trong Gmail trước khi gửi lại", selected = false) }
                    AppState.log(c, Status.UNCONFIRMED, msg)
                    return null
                }
                if (e.connection && attempt++ == 0 && !stopRequested) continue   // kết nối lại, gửi lại 1 lần
                AppState.update(c.id) { it.copy(status = Status.FAILED, detail = msg, selected = true) }
                AppState.log(c, Status.FAILED, msg)
                return if (e.fatal || e.connection) msg else null
            } catch (e: Exception) {
                val msg = e.message ?: e.toString()
                AppState.update(c.id) { it.copy(status = Status.FAILED, detail = msg, selected = true) }
                AppState.log(c, Status.FAILED, msg)
                return null
            }
        }
    }

    private suspend fun waitStep(ms: Long) {
        var left = ms
        while (left > 0 && !stopRequested) { val s = minOf(500L, left); delay(s); left -= s }
    }

    private fun createChannel() {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CHANNEL, "Đang gửi email", NotificationManager.IMPORTANCE_LOW))
    }

    private fun notification(done: Int, total: Int): Notification {
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        return NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_dialog_email)
            .setContentTitle("Đang gửi email")
            .setContentText("$done/$total email")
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
        if (AppState.sending.value) {   // bị hệ thống dừng giữa chừng: email đang gửi dở chưa rõ kết quả
            for (c in AppState.rows.value.filter { it.status == Status.SENDING }) {
                AppState.update(c.id) { it.copy(status = Status.UNCONFIRMED, detail = "App bị dừng giữa chừng: xem mục Đã gửi trong Gmail", selected = false) }
            }
            AppState.sending.value = false
        }
        super.onDestroy()
    }
}
