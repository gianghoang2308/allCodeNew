package com.senkutech.emailtool

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.OpenableColumns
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
import androidx.compose.material3.FilterChip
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
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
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
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.input.VisualTransformation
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

private enum class Screen { Main, Templates, History, ChangeKey, Device, Gmail }

private fun statusColor(s: String) = when (s) {
    Status.SENT -> GREEN
    Status.FAILED -> RED
    Status.UNCONFIRMED -> AMBER
    Status.SENDING -> BLUE
    else -> Color.Gray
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
    val summary by AppState.finishedSummary.collectAsState()

    var screen by remember { mutableStateOf(Screen.Main) }
    var popup by remember { mutableStateOf<Popup?>(null) }
    var menu by remember { mutableStateOf(false) }
    var query by remember { mutableStateOf("") }
    var editing by remember { mutableStateOf<Customer?>(null) }
    var pickTemplate by remember { mutableStateOf(false) }
    var pickRandom by remember { mutableStateOf(false) }
    var confirm by remember { mutableStateOf<List<Customer>?>(null) }
    var delayText by remember { mutableStateOf(AppState.delaySeconds.toString()) }
    var gmail by remember { mutableStateOf(GmailSettings.load(ctx)) }
    var sendAfterGmail by remember { mutableStateOf(false) }

    val permLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { }
    fun needPermissions(): Array<String> = buildList {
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
                    if (r.empty > 0) append("${r.empty} dòng chưa có mẫu (thiếu số ngày quá hạn / hạn thanh toán, hoặc nhóm tương ứng chưa có mẫu).\n")
                    if (AppState.templates.value.isEmpty()) append("Chưa có mẫu email nào: vào menu > Mẫu email để thêm.\n")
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
        if (!gmail.configured) { sendAfterGmail = true; screen = Screen.Gmail; return }
        scope.launch {
            val (info, p) = recheckLicense(client)
            if (info == null) { onLicenseLost(p?.title ?: "", p); return@launch }
            onLicense(info)
            confirm = chosen
        }
    }

    BackHandler(enabled = screen != Screen.Main) { screen = Screen.Main }

    when (screen) {
        Screen.Templates -> { TemplatesScreen(onBack = { screen = Screen.Main }); popup?.let { PopupDialog(it) { popup = null } }; return }
        Screen.History -> { HistoryScreen(onBack = { screen = Screen.Main }); return }
        Screen.Device -> { DeviceSetupScreen(onBack = { screen = Screen.Main }); return }
        Screen.Gmail -> {
            GmailScreen(onBack = { sendAfterGmail = false; screen = Screen.Main }, onSaved = {
                gmail = it
                screen = Screen.Main
                if (sendAfterGmail) { sendAfterGmail = false; startSend() }
            })
            return
        }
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
        if (q.isEmpty()) rows else rows.filter { Tpl.norm("${it.email} ${it.name} ${it.case} ${it.status} ${it.template}").contains(q) }
    }
    val selectedCount = rows.count { it.selected }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text("Email Tool", fontWeight = FontWeight.Bold)
                        Text(if (fileName.isEmpty()) "Chưa import file" else fileName, fontSize = 12.sp, color = Color.Gray,
                            maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                },
                actions = {
                    TextButton(onClick = { importLauncher.launch(arrayOf("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/octet-stream")) },
                        enabled = !sending) { Text("Import Excel") }
                    IconButton(onClick = { menu = true }) { Icon(Icons.Filled.MoreVert, "Menu") }
                    DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                        DropdownMenuItem(text = { Text("📧 Gmail gửi thư") }, enabled = !sending, onClick = { menu = false; screen = Screen.Gmail })
                        DropdownMenuItem(text = { Text("Mẫu email") }, onClick = { menu = false; screen = Screen.Templates })
                        DropdownMenuItem(text = { Text("Lịch sử gửi") }, onClick = { menu = false; screen = Screen.History })
                        DropdownMenuItem(text = { Text("⚙ Cài đặt cho máy") }, onClick = { menu = false; screen = Screen.Device })
                        DropdownMenuItem(text = { Text("Xuất Excel kết quả") }, enabled = rows.isNotEmpty(), onClick = {
                            menu = false
                            exportLauncher.launch("KetQua_Email_" + LocalDateTime.now().format(DateTimeFormatter.ofPattern("yyyyMMdd_HHmmss")) + ".xlsx")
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
                        Text(if (sending) "Đang gửi ${progress.first}/${progress.second}…" else "Đã xong ${progress.first}/${progress.second}",
                            fontSize = 12.sp)
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                        OutlinedButton(onClick = { pickTemplate = true }, enabled = !sending && rows.isNotEmpty(),
                            contentPadding = PaddingValues(horizontal = 10.dp)) { Text("Gán mẫu") }
                        OutlinedButton(onClick = { pickRandom = true }, enabled = !sending && rows.isNotEmpty(),
                            contentPadding = PaddingValues(horizontal = 10.dp)) { Text("🎲 Random") }
                        Spacer(Modifier.weight(1f))
                        OutlinedTextField(
                            value = delayText,
                            onValueChange = { v ->
                                delayText = v.filter { it.isDigit() }.take(3)
                                delayText.toIntOrNull()?.let { AppState.delaySeconds = it.coerceIn(1, 300) }
                            },
                            label = { Text("Giãn cách (giây)") }, singleLine = true, enabled = !sending,
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                            modifier = Modifier.width(130.dp),
                        )
                    }
                    if (sending) {
                        Button(onClick = { SendService.stopRequested = true }, modifier = Modifier.fillMaxWidth(),
                            colors = ButtonDefaults.buttonColors(containerColor = RED)) { Text("Dừng gửi") }
                    } else {
                        Button(onClick = { startSend() }, enabled = selectedCount > 0, modifier = Modifier.fillMaxWidth()) {
                            Text("Gửi Email ($selectedCount người)")
                        }
                    }
                }
            }
        },
    ) { pad ->
        Column(Modifier.padding(pad).fillMaxSize()) {
            Text(client.statusText(license), fontSize = 11.sp, color = Color.Gray, maxLines = 1, overflow = TextOverflow.Ellipsis,
                modifier = Modifier.padding(horizontal = 12.dp))
            Text(if (gmail.configured) "📧 Gửi bằng ${gmail.user}" else "⚠ Chưa cài Gmail gửi thư — bấm vào đây để cài",
                fontSize = 12.sp, color = if (gmail.configured) GREEN else AMBER,
                modifier = Modifier.fillMaxWidth().clickable(enabled = !sending) { screen = Screen.Gmail }.padding(horizontal = 12.dp, vertical = 2.dp))
            if (rows.isEmpty()) {
                Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally) {
                    Text("Bấm “Import Excel” để chọn file danh sách khách.", fontWeight = FontWeight.SemiBold)
                    Spacer(Modifier.heightIn(min = 8.dp))
                    Text("Mẫu cột:\n" + Tpl.STANDARD_HEADERS.joinToString(" | ") +
                        "\n\nBắt buộc có cột Email. Ô Nội dung để trống → tự gán mẫu theo Số ngày quá hạn (hoặc Hạn thanh toán).",
                        color = Color.Gray, fontSize = 13.sp)
                }
                return@Column
            }
            OutlinedTextField(value = query, onValueChange = { query = it }, singleLine = true,
                placeholder = { Text("Tìm tên, email, mã HĐ, trạng thái…") },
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
        EmailDialog(
            title = "${current.name} · ${current.email}",
            initialName = null,
            initial = current.tpl ?: EmailTemplate("", Tpl.CUSTOM_SUBJECT, ""),
            customer = current,
            readOnly = sending,
            onDismiss = { editing = null },
            onSave = { _, tpl, picked ->
                val base = picked?.let { p -> AppState.templates.value.firstOrNull { it.name == p } } ?: current.tpl
                val unchanged = base != null && base.subject == tpl.subject && base.text == tpl.text
                val label = when {
                    unchanged && picked != null -> picked
                    unchanged -> current.template
                    picked != null -> "$picked (đã sửa)"
                    else -> "Sửa riêng"
                }
                AppState.setTemplate(listOf(c.id), if (unchanged) base!! else tpl, label)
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
            onPick = { t -> AppState.setTemplate(ids, t, t.name); pickTemplate = false },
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
        val delay = AppState.delaySeconds
        AlertDialog(
            onDismissRequest = { confirm = null },
            title = { Text("Xác nhận gửi") },
            text = {
                Text("Gửi ${chosen.size} email bằng ${gmail.user}, giãn cách $delay giây/email.\n" +
                    "Thời gian ước tính: ~${(chosen.size - 1).coerceAtLeast(0) * delay / 60} phút.\n\n" +
                    "Gmail cá nhân giới hạn khoảng 500 email/ngày." +
                    (if (Device.batteryOk(ctx)) "" else "\n\n⚠ Máy chưa tắt tối ưu pin cho app: tắt màn hình lâu có thể bị dừng giữa chừng. " +
                        "Vào ⋮ › Cài đặt cho máy để chỉnh."))
            },
            confirmButton = {
                TextButton(onClick = {
                    confirm = null
                    AppState.finishedSummary.value = null
                    SendService.start(ctx, chosen.map { it.id }, delay.coerceIn(1, 300))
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
        PopupDialog(Popup("Hoàn tất", "$it\n\nEmail đã gửi được tự bỏ tích: bấm Gửi lần nữa chỉ gửi các dòng còn tích (gửi lỗi / chưa tới lượt). " +
            "Lý do lỗi ghi dưới từng khách. Email “Chưa xác nhận”: xem mục Đã gửi trong Gmail trước khi tích gửi lại.")) {
            AppState.finishedSummary.value = null
        }
    }
    popup?.let { PopupDialog(it) { popup = null } }
}

@Composable
private fun CustomerCard(c: Customer, enabled: Boolean, onToggle: (Boolean) -> Unit, onClick: () -> Unit) {
    // Thư không gửi được: cả thẻ nền đỏ nhạt + viền đỏ (giống tool máy tính)
    val failed = c.status == Status.FAILED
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
                    Text(c.name.ifEmpty { "(không tên)" }, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f))
                    Text(Status.label(c.status), color = Color.White, fontSize = 11.sp,
                        modifier = Modifier.background(statusColor(c.status), RoundedCornerShape(6.dp)).padding(horizontal = 6.dp, vertical = 2.dp))
                }
                Text(buildString {
                    append(c.email.ifEmpty { "(thiếu email)" })
                    if (c.case.isNotEmpty()) append(" · ").append(c.case)
                    if (c.days.isNotEmpty()) append(" · quá hạn ${c.days} ngày")
                    if (c.amount.isNotEmpty()) append(" · ${c.amount}đ")
                }, fontSize = 12.sp, color = Color.DarkGray)
                if (c.template.isNotEmpty()) Text("Mẫu: ${c.template}", fontSize = 12.sp, color = BLUE)
                if (c.subject.isNotEmpty()) Text(c.subject, fontSize = 13.sp, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                if (c.body.isNotEmpty()) Text(c.body, fontSize = 12.sp, maxLines = 2, overflow = TextOverflow.Ellipsis, color = Color.DarkGray)
                if (c.error.isNotEmpty()) Text("⚠ ${c.error}", fontSize = 12.sp, color = AMBER)
                if (c.status == Status.FAILED || c.status == Status.UNCONFIRMED)
                    Text("Lý do: " + listOf(c.status, c.detail).filter { it.isNotEmpty() }.joinToString(" · "), fontSize = 11.sp,
                        color = if (c.status == Status.FAILED) RED else AMBER)
                else if (c.detail.isNotEmpty() && c.status == Status.SENT) Text(c.detail, fontSize = 11.sp, color = Color.Gray)
            }
        }
    }
}

// ---------------- Soạn email / mẫu ----------------

/**
 * Popup soạn email: sửa mẫu (initialName != null -> có ô tên) hoặc sửa email riêng 1 khách (có ô "Dùng mẫu").
 * onSave(tên, mẫu mới, tên mẫu đã chọn) trả false để giữ popup mở.
 */
@OptIn(ExperimentalLayoutApi::class, ExperimentalMaterial3Api::class)
@Composable
fun EmailDialog(
    title: String,
    initialName: String?,
    initial: EmailTemplate,
    customer: Customer?,
    readOnly: Boolean = false,
    onDismiss: () -> Unit,
    onSave: (String, EmailTemplate, String?) -> Boolean,
) {
    var name by remember { mutableStateOf(initialName ?: "") }
    var subject by remember { mutableStateOf(TextFieldValue(initial.subject)) }
    var body by remember { mutableStateOf(TextFieldValue(initial.text)) }
    var html by remember { mutableStateOf(initial.html) }
    var group by remember { mutableStateOf(Tpl.groupOf(initial.group)) }
    var focusSubject by remember { mutableStateOf(false) }
    var picked by remember { mutableStateOf<String?>(null) }
    var pickMenu by remember { mutableStateOf(false) }
    var warn by remember { mutableStateOf("") }
    val chips by AppState.chips.collectAsState()
    val templates by AppState.templates.collectAsState()

    val resolve: (String) -> String? = { n -> customer?.value(n) ?: if (customer == null) Tpl.sampleValue(n) else null }
    val draft = EmailTemplate(name, subject.text.trim(), body.text.trim(), html, group)
    val previewSubject = Tpl.renderSubject(draft, resolve)
    val previewBody = Tpl.renderPlain(draft, resolve)

    fun insert(s: String) {
        fun TextFieldValue.ins(): TextFieldValue {
            val sel = selection
            return TextFieldValue(text.replaceRange(sel.min, sel.max, s), TextRange(sel.min + s.length))
        }
        if (focusSubject) subject = subject.ins() else body = body.ins()
    }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title, maxLines = 2, overflow = TextOverflow.Ellipsis, fontSize = 18.sp) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                if (initialName != null) {
                    OutlinedTextField(value = name, onValueChange = { name = it }, label = { Text("Tên mẫu") }, singleLine = true,
                        modifier = Modifier.fillMaxWidth())
                    // Nhóm quyết định mẫu tự gán khi import: ≤10 ngày Thông báo, ≤30 Đề nghị, >30 Cảnh báo
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Tpl.GROUPS.forEach { (k, label) ->
                            FilterChip(selected = group == k, onClick = { group = k }, label = { Text(label, fontSize = 12.sp) })
                        }
                    }
                } else if (!readOnly) {
                    Box {
                        OutlinedButton(onClick = { pickMenu = true }, modifier = Modifier.fillMaxWidth()) { Text(picked ?: "Dùng mẫu…") }
                        DropdownMenu(expanded = pickMenu, onDismissRequest = { pickMenu = false }) {
                            if (templates.isEmpty()) DropdownMenuItem(text = { Text("Chưa có mẫu nào") }, enabled = false, onClick = {})
                            templates.forEach { t ->
                                DropdownMenuItem(text = { Text(t.name) }, onClick = {
                                    subject = TextFieldValue(t.subject); body = TextFieldValue(t.text); html = t.html
                                    picked = t.name; pickMenu = false
                                })
                            }
                        }
                    }
                }
                if (!readOnly) {
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        chips.forEach { (key, label) -> AssistChip(onClick = { insert("{$key}") }, label = { Text("+ $label", fontSize = 12.sp) }) }
                    }
                    Text(Tpl.PLACEHOLDER_HINT + " (chèn vào ô đang chọn)", fontSize = 11.sp, color = Color.Gray)
                }
                OutlinedTextField(value = subject, onValueChange = { subject = it }, readOnly = readOnly, label = { Text("Tiêu đề") },
                    modifier = Modifier.fillMaxWidth().onFocusChanged { if (it.isFocused) focusSubject = true })
                OutlinedTextField(value = body, onValueChange = { body = it }, readOnly = readOnly,
                    label = { Text(if (html) "Nội dung (HTML)" else "Nội dung") },
                    modifier = Modifier.fillMaxWidth().heightIn(min = 160.dp).onFocusChanged { if (it.isFocused) focusSubject = false })
                val missing = (Tpl.unresolved(subject.text, resolve) + Tpl.unresolved(body.text, resolve)).distinct()
                if (missing.isNotEmpty()) Text("File không có cột: " + missing.joinToString(", "), fontSize = 12.sp, color = RED)
                Text(if (customer == null) "Xem trước (dữ liệu mẫu):" else "Xem trước:", fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                Column(Modifier.fillMaxWidth().background(Color(0xFFF1F5F9), RoundedCornerShape(6.dp)).padding(8.dp)) {
                    Text(previewSubject, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                    HorizontalDivider(Modifier.padding(vertical = 4.dp))
                    Text(previewBody, fontSize = 13.sp)
                }
                if (readOnly) Text("Đang gửi - chỉ xem, không sửa được", color = AMBER, fontSize = 12.sp)
                if (warn.isNotEmpty()) Text(warn, color = RED, fontSize = 12.sp)
            }
        },
        confirmButton = {
            if (!readOnly) TextButton(onClick = {
                if (subject.text.isBlank() || body.text.isBlank() || (initialName != null && name.isBlank())) {
                    warn = "Chưa nhập đủ tên mẫu / tiêu đề / nội dung"; return@TextButton
                }
                if (!onSave(name.trim(), draft.copy(name = name.trim()), picked)) warn = "Tên mẫu đã tồn tại hoặc trùng tên mẫu cũ đã bỏ, hãy đặt tên khác"
            }) { Text("Lưu") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text(if (readOnly) "Đóng" else "Hủy") } },
    )
}

@Composable
private fun TemplatePickDialog(title: String, onDismiss: () -> Unit, onPick: (EmailTemplate) -> Unit) {
    val templates by AppState.templates.collectAsState()
    var adding by remember { mutableStateOf(false) }
    var editIndex by remember { mutableStateOf<Int?>(null) }
    var deleteIndex by remember { mutableStateOf<Int?>(null) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title, fontSize = 18.sp) },
        text = {
            if (templates.isEmpty()) Text("Chưa có mẫu nào. Bấm “+ Thêm mới” để tạo mẫu.", fontSize = 13.sp, color = Color.Gray)
            else LazyColumn {
                items(templates.size) { i ->
                    val t = templates[i]
                    Row(Modifier.fillMaxWidth().clickable { onPick(t) }.padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f).padding(vertical = 4.dp)) {
                            Text(t.name, fontWeight = FontWeight.SemiBold)
                            Text(t.subject, fontSize = 12.sp, color = Color.Gray, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        }
                        TextButton(onClick = { editIndex = i }, contentPadding = PaddingValues(horizontal = 6.dp)) { Text("Sửa") }
                        TextButton(onClick = { deleteIndex = i }, contentPadding = PaddingValues(horizontal = 6.dp)) { Text("Xóa", color = RED) }
                    }
                    HorizontalDivider()
                }
            }
        },
        confirmButton = { TextButton(onClick = { adding = true }) { Text("+ Thêm mới") } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Hủy") } },
    )
    if (adding) NewTemplateDialog(onDismiss = { adding = false })
    editIndex?.let { i ->
        templates.getOrNull(i)?.let { t ->
            EmailDialog(
                title = "Sửa mẫu",
                initialName = t.name,
                initial = t,
                customer = AppState.rows.value.firstOrNull { it.selected },
                onDismiss = { editIndex = null },
                onSave = { _, tpl, _ -> AppState.putTemplate(i, tpl).also { if (it) editIndex = null } },
            )
        } ?: run { editIndex = null }
    }
    deleteIndex?.let { i ->
        AlertDialog(
            onDismissRequest = { deleteIndex = null },
            title = { Text("Xóa mẫu") },
            text = { Text("Xóa mẫu \"${templates.getOrNull(i)?.name}\"?") },
            confirmButton = {
                TextButton(onClick = { AppState.saveTemplates(templates.filterIndexed { j, _ -> j != i }); deleteIndex = null }) { Text("Xóa", color = RED) }
            },
            dismissButton = { TextButton(onClick = { deleteIndex = null }) { Text("Hủy") } },
        )
    }
}

/** Popup "Thêm mới" mẫu email; lưu xong mẫu hiện ngay trong danh sách. */
@Composable
private fun NewTemplateDialog(onDismiss: () -> Unit) {
    EmailDialog(
        title = "Thêm mẫu mới",
        initialName = "",
        initial = EmailTemplate("", "", ""),
        customer = null,
        onDismiss = onDismiss,
        onSave = { name, tpl, _ ->
            AppState.putTemplate(null, tpl).also { if (it) onDismiss() }
        },
    )
}

@Composable
private fun RandomDialog(count: Int, onDismiss: () -> Unit, onApply: (List<EmailTemplate>) -> Unit) {
    val templates by AppState.templates.collectAsState()
    val chosen = remember { mutableStateListOf<String>().apply { addAll(templates.map { it.name }) } }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("🎲 Random mẫu cho $count người đã tích", fontSize = 18.sp) },
        text = {
            Column {
                Text("Mỗi người nhận được 1 mẫu ngẫu nhiên trong các mẫu đã chọn. Mẫu hiện tại sẽ bị thay.", fontSize = 12.sp, color = Color.Gray)
                if (templates.isEmpty()) Text("Chưa có mẫu nào. Vào menu > Mẫu email để thêm.", fontSize = 13.sp, color = Color.Gray,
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
private fun TemplatesScreen(onBack: () -> Unit) {
    val templates by AppState.templates.collectAsState()
    val rows by AppState.rows.collectAsState()
    var editIndex by remember { mutableStateOf<Int?>(null) }   // -1 = thêm mới
    var deleteIndex by remember { mutableStateOf<Int?>(null) }
    val sample = rows.firstOrNull { it.selected } ?: rows.firstOrNull()

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Mẫu email") },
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
                    "≤ 10 ngày: nhóm Thông báo · 11–30: nhóm Đề nghị thanh toán · > 30: nhóm Cảnh báo thanh toán\n" +
                    "(lấy mẫu đầu tiên của nhóm; nhóm chưa có mẫu thì dòng để trống, gán mẫu sau)\n" +
                    "Email gửi đi dạng HTML chữ Times New Roman 12, dòng trống = sang đoạn mới.", fontSize = 12.sp, color = Color.Gray)
                if (templates.isEmpty()) Text("Chưa có mẫu nào. Bấm “Thêm mới” để tạo mẫu.", fontSize = 13.sp, color = Color.Gray,
                    modifier = Modifier.padding(vertical = 12.dp))
            }
            items(templates.size) { i ->
                val t = templates[i]
                val resolve: (String) -> String? = { n -> sample?.value(n) ?: Tpl.sampleValue(n) }
                Card(Modifier.fillMaxWidth().clickable { editIndex = i }) {
                    Column(Modifier.padding(12.dp)) {
                        Text(t.name, fontWeight = FontWeight.SemiBold)
                        Text("Nhóm: ${Tpl.GROUPS[t.group] ?: t.group}", fontSize = 11.sp, color = BLUE)
                        Text(Tpl.renderSubject(t, resolve), fontSize = 13.sp, fontWeight = FontWeight.Medium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        Text(Tpl.renderPlain(t, resolve), fontSize = 12.sp, maxLines = 4, overflow = TextOverflow.Ellipsis, color = Color.DarkGray)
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
        EmailDialog(
            title = if (t == null) "Thêm mẫu" else "Sửa mẫu",
            initialName = t?.name ?: "",
            initial = t ?: EmailTemplate("", "", ""),
            customer = sample,
            onDismiss = { editIndex = null },
            onSave = { name, tpl, _ ->
                AppState.putTemplate(i.takeIf { t != null }, tpl).also { if (it) editIndex = null }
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
                        Text("${h.optString("name")} · ${h.optString("email")}", fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f),
                            maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Text(Status.label(h.optString("status")), color = statusColor(h.optString("status")), fontSize = 12.sp)
                    }
                    Text("${h.optString("time")} · ${h.optString("case")}", fontSize = 11.sp, color = Color.Gray)
                    Text(h.optString("subject"), fontSize = 12.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    listOf(h.optString("status"), h.optString("details")).filter { it.isNotEmpty() }
                        .takeIf { h.optString("status") !in Status.SUCCESS }?.let { Text("Lý do: " + it.joinToString(" · "), fontSize = 11.sp, color = RED) }
                }
            }
        }
    }
}

/** Nhập Gmail + Mật khẩu ứng dụng, bấm "Kiểm tra & Lưu" -> đăng nhập thử rồi mới lưu (giống bản PC). */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun GmailScreen(onBack: () -> Unit, onSaved: (GmailSettings.Account) -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val saved = remember { GmailSettings.load(ctx) }
    var user by remember { mutableStateOf(saved.user) }
    var pass by remember { mutableStateOf(saved.password) }
    var fromName by remember { mutableStateOf(saved.fromName) }
    var showPass by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var msg by remember { mutableStateOf("") }
    var ok by remember { mutableStateOf<GmailSettings.Account?>(null) }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Gmail gửi thư") },
                navigationIcon = { IconButton(onClick = onBack, enabled = !busy) { Icon(Icons.Filled.ArrowBack, "Quay lại") } },
            )
        },
    ) { pad ->
        Column(Modifier.padding(pad).imePadding().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text("Mỗi điện thoại tự nhập Gmail của mình. Mật khẩu được mã hóa, chỉ lưu trên máy này.", color = Color.Gray, fontSize = 13.sp)
            OutlinedTextField(value = user, onValueChange = { user = it.trim() }, singleLine = true, label = { Text("Địa chỉ Gmail") },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email), modifier = Modifier.fillMaxWidth())
            OutlinedTextField(value = pass, onValueChange = { pass = it }, singleLine = true,
                label = { Text("Mật khẩu ứng dụng (16 ký tự)") },
                visualTransformation = if (showPass) VisualTransformation.None else PasswordVisualTransformation(),
                trailingIcon = { TextButton(onClick = { showPass = !showPass }) { Text(if (showPass) "Ẩn" else "Hiện") } },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password), modifier = Modifier.fillMaxWidth())
            Text("KHÔNG phải mật khẩu Gmail. Cách lấy: bật Xác minh 2 bước cho tài khoản Google → mở trang Mật khẩu ứng dụng → tạo mật khẩu, " +
                "chép 16 ký tự vào đây.", fontSize = 12.sp, color = Color.Gray)
            TextButton(onClick = {
                runCatching { ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(GmailSettings.APP_PASSWORD_URL))) }
            }) { Text("Mở trang Mật khẩu ứng dụng ↗") }
            OutlinedTextField(value = fromName, onValueChange = { fromName = it }, singleLine = true,
                label = { Text("Tên người gửi (hiện trong hộp thư người nhận)") }, modifier = Modifier.fillMaxWidth())
            if (msg.isNotEmpty()) Text(msg, color = if (busy) Color.Gray else RED, fontSize = 13.sp)
            Button(enabled = !busy, modifier = Modifier.fillMaxWidth(), onClick = {
                val p = pass.replace(" ", "")   // Google hiển thị dạng "abcd efgh ijkl mnop"
                if ("@" !in user || p.isEmpty()) { msg = "Nhập đủ địa chỉ Gmail và Mật khẩu ứng dụng."; return@Button }
                busy = true
                msg = "Đang đăng nhập thử vào Gmail…"
                scope.launch {
                    val err = withContext(Dispatchers.IO) {
                        try { SmtpClient(user, p).use { it.connect() }; null } catch (e: Exception) { e.message ?: e.toString() }
                    }
                    busy = false
                    if (err != null) { msg = err; return@launch }
                    val acc = GmailSettings.Account(user, p, fromName.trim())
                    GmailSettings.save(ctx, acc)
                    msg = ""
                    ok = acc
                }
            }) { Text(if (busy) "Đang kiểm tra…" else "Kiểm tra & Lưu") }
        }
    }
    ok?.let { acc ->
        PopupDialog(Popup("Đã lưu", "Đăng nhập Gmail thành công.\nApp sẽ gửi email bằng ${acc.user}.")) { ok = null; onSaved(acc) }
    }
}
