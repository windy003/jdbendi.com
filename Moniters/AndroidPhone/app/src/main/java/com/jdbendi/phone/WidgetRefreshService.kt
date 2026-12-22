package com.jdbendi.phone

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import java.util.concurrent.Executors

/**
 * 前台服务：小部件存在时在后台每 60 秒刷新一次，并同步重置小部件底部 chronometer。
 * 用前台服务而不是只靠 AlarmManager，是为了避开系统对后台闹钟的批处理/延迟。
 */
class WidgetRefreshService : Service() {

    companion object {
        private const val CHANNEL_ID = "widget_refresh"
        private const val NOTIFICATION_ID = 1001
        private const val INTERVAL_MS = 60_000L

        fun start(context: Context) {
            try {
                val intent = Intent(context, WidgetRefreshService::class.java)
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    context.startForegroundService(intent)
                } else {
                    context.startService(intent)
                }
            } catch (_: Exception) {
                // Android 12+ 在后台启动前台服务可能被限制，忽略，仍有 AlarmManager 备用
            }
        }

        fun stop(context: Context) {
            try {
                context.stopService(Intent(context, WidgetRefreshService::class.java))
            } catch (_: Exception) {
            }
        }
    }

    private val handler = Handler(Looper.getMainLooper())
    private val executor = Executors.newSingleThreadExecutor()
    @Volatile
    private var running = false

    private val tick = object : Runnable {
        override fun run() {
            if (!running) return
            refreshNow()
            handler.postDelayed(this, INTERVAL_MS)
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        createChannel()
        startForeground(NOTIFICATION_ID, buildNotification())
        running = true
        // 前台服务接管刷新，取消 AlarmManager 备用闹钟，避免一分钟内重复请求
        VisitorWidgetProvider.cancelMinuteRefresh(this)
        handler.post(tick)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        return START_STICKY
    }

    override fun onDestroy() {
        running = false
        handler.removeCallbacks(tick)
        executor.shutdownNow()
        // 服务停止后回退到 AlarmManager 调度
        VisitorWidgetProvider.scheduleNextRefresh(this)
        super.onDestroy()
    }

    private fun refreshNow() {
        // 先立刻把计时器归零并显示缓存数据，再后台请求最新数据
        StatsRepository.resetWidgetChronoBase(this)
        VisitorWidgetProvider.refreshFromCache(this)
        val appContext = applicationContext
        try {
            executor.execute {
                try {
                    val result = StatsRepository.fetch()
                    val counts24 = result["24h"] ?: emptyMap()
                    val counts30 = result["30d"] ?: emptyMap()
                    StatsRepository.resetWidgetChronoBase(appContext)
                    VisitorWidgetProvider.updateAllWidgets(appContext, counts24, counts30)
                } catch (_: Exception) {
                    // 获取失败保留缓存数据与计时器
                }
            }
        } catch (_: Exception) {
        }
    }

    private fun createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val manager = getSystemService(NotificationManager::class.java)
            if (manager.getNotificationChannel(CHANNEL_ID) == null) {
                val channel = NotificationChannel(
                    CHANNEL_ID,
                    "小部件每分钟刷新",
                    NotificationManager.IMPORTANCE_LOW
                )
                channel.setShowBadge(false)
                manager.createNotificationChannel(channel)
            }
        }
    }

    private fun buildNotification(): Notification {
        val contentIntent = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_UPDATE_CURRENT or
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) PendingIntent.FLAG_IMMUTABLE else 0
        )
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, CHANNEL_ID)
        } else {
            Notification.Builder(this)
        }
        return builder
            .setSmallIcon(R.drawable.ic_launcher)
            .setContentTitle("建德本地24小时")
            .setContentText("小部件后台刷新中（每分钟）")
            .setContentIntent(contentIntent)
            .setOngoing(true)
            .build()
    }
}
