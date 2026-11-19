@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-platform.ps1" %*
exit /b %ERRORLEVEL%
