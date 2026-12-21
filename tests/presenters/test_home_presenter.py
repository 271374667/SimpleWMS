"""HomePresenter 测试：12 张卡片、刷新与浮窗生命周期。"""

from __future__ import annotations

from datetime import datetime

import pytest

from src.config import cfg
from src.presenter import home_presenter as hp_module
from src.presenter.home_presenter import HomePresenter
from tests.presenters.helpers import (
    FakeRunningThread,
    ImmediateQThreadWithReturn,
    MessageRecorder,
)


@pytest.fixture
def home_presenter(qapp, inventory_factory, wave_factory, batch_factory, monkeypatch):
    """构造主页数据与 presenter，并替换浮窗显示避免真实窗口干扰。"""

    def fake_show(self):
        self.flyout_view = self.get_view()

    monkeypatch.setattr(hp_module.CardFlyoutTableView, "show_flyout", fake_show)
    monkeypatch.setattr(hp_module, "QThreadWithReturn", ImmediateQThreadWithReturn)
    now = datetime.now()
    batch = batch_factory("202612001", created_time=now)
    wave = wave_factory("20261215001", created_time=now)
    inventory_factory(item_name="衣", brand="牌", price=10.0, batch=batch, is_sold=0)
    inventory_factory(
        item_name="衣", brand="牌", price=20.0, batch=batch, is_sold=1, wave=wave
    )
    presenter = HomePresenter()
    rec = MessageRecorder()
    rec.attach(presenter.get_view())
    return presenter, rec


class TestHomePresenter:
    def test_initial_labels_loaded(self, home_presenter):
        presenter, _ = home_presenter
        view = presenter.get_view()
        model = presenter.get_model()
        assert view.get_total_inbound_value_label().text() == "2 件"
        assert view.get_current_inventory_value_label().text() == "1 件"
        assert view.get_monthly_inbound_value_label().text() == "2 件"
        assert view.get_monthly_outbound_value_label().text() == "1 件"
        assert view.get_brand_chart_title_label().text() == "本月出库品牌 TOP 5"
        assert view.get_current_batch_label().text() == model.get_current_batch_name()
        assert view.get_current_wave_label().text() == model.get_current_wave_name()
        assert view.get_current_item_quantity_label().text() == str(
            model.get_current_item_quantity()
        )
        assert view.get_all_batch_label().text() == str(model.get_all_batch_number())

    def test_refresh_button_updates_labels_and_tips(self, home_presenter):
        presenter, rec = home_presenter
        view = presenter.get_view()
        view.get_all_batch_label().setText("stale")
        view.get_flush_tool_button().click()
        assert view.get_all_batch_label().text() == str(
            presenter.get_model().get_all_batch_number()
        )
        assert rec.has_infobar("success", "刷新成功", "所有的数据都已经刷新成功了哦~")

    def test_page_show_uses_saved_brand_count(self, home_presenter):
        presenter, _ = home_presenter
        cfg.set(cfg.home_retrieval_brand_count, 10)

        presenter.get_view().home_page_shown.emit()

        assert presenter.get_view().get_brand_chart_title_label().text() == (
            "本月出库品牌 TOP 10"
        )

    @pytest.mark.parametrize(
        ("card_getter", "expected_title"),
        [
            ("get_current_batch_card", "本月批次数据速览"),
            ("get_all_batch_card", "全部批次数据速览"),
            ("get_current_wave_card", "本月波次数据速览"),
            ("get_all_wave_card", "全部波次数据速览"),
            ("get_current_item_quantity_card", "本月商品数量速览"),
            ("get_all_item_quantity_card", "全部商品数量速览"),
            ("get_current_money_card", "本月商品金额速览"),
            ("get_all_money_card", "全部商品金额速览"),
            ("get_current_storage_card", "本月商品入库信息速览"),
            ("get_all_storage_card", "全部商品入库信息速览"),
            ("get_current_retrieval_card", "本月商品出库信息速览"),
            ("get_all_retrieval_card", "全部商品出库信息速览"),
        ],
    )
    def test_card_click_builds_flyout_and_cleans_on_close(
        self, home_presenter, card_getter, expected_title
    ):
        presenter, _ = home_presenter
        view = presenter.get_view()
        card = getattr(view, card_getter)()
        card.clicked.emit()
        assert len(presenter._active_flyouts) == 1
        flyout = presenter._active_flyouts[0]
        assert flyout.title == expected_title
        assert flyout.table.columnCount() == 3
        assert flyout.table.rowCount() >= 1
        # 关闭浮窗后从活跃列表移除
        flyout.flyout_closed.emit()
        assert presenter._active_flyouts == []

    def test_card_second_click_collapses_existing_flyout(self, home_presenter):
        presenter, _ = home_presenter
        card = presenter.get_view().get_current_batch_card()

        card.clicked.emit()
        assert len(presenter._active_flyouts) == 1

        # 已经展开时再次点击同一张卡片应收起，而不是再展开一个新的浮窗
        card.clicked.emit()
        assert presenter._active_flyouts == []

        # 收起后再次点击可以重新展开
        card.clicked.emit()
        assert len(presenter._active_flyouts) == 1

    def test_other_card_click_keeps_its_own_flyout_state(self, home_presenter):
        presenter, _ = home_presenter
        view = presenter.get_view()
        first_card = view.get_current_batch_card()
        second_card = view.get_all_batch_card()

        first_card.clicked.emit()
        second_card.clicked.emit()
        assert len(presenter._active_flyouts) == 2

        first_card.clicked.emit()
        assert len(presenter._active_flyouts) == 1
        assert presenter._active_flyouts[0].parent_widget is second_card

    def test_cleanup_nonexistent_flyout_ignored(self, home_presenter):
        presenter, _ = home_presenter
        presenter._cleanup_flyout(object())
        assert presenter._active_flyouts == []

    def test_getters(self, home_presenter):
        presenter, _ = home_presenter
        assert presenter.get_view() is not None
        assert presenter.get_model() is not None

    def test_refresh_shows_loading_then_success_state(self, home_presenter):
        presenter, rec = home_presenter
        rec.state_tooltips.clear()
        rec.finish_tooltips.clear()
        rec.infobars.clear()
        presenter.get_view().get_flush_tool_button().click()
        assert rec.state_tooltips[-1] == ("正在查询主页数据...", "请稍候...")
        assert rec.finish_tooltips
        assert rec.has_infobar("success", "刷新成功", "所有的数据都已经刷新成功了哦~")

    def test_query_failure_shows_error_dialog_and_finishes_state(
        self, home_presenter, monkeypatch
    ):
        presenter, rec = home_presenter
        rec.state_tooltips.clear()
        rec.finish_tooltips.clear()
        rec.infobars.clear()

        def fail_query():
            raise RuntimeError("主页统计查询超时")

        monkeypatch.setattr(presenter.get_model(), "get_all_storage", fail_query)
        presenter._flush_all_label(notify_success=True)
        assert rec.state_tooltips[-1] == ("正在查询主页数据...", "请稍候...")
        assert rec.finish_tooltips
        assert rec.error_dialogs
        assert rec.error_dialogs[-1][0] == "主页数据加载失败"
        assert "主页统计查询超时" in rec.error_dialogs[-1][1]
        assert not rec.has_infobar("success", "刷新成功")
        assert presenter.has_running_background_tasks() is False

    def test_refresh_while_running_marks_pending(self, home_presenter):
        presenter, _ = home_presenter
        presenter._is_query_running = True
        presenter._flush_all_label(notify_success=True)
        assert presenter._pending_refresh is True
        assert presenter._pending_notify is True

    def test_background_thread_status_and_shutdown(self, home_presenter):
        presenter, _ = home_presenter
        fake_thread = FakeRunningThread()
        fake_card_thread = FakeRunningThread()
        presenter._query_thread = fake_thread  # type: ignore[assignment]
        presenter._card_query_thread = fake_card_thread  # type: ignore[assignment]
        presenter._is_query_running = True
        presenter._is_card_query_running = True
        presenter._pending_refresh = True
        presenter._pending_notify = True
        assert presenter.has_running_background_tasks() is True
        presenter.shutdown_background_tasks()
        assert fake_thread.cancelled is True
        assert fake_card_thread.cancelled is True
        assert presenter._is_query_running is False
        assert presenter._is_card_query_running is False
        assert presenter._pending_refresh is False

    def test_card_query_shows_loading_and_failure_state(
        self, home_presenter, monkeypatch
    ):
        presenter, rec = home_presenter
        rec.state_tooltips.clear()
        rec.finish_tooltips.clear()
        rec.error_dialogs.clear()
        rec.infobars.clear()

        def fail_query():
            raise RuntimeError("速览查询超时")

        monkeypatch.setattr(
            presenter.get_model(), "get_current_batch_card_data", fail_query
        )
        presenter.get_view().get_current_batch_card().clicked.emit()
        assert rec.state_tooltips[-1] == ("正在加载速览数据...", "请稍候...")
        assert rec.finish_tooltips
        assert rec.error_dialogs[-1][0] == "主页速览加载失败"
        assert "速览查询超时" in rec.error_dialogs[-1][1]
        assert presenter.has_running_background_tasks() is False

    def test_card_click_ignored_while_card_query_running(self, home_presenter):
        presenter, rec = home_presenter
        presenter._is_card_query_running = True
        presenter.get_view().get_current_batch_card().clicked.emit()
        assert presenter._active_flyouts == []
        assert rec.has_infobar("info", "正在查询")
        presenter._is_card_query_running = False
