from datetime import date
from datetime import datetime
from typing import Optional, Tuple

import loguru
from sqlalchemy import func

from src.common.database import Session
from src.common.database.entity import model
from src.common.database.query_filter import TimeFilter, TimeFilterEnum
from src.common.database.service.add_model_service import AddModelService
from src.common.database.service.get_model_service import GetModelService
from src.common.database.utils import serial_number
from src.common.database.utils.convert import BatchConverter, WaveConverter


class GetAttributeService:
    def __init__(self):
        self._session = Session
        self._get_model_service = GetModelService()
        self._add_model_service = AddModelService()

    # 返回 id
    def get_batch_latest_id(self) -> int:
        batch = self._session.query(model.Batch).order_by(model.Batch.id.desc()).first()
        return 0 if batch is None else batch.id

    def get_wave_latest_id(self) -> int:
        wave = self._session.query(model.Wave).order_by(model.Wave.id.desc()).first()
        return 0 if wave is None else wave.id

    def get_inventory_latest_id(self) -> int:
        inventory = (
            self._session.query(model.Inventory)
            .order_by(model.Inventory.id.desc())
            .first()
        )
        return 0 if inventory is None else inventory.id

    # 返回 serial_number
    def get_all_batch_serial_number_this_month(self) -> list[str]:
        query = self._get_model_service.get_all_batch()
        query = TimeFilter.batch_created_time(
            query, time_filter_enum=TimeFilterEnum.Month
        )
        batch_sqlalchemy_model = query.all()
        return [x.batch_serial_number for x in batch_sqlalchemy_model]

    def get_all_wave_serial_number_this_month(self) -> list[str]:
        query = self._get_model_service.get_all_wave()
        query = TimeFilter.wave_created_time(
            query, time_filter_enum=TimeFilterEnum.Month
        )
        wave_sqlalchemy_model = query.all()
        return [x.wave_serial_number for x in wave_sqlalchemy_model]

    def _create_batch(self, batch_serial_number: str) -> model.Batch:
        """生成批次序号对应的名称并持久化到数据库"""
        batch_name = BatchConverter.convert_batch_serial_number_to_batch_name(
            batch_serial_number
        )
        batch = self._add_model_service.add_batch(
            batch_serial_number=batch_serial_number,
            batch_name=batch_name,
            created_time=datetime.now(),
        )
        loguru.logger.success(f"自动创建批次: {batch_serial_number} ({batch_name})")
        return batch

    def _create_wave(self, wave_serial_number: str) -> model.Wave:
        """生成波次序号对应的名称并持久化到数据库"""
        wave_name = WaveConverter.convert_wave_serial_number_to_wave_name(
            wave_serial_number
        )
        wave = self._add_model_service.add_wave(
            wave_serial_number=wave_serial_number,
            wave_name=wave_name,
            created_time=datetime.now(),
        )
        loguru.logger.success(f"自动创建波次: {wave_serial_number} ({wave_name})")
        return wave

    def get_latest_batch_serial_number(self) -> str:
        """获取最新的批次序号，不存在时自动创建并持久化"""
        today = date.today()
        year = today.year
        month = today.month

        # 如果本月没有任何批次，自动创建第一个批次
        batchs_this_month = self.get_all_batch_serial_number_this_month()
        if not batchs_this_month:
            new_serial = f"{year}{month:02d}001"
            loguru.logger.debug(f"本月没有任何批次，自动创建批次 {new_serial}")
            self._create_batch(new_serial)
            return new_serial

        latest_batch_query = self._get_model_service.get_all_batch().order_by(
            model.Batch.id.desc()
        )
        latest_batch = latest_batch_query.first()
        # 如果最新批次是今天的，直接复用
        if latest_batch.created_time.day == today.day:
            loguru.logger.debug(
                f"今天已有批次，复用批次号 {latest_batch.batch_serial_number}"
            )
            return latest_batch.batch_serial_number

        # 今天尚无批次，在上一个批次序号基础上 +1 并创建
        lastest_batch_int = serial_number.parser_serial_number_to_int(
            latest_batch.batch_serial_number
        )
        new_serial = f"{year}{month:02d}{lastest_batch_int + 1:03d}"
        loguru.logger.debug(f"今天尚无批次，自动创建批次 {new_serial}")
        self._create_batch(new_serial)
        return new_serial

    def get_latest_wave_serial_number(self) -> str:
        """获取最新的波次序号，今天不存在时自动创建并持久化"""
        today = date.today()
        year = today.year
        month = today.month
        day = today.day

        latest_wave = (
            self._get_model_service.get_all_wave()
            .order_by(model.Wave.id.desc())
            .first()
        )

        if latest_wave is None:
            new_serial = f"{year}{month:02d}{day:02d}001"
            loguru.logger.debug(f"暂无任何波次，自动创建首个波次 {new_serial}")
            self._create_wave(new_serial)
            return new_serial

        lt = latest_wave.created_time
        if lt.year == year and lt.month == month and lt.day == day:
            loguru.logger.debug(
                f"今天已有波次，复用波次号 {latest_wave.wave_serial_number}"
            )
            return latest_wave.wave_serial_number

        # 今天尚无波次，从 001 重新开始并创建
        new_serial = f"{year}{month:02d}{day:02d}001"
        loguru.logger.debug(f"今天尚无波次，自动创建波次 {new_serial}")
        self._create_wave(new_serial)
        return new_serial

    # 分组获取
    def get_sold_inventory_and_count_group_by_batch_brand_name(
        self,
    ) -> list[tuple[str, str, str, datetime, int, int]]:
        """获取已售出的商品数量"""
        return (
            self._session.query(
                model.Inventory.item_name,
                model.Inventory.brand,
                model.Batch.batch_serial_number,
                model.Batch.created_time,
                func.count(1),
                model.Inventory.return_times,
            )
            .join(model.Batch, model.Inventory.batch_id == model.Batch.id)
            .filter(model.Inventory.is_sold == 1)
            .group_by(
                model.Inventory.batch_id,
                model.Inventory.brand,
                model.Inventory.item_name,
            )
            .all()
        )

    def get_unsold_inventory_and_count_group_by_batch_brand_name(
        self, limit: Optional[int] = None, offset: Optional[int] = None
    ) -> list[Tuple[str, str, str, datetime, int, int]]:
        """获取未售出的商品数量"""
        return (
            self._session.query(
                model.Inventory.item_name,
                model.Inventory.brand,
                model.Batch.batch_serial_number,
                model.Batch.created_time,
                func.count(1),
                model.Inventory.return_times,
            )
            .join(model.Batch, model.Inventory.batch_id == model.Batch.id)
            .filter(model.Inventory.is_sold == 0)
            .group_by(
                model.Inventory.batch_id,
                model.Inventory.brand,
                model.Inventory.item_name,
            )
            .limit(limit)
            .offset(offset)
            .all()
        )

    def get_all_inventory_and_count_group_by_batch_brand_name(
        self, limit: Optional[int] = None, offset: Optional[int] = None
    ) -> list[tuple[str, str, str, datetime, int, int]]:
        """获取所有的商品数量"""
        return (
            self._session.query(
                model.Inventory.item_name,
                model.Inventory.brand,
                model.Batch.batch_serial_number,
                model.Batch.created_time,
                func.count(1),
                model.Inventory.return_times,
            )
            .join(model.Batch, model.Inventory.batch_id == model.Batch.id)
            .group_by(
                model.Inventory.batch_id,
                model.Inventory.brand,
                model.Inventory.item_name,
            )
            .limit(limit)
            .offset(offset)
            .all()
        )


if __name__ == "__main__":
    from pprint import pprint

    g = GetAttributeService()
    # print(g.get_latest_batch_serial_number())
    # pprint(g.get_all_inventory_and_count_group_by_batch_brand_name())
    pprint(g.get_latest_batch_serial_number())
    pprint(g.get_latest_wave_serial_number())
