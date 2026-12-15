"""ORM 实体 repr 与建表副作用测试。"""

from __future__ import annotations

import sys
import types
from pathlib import Path

from sqlalchemy import create_engine, inspect


class TestModelEntity:
    def test_repr_methods(self, batch_factory, wave_factory, inventory_factory):
        batch = batch_factory("202401001")
        wave = wave_factory("20240101001")
        inv = inventory_factory(batch=batch, wave=wave)
        assert "Batch(" in repr(batch)
        assert "Wave(" in repr(wave)
        assert "Inventory(" in repr(inv)

    def test_import_creates_tables_when_database_file_missing(
        self, tmp_path: Path, monkeypatch
    ):
        import src.common.database as db_module
        import src.common.database.entity.model as model_module
        import src.core.constant as constant_module

        db_file = tmp_path / "brand_new.db"
        engine = create_engine(f"sqlite+pysqlite:///{db_file}")
        monkeypatch.setattr(db_module, "engine", engine)
        monkeypatch.setattr(constant_module, "DATABASE_FILE", db_file)
        source = Path(model_module.__file__).read_text(encoding="utf-8")
        copy_name = "src.common.database.entity.model_copy"
        fake_module = types.ModuleType(copy_name)
        fake_module.__file__ = model_module.__file__
        monkeypatch.setitem(sys.modules, copy_name, fake_module)
        namespace = fake_module.__dict__
        namespace.update({"__name__": copy_name, "__file__": model_module.__file__})
        exec(compile(source, model_module.__file__, "exec"), namespace)
        assert db_file.exists()
        tables = set(inspect(engine).get_table_names())
        assert {"batch", "wave", "inventory"}.issubset(tables)
