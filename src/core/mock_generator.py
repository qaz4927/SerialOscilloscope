import time
import math
import random
import threading
from PySide6.QtCore import QObject, Signal

class MockDataGenerator(QObject):
    """
    模拟数据生成器，用于在没有硬件连接时测试 UI 和逻辑
    """
    data_received = Signal(float, list)
    
    def __init__(self, update_rate_hz=100):
        super().__init__()
        self.update_rate_hz = update_rate_hz
        self.is_running = False
        self.thread = None
        self.start_time = 0

    def start(self):
        if self.is_running:
            return
        self.is_running = True
        self.start_time = time.time()
        self.thread = threading.Thread(target=self._generate_loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.is_running = False
        if self.thread:
            self.thread.join(timeout=1.0)

    def _generate_loop(self):
        interval = 1.0 / self.update_rate_hz
        while self.is_running:
            current_time = time.time()
            elapsed = current_time - self.start_time
            
            # 生成 10 个通道的模拟数据 (正弦波、余弦波、随机噪声等)
            # 修复 CH5 (索引为 5) 的数据生成，之前是 math.sin(elapsed * 2 * math.pi * 0.1) * 20
            # 可能是因为周期太长 (10秒)，在某些 X 轴跨度下看起来像是不连续的跳变
            # 我们将其改为一个更平滑且周期适中的波形，例如 0.2Hz 的正弦波
            values = [
                math.sin(elapsed * 2 * math.pi * 0.5) * 10,          # 通道 0: 0.5Hz 正弦波，幅值 10
                math.cos(elapsed * 2 * math.pi * 1.0) * 5,           # 通道 1: 1.0Hz 余弦波，幅值 5
                math.sin(elapsed * 2 * math.pi * 2.0) * 2 + 5,       # 通道 2: 2.0Hz 正弦波，带直流偏置
                (elapsed % 2) * 10 - 5,                              # 通道 3: 锯齿波
                random.uniform(-2, 2),                               # 通道 4: 随机噪声
                math.sin(elapsed * 2 * math.pi * 0.2) * 15,          # 通道 5: 0.2Hz 正弦波 (修复跳变问题)
                math.cos(elapsed * 2 * math.pi * 5.0) * 1,           # 通道 6: 快速小波浪
                10 if (int(elapsed * 2) % 2 == 0) else -10,          # 通道 7: 方波
                math.sin(elapsed * 2 * math.pi * 0.5) * math.cos(elapsed * 2 * math.pi * 5.0) * 10, # 通道 8: 调幅波
                (elapsed * 2) % 15 - 7.5                             # 通道 9: 锯齿波 (修改为有正负的锯齿波)
            ]
            
            self.data_received.emit(current_time, values)
            
            # 简单的延时控制频率
            time.sleep(interval)
