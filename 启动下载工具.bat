@echo off
title Douyin Video Downloader
cd /d "%~dp0"

REM If port 5000 is already LISTENING, the service is running - just open the browser.
REM (match LISTENING only, so TIME_WAIT leftovers do not trigger a false positive)
netstat -ano | findstr /R /C:":5000 .*LISTENING" >nul 2>&1
if not errorlevel 1 (
    echo.
    echo  [Douyin Downloader] Service is already running. Opening browser...
    echo.
    start "" "http://127.0.0.1:5000"
    exit /b
)

echo.
echo  ==============================================
echo    Douyin Video Downloader is starting...
echo    The browser will open automatically.
echo    Close this window to stop the service.
echo  ==============================================
echo.
python app.py

echo.
echo  [Douyin Downloader] Service stopped.
pause
