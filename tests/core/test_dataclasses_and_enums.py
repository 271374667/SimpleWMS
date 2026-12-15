"""数据类、枚举与值对象测试。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.core.dict_typing import (
    AllInventoryDict,
    BatchCardDict,
    ItemQuantityCardDict,
    MoneyCardDict,
    RetrievalCardDict,
    RetrievalDict,
    ReStorageDict,
    StorageCardDict,
    StorageDict,
)
from src.core.enums import (
    AccountPermissionEnum,
    BasicSearchCombboxOperationEnum,
    TimeFilterEnum,
)
from src.core.value_object import StorageVO
from src.core.wms_dataclass import (
    Account,
    BasicSearchDataclass,
    BasicSearchParameterDataclass,
    OutOfStockDataclass,
    ReturnTimesDataclass,
    UnsalableDataclass,
)


class TestEnums:
    def test_values(self):
        assert AccountPermissionEnum.Admin.value == 0
        assert AccountPermissionEnum.Viewer.value == 1
        assert AccountPermissionEnum.Worker.value == 2
        assert BasicSearchCombboxOperationEnum.Equal.value == 0
        assert BasicSearchCombboxOperationEnum.Greater.value == 1
        assert BasicSearchCombboxOperationEnum.Less.value == 2
        assert TimeFilterEnum.Today.value == 0
        assert TimeFilterEnum.All.value == 4


class TestAccount:
    def test_to_dict_and_from_dict(self):
        account = Account("admin", "secret", AccountPermissionEnum.Worker)
        data = account.to_dict()
        assert data == {"username": "admin", "password": "secret", "permissions": 2}
        restored = Account.from_dict(data)
        assert restored.username == "admin"
        assert restored.password == "secret"
        # from_dict 原样传入 JSON 中的整数权限值
        assert restored.permissions == 2

    def test_defaults(self):
        account = Account()
        assert account.username == ""
        assert account.password == ""
        assert account.permissions is AccountPermissionEnum.Viewer


class TestDataclasses:
    def test_basic_search_dataclass_defaults_and_fields(self):
        from datetime import datetime

        item = BasicSearchDataclass(
            Ean13码="0000000000017",
            商品名称="商品",
            品牌名称="品牌",
            价格=1.0,
            批次编号="202401001",
            入库时间=datetime(2024, 1, 1),
            入库天数=1,
            退货次数=0,
            是否售出=False,
        )
        assert item.波次编号 == "无波次"
        assert item.出库时间 is None

    def test_parameter_dataclass_defaults(self):
        param = BasicSearchParameterDataclass()
        assert param.ean13 is None
        assert param.has_sort is None

    def test_other_dataclasses_construct(self):
        from datetime import datetime

        assert UnsalableDataclass("n", "b", "202401001", 3, 1, 2, 50.0).存货率 == 50.0
        assert OutOfStockDataclass("n", "b", "202401001", 3, 1, 2, 50.0).库存量 == 1
        assert (
            ReturnTimesDataclass(
                "n", "b", "202401001", datetime(2024, 1, 1), 1, "0000000000017"
            ).退货次数
            == 1
        )

    def test_typed_dicts_are_importable(self):
        # TypedDict 仅用于类型标注，实例化为普通 dict
        assert StorageDict(name="a")["name"] == "a"
        assert ReStorageDict(name="a")["name"] == "a"
        assert RetrievalDict(name="a")["name"] == "a"
        assert AllInventoryDict(ean13="x")["ean13"] == "x"
        assert BatchCardDict(batch_serial_number="x")["batch_serial_number"] == "x"
        assert ItemQuantityCardDict(name="x")["name"] == "x"
        assert MoneyCardDict(name="x")["name"] == "x"
        assert StorageCardDict(name="x")["name"] == "x"
        assert RetrievalCardDict(name="x")["name"] == "x"


class TestStorageVO:
    def test_valid(self):
        vo = StorageVO(
            name="衣服",
            brand="品牌",
            price=12.5,
            batch_serial_number="202401001",
        )
        assert vo.name == "衣服"

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"name": "", "brand": "b", "price": 1, "batch_serial_number": "202401001"},
            {"name": "n", "brand": "b", "price": 0, "batch_serial_number": "202401001"},
            {"name": "n", "brand": "b", "price": 1, "batch_serial_number": "123"},
        ],
    )
    def test_invalid_raises(self, kwargs):
        with pytest.raises(ValidationError):
            StorageVO(**kwargs)
