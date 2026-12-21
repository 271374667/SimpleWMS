import time

from PySide6.QtCore import QEvent, QModelIndex, QObject, QPoint, Qt, QTimer
from PySide6.QtGui import QFocusEvent, QMouseEvent
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QDialog,
    QHeaderView,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QRadioButton,
    QSlider,
    QStyle,
    QTextEdit,
    QWidget,
)

from qfluentwidgets import (
    CheckBox,
    ComboBox,
    EditableComboBox,
    ElevatedCardWidget,
    ExpandSettingCard,
    NavigationAvatarWidget,
    NavigationPushButton,
    SwitchButton,
)
from qfluentwidgets.components.navigation.navigation_panel import (
    NavigationDisplayMode,
    NavigationPanel,
)
from qfluentwidgets.components.navigation.navigation_widget import (
    NavigationToolButton,
)
from qfluentwidgets.components.settings.expand_setting_card import (
    ExpandButton,
    HeaderSettingCard,
)

from src.common.audio.sound_effect import SoundEffect
from src.utils.audio_service import AudioService


class AudioUiFilter(QObject):
    """应用级界面交互音效过滤器。

    根据交互控件类型播放不同音效：按钮点击、导航切换、下拉框拉开、滑块按下/松开、
    开关开/关、复选框勾选/取消、菜单打开与菜单项选择、对话框弹出、输入框/数字框获得焦点等。
    只监听鼠标/界面事件，不监听键盘输入（避免扫码枪输入时产生噪声）。
    """

    _SKIP_FOCUS_REASONS: tuple[Qt.FocusReason, ...] = (
        Qt.FocusReason.ActiveWindowFocusReason,
        Qt.FocusReason.PopupFocusReason,
        Qt.FocusReason.MenuBarFocusReason,
    )
    _FOCUS_SUPPRESS_SEC: float = 0.25
    _TICK_THROTTLE_SEC: float = 0.07

    def __init__(self, app: QApplication) -> None:
        """安装事件过滤器到应用实例。

        Args:
            app: Qt 应用实例。
        """
        super().__init__()
        self._app = app
        self._slider_last_tick: dict[int, float] = {}
        self._header_last_tick: dict[int, float] = {}
        self._header_resizing: set[int] = set()
        self._focus_suppress_until: dict[int, float] = {}
        self._table_press_row: dict[int, int] = {}
        app.installEventFilter(self)

    @staticmethod
    def _inside(widget: QWidget, event: QMouseEvent) -> bool:
        return widget.rect().contains(event.position().toPoint())

    @staticmethod
    def _find_switch(watched: QObject) -> SwitchButton | None:
        if isinstance(watched, SwitchButton):
            return watched
        parent = watched.parent()
        if isinstance(watched, QAbstractButton) and isinstance(parent, SwitchButton):
            return parent
        return None

    @staticmethod
    def _is_editable_combo_drop_button(watched: QObject) -> bool:
        if not isinstance(watched, QAbstractButton):
            return False
        parent = watched.parent()
        return isinstance(parent, EditableComboBox) and parent.dropButton is watched

    @staticmethod
    def _is_spin_step_button(watched: QObject) -> bool:
        return isinstance(watched, QAbstractButton) and isinstance(
            watched.parent(), QAbstractSpinBox
        )

    @staticmethod
    def _find_header_view(watched: QObject) -> QHeaderView | None:
        """返回事件目标所属的表头视图（仅匹配表头自身的 viewport 或表头本身）。"""
        if isinstance(watched, QHeaderView):
            return watched
        parent = watched.parent()
        if isinstance(parent, QHeaderView) and watched is parent.viewport():
            return parent
        return None

    @staticmethod
    def _is_on_header_handle(header: QHeaderView, pos: QPoint) -> bool:
        """判断坐标是否落在可拖拽的列宽分隔线上。"""
        if header.orientation() != Qt.Orientation.Horizontal:
            return False
        margin = max(
            4,
            header.style().pixelMetric(
                QStyle.PixelMetric.PM_HeaderGripMargin, None, header
            ),
        )
        for logical_index in range(header.count()):
            if header.isSectionHidden(logical_index):
                continue
            size = header.sectionSize(logical_index)
            if size <= 0:
                continue
            edge = header.sectionViewportPosition(logical_index) + size
            if abs(pos.x() - edge) <= margin:
                return True
        return False

    @staticmethod
    def _find_item_view(watched: QObject) -> QAbstractItemView | None:
        """返回事件目标所属的条目视图（仅匹配视图自身的 viewport）。"""
        if isinstance(watched, QAbstractItemView):
            return watched
        parent = watched.parent()
        if isinstance(parent, QAbstractItemView) and watched is parent.viewport():
            return parent
        return None

    @staticmethod
    def _row_has_data(view: QAbstractItemView, index: QModelIndex) -> bool:
        """判断点击的条目所在行是否存在实际数据。"""
        model = view.model()
        if model is None or not index.isValid():
            return False
        parent = index.parent()
        row = index.row()
        try:
            column_count = model.columnCount(parent)
        except (TypeError, RuntimeError):
            # QListWidget 等内置列表模型的 columnCount 在 PySide6 中不可调用，
            # 列表视图只有单列，按 1 列检查即可。
            column_count = 1
        for column in range(column_count):
            data_index = model.index(row, column, parent)
            if not (model.flags(data_index) & Qt.ItemFlag.ItemIsEnabled):
                continue
            data = model.data(data_index, Qt.ItemDataRole.DisplayRole)
            if data is not None and str(data).strip():
                return True
        return False

    def _handle_row_click_release(
        self, view: QAbstractItemView, event: QMouseEvent
    ) -> None:
        """仅在点击到有数据且不同于按下前所在行的行时播放选中音效。

        按下前所在行若本身没有数据（如表格已清空但当前索引仍停在旧行号，
        或当前位于占位空行），按「无有效前一行」处理，保证新数据行可以正常发声。
        """
        previous_row = self._table_press_row.pop(id(view), -1)
        if not view.isEnabled():
            return
        position = event.position().toPoint()
        index = view.indexAt(position)
        if not index.isValid() or not self._row_has_data(view, index):
            return
        if index.row() == previous_row:
            return
        AudioService.instance().play_effect(SoundEffect.ROW_SELECT)

    def _suppress_next_focus(self, widget: QWidget) -> None:
        """记录一次待抑制的焦点音（避免按钮点击与焦点音叠音）。"""
        self._focus_suppress_until[id(widget)] = (
            time.monotonic() + self._FOCUS_SUPPRESS_SEC
        )

    def _should_suppress_focus(self, widget: QWidget) -> bool:
        deadline = self._focus_suppress_until.pop(id(widget), 0.0)
        return time.monotonic() < deadline

    def _handle_focus_in(self, widget: QWidget, event: QFocusEvent) -> None:
        """为输入框与数字框播放统一的获得焦点音效。

        窗口激活或弹出菜单归还焦点时保持安静；点击数字框步进按钮、
        可编辑下拉框下拉按钮时，随后的焦点音会被抑制，避免与主交互音叠音。
        """
        if event.reason() in self._SKIP_FOCUS_REASONS:
            return
        if not widget.isEnabled() or self._should_suppress_focus(widget):
            return
        if isinstance(widget, (QAbstractSpinBox, QLineEdit, QTextEdit, QPlainTextEdit)):
            AudioService.instance().play_effect(SoundEffect.INPUT_FOCUS)

    @staticmethod
    def _schedule_toggle_sound(
        widget: SwitchButton | CheckBox | QRadioButton,
        on_effect: SoundEffect,
        off_effect: SoundEffect,
    ) -> None:
        """在控件完成状态切换后，根据最终勾选状态播放对应音效。"""

        def _play() -> None:
            try:
                checked = bool(widget.isChecked())
            except RuntimeError:
                return
            AudioService.instance().play_effect(on_effect if checked else off_effect)

        QTimer.singleShot(0, _play)

    @staticmethod
    def _find_expand_card(watched: QObject) -> ExpandSettingCard | None:
        if isinstance(watched, HeaderSettingCard):
            parent = watched.parent()
            return parent if isinstance(parent, ExpandSettingCard) else None
        if isinstance(watched, ExpandButton):
            header = watched.parent()
            if isinstance(header, HeaderSettingCard):
                parent = header.parent()
                return parent if isinstance(parent, ExpandSettingCard) else None
        return None

    @staticmethod
    def _schedule_expand_sound(card: ExpandSettingCard) -> None:
        """在展开/收起状态切换后播放对应音效。"""

        def _play() -> None:
            try:
                expanded = bool(card.isExpand)
            except RuntimeError:
                return
            effect = SoundEffect.EXPAND_ON if expanded else SoundEffect.EXPAND_OFF
            AudioService.instance().play_effect(effect)

        QTimer.singleShot(0, _play)

    @staticmethod
    def _find_sidebar_panel(watched: QObject) -> NavigationPanel | None:
        if isinstance(watched, NavigationToolButton):
            parent = watched.parent()
            if isinstance(parent, NavigationPanel) and parent.menuButton is watched:
                return parent
        return None

    @staticmethod
    def _schedule_sidebar_sound(panel: NavigationPanel) -> None:
        """在侧边栏展开/收起后播放对应音效。"""

        def _play() -> None:
            try:
                expanded = panel.displayMode in (
                    NavigationDisplayMode.EXPAND,
                    NavigationDisplayMode.MENU,
                )
            except RuntimeError:
                return
            effect = SoundEffect.SIDEBAR_OPEN if expanded else SoundEffect.SIDEBAR_CLOSE
            AudioService.instance().play_effect(effect)

        QTimer.singleShot(0, _play)

    def _play_throttled(
        self, last_ticks: dict[int, float], key: int, effect: SoundEffect
    ) -> None:
        """按固定最小间隔限频播放连续交互的轻点音效。"""
        now = time.monotonic()
        if now - last_ticks.get(key, 0.0) < self._TICK_THROTTLE_SEC:
            return
        last_ticks[key] = now
        AudioService.instance().play_effect(effect)

    def _play_slider_tick(self, slider: QSlider) -> None:
        """滑块拖动/滚轮时播放限频的轻点音效（约 70ms 一次）。"""
        self._play_throttled(
            self._slider_last_tick, id(slider), SoundEffect.SLIDER_TICK
        )

    def _play_header_resize_tick(self, header: QHeaderView) -> None:
        """表头拉伸时播放限频的柔和音效（约 70ms 一次）。"""
        self._play_throttled(
            self._header_last_tick, id(header), SoundEffect.HEADER_RESIZE
        )

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """识别界面交互并播放对应音效。

        Args:
            watched: 事件目标对象。
            event: 事件对象。

        Returns:
            始终返回 ``False``，不拦截原始事件。
        """
        event_type = event.type()
        if event_type == QEvent.Type.ContextMenu:
            AudioService.instance().play_effect(SoundEffect.MENU_OPEN)
            return False
        if event_type == QEvent.Type.Show:
            if isinstance(watched, QDialog):
                AudioService.instance().play_effect(SoundEffect.QUESTION)
            return False
        if not isinstance(watched, QWidget):
            return False
        if event_type == QEvent.Type.FocusIn and isinstance(event, QFocusEvent):
            self._handle_focus_in(watched, event)
            return False
        if isinstance(watched, QSlider) and watched.isEnabled():
            if event_type == QEvent.Type.Wheel:
                self._play_slider_tick(watched)
                return False
            if (
                event_type == QEvent.Type.MouseMove
                and isinstance(event, QMouseEvent)
                and bool(event.buttons() & Qt.MouseButton.LeftButton)
            ):
                self._play_slider_tick(watched)
                return False
        if (
            event_type == QEvent.Type.MouseMove
            and isinstance(event, QMouseEvent)
            and bool(event.buttons() & Qt.MouseButton.LeftButton)
        ):
            header = self._find_header_view(watched)
            if (
                header is not None
                and id(header) in self._header_resizing
                and header.isEnabled()
            ):
                self._play_header_resize_tick(header)
                return False
        if (
            event_type == QEvent.Type.Wheel
            and isinstance(watched, (QAbstractSpinBox, QWidget))
            and watched.isEnabled()
        ):
            spin_parent = (
                watched if isinstance(watched, QAbstractSpinBox) else watched.parent()
            )
            if isinstance(spin_parent, QAbstractSpinBox):
                AudioService.instance().play_effect(SoundEffect.SPIN_STEP)
                return False
        if not isinstance(event, QMouseEvent):
            return False
        if event.button() != Qt.MouseButton.LeftButton:
            return False

        if event_type == QEvent.Type.MouseButtonPress:
            if isinstance(watched, QSlider) and watched.isEnabled():
                AudioService.instance().play_effect(SoundEffect.SLIDER_GRAB)
            if self._is_spin_step_button(
                watched
            ) or self._is_editable_combo_drop_button(watched):
                parent = watched.parent()
                if isinstance(parent, QWidget):
                    self._suppress_next_focus(parent)
            header = self._find_header_view(watched)
            if header is not None:
                self._header_resizing.discard(id(header))
                if (
                    header.isEnabled()
                    and self._inside(watched, event)
                    and self._is_on_header_handle(header, event.position().toPoint())
                ):
                    self._header_resizing.add(id(header))
                    self._play_header_resize_tick(header)
                return False
            item_view = self._find_item_view(watched)
            if item_view is not None and self._inside(watched, event):
                current_index = item_view.currentIndex()
                if current_index.isValid() and self._row_has_data(
                    item_view, current_index
                ):
                    self._table_press_row[id(item_view)] = current_index.row()
                else:
                    self._table_press_row[id(item_view)] = -1
            return False
        if event_type != QEvent.Type.MouseButtonRelease:
            return False
        if not watched.isEnabled():
            return False

        header = self._find_header_view(watched)
        if header is not None:
            self._header_resizing.discard(id(header))
            return False
        service = AudioService.instance()
        if isinstance(watched, QSlider):
            service.play_effect(SoundEffect.SLIDER_RELEASE)
            return False
        switch = self._find_switch(watched)
        if switch is not None:
            if self._inside(watched, event):
                self._schedule_toggle_sound(
                    switch, SoundEffect.SWITCH_ON, SoundEffect.SWITCH_OFF
                )
            return False
        if isinstance(watched, CheckBox):
            if self._inside(watched, event):
                self._schedule_toggle_sound(
                    watched, SoundEffect.CHECK_ON, SoundEffect.CHECK_OFF
                )
            return False
        if isinstance(watched, QRadioButton):
            if self._inside(watched, event):
                self._schedule_toggle_sound(
                    watched, SoundEffect.OPTION_SELECT, SoundEffect.OPTION_SELECT
                )
            return False
        expand_card = self._find_expand_card(watched)
        if expand_card is not None:
            if self._inside(watched, event):
                self._schedule_expand_sound(expand_card)
            return False
        sidebar_panel = self._find_sidebar_panel(watched)
        if sidebar_panel is not None:
            if self._inside(watched, event):
                self._schedule_sidebar_sound(sidebar_panel)
            return False
        if isinstance(watched, ElevatedCardWidget):
            if self._inside(watched, event):
                service.play_effect(SoundEffect.CARD_CLICK)
            return False
        if isinstance(watched, (NavigationPushButton, NavigationAvatarWidget)):
            if self._inside(watched, event):
                # 事件过滤器先于控件自身处理事件，此时 isSelected 仍是点击前状态；
                # 点击当前已选中的导航项不会发生页面切换，不播放导航音效
                if isinstance(watched, NavigationPushButton) and watched.isSelected:
                    return False
                service.play_effect(SoundEffect.NAV)
            return False
        if isinstance(watched, ComboBox) or self._is_editable_combo_drop_button(
            watched
        ):
            if self._inside(watched, event):
                service.play_effect(SoundEffect.COMBO_OPEN)
            return False
        # 弹出菜单 / 下拉框选项被点击（事件目标是菜单内部视图或其 viewport）
        if isinstance(watched.window(), QMenu):
            service.play_effect(SoundEffect.OPTION_SELECT)
            return False
        # 表格/列表/树视图的单元格点击（仅点击有数据且行发生变化时播放）
        item_view = self._find_item_view(watched)
        if item_view is not None:
            if self._inside(watched, event):
                self._handle_row_click_release(item_view, event)
            return False
        # 数字框上下步进按钮（SpinButton/CompactSpinButton 的父级是 QAbstractSpinBox）
        if self._is_spin_step_button(watched) and self._inside(watched, event):
            service.play_effect(SoundEffect.SPIN_STEP)
            return False
        if isinstance(watched, QAbstractButton) and self._inside(watched, event):
            service.play_effect(SoundEffect.CLICK)
        return False
