"""MainPresenter 测试：三种权限主窗口装配与异常分支。"""

from __future__ import annotations

import pytest

from src.core.enums import AccountPermissionEnum
from src.presenter import database_presenter as dp_module
from src.presenter import home_presenter as hp_module
from src.presenter import main_presenter as mp
from src.presenter.main_presenter import MainPresenter
from src.view.main_view import MainView
from src.view.other_permission_users_gui.modify_view import ModifyView
from src.view.other_permission_users_gui.viewer_view import ViewerView
from tests.presenters.helpers import ImmediateQThreadWithReturn


class FakeSplash:
    def __init__(self):
        self.messages = []

    def show_message(self, message):
        self.messages.append(message)


@pytest.fixture
def fake_splash(monkeypatch):
    monkeypatch.setattr(mp, "SplashView", FakeSplash)
    monkeypatch.setattr(hp_module, "QThreadWithReturn", ImmediateQThreadWithReturn)
    monkeypatch.setattr(dp_module, "QThreadWithReturn", ImmediateQThreadWithReturn)


class TestMainPresenter:
    def test_admin_view(self, qapp, fake_splash):
        presenter = MainPresenter(AccountPermissionEnum.Admin)
        view = presenter.get_view()
        assert isinstance(view, MainView)
        assert hasattr(view, "homeInterface")
        assert hasattr(view, "storageInterface")
        assert hasattr(view, "retrievalInterface")
        assert hasattr(view, "returnInterface")
        assert presenter._return_presenter is not None
        assert presenter._storage_presenter is not None
        assert presenter._retrieval_presenter is not None
        panel_widths = {
            presenter._storage_presenter.get_view().get_operation_panel().width(),
            presenter._retrieval_presenter.get_view().get_operation_panel().width(),
            presenter._return_presenter.get_view().get_operation_panel().width(),
        }
        assert len(panel_widths) == 1
        assert hasattr(view, "databaseInterface")
        assert hasattr(view, "chartInterface")
        assert hasattr(view, "settingInterface")
        assert presenter.get_model() is not None
        assert presenter._splash_view.messages

    def test_viewer_view_constructs_only_required_presenters(self, qapp, fake_splash):
        presenter = MainPresenter(AccountPermissionEnum.Viewer)
        view = presenter.get_view()
        assert isinstance(view, ViewerView)
        assert view.homeInterface is not None
        assert view.databaseInterface is not None
        assert view.chartInterface is not None
        assert not hasattr(view, "storageInterface")
        # 按权限按需构造：查看者不会初始化入库/出库/设置模块
        assert presenter._home_presenter is not None
        assert presenter._database_presenter is not None
        assert presenter._chart_presenter is not None
        assert presenter._storage_presenter is None
        assert presenter._retrieval_presenter is None
        assert presenter._return_presenter is None
        assert presenter._setting_presenter is None

    def test_worker_view_constructs_only_required_presenters(self, qapp, fake_splash):
        presenter = MainPresenter(AccountPermissionEnum.Worker)
        view = presenter.get_view()
        assert isinstance(view, ModifyView)
        assert view.storageInterface is not None
        assert view.retrievalInterface is not None
        assert view.returnInterface is not None
        assert not hasattr(view, "homeInterface")
        assert presenter._storage_presenter is not None
        assert presenter._retrieval_presenter is not None
        assert presenter._return_presenter is not None
        assert (
            presenter._storage_presenter.get_view().get_operation_panel().width()
            == presenter._retrieval_presenter.get_view().get_operation_panel().width()
            == presenter._return_presenter.get_view().get_operation_panel().width()
        )
        assert presenter._home_presenter is None
        assert presenter._database_presenter is None
        assert presenter._chart_presenter is None
        assert presenter._setting_presenter is None

    def test_invalid_permission_raises(self, qapp, fake_splash):
        with pytest.raises(ValueError):
            MainPresenter(99)

    def test_match_default_branch_with_fake_enum(self, qapp, fake_splash, monkeypatch):
        """覆盖 match 的兜底 ValueError 分支（正常枚举转换会先拦截非法值）。"""
        sentinel = object()

        class CallableEnumMeta(type):
            def __call__(cls, value):
                return sentinel

        class FakeEnumClass(metaclass=CallableEnumMeta):
            Admin = AccountPermissionEnum.Admin
            Viewer = AccountPermissionEnum.Viewer
            Worker = AccountPermissionEnum.Worker

        monkeypatch.setattr(mp, "AccountPermissionEnum", FakeEnumClass)
        with pytest.raises(ValueError, match="错误的权限组"):
            MainPresenter(99)


class _CloseEvent:
    def __init__(self) -> None:
        self.accepted = False
        self.ignored = False

    def accept(self) -> None:
        self.accepted = True

    def ignore(self) -> None:
        self.ignored = True


class TestMainPresenterCloseGuard:
    def test_close_blocked_when_background_task_running(
        self, qapp, fake_splash, monkeypatch
    ):
        presenter = MainPresenter(AccountPermissionEnum.Admin)
        monkeypatch.setattr(
            presenter._storage_presenter,
            "has_running_background_tasks",
            lambda: True,
        )
        confirm_calls: list[list[str]] = []
        monkeypatch.setattr(
            presenter,
            "_confirm_force_close",
            lambda tasks: confirm_calls.append(list(tasks)) or False,
        )
        shutdown_calls: list[str] = []
        monkeypatch.setattr(
            presenter._storage_presenter,
            "shutdown_background_tasks",
            lambda: shutdown_calls.append("storage"),
        )

        assert presenter._handle_close_request() is False
        assert confirm_calls == [["入库提交/导出"]]
        assert shutdown_calls == []

    def test_confirm_force_close_shuts_down_all_presenters(
        self, qapp, fake_splash, monkeypatch
    ):
        presenter = MainPresenter(AccountPermissionEnum.Admin)
        confirm_calls: list[list[str]] = []
        monkeypatch.setattr(presenter, "_active_background_tasks", lambda: ["后台任务"])
        monkeypatch.setattr(
            presenter,
            "_confirm_force_close",
            lambda tasks: confirm_calls.append(list(tasks)) or True,
        )
        shutdown_labels: list[str] = []
        for label, child in (
            ("storage", presenter._storage_presenter),
            ("retrieval", presenter._retrieval_presenter),
            ("return", presenter._return_presenter),
            ("home", presenter._home_presenter),
            ("database", presenter._database_presenter),
            ("setting", presenter._setting_presenter),
        ):
            monkeypatch.setattr(
                child,
                "shutdown_background_tasks",
                lambda label=label: shutdown_labels.append(label),
            )

        assert presenter._handle_close_request() is True
        assert confirm_calls == [["后台任务"]]
        assert set(shutdown_labels) == {
            "storage",
            "retrieval",
            "return",
            "home",
            "database",
            "setting",
        }

    def test_view_close_event_uses_presenter_guard(
        self, qapp, fake_splash, monkeypatch
    ):
        presenter = MainPresenter(AccountPermissionEnum.Admin)
        monkeypatch.setattr(
            presenter._storage_presenter,
            "has_running_background_tasks",
            lambda: True,
        )
        monkeypatch.setattr(presenter, "_confirm_force_close", lambda tasks: False)
        event = _CloseEvent()
        presenter.get_view().closeEvent(event)
        assert event.ignored and not event.accepted

    def test_shutdown_without_tasks_allowed(self, qapp, fake_splash, monkeypatch):
        presenter = MainPresenter(AccountPermissionEnum.Admin)
        shutdown_calls: list[str] = []
        monkeypatch.setattr(
            presenter._home_presenter,
            "shutdown_background_tasks",
            lambda: shutdown_calls.append("home"),
        )
        assert presenter._handle_close_request() is True
        assert shutdown_calls == ["home"]
