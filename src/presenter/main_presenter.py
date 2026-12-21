from typing import Optional

from PySide6.QtCore import QObject

from src.core.enums import AccountPermissionEnum
from src.model.main_model import MainModel
from src.presenter import (
    chart_presenter,
    database_presenter,
    home_presenter,
    retrieval_presenter,
    return_presenter,
    setting_presenter,
    storage_presenter,
)
from src.view.main_view import MainView
from src.view.other_permission_users_gui.modify_view import ModifyView
from src.view.other_permission_users_gui.viewer_view import ViewerView
from src.view.splash_view import SplashView


class MainPresenter(QObject):
    def __init__(self, account_permission: AccountPermissionEnum):
        super().__init__()
        account_permission = AccountPermissionEnum(account_permission)
        self._splash_view = SplashView()

        # 所有子 Presenter 属性提前声明，按权限只实例化需要的模块
        self._retrieval_presenter: Optional[retrieval_presenter.RetrievalPresenter] = (
            None
        )
        self._storage_presenter: Optional[storage_presenter.StoragePresenter] = None
        self._return_presenter: Optional[return_presenter.ReturnPresenter] = None
        self._home_presenter: Optional[home_presenter.HomePresenter] = None
        self._setting_presenter: Optional[setting_presenter.SettingPresenter] = None
        self._database_presenter: Optional[database_presenter.DatabasePresenter] = None
        self._chart_presenter: Optional[chart_presenter.ChartPresenter] = None

        match account_permission:
            case AccountPermissionEnum.Admin:
                self._splash_view.show_message("正在加载出库模块...(1/9)")
                self._retrieval_presenter = retrieval_presenter.RetrievalPresenter()
                self._splash_view.show_message("正在加载入库模块...(2/9)")
                self._storage_presenter = storage_presenter.StoragePresenter()
                self._splash_view.show_message("正在加载退货模块...(3/9)")
                self._return_presenter = return_presenter.ReturnPresenter()
                self._unify_operation_panel_width()
                self._splash_view.show_message("正在加载主页模块...(4/9)")
                self._home_presenter = home_presenter.HomePresenter()
                self._splash_view.show_message("正在加载设置模块...(5/9)")
                self._setting_presenter = setting_presenter.SettingPresenter()
                self._splash_view.show_message("正在加载数据库模块...(6/9)")
                self._database_presenter = database_presenter.DatabasePresenter()
                self._splash_view.show_message("正在加载图表模块...(7/9)")
                self._chart_presenter = chart_presenter.ChartPresenter()

                self._splash_view.show_message("正在加载主窗口...(8/9)")
                self._view = MainView(
                    home_view=self._home_presenter.get_view(),
                    storage_view=self._storage_presenter.get_view(),
                    retrieval_view=self._retrieval_presenter.get_view(),
                    return_view=self._return_presenter.get_view(),
                    database_view=self._database_presenter.get_view(),
                    chart_view=self._chart_presenter.get_view(),
                    setting_view=self._setting_presenter.get_view(),
                )
            case AccountPermissionEnum.Viewer:
                self._splash_view.show_message("正在加载主页模块...")
                self._home_presenter = home_presenter.HomePresenter()
                self._splash_view.show_message("正在加载数据库模块...")
                self._database_presenter = database_presenter.DatabasePresenter()
                self._splash_view.show_message("正在加载图表模块...")
                self._chart_presenter = chart_presenter.ChartPresenter()

                self._splash_view.show_message("正在加载主窗口...")
                self._view = ViewerView(
                    home_view=self._home_presenter.get_view(),
                    database_view=self._database_presenter.get_view(),
                    chart_view=self._chart_presenter.get_view(),
                )
            case AccountPermissionEnum.Worker:
                self._splash_view.show_message("正在加载出库模块...")
                self._retrieval_presenter = retrieval_presenter.RetrievalPresenter()
                self._splash_view.show_message("正在加载入库模块...")
                self._storage_presenter = storage_presenter.StoragePresenter()
                self._splash_view.show_message("正在加载退货模块...")
                self._return_presenter = return_presenter.ReturnPresenter()
                self._unify_operation_panel_width()

                self._splash_view.show_message("正在加载主窗口...")
                self._view = ModifyView(
                    storage_view=self._storage_presenter.get_view(),
                    retrieval_view=self._retrieval_presenter.get_view(),
                    return_view=self._return_presenter.get_view(),
                )
            case _:
                raise ValueError(
                    f"错误的权限组:没有找到对应的权限组{account_permission}"
                )

        self._splash_view.show_message("正在初始化主模型...(9/9)")
        self._model = MainModel()
        self._splash_view.show_message("加载完毕,准备启动页面...")

    def _unify_operation_panel_width(self) -> None:
        """以出库页面操作面板的自然宽度为基准，统一入库/出库/退货左侧面板宽度。

        Note:
            出库面板宽度依赖当前系统字体与样式，必须在界面构建后动态读取，
            不能写成固定像素常量，否则不同系统下会把出库面板也撑宽或压窄。
        """
        if self._retrieval_presenter is None:
            return
        panel_width = (
            self._retrieval_presenter.get_view().get_operation_panel().sizeHint().width()
        )
        if self._storage_presenter is not None:
            self._storage_presenter.get_view().get_operation_panel().setFixedWidth(
                panel_width
            )
        self._retrieval_presenter.get_view().get_operation_panel().setFixedWidth(
            panel_width
        )
        if self._return_presenter is not None:
            self._return_presenter.get_view().get_operation_panel().setFixedWidth(
                panel_width
            )

    def get_view(self) -> MainView:
        return self._view

    def get_model(self) -> MainModel:
        return self._model


if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication

    app = QApplication([])
    presenter = MainPresenter(AccountPermissionEnum.Admin)
    presenter.get_view().show()
    app.exec()
