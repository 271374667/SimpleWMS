"""MessageBaseView 提示方法与 SplashView 启动图测试。"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
import shiboken6
from PySide6.QtWidgets import QSplashScreen

from src.view import message_base_view as mb
from src.view.message_base_view import MessageBaseView
from src.view.splash_view import SplashView


class FakeSignal:
    def __init__(self):
        self.slots = []

    def connect(self, fn):
        self.slots.append(fn)

    def emit(self):
        for fn in self.slots:
            fn()


class FakeInfoBar:
    instances = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.kind = "info"
        self.widgets = []
        self.shown = False
        FakeInfoBar.instances.append(self)

    def show(self):
        self.shown = True

    def addWidget(self, widget):
        self.widgets.append(widget)

    @classmethod
    def success(cls, **kwargs):
        bar = cls(**kwargs)
        bar.kind = "success"
        return bar

    @classmethod
    def warning(cls, **kwargs):
        bar = cls(**kwargs)
        bar.kind = "warning"
        return bar

    @classmethod
    def error(cls, **kwargs):
        bar = cls(**kwargs)
        bar.kind = "error"
        return bar


class FakeMessageBox:
    result = True
    calls = []

    def __init__(self, title, content, parent):
        self.title = title
        self.content = content
        self.parent = parent
        FakeMessageBox.calls.append((title, content, parent))

    def exec(self):
        return int(FakeMessageBox.result)


class FakeStateToolTip:
    instances = []

    def __init__(self, title, content, parent):
        self.title = title
        self.content = content
        self.parent = parent
        self.states = []
        self.moved = []
        self.shown = False
        FakeStateToolTip.instances.append(self)

    def setState(self, state):
        self.states.append(state)

    def setTitle(self, title):
        self.title = title

    def setContent(self, content):
        self.content = content

    def move(self, pos):
        self.moved.append(pos)

    def getSuitablePos(self):
        return (10, 20)

    def show(self):
        self.shown = True


class FakePushButton:
    def __init__(self, text):
        self.text = text
        self.clicked = FakeSignal()

    def click(self):
        self.clicked.emit()


@pytest.fixture
def patched_messages(monkeypatch):
    FakeInfoBar.instances = []
    FakeMessageBox.calls = []
    FakeMessageBox.result = True
    FakeStateToolTip.instances = []
    monkeypatch.setattr(mb, "InfoBar", FakeInfoBar)
    monkeypatch.setattr(mb, "InfoBarIcon", SimpleNamespace(INFORMATION="info"))
    monkeypatch.setattr(mb, "InfoBarPosition", SimpleNamespace(TOP_RIGHT="top_right"))
    monkeypatch.setattr(mb, "MessageBox", FakeMessageBox)
    monkeypatch.setattr(mb, "StateToolTip", FakeStateToolTip)
    monkeypatch.setattr(mb, "PushButton", FakePushButton)
    return SimpleNamespace(
        info_bars=FakeInfoBar.instances,
        message_boxes=FakeMessageBox.calls,
        state_tooltips=FakeStateToolTip.instances,
    )


class TestMessageBaseView:
    def test_init(self, qapp):
        view = MessageBaseView()
        assert view.is_state_tooltip_running is False

    def test_show_mask_dialog_true_and_false(self, qapp, patched_messages):
        view = MessageBaseView()
        FakeMessageBox.result = True
        assert view.show_mask_dialog("标题", "内容") is True
        assert patched_messages.message_boxes[-1] == ("标题", "内容", view)
        FakeMessageBox.result = False
        assert view.show_mask_dialog("标题2", "内容2") is False

    def test_infobars_all_kinds_and_button(self, qapp, patched_messages):
        view = MessageBaseView()
        clicked = []
        view.info_button_clicked.connect(lambda: clicked.append(True))

        view.show_info_infobar("信息", "内容")
        assert patched_messages.info_bars[-1].kind == "info"
        assert patched_messages.info_bars[-1].shown

        view.show_info_infobar("信息2", "内容2", button_text="点我")
        bar = patched_messages.info_bars[-1]
        assert len(bar.widgets) == 1
        assert bar.widgets[0].text == "点我"

        view.show_success_infobar("成功", "内容")
        assert patched_messages.info_bars[-1].kind == "success"
        view.show_warning_infobar("警告", "内容")
        assert patched_messages.info_bars[-1].kind == "warning"
        view.show_error_infobar("错误", "内容")
        assert patched_messages.info_bars[-1].kind == "error"

    def test_state_tooltip_lifecycle_and_resize(self, qapp, patched_messages):
        view = MessageBaseView()
        # 未创建时 resizeEvent 不访问不存在的属性
        event = SimpleNamespace()
        view.resizeEvent(event)

        # 不在运行中 finish 直接返回
        view.finish_state_tooltip("x", "y")
        assert patched_messages.state_tooltips == []

        view.show_state_tooltip("处理中", "请稍等")
        assert view.is_state_tooltip_running is True
        assert len(patched_messages.state_tooltips) == 1
        # 运行中再次调用被防重复逻辑拦截
        view.show_state_tooltip("处理中2", "请稍等2")
        assert len(patched_messages.state_tooltips) == 1

        tooltip = patched_messages.state_tooltips[0]
        view.resizeEvent(event)
        assert tooltip.moved

        view.finish_state_tooltip("成功", "完成")
        assert view.is_state_tooltip_running is False
        assert tooltip.title == "成功"
        assert tooltip.content == "完成"
        assert tooltip.states[-1] is True

        # 无参 finish 走 falsy 分支
        view.show_state_tooltip("处理中3", "请稍等3")
        view.finish_state_tooltip()
        assert view.is_state_tooltip_running is False

    def test_resize_clears_deleted_state_tooltip(self, qapp):
        view = MessageBaseView()
        view.show_state_tooltip("处理中", "请稍等")
        tooltip = view.state_tooltip
        assert tooltip is not None

        # 模拟淡出后 deleteLater 销毁底层 C++ 对象
        shiboken6.delete(tooltip)
        view.resizeEvent(SimpleNamespace())

        assert view.state_tooltip is None
        assert view.is_state_tooltip_running is False


class TestSplashView:
    def test_singleton_and_methods(self, qapp):
        first = SplashView()
        second = SplashView()
        assert first is second
        assert isinstance(first, QSplashScreen)
        first.show_message("正在加载")
        first.mousePressEvent(None)
