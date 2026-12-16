"""用户管理组件测试。"""

from __future__ import annotations

import hashlib
import json

import pytest

from src.component.user_manager_component import UserManagerComponent
from src.core.enums import AccountPermissionEnum


@pytest.fixture
def component(qapp):
    comp = UserManagerComponent()
    view = comp.get_view()
    view._last_info = []
    view.show_error_infobar = (
        lambda title="", content="", **kwargs: view._last_info.append(
            ("error", title, content)
        )
    )
    view.show_success_infobar = (
        lambda title="", content="", **kwargs: view._last_info.append(
            ("success", title, content)
        )
    )
    view._dialog_result = 1
    view.show_mask_dialog = lambda *a, **k: view._dialog_result
    return comp


class TestUserManagerComponent:
    def test_initial_table_has_five_blank_rows(self, component):
        table = component.get_view().get_table()
        assert table.rowCount() == 5
        assert component.get_model().get_all_users() == []

    @pytest.mark.parametrize(
        ("username", "password", "index", "expected_enum"),
        [
            ("admin", "123", 0, AccountPermissionEnum.Admin),
            ("viewer", "456", 1, AccountPermissionEnum.Viewer),
            ("worker", "789", 2, AccountPermissionEnum.Worker),
        ],
    )
    def test_add_user_success_and_permissions(
        self, component, username, password, index, expected_enum
    ):
        view = component.get_view()
        view.get_username_lineEdit().setText(username)
        view.get_password_lineEdit().setText(password)
        view.get_permission_comboBox().setCurrentIndex(index)
        component.add_user()

        assert component.get_view()._last_info[-1][0] == "success"
        assert view.get_username_lineEdit().text() == username
        assert view.get_password_lineEdit().text() == password
        account = component.get_model().get_user(username)
        assert account is not None
        assert account.permissions is expected_enum
        assert account.password.startswith("pbkdf2_sha256$")
        assert account.password != hashlib.md5(password.encode()).hexdigest()
        assert component.get_model().check_password(username, password) is True

        table = view.get_table()
        assert table.item(0, 0).text() == username
        assert table.item(0, 1).text() == expected_enum.name

        import src.model.login_model as login_model_module

        with open(login_model_module.ACCOUNT_FILE, encoding="utf-8") as f:
            saved = json.load(f)
        assert username in saved

    def test_add_empty_username_or_password(self, component):
        component.add_user()
        assert component.get_view()._last_info[-1] == (
            "error",
            "错误",
            "用户名和密码不能为空!",
        )
        view = component.get_view()
        view.get_username_lineEdit().setText("u")
        component.add_user()
        assert component.get_view()._last_info[-1] == (
            "error",
            "错误",
            "用户名和密码不能为空!",
        )

    def test_add_duplicate_username(self, component):
        view = component.get_view()
        view.get_username_lineEdit().setText("dup")
        view.get_password_lineEdit().setText("p")
        component.add_user()
        component.add_user()
        assert component.get_view()._last_info[-1] == ("error", "错误", "用户名已存在!")

    def test_delete_no_selection(self, component):
        component.delete_user()
        assert component.get_view()._last_info[-1] == (
            "error",
            "错误",
            "请选择一个用户!",
        )

    def test_delete_last_user_forbidden(self, component):
        view = component.get_view()
        view.get_username_lineEdit().setText("only")
        view.get_password_lineEdit().setText("p")
        component.add_user()
        table = view.get_table()
        table.clearSelection()
        table.item(0, 0).setSelected(True)
        component.delete_user()
        assert component.get_view()._last_info[-1] == (
            "error",
            "错误",
            "当前用户是最后一个用户，不能删除!",
        )

    def test_delete_cancel_and_confirm(self, component):
        view = component.get_view()
        for name in ("u1", "u2"):
            view.get_username_lineEdit().setText(name)
            view.get_password_lineEdit().setText("p")
            component.add_user()
        table = view.get_table()
        table.clearSelection()
        table.item(0, 0).setSelected(True)

        view._dialog_result = 0
        component.delete_user()
        assert component.get_model().get_user("u1") is not None

        view._dialog_result = 1
        component.delete_user()
        assert component.get_model().get_user("u1") is None
        assert component.get_model().get_user("u2") is not None
        assert component.get_view()._last_info[-1] == (
            "success",
            "删除成功!",
            "成功删除了u1用户!",
        )

    def test_show_hide_and_getters(self, component):
        component.hide()
        assert component.get_view().isHidden()
        component.show()
        assert not component.get_view().isHidden()
        assert component.get_model() is not None
