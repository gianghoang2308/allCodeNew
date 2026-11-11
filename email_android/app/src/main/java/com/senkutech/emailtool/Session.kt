package com.senkutech.emailtool

import org.json.JSONArray
import org.json.JSONObject

/**
 * Lưu / đọc danh sách khách đang làm việc (file Excel đã nhập + mẫu đã gán, tích chọn, trạng thái).
 * Android có thể tắt app chạy nền bất cứ lúc nào (vd: mở Zalo) -> mở lại vẫn còn danh sách.
 * Chỉ bị thay khi nhập file Excel mới.
 */
object Session {
    data class Data(val fileName: String, val chips: List<Pair<String, String>>, val rows: List<Customer>)

    fun encode(d: Data): String {
        val chips = JSONArray()
        d.chips.forEach { chips.put(JSONArray().put(it.first).put(it.second)) }
        val sb = StringBuilder("{\"v\":1,\"file\":").append(JSONObject.quote(d.fileName))
            .append(",\"chips\":").append(chips.toString()).append(",\"rows\":[")
        d.rows.forEachIndexed { i, c ->
            if (i > 0) sb.append(',')
            sb.append(rowJson(c))
        }
        return sb.append("]}").toString()
    }

    private fun rowJson(c: Customer): String = JSONObject()
            .put("id", c.id).put("email", c.email).put("name", c.name).put("case", c.case).put("due", c.due)
            .put("amount", c.amount).put("days", c.days).put("phone", c.phone).put("fields", JSONObject(c.fields))
            .put("tpl", c.tpl?.let {
                JSONObject().put("name", it.name).put("subject", it.subject).put("text", it.text)
                    .put("html", it.html).put("group", it.group).put("builtin", it.builtin)
            })
            .put("template", c.template).put("selected", c.selected).put("status", c.status).put("detail", c.detail).toString()

    /** null nếu không đọc được. Dòng đang "Đang gửi" lúc app bị tắt -> "Chưa xác nhận" (có thể khách đã nhận). */
    fun decode(text: String): Data? = runCatching {
        val o = JSONObject(text)
        val chipsArr = o.getJSONArray("chips")
        val chips = (0 until chipsArr.length()).map { chipsArr.getJSONArray(it).let { p -> p.getString(0) to p.getString(1) } }
        val arr = o.getJSONArray("rows")
        val rows = (0 until arr.length()).map { i ->
            val r = arr.getJSONObject(i)
            val f = r.getJSONObject("fields")
            val fields = f.keys().asSequence().associateWith { f.getString(it) }
            val tpl = r.optJSONObject("tpl")?.let {
                EmailTemplate(it.getString("name"), it.getString("subject"), it.getString("text"), it.optBoolean("html"),
                    Tpl.groupOf(it.optString("group")), it.optBoolean("builtin"))
            }
            val interrupted = r.getString("status") == Status.SENDING
            AppState.check(Customer(
                id = r.getInt("id"), email = r.getString("email"), name = r.getString("name"), case = r.getString("case"),
                due = r.getString("due"), amount = r.getString("amount"), days = r.getString("days"),
                phone = r.getString("phone"), fields = fields, tpl = tpl, template = r.getString("template"),
                selected = r.getBoolean("selected") && !interrupted,
                status = if (interrupted) Status.UNCONFIRMED else r.getString("status"),
                detail = if (interrupted) "App bị tắt lúc đang gửi: xem mục Đã gửi trong Gmail trước khi gửi lại"
                         else r.getString("detail"),
            ))
        }
        Data(o.getString("file"), chips, rows)
    }.getOrNull()
}
