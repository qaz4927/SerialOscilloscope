import sys
import logging
import numpy as np
import pyqtgraph as pg
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                               QHBoxLayout, QPushButton, QLabel, QComboBox,
                               QCheckBox, QDoubleSpinBox, QGroupBox, QGridLayout,
                               QToolButton, QMenu, QCompleter)
from PySide6.QtCore import Qt, QTimer, QMutex, QMutexLocker, QEvent, QPoint
from PySide6.QtGui import QColor, QFont, QAction, QSurfaceFormat
import queue

# 导入核心模块
from core.serial_reader import SerialReader
from core.mock_generator import MockDataGenerator
from core.attitude_cube import AttitudeCubeWindow
from core.attitude_horizon import AttitudeHorizonWindow

class ChannelControlWidget(QWidget):
    """
    单个通道的控制面板
    """
    def __init__(self, channel_id, color, parent=None):
        super().__init__(parent)
        self.channel_id = channel_id
        self.color = color
        self.is_active = True
        self.latest_value = 0.0
        
        self.init_ui()
        
    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        
        # 颜色块/按钮
        self.btn_toggle = QPushButton(f"CH {self.channel_id}")
        self.btn_toggle.setCheckable(True)
        self.btn_toggle.setChecked(True)
        self.btn_toggle.setFixedSize(60, 30)
        self.update_button_style()
        self.btn_toggle.clicked.connect(self.toggle_channel)
        
        # 数值显示
        self.lbl_value = QLabel("0.000")
        self.lbl_value.setMinimumWidth(80)
        self.lbl_value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        font = QFont("Consolas", 12, QFont.Bold)
        self.lbl_value.setFont(font)
        self.update_label_style()
        
        layout.addWidget(self.btn_toggle)
        layout.addWidget(self.lbl_value)
        
    def update_button_style(self):
        if self.is_active:
            self.btn_toggle.setStyleSheet(f"background-color: {self.color.name()}; color: black; font-weight: bold; border-radius: 5px;")
        else:
            self.btn_toggle.setStyleSheet("background-color: #555555; color: #aaaaaa; font-weight: bold; border-radius: 5px;")
            
    def update_label_style(self):
        if self.is_active:
            self.lbl_value.setStyleSheet(f"color: {self.color.name()};")
        else:
            self.lbl_value.setStyleSheet("color: #555555;")
            
    def toggle_channel(self):
        self.is_active = self.btn_toggle.isChecked()
        self.update_button_style()
        self.update_label_style()
        # 触发父窗口的更新逻辑 (通过信号或直接调用)
        
    def update_value(self, value):
        if self.is_active:
            self.latest_value = value
            self.lbl_value.setText(f"{value:.3f}")

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("串口示波器 (Serial Oscilloscope)")
        self.resize(1200, 800)
        
        # 核心数据结构
        self.num_channels = 10
        self.max_points = 200000  # 缓冲区大小，根据采样率和显示时间调整
        self.x_data = np.zeros(self.max_points)
        self.y_data = np.zeros((self.num_channels, self.max_points))
        self.data_index = 0
        self.data_queue = queue.Queue()
        self.data_mutex = QMutex()  # 用于保护数组的读写操作
        # 自动 Y 轴包络（自动模式下只增不减，清屏后重置）
        self.auto_y_min = None
        self.auto_y_max = None
        self.auto_y_padding = 0.02
        
        # 扩展功能窗口引用
        self.cube_window = None
        self.horizon_window = None
        
        # 颜色分配 (高对比度)
        self.colors = [
            QColor(255, 0, 0),    # 红
            QColor(0, 255, 0),    # 绿
            QColor(0, 150, 255),  # 蓝
            QColor(255, 255, 0),  # 黄
            QColor(255, 0, 255),  # 品红
            QColor(0, 255, 255),  # 青
            QColor(255, 128, 0),  # 橙
            QColor(128, 0, 255),  # 紫
            QColor(255, 128, 128),# 粉
            QColor(128, 255, 128) # 浅绿
        ]
        
        # 主窗口日志 - 在 init_ui 之前创建，因为 init_ui 中会使用
        self.logger_main = logging.getLogger("MainWindow")
        
        self.init_ui()
        self.init_plot()
        
        self.logger_main.info("主窗口初始化完成")
        
        # 数据源
        self.data_source = MockDataGenerator(update_rate_hz=1000) # 模拟 1kHz
        self.data_source.data_received.connect(self.on_data_received)
        
        # 串口读取器（点击连接按钮时创建）
        self.serial_reader = None

        # 串口连接状态与自动重连控制
        self.manual_disconnect = False
        self.auto_reconnect_enabled = True
        self.reconnect_interval_ms = 2000
        self.reconnect_timer = QTimer(self)
        self.reconnect_timer.setSingleShot(True)
        self.reconnect_timer.timeout.connect(self._attempt_reconnect)
        self.last_serial_config = None
        
        # 定时器用于刷新 UI
        self.update_timer = QTimer()
        self.update_timer.timeout.connect(self.update_plot)
        self.update_timer.start(30) # ~33fps 刷新率
        
    def init_ui(self):
        # 主布局
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        
        # 左侧：绘图区和底部设置
        left_layout = QVBoxLayout()
        
        # 绘图区 (PyQtGraph)
        pg.setConfigOption('background', 'k') # 黑色背景
        pg.setConfigOption('foreground', 'd') # 灰色前景
        self.plot_widget = pg.PlotWidget()
        left_layout.addWidget(self.plot_widget, stretch=1)
        
        # 底部设置区 (图表设置)
        settings_group = QGroupBox("图表设置 (Chart Settings)")
        settings_layout = QHBoxLayout(settings_group)
        
        # 模拟数据开关
        self.cb_mock = QCheckBox("使用模拟数据")
        self.cb_mock.setChecked(False)
        self.cb_mock.stateChanged.connect(self.toggle_mock_data)
        settings_layout.addWidget(self.cb_mock)
        
        # 暂停跟随按钮
        self.btn_pause = QPushButton("暂停跟随 (Pause Follow)")
        self.btn_pause.setCheckable(True)
        self.btn_pause.clicked.connect(self.toggle_pause)
        settings_layout.addWidget(self.btn_pause)
        
        # 清屏按钮
        self.btn_clear = QPushButton("清屏 (Clear)")
        self.btn_clear.clicked.connect(self.clear_data)
        settings_layout.addWidget(self.btn_clear)
        
        settings_layout.addStretch()
        
        # X轴设置
        settings_layout.addWidget(QLabel("X轴跨度(s):"))
        self.spin_x_span = QDoubleSpinBox()
        self.spin_x_span.setRange(1, 3600)
        self.spin_x_span.setValue(30.0)
        self.spin_x_span.valueChanged.connect(self.update_axis_ranges)
        settings_layout.addWidget(self.spin_x_span)
        
        # Y轴设置
        self.cb_auto_y = QCheckBox("Y轴自动量程")
        self.cb_auto_y.setChecked(True)
        self.cb_auto_y.stateChanged.connect(self.update_axis_ranges)
        settings_layout.addWidget(self.cb_auto_y)
        
        settings_layout.addWidget(QLabel("Y轴固定量程:"))
        self.cb_y_range = QComboBox()
        self.cb_y_range.addItems(["±10", "±50", "±100"])
        self.cb_y_range.setEnabled(False) # 默认自动量程，禁用手动选择
        self.cb_y_range.currentTextChanged.connect(self.update_axis_ranges)
        settings_layout.addWidget(self.cb_y_range)
        
        settings_layout.addStretch()
        
        # 截图按钮
        self.btn_screenshot = QPushButton("截图 (Screenshot)")
        self.btn_screenshot.clicked.connect(self.take_screenshot)
        settings_layout.addWidget(self.btn_screenshot)
        
        # 扩展功能下拉菜单
        self.btn_extension = QToolButton()
        self.btn_extension.setText("扩展功能 (Extensions)")
        self.btn_extension.setPopupMode(QToolButton.DelayedPopup)
        
        self.extension_menu = QMenu(self.btn_extension)
        self.action_cube = QAction("立方体 (Cube)", self)
        self.action_cube.setCheckable(True)
        self.action_cube.triggered.connect(self.toggle_cube_window)
        self.extension_menu.addAction(self.action_cube)
        
        self.action_horizon = QAction("地平仪 (Horizon)", self)
        self.action_horizon.setCheckable(True)
        self.action_horizon.triggered.connect(self.toggle_horizon_window)
        self.extension_menu.addAction(self.action_horizon)

        # 扩展功能菜单固定向上展开
        self.extension_menu.aboutToShow.connect(
            lambda: self._reposition_menu_upward(self.extension_menu, self.btn_extension)
        )
        
        self.btn_extension.setMenu(self.extension_menu)
        self.btn_extension.installEventFilter(self)
        settings_layout.addWidget(self.btn_extension)
        
        left_layout.addWidget(settings_group)
        main_layout.addLayout(left_layout, stretch=4)
        
        # 右侧：通道控制区
        right_layout = QVBoxLayout()
        right_group = QGroupBox("通道控制 (Channels)")
        channels_layout = QVBoxLayout(right_group)
        
        # 全局控制按钮
        global_ctrl_layout = QHBoxLayout()
        self.btn_all_on = QPushButton("全开")
        self.btn_all_on.clicked.connect(lambda: self.toggle_all_channels(True))
        self.btn_all_off = QPushButton("全关")
        self.btn_all_off.clicked.connect(lambda: self.toggle_all_channels(False))
        global_ctrl_layout.addWidget(self.btn_all_on)
        global_ctrl_layout.addWidget(self.btn_all_off)
        channels_layout.addLayout(global_ctrl_layout)
        
        self.channel_widgets = []
        for i in range(self.num_channels):
            cw = ChannelControlWidget(i, self.colors[i])
            self.channel_widgets.append(cw)
            channels_layout.addWidget(cw)
            
        channels_layout.addStretch()
        right_layout.addWidget(right_group, stretch=3)
        
        # 右下角：串口设置区
        serial_group = QGroupBox("串口设置 (Serial Port)")
        serial_layout = QGridLayout(serial_group)
        
        serial_layout.addWidget(QLabel("端口:"), 0, 0)
        self.cb_port = QComboBox()
        self.cb_port.setObjectName("cb_port")
        self.cb_port.setMaxVisibleItems(20)
        self.cb_port.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.cb_port.setInsertPolicy(QComboBox.NoInsert)
        self.cb_port.setEditable(True)
        completer = QCompleter(self.cb_port)
        completer.setFilterMode(Qt.MatchContains)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.cb_port.setCompleter(completer)
        # 端口下拉为可编辑+补全模式，补全弹窗不总是受全局 QSS 选择器约束，
        # 这里显式给下拉视图与补全弹窗设置字体颜色/选中态颜色。
        self.cb_port.view().setStyleSheet(
            "QListView { color: #ffffff; font-size: 9pt; }"
            "QListView::item:selected { background-color: #444444; color: #ffffff; }"
        )
        completer.popup().setStyleSheet(
            "QListView { color: #ffffff; font-size: 9pt; }"
            "QListView::item:selected { background-color: #444444; color: #ffffff; }"
        )
        # 动态获取可用串口列表
        try:
            import serial.tools.list_ports
            available_ports = [p.device for p in serial.tools.list_ports.comports()]
            if available_ports:
                self.cb_port.addItems(available_ports)
                self.logger_main.info(f"检测到可用串口: {available_ports}")
            else:
                self.logger_main.warning("未检测到可用串口，列表留空，用户可手动输入端口路径")
        except ImportError:
            self.logger_main.warning("serial.tools.list_ports 未安装，串口列表留空，用户可手动输入端口路径")
        self.cb_port.view().setVerticalScrollMode(self.cb_port.view().ScrollPerPixel)
        serial_layout.addWidget(self.cb_port, 0, 1)

        self.btn_refresh_ports = QPushButton("刷新")
        self.btn_refresh_ports.setFixedSize(50, 30)
        self.btn_refresh_ports.clicked.connect(self.refresh_serial_ports)
        serial_layout.addWidget(self.btn_refresh_ports, 0, 2)
        
        serial_layout.addWidget(QLabel("波特率:"), 1, 0)
        self.cb_baud = QComboBox()
        self.cb_baud.addItems([
            "1200", "2400", "4800", "9600", "19200", "38400",
            "57600", "115200", "230400", "460800", "921600",
            "1000000", "2000000"
        ])
        self.cb_baud.setCurrentText("115200")
        serial_layout.addWidget(self.cb_baud, 1, 1)
        
        serial_layout.addWidget(QLabel("数据位:"), 2, 0)
        self.cb_bytesize = QComboBox()
        self.cb_bytesize.addItems(["5", "6", "7", "8"])
        self.cb_bytesize.setCurrentText("8")
        serial_layout.addWidget(self.cb_bytesize, 2, 1)
        
        serial_layout.addWidget(QLabel("停止位:"), 3, 0)
        self.cb_stopbits = QComboBox()
        self.cb_stopbits.addItems(["1", "1.5", "2"])
        self.cb_stopbits.setCurrentText("1")
        serial_layout.addWidget(self.cb_stopbits, 3, 1)
        
        serial_layout.addWidget(QLabel("校验位:"), 4, 0)
        self.cb_parity = QComboBox()
        self.cb_parity.addItems(["None", "Even", "Odd", "Mark", "Space"])
        self.cb_parity.setCurrentText("None")
        serial_layout.addWidget(self.cb_parity, 4, 1)

        # 为所有下拉框安装统一弹出方向策略：空间不足时优先向上
        self._popup_direction_targets = [
            self.cb_y_range,
            self.cb_port,
            self.cb_baud,
            self.cb_bytesize,
            self.cb_stopbits,
            self.cb_parity,
        ]
        for combo in self._popup_direction_targets:
            combo.installEventFilter(self)
        
        self.btn_connect = QPushButton("连接 (Connect)")
        self.btn_connect.clicked.connect(self.toggle_connection)
        serial_layout.addWidget(self.btn_connect, 5, 0, 1, 2)
        
        right_layout.addWidget(serial_group, stretch=1)
        
        main_layout.addLayout(right_layout, stretch=1)
        
        # 应用深色主题样式
        self.setStyleSheet("""
            QMainWindow, QWidget { background-color: #1e1e1e; color: #ffffff; }
            QGroupBox { border: 1px solid #555555; margin-top: 1ex; }
            QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left; padding: 0 3px; }
            QPushButton { background-color: #333333; border: 1px solid #555555; padding: 5px; border-radius: 3px; }
            QPushButton:hover { background-color: #444444; }
            QPushButton:pressed { background-color: #222222; }
            QComboBox, QDoubleSpinBox { background-color: #333333; border: 1px solid #555555; padding: 2px; }
            QComboBox#cb_port QAbstractItemView {
                font-size: 9pt;
                color: #ffffff;
            }
            QComboBox#cb_port QAbstractItemView::item:selected {
                background-color: #444444;
                color: #ffffff;
            }
            QToolButton { background-color: #333333; border: 1px solid #555555; padding: 5px; border-radius: 3px; color: #ffffff; }
            QToolButton:hover { background-color: #444444; }
            QToolButton:pressed { background-color: #222222; }
            QToolButton::menu-indicator { image: none; }
            QMenu { background-color: #333333; color: #ffffff; border: 1px solid #555555; }
            QMenu::item { padding: 5px 20px; }
            QMenu::item:selected { background-color: #444444; }
            QMenu::item:checked { background-color: #2a5a2a; }
            QMenu::separator { height: 1px; background-color: #555555; }
        """)

    def _get_vertical_space(self, anchor_widget):
        """计算控件上下可用屏幕空间（像素）。"""
        screen = anchor_widget.screen()
        if screen is None:
            return 0, 0

        available_geo = screen.availableGeometry()
        top_global = anchor_widget.mapToGlobal(QPoint(0, 0))
        bottom_global = anchor_widget.mapToGlobal(QPoint(0, anchor_widget.height()))

        space_above = top_global.y() - available_geo.top()
        space_below = available_geo.bottom() - bottom_global.y()
        return space_above, space_below

    def _reposition_menu_for_available_space(self, menu, anchor_widget):
        """QMenu 弹出时：下方空间不足则改为向上显示。"""
        if menu is None or anchor_widget is None:
            return

        space_above, space_below = self._get_vertical_space(anchor_widget)
        menu_height = menu.sizeHint().height()

        if space_below >= menu_height or space_below >= space_above:
            return

        top_left_global = anchor_widget.mapToGlobal(QPoint(0, 0))
        menu.move(top_left_global.x(), top_left_global.y() - menu_height)

    def _reposition_menu_upward(self, menu, anchor_widget):
        """QMenu 弹出时固定向上显示。"""
        if menu is None or anchor_widget is None:
            return

        menu_height = menu.sizeHint().height()
        top_left_global = anchor_widget.mapToGlobal(QPoint(0, 0))
        menu.move(top_left_global.x(), top_left_global.y() - menu_height)

    def _show_extension_menu_upward(self):
        """手动在按钮上方弹出扩展菜单，避免系统默认向下定位覆盖。"""
        if self.extension_menu is None or self.btn_extension is None:
            return

        menu_height = self.extension_menu.sizeHint().height()
        top_left_global = self.btn_extension.mapToGlobal(QPoint(0, 0))
        popup_pos = QPoint(top_left_global.x(), top_left_global.y() - menu_height)
        self.extension_menu.popup(popup_pos)

    def _open_combo_popup_upward_if_needed(self, combo):
        """QComboBox 弹出时：空间不足则将下拉列表改为向上。"""
        if combo is None:
            return

        view = combo.view()
        if view is None:
            return

        space_above, space_below = self._get_vertical_space(combo)
        popup_height = view.sizeHintForRow(0)
        if popup_height <= 0:
            popup_height = combo.height() * min(combo.count(), combo.maxVisibleItems())
        else:
            popup_height = popup_height * min(combo.count(), combo.maxVisibleItems())
        popup_height += 6

        if space_below >= popup_height or space_below >= space_above:
            return

        view.window().move(
            combo.mapToGlobal(QPoint(0, 0)).x(),
            combo.mapToGlobal(QPoint(0, 0)).y() - popup_height,
        )

    def eventFilter(self, obj, event):
        """统一拦截下拉框点击，在弹出后根据空间重定位。"""
        if obj is self.btn_extension and event.type() == QEvent.MouseButtonPress:
            self._show_extension_menu_upward()
            return True

        if hasattr(self, '_popup_direction_targets') and obj in self._popup_direction_targets:
            if event.type() == QEvent.MouseButtonPress:
                QTimer.singleShot(0, lambda c=obj: self._open_combo_popup_upward_if_needed(c))

        return super().eventFilter(obj, event)

    def init_plot(self):
        self.plot_widget.showGrid(x=True, y=True, alpha=0.5)
        # 设置虚线网格 (PyQtGraph 默认网格样式，可以通过修改底层 QPen 调整为虚线)
        x_axis = self.plot_widget.getAxis('bottom')
        y_axis = self.plot_widget.getAxis('left')
        grid_pen = pg.mkPen(color=(100, 100, 100), width=1, style=Qt.DashLine)
        x_axis.setGrid(150) # 开启网格并设置透明度
        y_axis.setGrid(150)
        # PyQtGraph 的 showGrid 实际上不支持直接传 Pen，需要 hack 一下或者接受默认的实线/点线
        # 这里我们先用默认的 showGrid，后续如果必须虚线再深入定制 AxisItem
        
        self.plot_widget.setLabel('bottom', 'Time', units='s')
        self.plot_widget.setLabel('left', 'Value')
        
        self.curves = []
        for i in range(self.num_channels):
            pen = pg.mkPen(color=self.colors[i], width=1.5)
            curve = self.plot_widget.plot(pen=pen, name=f"CH {i}")
            self.curves.append(curve)
            
        self.update_axis_ranges()

    def update_axis_ranges(self):
        # X 轴范围
        x_span = self.spin_x_span.value()
        # Y 轴范围
        if self.cb_auto_y.isChecked():
            self.cb_y_range.setEnabled(False)
            # 自动模式由 update_plot 中的“历史包络”逻辑驱动，避免量程自动回缩
            self.plot_widget.disableAutoRange(axis=pg.ViewBox.YAxis)
        else:
            self.cb_y_range.setEnabled(True)
            self.plot_widget.disableAutoRange(axis=pg.ViewBox.YAxis)
            # 手动设置 Y 轴范围
            range_str = self.cb_y_range.currentText()
            if range_str == "±10":
                self.plot_widget.setYRange(-10, 10)
            elif range_str == "±50":
                self.plot_widget.setYRange(-50, 50)
            elif range_str == "±100":
                self.plot_widget.setYRange(-100, 100)

    def refresh_serial_ports(self):
        """刷新串口列表"""
        current_text = self.cb_port.currentText()
        self.cb_port.clear()
        try:
            import serial.tools.list_ports
            available_ports = [p.device for p in serial.tools.list_ports.comports()]
            if available_ports:
                self.cb_port.addItems(available_ports)
                self.logger_main.info(f"刷新串口列表: {available_ports}")
            else:
                self.logger_main.warning("刷新后未检测到可用串口，列表留空，用户可手动输入端口路径")
        except ImportError:
            self.logger_main.warning("serial.tools.list_ports 未安装，串口列表留空，用户可手动输入端口路径")
        # 尝试恢复之前选中的端口
        if current_text:
            idx = self.cb_port.findText(current_text)
            if idx >= 0:
                self.cb_port.setCurrentIndex(idx)
            else:
                self.cb_port.setCurrentText(current_text)

    def toggle_connection(self):
        if self.btn_connect.text() == "连接 (Connect)":
            self.manual_disconnect = False
            self.reconnect_timer.stop()
            self._connect_serial()
        else:
            self.manual_disconnect = True
            self.reconnect_timer.stop()
            self._disconnect_serial()

    def _build_serial_config(self):
        return {
            "port": self.cb_port.currentText().strip(),
            "baudrate": int(self.cb_baud.currentText()),
        }

    def _set_connect_ui_state(self, state):
        if state == "connected":
            self.btn_connect.setText("断开 (Disconnect)")
            self.btn_connect.setStyleSheet("background-color: #8b0000;")
        elif state in ("connecting", "reconnecting"):
            self.btn_connect.setText("自动重连中... (Reconnecting)")
            self.btn_connect.setStyleSheet("background-color: #8b5a00;")
        else:
            self.btn_connect.setText("连接 (Connect)")
            self.btn_connect.setStyleSheet("")

    def _connect_serial(self):
        config = self._build_serial_config()
        port = config["port"]
        baudrate = config["baudrate"]
        self.last_serial_config = config

        if not port:
            self.on_serial_error("连接失败: 串口端口为空")
            return

        self._set_connect_ui_state("connecting")
        self.logger_main.info(f"尝试连接串口: {port}, 波特率: {baudrate}")

        if not hasattr(self, 'serial_reader') or self.serial_reader is None:
            self.serial_reader = SerialReader()
            self.serial_reader.data_received.connect(self.on_data_received)
            self.serial_reader.error_occurred.connect(self.on_serial_error)
            self.logger_main.info("创建 SerialReader 实例")

        self.serial_reader.start(port, baudrate)
        if self.serial_reader.is_running:
            self._set_connect_ui_state("connected")
            self.logger_main.info(f"串口连接成功: {port}")
        else:
            self.on_serial_error(f"连接失败: 无法打开串口 {port}")

    def _disconnect_serial(self):
        self.logger_main.info("尝试断开串口")
        if hasattr(self, 'serial_reader') and self.serial_reader is not None:
            self.serial_reader.stop()
            self.serial_reader = None
            self.logger_main.info("串口已断开")
        self._set_connect_ui_state("idle")

    def _attempt_reconnect(self):
        if self.manual_disconnect or not self.auto_reconnect_enabled:
            return
        if not self.last_serial_config:
            return

        self.cb_port.setCurrentText(self.last_serial_config["port"])
        self.cb_baud.setCurrentText(str(self.last_serial_config["baudrate"]))
        self.logger_main.warning(
            f"触发自动重连: {self.last_serial_config['port']}, {self.last_serial_config['baudrate']}"
        )
        self._set_connect_ui_state("reconnecting")
        self._connect_serial()
    
    def on_serial_error(self, error_msg):
        """串口错误回调"""
        self.logger_main.error(f"串口错误: {error_msg}")
        if self.serial_reader is not None and self.serial_reader.is_running:
            self.serial_reader.stop()
        self.serial_reader = None

        if (not self.manual_disconnect) and self.auto_reconnect_enabled and self.last_serial_config:
            self._set_connect_ui_state("reconnecting")
            self.logger_main.warning(
                f"{self.reconnect_interval_ms}ms 后自动重连: {self.last_serial_config['port']}"
            )
            if not self.reconnect_timer.isActive():
                self.reconnect_timer.start(self.reconnect_interval_ms)
        else:
            self._set_connect_ui_state("idle")

    def toggle_mock_data(self, state):
        if state == Qt.Checked:
            self.data_source.start()
        else:
            self.data_source.stop()

    def toggle_all_channels(self, state):
        for cw in self.channel_widgets:
            cw.btn_toggle.setChecked(state)
            cw.is_active = state
            cw.update_button_style()
            cw.update_label_style()

    def toggle_pause(self):
        if self.btn_pause.isChecked():
            self.btn_pause.setText("恢复跟随 (Resume Follow)")
            self.btn_pause.setStyleSheet("background-color: #8b8b00;") # 黄色提示暂停状态
        else:
            self.btn_pause.setText("暂停跟随 (Pause Follow)")
            self.btn_pause.setStyleSheet("")

    def clear_data(self):
        with QMutexLocker(self.data_mutex):
            self.data_index = 0
            while not self.data_queue.empty():
                try:
                    self.data_queue.get_nowait()
                except queue.Empty:
                    break

            self.x_data.fill(0)
            self.y_data.fill(0)

        # 清屏后重置自动 Y 轴包络
        self.auto_y_min = None
        self.auto_y_max = None

        for i in range(self.num_channels):
            self.curves[i].setData([], [])
            self.channel_widgets[i].latest_value = 0.0
            self.channel_widgets[i].lbl_value.setText("0.000")

    def take_screenshot(self):
        import os
        from datetime import datetime
        
        # 创建 screenshots 目录
        if not os.path.exists("screenshots"):
            os.makedirs("screenshots")
            
        # 生成文件名
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"screenshots/oscilloscope_{timestamp}.png"
        
        # 抓取整个主窗口的截图
        pixmap = self.grab()
        pixmap.save(filename, "PNG")
        
        # 可以在状态栏或者控制台输出提示
        print(f"截图已保存至: {filename}")

    def on_data_received(self, timestamp, values):
        """
        接收到新数据，存入队列
        注意：这个函数在后台线程被调用，不要在这里直接更新 UI
        """
        # 将数据放入队列，由主线程的定时器统一处理，避免并发读写数组
        self.data_queue.put((timestamp, values))

    def process_data_queue(self):
        """
        在主线程中处理队列中的数据，更新数组
        """
        # 批量处理队列中的数据
        batch_size = 0
        max_batch = 1000 # 限制每次处理的最大数量，防止阻塞 UI
        
        # 收集所有新数据，一次性处理以提高性能
        new_timestamps = []
        new_values = []
        
        while not self.data_queue.empty() and batch_size < max_batch:
            try:
                timestamp, values = self.data_queue.get_nowait()
                new_timestamps.append(timestamp)
                new_values.append(values)
                batch_size += 1
            except queue.Empty:
                break
                
        if not new_timestamps:
            return
            
        num_new = len(new_timestamps)
        
        # 使用互斥锁保护数组的写操作
        with QMutexLocker(self.data_mutex):
            if self.data_index + num_new <= self.max_points:
                # 缓冲区未满，直接追加
                self.x_data[self.data_index : self.data_index + num_new] = new_timestamps
                for i in range(self.num_channels):
                    self.y_data[i, self.data_index : self.data_index + num_new] = [v[i] for v in new_values]
                self.data_index += num_new
            else:
                # 缓冲区将满或已满
                # 计算需要保留的旧数据长度
                keep_old = self.max_points - num_new
                
                if keep_old > 0:
                    # 移动旧数据
                    self.x_data[:keep_old] = self.x_data[-keep_old:]
                    self.y_data[:, :keep_old] = self.y_data[:, -keep_old:]
                    
                    # 写入新数据
                    self.x_data[keep_old:] = new_timestamps
                    for i in range(self.num_channels):
                        self.y_data[i, keep_old:] = [v[i] for v in new_values]
                else:
                    # 新数据比缓冲区还大（极少发生），只保留最新的 max_points 个数据
                    self.x_data[:] = new_timestamps[-self.max_points:]
                    for i in range(self.num_channels):
                        self.y_data[i, :] = [v[i] for v in new_values[-self.max_points:]]
                
                self.data_index = self.max_points

    def update_plot(self):
        """
        定时器触发，更新图表和 UI
        """
        # 检查是否暂停跟随
        is_paused = hasattr(self, 'btn_pause') and self.btn_pause.isChecked()
        
        # 只有在未暂停时才处理队列中的新数据
        # 暂停时不修改数组，避免在拖拽/缩放时出现数据不一致
        if not is_paused:
            self.process_data_queue()
        
        # 使用互斥锁保护数组的读操作
        with QMutexLocker(self.data_mutex):
            # 缓存当前的 data_index，防止在绘图过程中被后台线程修改导致数组长度不一致
            current_index = self.data_index
            
            if current_index == 0:
                return
                
            # 复制当前有效数据，避免在绘图过程中数组被修改
            current_x = self.x_data[:current_index].copy()
            current_y = self.y_data[:, :current_index].copy()
        
        # 计算 X 轴显示范围
        x_span = self.spin_x_span.value()
        latest_time = current_x[-1]
        
        if is_paused:
            # 暂停跟随：获取当前视图的 X 轴范围，只更新该范围内的数据
            view_range = self.plot_widget.viewRange()
            min_x = view_range[0][0]
            max_x = view_range[0][1]
        else:
            # 自动跟随：计算最新的 X 轴范围
            min_x = latest_time - x_span
            max_x = latest_time
        
        # 找到在显示范围内的数据索引，优化绘图性能
        # 使用 searchsorted 快速定位
        start_idx = np.searchsorted(current_x, min_x)
        
        # 如果是暂停跟随，我们还需要找到结束索引，避免绘制视图外的大量数据
        if is_paused:
            end_idx = np.searchsorted(current_x, max_x, side='right')
            display_x = current_x[start_idx:end_idx]
        else:
            display_x = current_x[start_idx:]
            end_idx = current_index
        
        # 更新曲线
        for i in range(self.num_channels):
            cw = self.channel_widgets[i]
            if cw.is_active:
                display_y = current_y[i, start_idx:end_idx]
                # 确保 x 和 y 长度一致，防止因为极小概率的并发问题导致崩溃
                if len(display_x) == len(display_y):
                    self.curves[i].setData(display_x, display_y)
                    self.curves[i].show()
                    # 更新最新数值显示 (即使暂停跟随，右侧数值依然显示最新值)
                    if not is_paused and len(display_y) > 0:
                        cw.update_value(display_y[-1])
                    elif is_paused:
                        # 暂停时，右侧数值显示当前最新接收到的值，而不是视图内的值
                        cw.update_value(current_y[i, current_index-1])
            else:
                self.curves[i].hide()
                
        # 设置 X 轴范围实现滚动效果 (仅在未暂停时)
        if not is_paused:
            self.plot_widget.setXRange(min_x, max_x, padding=0)

        # 自动 Y 轴：仅扩大不缩小，直到清屏重置
        if self.cb_auto_y.isChecked():
            y_chunks = []
            for i in range(self.num_channels):
                cw = self.channel_widgets[i]
                if not cw.is_active:
                    continue
                yv = current_y[i, start_idx:end_idx]
                if yv.size == 0:
                    continue
                finite_y = yv[np.isfinite(yv)]
                if finite_y.size == 0:
                    continue
                y_chunks.append(finite_y)

            if y_chunks:
                visible_y = np.concatenate(y_chunks)
                candidate_min = float(np.min(visible_y))
                candidate_max = float(np.max(visible_y))

                if self.auto_y_min is None or self.auto_y_max is None:
                    self.auto_y_min = candidate_min
                    self.auto_y_max = candidate_max
                else:
                    if candidate_min < self.auto_y_min:
                        self.auto_y_min = candidate_min
                    if candidate_max > self.auto_y_max:
                        self.auto_y_max = candidate_max

                y_min = self.auto_y_min
                y_max = self.auto_y_max
                if y_min == y_max:
                    eps = max(abs(y_min) * 0.01, 1e-6)
                    y_min -= eps
                    y_max += eps

                self.plot_widget.setYRange(y_min, y_max, padding=self.auto_y_padding)
        
        # 更新扩展功能窗口的姿态数据
        # 使用 CH0(roll), CH1(pitch), CH2(yaw), CH3(气压), CH4(海拔高度) 的最新值
        if self.cube_window is not None or self.horizon_window is not None:
            roll = self.channel_widgets[0].latest_value
            pitch = self.channel_widgets[1].latest_value
            yaw = self.channel_widgets[2].latest_value
            air_pressure = self.channel_widgets[3].latest_value
            altitude = self.channel_widgets[4].latest_value
            
            if self.cube_window is not None:
                self.cube_window.update_attitude(roll, pitch, yaw)
            
            if self.horizon_window is not None:
                self.horizon_window.update_attitude(roll, pitch, yaw, air_pressure, altitude)

    def toggle_cube_window(self, checked):
        """切换立方体窗口的显示/隐藏"""
        if checked:
            # 打开立方体窗口
            if self.cube_window is None:
                self.cube_window = AttitudeCubeWindow()
                self.cube_window.window_closed.connect(self.on_cube_window_closed)
            self.cube_window.show()
            self.cube_window.raise_()
        else:
            # 关闭立方体窗口
            if self.cube_window is not None:
                self.cube_window.close()
                self.cube_window = None
    
    def toggle_horizon_window(self, checked):
        """切换地平仪窗口的显示/隐藏"""
        if checked:
            # 打开地平仪窗口
            if self.horizon_window is None:
                self.horizon_window = AttitudeHorizonWindow()
                self.horizon_window.window_closed.connect(self.on_horizon_window_closed)
            self.horizon_window.show()
            self.horizon_window.raise_()
        else:
            # 关闭地平仪窗口
            if self.horizon_window is not None:
                self.horizon_window.close()
                self.horizon_window = None
    
    def on_cube_window_closed(self):
        """立方体窗口关闭时的回调"""
        self.cube_window = None
        self.action_cube.setChecked(False)
    
    def on_horizon_window_closed(self):
        """地平仪窗口关闭时的回调"""
        self.horizon_window = None
        self.action_horizon.setChecked(False)
    
    def closeEvent(self, event):
        """主窗口关闭时，主动关闭所有扩展功能窗口"""
        self.logger_main.info("主窗口关闭，清理扩展功能窗口")
        
        if self.cube_window is not None:
            self.cube_window.close()
            self.cube_window = None
        
        if self.horizon_window is not None:
            self.horizon_window.close()
            self.horizon_window = None
        
        event.accept()

if __name__ == "__main__":
    # 配置根日志级别，确保 SerialReader 的日志能输出到控制台
    logging.basicConfig(level=logging.DEBUG, format='%(asctime)s [%(levelname)s] %(name)s: %(message)s')

    # 显式请求兼容的 OpenGL Context，避免 pyqtgraph 在部分驱动下拿到无效 context
    fmt = QSurfaceFormat()
    fmt.setRenderableType(QSurfaceFormat.OpenGL)
    fmt.setProfile(QSurfaceFormat.CompatibilityProfile)
    fmt.setVersion(2, 1)
    fmt.setDepthBufferSize(24)
    fmt.setStencilBufferSize(8)
    QSurfaceFormat.setDefaultFormat(fmt)
    
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    
    ret = app.exec()
    window.data_source.stop()
    if window.serial_reader is not None:
        window.serial_reader.stop()
    # 双重保障：即使 closeEvent 未触发，也确保扩展窗口被关闭
    if window.cube_window is not None:
        window.cube_window.close()
    if window.horizon_window is not None:
        window.horizon_window.close()
    sys.exit(ret)
