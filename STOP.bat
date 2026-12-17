@echo off
setlocal
cd /d "%~dp0"
docker compose stop && exit /b 0
echo Could not stop HearSafe. Check Docker Desktop.
pause
exit /b 1
