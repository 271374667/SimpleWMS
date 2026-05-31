from pydantic import BaseModel, Field

class StorageVO(BaseModel):
    """
    Value Object for Storage
    """
    name: str = Field(..., description="商品名称", min_length=1)
    brand: str = Field()
    price: float
    batch_serial_number: str

