"""后台线程状态查询与关闭收尾辅助。"""

from __future__ import annotations

from qthreadwithreturn import QThreadWithReturn


class BackgroundTaskControl:
    """统一判断后台线程是否运行并在退出时有序停止线程。"""

    @staticmethod
    def is_running(thread: QThreadWithReturn | None) -> bool:
        """判断后台线程是否仍在运行。

        Args:
            thread: 后台线程实例，允许为 ``None``。

        Returns:
            线程正在执行任务时为 ``True``。
        """
        if thread is None:
            return False
        return bool(thread.running())

    @staticmethod
    def stop(thread: QThreadWithReturn | None, timeout_ms: int = 300) -> None:
        """有序停止后台线程：先等待收尾，超时后强制取消。

        Args:
            thread: 后台线程实例，允许为 ``None``。
            timeout_ms: 等待线程自然结束的最长时间（毫秒）。
        """
        if thread is None or not thread.running():
            return
        if thread.wait(timeout_ms):
            return
        thread.cancel(force_stop=True)
