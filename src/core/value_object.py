from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field


@dataclass(frozen=True)
class BackupInfo:
    """一个数据库备份文件的展示信息。

    Attributes:
        path: 备份文件完整路径。
        created_at: 备份创建时间（从文件名解析，异常时回退文件修改时间）。
        size_bytes: 备份文件大小（字节）。
        reason: 备份原因标识
            （manual / auto / before_import / before_restore / before_migrate / before_update）。
    """

    path: Path
    created_at: datetime
    size_bytes: int
    reason: str

    @property
    def name(self) -> str:
        """备份文件名。"""
        return self.path.name


@dataclass(frozen=True)
class MigrationHistoryItem:
    """一条数据库结构迁移历史记录（供界面展示）。

    Attributes:
        from_version: 起始结构版本。
        to_version: 目标结构版本。
        description: 迁移说明。
        applied_at: 执行时间文本。
        app_version: 执行迁移时的软件版本。
        duration_ms: 单步耗时（毫秒）。
        backup_path: 升级前备份路径文本。
    """

    from_version: int
    to_version: int
    description: str
    applied_at: str
    app_version: str
    duration_ms: int
    backup_path: str | None


@dataclass(frozen=True)
class MigrationStatusInfo:
    """数据库结构版本状态与迁移历史（供设置页展示）。

    Attributes:
        database_file: 数据库文件路径。
        current_version: 当前结构版本（全新库为 None）。
        target_version: 当前软件支持的最高结构版本。
        pending_count: 待迁移步骤数量。
        is_legacy: 是否为缺少版本表的旧库。
        is_up_to_date: 是否已是最新结构版本。
        history: 迁移历史记录列表。
    """

    database_file: Path
    current_version: int | None
    target_version: int
    pending_count: int
    is_legacy: bool
    is_up_to_date: bool
    history: tuple[MigrationHistoryItem, ...]


@dataclass(frozen=True)
class ReturnFailure:
    """一条未通过退货整批校验的记录。

    Attributes:
        ean13: 未通过校验商品的 EAN13 条码。
        item_name: 商品名称；商品不存在或条码无效时为空字符串。
        reason: 未通过校验的中文原因。
    """

    ean13: str
    item_name: str
    reason: str


class StorageVO(BaseModel):
    """
    Value Object for Storage
    """

    name: str = Field(..., description="商品名称", min_length=1, max_length=16)
    brand: str = Field(..., description="品牌", min_length=1, max_length=16)
    price: float = Field(..., description="价格", gt=0)
    batch_serial_number: str = Field(
        ...,
        description="批次序号（9位数字，格式：YYYYMMNNN）",
        pattern=r"^\d{9}$",
    )
