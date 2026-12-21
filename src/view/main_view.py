from collections.abc import Callable

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication
from qfluentwidgets import FluentIcon as FIF
from qfluentwidgets import FluentWindow, NavigationItemPosition

from src.common.plugins.chart_plugins import server
from src.core import __version__
from src.core.theme import Theme
from src.view import (
    chart_view,
    database_view,
    home_view,
    retrieval_view,
    return_view,
    setting_view,
    storage_view,
)


class MainView(FluentWindow):
    def __init__(
        self,
        home_view: home_view.HomeView,
        storage_view: storage_view.StorageView,
        retrieval_view: retrieval_view.RetrievalView,
        return_view: return_view.ReturnView,
        database_view: database_view.DatabaseView,
        chart_view: chart_view.ChartView,
        setting_view: setting_view.SettingView,
    ):
        super().__init__()
        self._close_guard: Callable[[], bool] | None = None

        # create sub interface
        self.homeInterface = home_view
        self.storageInterface = storage_view
        self.retrievalInterface = retrieval_view
        self.returnInterface = return_view
        self.databaseInterface = database_view
        self.chartInterface = chart_view
        self.settingInterface = setting_view

        self.initNavigation()
        self.initWindow()

    def initNavigation(self):
        self.addSubInterface(self.homeInterface, FIF.HOME, "主页")
        self.addSubInterface(
            self.storageInterface,
            QIcon(":/icons/images/icons/database_export.svg"),
            "入库",
        )
        self.addSubInterface(
            self.retrievalInterface, QIcon(":/icons/images/icons/sign_out.svg"), "出库"
        )
        self.addSubInterface(
            self.returnInterface,
            QIcon(":/icons/images/icons/sync.svg"),
            "退货",
        )

        self.navigationInterface.addSeparator()

        self.addSubInterface(
            self.databaseInterface,
            QIcon(":/icons/images/icons/database_administrator.svg"),
            "数据库操作",
        )

        self.addSubInterface(
            self.chartInterface, QIcon(":/icons/images/icons/chart_bar.svg"), "图表"
        )

        # add custom widget to bottom

        self.addSubInterface(
            self.settingInterface, FIF.SETTING, "设置", NavigationItemPosition.BOTTOM
        )

    def initWindow(self):
        self.resize(1100, 800)
        self.setWindowIcon(QIcon(":/icons/images/icons/area_chart.svg"))
        self.setWindowTitle(f"SimpleWMS v{__version__}")

        desktop = QApplication.screens()[0].availableGeometry()
        w, h = desktop.width(), desktop.height()
        self.move(w // 2 - self.width() // 2, h // 2 - self.height() // 2)
        self.setStyleSheet(Theme.background_style())

    def set_close_guard(self, guard: Callable[[], bool]) -> None:
        """设置关闭前守卫，返回 False 时拦截本次关闭请求。

        Args:
            guard: 无参回调，返回 True 表示允许关闭，False 表示取消关闭。
        """
        self._close_guard = guard

    def closeEvent(self, event) -> None:
        """关闭前先询问守卫，确认退出后停止图表服务。"""
        if self._close_guard is not None and not self._close_guard():
            event.ignore()
            return
        server.stop()
        event.accept()


if __name__ == "__main__":
    app = QApplication([])
    w = MainView(
        home_view.HomeView(),
        storage_view.StorageView(),
        retrieval_view.RetrievalView(),
        return_view.ReturnView(),
        database_view.DatabaseView(),
        chart_view.ChartView(),
        setting_view.SettingView(),
    )
    w.show()
    app.exec()
