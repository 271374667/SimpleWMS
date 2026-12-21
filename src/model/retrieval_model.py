from datetime import datetime
from pathlib import Path
from typing import List, Optional

import loguru
import polars as pl

from src.common.database.controller.retrieval_controller import (
    RetrievalController,
    RetrievalData,
)
from src.config import cfg
from src.core.dict_typing import RetrievalDict
from src.model.excel_export_error import ExcelExportError


class RetrievalModel:
    def __init__(self):
        self._db_controller = RetrievalController()

    def get_inventory_by_ean13(self, ean13: str) -> Optional[RetrievalData]:
        result = self._db_controller.get_inventory_by_ean13(ean13)
        return None if result is None else result

    def is_inventory_sold(self, ean13: str) -> bool:
        return self._db_controller.is_inventory_sold(ean13)

    def is_real_ean13(self, ean13: str) -> bool:
        """检测是否是真实的EAN13"""
        return self._db_controller.is_real_ean13(ean13)

    def get_wave_lastest_serial_number(self) -> str:
        """计算当前应使用的波次序号，不写入数据库。"""
        self.lastest_wave = self._db_controller.get_lastest_wave_serial_number()
        return self.lastest_wave

    def get_wave_lastest_number(self) -> int:
        self.lastest_wave = self._db_controller.get_lastest_wave_serial_number()
        return int(self.lastest_wave[-3:])

    def get_lastest_wave_name(self) -> str:
        self.lastest_wave = self._db_controller.get_lastest_wave_serial_number()
        return self._db_controller.get_lastest_wave_serial_number()

    def export_data(self, data: List[RetrievalDict]) -> Path:
        """把出库数据写入数据库并导出 Excel。

        Args:
            data: 待出库的商品行列表。

        Returns:
            生成的出库 Excel 文件路径。

        Raises:
            ExcelExportError: 数据库已写入，但后续 Excel 导出失败。
        """
        # 在单个事务中把 inventory 的 is_sold 设置为 1 并绑定波次
        self._db_controller.set_inventories_sold(
            [(each["ean13"], each["wave_serial_number"]) for each in data]
        )

        try:
            # 将数据导出到xlsx文件
            df = pl.DataFrame(
                {
                    "名称": [str(each["name"]) for each in data],
                    "品牌": [str(each["brand"]) for each in data],
                    "价格": [float(each["price"]) for each in data],
                    "波次名称": [
                        self._db_controller.convert_wave_serial_number_to_wave_name(
                            each["wave_serial_number"]
                        )
                        for each in data
                    ],
                    "入库时间": [
                        self._to_datetime(each["storage_time"]) for each in data
                    ],
                    "EAN13": [str(each["ean13"]) for each in data],
                }
            )
            save_dir = Path(cfg.get(cfg.retrieval_path))
            save_dir.mkdir(parents=True, exist_ok=True)
            EXCEL_FILE = (
                save_dir
                / f"出库信息{datetime.now().strftime('%Y-%m-%d-%H-%M-%S')}.xlsx"
            )
            df.write_excel(EXCEL_FILE)
            loguru.logger.debug(f"导出数据到Excel文件:{EXCEL_FILE}")
            loguru.logger.debug(f"本次导出了{df.height}条数据到Excel文件")
            return EXCEL_FILE
        except Exception as error:
            raise ExcelExportError(
                f"出库数据已经写入数据库，但生成出库 Excel 失败，请勿重复提交。原因：{error}"
            ) from error

    @staticmethod
    def _to_datetime(value: object) -> datetime:
        """将表格中的时间文本或 datetime 值统一转换为 datetime。"""
        if isinstance(value, datetime):
            return value
        return datetime.fromisoformat(str(value).strip())
