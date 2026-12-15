"""LoginPresenter 测试：登录失败、成功与信号。"""

from __future__ import annotations

import pytest

from src.core.enums import AccountPermissionEnum
from src.model.login_model import LoginModel
from src.presenter.login_presenter import LoginPresenter


@pytest.fixture
def login_presenter(qapp):
    LoginModel().add_user("admin", "123", AccountPermissionEnum.Admin)
    presenter = LoginPresenter()
    failures = []
    presenter.get_view().show_login_failed = lambda: failures.append(True)
    statuses = []
    permissions = []
    presenter.login_status_signal.connect(statuses.append)
    presenter.user_permission_signal.connect(permissions.append)
    return presenter, failures, statuses, permissions


class TestLoginPresenter:
    def test_failure_via_button_and_method(self, login_presenter):
        presenter, failures, statuses, permissions = login_presenter
        view = presenter.get_view()
        view.get_username_lineEdit().setText("admin")
        view.get_password_lineEdit().setText("wrong")
        view.get_login_button().click()
        assert failures
        assert statuses == [False]
        assert permissions == []
        assert presenter.login("nobody", "x") is False
        assert statuses == [False, False]

    def test_success_via_button(self, login_presenter):
        presenter, failures, statuses, permissions = login_presenter
        view = presenter.get_view()
        view.get_username_lineEdit().setText("admin")
        view.get_password_lineEdit().setText("123")
        view.get_login_button().click()
        assert failures == []
        assert statuses == [True]
        assert permissions
        assert AccountPermissionEnum(permissions[0]) is AccountPermissionEnum.Admin
        assert view.isHidden()

    def test_login_method_success_returns_true(self, login_presenter):
        presenter, failures, statuses, permissions = login_presenter
        assert presenter.login("admin", "123") is True
        assert statuses == [True]
        assert permissions
        assert presenter.get_model() is not None
