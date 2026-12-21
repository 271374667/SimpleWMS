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
        reason: 备份原因标识（manual / auto / before_import / before_restore）。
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
