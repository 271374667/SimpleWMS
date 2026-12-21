"""主要功能测试清单（主页 ZhuYe001~ZhuYe018）自动化覆盖。

对应原手工测试清单：`.agents/docs/knowledge/software/0003_主要功能测试清单.md`
"""

from __future__ import annotations

from datetime import date, datetime
from types import SimpleNamespace

import pytest

from src.common.database.entity import model
from src.common.database.service.set_model_service import SetModelService
from src.presenter import home_presenter as hp_module
from src.presenter.home_presenter import HomePresenter
from src.view.home_view import HomeView
from tests.presenters.helpers import (
    ImmediateQThreadWithReturn,
    MessageRecorder,
)

FIXED_DATE = date(2026, 12, 15)
FIXED_NOW = datetime(2026, 12, 15, 10, 0, 0)
LAST_MONTH_FIRST = datetime(2026, 11, 1, 10, 0, 0)


class FakeDate(date):
    @classmethod
    def today(cls):
        return FIXED_DATE


class FakeDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return FIXED_NOW


@pytest.fixture
def frozen_home_time(monkeypatch):
    """固定主页统计的“今天”为 2026-12-15，保证 30 天窗口判断稳定。"""
    import src.common.database.controller.home_controller as home_controller_mod
    import src.common.database.query_filter as query_filter_mod
    import src.common.database.service.get_attribute_service as attr_mod

    monkeypatch.setattr(home_controller_mod, "datetime", FakeDateTime)
    monkeypatch.setattr(query_filter_mod, "date", FakeDate)
    monkeypatch.setattr(attr_mod, "date", FakeDate)
    monkeypatch.setattr(attr_mod, "datetime", FakeDateTime)
    return SimpleNamespace(today=FIXED_DATE, now=FIXED_NOW)


@pytest.fixture
def home_env(qapp, frozen_home_time, monkeypatch):
    monkeypatch.setattr(hp_module, "QThreadWithReturn", ImmediateQThreadWithReturn)
    presenter = HomePresenter()
    rec = MessageRecorder()
    rec.attach(presenter.get_view())
    return presenter, rec, frozen_home_time


def _refresh(presenter: HomePresenter) -> None:
    presenter.get_view().get_flush_tool_button().click()


def _bulk_add(session, batch, count: int, price: float = 100.0):
    items = [
        model.Inventory(
            item_name=f"商品{i}",
            brand=f"品牌{i % 5}",
            price=price,
            batch_id=batch.id,
        )
        for i in range(count)
    ]
    session.add_all(items)
    session.commit()
    return items


def _delete_some(session, batch, count: int) -> None:
    ids = [
        row.id
        for row in session.query(model.Inventory)
        .filter(model.Inventory.batch_id == batch.id)
        .order_by(model.Inventory.id)
        .limit(count)
        .all()
    ]
    session.query(model.Inventory).filter(model.Inventory.id.in_(ids)).delete(
        synchronize_session=False
    )
    session.commit()


class TestChecklistHome:
    def test_zhuye001_layout_and_background(self, qapp, monkeypatch):
        """ZhuYe001：主页结构与窗口背景样式（视觉颜色由代码样式约束）。"""
        from PySide6.QtWidgets import QWidget

        from src.view import main_view as main_view_module
        from src.view.main_view import MainView

        home = HomeView()
        assert home.objectName() == "HomePage"
        cards = [
            home.get_current_batch_card(),
            home.get_current_wave_card(),
            home.get_current_item_quantity_card(),
            home.get_current_money_card(),
            home.get_current_storage_card(),
            home.get_current_retrieval_card(),
            home.get_all_batch_card(),
            home.get_all_wave_card(),
            home.get_all_item_quantity_card(),
            home.get_all_money_card(),
            home.get_all_storage_card(),
            home.get_all_retrieval_card(),
        ]
        assert len(cards) == 12
        assert all(card is not None and not card.isHidden() for card in cards)
        assert home.layout() is not None

        pages = []
        for name in ("storage", "retrieval", "return", "database", "chart", "setting"):
            page = QWidget()
            page.setObjectName(name)
            pages.append(page)
        monkeypatch.setattr(
            main_view_module,
            "server",
            SimpleNamespace(stop=lambda: None),
        )
        view = MainView(home, *pages)
        assert "background-color: #fcfcfc" in view.styleSheet()

    def test_zhuye002_auto_batch_card_sequence(self, home_env, batch_factory, session):
        """ZhuYe002：当前批次卡片的自动批次流程（含原清单旧日期步骤现状）。"""
        presenter, _, _ = home_env
        view = presenter.get_view()
        assert view.get_current_batch_label().text() == "2026年12月第001批"

        batch2 = batch_factory("202612002", created_time=FIXED_NOW)
        _refresh(presenter)
        assert view.get_current_batch_label().text() == "2026年12月第002批"

        session.delete(batch2)
        session.commit()
        _refresh(presenter)
        assert view.get_current_batch_label().text() == "2026年12月第001批"

        batch_factory("202611001", created_time=LAST_MONTH_FIRST)
        _refresh(presenter)
        # 只读预览不落库：本月没有批次时始终显示本月第 001 批
        assert view.get_current_batch_label().text() == "2026年12月第001批"

    def test_zhuye003_batch_card_sequence(self, home_env, batch_factory, session):
        """ZhuYe003：批次卡片数据在新增/删除批次后的变化。"""
        presenter, _, _ = home_env
        view = presenter.get_view()
        assert view.get_current_batch_label().text() == "2026年12月第001批"

        batch2 = batch_factory("202612002", created_time=FIXED_NOW)
        _refresh(presenter)
        assert view.get_current_batch_label().text() == "2026年12月第002批"

        batch3 = batch_factory("202612003", created_time=FIXED_NOW)
        _refresh(presenter)
        assert view.get_current_batch_label().text() == "2026年12月第003批"

        session.delete(batch2)
        session.commit()
        _refresh(presenter)
        assert view.get_current_batch_label().text() == "2026年12月第003批"

        session.delete(batch3)
        session.commit()
        _refresh(presenter)
        assert view.get_current_batch_label().text() == "2026年12月第001批"

    def test_zhuye004_auto_wave_card_sequence(self, home_env, wave_factory, session):
        """ZhuYe004：当前波次卡片的自动波次流程（含原清单旧日期步骤现状）。"""
        presenter, _, _ = home_env
        view = presenter.get_view()
        assert view.get_current_wave_label().text() == "2026年12月15日第001波"

        wave2 = wave_factory("20261215002", created_time=FIXED_NOW)
        _refresh(presenter)
        assert view.get_current_wave_label().text() == "2026年12月15日第002波"

        session.delete(wave2)
        session.commit()
        _refresh(presenter)
        assert view.get_current_wave_label().text() == "2026年12月15日第001波"

        wave_factory("20261101001", created_time=LAST_MONTH_FIRST)
        # 只读刷新不再写库，旧月份波次不会触发唯一约束冲突，标签显示今日 001 波
        presenter._flush_all_label()
        assert view.get_current_wave_label().text() == "2026年12月15日第001波"

    def test_zhuye005_wave_card_sequence(self, home_env, wave_factory, session):
        """ZhuYe005：波次卡片数据在新增/删除波次后的变化。"""
        presenter, _, _ = home_env
        view = presenter.get_view()
        assert view.get_current_wave_label().text() == "2026年12月15日第001波"

        wave2 = wave_factory("20261215002", created_time=FIXED_NOW)
        _refresh(presenter)
        assert view.get_current_wave_label().text() == "2026年12月15日第002波"

        wave3 = wave_factory("20261215003", created_time=FIXED_NOW)
        _refresh(presenter)
        assert view.get_current_wave_label().text() == "2026年12月15日第003波"

        session.delete(wave2)
        session.commit()
        _refresh(presenter)
        assert view.get_current_wave_label().text() == "2026年12月15日第003波"

        session.delete(wave3)
        session.commit()
        _refresh(presenter)
        assert view.get_current_wave_label().text() == "2026年12月15日第001波"

    def test_zhuye006_current_item_quantity_card(
        self, home_env, batch_factory, session
    ):
        """ZhuYe006：库存总量卡片（近 30 天未售出）。"""
        presenter, _, _ = home_env
        view = presenter.get_view()
        assert view.get_current_item_quantity_label().text() == "0"

        current_batch = batch_factory("202612010", created_time=FIXED_NOW)
        old_batch = batch_factory("202611010", created_time=LAST_MONTH_FIRST)
        _bulk_add(session, current_batch, 100)
        _refresh(presenter)
        assert view.get_current_item_quantity_label().text() == "100"

        _bulk_add(session, old_batch, 100)
        _refresh(presenter)
        assert view.get_current_item_quantity_label().text() == "100"

        _delete_some(session, current_batch, 50)
        _refresh(presenter)
        assert view.get_current_item_quantity_label().text() == "50"

    def test_zhuye007_current_money_card(self, home_env, batch_factory, session):
        """ZhuYe007：库存金额卡片（近 30 天未售出金额和）。"""
        presenter, _, _ = home_env
        view = presenter.get_view()
        assert float(view.get_current_money_label().text()) == 0

        current_batch = batch_factory("202612010", created_time=FIXED_NOW)
        old_batch = batch_factory("202611010", created_time=LAST_MONTH_FIRST)
        _bulk_add(session, current_batch, 10, price=100.0)
        _refresh(presenter)
        assert float(view.get_current_money_label().text()) == 1000.0

        _bulk_add(session, old_batch, 10, price=100.0)
        _refresh(presenter)
        assert float(view.get_current_money_label().text()) == 1000.0

        _delete_some(session, current_batch, 5)
        _refresh(presenter)
        assert float(view.get_current_money_label().text()) == 500.0

    def test_zhuye008_current_storage_card(self, home_env, batch_factory, session):
        """ZhuYe008：本月进货卡片（近 30 天全部入库条数）。"""
        presenter, _, _ = home_env
        view = presenter.get_view()
        assert view.get_current_storage_label().text() == "0"

        current_batch = batch_factory("202612010", created_time=FIXED_NOW)
        old_batch = batch_factory("202611010", created_time=LAST_MONTH_FIRST)
        _bulk_add(session, current_batch, 10)
        _refresh(presenter)
        assert view.get_current_storage_label().text() == "10"

        _bulk_add(session, old_batch, 10)
        _refresh(presenter)
        assert view.get_current_storage_label().text() == "10"

        _delete_some(session, current_batch, 5)
        _refresh(presenter)
        assert view.get_current_storage_label().text() == "5"

    def test_zhuye009_current_retrieval_card(
        self,
        home_env,
        batch_factory,
        wave_factory,
        inventory_factory,
        session,
        ean13_of,
    ):
        """ZhuYe009：本月出库数量按出库波次日期统计，退货后减少。"""
        presenter, _, _ = home_env
        view = presenter.get_view()
        assert view.get_current_retrieval_label().text() == "0"

        current_batch = batch_factory("202612010", created_time=FIXED_NOW)
        current_wave = wave_factory("20261215001", created_time=FIXED_NOW)
        inv = inventory_factory(
            item_name="本月售出衣",
            brand="牌",
            price=100.0,
            batch=current_batch,
            wave=current_wave,
            is_sold=0,
        )
        inv.is_sold = 1
        session.commit()
        _refresh(presenter)
        assert view.get_current_retrieval_label().text() == "1"

        SetModelService().set_inventory_return_and_sold(ean13_of(inv.id))
        session.commit()
        _refresh(presenter)
        assert view.get_current_retrieval_label().text() == "0"

        old_batch = batch_factory("202611010", created_time=LAST_MONTH_FIRST)
        old_wave = wave_factory("20261101001", created_time=LAST_MONTH_FIRST)
        old_inv = inventory_factory(
            item_name="上月售出衣",
            brand="牌",
            price=100.0,
            batch=old_batch,
            wave=current_wave,
            is_sold=1,
        )
        _refresh(presenter)
        assert view.get_current_retrieval_label().text() == "1"

        older_wave_inv = inventory_factory(
            item_name="上月出库衣",
            brand="牌",
            price=100.0,
            batch=old_batch,
            wave=old_wave,
            is_sold=1,
        )
        session.commit()
        _refresh(presenter)
        assert view.get_current_retrieval_label().text() == "1"
        assert old_inv.wave_id == current_wave.id
        assert older_wave_inv.wave_id == old_wave.id

    def test_current_retrieval_brand_chart_ranks_and_limits(
        self, home_env, batch_factory, wave_factory, inventory_factory
    ):
        presenter, _, _ = home_env
        current_batch = batch_factory("202611020", created_time=LAST_MONTH_FIRST)
        current_wave = wave_factory("20261215002", created_time=FIXED_NOW)
        previous_wave = wave_factory("20261101002", created_time=LAST_MONTH_FIRST)

        for brand, quantity in (
            ("品牌B", 3),
            ("品牌A", 3),
            ("品牌C", 2),
            ("品牌D", 1),
            ("品牌E", 1),
            ("品牌F", 1),
            ("品牌G", 1),
            ("品牌H", 1),
            ("品牌I", 1),
            ("品牌J", 1),
            ("品牌K", 1),
            ("品牌L", 1),
        ):
            for _ in range(quantity):
                inventory_factory(
                    brand=brand,
                    batch=current_batch,
                    wave=current_wave,
                    is_sold=1,
                )

        inventory_factory(
            brand="上月出库品牌",
            batch=current_batch,
            wave=previous_wave,
            is_sold=1,
        )

        top_five = presenter.get_model().get_current_retrieval_brand_chart_data(5)
        top_ten = presenter.get_model().get_current_retrieval_brand_chart_data(10)

        assert [item["brand"] for item in top_five] == [
            "品牌A",
            "品牌B",
            "品牌C",
            "品牌D",
            "品牌E",
        ]
        assert [item["retrieval_number"] for item in top_five] == [3, 3, 2, 1, 1]
        assert len(top_ten) == 10
        assert "上月出库品牌" not in [item["brand"] for item in top_ten]

    def test_zhuye010_all_batch_count_card(self, home_env, batch_factory, session):
        """ZhuYe010：创业回顾总批次数卡片随批次增减变化。"""
        presenter, _, _ = home_env
        view = presenter.get_view()
        # 初始化只做查询统计，不再自动创建批次
        assert view.get_all_batch_label().text() == "0"

        batch2 = batch_factory("202612002", created_time=FIXED_NOW)
        _refresh(presenter)
        assert view.get_all_batch_label().text() == "1"

        session.delete(batch2)
        session.commit()
        _refresh(presenter)
        assert view.get_all_batch_label().text() == "0"

    def test_zhuye011_batch_card_data_sequence(self, home_env, batch_factory, session):
        """ZhuYe011：创业回顾侧批次数据序列。"""
        presenter, _, _ = home_env
        view = presenter.get_view()
        assert view.get_current_batch_label().text() == "2026年12月第001批"

        batch2 = batch_factory("202612002", created_time=FIXED_NOW)
        _refresh(presenter)
        assert view.get_current_batch_label().text() == "2026年12月第002批"

        batch3 = batch_factory("202612003", created_time=FIXED_NOW)
        _refresh(presenter)
        assert view.get_current_batch_label().text() == "2026年12月第003批"

        session.delete(batch2)
        session.commit()
        _refresh(presenter)
        assert view.get_current_batch_label().text() == "2026年12月第003批"

        session.delete(batch3)
        session.commit()
        _refresh(presenter)
        assert view.get_current_batch_label().text() == "2026年12月第001批"

    def test_zhuye012_auto_wave_card_sequence(self, home_env, wave_factory, session):
        """ZhuYe012：创业回顾侧当前波次卡片流程。"""
        presenter, _, _ = home_env
        view = presenter.get_view()
        assert view.get_current_wave_label().text() == "2026年12月15日第001波"

        wave2 = wave_factory("20261215002", created_time=FIXED_NOW)
        _refresh(presenter)
        assert view.get_current_wave_label().text() == "2026年12月15日第002波"

        session.delete(wave2)
        session.commit()
        _refresh(presenter)
        assert view.get_current_wave_label().text() == "2026年12月15日第001波"

        wave_factory("20261101001", created_time=LAST_MONTH_FIRST)
        presenter._flush_all_label()
        assert view.get_current_wave_label().text() == "2026年12月15日第001波"

    def test_zhuye013_all_wave_count_and_data_card(
        self, home_env, wave_factory, session
    ):
        """ZhuYe013：创业回顾总波次数与波次数据变化。"""
        presenter, _, _ = home_env
        view = presenter.get_view()
        # 初始化只做查询统计，不再自动创建波次
        assert view.get_all_wave_label().text() == "0"
        assert view.get_current_wave_label().text() == "2026年12月15日第001波"

        wave2 = wave_factory("20261215002", created_time=FIXED_NOW)
        _refresh(presenter)
        assert view.get_all_wave_label().text() == "1"
        assert view.get_current_wave_label().text() == "2026年12月15日第002波"

        wave3 = wave_factory("20261215003", created_time=FIXED_NOW)
        _refresh(presenter)
        assert view.get_all_wave_label().text() == "2"
        assert view.get_current_wave_label().text() == "2026年12月15日第003波"

        session.delete(wave2)
        session.commit()
        _refresh(presenter)
        assert view.get_all_wave_label().text() == "1"
        assert view.get_current_wave_label().text() == "2026年12月15日第003波"

        session.delete(wave3)
        session.commit()
        _refresh(presenter)
        assert view.get_all_wave_label().text() == "0"
        assert view.get_current_wave_label().text() == "2026年12月15日第001波"

    def test_zhuye014_all_item_quantity_card(self, home_env, batch_factory, session):
        """ZhuYe014：创业回顾仓库过往存储总数卡片。"""
        presenter, _, _ = home_env
        view = presenter.get_view()
        assert view.get_all_item_quantity_label().text() == "0"

        current_batch = batch_factory("202612010", created_time=FIXED_NOW)
        old_batch = batch_factory("202611010", created_time=LAST_MONTH_FIRST)
        _bulk_add(session, current_batch, 100)
        _refresh(presenter)
        assert view.get_all_item_quantity_label().text() == "100"

        _bulk_add(session, old_batch, 100)
        _refresh(presenter)
        assert view.get_all_item_quantity_label().text() == "200"

        _delete_some(session, current_batch, 50)
        _refresh(presenter)
        assert view.get_all_item_quantity_label().text() == "150"

    def test_zhuye015_all_money_card(self, home_env, batch_factory, session):
        """ZhuYe015：创业回顾总投入卡片。"""
        presenter, _, _ = home_env
        view = presenter.get_view()
        assert float(view.get_all_money_label().text()) == 0

        current_batch = batch_factory("202612010", created_time=FIXED_NOW)
        old_batch = batch_factory("202611010", created_time=LAST_MONTH_FIRST)
        _bulk_add(session, current_batch, 10, price=100.0)
        _refresh(presenter)
        assert float(view.get_all_money_label().text()) == 1000.0

        _bulk_add(session, old_batch, 10, price=100.0)
        _refresh(presenter)
        assert float(view.get_all_money_label().text()) == 2000.0

        _delete_some(session, current_batch, 5)
        _refresh(presenter)
        assert float(view.get_all_money_label().text()) == 1500.0

    def test_zhuye016_all_storage_card(self, home_env, batch_factory, session):
        """ZhuYe016：创业回顾过往所有进货数量卡片。"""
        presenter, _, _ = home_env
        view = presenter.get_view()
        assert view.get_all_storage_label().text() == "0"

        current_batch = batch_factory("202612010", created_time=FIXED_NOW)
        old_batch = batch_factory("202611010", created_time=LAST_MONTH_FIRST)
        _bulk_add(session, current_batch, 10)
        _refresh(presenter)
        assert view.get_all_storage_label().text() == "10"

        _bulk_add(session, old_batch, 10)
        _refresh(presenter)
        assert view.get_all_storage_label().text() == "20"

        _delete_some(session, current_batch, 5)
        _refresh(presenter)
        assert view.get_all_storage_label().text() == "15"

    def test_zhuye017_all_retrieval_card(
        self, home_env, batch_factory, inventory_factory, session, ean13_of
    ):
        """ZhuYe017：创业回顾过往所有售出数量卡片。"""
        presenter, _, _ = home_env
        view = presenter.get_view()
        assert view.get_all_retrieval_label().text() == "0"

        current_batch = batch_factory("202612010", created_time=FIXED_NOW)
        inv = inventory_factory(
            item_name="本月售出衣",
            brand="牌",
            price=100.0,
            batch=current_batch,
            is_sold=1,
        )
        _refresh(presenter)
        assert view.get_all_retrieval_label().text() == "1"

        SetModelService().set_inventory_return_and_sold(ean13_of(inv.id))
        session.commit()
        _refresh(presenter)
        assert view.get_all_retrieval_label().text() == "0"

        old_batch = batch_factory("202611010", created_time=LAST_MONTH_FIRST)
        inventory_factory(
            item_name="上月售出衣",
            brand="牌",
            price=100.0,
            batch=old_batch,
            is_sold=1,
        )
        _refresh(presenter)
        assert view.get_all_retrieval_label().text() == "1"

    def test_zhuye018_refresh_button_updates_after_external_change(
        self, home_env, batch_factory, session
    ):
        """ZhuYe018：刷新按钮在数据库外部变化后重新读取卡片数值。"""
        presenter, rec, _ = home_env
        view = presenter.get_view()
        assert view.get_all_item_quantity_label().text() == "0"

        batch = batch_factory("202612010", created_time=FIXED_NOW)
        session.add(
            model.Inventory(
                item_name="刷新验证",
                brand="牌",
                price=10.0,
                batch=batch,
            )
        )
        session.commit()
        # 未点击刷新前界面仍保留旧值
        assert view.get_all_item_quantity_label().text() == "0"

        _refresh(presenter)
        assert view.get_all_item_quantity_label().text() == "1"
        assert rec.has_infobar("success", "刷新成功", "所有的数据都已经刷新成功了哦~")
