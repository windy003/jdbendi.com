package com.jdbendi.phone

import android.content.Context
import android.os.SystemClock
import org.json.JSONObject
import java.net.CookieHandler
import java.net.CookieManager
import java.net.CookiePolicy
import java.net.HttpURLConnection
import java.net.URL

/** 登录网站并获取 /api/stats/regions 数据，供 App 和小部件共用。 */
object StatsRepository {

    val SCOPES = listOf(
        "hangzhou" to "杭州市",
        "zhejiang" to "浙江省",
        "nationwide" to "全国",
        "global" to "全球"
    )

    private const val API_PATH = "/api/stats/regions"
    private const val PREFS_NAME = "visitor_widget"
    private const val KEY_CACHE_24H = "cache_24h"
    private const val KEY_CACHE_30D = "cache_30d"
    private const val KEY_FONT_SIZE = "widget_font_size_sp"
    private const val KEY_CHRONO_BASE = "widget_chrono_base_ms"
    const val DEFAULT_WIDGET_FONT_SIZE = 7.0f

    /** 小部件底部计时器的起点（SystemClock.elapsedRealtime 基准）。 */
    fun getWidgetChronoBase(context: Context): Long {
        return context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .getLong(KEY_CHRONO_BASE, -1L)
    }

    fun ensureWidgetChronoBase(context: Context): Long {
        val now = SystemClock.elapsedRealtime()
        val saved = getWidgetChronoBase(context)
        if (saved in 0..now) return saved
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putLong(KEY_CHRONO_BASE, now)
            .apply()
        return now
    }

    /** 刷新成功后把小部件计时器归零。 */
    fun resetWidgetChronoBase(context: Context): Long {
        val now = SystemClock.elapsedRealtime()
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putLong(KEY_CHRONO_BASE, now)
            .apply()
        return now
    }

    fun loadWidgetFontSize(context: Context): Float {
        return context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .getFloat(KEY_FONT_SIZE, DEFAULT_WIDGET_FONT_SIZE)
    }

    fun saveWidgetFontSize(context: Context, sizeSp: Float) {
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putFloat(KEY_FONT_SIZE, sizeSp)
            .apply()
    }

    private val initialized: Boolean
        get() = CookieHandler.getDefault() != null

    private fun ensureCookies() {
        if (!initialized) {
            CookieHandler.setDefault(CookieManager(null, CookiePolicy.ACCEPT_ALL))
        }
    }

    fun fetch(): Map<String, Map<String, Int?>> {
        ensureCookies()
        val apiUrl = BuildConfig.API_URL.trim().trimEnd('/')
        val statsUrl = if (apiUrl.endsWith(API_PATH)) apiUrl else apiUrl + API_PATH
        val loginUrl = statsUrl.removeSuffix(API_PATH) + "/api/login"

        login(loginUrl)
        var (code, body) = httpGet(statsUrl)
        if (code == 401) {
            login(loginUrl)
            val retry = httpGet(statsUrl)
            code = retry.first
            body = retry.second
        }
        if (code != 200) {
            val message = try {
                JSONObject(body).optString("message")
            } catch (_: Exception) {
                ""
            }
            throw RuntimeException(if (message.isNotBlank()) message else "HTTP $code")
        }
        val json = JSONObject(body)
        if (!json.optBoolean("success", false)) {
            throw RuntimeException(json.optString("message", "接口返回失败"))
        }
        val data = json.optJSONObject("data") ?: JSONObject()
        val result = HashMap<String, Map<String, Int?>>()
        for (period in listOf("24h", "30d")) {
            val periodObj = data.optJSONObject(period) ?: JSONObject()
            val map = HashMap<String, Int?>()
            for ((scope, _) in SCOPES) {
                map[scope] = if (periodObj.has(scope) && !periodObj.isNull(scope)) {
                    periodObj.optInt(scope)
                } else {
                    null
                }
            }
            result[period] = map
        }
        return result
    }

    // ---------- 小部件缓存（24 小时 + 30 天数据） ----------

    fun loadCached24h(context: Context): Map<String, Int?> = loadCached(context, KEY_CACHE_24H)

    fun loadCached30d(context: Context): Map<String, Int?> = loadCached(context, KEY_CACHE_30D)

    fun saveCached24h(context: Context, counts: Map<String, Int?>) =
        saveCached(context, KEY_CACHE_24H, counts)

    fun saveCached30d(context: Context, counts: Map<String, Int?>) =
        saveCached(context, KEY_CACHE_30D, counts)

    private fun loadCached(context: Context, key: String): Map<String, Int?> {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val raw = prefs.getString(key, null) ?: return emptyMap()
        val result = HashMap<String, Int?>()
        try {
            val obj = JSONObject(raw)
            for ((scope, _) in SCOPES) {
                result[scope] = if (obj.has(scope) && !obj.isNull(scope)) {
                    obj.optInt(scope)
                } else {
                    null
                }
            }
        } catch (_: Exception) {
            return emptyMap()
        }
        return result
    }

    private fun saveCached(context: Context, key: String, counts: Map<String, Int?>) {
        val obj = JSONObject()
        for ((scope, _) in SCOPES) {
            val value = counts[scope]
            if (value == null) {
                obj.put(scope, JSONObject.NULL)
            } else {
                obj.put(scope, value)
            }
        }
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putString(key, obj.toString())
            .apply()
    }

    // ---------- 网络 ----------

    private fun login(url: String) {
        val payload = JSONObject()
            .put("username", BuildConfig.API_USERNAME)
            .put("password", BuildConfig.API_PASSWORD)
            .toString()
        val conn = (URL(url).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 10000
            readTimeout = 15000
            doOutput = true
            useCaches = false
            setRequestProperty("Content-Type", "application/json; charset=utf-8")
            setRequestProperty("User-Agent", "JdbendiPhone/1.0")
        }
        try {
            conn.outputStream.use { it.write(payload.toByteArray(Charsets.UTF_8)) }
            val code = conn.responseCode
            val body = readBody(conn, code)
            val json = try {
                JSONObject(body)
            } catch (_: Exception) {
                null
            }
            if (code != 200 || json == null || !json.optBoolean("success", false)) {
                val message = json?.optString("message").orEmpty()
                throw RuntimeException(
                    if (message.isNotBlank()) message else "登录失败 (HTTP $code)"
                )
            }
        } finally {
            conn.disconnect()
        }
    }

    private fun httpGet(url: String): Pair<Int, String> {
        val conn = (URL(url).openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 10000
            readTimeout = 15000
            useCaches = false
            setRequestProperty("User-Agent", "JdbendiPhone/1.0")
        }
        return try {
            val code = conn.responseCode
            Pair(code, readBody(conn, code))
        } finally {
            conn.disconnect()
        }
    }

    private fun readBody(conn: HttpURLConnection, code: Int): String {
        val stream = if (code in 200..299) conn.inputStream else conn.errorStream
        return stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() } ?: ""
    }
}
