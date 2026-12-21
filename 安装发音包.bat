@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo 正在创建 .venv ...
  python -m venv .venv || goto :fail
)

set "PY=.venv\Scripts\python.exe"
"%PY%" -m pip install --upgrade pip
"%PY%" -m pip install -r requirements-docker.txt || goto :fail

if not exist "data\models" mkdir "data\models"
set "BASE=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"

if not exist "data\models\kokoro-v1.0.onnx" (
  echo 正在下载 kokoro-v1.0.onnx ^(约 310MB^) ...
  curl -fL -o "data\models\kokoro-v1.0.onnx" "%BASE%/kokoro-v1.0.onnx" || goto :fail
)
if not exist "data\models\voices-v1.0.bin" (
  echo 正在下载 voices-v1.0.bin ...
  curl -fL -o "data\models\voices-v1.0.bin" "%BASE%/voices-v1.0.bin" || goto :fail
)

echo.
echo 安装完成！现在可以双击「启动小小词典.bat」查词了。
pause
exit /b 0

:fail
echo.
echo 安装失败，请检查 Python 3.12+ 与网络连接。
pause
exit /b 1
