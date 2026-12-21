"""constant 目录创建函数测试。"""

from __future__ import annotations

from pathlib import Path


class TestConstant:
    def test_create_dir_creates_missing_and_skips_existing(
        self, tmp_path: Path, monkeypatch
    ):
        import src.core.constant as constant_module

        existing = tmp_path / "existing"
        existing.mkdir()
        missing = tmp_path / "missing" / "log"
        monkeypatch.setattr(constant_module, "BACKUP_DIR", existing)
        monkeypatch.setattr(constant_module, "LOG_DIR", missing)
        constant_module.create_dir()
        assert missing.exists()

    def test_output_and_runtime_data_roots(self):
        import src.core.constant as constant_module

        assert constant_module.OUTPUT_DIR == constant_module.DATA_ROOT / "output"
        assert constant_module.STORAGE_DIR == constant_module.OUTPUT_DIR / "storage"
        assert constant_module.RETRIEVE_DIR == constant_module.OUTPUT_DIR / "retrieval"
        assert constant_module.LOG_DIR == constant_module.DATA_DIR / "log"
        assert constant_module.BACKUP_DIR == constant_module.DATA_DIR / "backup"
        assert constant_module.UPDATE_CACHE_DIR.parent.parent == constant_module.DATA_DIR
