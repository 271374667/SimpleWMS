"""presenter 测试辅助工具：消息记录器与同步线程替身。"""

from __future__ import annotations

import inspect
from typing import Any


class AudioRecorder:
    """记录 Presenter 发出的音频调用，不产生实际播放。"""

    def __init__(self) -> None:
        self.effects: list[Any] = []
        self.scan_results: list[bool] = []
        self.spoken: list[str] = []
        self.prefetched: list[str] = []

    def play_effect(self, effect: Any) -> None:
        self.effects.append(effect)

    def play_scan_result(self, is_success: bool) -> None:
        self.scan_results.append(is_success)

    def speak(self, text: str) -> None:
        self.spoken.append(text)

    def prefetch(self, text: str) -> None:
        self.prefetched.append(text)


class MessageRecorder:
    """拦截 View 的弹窗/提示方法，记录调用并按队列返回确认结果。"""

    def __init__(self) -> None:
        self.infobars: list[tuple[str, str, str]] = []
        self.dialogs: list[tuple[str, str]] = []
        self.error_dialogs: list[tuple[str, str]] = []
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

    def show_error_dialog(self, title: str = "", content: str = "") -> None:
        self.error_dialogs.append((title, content))

    def attach(self, view: Any) -> None:
        view.show_mask_dialog = self.show_mask_dialog
        view.show_error_dialog = self.show_error_dialog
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


def _required_positional_count(callback: Any) -> int:
    """计算回调函数必需的位置参数个数。"""
    params = list(inspect.signature(callback).parameters.values())
    if params and params[0].name == "self":
        params = params[1:]
    return len(
        [
            p
            for p in params
            if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)
            and p.default is p.empty
        ]
    )


class ImmediateQThreadWithReturn:
    """同步版本 QThreadWithReturn，便于确定性地断言导出/导入流程。"""

    def __init__(self, func: Any, *args: Any, **kwargs: Any) -> None:
        self._func = func
        self._args = args
        self._kwargs = kwargs
        self._done_callbacks: list[Any] = []
        self._failure_callbacks: list[Any] = []

    def add_done_callback(self, callback: Any) -> None:
        self._done_callbacks.append(callback)

    def add_failure_callback(self, callback: Any) -> None:
        self._failure_callbacks.append(callback)

    def start(self) -> None:
        try:
            result = self._func(*self._args, **self._kwargs)
        except Exception as exc:
            for callback in self._failure_callbacks:
                if _required_positional_count(callback) == 0:
                    callback()
                else:
                    callback(exc)
            return
        for callback in self._done_callbacks:
            count = _required_positional_count(callback)
            if count == 0:
                callback()
            elif isinstance(result, tuple) and len(result) == count:
                callback(*result)
            else:
                callback(result)

    def running(self) -> bool:
        """同步替身在 start 返回后即视为已经结束。"""
        return False

    def wait(self, timeout_ms: int = -1, force_stop: bool = False) -> bool:
        """同步替身已完成，等待总是立即成功。"""
        return True

    def cancel(self, force_stop: bool = False) -> bool:
        """同步替身已完成，无任务可取消。"""
        return False


class FakeRunningThread:
    """模拟仍在运行的后台线程，用于关闭拦截与线程收尾测试。"""

    def __init__(self) -> None:
        self.cancelled: bool = False
        self.force_stop: bool = False
        self.wait_calls: list[int] = []

    def running(self) -> bool:
        return True

    def wait(self, timeout_ms: int = -1, force_stop: bool = False) -> bool:
        self.wait_calls.append(timeout_ms)
        return False

    def cancel(self, force_stop: bool = False) -> bool:
        self.cancelled = True
        self.force_stop = force_stop
        return True
