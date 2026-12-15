# 安卓手机版 · 建德本地24小时（含 1×1 桌面小部件）

对应 `Moniters/Python` 和 `Moniters/AndroidWatch`，面向安卓手机：

- 直接打开 App 自动获取一次数据，显示「24 小时」和「30 天」两个区块，也可以点「获取」手动刷新
- 每行显示 `区域:数量`，如 `杭州市:9个`（区域蓝色、数值红色），范围由小到大：杭州 → 浙江 → 全国 → 全球
- 桌面小部件 **1×1**：只显示 24 小时数据（杭州/浙江/全国/全球），白底圆角卡片；点击小部件打开设置页面，可调整字体大小（6.0sp–14.0sp）
  - 添加方式：长按桌面空白处 → 小部件 → 找到「建德本地24小时 (1x1)」拖到桌面
  - 小部件底部有红色 chronometer（计时器），一直走，每次刷新成功后归零
  - 添加到桌面时会自动获取，之后每分钟自动刷新一次（AlarmManager），并同步更新底部 chronometer；App 内刷新成功也会同步更新小部件
  - 获取失败时保留上一次成功的数据，chronometer 继续走

## 账号配置（不提交 GitHub）

URL、用户名、密码通过 Gradle 的 `buildConfigField` 写入 `BuildConfig`，编译后打包进 dex 文件；账号值放在**本地** `secrets.properties` 中，该文件已加入 `.gitignore`，不会被推送到 GitHub。

```properties
API_URL=https://jdbendi.com/api/stats/regions
API_USERNAME=你的网站用户名
API_PASSWORD=你的密码
```

> 本目录已根据 `Moniters/Python/.env` 生成了本地 `secrets.properties`（未跟踪）。
> 修改账号后需要重新构建 APK 才会生效。

## 构建

用 Android Studio 打开 `Moniters/AndroidPhone`，或命令行（Gradle 8.2，已在本目录生成 wrapper）：

```powershell
.\gradlew.bat assembleDebug
```

生成的 APK 在 `app/build/outputs/apk/debug/app-debug.apk`，通过 adb 安装：

```powershell
adb install -r app\build\outputs\apk\debug\app-debug.apk
```

环境要求：JDK 17、Android SDK Platform 34。

## 文件说明

| 文件 | 用途 |
| --- | --- |
| `app/build.gradle` | 从 `secrets.properties` 读取配置并生成 `BuildConfig` 常量（进入 dex） |
| `app/src/main/java/com/jdbendi/phone/StatsRepository.kt` | 登录与请求 `/api/stats/regions`、解析 JSON、缓存 24h 数据 |
| `app/src/main/java/com/jdbendi/phone/MainActivity.kt` | App 主界面（24 小时 + 30 天） |
| `app/src/main/java/com/jdbendi/phone/VisitorWidgetProvider.kt` | 1×1 桌面小部件逻辑 |
| `app/src/main/res/layout/widget_visitor_1x1.xml` | 小部件布局（含底部 Chronometer） |
| `app/src/main/java/com/jdbendi/phone/WidgetSettingsActivity.kt` | 点击小部件打开的字体大小设置页 |
| `app/src/main/java/com/jdbendi/phone/WidgetSettingsActivity.kt` | 点击小部件打开的字体大小设置页 |
| `app/src/main/res/xml/widget_info.xml` | 小部件配置（1×1、每 30 分钟更新） |
| `secrets.example.properties` | 配置模板（不含真实账号） |
| `secrets.properties` | 本地账号配置（已 gitignore） |
