"""
SimpleWMS 打包脚本

运行此脚本将使用 PyInstaller 打包项目。
打包流程：
  1. 动态生成 SimpleWMS.spec（含 Splash 配置）
  2. 调用 PyInstaller 进行打包
  3. 输出到 outputs/01_dist/ 目录（中间产物在 outputs/02_build/）

PyInstaller 的 Splash 功能会在解压阶段展示启动图，解压完成后
由 SplashWindow.close_splash() 关闭，再交接给程序自身的 SplashView。
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).parent.parent.resolve()
OUTPUTS_DIR = ROOT_DIR / "outputs"
DIST_DIR = OUTPUTS_DIR / "01_dist"
BUILD_DIR = OUTPUTS_DIR / "02_build"
SPEC_FILE = BUILD_DIR / "SimpleWMS.spec"
VERSION_INFO_FILE = BUILD_DIR / "version_info.txt"

APP_NAME = "SimpleWMS"
COMPANY_NAME = "PythonImporter"
AUTHOR_NAME = "PythonImporter"
COPYRIGHT = f"Copyright © 2026 {COMPANY_NAME}"
_VERSION_PATTERN = re.compile(r'^__version__\s*=\s*["\']([^"\']+)["\']', re.MULTILINE)
_SEMVER_PATTERN = re.compile(r"^(\d+)\.(\d+)\.(\d+)")


def _read_version(root: Path) -> str:
    """从 src/core/__init__.py 读取应用版本号。"""
    version_file = root / "src" / "core" / "__init__.py"
    content = version_file.read_text(encoding="utf-8")
    match = _VERSION_PATTERN.search(content)
    if match is None:
        raise SystemExit(f"未在 {version_file} 中找到 __version__ 定义")
    return match.group(1)


def _version_tuple(version: str) -> tuple[int, int, int, int]:
    """把三段式版本号转换为 Windows 版本资源使用的四段元组。"""
    match = _SEMVER_PATTERN.match(version)
    if match is None:
        raise SystemExit(f"版本号格式非法（应为 x.y.z）：{version}")
    major, minor, patch = (int(part) for part in match.groups())
    return major, minor, patch, 0


def _generate_version_info(version: str) -> str:
    """生成 PyInstaller 使用的 Windows 版本资源文件内容。"""
    major, minor, patch, build = _version_tuple(version)
    file_version = f"{major}.{minor}.{patch}.{build}"
    return f"""\
# UTF-8
# 此文件由 scripts/build.py 自动生成，请勿手动修改
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=({major}, {minor}, {patch}, {build}),
    prodvers=({major}, {minor}, {patch}, {build}),
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0),
  ),
  kids=[
    StringFileInfo(
      [
        StringTable(
          '041103B0',
          [
            StringStruct('CompanyName', {COMPANY_NAME!r}),
            StringStruct('FileDescription', {APP_NAME!r}),
            StringStruct('FileVersion', {file_version!r}),
            StringStruct('InternalName', {APP_NAME!r}),
            StringStruct('LegalCopyright', {COPYRIGHT!r}),
            StringStruct('OriginalFilename', {f"{APP_NAME}.exe"!r}),
            StringStruct('ProductName', {APP_NAME!r}),
            StringStruct('ProductVersion', {version!r}),
            StringStruct('Comments', {f"Author: {AUTHOR_NAME}"!r}),
          ],
        )
      ]
    ),
    VarFileInfo([VarStruct('Translation', [2052, 1200])]),
  ],
)
"""

# 与原 spec 保持一致的 UPX 排除列表
_UPX_EXCLUDE = [
    "api-ms-win-core-synch-l1-2-0.dll",
    "api-ms-win-core-namedpipe-l1-1-0.dll",
    "api-ms-win-core-synch-l1-1-0.dll",
    "api-ms-win-crt-private-l1-1-0.dll",
    "api-ms-win-core-profile-l1-1-0.dll",
    "api-ms-win-core-errorhandling-l1-1-0.dll",
    "api-ms-win-core-handle-l1-1-0.dll",
    "api-ms-win-core-string-l1-1-0.dll",
    "api-ms-win-core-processthreads-l1-1-0.dll",
    "api-ms-win-core-memory-l1-1-0.dll",
    "api-ms-win-core-heap-l1-1-0.dll",
    "api-ms-win-core-processthreads-l1-1-1.dll",
    "api-ms-win-core-file-l1-1-0.dll",
    "api-ms-win-core-timezone-l1-1-0.dll",
    "api-ms-win-core-libraryloader-l1-1-0.dll",
    "api-ms-win-core-rtlsupport-l1-1-0.dll",
    "api-ms-win-core-sysinfo-l1-1-0.dll",
    "api-ms-win-core-processenvironment-l1-1-0.dll",
    "api-ms-win-core-localization-l1-2-0.dll",
    "api-ms-win-core-console-l1-1-0.dll",
    "api-ms-win-core-debug-l1-1-0.dll",
    "api-ms-win-core-interlocked-l1-1-0.dll",
    "api-ms-win-core-file-l1-2-0.dll",
    "api-ms-win-core-util-l1-1-0.dll",
    "api-ms-win-core-file-l2-1-0.dll",
    "api-ms-win-core-datetime-l1-1-0.dll",
    "speedups.pyd",
    "api-ms-win-crt-conio-l1-1-0.dll",
    "api-ms-win-crt-filesystem-l1-1-0.dll",
    "api-ms-win-crt-heap-l1-1-0.dll",
    "api-ms-win-crt-stdio-l1-1-0.dll",
    "api-ms-win-crt-runtime-l1-1-0.dll",
    "api-ms-win-crt-time-l1-1-0.dll",
    "api-ms-win-crt-convert-l1-1-0.dll",
    "api-ms-win-crt-locale-l1-1-0.dll",
    "api-ms-win-crt-environment-l1-1-0.dll",
    "api-ms-win-crt-process-l1-1-0.dll",
    "api-ms-win-crt-math-l1-1-0.dll",
    "api-ms-win-crt-string-l1-1-0.dll",
    "api-ms-win-crt-utility-l1-1-0.dll",
    "python3.dll",
]


def _generate_spec(root: Path, version_info_file: Path) -> str:
    """根据当前项目根目录动态生成 spec 文件内容。"""
    # 转为字符串后再 repr，确保 spec 里得到纯字符串字面量而非 WindowsPath(...)
    entry = repr(str(root / "SimpleWMS.py"))
    version_info = repr(str(version_info_file))
    splash = repr(str(root / "assets" / "images" / "splash.png"))
    icon = repr(str(root / "assets" / "images" / "icons" / "area_chart.ico"))
    pyecharts = repr(str(root / "assets" / "pyecharts_assets"))
    sounds = repr(str(root / "assets" / "sounds"))
    tts_model = repr(str(root / "data" / "models" / "vits-zh-hf-fanchen-C"))

    upx_lines = ",\n        ".join(f"'{x}'" for x in _UPX_EXCLUDE)

    return f"""\
# -*- mode: python ; coding: utf-8 -*-
# 此文件由 scripts/build.py 自动生成，请勿手动修改

from PyInstaller.utils.hooks import collect_all

sherpa_datas, sherpa_binaries, sherpa_hiddenimports = collect_all('sherpa_onnx')
velopack_datas, velopack_binaries, velopack_hiddenimports = collect_all('velopack')

a = Analysis(
    [{entry}],
    pathex=[],
    binaries=sherpa_binaries + velopack_binaries,
    datas=[
        ({splash}, './assets/images/'),
        ({pyecharts}, './assets/pyecharts_assets/'),
        ({sounds}, './assets/sounds/'),
        ({tts_model}, './data/models/vits-zh-hf-fanchen-C/'),
        *sherpa_datas,
        *velopack_datas,
    ],
    hiddenimports=sherpa_hiddenimports + velopack_hiddenimports,
    hookspath=[],
    hooksconfig={{}},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

# Splash 在 PyInstaller 解压阶段展示启动图（pyi_splash 模块）
# 解压完成后由程序中的 SplashWindow.close_splash() 关闭，
# 再移交给程序自身的 SplashView。
splash = Splash(
    {splash},
    binaries=a.binaries,
    datas=a.datas,
    text_pos=None,
    text_size=12,
    minify_script=True,
    always_on_top=True,
)

exe = EXE(
    pyz,
    a.scripts,
    splash,
    [],
    exclude_binaries=True,
    name='SimpleWMS',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[{icon}],
    version={version_info},
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    splash.binaries,
    strip=False,
    upx=True,
    upx_exclude=[
        {upx_lines},
    ],
    name='SimpleWMS',
)
"""


def _check_requirements(root: Path) -> None:
    missing = []
    for path in [
        root / "SimpleWMS.py",
        root / "assets" / "images" / "splash.png",
        root / "assets" / "images" / "icons" / "area_chart.ico",
        root / "assets" / "pyecharts_assets",
        root / "assets" / "sounds",
        root / "data" / "models" / "vits-zh-hf-fanchen-C",
        root / "data" / "models" / "vits-zh-hf-fanchen-C" / "vits-zh-hf-fanchen-C.onnx",
    ]:
        if not path.exists():
            missing.append(path)
    if missing:
        for p in missing:
            print(f"  缺少: {p}")
        sys.exit(1)


def main() -> None:
    version = _read_version(ROOT_DIR)
    print("=" * 50)
    print(f"  {APP_NAME} 打包脚本  |  版本 v{version}")
    print("=" * 50)
    print(f"项目根目录: {ROOT_DIR}\n")

    _check_requirements(ROOT_DIR)
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    BUILD_DIR.mkdir(parents=True, exist_ok=True)

    # 生成版本资源与 spec 文件
    VERSION_INFO_FILE.write_text(_generate_version_info(version), encoding="utf-8")
    print(f"[1/2] 已生成版本信息文件: {VERSION_INFO_FILE}")
    spec_file = SPEC_FILE
    spec_file.write_text(_generate_spec(ROOT_DIR, VERSION_INFO_FILE), encoding="utf-8")
    print(f"[1/2] 已生成 spec 文件: {spec_file}")

    # 调用 PyInstaller（按规则统一输出到 outputs/01_dist 与 outputs/02_build）
    cmd = [
        sys.executable, "-m", "PyInstaller",
        str(spec_file),
        "--distpath", str(DIST_DIR),
        "--workpath", str(BUILD_DIR),
        "--noconfirm",
    ]
    print("[2/2] 运行 PyInstaller...\n")
    result = subprocess.run(cmd, cwd=str(ROOT_DIR))

    print()
    if result.returncode == 0:
        print(f"✓ 打包成功！输出目录: {DIST_DIR / 'SimpleWMS'}")
    else:
        print(f"✗ 打包失败，返回码: {result.returncode}")
        sys.exit(result.returncode)


if __name__ == "__main__":
    main()
