"""RunInThread 与 WorkThread 线程封装测试。"""

from __future__ import annotations

from src.utils.run_in_thread import MyWindow, RunInThread, WorkThread


class TestWorkThread:
    def test_start_without_args(self):
        worker = WorkThread()
        results = []
        finished = []
        worker.result.connect(results.append)
        worker.finished_signal.connect(lambda: finished.append(True))
        worker.set_start_func(lambda: "ok")
        worker.start()
        assert results == ["ok"]
        assert finished == [True]

    def test_start_with_args_and_kwargs(self):
        worker = WorkThread()
        results = []
        worker.result.connect(results.append)
        worker.set_start_func(lambda a, b=0: a + b, 1, b=2)
        worker.start()
        assert results == [3]


class TestRunInThread:
    def test_finished_with_value_and_args(self, qapp, qtbot):
        received = []

        def start():
            return "hello"

        runner = RunInThread()
        runner.set_start_func(start)
        runner.set_finished_func(lambda value: received.append(value))
        runner.start()
        qtbot.waitUntil(lambda: received == ["hello"], timeout=2000)

    def test_finished_with_tuple_multiple_args(self, qapp, qtbot):
        received = []

        runner = RunInThread()
        runner.set_start_func(lambda: ("a", "b"))
        runner.set_finished_func(lambda *args: received.append(args))
        runner.start()
        qtbot.waitUntil(lambda: bool(received), timeout=2000)
        assert received[0] in (("a", "b"), (("a", "b"),))

    def test_finished_with_none_no_args(self, qapp, qtbot):
        received = []

        def finish():
            received.append("done")

        runner = RunInThread()
        runner.set_start_func(lambda: None)
        runner.set_finished_func(finish)
        runner.start()
        qtbot.waitUntil(lambda: received == ["done"], timeout=2000)


class TestMyWindowDemo:
    def test_demo_window_methods(self, qapp, qtbot, monkeypatch):
        import src.utils.run_in_thread as rit

        monkeypatch.setattr(rit.time, "sleep", lambda _: None)
        window = MyWindow()
        window.run()
        qtbot.waitUntil(lambda: window.lb.text() == "线程结束", timeout=2000)
        assert window.btn.isEnabled() is True
        # 在主线程直接调用演示方法，确保演示分支也被覆盖
        window2 = MyWindow()
        window2.waste_time_func()
        assert window2.btn.isEnabled() is False
        window2.over("结果")
        assert window2.lb.text() == "线程结束"
        assert window2.btn.isEnabled() is True
