namespace AndroidApp1
{
    /// <summary>
    /// POV LED Display Protocol Handler
    /// Matches the Python implementation protocol
    /// </summary>
    public class POVProtocol
    {
        // Protocol constants
        public const byte CMD_FRAME_START = 0xAA;
        public const byte CMD_FRAME_END = 0x55;
        public const byte CMD_SET_FRAME_COUNT = 0x01;
        public const byte CMD_SEND_FRAME = 0x02;
        public const byte CMD_PLAY = 0x03;
        public const byte CMD_STOP = 0x04;
        public const byte CMD_SET_FPS = 0x05;

        // Display parameters
        public const int LED_COUNT = 20;      // LED count (height)
        public const int TOTAL_COLS = 72;     // Columns (circumference)
        public const int FRAME_SIZE = TOTAL_COLS * LED_COUNT * 3;  // 4320 bytes

        private readonly BluetoothHelper bluetoothHelper;

        public POVProtocol(BluetoothHelper helper)
        {
            bluetoothHelper = helper;
        }

        /// <summary>
        /// Send stop command
        /// </summary>
        public async Task SendStopCommandAsync()
        {
            byte[] cmd = new byte[] { CMD_FRAME_START, CMD_STOP, CMD_FRAME_END };
            await bluetoothHelper.SendDataAsync(cmd);
        }

        /// <summary>
        /// Send play command
        /// </summary>
        public async Task SendPlayCommandAsync()
        {
            byte[] cmd = new byte[] { CMD_FRAME_START, CMD_PLAY, CMD_FRAME_END };
            await bluetoothHelper.SendDataAsync(cmd);
        }

        /// <summary>
        /// Send frame count
        /// </summary>
        public async Task SendFrameCountAsync(int count)
        {
            byte[] cmd = new byte[]
            {
                CMD_FRAME_START,
                CMD_SET_FRAME_COUNT,
                (byte)((count >> 8) & 0xFF),
                (byte)(count & 0xFF),
                CMD_FRAME_END
            };
            await bluetoothHelper.SendDataWithDelayAsync(cmd, 100);
        }

        /// <summary>
        /// Send frame data with progress callback
        /// </summary>
        public async Task SendFrameDataAsync(int frameIndex, byte[] frameData, 
            Action<int>? progressCallback = null, CancellationToken cancellationToken = default)
        {
            if (frameData.Length != FRAME_SIZE)
            {
                throw new ArgumentException($"Frame data must be {FRAME_SIZE} bytes");
            }

            // Send header
            byte[] header = new byte[]
            {
                CMD_FRAME_START,
                CMD_SEND_FRAME,
                (byte)((frameIndex >> 8) & 0xFF),
                (byte)(frameIndex & 0xFF)
            };
            await bluetoothHelper.SendDataWithDelayAsync(header, 10);

            // Send data in chunks
            const int chunkSize = 60;
            int totalSent = 0;

            for (int i = 0; i < frameData.Length; i += chunkSize)
            {
                cancellationToken.ThrowIfCancellationRequested();

                int size = Math.Min(chunkSize, frameData.Length - i);
                byte[] chunk = new byte[size];
                Array.Copy(frameData, i, chunk, 0, size);

                await bluetoothHelper.SendDataAsync(chunk);
                totalSent += size;

                // Update progress
                int progress = totalSent * 100 / frameData.Length;
                progressCallback?.Invoke(progress);

                // Small delay for Bluetooth transmission
                await Task.Delay(2, cancellationToken);
            }

            // Send end marker
            byte[] endMarker = new byte[] { CMD_FRAME_END };
            await bluetoothHelper.SendDataWithDelayAsync(endMarker, 300);

            // Final progress update
            progressCallback?.Invoke(100);
        }

        /// <summary>
        /// Send complete frame (stop, set count, send data, play)
        /// </summary>
        public async Task SendCompleteFrameAsync(byte[] frameData, 
            Action<int>? progressCallback = null, CancellationToken cancellationToken = default)
        {
            // Stop playback
            await SendStopCommandAsync();
            await Task.Delay(300, cancellationToken);

            // Set frame count to 1
            await SendFrameCountAsync(1);
            await Task.Delay(100, cancellationToken);

            // Send frame data
            await SendFrameDataAsync(0, frameData, progressCallback, cancellationToken);

            // Start playback
            await Task.Delay(300, cancellationToken);
            await SendPlayCommandAsync();
        }
    }
}
