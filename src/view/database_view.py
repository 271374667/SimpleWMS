from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QCursor
from PySide6.QtWidgets import QApplication, QHBoxLayout, QWidget
from qfluentwidgets import FluentIcon, Icon, MenuAnimationType, RoundMenu
from qfluentwidgets.components import (
    BodyLabel,
    ComboBox,
    PrimaryPushButton,
    PushButton,
    StrongBodyLabel,
    ToolTipFilter,
)

from src.component.mvc_table_with_pagination import MVCTableWithPagination
from src.core.theme import Theme
from src.interface.Ui_database_page import Ui_Form
from src.view.message_base_view import MessageBaseView


class DatabaseView(MessageBaseView):
    def __init__(self):
        super().__init__()
        self.ui = Ui_Form()
        self.ui.setupUi(self)
        self.setWindowTitle("数据库")
        self.setObjectName("database_view")
        self.page_info_label = BodyLabel("共 0 条，第 1/1 页", self)
        self.page_info_label.setObjectName("pageInfoLabel")
        self.ui.verticalLayout_2.insertWidget(
            self.ui.verticalLayout_2.indexOf(self.ui.widget_2),
            self.page_info_label,
        )
        self._create_navigation_widget()
        self.initialize()

        self._create_menu()

    def _create_navigation_widget(self) -> None:
        """创建分级查看的返回与明细操作栏。"""
        self._navigation_widget = QWidget(self)
        layout = QHBoxLayout(self._navigation_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(Theme.Spacing.S)
        self._back_button = PushButton("返回汇总", self._navigation_widget)
        self._context_label = BodyLabel("", self._navigation_widget)
        self._view_detail_button = PushButton("查看明细", self._navigation_widget)
        self._expand_range_button = PushButton("展开区间", self._navigation_widget)
        layout.addWidget(self._back_button)
        layout.addWidget(self._context_label)
        layout.addStretch(1)
        layout.addWidget(self._view_detail_button)
        layout.addWidget(self._expand_range_button)
        self._navigation_widget.hide()
        self._navigation_widget.setObjectName("navigationBar")
        self.ui.verticalLayout_2.insertWidget(
            self.ui.verticalLayout_2.indexOf(self.ui.widget_2),
            self._navigation_widget,
        )

    def get_navigation_widget(self) -> QWidget:
        """获取分级导航操作栏。"""
        return self._navigation_widget

    def get_back_button(self) -> PushButton:
        """获取返回汇总按钮。"""
        return self._back_button

    def get_context_label(self) -> BodyLabel:
        """获取当前层级上下文标签。"""
        return self._context_label

    def get_view_detail_button(self) -> PushButton:
        """获取查看明细按钮。"""
        return self._view_detail_button

    def get_expand_range_button(self) -> PushButton:
        """获取展开区间按钮。"""
        return self._expand_range_button

    def set_navigation_state(
        self,
        is_hierarchical: bool,
        is_detail: bool,
        context_text: str,
    ) -> None:
        """更新分级导航栏显示状态。

        Args:
            is_hierarchical: 当前插件是否支持分级查看。
            is_detail: 当前是否处于第二级明细。
            context_text: 面包屑或操作提示文本。
        """
        if not is_hierarchical:
            self._navigation_widget.hide()
            return
        self._navigation_widget.show()
        self._back_button.setVisible(is_detail)
        self._view_detail_button.setVisible(not is_detail)
        self._expand_range_button.setVisible(is_detail)
        self._context_label.setText(context_text)

    def get_plugin_select_comboBox(self) -> ComboBox:
        return self.ui.ComboBox

    def get_table(self) -> MVCTableWithPagination:
        return self.ui.widget_2

    def get_custom_widget(self) -> QWidget:
        return self.ui.widget

    def get_description_label(self) -> StrongBodyLabel:
        return self.ui.StrongBodyLabel

    def get_submit_button(self) -> PrimaryPushButton:
        return self.ui.PrimaryPushButton

    def get_page_info_label(self) -> BodyLabel:
        """获取显示记录总数与页码信息的标签。"""
        return self.page_info_label

    def set_page_info(
        self, total_count: int, current_page: int, total_pages: int
    ) -> None:
        """更新记录总数与当前页/总页数显示。

        Args:
            total_count: 符合条件的记录总数。
            current_page: 当前页码。
            total_pages: 总页数，最小按 1 显示。
        """
        self.page_info_label.setText(
            f"共 {total_count} 条，第 {current_page}/{max(1, total_pages)} 页"
        )

    def get_refresh_action(self) -> QAction:
        return self._refresh_action

    def get_export_action(self) -> QAction:
        """获取导出当前页的菜单动作（兼容旧调用）。"""
        return self._export_current_page_action

    def get_export_current_page_action(self) -> QAction:
        """获取导出当前页的菜单动作。"""
        return self._export_current_page_action

    def get_export_all_action(self) -> QAction:
        """获取导出全部筛选结果的菜单动作。"""
        return self._export_all_action

    def initialize(self) -> None:
        self.get_table().customContextMenuRequested.connect(self._show_menu)

        for each in self.findChildren(QWidget):
            each.installEventFilter(ToolTipFilter(each, 200))

    def _create_menu(self) -> None:
        """创建右键菜单"""
        tb = self.get_table()
        tb.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

        self._round_menu = RoundMenu(parent=tb)
        self._refresh_action = QAction("刷新")
        self._refresh_action.setIcon(Icon(FluentIcon.SYNC))
        self._round_menu.addAction(self._refresh_action)

        self._export_current_page_action = QAction("导出当前页")
        self._export_current_page_action.setIcon(Icon(FluentIcon.EMBED))
        self._round_menu.addAction(self._export_current_page_action)

        self._export_all_action = QAction("导出全部筛选结果")
        self._export_all_action.setIcon(Icon(FluentIcon.EMBED))
        self._round_menu.addAction(self._export_all_action)

    def _show_menu(self, pos):
        self._round_menu.exec(QCursor.pos(), aniType=MenuAnimationType.DROP_DOWN)


if __name__ == "__main__":
    app = QApplication([])
    retrieval_view = DatabaseView()
    retrieval_view.show()
    app.exec()
