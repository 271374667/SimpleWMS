"""UpdatePresenter 应用更新前备份行为测试。"""

from __future__ import annotations

from pathlib import Path

from src.presenter.update_presenter import UpdatePresenter


class FakeUpdateModel:
    def __init__(self) -> None:
        self.apply_calls: int = 0

    def apply_pending_update_and_restart(self) -> None:
        self.apply_calls += 1


class RecordingBackupManager:
    def __init__(self, path: Path, *, fail: bool = False) -> None:
        self.path = path
        self.fail = fail
        self.reasons: list[str] = []

    def create_backup(self, reason: str = "manual"):
        self.reasons.append(reason)
        if self.fail:
            raise RuntimeError("磁盘空间不足")
        return type("Info", (), {"path": self.path})()


class TestUpdatePresenterBackup:
    def test_creates_before_update_backup_then_applies(self, tmp_path: Path):
        model = FakeUpdateModel()
        backup = RecordingBackupManager(tmp_path / "before_update.db")
        presenter = UpdatePresenter(model, backup_manager=backup)  # type: ignore[arg-type]
        presenter._apply_update()
        assert backup.reasons == ["before_update"]
        assert model.apply_calls == 1

    def test_backup_failure_aborts_update(self, tmp_path: Path):
        model = FakeUpdateModel()
        backup = RecordingBackupManager(tmp_path / "before_update.db", fail=True)
        presenter = UpdatePresenter(model, backup_manager=backup)  # type: ignore[arg-type]
        presenter._apply_update()
        assert backup.reasons == ["before_update"]
        assert model.apply_calls == 0
