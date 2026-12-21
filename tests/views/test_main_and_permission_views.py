"""MainView / ViewerView / ModifyView 测试。"""

from __future__ import annotations

from types import SimpleNamespace

from PySide6.QtWidgets import QWidget

from src.core import __version__
from src.view import main_view as main_view_module
from src.view.other_permission_users_gui import modify_view as modify_view_module
from src.view.other_permission_users_gui import viewer_view as viewer_view_module
from src.view.main_view import MainView
from src.view.other_permission_users_gui.modify_view import ModifyView
from src.view.other_permission_users_gui.viewer_view import ViewerView


def _page(name: str) -> QWidget:
    widget = QWidget()
    widget.setObjectName(name)
    return widget


class FakeEvent:
    def __init__(self):
        self.accepted = False
        self.ignored = False

    def accept(self):
        self.accepted = True

    def ignore(self):
        self.ignored = True


class TestMainView:
    def test_navigation_window_and_close_event(self, qapp, monkeypatch):
        stops = []
        monkeypatch.setattr(
            main_view_module, "server", SimpleNamespace(stop=lambda: stops.append(True))
        )
        home = _page("home")
        storage = _page("storage")
        retrieval = _page("retrieval")
        return_page = _page("return")
        database = _page("database")
        chart = _page("chart")
        setting = _page("setting")
        view = MainView(home, storage, retrieval, return_page, database, chart, setting)
        assert view.homeInterface is home
        assert view.storageInterface is storage
        assert view.retrievalInterface is retrieval
        assert view.returnInterface is return_page
        assert view.databaseInterface is database
        assert view.chartInterface is chart
        assert view.settingInterface is setting
        assert view.windowTitle() == f"SimpleWMS v{__version__}"
        assert view.width() == 1100 and view.height() == 800
        event = FakeEvent()
        view.closeEvent(event)
        assert event.accepted and stops == [True]

    def test_close_guard_can_block_or_allow_close(self, qapp, monkeypatch):
        stops = []
        monkeypatch.setattr(
            main_view_module, "server", SimpleNamespace(stop=lambda: stops.append(True))
        )
        pages = [
            _page(name)
            for name in (
                "home",
                "storage",
                "retrieval",
                "return",
                "database",
                "chart",
                "setting",
            )
        ]
        view = MainView(*pages)
        guard_calls = []
        view.set_close_guard(lambda: guard_calls.append("called") or False)
        blocked = FakeEvent()
        view.closeEvent(blocked)
        assert blocked.ignored and not blocked.accepted
        assert stops == []
        assert guard_calls == ["called"]

        view.set_close_guard(lambda: True)
        allowed = FakeEvent()
        view.closeEvent(allowed)
        assert allowed.accepted and not allowed.ignored
        assert stops == [True]


class TestViewerView:
    def test_navigation_and_close(self, qapp, monkeypatch):
        stops = []
        monkeypatch.setattr(
            viewer_view_module,
            "server",
            SimpleNamespace(stop=lambda: stops.append(True)),
        )
        view = ViewerView(_page("home"), _page("database"), _page("chart"))
        assert view.homeInterface is not None
        assert view.databaseInterface is not None
        assert view.chartInterface is not None
        assert view.windowTitle() == f"SimpleWMS v{__version__}"
        event = FakeEvent()
        view.closeEvent(event)
        assert event.accepted and stops == [True]

    def test_close_guard_blocks_close(self, qapp, monkeypatch):
        stops = []
        monkeypatch.setattr(
            viewer_view_module,
            "server",
            SimpleNamespace(stop=lambda: stops.append(True)),
        )
        view = ViewerView(_page("home"), _page("database"), _page("chart"))
        view.set_close_guard(lambda: False)
        event = FakeEvent()
        view.closeEvent(event)
        assert event.ignored and not event.accepted
        assert stops == []


class TestModifyView:
    def test_navigation_and_close(self, qapp, monkeypatch):
        stops = []
        monkeypatch.setattr(
            modify_view_module,
            "server",
            SimpleNamespace(stop=lambda: stops.append(True)),
        )
        view = ModifyView(_page("storage"), _page("retrieval"), _page("return"))
        assert view.storageInterface is not None
        assert view.retrievalInterface is not None
        assert view.returnInterface is not None
        assert view.windowTitle() == f"SimpleWMS v{__version__}"
        event = FakeEvent()
        view.closeEvent(event)
        assert event.accepted and stops == [True]

    def test_close_guard_blocks_close(self, qapp, monkeypatch):
        stops = []
        monkeypatch.setattr(
            modify_view_module,
            "server",
            SimpleNamespace(stop=lambda: stops.append(True)),
        )
        view = ModifyView(_page("storage"), _page("retrieval"), _page("return"))
        view.set_close_guard(lambda: False)
        event = FakeEvent()
        view.closeEvent(event)
        assert event.ignored and not event.accepted
        assert stops == []
