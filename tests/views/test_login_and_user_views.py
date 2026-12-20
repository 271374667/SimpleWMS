"""LoginView 与 UserManagerView 测试。"""

from __future__ import annotations

from PySide6.QtWidgets import QHeaderView

from src.component.table_behavior import TableBehavior
from src.view.component_view.login_view import LoginView
from src.view.component_view.user_manager_view import UserManagerView


class TestLoginView:
    def test_getters_login_signal_and_clear(self, qapp):
        view = LoginView()
        signals = []
        view.login_signal.connect(lambda u, p: signals.append((u, p)))

        username = view.get_username_lineEdit()
        password = view.get_password_lineEdit()
        username.setText("admin")
        password.setText("123")
        view.get_login_button().click()
        assert signals == [("admin", "123")]
        view.clear()
        assert username.text() == ""
        assert password.text() == ""

    def test_show_login_failed_dialog_and_clear(self, qapp):
        view = LoginView()
        calls = []
        view.show_mask_dialog = (
            lambda title="", content="": calls.append((title, content)) or True
        )
        view.get_username_lineEdit().setText("admin")
        view.get_password_lineEdit().setText("123")
        view.show_login_failed()
        assert calls == [("登录失败", "用户名或密码错误")]
        assert view.get_username_lineEdit().text() == ""
        assert view.get_password_lineEdit().text() == ""


class TestUserManagerView:
    def test_widgets_and_permission_items(self, qapp):
        view = UserManagerView()
        combo = view.get_permission_comboBox()
        assert [combo.itemText(i) for i in range(combo.count())] == [
            "管理员",
            "查看者",
            "编辑者",
        ]
        assert view.get_username_lineEdit() is not None
        assert view.get_password_lineEdit() is not None
        assert view.get_add_user_button() is not None
        assert view.get_delete_user_button() is not None
        assert view.get_table() is not None
        header = view.get_table().horizontalHeader()
        assert header.sectionResizeMode(0) == QHeaderView.ResizeMode.Interactive
        assert header.stretchLastSection() is False
        assert header.minimumSectionSize() == TableBehavior.MIN_SECTION_WIDTH
