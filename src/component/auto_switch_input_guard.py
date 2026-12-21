"""自动开关与手动输入框的联动状态管理。

用于「自动批次 / 自动波次」这类开关：输入框始终保留在布局中，不随开关切换隐藏或显示，
只根据开关状态切换可用性与提示文案，避免界面布局发生跳动。
"""

from __future__ import annotations

from typing import cast

from PySide6.QtCore import QObject
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QBoxLayout,
    QGridLayout,
    QHBoxLayout,
    QLayout,
    QWidget,
)
from qfluentwidgets.components import BodyLabel, SwitchButton, ToolTipFilter

from src.core.theme import Theme


class AutoSwitchInputGuard(QObject):
    """协调自动开关与手动输入框的启用状态、置灰样式和禁用原因提示。

    自动开关开启时禁用手动输入框并将对应标签置灰，悬停输入框或标签时显示禁用原因；
    关闭自动开关后恢复输入框可编辑、标签原色和原始提示。输入框外层会包一层透明容器，
    保证输入框禁用后仍能通过容器接收鼠标悬浮提示。

    Attributes:
        TOOLTIP_DELAY: 悬浮提示延迟时间（毫秒）。
    """

    TOOLTIP_DELAY: int = 200

    def __init__(
        self,
        switch: SwitchButton,
        spinbox: QAbstractSpinBox,
        label: BodyLabel,
        layout: QLayout,
        disabled_tooltip: str,
        parent: QObject | None = None,
    ) -> None:
        """绑定自动开关、手动输入框与标签。

        Args:
            switch: 控制自动模式的 SwitchButton。
            spinbox: 自动模式开启时需要禁用的手动输入框。
            label: 与输入框配对的标签，禁用时同步置灰。
            layout: 输入框当前所在的布局，用于在相同位置替换为提示容器。
            disabled_tooltip: 自动模式开启时悬停显示的禁用原因。
            parent: 生命周期父对象，传入视图可在视图销毁时自动释放。
        """
        super().__init__(parent)
        self._switch = switch
        self._spinbox = spinbox
        self._label = label
        self._disabled_tooltip = disabled_tooltip
        self._enabled_tooltip = spinbox.toolTip()
        self._label_light_color = QColor(label.lightColor)
        self._label_dark_color = QColor(label.darkColor)
        self._container = self._create_container(layout)
        self._container.installEventFilter(
            ToolTipFilter(self._container, self.TOOLTIP_DELAY)
        )
        # 输入框单独使用允许禁用状态触发提示的过滤器，避免关闭自动模式后重复弹出提示。
        self._spinbox.installEventFilter(
            _DisabledToolTipFilter(self._spinbox, self.TOOLTIP_DELAY)
        )
        self._apply_state(switch.isChecked())
        switch.checkedChanged.connect(self._apply_state)

    def _create_container(self, layout: QLayout) -> QWidget:
        """把输入框包进透明容器并替换其在布局中的原位置。

        Args:
            layout: 输入框当前所在的布局。

        Returns:
            包裹输入框的容器控件。

        Raises:
            ValueError: 输入框不在指定布局中。
            TypeError: 布局类型不受支持。
        """
        index = layout.indexOf(self._spinbox)
        if index < 0:
            raise ValueError("手动输入框不在指定布局中，无法创建提示容器")
        container = QWidget(self._spinbox.parentWidget())
        container.setSizePolicy(self._spinbox.sizePolicy())
        container_layout = QHBoxLayout(container)
        container_layout.setContentsMargins(0, 0, 0, 0)
        container_layout.setSpacing(0)
        if isinstance(layout, QGridLayout):
            row, column, row_span, column_span = cast(
                tuple[int, int, int, int], layout.getItemPosition(index)
            )
            layout.takeAt(index)
            container_layout.addWidget(self._spinbox)
            layout.addWidget(container, row, column, row_span, column_span)
            return container
        if isinstance(layout, QBoxLayout):
            layout.takeAt(index)
            container_layout.addWidget(self._spinbox)
            layout.insertWidget(index, container)
            return container
        raise TypeError(f"不支持的布局类型：{type(layout).__name__}")

    def _apply_state(self, is_auto: bool) -> None:
        """根据自动开关状态刷新输入框可用性与提示文案。

        Args:
            is_auto: 自动开关是否开启。
        """
        self._spinbox.setEnabled(not is_auto)
        tooltip = self._disabled_tooltip if is_auto else self._enabled_tooltip
        self._spinbox.setToolTip(tooltip)
        self._container.setToolTip(tooltip)
        self._label.setToolTip(tooltip)
        if is_auto:
            self._label.setTextColor(
                Theme.Colors.TEXT_DISABLED, Theme.Colors.TEXT_DISABLED
            )
            return
        self._label.setTextColor(self._label_light_color, self._label_dark_color)

    def set_visible(self, is_visible: bool) -> None:
        """同时显示或隐藏输入框及其提示容器。

        Args:
            is_visible: 是否显示手动输入区域。
        """
        self._container.setVisible(is_visible)
        self._spinbox.setVisible(is_visible)


class _DisabledToolTipFilter(ToolTipFilter):
    """允许禁用状态控件继续显示悬浮提示的过滤器。"""

    def _canShowToolTip(self) -> bool:
        """判断是否应显示提示：仅要求控件存在非空提示文案。"""
        parent = self.parent()
        return isinstance(parent, QWidget) and bool(parent.toolTip())
