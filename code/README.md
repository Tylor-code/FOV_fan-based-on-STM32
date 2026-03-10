# POV LED Cylinder Display

基于 `STM32F103C8T6`、`WS2812` 灯带、霍尔传感器和蓝牙串口的旋转 POV 圆柱显示项目。

项目包含三部分：

- `2/`：STM32 固件工程
- `AndroidApp1/`：Android 蓝牙控制应用
- `2/gif_sender.py`、`2/gif_sender_gui.py`：PC 端图片/GIF 发送工具

## 项目简介

该项目通过霍尔传感器检测旋转周期，将一帧展开后的圆柱面图像按列同步输出到 LED 灯带，在旋转过程中形成稳定的视觉暂留图像。

从现有代码可以确认：

- 固件目标芯片为 `STM32F103C8T6`
- 图像显示协议为 `72 列 x 20 像素 x RGB`
- 单帧数据大小为 `4320` 字节
- 通信链路为蓝牙串口，默认对接 `JDY-31` 一类 SPP 模块
- 固件当前只缓存 `1` 帧图像，适合静态图或由上位机循环发送
- 无有效图像帧时，固件会回退到内置时钟/倒计时显示逻辑

## 仓库结构

```text
.
├─ 2/
│  ├─ Core/
│  ├─ Drivers/
│  ├─ MDK-ARM/
│  ├─ 2.ioc
│  ├─ gif_sender.py
│  └─ gif_sender_gui.py
└─ AndroidApp1/
   ├─ MainActivity.cs
   ├─ BluetoothHelper.cs
   ├─ ImageProcessor.cs
   ├─ POVProtocol.cs
   └─ Resources/
```

## 硬件概要

根据工程配置，当前固件使用的关键引脚如下：

- `PB13`：霍尔传感器输入，外部中断触发
- `PB6 / PB7`：`USART1 TX/RX`，用于蓝牙串口通信
- `PA6 / PA7 / PB0`：`TIM3` 输出，用于驱动 WS2812

从固件逻辑看：

- `PB0` 上 `10` 颗 LED
- `PA7` 上 `10` 颗 LED
- 这 `20` 颗 LED 组成图像显示的垂直像素区域
- `PA6` 上额外 `7` 颗 LED 用于辅助字符/状态显示

## 通信协议

固件和 Android / Python 工具使用同一套串口协议：

- 帧起始：`0xAA`
- 帧结束：`0x55`
- `0x01`：设置帧数
- `0x02`：发送帧数据
- `0x03`：开始播放
- `0x04`：停止播放
- `0x05`：设置 FPS

单帧数据格式：

```text
[0xAA] [0x02] [frame_idx_H] [frame_idx_L] [4320 bytes frame data] [0x55]
```

像素顺序为列优先：

```text
[col][led][G,R,B]
```

其中：

- 共 `72` 列
- 每列 `20` 个 LED
- WS2812 使用 `GRB` 字节顺序

## 构建方式

### 1. STM32 固件

- CubeMX 工程：`2/2.ioc`
- Keil 工程：`2/MDK-ARM/2.uvprojx`

固件依赖 `STM32Cube FW_F1 V1.8.6`，工程里已经包含 `Drivers/` 目录。

### 2. Android 应用

Android 端项目位于 `AndroidApp1/`，当前目标框架为：

- `.NET 9 for Android`
- `TargetFramework: net9.0-android`

可在项目目录执行：

```bash
dotnet build -c Debug
```

### 3. Python 工具

`2/` 目录下提供了命令行和 GUI 两个发送工具，依赖：

- `pyserial`
- `pillow`
- `numpy`
- `tkinter`（GUI 版本）

示例：

```bash
python gif_sender.py COM5 image.png 115200
```

## 当前限制

- MCU 端当前只保存 `1` 帧图像，不适合直接在设备端缓存长 GIF
- Android 应用当前主要完成蓝牙连接、图片预览和单帧发送
- Python 工具具备图片/GIF 处理能力，但仓库里暂未整理依赖清单
- 仓库当前包含较多构建产物和临时文件，不适合直接公开

## 开源前建议

建议在正式公开前补充以下内容：

- 增加根目录 `LICENSE`
- 增加根目录 `.gitignore`
- 清理 `bin/`、`obj/`、`__pycache__/`、`MDK-ARM/2/` 等构建产物
- 清理 `*.csproj.user`、`*.uvoptx`、已生成的 `apk` 等本地环境文件
- 将 Android 包名 `com.companyname.AndroidApp1` 改成你自己的正式标识

## 许可证说明

仓库中的 `Drivers/` 目录包含 ST 官方库及其许可证文件；你自己的业务代码建议单独选择一个开源许可证并在仓库根目录补充说明。
