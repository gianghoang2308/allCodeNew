package com.senkutech.smstool

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.OpenableColumns
import android.telephony.SubscriptionManager
import android.widget.Toast
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter

private val GREEN = Color(0xFF16A34A)
private val RED = Color(0xFFDC2626)
private val AMBER = Color(0xFFD97706)
private val BLUE = Color(0xFF2563EB)
private val FAILED_BG = Color(0xFFFEE2E2)

private enum class Screen { Main, Templates, History, ChangeKey, Device }

private val TEAL = Color(0xFF0E7490)

private fun statusColor(s: String) = when (s) {
    Status.DELIVERED -> GREEN
    Status.SENT -> TEAL   // mới rời SIM, chưa chắc khách đã nhận
    Status.FAILED, Status.NOT_DELIVERED -> RED
    Status.UNCONFIRMED -> AMBER
    Status.SENDING -> BLUE
    else -> Color.Gray
}

data class Sim(val id: Int, val label: String)

@SuppressLint("MissingPermission")
private fun loadSims(ctx: Context): List<Sim> {
    if (ContextCompat.checkSelfPermission(ctx, Manifest.permission.READ_PHONE_STATE) != PackageManager.PERMISSION_GRANTED) return emptyList()
    return runCatching {
        ctx.getSystemService(SubscriptionManager::class.java).activeSubscriptionInfoList.orEmpty().map {
            Sim(it.subscriptionId, "SIM ${it.simSlotIndex + 1} · ${it.carrierName ?: it.displayName}")
        }
    }.getOrDefault(emptyList())
}

private fun displayName(ctx: Context, uri: Uri): String =
    ctx.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use {
        if (it.moveToFirst()) it.getString(0) else null
    } ?: (uri.lastPathSegment ?: "file.xlsx")

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MainScreen(
    client: LicenseClient,
    license: LicenseInfo,
    onLicense: (LicenseInfo) -> Unit,
    onLicenseLost: (String, Popup?) -> Unit,
) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val rows by AppState.rows.collectAsState()
    val fileName by AppState.fileName.collectAsState()
    val sending by AppState.sending.collectAsState()
    val progress by AppState.progress.collectAsState()
    val nextInSec by AppState.nextInSec.collectAsState()
    val summary by AppState.finishedSummary.collectAsState()
    val noAccent by AppState.noAccent.collectAsState()

    var screen by remember { mutableStateOf(Screen.Main) }
    var popup by remember { mutableStateOf<Popup?>(null) }
    var menu by remember { mutableStateOf(false) }
    var query by remember { mutableStateOf("") }
    var editing by remember { mutableStateOf<Customer?>(null) }
    var pickTemplate by remember { mutableStateOf(false) }
    var pickRandom by remember { mutableStateOf(false) }
    var confirm by remember { mutableStateOf<List<Customer>?>(null) }
    var delayText by remember { mutableStateOf(AppState.delaySeconds.toString()) }
    var sims by remember { mutableStateOf(loadSims(ctx)) }
    var simId by remember { mutableStateOf(AppState.simSubscriptionId) }
    var simMenu by remember { mutableStateOf(false) }

    val permLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { res ->
        sims = loadSims(ctx)
        if (res[Manifest.permission.SEND_SMS] == false)
            popup = Popup("Chưa cấp quyền", "App cần quyền gửi SMS. Vào Cài đặt > Ứng dụng > SMS Tool > Quyền để bật.")
    }
    fun needPermissions(): Array<String> = buildList {
        add(Manifest.permission.SEND_SMS)
        add(Manifest.permission.READ_PHONE_STATE)
        if (Build.VERSION.SDK_INT >= 33) add(Manifest.permission.POST_NOTIFICATIONS)
    }.filter { ContextCompat.checkSelfPermission(ctx, it) != PackageManager.PERMISSION_GRANTED }.toTypedArray()

    var setupPrompt by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        needPermissions().takeIf { it.isNotEmpty() }?.let { permLauncher.launch(it) }
        if (!Device.setupShown(ctx) && !Device.batteryOk(ctx)) setupPrompt = true
    }

    val importLauncher = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        scope.launch {
            popup = try {
                val name = displayName(ctx, uri)
                val table = withContext(Dispatchers.IO) { ctx.contentResolver.openInputStream(uri)!!.use { Xlsx.read(it) } }
                val r = AppState.importTable(name, table)
                Popup("Đã import", buildString {
                    append("Đọc được ${r.count} dòng.\n")
                    append("${r.auto} dòng tự gán mẫu theo số ngày quá hạn.\n")
                    if (r.empty > 0) append("${r.empty} dòng chưa có nội dung (thiếu số ngày quá hạn / hạn thanh toán, hoặc nhóm tương ứng chưa có mẫu).\n")
                    if (AppState.templates.value.isEmpty()) append("Chưa có mẫu tin nhắn nào: vào menu > Mẫu tin nhắn để thêm.\n")
                    append("${r.invalid} dòng lỗi.")
                })
            } catch (e: Exception) {
                Popup("Lỗi đọc file", e.message ?: e.toString())
            }
        }
    }
    val exportLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.CreateDocument("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    ) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        scope.launch {
            popup = try {
                val (h, data) = AppState.exportRows()
                withContext(Dispatchers.IO) { ctx.contentResolver.openOutputStream(uri)!!.use { Xlsx.write(it, h, data) } }
                Popup("Thành công", "Đã xuất ${data.size} dòng ra file Excel.")
            } catch (e: Exception) {
                Popup("Lỗi xuất file", e.message ?: e.toString())
            }
        }
    }

    fun startSend() {
        if (sending) return
        val chosen = rows.filter { it.selected }
        if (chosen.isEmpty()) { popup = Popup("Chưa chọn", "Chưa tích người nhận nào."); return }
        val invalid = chosen.filter { it.error.isNotEmpty() }
        if (invalid.isNotEmpty()) {
            popup = Popup("Có dòng lỗi", "Có ${invalid.size} dòng lỗi (viền vàng), ví dụ dòng ${invalid[0].id}: ${invalid[0].error}.\n" +
                "Sửa lại, gán mẫu, hoặc bỏ tích các dòng này rồi gửi lại.")
            return
        }
        val missing = needPermissions()
        if (Manifest.permission.SEND_SMS in missing) { permLauncher.launch(missing); return }
        scope.launch {
            val (info, p) = recheckLicense(client)
            if (info == null) { onLicenseLost(p?.title ?: "", p); return@launch }
            onLicense(info)
            confirm = chosen
        }
    }

    BackHandler(enabled = screen != Screen.Main) { screen = Screen.Main }

    when (screen) {
        Screen.Templates -> { TemplatesScreen(onBack = { screen = Screen.Main }, onPopup = { popup = it }); popup?.let { PopupDialog(it) { popup = null } }; return }
        Screen.History -> { HistoryScreen(onBack = { screen = Screen.Main }); return }
        Screen.Device -> { DeviceSetupScreen(onBack = { screen = Screen.Main }); return }
        Screen.ChangeKey -> {
            LicenseScreen(client, "", cancelable = true,
                onDone = { info, p -> onLicense(info); popup = p; screen = Screen.Main },
                onCancel = { screen = Screen.Main })
            return
        }
        Screen.Main -> Unit
    }

    val visible = remember(rows, query) {
        val q = Tpl.norm(query)
        if (q.isEmpty()) rows else rows.filter { Tpl.norm("${it.phone} ${it.name} ${it.case} ${it.status} ${it.template}").contains(q) }
    }
    val selectedCount = rows.count { it.selected }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text("SMS Tool", fontWeight = FontWeight.Bold)
                        Text(if (fileName.isEmpty()) "Chưa import file" else fileName, fontSize = 12.sp, color = Color.Gray,
                            maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                },
                actions = {
                    TextButton(onClick = { importLauncher.launch(arrayOf("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/octet-stream")) },
                        enabled = !sending) { Text("Import Excel") }
                    IconButton(onClick = { menu = true }) { Icon(Icons.Filled.MoreVert, "Menu") }
                    DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                        DropdownMenuItem(text = { Text("Mẫu tin nhắn") }, onClick = { menu = false; screen = Screen.Templates })
                        DropdownMenuItem(text = { Text("Lịch sử gửi") }, onClick = { menu = false; screen = Screen.History })
                        DropdownMenuItem(text = { Text("⚙ Cài đặt cho máy") }, onClick = { menu = false; screen = Screen.Device })
                        DropdownMenuItem(text = { Text("Xuất Excel kết quả") }, enabled = rows.isNotEmpty(), onClick = {
                            menu = false
                            exportLauncher.launch("KetQua_SMS_" + LocalDateTime.now().format(DateTimeFormatter.ofPattern("yyyyMMdd_HHmmss")) + ".xlsx")
                        })
                        DropdownMenuItem(text = { Text("🔑 Nhập key mới") }, enabled = !sending, onClick = { menu = false; screen = Screen.ChangeKey })
                    }
                },
            )
        },
        bottomBar = {
            Surface(tonalElevation = 3.dp, shadowElevation = 6.dp) {
                Column(Modifier.windowInsetsPadding(WindowInsets.navigationBars).imePadding().padding(horizontal = 12.dp, vertical = 8.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    if (sending || progress.second > 0) {
                        LinearProgressIndicator(
                            progress = { if (progress.second == 0) 0f else progress.first.toFloat() / progress.second },
                            modifier = Modifier.fillMaxWidth(),
                        )
                        Text(
                            when {
                                !sending -> "Đã xong ${progress.first}/${progress.second}"
                                nextInSec > 0 -> "Đang gửi ${progress.first}/${progress.second}… · tin tiếp theo sau $nextInSec giây"
                                else -> "Đang gửi ${progress.first}/${progress.second}…"
                            },
                            fontSize = 12.sp, fontWeight = if (sending && nextInSec > 0) FontWeight.SemiBold else FontWeight.Normal)
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                        OutlinedButton(onClick = { pickTemplate = true }, enabled = !sending && rows.isNotEmpty(),
                            contentPadding = PaddingValues(horizontal = 10.dp)) { Text("Gán mẫu") }
                        OutlinedButton(onClick = { pickRandom = true }, enabled = !sending && rows.isNotEmpty(),
                            contentPadding = PaddingValues(horizontal = 10.dp)) { Text("🎲 Random") }
                        Spacer(Modifier.weight(1f))
                        Text("Gửi không dấu", fontSize = 13.sp)
                        // Bật/tắt áp cho tất cả các dòng; tin dài tự chia nhiều SMS
                        Switch(checked = noAccent, onCheckedChange = { AppState.setNoAccent(it) }, enabled = !sending)
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                        OutlinedTextField(
                            value = delayText,
                            onValueChange = { v ->
                                delayText = v.filter { it.isDigit() }.take(3)
                                delayText.toIntOrNull()?.let { AppState.delaySeconds = it.coerceIn(5, 300) }
                            },
                            label = { Text("Giãn cách (giây)") }, singleLine = true, enabled = !sending,
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                            modifier = Modifier.width(130.dp),
                        )
                        Box(Modifier.weight(1f)) {
                            OutlinedButton(onClick = { sims = loadSims(ctx); simMenu = true }, enabled = !sending, modifier = Modifier.fillMaxWidth()) {
                                Text(sims.firstOrNull { it.id == simId }?.label ?: "SIM mặc định", maxLines = 1, overflow = TextOverflow.Ellipsis)
                            }
                            DropdownMenu(expanded = simMenu, onDismissRequest = { simMenu = false }) {
                                DropdownMenuItem(text = { Text("SIM mặc định") }, onClick = { simId = -1; AppState.simSubscriptionId = -1; simMenu = false })
                                sims.forEach { s ->
                                    DropdownMenuItem(text = { Text(s.label) }, onClick = { simId = s.id; AppState.simSubscriptionId = s.id; simMenu = false })
                                }
                            }
                        }
                    }
                    if (sending) {
                        Button(onClick = { SendService.stopRequested = true }, modifier = Modifier.fillMaxWidth(),
                            colors = ButtonDefaults.buttonColors(containerColor = RED)) { Text("Dừng gửi") }
                    } else {
                        Button(onClick = { startSend() }, enabled = selectedCount > 0, modifier = Modifier.fillMaxWidth()) {
                            Text("Gửi SMS ($selectedCount người)")
                        }
                    }
                }
            }
        },
    ) { pad ->
        Column(Modifier.padding(pad).fillMaxSize()) {
            Text(client.statusText(license), fontSize = 11.sp, color = Color.Gray, maxLines = 1, overflow = TextOverflow.Ellipsis,
                modifier = Modifier.padding(horizontal = 12.dp))
            if (rows.isEmpty()) {
                Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally) {
                    Text("Bấm “Import Excel” để chọn file danh sách khách.", fontWeight = FontWeight.SemiBold)
                    Spacer(Modifier.heightIn(min = 8.dp))
                    Text("Mẫu cột:\n" + Tpl.STANDARD_HEADERS.joinToString(" | ") +
                        "\n\nÔ Nội dung để trống → tự gán mẫu theo Số ngày quá hạn (hoặc Hạn thanh toán).", color = Color.Gray, fontSize = 13.sp)
                }
                return@Column
            }
            OutlinedTextField(value = query, onValueChange = { query = it }, singleLine = true,
                placeholder = { Text("Tìm tên, SĐT, mã HĐ, trạng thái…") },
                modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 4.dp))
            Row(Modifier.padding(horizontal = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = { AppState.setAllSelected(true, visible.map { it.id }) }, enabled = !sending) { Text("Chọn tất cả") }
                TextButton(onClick = { AppState.setAllSelected(false, visible.map { it.id }) }, enabled = !sending) { Text("Bỏ chọn") }
                Spacer(Modifier.weight(1f))
                val errors = rows.count { it.error.isNotEmpty() }
                Text("${rows.size} dòng" + if (errors > 0) " · $errors lỗi" else "", fontSize = 12.sp,
                    color = if (errors > 0) AMBER else Color.Gray, modifier = Modifier.padding(end = 8.dp))
            }
            LazyColumn(contentPadding = PaddingValues(horizontal = 8.dp, vertical = 4.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                items(visible, key = { it.id }) { c ->
                    CustomerCard(c, enabled = !sending,
                        onToggle = { v -> AppState.update(c.id) { it.copy(selected = v) } },
                        onClick = { editing = c })
                }
            }
        }
    }

    editing?.let { c ->
        val current = rows.firstOrNull { it.id == c.id } ?: c
        MessageDialog(
            title = "${current.name} · ${current.phone}",
            initialName = null,
            initialText = current.message,
            customer = current,
            readOnly = sending,
            onDismiss = { editing = null },
            onSave = { _, text, picked ->
                AppState.setMessage(listOf(c.id), text, picked ?: "Sửa riêng")
                editing = null
                true
            },
        )
    }
    if (pickTemplate) {
        val ids = rows.filter { it.selected }.map { it.id }
        TemplatePickDialog(
            title = "Gán mẫu cho ${ids.size} người đã tích",
            onDismiss = { pickTemplate = false },
            onPick = { t -> AppState.setMessage(ids, t.text, t.name); pickTemplate = false },
        )
    }
    if (pickRandom) {
        RandomDialog(
            count = selectedCount,
            onDismiss = { pickRandom = false },
            onApply = { list -> AppState.randomTemplates(rows.filter { it.selected }.map { it.id }, list); pickRandom = false },
        )
    }
    confirm?.let { chosen ->
        val parts = chosen.sumOf { Tpl.smsInfo(it.rendered).parts }
        val long = chosen.map { Tpl.smsInfo(it.rendered).parts }.filter { it > 2 }
        // SIM đã chọn bị tháo / đổi -> dùng SIM mặc định, đúng như màn hình đang hiện
        val sendSim = if (sims.any { it.id == simId }) simId else -1
        val delay = AppState.delaySeconds
        AlertDialog(
            onDismissRequest = { confirm = null },
            title = { Text("Xác nhận gửi") },
            text = {
                Text("Gửi ${chosen.size} SMS (tổng $parts tin, tính phí theo nhà mạng)\n" +
                    "qua ${sims.firstOrNull { it.id == sendSim }?.label ?: "SIM mặc định"}, giãn cách $delay giây/tin.\n" +
                    "Thời gian ước tính: ~${(chosen.size - 1).coerceAtLeast(0) * delay / 60} phút.\n\n" +
                    (if (long.isEmpty()) "" else "⚠ ${long.size} người có tin dài (mỗi người ${long.min()}–${long.max()} SMS): " +
                        "tốn tiền gấp nhiều lần, SIM dễ hết tiền giữa chừng. Nên rút ngắn mẫu hoặc bật Gửi không dấu.\n\n") +
                    "Nếu Android hỏi “cho phép gửi nhiều tin nhắn”, hãy chọn Luôn cho phép." +
                    (if (Device.batteryOk(ctx)) "" else "\n\n⚠ Máy chưa tắt tối ưu pin cho app: tắt màn hình lâu có thể bị dừng giữa chừng. " +
                        "Vào ⋮ › Cài đặt cho máy để chỉnh."))
            },
            confirmButton = {
                TextButton(onClick = {
                    confirm = null
                    AppState.finishedSummary.value = null
                    SendService.start(ctx, chosen.map { it.id }, delay.coerceIn(5, 300), sendSim)
                    Toast.makeText(ctx, "Bắt đầu gửi — có thể tắt màn hình", Toast.LENGTH_SHORT).show()
                }) { Text("Gửi") }
            },
            dismissButton = { TextButton(onClick = { confirm = null }) { Text("Hủy") } },
        )
    }
    if (setupPrompt) {
        AlertDialog(
            onDismissRequest = { setupPrompt = false; Device.markSetupShown(ctx) },
            title = { Text("Cài đặt cho máy ${Device.brand.label}") },
            text = { Text("Để app gửi liên tục khi tắt màn hình, cần tắt tối ưu pin và cho phép chạy nền. " +
                "Có thể làm sau ở ⋮ › Cài đặt cho máy.") },
            confirmButton = { TextButton(onClick = { setupPrompt = false; Device.markSetupShown(ctx); screen = Screen.Device }) { Text("Cài đặt ngay") } },
            dismissButton = { TextButton(onClick = { setupPrompt = false; Device.markSetupShown(ctx) }) { Text("Để sau") } },
        )
    }
    summary?.let {
        PopupDialog(Popup("Hoàn tất", "$it\n\nTin đã gửi được tự bỏ tích: bấm Gửi lần nữa chỉ gửi các dòng còn tích (gửi lỗi / chưa tới lượt). " +
            "Lý do lỗi ghi dưới từng khách. Tin “Chưa xác nhận”: kiểm tra trong app Tin nhắn trước khi tích gửi lại để khách không nhận 2 lần.")) {
            AppState.finishedSummary.value = null
        }
    }
    popup?.let { PopupDialog(it) { popup = null } }
}

@Composable
private fun CustomerCard(c: Customer, enabled: Boolean, onToggle: (Boolean) -> Unit, onClick: () -> Unit) {
    // Tin không gửi được / không tới máy khách: cả thẻ nền đỏ nhạt + viền đỏ (giống tool máy tính)
    val failed = c.status == Status.FAILED || c.status == Status.NOT_DELIVERED
    val border = when {
        failed -> androidx.compose.foundation.BorderStroke(2.dp, RED)
        c.error.isNotEmpty() -> androidx.compose.foundation.BorderStroke(1.5.dp, AMBER)
        else -> null
    }
    Card(
        modifier = Modifier.fillMaxWidth().clickable(onClick = onClick),
        border = border,
        colors = CardDefaults.cardColors(containerColor = when {
            failed -> FAILED_BG
            c.selected -> Color(0xFFF1F5FF)
            else -> Color(0xFFF7F7F7)
        }),
    ) {
        Row(Modifier.padding(start = 2.dp, end = 10.dp, top = 6.dp, bottom = 8.dp)) {
            Checkbox(checked = c.selected, onCheckedChange = onToggle, enabled = enabled)
            Column(Modifier.weight(1f).padding(top = 10.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(c.name, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                    Text(Status.label(c.status), color = Color.White, fontSize = 11.sp,
                        modifier = Modifier.background(statusColor(c.status), RoundedCornerShape(6.dp)).padding(horizontal = 6.dp, vertical = 2.dp))
                }
                Text(buildString {
                    append(c.phone); append(" · "); append(c.case)
                    if (c.days.isNotEmpty()) append(" · quá hạn ${c.days} ngày")
                    if (c.amount.isNotEmpty()) append(" · ${c.amount}đ")
                }, fontSize = 12.sp, color = Color.DarkGray)
                if (c.template.isNotEmpty()) Text("Mẫu: ${c.template}", fontSize = 12.sp, color = BLUE)
                if (c.rendered.isNotEmpty()) {
                    Text(c.rendered, fontSize = 13.sp, maxLines = 3, overflow = TextOverflow.Ellipsis)
                    Text(Tpl.smsInfoText(c.rendered), fontSize = 11.sp, color = if (Tpl.overOneSms(c.rendered)) AMBER else Color.Gray)
                }
                if (c.error.isNotEmpty()) Text("⚠ ${c.error}", fontSize = 12.sp, color = AMBER)
                if (c.status !in Status.SUCCESS && c.status != Status.WAITING && c.status != Status.SENDING)
                    Text("Lý do: " + listOf(c.status, c.detail).filter { it.isNotEmpty() }.joinToString(" · "), fontSize = 11.sp, color = RED)
                else if (c.detail.isNotEmpty() && c.status in Status.SUCCESS) Text(c.detail, fontSize = 11.sp, color = Color.Gray)
            }
        }
    }
}

// ---------------- Soạn tin / mẫu ----------------

/**
 * Popup soạn tin: sửa mẫu (initialName != null -> có ô tên) hoặc sửa nội dung riêng 1 khách (có ô "Dùng mẫu").
 * onSave(tên, nội dung, tên mẫu đã chọn) trả false để giữ popup mở.
 * newGroup != null: đang thêm mẫu mới vào nhóm đó -> để trống tên thì tự đặt "<nhóm> N".
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun MessageDialog(
    title: String,
    initialName: String?,
    initialText: String,
    customer: Customer?,
    readOnly: Boolean = false,
    newGroup: String? = null,
    onDismiss: () -> Unit,
    onSave: (String, String, String?) -> Boolean,
) {
    var name by remember { mutableStateOf(initialName ?: "") }
    var tf by remember { mutableStateOf(TextFieldValue(initialText)) }
    var picked by remember { mutableStateOf<String?>(null) }
    var pickMenu by remember { mutableStateOf(false) }
    var warn by remember { mutableStateOf("") }
    val chips by AppState.chips.collectAsState()
    val templates by AppState.templates.collectAsState()
    val noAccent by AppState.noAccent.collectAsState()

    val resolve: (String) -> String? = { n -> customer?.value(n) ?: if (customer == null) Tpl.sampleValue(n) else null }
    val preview = Tpl.renderMessage(tf.text.trim(), resolve, noAccent)

    fun insert(s: String) {
        val sel = tf.selection
        val text = tf.text.replaceRange(sel.min, sel.max, s)
        tf = TextFieldValue(text, TextRange(sel.min + s.length))
    }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title, maxLines = 2, overflow = TextOverflow.Ellipsis, fontSize = 18.sp) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                // Lỗi lưu hiện ngay đầu hộp thoại (để cuối thì bị bàn phím/cuộn che, tưởng bấm Lưu không ăn)
                if (warn.isNotEmpty()) Text(warn, color = RED, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                if (initialName != null) {
                    OutlinedTextField(value = name, onValueChange = { name = it }, label = { Text("Tên mẫu") }, singleLine = true,
                        modifier = Modifier.fillMaxWidth())
                } else if (!readOnly) {
                    Box {
                        OutlinedButton(onClick = { pickMenu = true }, modifier = Modifier.fillMaxWidth()) { Text(picked ?: "Dùng mẫu…") }
                        DropdownMenu(expanded = pickMenu, onDismissRequest = { pickMenu = false }) {
                            if (templates.isEmpty()) DropdownMenuItem(text = { Text("Chưa có mẫu nào") }, enabled = false, onClick = {})
                            templates.forEach { t ->
                                DropdownMenuItem(text = { Text(t.name) }, onClick = { tf = TextFieldValue(t.text); picked = t.name; pickMenu = false })
                            }
                        }
                    }
                }
                if (!readOnly) {
                    // Một hàng chip, vuốt ngang để xem hết -> không chiếm chỗ ô nội dung
                    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        chips.forEach { (key, label) -> AssistChip(onClick = { insert("{$key}") }, label = { Text("+ $label", fontSize = 12.sp) }) }
                    }
                    Text("← vuốt ngang để xem thêm trường · " + Tpl.PLACEHOLDER_HINT, fontSize = 11.sp, color = Color.Gray)
                }
                OutlinedTextField(value = tf, onValueChange = { tf = it }, readOnly = readOnly, label = { Text("Nội dung") },
                    modifier = Modifier.fillMaxWidth().heightIn(min = 200.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(Tpl.smsInfoText(preview), fontSize = 12.sp, modifier = Modifier.weight(1f),
                        color = if (Tpl.overOneSms(preview)) AMBER else Color.Gray)
                    if (!readOnly) TextButton(onClick = { tf = TextFieldValue(Tpl.removeAccents(tf.text)) }) { Text("Bỏ dấu") }
                }
                val missing = Tpl.unresolved(tf.text, resolve)
                if (missing.isNotEmpty()) Text("File không có cột: " + missing.joinToString(", "), fontSize = 12.sp, color = RED)
                Text(if (customer == null) "Xem trước (dữ liệu mẫu):" else "Xem trước:", fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                Text(preview, fontSize = 13.sp, modifier = Modifier.fillMaxWidth().background(Color(0xFFF1F5F9), RoundedCornerShape(6.dp)).padding(8.dp))
                if (readOnly) Text("Đang gửi tin - chỉ xem, không sửa được", color = AMBER, fontSize = 12.sp)
            }
        },
        confirmButton = {
            if (!readOnly) TextButton(onClick = {
                val text = tf.text.trim()
                if (text.isEmpty()) { warn = "Chưa nhập nội dung tin nhắn"; return@TextButton }
                // Mẫu mới để trống tên -> tự đặt tên theo nhóm của mẫu; sửa mẫu cũ mà xóa tên -> giữ tên cũ
                val finalName = when {
                    name.isNotBlank() -> name.trim()
                    newGroup != null -> AppState.autoTemplateName(newGroup)
                    else -> initialName.orEmpty()
                }
                if (!onSave(finalName, text, picked)) warn = "Tên mẫu \"$finalName\" đã có hoặc trùng tên mẫu cũ đã bỏ, hãy đặt tên khác"
            }) { Text("Lưu") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text(if (readOnly) "Đóng" else "Hủy") } },
    )
}

@Composable
private fun TemplatePickDialog(title: String, onDismiss: () -> Unit, onPick: (Template) -> Unit) {
    val all by AppState.templates.collectAsState()
    val group by AppState.currentGroup.collectAsState()
    val templates = all.indices.filter { all[it].group == group }
    var adding by remember { mutableStateOf(false) }
    var editIndex by remember { mutableStateOf<Int?>(null) }
    var deleteIndex by remember { mutableStateOf<Int?>(null) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title, fontSize = 18.sp) },
        text = {
            Column {
            GroupTabs(all)
            if (templates.isEmpty()) Text("Tab này chưa có mẫu. Bấm “+ Thêm mới” để tạo mẫu.", fontSize = 13.sp, color = Color.Gray,
                modifier = Modifier.padding(vertical = 12.dp))
            LazyColumn {
                items(templates) { i ->
                    val t = all[i]
                    Row(Modifier.fillMaxWidth().clickable { onPick(t) }.padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f).padding(vertical = 4.dp)) {
                            Text(t.name, fontWeight = FontWeight.SemiBold)
                            Text(t.text, fontSize = 12.sp, color = Color.Gray, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        }
                        TextButton(onClick = { editIndex = i }, contentPadding = PaddingValues(horizontal = 6.dp)) { Text("Sửa") }
                        TextButton(onClick = { deleteIndex = i }, contentPadding = PaddingValues(horizontal = 6.dp)) { Text("Xóa", color = RED) }
                    }
                    HorizontalDivider()
                }
            }
            }
        },
        confirmButton = { TextButton(onClick = { adding = true }) { Text("+ Thêm mới") } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Hủy") } },
    )
    if (adding) NewTemplateDialog(onDismiss = { adding = false })
    editIndex?.let { i ->
        all.getOrNull(i)?.let { t ->
            MessageDialog(
                title = "Sửa mẫu",
                initialName = t.name,
                initialText = t.text,
                customer = AppState.rows.value.firstOrNull { it.selected },
                onDismiss = { editIndex = null },
                onSave = { name, text, _ -> AppState.putTemplate(i, t.copy(name = name, text = text)).also { if (it) editIndex = null } },
            )
        } ?: run { editIndex = null }
    }
    deleteIndex?.let { i ->
        AlertDialog(
            onDismissRequest = { deleteIndex = null },
            title = { Text("Xóa mẫu") },
            text = { Text("Xóa mẫu \"${all.getOrNull(i)?.name}\"?") },
            confirmButton = {
                TextButton(onClick = { AppState.saveTemplates(all.filterIndexed { j, _ -> j != i }); deleteIndex = null }) { Text("Xóa", color = RED) }
            },
            dismissButton = { TextButton(onClick = { deleteIndex = null }) { Text("Hủy") } },
        )
    }
}

/** Popup "Thêm mới" mẫu vào tab nhóm đang mở; lưu xong mẫu hiện ngay trong danh sách. */
@Composable
private fun NewTemplateDialog(onDismiss: () -> Unit) {
    val group by AppState.currentGroup.collectAsState()
    MessageDialog(
        title = "Thêm mẫu mới (${Tpl.GROUPS[group]})",
        initialName = "",
        initialText = "",
        customer = null,
        newGroup = group,
        onDismiss = onDismiss,
        onSave = { name, text, _ ->
            AppState.putTemplate(null, Template(name, text, group)).also { if (it) onDismiss() }
        },
    )
}

@Composable
private fun RandomDialog(count: Int, onDismiss: () -> Unit, onApply: (List<Template>) -> Unit) {
    val all by AppState.templates.collectAsState()
    val group by AppState.currentGroup.collectAsState()
    val templates = all.filter { it.group == group }   // chỉ random trong tab đang mở (giống tool máy tính)
    val chosen = remember(group) { mutableStateListOf<String>().apply { addAll(templates.map { it.name }) } }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("🎲 Random mẫu cho $count người đã tích", fontSize = 18.sp) },
        text = {
            Column {
                GroupTabs(all)
                Text("Mỗi người nhận được 1 mẫu ngẫu nhiên trong các mẫu đã chọn của tab \"${Tpl.GROUPS[group]}\". Nội dung hiện tại sẽ bị thay.",
                    fontSize = 12.sp, color = Color.Gray)
                if (templates.isEmpty()) Text("Tab này chưa có mẫu. Vào menu > Mẫu tin nhắn để thêm.", fontSize = 13.sp, color = Color.Gray,
                    modifier = Modifier.padding(vertical = 12.dp))
                LazyColumn {
                    items(templates) { t ->
                        Row(Modifier.fillMaxWidth().clickable { if (t.name in chosen) chosen.remove(t.name) else chosen.add(t.name) },
                            verticalAlignment = Alignment.CenterVertically) {
                            Checkbox(checked = t.name in chosen, onCheckedChange = { v -> if (v) chosen.add(t.name) else chosen.remove(t.name) })
                            Text(t.name)
                        }
                    }
                }
            }
        },
        confirmButton = {
            TextButton(enabled = chosen.isNotEmpty() && count > 0, onClick = { onApply(templates.filter { it.name in chosen }) }) { Text("Áp dụng") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Hủy") } },
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun TemplatesScreen(onBack: () -> Unit, onPopup: (Popup) -> Unit) {
    val templates by AppState.templates.collectAsState()
    val group by AppState.currentGroup.collectAsState()
    val rows by AppState.rows.collectAsState()
    val noAccent by AppState.noAccent.collectAsState()
    var editIndex by remember { mutableStateOf<Int?>(null) }   // -1 = thêm mới
    var deleteIndex by remember { mutableStateOf<Int?>(null) }
    val sample = rows.firstOrNull { it.selected } ?: rows.firstOrNull()

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Mẫu tin nhắn") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.Filled.ArrowBack, "Quay lại") } },
            )
        },
        floatingActionButton = {
            ExtendedFloatingActionButton(onClick = { editIndex = -1 }, icon = { Icon(Icons.Filled.Add, null) }, text = { Text("Thêm mới") })
        },
    ) { pad ->
        LazyColumn(Modifier.padding(pad), contentPadding = PaddingValues(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            item {
                Text("Khi import, ô Nội dung trống sẽ tự gán mẫu theo số ngày quá hạn:\n" +
                    "≤ 10 ngày: nhóm Thông báo · ≤ 30 ngày: nhóm Đề nghị · > 30 ngày: nhóm Cảnh báo\n" +
                    "(lấy mẫu đầu tiên của nhóm; nhóm chưa có mẫu thì dòng để trống, gán mẫu sau)\n" +
                    "({lh} mặc định 0964.598.194)", fontSize = 12.sp, color = Color.Gray)
                GroupTabs(templates)
                if (templates.none { it.group == group })
                    Text("Tab này chưa có mẫu. Bấm “Thêm mới” để tạo mẫu.", fontSize = 13.sp, color = Color.Gray,
                        modifier = Modifier.padding(vertical = 12.dp))
            }
            items(templates.indices.filter { templates[it].group == group }) { i ->
                val t = templates[i]
                Card(Modifier.fillMaxWidth().clickable { editIndex = i }) {
                    Column(Modifier.padding(12.dp)) {
                        Text(t.name, fontWeight = FontWeight.SemiBold)
                        Text(t.text, fontSize = 13.sp, maxLines = 4, overflow = TextOverflow.Ellipsis)
                        Text(Tpl.smsInfoText(Tpl.renderMessage(t.text, value = { n -> sample?.value(n) ?: Tpl.sampleValue(n) },
                            noAccent = noAccent)), fontSize = 11.sp, color = Color.Gray)
                        Row {
                            Spacer(Modifier.weight(1f))
                            TextButton(onClick = { editIndex = i }) { Text("Sửa") }
                            TextButton(onClick = { deleteIndex = i }) { Text("Xóa", color = RED) }
                        }
                    }
                }
            }
        }
    }

    editIndex?.let { i ->
        val t = templates.getOrNull(i)
        MessageDialog(
            title = if (t == null) "Thêm mẫu (${Tpl.GROUPS[group]})" else "Sửa mẫu",
            initialName = t?.name ?: "",
            initialText = t?.text ?: "",
            customer = sample,
            newGroup = group.takeIf { t == null },
            onDismiss = { editIndex = null },
            onSave = { name, text, _ ->
                AppState.putTemplate(i.takeIf { t != null }, t?.copy(name = name, text = text) ?: Template(name, text, group))
                    .also { if (it) editIndex = null }
            },
        )
    }
    deleteIndex?.let { i ->
        AlertDialog(
            onDismissRequest = { deleteIndex = null },
            title = { Text("Xóa mẫu") },
            text = { Text("Xóa mẫu \"${templates.getOrNull(i)?.name}\"?") },
            confirmButton = {
                TextButton(onClick = {
                    AppState.saveTemplates(templates.filterIndexed { j, _ -> j != i })
                    deleteIndex = null
                }) { Text("Xóa", color = RED) }
            },
            dismissButton = { TextButton(onClick = { deleteIndex = null }) { Text("Hủy") } },
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun HistoryScreen(onBack: () -> Unit) {
    val items = remember { AppState.history() }
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Lịch sử gửi (${items.size} gần nhất)") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.Filled.ArrowBack, "Quay lại") } },
            )
        },
    ) { pad ->
        if (items.isEmpty()) {
            Box(Modifier.padding(pad).fillMaxSize(), contentAlignment = Alignment.Center) { Text("Chưa có lịch sử.") }
            return@Scaffold
        }
        LazyColumn(Modifier.padding(pad), contentPadding = PaddingValues(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            items(items) { h ->
                Column(Modifier.fillMaxWidth().background(Color(0xFFF7F7F7), RoundedCornerShape(8.dp)).padding(10.dp)) {
                    Row {
                        Text("${h.optString("name")} · ${h.optString("phone")}", fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f),
                            maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Text(Status.label(h.optString("status")), color = statusColor(h.optString("status")), fontSize = 12.sp)
                    }
                    Text("${h.optString("time")} · ${h.optString("case")}", fontSize = 11.sp, color = Color.Gray)
                    Text(h.optString("message"), fontSize = 12.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    listOf(h.optString("status"), h.optString("details")).filter { it.isNotEmpty() }
                        .takeIf { h.optString("status") !in Status.SUCCESS }?.let { Text("Lý do: " + it.joinToString(" · "), fontSize = 11.sp, color = RED) }
                }
            }
        }
    }
}

/** 2 tab nhóm mẫu "Bình thường" / "Gay gắt" (dùng chung cho màn Mẫu tin, Gán mẫu, Random). */
@Composable
private fun GroupTabs(templates: List<Template>) {
    val group by AppState.currentGroup.collectAsState()
    val keys = Tpl.GROUPS.keys.toList()
    TabRow(selectedTabIndex = keys.indexOf(group).coerceAtLeast(0)) {
        keys.forEach { k ->
            Tab(selected = k == group, onClick = { AppState.currentGroup.value = k },
                text = { Text("${Tpl.GROUPS[k]} (${templates.count { it.group == k }})") })
        }
    }
}
