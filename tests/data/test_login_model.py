"""LoginModel 账户读写测试。"""

from __future__ import annotations

import builtins
import hashlib
import json
from pathlib import Path


from src.core.enums import AccountPermissionEnum
from src.model.login_model import LoginModel


class TestLoginModel:
    def test_missing_account_file_returns_empty(self):
        model = LoginModel()
        assert model.get_all_users() == []
        assert model.get_user("none") is None

    def test_add_check_get_delete_and_persist(self):
        import src.model.login_model as lm

        model = LoginModel()
        model.add_user("admin", "123", AccountPermissionEnum.Admin)
        assert model.get_user("admin").username == "admin"
        assert model.get_user("admin").password == hashlib.md5(b"123").hexdigest()
        assert model.check_password("admin", "123") is True
        assert model.check_password("admin", "wrong") is False
        assert model.check_password("nobody", "123") is False
        assert len(model.get_all_users()) == 1
        saved = json.loads(Path(lm.ACCOUNT_FILE).read_text(encoding="utf-8"))
        assert saved["admin"]["permissions"] == 0
        assert saved["admin"]["password"] == hashlib.md5(b"123").hexdigest()

        model.delete_user("admin")
        assert model.get_all_users() == []
        assert model.get_user("admin") is None
        saved2 = json.loads(Path(lm.ACCOUNT_FILE).read_text(encoding="utf-8"))
        assert saved2 == {}

    def test_invalid_json_deletes_file(self):
        import src.model.login_model as lm

        path = Path(lm.ACCOUNT_FILE)
        path.write_text("{bad json", encoding="utf-8")
        model = LoginModel()
        assert model.get_all_users() == []
        assert not path.exists()

    def test_generic_read_error_deletes_file(self, monkeypatch):
        import src.model.login_model as lm

        original_open = builtins.open

        def fake_open(file, *args, **kwargs):
            if Path(file) == Path(lm.ACCOUNT_FILE):
                raise OSError("boom")
            return original_open(file, *args, **kwargs)

        monkeypatch.setattr(builtins, "open", fake_open)
        model = LoginModel()
        assert model.get_all_users() == []
        assert not Path(lm.ACCOUNT_FILE).exists()

    def test_load_existing_json_permissions_as_int(self):
        import src.model.login_model as lm

        Path(lm.ACCOUNT_FILE).write_text(
            json.dumps(
                {
                    "u": {
                        "username": "u",
                        "password": hashlib.md5(b"p").hexdigest(),
                        "permissions": 2,
                    }
                }
            ),
            encoding="utf-8",
        )
        model = LoginModel()
        user = model.get_user("u")
        assert user is not None
        assert user.permissions == 2
        assert model.check_password("u", "p") is True
