"""一键修改项目内所有出现版本号的位置。

使用方式：
    1. 修改下方 VERSION 常量为新的版本号（三段式，例如 ``1.1.1``）；
    2. 在项目根目录运行 ``uv run python scripts/change_version.py``。

更新范围：
    - ``src/core/__init__.py`` 的 ``__version__``（版本号唯一真源）
    - ``pyproject.toml`` 的 ``[project]`` 版本号
    - ``src/``、``tests/``、``scripts/``、``docs/`` 中出现的旧版本号字面量
"""

from __future__ import annotations

import re
from pathlib import Path

# 修改这里为新版本号后运行本脚本即可同步全部位置
VERSION = "1.10.12"


class VersionChanger:
    """同步项目内所有版本号出现位置。"""

    SEARCH_DIRS: tuple[str, ...] = ("src", "tests", "scripts", "docs")
    TEXT_SUFFIXES: frozenset[str] = frozenset(
        {".py", ".md", ".toml", ".txt", ".json", ".yml", ".yaml"}
    )
    SKIP_DIRS: frozenset[str] = frozenset(
        {"__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", ".venv"}
    )
    _SEMVER_PATTERN: re.Pattern[str] = re.compile(r"^\d+\.\d+\.\d+$")
    _VERSION_ASSIGN_PATTERN: re.Pattern[str] = re.compile(
        r'^(__version__\s*=\s*)["\']([^"\']+)["\']', re.MULTILINE
    )
    _PROJECT_VERSION_PATTERN: re.Pattern[str] = re.compile(
        r'^(version\s*=\s*)["\']([^"\']+)["\']', re.MULTILINE
    )

    def __init__(self, root: Path, version: str) -> None:
        """初始化版本同步器。

        Args:
            root: 项目根目录。
            version: 目标版本号，三段式数字格式。

        Raises:
            ValueError: 版本号不是三段式数字格式。
        """
        if self._SEMVER_PATTERN.match(version) is None:
            raise ValueError(f"版本号格式非法（应为 x.y.z）：{version}")
        self.root: Path = root
        self.version: str = version

    def run(self) -> None:
        """执行全部版本号更新。"""
        version_file = self.root / "src" / "core" / "__init__.py"
        old_version = self._read_current_version(version_file)

        changed_files: list[Path] = []
        changed_files.extend(self._update_version_file(version_file))
        changed_files.extend(self._update_pyproject())
        if old_version != self.version:
            changed_files.extend(self._replace_old_version_literals(old_version))

        if changed_files:
            for file_path in changed_files:
                print(f"已更新: {file_path.relative_to(self.root)}")
            print(f"版本号同步完成: {old_version} -> {self.version}")
        else:
            print(f"所有位置已是目标版本号: {self.version}")

    def _read_current_version(self, version_file: Path) -> str:
        """读取 ``src/core/__init__.py`` 中当前的版本号。"""
        if not version_file.exists():
            raise SystemExit(f"未找到版本号定义文件：{version_file}")
        content = version_file.read_text(encoding="utf-8")
        match = self._VERSION_ASSIGN_PATTERN.search(content)
        if match is None:
            raise SystemExit(f"未在 {version_file} 中找到 __version__ 定义")
        return match.group(2)

    def _update_version_file(self, version_file: Path) -> list[Path]:
        """更新 ``__version__`` 定义。"""
        content = version_file.read_text(encoding="utf-8")
        match = self._VERSION_ASSIGN_PATTERN.search(content)
        if match is None:
            raise SystemExit(f"未在 {version_file} 中找到 __version__ 定义")
        if match.group(2) == self.version:
            return []
        updated = self._VERSION_ASSIGN_PATTERN.sub(
            lambda m: f'{m.group(1)}"{self.version}"', content, count=1
        )
        version_file.write_text(updated, encoding="utf-8")
        return [version_file]

    def _update_pyproject(self) -> list[Path]:
        """更新 ``pyproject.toml`` 中的项目版本号。"""
        pyproject_file = self.root / "pyproject.toml"
        if not pyproject_file.exists():
            return []
        content = pyproject_file.read_text(encoding="utf-8")
        match = self._PROJECT_VERSION_PATTERN.search(content)
        if match is None:
            return []
        if match.group(2) == self.version:
            return []
        updated = self._PROJECT_VERSION_PATTERN.sub(
            lambda m: f'{m.group(1)}"{self.version}"', content, count=1
        )
        pyproject_file.write_text(updated, encoding="utf-8")
        return [pyproject_file]

    def _replace_old_version_literals(self, old_version: str) -> list[Path]:
        """把源码、测试、脚本与文档中的旧版本号字面量替换为新版本号。"""
        literal_pattern = re.compile(
            rf"(?<![\d.]){re.escape(old_version)}(?![\d.])"
        )
        changed_files: list[Path] = []
        excluded = {
            (self.root / "src" / "core" / "__init__.py").resolve(),
            (self.root / "pyproject.toml").resolve(),
            Path(__file__).resolve(),
        }
        for dir_name in self.SEARCH_DIRS:
            search_dir = self.root / dir_name
            if not search_dir.exists():
                continue
            for file_path in sorted(search_dir.rglob("*")):
                if not file_path.is_file():
                    continue
                if file_path.suffix.lower() not in self.TEXT_SUFFIXES:
                    continue
                if any(part in self.SKIP_DIRS for part in file_path.parts):
                    continue
                if file_path.resolve() in excluded:
                    continue
                try:
                    content = file_path.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    continue
                if literal_pattern.search(content) is None:
                    continue
                updated = literal_pattern.sub(self.version, content)
                if updated != content:
                    file_path.write_text(updated, encoding="utf-8")
                    changed_files.append(file_path)
        return changed_files


def main() -> None:
    """脚本入口。"""
    changer = VersionChanger(Path(__file__).parent.parent.resolve(), VERSION)
    changer.run()


if __name__ == "__main__":
    main()
