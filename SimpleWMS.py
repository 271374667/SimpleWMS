import loguru
import velopack
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox
from qfluentwidgets import InfoBar, InfoBarPosition

from src.common.backup_manager import BackupManager
from src.component.pyinstaller_splashwindow import SplashWindow
from src.core.constant import ACCOUNT_FILE
from src.core.enums import AccountPermissionEnum
from src.core.theme import Theme
from src.presenter.login_presenter import LoginPresenter
from src.presenter.main_presenter import MainPresenter
from src.presenter.migration_presenter import MigrationPresenter
from src.utils.audio_service import AudioService
from src.utils.audio_ui_filter import AudioUiFilter
from src.utils.single_instance import SingleInstance
from src.view.splash_view import SplashView


@loguru.logger.catch(reraise=True)
def main():
    # 保存强引用，防止 main_presenter 在 start() 返回后被 Python GC 回收
    # （GC 回收会导致 HomePresenter 等也被回收，信号连接全部断开）
    _main_presenter = None
    _login_username = "Admin"
    _migration_outcome = None

    def start(permission: AccountPermissionEnum):
        nonlocal _main_presenter
        splash_view = SplashView()
        splash_view.show()
        splash_view.show_message("正在加载程序...")

        _main_presenter = MainPresenter(permission, username=_login_username)
        app.aboutToQuit.connect(_main_presenter.shutdown)
        main_window = _main_presenter.get_view()
        main_window.show()

        splash_view.finish(main_window)
        splash_view.deleteLater()

        # 将主窗口放到最前面
        main_window.raise_()
        if _migration_outcome is not None and _migration_outcome.notice:
            InfoBar.success(
                title="数据库结构已升级",
                content=_migration_outcome.notice,
                orient=Qt.Orientation.Vertical,
                isClosable=True,
                position=InfoBarPosition.TOP_RIGHT,
                duration=8000,
                parent=main_window,
            ).show()
        if audio_service.is_audio_device_missing:
            InfoBar.warning(
                title="未检测到音频设备",
                content="当前没有可用的音频输出设备，已在设置中禁用音效和语音播报。",
                orient=Qt.Orientation.Vertical,
                isClosable=True,
                position=InfoBarPosition.TOP_RIGHT,
                duration=8000,
                parent=main_window,
            ).show()
        loguru.logger.success("SimpleWMS 启动!")

    # 这里是使用了一个双重启动的方式，第一次启动是pyinstaller启动的，第二次启动是我们自己启动的
    # 因为解压也需要时间
    # 关闭 pyinstaller 自带的启动图片
    SplashWindow.close_splash()

    app = QApplication([])
    if not SingleInstance.acquire():
        QMessageBox.warning(
            None,
            "SimpleWMS",
            "SimpleWMS 已经在运行中，请切换到已打开的窗口，不要重复启动。",
        )
        return
    Theme.apply(app)
    migration_presenter = MigrationPresenter()
    _migration_outcome = migration_presenter.run_startup_if_needed()
    if not _migration_outcome.succeeded:
        loguru.logger.error(
            f"数据库结构升级未完成，已停止启动：{_migration_outcome.error_message}"
        )
        SingleInstance.release()
        return
    try:
        BackupManager().create_auto_backup_if_needed()
    except Exception as error:
        loguru.logger.error(f"启动自动备份失败：{error}")
    audio_service = AudioService.instance()
    audio_service.reload_settings()
    _audio_ui_filter = AudioUiFilter(app)
    app.aboutToQuit.connect(audio_service.shutdown)
    app.aboutToQuit.connect(SingleInstance.release)
    if not ACCOUNT_FILE.exists():
        loguru.logger.warning("没有账户文件,将直接进入管理员模式!")
        _login_username = "Admin"
        start(AccountPermissionEnum.Admin.value)
    else:
        login_presenter = LoginPresenter()

        def handle_login(permission: AccountPermissionEnum) -> None:
            """记录当前登录用户名后进入主界面。"""
            nonlocal _login_username
            _login_username = login_presenter.get_current_username() or "Admin"
            start(permission)

        login_presenter.user_permission_signal.connect(handle_login)
        login_view = login_presenter.get_view()
        login_view.show()
    app.exec()
    loguru.logger.success("SimpleWMS 已退出!")


if __name__ == "__main__":
    # 必须在应用启动最早期执行，供 Velopack 处理安装/更新钩子与待应用更新
    velopack.App().run()
    main()
