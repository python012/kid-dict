@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

if not exist "data\ecdict.db" (
  echo 第一次运行，正在把 ECDICT 的 CSV 转成数据库（约 6 秒）...
  "%PY%" build_db.py
  if errorlevel 1 (
    echo.
    echo 建库失败，请确认已下载 data\ecdict.csv。
    pause
    exit /b 1
  )
)

"%PY%" app.py %*
if errorlevel 1 pause
