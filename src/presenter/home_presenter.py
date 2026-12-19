from PySide6.QtWidgets import QWidget

from src.core.dict_typing import (
    BatchCardDict,
    ItemQuantityCardDict,
    MoneyCardDict,
    StorageCardDict,
    WaveCardDict,
    RetrievalCardDict,
)
from src.common.plugins.chart_plugins.chart.monthly_brand_retrieval_chart import (
    MonthlyBrandRetrievalChart,
)
from src.config import cfg
from src.model.home_model import HomeModel
from src.table_handler import TableHandler
from src.view.component_view.card_flyout_table_view import CardFlyoutTableView
from src.view.home_view import HomeView


class HomePresenter:
    def __init__(self):
        self._view = HomeView()
        self._model = HomeModel()
        self._active_flyouts: list[CardFlyoutTableView] = []
        self._flush_all_label()
        self._connect_signal()

    def get_view(self) -> HomeView:
        return self._view

    def get_model(self) -> HomeModel:
        return self._model

    def _make_flyout(self, parent_widget: QWidget) -> CardFlyoutTableView:
        """创建 flyout 并追踪引用，关闭时自动从列表中移除。"""
        ui = self.get_view()
        flyout = CardFlyoutTableView(ui, parent_widget)
        flyout.flyout_closed.connect(lambda: self._cleanup_flyout(flyout))
        self._active_flyouts.append(flyout)
        return flyout

    def _cleanup_flyout(self, flyout: CardFlyoutTableView) -> None:
        """flyout 关闭后从活跃列表中移除。"""
        try:
            self._active_flyouts.remove(flyout)
        except ValueError:
            pass

    def _close_active_flyout_if_any(self, card: QWidget) -> bool:
        """若该卡片已有展开的速览浮窗则收起它。

        Args:
            card: 被点击的卡片控件。

        Returns:
            该卡片原先是否存在展开的浮窗。
        """
        for flyout in self._active_flyouts:
            if flyout.parent_widget is card:
                flyout.close_flyout()
                self._cleanup_flyout(flyout)
                return True
        return False

    def _current_batch_clicked(self) -> None:
        ui = self.get_view()
        card = ui.get_current_batch_card()
        if self._close_active_flyout_if_any(card):
            return
        flyout = self._make_flyout(card)
        flyout.set_title("本月批次数据速览")
        flyout.set_content("显示本月的批次数据,以及每一个批次一共有多少商品")
        handler = TableHandler(flyout.table)
        handler.set_show_headers(["批次序号", "创建时间", "商品数量"])
        handler.set_headers(BatchCardDict)
        handler.set_data(self.get_model().get_current_batch_card_data())
        flyout.show_flyout()

    def _all_batch_clicked(self) -> None:
        ui = self.get_view()
        card = ui.get_all_batch_card()
        if self._close_active_flyout_if_any(card):
            return
        flyout = self._make_flyout(card)
        flyout.set_title("全部批次数据速览")
        flyout.set_content("显示所有的的批次数据,以及每一个批次一共有多少商品")
        handler = TableHandler(flyout.table)
        handler.set_show_headers(["批次序号", "创建时间", "商品数量"])
        handler.set_headers(BatchCardDict)
        handler.set_data(self.get_model().get_all_batch_card_data())
        flyout.show_flyout()

    def _current_wave_clicked(self) -> None:
        ui = self.get_view()
        card = ui.get_current_wave_card()
        if self._close_active_flyout_if_any(card):
            return
        flyout = self._make_flyout(card)
        flyout.set_title("本月波次数据速览")
        flyout.set_content("显示本月的的波次数据,以及每一个波次一共有多少商品")
        handler = TableHandler(flyout.table)
        handler.set_show_headers(["波次序号", "创建时间", "商品数量"])
        handler.set_headers(WaveCardDict)
        handler.set_data(self.get_model().get_current_wave_card_data())
        flyout.show_flyout()

    def _all_wave_clicked(self) -> None:
        ui = self.get_view()
        card = ui.get_all_wave_card()
        if self._close_active_flyout_if_any(card):
            return
        flyout = self._make_flyout(card)
        flyout.set_title("全部波次数据速览")
        flyout.set_content("显示所有的的波次数据,以及每一个波次一共有多少商品")
        handler = TableHandler(flyout.table)
        handler.set_show_headers(["波次序号", "创建时间", "商品数量"])
        handler.set_headers(WaveCardDict)
        handler.set_data(self.get_model().get_all_wave_card_data())
        flyout.show_flyout()

    def _current_item_quantity_clicked(self) -> None:
        ui = self.get_view()
        card = ui.get_current_item_quantity_card()
        if self._close_active_flyout_if_any(card):
            return
        flyout = self._make_flyout(card)
        flyout.set_title("本月商品数量速览")
        flyout.set_content("显示本月的商品数量")
        handler = TableHandler(flyout.table)
        handler.set_headers(ItemQuantityCardDict)
        handler.set_show_headers(["商品名称", "商品品牌", "商品数量"])
        handler.set_data(self.get_model().get_current_item_quantity_card_data())
        flyout.show_flyout()

    def _all_item_quantity_clicked(self) -> None:
        ui = self.get_view()
        card = ui.get_all_item_quantity_card()
        if self._close_active_flyout_if_any(card):
            return
        flyout = self._make_flyout(card)
        flyout.set_title("全部商品数量速览")
        flyout.set_content("显示所有的商品数量")
        handler = TableHandler(flyout.table)
        handler.set_headers(ItemQuantityCardDict)
        handler.set_show_headers(["商品名称", "商品品牌", "商品数量"])
        handler.set_data(self.get_model().get_all_item_quantity_card_data())
        flyout.show_flyout()

    def _current_money_clicked(self) -> None:
        ui = self.get_view()
        card = ui.get_current_money_card()
        if self._close_active_flyout_if_any(card):
            return
        flyout = self._make_flyout(card)
        flyout.set_title("本月商品金额速览")
        flyout.set_content("显示本月的商品金额")
        handler = TableHandler(flyout.table)
        handler.set_headers(MoneyCardDict)
        handler.set_show_headers(["商品名称", "商品品牌", "商品金额"])
        handler.set_data(self.get_model().get_current_money_card_data())
        flyout.show_flyout()

    def _all_money_clicked(self) -> None:
        ui = self.get_view()
        card = ui.get_all_money_card()
        if self._close_active_flyout_if_any(card):
            return
        flyout = self._make_flyout(card)
        flyout.set_title("全部商品金额速览")
        flyout.set_content("显示所有的商品金额")
        handler = TableHandler(flyout.table)
        handler.set_headers(MoneyCardDict)
        handler.set_show_headers(["商品名称", "商品品牌", "商品金额"])
        handler.set_data(self.get_model().get_all_money_card_data())
        flyout.show_flyout()

    def _current_storage_clicked(self) -> None:
        ui = self.get_view()
        card = ui.get_current_storage_card()
        if self._close_active_flyout_if_any(card):
            return
        flyout = self._make_flyout(card)
        flyout.set_title("本月商品入库信息速览")
        flyout.set_content("显示本月的商品入库信息")
        handler = TableHandler(flyout.table)
        handler.set_headers(StorageCardDict)
        handler.set_show_headers(["商品名称", "商品品牌", "入库数量"])
        handler.set_data(self.get_model().get_current_storage_card_data())
        flyout.show_flyout()

    def _all_storage_clicked(self) -> None:
        ui = self.get_view()
        card = ui.get_all_storage_card()
        if self._close_active_flyout_if_any(card):
            return
        flyout = self._make_flyout(card)
        flyout.set_title("全部商品入库信息速览")
        flyout.set_content("显示所有的商品入库信息")
        handler = TableHandler(flyout.table)
        handler.set_headers(StorageCardDict)
        handler.set_show_headers(["商品名称", "商品品牌", "入库数量"])
        handler.set_data(self.get_model().get_all_storage_card_data())
        flyout.show_flyout()

    def _current_retrieval_clicked(self) -> None:
        ui = self.get_view()
        card = ui.get_current_retrieval_card()
        if self._close_active_flyout_if_any(card):
            return
        flyout = self._make_flyout(card)
        flyout.set_title("本月商品出库信息速览")
        flyout.set_content("显示本月的商品出库信息")
        handler = TableHandler(flyout.table)
        handler.set_headers(RetrievalCardDict)
        handler.set_show_headers(["商品名称", "商品品牌", "出库数量"])
        handler.set_data(self.get_model().get_current_retrieval_card_data())
        flyout.show_flyout()

    def _all_retrieval_clicked(self) -> None:
        ui = self.get_view()
        card = ui.get_all_retrieval_card()
        if self._close_active_flyout_if_any(card):
            return
        flyout = self._make_flyout(card)
        flyout.set_title("全部商品出库信息速览")
        flyout.set_content("显示所有的商品出库信息")
        handler = TableHandler(flyout.table)
        handler.set_headers(RetrievalCardDict)
        handler.set_show_headers(["商品名称", "商品品牌", "出库数量"])
        handler.set_data(self.get_model().get_all_retrieval_card_data())
        flyout.show_flyout()

    def _flush_all_label(self) -> None:
        ui = self.get_view()
        total_storage = self.get_model().get_all_storage()
        current_inventory = self.get_model().get_current_inventory_count()
        current_storage = self.get_model().get_current_storage()
        current_retrieval = self.get_model().get_current_retrieval()
        ui.set_overview_values(
            total_inbound=total_storage,
            current_inventory=current_inventory,
            monthly_inbound=current_storage,
            monthly_outbound=current_retrieval,
        )
        ui.get_current_batch_label().setText(self.get_model().get_current_batch_name())
        ui.get_current_wave_label().setText(self.get_model().get_current_wave_name())
        ui.get_current_item_quantity_label().setText(
            str(self.get_model().get_current_item_quantity())
        )
        ui.get_current_money_label().setText(str(self.get_model().get_current_money()))
        ui.get_current_storage_label().setText(str(current_storage))
        ui.get_current_retrieval_label().setText(str(current_retrieval))
        ui.get_all_batch_label().setText(str(self.get_model().get_all_batch_number()))
        ui.get_all_wave_label().setText(str(self.get_model().get_all_wave_number()))
        ui.get_all_item_quantity_label().setText(
            str(self.get_model().get_all_item_quantity())
        )
        ui.get_all_money_label().setText(str(self.get_model().get_all_money()))
        ui.get_all_storage_label().setText(str(total_storage))
        ui.get_all_retrieval_label().setText(str(self.get_model().get_all_retrieval()))
        self._render_brand_retrieval_chart()

    def _render_brand_retrieval_chart(self) -> None:
        display_count: int = cfg.get(cfg.home_retrieval_brand_count)
        chart_data = self.get_model().get_current_retrieval_brand_chart_data(
            display_count
        )
        chart = MonthlyBrandRetrievalChart(chart_data)
        self.get_view().set_brand_retrieval_chart(chart.render_html(), display_count)

    def _flush_button_clicked(self) -> None:
        self._flush_all_label()
        self.get_view().show_success_infobar(
            "刷新成功", "所有的数据都已经刷新成功了哦~", 5000
        )

    def _connect_signal(self) -> None:
        ui = self.get_view()
        ui.get_flush_tool_button().clicked.connect(self._flush_button_clicked)
        ui.home_page_shown.connect(self._flush_all_label)

        # 设置卡片点击
        ui.get_current_batch_card().clicked.connect(self._current_batch_clicked)
        ui.get_all_batch_card().clicked.connect(self._all_batch_clicked)
        ui.get_current_wave_card().clicked.connect(self._current_wave_clicked)
        ui.get_all_wave_card().clicked.connect(self._all_wave_clicked)
        ui.get_current_item_quantity_card().clicked.connect(
            self._current_item_quantity_clicked
        )
        ui.get_all_item_quantity_card().clicked.connect(self._all_item_quantity_clicked)
        ui.get_current_money_card().clicked.connect(self._current_money_clicked)
        ui.get_all_money_card().clicked.connect(self._all_money_clicked)
        ui.get_current_storage_card().clicked.connect(self._current_storage_clicked)
        ui.get_all_storage_card().clicked.connect(self._all_storage_clicked)
        ui.get_current_retrieval_card().clicked.connect(self._current_retrieval_clicked)
        ui.get_all_retrieval_card().clicked.connect(self._all_retrieval_clicked)


if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication

    app = QApplication([])
    main_presenter = HomePresenter()
    main_presenter.get_view().show()
    app.exec()
