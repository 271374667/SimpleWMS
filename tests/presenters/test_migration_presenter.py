"""MigrationPresenter 启动迁移协调测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

import src.presenter.migration_presenter as migration_presenter_module
from src.common.database.migrate import Migrate
from src.model.migration_model import MigrationModel
from src.presenter.migration_presenter import MigrationPresenter
from tests.data.test_migrate import _create_v1_database, _FakeBackup


class SyncQThreadWithReturn:
    """同步执行的 QThreadWithReturn 替身。"""

    def __init__(self, func, *args, **kwargs) -> None:
        self._func = func
        self._args = args
        self._kwargs = kwargs
        self._done_callbacks: list = []
        self._failure_callbacks: list = []

    def add_done_callback(self, callback) -> None:
        self._done_callbacks.append(callback)

    def add_failure_callback(self, callback) -> None:
        self._failure_callbacks.append(callback)

    def start(self) -> None:
        try:
            result = self._func(*self._args, **self._kwargs)
        except Exception as exc:
            for callback in self._failure_callbacks:
                callback(exc)
            return
        for callback in self._done_callbacks:
            callback(result)


class FakeSignal:
    def __init__(self) -> None:
        self.slots: list = []

    def connect(self, slot) -> None:
        self.slots.append(slot)

    def emit(self, *args) -> None:
        for slot in self.slots:
            slot(*args)


class FakeDialog:
    instances: list["FakeDialog"] = []

    def __init__(self, parent=None) -> None:
        self.parent = parent
        self.open_backup_folder_requested = FakeSignal()
        self.exit_requested = FakeSignal()
        self.version_transition: tuple[int | None, int] | None = None
        self.progress_events: list = []
        self.failure: tuple[str, Path | None] | None = None
        self.fatal: tuple[str, str] | None = None
        self.busy = True
        self.accepted = False
        self.rejected = False
        FakeDialog.instances.append(self)

    def set_version_transition(self, current, target) -> None:
        self.version_transition = (current, target)

    def set_progress(self, progress) -> None:
        self.progress_events.append(progress)

    def show_failure(self, message, backup_path=None) -> None:
        self.failure = (message, backup_path)
        self.busy = False

    def show_fatal(self, title, message) -> None:
        self.fatal = (title, message)

    def set_busy(self, busy) -> None:
        self.busy = busy

    def accept(self) -> None:
        self.accepted = True
        self.busy = False

    def reject(self) -> None:
        self.rejected = True
        self.busy = False

    def exec(self) -> int:
        return 0


class FailingBackup:
    def create_backup(self) -> Path:
        raise RuntimeError("磁盘空间不足")


@pytest.fixture(autouse=True)
def patch_presenter(monkeypatch: pytest.MonkeyPatch):
    FakeDialog.instances = []
    monkeypatch.setattr(
        migration_presenter_module, "QThreadWithReturn", SyncQThreadWithReturn
    )
    monkeypatch.setattr(migration_presenter_module, "MigrationDialog", FakeDialog)


class TestMigrationPresenter:
    def test_up_to_date_returns_success_without_dialog(self, tmp_path: Path):
        db_file = tmp_path / "legacy.db"
        _create_v1_database(db_file)
        migrate = Migrate(
            database_file=db_file,
            backup_provider=_FakeBackup(tmp_path),
        )
        migrate.ensure_ready()
        presenter = MigrationPresenter(MigrationModel(migrate))
        outcome = presenter.run_startup_if_needed()
        assert outcome.succeeded is True
        assert outcome.result is None
        assert FakeDialog.instances == []

    def test_legacy_database_shows_dialog_and_migrates(self, tmp_path: Path):
        db_file = tmp_path / "legacy.db"
        _create_v1_database(db_file)
        backup = _FakeBackup(tmp_path)
        presenter = MigrationPresenter(
            MigrationModel(Migrate(database_file=db_file, backup_provider=backup))
        )
        outcome = presenter.run_startup_if_needed()
        assert outcome.succeeded is True
        assert outcome.result is not None
        assert outcome.result.status == "migrated"
        assert "v1 → v2" in (outcome.notice or "")
        assert backup.calls == 1
        dialog = FakeDialog.instances[0]
        assert dialog.version_transition == (1, 2)
        assert dialog.accepted is True
        assert dialog.failure is None

    def test_invalid_legacy_database_shows_fatal_and_stops_startup(
        self, tmp_path: Path
    ):
        db_file = tmp_path / "bad.db"
        _create_v1_database(db_file, drop_inventory_column="return_times")
        presenter = MigrationPresenter(
            MigrationModel(Migrate(database_file=db_file))
        )
        outcome = presenter.run_startup_if_needed()
        assert outcome.succeeded is False
        dialog = FakeDialog.instances[0]
        assert dialog.fatal is not None
        assert "return_times" in dialog.fatal[1]

    def test_backup_failure_shows_failure_dialog(self, tmp_path: Path):
        db_file = tmp_path / "legacy.db"
        _create_v1_database(db_file)
        presenter = MigrationPresenter(
            MigrationModel(
                Migrate(database_file=db_file, backup_provider=FailingBackup())
            )
        )
        outcome = presenter.run_startup_if_needed()
        assert outcome.succeeded is False
        assert "备份失败" in (outcome.error_message or "")
        dialog = FakeDialog.instances[0]
        assert dialog.failure is not None
        assert "备份失败" in dialog.failure[0]
        assert dialog.accepted is False
