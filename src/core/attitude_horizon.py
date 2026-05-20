"""
地平仪 (Artificial Horizon) 姿态展示窗口
标准航空 PFD (Primary Flight Display) 布局：
- 顶部：航向条 (Heading Strip) - 水平滚动航向刻度
- 左侧：空速刻度带 (Airspeed Tape) - 垂直滚动气压刻度 (CH3)
- 中间：天地球 (Horizon Display) - 天地背景 + 俯仰梯 + 横滚弧 + 飞机符号
- 右侧：高度刻度带 (Altitude Tape) - 垂直滚动海拔刻度 (CH4)
- 底部：侧滑指示器 (Slip/Skid Indicator) - 滑球管式指示器
- 最底：数值标签 (Roll/Pitch/Yaw/AirPressure/Altitude)
"""
import math
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QSizePolicy
from PySide6.QtCore import Qt, Signal, QRectF, QPointF
from PySide6.QtGui import (QPainter, QPen, QColor, QFont, QBrush, 
                            QLinearGradient, QPainterPath, QRadialGradient)


class AttitudeHorizonWindow(QWidget):
    """
    航空地平仪姿态展示窗口
    标准PFD布局：航向条 + 空速带 + 天地球 + 高度带 + 侧滑指示器 + 数值标签
    """
    window_closed = Signal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("地平仪 (Artificial Horizon)")
        self.resize(500, 600)
        self.setMinimumSize(350, 450)
        
        self.roll = 0.0
        self.pitch = 0.0
        self.yaw = 0.0
        self.air_pressure = 0.0  # CH3: 气压
        self.altitude = 0.0      # CH4: 海拔高度
        
        self.init_ui()
        
    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(5, 5, 5, 5)
        main_layout.setSpacing(2)
        
        font = QFont("Consolas", 12, QFont.Bold)
        
        # 1. 航向条
        self.heading_strip = HeadingStripWidget()
        main_layout.addWidget(self.heading_strip)
        
        # 2. 中间区域：空速带 + 天地球 + 高度带
        middle_layout = QHBoxLayout()
        middle_layout.setSpacing(2)
        
        # 空速刻度带（左侧）
        self.airspeed_tape = AirspeedTapeWidget()
        self.airspeed_tape.setFixedWidth(60)
        middle_layout.addWidget(self.airspeed_tape)
        
        # 天地球（中间，弹性拉伸）
        self.horizon_widget = HorizonDisplayWidget()
        self.horizon_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        middle_layout.addWidget(self.horizon_widget, stretch=1)
        
        # 高度刻度带（右侧）
        self.altitude_tape = AltitudeTapeWidget()
        self.altitude_tape.setFixedWidth(60)
        middle_layout.addWidget(self.altitude_tape)
        
        main_layout.addLayout(middle_layout, stretch=1)
        
        # 3. 侧滑指示器
        self.slip_skid = SlipSkidWidget()
        main_layout.addWidget(self.slip_skid)
        
        # 4. 底部姿态数值显示
        info_layout = QHBoxLayout()
        
        self.lbl_roll = QLabel("Roll: 0.00°")
        self.lbl_roll.setStyleSheet("color: #ff4444; font-weight: bold;")
        self.lbl_roll.setFont(font)
        
        self.lbl_pitch = QLabel("Pitch: 0.00°")
        self.lbl_pitch.setStyleSheet("color: #44ff44; font-weight: bold;")
        self.lbl_pitch.setFont(font)
        
        self.lbl_yaw = QLabel("Yaw: 0.00°")
        self.lbl_yaw.setStyleSheet("color: #4488ff; font-weight: bold;")
        self.lbl_yaw.setFont(font)
        
        self.lbl_pressure = QLabel("Press: 0.00")
        self.lbl_pressure.setStyleSheet("color: #ff8844; font-weight: bold;")
        self.lbl_pressure.setFont(QFont("Consolas", 10, QFont.Bold))
        
        self.lbl_altitude = QLabel("Alt: 0.00m")
        self.lbl_altitude.setStyleSheet("color: #44ffff; font-weight: bold;")
        self.lbl_altitude.setFont(QFont("Consolas", 10, QFont.Bold))
        
        info_layout.addWidget(self.lbl_roll)
        info_layout.addWidget(self.lbl_pitch)
        info_layout.addWidget(self.lbl_yaw)
        info_layout.addWidget(self.lbl_pressure)
        info_layout.addWidget(self.lbl_altitude)
        
        main_layout.addLayout(info_layout)
        
        self.setStyleSheet("""
            QWidget { background-color: #1e1e1e; color: #ffffff; }
        """)
    
    def update_attitude(self, roll, pitch, yaw, air_pressure=0.0, altitude=0.0):
        self.roll = roll
        self.pitch = pitch
        self.yaw = yaw
        self.air_pressure = air_pressure
        self.altitude = altitude
        
        self.lbl_roll.setText(f"Roll: {roll:.2f}°")
        self.lbl_pitch.setText(f"Pitch: {pitch:.2f}°")
        self.lbl_yaw.setText(f"Yaw: {yaw:.2f}°")
        self.lbl_pressure.setText(f"Press: {air_pressure:.2f}")
        self.lbl_altitude.setText(f"Alt: {altitude:.2f}m")
        
        self.heading_strip.set_heading(yaw)
        self.airspeed_tape.set_value(air_pressure)
        self.horizon_widget.set_attitude(roll, pitch, yaw)
        self.altitude_tape.set_value(altitude)
        self.slip_skid.set_slip(roll)
        
        self.heading_strip.update()
        self.airspeed_tape.update()
        self.horizon_widget.update()
        self.altitude_tape.update()
        self.slip_skid.update()
    
    def closeEvent(self, event):
        self.window_closed.emit()
        event.accept()


class HeadingStripWidget(QWidget):
    """
    航向条 (Heading Strip)
    水平滚动的航向刻度尺，固定读数指针在中心
    显示 N/E/S/W 方位标注
    """
    
    BG_COLOR = QColor(15, 15, 40)
    TICK_COLOR = QColor(0, 255, 136)
    TEXT_COLOR = QColor(0, 255, 136)
    POINTER_COLOR = QColor(255, 200, 0)
    BORDER_COLOR = QColor(80, 80, 120)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.heading = 0.0  # 航向角度 (0-360)
        self.setFixedHeight(40)
        self.setMinimumWidth(200)
        
    def set_heading(self, heading):
        self.heading = heading % 360
        if self.heading < 0:
            self.heading += 360
    
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        
        w = self.width()
        h = self.height()
        
        # 1. 绘制背景
        painter.fillRect(self.rect(), self.BG_COLOR)
        
        # 2. 绘制航向刻度
        px_per_deg = w / 60.0  # 显示约60度范围
        center_x = w / 2
        
        font_small = QFont("Consolas", 7)
        font_medium = QFont("Consolas", 9, QFont.Bold)
        font_large = QFont("Consolas", 11, QFont.Bold)
        
        # 绘制刻度线和数字
        visible_deg = w / px_per_deg
        start_heading = self.heading - visible_deg / 2
        
        for angle_5 in range(int(math.floor(start_heading / 5)) * 5, 
                              int(math.ceil(start_heading + visible_deg)) * 5 + 5, 5):
            norm_angle = angle_5 % 360
            if norm_angle < 0:
                norm_angle += 360
            
            delta = angle_5 - self.heading
            if delta > 180:
                delta -= 360
            elif delta < -180:
                delta += 360
            
            x = center_x + delta * px_per_deg
            
            if x < -20 or x > w + 20:
                continue
            
            is_30 = (norm_angle % 30 == 0)
            is_major = (norm_angle % 10 == 0)
            
            if is_30:
                pen = QPen(self.TICK_COLOR, 2)
                painter.setPen(pen)
                painter.drawLine(QPointF(x, h - 2), QPointF(x, h * 0.3))
                
                painter.setFont(font_medium)
                heading_val = int(norm_angle)
                if heading_val == 0:
                    text = "N"
                elif heading_val == 90:
                    text = "E"
                elif heading_val == 180:
                    text = "S"
                elif heading_val == 270:
                    text = "W"
                else:
                    text = f"{heading_val}"
                
                text_width = painter.fontMetrics().horizontalAdvance(text)
                painter.drawText(QPointF(x - text_width / 2, h * 0.25), text)
                
            elif is_major:
                pen = QPen(self.TICK_COLOR, 1.5)
                painter.setPen(pen)
                painter.drawLine(QPointF(x, h - 2), QPointF(x, h * 0.45))
                
                painter.setFont(font_small)
                text = f"{int(norm_angle)}"
                text_width = painter.fontMetrics().horizontalAdvance(text)
                painter.drawText(QPointF(x - text_width / 2, h * 0.4), text)
                
            else:
                pen = QPen(self.TICK_COLOR, 1)
                painter.setPen(pen)
                painter.drawLine(QPointF(x, h - 2), QPointF(x, h * 0.65))
        
        # 3. 绘制中心固定指针（三角形）
        pointer_width = 10
        pointer_height = 12
        
        # 上三角
        p1 = QPointF(center_x, 2)
        p2 = QPointF(center_x - pointer_width / 2, 2 + pointer_height)
        p3 = QPointF(center_x + pointer_width / 2, 2 + pointer_height)
        
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(self.POINTER_COLOR))
        triangle = QPainterPath()
        triangle.moveTo(p1)
        triangle.lineTo(p2)
        triangle.lineTo(p3)
        triangle.closeSubpath()
        painter.drawPath(triangle)
        
        # 下三角
        p1b = QPointF(center_x, h - 2)
        p2b = QPointF(center_x - pointer_width / 2, h - 2 - pointer_height * 0.6)
        p3b = QPointF(center_x + pointer_width / 2, h - 2 - pointer_height * 0.6)
        
        triangle_b = QPainterPath()
        triangle_b.moveTo(p1b)
        triangle_b.lineTo(p2b)
        triangle_b.lineTo(p3b)
        triangle_b.closeSubpath()
        painter.drawPath(triangle_b)
        
        # 4. 绘制当前航向数值框
        painter.setFont(font_large)
        painter.setPen(QPen(self.POINTER_COLOR, 1))
        heading_text = f"{int(self.heading) % 360:03d}°"
        text_width = painter.fontMetrics().horizontalAdvance(heading_text)
        
        box_y = h - 2 - pointer_height * 0.6 - 18
        box_w = text_width + 10
        box_h = 16
        
        painter.setBrush(QBrush(QColor(15, 15, 40)))
        painter.setPen(QPen(self.POINTER_COLOR, 1.5))
        painter.drawRoundedRect(QRectF(center_x - box_w / 2, box_y, box_w, box_h), 3, 3)
        
        painter.setPen(QPen(self.POINTER_COLOR, 1))
        painter.drawText(QPointF(center_x - text_width / 2, box_y + box_h - 3), heading_text)
        
        # 5. 绘制边框
        pen = QPen(self.BORDER_COLOR, 1.5)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        
        painter.end()


class AirspeedTapeWidget(QWidget):
    """
    空速/气压刻度带 (Airspeed/Pressure Tape)
    左侧垂直滚动刻度带
    显示当前气压值（CH3），带固定读数指针
    """
    
    BG_COLOR = QColor(15, 15, 40)
    TICK_COLOR = QColor(0, 255, 136)
    TEXT_COLOR = QColor(0, 255, 136)
    POINTER_COLOR = QColor(255, 200, 0)
    BORDER_COLOR = QColor(80, 80, 120)
    CURRENT_BOX_COLOR = QColor(15, 15, 40)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.value = 0.0  # 当前气压值
        self.setMinimumHeight(200)
        
    def set_value(self, value):
        self.value = value
    
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        
        w = self.width()
        h = self.height()
        
        # 1. 绘制背景
        painter.fillRect(self.rect(), self.BG_COLOR)
        
        # 2. 绘制刻度
        # 每单位对应的像素数（控制刻度密度）
        # 根据当前值动态调整量程
        px_per_unit = h / 20.0  # 显示约20个单位范围
        center_y = h / 2
        
        font_small = QFont("Consolas", 7)
        font_medium = QFont("Consolas", 8, QFont.Bold)
        font_current = QFont("Consolas", 10, QFont.Bold)
        
        # 计算刻度范围
        visible_range = h / px_per_unit
        start_val = self.value - visible_range / 2
        
        # 每1个单位一个小刻度，每5个单位一个主刻度
        step = 1
        
        for val in range(int(math.floor(start_val / step)) * step,
                         int(math.ceil(start_val + visible_range)) * step + step, step):
            delta = val - self.value
            y = center_y - delta * px_per_unit
            
            if y < -10 or y > h + 10:
                continue
            
            is_major = (val % 5 == 0)
            
            if is_major:
                pen = QPen(self.TICK_COLOR, 2)
                painter.setPen(pen)
                painter.drawLine(QPointF(w - 2, y), QPointF(w * 0.4, y))
                
                painter.setFont(font_medium)
                text = f"{val}"
                text_width = painter.fontMetrics().horizontalAdvance(text)
                painter.drawText(QPointF(w * 0.4 - text_width - 3, y + 4), text)
            else:
                pen = QPen(self.TICK_COLOR, 1)
                painter.setPen(pen)
                painter.drawLine(QPointF(w - 2, y), QPointF(w * 0.7, y))
        
        # 3. 绘制当前值框（右侧中间）
        painter.setFont(font_current)
        painter.setPen(QPen(self.POINTER_COLOR, 1))
        
        # 格式化当前值
        current_text = f"{self.value:.1f}"
        text_width = painter.fontMetrics().horizontalAdvance(current_text)
        text_height = painter.fontMetrics().height()
        
        box_w = text_width + 8
        box_h = text_height + 4
        box_x = w - box_w - 2
        box_y = center_y - box_h / 2
        
        painter.setBrush(QBrush(self.CURRENT_BOX_COLOR))
        painter.setPen(QPen(self.POINTER_COLOR, 1.5))
        painter.drawRoundedRect(QRectF(box_x, box_y, box_w, box_h), 3, 3)
        
        painter.setPen(QPen(self.POINTER_COLOR, 1))
        painter.drawText(QPointF(box_x + 4, center_y + text_height / 3), current_text)
        
        # 4. 绘制固定指针三角形（右侧，指向当前值）
        tri_size = 6
        p1 = QPointF(w - 2, center_y)
        p2 = QPointF(w - 2 - tri_size, center_y - tri_size * 0.6)
        p3 = QPointF(w - 2 - tri_size, center_y + tri_size * 0.6)
        
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(self.POINTER_COLOR))
        pointer = QPainterPath()
        pointer.moveTo(p1)
        pointer.lineTo(p2)
        pointer.lineTo(p3)
        pointer.closeSubpath()
        painter.drawPath(pointer)
        
        # 5. 绘制边框
        pen = QPen(self.BORDER_COLOR, 1.5)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        
        painter.end()


class AltitudeTapeWidget(QWidget):
    """
    高度刻度带 (Altitude Tape)
    右侧垂直滚动刻度带
    显示当前海拔高度值（CH4），带固定读数指针
    """
    
    BG_COLOR = QColor(15, 15, 40)
    TICK_COLOR = QColor(0, 255, 136)
    TEXT_COLOR = QColor(0, 255, 136)
    POINTER_COLOR = QColor(255, 200, 0)
    BORDER_COLOR = QColor(80, 80, 120)
    CURRENT_BOX_COLOR = QColor(15, 15, 40)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.value = 0.0  # 当前海拔高度值
        self.setMinimumHeight(200)
        
    def set_value(self, value):
        self.value = value
    
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        
        w = self.width()
        h = self.height()
        
        # 1. 绘制背景
        painter.fillRect(self.rect(), self.BG_COLOR)
        
        # 2. 绘制刻度
        # 根据当前值动态调整量程
        # 高度值可能范围较大，使用自适应步长
        if abs(self.value) < 100:
            step = 5       # 小范围：每5m一个刻度
            major_step = 20
            px_per_unit = h / 40.0
        elif abs(self.value) < 1000:
            step = 10      # 中范围：每10m一个刻度
            major_step = 50
            px_per_unit = h / 200.0
        else:
            step = 100     # 大范围：每100m一个刻度
            major_step = 500
            px_per_unit = h / 2000.0
        
        center_y = h / 2
        
        font_small = QFont("Consolas", 7)
        font_medium = QFont("Consolas", 8, QFont.Bold)
        font_current = QFont("Consolas", 10, QFont.Bold)
        
        visible_range = h / px_per_unit
        start_val = self.value - visible_range / 2
        
        for val in range(int(math.floor(start_val / step)) * step,
                         int(math.ceil(start_val + visible_range)) * step + step, step):
            delta = val - self.value
            y = center_y - delta * px_per_unit
            
            if y < -10 or y > h + 10:
                continue
            
            is_major = (val % major_step == 0)
            
            if is_major:
                pen = QPen(self.TICK_COLOR, 2)
                painter.setPen(pen)
                painter.drawLine(QPointF(2, y), QPointF(w * 0.6, y))
                
                painter.setFont(font_medium)
                text = f"{val}"
                text_width = painter.fontMetrics().horizontalAdvance(text)
                painter.drawText(QPointF(w * 0.6 + 3, y + 4), text)
            else:
                pen = QPen(self.TICK_COLOR, 1)
                painter.setPen(pen)
                painter.drawLine(QPointF(2, y), QPointF(w * 0.3, y))
        
        # 3. 绘制当前值框（左侧中间）
        painter.setFont(font_current)
        painter.setPen(QPen(self.POINTER_COLOR, 1))
        
        current_text = f"{self.value:.1f}"
        text_width = painter.fontMetrics().horizontalAdvance(current_text)
        text_height = painter.fontMetrics().height()
        
        box_w = text_width + 8
        box_h = text_height + 4
        box_x = 2
        box_y = center_y - box_h / 2
        
        painter.setBrush(QBrush(self.CURRENT_BOX_COLOR))
        painter.setPen(QPen(self.POINTER_COLOR, 1.5))
        painter.drawRoundedRect(QRectF(box_x, box_y, box_w, box_h), 3, 3)
        
        painter.setPen(QPen(self.POINTER_COLOR, 1))
        painter.drawText(QPointF(box_x + 4, center_y + text_height / 3), current_text)
        
        # 4. 绘制固定指针三角形（左侧，指向当前值）
        tri_size = 6
        p1 = QPointF(2, center_y)
        p2 = QPointF(2 + tri_size, center_y - tri_size * 0.6)
        p3 = QPointF(2 + tri_size, center_y + tri_size * 0.6)
        
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(self.POINTER_COLOR))
        pointer = QPainterPath()
        pointer.moveTo(p1)
        pointer.lineTo(p2)
        pointer.lineTo(p3)
        pointer.closeSubpath()
        painter.drawPath(pointer)
        
        # 5. 绘制边框
        pen = QPen(self.BORDER_COLOR, 1.5)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        
        painter.end()


class HorizonDisplayWidget(QWidget):
    """
    地平仪核心绘制组件
    天地背景 + 俯仰刻度梯 + 横滚弧 + 飞机符号
    """
    
    # 天空颜色
    SKY_COLOR = QColor(0, 51, 102)       # 深蓝
    SKY_LIGHT = QColor(51, 153, 255)     # 浅蓝
    # 地面颜色
    GROUND_COLOR = QColor(102, 51, 0)    # 深棕
    GROUND_LIGHT = QColor(153, 102, 51)  # 浅棕
    # 线条颜色
    LINE_COLOR = QColor(255, 255, 255)
    HORIZON_LINE_COLOR = QColor(255, 255, 255)
    # 指针颜色
    POINTER_COLOR = QColor(255, 200, 0)
    # 飞机颜色
    AIRCRAFT_COLOR = QColor(255, 200, 0)
    # 弧颜色
    ARC_COLOR = QColor(255, 255, 255)
    # 背景颜色
    BG_COLOR = QColor(30, 30, 30)
    
    # 俯仰刻度定义
    PITCH_MAJOR = [0, 10, 20, 30, 45, 60, -10, -20, -30, -45, -60]
    PITCH_MINOR = [5, 15, 25, 35, 50, 55, -5, -15, -25, -35, -50, -55]
    
    # 横滚刻度定义（标准PFD）
    ROLL_TICKS_MAJOR = [0, 10, 20, 30, 60]
    ROLL_TICKS_MEDIUM = [45]
    ROLL_TICKS_MINOR = [5, 15, 25, 35, 50, 55]
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.roll = 0.0
        self.pitch = 0.0
        self.yaw = 0.0
        self.setMinimumSize(250, 250)
        
    def set_attitude(self, roll, pitch, yaw):
        self.roll = roll
        self.pitch = pitch
        self.yaw = yaw
    
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        
        w = self.width()
        h = self.height()
        
        margin = 30
        radius = min(w, h) / 2 - margin
        cx = w / 2
        cy = h / 2
        
        # 1. 绘制背景
        painter.fillRect(self.rect(), self.BG_COLOR)
        
        # 2. 创建圆形裁剪路径
        clip_path = QPainterPath()
        clip_path.addEllipse(QPointF(cx, cy), radius, radius)
        
        # 3. 绘制天地背景（在旋转坐标系中）
        painter.save()
        painter.setClipPath(clip_path)
        
        pitch_px_per_deg = radius / 45.0
        horizon_y_offset = -self.pitch * pitch_px_per_deg
        
        painter.translate(cx, cy)
        painter.rotate(-self.roll)
        painter.translate(-cx, -cy)
        
        # 天空渐变
        sky_top = cy - radius * 2 + horizon_y_offset
        sky_bottom = cy + horizon_y_offset
        sky_gradient = QLinearGradient(cx, sky_top, cx, sky_bottom)
        sky_gradient.setColorAt(0, self.SKY_COLOR)
        sky_gradient.setColorAt(1, self.SKY_LIGHT)
        painter.fillRect(QRectF(cx - radius * 2, sky_top, radius * 4, sky_bottom - sky_top), sky_gradient)
        
        # 地面渐变
        ground_top = cy + horizon_y_offset
        ground_bottom = cy + radius * 2 + horizon_y_offset
        ground_gradient = QLinearGradient(cx, ground_top, cx, ground_bottom)
        ground_gradient.setColorAt(0, self.GROUND_LIGHT)
        ground_gradient.setColorAt(1, self.GROUND_COLOR)
        painter.fillRect(QRectF(cx - radius * 2, ground_top, radius * 4, ground_bottom - ground_top), ground_gradient)
        
        # 4. 绘制俯仰刻度梯（在旋转坐标系中）
        self._draw_pitch_ladder(painter, cx, cy, radius, pitch_px_per_deg)
        
        painter.restore()
        
        # 5. 绘制横滚刻度弧（在固定坐标系中）
        self._draw_roll_arc(painter, cx, cy, radius)
        
        # 6. 绘制飞机符号（在固定坐标系中）
        self._draw_aircraft_symbol(painter, cx, cy, radius)
        
        # 7. 绘制圆形边框
        pen = QPen(QColor(150, 150, 180), 2)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)
        
        painter.end()
    
    def _draw_pitch_ladder(self, painter, cx, cy, radius, pitch_px_per_deg):
        """
        绘制俯仰刻度梯（Pitch Ladder）
        在旋转坐标系中绘制，随roll旋转，随pitch偏移
        正角度刻度线两端开口（朝中心方向有短斜线），负角度刻度线两端封闭（朝外方向有短垂直线）
        """
        for angle in self.PITCH_MAJOR:
            relative_angle = angle - self.pitch
            y_offset = -relative_angle * pitch_px_per_deg
            line_y = cy + y_offset
            
            if abs(y_offset) > radius * 1.2:
                continue
            
            is_zero = (angle == 0)
            is_positive = (angle > 0)
            
            if is_zero:
                # 0度线（地平线）加粗加长
                line_half_width = radius * 0.8
                pen = QPen(self.HORIZON_LINE_COLOR, 3)
                painter.setPen(pen)
                painter.drawLine(QPointF(cx - line_half_width, line_y), 
                               QPointF(cx + line_half_width, line_y))
            else:
                line_half_width = radius * 0.5
                pen = QPen(self.LINE_COLOR, 2)
                painter.setPen(pen)
                
                if is_positive:
                    # 正角度：两端开口
                    painter.drawLine(QPointF(cx - line_half_width, line_y), 
                                   QPointF(cx + line_half_width, line_y))
                    # 开口标记：两端各画一个短斜线（朝中心方向）
                    gap_len = radius * 0.06
                    painter.drawLine(QPointF(cx - line_half_width, line_y), 
                                   QPointF(cx - line_half_width + gap_len, line_y - gap_len))
                    painter.drawLine(QPointF(cx + line_half_width, line_y), 
                                   QPointF(cx + line_half_width - gap_len, line_y - gap_len))
                else:
                    # 负角度：两端封闭
                    painter.drawLine(QPointF(cx - line_half_width, line_y), 
                                   QPointF(cx + line_half_width, line_y))
                    # 封闭标记：两端各画一个短垂直线（朝外方向）
                    close_len = radius * 0.06
                    painter.drawLine(QPointF(cx - line_half_width, line_y), 
                                   QPointF(cx - line_half_width, line_y + close_len))
                    painter.drawLine(QPointF(cx + line_half_width, line_y), 
                                   QPointF(cx + line_half_width, line_y + close_len))
                
                # 绘制角度数字
                font = QFont("Consolas", 9, QFont.Bold)
                painter.setFont(font)
                text = f"{abs(angle)}"
                text_width = painter.fontMetrics().horizontalAdvance(text)
                
                if is_positive:
                    painter.drawText(QPointF(cx - line_half_width + 8, line_y - 5), text)
                    painter.drawText(QPointF(cx + line_half_width - 8 - text_width, line_y - 5), text)
                else:
                    painter.drawText(QPointF(cx - line_half_width - text_width - 5, line_y - 5), text)
                    painter.drawText(QPointF(cx + line_half_width + 5, line_y - 5), text)
        
        # 次刻度线（每5度）
        for angle in self.PITCH_MINOR:
            relative_angle = angle - self.pitch
            y_offset = -relative_angle * pitch_px_per_deg
            line_y = cy + y_offset
            
            if abs(y_offset) > radius * 1.2:
                continue
            
            line_half_width = radius * 0.15
            pen = QPen(self.LINE_COLOR, 1)
            painter.setPen(pen)
            painter.drawLine(QPointF(cx - line_half_width, line_y), 
                           QPointF(cx + line_half_width, line_y))
    
    def _draw_roll_arc(self, painter, cx, cy, radius):
        """
        绘制横滚刻度弧（标准PFD样式）
        在固定坐标系中绘制
        """
        arc_radius = radius + 15
        
        # 主刻度线
        for angle in self.ROLL_TICKS_MAJOR:
            for sign in [1, -1]:
                if angle == 0 and sign == -1:
                    continue
                
                tick_angle = angle * sign
                qp_angle = -90 + tick_angle
                rad = math.radians(qp_angle)
                
                inner_r = arc_radius - 10
                outer_r = arc_radius
                
                x1 = cx + inner_r * math.cos(rad)
                y1 = cy + inner_r * math.sin(rad)
                x2 = cx + outer_r * math.cos(rad)
                y2 = cy + outer_r * math.sin(rad)
                
                pen = QPen(self.ARC_COLOR, 2.5)
                painter.setPen(pen)
                painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        
        # 中刻度线
        for angle in self.ROLL_TICKS_MEDIUM:
            for sign in [1, -1]:
                tick_angle = angle * sign
                qp_angle = -90 + tick_angle
                rad = math.radians(qp_angle)
                
                inner_r = arc_radius - 8
                outer_r = arc_radius
                
                x1 = cx + inner_r * math.cos(rad)
                y1 = cy + inner_r * math.sin(rad)
                x2 = cx + outer_r * math.cos(rad)
                y2 = cy + outer_r * math.sin(rad)
                
                pen = QPen(self.ARC_COLOR, 2)
                painter.setPen(pen)
                painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        
        # 小刻度线
        for angle in self.ROLL_TICKS_MINOR:
            for sign in [1, -1]:
                tick_angle = angle * sign
                qp_angle = -90 + tick_angle
                rad = math.radians(qp_angle)
                
                inner_r = arc_radius - 5
                outer_r = arc_radius
                
                x1 = cx + inner_r * math.cos(rad)
                y1 = cy + inner_r * math.sin(rad)
                x2 = cx + outer_r * math.cos(rad)
                y2 = cy + outer_r * math.sin(rad)
                
                pen = QPen(self.ARC_COLOR, 1)
                painter.setPen(pen)
                painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        
        # 顶部固定三角形指标（白色，朝内）
        top_rad = math.radians(-90)
        top_x = cx + arc_radius * math.cos(top_rad)
        top_y = cy + arc_radius * math.sin(top_rad)
        
        tri_size = 7
        dir_x = -math.cos(top_rad)
        dir_y = -math.sin(top_rad)
        perp_x = -dir_y
        perp_y = dir_x
        
        tp1 = QPointF(top_x, top_y)
        tp2 = QPointF(top_x + dir_x * tri_size + perp_x * tri_size * 0.5, 
                      top_y + dir_y * tri_size + perp_y * tri_size * 0.5)
        tp3 = QPointF(top_x + dir_x * tri_size - perp_x * tri_size * 0.5, 
                      top_y + dir_y * tri_size - perp_y * tri_size * 0.5)
        
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255))
        top_triangle = QPainterPath()
        top_triangle.moveTo(tp1)
        top_triangle.lineTo(tp2)
        top_triangle.lineTo(tp3)
        top_triangle.closeSubpath()
        painter.drawPath(top_triangle)
        
        # 当前 roll 指针（黄色三角形，在弧上移动）
        pointer_angle_qp = -90 + self.roll
        pointer_rad = math.radians(pointer_angle_qp)
        
        pointer_r = arc_radius
        px = cx + pointer_r * math.cos(pointer_rad)
        py = cy + pointer_r * math.sin(pointer_rad)
        
        tri_size = 8
        dir_x = -math.cos(pointer_rad)
        dir_y = -math.sin(pointer_rad)
        perp_x = -dir_y
        perp_y = dir_x
        
        p1 = QPointF(px, py)
        p2 = QPointF(px + dir_x * tri_size + perp_x * tri_size * 0.5, 
                     py + dir_y * tri_size + perp_y * tri_size * 0.5)
        p3 = QPointF(px + dir_x * tri_size - perp_x * tri_size * 0.5, 
                     py + dir_y * tri_size - perp_y * tri_size * 0.5)
        
        painter.setPen(Qt.NoPen)
        painter.setBrush(self.POINTER_COLOR)
        roll_triangle = QPainterPath()
        roll_triangle.moveTo(p1)
        roll_triangle.lineTo(p2)
        roll_triangle.lineTo(p3)
        roll_triangle.closeSubpath()
        painter.drawPath(roll_triangle)
    
    def _draw_aircraft_symbol(self, painter, cx, cy, radius):
        """
        绘制飞机符号（标准PFD样式）
        中心方块 + 左右翼线 + 翼端短垂直线
        """
        pen = QPen(self.AIRCRAFT_COLOR, 3)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        
        wing_half = radius * 0.35
        wing_tip_ext = radius * 0.08
        
        # 左翼线
        painter.drawLine(QPointF(cx - wing_half, cy), QPointF(cx - 8, cy))
        # 左翼端短垂直线（朝下）
        painter.drawLine(QPointF(cx - wing_half, cy), QPointF(cx - wing_half, cy + wing_tip_ext))
        
        # 右翼线
        painter.drawLine(QPointF(cx + 8, cy), QPointF(cx + wing_half, cy))
        # 右翼端短垂直线（朝下）
        painter.drawLine(QPointF(cx + wing_half, cy), QPointF(cx + wing_half, cy + wing_tip_ext))
        
        # 中心方块
        painter.setBrush(self.AIRCRAFT_COLOR)
        painter.drawRect(QRectF(cx - 4, cy - 4, 8, 8))


class SlipSkidWidget(QWidget):
    """
    侧滑指示器 (Slip/Skid Indicator)
    管式滑球指示器，中心有两条标记线
    滑球根据侧滑量左右偏移
    当前使用 roll 值的微小偏移模拟侧滑
    """
    
    BG_COLOR = QColor(40, 40, 40)
    TUBE_COLOR = QColor(60, 60, 60)
    MARK_COLOR = QColor(255, 255, 255)
    BALL_COLOR = QColor(255, 200, 0)
    BORDER_COLOR = QColor(80, 80, 120)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.slip = 0.0
        self.setFixedHeight(22)
        self.setMinimumWidth(200)
        
    def set_slip(self, roll):
        self.slip = max(-1.0, min(1.0, roll / 30.0))
    
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        
        w = self.width()
        h = self.height()
        
        # 1. 绘制背景
        painter.fillRect(self.rect(), self.BG_COLOR)
        
        # 2. 绘制管状区域
        tube_margin = 30
        tube_x = tube_margin
        tube_w = w - 2 * tube_margin
        tube_h = h - 6
        tube_y = 3
        
        painter.setBrush(QBrush(self.TUBE_COLOR))
        painter.setPen(QPen(self.BORDER_COLOR, 1))
        painter.drawRoundedRect(QRectF(tube_x, tube_y, tube_w, tube_h), tube_h / 2, tube_h / 2)
        
        # 3. 绘制中心标记线
        center_x = w / 2
        mark_gap = 8
        
        pen = QPen(self.MARK_COLOR, 2)
        painter.setPen(pen)
        
        painter.drawLine(QPointF(center_x - mark_gap, tube_y + 2), 
                        QPointF(center_x - mark_gap, tube_y + tube_h - 2))
        painter.drawLine(QPointF(center_x + mark_gap, tube_y + 2), 
                        QPointF(center_x + mark_gap, tube_y + tube_h - 2))
        
        # 4. 绘制滑球
        ball_radius = tube_h / 2 - 1
        ball_max_offset = (tube_w / 2 - ball_radius - 5)
        
        ball_x = center_x + self.slip * ball_max_offset
        ball_y = tube_y + tube_h / 2
        
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(self.BALL_COLOR))
        painter.drawEllipse(QPointF(ball_x, ball_y), ball_radius, ball_radius)
        
        # 5. 绘制边框
        pen = QPen(self.BORDER_COLOR, 1)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        
        painter.end()