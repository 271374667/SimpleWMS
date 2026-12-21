from PySide6.QtCore import Signal
from PySide6.QtWidgets import QApplication, QHBoxLayout, QWidget
from qfluentwidgets import BodyLabel, ToolTipFilter
from qfluentwidgets.components import (
    CheckBox,
    ComboBox,
    DoubleSpinBox,
    LineEdit,
    PushButton,
    SpinBox,
    SwitchButton,
)

from src.core.enums import (
    BasicSearchCombboxOperationEnum,
    DatabasePresetViewEnum,
)
from src.core.wms_dataclass import BasicSearchDataclass
from src.interface.Ui_basic_search_plugin_component import Ui_Form


class BasicSearchPluginComponentView(QWidget):
    """基础搜索插件筛选控件视图，提供筛选重置与预置视图选择。"""

    PRESET_LABELS: tuple[str, ...] = (
        "自定义",
        "当前在库",
        "本月入库",
        "本月出库",
        "按批次明细",
    )
    PRESET_BATCH_COLUMN: str = "批次编号"

    query_changed = Signal()

    def __init__(self):
        super().__init__()

        self.ui = Ui_Form()
        self.ui.setupUi(self)

        operation = ["等于", "大于", "小于"]

        # 将dataclasses添加到排序里面
        self.get_sort_column_cb().addItems(BasicSearchDataclass.__annotations__.keys())
        self.get_sort_order_cb().addItems(["升序", "降序"])

        for each in BasicSearchCombboxOperationEnum:
            self.get_price_operation_cb().addItem(operation[each.value])
            self.get_storage_days_operation_cb().addItem(operation[each.value])

        self._build_preset_controls()
        self.get_retype_btn().clicked.connect(self.retype_btn_clicked)

        for each in self.findChildren(QWidget):
            each.installEventFilter(ToolTipFilter(each, 200))

    def _build_preset_controls(self) -> None:
        """在筛选组上方插入预置视图选择控件。"""
        self.preset_label = BodyLabel("预置视图:", self)
        self.preset_combo = ComboBox(self)
        self.preset_combo.addItems(list(self.PRESET_LABELS))
        self.preset_combo.setToolTip(
            "快速套用常用视图：当前在库、本月入库、本月出库或按批次明细排序"
        )
        preset_layout = QHBoxLayout()
        preset_layout.setSpacing(8)
        preset_layout.addWidget(self.preset_label)
        preset_layout.addWidget(self.preset_combo)
        preset_layout.addStretch(1)
        self.ui.verticalLayout_2.insertLayout(0, preset_layout)
        self.preset_combo.currentIndexChanged.connect(self._on_preset_changed)

    def get_preset_combo(self) -> ComboBox:
        """获取预置视图下拉框。"""
        return self.preset_combo

    def get_preset_view(self) -> DatabasePresetViewEnum:
        """获取当前选中的预置视图枚举。"""
        return list(DatabasePresetViewEnum)[self.preset_combo.currentIndex()]

    def set_preset_view(self, preset: DatabasePresetViewEnum) -> None:
        """设置预置视图下拉框，不触发查询变化信号。

        Args:
            preset: 目标预置视图。
        """
        index = list(DatabasePresetViewEnum).index(preset)
        previous_blocked = self.preset_combo.blockSignals(True)
        try:
            self.preset_combo.setCurrentIndex(index)
        finally:
            self.preset_combo.blockSignals(previous_blocked)

    def _on_preset_changed(self, index: int) -> None:
        """切换预置视图时套用对应筛选条件并通知外部刷新。"""
        preset = list(DatabasePresetViewEnum)[index]
        self._apply_preset(preset)
        self.query_changed.emit()

    def _apply_preset(self, preset: DatabasePresetViewEnum) -> None:
        """重置筛选控件后套用指定预置视图的可视条件。

        Args:
            preset: 需要套用的预置视图。
        """
        self._reset_controls()
        if preset == DatabasePresetViewEnum.InStock:
            self.get_hide_sold_item_cb().setChecked(True)
        elif preset == DatabasePresetViewEnum.BatchDetail:
            self.get_sort_enable_sb().setChecked(True)
            batch_column_index = self.get_sort_column_cb().findText(
                self.PRESET_BATCH_COLUMN
            )
            if batch_column_index >= 0:
                self.get_sort_column_cb().setCurrentIndex(batch_column_index)
            self.get_sort_order_cb().setCurrentIndex(0)

    def get_ean13_le(self) -> LineEdit:
        return self.ui.LineEdit_3

    def get_name_le(self) -> LineEdit:
        return self.ui.LineEdit_5

    def get_brand_le(self) -> LineEdit:
        return self.ui.LineEdit

    def get_price_operation_cb(self) -> ComboBox:
        return self.ui.ComboBox

    def get_price_sb(self) -> DoubleSpinBox:
        return self.ui.DoubleSpinBox

    def get_price_enable_sb(self) -> SwitchButton:
        return self.ui.SwitchButton

    def get_batch_le(self) -> LineEdit:
        return self.ui.LineEdit_2

    def get_wave_le(self) -> LineEdit:
        return self.ui.LineEdit_4

    def get_storage_days_operation_cb(self) -> ComboBox:
        return self.ui.ComboBox_2

    def get_storage_days_sb(self) -> SpinBox:
        return self.ui.SpinBox

    def get_storage_days_enable_sb(self) -> SwitchButton:
        return self.ui.SwitchButton_2

    def get_retype_btn(self) -> PushButton:
        return self.ui.PushButton

    def get_hide_sold_item_cb(self) -> CheckBox:
        return self.ui.CheckBox

    def get_hide_had_returns_item_cb(self) -> CheckBox:
        return self.ui.CheckBox_2

    def get_sort_column_cb(self) -> ComboBox:
        return self.ui.ComboBox_3

    def get_sort_order_cb(self) -> ComboBox:
        return self.ui.ComboBox_4

    def get_sort_enable_sb(self) -> SwitchButton:
        return self.ui.SwitchButton_4

    def _reset_controls(self) -> None:
        """将全部筛选与排序控件恢复默认值，不修改预置视图下拉框本身。"""
        self.get_ean13_le().clear()
        self.get_name_le().clear()
        self.get_brand_le().clear()
        self.get_batch_le().clear()
        self.get_wave_le().clear()
        self.get_price_sb().setValue(0)
        self.get_price_operation_cb().setCurrentIndex(0)
        self.get_storage_days_sb().setValue(0)
        self.get_storage_days_operation_cb().setCurrentIndex(0)
        self.get_price_enable_sb().setChecked(False)
        self.get_storage_days_enable_sb().setChecked(False)
        self.get_sort_column_cb().setCurrentIndex(0)
        self.get_sort_order_cb().setCurrentIndex(0)
        self.get_sort_enable_sb().setChecked(False)
        self.get_hide_sold_item_cb().setChecked(False)
        self.get_hide_had_returns_item_cb().setChecked(False)

    def retype_btn_clicked(self) -> None:
        """重置全部筛选项并回到自定义视图，通知外部刷新。"""
        self._reset_controls()
        self.set_preset_view(DatabasePresetViewEnum.Custom)
        self.query_changed.emit()


if __name__ == "__main__":
    app = QApplication([])
    w = BasicSearchPluginComponentView()
    w.show()
    app.exec()
