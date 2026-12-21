from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QWidget
from qfluentwidgets import BodyLabel, ToolTipFilter
from qfluentwidgets.components import ComboBox


class InventorySummaryPluginComponentView(QWidget):
    """库存汇总插件的筛选控件视图，提供批次/波次归类方式切换。"""

    BATCH_MODE: str = "按批次"
    WAVE_MODE: str = "按波次"

    query_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.mode_label = BodyLabel("第二级归类方式:", self)
        self.mode_combo = ComboBox(self)
        self.mode_combo.addItems([self.BATCH_MODE, self.WAVE_MODE])
        self.mode_combo.setToolTip("按批次查看入库分组，或按波次查看出库分组")
        layout.addWidget(self.mode_label)
        layout.addWidget(self.mode_combo)
        layout.addStretch(1)

        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        for each in self.findChildren(QWidget):
            each.installEventFilter(ToolTipFilter(each, 200))

    def get_mode_combo(self) -> ComboBox:
        """获取归类方式下拉框。"""
        return self.mode_combo

    def get_view_mode(self) -> str:
        """获取当前选择的归类方式文本。"""
        return self.mode_combo.currentText()

    def is_wave_mode(self) -> bool:
        """当前是否按波次归类。"""
        return self.mode_combo.currentText() == self.WAVE_MODE

    def _on_mode_changed(self, _index: int) -> None:
        """切换归类方式后通知外部刷新当前层级。"""
        self.query_changed.emit()
