from pydantic import BaseModel, Field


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

