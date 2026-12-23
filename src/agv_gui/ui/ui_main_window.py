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
    QHBoxLayout, QHeaderView, QLabel, QListWidget,
    QListWidgetItem, QMainWindow, QPushButton, QSizePolicy,
    QSpacerItem, QStackedWidget, QTableView, QVBoxLayout,
    QWidget)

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
        self.topBar.setMinimumSize(QSize(0, 56))
        self.topBar.setMaximumSize(QSize(16777215, 56))
        self.topBarLayout = QHBoxLayout(self.topBar)
        self.topBarLayout.setSpacing(8)
        self.topBarLayout.setObjectName(u"topBarLayout")
        self.topBarLayout.setContentsMargins(16, 0, 16, 0)
        self.lblTitle = QLabel(self.topBar)
        self.lblTitle.setObjectName(u"lblTitle")

        self.topBarLayout.addWidget(self.lblTitle)

        self.titleGap = QSpacerItem(8, 20, QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Minimum)

        self.topBarLayout.addItem(self.titleGap)

        self.btnStart = QPushButton(self.topBar)
        self.btnStart.setObjectName(u"btnStart")
        self.btnStart.setMinimumSize(QSize(96, 44))
        self.btnStart.setFocusPolicy(Qt.NoFocus)

        self.topBarLayout.addWidget(self.btnStart)

        self.btnStop = QPushButton(self.topBar)
        self.btnStop.setObjectName(u"btnStop")
        self.btnStop.setMinimumSize(QSize(150, 44))
        self.btnStop.setFocusPolicy(Qt.NoFocus)

        self.topBarLayout.addWidget(self.btnStop)

        self.topBarSpacer = QSpacerItem(0, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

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

        self.statusStrip = QFrame(self.centralwidget)
        self.statusStrip.setObjectName(u"statusStrip")
        self.statusStrip.setMinimumSize(QSize(0, 32))
        self.statusStrip.setMaximumSize(QSize(16777215, 32))
        self.statusStripLayout = QHBoxLayout(self.statusStrip)
        self.statusStripLayout.setSpacing(8)
        self.statusStripLayout.setObjectName(u"statusStripLayout")
        self.statusStripLayout.setContentsMargins(16, 0, 16, 0)
        self.lblModeCaption = QLabel(self.statusStrip)
        self.lblModeCaption.setObjectName(u"lblModeCaption")

        self.statusStripLayout.addWidget(self.lblModeCaption)

        self.lblMode = QLabel(self.statusStrip)
        self.lblMode.setObjectName(u"lblMode")
        self.lblMode.setTextFormat(Qt.PlainText)

        self.statusStripLayout.addWidget(self.lblMode)

        self.gapMode = QSpacerItem(14, 20, QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Minimum)

        self.statusStripLayout.addItem(self.gapMode)

        self.lblTaskCaption = QLabel(self.statusStrip)
        self.lblTaskCaption.setObjectName(u"lblTaskCaption")

        self.statusStripLayout.addWidget(self.lblTaskCaption)

        self.lblTask = QLabel(self.statusStrip)
        self.lblTask.setObjectName(u"lblTask")
        self.lblTask.setTextFormat(Qt.PlainText)

        self.statusStripLayout.addWidget(self.lblTask)

        self.gapTask = QSpacerItem(14, 20, QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Minimum)

        self.statusStripLayout.addItem(self.gapTask)

        self.lblCarryingCaption = QLabel(self.statusStrip)
        self.lblCarryingCaption.setObjectName(u"lblCarryingCaption")

        self.statusStripLayout.addWidget(self.lblCarryingCaption)

        self.lblCarrying = QLabel(self.statusStrip)
        self.lblCarrying.setObjectName(u"lblCarrying")
        self.lblCarrying.setTextFormat(Qt.PlainText)

        self.statusStripLayout.addWidget(self.lblCarrying)

        self.gapCarrying = QSpacerItem(14, 20, QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Minimum)

        self.statusStripLayout.addItem(self.gapCarrying)

        self.lblResultCaption = QLabel(self.statusStrip)
        self.lblResultCaption.setObjectName(u"lblResultCaption")

        self.statusStripLayout.addWidget(self.lblResultCaption)

        self.lblResult = QLabel(self.statusStrip)
        self.lblResult.setObjectName(u"lblResult")
        self.lblResult.setTextFormat(Qt.PlainText)
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        sizePolicy.setHorizontalStretch(1)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.lblResult.sizePolicy().hasHeightForWidth())
        self.lblResult.setSizePolicy(sizePolicy)

        self.statusStripLayout.addWidget(self.lblResult)


        self.rootLayout.addWidget(self.statusStrip)

        self.body = QWidget(self.centralwidget)
        self.body.setObjectName(u"body")
        self.bodyLayout = QVBoxLayout(self.body)
        self.bodyLayout.setSpacing(0)
        self.bodyLayout.setObjectName(u"bodyLayout")
        self.bodyLayout.setContentsMargins(0, 0, 0, 0)
        self.tabRowLayout = QHBoxLayout()
        self.tabRowLayout.setSpacing(8)
        self.tabRowLayout.setObjectName(u"tabRowLayout")
        self.tabRowLayout.setContentsMargins(12, 6, 12, 0)
        self.btnTabControl = QPushButton(self.body)
        self.btnTabControl.setObjectName(u"btnTabControl")
        self.btnTabControl.setMinimumSize(QSize(120, 38))
        self.btnTabControl.setFocusPolicy(Qt.NoFocus)
        self.btnTabControl.setCheckable(True)
        self.btnTabControl.setAutoExclusive(True)
        self.btnTabControl.setChecked(True)

        self.tabRowLayout.addWidget(self.btnTabControl)

        self.btnTabFlow = QPushButton(self.body)
        self.btnTabFlow.setObjectName(u"btnTabFlow")
        self.btnTabFlow.setMinimumSize(QSize(120, 38))
        self.btnTabFlow.setFocusPolicy(Qt.NoFocus)
        self.btnTabFlow.setCheckable(True)
        self.btnTabFlow.setAutoExclusive(True)

        self.tabRowLayout.addWidget(self.btnTabFlow)

        self.btnTabRecords = QPushButton(self.body)
        self.btnTabRecords.setObjectName(u"btnTabRecords")
        self.btnTabRecords.setMinimumSize(QSize(120, 38))
        self.btnTabRecords.setFocusPolicy(Qt.NoFocus)
        self.btnTabRecords.setCheckable(True)
        self.btnTabRecords.setAutoExclusive(True)

        self.tabRowLayout.addWidget(self.btnTabRecords)

        self.lblNotice = QLabel(self.body)
        self.lblNotice.setObjectName(u"lblNotice")

        self.tabRowLayout.addWidget(self.lblNotice)

        self.tabRowSpacer = QSpacerItem(0, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.tabRowLayout.addItem(self.tabRowSpacer)


        self.bodyLayout.addLayout(self.tabRowLayout)

        self.pagesLayout = QGridLayout()
        self.pagesLayout.setSpacing(0)
        self.pagesLayout.setObjectName(u"pagesLayout")
        self.pagesLayout.setContentsMargins(0, 0, 0, 0)
        self.pages = QStackedWidget(self.body)
        self.pages.setObjectName(u"pages")
        self.pageControl = QWidget()
        self.pageControl.setObjectName(u"pageControl")
        self.pageControlLayout = QHBoxLayout(self.pageControl)
        self.pageControlLayout.setSpacing(12)
        self.pageControlLayout.setObjectName(u"pageControlLayout")
        self.pageControlLayout.setContentsMargins(12, 8, 12, 8)
        self.drivePane = QWidget(self.pageControl)
        self.drivePane.setObjectName(u"drivePane")
        self.drivePane.setMinimumSize(QSize(256, 0))
        self.drivePane.setMaximumSize(QSize(300, 16777215))
        self.drivePaneLayout = QVBoxLayout(self.drivePane)
        self.drivePaneLayout.setSpacing(8)
        self.drivePaneLayout.setObjectName(u"drivePaneLayout")
        self.drivePaneLayout.setContentsMargins(0, 0, 0, 0)
        self.grpDrive = QGroupBox(self.drivePane)
        self.grpDrive.setObjectName(u"grpDrive")
        self.drivePadLayout = QGridLayout(self.grpDrive)
        self.drivePadLayout.setSpacing(6)
        self.drivePadLayout.setObjectName(u"drivePadLayout")
        self.drivePadLayout.setContentsMargins(0, 0, 0, 0)
        self.btnUp = QPushButton(self.grpDrive)
        self.btnUp.setObjectName(u"btnUp")
        sizePolicy1 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        sizePolicy1.setHorizontalStretch(0)
        sizePolicy1.setVerticalStretch(0)
        sizePolicy1.setHeightForWidth(self.btnUp.sizePolicy().hasHeightForWidth())
        self.btnUp.setSizePolicy(sizePolicy1)
        self.btnUp.setMinimumSize(QSize(64, 72))
        self.btnUp.setFocusPolicy(Qt.NoFocus)

        self.drivePadLayout.addWidget(self.btnUp, 0, 1, 1, 1)

        self.btnLeft = QPushButton(self.grpDrive)
        self.btnLeft.setObjectName(u"btnLeft")
        sizePolicy1.setHeightForWidth(self.btnLeft.sizePolicy().hasHeightForWidth())
        self.btnLeft.setSizePolicy(sizePolicy1)
        self.btnLeft.setMinimumSize(QSize(64, 72))
        self.btnLeft.setFocusPolicy(Qt.NoFocus)

        self.drivePadLayout.addWidget(self.btnLeft, 1, 0, 1, 1)

        self.btnRight = QPushButton(self.grpDrive)
        self.btnRight.setObjectName(u"btnRight")
        sizePolicy1.setHeightForWidth(self.btnRight.sizePolicy().hasHeightForWidth())
        self.btnRight.setSizePolicy(sizePolicy1)
        self.btnRight.setMinimumSize(QSize(64, 72))
        self.btnRight.setFocusPolicy(Qt.NoFocus)

        self.drivePadLayout.addWidget(self.btnRight, 1, 2, 1, 1)

        self.btnDown = QPushButton(self.grpDrive)
        self.btnDown.setObjectName(u"btnDown")
        sizePolicy1.setHeightForWidth(self.btnDown.sizePolicy().hasHeightForWidth())
        self.btnDown.setSizePolicy(sizePolicy1)
        self.btnDown.setMinimumSize(QSize(64, 72))
        self.btnDown.setFocusPolicy(Qt.NoFocus)

        self.drivePadLayout.addWidget(self.btnDown, 2, 1, 1, 1)


        self.drivePaneLayout.addWidget(self.grpDrive)

        self.lblDriveHint = QLabel(self.drivePane)
        self.lblDriveHint.setObjectName(u"lblDriveHint")
        self.lblDriveHint.setWordWrap(True)

        self.drivePaneLayout.addWidget(self.lblDriveHint)

        self.driveSpacer = QSpacerItem(20, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.drivePaneLayout.addItem(self.driveSpacer)


        self.pageControlLayout.addWidget(self.drivePane)

        self.taskPane = QWidget(self.pageControl)
        self.taskPane.setObjectName(u"taskPane")
        sizePolicy2 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        sizePolicy2.setHorizontalStretch(1)
        sizePolicy2.setVerticalStretch(0)
        sizePolicy2.setHeightForWidth(self.taskPane.sizePolicy().hasHeightForWidth())
        self.taskPane.setSizePolicy(sizePolicy2)
        self.taskPaneLayout = QVBoxLayout(self.taskPane)
        self.taskPaneLayout.setSpacing(8)
        self.taskPaneLayout.setObjectName(u"taskPaneLayout")
        self.taskPaneLayout.setContentsMargins(0, 0, 0, 0)
        self.grpGo = QGroupBox(self.taskPane)
        self.grpGo.setObjectName(u"grpGo")
        self.goLayout = QVBoxLayout(self.grpGo)
        self.goLayout.setSpacing(6)
        self.goLayout.setObjectName(u"goLayout")
        self.goLayout.setContentsMargins(0, 0, 0, 0)
        self.goColorLayout = QGridLayout()
        self.goColorLayout.setSpacing(6)
        self.goColorLayout.setObjectName(u"goColorLayout")
        self.goColorLayout.setContentsMargins(0, 0, 0, 0)

        self.goLayout.addLayout(self.goColorLayout)

        self.btnGo = QPushButton(self.grpGo)
        self.btnGo.setObjectName(u"btnGo")
        self.btnGo.setMinimumSize(QSize(0, 44))
        self.btnGo.setFocusPolicy(Qt.NoFocus)

        self.goLayout.addWidget(self.btnGo)


        self.taskPaneLayout.addWidget(self.grpGo)

        self.grpLoad = QGroupBox(self.taskPane)
        self.grpLoad.setObjectName(u"grpLoad")
        self.loadCommandLayout = QGridLayout(self.grpLoad)
        self.loadCommandLayout.setSpacing(6)
        self.loadCommandLayout.setObjectName(u"loadCommandLayout")
        self.loadCommandLayout.setContentsMargins(0, 0, 0, 0)

        self.taskPaneLayout.addWidget(self.grpLoad)

        self.grpAlign = QGroupBox(self.taskPane)
        self.grpAlign.setObjectName(u"grpAlign")
        self.alignCommandLayout = QGridLayout(self.grpAlign)
        self.alignCommandLayout.setSpacing(6)
        self.alignCommandLayout.setObjectName(u"alignCommandLayout")
        self.alignCommandLayout.setContentsMargins(0, 0, 0, 0)

        self.taskPaneLayout.addWidget(self.grpAlign)

        self.taskSpacer = QSpacerItem(20, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.taskPaneLayout.addItem(self.taskSpacer)


        self.pageControlLayout.addWidget(self.taskPane)

        self.armPane = QWidget(self.pageControl)
        self.armPane.setObjectName(u"armPane")
        sizePolicy2.setHeightForWidth(self.armPane.sizePolicy().hasHeightForWidth())
        self.armPane.setSizePolicy(sizePolicy2)
        self.armPaneLayout = QVBoxLayout(self.armPane)
        self.armPaneLayout.setSpacing(8)
        self.armPaneLayout.setObjectName(u"armPaneLayout")
        self.armPaneLayout.setContentsMargins(0, 0, 0, 0)
        self.grpArm = QGroupBox(self.armPane)
        self.grpArm.setObjectName(u"grpArm")
        self.armCommandLayout = QGridLayout(self.grpArm)
        self.armCommandLayout.setSpacing(6)
        self.armCommandLayout.setObjectName(u"armCommandLayout")
        self.armCommandLayout.setContentsMargins(0, 0, 0, 0)

        self.armPaneLayout.addWidget(self.grpArm)

        self.grpReference = QGroupBox(self.armPane)
        self.grpReference.setObjectName(u"grpReference")
        self.referenceCommandLayout = QGridLayout(self.grpReference)
        self.referenceCommandLayout.setSpacing(6)
        self.referenceCommandLayout.setObjectName(u"referenceCommandLayout")
        self.referenceCommandLayout.setContentsMargins(0, 0, 0, 0)

        self.armPaneLayout.addWidget(self.grpReference)

        self.grpExtra = QGroupBox(self.armPane)
        self.grpExtra.setObjectName(u"grpExtra")
        self.extraCommandLayout = QGridLayout(self.grpExtra)
        self.extraCommandLayout.setSpacing(6)
        self.extraCommandLayout.setObjectName(u"extraCommandLayout")
        self.extraCommandLayout.setContentsMargins(0, 0, 0, 0)

        self.armPaneLayout.addWidget(self.grpExtra)

        self.grpCamera = QGroupBox(self.armPane)
        self.grpCamera.setObjectName(u"grpCamera")
        sizePolicy3 = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        sizePolicy3.setHorizontalStretch(0)
        sizePolicy3.setVerticalStretch(1)
        sizePolicy3.setHeightForWidth(self.grpCamera.sizePolicy().hasHeightForWidth())
        self.grpCamera.setSizePolicy(sizePolicy3)
        self.cameraLayout = QHBoxLayout(self.grpCamera)
        self.cameraLayout.setSpacing(8)
        self.cameraLayout.setObjectName(u"cameraLayout")
        self.cameraLayout.setContentsMargins(0, 0, 0, 0)
        self.btnStream = QPushButton(self.grpCamera)
        self.btnStream.setObjectName(u"btnStream")
        self.btnStream.setMinimumSize(QSize(92, 44))
        self.btnStream.setFocusPolicy(Qt.NoFocus)

        self.cameraLayout.addWidget(self.btnStream, 0, Qt.AlignTop)


        self.armPaneLayout.addWidget(self.grpCamera)


        self.pageControlLayout.addWidget(self.armPane)

        self.pages.addWidget(self.pageControl)
        self.pageFlow = QWidget()
        self.pageFlow.setObjectName(u"pageFlow")
        self.pageFlowLayout = QHBoxLayout(self.pageFlow)
        self.pageFlowLayout.setSpacing(12)
        self.pageFlowLayout.setObjectName(u"pageFlowLayout")
        self.pageFlowLayout.setContentsMargins(12, 8, 12, 8)
        self.flowEditPane = QWidget(self.pageFlow)
        self.flowEditPane.setObjectName(u"flowEditPane")
        sizePolicy4 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        sizePolicy4.setHorizontalStretch(2)
        sizePolicy4.setVerticalStretch(0)
        sizePolicy4.setHeightForWidth(self.flowEditPane.sizePolicy().hasHeightForWidth())
        self.flowEditPane.setSizePolicy(sizePolicy4)
        self.flowEditPaneLayout = QVBoxLayout(self.flowEditPane)
        self.flowEditPaneLayout.setSpacing(8)
        self.flowEditPaneLayout.setObjectName(u"flowEditPaneLayout")
        self.flowEditPaneLayout.setContentsMargins(0, 0, 0, 0)
        self.grpFlowColor = QGroupBox(self.flowEditPane)
        self.grpFlowColor.setObjectName(u"grpFlowColor")
        self.flowColorLayout = QGridLayout(self.grpFlowColor)
        self.flowColorLayout.setSpacing(6)
        self.flowColorLayout.setObjectName(u"flowColorLayout")
        self.flowColorLayout.setContentsMargins(0, 0, 0, 0)

        self.flowEditPaneLayout.addWidget(self.grpFlowColor)

        self.grpFlowAdd = QGroupBox(self.flowEditPane)
        self.grpFlowAdd.setObjectName(u"grpFlowAdd")
        self.flowAddLayout = QGridLayout(self.grpFlowAdd)
        self.flowAddLayout.setSpacing(6)
        self.flowAddLayout.setObjectName(u"flowAddLayout")
        self.flowAddLayout.setContentsMargins(0, 0, 0, 0)
        self.btnAddGo = QPushButton(self.grpFlowAdd)
        self.btnAddGo.setObjectName(u"btnAddGo")
        self.btnAddGo.setMinimumSize(QSize(0, 44))
        self.btnAddGo.setFocusPolicy(Qt.NoFocus)

        self.flowAddLayout.addWidget(self.btnAddGo, 0, 0, 1, 1)

        self.btnAddAlign = QPushButton(self.grpFlowAdd)
        self.btnAddAlign.setObjectName(u"btnAddAlign")
        self.btnAddAlign.setMinimumSize(QSize(0, 44))
        self.btnAddAlign.setFocusPolicy(Qt.NoFocus)

        self.flowAddLayout.addWidget(self.btnAddAlign, 0, 1, 1, 1)

        self.btnAddPickup = QPushButton(self.grpFlowAdd)
        self.btnAddPickup.setObjectName(u"btnAddPickup")
        self.btnAddPickup.setMinimumSize(QSize(0, 44))
        self.btnAddPickup.setFocusPolicy(Qt.NoFocus)

        self.flowAddLayout.addWidget(self.btnAddPickup, 1, 0, 1, 1)

        self.btnAddRelease = QPushButton(self.grpFlowAdd)
        self.btnAddRelease.setObjectName(u"btnAddRelease")
        self.btnAddRelease.setMinimumSize(QSize(0, 44))
        self.btnAddRelease.setFocusPolicy(Qt.NoFocus)

        self.flowAddLayout.addWidget(self.btnAddRelease, 1, 1, 1, 1)


        self.flowEditPaneLayout.addWidget(self.grpFlowAdd)

        self.grpFlowEdit = QGroupBox(self.flowEditPane)
        self.grpFlowEdit.setObjectName(u"grpFlowEdit")
        self.flowEditLayout = QGridLayout(self.grpFlowEdit)
        self.flowEditLayout.setSpacing(6)
        self.flowEditLayout.setObjectName(u"flowEditLayout")
        self.flowEditLayout.setContentsMargins(0, 0, 0, 0)
        self.btnStepUp = QPushButton(self.grpFlowEdit)
        self.btnStepUp.setObjectName(u"btnStepUp")
        self.btnStepUp.setMinimumSize(QSize(0, 44))
        self.btnStepUp.setFocusPolicy(Qt.NoFocus)

        self.flowEditLayout.addWidget(self.btnStepUp, 0, 0, 1, 1)

        self.btnStepDown = QPushButton(self.grpFlowEdit)
        self.btnStepDown.setObjectName(u"btnStepDown")
        self.btnStepDown.setMinimumSize(QSize(0, 44))
        self.btnStepDown.setFocusPolicy(Qt.NoFocus)

        self.flowEditLayout.addWidget(self.btnStepDown, 0, 1, 1, 1)

        self.btnStepRecolor = QPushButton(self.grpFlowEdit)
        self.btnStepRecolor.setObjectName(u"btnStepRecolor")
        self.btnStepRecolor.setMinimumSize(QSize(0, 44))
        self.btnStepRecolor.setFocusPolicy(Qt.NoFocus)

        self.flowEditLayout.addWidget(self.btnStepRecolor, 0, 2, 1, 1)

        self.btnStepRemove = QPushButton(self.grpFlowEdit)
        self.btnStepRemove.setObjectName(u"btnStepRemove")
        self.btnStepRemove.setMinimumSize(QSize(0, 44))
        self.btnStepRemove.setFocusPolicy(Qt.NoFocus)

        self.flowEditLayout.addWidget(self.btnStepRemove, 1, 0, 1, 1)

        self.btnStepClear = QPushButton(self.grpFlowEdit)
        self.btnStepClear.setObjectName(u"btnStepClear")
        self.btnStepClear.setMinimumSize(QSize(0, 44))
        self.btnStepClear.setFocusPolicy(Qt.NoFocus)

        self.flowEditLayout.addWidget(self.btnStepClear, 1, 1, 1, 1)

        self.btnStepExample = QPushButton(self.grpFlowEdit)
        self.btnStepExample.setObjectName(u"btnStepExample")
        self.btnStepExample.setMinimumSize(QSize(0, 44))
        self.btnStepExample.setFocusPolicy(Qt.NoFocus)

        self.flowEditLayout.addWidget(self.btnStepExample, 1, 2, 1, 1)


        self.flowEditPaneLayout.addWidget(self.grpFlowEdit)

        self.flowSpacer = QSpacerItem(20, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.flowEditPaneLayout.addItem(self.flowSpacer)


        self.pageFlowLayout.addWidget(self.flowEditPane)

        self.flowListPane = QWidget(self.pageFlow)
        self.flowListPane.setObjectName(u"flowListPane")
        sizePolicy5 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        sizePolicy5.setHorizontalStretch(3)
        sizePolicy5.setVerticalStretch(0)
        sizePolicy5.setHeightForWidth(self.flowListPane.sizePolicy().hasHeightForWidth())
        self.flowListPane.setSizePolicy(sizePolicy5)
        self.flowListPaneLayout = QVBoxLayout(self.flowListPane)
        self.flowListPaneLayout.setSpacing(8)
        self.flowListPaneLayout.setObjectName(u"flowListPaneLayout")
        self.flowListPaneLayout.setContentsMargins(0, 0, 0, 0)
        self.flowHeaderLayout = QHBoxLayout()
        self.flowHeaderLayout.setSpacing(8)
        self.flowHeaderLayout.setObjectName(u"flowHeaderLayout")
        self.flowHeaderLayout.setContentsMargins(0, 0, 0, 0)
        self.lblFlowTitle = QLabel(self.flowListPane)
        self.lblFlowTitle.setObjectName(u"lblFlowTitle")

        self.flowHeaderLayout.addWidget(self.lblFlowTitle)

        self.flowHeaderSpacer = QSpacerItem(0, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.flowHeaderLayout.addItem(self.flowHeaderSpacer)

        self.lblFlowCount = QLabel(self.flowListPane)
        self.lblFlowCount.setObjectName(u"lblFlowCount")

        self.flowHeaderLayout.addWidget(self.lblFlowCount)


        self.flowListPaneLayout.addLayout(self.flowHeaderLayout)

        self.lstSteps = QListWidget(self.flowListPane)
        self.lstSteps.setObjectName(u"lstSteps")
        self.lstSteps.setFocusPolicy(Qt.NoFocus)
        self.lstSteps.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self.flowListPaneLayout.addWidget(self.lstSteps)

        self.lblFlowHint = QLabel(self.flowListPane)
        self.lblFlowHint.setObjectName(u"lblFlowHint")
        self.lblFlowHint.setWordWrap(True)

        self.flowListPaneLayout.addWidget(self.lblFlowHint)

        self.btnRunFlow = QPushButton(self.flowListPane)
        self.btnRunFlow.setObjectName(u"btnRunFlow")
        self.btnRunFlow.setMinimumSize(QSize(0, 48))
        self.btnRunFlow.setFocusPolicy(Qt.NoFocus)

        self.flowListPaneLayout.addWidget(self.btnRunFlow)


        self.pageFlowLayout.addWidget(self.flowListPane)

        self.pages.addWidget(self.pageFlow)
        self.pageRecords = QWidget()
        self.pageRecords.setObjectName(u"pageRecords")
        self.pageRecordsLayout = QHBoxLayout(self.pageRecords)
        self.pageRecordsLayout.setSpacing(12)
        self.pageRecordsLayout.setObjectName(u"pageRecordsLayout")
        self.pageRecordsLayout.setContentsMargins(12, 8, 12, 8)
        self.commandPane = QFrame(self.pageRecords)
        self.commandPane.setObjectName(u"commandPane")
        sizePolicy6 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        sizePolicy6.setHorizontalStretch(5)
        sizePolicy6.setVerticalStretch(0)
        sizePolicy6.setHeightForWidth(self.commandPane.sizePolicy().hasHeightForWidth())
        self.commandPane.setSizePolicy(sizePolicy6)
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


        self.pageRecordsLayout.addWidget(self.commandPane)

        self.sensingPane = QFrame(self.pageRecords)
        self.sensingPane.setObjectName(u"sensingPane")
        sizePolicy7 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        sizePolicy7.setHorizontalStretch(6)
        sizePolicy7.setVerticalStretch(0)
        sizePolicy7.setHeightForWidth(self.sensingPane.sizePolicy().hasHeightForWidth())
        self.sensingPane.setSizePolicy(sizePolicy7)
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


        self.pageRecordsLayout.addWidget(self.sensingPane)

        self.pages.addWidget(self.pageRecords)

        self.pagesLayout.addWidget(self.pages, 0, 0, 1, 1)

        self.promptOverlay = QFrame(self.body)
        self.promptOverlay.setObjectName(u"promptOverlay")
        self.promptOverlayLayout = QGridLayout(self.promptOverlay)
        self.promptOverlayLayout.setSpacing(0)
        self.promptOverlayLayout.setObjectName(u"promptOverlayLayout")
        self.promptOverlayLayout.setContentsMargins(0, 0, 0, 0)
        self.promptCard = QFrame(self.promptOverlay)
        self.promptCard.setObjectName(u"promptCard")
        self.promptCard.setMinimumSize(QSize(520, 0))
        self.promptCard.setMaximumSize(QSize(520, 16777215))
        self.promptCardLayout = QVBoxLayout(self.promptCard)
        self.promptCardLayout.setSpacing(12)
        self.promptCardLayout.setObjectName(u"promptCardLayout")
        self.promptCardLayout.setContentsMargins(20, 16, 20, 20)
        self.promptHeaderLayout = QHBoxLayout()
        self.promptHeaderLayout.setSpacing(8)
        self.promptHeaderLayout.setObjectName(u"promptHeaderLayout")
        self.promptHeaderLayout.setContentsMargins(0, 0, 0, 0)
        self.lblPromptTitle = QLabel(self.promptCard)
        self.lblPromptTitle.setObjectName(u"lblPromptTitle")

        self.promptHeaderLayout.addWidget(self.lblPromptTitle)

        self.promptHeaderSpacer = QSpacerItem(0, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.promptHeaderLayout.addItem(self.promptHeaderSpacer)

        self.lblPromptLeft = QLabel(self.promptCard)
        self.lblPromptLeft.setObjectName(u"lblPromptLeft")

        self.promptHeaderLayout.addWidget(self.lblPromptLeft)


        self.promptCardLayout.addLayout(self.promptHeaderLayout)

        self.lblPromptText = QLabel(self.promptCard)
        self.lblPromptText.setObjectName(u"lblPromptText")
        self.lblPromptText.setTextFormat(Qt.PlainText)
        self.lblPromptText.setWordWrap(True)

        self.promptCardLayout.addWidget(self.lblPromptText)

        self.lblPromptHint = QLabel(self.promptCard)
        self.lblPromptHint.setObjectName(u"lblPromptHint")
        self.lblPromptHint.setWordWrap(True)

        self.promptCardLayout.addWidget(self.lblPromptHint)

        self.promptChoiceLayout = QGridLayout()
        self.promptChoiceLayout.setSpacing(6)
        self.promptChoiceLayout.setObjectName(u"promptChoiceLayout")
        self.promptChoiceLayout.setContentsMargins(0, 0, 0, 0)

        self.promptCardLayout.addLayout(self.promptChoiceLayout)


        self.promptOverlayLayout.addWidget(self.promptCard, 0, 0, 1, 1, Qt.AlignCenter)


        self.pagesLayout.addWidget(self.promptOverlay, 0, 0, 1, 1)


        self.bodyLayout.addLayout(self.pagesLayout)


        self.rootLayout.addWidget(self.body)

        MainWindow.setCentralWidget(self.centralwidget)

        self.retranslateUi(MainWindow)

        self.pages.setCurrentIndex(0)


        QMetaObject.connectSlotsByName(MainWindow)
    # setupUi

    def retranslateUi(self, MainWindow):
        MainWindow.setWindowTitle(QCoreApplication.translate("MainWindow", u"AGV \uc6d0\uaca9 \uad00\uc81c", None))
        self.lblTitle.setText(QCoreApplication.translate("MainWindow", u"AGV \uc6d0\uaca9 \uad00\uc81c", None))
        self.btnStart.setText(QCoreApplication.translate("MainWindow", u"\uc2dc\uc791", None))
        self.btnStop.setText(QCoreApplication.translate("MainWindow", u"\uc815\uc9c0", None))
        self.lblLinkCaption.setText(QCoreApplication.translate("MainWindow", u"AGV", None))
        self.lblLinkState.setText(QCoreApplication.translate("MainWindow", u"\u25cf \uc5f0\uacb0 \uc548 \ub428", None))
        self.lblCloudCaption.setText(QCoreApplication.translate("MainWindow", u"Cloud", None))
        self.lblCloudState.setText(QCoreApplication.translate("MainWindow", u"\u25cf \uc5f0\uacb0 \uc548 \ub428", None))
        self.lblModeCaption.setText(QCoreApplication.translate("MainWindow", u"\ubaa8\ub4dc", None))
        self.lblMode.setText(QCoreApplication.translate("MainWindow", u"-", None))
        self.lblTaskCaption.setText(QCoreApplication.translate("MainWindow", u"\uc791\uc5c5", None))
        self.lblTask.setText(QCoreApplication.translate("MainWindow", u"-", None))
        self.lblCarryingCaption.setText(QCoreApplication.translate("MainWindow", u"\uc801\uc7ac", None))
        self.lblCarrying.setText(QCoreApplication.translate("MainWindow", u"-", None))
        self.lblResultCaption.setText(QCoreApplication.translate("MainWindow", u"\uacb0\uacfc", None))
        self.lblResult.setText(QCoreApplication.translate("MainWindow", u"-", None))
        self.btnTabControl.setText(QCoreApplication.translate("MainWindow", u"\uc870\uc885", None))
        self.btnTabFlow.setText(QCoreApplication.translate("MainWindow", u"\uc790\uc728\uc8fc\ud589", None))
        self.btnTabRecords.setText(QCoreApplication.translate("MainWindow", u"\uae30\ub85d", None))
        self.lblNotice.setText("")
        self.grpDrive.setTitle(QCoreApplication.translate("MainWindow", u"\uc8fc\ud589", None))
        self.btnUp.setText(QCoreApplication.translate("MainWindow", u"\u25b2\n"
"\uc804\uc9c4", None))
        self.btnLeft.setText(QCoreApplication.translate("MainWindow", u"\u25c0\n"
"\uc88c\ud68c\uc804", None))
        self.btnRight.setText(QCoreApplication.translate("MainWindow", u"\u25b6\n"
"\uc6b0\ud68c\uc804", None))
        self.btnDown.setText(QCoreApplication.translate("MainWindow", u"\u25bc\n"
"\ud6c4\uc9c4", None))
        self.lblDriveHint.setText(QCoreApplication.translate("MainWindow", u"\ub204\ub974\ub294 \ub3d9\uc548 \uc6c0\uc9c1\uc774\uace0, \ub5bc\uba74 \uba48\ucda5\ub2c8\ub2e4. \ud0a4\ubcf4\ub4dc \ubc29\ud5a5\ud0a4\ub3c4 \uac19\uc2b5\ub2c8\ub2e4.", None))
        self.grpGo.setTitle(QCoreApplication.translate("MainWindow", u"\uc774\ub3d9", None))
        self.btnGo.setText(QCoreApplication.translate("MainWindow", u"\uc774\ub3d9", None))
        self.grpLoad.setTitle(QCoreApplication.translate("MainWindow", u"\uc9d0", None))
        self.grpAlign.setTitle(QCoreApplication.translate("MainWindow", u"\uc815\ub82c", None))
        self.grpArm.setTitle(QCoreApplication.translate("MainWindow", u"\ud314", None))
        self.grpReference.setTitle(QCoreApplication.translate("MainWindow", u"\uae30\uc900", None))
        self.grpExtra.setTitle(QCoreApplication.translate("MainWindow", u"\ucd94\uac00 \uae30\ub2a5", None))
        self.grpCamera.setTitle(QCoreApplication.translate("MainWindow", u"\uc601\uc0c1", None))
        self.btnStream.setText(QCoreApplication.translate("MainWindow", u"\uc601\uc0c1 \ucf1c\uae30", None))
        self.grpFlowColor.setTitle(QCoreApplication.translate("MainWindow", u"\uc774\ub3d9 \ubaa9\uc801\uc9c0", None))
        self.grpFlowAdd.setTitle(QCoreApplication.translate("MainWindow", u"\ub2e8\uacc4 \ucd94\uac00", None))
        self.btnAddGo.setText(QCoreApplication.translate("MainWindow", u"+ \uc774\ub3d9\ud558\uae30", None))
        self.btnAddAlign.setText(QCoreApplication.translate("MainWindow", u"+ \uc9c0\uc6b0\uac1c \ucc3e\uae30", None))
        self.btnAddPickup.setText(QCoreApplication.translate("MainWindow", u"+ \uc9c0\uc6b0\uac1c \uc9d1\uae30", None))
        self.btnAddRelease.setText(QCoreApplication.translate("MainWindow", u"+ \uc9c0\uc6b0\uac1c \ub193\uae30", None))
        self.grpFlowEdit.setTitle(QCoreApplication.translate("MainWindow", u"\uc120\ud0dd\ud55c \uc904", None))
        self.btnStepUp.setText(QCoreApplication.translate("MainWindow", u"\uc704\ub85c", None))
        self.btnStepDown.setText(QCoreApplication.translate("MainWindow", u"\uc544\ub798\ub85c", None))
        self.btnStepRecolor.setText(QCoreApplication.translate("MainWindow", u"\ubaa9\uc801\uc9c0 \ubcc0\uacbd", None))
        self.btnStepRemove.setText(QCoreApplication.translate("MainWindow", u"\uc0ad\uc81c", None))
        self.btnStepClear.setText(QCoreApplication.translate("MainWindow", u"\ube44\uc6b0\uae30", None))
        self.btnStepExample.setText(QCoreApplication.translate("MainWindow", u"\uc608\uc2dc \ubcf5\uc6d0", None))
        self.lblFlowTitle.setText(QCoreApplication.translate("MainWindow", u"\uc2e4\ud589 \uc21c\uc11c", None))
        self.lblFlowCount.setText("")
        self.lblFlowHint.setText(QCoreApplication.translate("MainWindow", u"\ucd94\uac00\ud55c \ub2e8\uacc4\ub294 \uc120\ud0dd\ud55c \uc904 \ubc14\ub85c \uc544\ub798\uc5d0 \ub4e4\uc5b4\uac11\ub2c8\ub2e4. \ucc3e\uae30\ub294 \uc815\ub82c\uae4c\uc9c0 \uc2e4\ud589\ud569\ub2c8\ub2e4. \uc2e4\ud589\ud558\uba74 \ubaa9\ub85d \uc804\uccb4\ub97c \ud55c \ubc88\uc5d0 \ubcf4\ub0b4\uba70, \uba48\ucd94\ub824\uba74 \uc704\uc758 \uc815\uc9c0\ub97c \ub204\ub974\uc138\uc694.", None))
        self.btnRunFlow.setText(QCoreApplication.translate("MainWindow", u"\uc21c\uc11c\ub300\ub85c \uc2e4\ud589", None))
        self.lblCommandTitle.setText(QCoreApplication.translate("MainWindow", u"Command Table", None))
        self.lblSensingTitle.setText(QCoreApplication.translate("MainWindow", u"Sensing Table", None))
        self.lblPromptTitle.setText(QCoreApplication.translate("MainWindow", u"AGV \ud655\uc778 \uc694\uccad", None))
        self.lblPromptLeft.setText("")
        self.lblPromptText.setText("")
        self.lblPromptHint.setText(QCoreApplication.translate("MainWindow", u"\uc2dc\uac04 \uc548\uc5d0 \ub2f5\ud558\uc9c0 \uc54a\uc73c\uba74 AGV\uac00 \uc791\uc5c5\uc744 \ucde8\uc18c\ud569\ub2c8\ub2e4.", None))
    # retranslateUi

