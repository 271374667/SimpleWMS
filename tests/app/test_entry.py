"""SimpleWMS.py 启动入口测试。"""

from __future__ import annotations

import SimpleWMS as entry
from src.core.enums import AccountPermissionEnum


class FakeSignal:
    def __init__(self):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)

    def emit(self, *args):
        for slot in self.slots:
            slot(*args)


class FakeSplashWindow:
    calls = []

    @staticmethod
    def close_splash():
        FakeSplashWindow.calls.append("close")


class FakeApp:
    instances = []

    def __init__(self, args):
        self.args = args
        self.exec_count = 0
        self.fonts = []
        self.aboutToQuit = FakeSignal()
        self.event_filters = []
        FakeApp.instances.append(self)

    def setFont(self, font):
        self.fonts.append(font)

    def installEventFilter(self, filter_obj):
        self.event_filters.append(filter_obj)

    def exec(self):
        self.exec_count += 1
        return 0


class FakeWindow:
    def __init__(self):
        self.shown = False
        self.raised = False

    def show(self):
        self.shown = True

    def raise_(self):
        self.raised = True


class FakeMainPresenter:
    instances = []
    shutdown_calls = 0

    def __init__(self, permission, username="系统"):
        self.permission = permission
        self.username = username
        self.window = FakeWindow()
        FakeMainPresenter.instances.append(self)

    def get_view(self):
        return self.window

    def shutdown(self):
        FakeMainPresenter.shutdown_calls += 1


class FakeSplashView:
    instances = []

    def __init__(self):
        self.calls = []
        FakeSplashView.instances.append(self)

    def show(self):
        self.calls.append("show")

    def show_message(self, message):
        self.calls.append(("message", message))

    def finish(self, window):
        self.calls.append(("finish", window))

    def deleteLater(self):
        self.calls.append("deleteLater")


class FakeLoginView:
    def __init__(self):
        self.shown = False

    def show(self):
        self.shown = True


class FakeLoginPresenter:
    instances = []
    username = "viewer"

    def __init__(self):
        self.user_permission_signal = FakeSignal()
        self.view = FakeLoginView()
        FakeLoginPresenter.instances.append(self)

    def get_view(self):
        return self.view

    def get_current_username(self):
        return FakeLoginPresenter.username


class FakeMigrationOutcome:
    def __init__(self, succeeded=True, message=None):
        self.succeeded = succeeded
        self.error_message = message
        self.notice = None
        self.result = None


class FakeMigrationPresenter:
    instances = []
    outcome = FakeMigrationOutcome()

    def __init__(self):
        FakeMigrationPresenter.instances.append(self)

    def run_startup_if_needed(self):
        return FakeMigrationPresenter.outcome


class FakeSingleInstance:
    acquire_result = True
    acquire_calls = 0
    release_calls = 0

    @classmethod
    def acquire(cls) -> bool:
        cls.acquire_calls += 1
        return cls.acquire_result

    @classmethod
    def release(cls) -> None:
        cls.release_calls += 1


class FakeMessageBox:
    warnings = []

    @staticmethod
    def warning(parent, title, content):
        FakeMessageBox.warnings.append((parent, title, content))


class FakeBackupManager:
    auto_calls = 0
    raise_error = False

    def create_auto_backup_if_needed(self):
        FakeBackupManager.auto_calls += 1
        if FakeBackupManager.raise_error:
            raise RuntimeError("备份失败")


def _patch_common(monkeypatch):
    FakeSplashWindow.calls = []
    FakeApp.instances = []
    FakeMainPresenter.instances = []
    FakeMainPresenter.shutdown_calls = 0
    FakeSplashView.instances = []
    FakeLoginPresenter.instances = []
    FakeLoginPresenter.username = "viewer"
    FakeMigrationPresenter.instances = []
    FakeMigrationPresenter.outcome = FakeMigrationOutcome()
    FakeSingleInstance.acquire_result = True
    FakeSingleInstance.acquire_calls = 0
    FakeSingleInstance.release_calls = 0
    FakeMessageBox.warnings = []
    FakeBackupManager.auto_calls = 0
    FakeBackupManager.raise_error = False
    monkeypatch.setattr(entry, "SplashWindow", FakeSplashWindow)
    monkeypatch.setattr(entry, "QApplication", FakeApp)
    monkeypatch.setattr(entry, "MainPresenter", FakeMainPresenter)
    monkeypatch.setattr(entry, "SplashView", FakeSplashView)
    monkeypatch.setattr(entry, "LoginPresenter", FakeLoginPresenter)
    monkeypatch.setattr(entry, "MigrationPresenter", FakeMigrationPresenter)
    monkeypatch.setattr(entry, "SingleInstance", FakeSingleInstance)
    monkeypatch.setattr(entry, "QMessageBox", FakeMessageBox)
    monkeypatch.setattr(entry, "BackupManager", FakeBackupManager)


class TestEntry:
    def test_main_without_account_enters_admin(self, monkeypatch, tmp_path):
        _patch_common(monkeypatch)
        monkeypatch.setattr(entry, "ACCOUNT_FILE", tmp_path / "missing.json")
        entry.main()
        assert FakeSplashWindow.calls == ["close"]
        assert FakeLoginPresenter.instances == []
        assert len(FakeMainPresenter.instances) == 1
        assert (
            FakeMainPresenter.instances[0].permission
            == AccountPermissionEnum.Admin.value
        )
        window = FakeMainPresenter.instances[0].window
        assert window.shown and window.raised
        splash = FakeSplashView.instances[0]
        assert splash.calls[0] == "show"
        assert any(isinstance(c, tuple) and c[0] == "finish" for c in splash.calls)
        assert "deleteLater" in splash.calls
        assert FakeApp.instances[0].exec_count == 1
        # 退出事件会触发主 Presenter 的有序收尾
        FakeApp.instances[0].aboutToQuit.emit()
        assert FakeMainPresenter.shutdown_calls == 1

    def test_main_with_account_shows_login_and_callback_starts_app(
        self, monkeypatch, tmp_path
    ):
        _patch_common(monkeypatch)
        account_file = tmp_path / "account.json"
        account_file.write_text("{}", encoding="utf-8")
        monkeypatch.setattr(entry, "ACCOUNT_FILE", account_file)
        entry.main()
        assert len(FakeLoginPresenter.instances) == 1
        login = FakeLoginPresenter.instances[0]
        assert login.view.shown is True
        assert login.user_permission_signal.slots
        assert FakeMainPresenter.instances == []
        # 模拟登录成功回调进入主界面
        login.user_permission_signal.emit(AccountPermissionEnum.Viewer.value)
        assert len(FakeMainPresenter.instances) == 1
        assert (
            FakeMainPresenter.instances[0].permission
            == AccountPermissionEnum.Viewer.value
        )
        assert FakeMainPresenter.instances[0].username == "viewer"
        assert FakeMainPresenter.instances[0].window.shown
        assert FakeMainPresenter.instances[0].window.raised
        assert FakeApp.instances[0].exec_count == 1

    def test_second_instance_shows_warning_and_exits(self, monkeypatch, tmp_path):
        _patch_common(monkeypatch)
        FakeSingleInstance.acquire_result = False
        monkeypatch.setattr(entry, "ACCOUNT_FILE", tmp_path / "missing.json")
        entry.main()
        assert FakeMessageBox.warnings
        assert "已经在运行" in FakeMessageBox.warnings[0][2]
        assert FakeMainPresenter.instances == []
        assert FakeLoginPresenter.instances == []
        assert FakeApp.instances[0].exec_count == 0
