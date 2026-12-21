from typing import Optional
from typing import Union

import loguru

from src.common.database import Session
from src.common.database.entity import model
from src.common.database.query_filter import IdFilter
from src.common.database.service.get_model_service import GetModelService
from src.common.database.utils import convert
from src.core.value_object import ReturnFailure


class SetModelService:
    def __init__(self):
        self._session = Session
        self._get_model_service = GetModelService()

    def set_wave_for_inventory(
        self, ean13: Union[str, int], wave: Optional[model.Wave]
    ) -> None:
        """设置波次
        Args:
            ean13: 物品的EAN13编码
            wave: 波次信息,如果为None则表示是设置退货
        """
        # 获取 EAN13 对应的库存
        if isinstance(ean13, int):
            ean13 = convert.EAN13Converter.convert_id_to_ean13(ean13)
        elif isinstance(ean13, str) and len(ean13) == 12:
            ean13 = convert.EAN13Converter.convert_length12str_to_ean13(ean13)

        # 检查是否有这个物品
        query = self._get_model_service.get_all_inventory()
        query = IdFilter.inventory_ean13(query, ean13)
        inventory_sqlalchemy_model = query.first()
        if not inventory_sqlalchemy_model:
            loguru.logger.warning(f"没有找到 EAN13 为 {ean13} 的商品")
            return

        # 如果为wave为None则表示是设置退货
        if wave is None:
            inventory_sqlalchemy_model.is_sold = 0
            inventory_sqlalchemy_model.return_times += 1
            inventory_sqlalchemy_model.wave = None
            inventory_sqlalchemy_model.wave_id = None
            loguru.logger.debug(f"设置 EAN13 为 {ean13} 的商品为退货")
            return

        # 检查是否有这个波次,没有则创建,没有再使用传入的wave创建
        query = self._get_model_service.get_all_wave()
        query = IdFilter.wave_serial_number(query, wave.wave_serial_number)
        wave_sqlalchemy_model = query.first()
        if wave_sqlalchemy_model is None:
            self._session.add(wave)
            wave_sqlalchemy_model = wave

        inventory_sqlalchemy_model.wave = wave_sqlalchemy_model
        inventory_sqlalchemy_model.is_sold = 1
        self._session.commit()
        loguru.logger.debug(
            f"设置 EAN13 为 {ean13} 的商品为波次 {wave.wave_serial_number}"
        )

    def set_waves_for_inventories(self, rows: list[tuple[str, str]]) -> None:
        """在单个事务中批量设置商品出库波次并标记为已售出。

        Args:
            rows: 每行格式为 ``(EAN13, 波次序号)``。

        Raises:
            ValueError: 存在数据库中没有对应库存的 EAN13。
            Exception: 任意一行写入失败时整体回滚并重新抛出原始异常。
        """
        if not rows:
            return
        try:
            id_to_ean: dict[int, str] = {}
            ean_to_id: dict[str, int] = {}
            for ean13, _ in rows:
                item_id = convert.EAN13Converter.convert_ean13_to_id(ean13)
                id_to_ean[item_id] = ean13
                ean_to_id[ean13] = item_id

            inventories = (
                self._session.query(model.Inventory)
                .filter(model.Inventory.id.in_(list(id_to_ean.keys())))
                .all()
            )
            inventory_map = {inventory.id: inventory for inventory in inventories}
            missing = [
                ean
                for ean, item_id in ean_to_id.items()
                if item_id not in inventory_map
            ]
            if missing:
                raise ValueError(
                    "以下商品在库存中不存在，已取消本次出库："
                    + "、".join(missing[:5])
                    + ("……" if len(missing) > 5 else "")
                )

            serials = {serial for _, serial in rows}
            wave_map = {
                wave.wave_serial_number: wave
                for wave in self._session.query(model.Wave)
                .filter(model.Wave.wave_serial_number.in_(serials))
                .all()
            }
            for ean13, wave_serial_number in rows:
                wave = wave_map.get(wave_serial_number)
                if wave is None:
                    wave = model.Wave(
                        wave_serial_number=wave_serial_number,
                        wave_name=convert.WaveConverter.convert_wave_serial_number_to_wave_name(
                            wave_serial_number
                        ),
                    )
                    self._session.add(wave)
                    wave_map[wave_serial_number] = wave
                inventory = inventory_map[ean_to_id[ean13]]
                inventory.wave = wave
                inventory.is_sold = 1
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise

    def set_inventories_return_and_sold(self, ean13s: list[str]) -> list[ReturnFailure]:
        """先整批校验、通过后在单个事务中批量设置退货状态并清空波次。

        Args:
            ean13s: 需要退货的商品 EAN13 列表。

        Returns:
            未通过校验的记录清单；为空表示整批校验通过并已提交退货。

        Raises:
            Exception: 任意一行写入失败时整体回滚并重新抛出原始异常。
        """
        if not ean13s:
            return []
        try:
            counts: dict[str, int] = {}
            for ean13 in ean13s:
                counts[ean13] = counts.get(ean13, 0) + 1

            ean_to_id: dict[str, int] = {}
            invalid_eans: set[str] = set()
            for ean13 in ean13s:
                if ean13 in ean_to_id or ean13 in invalid_eans:
                    continue
                try:
                    ean_to_id[ean13] = convert.EAN13Converter.convert_ean13_to_id(ean13)
                except (TypeError, ValueError):
                    invalid_eans.add(ean13)

            inventories = (
                self._session.query(model.Inventory)
                .filter(model.Inventory.id.in_(list(set(ean_to_id.values()))))
                .all()
            )
            inventory_map = {inventory.id: inventory for inventory in inventories}

            failures: list[ReturnFailure] = []
            for ean13 in ean13s:
                item_id = ean_to_id.get(ean13)
                inventory = inventory_map.get(item_id) if item_id is not None else None
                item_name = inventory.item_name if inventory is not None else ""
                if counts[ean13] > 1:
                    failures.append(
                        ReturnFailure(
                            ean13=ean13,
                            item_name=item_name,
                            reason=f"批内重复：同一 EAN13 出现 {counts[ean13]} 次",
                        )
                    )
                elif ean13 in invalid_eans:
                    failures.append(
                        ReturnFailure(
                            ean13=ean13,
                            item_name="",
                            reason="EAN13 格式无效",
                        )
                    )
                elif inventory is None:
                    failures.append(
                        ReturnFailure(
                            ean13=ean13,
                            item_name="",
                            reason="商品不存在",
                        )
                    )
                elif inventory.is_sold == 0:
                    failures.append(
                        ReturnFailure(
                            ean13=ean13,
                            item_name=item_name,
                            reason="商品未出库，无法退货",
                        )
                    )

            if failures:
                self._session.rollback()
                return failures

            for inventory in inventory_map.values():
                inventory.is_sold = 0
                inventory.return_times += 1
                inventory.wave = None
                inventory.wave_id = None
            self._session.commit()
            return []
        except Exception:
            self._session.rollback()
            raise

    def set_inventory_return_and_sold(self, ean13: str) -> None:
        """设置库存为退货和已售出,同时清空他的波次信息"""
        query = self._get_model_service.get_all_inventory()
        query = IdFilter.inventory_ean13(query, ean13)
        inventory_sqlalchemy_model = query.first()
        if not inventory_sqlalchemy_model:
            loguru.logger.warning(f"没有找到 EAN13 为 {ean13} 的商品")
            return

        inventory_sqlalchemy_model.is_sold = 0
        inventory_sqlalchemy_model.return_times += 1
        inventory_sqlalchemy_model.wave = None
        inventory_sqlalchemy_model.wave_id = None
        self._session.commit()
        loguru.logger.debug(f"设置 EAN13 为 {ean13} 的商品为退货")
