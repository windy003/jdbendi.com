package com.jdbendi.phone

import android.app.Activity
import android.os.Bundle
import android.util.TypedValue
import android.widget.Button
import android.widget.SeekBar
import android.widget.TextView
import android.widget.Toast
import kotlin.math.roundToInt

/** 点击 1x1 小部件后打开的设置页面：调整小部件字体大小。 */
class WidgetSettingsActivity : Activity() {

    companion object {
        private const val MIN_FONT_SP = 6.0f
        private const val STEP_SP = 0.5f
        private const val MAX_PROGRESS = 16 // 6.0sp ~ 14.0sp
    }

    private lateinit var seekBar: SeekBar
    private lateinit var label: TextView
    private lateinit var preview: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_widget_settings)

        seekBar = findViewById(R.id.seekFontSize)
        label = findViewById(R.id.fontSizeLabel)
        preview = findViewById(R.id.preview)

        val initialSp = StatsRepository.loadWidgetFontSize(this)
        val progress = ((initialSp - MIN_FONT_SP) / STEP_SP).roundToInt()
            .coerceIn(0, MAX_PROGRESS)
        seekBar.max = MAX_PROGRESS
        seekBar.progress = progress

        seekBar.setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
            override fun onProgressChanged(seekBar: SeekBar?, progress: Int, fromUser: Boolean) {
                updatePreview()
            }

            override fun onStartTrackingTouch(seekBar: SeekBar?) {}

            override fun onStopTrackingTouch(seekBar: SeekBar?) {}
        })

        findViewById<Button>(R.id.btnSave).setOnClickListener {
            val sizeSp = currentFontSize()
            StatsRepository.saveWidgetFontSize(this, sizeSp)
            // 立即刷新桌面小部件（只改字体大小，不重置计时器）
            VisitorWidgetProvider.updateAllWidgets(
                applicationContext,
                StatsRepository.loadCached24h(applicationContext)
            )
            Toast.makeText(this, "已保存字体大小", Toast.LENGTH_SHORT).show()
            finish()
        }
        findViewById<Button>(R.id.btnCancel).setOnClickListener { finish() }

        updatePreview()
    }

    private fun currentFontSize(): Float {
        return MIN_FONT_SP + seekBar.progress * STEP_SP
    }

    private fun updatePreview() {
        val sizeSp = currentFontSize()
        label.text = String.format("字体大小：%.1fsp", sizeSp)
        preview.setTextSize(TypedValue.COMPLEX_UNIT_SP, sizeSp)
    }
}
