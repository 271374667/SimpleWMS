from typing import Optional, Protocol

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QMessageBox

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


class _BackgroundTaskAware(Protocol):
    """可查询后台任务状态并支持有序停止的 Presenter 协议。"""

    def has_running_background_tasks(self) -> bool: ...

    def shutdown_background_tasks(self) -> None: ...


class MainPresenter(QObject):
    def __init__(
        self,
        account_permission: AccountPermissionEnum,
        username: str = "系统",
    ):
        super().__init__()
        account_permission = AccountPermissionEnum(account_permission)
        self._username = username or "系统"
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
                self._storage_presenter = storage_presenter.StoragePresenter(
                    operator=self._username
                )
                self._splash_view.show_message("正在加载退货模块...(3/9)")
                self._return_presenter = return_presenter.ReturnPresenter()
                self._unify_operation_panel_width()
                self._splash_view.show_message("正在加载主页模块...(4/9)")
                self._home_presenter = home_presenter.HomePresenter()
                self._splash_view.show_message("正在加载设置模块...(5/9)")
                self._setting_presenter = setting_presenter.SettingPresenter(
                    operator=self._username
                )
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
                self._storage_presenter = storage_presenter.StoragePresenter(
                    operator=self._username
                )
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

        self._view.set_close_guard(self._handle_close_request)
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
            self._retrieval_presenter.get_view()
            .get_operation_panel()
            .sizeHint()
            .width()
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

    def _background_task_presenters(self) -> list[tuple[str, _BackgroundTaskAware]]:
        """按页面分组收集可能持有后台任务的子 Presenter。"""
        candidates: list[tuple[str, _BackgroundTaskAware]] = []
        if self._storage_presenter is not None:
            candidates.append(("入库提交/导出", self._storage_presenter))
        if self._retrieval_presenter is not None:
            candidates.append(("出库提交/导出", self._retrieval_presenter))
        if self._return_presenter is not None:
            candidates.append(("退货提交/导出", self._return_presenter))
        if self._home_presenter is not None:
            candidates.append(("主页数据查询", self._home_presenter))
        if self._database_presenter is not None:
            candidates.append(("数据库查询/导出", self._database_presenter))
        if self._setting_presenter is not None:
            candidates.append(("数据库导入导出/检查更新", self._setting_presenter))
        return candidates

    def _active_background_tasks(self) -> list[str]:
        """返回当前仍在运行的后台任务名称列表。"""
        return [
            label
            for label, presenter in self._background_task_presenters()
            if presenter.has_running_background_tasks()
        ]

    def _confirm_force_close(self, active_tasks: list[str]) -> bool:
        """后台任务运行中关闭窗口时，询问用户继续等待还是强制退出。"""
        task_lines = "\n".join(f"· {task}" for task in active_tasks)
        box = QMessageBox(self._view)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("后台任务仍在运行")
        box.setText(
            f"以下后台任务仍在运行：\n{task_lines}\n\n"
            "强制退出会中断这些任务，可能导致数据不完整。是否仍要退出？"
        )
        force_button = box.addButton("仍然退出", QMessageBox.ButtonRole.DestructiveRole)
        wait_button = box.addButton("继续等待", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(wait_button)
        box.setEscapeButton(wait_button)
        box.exec()
        return box.clickedButton() is force_button

    def _handle_close_request(self) -> bool:
        """主窗口关闭请求守卫：有后台任务时先拦截确认，再有序收尾。"""
        active_tasks = self._active_background_tasks()
        if active_tasks and not self._confirm_force_close(active_tasks):
            return False
        self.shutdown()
        return True

    def shutdown(self) -> None:
        """有序停止所有子 Presenter 的后台线程，可重复调用。"""
        for _label, presenter in self._background_task_presenters():
            presenter.shutdown_background_tasks()


if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication

    app = QApplication([])
    presenter = MainPresenter(AccountPermissionEnum.Admin)
    presenter.get_view().show()
    app.exec()
