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

    // Nhãn hiện cho người dùng / ghi ra Excel. "Đã gửi đi" = SIM đã gửi, nhà mạng CHƯA báo tới máy khách
    // (khách có thể chưa nhận); chỉ "Đã tới máy" mới chắc chắn khách đã nhận.
    const val L_SENT = "Đã gửi đi"
    const val L_DELIVERED = "Đã tới máy"
    const val L_NOT_DELIVERED = "Không tới máy"
    const val L_FAILED = "Gửi lỗi"
    const val NOT_DONE = "Chưa gửi"
    private val SENT_MARKS = setOf("đã gửi", "da gui", "đã gửi đi", "da gui di", "thành công", "thanh cong")
    private val DELIVERED_MARKS = setOf("đã nhận", "da nhan", "đã tới máy", "da toi may")

    fun label(s: String) = when (s) {
        SENT -> L_SENT
        DELIVERED -> L_DELIVERED
        NOT_DELIVERED -> L_NOT_DELIVERED
        FAILED -> L_FAILED
        SENDING -> SENDING
        UNCONFIRMED -> UNCONFIRMED
        else -> NOT_DONE
    }

    fun isDoneMark(s: String) = Tpl.norm(s).let { it in SENT_MARKS || it in DELIVERED_MARKS }
    fun isDeliveredMark(s: String) = Tpl.norm(s) in DELIVERED_MARKS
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
    /** Lần gửi gần nhất: mã lần gửi, số phần SMS, số phần nhà mạng đã báo tới máy khách. Lưu trong session.json
     *  để báo nhận về trễ (app đã bị Android tắt) vẫn cập nhật được đúng dòng. */
    val seq: Long = 0,
    val parts: Int = 0,
    val delivered: Int = 0,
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
    val nextInSec = MutableStateFlow(0)                // đếm ngược tới tin kế tiếp (giây); 0 = không chờ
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

    /** Chờ đọc xong session.json (báo nhận về lúc app vừa được mở lại để nhận nó). */
    suspend fun awaitLoaded(maxMs: Long = 10_000) {
        var waited = 0L
        while (!loaded && waited < maxMs) { delay(50); waited += 50 }
    }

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
        get() = prefs.getInt("delay", 5)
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
                status = if (done) (if (Status.isDeliveredMark(cell(statusCol))) Status.DELIVERED else Status.SENT)
                         else if (unsure) Status.UNCONFIRMED else Status.WAITING,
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

    /** Chỉ mẫu người dùng tự tạo; mẫu có sẵn của bản cũ lưu trong file bị bỏ. Chưa có file / file hỏng -> danh sách trống. */
    private fun loadTemplates(): List<Template> = try {
        val arr = JSONArray(templatesFile.readText())
        val items = (0 until arr.length()).mapNotNull { arr.optJSONObject(it) }.filter { it.has("name") && it.has("text") }
            .map { Template(it.getString("name"), it.getString("text"), Tpl.groupOf(it.optString("group", "")), it.optBoolean("builtin")) }
        Tpl.userTemplates(items).also { user ->
            // File của bản cũ còn mẫu có sẵn -> ghi lại chỉ còn mẫu người dùng (mẫu cũ không quay lại)
            if (user.size != arr.length()) runCatching { saveTemplates(user) }
        }
    } catch (e: Exception) {
        emptyList()
    }

    /** Tên tự đặt khi để trống ô Tên mẫu mới: "<nhóm> 1", "<nhóm> 2"... không trùng mẫu nào. */
    fun autoTemplateName(group: String): String {
        val base = Tpl.GROUPS[group] ?: "Mẫu"
        val used = templates.value.map { Tpl.norm(it.name) }.toSet()
        var n = 1
        while (Tpl.norm("$base $n") in used || Tpl.isRetiredBuiltin("$base $n")) n++
        return "$base $n"
    }

    /** Thêm mẫu (index = null) hoặc sửa thẳng mẫu thứ index. false nếu trùng tên với mẫu khác (không lưu). */
    fun putTemplate(index: Int?, t: Template): Boolean {
        val list = templates.value.toMutableList()
        val i = index?.takeIf { it in list.indices }
        if (Tpl.isRetiredBuiltin(t.name)) return false   // tên mẫu có sẵn của bản cũ: lúc đọc file sẽ bị bỏ -> không cho đặt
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

    /** Cờ của bản cũ (file mẫu là danh sách đầy đủ gồm cả mẫu có sẵn); không còn dùng, xóa khi lưu. */
    private const val LEGACY_TEMPLATES_FULL = "templates_full"

    /** Lưu toàn bộ danh sách mẫu người dùng (không có mẫu có sẵn). */
    fun saveTemplates(list: List<Template>) {
        templates.value = list
        val arr = JSONArray()
        list.forEach { arr.put(JSONObject().put("name", it.name).put("text", it.text).put("group", it.group)) }
        val tmp = File(templatesFile.path + ".tmp")
        tmp.writeText(arr.toString(2))
        tmp.renameTo(templatesFile)
        prefs.edit().remove(LEGACY_TEMPLATES_FULL).apply()
    }

    // ---------------- Theo dõi tin đang gửi ----------------

    private val seq = AtomicLong(System.currentTimeMillis() % 1_000_000)
    fun nextSeq() = seq.incrementAndGet()

    private class Track(val seq: Long, val parts: Int) {
        var sent = 0; var failed = 0; var error = ""
    }
    private val tracks = ConcurrentHashMap<Int, Track>()

    /** Còn tin chưa có kết quả gửi (đã gửi / thất bại). */
    fun hasPendingSent() = tracks.values.any { it.sent + it.failed < it.parts }

    /** Gửi thất bại ngay khi gọi SmsManager: bỏ theo dõi để không chờ / không đổi thành "Chưa xác nhận". */
    fun untrack(id: Int) { tracks.remove(id) }

    fun track(id: Int, seq: Long, parts: Int) {
        tracks[id] = Track(seq, parts)
        // Đã giao cho SmsManager -> bỏ tích để bấm Gửi lần nữa không gửi trùng (gửi lỗi sẽ tích lại)
        update(id) { it.copy(status = Status.SENDING, detail = "", selected = false, seq = seq, parts = parts, delivered = 0) }
    }

    fun onSent(id: Int, seq: Long, ok: Boolean, error: String) {
        val t = tracks[id]?.takeIf { it.seq == seq } ?: return
        val done = synchronized(t) {
            if (ok) t.sent++ else { t.failed++; t.error = error }
            t.sent + t.failed == t.parts
        }
        if (!done) return
        tracks.remove(id)   // báo tới máy khách (có thể về rất trễ) đọc theo dòng trong danh sách, không cần Track
        var changed: Customer? = null
        rows.update { list -> changed = null; list.map { c ->
            if (c.id != id || c.seq != seq) c
            else if (t.failed > 0) c.copy(status = Status.FAILED, detail = t.error, selected = true).also { changed = it }
            // Báo tới máy về trước báo đã gửi (hiếm): giữ "Đã tới máy"
            else if (c.status == Status.DELIVERED || c.status == Status.NOT_DELIVERED) c
            else c.copy(status = Status.SENT, detail = "${t.parts} tin · chờ nhà mạng báo tới máy khách").also { changed = it }
        } }
        changed?.let { log(it, it.status, if (t.failed == 0) "" else t.error) }
    }

    /**
     * Nhà mạng báo 1 phần tin đã tới / không tới máy khách. Tin nhiều phần: chỉ cần 1 phần không tới là báo
     * "Không tới máy" ngay (không chờ đủ báo cáo các phần còn lại - nhiều khi nhà mạng không bao giờ gửi về).
     */
    fun onDelivered(id: Int, seq: Long, ok: Boolean) {
        var changed: Customer? = null
        rows.update { list -> changed = null; list.map { c ->   // lambda có thể chạy lại khi tranh chấp: tính lại từ đầu
            if (c.id != id || c.seq != seq || c.status == Status.NOT_DELIVERED || c.status == Status.FAILED) c
            else if (!ok) c.copy(status = Status.NOT_DELIVERED,
                detail = "Nhà mạng báo tin không tới máy khách" + if (c.parts > 1) " (ít nhất 1 trong ${c.parts} phần)" else "")
                .also { changed = it }
            else {
                val d = c.delivered + 1
                if (d >= c.parts.coerceAtLeast(1) && c.status != Status.DELIVERED)
                    c.copy(delivered = d, status = Status.DELIVERED, detail = "${c.parts} tin · đã tới máy khách").also { changed = it }
                else c.copy(delivered = d)
            }
        } }
        changed?.let { log(it, it.status, "") }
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

    /** Ghi 1 dòng lịch sử. seq = mã lần gửi (0 = không gắn với lần gửi nào): các dòng cùng lần gửi gộp lại khi xem. */
    @Synchronized
    fun log(c: Customer, status: String, details: String, seq: Long = c.seq) {
        runCatching {
            historyFile.appendText(historyLine(LocalDateTime.now().format(TS), c, status, details, seq) + "\n")
        }
    }

    internal fun historyLine(time: String, c: Customer, status: String, details: String, seq: Long): String = JSONObject()
        .put("time", time).put("phone", c.phone).put("name", c.name).put("case", c.case).put("message", c.rendered)
        .put("status", status).put("details", details).put("row", c.id).put("seq", seq).toString()

    fun history(limit: Int = 300): List<JSONObject> = runCatching { mergeHistory(historyFile.readLines(), limit) }
        .getOrDefault(emptyList())

    /**
     * Mỗi tin 1 dòng (mới nhất trước): "đã gửi đi" rồi "đã tới máy" / "không tới máy" của cùng 1 lần gửi gộp thành 1,
     * giữ giờ gửi và trạng thái sau cùng. Dòng của bản cũ (chưa có seq) giữ nguyên.
     */
    internal fun mergeHistory(lines: List<String>, limit: Int): List<JSONObject> {
        val out = ArrayList<JSONObject>()
        val bySend = HashMap<String, JSONObject>()
        for (line in lines.takeLast(limit * 3)) {
            val o = runCatching { JSONObject(line) }.getOrNull() ?: continue
            val seq = o.optLong("seq", 0)
            if (seq > 0) {
                val key = "${o.optInt("row")}:$seq"
                val first = bySend[key]
                if (first != null) {
                    first.put("status", o.optString("status")).put("details", o.optString("details"))
                    continue
                }
                bySend[key] = o
            }
            out += o
        }
        return out.takeLast(limit).reversed()
    }
}
