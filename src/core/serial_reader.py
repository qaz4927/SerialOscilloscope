import struct
import time
import threading
import logging
import serial
from PySide6.QtCore import QObject, Signal

# 配置日志 - 只输出到控制台（终端）
# 运行 PYTHONPATH=. python3 src/main.py 时，日志会直接打印到终端窗口
logger = logging.getLogger("SerialReader")
logger.setLevel(logging.DEBUG)

# 控台日志处理器
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.DEBUG)

# 设置日志格式
formatter = logging.Formatter('%(asctime)s [%(levelname)s] %(message)s')
console_handler.setFormatter(formatter)

logger.addHandler(console_handler)

class SerialReader(QObject):
    """
    串口读取与解析后台线程
    
    日志输出位置：控制台（终端） - 运行程序时直接在终端窗口看到日志
    
    协议解析说明：
    帧结构: 帧头(2B: AA 55) + 数据(40B: 10个float) + 校验(1B: XOR) + 帧尾(2B: 55 AA) = 45字节
    
    关键修复：帧尾 55 AA 中的 AA 与下一帧帧头 AA 55 中的 AA 重叠。
    当连续帧紧密排列时，帧尾的最后一个字节 AA 同时也是下一帧帧头的第一个字节 AA。
    因此不能简单地按固定45字节提取帧后检查帧尾，需要用异或校验值作为主要验证手段。
    """
    # 信号：发送解析后的数据 (时间戳, [10个float数据])
    data_received = Signal(float, list)
    # 信号：发送错误信息
    error_occurred = Signal(str)

    def __init__(self, port=None, baudrate=115200):
        super().__init__()
        self.port = port
        self.baudrate = baudrate
        self.serial_port = None
        self.is_running = False
        self.thread = None
        
        # 协议配置
        self.FRAME_HEADER = b'\xAA\x55'  # 帧头为 AA 55
        self.FRAME_TAIL_BYTE_0 = 0x55    # 帧尾第一个字节
        self.FRAME_TAIL_BYTE_1 = 0xAA    # 帧尾第二个字节（可能与下一帧帧头重叠）
        # 10个float = 40 bytes
        self.DATA_LEN = 40
        # 帧头(2) + 数据(40) + 校验(1) = 43 bytes (不含帧尾)
        # 完整帧 = 帧头(2) + 数据(40) + 校验(1) + 帧尾(2) = 45 bytes
        self.FRAME_LEN_WITHOUT_TAIL = len(self.FRAME_HEADER) + self.DATA_LEN + 1  # 43
        self.FRAME_LEN = self.FRAME_LEN_WITHOUT_TAIL + 2  # 45
        
        # 统计计数器
        self.frame_count = 0
        self.checksum_fail_count = 0

    def start(self, port, baudrate):
        if self.is_running:
            return
        
        self.port = port
        self.baudrate = baudrate
        
        # 重置计数器
        self.frame_count = 0
        self.checksum_fail_count = 0
        
        try:
            self.serial_port = serial.Serial(self.port, self.baudrate, timeout=0.1)
            self.is_running = True
            self.thread = threading.Thread(target=self._read_loop, daemon=True)
            self.thread.start()
            logger.info(f"串口已打开: {self.port}, 波特率: {self.baudrate}")
            logger.info(f"协议配置: 帧头={self.FRAME_HEADER.hex()}, 帧尾=55 AA, "
                       f"数据长度={self.DATA_LEN}, 帧长度={self.FRAME_LEN}")
        except Exception as e:
            self.error_occurred.emit(f"无法打开串口 {self.port}: {str(e)}")
            logger.error(f"无法打开串口 {self.port}: {str(e)}")

    def stop(self):
        self.is_running = False
        if self.thread and self.thread is not threading.current_thread():
            self.thread.join(timeout=1.0)
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.close()
        logger.info(f"串口已关闭. 统计: 成功帧={self.frame_count}, "
                   f"校验失败={self.checksum_fail_count}")

    def _validate_frame(self, frame_data):
        """
        验证一帧数据是否有效
        
        使用异或校验值作为主要验证手段，帧尾作为辅助验证。
        帧尾的最后一个字节 (0xAA) 可能与下一帧帧头的第一个字节重叠，
        因此在连续帧紧密排列时，帧尾可能看起来不完整。
        
        验证策略：
        1. 计算异或校验值（帧头+数据的XOR），与接收到的校验字节比较
        2. 检查帧尾的第一个字节是否为 0x55
        3. 如果缓冲区有足够数据，检查帧尾的第二个字节是否为 0xAA
           或者该字节是否是下一帧帧头的开始（即 0xAA 后面跟着 0x55）
        
        Args:
            frame_data: 从帧头开始的至少43字节的数据
            
        Returns:
            (valid, frame_length): valid表示帧是否有效，frame_length表示应消耗的字节数
        """
        if len(frame_data) < self.FRAME_LEN_WITHOUT_TAIL:
            return (False, 0)
        
        # 计算异或校验值 (帧头 + 数据 = 42 bytes)
        calc_checksum = 0
        for b in frame_data[:self.FRAME_LEN_WITHOUT_TAIL - 1]:
            calc_checksum ^= b
        calc_checksum &= 0xFF
        
        recv_checksum = frame_data[self.FRAME_LEN_WITHOUT_TAIL - 1]
        
        # 异或校验值必须匹配
        if calc_checksum != recv_checksum:
            return (False, 0)
        
        # 异或校验值匹配，检查帧尾
        # 帧尾第一个字节 (pos 43) 必须是 0x55
        if len(frame_data) >= self.FRAME_LEN_WITHOUT_TAIL + 1:
            tail_byte_0 = frame_data[self.FRAME_LEN_WITHOUT_TAIL]
            if tail_byte_0 != self.FRAME_TAIL_BYTE_0:
                return (False, 0)
        
        # 帧尾第二个字节 (pos 44) 是 0xAA
        # 这个字节可能与下一帧帧头重叠
        # 如果缓冲区足够长，检查这个字节
        if len(frame_data) >= self.FRAME_LEN_WITHOUT_TAIL + 2:
            tail_byte_1 = frame_data[self.FRAME_LEN_WITHOUT_TAIL + 1]
            if tail_byte_1 == self.FRAME_TAIL_BYTE_1:
                # 正常情况：帧尾完整 55 AA
                return (True, self.FRAME_LEN)
            elif tail_byte_1 == self.FRAME_HEADER[0]:
                # 帧尾的 AA 与下一帧帧头的 AA 重叠
                # 实际帧长度 = 44 (帧头2 + 数据40 + 校验1 + 帧尾第一字节1)
                # 但为了简化处理，我们仍然消耗45字节（包含重叠的AA）
                # 因为下一帧的帧头查找会从正确的位置开始
                logger.debug(f"帧尾与下一帧帧头重叠: tail_byte_1=0x{tail_byte_1:02x}")
                return (True, self.FRAME_LEN_WITHOUT_TAIL + 1)  # 只消耗44字节，重叠的AA留给下一帧
            else:
                # 帧尾第二个字节既不是 AA 也不是下一帧帧头的开始
                logger.warning(f"帧尾第二字节异常: 0x{tail_byte_1:02x}")
                return (False, 0)
        
        # 缓冲区只有44字节（帧头+数据+校验+帧尾第一字节），等待更多数据
        # 但异或校验值已经匹配，帧尾第一字节也匹配，可以认为帧有效
        return (True, self.FRAME_LEN_WITHOUT_TAIL + 1)  # 暂时消耗44字节

    def _read_loop(self):
        buffer = bytearray()
        while self.is_running:
            try:
                if self.serial_port.in_waiting > 0:
                    data = self.serial_port.read(self.serial_port.in_waiting)
                    buffer.extend(data)
                    logger.debug(f"接收到 {len(data)} 字节, 缓冲区大小: {len(buffer)}, "
                               f"原始数据: {data.hex() if len(data) <= 80 else data[:80].hex() + '...'}")
                    
                    # 解析循环
                    while len(buffer) >= self.FRAME_LEN_WITHOUT_TAIL:
                        # 查找帧头
                        header_idx = buffer.find(self.FRAME_HEADER)
                        
                        if header_idx == -1:
                            # 没找到帧头，清空大部分无用数据，保留最后几个字节防止截断帧头
                            discarded = len(buffer) - (len(self.FRAME_HEADER)-1) if len(buffer) >= len(self.FRAME_HEADER) else len(buffer)
                            logger.debug(f"未找到帧头, 丢弃 {discarded} 字节")
                            buffer = buffer[-(len(self.FRAME_HEADER)-1):] if len(buffer) >= len(self.FRAME_HEADER) else buffer
                            break
                        
                        # 移除帧头之前的数据
                        if header_idx > 0:
                            discarded_bytes = buffer[:header_idx]
                            logger.debug(f"帧头前有 {header_idx} 字节垃圾数据: {discarded_bytes.hex()}")
                            buffer = buffer[header_idx:]
                        
                        # 需要至少45字节才能完整验证一帧
                        # 但如果缓冲区只有44字节，也可以尝试部分验证
                        if len(buffer) < self.FRAME_LEN_WITHOUT_TAIL + 1:
                            # 至少需要44字节（帧头2+数据40+校验1+帧尾第一字节1）
                            logger.debug(f"缓冲区长度 {len(buffer)} < 44, 等待更多数据")
                            break
                        
                        # 验证帧数据
                        valid, consume_len = self._validate_frame(buffer)
                        
                        if valid:
                            # 解析数据 (10个小端float)
                            data_bytes = buffer[len(self.FRAME_HEADER):len(self.FRAME_HEADER)+self.DATA_LEN]
                            try:
                                values = list(struct.unpack('<10f', data_bytes))
                                current_time = time.time()
                                self.frame_count += 1
                                logger.info(f"帧 #{self.frame_count} 解析成功: "
                                           f"values=[{', '.join(f'{v:.4f}' for v in values)}]")
                                self.data_received.emit(current_time, values)
                            except struct.error as e:
                                logger.error(f"数据解析错误: {e}, data_bytes={data_bytes.hex()}")
                            
                            # 移除已处理的帧
                            buffer = buffer[consume_len:]
                        else:
                            # 校验失败或帧尾不匹配，跳过当前帧头
                            self.checksum_fail_count += 1
                            logger.warning(f"帧验证失败 #{self.checksum_fail_count}: "
                                       f"跳过帧头字节 0x{buffer[0]:02x}, "
                                       f"帧数据={buffer[:min(len(buffer), 45)].hex()}")
                            buffer = buffer[1:]
                else:
                    time.sleep(0.001) # 避免CPU占用过高
            except Exception as e:
                if self.is_running:
                    self.error_occurred.emit(f"读取错误: {str(e)}")
                    logger.error(f"读取错误: {str(e)}")
                self.is_running = False
                if self.serial_port and self.serial_port.is_open:
                    self.serial_port.close()
                break
