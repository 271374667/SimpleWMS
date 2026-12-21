from datetime import datetime
from pathlib import Path

import loguru
import polars as pl

from src.common.database.controller.storage_controller import StorageController
from src.common.database.utils import convert
from src.common.database.utils.time_basis import TimeBasis
from src.config import cfg
from src.core.dict_typing import ReStorageDict
from src.model.excel_export_error import ExcelExportError
from src.model.return_validation_error import ReturnValidationError


class ReturnModel:
    """退货业务门面：按 EAN13 查询库存并把退货结果写回数据库与 Excel。"""

    def __init__(self) -> None:
        self._db_controller = StorageController()

    def get_inventory_by_ean13(self, ean13: str) -> ReStorageDict:
        """根据 EAN13 获取库存信息并转换为退货表格行。

        Args:
            ean13: 商品 EAN13 条码。

        Returns:
            包含名称、品牌、价格、入库时间、退货次数、批次号、波次号与 EAN13 的行数据。
        """
        data = self._db_controller.get_inventory_by_ean13(ean13)
        storage_time = (
            data.created_at if TimeBasis.uses_item_time() else data.batch.created_time
        )
        row: ReStorageDict = {
            "name": str(data.item_name),
            "brand": str(data.brand),
            "price": float(data.price),
            "storage_time": storage_time,
            "return_times": int(data.return_times),
            "batch_serial_number": data.batch.batch_serial_number,
            "wave_serial_number": data.wave.wave_serial_number if data.wave else "",
            "ean13": convert.EAN13Converter.convert_id_to_ean13(data.id),
        }
        return row

    def export_return_data(self, data: list[ReStorageDict]) -> Path:
        """将退货数据写回数据库并把对应商品导出为 Excel 文件。

        Args:
            data: 待退货商品行列表，字段必须与 ``ReStorageDict`` 完全一致。

        Returns:
            生成的退货 Excel 文件路径。

        Raises:
            ValueError: 数据行字段与 ``ReStorageDict`` 不一致。
            ReturnValidationError: 整批校验未通过（不存在、未出库或批内重复），
                此时数据库不会发生任何修改。
            ExcelExportError: 数据库已写入但生成退货 Excel 失败。
        """
        required_keys = set(ReStorageDict.__annotations__.keys())
        for each in data:
            if set(each.keys()) != required_keys:
                raise ValueError(
                    "退货数据格式错误，必须且只能包含名称、品牌、价格、入库时间、"
                    "退货次数、批次号、波次号、EAN13"
                )

        failures = self._db_controller.set_inventories_return_times_and_is_sold(
            [each["ean13"] for each in data]
        )
        if failures:
            raise ReturnValidationError(failures)

        try:
            # 使用 polars 导出 xlsx，统一转换价格、时间与次数的类型
            df = pl.DataFrame(
                {
                    "名称": [str(each["name"]) for each in data],
                    "品牌": [str(each["brand"]) for each in data],
                    "价格": [float(each["price"]) for each in data],
                    "入库时间": [
                        self._to_datetime(each["storage_time"]) for each in data
                    ],
                    "退货次数": [int(each["return_times"]) for each in data],
                    "批次序号": [str(each["batch_serial_number"]) for each in data],
                    "波次序号": [str(each["wave_serial_number"]) for each in data],
                    "EAN13": [str(each["ean13"]) for each in data],
                }
            )
            # 将 DataFrame 导出为 Excel 文件
            save_dir = Path(cfg.get(cfg.storage_path))
            save_dir.mkdir(parents=True, exist_ok=True)
            excel_file = (
                save_dir
                / f"退货信息{datetime.now().strftime('%Y-%m-%d-%H-%M-%S')}.xlsx"
            )
            df.write_excel(excel_file)
            loguru.logger.debug(f"导出退货数据到Excel文件:{excel_file}")
            loguru.logger.debug(f"本次导出了{len(data)}条数据到Excel文件")
            return excel_file
        except Exception as error:
            raise ExcelExportError(
                f"退货数据已经写入数据库，但生成退货 Excel 失败，请勿重复提交。原因：{error}"
            ) from error

    def is_real_ean13(self, ean13: str) -> bool:
        """检测是否是真实的 EAN13 条码。

        Args:
            ean13: 待校验的条码文本。

        Returns:
            条码长度与校验位均合法时为 ``True``。
        """
        return self._db_controller.is_real_ean13(ean13)

    def is_inventory_sold(self, ean13: str) -> bool:
        """判断指定 EAN13 商品是否已出库（可退货）。

        Args:
            ean13: 商品 EAN13 条码。

        Returns:
            已出库时为 ``True``，未出库或不存在时为 ``False``。
        """
        return self._db_controller.is_inventory_sold(ean13)

    @staticmethod
    def _to_datetime(value: object) -> datetime:
        """将表格中的时间文本或 datetime 值统一转换为 datetime。

        Args:
            value: 表格里保存的时间文本或 datetime 对象。

        Returns:
            转换后的 datetime 对象。
        """
        if isinstance(value, datetime):
            return value
        return datetime.fromisoformat(str(value).strip())


if __name__ == "__main__":
    s = ReturnModel()
    print(s.get_inventory_by_ean13("0000000000017"))
