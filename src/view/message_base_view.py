"""
这个模块负责让其他的View继承，实现一些一些常用的信息提示的功能
"""

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import isValid
from qfluentwidgets import MessageBox
from qfluentwidgets.components import (
    InfoBar,
    InfoBarIcon,
    InfoBarPosition,
    PushButton,
    StateToolTip,
)


class MessageBaseView(QWidget):
    """这个类负责让其他的View继承，实现一些一些常用的信息提示的功能"""

    info_button_clicked = Signal()
    state_tooltip: Optional[StateToolTip] = None

    def __init__(self, parent=None):
        super().__init__(parent=parent)
        self.setParent(parent)
        self.is_state_tooltip_running: bool = False
        self.state_tooltip = None

    def show_mask_dialog(self, title: str = "Title", content: str = "Content") -> bool:
        """显示一个遮罩式的对话框

        Args:
            title (str): 标题
            content (str): 内容

        Returns:
            bool: 是否点击了确定按钮
        """
        w = MessageBox(title, content, self)
        return bool(w.exec())

    def show_error_dialog(self, title: str = "错误", content: str = "") -> None:
        """显示只有“知道了”按钮的错误对话框。

        用于后台任务失败等必须让用户明确知晓的场景，不提供取消操作。

        Args:
            title: 对话框标题。
            content: 错误说明文字。
        """
        w = MessageBox(title, content, self)
        w.cancelButton.hide()
        w.yesButton.setText("知道了")
        w.exec()

    def show_info_infobar(
        self,
        title: str = "Title",
        content: str = "Content",
        duration: int = 5000,
        position: InfoBarPosition = InfoBarPosition.TOP_RIGHT,
        is_closable: bool = True,
        button_text: Optional[str] = None,
    ) -> None:
        """显示一个信息提示框

        Args:
            title (str, optional): 标题. Defaults to 'Title'.
            content (str, optional): 内容. Defaults to 'Content'.
            duration (int, optional): 持续时间. Defaults to 5000.
            position (InfoBarPosition, optional): 位置. Defaults to InfoBarPosition.TOP_RIGHT.
            is_closable (bool, optional): 是否可以被关闭. Defaults to True.
            button_text: (str, optional): 按钮的文本. Defaults to None.
        """
        w = InfoBar(
            icon=InfoBarIcon.INFORMATION,
            title=title,
            content=content,
            orient=Qt.Orientation.Vertical,  # vertical layout
            isClosable=is_closable,
            position=position,
            duration=duration,
            parent=self,
        )
        if button_text:
            inner_button = PushButton(button_text)
            w.addWidget(inner_button)
            inner_button.clicked.connect(self.info_button_clicked)

        w.show()

    def show_success_infobar(
        self,
        title: str = "Title",
        content: str = "Content",
        duration: int = 4000,
        position: InfoBarPosition = InfoBarPosition.TOP_RIGHT,
        is_closable: bool = True,
    ) -> None:
        """显示一个成功信息提示框

        Args:
            title (str, optional): 标题. Defaults to 'Title'.
            content (str, optional): 内容. Defaults to 'Content'.
            duration (int, optional): 持续时间. Defaults to 2000.
            position (InfoBarPosition, optional): 位置. Defaults to InfoBarPosition.TOP_RIGHT.
            is_closable (bool, optional): 是否可以被关闭. Defaults to True.
        """
        w = InfoBar.success(
            title=title,
            content=content,
            orient=Qt.Orientation.Vertical,  # vertical layout
            isClosable=is_closable,
            position=position,
            duration=duration,
            parent=self,
        )
        w.show()

    def show_warning_infobar(
        self,
        title: str = "Title",
        content: str = "Content",
        duration: int = 5000,
        position: InfoBarPosition = InfoBarPosition.TOP_RIGHT,
        is_closable: bool = False,
    ) -> None:
        """显示一个警告信息提示框

        Args:
            title (str, optional): 标题. Defaults to 'Title'.
            content (str, optional): 内容. Defaults to 'Content'.
            duration (int, optional): 持续时间. Defaults to 3000.
            position (InfoBarPosition, optional): 位置. Defaults to InfoBarPosition.TOP_RIGHT.
            is_closable (bool, optional): 是否可以被关闭. Defaults to False.
        """
        w = InfoBar.warning(
            title=title,
            content=content,
            orient=Qt.Orientation.Vertical,  # vertical layout
            isClosable=is_closable,
            position=position,
            duration=duration,
            parent=self,
        )
        w.show()

    def show_error_infobar(
        self,
        title: str = "Title",
        content: str = "Content",
        duration: int = -1,
        position: InfoBarPosition = InfoBarPosition.TOP_RIGHT,
        is_closable: bool = False,
    ) -> None:
        """显示一个错误信息提示框

        Args:
            title (str, optional): 标题. Defaults to 'Title'.
            content (str, optional): 内容. Defaults to 'Content'.
            duration (int, optional): 持续时间. Defaults to -1.
            position (InfoBarPosition, optional): 位置. Defaults to InfoBarPosition.TOP_RIGHT.
            is_closable (bool, optional): 是否可以被关闭. Defaults to False.
        """
        w = InfoBar.error(
            title=title,
            content=content,
            orient=Qt.Orientation.Vertical,  # vertical layout
            isClosable=is_closable,
            position=position,
            duration=duration,
            parent=self,
        )
        w.show()

    def show_state_tooltip(
        self,
        title: str,
        content: str,
    ) -> None:
        """显示一个状态提示框

        Args:
            title (str, optional): 标题. Defaults to 'Title'.
            content (str, optional): 内容. Defaults to 'Content'.
        """
        # 防止多次点击
        if self.is_state_tooltip_running:
            return

        self.state_tooltip = StateToolTip(title, content, self)
        self.state_tooltip.setState(False)
        self.state_tooltip.move(self.state_tooltip.getSuitablePos())
        self.state_tooltip.show()
        self.is_state_tooltip_running = True

    def finish_state_tooltip(self, title: str = None, content: str = None) -> None:
        """结束状态提示框"""
        tooltip = self.state_tooltip
        if not self.is_state_tooltip_running or tooltip is None:
            return
        # 提示框可能已被 Qt 销毁，访问前先校验底层 C++ 对象是否仍有效
        if isinstance(tooltip, QWidget) and not isValid(tooltip):
            self.state_tooltip = None
            self.is_state_tooltip_running = False
            return
        if title:
            tooltip.setTitle(title)
        if content:
            tooltip.setContent(content)

        tooltip.setState(True)
        self.is_state_tooltip_running = False

    def resizeEvent(self, event: QResizeEvent) -> None:
        """窗口尺寸变化时重新计算状态提示框位置。

        Args:
            event: Qt 尺寸变化事件。
        """
        tooltip = self.state_tooltip
        if tooltip is None:
            return
        if isinstance(tooltip, QWidget):
            # 提示框淡出后会被 deleteLater 销毁，过期引用必须先清理
            if not isValid(tooltip):
                self.state_tooltip = None
                self.is_state_tooltip_running = False
                return
            # 用户点击关闭按钮隐藏后无需再跟随窗口移动
            if tooltip.isHidden():
                return
        tooltip.move(tooltip.getSuitablePos())


if __name__ == "__main__":
    app = QApplication([])
    w = MessageBaseView()
    w.show()
    app.exec()
