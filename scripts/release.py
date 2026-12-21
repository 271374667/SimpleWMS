"""SimpleWMS 发布脚本：构建应用并生成 Velopack 发布包与增量包。

运行示例：
    uv run python scripts/release.py                 # 构建 + 打包（含增量包与离线更新包）
    uv run python scripts/release.py --skip-build    # 复用 output/01_dist/SimpleWMS
    uv run python scripts/release.py --upload        # 打包后上传 GitHub Release
    uv run python scripts/release.py --notes-file release_notes.md

说明：
    1. 版本号唯一来源为 src/core/__init__.py 的 __version__；
    2. 默认生成可选安装位置的 MSI 安装包（--msi --instLocation Either），并移除一键 Setup.exe；
    3. vpk CLI 优先使用 PATH 中的 vpk，其次使用系统 dotnet 运行时运行
       bin/vpk/<velopack版本>/vpk.dll（缺失时自动从官方 GitHub Release 下载缓存）；
    4. 增量包由 vpk pack 根据输出目录中已有的历史版本自动生成；
       若输出目录没有上一版本完整包，脚本会自动尝试从 GitHub 下载上一版以生成增量包；
    5. 每次发布都会自动生成离线全量包与（存在增量包时的）离线增量包 zip。
"""

from __future__ import annotations

import argparse
import ctypes
import datetime
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from ctypes import wintypes
from pathlib import Path

ROOT_DIR = Path(__file__).parent.parent.resolve()
OUTPUT_DIR = ROOT_DIR / "output"
DIST_DIR = OUTPUT_DIR / "01_dist" / "SimpleWMS"
BUILD_DIR = OUTPUT_DIR / "02_build"
RELEASE_DIR = OUTPUT_DIR / "03_发布包"
VPK_CACHE_ROOT = ROOT_DIR / "bin" / "vpk"

GITHUB_REPO_URL = "https://github.com/271374667/SimpleWMS"
OFFLINE_FEED_NAME = "releases.win.json"
PACK_ID = "PythonImporter.SimpleWMS"
CHANNEL = "win"
RUNTIME = "win-x64"
MAIN_EXE = "SimpleWMS.exe"
PACK_TITLE = "SimpleWMS"
PACK_AUTHORS = "PythonImporter"
ICON_PATH = ROOT_DIR / "assets" / "images" / "icons" / "area_chart.ico"

_VERSION_PATTERN = re.compile(r'^__version__\s*=\s*["\']([^"\']+)["\']', re.MULTILINE)
_RELEASE_DATE_LINE = re.compile(
    r"^\s*发布日期\s*[:：]\s*\d{4}-\d{2}-\d{2}\s*$", re.MULTILINE
)
_SEMVER_PATTERN = re.compile(r"^(\d+)\.(\d+)\.(\d+)")


def read_version(root: Path) -> str:
    """从 src/core/__init__.py 读取应用版本号。

    Args:
        root: 项目根目录。

    Returns:
        __version__ 字符串。

    Raises:
        SystemExit: 未找到版本号定义。
    """
    version_file = root / "src" / "core" / "__init__.py"
    content = version_file.read_text(encoding="utf-8")
    match = _VERSION_PATTERN.search(content)
    if match is None:
        raise SystemExit(f"未在 {version_file} 中找到 __version__ 定义")
    return match.group(1)


def bump_patch_version(version: str) -> str:
    """把版本号补丁位加一（用于本地更新模拟生成新版本号）。

    Args:
        version: 形如 ``1.10.12`` 的版本号。

    Returns:
        补丁位加一后的版本号。

    Raises:
        ValueError: 版本号不是三段式数字格式。
    """
    match = _SEMVER_PATTERN.match(version)
    if match is None:
        raise ValueError(f"无法递增版本号：{version}")
    major, minor, patch = (int(part) for part in match.groups())
    return f"{major}.{minor}.{patch + 1}"


def _run_git(root: Path, args: list[str]) -> str | None:
    """执行 git 命令并返回标准输出，失败时返回 None。"""
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError:
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def _generate_notes_from_git(root: Path) -> str:
    """根据最近一次版本标签到 HEAD 的提交生成更新说明正文。"""
    latest_tag = _run_git(root, ["describe", "--tags", "--abbrev=0", "--match", "v*"])
    if latest_tag:
        commits = _run_git(
            root,
            ["log", "--pretty=format:- %s", "--no-merges", f"{latest_tag}..HEAD"],
        )
        if not (commits or "").strip():
            # 先打 tag 再发布时最新 tag 指向 HEAD，改取该 tag 自身的提交区间
            commits = _run_git(
                root,
                [
                    "log",
                    "--pretty=format:- %s",
                    "--no-merges",
                    f"{latest_tag}^..{latest_tag}",
                ],
            )
    else:
        commits = _run_git(
            root,
            ["log", "--pretty=format:- %s", "--no-merges", "-20"],
        )
    lines = [line for line in (commits or "").splitlines() if line.strip()]
    if not lines:
        lines = ["- 常规更新与问题修复"]
    commit_text = "\n".join(lines[:50])
    return f"## 更新内容\n\n{commit_text}"


def build_release_notes(
    root: Path,
    *,
    notes: str | None = None,
    notes_file: Path | None = None,
    release_date: str | None = None,
) -> str:
    """生成带发布日期行的 Markdown 更新说明。

    Args:
        root: 项目根目录。
        notes: 直接提供的内联更新说明。
        notes_file: 从文件读取的更新说明（优先级高于 notes）。
        release_date: 发布日期，默认今天。

    Returns:
        规范化后的更新说明文本。
    """
    if notes_file is not None:
        content = notes_file.read_text(encoding="utf-8-sig").strip()
    elif notes is not None:
        content = notes.strip()
    else:
        content = _generate_notes_from_git(root)

    date_text = release_date or datetime.date.today().isoformat()
    if _RELEASE_DATE_LINE.search(content) is None:
        content = f"发布日期：{date_text}\n\n{content}"
    return content.rstrip() + "\n"


def _dotnet_runtimes() -> list[int]:
    """返回本机已安装的 .NET 运行时主版本号列表（升序）。"""
    if shutil.which("dotnet") is None:
        return []
    try:
        result = subprocess.run(
            ["dotnet", "--list-runtimes"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError:
        return []
    if result.returncode != 0:
        return []
    majors: set[int] = set()
    for line in result.stdout.splitlines():
        match = re.match(r"Microsoft\.NETCore\.App\s+(\d+)\.", line.strip())
        if match is not None:
            majors.add(int(match.group(1)))
    return sorted(majors)


def _find_cached_vpk(cache_dir: Path, runtimes: list[int]) -> Path | None:
    """在缓存目录中查找与当前 .NET 运行时兼容的 vpk.dll。

    Note:
        vpk 会按 ``AppContext.BaseDirectory/../../../vendor`` 查找 update_x64.exe 等辅助文件，
        因此缓存目录必须保留 nupkg 内的 ``tools/netX.0/any`` 与同级 ``vendor`` 布局。
    """
    if not (cache_dir / "vendor" / "update_x64.exe").exists():
        return None
    candidates: list[tuple[int, Path]] = []
    for dll_file in cache_dir.glob("tools/net*/any/vpk.dll"):
        match = re.search(r"net(\d+)\.0", str(dll_file))
        if match is None:
            continue
        major = int(match.group(1))
        if major in runtimes:
            candidates.append((major, dll_file))
    if not candidates:
        return None
    return max(candidates)[1]


def _download_file(url: str, destination: Path) -> None:
    """下载文件并打印简单进度。"""
    request = urllib.request.Request(url, headers={"User-Agent": "SimpleWMS-Release"})
    with urllib.request.urlopen(request) as response:
        total_header = response.headers.get("Content-Length")
        total = int(total_header) if total_header and total_header.isdigit() else 0
        downloaded = 0
        last_reported = -10
        with open(destination, "wb") as file_obj:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                file_obj.write(chunk)
                downloaded += len(chunk)
                if total > 0:
                    percent = int(downloaded * 100 / total)
                    if percent >= last_reported + 10:
                        last_reported = percent
                        print(
                            f"  下载进度: {percent}% ({downloaded / 1024 / 1024:.1f} MB)"
                        )


def _velopack_version() -> str:
    """获取项目安装的 velopack Python 包版本，用于匹配 vpk CLI 版本。"""
    try:
        return importlib.metadata.version("velopack")
    except importlib.metadata.PackageNotFoundError:
        return "1.2.161"


def ensure_vpk(root: Path) -> list[str]:
    """确保 vpk CLI 可用并返回执行命令前缀。

    优先级：环境变量 VPK_PATH → PATH 中的 vpk → bin/vpk 缓存 → 自动下载官方 nupkg。

    Args:
        root: 项目根目录。

    Returns:
        启动 vpk 的命令前缀（例如 ``["dotnet", ".../vpk.dll"]``）。

    Raises:
        SystemExit: 缺少 dotnet 运行时或 vpk 运行环境不可用。
    """
    vpk_path_env = os.environ.get("VPK_PATH", "").strip()
    if vpk_path_env:
        vpk_file = Path(vpk_path_env)
        if vpk_file.exists():
            if vpk_file.suffix.lower() == ".dll":
                return ["dotnet", str(vpk_file)]
            return [str(vpk_file)]
        print(f"提示：环境变量 VPK_PATH 指向的文件不存在：{vpk_path_env}")

    which_vpk = shutil.which("vpk")
    if which_vpk:
        return [which_vpk]

    runtimes = _dotnet_runtimes()
    if not runtimes:
        raise SystemExit(
            "未找到 .NET 运行时，无法运行 vpk CLI。\n"
            "请安装 .NET 8 或更高版本运行时，或将 vpk 加入 PATH / 设置 VPK_PATH。"
        )

    version = _velopack_version()
    cache_dir = VPK_CACHE_ROOT / version
    cached_dll = _find_cached_vpk(cache_dir, runtimes)
    if cached_dll is not None:
        return ["dotnet", str(cached_dll)]

    if cache_dir.exists():
        shutil.rmtree(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    archive_path = cache_dir / f"vpk.{version}.nupkg"
    download_url = (
        f"https://github.com/velopack/velopack/releases/download/"
        f"{version}/vpk.{version}.nupkg"
    )
    print(f"未找到 vpk CLI，正在下载 {download_url}")
    print("首次下载约 140 MB，之后会缓存到 bin/vpk/ 目录。")
    try:
        _download_file(download_url, archive_path)
        with zipfile.ZipFile(archive_path) as archive:
            available_tfms: dict[int, str] = {}
            for name in archive.namelist():
                match = re.match(r"tools/net(\d+)\.0/any/", name)
                if match is not None:
                    available_tfms[int(match.group(1))] = (
                        f"tools/net{match.group(1)}.0/any/"
                    )
            compatible = [major for major in runtimes if major in available_tfms]
            if not compatible:
                raise SystemExit(
                    f"vpk {version} 需要 .NET 8/9/10 运行时，本机仅检测到：{runtimes}"
                )
            selected_major = max(compatible)
            prefix = available_tfms[selected_major]
            for member in archive.namelist():
                if member.endswith("/"):
                    continue
                if not (member.startswith(prefix) or member.startswith("vendor/")):
                    continue
                target = cache_dir / member
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as source, open(target, "wb") as dest:
                    shutil.copyfileobj(source, dest)
        cached_dll = _find_cached_vpk(cache_dir, runtimes)
        if cached_dll is None:
            raise SystemExit("解压 vpk 包失败：未找到可用的 vpk.dll")
        print(f"vpk CLI 已缓存到 {cache_dir}（net{selected_major}.0）")
    finally:
        if archive_path.exists():
            archive_path.unlink()
    return ["dotnet", str(cached_dll)]


def run_command(cmd: list[str], *, cwd: Path | None = None, check: bool = True) -> int:
    """执行外部命令并返回退出码。

    Args:
        cmd: 命令及参数列表。
        cwd: 工作目录。
        check: 非零退出码时是否终止脚本。

    Returns:
        子进程退出码。
    """
    print("$ " + " ".join(cmd))
    result = subprocess.run(cmd, cwd=str(cwd) if cwd is not None else None)
    if check and result.returncode != 0:
        raise SystemExit(f"命令执行失败（返回码 {result.returncode}）：{cmd[0]}")
    return result.returncode


def pack_release(
    root: Path,
    *,
    version: str,
    notes_path: Path,
    pack_dir: Path,
    output_dir: Path,
    pack_id: str = PACK_ID,
    channel: str = CHANNEL,
    no_portable: bool = False,
    no_installer: bool = False,
    shortcuts: str | None = None,
    release_notes_label: str | None = None,
) -> None:
    """调用 vpk pack 生成发布包与增量包。

    Args:
        root: 项目根目录。
        version: 发布版本号（SemVer）。
        notes_path: 更新说明 Markdown 文件。
        pack_dir: 待打包的应用目录。
        output_dir: 发布产物输出目录（同时用于发现历史版本以生成增量包）。
        pack_id: Velopack 包 ID。
        channel: 发布通道。
        no_portable: 是否跳过便携版压缩包。
        no_installer: 是否跳过安装包。
        shortcuts: 安装包快捷方式位置（如 ``None``）。
        release_notes_label: 仅用于日志展示的说明。
    """
    if no_portable and no_installer:
        raise SystemExit("--no-portable 与 --no-installer 不能同时使用")
    output_dir.mkdir(parents=True, exist_ok=True)
    vpk_cmd = ensure_vpk(root)
    cmd = [
        *vpk_cmd,
        "pack",
        "--packId",
        pack_id,
        "--packVersion",
        version,
        "--packDir",
        str(pack_dir),
        "--mainExe",
        MAIN_EXE,
        "--outputDir",
        str(output_dir),
        "--channel",
        channel,
        "--runtime",
        RUNTIME,
        "--releaseNotes",
        str(notes_path),
        "--packTitle",
        PACK_TITLE,
        "--packAuthors",
        PACK_AUTHORS,
        "--icon",
        str(ICON_PATH),
        "--delta",
        "BestSpeed",
        "--skipVeloAppCheck",
        "--msi",
        "--instLocation",
        "Either",
    ]
    if no_portable:
        cmd.append("--noPortable")
    if no_installer:
        cmd.append("--noInst")
    if shortcuts is not None:
        cmd.extend(["--shortcuts", shortcuts])
    if release_notes_label:
        print(release_notes_label)
    run_command(cmd, cwd=root)
    remove_one_click_installer(output_dir)
    patch_msi_install_dir(output_dir)


def remove_one_click_installer(release_dir: Path) -> None:
    """移除 Velopack 一键安装器并同步资产清单，仅保留可选安装位置的 MSI。

    Args:
        release_dir: 发布产物目录。
    """
    setup_path = release_dir / f"{PACK_ID}-{CHANNEL}-Setup.exe"
    if setup_path.exists():
        setup_path.unlink()
        print(f"已移除一键安装器: {setup_path.name}")
    assets_path = release_dir / f"assets.{CHANNEL}.json"
    if not assets_path.exists():
        return
    try:
        payload = json.loads(assets_path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError:
        return
    if not isinstance(payload, list):
        return
    filtered = [
        asset
        for asset in payload
        if not (
            isinstance(asset, dict)
            and asset.get("Type") == "Installer"
            and str(asset.get("RelativeFileName", "")).endswith("-Setup.exe")
        )
    ]
    if len(filtered) == len(payload):
        return
    assets_path.write_text(
        json.dumps(filtered, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )


def patch_msi_install_dir(release_dir: Path) -> Path | None:
    """为 Velopack 生成的 MSI 插入可选安装目录界面。

    Args:
        release_dir: 发布产物目录。

    Returns:
        被修改的 MSI 路径；不存在 MSI 时返回 None。
    """
    msi_path = release_dir / f"{PACK_ID}-{CHANNEL}.msi"
    if not msi_path.is_file():
        return None
    MsiInstallDirPatcher(msi_path).patch()
    print(f"已为 MSI 增加安装目录选择界面: {msi_path.name}")
    return msi_path


class MsiInstallDirPatcher:
    """给 Velopack MSI 增加安装目录选择对话框。"""

    _MSIDBOPEN_DIRECT: int = 2

    def __init__(self, msi_path: Path) -> None:
        self.msi_path: Path = msi_path
        self._msi: ctypes.CDLL = ctypes.WinDLL("msi")
        self._msi.MsiOpenDatabaseW.argtypes = [
            wintypes.LPCWSTR,
            ctypes.c_void_p,
            ctypes.POINTER(wintypes.ULONG),
        ]
        self._msi.MsiOpenDatabaseW.restype = wintypes.UINT
        self._msi.MsiDatabaseOpenViewW.argtypes = [
            wintypes.ULONG,
            wintypes.LPCWSTR,
            ctypes.POINTER(wintypes.ULONG),
        ]
        self._msi.MsiDatabaseOpenViewW.restype = wintypes.UINT
        self._msi.MsiViewExecute.argtypes = [wintypes.ULONG, wintypes.ULONG]
        self._msi.MsiViewExecute.restype = wintypes.UINT
        self._msi.MsiViewFetch.argtypes = [
            wintypes.ULONG,
            ctypes.POINTER(wintypes.ULONG),
        ]
        self._msi.MsiViewFetch.restype = wintypes.UINT
        self._msi.MsiRecordGetFieldCount.argtypes = [wintypes.ULONG]
        self._msi.MsiRecordGetFieldCount.restype = wintypes.UINT
        self._msi.MsiRecordGetStringW.argtypes = [
            wintypes.ULONG,
            wintypes.UINT,
            wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD),
        ]
        self._msi.MsiRecordGetStringW.restype = wintypes.UINT
        self._msi.MsiRecordIsNull.argtypes = [wintypes.ULONG, wintypes.UINT]
        self._msi.MsiRecordIsNull.restype = wintypes.BOOL
        self._msi.MsiCloseHandle.argtypes = [wintypes.ULONG]
        self._msi.MsiCloseHandle.restype = wintypes.UINT
        self._msi.MsiDatabaseCommit.argtypes = [wintypes.ULONG]
        self._msi.MsiDatabaseCommit.restype = wintypes.UINT

    def patch(self) -> None:
        """在 MSI 中插入安装目录选择页并接入原有安装向导流程。"""
        if self._fetch("SELECT * FROM Dialog WHERE Dialog='InstallDirDlg'"):
            return
        self._insert_dir_dialog()
        self._insert_dir_controls()
        self._insert_dir_events()
        self._reroute_existing_events()

    def _open_database(self) -> wintypes.ULONG:
        """以可写直连模式打开 MSI 数据库。"""
        handle = wintypes.ULONG()
        rc = self._msi.MsiOpenDatabaseW(
            str(self.msi_path),
            ctypes.c_void_p(self._MSIDBOPEN_DIRECT),
            ctypes.byref(handle),
        )
        if rc != 0:
            raise SystemExit(f"打开 MSI 失败（错误码 {rc}）：{self.msi_path}")
        return handle

    def _exec_sql(self, sql: str) -> None:
        """执行一条 MSI SQL 语句并提交。"""
        handle = self._open_database()
        try:
            view = wintypes.ULONG()
            rc = self._msi.MsiDatabaseOpenViewW(handle, sql, ctypes.byref(view))
            if rc != 0:
                raise SystemExit(f"打开 MSI 视图失败（错误码 {rc}）：{sql[:80]}")
            try:
                rc = self._msi.MsiViewExecute(view, 0)
                if rc != 0:
                    raise SystemExit(f"执行 MSI SQL 失败（错误码 {rc}）：{sql[:80]}")
            finally:
                self._msi.MsiCloseHandle(view)
            rc = self._msi.MsiDatabaseCommit(handle)
            if rc != 0:
                raise SystemExit(f"提交 MSI 修改失败（错误码 {rc}）")
        finally:
            self._msi.MsiCloseHandle(handle)

    def _fetch(self, sql: str) -> list[list[str | None]]:
        """查询 MSI 表并返回文本行。"""
        handle = self._open_database()
        rows: list[list[str | None]] = []
        try:
            view = wintypes.ULONG()
            rc = self._msi.MsiDatabaseOpenViewW(handle, sql, ctypes.byref(view))
            if rc != 0:
                raise SystemExit(f"打开 MSI 查询失败（错误码 {rc}）：{sql[:80]}")
            try:
                rc = self._msi.MsiViewExecute(view, 0)
                if rc != 0:
                    raise SystemExit(f"执行 MSI 查询失败（错误码 {rc}）：{sql[:80]}")
                while True:
                    record = wintypes.ULONG()
                    rc = self._msi.MsiViewFetch(view, ctypes.byref(record))
                    if rc != 0:
                        break
                    values: list[str | None] = []
                    for index in range(1, self._msi.MsiRecordGetFieldCount(record) + 1):
                        if self._msi.MsiRecordIsNull(record, index):
                            values.append(None)
                            continue
                        buffer = ctypes.create_unicode_buffer(8192)
                        size = wintypes.DWORD(8192)
                        self._msi.MsiRecordGetStringW(
                            record, index, buffer, ctypes.byref(size)
                        )
                        values.append(buffer.value)
                    rows.append(values)
                    self._msi.MsiCloseHandle(record)
            finally:
                self._msi.MsiCloseHandle(view)
        finally:
            self._msi.MsiCloseHandle(handle)
        return rows

    @staticmethod
    def _sql_value(value: str | None) -> str:
        """把值格式化为 MSI SQL 字面量。"""
        if value is None:
            return "NULL"
        return "'" + value.replace("'", "''") + "'"

    def _insert_control(
        self,
        control: str,
        control_type: str,
        x: int,
        y: int,
        width: int,
        height: int,
        attributes: int,
        prop: str | None,
        text: str | None,
        control_next: str | None,
    ) -> None:
        """向 InstallDirDlg 插入一个控件。"""
        values = [
            self._sql_value("InstallDirDlg"),
            self._sql_value(control),
            self._sql_value(control_type),
            str(x),
            str(y),
            str(width),
            str(height),
            str(attributes),
            self._sql_value(prop),
            self._sql_value(text),
            self._sql_value(control_next),
            "NULL",
        ]
        self._exec_sql(
            "INSERT INTO Control (Dialog_, Control, Type, X, Y, Width, Height, "
            "Attributes, Property, Text, Control_Next, Help) VALUES ("
            + ", ".join(values)
            + ")"
        )

    def _insert_dir_dialog(self) -> None:
        """插入安装目录选择对话框本体。"""
        self._exec_sql(
            "INSERT INTO Dialog (Dialog, HCentering, VCentering, Width, Height, "
            "Attributes, Title, Control_First, Control_Default, Control_Cancel) "
            "VALUES ('InstallDirDlg',50,50,370,270,7,'[MsiDlgTitle]',"
            "'DirEdit','Next','Cancel')"
        )

    def _insert_dir_controls(self) -> None:
        """插入目录选择页的全部控件。"""
        copied = {
            "BannerBitmap": "DirEdit",
            "BannerLine": None,
            "BottomLine": None,
            "Back": "Next",
            "Next": "Cancel",
            "Cancel": "BannerBitmap",
        }
        for row in self._fetch("SELECT * FROM Control WHERE Dialog_='InstallScopeDlg'"):
            control = row[1]
            if not isinstance(control, str) or control not in copied:
                continue
            values = row[1:]
            if len(values) < 11:
                continue
            ctype, x, y, width, height, attributes, prop, text, _next, help_ = (
                values[1],
                values[2],
                values[3],
                values[4],
                values[5],
                values[6],
                values[7],
                values[8],
                values[9],
                values[10],
            )
            self._exec_sql(
                "INSERT INTO Control (Dialog_, Control, Type, X, Y, Width, Height, "
                "Attributes, Property, Text, Control_Next, Help) VALUES ("
                + ", ".join(
                    [
                        self._sql_value("InstallDirDlg"),
                        self._sql_value(control),
                        self._sql_value(ctype if isinstance(ctype, str) else None),
                        str(x or 0),
                        str(y or 0),
                        str(width or 0),
                        str(height or 0),
                        str(attributes or 0),
                        self._sql_value(prop if isinstance(prop, str) else None),
                        self._sql_value(text if isinstance(text, str) else None),
                        self._sql_value(copied[control]),
                        self._sql_value(help_ if isinstance(help_, str) else None),
                    ]
                )
                + ")"
            )
        self._insert_control(
            "Title",
            "Text",
            15,
            6,
            220,
            15,
            196611,
            None,
            "选择安装位置",
            "DirEdit",
        )
        self._insert_control(
            "Description",
            "Text",
            25,
            23,
            320,
            30,
            196611,
            None,
            "选择 SimpleWMS 的安装位置，可直接输入路径，或单击“更改”选择文件夹。",
            "DirEdit",
        )
        self._insert_control(
            "DirLabel",
            "Text",
            25,
            170,
            320,
            15,
            196611,
            None,
            "安装位置：",
            "DirEdit",
        )
        self._insert_control(
            "DirEdit",
            "Edit",
            25,
            188,
            250,
            18,
            3,
            "INSTALLFOLDER",
            "[INSTALLFOLDER]",
            "ChangeDir",
        )
        self._insert_control(
            "ChangeDir",
            "PushButton",
            282,
            187,
            63,
            19,
            3,
            None,
            "更改...",
            "Back",
        )

    def _insert_dir_events(self) -> None:
        """插入目录选择页的导航、校验与浏览事件。"""
        events: list[tuple[str, str, str, str, int]] = [
            ("ChangeDir", "[_BrowseProperty]", "[WIXUI_INSTALLDIR]", "1", 1),
            ("ChangeDir", "SpawnDialog", "BrowseDlg", "1", 2),
            ("Next", "SetTargetPath", "INSTALLFOLDER", "1", 1),
            (
                "Next",
                "DoAction",
                "RustValidatePath",
                "NOT WIXUI_DONTVALIDATEPATH",
                2,
            ),
            (
                "Next",
                "SpawnDialog",
                "InvalidDirDlg",
                'NOT WIXUI_DONTVALIDATEPATH AND WIXUI_INSTALLDIR_VALID<>"1"',
                3,
            ),
            (
                "Next",
                "NewDialog",
                "VerifyReadyDlg",
                'NOT WIXUI_DONTVALIDATEPATH OR WIXUI_INSTALLDIR_VALID="1"',
                4,
            ),
            ("Back", "NewDialog", "InstallScopeDlg", "1", 1),
            ("Cancel", "SpawnDialog", "CancelDlg", "1", 1),
        ]
        for control, event, argument, condition, ordering in events:
            self._exec_sql(
                "INSERT INTO ControlEvent (Dialog_, Control_, Event, Argument, "
                "Condition, Ordering) VALUES ("
                + ", ".join(
                    [
                        self._sql_value("InstallDirDlg"),
                        self._sql_value(control),
                        self._sql_value(event),
                        self._sql_value(argument),
                        self._sql_value(condition),
                        str(ordering),
                    ]
                )
                + ")"
            )

    def _reroute_existing_events(self) -> None:
        """把原安装向导的作用域页与确认页接入新增的目录选择页。"""
        self._exec_sql(
            "DELETE FROM ControlEvent WHERE Dialog_='InstallScopeDlg' AND "
            "Control_='Next' AND Event='NewDialog' AND "
            "Argument='VerifyReadyDlg'"
        )
        self._exec_sql(
            "INSERT INTO ControlEvent (Dialog_, Control_, Event, Argument, "
            "Condition, Ordering) VALUES ('InstallScopeDlg','Next','NewDialog',"
            "'InstallDirDlg','1',8)"
        )
        self._exec_sql(
            "DELETE FROM ControlEvent WHERE Dialog_='VerifyReadyDlg' AND "
            "Control_='Back' AND Event='NewDialog' AND "
            "Argument='InstallScopeDlg' AND Condition='NOT Installed'"
        )
        self._exec_sql(
            "INSERT INTO ControlEvent (Dialog_, Control_, Event, Argument, "
            "Condition, Ordering) VALUES ('VerifyReadyDlg','Back','NewDialog',"
            "'InstallDirDlg','NOT Installed',1)"
        )


def create_offline_package(
    release_dir: Path,
    version: str,
    *,
    include_full: bool,
) -> Path:
    """为指定版本创建离线更新包 zip。

    Args:
        release_dir: 发布产物目录（包含 releases.win.json 与 nupkg）。
        version: 目标版本号。
        include_full: 是否把完整包 nupkg 一起放进离线包；为 False 时仅在
            当前版本存在增量包时生成只含增量包的离线包。

    Returns:
        生成的离线更新包路径。

    Raises:
        SystemExit: 发布清单或更新包文件缺失。
    """
    feed_path = release_dir / OFFLINE_FEED_NAME
    if not feed_path.exists():
        raise SystemExit(f"未找到发布清单：{feed_path}")
    try:
        payload = json.loads(feed_path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"发布清单不是有效 JSON：{feed_path}") from exc
    raw_assets = payload.get("Assets") if isinstance(payload, dict) else None
    if not isinstance(raw_assets, list):
        raise SystemExit(f"发布清单格式无效（缺少 Assets）：{feed_path}")
    target_assets = [
        asset
        for asset in raw_assets
        if isinstance(asset, dict)
        and str(asset.get("Version")) == version
        and asset.get("Type") in ("Full", "Delta")
    ]
    full_assets = [asset for asset in target_assets if asset.get("Type") == "Full"]
    if not full_assets:
        raise SystemExit(f"发布清单中未找到 v{version} 的完整包条目：{feed_path}")
    delta_assets: list[dict[str, object]] = []
    for asset in target_assets:
        if asset.get("Type") != "Delta":
            continue
        file_name = str(asset.get("FileName", ""))
        if file_name and (release_dir / file_name).is_file():
            delta_assets.append(asset)

    include_full_package = include_full or not delta_assets
    files_to_pack: list[Path] = []
    if include_full_package:
        full_file_name = str(full_assets[0].get("FileName", ""))
        full_file = release_dir / full_file_name
        if not full_file.is_file():
            raise SystemExit(f"未找到完整包文件：{full_file}")
        files_to_pack.append(full_file)
    for delta_asset in delta_assets:
        delta_file = release_dir / str(delta_asset.get("FileName", ""))
        if delta_file.is_file() and delta_file not in files_to_pack:
            files_to_pack.append(delta_file)

    feed_assets = [*full_assets, *delta_assets]
    variant = "full" if include_full_package else "delta"
    output_path = release_dir / f"{PACK_TITLE}-v{version}-offline-{variant}.zip"
    with zipfile.ZipFile(output_path, "w") as archive:
        archive.writestr(
            OFFLINE_FEED_NAME,
            json.dumps(
                {"Assets": feed_assets},
                ensure_ascii=False,
                indent=2,
            ),
            compress_type=zipfile.ZIP_DEFLATED,
        )
        for file_path in files_to_pack:
            archive.write(
                file_path,
                arcname=file_path.name,
                compress_type=zipfile.ZIP_STORED,
            )
    return output_path


def build_offline_packages(release_dir: Path, version: str) -> list[Path]:
    """生成指定版本的离线完整包与（存在增量包时的）离线增量包。

    Args:
        release_dir: 发布产物目录。
        version: 目标版本号。

    Returns:
        生成的离线更新包路径列表。
    """
    outputs = [create_offline_package(release_dir, version, include_full=True)]
    has_delta = (release_dir / f"{PACK_ID}-{version}-delta.nupkg").is_file()
    if has_delta:
        outputs.append(create_offline_package(release_dir, version, include_full=False))
    return outputs


def has_previous_release_package(release_dir: Path, version: str) -> bool:
    """判断发布目录中是否已有非当前版本的完整包（用于生成增量包）。

    Args:
        release_dir: 发布产物目录。
        version: 当前待发布版本号。

    Returns:
        存在至少一个其他版本的完整包时返回 True。
    """
    if not release_dir.exists():
        return False
    current_full_name = f"{PACK_ID}-{version}-full.nupkg"
    return any(
        path.is_file() and path.name != current_full_name
        for path in release_dir.glob(f"{PACK_ID}-*-full.nupkg")
    )


def upload_to_github(
    root: Path,
    *,
    version: str,
    release_dir: Path,
    repo_url: str,
    token: str,
) -> None:
    """把发布产物上传到 GitHub Releases 并发布。

    Args:
        root: 项目根目录。
        version: 版本号。
        release_dir: 发布产物目录。
        repo_url: GitHub 仓库地址。
        token: GitHub 访问令牌。
    """
    vpk_cmd = ensure_vpk(root)
    cmd = [
        *vpk_cmd,
        "upload",
        "github",
        "--outputDir",
        str(release_dir),
        "--channel",
        CHANNEL,
        "--repoUrl",
        repo_url,
        "--token",
        token,
        "--publish",
        "--merge",
        "--releaseName",
        f"SimpleWMS v{version}",
        "--tag",
        f"v{version}",
    ]
    run_command(cmd, cwd=root)


def download_previous_release(
    root: Path,
    *,
    release_dir: Path,
    repo_url: str,
    token: str | None,
) -> None:
    """从 GitHub 下载上一版发布包到输出目录，便于生成增量包。"""
    vpk_cmd = ensure_vpk(root)
    cmd = [
        *vpk_cmd,
        "download",
        "github",
        "--outputDir",
        str(release_dir),
        "--channel",
        CHANNEL,
        "--repoUrl",
        repo_url,
    ]
    if token:
        cmd.extend(["--token", token])
    exit_code = run_command(cmd, cwd=root, check=False)
    if exit_code != 0:
        print(
            "提示：未能从 GitHub 下载上一版发布包，将继续打包（可能无法生成增量包）。"
        )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="构建 SimpleWMS 并生成 Velopack 发布包与增量包",
    )
    parser.add_argument(
        "--skip-build",
        action="store_true",
        help="跳过 PyInstaller 构建，直接使用 output/01_dist/SimpleWMS",
    )
    parser.add_argument(
        "--no-portable",
        action="store_true",
        help="不生成便携版 zip（只生成安装包与更新包）",
    )
    parser.add_argument(
        "--notes",
        default=None,
        help="直接传入本版更新说明（Markdown）",
    )
    parser.add_argument(
        "--notes-file",
        type=Path,
        default=None,
        help="从 Markdown 文件读取更新说明",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=RELEASE_DIR,
        help=f"发布包输出目录（默认：{RELEASE_DIR}）",
    )
    parser.add_argument(
        "--download-previous",
        action="store_true",
        help="打包前先从 GitHub 下载上一版发布包，以便生成增量包",
    )
    parser.add_argument(
        "--upload",
        action="store_true",
        help="打包后上传到 GitHub Releases（读取 GITHUB_TOKEN/VPK_TOKEN）",
    )
    parser.add_argument(
        "--repo-url",
        default=GITHUB_REPO_URL,
        help=f"GitHub 仓库地址（默认：{GITHUB_REPO_URL}）",
    )
    return parser


def _resolve_token() -> str | None:
    """从环境变量读取 GitHub 令牌。"""
    for name in ("GITHUB_TOKEN", "GH_TOKEN", "VPK_TOKEN"):
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return None


def main() -> None:
    """发布脚本入口。"""
    args = _build_parser().parse_args()
    version = read_version(ROOT_DIR)
    release_dir = args.output_dir.resolve()
    token = _resolve_token()

    print("=" * 60)
    print(f"  SimpleWMS 发布脚本  |  版本 v{version}")
    print("=" * 60)
    print(f"项目根目录: {ROOT_DIR}")
    print(f"发布输出目录: {release_dir}")

    if not args.skip_build:
        run_command(
            [sys.executable, str(ROOT_DIR / "scripts" / "build.py")], cwd=ROOT_DIR
        )
    elif not (DIST_DIR / MAIN_EXE).exists():
        raise SystemExit(
            f"未找到打包产物 {DIST_DIR / MAIN_EXE}，请先运行 scripts/build.py 或去掉 --skip-build"
        )

    if args.download_previous or not has_previous_release_package(release_dir, version):
        release_dir.mkdir(parents=True, exist_ok=True)
        if not args.download_previous:
            print("发布目录中没有上一版本完整包，自动从 GitHub 下载以生成增量包……")
        download_previous_release(
            ROOT_DIR,
            release_dir=release_dir,
            repo_url=args.repo_url,
            token=token,
        )

    notes_text = build_release_notes(
        ROOT_DIR,
        notes=args.notes,
        notes_file=args.notes_file,
    )
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    notes_path = BUILD_DIR / f"release_notes_{version}.md"
    notes_path.write_text(notes_text, encoding="utf-8")
    print(f"更新说明已写入: {notes_path}")

    pack_release(
        ROOT_DIR,
        version=version,
        notes_path=notes_path,
        pack_dir=DIST_DIR,
        output_dir=release_dir,
        no_portable=args.no_portable,
    )
    offline_files = build_offline_packages(release_dir, version)

    if args.upload:
        if token is None:
            raise SystemExit(
                "上传 GitHub 需要设置环境变量 GITHUB_TOKEN（或 GH_TOKEN / VPK_TOKEN）"
            )
        upload_to_github(
            ROOT_DIR,
            version=version,
            release_dir=release_dir,
            repo_url=args.repo_url,
            token=token,
        )

    delta_files = sorted(release_dir.glob(f"{PACK_ID}-{version}-delta.nupkg"))
    print("\n发布完成！")
    print(f"  输出目录: {release_dir}")
    if delta_files:
        for delta_file in delta_files:
            print(
                f"  增量包: {delta_file.name} "
                f"({delta_file.stat().st_size / 1024 / 1024:.2f} MB)"
            )
    else:
        print("  未生成增量包（输出目录中没有可用的历史版本，或本次为首次发布）")
    if offline_files:
        print("\n离线更新包：")
        for offline_file in offline_files:
            size_mb = offline_file.stat().st_size / 1024 / 1024
            print(f"  {offline_file.name} ({size_mb:.2f} MB)")
        if not (release_dir / f"{PACK_TITLE}-v{version}-offline-delta.zip").exists():
            print(
                "  提示：未生成离线增量包（缺少当前版本增量包，请检查上一版本下载或打包结果）"
            )


if __name__ == "__main__":
    main()
