import os
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import loguru
import polars as pl

from src.common.database.controller.storage_controller import StorageController
from src.common.database.utils import convert
from src.config import cfg
from src.core.dict_typing import ReStorageDict, StorageDict


class StorageModel:
    def __init__(self):
        self._db_controller = StorageController()

    def get_inventory_by_ean13(self, ean13: str) -> ReStorageDict:
        """根据EAN13获取库存信息"""
        data = self._db_controller.get_inventory_by_ean13(ean13)
        row: ReStorageDict = {
            "name": str(data.item_name),
            "brand": str(data.brand),
            "price": float(data.price),
            "storage_time": data.batch.created_time,
            "return_times": int(data.return_times),
            "batch_serial_number": data.batch.batch_serial_number,
            "wave_serial_number": data.wave.wave_serial_number if data.wave else "",
            "ean13": convert.EAN13Converter.convert_id_to_ean13(data.id),
        }
        return row

    def get_newest_batch_serial_number(self) -> str:
        """计算当前应使用的批次序号，不写入数据库。"""
        return self._db_controller.get_latest_batch_serial_number()

    def get_recent_product_suggestions(
        self, limit: int = 200
    ) -> list[tuple[str, str, float]]:
        """获取历史商品联想数据（名称、品牌、价格）。"""
        return self._db_controller.get_recent_product_suggestions(limit=limit)

    def get_newest_batch_number(self) -> int:
        """获取最新的批次序号"""
        return int(self.get_newest_batch_serial_number()[-3:])

    def gen_batch_serial_number(self, number: int) -> str:
        """根据传入的数据生成批次号

        年月为当前年月,序号为传入的数字
        例如传入 1，那么就会生成 202401001
        例如传入 2，那么就会生成 202401002
        例如传入 15，那么就会生成 202401015
        Args:
            number: 传入的数字

        """
        today = datetime.now()
        return f"{today.year}{today.month:02d}{number:03d}"

    def export_data(self, data: list[StorageDict]) -> None:
        """导出数据到Excel和数据库"""
        required_keys = set(StorageDict.__annotations__.keys())
        for each in data:
            if set(each.keys()) != required_keys:
                raise ValueError(
                    "普通入库数据格式错误，必须且只能包含名称、品牌、价格、批次号"
                )

        # 先获取最新的inventory_id
        latest_inventory_id = self._db_controller.get_latest_inventory_id()

        data_list = [
            (
                each["name"],
                each["brand"],
                float(each["price"]),
                each["batch_serial_number"],
            )
            for each in data
        ]
        self._db_controller.export_to_database(data_list)

        try:
            new_data = self._db_controller.get_all_inventory_and_batch_greater_than_id(
                latest_inventory_id
            )
            # 将数据类对象转换为字典列表
            dict_list = [asdict(item) for item in new_data]

            # 创建一个DataFrame
            df = pl.DataFrame(dict_list)

            # 重新排序列以匹配所需的顺序
            df = df.select(
                [
                    "item_id",
                    "item_name",
                    "brand",
                    "price",
                    "batch_name",
                    "batch_serial_number",
                    "created_time",
                ]
            )

            # 对其中的item_id列全部调用函数转换成EAN13
            df = df.with_columns(
                pl.col("item_id").map_elements(
                    convert.EAN13Converter.convert_id_to_ean13, return_dtype=pl.Utf8
                )
            )

            # 重命名列以匹配所需的标题
            df = df.rename(
                dict(
                    zip(
                        df.columns,
                        [
                            "EAN13",
                            "名称",
                            "品牌",
                            "价格",
                            "批次名",
                            "批次序号",
                            "批次创建时间",
                        ],
                    )
                )
            )

            # 将DataFrame导出为Excel文件
            save_dir = Path(cfg.get(cfg.storage_path))
            save_dir.mkdir(parents=True, exist_ok=True)
            EXCEL_FILE = (
                save_dir
                / f"入库信息{datetime.now().strftime('%Y-%m-%d-%H-%M-%S')}.xlsx"
            )
            df.write_excel(EXCEL_FILE)
            loguru.logger.debug(f"导出数据到Excel文件:{EXCEL_FILE}")
            loguru.logger.debug(f"本次导出了{len(dict_list)}条数据到Excel文件")
            os.startfile(save_dir)
        except Exception as error:
            raise RuntimeError(
                f"数据已经写入数据库，但生成入库 Excel 失败，请勿重复提交。原因：{error}"
            ) from error

    def export_return_data(self, data: list[ReStorageDict]) -> None:
        """前往数据库中将他们的EAN13的return_times+1,同时将is_sold设置为0"""
        required_keys = set(ReStorageDict.__annotations__.keys())
        for each in data:
            if set(each.keys()) != required_keys:
                raise ValueError(
                    "退货数据格式错误，必须且只能包含名称、品牌、价格、入库时间、"
                    "退货次数、批次号、波次号、EAN13"
                )

        self._db_controller.set_inventories_return_times_and_is_sold(
            [each["ean13"] for each in data]
        )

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
            # 将DataFrame导出为Excel文件
            save_dir = Path(cfg.get(cfg.storage_path))
            save_dir.mkdir(parents=True, exist_ok=True)
            EXCEL_FILE = (
                save_dir
                / f"退货信息{datetime.now().strftime('%Y-%m-%d-%H-%M-%S')}.xlsx"
            )
            df.write_excel(EXCEL_FILE)
            loguru.logger.debug(f"导出退货数据到Excel文件:{EXCEL_FILE}")
            loguru.logger.debug(f"本次导出了{len(data)}条数据到Excel文件")
            os.startfile(save_dir)
        except Exception as error:
            raise RuntimeError(
                f"退货数据已经写入数据库，但生成退货 Excel 失败，请勿重复提交。原因：{error}"
            ) from error

    def is_real_ean13(self, ean13: str) -> bool:
        """检测是否是真实的EAN13"""
        return self._db_controller.is_real_ean13(ean13)

    def is_inventory_sold(self, ean13: str) -> bool:
        return self._db_controller.is_inventory_sold(ean13)

    @staticmethod
    def _to_datetime(value: object) -> datetime:
        """将表格中的时间文本或 datetime 值统一转换为 datetime。"""
        if isinstance(value, datetime):
            return value
        return datetime.fromisoformat(str(value).strip())


if __name__ == "__main__":
    s = StorageModel()
    print(s.get_inventory_by_ean13("0000000000017"))
