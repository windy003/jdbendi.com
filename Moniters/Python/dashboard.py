# -*- coding: utf-8 -*-
"""Win11 网站访客仪表盘：系统托盘图标 + 桌面小部件。

功能：
  - 显示 jdbendi.com 网站 24 小时 / 30 天各区域独立访客数（需登录账号）
  - 托盘图标常驻任务栏通知区域，右键菜单可显示/隐藏、设置、刷新、退出
  - 桌面小部件无边框、可拖动，位置自动保存
"""

import ctypes
from ctypes import wintypes
import os
import sys
import time

import requests

from PyQt5.QtCore import Qt, QEvent, QPoint, QProcess, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QCursor, QIcon, QLinearGradient, QPainter, QPainterPath, QPixmap
from PyQt5.QtWidgets import (
    QAction,
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSystemTrayIcon,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

APP_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(APP_DIR, '.env')

API_PATH = '/api/stats/regions'
DEFAULT_API_URL = 'https://jdbendi.com' + API_PATH
BASE_WIDTH = 316
RESIZE_EDGE = 7
CHRONO_TICK_MS = 1000
ZOOM_MIN = 0.7
ZOOM_MAX = 2.5
ZOOM_STEP = 0.1

DEFAULT_CONFIG = {
    'api_url': DEFAULT_API_URL,
    'username': '',
    'password': '',
    'refresh_interval': 60,
    'font_scale': 1.0,
    'pos': None,
    'size': None,
}

ENV_KEYS = {
    'api_url': 'JDBENDI_API_URL',
    'legacy_site_url': 'JDBENDI_SITE_URL',
    'username': 'JDBENDI_USERNAME',
    'password': 'JDBENDI_PASSWORD',
    'refresh_interval': 'JDBENDI_REFRESH_INTERVAL',
    'font_scale': 'JDBENDI_FONT_SCALE',
    'pos_x': 'JDBENDI_WIDGET_POS_X',
    'pos_y': 'JDBENDI_WIDGET_POS_Y',
    'width': 'JDBENDI_WIDGET_WIDTH',
    'height': 'JDBENDI_WIDGET_HEIGHT',
}

# 区域按范围由小到大排列：杭州 → 浙江 → 全国 → 全球
SCOPES = [
    ('hangzhou', '杭州市'),
    ('zhejiang', '浙江省'),
    ('nationwide', '全国'),
    ('global', '全球'),
]
SCOPE_NAMES = dict(SCOPES)

CARD_STYLE = """
* {
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    color: #111827;
}
QLabel#title { font-weight: 700; color: #D32F2F; }
QLabel#cellName { font-family: "Consolas", "Microsoft YaHei UI", monospace; font-weight: 600; color: #1565C0; }
QLabel#cellValue { font-family: "Consolas", "Microsoft YaHei UI", monospace; font-weight: 700; color: #D32F2F; }
QLabel#cellHeader { color: #6b7280; }
QLabel#countRow { font-family: "Consolas", "Microsoft YaHei UI", monospace; }
QLabel#periodHeader { font-weight: 700; color: #2E7D32; padding-top: 2px; }
QLabel#footnote { color: #6b7280; }
QLabel#ChronoLabel {
    color: #D32F2F;
    font-family: "Consolas", "Cascadia Mono", monospace;
}
QPushButton#iconBtn {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #4b5563;
    padding: 2px 6px;
}
QPushButton#iconBtn:hover { background-color: rgba(0, 0, 0, 18); color: #111827; }
QPushButton#refreshBtn {
    background: #f3f4f6;
    border: 1px solid #d1d5db;
    border-radius: 6px;
    padding: 3px 10px;
    color: #374151;
}
QPushButton#refreshBtn:hover { background: #e5e7eb; }
QPushButton#refreshBtn:disabled { color: #9ca3af; }
QWidget#ZoomPanel {
    background: rgba(255, 255, 255, 238);
    border: 1px solid #d1d5db;
    border-radius: 10px;
}
QToolButton#ZoomButton {
    background: transparent;
    border: none;
    border-radius: 8px;
    color: #4b5563;
    padding: 0;
}
QToolButton#ZoomButton:hover { background: #e5e7eb; color: #111827; }
QToolButton#ZoomButton:pressed { background: #d1d5db; }
QToolButton#ZoomButton:disabled { color: #d1d5db; }
QLineEdit, QSpinBox {
    background: #ffffff;
    border: 1px solid #d1d5db;
    border-radius: 6px;
    padding: 5px 8px;
    color: #111827;
    selection-background-color: #2563eb;
}
QLineEdit:focus, QSpinBox:focus { border-color: #3b82f6; }
QDialog { background: #ffffff; }
QDialog QLabel { color: #374151; }
QDialog QPushButton {
    background: #2563eb;
    border: none;
    border-radius: 6px;
    padding: 6px 16px;
    color: #ffffff;
}
QDialog QPushButton:hover { background: #3b82f6; }
"""


def _parse_env_line(line):
    """解析一行 .env，返回 (key, value) 或 None。"""
    stripped = line.strip()
    if not stripped or stripped.startswith('#') or '=' not in stripped:
        return None
    key, value = stripped.split('=', 1)
    key = key.strip()
    if key.startswith('export '):
        key = key[len('export '):].strip()
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        quote = value[0]
        value = value[1:-1]
        if quote == '"':
            value = (value.replace('\\"', '"')
                          .replace('\\n', '\n')
                          .replace('\\\\', '\\'))
    return key, value


def _format_env_value(value):
    """写入 .env 时按需加引号并转义。"""
    value = '' if value is None else str(value)
    if value == '' or any(ch in value for ch in ' #"\'\t\r\n'):
        escaped = (value.replace('\\', '\\\\')
                        .replace('"', '\\"')
                        .replace('\n', '\\n')
                        .replace('\r', '\\r'))
        return '"%s"' % escaped
    return value


def _read_env_file():
    values = {}
    if not os.path.exists(ENV_PATH):
        return values
    try:
        with open(ENV_PATH, 'r', encoding='utf-8') as f:
            for line in f:
                parsed = _parse_env_line(line)
                if parsed:
                    values[parsed[0]] = parsed[1]
    except Exception as exc:
        print('读取 .env 失败，使用默认配置:', exc)
    return values


def load_config():
    config = dict(DEFAULT_CONFIG)
    env_values = _read_env_file()

    def pick(key, env_name):
        # 系统环境变量优先于 .env 文件，方便临时覆盖而不改动文件
        if os.getenv(env_name) is not None and os.getenv(env_name) != '':
            return os.getenv(env_name)
        return env_values.get(env_name)

    api_url = pick('api_url', ENV_KEYS['api_url'])
    if not api_url:
        # 兼容旧配置 JDBENDI_SITE_URL（填站点根地址）
        api_url = pick('legacy_site_url', ENV_KEYS['legacy_site_url'])
    if api_url:
        config['api_url'] = api_url
    username = pick('username', ENV_KEYS['username'])
    if username is not None:
        config['username'] = username
    password = pick('password', ENV_KEYS['password'])
    if password is not None:
        config['password'] = password
    interval = pick('refresh_interval', ENV_KEYS['refresh_interval'])
    if interval:
        try:
            config['refresh_interval'] = max(10, int(interval))
        except ValueError:
            pass
    font_scale = pick('font_scale', ENV_KEYS['font_scale'])
    if font_scale:
        try:
            config['font_scale'] = min(ZOOM_MAX, max(ZOOM_MIN, float(font_scale)))
        except ValueError:
            pass
    pos_x = pick('pos_x', ENV_KEYS['pos_x'])
    pos_y = pick('pos_y', ENV_KEYS['pos_y'])
    if pos_x and pos_y:
        try:
            config['pos'] = [int(pos_x), int(pos_y)]
        except ValueError:
            pass
    width = pick('width', ENV_KEYS['width'])
    height = pick('height', ENV_KEYS['height'])
    if width and height:
        try:
            config['size'] = [int(width), int(height)]
        except ValueError:
            pass
    return config


def save_config(config):
    pos = config.get('pos')
    if isinstance(pos, (list, tuple)) and len(pos) == 2:
        pos_x, pos_y = pos[0], pos[1]
    else:
        pos_x, pos_y = '', ''
    size = config.get('size')
    if isinstance(size, (list, tuple)) and len(size) == 2:
        width, height = size[0], size[1]
    else:
        width, height = '', ''
    values = {
        ENV_KEYS['api_url']: config.get('api_url') or DEFAULT_CONFIG['api_url'],
        ENV_KEYS['username']: config.get('username') or '',
        ENV_KEYS['password']: config.get('password') or '',
        ENV_KEYS['refresh_interval']: int(config.get('refresh_interval') or 60),
        ENV_KEYS['font_scale']: round(float(config.get('font_scale') or 1.0), 2),
        ENV_KEYS['pos_x']: pos_x,
        ENV_KEYS['pos_y']: pos_y,
        ENV_KEYS['width']: width,
        ENV_KEYS['height']: height,
    }

    lines = []
    if os.path.exists(ENV_PATH):
        try:
            with open(ENV_PATH, 'r', encoding='utf-8') as f:
                lines = f.read().splitlines()
        except Exception as exc:
            print('读取 .env 失败:', exc)
            lines = []

    # 保留原有注释和其它变量，只更新本程序用到的键
    out = []
    seen = set()
    legacy_key = ENV_KEYS['legacy_site_url']
    for line in lines:
        parsed = _parse_env_line(line)
        if parsed and parsed[0] == legacy_key:
            # 旧的 JDBENDI_SITE_URL 已由 JDBENDI_API_URL 取代，写回时自动迁移
            continue
        if parsed and parsed[0] in values:
            key = parsed[0]
            if key in seen:
                continue
            out.append('%s=%s' % (key, _format_env_value(values[key])))
            seen.add(key)
        else:
            out.append(line)
    for key, value in values.items():
        if key not in seen:
            out.append('%s=%s' % (key, _format_env_value(value)))

    try:
        with open(ENV_PATH, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(out).rstrip('\n') + '\n')
    except Exception as exc:
        print('保存 .env 失败:', exc)


def make_icon():
    """用代码绘制托盘 / 窗口图标，避免依赖外部图片文件。"""
    size = 64
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)

    gradient = QLinearGradient(0, 0, size, size)
    gradient.setColorAt(0, QColor('#1d4ed8'))
    gradient.setColorAt(1, QColor('#0ea5e9'))
    painter.setBrush(gradient)
    painter.setPen(Qt.NoPen)
    painter.drawRoundedRect(2, 2, size - 4, size - 4, 14, 14)

    painter.setBrush(QColor('#ffffff'))
    bars = [(16, 36, 7), (27, 24, 7), (38, 30, 7), (49, 16, 7)]
    for x, y, w in bars:
        painter.drawRoundedRect(x, y, w, 48 - y, 3, 3)
    painter.end()
    return QIcon(pixmap)


class DesktopAnchor:
    """把顶层窗口变成桌面小部件（参考 A_AW_P_Get_Files_Counts_In_Folder/PythonAPP）。

    让窗口归桌面图标窗口所有，并在没有操作时把它放回 z 序底部：
    - 普通应用窗口会盖住它；
    - 按 Win+D 显示桌面时，它仍然留在桌面上可见；
    - 资源管理器重启后会自动重新绑定。
    """

    GWL_HWNDPARENT = -8
    GW_OWNER = 4
    HWND_BOTTOM = 1
    SWP_NOSIZE = 0x0001
    SWP_NOMOVE = 0x0002
    SWP_NOACTIVATE = 0x0010
    SWP_NOOWNERZORDER = 0x0200
    SW_SHOWNOACTIVATE = 4

    def __init__(self, window):
        self.window = window
        self._user32 = None
        self._host_hwnd = None

        self._check_timer = QTimer(window)
        self._check_timer.setInterval(4000)
        self._check_timer.timeout.connect(self._check_attachment)

        if sys.platform == 'win32':
            self._init_win32()

    def _init_win32(self):
        user32 = ctypes.WinDLL('user32', use_last_error=True)
        self._user32 = user32

        user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowW.restype = wintypes.HWND
        user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowExW.restype = wintypes.HWND
        user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
        user32.GetWindow.restype = wintypes.HWND
        user32.IsWindow.argtypes = [wintypes.HWND]
        user32.IsWindow.restype = wintypes.BOOL
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.IsWindowVisible.restype = wintypes.BOOL
        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.ShowWindow.restype = wintypes.BOOL
        user32.SetWindowPos.argtypes = [
            wintypes.HWND, wintypes.HWND,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.UINT,
        ]
        user32.SetWindowPos.restype = wintypes.BOOL
        user32.GetForegroundWindow.argtypes = []
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetClassNameW.restype = ctypes.c_int

        set_owner = getattr(user32, 'SetWindowLongPtrW', None)
        if set_owner is None:
            set_owner = user32.SetWindowLongW
            set_owner.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
            set_owner.restype = ctypes.c_long
        else:
            set_owner.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
            set_owner.restype = ctypes.c_ssize_t
        self._set_owner = set_owner

    @property
    def available(self):
        return self._user32 is not None

    def _host(self):
        if self._user32 is None:
            return None
        user32 = self._user32
        progman = user32.FindWindowW('Progman', None)
        if progman:
            defview = user32.FindWindowExW(progman, None, 'SHELLDLL_DefView', None)
            if defview:
                return int(defview)

        worker = user32.FindWindowExW(None, None, 'WorkerW', None)
        while worker:
            defview = user32.FindWindowExW(worker, None, 'SHELLDLL_DefView', None)
            if defview:
                return int(defview)
            worker = user32.FindWindowExW(None, worker, 'WorkerW', None)

        if progman:
            return int(progman)
        return None

    def attach(self):
        if self._user32 is None:
            return
        try:
            hwnd = int(self.window.winId())
        except (RuntimeError, TypeError):
            return
        if not hwnd:
            return

        host = self._host()
        if host is None:
            return

        owner = self._user32.GetWindow(hwnd, self.GW_OWNER)
        owner_value = int(owner) if owner else 0
        if owner_value != host:
            self._set_owner(hwnd, self.GWL_HWNDPARENT, host)
            self._host_hwnd = host
        elif self._host_hwnd is None:
            self._host_hwnd = host

        if not self._check_timer.isActive():
            self._check_timer.start()

    def detach_timers(self):
        self._check_timer.stop()

    def is_other_app_foreground(self):
        """前景窗口是否属于其他程序（桌面本身不算）。"""
        if self._user32 is None:
            return False
        user32 = self._user32
        foreground = user32.GetForegroundWindow()
        if not foreground:
            return False

        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(foreground, ctypes.byref(pid))
        if pid.value == os.getpid():
            return False

        name_buffer = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(foreground, name_buffer, 256)
        return name_buffer.value not in (
            'Progman', 'WorkerW', 'SHELLDLL_DefView', 'SysListView32',
        )

    def send_to_bottom(self):
        if self._user32 is None or not self.window.isVisible():
            return
        try:
            hwnd = int(self.window.winId())
        except (RuntimeError, TypeError):
            return
        if not hwnd:
            return
        self._user32.SetWindowPos(
            hwnd,
            self.HWND_BOTTOM,
            0, 0, 0, 0,
            self.SWP_NOMOVE | self.SWP_NOSIZE | self.SWP_NOACTIVATE | self.SWP_NOOWNERZORDER,
        )

    def _check_attachment(self):
        if self._user32 is None or not self.window.isVisible():
            return
        try:
            hwnd = int(self.window.winId())
        except (RuntimeError, TypeError):
            return
        if not hwnd:
            return

        host = self._host()
        if host is None:
            return
        owner = self._user32.GetWindow(hwnd, self.GW_OWNER)
        owner_value = int(owner) if owner else 0
        if (owner_value != host
                or self._host_hwnd is None
                or not self._user32.IsWindow(self._host_hwnd)):
            self._set_owner(hwnd, self.GWL_HWNDPARENT, host)
            self._host_hwnd = host

        if not self._user32.IsWindowVisible(hwnd):
            self._user32.ShowWindow(hwnd, self.SW_SHOWNOACTIVATE)


class RegionStatsClient:
    """登录 jdbendi.com 并获取 /api/stats/regions 数据。"""

    def __init__(self, api_url, username, password):
        url = (api_url or DEFAULT_API_URL).strip().rstrip('/')
        if url.endswith(API_PATH):
            # 配置里填的是完整 API 地址，登录地址从同一站点推导
            self.api_url = url
            self.login_url = url[:-len(API_PATH)] + '/api/login'
        else:
            # 兼容只填站点根地址的情况
            base = url.rstrip('/')
            self.api_url = base + API_PATH
            self.login_url = base + '/api/login'
        self.username = username
        self.password = password
        self.session = requests.Session()
        self.session.headers.update({'User-Agent': 'JdbendiDashboard/1.0'})

    def _login(self):
        resp = self.session.post(
            self.login_url,
            json={'username': self.username, 'password': self.password},
            timeout=10,
        )
        try:
            payload = resp.json()
        except ValueError:
            raise RuntimeError('登录接口返回异常 (HTTP %s)' % resp.status_code)
        if resp.status_code != 200 or not payload.get('success'):
            raise RuntimeError(payload.get('message') or '登录失败 (HTTP %s)' % resp.status_code)

    def fetch(self):
        resp = self.session.get(self.api_url, timeout=15)
        if resp.status_code == 401:
            self._login()
            resp = self.session.get(self.api_url, timeout=15)
        if resp.status_code != 200:
            try:
                message = resp.json().get('message') or ''
            except ValueError:
                message = ''
            raise RuntimeError(message or '请求失败 (HTTP %s)' % resp.status_code)
        payload = resp.json()
        if not payload.get('success'):
            raise RuntimeError(payload.get('message') or '接口返回失败')
        return payload


class FetchWorker(QThread):
    succeeded = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, client, parent=None):
        super().__init__(parent)
        self.client = client

    def run(self):
        try:
            self.succeeded.emit(self.client.fetch())
        except Exception as exc:
            self.failed.emit(str(exc))


class SettingsDialog(QDialog):
    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.setWindowTitle('仪表盘设置')
        self.setMinimumWidth(340)
        self.config = config

        layout = QFormLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(18, 18, 18, 18)

        self.site_edit = QLineEdit(config.get('api_url') or DEFAULT_CONFIG['api_url'])
        self.user_edit = QLineEdit(config.get('username') or '')
        self.pass_edit = QLineEdit(config.get('password') or '')
        self.pass_edit.setEchoMode(QLineEdit.Password)
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(10, 3600)
        self.interval_spin.setSuffix(' 秒')
        self.interval_spin.setValue(int(config.get('refresh_interval') or 60))

        layout.addRow('API 地址', self.site_edit)
        layout.addRow('用户名', self.user_edit)
        layout.addRow('密码', self.pass_edit)
        layout.addRow('刷新间隔', self.interval_spin)

        hint = QLabel('API 地址填完整 http 地址，如 https://jdbendi.com/api/stats/regions；账号密码用于登录，配置保存在本机 .env 文件')
        hint.setWordWrap(True)
        hint.setStyleSheet('color: #6b7280; font-size: 11px;')
        layout.addRow(hint)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText('保存')
        buttons.button(QDialogButtonBox.Cancel).setText('取消')
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def result_config(self):
        updated = dict(self.config)
        updated['api_url'] = self.site_edit.text().strip() or DEFAULT_CONFIG['api_url']
        updated['username'] = self.user_edit.text().strip()
        updated['password'] = self.pass_edit.text()
        updated['refresh_interval'] = self.interval_spin.value()
        return updated


class DashboardWidget(QWidget):
    def __init__(self, config, on_config_changed):
        super().__init__()
        self.config = config
        self.on_config_changed = on_config_changed
        self._drag_offset = QPoint()
        self._really_quit = False
        self._fetching = False
        self._worker = None
        self._on_desktop_layer = False
        self._desktop_hold_until = 0.0
        self._font_scale = min(ZOOM_MAX, max(ZOOM_MIN, float(config.get('font_scale') or 1.0)))
        self._zoom_visible = False
        self._custom_size = False
        self._resize_edges = None
        self._resize_start_global = None
        self._resize_start_geometry = None
        self._scaled_labels = []
        self._status_color = '#6b7280'
        self._last_refreshed_at = None
        self.region_values = {'24h': {}, '30d': {}}
        self._client = RegionStatsClient(
            config.get('api_url'), config.get('username'), config.get('password')
        )

        self.setWindowTitle('网站访客仪表盘')
        self.setWindowIcon(make_icon())
        self.setWindowFlags(
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setToolTip('拖动移动 · 拖四边/四角缩放 · 悬停后点右侧 +/− 调字号 · 右键更多操作')

        self._desktop_anchor = DesktopAnchor(self)
        self._desktop_settle_timer = QTimer(self)
        self._desktop_settle_timer.setInterval(500)
        self._desktop_settle_timer.timeout.connect(self._settle_to_desktop)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

        self._build_ui()
        self._build_zoom_panel()
        self._apply_font_scale()
        saved_size = config.get('size')
        if isinstance(saved_size, (list, tuple)) and len(saved_size) == 2:
            try:
                self._custom_size = True
                self.resize(
                    max(int(saved_size[0]), self.minimumWidth()),
                    max(int(saved_size[1]), self.minimumHeight()),
                )
            except (TypeError, ValueError):
                self._custom_size = False
        self._apply_position()

        # 悬停时显示右下侧 +/- 字号调节按钮
        self._hover_timer = QTimer(self)
        self._hover_timer.setInterval(120)
        self._hover_timer.timeout.connect(self._update_hover_state)
        self._hover_timer.start()

        # 底部计时器：显示距上次刷新已过去多久
        self._chrono_timer = QTimer(self)
        self._chrono_timer.setInterval(CHRONO_TICK_MS)
        self._chrono_timer.timeout.connect(self._update_chronometer)
        self._chrono_timer.start()
        self._update_chronometer()

        self.site_timer = QTimer(self)
        self.site_timer.timeout.connect(self.refresh_site_stats)
        self.site_timer.start(int(config.get('refresh_interval') or 60) * 1000)
        self.refresh_site_stats()

    # ---------- UI ----------
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 14, 18, 14)
        root.setSpacing(10)

        # 标题栏
        header = QHBoxLayout()
        header.addStretch()
        title = QLabel('网站访客')
        title.setObjectName('title')
        title.setAlignment(Qt.AlignCenter)
        self._scaled_labels.append((title, 10.5))
        header.addWidget(title)
        header.addStretch()
        close_btn = QPushButton('×')
        close_btn.setObjectName('iconBtn')
        close_btn.setToolTip('隐藏到托盘')
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.hide)
        self._scaled_labels.append((close_btn, 10.0))
        header.addWidget(close_btn)
        root.addLayout(header)

        # 24 小时
        root.addWidget(self._build_period_block('24 小时', '24h'))

        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet('background-color: rgba(0, 0, 0, 22);')
        root.addWidget(divider)

        # 30 天
        root.addWidget(self._build_period_block('30 天', '30d'))

        # 状态/错误文字不在小部件上显示，仅保留对象供内部记录状态
        self.site_status = QLabel(self)
        self.site_status.setObjectName('footnote')
        self.site_status.hide()

        # 底部计时器（距离上次刷新经过了多久）
        self.chronometer = QLabel('00:00')
        self.chronometer.setObjectName('ChronoLabel')
        self.chronometer.setAlignment(Qt.AlignCenter)
        self.chronometer.setFixedHeight(16)
        self._scaled_labels.append((self.chronometer, 9.0))
        root.addWidget(self.chronometer)

    def _build_period_block(self, title, period):
        """一个时间段区块：标题 + 四行，每行形如“杭州:9个”。"""
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        header = QLabel(title)
        header.setObjectName('periodHeader')
        header.setAlignment(Qt.AlignCenter)
        self._scaled_labels.append((header, 10.0))
        layout.addWidget(header)

        values = {}
        for scope, _name in SCOPES:
            row_lbl = QLabel()
            row_lbl.setObjectName('countRow')
            row_lbl.setAlignment(Qt.AlignCenter)
            row_lbl.setTextFormat(Qt.RichText)
            row_lbl.setText(self._format_count_html(scope, None))
            self._scaled_labels.append((row_lbl, 9.0))
            layout.addWidget(row_lbl)
            values[scope] = row_lbl

        self.region_values.setdefault(period, {}).update(values)
        return container

    def _format_count_html(self, scope, count):
        name = SCOPE_NAMES.get(scope, scope)
        value_text = '--' if count is None else '%s个' % count
        return (
            '<span style="color:#1565C0; font-weight:600;">%s:</span>'
            '<span style="color:#D32F2F; font-weight:700;">%s</span>'
        ) % (name, value_text)

    def _repolish(self, widget):
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def _set_status(self, text, color):
        self._status_color = color
        self.site_status.setText(text)
        self._update_status_style()
        self._repolish(self.site_status)

    def _update_status_style(self):
        self.site_status.setStyleSheet(
            'color: %s; font-size: %.1fpt;' % (self._status_color, max(5.0, 8.0 * self._font_scale))
        )

    # ---------- 字号调节（悬停 +/- 按钮，参考目录 HTTP 小部件） ----------
    def _build_zoom_panel(self):
        self.zoom_box = QWidget(self)
        self.zoom_box.setObjectName('ZoomPanel')
        self.zoom_box.setAttribute(Qt.WA_StyledBackground, True)
        self.zoom_box.setFixedSize(20, 44)
        zoom_layout = QVBoxLayout(self.zoom_box)
        zoom_layout.setContentsMargins(1, 1, 1, 1)
        zoom_layout.setSpacing(2)

        self.zoom_in_button = QToolButton(self.zoom_box)
        self.zoom_in_button.setObjectName('ZoomButton')
        self.zoom_in_button.setText('＋')
        self.zoom_in_button.setFixedSize(18, 18)
        self.zoom_in_button.setCursor(QCursor(Qt.PointingHandCursor))
        self.zoom_in_button.clicked.connect(lambda: self._change_font_scale(ZOOM_STEP))
        zoom_layout.addWidget(self.zoom_in_button)

        self.zoom_out_button = QToolButton(self.zoom_box)
        self.zoom_out_button.setObjectName('ZoomButton')
        self.zoom_out_button.setText('−')
        self.zoom_out_button.setFixedSize(18, 18)
        self.zoom_out_button.setCursor(QCursor(Qt.PointingHandCursor))
        self.zoom_out_button.clicked.connect(lambda: self._change_font_scale(-ZOOM_STEP))
        zoom_layout.addWidget(self.zoom_out_button)

        self.zoom_box.hide()

    def _position_zoom_panel(self):
        if not hasattr(self, 'zoom_box'):
            return
        self.zoom_box.move(
            max(0, self.width() - self.zoom_box.width() - 4),
            max(0, (self.height() - self.zoom_box.height()) // 2),
        )
        self.zoom_box.raise_()

    def _update_hover_state(self):
        if not self.isVisible():
            return
        inside = self.rect().contains(self.mapFromGlobal(QCursor.pos()))
        if inside and self.zoom_box.isVisible():
            inside = self.zoom_box.rect().contains(self.zoom_box.mapFromGlobal(QCursor.pos())) or inside
        if inside == self._zoom_visible:
            return
        self._zoom_visible = inside
        self.zoom_box.setVisible(inside)
        if inside:
            self._position_zoom_panel()
            self._update_zoom_buttons_state()

    def _update_zoom_buttons_state(self):
        self.zoom_out_button.setEnabled(self._font_scale > ZOOM_MIN + 1e-6)
        self.zoom_in_button.setEnabled(self._font_scale < ZOOM_MAX - 1e-6)
        percent = round(self._font_scale * 100)
        self.zoom_out_button.setToolTip('缩小字体（当前 %d%%）' % percent)
        self.zoom_in_button.setToolTip('放大字体（当前 %d%%）' % percent)

    def _change_font_scale(self, delta):
        new_scale = round(min(ZOOM_MAX, max(ZOOM_MIN, self._font_scale + delta)), 2)
        if abs(new_scale - self._font_scale) < 1e-6:
            return
        self._font_scale = new_scale
        self.config['font_scale'] = new_scale
        save_config(self.config)
        self._apply_font_scale()

    def _apply_font_scale(self):
        scale = self._font_scale
        for widget, base_pt in self._scaled_labels:
            widget.setStyleSheet('font-size: %.1fpt;' % max(5.0, base_pt * scale))
        self.chronometer.setFixedHeight(max(12, round(16 * scale)))
        self._update_status_style()
        self.layout().activate()
        min_size = self.layout().minimumSize()
        self.setMinimumSize(max(140, min_size.width()), max(100, min_size.height()))
        if not self._custom_size:
            hint = self.sizeHint()
            self.resize(
                max(220, int(round(BASE_WIDTH * scale)), hint.width()),
                max(100, hint.height()),
            )
        else:
            self.resize(
                max(self.width(), self.minimumWidth()),
                max(self.height(), self.minimumHeight()),
            )
        self._position_zoom_panel()
        self._update_zoom_buttons_state()

    # ---------- 网站数据 ----------
    def refresh_site_stats(self):
        if self._fetching:
            return
        if not self.config.get('username') or not self.config.get('password'):
            self._set_status('未配置网站账号，请右键小部件选择「设置…」填写登录信息', '#b45309')
            return
        self._fetching = True
        self._client = RegionStatsClient(
            self.config.get('api_url'),
            self.config.get('username'),
            self.config.get('password'),
        )
        self._worker = FetchWorker(self._client, self)
        self._worker.succeeded.connect(self._on_site_data)
        self._worker.failed.connect(self._on_site_error)
        self._worker.finished.connect(self._on_worker_done)
        self._worker.start()

    def _on_worker_done(self):
        self._fetching = False

    def _on_site_data(self, payload):
        data = payload.get('data') or {}
        for period in ('24h', '30d'):
            period_data = data.get(period) or {}
            for scope, label in self.region_values.get(period, {}).items():
                count = period_data.get(scope)
                label.setText(self._format_count_html(scope, count))

        generated_at = payload.get('generated_at')
        if generated_at:
            stamp = time.strftime('%H:%M:%S', time.localtime(generated_at / 1000))
            text = '数据更新于 %s · 每 %d 秒自动刷新' % (
                stamp, int(self.config.get('refresh_interval') or 60)
            )
        else:
            text = '数据已更新'
        if payload.get('ip_region_available') is False:
            text += '（归属地库未加载）'
        self._set_status(text, '#6b7280')

        # 刷新成功后底部计时器归零
        self._last_refreshed_at = time.monotonic()
        self._update_chronometer()

    def _on_site_error(self, message):
        self._set_status('网站数据获取失败：' + message, '#dc2626')

    def _update_chronometer(self):
        if self._last_refreshed_at is None:
            seconds = 0
        else:
            seconds = int(time.monotonic() - self._last_refreshed_at)
        self.chronometer.setText(self._format_elapsed(max(0, seconds)))

    @staticmethod
    def _format_elapsed(seconds):
        hours, remainder = divmod(seconds, 3600)
        minutes, secs = divmod(remainder, 60)
        if hours:
            return '%d:%02d:%02d' % (hours, minutes, secs)
        return '%02d:%02d' % (minutes, secs)

    # ---------- 设置 / 位置 ----------
    # ---------- 桌面层与窗口生命周期 ----------
    def show_dashboard(self):
        self._desktop_hold_until = time.monotonic() + 5.0
        self._on_desktop_layer = False
        self.show()
        # show 完成后再设置 owner，否则 Qt 会把 owner 清掉
        self._desktop_anchor.attach()
        self.raise_()

    def _settle_to_desktop(self):
        if (not self.isVisible()
                or self._on_desktop_layer
                or time.monotonic() < self._desktop_hold_until):
            return
        if self._desktop_anchor.is_other_app_foreground():
            self._desktop_anchor.send_to_bottom()
            self._on_desktop_layer = True

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.MouseButtonPress, QEvent.KeyPress, QEvent.Wheel):
            target = watched if isinstance(watched, QWidget) else None
            if target is not None:
                try:
                    if target is self or self.isAncestorOf(target):
                        self._desktop_hold_until = time.monotonic() + 6.0
                except RuntimeError:
                    pass
        return super().eventFilter(watched, event)

    def showEvent(self, event):
        super().showEvent(event)
        if self._desktop_hold_until <= time.monotonic():
            self._desktop_hold_until = time.monotonic() + 3.0
        QTimer.singleShot(0, self._desktop_anchor.attach)
        self._desktop_settle_timer.start()

    def hideEvent(self, event):
        self._desktop_settle_timer.stop()
        self._desktop_anchor.detach_timers()
        self._zoom_visible = False
        self.zoom_box.hide()
        super().hideEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_zoom_panel()

    def open_settings(self):
        dialog = SettingsDialog(self.config, self)
        if dialog.exec_() == QDialog.Accepted:
            self.config.update(dialog.result_config())
            save_config(self.config)
            self.site_timer.start(int(self.config.get('refresh_interval') or 60) * 1000)
            self.on_config_changed(self.config)
            self.refresh_site_stats()
        self.show_dashboard()

    def _apply_position(self):
        pos = self.config.get('pos')
        if isinstance(pos, list) and len(pos) == 2:
            try:
                self.move(int(pos[0]), int(pos[1]))
                return
            except (TypeError, ValueError):
                pass
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - self.width() - 24, screen.top() + 24)

    def set_always_on_top(self, checked):
        # 切换置顶会重建窗口，需要重新显示
        visible = self.isVisible()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, checked)
        if visible:
            self.show_dashboard()

    # ---------- 边角缩放 ----------
    EDGE_LEFT = 1
    EDGE_RIGHT = 2
    EDGE_TOP = 4
    EDGE_BOTTOM = 8

    def _edges_at(self, pos):
        edges = 0
        if pos.x() <= RESIZE_EDGE:
            edges |= self.EDGE_LEFT
        elif pos.x() >= self.width() - RESIZE_EDGE:
            edges |= self.EDGE_RIGHT
        if pos.y() <= RESIZE_EDGE:
            edges |= self.EDGE_TOP
        elif pos.y() >= self.height() - RESIZE_EDGE:
            edges |= self.EDGE_BOTTOM
        return edges

    def _update_cursor(self, pos):
        edges = self._edges_at(pos) if pos.x() >= 0 else 0
        if edges == 0:
            shape = Qt.OpenHandCursor
        elif edges in (self.EDGE_LEFT | self.EDGE_TOP,
                       self.EDGE_RIGHT | self.EDGE_BOTTOM):
            shape = Qt.SizeFDiagCursor
        elif edges in (self.EDGE_RIGHT | self.EDGE_TOP,
                       self.EDGE_LEFT | self.EDGE_BOTTOM):
            shape = Qt.SizeBDiagCursor
        elif edges & (self.EDGE_LEFT | self.EDGE_RIGHT):
            shape = Qt.SizeHorCursor
        else:
            shape = Qt.SizeVerCursor
        self.setCursor(QCursor(shape))

    def _perform_resize(self, global_pos):
        if (self._resize_edges is None
                or self._resize_start_global is None
                or self._resize_start_geometry is None):
            return
        start = self._resize_start_geometry
        dx = global_pos.x() - self._resize_start_global.x()
        dy = global_pos.y() - self._resize_start_global.y()
        min_width = self.minimumWidth()
        min_height = self.minimumHeight()

        x, y = start.x(), start.y()
        width, height = start.width(), start.height()
        right = start.x() + start.width()
        bottom = start.y() + start.height()

        if self._resize_edges & self.EDGE_LEFT:
            x = min(start.x() + dx, right - min_width)
            width = right - x
        elif self._resize_edges & self.EDGE_RIGHT:
            width = max(min_width, start.width() + dx)
        if self._resize_edges & self.EDGE_TOP:
            y = min(start.y() + dy, bottom - min_height)
            height = bottom - y
        elif self._resize_edges & self.EDGE_BOTTOM:
            height = max(min_height, start.height() + dy)

        self.setGeometry(x, y, width, height)

    # ---------- 事件 ----------
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            edges = self._edges_at(event.pos())
            if edges:
                self._resize_edges = edges
                self._resize_start_global = event.globalPos()
                self._resize_start_geometry = self.geometry()
                event.accept()
                return
            self._drag_offset = event.globalPos() - self.frameGeometry().topLeft()
            self.setCursor(QCursor(Qt.ClosedHandCursor))
            event.accept()

    def mouseMoveEvent(self, event):
        if self._resize_edges is not None and event.buttons() & Qt.LeftButton:
            self._perform_resize(event.globalPos())
            event.accept()
            return
        if event.buttons() & Qt.LeftButton and not self._drag_offset.isNull():
            self.move(event.globalPos() - self._drag_offset)
            event.accept()
            return
        if not event.buttons():
            self._update_cursor(event.pos())

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        refresh_action = menu.addAction('刷新(&S)')
        refresh_action.triggered.connect(self.refresh_site_stats)
        settings_action = menu.addAction('设置…')
        settings_action.triggered.connect(self.open_settings)
        restart_action = menu.addAction('重启(&R)')
        restart_action.triggered.connect(self.restart_app)
        menu.addSeparator()
        hide_action = menu.addAction('隐藏到托盘')
        hide_action.triggered.connect(self.hide)
        quit_action = menu.addAction('退出(&X)')
        quit_action.triggered.connect(self.quit_app)
        menu.exec_(event.globalPos())

    def mouseReleaseEvent(self, event):
        was_resizing = self._resize_edges is not None
        if event.button() == Qt.LeftButton and was_resizing:
            self._resize_edges = None
            self._resize_start_global = None
            self._resize_start_geometry = None
            self._custom_size = True
            self.config['size'] = [self.width(), self.height()]
            self.config['pos'] = [self.x(), self.y()]
            save_config(self.config)
            self._update_cursor(event.pos())
            event.accept()
            return
        if event.button() == Qt.LeftButton and not self._drag_offset.isNull():
            self.config['pos'] = [self.x(), self.y()]
            save_config(self.config)
            self._drag_offset = QPoint()
            self._update_cursor(event.pos())
            event.accept()

    def closeEvent(self, event):
        if self._really_quit:
            event.accept()
        else:
            # 关闭按钮只隐藏到托盘
            event.ignore()
            self.hide()

    def restart_app(self):
        """用当前 Python 解释器和相同参数启动一个新实例，然后退出当前实例。"""
        save_config(self.config)
        program = sys.executable
        script = os.path.abspath(__file__)
        started = False
        if program:
            try:
                started, _pid = QProcess.startDetached(
                    program, [script] + sys.argv[1:], APP_DIR
                )
            except Exception:
                started = False
        if not started:
            QMessageBox.warning(
                self, '无法重启',
                '未能启动新的程序实例，请手动重新打开 dashboard.py。'
            )
            return
        self.quit_app()

    def quit_app(self):
        self._really_quit = True
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(1500)
        self.close()
        QApplication.quit()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = self.rect().adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect.x(), rect.y(), rect.width(), rect.height(), 16, 16)
        gradient = QLinearGradient(0, 0, 0, self.height())
        gradient.setColorAt(0, QColor(255, 255, 255, 246))
        gradient.setColorAt(1, QColor(248, 250, 252, 246))
        painter.fillPath(path, gradient)
        pen = painter.pen()
        pen.setColor(QColor(0, 0, 0, 28))
        pen.setWidth(1)
        painter.setPen(pen)
        painter.drawPath(path)
        painter.end()


class DashboardApp:
    def __init__(self):
        self.app = QApplication(sys.argv)
        self.app.setQuitOnLastWindowClosed(False)
        self.app.setStyleSheet(CARD_STYLE)

        self.config = load_config()
        self.icon = make_icon()
        self.app.setWindowIcon(self.icon)

        self.widget = DashboardWidget(self.config, self._on_config_changed)
        self._setup_tray()
        self.widget.show_dashboard()

    def _setup_tray(self):
        self.tray = QSystemTrayIcon(self.icon, self.app)
        self.tray.setToolTip('网站访客仪表盘')

        menu = QMenu()
        toggle_action = QAction('显示 / 隐藏仪表盘', menu)
        toggle_action.triggered.connect(self.toggle_widget)
        menu.addAction(toggle_action)

        refresh_action = QAction('立即刷新', menu)
        refresh_action.triggered.connect(self.widget.refresh_site_stats)
        menu.addAction(refresh_action)

        settings_action = QAction('设置…', menu)
        settings_action.triggered.connect(lambda: (self.widget.show_dashboard(), self.widget.open_settings()))
        menu.addAction(settings_action)

        self.top_action = QAction('窗口置顶', menu)
        self.top_action.setCheckable(True)
        self.top_action.triggered.connect(self.widget.set_always_on_top)
        menu.addAction(self.top_action)

        restart_action = QAction('重启(&R)', menu)
        restart_action.triggered.connect(self.widget.restart_app)
        menu.addAction(restart_action)

        menu.addSeparator()
        quit_action = QAction('退出', menu)
        quit_action.triggered.connect(self.widget.quit_app)
        menu.addAction(quit_action)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.toggle_widget()

    def toggle_widget(self):
        if self.widget.isVisible():
            self.widget.hide()
        else:
            self.widget.show_dashboard()

    def _on_config_changed(self, config):
        if self.widget.isVisible():
            self.widget.show_dashboard()

    def run(self):
        return self.app.exec_()


def main():
    app = DashboardApp()
    sys.exit(app.run())


if __name__ == '__main__':
    main()
