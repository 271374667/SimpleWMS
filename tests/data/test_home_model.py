"""HomeModel 薄转发方法测试。"""

from __future__ import annotations

from datetime import datetime

from src.model.home_model import HomeModel


class TestHomeModel:
    def test_all_methods(self, inventory_factory, wave_factory):
        wave = wave_factory("20240101001", created_time=datetime.now())
        inventory_factory(item_name="衣", brand="牌", price=12.34, wave=wave)
        model = HomeModel()
        assert model.get_current_batch_name()
        assert model.get_current_wave_name()
        assert model.get_current_item_quantity() == 1
        assert model.get_current_money() == 12.34
        assert model.get_current_storage() == 1
        assert model.get_current_retrieval() == 0
        assert model.get_all_batch_number() >= 1
        assert model.get_all_wave_number() >= 1
        assert model.get_all_item_quantity() == 1
        assert model.get_all_money() == 12.34
        assert model.get_all_storage() == 1
        assert model.get_all_retrieval() == 0
        assert model.get_current_batch_card_data() is not None
        assert model.get_all_batch_card_data() is not None
        assert model.get_current_wave_card_data() is not None
        assert model.get_all_wave_card_data() is not None
        assert model.get_current_item_quantity_card_data() is not None
        assert model.get_all_item_quantity_card_data() is not None
        assert model.get_current_money_card_data() is not None
        assert model.get_all_money_card_data() is not None
        assert model.get_current_storage_card_data() is not None
        assert model.get_all_storage_card_data() is not None
        assert model.get_current_retrieval_card_data() is not None
        assert model.get_all_retrieval_card_data() is not None
