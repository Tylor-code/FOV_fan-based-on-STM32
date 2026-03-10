#!/usr/bin/env python3
"""
POV旋转显示屏 - GIF图像发送程序
通过JDY-31蓝牙串口发送GIF图像数据到STM32

硬件配置:
- 20个WS2812 LED (PB0: 10个 + PA7: 10个) 排列成一列
- 72列分辨率 (一圈360度)
- JDY-31蓝牙模块连接USART1

使用方法:
1. 配对JDY-31蓝牙模块
2. 运行: python gif_sender.py <COM端口> <GIF文件>
   例如: python gif_sender.py COM5 image.gif
"""

import sys
import time
import serial
import struct
from PIL import Image
import numpy as np
import math

# 协议常量 (与STM32代码一致)
CMD_FRAME_START = 0xAA
CMD_FRAME_END = 0x55
CMD_SET_FRAME_COUNT = 0x01
CMD_SEND_FRAME = 0x02
CMD_PLAY = 0x03
CMD_STOP = 0x04
CMD_SET_FPS = 0x05

# 显示参数
LED_COUNT = 20      # LED数量
TOTAL_COLS = 72     # 一圈的列数
FRAME_SIZE = TOTAL_COLS * LED_COUNT * 3  # 每帧字节数 = 4320

# 蓝牙串口波特率 (JDY-31默认9600, 可配置为更高)
DEFAULT_BAUDRATE = 9600


def convert_to_polar(img, led_count=LED_COUNT, cols=TOTAL_COLS):
    """
    将图像转换为极坐标格式，适用于POV旋转显示

    Args:
        img: PIL Image对象
        led_count: LED数量 (半径方向)
        cols: 列数 (角度方向, 一圈的分辨率)

    Returns:
        numpy array, shape (cols, led_count, 3), dtype uint8
    """
    # 确保图像是RGB模式
    if img.mode != 'RGB':
        img = img.convert('RGB')

    # 获取图像尺寸
    width, height = img.size

    # 创建输出数组
    polar_data = np.zeros((cols, led_count, 3), dtype=np.uint8)

    # 图像中心
    cx, cy = width / 2, height / 2

    # 最大半径 (取图像短边的一半)
    max_radius = min(width, height) / 2

    # 将图像转换为numpy数组以加速处理
    img_array = np.array(img)

    # 对每一列(角度)和每一行(半径)采样
    for col in range(cols):
        # 计算角度 (0度在正上方, 顺时针旋转)
        angle = 2 * math.pi * col / cols - math.pi / 2

        for led in range(led_count):
            # 计算半径 (LED 0在中心, LED 19在边缘)
            # 注意: 你的LED排列是从内到外
            radius = (led + 0.5) / led_count * max_radius

            # 计算笛卡尔坐标
            x = int(cx + radius * math.cos(angle))
            y = int(cy + radius * math.sin(angle))

            # 边界检查
            if 0 <= x < width and 0 <= y < height:
                polar_data[col, led] = img_array[y, x]

    return polar_data


def process_gif(gif_path, led_count=LED_COUNT, cols=TOTAL_COLS, max_frames=1):
    """
    处理GIF文件，提取帧并转换为极坐标格式

    Args:
        gif_path: GIF文件路径
        led_count: LED数量
        cols: 列数
        max_frames: 最大帧数 (STM32内存有限)

    Returns:
        list of numpy arrays, 每个shape (cols, led_count, 3)
    """
    frames = []

    try:
        img = Image.open(gif_path)

        frame_idx = 0
        while frame_idx < max_frames:
            try:
                img.seek(frame_idx)
                # 获取当前帧
                frame = img.copy()

                # 转换为极坐标
                polar_frame = convert_to_polar(frame, led_count, cols)
                frames.append(polar_frame)

                frame_idx += 1
                print(f"处理帧 {frame_idx}")
            except EOFError:
                # 没有更多帧了
                break
    except Exception as e:
        print(f"处理GIF出错: {e}")
        return None

    if len(frames) == 0:
        print("未能提取任何帧")
        return None

    print(f"共处理 {len(frames)} 帧")
    return frames


def process_image(image_path, led_count=LED_COUNT, cols=TOTAL_COLS):
    """
    处理单张图片 (支持PNG, JPG, BMP等)

    Returns:
        list containing one numpy array
    """
    try:
        img = Image.open(image_path)
        polar_frame = convert_to_polar(img, led_count, cols)
        print("图片处理完成")
        return [polar_frame]
    except Exception as e:
        print(f"处理图片出错: {e}")
        return None


def frame_to_bytes(polar_frame):
    """
    将极坐标帧数据转换为字节流

    数据格式: [col0_led0_G, col0_led0_R, col0_led0_B, col0_led1_G, ... ]
    总大小: 72 * 20 * 3 = 4320 字节
    """
    data = bytearray()

    cols, leds, _ = polar_frame.shape

    for col in range(cols):
        for led in range(leds):
            r, g, b = polar_frame[col, led]
            # WS2812使用GRB格式
            data.append(g)
            data.append(r)
            data.append(b)

    return bytes(data)


def send_frame(ser, frame_idx, frame_data, chunk_delay=0.001):
    """
    发送单帧数据到STM32

    协议格式:
    [0xAA] [CMD_SEND_FRAME] [frame_idx_H] [frame_idx_L] [4320 bytes data] [0x55]

    Args:
        ser: 串口对象
        frame_idx: 帧索引
        frame_data: 帧数据 (4320字节)
        chunk_delay: 每个数据块之间的延迟(秒)
    """
    # 构建命令头
    header = bytes([
        CMD_FRAME_START,
        CMD_SEND_FRAME,
        (frame_idx >> 8) & 0xFF,
        frame_idx & 0xFF
    ])

    # 发送头部
    ser.write(header)
    time.sleep(0.01)

    # 分块发送数据 (蓝牙带宽有限)
    chunk_size = 60  # 每次发送60字节
    total_sent = 0

    for i in range(0, len(frame_data), chunk_size):
        chunk = frame_data[i:i+chunk_size]
        ser.write(chunk)
        total_sent += len(chunk)

        # 显示进度
        progress = total_sent * 100 // len(frame_data)
        print(f"\r发送进度: {progress}% ({total_sent}/{len(frame_data)})", end='')

        # 等待蓝牙传输
        time.sleep(chunk_delay)

    # 发送结束符
    ser.write(bytes([CMD_FRAME_END]))
    print()

    # 等待STM32处理
    time.sleep(0.1)


def send_play_command(ser):
    """发送播放命令"""
    cmd = bytes([CMD_FRAME_START, CMD_PLAY, CMD_FRAME_END])
    ser.write(cmd)
    print("发送播放命令")


def send_stop_command(ser):
    """发送停止命令"""
    cmd = bytes([CMD_FRAME_START, CMD_STOP, CMD_FRAME_END])
    ser.write(cmd)
    print("发送停止命令")


def send_frame_count(ser, count):
    """发送总帧数"""
    cmd = bytes([
        CMD_FRAME_START,
        CMD_SET_FRAME_COUNT,
        (count >> 8) & 0xFF,
        count & 0xFF,
        CMD_FRAME_END
    ])
    ser.write(cmd)
    print(f"设置总帧数: {count}")


def create_test_pattern():
    """创建测试图案 (彩虹圆环)"""
    size = 200
    img = Image.new('RGB', (size, size), (0, 0, 0))
    pixels = img.load()

    cx, cy = size // 2, size // 2

    for y in range(size):
        for x in range(size):
            dx, dy = x - cx, y - cy
            dist = math.sqrt(dx*dx + dy*dy)
            angle = math.atan2(dy, dx)

            # 彩虹颜色基于角度
            if dist < size // 2:
                hue = (angle + math.pi) / (2 * math.pi)  # 0-1
                # HSV to RGB (简化版)
                h = hue * 6
                c = 255
                x_val = c * (1 - abs(h % 2 - 1))

                if h < 1:
                    r, g, b = c, int(x_val), 0
                elif h < 2:
                    r, g, b = int(x_val), c, 0
                elif h < 3:
                    r, g, b = 0, c, int(x_val)
                elif h < 4:
                    r, g, b = 0, int(x_val), c
                elif h < 5:
                    r, g, b = int(x_val), 0, c
                else:
                    r, g, b = c, 0, int(x_val)

                # 亮度随半径变化
                brightness = 0.3 + 0.7 * (dist / (size // 2))
                r = int(r * brightness)
                g = int(g * brightness)
                b = int(b * brightness)

                pixels[x, y] = (r, g, b)

    return img


def main():
    if len(sys.argv) < 2:
        print("POV旋转显示屏 - GIF/图片发送程序")
        print("=" * 50)
        print("\n用法:")
        print(f"  {sys.argv[0]} <COM端口> [图片文件] [波特率]")
        print("\n示例:")
        print(f"  {sys.argv[0]} COM5 image.gif")
        print(f"  {sys.argv[0]} COM5 photo.png 115200")
        print(f"  {sys.argv[0]} COM5 --test  # 发送测试图案")
        print("\n支持格式: GIF, PNG, JPG, BMP")
        print(f"\n默认波特率: {DEFAULT_BAUDRATE}")
        print("(JDY-31可通过AT指令配置更高波特率)")
        return

    port = sys.argv[1]
    image_path = sys.argv[2] if len(sys.argv) > 2 else "--test"
    baudrate = int(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_BAUDRATE

    # 处理图像
    print(f"\n{'='*50}")
    print("POV旋转显示屏 - 图像发送")
    print(f"{'='*50}")

    if image_path == "--test":
        print("生成测试图案...")
        test_img = create_test_pattern()
        frames = [convert_to_polar(test_img)]
    elif image_path.lower().endswith('.gif'):
        print(f"处理GIF: {image_path}")
        frames = process_gif(image_path, max_frames=1)
    else:
        print(f"处理图片: {image_path}")
        frames = process_image(image_path)

    if frames is None or len(frames) == 0:
        print("图像处理失败!")
        return

    # 转换为字节数据
    frame_bytes = frame_to_bytes(frames[0])
    print(f"帧数据大小: {len(frame_bytes)} 字节")

    # 预览数据 (前几列)
    print("\n数据预览 (第1列前5个LED的RGB值):")
    for led in range(5):
        g = frame_bytes[led * 3]
        r = frame_bytes[led * 3 + 1]
        b = frame_bytes[led * 3 + 2]
        print(f"  LED{led}: R={r:3d} G={g:3d} B={b:3d}")

    # 连接蓝牙串口
    print(f"\n连接蓝牙串口: {port} @ {baudrate}bps")
    try:
        ser = serial.Serial(port, baudrate, timeout=1)
        time.sleep(1)  # 等待蓝牙连接稳定
        print("连接成功!")
    except Exception as e:
        print(f"连接失败: {e}")
        return

    try:
        # 发送停止命令 (确保设备处于就绪状态)
        print("\n准备发送...")
        send_stop_command(ser)
        time.sleep(0.5)

        # 设置帧数
        send_frame_count(ser, 1)
        time.sleep(0.2)

        # 发送帧数据
        print("\n开始发送帧数据...")
        print(f"预计耗时: {len(frame_bytes) / (baudrate / 10) * 1.2:.1f} 秒")

        start_time = time.time()
        send_frame(ser, 0, frame_bytes, chunk_delay=0.002)
        elapsed = time.time() - start_time

        print(f"\n发送完成! 耗时: {elapsed:.1f} 秒")
        print(f"实际速率: {len(frame_bytes) / elapsed:.0f} 字节/秒")

        # 发送播放命令
        time.sleep(0.5)
        send_play_command(ser)

        print("\n图像已发送，设备应开始显示。")
        print("按 Ctrl+C 退出...")

        # 保持连接，监听响应
        while True:
            if ser.in_waiting:
                resp = ser.read(ser.in_waiting)
                print(f"收到响应: {resp.hex()}")
            time.sleep(0.1)

    except KeyboardInterrupt:
        print("\n用户中断")
    finally:
        send_stop_command(ser)
        ser.close()
        print("连接已关闭")


if __name__ == "__main__":
    main()
