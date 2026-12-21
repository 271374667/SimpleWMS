from datetime import datetime
from typing import Optional

from sqlalchemy import text

from src.common.database import Session
from src.common.database.entity import model
from src.common.database.query_filter import IdFilter
from src.common.database.service.get_model_service import GetModelService


class AddModelService:
    def __init__(self):
        self._session = Session
        self._get_model_service = GetModelService()

    def add_one_record(
        self,
        inventory_model: model.Inventory,
        batch_model: model.Batch,
        wave_model: Optional[model.Wave] = None,
    ) -> None:
        """这个是为了导入数据库的时候用的,你需要先自己创建好批次和波次,然后再导入库存"""
        inventory_model.batch = batch_model
        if wave_model is not None:
            inventory_model.wave = wave_model
        self._session.add(inventory_model)
        self._session.commit()

    def add_many_records(
        self, inventory_models: list[model.Inventory], commit: bool = True
    ) -> None:
        """批量写入库存记录。

        Args:
            inventory_models: 待写入的库存模型列表。
            commit: 是否在本次调用结束时提交事务；为 False 时由调用方统一提交。
        """
        if not inventory_models:
            if commit:
                self._session.commit()
            return
        try:
            self._session.add_all(inventory_models)
            if commit:
                self._session.commit()
        except Exception:
            self._session.rollback()
            raise

    def add_inventory_batch(
        self,
        rows: list[tuple[str, str, float, str, str]],
        operator: str = "系统",
    ) -> None:
        """在单个事务中批量创建库存记录及所需批次。

        Args:
            rows: 每行格式为 ``(商品名称, 品牌, 价格, 批次序号, 批次名称)``。
            operator: 本次入库的操作人名称。

        Raises:
            Exception: 任意一行写入失败时整体回滚并重新抛出原始异常。
        """
        if not rows:
            return
        created_at = datetime.now()
        try:
            serials = {row[3] for row in rows}
            batch_map = {
                batch.batch_serial_number: batch
                for batch in self._session.query(model.Batch)
                .filter(model.Batch.batch_serial_number.in_(serials))
                .all()
            }
            new_batches: list[model.Batch] = []
            for item_name, brand, price, serial, batch_name in rows:
                if serial not in batch_map:
                    batch = model.Batch(
                        batch_serial_number=serial, batch_name=batch_name
                    )
                    batch_map[serial] = batch
                    new_batches.append(batch)
            if new_batches:
                self._session.add_all(new_batches)
                self._session.flush()
            for item_name, brand, price, serial, _batch_name in rows:
                # 使用 batch_id 关联，避免 Batch 的 single_parent 关系限制导致多条库存无法共享同一批次
                self._session.add(
                    model.Inventory(
                        item_name=item_name,
                        brand=brand,
                        price=price,
                        batch_id=batch_map[serial].id,
                        created_at=created_at,
                        created_by=operator,
                    )
                )
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise

    def add_import_records(
        self,
        batches: list[model.Batch],
        waves: list[model.Wave],
        inventories: list[model.Inventory],
        commit: bool = True,
    ) -> None:
        """在单个事务中写入导入的批次、波次与库存记录。

        Args:
            batches: 去重后的批次模型列表。
            waves: 去重后的波次模型列表。
            inventories: 已设置好外键 id 的库存模型列表。
            commit: 是否在本次调用结束时提交事务。
        """
        try:
            if batches:
                self._session.add_all(batches)
            if waves:
                self._session.add_all(waves)
            if batches or waves:
                self._session.flush()
            if inventories:
                self._session.add_all(inventories)
            if commit:
                self._session.commit()
        except Exception:
            self._session.rollback()
            raise

    def add_inventory(
        self,
        item_name: str,
        price: float,
        brand: str,
        batch: model.Batch,
        id: Optional[int] = None,
        is_active: Optional[int] = 1,
    ) -> model.Inventory:
        # 批次存在则获取批次，不存在则创建批次
        query = self._get_model_service.get_all_batch()
        query = IdFilter.batch_serial_number(query, batch.batch_serial_number)
        batch_sqlalchemy_model = query.first()
        if batch_sqlalchemy_model is None:
            batch_sqlalchemy_model = batch

        # MD一开始没想到需要备份导入数据库,想着不需要用到id和is_active,
        # 一开始没分离,现在为了省事直接用if判断
        if id is not None:
            inventory_sqlalchemy_model = model.Inventory(
                id=id,
                item_name=item_name,
                price=price,
                brand=brand,
                batch=batch_sqlalchemy_model,
                is_active=is_active,
            )
        else:
            inventory_sqlalchemy_model = model.Inventory(
                item_name=item_name,
                price=price,
                brand=brand,
                batch=batch_sqlalchemy_model,
            )
        return self.add_and_commit(inventory_sqlalchemy_model)

    def add_batch(
        self,
        batch_serial_number: str,
        batch_name: str,
        created_time: datetime,
        id: Optional[int] = None,
        is_active: Optional[int] = True,
    ) -> model.Batch:
        if id is None:
            batch_sqlalchemy_model = model.Batch(
                batch_serial_number=batch_serial_number,
                batch_name=batch_name,
                created_time=created_time,
            )
        else:
            batch_sqlalchemy_model = model.Batch(
                id=id,
                batch_serial_number=batch_serial_number,
                batch_name=batch_name,
                created_time=created_time,
                is_active=is_active,
            )
        return self.add_and_commit(batch_sqlalchemy_model)

    def add_wave(
        self,
        wave_serial_number: str,
        wave_name: str,
        created_time: datetime,
        id: Optional[int] = None,
        is_active: Optional[int] = True,
    ) -> model.Wave:
        if id is None:
            wave_sqlalchemy_model = model.Wave(
                wave_serial_number=wave_serial_number,
                wave_name=wave_name,
                created_time=created_time,
            )
        else:
            wave_sqlalchemy_model = model.Wave(
                id=id,
                wave_serial_number=wave_serial_number,
                wave_name=wave_name,
                created_time=created_time,
                is_active=is_active,
            )

        return self.add_and_commit(wave_sqlalchemy_model)

    def analyze_statistics(self) -> None:
        """刷新 SQLite 查询规划器统计信息（批量导入后调用）。"""
        self._session.execute(text("ANALYZE"))
        self._session.commit()

    def add_and_commit(self, new_model):
        # 其实我本来不想分出来的,但是Sourcery非要给我标波浪线,所以我就分出来了
        self._session.add(new_model)
        self._session.commit()
        return new_model
