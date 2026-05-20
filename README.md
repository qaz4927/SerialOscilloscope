# 串口示波器 (Serial Oscilloscope)

这是一个基于 Python、PySide6 和 PyQtGraph 开发的高性能串口示波器。它可以实时接收串口数据，并将数据以波形图的形式展示出来，支持多通道、自动量程、波形暂停跟随以及截图等功能。

## 主要特性

*   **高性能绘图**：使用 `pyqtgraph` 库，支持高刷新率和大量数据的实时渲染。
*   **多通道支持**：支持同时显示 10 个通道的数据，每个通道分配高对比度颜色。
*   **灵活的通道控制**：右侧面板实时显示各通道最新数值，支持一键全开/全关，或单独点击切换通道显示状态。
*   **坐标轴控制**：
    *   X轴：可自定义显示的时间跨度（默认 30s）。
    *   Y轴：支持自动量程，或手动选择固定量程（±10, ±50, ±100）。
*   **暂停跟随**：支持暂停波形自动滚动，方便用户拖动和缩放查看历史数据，同时后台数据持续接收和刷新。
*   **一键截图**：支持将当前波形画面保存为 PNG 图片。
*   **模拟数据源**：内置模拟数据生成器，方便在无硬件连接时进行测试和演示。

## 界面截图

![串口示波器界面截图](oscilloscope_screenshots.png)

## 环境依赖

*   Python 3.8+
*   PySide6
*   pyqtgraph
*   pyserial
*   numpy

## 安装与运行

**注意：** 如果您需要将项目移动到另一台机器上使用，**不需要**复制 `venv` 文件夹。`venv` 文件夹包含了特定于当前操作系统和 Python 版本的环境文件，直接复制可能会导致路径错误或无法运行。

您只需要复制项目源代码（`src` 文件夹、`README.md` 和 `requirements.txt`），然后在目标机器上重新创建虚拟环境并安装依赖即可。

1.  **克隆或下载本项目源代码**
2.  **创建并激活虚拟环境 (推荐)**
    ```bash
    python3 -m venv venv
    source venv/bin/activate  # Linux/macOS
    # venv\Scripts\activate   # Windows
    ```
3.  **安装依赖**
    ```bash
    pip install -r requirements.txt
    ```
4.  **运行程序**
    ```bash
    PYTHONPATH=. python3 src/main.py
    ```

## Windows 打包 EXE 程序

如果您希望在 Windows 上将程序打包为独立的 `.exe` 可执行文件，以便在没有 Python 环境的机器上直接运行，可以使用 **PyInstaller** 进行打包。

### 1. 安装 PyInstaller

在虚拟环境中安装 PyInstaller：

```bash
pip install pyinstaller
```

### 2. 打包命令

在项目根目录下执行以下命令：

```bash
pyinstaller --name=SerialOscilloscope --onefile --windowed --hidden-import=PySide6.QtCore --hidden-import=PySide6.QtWidgets --hidden-import=PySide6.QtGui src/main.py
```

**参数说明**：

| 参数 | 说明 |
|------|------|
| `--name=SerialOscilloscope` | 设置生成的 EXE 文件名 |
| `--onefile` | 打包为单个 EXE 文件，便于分发（启动时会稍慢，需临时解压依赖） |
| `--windowed` | 无控制台窗口模式（GUI 程序推荐，不会弹出黑色命令行窗口） |
| `--hidden-import=PySide6.QtCore` | 显式包含 PySide6 核心模块 |
| `--hidden-import=PySide6.QtWidgets` | 显式包含 PySide6 界面控件模块 |
| `--hidden-import=PySide6.QtGui` | 显式包含 PySide6 图形界面模块 |

> **`--onefile` vs `--onedir`**：如果希望启动速度更快，可将 `--onefile` 替换为 `--onedir`，此时会生成一个包含 EXE 和所有依赖文件的文件夹，但分发时需要打包整个文件夹。

### 3. 包含立方体扩展功能（可选）

如果需要使用立方体（Cube）扩展功能，需要额外添加 PySide6 OpenGL 和 PyOpenGL 的隐藏导入：

```bash
pyinstaller --name=SerialOscilloscope --onefile --windowed \
    --hidden-import=PySide6.QtCore \
    --hidden-import=PySide6.QtWidgets \
    --hidden-import=PySide6.QtGui \
    --hidden-import=PySide6.QtOpenGL \
    --hidden-import=PySide6.QtOpenGLWidgets \
    --hidden-import=OpenGL \
    --hidden-import=OpenGL.GL \
    --hidden-import=OpenGL.GLU \
    src/main.py
```

### 4. 打包输出

- `--onefile` 模式：生成 `dist/SerialOscilloscope.exe` 单个文件，直接复制到目标机器即可运行。
- `--onedir` 模式：生成 `dist/SerialOscilloscope/` 文件夹，需将整个文件夹复制到目标机器。

### 5. 常见问题

| 问题 | 解决方案 |
|------|----------|
| 运行 EXE 后闪退，无错误提示 | 去掉 `--windowed` 参数重新打包，用控制台模式运行查看错误信息 |
| `Could not find the Qt platform plugin "windows"` | 手动将 PySide6 的 `plugins` 目录复制到打包输出目录的 `PySide6` 子目录中 |
| OpenGL 相关错误 | 确保目标机器已安装显卡驱动，并按步骤 3 添加 OpenGL 隐藏导入 |
| 打包后体积过大（>200MB） | PySide6 本身较大，属于正常现象 |
| 截图保存路径问题 | 打包后程序的工作目录可能不同，建议将 `screenshots/` 文件夹与 EXE 放在同一目录下 |

## 串口通信协议

本示波器默认使用以下二进制协议格式进行数据解析。下位机（如单片机）需要按照此格式通过串口发送数据。

### 数据帧结构

一帧数据的总长度为 **45 字节**，结构如下：

| 字段 | 长度 (Bytes) | 说明 | 示例/格式 |
| :--- | :--- | :--- | :--- |
| **帧头 (Header)** | 2 | 标识一帧数据的开始 | `0xAA 0x55` |
| **数据 (Data)** | 40 | 10 个通道的数据，每个通道为 32 位单精度浮点数 (float) | 10 * 4 bytes (小端模式 Little-Endian) |
| **校验位 (Checksum)** | 1 | 异或校验值 (XOR) | 见下文计算方法 |
| **帧尾 (Tail)** | 2 | 标识一帧数据的结束 | `0x55 0xAA` |

### 详细说明

1.  **数据格式 (Data)**：
    *   数据部分包含 10 个 `float` 类型的值，分别对应 CH0 到 CH9。
    *   每个 `float` 占用 4 个字节，采用 **小端模式 (Little-Endian)** 传输（即低字节在前，高字节在后）。
2.  **校验位计算 (Checksum)**：
    *   校验位是对 **帧头** 和 **数据** 部分的所有字节进行异或 (XOR) 运算的结果。
    *   计算范围：第 0 字节到第 41 字节（共 42 个字节）。
    *   C语言计算示例：
        ```c
        uint8_t checksum = 0;
        for (int i = 0; i < 42; i++) {
            checksum ^= frame_buffer[i];
        }
        frame_buffer[42] = checksum;
        ```

### C语言发送示例 (伪代码)

```c
#include <stdint.h>
#include <string.h>

// 定义数据帧结构体 (注意字节对齐)
#pragma pack(push, 1)
typedef struct {
    uint8_t header[2];
    float data[10];
    uint8_t checksum;
    uint8_t tail[2];
} OscilloscopeFrame;
#pragma pack(pop)

void send_data_to_oscilloscope(float ch0, float ch1, /* ... */ float ch9) {
    OscilloscopeFrame frame;
    
    // 1. 填充帧头
    frame.header[0] = 0xAA;
    frame.header[1] = 0x55;
    
    // 2. 填充数据
    frame.data[0] = ch0;
    frame.data[1] = ch1;
    // ... 填充其他通道
    frame.data[9] = ch9;
    
    // 3. 计算异或校验值
    uint8_t *ptr = (uint8_t *)&frame;
    uint8_t checksum = 0;
    for (int i = 0; i < 42; i++) { // 2字节帧头 + 40字节数据
        checksum ^= ptr[i];
    }
    frame.checksum = checksum;
    
    // 4. 填充帧尾
    frame.tail[0] = 0x55;
    frame.tail[1] = 0xAA;
    
    // 5. 通过串口发送 45 字节
    serial_write((uint8_t *)&frame, sizeof(OscilloscopeFrame));
}
```

## 扩展功能

示波器提供两个扩展功能窗口，使用前 3 个通道（CH0、CH1、CH2）作为姿态数据源：

| 通道 | 姿态参数 | 说明 |
|------|----------|------|
| CH0  | Roll     | 横滚角，绕 X 轴旋转 |
| CH1  | Pitch    | 俯仰角，绕 Y 轴旋转 |
| CH2  | Yaw      | 偏航角，绕 Z 轴旋转 |

### 立方体 (Cube)

3D 立方体姿态展示窗口，使用 OpenGL 渲染。立方体各面使用不同颜色以便观察旋转方向：
- 后面（红色）、前面（绿色）、底面（蓝色）、顶面（黄色）、左面（紫色）、右面（橙色）
- 同时显示旋转后的坐标轴指示线（X-红、Y-绿、Z-蓝）
- 底部显示 Roll/Pitch/Yaw 的实时数值

**依赖**：需要安装 `PyOpenGL`（`pip install PyOpenGL PyOpenGL_accelerate`）

### 地平仪 (Horizon)

标准航空 PFD（Primary Flight Display）姿态展示窗口，使用 QPainter 自绘：
- **航向条 (Heading Strip)**：顶部水平滚动航向刻度尺，显示 N/E/S/W 方位标注，固定读数指针指示当前航向
- **空速刻度带 (Airspeed Tape)**：左侧垂直滚动气压刻度带（CH3），带固定读数指针和当前值框
- **天地球 (Horizon Display)**：中间圆形天地背景，根据 pitch 上下偏移，根据 roll 旋转
  - 俯仰刻度梯 (Pitch Ladder)：正角度开口、负角度封闭的标准刻度线，随 roll 旋转
  - 横滚刻度弧 (Roll Arc)：标准刻度标记和三角指针
  - 飞机符号：中心黄色方块 + 左右翼线 + 翼端短垂直线
- **高度刻度带 (Altitude Tape)**：右侧垂直滚动海拔高度刻度带（CH4），自适应量程，带固定读数指针
- **侧滑指示器 (Slip/Skid Indicator)**：底部管式滑球指示器，根据 roll 值模拟侧滑量
- **数值标签**：底部显示 Roll/Pitch/Yaw/气压/海拔高度的实时数值

**数据通道映射**：

| 通道 | 参数 | 说明 |
|------|------|------|
| CH0  | Roll | 横滚角，绕 X 轴旋转 |
| CH1  | Pitch | 俯仰角，绕 Y 轴旋转 |
| CH2  | Yaw  | 偏航角，绕 Z 轴旋转 |
| CH3  | Air Pressure | 气压值，显示在左侧空速刻度带 |
| CH4  | Altitude | 海拔高度，显示在右侧高度刻度带 |

### 使用方法

在主窗口底部设置区点击"立方体"或"地平仪"按钮即可打开对应窗口。按钮为 toggle 类型，再次点击关闭窗口。窗口关闭时也可直接点击窗口的关闭按钮，主窗口的对应按钮会自动取消选中状态。

## 目录结构

*   `src/main.py`: 应用程序入口和主 UI 逻辑。
*   `src/core/serial_reader.py`: 串口读取与协议解析后台线程。
*   `src/core/mock_generator.py`: 模拟数据生成器。
*   `src/core/attitude_cube.py`: 3D 立方体姿态展示窗口。
*   `src/core/attitude_horizon.py`: 地平仪姿态展示窗口。
*   `screenshots/`: 截图默认保存目录。