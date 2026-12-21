# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'return_page.ui'
##
## Created by: Qt User Interface Compiler version 6.12.1
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,
    QSize, QTime, QUrl, Qt)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QCursor,
    QFont, QFontDatabase, QGradient, QIcon,
    QImage, QKeySequence, QLinearGradient, QPainter,
    QPalette, QPixmap, QRadialGradient, QTransform)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QFrame, QGridLayout,
    QHBoxLayout, QHeaderView, QSizePolicy, QSpacerItem,
    QTableWidgetItem, QVBoxLayout, QWidget)

from qfluentwidgets import (BodyLabel, CardWidget, HorizontalSeparator, IconWidget,
    LargeTitleLabel, LineEdit, PlainTextEdit, PrimaryPushButton,
    PushButton, SimpleCardWidget, SmoothScrollArea, SubtitleLabel,
    TableWidget, TransparentPushButton, VerticalSeparator)
import resource_rc

class Ui_Form(object):
    def setupUi(self, Form):
        if not Form.objectName():
            Form.setObjectName(u"Form")
        Form.resize(923, 738)
        self.verticalLayout_2 = QVBoxLayout(Form)
        self.verticalLayout_2.setObjectName(u"verticalLayout_2")
        self.SmoothScrollArea = SmoothScrollArea(Form)
        self.SmoothScrollArea.setObjectName(u"SmoothScrollArea")
        self.SmoothScrollArea.setStyleSheet(u"background-color: rgba(0, 0, 0, 0);")
        self.SmoothScrollArea.setFrameShape(QFrame.NoFrame)
        self.SmoothScrollArea.setWidgetResizable(True)
        self.scrollAreaWidgetContents = QWidget()
        self.scrollAreaWidgetContents.setObjectName(u"scrollAreaWidgetContents")
        self.scrollAreaWidgetContents.setGeometry(QRect(0, 0, 905, 720))
        self.scrollAreaWidgetContents.setStyleSheet(u"background-color: rgba(0, 0, 0, 0);")
        self.verticalLayout_5 = QVBoxLayout(self.scrollAreaWidgetContents)
        self.verticalLayout_5.setObjectName(u"verticalLayout_5")
        self.SimpleCardWidget = SimpleCardWidget(self.scrollAreaWidgetContents)
        self.SimpleCardWidget.setObjectName(u"SimpleCardWidget")
        self.horizontalLayout_3 = QHBoxLayout(self.SimpleCardWidget)
        self.horizontalLayout_3.setSpacing(6)
        self.horizontalLayout_3.setObjectName(u"horizontalLayout_3")
        self.horizontalLayout_3.setContentsMargins(9, 9, 9, 9)
        self.IconWidget = IconWidget(self.SimpleCardWidget)
        self.IconWidget.setObjectName(u"IconWidget")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.IconWidget.sizePolicy().hasHeightForWidth())
        self.IconWidget.setSizePolicy(sizePolicy)
        self.IconWidget.setMinimumSize(QSize(36, 36))
        self.IconWidget.setMaximumSize(QSize(84, 84))
        icon = QIcon()
        icon.addFile(u":/icons/images/icons/sync.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.IconWidget.setIcon(icon)

        self.horizontalLayout_3.addWidget(self.IconWidget)

        self.VerticalSeparator = VerticalSeparator(self.SimpleCardWidget)
        self.VerticalSeparator.setObjectName(u"VerticalSeparator")

        self.horizontalLayout_3.addWidget(self.VerticalSeparator)

        self.verticalLayout_14 = QVBoxLayout()
        self.verticalLayout_14.setObjectName(u"verticalLayout_14")
        self.LargeTitleLabel = LargeTitleLabel(self.SimpleCardWidget)
        self.LargeTitleLabel.setObjectName(u"LargeTitleLabel")
        sizePolicy1 = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        sizePolicy1.setHorizontalStretch(0)
        sizePolicy1.setVerticalStretch(0)
        sizePolicy1.setHeightForWidth(self.LargeTitleLabel.sizePolicy().hasHeightForWidth())
        self.LargeTitleLabel.setSizePolicy(sizePolicy1)

        self.verticalLayout_14.addWidget(self.LargeTitleLabel)

        self.BodyLabel_7 = BodyLabel(self.SimpleCardWidget)
        self.BodyLabel_7.setObjectName(u"BodyLabel_7")
        sizePolicy1.setHeightForWidth(self.BodyLabel_7.sizePolicy().hasHeightForWidth())
        self.BodyLabel_7.setSizePolicy(sizePolicy1)
        self.BodyLabel_7.setProperty(u"lightColor", QColor(97, 97, 97))

        self.verticalLayout_14.addWidget(self.BodyLabel_7)


        self.horizontalLayout_3.addLayout(self.verticalLayout_14)


        self.verticalLayout_5.addWidget(self.SimpleCardWidget)

        self.horizontalLayout_2 = QHBoxLayout()
        self.horizontalLayout_2.setObjectName(u"horizontalLayout_2")
        self.verticalLayout_3 = QVBoxLayout()
        self.verticalLayout_3.setObjectName(u"verticalLayout_3")
        self.CardWidget = CardWidget(self.scrollAreaWidgetContents)
        self.CardWidget.setObjectName(u"CardWidget")
        self.verticalLayout = QVBoxLayout(self.CardWidget)
        self.verticalLayout.setSpacing(16)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.verticalLayout.setContentsMargins(16, 16, 16, 16)
        self.SubtitleLabel = SubtitleLabel(self.CardWidget)
        self.SubtitleLabel.setObjectName(u"SubtitleLabel")
        sizePolicy1.setHeightForWidth(self.SubtitleLabel.sizePolicy().hasHeightForWidth())
        self.SubtitleLabel.setSizePolicy(sizePolicy1)

        self.verticalLayout.addWidget(self.SubtitleLabel)

        self.HorizontalSeparator = HorizontalSeparator(self.CardWidget)
        self.HorizontalSeparator.setObjectName(u"HorizontalSeparator")
        sizePolicy1.setHeightForWidth(self.HorizontalSeparator.sizePolicy().hasHeightForWidth())
        self.HorizontalSeparator.setSizePolicy(sizePolicy1)

        self.verticalLayout.addWidget(self.HorizontalSeparator)

        self.gridLayout = QGridLayout()
        self.gridLayout.setSpacing(16)
        self.gridLayout.setObjectName(u"gridLayout")
        self.gridLayout.setContentsMargins(0, 0, 0, 0)
        self.BodyLabel_2 = BodyLabel(self.CardWidget)
        self.BodyLabel_2.setObjectName(u"BodyLabel_2")

        self.gridLayout.addWidget(self.BodyLabel_2, 0, 0, 1, 1)

        self.LineEdit = LineEdit(self.CardWidget)
        self.LineEdit.setObjectName(u"LineEdit")
        sizePolicy1.setHeightForWidth(self.LineEdit.sizePolicy().hasHeightForWidth())
        self.LineEdit.setSizePolicy(sizePolicy1)
        self.LineEdit.setMaxLength(13)
        self.LineEdit.setCursorMoveStyle(Qt.LogicalMoveStyle)
        self.LineEdit.setClearButtonEnabled(True)

        self.gridLayout.addWidget(self.LineEdit, 0, 1, 1, 1)

        self.BodyLabel_3 = BodyLabel(self.CardWidget)
        self.BodyLabel_3.setObjectName(u"BodyLabel_3")
        self.BodyLabel_3.setWordWrap(True)
        self.BodyLabel_3.setProperty(u"lightColor", QColor(97, 97, 97))

        self.gridLayout.addWidget(self.BodyLabel_3, 1, 0, 1, 2)

        self.PushButton = PrimaryPushButton(self.CardWidget)
        self.PushButton.setObjectName(u"PushButton")

        self.gridLayout.addWidget(self.PushButton, 2, 0, 1, 2)


        self.verticalLayout.addLayout(self.gridLayout)

        self.PlainTextEdit = PlainTextEdit(self.CardWidget)
        self.PlainTextEdit.setObjectName(u"PlainTextEdit")
        sizePolicy2 = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        sizePolicy2.setHorizontalStretch(0)
        sizePolicy2.setVerticalStretch(0)
        sizePolicy2.setHeightForWidth(self.PlainTextEdit.sizePolicy().hasHeightForWidth())
        self.PlainTextEdit.setSizePolicy(sizePolicy2)
        self.PlainTextEdit.setReadOnly(True)
        self.PlainTextEdit.setCenterOnScroll(False)

        self.verticalLayout.addWidget(self.PlainTextEdit)

        self.verticalSpacer = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.verticalLayout.addItem(self.verticalSpacer)


        self.verticalLayout_3.addWidget(self.CardWidget)


        self.horizontalLayout_2.addLayout(self.verticalLayout_3)

        self.verticalLayout_4 = QVBoxLayout()
        self.verticalLayout_4.setObjectName(u"verticalLayout_4")
        self.horizontalLayout = QHBoxLayout()
        self.horizontalLayout.setObjectName(u"horizontalLayout")
        self.TransparentPushButton_4 = TransparentPushButton(self.scrollAreaWidgetContents)
        self.TransparentPushButton_4.setObjectName(u"TransparentPushButton_4")
        icon1 = QIcon()
        icon1.addFile(u":/icons/images/icons/delete.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.TransparentPushButton_4.setIcon(icon1)
        self.TransparentPushButton_4.setProperty(u"hasIcon", True)

        self.horizontalLayout.addWidget(self.TransparentPushButton_4)

        self.TransparentPushButton = TransparentPushButton(self.scrollAreaWidgetContents)
        self.TransparentPushButton.setObjectName(u"TransparentPushButton")
        icon2 = QIcon()
        icon2.addFile(u":/icons/images/icons/erase.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.TransparentPushButton.setIcon(icon2)
        self.TransparentPushButton.setProperty(u"hasIcon", True)

        self.horizontalLayout.addWidget(self.TransparentPushButton)

        self.TransparentPushButton_3 = TransparentPushButton(self.scrollAreaWidgetContents)
        self.TransparentPushButton_3.setObjectName(u"TransparentPushButton_3")
        self.TransparentPushButton_3.setIcon(icon)
        self.TransparentPushButton_3.setProperty(u"hasIcon", True)

        self.horizontalLayout.addWidget(self.TransparentPushButton_3)


        self.verticalLayout_4.addLayout(self.horizontalLayout)

        self.TableWidget_2 = TableWidget(self.scrollAreaWidgetContents)
        if (self.TableWidget_2.columnCount() < 8):
            self.TableWidget_2.setColumnCount(8)
        __qtablewidgetitem = QTableWidgetItem()
        self.TableWidget_2.setHorizontalHeaderItem(0, __qtablewidgetitem)
        __qtablewidgetitem1 = QTableWidgetItem()
        self.TableWidget_2.setHorizontalHeaderItem(1, __qtablewidgetitem1)
        __qtablewidgetitem2 = QTableWidgetItem()
        self.TableWidget_2.setHorizontalHeaderItem(2, __qtablewidgetitem2)
        __qtablewidgetitem3 = QTableWidgetItem()
        self.TableWidget_2.setHorizontalHeaderItem(3, __qtablewidgetitem3)
        __qtablewidgetitem4 = QTableWidgetItem()
        self.TableWidget_2.setHorizontalHeaderItem(4, __qtablewidgetitem4)
        __qtablewidgetitem5 = QTableWidgetItem()
        self.TableWidget_2.setHorizontalHeaderItem(5, __qtablewidgetitem5)
        __qtablewidgetitem6 = QTableWidgetItem()
        self.TableWidget_2.setHorizontalHeaderItem(6, __qtablewidgetitem6)
        __qtablewidgetitem7 = QTableWidgetItem()
        self.TableWidget_2.setHorizontalHeaderItem(7, __qtablewidgetitem7)
        if (self.TableWidget_2.rowCount() < 20):
            self.TableWidget_2.setRowCount(20)
        self.TableWidget_2.setObjectName(u"TableWidget_2")
        self.TableWidget_2.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.TableWidget_2.setShowGrid(False)
        self.TableWidget_2.setSortingEnabled(True)
        self.TableWidget_2.setRowCount(20)
        self.TableWidget_2.setColumnCount(8)
        self.TableWidget_2.setSelectRightClickedRow(False)
        self.TableWidget_2.horizontalHeader().setCascadingSectionResizes(False)
        self.TableWidget_2.horizontalHeader().setProperty(u"showSortIndicator", True)
        self.TableWidget_2.horizontalHeader().setStretchLastSection(True)

        self.verticalLayout_4.addWidget(self.TableWidget_2)


        self.horizontalLayout_2.addLayout(self.verticalLayout_4)


        self.verticalLayout_5.addLayout(self.horizontalLayout_2)

        self.SmoothScrollArea.setWidget(self.scrollAreaWidgetContents)

        self.verticalLayout_2.addWidget(self.SmoothScrollArea)

        QWidget.setTabOrder(self.LineEdit, self.PushButton)
        QWidget.setTabOrder(self.PushButton, self.PlainTextEdit)
        QWidget.setTabOrder(self.PlainTextEdit, self.TransparentPushButton_4)
        QWidget.setTabOrder(self.TransparentPushButton_4, self.TransparentPushButton)
        QWidget.setTabOrder(self.TransparentPushButton, self.TransparentPushButton_3)
        QWidget.setTabOrder(self.TransparentPushButton_3, self.TableWidget_2)
        QWidget.setTabOrder(self.TableWidget_2, self.SmoothScrollArea)

        self.retranslateUi(Form)

        QMetaObject.connectSlotsByName(Form)
    # setupUi

    def retranslateUi(self, Form):
        Form.setWindowTitle(QCoreApplication.translate("Form", u"Form", None))
        self.LargeTitleLabel.setText(QCoreApplication.translate("Form", u"\u9000\u8d27", None))
        self.BodyLabel_7.setText(QCoreApplication.translate("Form", u"\u626b\u63cf\u5df2\u51fa\u5e93\u5546\u54c1\u7684 EAN13 \u7801\u5e76\u9000\u56de\u5e93\u5b58\uff0c\u540c\u65f6\u751f\u6210\u9000\u8d27 Excel \u6587\u4ef6", None))
        self.SubtitleLabel.setText(QCoreApplication.translate("Form", u"\u9000\u8d27\u4fe1\u606f", None))
        self.BodyLabel_2.setText(QCoreApplication.translate("Form", u"EAN13", None))
#if QT_CONFIG(tooltip)
        self.LineEdit.setToolTip(QCoreApplication.translate("Form", u"\u60a8\u53ef\u4ee5\u76f4\u63a5\u5728\u6b64\u5904\u4f7f\u7528\u626b\u7801\u67aa\u6216\u8005\u4f7f\u7528\u56de\u8f66\u8fdb\u884c\u5feb\u6377\u8f93\u5165", None))
#endif // QT_CONFIG(tooltip)
        self.LineEdit.setInputMask("")
        self.LineEdit.setPlaceholderText(QCoreApplication.translate("Form", u"\u8f93\u5165EAN13\u7801", None))
        self.BodyLabel_3.setText(QCoreApplication.translate("Form", u"\u4ec5\u652f\u6301\u5df2\u51fa\u5e93\u5546\u54c1\uff0c\u540c\u4e00\u5546\u54c1\u8bf7\u52ff\u91cd\u590d\u6dfb\u52a0", None))
#if QT_CONFIG(tooltip)
        self.PushButton.setToolTip(QCoreApplication.translate("Form", u"\u70b9\u51fb\u6b64\u5904\u8fdb\u884c\u9000\u8d27,\u60a8\u4e5f\u53ef\u4ee5\u5728\u4e0a\u65b9\u56de\u8f66\u6216\u8005\u4f7f\u7528\u626b\u7801\u67aa", None))
#endif // QT_CONFIG(tooltip)
        self.PushButton.setText(QCoreApplication.translate("Form", u"\u786e\u8ba4\u9000\u8d27", None))
        self.PlainTextEdit.setPlainText("")
        self.PlainTextEdit.setPlaceholderText(QCoreApplication.translate("Form", u"\u60a8\u7684\u626b\u7801\u7ed3\u679c\u663e\u793a\u5728\u8fd9\u91cc(\u65e0\u8bba\u662f\u5426\u6210\u529f\u6dfb\u52a0\u90fd\u4f1a\u5728\u8fd9\u91cc\u663e\u793a\u503c)", None))
        self.TransparentPushButton_4.setText(QCoreApplication.translate("Form", u"\u5220\u9664\u5f53\u524d\u884c", None))
        self.TransparentPushButton.setText(QCoreApplication.translate("Form", u"\u6e05\u7a7a\u5168\u90e8", None))
#if QT_CONFIG(tooltip)
        self.TransparentPushButton_3.setToolTip(QCoreApplication.translate("Form", u"\u786e\u8ba4\u540e\u5c06\u9000\u8d27\u6570\u636e\u5199\u5165\u6570\u636e\u5e93\u5e76\u751f\u6210 Excel \u6587\u4ef6", None))
#endif // QT_CONFIG(tooltip)
        self.TransparentPushButton_3.setText(QCoreApplication.translate("Form", u"\u63d0\u4ea4\u9000\u8d27", None))
        ___qtablewidgetitem = self.TableWidget_2.horizontalHeaderItem(0)
        ___qtablewidgetitem.setText(QCoreApplication.translate("Form", u"\u540d\u79f0", None))
        ___qtablewidgetitem1 = self.TableWidget_2.horizontalHeaderItem(1)
        ___qtablewidgetitem1.setText(QCoreApplication.translate("Form", u"\u54c1\u724c", None))
        ___qtablewidgetitem2 = self.TableWidget_2.horizontalHeaderItem(2)
        ___qtablewidgetitem2.setText(QCoreApplication.translate("Form", u"\u4ef7\u683c", None))
        ___qtablewidgetitem3 = self.TableWidget_2.horizontalHeaderItem(3)
        ___qtablewidgetitem3.setText(QCoreApplication.translate("Form", u"\u5165\u5e93\u65f6\u95f4", None))
        ___qtablewidgetitem4 = self.TableWidget_2.horizontalHeaderItem(4)
        ___qtablewidgetitem4.setText(QCoreApplication.translate("Form", u"\u9000\u8d27\u6b21\u6570", None))
        ___qtablewidgetitem5 = self.TableWidget_2.horizontalHeaderItem(5)
        ___qtablewidgetitem5.setText(QCoreApplication.translate("Form", u"\u6279\u6b21\u53f7", None))
        ___qtablewidgetitem6 = self.TableWidget_2.horizontalHeaderItem(6)
        ___qtablewidgetitem6.setText(QCoreApplication.translate("Form", u"\u6ce2\u6b21\u53f7", None))
        ___qtablewidgetitem7 = self.TableWidget_2.horizontalHeaderItem(7)
        ___qtablewidgetitem7.setText(QCoreApplication.translate("Form", u"EAN13", None))
    # retranslateUi

