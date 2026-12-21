from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar, cast

import loguru
from PySide6.QtWidgets import QWidget
from qthreadwithreturn import QThreadWithReturn

from src.core.dict_typing import (
    BatchCardDict,
    BrandRetrievalChartDict,
    CustomBaseDict,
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
from src.utils.background_task_control import BackgroundTaskControl
from src.view.component_view.card_flyout_table_view import CardFlyoutTableView
from src.view.home_view import HomeView


_CardDataT = TypeVar("_CardDataT")


@dataclass(frozen=True)
class _HomeOverviewData:
    """主页后台查询返回的概览数据快照。"""

    total_inbound: int
    current_inventory: int
    monthly_inbound: int
    monthly_outbound: int
    current_batch_name: str
    current_wave_name: str
    current_item_quantity: int
    current_money: float | int
    all_batch_number: int
    all_wave_number: int
    all_item_quantity: int
    all_money: float | int
    all_storage: int
    all_retrieval: int
    brand_chart_data: list[BrandRetrievalChartDict]
    display_count: int


class HomePresenter:
    def __init__(self):
        self._view = HomeView()
        self._model = HomeModel()
        self._active_flyouts: list[CardFlyoutTableView] = []
        self._query_thread: QThreadWithReturn | None = None
        self._query_generation: int = 0
        self._is_query_running: bool = False
        self._pending_refresh: bool = False
        self._pending_notify: bool = False
        self._card_query_thread: QThreadWithReturn | None = None
        self._card_query_generation: int = 0
        self._is_card_query_running: bool = False
        self._flush_all_label()
        self._connect_signal()

    def get_view(self) -> HomeView:
        return self._view

    def get_model(self) -> HomeModel:
        return self._model

    def has_running_background_tasks(self) -> bool:
        """判断主页概览或卡片速览后台查询是否仍在运行。"""
        return (
            self._is_query_running
            or self._is_card_query_running
            or BackgroundTaskControl.is_running(self._query_thread)
            or BackgroundTaskControl.is_running(self._card_query_thread)
        )

    def shutdown_background_tasks(self) -> None:
        """关闭窗口或退出时有序停止主页后台查询。"""
        self._is_query_running = False
        self._pending_refresh = False
        self._pending_notify = False
        self._query_generation += 1
        self._is_card_query_running = False
        self._card_query_generation += 1
        BackgroundTaskControl.stop(self._query_thread)
        BackgroundTaskControl.stop(self._card_query_thread)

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

    def _open_card_flyout(
        self,
        card: QWidget,
        title: str,
        content: str,
        headers: CustomBaseDict,
        show_headers: list[str],
        loader: Callable[[], list[_CardDataT]],
    ) -> None:
        """打开卡片速览浮窗并在后台线程加载明细数据。

        Args:
            card: 被点击的卡片控件。
            title: 浮窗标题。
            content: 浮窗说明文本。
            headers: 数据字典类型（提供字段名顺序）。
            show_headers: 表格显示的列标题。
            loader: 无参数据加载函数，将在后台线程执行。
        """
        if self._close_active_flyout_if_any(card):
            return
        ui = self.get_view()
        if self._is_card_query_running:
            ui.show_info_infobar(
                "正在查询",
                "当前速览数据正在加载，请等待完成后再试",
                3000,
            )
            return
        flyout = self._make_flyout(card)
        flyout.set_title(title)
        flyout.set_content(content)
        handler = TableHandler(flyout.table)
        handler.set_show_headers(show_headers)
        handler.set_headers(headers)
        flyout.show_flyout()
        self._start_card_query(flyout, handler, loader)

    def _start_card_query(
        self,
        flyout: CardFlyoutTableView,
        handler: TableHandler,
        loader: Callable[[], list[_CardDataT]],
    ) -> None:
        """在后台线程执行卡片速览查询并回填表格。"""
        self._card_query_generation += 1
        generation = self._card_query_generation
        self._is_card_query_running = True
        ui = self.get_view()
        ui.show_state_tooltip("正在加载速览数据...", "请稍候...")

        def run() -> list[_CardDataT]:
            return loader()

        def finish(data: list[_CardDataT]) -> None:
            if generation != self._card_query_generation:
                return
            self._is_card_query_running = False
            ui.finish_state_tooltip()
            if flyout not in self._active_flyouts:
                loguru.logger.info("速览浮窗已关闭，忽略过期查询结果")
                return
            handler.set_data(cast(list[CustomBaseDict], list(data)))

        def failed(error: Exception) -> None:
            if generation != self._card_query_generation:
                return
            self._is_card_query_running = False
            loguru.logger.error(f"主页速览查询失败:{error}")
            ui.finish_state_tooltip()
            ui.show_error_dialog(
                "主页速览加载失败", f"无法加载当前卡片数据，请稍后重试。\n原因：{error}"
            )

        thread = QThreadWithReturn(run)
        thread.add_done_callback(finish)
        thread.add_failure_callback(failed)
        self._card_query_thread = thread
        thread.start()

    def _current_batch_clicked(self) -> None:
        self._open_card_flyout(
            self.get_view().get_current_batch_card(),
            "本月批次数据速览",
            "显示本月的批次数据,以及每一个批次一共有多少商品",
            cast(CustomBaseDict, BatchCardDict),
            ["批次序号", "创建时间", "商品数量"],
            self.get_model().get_current_batch_card_data,
        )

    def _all_batch_clicked(self) -> None:
        self._open_card_flyout(
            self.get_view().get_all_batch_card(),
            "全部批次数据速览",
            "显示所有的的批次数据,以及每一个批次一共有多少商品",
            cast(CustomBaseDict, BatchCardDict),
            ["批次序号", "创建时间", "商品数量"],
            self.get_model().get_all_batch_card_data,
        )

    def _current_wave_clicked(self) -> None:
        self._open_card_flyout(
            self.get_view().get_current_wave_card(),
            "本月波次数据速览",
            "显示本月的的波次数据,以及每一个波次一共有多少商品",
            cast(CustomBaseDict, WaveCardDict),
            ["波次序号", "创建时间", "商品数量"],
            self.get_model().get_current_wave_card_data,
        )

    def _all_wave_clicked(self) -> None:
        self._open_card_flyout(
            self.get_view().get_all_wave_card(),
            "全部波次数据速览",
            "显示所有的的波次数据,以及每一个波次一共有多少商品",
            cast(CustomBaseDict, WaveCardDict),
            ["波次序号", "创建时间", "商品数量"],
            self.get_model().get_all_wave_card_data,
        )

    def _current_item_quantity_clicked(self) -> None:
        self._open_card_flyout(
            self.get_view().get_current_item_quantity_card(),
            "本月商品数量速览",
            "显示本月的商品数量",
            cast(CustomBaseDict, ItemQuantityCardDict),
            ["商品名称", "商品品牌", "商品数量"],
            self.get_model().get_current_item_quantity_card_data,
        )

    def _all_item_quantity_clicked(self) -> None:
        self._open_card_flyout(
            self.get_view().get_all_item_quantity_card(),
            "全部商品数量速览",
            "显示所有的商品数量",
            cast(CustomBaseDict, ItemQuantityCardDict),
            ["商品名称", "商品品牌", "商品数量"],
            self.get_model().get_all_item_quantity_card_data,
        )

    def _current_money_clicked(self) -> None:
        self._open_card_flyout(
            self.get_view().get_current_money_card(),
            "本月商品金额速览",
            "显示本月的商品金额",
            cast(CustomBaseDict, MoneyCardDict),
            ["商品名称", "商品品牌", "商品金额"],
            self.get_model().get_current_money_card_data,
        )

    def _all_money_clicked(self) -> None:
        self._open_card_flyout(
            self.get_view().get_all_money_card(),
            "全部商品金额速览",
            "显示所有的商品金额",
            cast(CustomBaseDict, MoneyCardDict),
            ["商品名称", "商品品牌", "商品金额"],
            self.get_model().get_all_money_card_data,
        )

    def _current_storage_clicked(self) -> None:
        self._open_card_flyout(
            self.get_view().get_current_storage_card(),
            "本月商品入库信息速览",
            "显示本月的商品入库信息",
            cast(CustomBaseDict, StorageCardDict),
            ["商品名称", "商品品牌", "入库数量"],
            self.get_model().get_current_storage_card_data,
        )

    def _all_storage_clicked(self) -> None:
        self._open_card_flyout(
            self.get_view().get_all_storage_card(),
            "全部商品入库信息速览",
            "显示所有的商品入库信息",
            cast(CustomBaseDict, StorageCardDict),
            ["商品名称", "商品品牌", "入库数量"],
            self.get_model().get_all_storage_card_data,
        )

    def _current_retrieval_clicked(self) -> None:
        self._open_card_flyout(
            self.get_view().get_current_retrieval_card(),
            "本月商品出库信息速览",
            "显示本月的商品出库信息",
            cast(CustomBaseDict, RetrievalCardDict),
            ["商品名称", "商品品牌", "出库数量"],
            self.get_model().get_current_retrieval_card_data,
        )

    def _all_retrieval_clicked(self) -> None:
        self._open_card_flyout(
            self.get_view().get_all_retrieval_card(),
            "全部商品出库信息速览",
            "显示所有的商品出库信息",
            cast(CustomBaseDict, RetrievalCardDict),
            ["商品名称", "商品品牌", "出库数量"],
            self.get_model().get_all_retrieval_card_data,
        )

    def _collect_overview_data(self, display_count: int) -> _HomeOverviewData:
        """在后台线程收集主页概览的全部查询结果。"""
        model = self.get_model()
        return _HomeOverviewData(
            total_inbound=model.get_all_storage(),
            current_inventory=model.get_current_inventory_count(),
            monthly_inbound=model.get_current_storage(),
            monthly_outbound=model.get_current_retrieval(),
            current_batch_name=model.get_current_batch_name(),
            current_wave_name=model.get_current_wave_name(),
            current_item_quantity=model.get_current_item_quantity(),
            current_money=model.get_current_money(),
            all_batch_number=model.get_all_batch_number(),
            all_wave_number=model.get_all_wave_number(),
            all_item_quantity=model.get_all_item_quantity(),
            all_money=model.get_all_money(),
            all_storage=model.get_all_storage(),
            all_retrieval=model.get_all_retrieval(),
            brand_chart_data=model.get_current_retrieval_brand_chart_data(
                display_count
            ),
            display_count=display_count,
        )

    def _flush_all_label(self, notify_success: bool = False) -> None:
        """在后台线程刷新主页概览标签与品牌排行图表。"""
        if self._is_query_running:
            self._pending_refresh = True
            self._pending_notify = self._pending_notify or notify_success
            return
        self._start_overview_query(notify_success)

    def _start_overview_query(self, notify_success: bool) -> None:
        """启动一次主页概览后台查询并在主线程回填结果。"""
        display_count: int = int(cfg.get(cfg.home_retrieval_brand_count))
        self._query_generation += 1
        generation = self._query_generation
        self._is_query_running = True
        view = self.get_view()
        view.show_state_tooltip("正在查询主页数据...", "请稍候...")

        def run() -> _HomeOverviewData:
            return self._collect_overview_data(display_count)

        def finish(data: _HomeOverviewData) -> None:
            if generation != self._query_generation:
                return
            self._is_query_running = False
            view.finish_state_tooltip()
            self._apply_overview_data(data)
            if notify_success:
                view.show_success_infobar(
                    "刷新成功", "所有的数据都已经刷新成功了哦~", 5000
                )
            if self._pending_refresh:
                pending_notify = self._pending_notify
                self._pending_refresh = False
                self._pending_notify = False
                self._start_overview_query(pending_notify)

        def failed(error: Exception) -> None:
            if generation != self._query_generation:
                return
            self._is_query_running = False
            self._pending_refresh = False
            self._pending_notify = False
            loguru.logger.error(f"主页数据查询失败:{error}")
            view.finish_state_tooltip()
            view.show_error_dialog(
                "主页数据加载失败", f"无法刷新主页数据，请稍后重试。\n原因：{error}"
            )

        thread = QThreadWithReturn(run)
        thread.add_done_callback(finish)
        thread.add_failure_callback(failed)
        self._query_thread = thread
        thread.start()

    def _apply_overview_data(self, data: _HomeOverviewData) -> None:
        """把后台查询结果写入主页界面控件。"""
        ui = self.get_view()
        ui.set_overview_values(
            total_inbound=data.total_inbound,
            current_inventory=data.current_inventory,
            monthly_inbound=data.monthly_inbound,
            monthly_outbound=data.monthly_outbound,
        )
        ui.get_current_batch_label().setText(data.current_batch_name)
        ui.get_current_wave_label().setText(data.current_wave_name)
        ui.get_current_item_quantity_label().setText(str(data.current_item_quantity))
        ui.get_current_money_label().setText(str(data.current_money))
        ui.get_current_storage_label().setText(str(data.monthly_inbound))
        ui.get_current_retrieval_label().setText(str(data.monthly_outbound))
        ui.get_all_batch_label().setText(str(data.all_batch_number))
        ui.get_all_wave_label().setText(str(data.all_wave_number))
        ui.get_all_item_quantity_label().setText(str(data.all_item_quantity))
        ui.get_all_money_label().setText(str(data.all_money))
        ui.get_all_storage_label().setText(str(data.all_storage))
        ui.get_all_retrieval_label().setText(str(data.all_retrieval))
        self._render_brand_retrieval_chart(data.brand_chart_data, data.display_count)

    def _render_brand_retrieval_chart(
        self,
        chart_data: list[BrandRetrievalChartDict],
        display_count: int,
    ) -> None:
        chart = MonthlyBrandRetrievalChart(chart_data)
        self.get_view().set_brand_retrieval_chart(chart.render_html(), display_count)

    def _flush_button_clicked(self) -> None:
        self._flush_all_label(notify_success=True)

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
