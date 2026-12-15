"""presenter 测试辅助工具：消息记录器与同步线程替身。"""

from __future__ import annotations

from typing import Any


class MessageRecorder:
    """拦截 View 的弹窗/提示方法，记录调用并按队列返回确认结果。"""

    def __init__(self) -> None:
        self.infobars: list[tuple[str, str, str]] = []
        self.dialogs: list[tuple[str, str]] = []
        self.state_tooltips: list[tuple[str, str]] = []
        self.finish_tooltips: list[tuple[Any, ...]] = []
        self.dialog_result: bool = True
        self.dialog_results: list[bool] = []
        self.state_tooltip_running: bool = False

    def show_mask_dialog(self, title: str = "", content: str = "") -> bool:
        self.dialogs.append((title, content))
        if self.dialog_results:
            return self.dialog_results.pop(0)
        return self.dialog_result

    def _record(self, kind: str, title: str, content: str) -> None:
        self.infobars.append((kind, title, content))

    def _infobar_handler(self, kind: str):
        def _handler(*args, **kwargs):
            title = args[0] if len(args) > 0 else kwargs.get("title", "")
            content = args[1] if len(args) > 1 else kwargs.get("content", "")
            self._record(kind, title, content)

        return _handler

    def attach(self, view: Any) -> None:
        view.show_mask_dialog = self.show_mask_dialog
        view.show_info_infobar = self._infobar_handler("info")
        view.show_success_infobar = self._infobar_handler("success")
        view.show_warning_infobar = self._infobar_handler("warning")
        view.show_error_infobar = self._infobar_handler("error")
        view.show_state_tooltip = lambda *args, **kwargs: self.state_tooltips.append(
            (
                args[0] if args else kwargs.get("title", ""),
                args[1] if len(args) > 1 else kwargs.get("content", ""),
            )
        )
        view.finish_state_tooltip = lambda *args, **kwargs: self.finish_tooltips.append(
            args
        )

    def last_kind(self, kind: str) -> tuple[str, str] | None:
        for k, title, content in reversed(self.infobars):
            if k == kind:
                return title, content
        return None

    def has_infobar(
        self, kind: str, title: str | None = None, content: str | None = None
    ) -> bool:
        for k, t, c in self.infobars:
            if k != kind:
                continue
            if title is not None and t != title:
                continue
            if content is not None and c != content:
                continue
            return True
        return False


class ImmediateRunInThread:
    """同步版本 RunInThread，便于确定性地断言导出/导入流程。"""

    def __init__(self) -> None:
        self._start_func = None
        self._finished_func = None

    def set_start_func(self, func, *args, **kwargs):
        self._start_func = (func, args, kwargs)

    def set_finished_func(self, func):
        self._finished_func = func

    def start(self) -> None:
        if self._start_func is not None:
            func, args, kwargs = self._start_func
            func(*args, **kwargs)
        if self._finished_func is not None:
            self._finished_func()
