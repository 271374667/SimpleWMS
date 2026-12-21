"""测试全局夹具。

负责在测试开始前隔离运行环境：离屏 Qt、临时数据库、临时配置与账号文件、
临时输出目录，以及屏蔽系统文件打开动作，确保不触碰项目根的真实运行数据。
"""

from __future__ import annotations

import itertools
import os
from datetime import datetime
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu")
os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.*=false")

import pytest
from loguru import logger
from sqlalchemy import create_engine

# 触发 src 包初始化（日志与资源），随后移除真实日志文件 sink，避免写入项目根 data/log/log.log
import src.config as _config_module  # noqa: F401

logger.remove()

import src.common.database as _db  # noqa: E402
from src.common.database.entity import model as _model  # noqa: E402
from src.config import cfg  # noqa: E402

_CONFIG_ITEM_NAMES = (
    "email_account",
    "email_secret_key",
    "max_table_rows",
    "home_retrieval_brand_count",
    "statistics_time_basis",
    "log_rotation_days",
    "log_retention_days",
    "backup_path",
    "backup_auto_enabled",
    "backup_retention_count",
    "storage_path",
    "retrieval_path",
    "auto_open_export_folder",
    "sound_enabled",
    "voice_enabled",
    "sound_volume",
    "voice_volume",
    "audio_output_device",
)


@pytest.fixture
def opened_paths(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """记录目录打开与资源管理器选中文件路径，避免测试真的打开资源管理器。"""
    calls: list[str] = []

    def _fake_startfile(path: object) -> None:
        calls.append(str(path))

    def _fake_popen(
        args: object, *unused_args: object, **unused_kwargs: object
    ) -> None:
        if isinstance(args, (list, tuple)) and len(args) >= 3 and args[1] == "/select,":
            calls.append(str(args[2]))

    import src.utils.export_folder_opener as opener_module

    monkeypatch.setattr(os, "startfile", _fake_startfile, raising=False)
    monkeypatch.setattr(opener_module.subprocess, "Popen", _fake_popen)
    return calls


@pytest.fixture(autouse=True)
def isolated_runtime(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    opened_paths: list[str],
) -> Path:
    """为每个测试提供独立的临时数据库、配置、账号与输出目录。"""
    # 1. 配置对象恢复到测试前状态，并把文件路径与各类目录指向临时目录
    original_values = {name: cfg.get(getattr(cfg, name)) for name in _CONFIG_ITEM_NAMES}
    original_file = getattr(cfg, "file", None)
    cfg.set(cfg.backup_auto_enabled, True)
    cfg.set(cfg.backup_retention_count, 30)
    cfg.set(cfg.auto_open_export_folder, False)

    output_dir = tmp_path / "output"
    storage_dir = output_dir / "storage"
    retrieval_dir = output_dir / "retrieval"
    backup_dir = tmp_path / "backup"
    log_dir = tmp_path / "log"
    for directory in (output_dir, storage_dir, retrieval_dir, backup_dir, log_dir):
        directory.mkdir(parents=True, exist_ok=True)

    cfg.file = tmp_path / "config.json"
    cfg.set(cfg.backup_path, str(backup_dir))
    cfg.set(cfg.storage_path, str(storage_dir))
    cfg.set(cfg.retrieval_path, str(retrieval_dir))

    # 2. 将账号文件指向临时路径
    import src.model.login_model as login_model_module

    account_file = tmp_path / "account.json"
    monkeypatch.setattr(login_model_module, "ACCOUNT_FILE", account_file)

    # 3. 为当前测试创建独立 SQLite 数据库，并将全局 Session 重新绑定
    import sqlite3

    from src.common.database.migrate.schema_version import (
        CURRENT_SCHEMA_VERSION,
        SchemaVersion,
    )

    db_file = tmp_path / "test.db"
    engine = create_engine(f"sqlite+pysqlite:///{db_file}", future=True)
    _model.Base.metadata.create_all(engine)
    metadata_conn = sqlite3.connect(str(db_file))
    try:
        SchemaVersion.ensure_metadata_tables(metadata_conn)
        SchemaVersion.write_version(metadata_conn, CURRENT_SCHEMA_VERSION)
        metadata_conn.commit()
    finally:
        metadata_conn.close()
    _db.Session.close()
    _db.Session.expunge_all()
    _db.Session.bind = engine
    monkeypatch.setattr(_db, "engine", engine)
    import src.core.constant as _constant_module

    monkeypatch.setattr(_constant_module, "DATABASE_FILE", db_file)

    yield tmp_path

    # 4. 清理数据库会话与配置
    try:
        _db.Session.rollback()
        _db.Session.close()
        _db.Session.expunge_all()
    except Exception:
        pass
    engine.dispose()
    for name, value in original_values.items():
        try:
            cfg.set(getattr(cfg, name), value)
        except Exception:
            pass
    cfg.file = original_file


@pytest.fixture
def session():
    """返回当前测试绑定的全局 SQLAlchemy Session。"""
    return _db.Session


@pytest.fixture
def ean13_of():
    """根据库存 id 生成 EAN13 的便捷函数。"""
    from src.common.database.utils.convert import EAN13Converter

    def _convert(item_id: int) -> str:
        return EAN13Converter.convert_id_to_ean13(item_id)

    return _convert


@pytest.fixture
def batch_factory(session):
    """创建批次记录的工厂夹具。"""
    counter = itertools.count(1001)
    from src.common.database.utils.convert import BatchConverter

    def _create(
        serial_number: str | None = None,
        *,
        batch_name: str | None = None,
        created_time: datetime | None = None,
        is_active: int = 1,
    ) -> _model.Batch:
        serial = serial_number or f"202401{next(counter) % 1000:03d}"
        name = batch_name or BatchConverter.convert_batch_serial_number_to_batch_name(
            serial
        )
        batch = _model.Batch(
            batch_serial_number=serial,
            batch_name=name,
            created_time=created_time or datetime.now(),
            is_active=is_active,
        )
        session.add(batch)
        session.commit()
        return batch

    return _create


@pytest.fixture
def wave_factory(session):
    """创建波次记录的工厂夹具。"""
    counter = itertools.count(1001)
    from src.common.database.utils.convert import WaveConverter

    def _create(
        serial_number: str | None = None,
        *,
        wave_name: str | None = None,
        created_time: datetime | None = None,
        is_active: int = 1,
    ) -> _model.Wave:
        serial = serial_number or f"20240101{next(counter) % 1000:03d}"
        name = wave_name or WaveConverter.convert_wave_serial_number_to_wave_name(
            serial
        )
        wave = _model.Wave(
            wave_serial_number=serial,
            wave_name=name,
            created_time=created_time or datetime.now(),
            is_active=is_active,
        )
        session.add(wave)
        session.commit()
        return wave

    return _create


@pytest.fixture
def inventory_factory(session, batch_factory, wave_factory):
    """创建库存记录的工厂夹具。"""

    def _create(
        *,
        item_name: str = "测试商品",
        brand: str = "测试品牌",
        price: float = 99.0,
        is_sold: int = 0,
        return_times: int = 0,
        batch: _model.Batch | None = None,
        wave: _model.Wave | None = None,
        item_id: int | None = None,
        is_active: int = 1,
    ) -> _model.Inventory:
        if batch is None:
            batch = batch_factory()
        kwargs: dict[str, object] = {
            "item_name": item_name,
            "brand": brand,
            "price": price,
            "is_sold": is_sold,
            "return_times": return_times,
            "batch": batch,
            "wave": wave,
            "is_active": is_active,
        }
        if item_id is not None:
            kwargs["id"] = item_id
        inventory = _model.Inventory(**kwargs)
        session.add(inventory)
        session.commit()
        return inventory

    return _create


def pytest_sessionfinish(session, exitstatus):
    """测试结束后停止模块导入时启动的图表本地服务。"""
    import sys

    pkg = sys.modules.get("src.common.plugins.chart_plugins")
    if pkg is not None:
        server = getattr(pkg, "server", None)
        if server is not None:
            try:
                server.stop()
            except Exception:
                pass
