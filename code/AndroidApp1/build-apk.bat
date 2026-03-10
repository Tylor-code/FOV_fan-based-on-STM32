@echo off
chcp 65001 >nul
color 0A

echo ╔════════════════════════════════════════════════════════════╗
echo ║                                                            ║
echo ║          POV LED Controller - APK生成工具                  ║
echo ║                                                            ║
echo ╚════════════════════════════════════════════════════════════╝
echo.

cd /d "%~dp0"

echo [信息] 当前目录: %CD%
echo.

:menu
echo ┌────────────────────────────────────────────────────────────┐
echo │  请选择操作：                                              │
echo │                                                            │
echo │  [1] 生成 Debug APK（快速，用于测试）                      │
echo │  [2] 生成 Release APK（优化，用于发布）                    │
echo │  [3] 清理项目                                              │
echo │  [4] 部署到已连接的设备                                    │
echo │  [5] 检查已连接的设备                                      │
echo │  [0] 退出                                                  │
echo │                                                            │
echo └────────────────────────────────────────────────────────────┘
echo.

set /p choice="请输入选项 [0-5]: "

if "%choice%"=="1" goto build_debug
if "%choice%"=="2" goto build_release
if "%choice%"=="3" goto clean
if "%choice%"=="4" goto deploy
if "%choice%"=="5" goto check_device
if "%choice%"=="0" goto end
goto menu

:build_debug
echo.
echo ═══════════════════════════════════════════════════════════
echo  生成 Debug APK
echo ═══════════════════════════════════════════════════════════
echo.

echo [1/2] 清理旧文件...
dotnet clean -c Debug

echo.
echo [2/2] 编译 Debug APK...
dotnet build -c Debug

if %errorlevel% equ 0 (
    echo.
    echo ┌────────────────────────────────────────────────────────────┐
    echo │  ? Debug APK 生成成功！                                    │
    echo └────────────────────────────────────────────────────────────┘
    echo.
    echo APK文件位置:
    echo %CD%\bin\Debug\net9.0-android\com.companyname.AndroidApp1-Signed.apk
    echo.
    
    set /p open="是否打开APK所在文件夹？(Y/N): "
    if /i "%open%"=="Y" explorer "%CD%\bin\Debug\net9.0-android"
) else (
    echo.
    echo ? 编译失败，请检查错误信息
)

echo.
pause
goto menu

:build_release
echo.
echo ═══════════════════════════════════════════════════════════
echo  生成 Release APK
echo ═══════════════════════════════════════════════════════════
echo.

echo [1/2] 清理旧文件...
dotnet clean -c Release

echo.
echo [2/2] 编译 Release APK（优化版本）...
dotnet build -c Release

if %errorlevel% equ 0 (
    echo.
    echo ┌────────────────────────────────────────────────────────────┐
    echo │  ? Release APK 生成成功！                                  │
    echo └────────────────────────────────────────────────────────────┘
    echo.
    echo APK文件位置:
    echo %CD%\bin\Release\net9.0-android\com.companyname.AndroidApp1-Signed.apk
    echo.
    
    set /p open="是否打开APK所在文件夹？(Y/N): "
    if /i "%open%"=="Y" explorer "%CD%\bin\Release\net9.0-android"
) else (
    echo.
    echo ? 编译失败，请检查错误信息
)

echo.
pause
goto menu

:clean
echo.
echo ═══════════════════════════════════════════════════════════
echo  清理项目
echo ═══════════════════════════════════════════════════════════
echo.

echo [执行] 清理所有生成文件...
dotnet clean

echo.
echo ? 清理完成！
echo.
pause
goto menu

:deploy
echo.
echo ═══════════════════════════════════════════════════════════
echo  部署到设备
echo ═══════════════════════════════════════════════════════════
echo.

echo [检查] 正在检测已连接的设备...
adb devices

echo.
echo [部署] 开始编译并部署...
dotnet build -t:Run

if %errorlevel% equ 0 (
    echo.
    echo ┌────────────────────────────────────────────────────────────┐
    echo │  ? 部署成功！应用已安装到设备                              │
    echo └────────────────────────────────────────────────────────────┘
) else (
    echo.
    echo ? 部署失败，请检查：
    echo   1. 设备是否已连接
    echo   2. USB调试是否已启用
    echo   3. 是否授权了USB调试
)

echo.
pause
goto menu

:check_device
echo.
echo ═══════════════════════════════════════════════════════════
echo  检查已连接的设备
echo ═══════════════════════════════════════════════════════════
echo.

echo [执行] 列出已连接的设备...
echo.
adb devices -l

echo.
echo 说明:
echo   - device: 设备已连接且可用
echo   - unauthorized: 请在手机上授权USB调试
echo   - offline: 设备离线，请检查连接
echo.

echo [执行] 获取设备详细信息...
for /f "tokens=1" %%d in ('adb devices ^| findstr "device" ^| findstr /v "List"') do (
    echo.
    echo 设备 %%d 信息:
    echo   Android版本:
    adb -s %%d shell getprop ro.build.version.release
    echo   设备型号:
    adb -s %%d shell getprop ro.product.model
    echo   制造商:
    adb -s %%d shell getprop ro.product.manufacturer
)

echo.
pause
goto menu

:end
echo.
echo 感谢使用！
echo.
exit
