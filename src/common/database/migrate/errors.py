"""数据库结构迁移异常体系。"""

from __future__ import annotations


class MigrationError(RuntimeError):
    """数据库结构迁移相关错误的基类。"""


class SchemaTooNewError(MigrationError):
    """数据库结构版本高于当前软件支持的最高版本。"""


class LegacySchemaError(MigrationError):
    """无版本表的旧数据库不符合 v1 基线结构。"""


class MigrationChainGapError(MigrationError):
    """迁移注册表缺少从当前版本到目标版本的连续脚本。"""


class MigrationBackupError(MigrationError):
    """升级前备份失败，迁移尚未开始。"""


class MigrationStepError(MigrationError):
    """某个版本迁移脚本执行失败并已整体回滚。"""

    def __init__(
        self,
        from_version: int,
        to_version: int,
        description: str,
        cause: BaseException,
    ) -> None:
        self.from_version = from_version
        self.to_version = to_version
        self.description = description
        self.cause = cause
        super().__init__(
            f"数据库结构升级失败（v{from_version} → v{to_version}：{description}）："
            f"{cause}。数据库已回滚到升级前状态。"
        )


class MigrationVerifyError(MigrationError):
    """迁移后完整性或版本校验未通过。"""
