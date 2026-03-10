using Android.Bluetooth;
using Android.Content;
using Java.Util;

namespace AndroidApp1
{
    /// <summary>
    /// Bluetooth SPP helper for POV LED display communication
    /// </summary>
    public class BluetoothHelper
    {
        private const string SPP_UUID = "00001101-0000-1000-8000-00805F9B34FB";
        
        private BluetoothAdapter? bluetoothAdapter;
        private BluetoothSocket? socket;
        private Stream? outputStream;
        private Stream? inputStream;
        private bool isConnected = false;

        public bool IsConnected => isConnected;

        public BluetoothHelper()
        {
            bluetoothAdapter = BluetoothAdapter.DefaultAdapter;
        }

        /// <summary>
        /// Check if Bluetooth is available
        /// </summary>
        public bool IsBluetoothAvailable()
        {
            return bluetoothAdapter != null;
        }

        /// <summary>
        /// Check if Bluetooth is enabled
        /// </summary>
        public bool IsBluetoothEnabled()
        {
            return bluetoothAdapter?.IsEnabled ?? false;
        }

        /// <summary>
        /// Get list of paired Bluetooth devices
        /// </summary>
        public List<BluetoothDevice> GetPairedDevices()
        {
            var devices = new List<BluetoothDevice>();
            
            if (bluetoothAdapter?.BondedDevices != null)
            {
                foreach (var device in bluetoothAdapter.BondedDevices)
                {
                    if (device != null)
                    {
                        devices.Add(device);
                    }
                }
            }
            
            return devices;
        }

        /// <summary>
        /// Connect to a Bluetooth device
        /// </summary>
        public async Task<bool> ConnectAsync(BluetoothDevice device)
        {
            try
            {
                if (isConnected)
                {
                    Disconnect();
                }

                UUID uuid = UUID.FromString(SPP_UUID);
                socket = device.CreateRfcommSocketToServiceRecord(uuid);

                if (socket == null)
                {
                    return false;
                }

                await Task.Run(() => socket.Connect());

                outputStream = socket.OutputStream;
                inputStream = socket.InputStream;
                isConnected = true;

                return true;
            }
            catch (Exception)
            {
                Disconnect();
                return false;
            }
        }

        /// <summary>
        /// Disconnect from the Bluetooth device
        /// </summary>
        public void Disconnect()
        {
            try
            {
                outputStream?.Close();
                inputStream?.Close();
                socket?.Close();
            }
            catch { }
            finally
            {
                outputStream = null;
                inputStream = null;
                socket = null;
                isConnected = false;
            }
        }

        /// <summary>
        /// Send data to the connected device
        /// </summary>
        public async Task SendDataAsync(byte[] data)
        {
            if (!isConnected || outputStream == null)
            {
                throw new InvalidOperationException("Not connected to a device");
            }

            await outputStream.WriteAsync(data, 0, data.Length);
            await outputStream.FlushAsync();
        }

        /// <summary>
        /// Send data with delay
        /// </summary>
        public async Task SendDataWithDelayAsync(byte[] data, int delayMs)
        {
            await SendDataAsync(data);
            await Task.Delay(delayMs);
        }

        /// <summary>
        /// Read available data
        /// </summary>
        public async Task<byte[]?> ReadDataAsync(int timeout = 1000)
        {
            if (!isConnected || inputStream == null)
            {
                return null;
            }

            try
            {
                var buffer = new byte[1024];
                var readTask = inputStream.ReadAsync(buffer, 0, buffer.Length);
                
                if (await Task.WhenAny(readTask, Task.Delay(timeout)) == readTask)
                {
                    int bytesRead = await readTask;
                    if (bytesRead > 0)
                    {
                        var result = new byte[bytesRead];
                        Array.Copy(buffer, result, bytesRead);
                        return result;
                    }
                }
            }
            catch { }

            return null;
        }
    }
}
