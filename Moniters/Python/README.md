# Win11 网站访客仪表盘（Python 版）

桌面小部件 + 系统托盘图标，显示网站 24 小时 / 30 天各区域独立访客数。

## 功能

- 网站访客：调用 `GET /api/stats/regions`（需登录），分「24 小时」「30 天」两块显示全球 / 全国 / 浙江省 / 杭州市的独立 IP 数
- 系统托盘：任务栏通知区域常驻图标，左键/双击切换小部件显示，右键菜单支持立即刷新、设置、置顶、退出
- 桌面小部件：无边框圆角卡片，按住空白处可拖动，位置自动保存

## 安装与运行

```powershell
pip install -r requirements.txt
python dashboard.py
```

也可以双击 `run_In_Terminal.cmd`（使用 `.venv` 里的 Python 启动）。

## 配置（.env）

程序从同目录的 `.env` 文件读取配置。首次使用可复制 `.env.example` 为 `.env` 后编辑，或启动后点击小部件右上角 ⚙（托盘右键 → 设置…）填写，保存时会自动写入 `.env`：

```dotenv
JDBENDI_API_URL=https://jdbendi.com/api/stats/regions
JDBENDI_USERNAME=your_name
JDBENDI_PASSWORD=your_password
JDBENDI_REFRESH_INTERVAL=60
JDBENDI_WIDGET_POS_X=
JDBENDI_WIDGET_POS_Y=
```

- `JDBENDI_API_URL` 填完整的 API http 地址，如 `https://jdbendi.com/api/stats/regions`；登录地址会自动由同一站点推导为 `https://jdbendi.com/api/login`。只填站点根地址 `https://jdbendi.com` 也兼容
- 旧配置项 `JDBENDI_SITE_URL` 仍可读取，保存设置时会自动迁移为 `JDBENDI_API_URL`
- 用户名 / 密码填网站的普通账号即可（只需登录，不要求管理员）
- 同名系统环境变量优先于 `.env` 文件
- `JDBENDI_WIDGET_POS_X/Y` 在拖动小部件后自动写入，无需手动填写
- 不依赖第三方 dotenv 库，内置了简单的 `.env` 解析

> 注意：密码以明文保存在本机 `.env` 中，该文件已加入 `.gitignore`，不要提交到仓库。
