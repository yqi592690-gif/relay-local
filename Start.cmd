@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "NoDefaultCurrentDirectoryInExePath=1"
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
set "PYLAUNCHER_ALLOW_INSTALL="
set "PYLAUNCHER_ALWAYS_INSTALL="
set "PYLAUNCHER_DRYRUN="
set "smoke="
if /i "%~1"=="--smoke-test" set "smoke=--smoke-test"
set "oldcp="
for /f "tokens=2 delims=:" %%A in ('chcp') do set "oldcp=%%A"
chcp 65001 >nul
set "rc=1"
pushd "%~dp0" >nul 2>&1
if errorlevel 1 goto folder_error
if not exist "relay.py" goto missing_file

set "probe=import sys, tkinter; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
set "runtime=python"
python -I -c "%probe%" >nul 2>&1
if not errorlevel 1 goto launch
set "runtime=py -3"
py -3 -I -c "%probe%" >nul 2>&1
if not errorlevel 1 goto launch
echo Relay 需要带 Tcl/Tk 的 Python 3.10 或更高版本。
echo Python 3.10+ with Tcl/Tk is required.
echo 可在 Python 安装程序中选择 Modify，勾选 Tcl/Tk and IDLE。
echo https://www.python.org/downloads/windows/
echo 完成后重新打开 Start.cmd，或改用已打包的 Windows 版。
goto cleanup

:launch
%runtime% -E -s -B -X utf8 "relay.py" %smoke%
set "rc=%errorlevel%"
if "%rc%"=="0" goto cleanup
echo Relay 启动或运行出错。请查看上方提示，分享报错前请遮住个人信息。
goto cleanup

:missing_file
echo 缺少 relay.py。请先完整解压压缩包，再双击 Start.cmd。
echo Extract the entire archive before opening Start.cmd.
goto cleanup

:folder_error
echo 无法进入程序目录。请将压缩包解压到可访问的本地文件夹。
echo Cannot open the app folder. Extract to a local directory.
goto finish

:cleanup
popd
:finish
if defined oldcp chcp %oldcp% >nul
if not "%rc%"=="0" if not defined smoke if not defined CI pause
exit /b %rc%
