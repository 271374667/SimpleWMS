"""Singleton 装饰器测试。"""

from __future__ import annotations

from src.utils.singleton import Singleton


class TestSingleton:
    def test_same_class_returns_same_instance(self):
        created = []

        @Singleton
        class Demo:
            def __init__(self):
                created.append(self)

        first = Demo()
        second = Demo()
        assert first is second
        assert len(created) == 1

    def test_different_classes_have_separate_instances(self):
        @Singleton
        class A:
            pass

        @Singleton
        class B:
            pass

        assert A() is not B()
