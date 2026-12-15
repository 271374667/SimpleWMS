"""配置与日志初始化测试。"""

from __future__ import annotations

from pathlib import Path

import loguru
import pytest

from src.config import Config, Font, cfg


class TestConfig:
    def test_config_class_and_font_enum(self):
        config = Config()
        assert config.get(config.max_table_rows) in range(20, 501)
        assert all(str(f.value) for f in Font)
        assert Font.REGULAR.value.endswith("Alibaba-PuHuiTi-Regular.ttf")

    def test_fresh_config_defaults_and_missing_file_save(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        import src.config as config_module
        import src.core.constant as constant_module

        target = tmp_path / "config_missing.json"
        monkeypatch.setattr(constant_module, "CONFIG_FILE", target)
        source = Path(config_module.__file__).read_text(encoding="utf-8")
        namespace: dict[str, object] = {
            "__name__": "src.config_copy",
            "__file__": config_module.__file__,
        }
        exec(compile(source, config_module.__file__, "exec"), namespace)
        assert target.exists()
        fresh_cfg = namespace["cfg"]
        fresh_config_class = namespace["Config"]
        fresh_font = namespace["Font"]
        assert fresh_cfg.get(fresh_config_class.email_account) == ""
        assert fresh_cfg.get(fresh_config_class.email_secret_key) == ""
        assert fresh_cfg.get(fresh_config_class.max_table_rows) == 50
        assert fresh_cfg.get(fresh_config_class.log_rotation_days) == 7
        assert fresh_cfg.get(fresh_config_class.log_retention_days) == 30
        assert fresh_cfg.get(fresh_config_class.font) is fresh_font.REGULAR

    def test_set_storage_paths_persists(self, tmp_path: Path):
        cfg.set(cfg.storage_path, str(tmp_path / "s"))
        assert Path(cfg.get(cfg.storage_path)) == tmp_path / "s"
        cfg.set(cfg.max_table_rows, 80)
        assert cfg.get(cfg.max_table_rows) == 80


class TestLogInitialize:
    def test_initialize_adds_sink(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        import src.log_initialize as li

        target = tmp_path / "test.log"
        monkeypatch.setattr(li, "LOG_FILE", target)
        loguru.logger.remove()
        li.LogInitialize().initialize()
        loguru.logger.info("hello-log")
        loguru.logger.complete()
        assert target.exists()
        assert "hello-log" in target.read_text(encoding="utf-8", errors="ignore")
        loguru.logger.remove()
