package com.jdbendi.phone

import android.app.Activity
import android.graphics.Color
import android.graphics.Typeface
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.SpannableString
import android.text.Spanned
import android.text.style.ForegroundColorSpan
import android.text.style.StyleSpan
import android.widget.Button
import android.widget.TextView
import android.widget.Toast
import java.util.concurrent.Executors

class MainActivity : Activity() {

    companion object {
        private const val COLOR_KEY = 0xFF1565C0.toInt()
        private const val COLOR_VALUE = 0xFFD32F2F.toInt()
    }

    private val counts24 = HashMap<String, Int?>()
    private val counts30 = HashMap<String, Int?>()
    private val rows24 = HashMap<String, TextView>()
    private val rows30 = HashMap<String, TextView>()

    private lateinit var btnFetch: Button

    private var fetching = false

    private val executor = Executors.newSingleThreadExecutor()
    private val handler = Handler(Looper.getMainLooper())

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        btnFetch = findViewById(R.id.btnFetch)

        rows24["hangzhou"] = findViewById(R.id.row24_hangzhou)
        rows24["zhejiang"] = findViewById(R.id.row24_zhejiang)
        rows24["nationwide"] = findViewById(R.id.row24_nationwide)
        rows24["global"] = findViewById(R.id.row24_global)
        rows30["hangzhou"] = findViewById(R.id.row30_hangzhou)
        rows30["zhejiang"] = findViewById(R.id.row30_zhejiang)
        rows30["nationwide"] = findViewById(R.id.row30_nationwide)
        rows30["global"] = findViewById(R.id.row30_global)

        btnFetch.setOnClickListener { onFetchClicked() }

        renderRows()
        // 启动小部件后台每分钟刷新服务
        WidgetRefreshService.start(applicationContext)
        // 打开 App 后自动获取一次
        handler.post { onFetchClicked() }
    }

    override fun onDestroy() {
        executor.shutdownNow()
        super.onDestroy()
    }

    private fun renderRows() {
        renderMap(rows24, counts24)
        renderMap(rows30, counts30)
    }

    private fun renderMap(rows: Map<String, TextView>, counts: Map<String, Int?>) {
        for ((scope, name) in StatsRepository.SCOPES) {
            val view = rows[scope] ?: continue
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
                val result = StatsRepository.fetch()
                handler.post {
                    if (isFinishing || isDestroyed) return@post
                    counts24.clear()
                    counts24.putAll(result["24h"] ?: emptyMap())
                    counts30.clear()
                    counts30.putAll(result["30d"] ?: emptyMap())
                    renderRows()
                    // 同步刷新桌面 1x1 小部件（24 小时 + 30 天缓存），并把小部件计时器归零
                    StatsRepository.resetWidgetChronoBase(applicationContext)
                    VisitorWidgetProvider.updateAllWidgets(applicationContext, counts24, counts30)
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
}
