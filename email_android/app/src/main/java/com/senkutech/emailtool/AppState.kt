package com.senkutech.emailtool

import android.content.Context
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.conflate
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.launch
import kotlinx.coroutines.flow.update
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter

object Status {
    const val WAITING = "Chờ gửi"
    const val SENDING = "Đang gửi"
    const val SENT = "Đã gửi"
    const val FAILED = "Thất bại"
    const val UNCONFIRMED = "Chưa xác nhận"   // mất kết nối đúng lúc Gmail đang nhận email -> có thể khách đã nhận
    val SUCCESS = setOf(SENT)
    const val DONE = "Đã gửi"
    const val NOT_DONE = "Chưa gửi"
    private val DONE_MARKS = setOf("đã gửi", "da gui", "thành công", "thanh cong")

    /** Trạng thái hiện cho người dùng / ghi ra Excel: Đã gửi / Đang gửi / Chưa xác nhận / Chưa gửi. */
    fun label(s: String) = when (s) {
        SENT -> DONE
        SENDING -> SENDING
        UNCONFIRMED -> UNCONFIRMED
        else -> NOT_DONE
    }

    fun isDoneMark(s: String) = Tpl.norm(s) in DONE_MARKS
    fun isUnconfirmedMark(s: String) = Tpl.norm(s) == Tpl.norm(UNCONFIRMED)
}

/** 1 dòng khách trong file Excel. id = số dòng trong Excel. */
data class Customer(
    val id: Int,
    val email: String,
    val name: String,
    val case: String,
    val due: String,
    val amount: String,
    val days: String,
    val phone: String,
    val fields: Map<String, String>,
    val tpl: EmailTemplate?,
    val template: String,            // nhãn mẫu hiện trên thẻ ("VPB - ... (tự động)", "Sửa riêng"...)
    val selected: Boolean = true,
    val status: String = Status.WAITING,
    val detail: String = "",
    val subject: String = "",        // tiêu đề đã điền biến
    val body: String = "",           // nội dung chữ thường đã điền biến
    val error: String = "",
) {
    /** Giá trị biến {name}; null nếu file không có cột tương ứng. */
    fun value(name: String): String? {
        val k = Tpl.fieldFor(name) ?: Tpl.norm(name)
        return fields[k] ?: if (k == "lh") Tpl.DEFAULT_CONTACT_PHONE else null
    }
}

object AppState {
    private lateinit var ctx: Context

    val rows = MutableStateFlow<List<Customer>>(emptyList())
    val chips = MutableStateFlow(Tpl.DEFAULT_CHIPS)
    val fileName = MutableStateFlow("")
    val templates = MutableStateFlow<List<EmailTemplate>>(emptyList())
    val sending = MutableStateFlow(false)
    val progress = MutableStateFlow(0 to 0)            // (đã xử lý, tổng)
    val finishedSummary = MutableStateFlow<String?>(null)

    private val prefs by lazy { ctx.getSharedPreferences("settings", Context.MODE_PRIVATE) }
    private val templatesFile by lazy { File(ctx.filesDir, "email_templates.json") }
    private val historyFile by lazy { File(ctx.filesDir, "history.jsonl") }
    private val sessionFile by lazy { File(ctx.filesDir, "session.json") }

    fun init(context: Context) {
        if (::ctx.isInitialized) return
        ctx = context.applicationContext
        templates.value = loadTemplates()
        // Đọc danh sách đã lưu ở luồng nền (file lớn không làm đơ lúc mở app), xong mới bắt đầu theo dõi để lưu
        CoroutineScope(SupervisorJob() + Dispatchers.IO).launch {
            loadSession()
            // Danh sách đổi (nhập file, sửa, tích chọn, trạng thái gửi) -> ghi ngay, sau đó tối đa 1 lần/giây và luôn
            // ghi trạng thái mới nhất (conflate). Mỗi lần ghi mã hóa cả danh sách (không cache để khỏi giữ thêm 1 bản
            // trong RAM), chạy ở luồng nền. Lúc gửi, SendService gọi saveNow() trước mỗi tin để khỏi gửi trùng.
            // Không bỏ lần phát đầu: file nhập ngay lúc vừa đọc xong cũng được lưu (lưu lại y nguyên thì vô hại)
            combine(rows, chips, fileName) { r, c, f -> Session.Data(f, c, r) }.conflate().collect {
                saveSession(it)
                delay(1000)
            }
        }
    }

    /** Chưa đọc xong danh sách đã lưu thì không ghi (tránh ghi đè danh sách cũ bằng danh sách rỗng). */
    @Volatile private var loaded = false

    private fun loadSession() {
        try { readSession() } finally { loaded = true }
    }

    private fun readSession() {
        val d = runCatching { sessionFile.readText() }.getOrNull()?.let(Session::decode) ?: return
        synchronized(this) {
            if (fileName.value.isNotEmpty() || rows.value.isNotEmpty()) return   // vừa nhập file mới trong lúc đọc
            chips.value = d.chips
            rows.value = d.rows
            fileName.value = d.fileName
        }
    }

    private var lastSaved = 0L   // độ dài + hash của lần ghi trước (không giữ cả chuỗi trong RAM)

    /** Ghi ngay danh sách hiện tại (gọi trước khi gửi 1 tin: app bị tắt ngay sau đó cũng không gửi trùng). */
    fun saveNow() = saveSession(Session.Data(fileName.value, chips.value, rows.value))

    @Synchronized
    private fun saveSession(d: Session.Data) {
        if (!loaded) return
        runCatching {
            val text = Session.encode(d)
            val sig = (text.length.toLong() shl 32) or (text.hashCode().toLong() and 0xffffffffL)
            if (sig == lastSaved) return
            val tmp = File(sessionFile.path + ".tmp")
            tmp.writeText(text)
            // Thay file cũ trong 1 bước: lỗi giữa chừng thì file cũ vẫn còn nguyên, không bao giờ mất danh sách
            Files.move(tmp.toPath(), sessionFile.toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE)
            lastSaved = sig
        }
    }

    var delaySeconds: Int
        get() = prefs.getInt("delay", 10)
        set(v) = prefs.edit().putInt("delay", v).apply()

    // ---------------- Excel ----------------

    data class ImportResult(val count: Int, val auto: Int, val empty: Int, val invalid: Int)

    /**
     * Đọc bảng từ Excel (giống parse_excel_rows bản PC). Bắt buộc có cột Email.
     * Ô Nội dung trùng tên mẫu -> dùng mẫu đó; chữ khác -> email riêng; trống -> tự chọn mẫu theo số ngày quá hạn.
     */
    fun importTable(name: String, table: List<List<String>>): ImportResult {
        if (table.isEmpty()) throw IllegalArgumentException("File Excel không có dữ liệu.")
        val originals = table[0].map { it.trim() }
        val headers = originals.map { Tpl.norm(it) }

        // Cột chuẩn: khớp đúng tên trước cho mọi trường, sau đó mới khớp gần đúng
        val canon = linkedMapOf<String, Int>()
        for ((f, names) in Tpl.FIELD_ALIASES) {
            headers.indices.firstOrNull { headers[it] in names && it !in canon.values }?.let { canon[f] = it }
        }
        for (f in Tpl.FIELD_ALIASES.keys) {
            if (f in canon) continue
            headers.indices.firstOrNull { i ->
                headers[i].isNotEmpty() && headers[i] !in Tpl.IGNORED_COLUMNS && Tpl.LOOSE_MATCH.getValue(f)(headers[i]) && i !in canon.values
            }?.let { canon[f] = it }
        }
        if ("email" !in canon) throw IllegalArgumentException("File Excel thiếu cột Email." +
            "\n\nMẫu chuẩn: " + Tpl.STANDARD_HEADERS.joinToString(" | "))

        val statusCol = headers.indexOfFirst { it in setOf("trạng thái", "trang thai", "trangthai") }.takeIf { it >= 0 }
        val extra = headers.indices.filter { headers[it].isNotEmpty() && it !in canon.values && headers[it] !in Tpl.IGNORED_COLUMNS }
        val newChips = Tpl.PLACEHOLDER_LABELS.filterKeys { it in canon || it == "lh" || (it == "han" && "songay" in canon) }.toList() +
            extra.map { originals[it] to originals[it] }

        val tpls = templates.value
        val result = ArrayList<Customer>()
        for ((r, values) in table.withIndex()) {
            if (r == 0 || values.all { it.isBlank() }) continue
            fun cell(i: Int?) = if (i == null) "" else values.getOrElse(i) { "" }.trim()
            val fields = HashMap<String, String>()
            for (i in extra) fields[headers[i]] = cell(i)
            for ((k, i) in canon) fields[k] = cell(i)
            if (listOf("email", "hoten", "mahd").all { fields[it].isNullOrBlank() }) continue
            fields["email"] = fields["email"].orEmpty().lowercase()
            fields["sotien"]?.let { fields["sotien"] = Tpl.formatMoney(it) }
            fields["tongduno"]?.let { fields["tongduno"] = Tpl.formatMoney(it) }
            if ("sotien" in fields && fields["sotien"].isNullOrEmpty()) fields["sotien"] = "0"
            if (fields["lh"].isNullOrBlank()) fields["lh"] = Tpl.DEFAULT_CONTACT_PHONE
            if ("han" !in canon && "songay" in canon) fields["han"] = Tpl.deriveDue(fields["songay"]).orEmpty()
            // Excel bỏ mất số 0 đầu của SĐT
            for (h in listOf("sdt") + extra.map { headers[it] }.filter { "điện thoại" in it }) {
                val v = fields[h] ?: continue
                if (v.length == 9 && v.all { it.isDigit() }) fields[h] = "0$v"
            }

            val note = fields["noidung"].orEmpty()
            var label = ""
            val tpl: EmailTemplate? = if (note.isNotEmpty()) {
                Tpl.findTemplate(tpls, note)?.also { label = it.name }
                    ?: EmailTemplate(Tpl.CUSTOM_NAME, Tpl.CUSTOM_SUBJECT, note).also { label = Tpl.CUSTOM_NAME }
            } else {
                Tpl.autoTemplate(tpls, Tpl.daysOverdue(fields["songay"], fields["han"]))?.also { label = it.name + " (tự động)" }
            }
            val done = Status.isDoneMark(cell(statusCol))   // file kết quả lần trước: đã gửi thì không gửi lại
            val unsure = Status.isUnconfirmedMark(cell(statusCol))   // có thể khách đã nhận: bỏ tích, kiểm tra trước
            result += check(Customer(
                id = r + 1, email = fields["email"].orEmpty(), name = fields["hoten"].orEmpty(), case = fields["mahd"].orEmpty(),
                due = fields["han"].orEmpty(), amount = fields["sotien"].orEmpty(), days = fields["songay"].orEmpty(),
                phone = fields["sdt"].orEmpty(), fields = fields, tpl = tpl, template = label,
                selected = !done && !unsure,
                status = if (done) Status.SENT else if (unsure) Status.UNCONFIRMED else Status.WAITING,
                detail = if (done) "Đã gửi (theo file Excel)" else if (unsure) "Theo file Excel: xem mục Đã gửi trong Gmail trước khi gửi lại" else "",
            ))
        }
        synchronized(this) {   // không để danh sách cũ (đang đọc ở luồng nền) đè lên file vừa nhập
            chips.value = newChips
            rows.value = result
            fileName.value = name
        }
        return ImportResult(result.size, result.count { it.template.endsWith("(tự động)") },
            result.count { it.tpl == null }, result.count { it.error.isNotEmpty() })
    }

    /** Tính lại tiêu đề / nội dung gửi + lỗi của 1 dòng. */
    fun check(c: Customer): Customer {
        val t = c.tpl
        val problems = ArrayList<String>()
        if (c.email.isEmpty()) problems += "Thiếu email" else if (!Tpl.isEmail(c.email)) problems += "Email không hợp lệ"
        if (t == null) problems += "Chưa gán mẫu"
        val subject = t?.let { Tpl.renderSubject(it, c::value) }.orEmpty()
        val body = t?.let { Tpl.renderPlain(it, c::value) }.orEmpty()
        if (t != null && subject.isBlank()) problems += "Thiếu tiêu đề"
        if (t != null && body.isBlank()) problems += "Nội dung trống"
        if (t != null) {
            val missing = (Tpl.unresolved(t.subject, c::value) + Tpl.unresolved(t.text, c::value)).distinct()
            if (missing.isNotEmpty()) problems += "Không có cột: " + missing.joinToString(", ")
            val empty = (Tpl.missingValues(t.subject, c::value) + Tpl.missingValues(t.text, c::value))
                .distinct().filterNot { it in missing }
            if (empty.isNotEmpty()) problems += "Thiếu dữ liệu: " + empty.joinToString(", ")
        }
        return c.copy(subject = subject, body = body, error = problems.joinToString("; "))
    }

    fun html(c: Customer): String = c.tpl?.let { Tpl.renderHtml(it, c::value) }.orEmpty()

    fun update(id: Int, f: (Customer) -> Customer) = rows.update { list -> list.map { if (it.id == id) f(it) else it } }

    fun setTemplate(ids: Collection<Int>, tpl: EmailTemplate, label: String) {
        val set = ids.toSet()
        rows.update { list -> list.map { if (it.id in set) check(it.copy(tpl = tpl, template = label)) else it } }
    }

    fun randomTemplates(ids: Collection<Int>, choices: List<EmailTemplate>) {
        val set = ids.toSet()
        rows.update { list -> list.map { if (it.id in set) choices.random().let { t -> check(it.copy(tpl = t, template = t.name)) } else it } }
    }

    fun setAllSelected(v: Boolean, ids: Collection<Int>? = null) {
        val set = ids?.toSet()
        rows.update { list -> list.map { if (set == null || it.id in set) it.copy(selected = v) else it } }
    }

    fun exportRows(): Pair<List<String>, List<List<String>>> =
        Tpl.EXPORT_HEADERS to rows.value.mapIndexed { i, r ->
            listOf((i + 1).toString(), r.case, r.fields["makh"].orEmpty(), r.name, r.fields["tongduno"].orEmpty(), r.days,
                r.amount, r.phone, r.email, Status.label(r.status))
        }

    // ---------------- Mẫu email ----------------

    /** Chỉ mẫu người dùng tự tạo; mẫu có sẵn của bản cũ lưu trong file bị bỏ. Chưa có file / file hỏng -> danh sách trống. */
    private fun loadTemplates(): List<EmailTemplate> = try {
        val arr = JSONArray(templatesFile.readText())
        val items = (0 until arr.length()).mapNotNull { arr.optJSONObject(it) }.filter { it.has("name") && it.has("text") }
            .map {
                EmailTemplate(it.getString("name"), it.optString("subject"), it.getString("text"), it.optBoolean("html"),
                    Tpl.groupOf(it.optString("group")), it.optBoolean("builtin"))
            }
        Tpl.userTemplates(items).also { user ->
            // File của bản cũ còn mẫu có sẵn -> ghi lại chỉ còn mẫu người dùng (mẫu cũ không quay lại)
            if (user.size != arr.length()) runCatching { saveTemplates(user) }
        }
    } catch (e: Exception) {
        emptyList()
    }

    /** Thêm mẫu (index = null) hoặc sửa thẳng mẫu thứ index. false nếu trùng tên với mẫu khác (không lưu). */
    fun putTemplate(index: Int?, t: EmailTemplate): Boolean {
        val list = templates.value.toMutableList()
        val i = index?.takeIf { it in list.indices }
        if (Tpl.isRetiredBuiltin(t.name)) return false   // tên mẫu có sẵn của bản cũ: lúc đọc file sẽ bị bỏ -> không cho đặt
        if (list.withIndex().any { (j, x) -> j != i && Tpl.norm(x.name) == Tpl.norm(t.name) }) return false
        val old = i?.let { list[it] }
        val saved = t.copy(builtin = false)
        if (i == null) list.add(saved) else list[i] = saved
        saveTemplates(list)
        // Sửa mẫu cũ -> các khách đang dùng mẫu đó cũng đổi theo (khách đã sửa email riêng thì giữ nguyên)
        if (old != null) {
            val auto = " (tự động)"
            rows.update { rs -> rs.map { c ->
                if (c.tpl == old) check(c.copy(tpl = saved, template = saved.name + if (c.template.endsWith(auto)) auto else ""))
                else c
            } }
        }
        return true
    }

    /** Cờ của bản cũ (file mẫu là danh sách đầy đủ gồm cả mẫu có sẵn); không còn dùng, xóa khi lưu. */
    private const val LEGACY_TEMPLATES_FULL = "templates_full"

    /** Lưu toàn bộ danh sách mẫu người dùng (không có mẫu có sẵn). */
    fun saveTemplates(list: List<EmailTemplate>) {
        templates.value = list
        val arr = JSONArray()
        list.forEach {
            arr.put(JSONObject().put("name", it.name).put("subject", it.subject).put("text", it.text).put("html", it.html).put("group", it.group))
        }
        val tmp = File(templatesFile.path + ".tmp")
        tmp.writeText(arr.toString(2))
        tmp.renameTo(templatesFile)
        prefs.edit().remove(LEGACY_TEMPLATES_FULL).apply()
    }

    // ---------------- Lịch sử ----------------

    private val TS = DateTimeFormatter.ofPattern("dd/MM/yyyy HH:mm:ss")

    @Synchronized
    fun log(c: Customer, status: String, details: String) {
        runCatching {
            historyFile.appendText(JSONObject()
                .put("time", LocalDateTime.now().format(TS)).put("email", c.email).put("name", c.name)
                .put("case", c.case).put("subject", c.subject).put("status", status).put("details", details)
                .toString() + "\n")
        }
    }

    fun history(limit: Int = 300): List<JSONObject> = runCatching {
        historyFile.readLines().takeLast(limit).reversed().mapNotNull { runCatching { JSONObject(it) }.getOrNull() }
    }.getOrDefault(emptyList())
}
