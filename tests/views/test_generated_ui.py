"""pyside6-uic 生成界面代码的分支测试。"""

from __future__ import annotations

import importlib

import pytest
from PySide6.QtWidgets import QWidget


UI_MODULES = [
    "src.interface.Ui_basic_search_plugin_component",
    "src.interface.Ui_chart_page",
    "src.interface.Ui_database_page",
    "src.interface.Ui_email_setting_page",
    "src.interface.Ui_home_page",
    "src.interface.Ui_retrieval_page",
    "src.interface.Ui_return_page",
    "src.interface.Ui_storage_page",
    "src.interface.Ui_user_manager_component",
]


@pytest.mark.parametrize("module_name", UI_MODULES)
def test_setup_ui_with_and_without_object_name(qapp, module_name):
    module = importlib.import_module(module_name)
    form1 = QWidget()
    module.Ui_Form().setupUi(form1)
    assert form1.objectName()

    form2 = QWidget()
    form2.setObjectName("已有对象名")
    module.Ui_Form().setupUi(form2)
    assert form2.objectName() == "已有对象名"


def _fake_table(monkeypatch, module, columns: int, rows: int):
    original = module.TableWidget

    class FakeTable(original):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            super().setColumnCount(columns)
            super().setRowCount(rows)

        def columnCount(self):
            return columns

        def rowCount(self):
            return rows

    monkeypatch.setattr(module, "TableWidget", FakeTable)


def test_storage_ui_table_size_false_branches(qapp, monkeypatch):
    import src.interface.Ui_storage_page as module

    _fake_table(monkeypatch, module, 4, 20)
    form = QWidget()
    module.Ui_Form().setupUi(form)


def test_return_ui_table_size_false_branches(qapp, monkeypatch):
    import src.interface.Ui_return_page as module

    _fake_table(monkeypatch, module, 8, 20)
    form = QWidget()
    module.Ui_Form().setupUi(form)


def test_retrieval_ui_table_size_false_branches(qapp, monkeypatch):
    import src.interface.Ui_retrieval_page as module

    _fake_table(monkeypatch, module, 6, 18)
    form = QWidget()
    module.Ui_Form().setupUi(form)


def test_user_manager_ui_column_false_branch(qapp, monkeypatch):
    import src.interface.Ui_user_manager_component as module

    _fake_table(monkeypatch, module, 2, 5)
    form = QWidget()
    module.Ui_Form().setupUi(form)
