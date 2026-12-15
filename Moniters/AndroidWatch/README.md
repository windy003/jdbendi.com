# 安卓手表版 · 网站访客监视器

对应 `Moniters/Python` 的桌面仪表盘，面向安卓手表（Wear OS / 小屏安卓手表）的简单应用：

- 直接打开 App 显示界面，没有桌面小部件
- 两个屏幕：**24 小时** 和 **30 天**（点击顶部绿色标签或左右滑动切换）
- 每行显示 `区域:数量`，如 `杭州市:9个`（区域蓝色、数值红色），范围由小到大：杭州 → 浙江 → 全国 → 全球
- 点击「获取」后才请求接口并显示数据，成功后底部红色计时器从 `00:00` 重新计时
- 打开 App 后不会自动请求接口

## 账号配置（不提交 GitHub）

URL、用户名、密码通过 Gradle 的 `buildConfigField` 写入 `BuildConfig`，编译后打包进 dex 文件；账号值放在**本地** `secrets.properties` 中，该文件已加入 `.gitignore`，不会被推送到 GitHub。

首次使用：

```powershell
cd Moniters\AndroidWatch
copy secrets.example.properties secrets.properties
notepad secrets.properties
```

填写：

```properties
API_URL=https://jdbendi.com/api/stats/regions
API_USERNAME=你的网站用户名
API_PASSWORD=你的密码
```

> 本仓库当前目录下已经根据 `Moniters/Python/.env` 生成了本地 `secrets.properties`（未跟踪）。
> 修改后需要重新构建 APK 才会生效。

## 构建

用 Android Studio 打开 `Moniters/AndroidWatch`，或命令行：

```powershell
.\gradlew.bat assembleDebug
```

生成的 APK 在 `app/build/outputs/apk/debug/app-debug.apk`，可通过 adb 安装到手表：

```powershell
adb install -r app\build\outputs\apk\debug\app-debug.apk
```

环境要求：JDK 17、Android SDK Platform 34、Gradle 8.2（`gradle-wrapper.properties` 已固定）。

## 文件说明

| 文件 | 用途 |
| --- | --- |
| `app/build.gradle` | 从 `secrets.properties` 读取配置并生成 `BuildConfig` 常量（进入 dex） |
| `app/src/main/java/com/jdbendi/watch/MainActivity.kt` | 界面、登录、请求 `/api/stats/regions`、解析显示 |
| `app/src/main/res/layout/activity_main.xml` | 白底界面布局 |
| `secrets.example.properties` | 配置模板（不含真实账号） |
| `secrets.properties` | 本地账号配置（已 gitignore） |

## 说明

- 登录流程与 Python 版一致：先 `POST /api/login`，再 `GET /api/stats/regions`；遇到 401 会自动重新登录一次。
- 密码会被编译进 APK 的 dex 中，请勿把构建出的 APK 或 `secrets.properties` 提交 / 分享到公开仓库。
