"""
3D 立方体姿态展示窗口
使用 pyqtgraph.opengl 渲染立方体，根据 roll/pitch/yaw 实时旋转
"""
import numpy as np
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QHBoxLayout
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QOpenGLContext
from PySide6.QtGui import QFont

try:
    import pyqtgraph.opengl as gl
    from pyqtgraph.opengl import GLViewWidget, GLMeshItem, GLLinePlotItem, GLGridItem
    from pyqtgraph.Transform3D import Transform3D
    HAS_OPENGL = True
except ImportError:
    HAS_OPENGL = False

if HAS_OPENGL:
    try:
        from OpenGL.GL import *  # noqa
        HAS_PYOPENGL = True
    except ImportError:
        HAS_PYOPENGL = False
else:
    HAS_PYOPENGL = False


def create_cube_mesh_data(size=1.0):
    """
    创建立方体的网格数据（顶点、面、颜色）
    每个面使用不同颜色以便观察旋转方向
    """
    s = size / 2.0
    
    # 8 个顶点
    vertices = np.array([
        [-s, -s, -s],  # 0: 左下后
        [ s, -s, -s],  # 1: 右下后
        [ s,  s, -s],  # 2: 右上后
        [-s,  s, -s],  # 3: 左上后
        [-s, -s,  s],  # 4: 左下前
        [ s, -s,  s],  # 5: 右下前
        [ s,  s,  s],  # 6: 右上前
        [-s,  s,  s],  # 7: 左上前
    ])
    
    # 6 个面（每面 4 个顶点索引）
    faces = np.array([
        [0, 1, 2, 3],  # 后面 (z=-s) - 红色
        [4, 5, 6, 7],  # 前面 (z=+s) - 绿色
        [0, 1, 5, 4],  # 底面 (y=-s) - 蓝色
        [2, 3, 7, 6],  # 顶面 (y=+s) - 黄色
        [0, 3, 7, 4],  # 左面 (x=-s) - 紫色
        [1, 2, 6, 5],  # 右面 (x=+s) - 橙色
    ])
    
    # 每个面的颜色 (RGBA)
    face_colors = np.array([
        [1.0, 0.0, 0.0, 0.8],   # 后面 - 红
        [0.0, 1.0, 0.0, 0.8],   # 前面 - 绿
        [0.0, 0.4, 1.0, 0.8],   # 底面 - 蓝
        [1.0, 1.0, 0.0, 0.8],   # 顶面 - 黄
        [0.6, 0.0, 1.0, 0.8],   # 左面 - 紫
        [1.0, 0.5, 0.0, 0.8],   # 右面 - 橙
    ])
    
    return vertices, faces, face_colors


def rotation_matrix(roll, pitch, yaw):
    """
    根据 roll, pitch, yaw (角度) 计算旋转矩阵
    旋转顺序: Roll (X轴) -> Pitch (Y轴) -> Yaw (Z轴)
    """
    # 转换为弧度
    roll_rad = np.radians(roll)
    pitch_rad = np.radians(pitch)
    yaw_rad = np.radians(yaw)
    
    # Roll - 绕 X 轴旋转
    Rx = np.array([
        [1, 0, 0],
        [0, np.cos(roll_rad), -np.sin(roll_rad)],
        [0, np.sin(roll_rad),  np.cos(roll_rad)]
    ])
    
    # Pitch - 绕 Y 轴旋转
    Ry = np.array([
        [ np.cos(pitch_rad), 0, np.sin(pitch_rad)],
        [0, 1, 0],
        [-np.sin(pitch_rad), 0, np.cos(pitch_rad)]
    ])
    
    # Yaw - 绕 Z 轴旋转
    Rz = np.array([
        [np.cos(yaw_rad), -np.sin(yaw_rad), 0],
        [np.sin(yaw_rad),  np.cos(yaw_rad), 0],
        [0, 0, 1]
    ])
    
    # 组合旋转: R = Rz * Ry * Rx
    R = Rz @ Ry @ Rx
    return R


class AttitudeCubeWindow(QWidget):
    """
    3D 立方体姿态展示窗口
    使用 OpenGL 渲染立方体，根据 roll/pitch/yaw 实时旋转
    """
    window_closed = Signal()  # 窗口关闭信号，通知主窗口清除引用
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("姿态立方体 (Attitude Cube)")
        self.resize(500, 500)
        
        self.roll = 0.0
        self.pitch = 0.0
        self.yaw = 0.0
        
        self.opengl_available = HAS_OPENGL and HAS_PYOPENGL
        
        self.init_ui()
        
    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        
        if not self.opengl_available:
            # OpenGL 不可用时显示提示
            error_label = QLabel("OpenGL 不可用！\n请安装 PyOpenGL: pip install PyOpenGL PyOpenGL_accelerate")
            error_label.setAlignment(Qt.AlignCenter)
            error_label.setStyleSheet("color: red; font-size: 16px; font-weight: bold;")
            layout.addWidget(error_label)
            return
        
        # 3D 视图
        self.gl_widget = GLViewWidget()
        self.gl_widget.setBackgroundColor(30, 30, 30)
        self.gl_widget.setCameraPosition(distance=3.0, elevation=20, azimuth=45)
        layout.addWidget(self.gl_widget, stretch=1)
        
        # 添加网格
        grid = GLGridItem()
        grid.setSize(2, 2, 1)
        grid.setSpacing(0.5, 0.5, 0.5)
        grid.setColor((100, 100, 100, 80))
        self.gl_widget.addItem(grid)
        
        # 创建立方体
        vertices, faces, face_colors = create_cube_mesh_data(size=1.0)
        
        # 使用 GLMeshItem 渲染立方体
        # pyqtgraph 的 GLMeshItem 需要 triangles (每面2个三角形)
        triangles = []
        tri_colors = []
        for i, face in enumerate(faces):
            # 每个四边形面拆分为 2 个三角形
            triangles.append([face[0], face[1], face[2]])
            triangles.append([face[0], face[2], face[3]])
            tri_colors.append(face_colors[i])
            tri_colors.append(face_colors[i])
        
        triangles = np.array(triangles)
        tri_colors = np.array(tri_colors)
        
        mesh_data = gl.MeshData(vertexes=vertices, faces=triangles, faceColors=tri_colors)
        self.cube_mesh = GLMeshItem(meshdata=mesh_data, smooth=False, drawEdges=True,
                                     edgeColor=(1, 1, 1, 0.5))
        self.gl_widget.addItem(self.cube_mesh)
        
        # 添加坐标轴指示线
        axis_len = 0.8
        # X 轴 - 红色 (Roll)
        self.x_axis = GLLinePlotItem(pos=np.array([[0, 0, 0], [axis_len, 0, 0]]),
                                      color=(1, 0, 0, 0.8), width=2, antialias=True)
        self.gl_widget.addItem(self.x_axis)
        # Y 轴 - 绿色 (Pitch)
        self.y_axis = GLLinePlotItem(pos=np.array([[0, 0, 0], [0, axis_len, 0]]),
                                      color=(0, 1, 0, 0.8), width=2, antialias=True)
        self.gl_widget.addItem(self.y_axis)
        # Z 轴 - 蓝色 (Yaw)
        self.z_axis = GLLinePlotItem(pos=np.array([[0, 0, 0], [0, 0, axis_len]]),
                                      color=(0, 0.4, 1, 0.8), width=2, antialias=True)
        self.gl_widget.addItem(self.z_axis)
        
        # 底部信息栏
        info_layout = QHBoxLayout()
        
        font = QFont("Consolas", 11, QFont.Bold)
        
        self.lbl_roll = QLabel("Roll: 0.00°")
        self.lbl_roll.setStyleSheet("color: #ff0000; font-weight: bold;")
        self.lbl_roll.setFont(font)
        
        self.lbl_pitch = QLabel("Pitch: 0.00°")
        self.lbl_pitch.setStyleSheet("color: #00ff00; font-weight: bold;")
        self.lbl_pitch.setFont(font)
        
        self.lbl_yaw = QLabel("Yaw: 0.00°")
        self.lbl_yaw.setStyleSheet("color: #0066ff; font-weight: bold;")
        self.lbl_yaw.setFont(font)
        
        info_layout.addWidget(self.lbl_roll)
        info_layout.addWidget(self.lbl_pitch)
        info_layout.addWidget(self.lbl_yaw)
        
        layout.addLayout(info_layout)
        
        # 应用深色主题
        self.setStyleSheet("""
            QWidget { background-color: #1e1e1e; color: #ffffff; }
        """)
    
    def _has_valid_gl_context(self):
        """检查当前线程是否有可用 OpenGL 上下文。"""
        if not self.opengl_available:
            return False
        ctx = QOpenGLContext.currentContext()
        return (ctx is not None) and ctx.isValid()

    def update_attitude(self, roll, pitch, yaw):
        """
        更新姿态数据并刷新立方体旋转
        roll, pitch, yaw 为角度值 (degrees)
        """
        if not self.opengl_available:
            return
        
        self.roll = roll
        self.pitch = pitch
        self.yaw = yaw
        
        # 更新信息标签
        self.lbl_roll.setText(f"Roll: {roll:.2f}°")
        self.lbl_pitch.setText(f"Pitch: {pitch:.2f}°")
        self.lbl_yaw.setText(f"Yaw: {yaw:.2f}°")
        
        # 没有有效 OpenGL 上下文时，跳过 GPU 相关绘制更新（避免 "no valid context" 异常）
        if not self._has_valid_gl_context():
            return

        # 计算旋转矩阵
        R = rotation_matrix(roll, pitch, yaw)
        
        # 构建变换矩阵 (4x4)
        T = np.eye(4)
        T[:3, :3] = R
        
        # 应用变换到立方体
        # 使用 pyqtgraph.Transform3D 从 numpy 4x4 矩阵创建变换
        transform = Transform3D(T)
        self.cube_mesh.setTransform(transform)
        
        # 更新坐标轴指示线
        axis_len = 0.8
        origin = np.array([0, 0, 0])
        
        # 旋转后的轴端点
        x_end = R @ np.array([axis_len, 0, 0])
        y_end = R @ np.array([0, axis_len, 0])
        z_end = R @ np.array([0, 0, axis_len])
        
        self.x_axis.setData(pos=np.array([origin, x_end]))
        self.y_axis.setData(pos=np.array([origin, y_end]))
        self.z_axis.setData(pos=np.array([origin, z_end]))
    
    def closeEvent(self, event):
        """窗口关闭时发送信号通知主窗口"""
        self.window_closed.emit()
        event.accept()