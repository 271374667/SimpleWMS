import os
import sys
from pathlib import Path

# 打包后为只读资源根（PyInstaller onedir 的 _internal 目录），开发态为项目根目录
_IS_FROZEN = bool(getattr(sys, "frozen", False))
ROOT_DIR = (
    Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)).resolve()
    if _IS_FROZEN
    else Path(__file__).parent.parent.parent.resolve()
)
RESOURCE_DIR = ROOT_DIR

# 可写数据根：开发态保持项目根目录；冻结态放到 LocalAppData，避免 Velopack 更新替换 current 时丢失数据
# 可用环境变量 SIMPLEWMS_DATA_DIR 显式覆盖（本地模拟测试隔离数据时使用）
_DATA_ROOT_OVERRIDE = os.environ.get("SIMPLEWMS_DATA_DIR", "").strip()
if _DATA_ROOT_OVERRIDE:
    DATA_ROOT = Path(_DATA_ROOT_OVERRIDE).resolve()
elif _IS_FROZEN:
    _LOCAL_APP_DATA = os.environ.get("LOCALAPPDATA")
    _APP_DATA_BASE = (
        Path(_LOCAL_APP_DATA) if _LOCAL_APP_DATA else Path.home() / "AppData" / "Local"
    )
    DATA_ROOT = (_APP_DATA_BASE / "SimpleWMS").resolve()
else:
    DATA_ROOT = ROOT_DIR

SRC_DIR = RESOURCE_DIR / "src"
BACKUP_DIR = DATA_ROOT / "backup"
LOG_DIR = DATA_ROOT / "log"
ASSETS_DIR = RESOURCE_DIR / "assets"
IMAGES_DIR = ASSETS_DIR / "images"
UI_DIR = ASSETS_DIR / "ui"
FONT_DIR = ASSETS_DIR / "fonts"
SOUND_DIR = ASSETS_DIR / "sounds"
DATA_DIR = DATA_ROOT / "data"
TTS_MODEL_DIR = RESOURCE_DIR / "data" / "models" / "vits-zh-hf-fanchen-C"
TTS_CACHE_DIR = DATA_DIR / "cache" / "tts"
OUTPUT_DIR = DATA_ROOT / "output"
RETRIEVE_DIR = OUTPUT_DIR / "retrieval"
STORAGE_DIR = OUTPUT_DIR / "storage"
DATABASE_PLUGINS_DIR = SRC_DIR / "common" / "plugins" / "database_plugins"
PYECHART_ASSETS = ASSETS_DIR / "pyecharts_assets"  # 打包的时候需要将这个文件夹打包进去

# FILE
DATABASE_FILE = DATA_ROOT / "database.db"
CONFIG_FILE = DATA_ROOT / "config.json"
LOG_FILE = LOG_DIR / "log.log"
QRC_FILE = ASSETS_DIR / "resource.qrc"
QRC_PY_FILE = RESOURCE_DIR / "resource_rc.py"
SPLASH_IMAGE_PATH = IMAGES_DIR / "splash.png"
ACCOUNT_FILE = DATA_ROOT / "account.json"

# CHART
CHART_MIN_DISPLAY_COUNT = 1
CHART_DEFAULT_DISPLAY_COUNT = 10
CHART_MAX_DISPLAY_COUNT = 50

# FONT
BOLD_FONT = FONT_DIR / "Alibaba-PuHuiTi-Bold.ttf"
HEAVY_FONT = FONT_DIR / "Alibaba-PuHuiTi-Heavy.ttf"
LIGHT_FONT = FONT_DIR / "Alibaba-PuHuiTi-Light.ttf"
MEDIUM_FONT = FONT_DIR / "Alibaba-PuHuiTi-Medium.ttf"
REGULAR_FONT = FONT_DIR / "Alibaba-PuHuiTi-Regular.ttf"


# 创建文件夹
def create_dir():
    for dir_ in [BACKUP_DIR, LOG_DIR]:
        if not dir_.exists():
            dir_.mkdir(parents=True)


create_dir()
