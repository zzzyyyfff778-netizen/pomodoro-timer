@echo off
chcp 65001 >nul
title 🍅 番茄钟

echo.
echo   🍅 正在启动番茄钟...
echo.

cd /d "%~dp0"

:: Use local Python
set PYTHON=%LOCALAPPDATA%\Programs\Python\Python313\python.exe
if exist "%PYTHON%" goto :python_ok
:: Fallback: try PATH python
set PYTHON=python
%PYTHON% --version >nul 2>&1
if %errorlevel% neq 0 (
    echo   ❌ 未找到 Python，请先安装 Python 3
    echo   https://www.python.org/downloads/
    pause
    exit /b 1
)
:python_ok

:: Check Flask
%PYTHON% -c "import flask" >nul 2>&1
if %errorlevel% neq 0 (
    echo   📦 正在安装 Flask...
    %PYTHON% -m pip install flask
)

:: Start server
start "" http://127.0.0.1:5000
%PYTHON% app.py
pause
