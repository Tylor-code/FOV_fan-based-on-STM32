#!/usr/bin/env python3
"""
圆柱面POV旋转显示屏 - 图像/GIF发送工具 (带GUI)
通过JDY-31蓝牙串口发送GIF/图片到STM32 POV显示屏

硬件配置:
- 20个WS2812 LED 竖直排列
- 竖直转轴旋转，形成圆柱面显示
- 72列分辨率 (一圈360度)

图像映射:
- 图片宽度 -> 圆周方向 (72列)
- 图片高度 -> LED高度方向 (20个LED)
"""

import sys
import os
import time
import threading
import serial
import serial.tools.list_ports
from PIL import Image, ImageTk
import numpy as np

# GUI库
try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
except ImportError:
    print("需要安装tkinter")
    sys.exit(1)

# 协议常量
CMD_FRAME_START = 0xAA
CMD_FRAME_END = 0x55
CMD_SET_FRAME_COUNT = 0x01
CMD_SEND_FRAME = 0x02
CMD_PLAY = 0x03
CMD_STOP = 0x04
CMD_SET_FPS = 0x05

# 显示参数
LED_COUNT = 20      # LED数量 (高度方向)
TOTAL_COLS = 72     # 列数 (圆周方向)
FRAME_SIZE = TOTAL_COLS * LED_COUNT * 3  # 每帧字节数 = 4320


class POVSenderApp:
    def __init__(self, root):
        self.root = root
        self.root.title("圆柱面POV显示屏 - GIF/图片发送工具")
        self.root.geometry("900x700")
        self.root.resizable(True, True)

        self.serial_port = None
        self.current_image = None
        self.gif_frames = []        # GIF所有帧
        self.cylinder_frames = []   # 转换后的圆柱面数据
        self.current_frame_idx = 0
        self.sending = False
        self.gif_playing = False    # GIF预览播放状态

        self.create_widgets()
        self.refresh_ports()

    def create_widgets(self):
        # 主框架
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky="nsew")
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)

        # === 串口设置区域 ===
        port_frame = ttk.LabelFrame(main_frame, text="蓝牙串口设置", padding="5")
        port_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)

        ttk.Label(port_frame, text="COM端口:").grid(row=0, column=0, padx=5)
        self.port_combo = ttk.Combobox(port_frame, width=15, state="readonly")
        self.port_combo.grid(row=0, column=1, padx=5)

        ttk.Button(port_frame, text="刷新", command=self.refresh_ports).grid(row=0, column=2, padx=5)

        ttk.Label(port_frame, text="波特率:").grid(row=0, column=3, padx=5)
        self.baud_combo = ttk.Combobox(port_frame, width=10, state="readonly",
                                        values=["9600", "19200", "38400", "57600", "115200"])
        self.baud_combo.set("9600")
        self.baud_combo.grid(row=0, column=4, padx=5)

        self.connect_btn = ttk.Button(port_frame, text="连接", command=self.toggle_connection)
        self.connect_btn.grid(row=0, column=5, padx=10)

        self.status_label = ttk.Label(port_frame, text="未连接", foreground="red")
        self.status_label.grid(row=0, column=6, padx=10)

        # === 图片区域 ===
        image_frame = ttk.LabelFrame(main_frame, text="图片预览", padding="5")
        image_frame.grid(row=1, column=0, sticky="nsew", pady=5, padx=5)
        main_frame.rowconfigure(1, weight=1)
        main_frame.columnconfigure(0, weight=1)

        # 原图预览
        preview_left = ttk.Frame(image_frame)
        preview_left.grid(row=0, column=0, padx=10)

        ttk.Label(preview_left, text="原图:").pack()
        self.original_canvas = tk.Canvas(preview_left, width=200, height=150, bg="black")
        self.original_canvas.pack(pady=5)

        # GIF帧信息
        self.frame_info_label = ttk.Label(preview_left, text="")
        self.frame_info_label.pack()

        # 圆柱面展开预览
        preview_right = ttk.Frame(image_frame)
        preview_right.grid(row=0, column=1, padx=10)

        ttk.Label(preview_right, text="圆柱面展开图 (72列×20行):").pack()
        self.cylinder_canvas = tk.Canvas(preview_right, width=360, height=100, bg="black")
        self.cylinder_canvas.pack(pady=5)

        # 圆柱面3D预览
        ttk.Label(preview_right, text="圆柱面效果预览:").pack()
        self.preview_3d_canvas = tk.Canvas(preview_right, width=200, height=120, bg="black")
        self.preview_3d_canvas.pack(pady=5)

        # 按钮区域
        btn_frame = ttk.Frame(image_frame)
        btn_frame.grid(row=1, column=0, columnspan=2, pady=10)

        ttk.Button(btn_frame, text="选择图片/GIF", command=self.select_image).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="生成测试图案", command=self.generate_test).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="生成彩虹", command=self.generate_rainbow).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="生成文字", command=self.generate_text).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="生成数字0-9", command=self.generate_numbers).pack(side="left", padx=5)

        # === 控制区域 ===
        control_frame = ttk.LabelFrame(main_frame, text="控制", padding="5")
        control_frame.grid(row=1, column=1, sticky="nsew", pady=5, padx=5)
        main_frame.columnconfigure(1, weight=0)

        # 亮度控制
        ttk.Label(control_frame, text="亮度:").grid(row=0, column=0, sticky="w")
        self.brightness_scale = ttk.Scale(control_frame, from_=5, to=100, orient="horizontal", length=150)
        self.brightness_scale.set(30)
        self.brightness_scale.grid(row=0, column=1, sticky="ew", padx=5)
        self.brightness_label = ttk.Label(control_frame, text="30%")
        self.brightness_label.grid(row=0, column=2)
        self.brightness_scale.configure(command=self.update_brightness_label)

        # GIF帧选择
        ttk.Label(control_frame, text="GIF帧:").grid(row=1, column=0, sticky="w", pady=5)
        self.frame_scale = ttk.Scale(control_frame, from_=0, to=0, orient="horizontal", length=150,
                                      command=self.on_frame_change)
        self.frame_scale.grid(row=1, column=1, sticky="ew", padx=5)
        self.frame_label = ttk.Label(control_frame, text="0/0")
        self.frame_label.grid(row=1, column=2)

        # 发送模式
        ttk.Label(control_frame, text="发送模式:").grid(row=2, column=0, sticky="w", pady=5)
        self.send_mode = tk.StringVar(value="current")
        ttk.Radiobutton(control_frame, text="当前帧", variable=self.send_mode,
                        value="current").grid(row=2, column=1, sticky="w")
        ttk.Radiobutton(control_frame, text="循环发送GIF", variable=self.send_mode,
                        value="loop").grid(row=3, column=1, sticky="w")

        # GIF播放速度
        ttk.Label(control_frame, text="GIF速度(ms):").grid(row=4, column=0, sticky="w", pady=5)
        self.gif_speed = ttk.Entry(control_frame, width=8)
        self.gif_speed.insert(0, "100")
        self.gif_speed.grid(row=4, column=1, sticky="w", padx=5)

        # 发送按钮
        self.send_btn = ttk.Button(control_frame, text="发送图片", command=self.send_image, state="disabled")
        self.send_btn.grid(row=5, column=0, columnspan=3, pady=10, sticky="ew")

        # 播放/停止按钮
        play_frame = ttk.Frame(control_frame)
        play_frame.grid(row=6, column=0, columnspan=3, pady=5)

        self.play_btn = ttk.Button(play_frame, text="播放", command=self.send_play, state="disabled")
        self.play_btn.pack(side="left", padx=5)

        self.stop_btn = ttk.Button(play_frame, text="停止", command=self.send_stop, state="disabled")
        self.stop_btn.pack(side="left", padx=5)

        self.loop_btn = ttk.Button(play_frame, text="循环发送GIF", command=self.start_gif_loop, state="disabled")
        self.loop_btn.pack(side="left", padx=5)

        # 进度条
        ttk.Label(control_frame, text="发送进度:").grid(row=7, column=0, sticky="w", pady=10)
        self.progress = ttk.Progressbar(control_frame, orient="horizontal", length=150, mode="determinate")
        self.progress.grid(row=7, column=1, columnspan=2, sticky="ew", pady=10)

        self.progress_label = ttk.Label(control_frame, text="0%")
        self.progress_label.grid(row=8, column=0, columnspan=3)

        # === 日志区域 ===
        log_frame = ttk.LabelFrame(main_frame, text="日志", padding="5")
        log_frame.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=5)
        main_frame.rowconfigure(2, weight=1)

        self.log_text = tk.Text(log_frame, height=8, state="disabled")
        self.log_text.grid(row=0, column=0, sticky="nsew")
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)

        scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=scrollbar.set)

    def log(self, message):
        """添加日志"""
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"{time.strftime('%H:%M:%S')} - {message}\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def update_brightness_label(self, value):
        self.brightness_label.configure(text=f"{int(float(value))}%")

    def on_frame_change(self, value):
        """GIF帧切换"""
        idx = int(float(value))
        if 0 <= idx < len(self.gif_frames):
            self.current_frame_idx = idx
            self.frame_label.configure(text=f"{idx+1}/{len(self.gif_frames)}")
            self.show_frame_preview(idx)

    def refresh_ports(self):
        """刷新可用串口列表"""
        ports = [port.device for port in serial.tools.list_ports.comports()]
        self.port_combo['values'] = ports
        if ports:
            self.port_combo.set(ports[0])
        self.log(f"找到 {len(ports)} 个串口")

    def toggle_connection(self):
        if self.serial_port and self.serial_port.is_open:
            self.disconnect()
        else:
            self.connect()

    def connect(self):
        port = self.port_combo.get()
        baud = int(self.baud_combo.get())

        try:
            self.serial_port = serial.Serial(port, baud, timeout=1)
            time.sleep(0.5)
            self.status_label.configure(text="已连接", foreground="green")
            self.connect_btn.configure(text="断开")
            self.send_btn.configure(state="normal")
            self.play_btn.configure(state="normal")
            self.stop_btn.configure(state="normal")
            self.loop_btn.configure(state="normal")
            self.log(f"已连接到 {port} @ {baud}bps")
        except Exception as e:
            messagebox.showerror("连接错误", str(e))
            self.log(f"连接失败: {e}")

    def disconnect(self):
        if self.serial_port:
            self.serial_port.close()
            self.serial_port = None
        self.status_label.configure(text="未连接", foreground="red")
        self.connect_btn.configure(text="连接")
        self.send_btn.configure(state="disabled")
        self.play_btn.configure(state="disabled")
        self.stop_btn.configure(state="disabled")
        self.loop_btn.configure(state="disabled")
        self.log("已断开连接")

    def select_image(self):
        filetypes = [
            ("图片文件", "*.png;*.jpg;*.jpeg;*.gif;*.bmp"),
            ("GIF文件", "*.gif"),
            ("所有文件", "*.*")
        ]
        filepath = filedialog.askopenfilename(filetypes=filetypes)
        if filepath:
            self.load_image(filepath)

    def load_image(self, filepath):
        """加载并处理图片/GIF"""
        try:
            img = Image.open(filepath)
            self.gif_frames = []
            self.cylinder_frames = []

            # 检查是否是GIF
            if hasattr(img, 'n_frames') and img.n_frames > 1:
                self.log(f"加载GIF: {os.path.basename(filepath)}, {img.n_frames}帧")

                # 提取所有帧
                for frame_idx in range(img.n_frames):
                    img.seek(frame_idx)
                    frame = img.copy()
                    if frame.mode != 'RGB':
                        frame = frame.convert('RGB')
                    self.gif_frames.append(frame)

                    # 转换为圆柱面数据
                    cylinder_data = self.convert_to_cylinder(frame)
                    self.cylinder_frames.append(cylinder_data)

                # 更新帧滑块
                self.frame_scale.configure(to=len(self.gif_frames)-1)
                self.frame_scale.set(0)
                self.frame_label.configure(text=f"1/{len(self.gif_frames)}")
                self.frame_info_label.configure(text=f"GIF: {len(self.gif_frames)}帧")
            else:
                # 单张图片
                if img.mode != 'RGB':
                    img = img.convert('RGB')
                self.gif_frames = [img]
                cylinder_data = self.convert_to_cylinder(img)
                self.cylinder_frames = [cylinder_data]

                self.frame_scale.configure(to=0)
                self.frame_scale.set(0)
                self.frame_label.configure(text="1/1")
                self.frame_info_label.configure(text=f"图片: {img.size[0]}x{img.size[1]}")

            self.current_frame_idx = 0
            self.show_frame_preview(0)
            self.log(f"加载完成，共{len(self.gif_frames)}帧")

        except Exception as e:
            messagebox.showerror("加载错误", str(e))
            self.log(f"加载图片失败: {e}")

    def convert_to_cylinder(self, img):

        # 缩放图片到目标尺寸
        img_resized = img.resize((TOTAL_COLS, LED_COUNT), Image.Resampling.LANCZOS)
        img_array = np.array(img_resized)

        # 转置为 (列, 行, 颜色)
        cylinder_data = np.transpose(img_array, (1, 0, 2))

        return cylinder_data

    def show_frame_preview(self, frame_idx):
        """显示帧预览"""
        if frame_idx >= len(self.gif_frames):
            return

        img = self.gif_frames[frame_idx]
        cylinder_data = self.cylinder_frames[frame_idx]

        # 显示原图
        preview = img.copy()
        preview.thumbnail((200, 150))
        self.original_photo = ImageTk.PhotoImage(preview)
        self.original_canvas.delete("all")
        self.original_canvas.create_image(100, 75, image=self.original_photo)

        # 显示圆柱面展开图
        self.show_cylinder_preview(cylinder_data)

        # 显示3D预览
        self.show_3d_preview(cylinder_data)

    def show_cylinder_preview(self, cylinder_data):
        """显示圆柱面展开图"""
        # 创建展开图 (放大5倍显示)
        scale = 5
        preview = Image.new('RGB', (TOTAL_COLS * scale, LED_COUNT * scale))
        pixels = preview.load()

        for col in range(TOTAL_COLS):
            for led in range(LED_COUNT):
                r, g, b = cylinder_data[col, led]
                for dx in range(scale):
                    for dy in range(scale):
                        pixels[col * scale + dx, led * scale + dy] = (r, g, b)

        self.cylinder_photo = ImageTk.PhotoImage(preview)
        self.cylinder_canvas.delete("all")
        self.cylinder_canvas.create_image(180, 50, image=self.cylinder_photo)

    def show_3d_preview(self, cylinder_data):
        """显示简化的圆柱面3D效果预览"""
        import math

        width, height = 200, 120
        preview = Image.new('RGB', (width, height), (20, 20, 20))
        pixels = preview.load()

        cx, cy = width // 2, height // 2
        radius = 60
        led_height = 80

        # 绘制圆柱面（简化的侧视图）
        for x in range(width):
            # 计算对应的角度
            dx = x - cx
            if abs(dx) <= radius:
                # 在圆柱面可见范围内
                angle = math.asin(dx / radius)  # -pi/2 到 pi/2
                col = int((angle / math.pi + 0.5) * TOTAL_COLS) % TOTAL_COLS

                # 绘制这一列的LED
                for led in range(LED_COUNT):
                    y = int(cy - led_height/2 + led * led_height / LED_COUNT)
                    if 0 <= y < height:
                        r, g, b = cylinder_data[col, led]
                        # 应用简单的光照效果
                        shade = 0.5 + 0.5 * math.cos(angle)
                        r = int(r * shade)
                        g = int(g * shade)
                        b = int(b * shade)
                        pixels[x, y] = (r, g, b)

        self.preview_3d_photo = ImageTk.PhotoImage(preview)
        self.preview_3d_canvas.delete("all")
        self.preview_3d_canvas.create_image(100, 60, image=self.preview_3d_photo)

    def generate_test(self):
        """生成测试图案 - 彩色条纹"""
        img = Image.new('RGB', (TOTAL_COLS, LED_COUNT))
        pixels = img.load()

        colors = [
            (255, 0, 0),    # 红
            (255, 128, 0),  # 橙
            (255, 255, 0),  # 黄
            (0, 255, 0),    # 绿
            (0, 255, 255),  # 青
            (0, 0, 255),    # 蓝
            (128, 0, 255),  # 紫
            (255, 0, 128),  # 粉
        ]

        stripe_width = TOTAL_COLS // len(colors)

        for x in range(TOTAL_COLS):
            color_idx = x // stripe_width
            if color_idx >= len(colors):
                color_idx = len(colors) - 1
            color = colors[color_idx]

            for y in range(LED_COUNT):
                pixels[x, y] = color

        self.gif_frames = [img]
        self.cylinder_frames = [self.convert_to_cylinder(img)]
        self.frame_scale.configure(to=0)
        self.frame_label.configure(text="1/1")
        self.frame_info_label.configure(text="测试图案")
        self.show_frame_preview(0)
        self.log("生成彩色条纹测试图案")

    def generate_rainbow(self):
        """生成彩虹渐变"""
        img = Image.new('RGB', (TOTAL_COLS, LED_COUNT))
        pixels = img.load()

        for x in range(TOTAL_COLS):
            hue = x / TOTAL_COLS
            r, g, b = self.hsv_to_rgb(hue, 1.0, 1.0)

            for y in range(LED_COUNT):
                # 亮度随高度渐变
                brightness = 0.3 + 0.7 * (1 - y / LED_COUNT)
                pixels[x, y] = (int(r * brightness), int(g * brightness), int(b * brightness))

        self.gif_frames = [img]
        self.cylinder_frames = [self.convert_to_cylinder(img)]
        self.frame_scale.configure(to=0)
        self.frame_label.configure(text="1/1")
        self.frame_info_label.configure(text="彩虹渐变")
        self.show_frame_preview(0)
        self.log("生成彩虹渐变图案")

    def generate_text(self):
        """生成文字图案"""
        try:
            from PIL import ImageDraw, ImageFont
        except:
            self.log("需要PIL的ImageDraw模块")
            return

        # 创建较大的图像然后缩放
        scale = 4
        img = Image.new('RGB', (TOTAL_COLS * scale, LED_COUNT * scale), (0, 0, 0))
        draw = ImageDraw.Draw(img)

        try:
            font = ImageFont.truetype("arial.ttf", 40)
        except:
            font = ImageFont.load_default()

        text = "HELLO"
        # 获取文字边界框
        bbox = draw.textbbox((0, 0), text, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]

        x = (TOTAL_COLS * scale - text_width) // 2
        y = (LED_COUNT * scale - text_height) // 2

        draw.text((x, y), text, fill=(255, 255, 0), font=font)

        # 缩放到目标尺寸
        img = img.resize((TOTAL_COLS, LED_COUNT), Image.Resampling.LANCZOS)

        self.gif_frames = [img]
        self.cylinder_frames = [self.convert_to_cylinder(img)]
        self.frame_scale.configure(to=0)
        self.frame_label.configure(text="1/1")
        self.frame_info_label.configure(text="文字图案")
        self.show_frame_preview(0)
        self.log("生成文字图案 'HELLO'")

    def generate_numbers(self):
        """生成360°均匀分布的0-9数字"""
        try:
            from PIL import ImageDraw, ImageFont
        except:
            self.log("需要PIL的ImageDraw模块")
            return

        # 创建图像 - 使用更高分辨率以充分利用20个LED
        # 放大倍数提高到20，字体也相应增大
        scale = 20
        temp_img = Image.new('RGB', (TOTAL_COLS * scale, LED_COUNT * scale), (0, 0, 0))
        draw = ImageDraw.Draw(temp_img)
        
        # 尝试加载字体 - 字体大小增大以充分利用LED高度
        font_size = int(LED_COUNT * scale * 0.9)  # 使用90%的LED高度
        try:
            font = ImageFont.truetype("arial.ttf", font_size)
        except:
            try:
                font = ImageFont.truetype("C:\\Windows\\Fonts\\arial.ttf", font_size)
            except:
                try:
                    # 尝试使用粗体Arial以便更清晰
                    font = ImageFont.truetype("C:\\Windows\\Fonts\\arialbd.ttf", font_size)
                except:
                    font = ImageFont.load_default()
        
        # 定义彩虹颜色
        colors = [
            (255, 0, 0),      # 0 - 红色
            (255, 128, 0),    # 1 - 橙色
            (255, 255, 0),    # 2 - 黄色
            (128, 255, 0),    # 3 - 黄绿
            (0, 255, 0),      # 4 - 绿色
            (0, 255, 128),    # 5 - 青绿
            (0, 255, 255),    # 6 - 青色
            (0, 128, 255),    # 7 - 蓝色
            (128, 0, 255),    # 8 - 紫色
            (255, 0, 255),    # 9 - 粉色
        ]
        
        for i in range(10):
            # 计算数字的位置（中心位置）
            center_col = int((i + 0.5) * TOTAL_COLS / 10) * scale
            
            # 绘制数字
            text = str(i)
            
            # 获取文字边界框
            bbox = draw.textbbox((0, 0), text, font=font)
            text_width = bbox[2] - bbox[0]
            text_height = bbox[3] - bbox[1]
            
            # 居中绘制 - 垂直方向充分利用整个LED高度
            x = center_col - text_width // 2
            y = (LED_COUNT * scale - text_height) // 2
            
            # 使用对应的彩虹颜色
            draw.text((x, y), text, fill=colors[i], font=font)
        
        # 缩放到目标尺寸 - 使用高质量插值算法
        img = temp_img.resize((TOTAL_COLS, LED_COUNT), Image.Resampling.LANCZOS)
        
        self.gif_frames = [img]
        self.cylinder_frames = [self.convert_to_cylinder(img)]
        self.frame_scale.configure(to=0)
        self.frame_label.configure(text="1/1")
        self.frame_info_label.configure(text="数字0-9(360°均匀分布)")
        self.show_frame_preview(0)
        self.log("生成数字0-9图案，360°圆周均匀分布")

    def hsv_to_rgb(self, h, s, v):
        """HSV转RGB"""
        import colorsys
        r, g, b = colorsys.hsv_to_rgb(h, s, v)
        return int(r * 255), int(g * 255), int(b * 255)

    def frame_to_bytes(self, frame_idx):
        """将帧数据转换为字节流"""
        if frame_idx >= len(self.cylinder_frames):
            return None

        cylinder_data = self.cylinder_frames[frame_idx]
        brightness = self.brightness_scale.get() / 100.0
        data = bytearray()

        for col in range(TOTAL_COLS):
            for led in range(LED_COUNT):
                r, g, b = cylinder_data[col, led]
                # 应用亮度
                r = int(r * brightness)
                g = int(g * brightness)
                b = int(b * brightness)
                # WS2812 GRB格式
                data.append(g)
                data.append(r)
                data.append(b)

        return bytes(data)

    def send_image(self):
        """发送图片数据"""
        if len(self.cylinder_frames) == 0:
            messagebox.showwarning("警告", "请先加载图片")
            return

        if not self.serial_port or not self.serial_port.is_open:
            messagebox.showwarning("警告", "请先连接蓝牙")
            return

        if self.sending:
            return

        threading.Thread(target=self._send_thread, daemon=True).start()

    def _send_thread(self):
        """发送线程"""
        self.sending = True
        self.send_btn.configure(state="disabled")

        try:
            frame_data = self.frame_to_bytes(self.current_frame_idx)
            self.log(f"开始发送帧{self.current_frame_idx + 1}, {len(frame_data)}字节...")

            # 发送停止命令
            self.serial_port.write(bytes([CMD_FRAME_START, CMD_STOP, CMD_FRAME_END]))
            time.sleep(0.3)

            # 发送帧数
            self.serial_port.write(bytes([
                CMD_FRAME_START,
                CMD_SET_FRAME_COUNT,
                0, 1,
                CMD_FRAME_END
            ]))
            time.sleep(0.1)

            # 发送帧数据
            header = bytes([
                CMD_FRAME_START,
                CMD_SEND_FRAME,
                0, 0
            ])
            self.serial_port.write(header)
            time.sleep(0.01)

            # 分块发送
            chunk_size = 60
            total_sent = 0

            for i in range(0, len(frame_data), chunk_size):
                chunk = frame_data[i:i+chunk_size]
                self.serial_port.write(chunk)
                total_sent += len(chunk)

                progress = total_sent * 100 // len(frame_data)
                self.root.after(0, self.update_progress, progress)

                time.sleep(0.002)

            # 发送结束符
            self.serial_port.write(bytes([CMD_FRAME_END]))
            time.sleep(0.3)

            # 发送播放命令
            self.serial_port.write(bytes([CMD_FRAME_START, CMD_PLAY, CMD_FRAME_END]))

            self.root.after(0, self.update_progress, 100)
            self.log("发送完成!")

        except Exception as e:
            self.log(f"发送错误: {e}")

        finally:
            self.sending = False
            self.root.after(0, lambda: self.send_btn.configure(state="normal"))

    def start_gif_loop(self):
        """开始循环发送GIF"""
        if len(self.cylinder_frames) <= 1:
            messagebox.showinfo("提示", "需要GIF文件（多帧）才能循环发送")
            return

        if self.gif_playing:
            self.gif_playing = False
            self.loop_btn.configure(text="循环发送GIF")
            self.log("停止GIF循环")
        else:
            self.gif_playing = True
            self.loop_btn.configure(text="停止循环")
            threading.Thread(target=self._gif_loop_thread, daemon=True).start()
            self.log("开始GIF循环发送")

    def _gif_loop_thread(self):
        """GIF循环发送线程"""
        frame_idx = 0

        try:
            speed_ms = int(self.gif_speed.get())
        except:
            speed_ms = 100

        while self.gif_playing and self.serial_port and self.serial_port.is_open:
            try:
                frame_data = self.frame_to_bytes(frame_idx)

                # 发送帧
                header = bytes([
                    CMD_FRAME_START,
                    CMD_SEND_FRAME,
                    0, 0
                ])
                self.serial_port.write(header)

                chunk_size = 60
                for i in range(0, len(frame_data), chunk_size):
                    chunk = frame_data[i:i+chunk_size]
                    self.serial_port.write(chunk)
                    time.sleep(0.001)

                self.serial_port.write(bytes([CMD_FRAME_END]))

                # 更新UI
                self.root.after(0, lambda idx=frame_idx: self.frame_scale.set(idx))

                frame_idx = (frame_idx + 1) % len(self.cylinder_frames)

                # 等待指定时间
                time.sleep(speed_ms / 1000.0)

            except Exception as e:
                self.root.after(0, lambda: self.log(f"GIF循环错误: {e}"))
                break

        self.gif_playing = False
        self.root.after(0, lambda: self.loop_btn.configure(text="循环发送GIF"))

    def update_progress(self, value):
        self.progress['value'] = value
        self.progress_label.configure(text=f"{value}%")

    def send_play(self):
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.write(bytes([CMD_FRAME_START, CMD_PLAY, CMD_FRAME_END]))
            self.log("发送播放命令")

    def send_stop(self):
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.write(bytes([CMD_FRAME_START, CMD_STOP, CMD_FRAME_END]))
            self.log("发送停止命令")

    def on_closing(self):
        self.gif_playing = False
        if self.serial_port:
            self.serial_port.close()
        self.root.destroy()


def main():
    root = tk.Tk()
    app = POVSenderApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    root.mainloop()


if __name__ == "__main__":
    main()
