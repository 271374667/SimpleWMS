"""ExportFolderOpener 测试：打开导出目录并选中文件。"""

from __future__ import annotations

from pathlib import Path

from src.utils.export_folder_opener import ExportFolderOpener


class TestExportFolderOpener:
    def test_open_and_select_launches_explorer_with_select_flag(
        self, tmp_path: Path, monkeypatch
    ):
        export_file = tmp_path / "入库 导出.xlsx"
        export_file.write_text("data", encoding="utf-8")
        calls: list[list[str]] = []
        monkeypatch.setattr(
            "src.utils.export_folder_opener.subprocess.Popen",
            lambda args, *unused_args, **unused_kwargs: calls.append(list(args)),
        )
        assert ExportFolderOpener.open_and_select(export_file) is True
        assert calls == [["explorer.exe", "/select,", str(export_file)]]

    def test_open_and_select_handles_empty_and_os_error(
        self, tmp_path: Path, monkeypatch
    ):
        assert ExportFolderOpener.open_and_select(None) is False
        assert ExportFolderOpener.open_and_select("") is False

        def fail_popen(*args: object, **kwargs: object) -> None:
            raise OSError("explorer 不可用")

        monkeypatch.setattr(
            "src.utils.export_folder_opener.subprocess.Popen", fail_popen
        )
        export_file = tmp_path / "导出.xlsx"
        export_file.write_text("data", encoding="utf-8")
        assert ExportFolderOpener.open_and_select(export_file) is False

    def test_open_if_enabled_respects_switch(self, tmp_path: Path, monkeypatch):
        export_file = tmp_path / "导出.xlsx"
        export_file.write_text("data", encoding="utf-8")
        calls: list[str] = []
        monkeypatch.setattr(
            "src.utils.export_folder_opener.os.startfile",
            lambda path: calls.append(str(path)),
            raising=False,
        )
        assert ExportFolderOpener.open_if_enabled(export_file, False) is False
        assert calls == []
        assert ExportFolderOpener.open_if_enabled(None, True) is False
        assert ExportFolderOpener.open_if_enabled(export_file, True) is True
        assert calls == [str(tmp_path)]
