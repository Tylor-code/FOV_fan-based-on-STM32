/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.c
  * @brief          : Main program body
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2025 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* USER CODE END Header */
/* Includes ------------------------------------------------------------------*/
#include "main.h"
#include "dma.h"
#include "tim.h"
#include "usart.h"
#include "gpio.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */
#include <stdint.h>
#include <string.h>
#include "usart.h"
#include "video_data.h"

// DWT寄存器定义 - 用于精确计时
#ifndef DWT
  #define DWT_BASE            (0xE0001000UL)
  #define DWT                 ((DWT_Type *)DWT_BASE)
  typedef struct {
    volatile uint32_t CTRL;
    volatile uint32_t CYCCNT;
    volatile uint32_t CPICNT;
    volatile uint32_t EXCCNT;
    volatile uint32_t SLEEPCNT;
    volatile uint32_t LSUCNT;
    volatile uint32_t FOLDCNT;
    volatile uint32_t PCSR;
  } DWT_Type;
#endif

#ifndef CoreDebug
  #define CoreDebug_BASE      (0xE000EDF0UL)
  #define CoreDebug           ((CoreDebug_Type *)CoreDebug_BASE)
  typedef struct {
    volatile uint32_t DHCSR;
    volatile uint32_t DCRSR;
    volatile uint32_t DCRDR;
    volatile uint32_t DEMCR;
  } CoreDebug_Type;
#endif

#ifndef DWT_CTRL_CYCCNTENA_Msk
  #define DWT_CTRL_CYCCNTENA_Msk    (1UL << 0)
#endif

#ifndef CoreDebug_DEMCR_TRCENA_Msk
  #define CoreDebug_DEMCR_TRCENA_Msk (1UL << 24)
#endif
/* USER CODE END Includes */

/* Private typedef -----------------------------------------------------------*/
/* USER CODE BEGIN PTD */

/* USER CODE END PTD */

/* Private define ------------------------------------------------------------*/
/* USER CODE BEGIN PD */
#define LED_NUM_PA6 7
#define LED_NUM_PB0 10
#define LED_NUM_PA7 10
#define LED_DATA_LEN 24

#define WS2812_0 29
#define WS2812_1 58

// 串口通信协议
#define CMD_FRAME_START     0xAA
#define CMD_FRAME_END       0x55
#define CMD_SET_FRAME_COUNT 0x01
#define CMD_SEND_FRAME      0x02
#define CMD_PLAY            0x03
#define CMD_STOP            0x04
#define CMD_SET_FPS         0x05

// 视频缓冲区 (由于STM32F103C8只有20KB RAM, 只能存储1帧)
// 每帧: 72列 x 20LED x 3字节(RGB) = 4320字节
// 使用压缩格式: 每列20个LED用60字节存储
#define MAX_VIDEO_FRAMES    1       // 只存储1帧 (静态图片模式)
#define FRAME_SIZE          (72 * 20 * 3)  // 每帧字节数 = 4320

// 串口接收缓冲区
#define UART_RX_BUF_SIZE    128

// 环形缓冲区 - 用于接收串口数据 (增大以避免丢失)
#define RING_BUF_SIZE 512

// DMA接收缓冲区 (使用DMA空闲中断接收)
#define DMA_RX_BUF_SIZE 128
/* USER CODE END PD */

/* Private macro -------------------------------------------------------------*/
/* USER CODE BEGIN PM */

/* USER CODE END PM */

/* Private variables ---------------------------------------------------------*/

/* USER CODE BEGIN PV */
uint16_t led_data_pa6[LED_NUM_PA6 * LED_DATA_LEN + 1];
uint16_t led_data_pb0[LED_NUM_PB0 * LED_DATA_LEN + 1];
uint32_t led_color_pa7[LED_NUM_PA7];

// 数字0-9的大字体 (20行高, 10列宽)
const uint32_t FONT_BIG[10][10] = {
  {0x07E00, 0x0FF00, 0x1C380, 0x180C0, 0x180C0, 0x180C0, 0x180C0, 0x1C380, 0x0FF00, 0x07E00},
  {0x00000, 0x00000, 0x30060, 0x3FF00, 0x3FF00, 0x00060, 0x00000, 0x00000, 0x00000, 0x00000},
  {0x0C078, 0x0C0FC, 0x0C18C, 0x0C30C, 0x0C60C, 0x0CC0C, 0x0CC0C, 0x0CC0C, 0x0CFFC, 0x087F8},
  {0x06180, 0x0E1C0, 0x1C0C0, 0x180C0, 0x18CC0, 0x18CC0, 0x18CC0, 0x1DEC0, 0x0FF80, 0x07380},
  {0x01800, 0x01C00, 0x01E00, 0x01B00, 0x01980, 0x018C0, 0x0FFC0, 0x0FFC0, 0x01800, 0x01800},
  {0x0FFC0, 0x0FFC0, 0x18FC0, 0x18CC0, 0x18CC0, 0x18CC0, 0x18CC0, 0x19CC0, 0x1F8C0, 0x0C0C0},
  {0x07F80, 0x0FFC0, 0x18CC0, 0x18CC0, 0x18CC0, 0x18CC0, 0x18CC0, 0x19CC0, 0x1F8C0, 0x0F080},
  {0x00018, 0x00018, 0x00018, 0x3C018, 0x0F018, 0x03D18, 0x00F18, 0x00398, 0x00018, 0x00018},
  {0x07380, 0x0FF80, 0x1DEC0, 0x18CC0, 0x18CC0, 0x18CC0, 0x18CC0, 0x1DEC0, 0x0FF80, 0x07380},
  {0x08780, 0x19F80, 0x19CC0, 0x18CC0, 0x18CC0, 0x18CC0, 0x18CC0, 0x1FFC0, 0x0FF80, 0x07F00}
};

const uint8_t FONT_BUCT[4][5] = {
  {0x7F, 0x49, 0x49, 0x49, 0x36},
  {0x3F, 0x40, 0x40, 0x40, 0x3F},
  {0x3E, 0x41, 0x41, 0x41, 0x22},
  {0x01, 0x01, 0x7F, 0x01, 0x01}
};

volatile int frame_col = 0;
#define TOTAL_COLS 72
#define VIDEO_FRAMES 87
volatile int current_frame = 0;
volatile uint32_t g_rotation_period_cycles = 7200000;
volatile uint32_t g_last_cycle_time = 0;
volatile uint8_t g_new_rev_flag = 0;
volatile uint32_t g_stable_period = 7200000;
volatile uint32_t g_period_snapshot = 7200000;
volatile uint32_t g_cycle_time_snapshot = 0;

static uint32_t last_count_time = 0;
static int count_num = 10;
static int sub_second = 0;

typedef enum {
    MODE_CLOCK,
    MODE_VIDEO
} DisplayMode;

volatile DisplayMode g_display_mode = MODE_CLOCK;

uint8_t video_frame_buffer[FRAME_SIZE];
volatile uint8_t video_frame_valid = 0;

uint8_t uart_rx_byte;
uint8_t uart_rx_buffer[UART_RX_BUF_SIZE];
volatile uint16_t uart_rx_index = 0;
volatile uint8_t uart_cmd_ready = 0;

volatile uint8_t video_playing = 0;
volatile uint16_t video_total_frames = 0;
volatile uint8_t video_fps = 10;
volatile uint32_t video_last_frame_time = 0;

typedef enum {
    RX_IDLE,
    RX_CMD,
    RX_FRAME_IDX_H,
    RX_FRAME_IDX_L,
    RX_FRAME_DATA,
    RX_WAIT_END
} RxState;

volatile RxState rx_state = RX_IDLE;
volatile uint16_t rx_frame_idx = 0;
volatile uint32_t rx_data_count = 0;

volatile uint8_t ring_buffer[RING_BUF_SIZE];
volatile uint16_t ring_head = 0;
volatile uint16_t ring_tail = 0;

uint8_t dma_rx_buffer[DMA_RX_BUF_SIZE];
volatile uint16_t dma_rx_len = 0;
volatile uint8_t dma_rx_flag = 0;


/* USER CODE END PV */

/* Private function prototypes -----------------------------------------------*/
void SystemClock_Config(void);
/* USER CODE BEGIN PFP */

/* USER CODE END PFP */

/* Private user code ---------------------------------------------------------*/
/* USER CODE BEGIN 0 */

void WS2812_SetLED(uint16_t *buffer, uint16_t index, uint8_t green, uint8_t red, uint8_t blue)
{
    uint32_t color = ((uint32_t)green << 16) | ((uint32_t)red << 8) | blue;
    uint16_t pos = index * LED_DATA_LEN;
    
    for (int i = 23; i >= 0; i--)
    {
        buffer[pos++] = (color & (1 << i)) ? WS2812_1 : WS2812_0;
    }
}

void WS2812_SendData_PA6(void)
{
    led_data_pa6[LED_NUM_PA6 * LED_DATA_LEN] = 0;
    HAL_TIM_PWM_Start_DMA(&htim3, TIM_CHANNEL_1, (uint32_t *)led_data_pa6, LED_NUM_PA6 * LED_DATA_LEN + 1);
}

void WS2812_SendData_PB0(void)
{
    led_data_pb0[LED_NUM_PB0 * LED_DATA_LEN] = 0;
    HAL_TIM_PWM_Start_DMA(&htim3, TIM_CHANNEL_3, (uint32_t *)led_data_pb0, LED_NUM_PB0 * LED_DATA_LEN + 1);
}

// 不使用DMA发送PA7上的LED数据(软件方式)
void WS2812_SendData_PA7_NoDMA(void)
{
    uint32_t color;
    uint32_t cnt;
    
    // 确保定时器在运行
    HAL_TIM_PWM_Start(&htim3, TIM_CHANNEL_2);
    
    // 关闭中断,保证时序精确
    __disable_irq();
    
    // 遍历每个LED
    for (int led = 0; led < LED_NUM_PA7; led++)
    {
        color = led_color_pa7[led];
        
        // 发送24位数据(从高位到低位)
        for (int bit = 23; bit >= 0; bit--)
        {
            if (color & (1 << bit))
            {
                // 发送1码: 高电平0.8us
                __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_2, WS2812_1);
            }
            else
            {
                // 发送0码: 高电平0.4us
                __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_2, WS2812_0);
            }
            
            // 等待一个PWM周期完成(1.25us = 90个时钟周期)
            cnt = __HAL_TIM_GET_COUNTER(&htim3);
            while (1)
            {
                uint32_t new_cnt = __HAL_TIM_GET_COUNTER(&htim3);
                if (new_cnt < cnt)  // 定时器溢出,周期结束
                {
                    break;
                }
                cnt = new_cnt;
            }
        }
    }
    
    // 恢复中断
    __enable_irq();
    
    // 发送复位信号(低电平>50us)
    // HAL_Delay(1); // 1ms太长了，会导致图案拉伸
    
    // 使用简单的延时循环代替 (72MHz下，循环大概需要几千次)
    // 只要超过50us即可，这里给大约80us
    __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_2, 0);
    for(volatile int i=0; i<600; i++) { __NOP(); }
}

// 设置PA7上单个LED的颜色
void WS2812_SetLED_PA7(uint16_t index, uint8_t green, uint8_t red, uint8_t blue)
{
    if (index < LED_NUM_PA7)
    {
        led_color_pa7[index] = ((uint32_t)green << 16) | ((uint32_t)red << 8) | blue;
    }
}



// 外部中断回调函数
void HAL_GPIO_EXTI_Callback(uint16_t GPIO_Pin)
{
    if (GPIO_Pin == GPIO_PIN_13) // PB13霍尔传感器触发
    {
        uint32_t now = DWT->CYCCNT;
        uint32_t period = now - g_last_cycle_time;

        // 滤波: 忽略过短的周期(比如抖动或多次触发)
        // 最小周期: 2M cycles (36Hz, 约1667RPM)
        // 最大周期: 150M cycles (0.5Hz)
        if (period > 2000000 && period < 150000000)
        {
            // 使用指数移动平均 (EMA) 来平滑周期
            // 使用更保守的平滑 (1/32)，减少抖动
            uint32_t new_stable = g_stable_period - (g_stable_period >> 5) + (period >> 5);

            // 原子更新: 先更新周期，再更新时间戳
            // 这样主循环读取时，两个值是匹配的
            g_stable_period = new_stable;
            g_last_cycle_time = now;

            // 更新快照 (供主循环原子读取)
            // 使用内存屏障确保顺序
            __DSB();
            g_period_snapshot = new_stable;
            g_cycle_time_snapshot = now;
            __DSB();

            g_new_rev_flag = 1;
        }
        else if (period >= 150000000)
        {
             // 超时，重置
             g_last_cycle_time = now;
             g_cycle_time_snapshot = now;
        }
    }
}

// ============ 串口接收回调函数 ============
// 临时存储帧数据的缓冲区 (接收中) - 改为全局变量以便初始化
uint8_t frame_rx_buffer[FRAME_SIZE];

// 处理单个接收字节 (从主循环调用，避免中断中做太多事情)
void process_rx_byte(uint8_t byte)
{

    // 根据状态处理数据
    switch (rx_state)
    {
        case RX_IDLE:
            if (byte == CMD_FRAME_START)  // 0xAA
            {
                rx_state = RX_CMD;
            }
            break;

        case RX_CMD:
            uart_rx_buffer[0] = byte;
            switch (byte)
            {
                case CMD_SET_FRAME_COUNT:
                case CMD_SEND_FRAME:
                case CMD_SET_FPS:
                    rx_state = RX_FRAME_IDX_H;
                    break;

                case CMD_PLAY:
                    video_playing = 1;
                    g_display_mode = MODE_VIDEO;
                    rx_state = RX_WAIT_END;
                    break;

                case CMD_STOP:
                    video_playing = 0;
                    g_display_mode = MODE_CLOCK;
                    video_frame_valid = 0;
                    rx_state = RX_WAIT_END;
                    break;

                default:
                    rx_state = RX_IDLE;
                    break;
            }
            break;

        case RX_FRAME_IDX_H:
            rx_frame_idx = (uint16_t)byte << 8;
            rx_state = RX_FRAME_IDX_L;
            break;

        case RX_FRAME_IDX_L:
            rx_frame_idx |= byte;

            if (uart_rx_buffer[0] == CMD_SET_FRAME_COUNT)
            {
                video_total_frames = rx_frame_idx;
                rx_state = RX_WAIT_END;
            }
            else if (uart_rx_buffer[0] == CMD_SET_FPS)
            {
                video_fps = (uint8_t)rx_frame_idx;
                rx_state = RX_WAIT_END;
            }
            else if (uart_rx_buffer[0] == CMD_SEND_FRAME)
            {
                rx_data_count = 0;
                rx_state = RX_FRAME_DATA;
            }
            else
            {
                rx_state = RX_WAIT_END;
            }
            break;

        case RX_FRAME_DATA:
            if (rx_data_count < FRAME_SIZE)
            {
                frame_rx_buffer[rx_data_count++] = byte;
            }

            if (rx_data_count >= FRAME_SIZE)
            {
                // 帧数据接收完成
                memcpy(video_frame_buffer, frame_rx_buffer, FRAME_SIZE);

                video_frame_valid = 1;
                video_playing = 1;
                g_display_mode = MODE_VIDEO;
                rx_state = RX_WAIT_END;

            }
            break;

        case RX_WAIT_END:
            if (byte == CMD_FRAME_END)
            {
                uart_cmd_ready = 1;
            }
            rx_state = RX_IDLE;
            break;
    }
}

// 中断回调 - 只将数据放入环形缓冲区，快速返回
void HAL_UART_RxCpltCallback(UART_HandleTypeDef *huart)
{
    if (huart->Instance == USART1)
    {
        // 将数据放入环形缓冲区
        uint16_t next_head = (ring_head + 1) % RING_BUF_SIZE;
        if (next_head != ring_tail)  // 缓冲区未满
        {
            ring_buffer[ring_head] = uart_rx_byte;
            ring_head = next_head;
        }

        // 立即启动下一次接收
        HAL_UART_Receive_IT(&huart1, &uart_rx_byte, 1);
    }
}

// 从环形缓冲区读取一个字节
int ring_read_byte(uint8_t *byte)
{
    if (ring_head == ring_tail)
    {
        return 0;  // 缓冲区空
    }

    *byte = ring_buffer[ring_tail];
    ring_tail = (ring_tail + 1) % RING_BUF_SIZE;
    return 1;
}

// 在主循环中处理串口命令数据
void process_uart_data(void)
{
    uint8_t byte;

    // 处理所有缓冲区中的数据
    while (ring_read_byte(&byte))
    {
        process_rx_byte(byte);
    }
}

// 发送响应到上位机
void UART_SendResponse(uint8_t cmd, uint8_t status)
{
    uint8_t response[5] = {CMD_FRAME_START, cmd, status, 0x00, CMD_FRAME_END};
    HAL_UART_Transmit(&huart1, response, 5, 100);
}

/* USER CODE END 0 */

/**
  * @brief  The application entry point.
  * @retval int
  */
int main(void)
{

  /* USER CODE BEGIN 1 */

  /* USER CODE END 1 */

  /* MCU Configuration--------------------------------------------------------*/

  /* Reset of all peripherals, Initializes the Flash interface and the Systick. */
  HAL_Init();

  /* USER CODE BEGIN Init */

  /* USER CODE END Init */

  /* Configure the system clock */
  SystemClock_Config();

  /* USER CODE BEGIN SysInit */

  /* USER CODE END SysInit */

  /* Initialize all configured peripherals */
  MX_GPIO_Init();
  MX_DMA_Init();
  MX_TIM3_Init();
  MX_USART1_UART_Init();
  /* USER CODE BEGIN 2 */
  
  // 清零帧缓冲区 (防止未初始化内存导致白屏)
  for (int i = 0; i < FRAME_SIZE; i++) {
      video_frame_buffer[i] = 0;
      frame_rx_buffer[i] = 0;
  }
  
  // 启动串口中断接收
  HAL_UART_Receive_IT(&huart1, &uart_rx_byte, 1);
  
  // 设置定时器参数以匹配WS2812时序
  htim3.Instance->ARR = 89;  // 72MHz / 90 = 800kHz (1.25us周期)
  htim3.Instance->PSC = 0;
  htim3.Instance->CNT = 0;   // 清零计数器
  
  // 设置PA6上的7个LED为蓝色 (G=0, R=0, B=255)
  for (int i = 0; i < LED_NUM_PA6; i++)
  {
      WS2812_SetLED(led_data_pa6, i, 0, 0, 255);
  }
  
  // 设置PB0上的10个LED为蓝色 (G=0, R=0, B=255)
  for (int i = 0; i < LED_NUM_PB0; i++)
  {
      WS2812_SetLED(led_data_pb0, i, 0, 0, 255);
  }
  
  // 设置PA7上的10个LED为蓝色 (G=0, R=0, B=255)
  for (int i = 0; i < LED_NUM_PA7; i++)
  {
      WS2812_SetLED_PA7(i, 0, 0, 255);
  }
  
  // 发送数据到LED灯带
  WS2812_SendData_PA6();
  HAL_Delay(10);  // 等待PA6传输完成
  WS2812_SendData_PB0();
  HAL_Delay(10);  // 等待PB0传输完成
  
  // PA7使用软件方式发送(需要先启动定时器)
  HAL_TIM_Base_Start(&htim3);
  
  // 开启DWT计数器用于精确测速
  CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
  DWT->CYCCNT = 0;
  DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
  
  // int frame_col = 0; // 移至全局变量
  uint8_t r, g, b;

  /* USER CODE END 2 */

  /* Infinite loop */
  /* USER CODE BEGIN WHILE */
  
  // 主显示循环
  // 支持两种模式: MODE_CLOCK (时钟倒计时) 和 MODE_VIDEO (视频播放)
  
  while (1)
  {
    // ========== 处理串口接收数据 (关键!) ==========
    process_uart_data();
    
    // (调试已移到中断回调中)
    
    // ========== 模式切换和时间更新 ==========
    uint32_t tick_now = HAL_GetTick();
    
    if (g_display_mode == MODE_CLOCK)
    {
        // 时钟模式: 更新秒针位置
        if (tick_now - last_count_time >= 50)  // 50ms一格, 1秒=20格
        {
            sub_second++;
            if (sub_second >= 20)
            {
                sub_second = 0;
                count_num--;
                if (count_num < 0) count_num = 10;
            }
            last_count_time = tick_now;
        }
    }
    // 视频模式不需要帧切换逻辑 (只支持静态图片)

    // ========== 使用快照值计算列号 (避免竞态条件) ==========

    // 清除标志
    if (g_new_rev_flag)
    {
        g_new_rev_flag = 0;
    }

    // 原子读取快照值 (禁用中断确保一致性)
    __disable_irq();
    uint32_t period = g_period_snapshot;
    uint32_t cycle_start = g_cycle_time_snapshot;
    __enable_irq();

    if (period < 1000000) period = 7200000;  // 最小保护

    // 计算当前时刻在本圈中的位置
    uint32_t now = DWT->CYCCNT;
    uint32_t time_in_rev = now - cycle_start;

    // 如果超过一个周期，取模
    if (time_in_rev >= period)
    {
        time_in_rev = time_in_rev % period;
    }

    // 计算列号
    int current_col = (int)(((uint64_t)time_in_rev * TOTAL_COLS) / period);
    if (current_col >= TOTAL_COLS) current_col = TOTAL_COLS - 1;
    if (current_col < 0) current_col = 0;

    // 检测列变化
    static int last_displayed_col = -1;

    if (current_col != last_displayed_col)
    {
        last_displayed_col = current_col;
        
        // ========== 重要：接收帧数据期间跳过WS2812更新 ==========
        // WS2812_SendData_PA7_NoDMA() 会禁用中断约350us
        // 在9600bps下，一个字节需要约1ms，所以短暂禁用中断是安全的
        // 但为了安全起见，我们在接收大量数据时暂停显示更新
        if (rx_state == RX_FRAME_DATA)
        {
            // 正在接收帧数据，显示接收进度
            static uint8_t blink_toggle = 0;
            if ((blink_toggle++ & 0x3F) == 0) {
                HAL_GPIO_TogglePin(GPIOC, GPIO_PIN_13);
                // 显示接收进度 (用LED显示百分比)
                int progress_leds = (rx_data_count * 20) / FRAME_SIZE;
                for (int i = 0; i < 10; i++) {
                    if (i < progress_leds)
                        WS2812_SetLED(led_data_pb0, i, 50, 0, 0);  // 绿色进度
                    else
                        WS2812_SetLED(led_data_pb0, i, 0, 0, 0);
                }
                for (int i = 0; i < 10; i++) {
                    if (i + 10 < progress_leds)
                        WS2812_SetLED_PA7(i, 50, 0, 0);
                    else
                        WS2812_SetLED_PA7(i, 0, 0, 0);
                }
            }
            // 在接收数据时也需要处理串口
            process_uart_data();
            continue;  // 跳过本次WS2812发送
        }

        // ========== 根据模式显示不同内容 ==========
        // 只要有有效帧数据就显示视频，否则显示时钟
        if (video_frame_valid)
        {
            // ===== 静态图片显示模式 =====
            // 以正面(霍尔传感器位置, col=0)为中心展开显示
            // 图片的中心列(36)对应旋转屏的正面(col=0)
            // 映射关系: display_col -> image_col
            //   display 0  -> image 36 (图片中心)
            //   display 1  -> image 37
            //   display 35 -> image 71
            //   display 36 -> image 0
            //   display 71 -> image 35
            
            int image_col = (current_col + 36) % 72;  // 偏移36列，使图片中心对准正面
            
            // 直接从video_frame_buffer读取对应列的数据
            // 数据格式: [col][led][G,R,B]
            // 只控制竖直方向的20个LED (PB0: 0-9, PA7: 10-19)
            int base_idx = image_col * 20 * 3;
            for (int led = 0; led < 20; led++)
            {
                uint8_t g, r, b;
                
                g = video_frame_buffer[base_idx + led * 3];
                r = video_frame_buffer[base_idx + led * 3 + 1];
                b = video_frame_buffer[base_idx + led * 3 + 2];
                
                if (led < 10)
                    WS2812_SetLED(led_data_pb0, led, g, r, b);
                else
                    WS2812_SetLED_PA7(led - 10, g, r, b);
            }
            
            // PA6 保持关闭，不受视频数据影响
            for(int i=0; i<7; i++) {
                WS2812_SetLED(led_data_pa6, i, 0, 0, 0);
            }
        }
        else
        {
            // 时钟模式需要先清除所有LED
            for(int i=0; i<10; i++) {
                WS2812_SetLED(led_data_pb0, i, 0, 0, 0);
                WS2812_SetLED_PA7(i, 0, 0, 0);
            }
            for(int i=0; i<7; i++) {
                WS2812_SetLED(led_data_pa6, i, 0, 0, 0);
            }
            // ===== 时钟倒计时模式 =====
            // 只在正面20列显示时钟
            if (current_col < 20)
            {
                int clock_col = current_col;  // 0-19
                
                // --- 1. 绘制正方形边框 (白色) ---
                // 上边框 (col 0-19, LED 0)
                WS2812_SetLED(led_data_pb0, 0, 40, 40, 40);
                // 下边框 (col 0-19, LED 19)
                WS2812_SetLED_PA7(9, 40, 40, 40);
                // 左边框 (col 0, LED 0-19)
                if (clock_col == 0) {
                    for(int i=0; i<10; i++) {
                        WS2812_SetLED(led_data_pb0, i, 40, 40, 40);
                        WS2812_SetLED_PA7(i, 40, 40, 40);
                    }
                }
                // 右边框 (col 19, LED 0-19)
                if (clock_col == 19) {
                    for(int i=0; i<10; i++) {
                        WS2812_SetLED(led_data_pb0, i, 40, 40, 40);
                        WS2812_SetLED_PA7(i, 40, 40, 40);
                    }
                }
                
                // --- 2. 绘制旋转秒针 (红色) ---
                // 秒针从中心(10,10)向外旋转
                // sub_second: 0-19 对应角度 0-342度 (每格18度)
                // 中心点: col=10 (在20列中间), led=10 (在20个LED中间)
                // 秒针长度约8个像素
                
                // 计算秒针角度 (0=12点钟方向, 顺时针旋转)
                // sub_second 0 = 12点, 5 = 3点, 10 = 6点, 15 = 9点
                int needle_angle = sub_second;  // 0-19
                
                // 秒针端点位置 (相对于中心 col=10, led=10)
                // 使用简化的查找表来确定秒针端点
                // 格式: {delta_col, delta_led} 从中心出发
                static const int8_t needle_endpoints[20][2] = {
                { 0, -8},  // 0: 12点钟 (向上)
                { 2, -8},  // 1
                { 4, -7},  // 2
                { 6, -5},  // 3
                { 7, -3},  // 4
                { 8,  0},  // 5: 3点钟 (向右)
                { 7,  3},  // 6
                { 6,  5},  // 7
                { 4,  7},  // 8
                { 2,  8},  // 9
                { 0,  8},  // 10: 6点钟 (向下)
                {-2,  8},  // 11
                {-4,  7},  // 12
                {-6,  5},  // 13
                {-7,  3},  // 14
                {-8,  0},  // 15: 9点钟 (向左)
                {-7, -3},  // 16
                {-6, -5},  // 17
                {-4, -7},  // 18
                {-2, -8},  // 19
            };
            
            // 获取秒针端点
            int end_col = 10 + needle_endpoints[needle_angle][0];
            int end_led = 10 + needle_endpoints[needle_angle][1];
            
            // 使用 Bresenham 画线算法从中心(10,10)到端点画线
            int x0 = 10, y0 = 10;  // 中心点 (col, led)
            int x1 = end_col, y1 = end_led;  // 端点
            
            int dx = (x1 > x0) ? (x1 - x0) : (x0 - x1);
            int dy = (y1 > y0) ? (y1 - y0) : (y0 - y1);
            int sx = (x0 < x1) ? 1 : -1;
            int sy = (y0 < y1) ? 1 : -1;
            int err = dx - dy;
            
            int x = x0, y = y0;
            while (1)
            {
                // 如果当前列匹配，绘制该LED
                if (x == clock_col && y >= 0 && y < 20)
                {
                    if (y < 10)
                        WS2812_SetLED(led_data_pb0, y, 0, 255, 0);   // 红色
                    else
                        WS2812_SetLED_PA7(y - 10, 0, 255, 0);        // 红色
                }
                
                if (x == x1 && y == y1) break;
                
                int e2 = 2 * err;
                if (e2 > -dy) { err -= dy; x += sx; }
                if (e2 < dx) { err += dx; y += sy; }
            }
            
            // --- 3. 绘制大数字 (青色, 使用全部20个LED高度) ---
            // 数字宽10列, 居中显示在 col 5-14
            int num_to_show = count_num;
            if (num_to_show == 10) num_to_show = 0;
            
            // 数字区域: col 5-14 (10列), 正向读取字体列
            if (clock_col >= 5 && clock_col <= 14)
            {
                int font_col = clock_col - 5;  // 正向: col5->fontcol0, col14->fontcol9
                uint32_t col_data = FONT_BIG[num_to_show][font_col];
                
                // 垂直翻转: LED0(顶部)对应bit0, LED19(底部)对应bit19
                for (int led = 0; led < 20; led++)
                {
                    int bit_pos = led;  // 垂直翻转: LED0对应bit0, LED19对应bit19
                    if (col_data & (1 << bit_pos))
                    {
                        // 青色显示数字 (G=255, R=0, B=255)
                        if (led < 10)
                            WS2812_SetLED(led_data_pb0, led, 255, 0, 255);
                        else
                            WS2812_SetLED_PA7(led - 10, 255, 0, 255);
                    }
                }
            }
            }  // end if (current_col < 20)
        }  // end else (时钟模式)

        // --- 水平方向: 显示 BUCT (均匀分布在圆周上) ---
        // 72列分成4等份: B在col 0, U在col 18, C在col 36, T在col 54
        // 每个字母显示5列宽 (字体原本5列)
        {
            int char_idx = -1;
            int font_col = -1;
            
            // B: col 0-4 (中心在0度位置)
            if (current_col >= 0 && current_col <= 4) {
                char_idx = 0;
                font_col = current_col;
            }
            // U: col 18-22 (中心在90度位置)
            else if (current_col >= 18 && current_col <= 22) {
                char_idx = 1;
                font_col = current_col - 18;
            }
            // C: col 36-40 (中心在180度位置)
            else if (current_col >= 36 && current_col <= 40) {
                char_idx = 2;
                font_col = current_col - 36;
            }
            // T: col 54-58 (中心在270度位置)
            else if (current_col >= 54 && current_col <= 58) {
                char_idx = 3;
                font_col = current_col - 54;
            }
            
            if (char_idx >= 0 && font_col >= 0 && font_col < 5)
            {
                uint8_t col_data = FONT_BUCT[char_idx][font_col];
                for (int row = 0; row < 7; row++)
                {
                    // 翻转显示方向
                    if (col_data & (1 << (6 - row)))
                    {
                        WS2812_SetLED(led_data_pa6, row, 165, 255, 0);
                    }
                }
            }
        }
        
        // 发送数据
        WS2812_SendData_PA6();
        WS2812_SendData_PB0();
        
        // 等待DMA完成
        uint32_t dma_wait_start = DWT->CYCCNT;
        while ((DWT->CYCCNT - dma_wait_start) < 25200);
        
        WS2812_SendData_PA7_NoDMA();
    }
    /* USER CODE END WHILE */

    /* USER CODE BEGIN 3 */
  }
  /* USER CODE END 3 */
}

/**
  * @brief System Clock Configuration
  * @retval None
  */
void SystemClock_Config(void)
{
  RCC_OscInitTypeDef RCC_OscInitStruct = {0};
  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};

  /** Initializes the RCC Oscillators according to the specified parameters
  * in the RCC_OscInitTypeDef structure.
  */
  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSE;
  RCC_OscInitStruct.HSEState = RCC_HSE_ON;
  RCC_OscInitStruct.HSEPredivValue = RCC_HSE_PREDIV_DIV1;
  RCC_OscInitStruct.HSIState = RCC_HSI_ON;
  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;
  RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_HSE;
  RCC_OscInitStruct.PLL.PLLMUL = RCC_PLL_MUL9;
  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)
  {
    Error_Handler();
  }

  /** Initializes the CPU, AHB and APB buses clocks
  */
  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK|RCC_CLOCKTYPE_SYSCLK
                              |RCC_CLOCKTYPE_PCLK1|RCC_CLOCKTYPE_PCLK2;
  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
  RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
  RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV2;
  RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;

  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_2) != HAL_OK)
  {
    Error_Handler();
  }
}

/* USER CODE BEGIN 4 */

/* USER CODE END 4 */

/**
  * @brief  This function is executed in case of error occurrence.
  * @retval None
  */
void Error_Handler(void)
{
  /* USER CODE BEGIN Error_Handler_Debug */
  /* User can add his own implementation to report the HAL error return state */
  __disable_irq();
  while (1)
  {
  }
  /* USER CODE END Error_Handler_Debug */
}
#ifdef USE_FULL_ASSERT
/**
  * @brief  Reports the name of the source file and the source line number
  *         where the assert_param error has occurred.
  * @param  file: pointer to the source file name
  * @param  line: assert_param error line source number
  * @retval None
  */
void assert_failed(uint8_t *file, uint32_t line)
{
  /* USER CODE BEGIN 6 */
  /* User can add his own implementation to report the file name and line number,
     ex: printf("Wrong parameters value: file %s on line %d\r\n", file, line) */
  /* USER CODE END 6 */
}
#endif /* USE_FULL_ASSERT */
