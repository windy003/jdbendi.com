package com.jdbendi.phone

import android.app.AlarmManager
import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.SystemClock
import android.util.TypedValue
import android.widget.RemoteViews

/** 1x1 桌面小部件：只显示 24 小时的各区域独立访客数，点击小部件可刷新。 */
class VisitorWidgetProvider : AppWidgetProvider() {

    companion object {
        const val ACTION_REFRESH = "com.jdbendi.phone.action.REFRESH_WIDGET"
        private const val ALARM_REQUEST_CODE = 1001
        private const val REFRESH_INTERVAL_MS = 60_000L

        private val ROWS = listOf(
            R.id.widget_val_hangzhou to "hangzhou",
            R.id.widget_val_zhejiang to "zhejiang",
            R.id.widget_val_nationwide to "nationwide",
            R.id.widget_val_global to "global"
        )

        private val TEXT_IDS = listOf(
            R.id.widget_title,
            R.id.widget_key_hangzhou, R.id.widget_val_hangzhou,
            R.id.widget_key_zhejiang, R.id.widget_val_zhejiang,
            R.id.widget_key_nationwide, R.id.widget_val_nationwide,
            R.id.widget_key_global, R.id.widget_val_global,
            R.id.widget_chronometer
        )

        fun buildViews(context: Context, counts: Map<String, Int?>): RemoteViews {
            val views = RemoteViews(context.packageName, R.layout.widget_visitor_1x1)
            for ((valId, scope) in ROWS) {
                val count = counts[scope]
                views.setTextViewText(valId, if (count == null) "--" else "${count}个")
            }
            val fontSize = StatsRepository.loadWidgetFontSize(context)
            for (id in TEXT_IDS) {
                views.setTextViewTextSize(id, TypedValue.COMPLEX_UNIT_SP, fontSize)
            }
            // 底部计时器一直走，刷新成功后归零
            val chronoBase = StatsRepository.ensureWidgetChronoBase(context)
            views.setChronometer(R.id.widget_chronometer, chronoBase, null, true)
            // 点击小部件打开设置页面，可调整字体大小
            val intent = Intent(context, WidgetSettingsActivity::class.java)
            val flags = PendingIntent.FLAG_UPDATE_CURRENT or
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) PendingIntent.FLAG_IMMUTABLE else 0
            val pendingIntent = PendingIntent.getActivity(context, 0, intent, flags)
            views.setOnClickPendingIntent(R.id.widget_root, pendingIntent)
            return views
        }

        /** 把最新的 24 小时数据写入缓存并刷新所有 1x1 小部件。 */
        fun updateAllWidgets(context: Context, counts24h: Map<String, Int?>) {
            StatsRepository.saveCached24h(context, counts24h)
            val manager = AppWidgetManager.getInstance(context)
            val ids = manager.getAppWidgetIds(
                ComponentName(context, VisitorWidgetProvider::class.java)
            )
            val views = buildViews(context, counts24h)
            for (id in ids) {
                manager.updateAppWidget(id, views)
            }
        }
    }

    override fun onEnabled(context: Context) {
        super.onEnabled(context)
        scheduleMinuteRefresh(context)
    }

    override fun onDisabled(context: Context) {
        super.onDisabled(context)
        cancelMinuteRefresh(context)
    }

    override fun onUpdate(context: Context, appWidgetManager: AppWidgetManager, appWidgetIds: IntArray) {
        super.onUpdate(context, appWidgetManager, appWidgetIds)
        scheduleMinuteRefresh(context)
        StatsRepository.ensureWidgetChronoBase(context)
        // 先用本地缓存立即显示，再后台拉取最新数据
        val cached = StatsRepository.loadCached24h(context)
        val views = buildViews(context, cached)
        for (id in appWidgetIds) {
            appWidgetManager.updateAppWidget(id, views)
        }
        refreshAsync(context)
    }

    override fun onReceive(context: Context, intent: Intent) {
        super.onReceive(context, intent)
        if (intent.action == ACTION_REFRESH) {
            refreshAsync(context)
        }
    }

    private fun scheduleMinuteRefresh(context: Context) {
        val alarmManager = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        val intent = Intent(context, VisitorWidgetProvider::class.java).setAction(ACTION_REFRESH)
        val flags = PendingIntent.FLAG_UPDATE_CURRENT or
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) PendingIntent.FLAG_IMMUTABLE else 0
        val pendingIntent = PendingIntent.getBroadcast(context, ALARM_REQUEST_CODE, intent, flags)
        alarmManager.setInexactRepeating(
            AlarmManager.ELAPSED_REALTIME,
            SystemClock.elapsedRealtime() + REFRESH_INTERVAL_MS,
            REFRESH_INTERVAL_MS,
            pendingIntent
        )
    }

    private fun cancelMinuteRefresh(context: Context) {
        val alarmManager = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        val intent = Intent(context, VisitorWidgetProvider::class.java).setAction(ACTION_REFRESH)
        val flags = PendingIntent.FLAG_UPDATE_CURRENT or
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) PendingIntent.FLAG_IMMUTABLE else 0
        val pendingIntent = PendingIntent.getBroadcast(context, ALARM_REQUEST_CODE, intent, flags)
        alarmManager.cancel(pendingIntent)
    }

    private fun refreshAsync(context: Context) {
        val pendingResult = goAsync()
        val appContext = context.applicationContext
        Thread {
            try {
                val result = StatsRepository.fetch()
                val counts24 = result["24h"] ?: emptyMap()
                StatsRepository.resetWidgetChronoBase(appContext)
                updateAllWidgets(appContext, counts24)
            } catch (_: Exception) {
                // 获取失败时保留上次缓存的数据
            } finally {
                pendingResult.finish()
            }
        }.start()
    }
}
