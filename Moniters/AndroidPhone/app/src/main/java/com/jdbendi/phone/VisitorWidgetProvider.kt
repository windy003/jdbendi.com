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

/** 桌面小部件：同时显示 24 小时和 30 天的各区域独立访客数，点击小部件打开设置。 */
class VisitorWidgetProvider : AppWidgetProvider() {

    companion object {
        const val ACTION_REFRESH = "com.jdbendi.phone.action.REFRESH_WIDGET"
        private const val ALARM_REQUEST_CODE = 1001
        private const val REFRESH_INTERVAL_MS = 60_000L

        private val ROWS_24H = listOf(
            R.id.widget_val_hangzhou to "hangzhou",
            R.id.widget_val_zhejiang to "zhejiang",
            R.id.widget_val_nationwide to "nationwide",
            R.id.widget_val_global to "global"
        )

        private val ROWS_30D = listOf(
            R.id.widget_val30_hangzhou to "hangzhou",
            R.id.widget_val30_zhejiang to "zhejiang",
            R.id.widget_val30_nationwide to "nationwide",
            R.id.widget_val30_global to "global"
        )

        private val TEXT_IDS = listOf(
            R.id.widget_title,
            R.id.widget_label_24h,
            R.id.widget_key_hangzhou, R.id.widget_val_hangzhou,
            R.id.widget_key_zhejiang, R.id.widget_val_zhejiang,
            R.id.widget_key_nationwide, R.id.widget_val_nationwide,
            R.id.widget_key_global, R.id.widget_val_global,
            R.id.widget_label_30d,
            R.id.widget_key30_hangzhou, R.id.widget_val30_hangzhou,
            R.id.widget_key30_zhejiang, R.id.widget_val30_zhejiang,
            R.id.widget_key30_nationwide, R.id.widget_val30_nationwide,
            R.id.widget_key30_global, R.id.widget_val30_global,
            R.id.widget_chronometer
        )

        fun buildViews(
            context: Context,
            counts24h: Map<String, Int?>,
            counts30d: Map<String, Int?>
        ): RemoteViews {
            val views = RemoteViews(context.packageName, R.layout.widget_visitor_1x1)
            for ((valId, scope) in ROWS_24H) {
                val count = counts24h[scope]
                views.setTextViewText(valId, if (count == null) "--" else "${count}个")
            }
            for ((valId, scope) in ROWS_30D) {
                val count = counts30d[scope]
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

        /** 把最新的 24 小时和 30 天数据写入缓存并刷新所有小部件。 */
        fun updateAllWidgets(
            context: Context,
            counts24h: Map<String, Int?>,
            counts30d: Map<String, Int?>
        ) {
            StatsRepository.saveCached24h(context, counts24h)
            StatsRepository.saveCached30d(context, counts30d)
            refreshFromCache(context)
        }

        /** 用本地缓存（24 小时 + 30 天）重绘所有小部件，不请求网络。 */
        fun refreshFromCache(context: Context) {
            val manager = AppWidgetManager.getInstance(context)
            val ids = manager.getAppWidgetIds(
                ComponentName(context, VisitorWidgetProvider::class.java)
            )
            if (ids.isEmpty()) return
            val counts24h = StatsRepository.loadCached24h(context)
            val counts30d = StatsRepository.loadCached30d(context)
            val views = buildViews(context, counts24h, counts30d)
            for (id in ids) {
                manager.updateAppWidget(id, views)
            }
        }

        private fun refreshPendingIntent(context: Context): PendingIntent {
            val intent = Intent(context, VisitorWidgetProvider::class.java).setAction(ACTION_REFRESH)
            val flags = PendingIntent.FLAG_UPDATE_CURRENT or
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) PendingIntent.FLAG_IMMUTABLE else 0
            return PendingIntent.getBroadcast(context, ALARM_REQUEST_CODE, intent, flags)
        }

        /**
         * 安排下一次 60 秒后的刷新（每次只设一个单次闹钟，触发后再安排下一次，
         * 比 setInexactRepeating 更准；有精确闹钟权限时用 setExact）。
         */
        fun scheduleNextRefresh(context: Context) {
            val alarmManager = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
            val pendingIntent = refreshPendingIntent(context)
            val triggerAt = SystemClock.elapsedRealtime() + REFRESH_INTERVAL_MS
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                try {
                    if (alarmManager.canScheduleExactAlarms()) {
                        alarmManager.setExact(AlarmManager.ELAPSED_REALTIME, triggerAt, pendingIntent)
                        return
                    }
                } catch (_: SecurityException) {
                    // 没有精确闹钟权限时退回到 setWindow
                }
            }
            alarmManager.setWindow(
                AlarmManager.ELAPSED_REALTIME,
                triggerAt,
                10_000L,
                pendingIntent
            )
        }

        fun cancelMinuteRefresh(context: Context) {
            val alarmManager = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
            alarmManager.cancel(refreshPendingIntent(context))
        }
    }

    override fun onEnabled(context: Context) {
        super.onEnabled(context)
        StatsRepository.ensureWidgetChronoBase(context)
        scheduleNextRefresh(context)
        WidgetRefreshService.start(context)
    }

    override fun onDisabled(context: Context) {
        super.onDisabled(context)
        cancelMinuteRefresh(context)
        WidgetRefreshService.stop(context)
    }

    override fun onUpdate(context: Context, appWidgetManager: AppWidgetManager, appWidgetIds: IntArray) {
        super.onUpdate(context, appWidgetManager, appWidgetIds)
        scheduleNextRefresh(context)
        WidgetRefreshService.start(context)
        StatsRepository.ensureWidgetChronoBase(context)
        // 先用本地缓存立即显示，再后台拉取最新数据
        val views = buildViews(
            context,
            StatsRepository.loadCached24h(context),
            StatsRepository.loadCached30d(context)
        )
        for (id in appWidgetIds) {
            appWidgetManager.updateAppWidget(id, views)
        }
        refreshAsync(context)
    }

    override fun onReceive(context: Context, intent: Intent) {
        super.onReceive(context, intent)
        if (intent.action == ACTION_REFRESH) {
            // 先安排下一次，再立刻把计时器归零并刷新界面（即使网络慢也准时归零）
            scheduleNextRefresh(context)
            StatsRepository.resetWidgetChronoBase(context)
            refreshFromCache(context)
            refreshAsync(context)
        }
    }

    private fun refreshAsync(context: Context) {
        val pendingResult = goAsync()
        val appContext = context.applicationContext
        Thread {
            try {
                val result = StatsRepository.fetch()
                val counts24 = result["24h"] ?: emptyMap()
                val counts30 = result["30d"] ?: emptyMap()
                StatsRepository.resetWidgetChronoBase(appContext)
                updateAllWidgets(appContext, counts24, counts30)
            } catch (_: Exception) {
                // 获取失败时保留上次缓存的数据
            } finally {
                pendingResult.finish()
            }
        }.start()
    }
}
