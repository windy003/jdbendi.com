package com.jdbendi.watch

import android.app.Activity
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Typeface
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.text.SpannableString
import android.text.Spanned
import android.text.style.ForegroundColorSpan
import android.text.style.StyleSpan
import android.view.MotionEvent
import android.widget.Button
import android.widget.TextView
import android.widget.Toast
import org.json.JSONObject
import java.net.CookieHandler
import java.net.CookieManager
import java.net.CookiePolicy
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors
import kotlin.math.abs

class MainActivity : Activity() {

    companion object {
        // 区域按范围由小到大排列：杭州 → 浙江 → 全国 → 全球
        private val SCOPES = listOf(
            "hangzhou" to "杭州市",
            "zhejiang" to "浙江省",
            "nationwide" to "全国",
            "global" to "全球"
        )
        private const val COLOR_KEY = 0xFF1565C0.toInt()
        private const val COLOR_VALUE = 0xFFD32F2F.toInt()
        private const val API_PATH = "/api/stats/regions"
    }

    private val counts24 = HashMap<String, Int?>()
    private val counts30 = HashMap<String, Int?>()
    private val rowViews = HashMap<String, TextView>()

    private lateinit var tab24: TextView
    private lateinit var tab30: TextView
    private lateinit var btnFetch: Button
    private lateinit var chronometer: TextView

    private var currentPeriod = "24h"
    private var fetching = false
    private var lastRefreshedAt = 0L

    private val executor = Executors.newSingleThreadExecutor()
    private val handler = Handler(Looper.getMainLooper())

    private var downX = 0f
    private var downY = 0f

    private val chronoTick = object : Runnable {
        override fun run() {
            updateChronometer()
            handler.postDelayed(this, 1000)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        CookieHandler.setDefault(CookieManager(null, CookiePolicy.ACCEPT_ALL))
        setContentView(R.layout.activity_main)

        tab24 = findViewById(R.id.tab24)
        tab30 = findViewById(R.id.tab30)
        btnFetch = findViewById(R.id.btnFetch)
        chronometer = findViewById(R.id.chronometer)

        rowViews["hangzhou"] = findViewById(R.id.row_hangzhou)
        rowViews["zhejiang"] = findViewById(R.id.row_zhejiang)
        rowViews["nationwide"] = findViewById(R.id.row_nationwide)
        rowViews["global"] = findViewById(R.id.row_global)

        tab24.setOnClickListener { switchPeriod("24h") }
        tab30.setOnClickListener { switchPeriod("30d") }
        btnFetch.setOnClickListener { onFetchClicked() }

        renderRows()
        updateTabs()
        handler.post(chronoTick)

        // 打开 App 后自动获取一次数据，之后可随时点「获取」手动刷新
        handler.post { onFetchClicked() }
    }

    override fun onDestroy() {
        handler.removeCallbacks(chronoTick)
        executor.shutdownNow()
        super.onDestroy()
    }

    // 左右滑动切换两个屏幕：24 小时 / 30 天
    override fun dispatchTouchEvent(ev: MotionEvent): Boolean {
        when (ev.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                downX = ev.rawX
                downY = ev.rawY
            }
            MotionEvent.ACTION_UP -> {
                val dx = ev.rawX - downX
                val dy = ev.rawY - downY
                if (abs(dx) > 50 && abs(dx) > abs(dy) * 1.5f) {
                    switchPeriod(if (dx < 0) "30d" else "24h")
                }
            }
        }
        return super.dispatchTouchEvent(ev)
    }

    private fun switchPeriod(period: String) {
        if (period == currentPeriod) return
        currentPeriod = period
        updateTabs()
        renderRows()
    }

    private fun updateTabs() {
        val underline = Paint.UNDERLINE_TEXT_FLAG
        tab24.alpha = if (currentPeriod == "24h") 1f else 0.4f
        tab30.alpha = if (currentPeriod == "30d") 1f else 0.4f
        tab24.paintFlags = if (currentPeriod == "24h") {
            tab24.paintFlags or underline
        } else {
            tab24.paintFlags and underline.inv()
        }
        tab30.paintFlags = if (currentPeriod == "30d") {
            tab30.paintFlags or underline
        } else {
            tab30.paintFlags and underline.inv()
        }
    }

    private fun renderRows() {
        val counts = if (currentPeriod == "24h") counts24 else counts30
        for ((scope, name) in SCOPES) {
            val view = rowViews[scope] ?: continue
            val count = counts[scope]
            val valueText = if (count == null) "--" else "${count}个"
            val text = "$name:$valueText"
            val spannable = SpannableString(text)
            spannable.setSpan(
                ForegroundColorSpan(COLOR_KEY), 0, name.length + 1,
                Spanned.SPAN_EXCLUSIVE_EXCLUSIVE
            )
            spannable.setSpan(
                ForegroundColorSpan(COLOR_VALUE), name.length + 1, text.length,
                Spanned.SPAN_EXCLUSIVE_EXCLUSIVE
            )
            spannable.setSpan(
                StyleSpan(Typeface.BOLD), 0, text.length,
                Spanned.SPAN_EXCLUSIVE_EXCLUSIVE
            )
            view.text = spannable
        }
    }

    private fun updateChronometer() {
        val seconds = if (lastRefreshedAt == 0L) {
            0
        } else {
            ((SystemClock.elapsedRealtime() - lastRefreshedAt) / 1000).toInt().coerceAtLeast(0)
        }
        chronometer.text = formatElapsed(seconds)
    }

    private fun formatElapsed(totalSeconds: Int): String {
        val hours = totalSeconds / 3600
        val minutes = (totalSeconds % 3600) / 60
        val secs = totalSeconds % 60
        return if (hours > 0) {
            String.format("%d:%02d:%02d", hours, minutes, secs)
        } else {
            String.format("%02d:%02d", minutes, secs)
        }
    }

    // ---------- 获取数据 ----------

    private fun onFetchClicked() {
        if (fetching) return
        if (BuildConfig.API_USERNAME.isBlank() || BuildConfig.API_PASSWORD.isBlank()) {
            Toast.makeText(this, "未配置账号（secrets.properties）", Toast.LENGTH_LONG).show()
            return
        }
        fetching = true
        btnFetch.isEnabled = false
        btnFetch.text = "获取中…"
        executor.execute {
            try {
                val result = fetchStats()
                handler.post {
                    if (isFinishing || isDestroyed) return@post
                    counts24.clear()
                    counts24.putAll(result["24h"] ?: emptyMap())
                    counts30.clear()
                    counts30.putAll(result["30d"] ?: emptyMap())
                    lastRefreshedAt = SystemClock.elapsedRealtime()
                    renderRows()
                    updateChronometer()
                    fetching = false
                    btnFetch.isEnabled = true
                    btnFetch.text = "获取"
                    Toast.makeText(this, "已更新", Toast.LENGTH_SHORT).show()
                }
            } catch (e: Exception) {
                handler.post {
                    if (isFinishing || isDestroyed) return@post
                    fetching = false
                    btnFetch.isEnabled = true
                    btnFetch.text = "获取"
                    Toast.makeText(
                        this,
                        "获取失败：${e.message ?: "未知错误"}",
                        Toast.LENGTH_LONG
                    ).show()
                }
            }
        }
    }

    private fun fetchStats(): Map<String, Map<String, Int?>> {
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
            setRequestProperty("User-Agent", "JdbendiWatch/1.0")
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
            setRequestProperty("User-Agent", "JdbendiWatch/1.0")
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
