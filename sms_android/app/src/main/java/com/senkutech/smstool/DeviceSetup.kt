package com.senkutech.smstool

import android.annotation.SuppressLint
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.PowerManager
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/**
 * Cài đặt riêng theo hãng điện thoại để app gửi được liên tục khi tắt màn hình.
 * Nhiều hãng (Xiaomi, Oppo, Vivo, Huawei, Samsung...) tự tắt app chạy nền, mỗi hãng để cài đặt ở chỗ khác nhau.
 */
object Device {
    private val maker = (Build.MANUFACTURER + " " + Build.BRAND).lowercase()

    enum class Brand(val label: String) {
        XIAOMI("Xiaomi / Redmi / POCO"), OPPO("Oppo / Realme / OnePlus"), VIVO("Vivo / iQOO"),
        HUAWEI("Huawei / Honor"), SAMSUNG("Samsung"), ASUS("Asus"), NOKIA("Nokia"), OTHER("Android"),
    }

    val brand: Brand = when {
        listOf("xiaomi", "redmi", "poco").any { it in maker } -> Brand.XIAOMI
        listOf("oppo", "realme", "oneplus").any { it in maker } -> Brand.OPPO
        listOf("vivo", "iqoo").any { it in maker } -> Brand.VIVO
        listOf("huawei", "honor").any { it in maker } -> Brand.HUAWEI
        "samsung" in maker -> Brand.SAMSUNG
        "asus" in maker -> Brand.ASUS
        listOf("nokia", "hmd").any { it in maker } -> Brand.NOKIA
        else -> Brand.OTHER
    }

    val model: String get() = "${Build.MANUFACTURER} ${Build.MODEL} · Android ${Build.VERSION.RELEASE}"

    fun batteryOk(ctx: Context): Boolean =
        (ctx.getSystemService(Context.POWER_SERVICE) as PowerManager).isIgnoringBatteryOptimizations(ctx.packageName)

    private fun pkg(ctx: Context) = Uri.parse("package:" + ctx.packageName)

    fun appDetails(ctx: Context) = Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, pkg(ctx))

    @SuppressLint("BatteryLife")
    fun batteryIntents(ctx: Context): List<Intent> = listOf(
        Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, pkg(ctx)),
        Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS),
        appDetails(ctx),
    )

    private fun comp(p: String, c: String) = Intent().setComponent(ComponentName(p, c))

    /** Màn hình "tự khởi động / chạy nền" của từng hãng (thử lần lượt, cái nào có thì mở). */
    fun backgroundIntents(ctx: Context): List<Intent> = when (brand) {
        Brand.XIAOMI -> listOf(
            comp("com.miui.securitycenter", "com.miui.permcenter.autostart.AutoStartManagementActivity"),
            comp("com.miui.securitycenter", "com.miui.powercenter.PowerSettings"),
        )
        Brand.OPPO -> listOf(
            comp("com.coloros.safecenter", "com.coloros.safecenter.permission.startup.StartupAppListActivity"),
            comp("com.coloros.safecenter", "com.coloros.safecenter.startupapp.StartupAppListActivity"),
            comp("com.oppo.safe", "com.oppo.safe.permission.startup.StartupAppListActivity"),
            comp("com.coloros.oppoguardelf", "com.coloros.powermanager.fuelgaue.PowerUsageModelActivity"),
        )
        Brand.VIVO -> listOf(
            comp("com.vivo.permissionmanager", "com.vivo.permissionmanager.activity.BgStartUpManagerActivity"),
            comp("com.iqoo.secure", "com.iqoo.secure.ui.phoneoptimize.BgStartUpManager"),
            comp("com.iqoo.secure", "com.iqoo.secure.ui.phoneoptimize.AddWhiteListActivity"),
        )
        Brand.HUAWEI -> listOf(
            comp("com.huawei.systemmanager", "com.huawei.systemmanager.startupmgr.ui.StartupNormalAppListActivity"),
            comp("com.hihonor.systemmanager", "com.hihonor.systemmanager.startupmgr.ui.StartupNormalAppListActivity"),
            comp("com.huawei.systemmanager", "com.huawei.systemmanager.optimize.process.ProtectActivity"),
        )
        Brand.SAMSUNG -> listOf(
            comp("com.samsung.android.lool", "com.samsung.android.sm.battery.ui.BatteryActivity"),
            comp("com.samsung.android.sm", "com.samsung.android.sm.ui.battery.BatteryActivity"),
        )
        Brand.ASUS -> listOf(
            comp("com.asus.mobilemanager", "com.asus.mobilemanager.autostart.AutoStartActivity"),
            comp("com.asus.mobilemanager", "com.asus.mobilemanager.entry.FunctionActivity"),
        )
        Brand.NOKIA -> listOf(comp("com.evenwell.powersaving.g3", "com.evenwell.powersaving.g3.exception.PowerSaverExceptionActivity"))
        Brand.OTHER -> emptyList()
    } + appDetails(ctx)

    /** Quyền riêng của Xiaomi ("Gửi SMS", "Hiện khi khóa màn hình"...). */
    fun permissionIntents(ctx: Context): List<Intent> = buildList {
        if (brand == Brand.XIAOMI) add(
            Intent("miui.intent.action.APP_PERM_EDITOR")
                .setClassName("com.miui.securitycenter", "com.miui.permcenter.permissions.PermissionsEditorActivity")
                .putExtra("extra_pkgname", ctx.packageName)
        )
        add(appDetails(ctx))
    }

    /** Hướng dẫn chữ cho từng hãng (tên mục có thể khác chút tùy đời máy). */
    fun tips(): List<String> = when (brand) {
        Brand.XIAOMI -> listOf(
            "Bảo mật › Quyền › Tự khởi động: bật SMS Tool.",
            "Cài đặt › Ứng dụng › SMS Tool › Tiết kiệm pin: chọn Không hạn chế.",
            "Cài đặt › Ứng dụng › SMS Tool › Quyền khác: bật “Gửi SMS” = Luôn cho phép (nếu để “Hỏi” máy sẽ hỏi từng tin).",
            "Mở danh sách ứng dụng gần đây, giữ tay vào SMS Tool › bấm biểu tượng ổ khóa để khóa app.",
        )
        Brand.OPPO -> listOf(
            "Cài đặt › Pin › SMS Tool: bật Cho phép hoạt động nền / tắt Tối ưu hóa.",
            "Cài đặt › Quản lý ứng dụng › SMS Tool › Tự khởi động: bật.",
            "Mở danh sách ứng dụng gần đây › bấm ⋮ trên SMS Tool › Khóa.",
        )
        Brand.VIVO -> listOf(
            "i Manager › Quản lý ứng dụng › Tự khởi động: bật SMS Tool.",
            "Cài đặt › Pin › Tiêu thụ điện năng nền cao: bật cho SMS Tool.",
            "Mở danh sách ứng dụng gần đây, kéo SMS Tool xuống để khóa.",
        )
        Brand.HUAWEI -> listOf(
            "Cài đặt › Pin › Khởi chạy ứng dụng › SMS Tool: tắt Quản lý tự động, bật cả 3 mục (Tự khởi chạy, Khởi chạy phụ, Chạy nền).",
        )
        Brand.SAMSUNG -> listOf(
            "Cài đặt › Ứng dụng › SMS Tool › Pin: chọn Không hạn chế.",
            "Cài đặt › Chăm sóc thiết bị › Pin › Giới hạn sử dụng nền: đảm bảo SMS Tool KHÔNG nằm trong “Ứng dụng ngủ” / “Ngủ sâu”.",
        )
        Brand.ASUS -> listOf("Mobile Manager › Quản lý tự khởi động: bật SMS Tool.", "Cài đặt › Pin: tắt tối ưu cho SMS Tool.")
        Brand.NOKIA -> listOf("Cài đặt › Pin › Ngoại lệ tiết kiệm pin: thêm SMS Tool.")
        Brand.OTHER -> listOf("Cài đặt › Ứng dụng › SMS Tool › Pin: chọn Không hạn chế / Không tối ưu.")
    } + listOf(
        "Lần đầu gửi nhiều tin, nếu Android hỏi “cho phép gửi số lượng lớn tin nhắn” thì chọn Luôn cho phép.",
        "Nếu bật quyền mà máy báo “Cài đặt bị hạn chế” (Android 13 trở lên, cài từ file APK): vào Thông tin ứng dụng › ⋮ góc trên › Cho phép cài đặt bị hạn chế, rồi bật quyền lại.",
    )

    /** Mở intent đầu tiên trong danh sách mà máy có. */
    fun open(ctx: Context, intents: List<Intent>, launch: (Intent) -> Unit): Boolean {
        for (i in intents) {
            try {
                if (i.component != null && i.resolveActivityInfo(ctx.packageManager, 0)?.exported == false) continue
                launch(i)
                return true
            } catch (_: Exception) {
            }
        }
        return false
    }

    private fun prefs(ctx: Context) = ctx.getSharedPreferences("settings", Context.MODE_PRIVATE)
    fun setupShown(ctx: Context) = prefs(ctx).getBoolean("setup_shown", false)
    fun markSetupShown(ctx: Context) = prefs(ctx).edit().putBoolean("setup_shown", true).apply()
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DeviceSetupScreen(onBack: () -> Unit) {
    val ctx = LocalContext.current
    var tick by remember { mutableIntStateOf(0) }
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { tick++ }
    val battery = remember(tick) { Device.batteryOk(ctx) }

    fun go(list: List<Intent>) {
        if (!Device.open(ctx, list) { launcher.launch(it) }) launcher.launch(Device.appDetails(ctx))
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Cài đặt cho máy") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.Filled.ArrowBack, "Quay lại") } },
            )
        },
    ) { pad ->
        Column(
            Modifier.padding(pad).verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text("Máy: ${Device.model}", color = Color.Gray, fontSize = 13.sp)
            Text("Làm 3 bước dưới để app gửi liên tục khi tắt màn hình, không bị hệ thống tự tắt giữa chừng.")

            Step("1. Tắt tối ưu pin", if (battery) "✓ Đã tắt" else "✗ Chưa tắt", battery) {
                if (battery) OutlinedButton(onClick = { go(Device.batteryIntents(ctx).drop(1)) }) { Text("Xem cài đặt pin") }
                else Button(onClick = { go(Device.batteryIntents(ctx)) }) { Text("Tắt tối ưu pin") }
            }
            Step("2. Cho phép chạy nền / tự khởi động", "Hãng: ${Device.brand.label}", null) {
                Button(onClick = { go(Device.backgroundIntents(ctx)) }) { Text("Mở cài đặt chạy nền") }
            }
            Step("3. Quyền của app", "Gửi SMS, Điện thoại, Thông báo", null) {
                Button(onClick = { go(Device.permissionIntents(ctx)) }) { Text("Mở quyền ứng dụng") }
            }

            Text("Hướng dẫn cho máy ${Device.brand.label}", fontWeight = FontWeight.SemiBold)
            Device.tips().forEach { Text("• $it", fontSize = 14.sp) }
        }
    }
}

@Composable
private fun Step(title: String, state: String, ok: Boolean?, action: @Composable () -> Unit) {
    Column(
        Modifier.fillMaxWidth().background(Color(0xFFF3F6FC), RoundedCornerShape(10.dp)).padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Text(title, fontWeight = FontWeight.SemiBold)
        Text(state, fontSize = 13.sp, color = when (ok) { true -> Color(0xFF16A34A); false -> Color(0xFFEF4444); null -> Color.Gray })
        action()
    }
}
