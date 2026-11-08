package com.senkutech.emailtool

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // App luon dung nen sang -> ep icon thanh trang thai/dieu huong mau toi.
        // Mac dinh enableEdgeToEdge() theo che do toi cua may -> icon trang tren nen trang, khong thay gio/pin.
        val bars = SystemBarStyle.light(android.graphics.Color.TRANSPARENT, android.graphics.Color.TRANSPARENT)
        enableEdgeToEdge(statusBarStyle = bars, navigationBarStyle = bars)
        AppState.init(this)
        val client = LicenseClient(this)
        setContent {
            MaterialTheme(colorScheme = lightColorScheme(primary = Color(0xFF2563EB), secondary = Color(0xFF0F172A))) {
                Surface(Modifier.fillMaxSize()) { App(client) }
            }
        }
    }
}

private sealed interface Gate {
    data object Checking : Gate
    data class Need(val message: String) : Gate
    data class Ok(val info: LicenseInfo) : Gate
}

/** Thông báo dạng pop-up (tiêu đề, nội dung). */
data class Popup(val title: String, val text: String)

@Composable
private fun App(client: LicenseClient) {
    var gate by remember { mutableStateOf<Gate>(Gate.Checking) }
    var popup by remember { mutableStateOf<Popup?>(null) }

    LaunchedEffect(Unit) {
        if (BuildConfig.DEBUG) {   // bản debug (chỉ để xem thử trên máy ảo): bỏ qua key, không đụng server bản quyền
            gate = Gate.Ok(LicenseInfo("DEMO-XEMT-HU00-0000", org.json.JSONObject().put("customer_name", "Bản xem thử")))
            return@LaunchedEffect
        }
        val (g, p) = withContext(Dispatchers.IO) { checkLicense(client, "login") }
        gate = g
        popup = p
    }

    when (val g = gate) {
        Gate.Checking -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
        is Gate.Need -> LicenseScreen(client, g.message, cancelable = false, onDone = { info, p -> gate = Gate.Ok(info); popup = p }, onCancel = {})
        is Gate.Ok -> MainScreen(
            client = client,
            license = g.info,
            onLicense = { gate = Gate.Ok(it) },
            onLicenseLost = { msg, p -> gate = Gate.Need(msg); popup = p },
        )
    }
    popup?.let { PopupDialog(it) { popup = null } }
}

/** Kiểm tra key đã lưu: (trạng thái, pop-up cần hiện). Gọi ngoài main thread. */
private fun checkLicense(client: LicenseClient, event: String): Pair<Gate, Popup?> = try {
    val info = client.check(event)
    if (info == null) Gate.Need("") to null else Gate.Ok(info) to expiringPopup(info)
} catch (e: LicenseException) {
    val (t, x) = LicenseClient.errorPopup(e, client.machineId)
    Gate.Need(t) to Popup(t, x)
}

fun expiringPopup(info: LicenseInfo): Popup? {
    val left = LicenseClient.daysLeft(info) ?: return null
    if (left > LicenseClient.WARN_DAYS) return null
    return Popup("Key sắp hết hạn",
        "License Key sẽ hết hạn vào ${LicenseClient.fmtDate(info.expiresAt)} (còn $left ngày).\n\nVui lòng liên hệ người bán để gia hạn.")
}

/** Kiểm tra lại key trước khi gửi (cache 24h). null = dùng được. */
suspend fun recheckLicense(client: LicenseClient): Pair<LicenseInfo?, Popup?> = withContext(Dispatchers.IO) {
    if (BuildConfig.DEBUG) return@withContext LicenseInfo("DEMO-XEMT-HU00-0000", org.json.JSONObject()) to null
    val (g, p) = checkLicense(client, "verify")
    if (g is Gate.Ok) g.info to null else null to (p ?: Popup("Cần nhập key", "Vui lòng nhập License Key."))
}

@Composable
fun PopupDialog(p: Popup, onDismiss: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        confirmButton = { TextButton(onClick = onDismiss) { Text("OK") } },
        title = { Text(p.title) },
        text = { Text(p.text) },
    )
}

@Composable
fun LicenseScreen(
    client: LicenseClient,
    message: String,
    cancelable: Boolean,
    onDone: (LicenseInfo, Popup?) -> Unit,
    onCancel: () -> Unit,
) {
    var key by remember { mutableStateOf(if (cancelable) "" else client.savedKey() ?: "") }
    var msg by remember { mutableStateOf(message) }
    var busy by remember { mutableStateOf(false) }
    var popup by remember { mutableStateOf<Popup?>(null) }
    val scope = rememberCoroutineScope()
    val clipboard = LocalClipboardManager.current

    Column(
        Modifier.fillMaxSize().safeDrawingPadding().padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Email Tool", fontSize = 26.sp, fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.primary)
        Text("Nhập License Key để sử dụng", fontSize = 18.sp, fontWeight = FontWeight.SemiBold)
        Text("Dùng key EMAIL ĐIỆN THOẠI (key máy tính không dùng được ở đây). Mỗi key chỉ kích hoạt trên 1 điện thoại.",
            color = Color.Gray)
        OutlinedTextField(
            value = key, onValueChange = { key = it }, singleLine = true, modifier = Modifier.fillMaxWidth(),
            placeholder = { Text("XXXX-XXXX-XXXX-XXXX") },
            // Kieu mat khau: ban phim tieng Viet (Telex/VNI) tat bo go o o nay, khong gop "DD" thanh "Đ".
            // Chu van hien binh thuong vi khong dung PasswordVisualTransformation.
            keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Characters,
                autoCorrect = false, keyboardType = KeyboardType.Password),
        )
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Mã máy: ${client.machineId}", fontFamily = FontFamily.Monospace, fontSize = 12.sp, modifier = Modifier.weight(1f))
            TextButton(onClick = { clipboard.setText(AnnotatedString(client.machineId)) }) { Text("Copy") }
        }
        if (msg.isNotEmpty()) Text(msg, color = if (busy) Color.Gray else Color(0xFFEF4444))
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            if (cancelable) OutlinedButton(onClick = onCancel, enabled = !busy) { Text("Hủy") }
            Button(enabled = !busy, onClick = {
                val k = LicenseClient.normalizeKey(key)
                if (k.length != 19) {
                    popup = LicenseClient.errorPopup(LicenseException("Key sai định dạng", "INVALID_INPUT"), client.machineId)
                        .let { Popup(it.first, it.second) }
                    return@Button
                }
                busy = true
                msg = "Đang kiểm tra key..."
                scope.launch {
                    try {
                        val info = withContext(Dispatchers.IO) { client.activate(k) }
                        onDone(info, Popup("Kích hoạt thành công", "Đã kích hoạt key trên điện thoại này.\n\n" + client.statusText(info))
                            .let { ok -> expiringPopup(info)?.let { Popup(ok.title, ok.text + "\n\n⚠ " + it.text) } ?: ok })
                    } catch (e: LicenseException) {
                        val (t, x) = LicenseClient.errorPopup(e, client.machineId)
                        msg = t
                        popup = Popup(t, x)
                    } finally {
                        busy = false
                    }
                }
            }) { Text("Kích hoạt") }
        }
        Spacer(Modifier.height(8.dp))
    }
    popup?.let { PopupDialog(it) { popup = null } }
}
