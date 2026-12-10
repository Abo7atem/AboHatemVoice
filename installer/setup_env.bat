@echo off
chcp 65001 >nul
title Abo Hatem Voice - Setup AI engine
cd /d "%~dp0.."
echo ============================================================
echo   Abo Hatem Voice - installing the AI engine
echo   (PyTorch + AI models, about 3 GB download)
echo   Please keep this window open until it finishes.
echo ============================================================
echo.

if exist ".ready" del /q ".ready"
set "PY=%CD%\python\python.exe"
if not exist "%PY%" (
  echo [X] The bundled Python is missing. Please reinstall Abo Hatem Voice.
  goto :fail
)
set "UV=%~dp0bin\uv.exe"
if not exist "%UV%" set "UV=uv"
set "UV_CACHE_DIR=%CD%\.uvcache"
set "UV_LINK_MODE=copy"
set "UV_PYTHON_DOWNLOADS=never"

set "TORCH_INDEX=https://download.pytorch.org/whl/cu128"
nvidia-smi >nul 2>nul
if errorlevel 1 (
  echo No NVIDIA GPU found - installing the CPU version of PyTorch.
  set "TORCH_INDEX=https://download.pytorch.org/whl/cpu"
)

echo --- PyTorch ---
"%UV%" pip install --python "%PY%" --break-system-packages torch torchvision torchaudio --index-url %TORCH_INDEX%
if errorlevel 1 goto :fail

echo.
echo --- audio libraries ---
"%UV%" pip install --python "%PY%" --break-system-packages -r requirements.txt
if errorlevel 1 goto :fail

echo.
echo --- downloading and testing the AI models ---
"%PY%" check_install.py
if errorlevel 1 goto :fail

echo ok> ".ready"
"%UV%" cache clean >nul 2>nul
if exist .uvcache rmdir /s /q .uvcache
echo.
echo [OK] Abo Hatem Voice is ready.
timeout /t 4 >nul
exit /b 0

:fail
echo.
echo [X] Setup failed. Check your internet connection and open
echo     Abo Hatem Voice again - setup will retry automatically.
echo     If it keeps failing, open an issue on GitHub with a screenshot.
pause
exit /b 1
