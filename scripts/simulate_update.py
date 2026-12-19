"""本地更新模拟脚本：无需上传 GitHub 即可验证 Velopack 增量更新完整链路。

流程：
    1. 复用（或构建）PyInstaller 输出目录 outputs/01_dist/SimpleWMS；
    2. 生成旧版本与补丁号 +1 的新版本两个 Velopack 便携包与更新包（自动生成增量包）；
    3. 把旧版本便携包解压到本地沙盒，并放入旧版本 full.nupkg 以启用增量更新；
    4. 以环境变量 SIMPLEWMS_UPDATE_SOURCE 指向本地发布目录启动旧版本；
    5. 在应用「设置 → 检查更新」中即可看到新版本、更新内容、增量包大小与发布日期，下载后重启生效。

示例：
    uv run python scripts/simulate_update.py              # 准备并启动模拟更新
    uv run python scripts/simulate_update.py --no-launch  # 只准备文件，不启动应用
    uv run python scripts/simulate_update.py --verify     # 验证旧版本是否已更新到新版本
"""

from __future__ import annotations

import argparse
import datetime
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent.resolve()
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import release as release_tool  # noqa: E402

ROOT_DIR = release_tool.ROOT_DIR
DIST_DIR = release_tool.DIST_DIR
DEFAULT_WORKSPACE = ROOT_DIR / "temp" / "0007_本地更新模拟"

# 与 src/model/update_model.py / src/core/constant.py 中保持一致（脚本不导入 src，避免触发应用初始化副作用）
UPDATE_SOURCE_ENV = "SIMPLEWMS_UPDATE_SOURCE"
DATA_DIR_ENV = "SIMPLEWMS_DATA_DIR"
MARKER_FILE_NAME = "本地更新模拟标记.txt"


def _clone_tree(source: Path, destination: Path) -> None:
    """以硬链接方式克隆目录（同一卷内很快），不支持时退回文件复制。"""
    if destination.exists():
        shutil.rmtree(destination)
    for current_dir, _dir_names, file_names in os.walk(source):
        relative_dir = Path(current_dir).relative_to(source)
        target_dir = destination / relative_dir
        target_dir.mkdir(parents=True, exist_ok=True)
        for file_name in file_names:
            source_file = Path(current_dir) / file_name
            target_file = target_dir / file_name
            try:
                os.link(source_file, target_file)
            except OSError:
                shutil.copy2(source_file, target_file)


def _find_launcher(portable_dir: Path) -> Path:
    """在便携版目录中寻找启动入口 exe（排除 Update.exe）。"""
    candidates = [
        portable_dir / f"{release_tool.PACK_TITLE}.exe",
        portable_dir / f"{release_tool.PACK_ID}.exe",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    for exe_file in sorted(portable_dir.glob("*.exe")):
        if exe_file.name.lower() != "update.exe":
            return exe_file
    raise SystemExit(f"便携版目录中未找到启动入口：{portable_dir}")


def _ensure_build(rebuild: bool) -> None:
    """确保 PyInstaller 构建产物存在。"""
    exe_path = DIST_DIR / release_tool.MAIN_EXE
    if rebuild or not exe_path.exists():
        release_tool.run_command(
            [sys.executable, str(ROOT_DIR / "scripts" / "build.py")],
            cwd=ROOT_DIR,
        )
    if not (DIST_DIR / release_tool.MAIN_EXE).exists():
        raise SystemExit(f"未找到构建产物：{DIST_DIR / release_tool.MAIN_EXE}")


def _prepare_workspace(workspace: Path) -> tuple[Path, Path]:
    """创建模拟工作区目录并清理上次的模拟输出。"""
    outputs_dir = workspace / "outputs"
    docs_dir = workspace / "docs"
    releases_dir = outputs_dir / "releases"
    portable_dir = outputs_dir / "portable"
    new_app_dir = outputs_dir / "app_new"
    for directory in (releases_dir, portable_dir, new_app_dir):
        if directory.exists():
            shutil.rmtree(directory)
    outputs_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)
    return releases_dir, new_app_dir


def _write_notes(path: Path, lines: list[str]) -> None:
    """写出带发布日期的模拟更新说明。"""
    date_text = datetime.date.today().isoformat()
    content = [f"发布日期：{date_text}", "", "## 更新内容", "", *lines]
    path.write_text("\n".join(content) + "\n", encoding="utf-8")


def _verify_updated(portable_dir: Path, new_version: str) -> bool:
    """检查便携版目录是否已经切换到新版本并包含标记文件。"""
    manifest_path = portable_dir / "current" / "sq.version"
    marker_path = portable_dir / "current" / MARKER_FILE_NAME
    if not manifest_path.exists():
        print(f"✗ 未找到版本清单：{manifest_path}")
        return False
    manifest = manifest_path.read_text(encoding="utf-8-sig", errors="replace")
    version_ok = f"<version>{new_version}</version>" in manifest
    marker_ok = marker_path.exists()
    print(f"版本清单已更新到 {new_version}: {'是' if version_ok else '否'}")
    print(f"新版本标记文件存在: {'是' if marker_ok else '否'}")
    if version_ok and marker_ok:
        print("✓ 本地增量更新验证通过！")
        return True
    print("✗ 尚未完成更新，请先在模拟应用中执行检查更新并重启。")
    return False


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="本地模拟 Velopack 增量更新（不访问 GitHub）",
    )
    parser.add_argument(
        "--workspace",
        type=Path,
        default=DEFAULT_WORKSPACE,
        help=f"模拟工作区目录（默认：{DEFAULT_WORKSPACE}）",
    )
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="强制重新运行 PyInstaller 构建",
    )
    parser.add_argument(
        "--no-launch",
        action="store_true",
        help="只准备模拟文件，不自动启动旧版本应用",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="验证模拟环境中的旧版本是否已更新到新版本",
    )
    return parser


def main() -> None:
    """模拟脚本入口。"""
    args = _build_parser().parse_args()
    workspace = args.workspace.resolve()
    outputs_dir = workspace / "outputs"
    releases_dir = outputs_dir / "releases"
    portable_dir = outputs_dir / "portable"

    old_version = release_tool.read_version(ROOT_DIR)
    new_version = release_tool.bump_patch_version(old_version)

    if args.verify:
        success = _verify_updated(portable_dir, new_version)
        sys.exit(0 if success else 1)

    _ensure_build(args.rebuild)
    releases_dir, _new_app_dir = _prepare_workspace(workspace)

    print("=" * 60)
    print("  SimpleWMS 本地增量更新模拟")
    print("=" * 60)
    print(f"旧版本: v{old_version}    新版本: v{new_version}")
    print(f"工作区: {workspace}")

    notes_old = outputs_dir / "release_notes_old.md"
    notes_new = outputs_dir / "release_notes_new.md"
    _write_notes(
        notes_old,
        [f"- 本地模拟旧版本 v{old_version}"],
    )
    _write_notes(
        notes_new,
        [
            f"- 本地模拟新版本 v{new_version}",
            "- 新增本地更新标记文件，用于确认更新已生效",
            "- 演示 Velopack 增量包下载、应用与重启流程",
        ],
    )

    release_tool.pack_release(
        ROOT_DIR,
        version=old_version,
        notes_path=notes_old,
        pack_dir=DIST_DIR,
        output_dir=releases_dir,
        no_installer=True,
        release_notes_label="[1/3] 打包旧版本（仅便携版 + 完整更新包）...",
    )

    # 注意：vpk pack 每次都会覆盖 <packId>-win-Portable.zip 为最新版本，
    # 因此必须在打包新版本之前先把旧版本便携包解压到模拟目录。
    portable_zip = (
        releases_dir
        / f"{release_tool.PACK_ID}-{release_tool.CHANNEL}-Portable.zip"
    )
    if not portable_zip.exists():
        raise SystemExit(f"未找到旧版本便携包：{portable_zip}")
    print(f"解压旧版本便携包到模拟环境: {portable_dir}")
    with zipfile.ZipFile(portable_zip) as archive:
        archive.extractall(portable_dir)

    packages_dir = portable_dir / "packages"
    packages_dir.mkdir(parents=True, exist_ok=True)
    old_full_package = releases_dir / f"{release_tool.PACK_ID}-{old_version}-full.nupkg"
    if not old_full_package.exists():
        raise SystemExit(f"未找到旧版本完整包：{old_full_package}")
    shutil.copy2(old_full_package, packages_dir / old_full_package.name)

    new_app_dir = outputs_dir / "app_new"
    print(f"[2/3] 准备新版本应用目录（硬链接克隆）: {new_app_dir}")
    _clone_tree(DIST_DIR, new_app_dir)
    (new_app_dir / MARKER_FILE_NAME).write_text(
        f"SimpleWMS 本地更新模拟：此文件由新版本 v{new_version} 带入。\n",
        encoding="utf-8",
    )

    release_tool.pack_release(
        ROOT_DIR,
        version=new_version,
        notes_path=notes_new,
        pack_dir=new_app_dir,
        output_dir=releases_dir,
        no_installer=True,
        release_notes_label="[3/3] 打包新版本并生成增量包...",
    )

    delta_package = releases_dir / f"{release_tool.PACK_ID}-{new_version}-delta.nupkg"
    launcher = _find_launcher(portable_dir)
    print()
    print("准备完成！")
    print(f"  旧版本（已安装到模拟便携目录）: v{old_version}")
    print(f"  新版本（更新源中可检测到）: v{new_version}")
    print(f"  本地更新源: {releases_dir}")
    if delta_package.exists():
        size_text = f"{delta_package.stat().st_size / 1024:.1f} KB"
        print(f"  增量包: {delta_package.name}（{size_text}）")
    else:
        print("  警告：未生成增量包，请检查发布目录与 vpk 日志")
    print("  验证更新结果: uv run python scripts/simulate_update.py --verify")
    print()

    if args.no_launch:
        print("已跳过启动应用（--no-launch）。可手动设置环境变量后启动：")
        print(f'  set {UPDATE_SOURCE_ENV}={releases_dir}')
        print(f'  set {DATA_DIR_ENV}={outputs_dir / "app_data"}')
        print(f'  "{launcher}"')
        return

    environment = os.environ.copy()
    environment[UPDATE_SOURCE_ENV] = str(releases_dir)
    environment[DATA_DIR_ENV] = str(outputs_dir / "app_data")
    print("正在启动旧版本应用……")
    print("请在应用「设置 → 检查更新」中体验增量更新，完成后重启即可切换到新版本。")
    subprocess.Popen([str(launcher)], cwd=str(portable_dir), env=environment)


if __name__ == "__main__":
    main()
