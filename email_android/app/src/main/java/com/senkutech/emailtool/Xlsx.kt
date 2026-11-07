package com.senkutech.emailtool

import org.xmlpull.v1.XmlPullParserFactory
import org.xmlpull.v1.XmlPullParser
import java.io.ByteArrayInputStream
import java.io.InputStream
import java.io.OutputStream
import java.math.BigDecimal
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.zip.ZipEntry
import java.util.zip.ZipInputStream
import java.util.zip.ZipOutputStream

/**
 * Đọc/ghi .xlsx tối giản (không cần Apache POI): chỉ sheet đầu tiên, giá trị ô đã định dạng
 * giống format_cell() bản PC: ngày -> dd/MM/yyyy, 12.0 -> "12".
 */
object Xlsx {
    private val DMY = DateTimeFormatter.ofPattern("dd/MM/yyyy")
    private val BUILTIN_DATE_FORMATS = (14..22).toSet() + (27..36) + (45..47) + (50..58)

    /** Các dòng của sheet đầu, mỗi dòng là danh sách ô (chuỗi đã định dạng). */
    fun read(input: InputStream): List<List<String>> {
        val files = HashMap<String, ByteArray>()
        ZipInputStream(input).use { zip ->
            while (true) {
                val e = zip.nextEntry ?: break
                val name = e.name.trimStart('/')
                if (name.endsWith(".xml") || name.endsWith(".rels")) files[name] = zip.readBytes()
            }
        }
        if ("xl/workbook.xml" !in files) throw IllegalArgumentException("File không phải Excel .xlsx")

        // workbook: sheet đầu + chế độ ngày 1904
        var firstRid: String? = null
        var date1904 = false
        parse(files["xl/workbook.xml"]!!) { p ->
            if (p.name == "sheet" && firstRid == null) firstRid = p.getAttributeValue(null, "r:id")
            if (p.name == "workbookPr") date1904 = p.getAttributeValue(null, "date1904").let { it == "1" || it == "true" }
        }
        var sheetPath = "xl/worksheets/sheet1.xml"
        files["xl/_rels/workbook.xml.rels"]?.let { rels ->
            parse(rels) { p ->
                if (p.name == "Relationship" && p.getAttributeValue(null, "Id") == firstRid) {
                    val t = p.getAttributeValue(null, "Target")
                    sheetPath = if (t.startsWith("/")) t.trimStart('/') else "xl/" + t.removePrefix("./")
                }
            }
        }

        val shared = files["xl/sharedStrings.xml"]?.let { readSharedStrings(it) } ?: emptyList()
        val dateStyles = files["xl/styles.xml"]?.let { readDateStyles(it) } ?: emptySet()
        val sheet = files[sheetPath] ?: throw IllegalArgumentException("Không tìm thấy sheet trong file")
        return readSheet(sheet, shared, dateStyles, date1904)
    }

    private fun newParser(): XmlPullParser = XmlPullParserFactory.newInstance().newPullParser()

    private inline fun parse(bytes: ByteArray, onStart: (XmlPullParser) -> Unit) {
        val p = newParser()
        p.setInput(ByteArrayInputStream(bytes), "UTF-8")
        while (p.next() != XmlPullParser.END_DOCUMENT) {
            if (p.eventType == XmlPullParser.START_TAG) onStart(p)
        }
    }

    private fun readSharedStrings(bytes: ByteArray): List<String> {
        val out = ArrayList<String>()
        val p = newParser()
        p.setInput(ByteArrayInputStream(bytes), "UTF-8")
        val sb = StringBuilder()
        var inPhonetic = false
        while (p.next() != XmlPullParser.END_DOCUMENT) {
            when (p.eventType) {
                XmlPullParser.START_TAG -> when (p.name) {
                    "si" -> sb.setLength(0)
                    "rPh" -> inPhonetic = true
                    "t" -> if (!inPhonetic) sb.append(p.nextText())
                }
                XmlPullParser.END_TAG -> when (p.name) {
                    "si" -> out.add(sb.toString())
                    "rPh" -> inPhonetic = false
                }
            }
        }
        return out
    }

    /** Chỉ số style (s="…") có định dạng ngày. */
    private fun readDateStyles(bytes: ByteArray): Set<Int> {
        val customDate = HashSet<Int>()
        val xfFormats = ArrayList<Int>()
        var inCellXfs = false
        val p = newParser()
        p.setInput(ByteArrayInputStream(bytes), "UTF-8")
        while (p.next() != XmlPullParser.END_DOCUMENT) {
            if (p.eventType == XmlPullParser.START_TAG) {
                when (p.name) {
                    "numFmt" -> {
                        val id = p.getAttributeValue(null, "numFmtId")?.toIntOrNull()
                        val code = p.getAttributeValue(null, "formatCode") ?: ""
                        if (id != null && isDateFormat(code)) customDate.add(id)
                    }
                    "cellXfs" -> inCellXfs = true
                    "xf" -> if (inCellXfs) xfFormats.add(p.getAttributeValue(null, "numFmtId")?.toIntOrNull() ?: 0)
                }
            } else if (p.eventType == XmlPullParser.END_TAG && p.name == "cellXfs") {
                inCellXfs = false
            }
        }
        return xfFormats.withIndex().filter { (_, f) -> f in BUILTIN_DATE_FORMATS || f in customDate }.map { it.index }.toSet()
    }

    private fun isDateFormat(code: String): Boolean {
        val stripped = code.replace(Regex("\"[^\"]*\"|\\[[^]]*]|\\\\."), "").lowercase()
        return stripped.any { it == 'd' || it == 'm' || it == 'y' } && !stripped.contains("0")
    }

    private fun colIndex(ref: String?): Int? {
        if (ref == null) return null
        var n = 0
        for (c in ref) {
            if (!c.isLetter()) break
            n = n * 26 + (c.uppercaseChar() - 'A' + 1)
        }
        return if (n == 0) null else n - 1
    }

    private fun readSheet(bytes: ByteArray, shared: List<String>, dateStyles: Set<Int>, date1904: Boolean): List<List<String>> {
        val rows = ArrayList<List<String>>()
        val p = newParser()
        p.setInput(ByteArrayInputStream(bytes), "UTF-8")
        var row: MutableList<String>? = null
        var col = 0
        var type: String? = null
        var style = 0
        var value: String? = null
        var inline = StringBuilder()
        while (p.next() != XmlPullParser.END_DOCUMENT) {
            when (p.eventType) {
                XmlPullParser.START_TAG -> when (p.name) {
                    "row" -> { row = ArrayList(); col = 0 }
                    "c" -> {
                        col = colIndex(p.getAttributeValue(null, "r")) ?: (row?.size ?: 0)
                        type = p.getAttributeValue(null, "t")
                        style = p.getAttributeValue(null, "s")?.toIntOrNull() ?: 0
                        value = null
                        inline = StringBuilder()
                    }
                    "v" -> value = p.nextText()
                    "t" -> if (type == "inlineStr") inline.append(p.nextText())
                }
                XmlPullParser.END_TAG -> when (p.name) {
                    "c" -> {
                        val r = row ?: continue
                        val text = when (type) {
                            "s" -> value?.toIntOrNull()?.let { shared.getOrNull(it) } ?: ""
                            "inlineStr" -> inline.toString()
                            "str", "e" -> value ?: ""
                            "b" -> if (value == "1") "TRUE" else "FALSE"
                            else -> formatNumber(value, style in dateStyles, date1904)
                        }
                        while (r.size < col) r.add("")
                        if (r.size == col) r.add(text.trim()) else r[col] = text.trim()
                    }
                    "row" -> { row?.let { rows.add(it) }; row = null }
                }
            }
        }
        return rows
    }

    private fun formatNumber(raw: String?, isDate: Boolean, date1904: Boolean): String {
        if (raw.isNullOrBlank()) return ""
        val d = raw.toDoubleOrNull() ?: return raw
        if (isDate) {
            val base = if (date1904) LocalDate.of(1904, 1, 1) else LocalDate.of(1899, 12, 30)
            return base.plusDays(kotlin.math.floor(d).toLong()).format(DMY)
        }
        if (d % 1.0 == 0.0 && kotlin.math.abs(d) < 1e15) return d.toLong().toString()
        return BigDecimal(raw).stripTrailingZeros().toPlainString()
    }

    // ---------------- Ghi file ----------------

    /** Ghi 1 sheet: dòng đầu in đậm, mọi ô dạng chữ (giữ số 0 đầu của SĐT). */
    fun write(out: OutputStream, header: List<String>, rows: List<List<String>>) {
        fun esc(s: String) = buildString {
            for (c in s) when (c) {
                '&' -> append("&amp;"); '<' -> append("&lt;"); '>' -> append("&gt;"); '"' -> append("&quot;")
                else -> if (c >= ' ' || c == '\n' || c == '\t') append(c)
            }
        }
        fun colName(i: Int): String {
            var n = i + 1
            val sb = StringBuilder()
            while (n > 0) { val m = (n - 1) % 26; sb.insert(0, 'A' + m); n = (n - 1) / 26 }
            return sb.toString()
        }
        val all = listOf(header) + rows
        val widths = header.indices.map { c -> (all.maxOf { (it.getOrNull(c) ?: "").length } + 2).coerceIn(6, 50) }
        val sheet = buildString {
            append("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>""")
            append("""<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><cols>""")
            widths.forEachIndexed { i, w -> append("""<col min="${i + 1}" max="${i + 1}" width="$w" customWidth="1"/>""") }
            append("</cols><sheetData>")
            all.forEachIndexed { r, cells ->
                append("""<row r="${r + 1}">""")
                cells.forEachIndexed { c, v ->
                    val s = if (r == 0) """ s="1"""" else ""
                    append("""<c r="${colName(c)}${r + 1}" t="inlineStr"$s><is><t xml:space="preserve">${esc(v)}</t></is></c>""")
                }
                append("</row>")
            }
            append("</sheetData></worksheet>")
        }
        val parts = linkedMapOf(
            "[Content_Types].xml" to """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>""",
            "_rels/.rels" to """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>""",
            "xl/workbook.xml" to """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>""",
            "xl/_rels/workbook.xml.rels" to """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>""",
            "xl/styles.xml" to """<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FFD3D3D3"/></patternFill></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/><xf numFmtId="0" fontId="1" fillId="2" borderId="0" applyFont="1" applyFill="1"/></cellXfs></styleSheet>""",
            "xl/worksheets/sheet1.xml" to sheet,
        )
        ZipOutputStream(out).use { zip ->
            for ((name, xml) in parts) {
                zip.putNextEntry(ZipEntry(name))
                zip.write(xml.toByteArray(Charsets.UTF_8))
                zip.closeEntry()
            }
        }
    }
}
