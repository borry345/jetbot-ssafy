# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'main_window.ui'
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
from PySide6.QtWidgets import (QApplication, QFrame, QGridLayout, QGroupBox,
    QHBoxLayout, QHeaderView, QLabel, QMainWindow,
    QPushButton, QSizePolicy, QSpacerItem, QTableView,
    QVBoxLayout, QWidget)

class Ui_MainWindow(object):
    def setupUi(self, MainWindow):
        if not MainWindow.objectName():
            MainWindow.setObjectName(u"MainWindow")
        MainWindow.resize(1280, 720)
        MainWindow.setMinimumSize(QSize(1024, 600))
        self.centralwidget = QWidget(MainWindow)
        self.centralwidget.setObjectName(u"centralwidget")
        self.rootLayout = QVBoxLayout(self.centralwidget)
        self.rootLayout.setSpacing(0)
        self.rootLayout.setObjectName(u"rootLayout")
        self.rootLayout.setContentsMargins(0, 0, 0, 0)
        self.topBar = QFrame(self.centralwidget)
        self.topBar.setObjectName(u"topBar")
        self.topBar.setMinimumSize(QSize(0, 48))
        self.topBar.setMaximumSize(QSize(16777215, 48))
        self.topBarLayout = QHBoxLayout(self.topBar)
        self.topBarLayout.setSpacing(8)
        self.topBarLayout.setObjectName(u"topBarLayout")
        self.topBarLayout.setContentsMargins(16, 0, 16, 0)
        self.lblTitle = QLabel(self.topBar)
        self.lblTitle.setObjectName(u"lblTitle")

        self.topBarLayout.addWidget(self.lblTitle)

        self.topBarSpacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.topBarLayout.addItem(self.topBarSpacer)

        self.lblLinkCaption = QLabel(self.topBar)
        self.lblLinkCaption.setObjectName(u"lblLinkCaption")

        self.topBarLayout.addWidget(self.lblLinkCaption)

        self.lblLinkState = QLabel(self.topBar)
        self.lblLinkState.setObjectName(u"lblLinkState")

        self.topBarLayout.addWidget(self.lblLinkState)

        self.stateGap = QSpacerItem(16, 20, QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Minimum)

        self.topBarLayout.addItem(self.stateGap)

        self.lblCloudCaption = QLabel(self.topBar)
        self.lblCloudCaption.setObjectName(u"lblCloudCaption")

        self.topBarLayout.addWidget(self.lblCloudCaption)

        self.lblCloudState = QLabel(self.topBar)
        self.lblCloudState.setObjectName(u"lblCloudState")

        self.topBarLayout.addWidget(self.lblCloudState)


        self.rootLayout.addWidget(self.topBar)

        self.body = QWidget(self.centralwidget)
        self.body.setObjectName(u"body")
        self.bodyLayout = QHBoxLayout(self.body)
        self.bodyLayout.setSpacing(12)
        self.bodyLayout.setObjectName(u"bodyLayout")
        self.bodyLayout.setContentsMargins(12, 12, 12, 12)
        self.controlPanel = QFrame(self.body)
        self.controlPanel.setObjectName(u"controlPanel")
        self.controlPanel.setMinimumSize(QSize(248, 0))
        self.controlPanel.setMaximumSize(QSize(248, 16777215))
        self.controlLayout = QVBoxLayout(self.controlPanel)
        self.controlLayout.setSpacing(12)
        self.controlLayout.setObjectName(u"controlLayout")
        self.controlLayout.setContentsMargins(0, 0, 0, 0)
        self.btnStart = QPushButton(self.controlPanel)
        self.btnStart.setObjectName(u"btnStart")
        self.btnStart.setMinimumSize(QSize(0, 52))
        self.btnStart.setFocusPolicy(Qt.NoFocus)

        self.controlLayout.addWidget(self.btnStart)

        self.grpDrive = QGroupBox(self.controlPanel)
        self.grpDrive.setObjectName(u"grpDrive")
        self.drivePadLayout = QGridLayout(self.grpDrive)
        self.drivePadLayout.setSpacing(6)
        self.drivePadLayout.setObjectName(u"drivePadLayout")
        self.btnUp = QPushButton(self.grpDrive)
        self.btnUp.setObjectName(u"btnUp")
        self.btnUp.setMinimumSize(QSize(64, 64))
        self.btnUp.setFocusPolicy(Qt.NoFocus)

        self.drivePadLayout.addWidget(self.btnUp, 0, 1, 1, 1)

        self.btnLeft = QPushButton(self.grpDrive)
        self.btnLeft.setObjectName(u"btnLeft")
        self.btnLeft.setMinimumSize(QSize(64, 64))
        self.btnLeft.setFocusPolicy(Qt.NoFocus)

        self.drivePadLayout.addWidget(self.btnLeft, 1, 0, 1, 1)

        self.btnRight = QPushButton(self.grpDrive)
        self.btnRight.setObjectName(u"btnRight")
        self.btnRight.setMinimumSize(QSize(64, 64))
        self.btnRight.setFocusPolicy(Qt.NoFocus)

        self.drivePadLayout.addWidget(self.btnRight, 1, 2, 1, 1)

        self.btnDown = QPushButton(self.grpDrive)
        self.btnDown.setObjectName(u"btnDown")
        self.btnDown.setMinimumSize(QSize(64, 64))
        self.btnDown.setFocusPolicy(Qt.NoFocus)

        self.drivePadLayout.addWidget(self.btnDown, 2, 1, 1, 1)


        self.controlLayout.addWidget(self.grpDrive)

        self.grpExtra = QGroupBox(self.controlPanel)
        self.grpExtra.setObjectName(u"grpExtra")
        self.extraCommandLayout = QGridLayout(self.grpExtra)
        self.extraCommandLayout.setSpacing(6)
        self.extraCommandLayout.setObjectName(u"extraCommandLayout")

        self.controlLayout.addWidget(self.grpExtra)

        self.controlSpacer = QSpacerItem(20, 40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.controlLayout.addItem(self.controlSpacer)


        self.bodyLayout.addWidget(self.controlPanel)

        self.commandPane = QFrame(self.body)
        self.commandPane.setObjectName(u"commandPane")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        sizePolicy.setHorizontalStretch(5)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.commandPane.sizePolicy().hasHeightForWidth())
        self.commandPane.setSizePolicy(sizePolicy)
        self.commandPaneLayout = QVBoxLayout(self.commandPane)
        self.commandPaneLayout.setSpacing(6)
        self.commandPaneLayout.setObjectName(u"commandPaneLayout")
        self.commandPaneLayout.setContentsMargins(0, 0, 0, 0)
        self.lblCommandTitle = QLabel(self.commandPane)
        self.lblCommandTitle.setObjectName(u"lblCommandTitle")

        self.commandPaneLayout.addWidget(self.lblCommandTitle)

        self.tblCommand = QTableView(self.commandPane)
        self.tblCommand.setObjectName(u"tblCommand")
        self.tblCommand.setFocusPolicy(Qt.NoFocus)

        self.commandPaneLayout.addWidget(self.tblCommand)


        self.bodyLayout.addWidget(self.commandPane)

        self.sensingPane = QFrame(self.body)
        self.sensingPane.setObjectName(u"sensingPane")
        sizePolicy1 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        sizePolicy1.setHorizontalStretch(6)
        sizePolicy1.setVerticalStretch(0)
        sizePolicy1.setHeightForWidth(self.sensingPane.sizePolicy().hasHeightForWidth())
        self.sensingPane.setSizePolicy(sizePolicy1)
        self.sensingPaneLayout = QVBoxLayout(self.sensingPane)
        self.sensingPaneLayout.setSpacing(6)
        self.sensingPaneLayout.setObjectName(u"sensingPaneLayout")
        self.sensingPaneLayout.setContentsMargins(0, 0, 0, 0)
        self.lblSensingTitle = QLabel(self.sensingPane)
        self.lblSensingTitle.setObjectName(u"lblSensingTitle")

        self.sensingPaneLayout.addWidget(self.lblSensingTitle)

        self.tblSensing = QTableView(self.sensingPane)
        self.tblSensing.setObjectName(u"tblSensing")
        self.tblSensing.setFocusPolicy(Qt.NoFocus)

        self.sensingPaneLayout.addWidget(self.tblSensing)


        self.bodyLayout.addWidget(self.sensingPane)


        self.rootLayout.addWidget(self.body)

        MainWindow.setCentralWidget(self.centralwidget)

        self.retranslateUi(MainWindow)

        QMetaObject.connectSlotsByName(MainWindow)
    # setupUi

    def retranslateUi(self, MainWindow):
        MainWindow.setWindowTitle(QCoreApplication.translate("MainWindow", u"AGV \uc6d0\uaca9 \uad00\uc81c", None))
        self.lblTitle.setText(QCoreApplication.translate("MainWindow", u"AGV \uc6d0\uaca9 \uad00\uc81c", None))
        self.lblLinkCaption.setText(QCoreApplication.translate("MainWindow", u"AGV", None))
        self.lblLinkState.setText(QCoreApplication.translate("MainWindow", u"\u25cf \uc5f0\uacb0 \uc548 \ub428", None))
        self.lblCloudCaption.setText(QCoreApplication.translate("MainWindow", u"Cloud", None))
        self.lblCloudState.setText(QCoreApplication.translate("MainWindow", u"\u25cf \uc5f0\uacb0 \uc548 \ub428", None))
        self.btnStart.setText(QCoreApplication.translate("MainWindow", u"\uc2dc\uc791", None))
        self.grpDrive.setTitle(QCoreApplication.translate("MainWindow", u"\uc8fc\ud589", None))
        self.btnUp.setText(QCoreApplication.translate("MainWindow", u"\u25b2\n"
"\uc804\uc9c4", None))
        self.btnLeft.setText(QCoreApplication.translate("MainWindow", u"\u25c0\n"
"\uc88c\ud68c\uc804", None))
        self.btnRight.setText(QCoreApplication.translate("MainWindow", u"\u25b6\n"
"\uc6b0\ud68c\uc804", None))
        self.btnDown.setText(QCoreApplication.translate("MainWindow", u"\u25bc\n"
"\ud6c4\uc9c4", None))
        self.grpExtra.setTitle(QCoreApplication.translate("MainWindow", u"\ucd94\uac00 \uae30\ub2a5", None))
        self.lblCommandTitle.setText(QCoreApplication.translate("MainWindow", u"Command Table", None))
        self.lblSensingTitle.setText(QCoreApplication.translate("MainWindow", u"Sensing Table", None))
    # retranslateUi

