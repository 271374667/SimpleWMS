"""ORM 实体 repr、金额属性与建表职责测试。"""

from __future__ import annotations

import sys
import types
from pathlib import Path

from sqlalchemy import inspect


class TestModelEntity:
    def test_repr_methods(self, batch_factory, wave_factory, inventory_factory):
        batch = batch_factory("202401001")
        wave = wave_factory("20240101001")
        inv = inventory_factory(batch=batch, wave=wave)
        assert "Batch(" in repr(batch)
        assert "Wave(" in repr(wave)
        assert "Inventory(" in repr(inv)
        assert "created_by=" in repr(inv)

    def test_money_property_rounds_to_cents(self, inventory_factory):
        inv = inventory_factory(price=12.345)
        assert inv.price_cents == 1235
        assert inv.price == 12.35
        inv.price = "9.9"
        assert inv.price_cents == 990
        assert inv.price == 9.9

    def test_import_does_not_create_tables_when_database_file_missing(
        self, tmp_path: Path, monkeypatch
    ):
        import src.common.database.entity.model as model_module
        import src.core.constant as constant_module

        db_file = tmp_path / "brand_new.db"
        monkeypatch.setattr(constant_module, "DATABASE_FILE", db_file)
        source = Path(model_module.__file__).read_text(encoding="utf-8")
        copy_name = "src.common.database.entity.model_copy"
        fake_module = types.ModuleType(copy_name)
        fake_module.__file__ = model_module.__file__
        monkeypatch.setitem(sys.modules, copy_name, fake_module)
        namespace = fake_module.__dict__
        namespace.update({"__name__": copy_name, "__file__": model_module.__file__})
        exec(compile(source, model_module.__file__, "exec"), namespace)
        assert not db_file.exists()

    def test_migrate_creates_latest_schema_for_fresh_database(self, tmp_path: Path):
        from src.common.database.migrate import CURRENT_SCHEMA_VERSION, Migrate

        db_file = tmp_path / "fresh.db"
        result = Migrate(database_file=db_file).ensure_ready()
        assert result.status == "created"
        assert result.current_version == CURRENT_SCHEMA_VERSION
        engine = __import__("sqlalchemy").create_engine(f"sqlite:///{db_file}")
        try:
            tables = set(inspect(engine).get_table_names())
        finally:
            engine.dispose()
        assert {
            "batch",
            "wave",
            "inventory",
            "schema_version",
            "schema_migration_history",
        }.issubset(tables)
