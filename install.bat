@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Abo Hatem Voice - install / update ===

py -3.12 --version >nul 2>nul
if errorlevel 1 (
  echo Python 3.12 not found - installing it now with winget ...
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  py -3.12 --version >nul 2>nul
  if errorlevel 1 (
    echo.
    echo [X] Could not install Python 3.12 automatically.
    echo     Download it from: https://www.python.org/downloads/release/python-31210/
    echo     Choose "Windows installer (64-bit)", install it, then run install.bat again.
    pause
    exit /b 1
  )
)

if exist .venv\Scripts\python.exe (
  .venv\Scripts\python.exe -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,12) else 1)"
  if errorlevel 1 (
    echo Old environment uses another Python - rebuilding ...
    rmdir /s /q .venv
  )
)
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv || goto :fail
)
set PY=.venv\Scripts\python.exe
%PY% -m pip install --upgrade pip || goto :fail
echo --- numpy (ready-made wheel, no compiling) ---
%PY% -m pip install "numpy<2" --only-binary=:all: || goto :fail
echo --- PyTorch for RTX 50 series (CUDA 12.8) ---
%PY% -m pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128 || goto :fail
echo --- audio libraries + AI models ---
%PY% -m pip install -r requirements.txt --only-binary=numpy || goto :fail
echo --- checking everything (first time downloads the AI models) ---
%PY% check_install.py || goto :fail
echo.
echo [OK] Done. Run start.bat
pause
exit /b 0

:fail
echo.
echo [X] Install failed - send a screenshot of the error above.
pause
exit /b 1
