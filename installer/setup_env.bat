@echo off
chcp 65001 >nul
title Abo Hatem Voice - Setup AI engine
cd /d "%~dp0.."
echo ============================================================
echo   Abo Hatem Voice - installing the AI engine
echo   (Python 3.12 + PyTorch + AI models, about 3 GB download)
echo   Please keep this window open until it finishes.
echo ============================================================
echo.

set "UV=%~dp0bin\uv.exe"
if not exist "%UV%" set "UV=uv"
set "UV_PYTHON_INSTALL_DIR=%CD%\python"
set "UV_CACHE_DIR=%CD%\.uvcache"
set "UV_LINK_MODE=copy"

"%UV%" venv --python 3.12 --python-preference only-managed --allow-existing .venv
if errorlevel 1 goto :fail
set "PY=%CD%\.venv\Scripts\python.exe"

set "TORCH_INDEX=https://download.pytorch.org/whl/cu128"
nvidia-smi >nul 2>nul
if errorlevel 1 (
  echo No NVIDIA GPU found - installing the CPU version of PyTorch.
  set "TORCH_INDEX=https://download.pytorch.org/whl/cpu"
)

echo.
echo --- PyTorch ---
"%UV%" pip install --python "%PY%" torch torchvision torchaudio --index-url %TORCH_INDEX%
if errorlevel 1 goto :fail

echo.
echo --- audio libraries ---
"%UV%" pip install --python "%PY%" -r requirements.txt
if errorlevel 1 goto :fail

echo.
echo --- downloading and testing the AI models ---
"%PY%" check_install.py
if errorlevel 1 goto :fail

"%UV%" cache clean >nul 2>nul
if exist .uvcache rmdir /s /q .uvcache
echo.
echo [OK] Abo Hatem Voice is ready.
timeout /t 5 >nul
exit /b 0

:fail
echo.
echo [X] Setup failed. Check your internet connection and run
echo     "Repair AI engine" from the Start menu, or open an issue on GitHub
echo     with a screenshot of this window.
pause
exit /b 1
