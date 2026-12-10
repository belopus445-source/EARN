@echo off
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 start_windows.py %*
) else (
    python start_windows.py %*
)
if errorlevel 1 (
    echo.
    echo Запуск завершился с ошибкой. Убедись, что установлен Python 3.11+ с https://www.python.org/downloads/
    pause
)
