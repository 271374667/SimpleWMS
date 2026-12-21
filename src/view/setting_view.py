from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QFrame, QVBoxLayout, QWidget
from qfluentwidgets import (
    ComboBox,
    FluentIcon,
    Icon,
    OptionsSettingCard,
    PrimaryPushSettingCard,
    ProgressBar,
    PushSettingCard,
    RangeSettingCard,
    SettingCard,
    SettingCardGroup,
    SwitchSettingCard,
)
from qfluentwidgets.components import (
    ExpandLayout,
    LargeTitleLabel,
    SmoothScrollArea,
    ToolTipFilter,
)

from src.config import cfg
from src.core import __version__
from src.core.theme import Theme
from src.view.message_base_view import MessageBaseView


class SettingView(MessageBaseView):
    def __init__(self, parent=None):
        super().__init__(parent=parent)
        self.main_layout = QVBoxLayout()
        self.smooth_scroll_area = SmoothScrollArea()

        # 这里是一个补丁,因为不知道为什么MessageBaseView没有调用父类的构造函数
        # 所以这里手动初始化一下
        self.is_state_tooltip_running: bool = False

        self.scroll_widget = QWidget()
        self.expand_layout = ExpandLayout(self.scroll_widget)

        self.setting_title = LargeTitleLabel()
        self.setting_title.setText("设置")

        self.progress_bar = ProgressBar()
        self.progress_bar.setTextVisible(True)

        self._create_card_group()
        self._create_card()
        self._set_up_tooltip()
        self._set_up_layout()
        self._initialize()

    def get_progress_bar(self) -> ProgressBar:
        return self.progress_bar

    def scroll_to_general_group(self) -> None:
        """滚动到一般的卡片组"""
        self.smooth_scroll_area.verticalScrollBar().setValue(self.general_group.y())

    def scroll_to_audio_group(self) -> None:
        """滚动到声音的卡片组"""
        self.smooth_scroll_area.verticalScrollBar().setValue(self.audio_group.y())

    def scroll_to_storage_group(self) -> None:
        """滚动到存储的卡片组"""
        self.smooth_scroll_area.verticalScrollBar().setValue(self.storage_group.y())

    def set_schema_version_info(self, content: str) -> None:
        """刷新数据库结构版本卡片内容。

        Args:
            content: 展示给用户的版本状态文本。
        """
        self.schema_version_card.setContent(content)

    def set_audio_settings_enabled(self, enabled: bool) -> None:
        """统一启用或禁用声音分组的所有设置卡片。

        Args:
            enabled: 为 ``False`` 时卡片置灰且不可点击/切换，但保留原有配置值。
        """
        for card in (
            self.audio_device_card,
            self.voice_enabled_card,
            self.sound_enabled_card,
            self.sound_volume_card,
            self.voice_volume_card,
            self.voice_test_card,
        ):
            card.setEnabled(enabled)

    def set_audio_output_devices(self, devices: list[tuple[str, str]]) -> None:
        """刷新音频输出设备下拉列表，首项固定为系统默认。

        Args:
            devices: (设备 id, 显示名称) 列表。
        """
        combo = self.audio_device_combo
        combo.blockSignals(True)
        combo.clear()
        combo.addItem("系统默认", userData="")
        for device_id, description in devices:
            combo.addItem(description, userData=device_id)
        combo.blockSignals(False)

    def set_audio_output_device(self, device_id: str) -> None:
        """选中指定音频输出设备，设备不存在时回退系统默认。

        Args:
            device_id: 设备 id，空字符串表示系统默认。
        """
        combo = self.audio_device_combo
        index = combo.findData(device_id)
        if index < 0:
            index = 0
        combo.blockSignals(True)
        combo.setCurrentIndex(index)
        combo.blockSignals(False)

    def get_audio_output_device(self) -> str:
        """返回下拉框当前选中的音频输出设备 id。"""
        data = self.audio_device_combo.currentData()
        return str(data) if data else ""

    def _create_card_group(self) -> None:
        """创建卡片组"""
        self.general_group = SettingCardGroup("通用", self.scroll_widget)
        self.audio_group: SettingCardGroup = SettingCardGroup(
            "声音", self.scroll_widget
        )
        self.storage_group = SettingCardGroup("存储", self.scroll_widget)

    def _create_card(self) -> None:
        """创建卡片"""
        self.log_rotation_days_card = RangeSettingCard(
            cfg.log_rotation_days,
            QIcon(":/icons/images/icons/log.svg"),
            "日志归档天数",
            "请选择多少天进行一次日志归档(将log打包为zip)",
            self.general_group,
        )
        self.log_retention_days_card = RangeSettingCard(
            cfg.log_retention_days,
            QIcon(":/icons/images/icons/log.svg"),
            "日志保留天数",
            "请选择日志最多保留多少天",
            self.general_group,
        )
        self.backup_path_card = PushSettingCard(
            "备份管理",
            QIcon(":/icons/images/icons/save_archive.svg"),
            "备份与恢复",
            cfg.get(cfg.backup_path),
            self.storage_group,
        )
        self.storage_path_card = PushSettingCard(
            "入库文件保存路径",
            QIcon(":/icons/images/icons/save.svg"),
            "请选择一个文件夹来保存入库的excel文件",
            cfg.get(cfg.storage_path),
            self.storage_group,
        )

        self.retrieval_path_card = PushSettingCard(
            "出库文件保存路径",
            QIcon(":/icons/images/icons/save.svg"),
            "请选择一个文件夹来保存出库的excel文件",
            cfg.get(cfg.retrieval_path),
            self.storage_group,
        )

        self.auto_open_export_folder_card = SwitchSettingCard(
            Icon(FluentIcon.FOLDER),
            "导出后自动打开文件夹",
            "入库、出库、退货导出后始终自动打开文件夹并选中导出文件；开启后数据库导出也会自动打开所在文件夹（默认关闭）",
            cfg.auto_open_export_folder,
            self.storage_group,
        )
        self.schema_version_card = PushSettingCard(
            "查看详情",
            Icon(FluentIcon.INFO),
            "数据库结构版本",
            "正在读取数据库结构版本...",
            self.storage_group,
        )

        self.email_account_card = PrimaryPushSettingCard(
            "邮箱设置",
            QIcon(":/icons/images/icons/email.svg"),
            "设置您的邮箱",
            "设置您的邮箱账号和密钥,用于发送邮件,如果您不需要发送邮件,可以不设置",
            self.general_group,
        )

        self.export_database_card = PushSettingCard(
            "导出数据库",
            Icon(FluentIcon.EMBED),
            "导出数据库",
            "导出数据库为xlsx文件,请注意导出的文件可能会很大,请耐心等待",
            self.storage_group,
        )

        self.import_database_card = PushSettingCard(
            "导入数据库",
            Icon(FluentIcon.DOWNLOAD),
            "导入数据库",
            "导入数据库,请注意导入数据库之前需要先确保自己的数据库是空的",
            self.storage_group,
        )

        self.max_table_rows_card = RangeSettingCard(
            cfg.max_table_rows,
            Icon(FluentIcon.UNIT),
            "表格最大行数",
            "设置表格最大行数,默认为50",
            self.general_group,
        )
        self.home_retrieval_brand_count_card: OptionsSettingCard = OptionsSettingCard(
            cfg.home_retrieval_brand_count,
            QIcon(":/icons/images/icons/chart_bar.svg"),
            "首页出库品牌排行",
            "设置首页柱状图展示前五或前十个品牌",
            ["前五个品牌", "前十个品牌"],
            self.general_group,
        )
        self.statistics_time_basis_card: OptionsSettingCard = OptionsSettingCard(
            cfg.statistics_time_basis,
            Icon(FluentIcon.CALENDAR),
            "统计时间口径",
            "入库、库存与滞销统计使用批次时间还是逐件入库时间；出库统计仍按波次时间",
            ["批次时间", "逐件时间"],
            self.general_group,
        )

        self.user_manager_card = PushSettingCard(
            "用户管理",
            Icon(FluentIcon.PEOPLE),
            "用户管理",
            "管理用户",
            self.general_group,
        )

        self.audio_device_card: SettingCard = SettingCard(
            Icon(FluentIcon.SPEAKERS),
            "音频输出设备",
            "选择播放音效的音频输出设备（系统语音播报跟随系统默认设备）",
            self.audio_group,
        )
        self.audio_device_combo: ComboBox = ComboBox(self.audio_device_card)
        self.audio_device_combo.setMinimumWidth(220)
        self.audio_device_combo.addItem("系统默认", userData="")
        self.audio_device_card.hBoxLayout.addWidget(
            self.audio_device_combo, 0, Qt.AlignRight
        )
        self.audio_device_card.hBoxLayout.addSpacing(16)
        self.voice_enabled_card: SwitchSettingCard = SwitchSettingCard(
            Icon(FluentIcon.SPEAKERS),
            "语音播报",
            "开启后在确认/完成操作和失败时进行人声播报",
            cfg.voice_enabled,
            self.audio_group,
        )
        self.sound_enabled_card: SwitchSettingCard = SwitchSettingCard(
            Icon(FluentIcon.VOLUME),
            "按键音效",
            "开启后按钮点击、扫码结果与操作完成时播放音效",
            cfg.sound_enabled,
            self.audio_group,
        )
        self.sound_volume_card: RangeSettingCard = RangeSettingCard(
            cfg.sound_volume,
            Icon(FluentIcon.VOLUME),
            "音效音量",
            "设置按键音效与操作音效的音量",
            self.audio_group,
        )
        self.voice_volume_card: RangeSettingCard = RangeSettingCard(
            cfg.voice_volume,
            Icon(FluentIcon.SPEAKERS),
            "语音音量",
            "设置人声播报的音量",
            self.audio_group,
        )
        self.voice_test_card: PushSettingCard = PushSettingCard(
            "试听",
            Icon(FluentIcon.MUSIC),
            "试听语音",
            "播放一句测试语音，检查语音资源与音量是否正常",
            self.audio_group,
        )
        self.check_update_card: PushSettingCard = PushSettingCard(
            "检查更新",
            QIcon(":/icons/images/icons/available_updates.svg"),
            "检查更新",
            f"当前版本 v{__version__}，点击并行检查 GitHub / Gitee 更新源，"
            "无法联网时可在弹窗中导入离线更新包",
            self.general_group,
        )

    def _set_up_tooltip(self) -> None:
        """设置卡片的提示"""
        self.log_rotation_days_card.setToolTip(
            "日志归档天数越小,日志文件越多,但是每个日志文件的大小越小,默认为7天"
        )
        self.log_retention_days_card.setToolTip("会删除过了指定时间的日志,默认为30天")
        self.backup_path_card.setToolTip(
            "点击打开备份管理弹窗，可设置备份路径、立即备份与恢复数据库"
        )
        self.storage_path_card.setToolTip(
            "入库excel文件保存路径,默认为output/storage文件夹,不能与备份路径重叠"
        )
        self.retrieval_path_card.setToolTip(
            "出库excel文件保存路径,默认为output/retrieval文件夹,不能与备份路径重叠"
        )
        self.auto_open_export_folder_card.setToolTip(
            "入库、出库、退货导出成功后会自动打开所在文件夹并选中导出文件；"
            "此开关仅控制数据库导出是否也自动打开所在文件夹"
        )
        self.email_account_card.setToolTip(
            "您需要设置您邮箱的账号和密钥(注意这里密钥不等于密码)"
        )
        self.export_database_card.setToolTip(
            "导出数据库为xlsx文件,请注意导出之后不要修改文件内容,否则无法导入"
        )
        self.import_database_card.setToolTip(
            "导入指定的xlsx文件,请注意只能导入由本软件导出的xlsx文件,否则无法导入"
        )

        self.max_table_rows_card.setToolTip(
            "设置表格最大行数,显示的行数越多,占用的内存越大,默认为50行"
        )
        self.home_retrieval_brand_count_card.setToolTip(
            "首页品牌柱状图按本月出库件数从高到低排列"
        )

        self.user_manager_card.setToolTip("管理用户")
        self.audio_device_card.setToolTip(
            "选择播放音效使用的音频输出设备，默认使用系统默认输出设备；"
            "系统语音播报由 Windows 语音引擎输出，固定跟随系统默认设备"
        )
        self.voice_enabled_card.setToolTip("关闭后将不再进行人声播报")
        self.sound_enabled_card.setToolTip("关闭后将不再播放按键与操作音效")
        self.sound_volume_card.setToolTip("音效音量，范围 0-100，默认 70")
        self.voice_volume_card.setToolTip("语音音量，范围 0-100，默认 100")
        self.voice_test_card.setToolTip("点击播放测试语音，用于确认语音资源与音量")
        self.check_update_card.setToolTip(
            "并行检查 GitHub 与 Gitee 更新源，最先连接的源生效；"
            "发现更新后自动下载增量包并可重启完成更新，"
            "也可在弹窗中导入离线更新包（.zip / .nupkg）"
        )

    def _set_up_layout(self) -> None:
        """设置布局"""
        self.smooth_scroll_area.setWidget(self.scroll_widget)

        self.expand_layout.addWidget(self.general_group)
        self.expand_layout.addWidget(self.audio_group)
        self.expand_layout.addWidget(self.storage_group)
        self.scroll_widget.setLayout(self.expand_layout)
        self.expand_layout.setSpacing(Theme.Spacing.XXL)
        self.expand_layout.setContentsMargins(
            Theme.Spacing.XXXL,
            Theme.Spacing.M_NUDGE,
            Theme.Spacing.XXXL,
            Theme.Spacing.NONE,
        )

        # 给卡片组添加卡片
        self.general_group.addSettingCard(self.email_account_card)
        self.general_group.addSettingCard(self.log_rotation_days_card)
        self.general_group.addSettingCard(self.log_retention_days_card)
        self.general_group.addSettingCard(self.max_table_rows_card)
        self.general_group.addSettingCard(self.home_retrieval_brand_count_card)
        self.general_group.addSettingCard(self.statistics_time_basis_card)
        self.general_group.addSettingCard(self.user_manager_card)
        self.general_group.addSettingCard(self.check_update_card)

        self.audio_group.addSettingCard(self.audio_device_card)
        self.audio_group.addSettingCard(self.voice_enabled_card)
        self.audio_group.addSettingCard(self.sound_enabled_card)
        self.audio_group.addSettingCard(self.sound_volume_card)
        self.audio_group.addSettingCard(self.voice_volume_card)
        self.audio_group.addSettingCard(self.voice_test_card)

        self.storage_group.addSettingCard(self.backup_path_card)
        self.storage_group.addSettingCard(self.storage_path_card)
        self.storage_group.addSettingCard(self.retrieval_path_card)
        self.storage_group.addSettingCard(self.auto_open_export_folder_card)
        self.storage_group.addSettingCard(self.schema_version_card)
        self.storage_group.addSettingCard(self.export_database_card)
        self.storage_group.addSettingCard(self.progress_bar)
        self.storage_group.addSettingCard(self.import_database_card)

        self._apply_icon_size()

    def _apply_icon_size(self) -> None:
        """按 Fluent 2 行高规范统一设置卡片图标尺寸。"""
        for card in (
            self.log_rotation_days_card,
            self.log_retention_days_card,
            self.backup_path_card,
            self.storage_path_card,
            self.retrieval_path_card,
            self.auto_open_export_folder_card,
            self.schema_version_card,
            self.email_account_card,
            self.export_database_card,
            self.import_database_card,
            self.max_table_rows_card,
            self.user_manager_card,
            self.audio_device_card,
            self.voice_enabled_card,
            self.sound_enabled_card,
            self.sound_volume_card,
            self.voice_volume_card,
            self.voice_test_card,
            self.check_update_card,
        ):
            card.setIconSize(Theme.Icon.BODY, Theme.Icon.BODY)
        self.home_retrieval_brand_count_card.card.setIconSize(
            Theme.Icon.BODY, Theme.Icon.BODY
        )
        self.statistics_time_basis_card.card.setIconSize(
            Theme.Icon.BODY, Theme.Icon.BODY
        )

    def _initialize(self) -> None:
        """初始化窗体"""
        self.setWindowTitle("设置")
        self.setObjectName("setting_view")
        self.resize(1100, 800)
        self.smooth_scroll_area.setWidgetResizable(True)
        self.smooth_scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        # self.setting_title.move(60, 65)
        self.setting_title.setMargin(Theme.Spacing.XXXL)
        self.setting_title.setFixedWidth(200)
        # self.smooth_scroll_area.setViewportMargins(0, 120, 0, 0)

        self.main_layout.addWidget(self.setting_title)
        self.main_layout.addWidget(self.smooth_scroll_area)
        self.setLayout(self.main_layout)

        # 这里因为背景色不一样,我手动打个补丁
        self.setStyleSheet(Theme.background_style())
        self.smooth_scroll_area.setStyleSheet(Theme.background_style())

        for each in self.findChildren(QWidget):
            each.installEventFilter(ToolTipFilter(each, 200))


if __name__ == "__main__":
    import resource_rc as rc

    temp = rc.qt_resource_name  # 这里是为了不让pycharm格式化的时候把这个import删掉

    app = QApplication([])
    retrieval_view = SettingView()
    retrieval_view.show()
    retrieval_view.scroll_to_storage_group()
    app.exec()
