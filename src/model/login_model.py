import hashlib
import hmac
import json
import secrets

import loguru

from src.core.constant import ACCOUNT_FILE
from src.core.enums import AccountPermissionEnum
from src.core.wms_dataclass import Account


class LoginModel:
    _HASH_ALGORITHM: str = "pbkdf2_sha256"
    _HASH_ITERATIONS: int = 200_000
    _SALT_BYTES: int = 16

    def __init__(self):
        self._account_dict = self._load_account()
        self._accounts: list[Account] = [
            Account.from_dict(account) for account in self._account_dict.values()
        ]

    def add_user(
        self,
        username: str,
        password: str,
        permission: AccountPermissionEnum = AccountPermissionEnum.Admin,
    ) -> None:
        account = Account(
            username, self._password_hash(password), permissions=permission
        )
        self._accounts.append(account)
        self._account_dict[account.username] = account.to_dict()
        self._save_account()

    def get_user(self, username: str) -> Account:
        return next(
            (account for account in self._accounts if account.username == username),
            None,
        )

    def get_all_users(self) -> list[Account]:
        return self._accounts

    def check_password(self, username: str, password: str) -> bool:
        account = self.get_user(username)
        if account is None:
            return False
        if self._verify_password(password, account.password):
            return True
        # 兼容旧版 MD5 密码，校验通过后自动升级为加盐哈希
        if self._is_legacy_md5(account.password) and hmac.compare_digest(
            account.password, hashlib.md5(password.encode("utf-8")).hexdigest()
        ):
            self._upgrade_password(username, password)
            return True
        return False

    def delete_user(self, username: str) -> None:
        self._accounts = [
            account for account in self._accounts if account.username != username
        ]
        self._account_dict.pop(username)
        self._save_account()

    def _password_hash(self, password: str) -> str:
        """使用 PBKDF2-HMAC-SHA256 生成加盐密码哈希。"""
        salt = secrets.token_bytes(self._SALT_BYTES)
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            self._HASH_ITERATIONS,
        )
        return (
            f"{self._HASH_ALGORITHM}${self._HASH_ITERATIONS}"
            f"${salt.hex()}${digest.hex()}"
        )

    def _verify_password(self, password: str, stored_hash: str) -> bool:
        """校验加盐哈希格式的密码。"""
        try:
            algorithm, iterations_text, salt_hex, expected_hex = stored_hash.split("$")
            if algorithm != self._HASH_ALGORITHM:
                return False
            iterations = int(iterations_text)
            salt = bytes.fromhex(salt_hex)
            expected = bytes.fromhex(expected_hex)
        except (ValueError, AttributeError):
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, iterations
        )
        return hmac.compare_digest(actual, expected)

    @staticmethod
    def _is_legacy_md5(stored_hash: str) -> bool:
        """判断存储的密码是否为旧版 32 位十六进制 MD5。"""
        if len(stored_hash) != 32:
            return False
        try:
            int(stored_hash, 16)
        except ValueError:
            return False
        return True

    def _upgrade_password(self, username: str, password: str) -> None:
        """将旧版 MD5 密码升级为当前加盐哈希并写回文件。"""
        new_hash = self._password_hash(password)
        self._accounts = [
            (
                Account(
                    username=account.username,
                    password=new_hash,
                    permissions=account.permissions,
                )
                if account.username == username
                else account
            )
            for account in self._accounts
        ]
        if username in self._account_dict:
            self._account_dict[username]["password"] = new_hash
        self._save_account()

    def _save_account(self):
        with open(ACCOUNT_FILE, "w", encoding="utf-8") as f:
            json.dump(self._account_dict, f, ensure_ascii=False, indent=2)

    def _load_account(self) -> dict:
        try:
            with open(ACCOUNT_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                loguru.logger.error("账号文件内容不是字典格式")
                return {}
            return data
        except FileNotFoundError:
            return {}
        except json.JSONDecodeError:
            # 保留损坏文件，避免删除后下次启动直接进入管理员模式
            loguru.logger.error("账号文件格式错误，已保留原文件")
            return {}
        except Exception as e:
            # 读取异常时同样不删除文件，避免意外的权限绕过
            loguru.logger.error(f"读取账号文件出现错误: {e}")
            return {}


if __name__ == "__main__":
    login_model = LoginModel()
    login_model.add_user("admin", "123")
    print(login_model.get_user("超级管理员"))
    print(login_model.get_user("admin1"))
    print(login_model.get_user("admin"))
    print(login_model.get_user("admin1"))
