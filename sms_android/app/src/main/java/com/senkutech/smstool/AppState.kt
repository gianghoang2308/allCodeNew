package com.senkutech.smstool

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
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.atomic.AtomicLong

object Status {
    const val WAITING = "Chờ gửi"
    const val SENDING = "Đang gửi"
    const val SENT = "Đã gửi"
    const val DELIVERED = "Đã nhận"
    const val FAILED = "Thất bại"
    const val NOT_DELIVERED = "Không tới máy khách"
    const val UNCONFIRMED = "Chưa xác nhận"
    val SUCCESS = setOf(SENT, DELIVERED)
    const val DONE = "Đã gửi"
    const val NOT_DONE = "Chưa gửi"
    private val DONE_MARKS = setOf("đã gửi", "da gui", "đã nhận", "thành công", "thanh cong")

    /** Trạng thái hiện cho người dùng / ghi ra Excel: Đã gửi / Đang gửi / Chưa xác nhận / Chưa gửi. */
    fun label(s: String) = when (s) {
        in SUCCESS -> DONE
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
    val phone: String,
    val name: String,
    val case: String,
    val due: String,
    val amount: String,
    val days: String,
    val email: String,
    val fields: Map<String, String>,
    val message: String,
    val template: String,
    val selected: Boolean = true,
    val status: String = Status.WAITING,
    val detail: String = "",
    val rendered: String = "",
    val error: String = "",
) {
    /** Giá trị biến {name}; null nếu file không có cột tương ứng. */
    fun value(name: String): String? = fields[Tpl.fieldFor(name) ?: Tpl.norm(name)]
        ?: if (Tpl.fieldFor(name) == "lh") Tpl.DEFAULT_CONTACT_PHONE else null
}

object AppState {
    private lateinit var ctx: Context

    val rows = MutableStateFlow<List<Customer>>(emptyList())
    val chips = MutableStateFlow(Tpl.DEFAULT_CHIPS)
    val fileName = MutableStateFlow("")
    val templates = MutableStateFlow<List<Template>>(emptyList())
    /** Tab mẫu đang mở ("normal" / "strict"): random chỉ lấy mẫu trong tab này, thêm mẫu thì vào nhóm này. */
    val currentGroup = MutableStateFlow(Tpl.DEFAULT_GROUP)
    /** Gửi không dấu (mặc định bật). Tắt -> gửi có dấu, tin dài tự chia nhiều SMS. */
    val noAccent = MutableStateFlow(true)
    val sending = MutableStateFlow(false)
    val progress = MutableStateFlow(0 to 0)            // (đã xử lý, tổng)
    val finishedSummary = MutableStateFlow<String?>(null)

    private val prefs by lazy { ctx.getSharedPreferences("settings", Context.MODE_PRIVATE) }
    private val templatesFile by lazy { File(ctx.filesDir, "sms_templates.json") }
    private val historyFile by lazy { File(ctx.filesDir, "history.jsonl") }
    private val sessionFile by lazy { File(ctx.filesDir, "session.json") }

    fun init(context: Context) {
        if (::ctx.isInitialized) return
        ctx = context.applicationContext
        noAccent.value = prefs.getBoolean("no_accent", true)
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
        get() = prefs.getInt("delay", 30)
        set(v) = prefs.edit().putInt("delay", v).apply()

    /** Subscription id của SIM dùng để gửi; -1 = SIM mặc định. */
    var simSubscriptionId: Int
        get() = prefs.getInt("sim", -1)
        set(v) = prefs.edit().putInt("sim", v).apply()

    fun setNoAccent(value: Boolean) {
        noAccent.value = value
        prefs.edit().putBoolean("no_accent", value).apply()
        rows.update { it.map(::check) }   // áp cho tất cả các dòng
    }

    // ---------------- Excel ----------------

    data class ImportResult(val count: Int, val auto: Int, val empty: Int, val invalid: Int)

    /** Đọc bảng từ Excel. Ô Nội dung trống -> tự gán mẫu theo số ngày quá hạn; ô ghi đúng tên mẫu -> dùng mẫu đó. */
    fun importTable(name: String, table: List<List<String>>): ImportResult {
        if (table.isEmpty()) throw IllegalArgumentException("File Excel không có dữ liệu.")
        val originals = table[0].map { it.trim() }
        val headers = originals.map { Tpl.norm(it) }
        fun find(field: String) = headers.indexOfFirst { it.isNotEmpty() && it in Tpl.FIELD_ALIASES.getValue(field) }.takeIf { it >= 0 }

        val canon = linkedMapOf<String, Int>()
        for (f in listOf("sdt", "hoten", "mahd", "han", "sotien", "songay", "email", "tongduno", "makh", "lh")) find(f)?.let { canon[f] = it }
        val msgCol = find("noidung")
        val statusCol = headers.indexOfFirst { it == "trạng thái" || it == "trang thai" }.takeIf { it >= 0 }
        val missing = listOfNotNull(
            "Số điện thoại".takeIf { "sdt" !in canon },
            "Họ và tên".takeIf { "hoten" !in canon },
            "Mã hợp đồng".takeIf { "mahd" !in canon },
        )
        if (missing.isNotEmpty()) throw IllegalArgumentException("Thiếu cột bắt buộc: " + missing.joinToString(", ") +
            "\n\nMẫu chuẩn: " + Tpl.STANDARD_HEADERS.joinToString(" | "))

        val skip = canon.values.toMutableSet()
        msgCol?.let { skip.add(it) }
        headers.forEachIndexed { i, h -> if (h in Tpl.IGNORED_COLUMNS) skip.add(i) }
        val newChips = Tpl.PLACEHOLDER_LABELS.filterKeys { it in canon || it == "lh" || (it == "han" && "songay" in canon) }.toList() +
            originals.indices.filter { headers[it].isNotEmpty() && it !in skip }.map { originals[it] to originals[it] }

        val tpls = templates.value
        val result = ArrayList<Customer>()
        for ((r, values) in table.withIndex()) {
            if (r == 0 || values.all { it.isBlank() }) continue
            fun cell(i: Int?) = if (i == null) "" else values.getOrElse(i) { "" }.trim()
            val fields = HashMap<String, String>()
            headers.forEachIndexed { i, h -> if (h.isNotEmpty() && i !in skip) fields[h] = cell(i) }
            for ((k, i) in canon) fields[k] = cell(i)
            if (listOf("hoten", "mahd", "sdt").all { fields[it].isNullOrBlank() }) continue
            if (fields["lh"].isNullOrEmpty()) fields["lh"] = Tpl.DEFAULT_CONTACT_PHONE
            if ("han" !in canon && "songay" in canon) fields["han"] = Tpl.deriveDue(fields["songay"])
            fields["sotien"]?.let { fields["sotien"] = Tpl.formatMoney(it) }
            fields["tongduno"]?.let { fields["tongduno"] = Tpl.formatMoney(it) }
            if ("sotien" in fields && fields["sotien"].isNullOrEmpty()) fields["sotien"] = "0"
            var phone = fields["sdt"].orEmpty()
            if (phone.length == 9 && phone.all { it.isDigit() }) phone = "0$phone"   // Excel bỏ mất số 0 đầu
            fields["sdt"] = phone

            var message = cell(msgCol)
            var template = ""
            val tpl = if (message.isNotEmpty()) Tpl.findTemplate(tpls, message)
            else Tpl.autoTemplate(tpls, Tpl.daysOverdue(fields["songay"], fields["han"]))
            if (tpl != null) {
                template = tpl.name + if (message.isEmpty()) " (tự động)" else ""
                message = tpl.text
            } else if (message.isNotEmpty()) {
                template = "Excel"
            }
            val done = Status.isDoneMark(cell(statusCol))   // file kết quả lần trước: đã gửi thì không gửi lại
            val unsure = Status.isUnconfirmedMark(cell(statusCol))   // có thể khách đã nhận: bỏ tích, kiểm tra trước
            result += check(Customer(
                id = r + 1, phone = phone, name = fields["hoten"].orEmpty(), case = fields["mahd"].orEmpty(),
                due = fields["han"].orEmpty(), amount = fields["sotien"].orEmpty(), days = fields["songay"].orEmpty(),
                email = fields["email"].orEmpty(), fields = fields, message = message, template = template,
                selected = !done && !unsure,
                status = if (done) Status.SENT else if (unsure) Status.UNCONFIRMED else Status.WAITING,
                detail = if (done) "Đã gửi (theo file Excel)" else if (unsure) "Theo file Excel: kiểm tra app Tin nhắn trước khi gửi lại" else "",
            ))
        }
        synchronized(this) {   // không để danh sách cũ (đang đọc ở luồng nền) đè lên file vừa nhập
            chips.value = newChips
            rows.value = result
            fileName.value = name
        }
        return ImportResult(result.size, result.count { it.template.endsWith("(tự động)") },
            result.count { it.message.isEmpty() }, result.count { it.error.isNotEmpty() })
    }

    fun render(c: Customer, text: String = c.message): String = Tpl.renderMessage(text, c::value, noAccent = noAccent.value)

    /** Tính lại nội dung gửi + lỗi của 1 dòng. */
    fun check(c: Customer): Customer {
        val rendered = render(c)
        val problems = ArrayList<String>()
        val digits = c.phone.count { it.isDigit() }
        if (c.phone.isEmpty()) problems += "Thiếu SĐT" else if (digits < 9 || digits > 15) problems += "SĐT sai định dạng"
        if (c.name.isEmpty()) problems += "Thiếu tên"
        if (c.case.isEmpty()) problems += "Thiếu mã HĐ"
        if (rendered.isEmpty()) problems += "Chưa có nội dung (gán mẫu)"
        val missing = Tpl.unresolved(c.message, c::value)
        if (missing.isNotEmpty()) problems += "Không có cột: " + missing.joinToString(", ")
        val empty = Tpl.missingValues(c.message, c::value).filterNot { it in missing }
        if (empty.isNotEmpty()) problems += "Thiếu dữ liệu: " + empty.joinToString(", ")
        // Tin dài không còn bị chặn: SendService tự chia thành nhiều SMS (sendMultipartTextMessage)
        return c.copy(rendered = rendered, error = problems.joinToString("; "))
    }

    fun update(id: Int, f: (Customer) -> Customer) = rows.update { list -> list.map { if (it.id == id) f(it) else it } }

    fun setMessage(ids: Collection<Int>, text: String, template: String) {
        val set = ids.toSet()
        rows.update { list -> list.map { if (it.id in set) check(it.copy(message = text, template = template)) else it } }
    }

    fun randomTemplates(ids: Collection<Int>, choices: List<Template>) {
        val set = ids.toSet()
        rows.update { list -> list.map { if (it.id in set) choices.random().let { t -> check(it.copy(message = t.text, template = t.name)) } else it } }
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

    // ---------------- Mẫu tin ----------------

    private fun loadTemplates(): List<Template> = try {
        val arr = JSONArray(templatesFile.readText())
        val objs = (0 until arr.length()).mapNotNull { arr.optJSONObject(it) }
        val items = objs.filter { it.has("name") && it.has("text") }
            .map { Template(it.getString("name"), it.getString("text"), Tpl.groupOf(it.optString("group", ""))) }
        // Đã lưu bằng bản cho sửa/xóa cả mẫu có sẵn: file là danh sách đầy đủ, không tự thêm lại mẫu mặc định đã xóa
        if (prefs.getBoolean(TEMPLATES_FULL, false)) items else Tpl.mergeLoaded(items, objs.any { it.has("group") })
    } catch (e: Exception) {
        Tpl.DEFAULT_TEMPLATES
    }

    /** Thêm mẫu (index = null) hoặc sửa thẳng mẫu thứ index (kể cả mẫu có sẵn). false nếu trùng tên với mẫu khác (không lưu). */
    fun putTemplate(index: Int?, t: Template): Boolean {
        val list = templates.value.toMutableList()
        val i = index?.takeIf { it in list.indices }
        if (list.withIndex().any { (j, x) -> j != i && Tpl.norm(x.name) == Tpl.norm(t.name) }) return false
        val old = i?.let { list[it] }
        if (i == null) list.add(t.copy(builtin = false)) else list[i] = t.copy(builtin = false)
        saveTemplates(list)
        // Sửa mẫu cũ -> các khách đang dùng mẫu đó cũng đổi theo nội dung mới (dòng đã sửa riêng thì giữ nguyên)
        if (old != null) {
            val auto = " (tự động)"
            rows.update { rs -> rs.map { c ->
                val base = c.template.removeSuffix(auto)
                if (Tpl.norm(base) == Tpl.norm(old.name) && c.message == old.text)
                    check(c.copy(message = t.text, template = t.name + if (c.template.endsWith(auto)) auto else ""))
                else c
            } }
        }
        return true
    }

    private const val TEMPLATES_FULL = "templates_full"

    /** Lưu toàn bộ danh sách mẫu (cả mẫu có sẵn đã sửa); mẫu đã xóa không tự hiện lại. */
    fun saveTemplates(list: List<Template>) {
        templates.value = list
        val arr = JSONArray()
        list.forEach { arr.put(JSONObject().put("name", it.name).put("text", it.text).put("group", it.group)) }
        val tmp = File(templatesFile.path + ".tmp")
        tmp.writeText(arr.toString(2))
        tmp.renameTo(templatesFile)
        prefs.edit().putBoolean(TEMPLATES_FULL, true).apply()
    }

    // ---------------- Theo dõi tin đang gửi ----------------

    private val seq = AtomicLong(System.currentTimeMillis() % 1_000_000)
    fun nextSeq() = seq.incrementAndGet()

    private class Track(val seq: Long, val parts: Int) {
        var sent = 0; var failed = 0; var error = ""; var delivered = 0; var undelivered = 0
    }
    private val tracks = ConcurrentHashMap<Int, Track>()

    /** Còn tin chưa có kết quả gửi (đã gửi / thất bại). */
    fun hasPendingSent() = tracks.values.any { it.sent + it.failed < it.parts }

    /** Gửi thất bại ngay khi gọi SmsManager: bỏ theo dõi để không chờ / không đổi thành "Chưa xác nhận". */
    fun untrack(id: Int) { tracks.remove(id) }

    fun track(id: Int, seq: Long, parts: Int) {
        tracks[id] = Track(seq, parts)
        // Đã giao cho SmsManager -> bỏ tích để bấm Gửi lần nữa không gửi trùng (gửi lỗi sẽ tích lại)
        update(id) { it.copy(status = Status.SENDING, detail = "", selected = false) }
    }

    fun onSent(id: Int, seq: Long, ok: Boolean, error: String) {
        val t = tracks[id]?.takeIf { it.seq == seq } ?: return
        val done = synchronized(t) {
            if (ok) t.sent++ else { t.failed++; t.error = error }
            t.sent + t.failed == t.parts
        }
        if (!done) return
        val status = if (t.failed == 0) Status.SENT else Status.FAILED
        update(id) { it.copy(status = status, detail = if (t.failed == 0) "${t.parts} tin" else t.error,
                             selected = t.failed > 0) }
        rows.value.firstOrNull { it.id == id }?.let { log(it, status, if (t.failed == 0) "" else t.error) }
        if (t.failed > 0) tracks.remove(id)
    }

    fun onDelivered(id: Int, seq: Long, ok: Boolean) {
        val t = tracks[id]?.takeIf { it.seq == seq } ?: return
        val done = synchronized(t) {
            if (ok) t.delivered++ else t.undelivered++
            t.delivered + t.undelivered == t.parts
        }
        if (!done) return
        tracks.remove(id)
        val status = if (t.undelivered == 0) Status.DELIVERED else Status.NOT_DELIVERED
        update(id) { it.copy(status = status, detail = if (status == Status.NOT_DELIVERED) "Nhà mạng báo tin không tới máy khách" else it.detail) }
        rows.value.firstOrNull { it.id == id }?.let { log(it, status, "") }
    }

    /** Hết thời gian chờ mà điện thoại chưa báo kết quả gửi. */
    fun markUnconfirmed() {
        for ((id, t) in tracks) {
            if (t.sent + t.failed < t.parts) {
                tracks.remove(id)
                update(id) { it.copy(status = Status.UNCONFIRMED, detail = "Kiểm tra trong app Tin nhắn trước khi gửi lại") }
                rows.value.firstOrNull { it.id == id }?.let { log(it, Status.UNCONFIRMED, "") }
            }
        }
    }

    // ---------------- Lịch sử ----------------

    private val TS = DateTimeFormatter.ofPattern("dd/MM/yyyy HH:mm:ss")

    @Synchronized
    fun log(c: Customer, status: String, details: String) {
        runCatching {
            historyFile.appendText(JSONObject()
                .put("time", LocalDateTime.now().format(TS)).put("phone", c.phone).put("name", c.name)
                .put("case", c.case).put("message", c.rendered).put("status", status).put("details", details)
                .toString() + "\n")
        }
    }

    fun history(limit: Int = 300): List<JSONObject> = runCatching {
        historyFile.readLines().takeLast(limit).reversed().mapNotNull { runCatching { JSONObject(it) }.getOrNull() }
    }.getOrDefault(emptyList())
}
