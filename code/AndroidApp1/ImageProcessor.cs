using Android.Graphics;
using System.Runtime.InteropServices;

namespace AndroidApp1
{
    /// <summary>
    /// Image processor for POV LED display
    /// Converts images to cylinder format (72 columns x 20 rows)
    /// </summary>
    public class ImageProcessor
    {
        public const int LED_COUNT = POVProtocol.LED_COUNT;
        public const int TOTAL_COLS = POVProtocol.TOTAL_COLS;

        /// <summary>
        /// Convert bitmap to cylinder data format
        /// </summary>
        public static byte[] ConvertToCylinderData(Bitmap bitmap, float brightness = 0.3f)
        {
            // Resize image to target size
            using var resized = Bitmap.CreateScaledBitmap(bitmap, TOTAL_COLS, LED_COUNT, true);
            
            // Create output buffer (GRB format for WS2812)
            byte[] data = new byte[POVProtocol.FRAME_SIZE];
            int index = 0;

            // Convert to column-major order
            for (int col = 0; col < TOTAL_COLS; col++)
            {
                for (int led = 0; led < LED_COUNT; led++)
                {
                    int pixel = resized.GetPixel(col, led);
                    
                    int r = (int)(Color.GetRedComponent(pixel) * brightness);
                    int g = (int)(Color.GetGreenComponent(pixel) * brightness);
                    int b = (int)(Color.GetBlueComponent(pixel) * brightness);

                    // WS2812 uses GRB format
                    data[index++] = (byte)g;
                    data[index++] = (byte)r;
                    data[index++] = (byte)b;
                }
            }

            return data;
        }

        /// <summary>
        /// Create preview bitmap showing cylinder unwrapped view
        /// </summary>
        public static Bitmap CreateCylinderPreview(byte[] cylinderData, int scale = 5)
        {
            int width = TOTAL_COLS * scale;
            int height = LED_COUNT * scale;
            
            Bitmap preview = Bitmap.CreateBitmap(width, height, Bitmap.Config.Argb8888!);
            
            for (int col = 0; col < TOTAL_COLS; col++)
            {
                for (int led = 0; led < LED_COUNT; led++)
                {
                    int baseIndex = (col * LED_COUNT + led) * 3;
                    int g = cylinderData[baseIndex];
                    int r = cylinderData[baseIndex + 1];
                    int b = cylinderData[baseIndex + 2];
                    
                    int colorValue = Color.Rgb(r, g, b);
                    
                    // Draw scaled pixel
                    for (int dx = 0; dx < scale; dx++)
                    {
                        for (int dy = 0; dy < scale; dy++)
                        {
                            int x = col * scale + dx;
                            int y = led * scale + dy;
                            preview.SetPixel(x, y, new Color(colorValue));
                        }
                    }
                }
            }
            
            return preview;
        }

        /// <summary>
        /// Generate test pattern - color stripes
        /// </summary>
        public static Bitmap GenerateTestPattern()
        {
            Bitmap bitmap = Bitmap.CreateBitmap(TOTAL_COLS, LED_COUNT, Bitmap.Config.Argb8888!);

            int[] colors = new int[]
            {
                Color.Rgb(255, 0, 0),      // Red
                Color.Rgb(255, 128, 0),    // Orange
                Color.Rgb(255, 255, 0),    // Yellow
                Color.Rgb(0, 255, 0),      // Green
                Color.Rgb(0, 255, 255),    // Cyan
                Color.Rgb(0, 0, 255),      // Blue
                Color.Rgb(128, 0, 255),    // Purple
                Color.Rgb(255, 0, 128),    // Pink
            };

            int stripeWidth = TOTAL_COLS / colors.Length;

            for (int x = 0; x < TOTAL_COLS; x++)
            {
                int colorIdx = Math.Min(x / stripeWidth, colors.Length - 1);
                int colorValue = colors[colorIdx];

                for (int y = 0; y < LED_COUNT; y++)
                {
                    bitmap.SetPixel(x, y, new Color(colorValue));
                }
            }

            return bitmap;
        }

        /// <summary>
        /// Generate rainbow gradient
        /// </summary>
        public static Bitmap GenerateRainbow()
        {
            Bitmap bitmap = Bitmap.CreateBitmap(TOTAL_COLS, LED_COUNT, Bitmap.Config.Argb8888!);

            for (int x = 0; x < TOTAL_COLS; x++)
            {
                float hue = (float)x / TOTAL_COLS * 360f;
                
                for (int y = 0; y < LED_COUNT; y++)
                {
                    // Brightness varies with height
                    float brightness = 0.3f + 0.7f * (1f - (float)y / LED_COUNT);
                    float saturation = 1.0f;
                    
                    int colorValue = Color.HSVToColor(new float[] { hue, saturation, brightness });
                    bitmap.SetPixel(x, y, new Color(colorValue));
                }
            }

            return bitmap;
        }

        /// <summary>
        /// Generate numbers 0-9 evenly distributed around 360 degrees
        /// </summary>
        public static Bitmap GenerateNumbers()
        {
            int scale = 20;
            Bitmap bitmap = Bitmap.CreateBitmap(TOTAL_COLS * scale, LED_COUNT * scale, Bitmap.Config.Argb8888!);
            Canvas canvas = new Canvas(bitmap);
            
            // Clear background
            canvas.DrawColor(Color.Black);

            Paint paint = new Paint
            {
                AntiAlias = true,
                TextAlign = Paint.Align.Center!,
                TextSize = LED_COUNT * scale * 0.9f,
            };
            paint.SetTypeface(Typeface.DefaultBold);

            // Rainbow colors for each digit
            int[] colors = new int[]
            {
                Color.Rgb(255, 0, 0),      // 0 - Red
                Color.Rgb(255, 128, 0),    // 1 - Orange
                Color.Rgb(255, 255, 0),    // 2 - Yellow
                Color.Rgb(128, 255, 0),    // 3 - Yellow-Green
                Color.Rgb(0, 255, 0),      // 4 - Green
                Color.Rgb(0, 255, 128),    // 5 - Cyan-Green
                Color.Rgb(0, 255, 255),    // 6 - Cyan
                Color.Rgb(0, 128, 255),    // 7 - Blue
                Color.Rgb(128, 0, 255),    // 8 - Purple
                Color.Rgb(255, 0, 255),    // 9 - Magenta
            };

            for (int i = 0; i < 10; i++)
            {
                // Calculate center position for each number
                float centerCol = (i + 0.5f) * TOTAL_COLS / 10f * scale;
                float centerRow = LED_COUNT * scale / 2f;

                paint.Color = new Color(colors[i]);
                
                // Draw number
                Paint.FontMetrics fontMetrics = paint.GetFontMetrics();
                float textOffset = (fontMetrics.Ascent + fontMetrics.Descent) / 2;
                
                canvas.DrawText(i.ToString(), centerCol, centerRow - textOffset, paint);
            }

            // Scale down to target size
            Bitmap result = Bitmap.CreateScaledBitmap(bitmap, TOTAL_COLS, LED_COUNT, true);
            bitmap.Dispose();

            return result;
        }

        /// <summary>
        /// Apply brightness to existing cylinder data
        /// </summary>
        public static byte[] ApplyBrightness(byte[] originalData, float brightness)
        {
            byte[] result = new byte[originalData.Length];
            
            for (int i = 0; i < originalData.Length; i++)
            {
                result[i] = (byte)(originalData[i] * brightness);
            }
            
            return result;
        }
    }
}
