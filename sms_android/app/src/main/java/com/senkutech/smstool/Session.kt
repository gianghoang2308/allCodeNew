package com.senkutech.smstool

import org.json.JSONArray
import org.json.JSONObject

/**
 * Lưu / đọc danh sách khách đang làm việc (file Excel đã nhập + sửa nội dung, tích chọn, trạng thái).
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
            .put("id", c.id).put("phone", c.phone).put("name", c.name).put("case", c.case).put("due", c.due)
            .put("amount", c.amount).put("days", c.days).put("email", c.email).put("fields", JSONObject(c.fields))
            .put("message", c.message).put("template", c.template).put("selected", c.selected)
            .put("status", c.status).put("detail", c.detail)
            .put("seq", c.seq).put("parts", c.parts).put("delivered", c.delivered).toString()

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
            val interrupted = r.getString("status") == Status.SENDING
            AppState.check(Customer(
                id = r.getInt("id"), phone = r.getString("phone"), name = r.getString("name"), case = r.getString("case"),
                due = r.getString("due"), amount = r.getString("amount"), days = r.getString("days"),
                email = r.getString("email"), fields = fields, message = r.getString("message"),
                template = r.getString("template"), selected = r.getBoolean("selected") && !interrupted,
                status = if (interrupted) Status.UNCONFIRMED else r.getString("status"),
                detail = if (interrupted) "App bị tắt lúc đang gửi: kiểm tra app Tin nhắn trước khi gửi lại"
                         else r.getString("detail"),
                seq = r.optLong("seq", 0), parts = r.optInt("parts", 0), delivered = r.optInt("delivered", 0),
            ))
        }
        Data(o.getString("file"), chips, rows)
    }.getOrNull()
}
