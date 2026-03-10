using Android.App;
using Android.Bluetooth;
using Android.Content;
using Android.Content.PM;
using Android.Graphics;
using Android.OS;
using Android.Provider;
using Android.Views;
using Android.Widget;
using AndroidX.Core.App;
using AndroidX.Core.Content;
using System.Text;

namespace AndroidApp1
{
    [Activity(Label = "@string/app_name", MainLauncher = true)]
    public class MainActivity : Activity
    {
        // UI Controls
        private Spinner? spinnerDevices;
        private Button? btnScan, btnConnect, btnSelectImage, btnTestPattern;
        private Button? btnRainbow, btnNumbers, btnSend, btnPlay, btnStop;
        private TextView? txtStatus, txtBrightness, txtFrame, txtFrameInfo, txtProgress, txtLog;
        private ImageView? imgOriginalPreview, imgCylinderPreview;
        private SeekBar? seekBrightness, seekFrame;
        private EditText? editSpeed;
        private ProgressBar? progressBar;

        // Bluetooth
        private BluetoothHelper? bluetoothHelper;
        private POVProtocol? povProtocol;
        private List<BluetoothDevice> pairedDevices = new();
        private ArrayAdapter<string>? deviceAdapter;

        // Image data
        private Bitmap? currentBitmap;
        private List<Bitmap> gifFrames = new();
        private List<byte[]> cylinderFrames = new();
        private int currentFrameIndex = 0;
        private bool isSending = false;
        private CancellationTokenSource? sendCancellation;

        // Constants
        private const int REQUEST_ENABLE_BT = 1;
        private const int REQUEST_BLUETOOTH_PERMISSIONS = 2;
        private const int REQUEST_SELECT_IMAGE = 3;

        protected override void OnCreate(Bundle? savedInstanceState)
        {
            base.OnCreate(savedInstanceState);
            SetContentView(Resource.Layout.activity_main);

            InitializeViews();
            InitializeBluetooth();
            SetupEventHandlers();
            
            Log("应用已启动");
        }

        private void InitializeViews()
        {
            // Bluetooth controls
            spinnerDevices = FindViewById<Spinner>(Resource.Id.spinnerDevices);
            btnScan = FindViewById<Button>(Resource.Id.btnScan);
            btnConnect = FindViewById<Button>(Resource.Id.btnConnect);
            txtStatus = FindViewById<TextView>(Resource.Id.txtStatus);

            // Image preview
            imgOriginalPreview = FindViewById<ImageView>(Resource.Id.imgOriginalPreview);
            imgCylinderPreview = FindViewById<ImageView>(Resource.Id.imgCylinderPreview);
            txtFrameInfo = FindViewById<TextView>(Resource.Id.txtFrameInfo);

            // Image generation buttons
            btnSelectImage = FindViewById<Button>(Resource.Id.btnSelectImage);
            btnTestPattern = FindViewById<Button>(Resource.Id.btnTestPattern);
            btnRainbow = FindViewById<Button>(Resource.Id.btnRainbow);
            btnNumbers = FindViewById<Button>(Resource.Id.btnNumbers);

            // Controls
            seekBrightness = FindViewById<SeekBar>(Resource.Id.seekBrightness);
            txtBrightness = FindViewById<TextView>(Resource.Id.txtBrightness);
            seekFrame = FindViewById<SeekBar>(Resource.Id.seekFrame);
            txtFrame = FindViewById<TextView>(Resource.Id.txtFrame);
            editSpeed = FindViewById<EditText>(Resource.Id.editSpeed);
            btnSend = FindViewById<Button>(Resource.Id.btnSend);
            btnPlay = FindViewById<Button>(Resource.Id.btnPlay);
            btnStop = FindViewById<Button>(Resource.Id.btnStop);

            // Progress
            progressBar = FindViewById<ProgressBar>(Resource.Id.progressBar);
            txtProgress = FindViewById<TextView>(Resource.Id.txtProgress);

            // Log
            txtLog = FindViewById<TextView>(Resource.Id.txtLog);
        }

        private void InitializeBluetooth()
        {
            bluetoothHelper = new BluetoothHelper();
            povProtocol = new POVProtocol(bluetoothHelper);

            if (!bluetoothHelper.IsBluetoothAvailable())
            {
                Toast.MakeText(this, "设备不支持蓝牙", ToastLength.Long)?.Show();
                Finish();
                return;
            }

            CheckBluetoothPermissions();
        }

        private void CheckBluetoothPermissions()
        {
            if (Build.VERSION.SdkInt >= BuildVersionCodes.S)
            {
                string[] permissions = new[]
                {
                    Android.Manifest.Permission.BluetoothConnect!,
                    Android.Manifest.Permission.BluetoothScan!,
                    Android.Manifest.Permission.AccessFineLocation!
                };

                List<string> needed = new();
                foreach (var perm in permissions)
                {
                    if (ContextCompat.CheckSelfPermission(this, perm) != Permission.Granted)
                    {
                        needed.Add(perm);
                    }
                }

                if (needed.Count > 0)
                {
                    ActivityCompat.RequestPermissions(this, needed.ToArray(), REQUEST_BLUETOOTH_PERMISSIONS);
                }
            }

            if (!bluetoothHelper!.IsBluetoothEnabled())
            {
                Intent enableBtIntent = new(BluetoothAdapter.ActionRequestEnable);
                StartActivityForResult(enableBtIntent, REQUEST_ENABLE_BT);
            }
        }

        private void SetupEventHandlers()
        {
            if (btnScan != null) btnScan.Click += BtnScan_Click;
            if (btnConnect != null) btnConnect.Click += BtnConnect_Click;
            if (btnSelectImage != null) btnSelectImage.Click += BtnSelectImage_Click;
            if (btnTestPattern != null) btnTestPattern.Click += BtnTestPattern_Click;
            if (btnRainbow != null) btnRainbow.Click += BtnRainbow_Click;
            if (btnNumbers != null) btnNumbers.Click += BtnNumbers_Click;
            if (btnSend != null) btnSend.Click += BtnSend_Click;
            if (btnPlay != null) btnPlay.Click += BtnPlay_Click;
            if (btnStop != null) btnStop.Click += BtnStop_Click;

            if (seekBrightness != null)
            {
                seekBrightness.ProgressChanged += (s, e) =>
                {
                    if (txtBrightness != null)
                        txtBrightness.Text = $"{e.Progress}%";
                };
            }

            if (seekFrame != null)
            {
                seekFrame.ProgressChanged += (s, e) =>
                {
                    if (!e.FromUser) return;
                    currentFrameIndex = e.Progress;
                    UpdateFramePreview();
                };
            }
        }

        private void BtnScan_Click(object? sender, EventArgs e)
        {
            RefreshDeviceList();
        }

        private void RefreshDeviceList()
        {
            pairedDevices = bluetoothHelper?.GetPairedDevices() ?? new();
            
            List<string> deviceNames = new();
            foreach (var device in pairedDevices)
            {
                deviceNames.Add($"{device.Name} [{device.Address}]");
            }

            deviceAdapter = new ArrayAdapter<string>(this, Android.Resource.Layout.SimpleSpinnerItem, deviceNames);
            deviceAdapter.SetDropDownViewResource(Android.Resource.Layout.SimpleSpinnerDropDownItem);
            
            if (spinnerDevices != null)
                spinnerDevices.Adapter = deviceAdapter;

            Log($"找到 {pairedDevices.Count} 个已配对设备");
        }

        private async void BtnConnect_Click(object? sender, EventArgs e)
        {
            if (bluetoothHelper == null) return;

            if (bluetoothHelper.IsConnected)
            {
                // Disconnect
                bluetoothHelper.Disconnect();
                UpdateConnectionStatus(false);
                Log("已断开连接");
            }
            else
            {
                // Connect
                if (spinnerDevices?.SelectedItemPosition < 0 || spinnerDevices.SelectedItemPosition >= pairedDevices.Count)
                {
                    Toast.MakeText(this, "请选择设备", ToastLength.Short)?.Show();
                    return;
                }

                var device = pairedDevices[spinnerDevices.SelectedItemPosition];
                
                if (txtStatus != null)
                    txtStatus.Text = "连接中...";
                
                Log($"正在连接 {device.Name}...");

                bool connected = await bluetoothHelper.ConnectAsync(device);
                
                if (connected)
                {
                    UpdateConnectionStatus(true);
                    Log($"已连接到 {device.Name}");
                    Toast.MakeText(this, "连接成功", ToastLength.Short)?.Show();
                }
                else
                {
                    UpdateConnectionStatus(false);
                    Log($"连接失败");
                    Toast.MakeText(this, "连接失败", ToastLength.Short)?.Show();
                }
            }
        }

        private void UpdateConnectionStatus(bool connected)
        {
            if (txtStatus != null)
            {
                txtStatus.Text = connected ? "已连接" : "未连接";
                txtStatus.SetTextColor(connected ? 
                    Color.ParseColor("#4CAF50") : 
                    Color.ParseColor("#F44336"));
            }

            if (btnConnect != null)
                btnConnect.Text = connected ? "断开" : "连接";

            bool enableControls = connected;
            if (btnSend != null) btnSend.Enabled = enableControls;
            if (btnPlay != null) btnPlay.Enabled = enableControls;
            if (btnStop != null) btnStop.Enabled = enableControls;
        }

        private void BtnSelectImage_Click(object? sender, EventArgs e)
        {
            Intent intent = new Intent(Intent.ActionPick);
            intent.SetType("image/*");
            StartActivityForResult(intent, REQUEST_SELECT_IMAGE);
        }

        protected override void OnActivityResult(int requestCode, Result resultCode, Intent? data)
        {
            base.OnActivityResult(requestCode, resultCode, data);

            if (requestCode == REQUEST_SELECT_IMAGE && resultCode == Result.Ok && data?.Data != null)
            {
                try
                {
                    var uri = data.Data;
                    using var stream = ContentResolver?.OpenInputStream(uri!);
                    if (stream != null)
                    {
                        var bitmap = BitmapFactory.DecodeStream(stream);
                        if (bitmap != null)
                        {
                            LoadImage(bitmap);
                        }
                    }
                }
                catch (Exception ex)
                {
                    Log($"加载图片失败: {ex.Message}");
                    Toast.MakeText(this, "加载图片失败", ToastLength.Short)?.Show();
                }
            }
        }

        private void BtnTestPattern_Click(object? sender, EventArgs e)
        {
            var bitmap = ImageProcessor.GenerateTestPattern();
            LoadImage(bitmap);
            Log("生成测试图案");
        }

        private void BtnRainbow_Click(object? sender, EventArgs e)
        {
            var bitmap = ImageProcessor.GenerateRainbow();
            LoadImage(bitmap);
            Log("生成彩虹渐变");
        }

        private void BtnNumbers_Click(object? sender, EventArgs e)
        {
            var bitmap = ImageProcessor.GenerateNumbers();
            LoadImage(bitmap);
            Log("生成数字0-9图案");
        }

        private void LoadImage(Bitmap bitmap)
        {
            currentBitmap = bitmap;
            gifFrames.Clear();
            gifFrames.Add(bitmap);
            cylinderFrames.Clear();

            // Convert to cylinder data
            float brightness = (seekBrightness?.Progress ?? 30) / 100f;
            var cylinderData = ImageProcessor.ConvertToCylinderData(bitmap, brightness);
            cylinderFrames.Add(cylinderData);

            // Update UI
            currentFrameIndex = 0;
            if (seekFrame != null)
            {
                seekFrame.Max = 0;
                seekFrame.Progress = 0;
            }
            
            if (txtFrame != null)
                txtFrame.Text = "1/1";
            
            if (txtFrameInfo != null)
                txtFrameInfo.Text = $"图片: {bitmap.Width}x{bitmap.Height}";

            UpdateFramePreview();
            Log($"加载图片: {bitmap.Width}x{bitmap.Height}");
        }

        private void UpdateFramePreview()
        {
            if (currentFrameIndex >= gifFrames.Count || currentFrameIndex >= cylinderFrames.Count)
                return;

            // Show original
            var originalBitmap = gifFrames[currentFrameIndex];
            if (imgOriginalPreview != null)
                imgOriginalPreview.SetImageBitmap(originalBitmap);

            // Show cylinder preview
            var cylinderData = cylinderFrames[currentFrameIndex];
            var cylinderPreview = ImageProcessor.CreateCylinderPreview(cylinderData);
            if (imgCylinderPreview != null)
                imgCylinderPreview.SetImageBitmap(cylinderPreview);

            if (txtFrame != null)
                txtFrame.Text = $"{currentFrameIndex + 1}/{gifFrames.Count}";
        }

        private async void BtnSend_Click(object? sender, EventArgs e)
        {
            if (bluetoothHelper == null || !bluetoothHelper.IsConnected)
            {
                Toast.MakeText(this, "请先连接蓝牙设备", ToastLength.Short)?.Show();
                return;
            }

            if (cylinderFrames.Count == 0)
            {
                Toast.MakeText(this, "请先选择图片", ToastLength.Short)?.Show();
                return;
            }

            if (isSending)
            {
                sendCancellation?.Cancel();
                return;
            }

            try
            {
                isSending = true;
                sendCancellation = new CancellationTokenSource();
                
                if (btnSend != null) btnSend.Enabled = false;

                var frameData = cylinderFrames[currentFrameIndex];
                
                // Apply current brightness
                float brightness = (seekBrightness?.Progress ?? 30) / 100f;
                frameData = ImageProcessor.ApplyBrightness(frameData, brightness);

                Log($"开始发送帧 {currentFrameIndex + 1}, {frameData.Length} 字节...");

                await povProtocol!.SendCompleteFrameAsync(frameData, 
                    progress =>
                    {
                        RunOnUiThread(() =>
                        {
                            if (progressBar != null) progressBar.Progress = progress;
                            if (txtProgress != null) txtProgress.Text = $"{progress}%";
                        });
                    },
                    sendCancellation.Token);

                Log("发送完成!");
                Toast.MakeText(this, "发送成功", ToastLength.Short)?.Show();
            }
            catch (System.OperationCanceledException)
            {
                Log("发送已取消");
            }
            catch (Exception ex)
            {
                Log($"发送失败: {ex.Message}");
                Toast.MakeText(this, $"发送失败: {ex.Message}", ToastLength.Long)?.Show();
            }
            finally
            {
                isSending = false;
                RunOnUiThread(() =>
                {
                    if (btnSend != null) btnSend.Enabled = true;
                    if (progressBar != null) progressBar.Progress = 0;
                    if (txtProgress != null) txtProgress.Text = "0%";
                });
            }
        }

        private async void BtnPlay_Click(object? sender, EventArgs e)
        {
            if (povProtocol == null) return;
            
            try
            {
                await povProtocol.SendPlayCommandAsync();
                Log("发送播放命令");
            }
            catch (Exception ex)
            {
                Log($"播放命令失败: {ex.Message}");
            }
        }

        private async void BtnStop_Click(object? sender, EventArgs e)
        {
            if (povProtocol == null) return;
            
            try
            {
                await povProtocol.SendStopCommandAsync();
                Log("发送停止命令");
            }
            catch (Exception ex)
            {
                Log($"停止命令失败: {ex.Message}");
            }
        }

        private void Log(string message)
        {
            RunOnUiThread(() =>
            {
                if (txtLog != null)
                {
                    string timestamp = DateTime.Now.ToString("HH:mm:ss");
                    txtLog.Text = $"{timestamp} - {message}\n{txtLog.Text}";
                }
            });
        }

        protected override void OnDestroy()
        {
            base.OnDestroy();
            bluetoothHelper?.Disconnect();
            
            // Clean up bitmaps
            currentBitmap?.Dispose();
            foreach (var bitmap in gifFrames)
            {
                bitmap?.Dispose();
            }
        }
    }
}