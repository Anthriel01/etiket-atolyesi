@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title Etiket Atolyesi

set "PY="
py -3 -c "import sys" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys" >nul 2>&1 && set "PY=python"
if not defined PY (
    echo Python 3 bulunamadi. python.org adresinden kurup yeniden dene.
    goto :fail
)
where ffmpeg >nul 2>&1 || echo Uyari: ffmpeg yok, dalga formu cizilemez. Kurmak icin: winget install Gyan.FFmpeg

rem .ok, son basarili kurulumun requirements.txt kopyasidir.
fc /b "backend\requirements.txt" "backend\.venv\.ok" >nul 2>&1
if errorlevel 1 (
    echo Python ortami hazirlaniyor...
    if not exist "backend\.venv\Scripts\python.exe" %PY% -m venv backend\.venv
    backend\.venv\Scripts\python.exe -m pip --version >nul 2>&1 || backend\.venv\Scripts\python.exe -m ensurepip >nul
    backend\.venv\Scripts\python.exe -m pip install -q -r backend\requirements.txt || goto :fail
    copy /y "backend\requirements.txt" "backend\.venv\.ok" >nul
)

rem Arayuz yalnizca frontend degistiginde yeniden derlenir.
set "UI_REV=none"
for /f %%i in ('git rev-parse HEAD:frontend 2^>nul') do set "UI_REV=%%i"
set "BUILT_REV="
if exist "backend\app\static\.rev" set /p BUILT_REV=<"backend\app\static\.rev"
set "NEED_UI="
if not exist "backend\app\static\index.html" set "NEED_UI=1"
if not "%UI_REV%"=="none" if not "%UI_REV%"=="%BUILT_REV%" set "NEED_UI=1"
if defined NEED_UI (
    where npm >nul 2>&1 || (echo Node.js bulunamadi. & goto :fail)
    echo Arayuz derleniyor...
    pushd frontend
    call npm install --silent || goto :fail
    call npm run build || goto :fail
    popd
    >"backend\app\static\.rev" echo %UI_REV%
)

echo Etiket Atolyesi: http://127.0.0.1:8790  (durdurmak icin bu pencereyi kapat)
start "" cmd /c "ping -n 3 127.0.0.1 >nul & start http://127.0.0.1:8790"
backend\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --app-dir backend --host 127.0.0.1 --port 8790 || goto :fail
goto :eof

:fail
echo.
echo Etiket Atolyesi bir hatayla durdu. Yukaridaki iletiye bak.
pause
exit /b 1
