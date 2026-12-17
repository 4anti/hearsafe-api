@echo off
setlocal
cd /d "%~dp0"
where docker >nul 2>&1 || goto missing
docker info >nul 2>&1 && goto ready
echo Waiting for Docker Desktop...
if exist "%ProgramFiles%\Docker\Docker\Docker Desktop.exe" start "" "%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
for /L %%i in (1,1,45) do (
  timeout /t 2 /nobreak >nul
  docker info >nul 2>&1 && goto ready
)
echo Docker is unavailable. Start Docker Desktop in Linux container mode and retry.
goto failed
:ready
echo Starting HearSafe. The first build requires internet access.
docker compose up --build -d --wait --wait-timeout 180 || goto failed
if not defined API_PORT set "API_PORT=8000"
if not defined HEARSAFE_NO_BROWSER start "" "http://127.0.0.1:%API_PORT%/"
exit /b 0
:missing
echo Docker Desktop is required for the full lab. Open PREVIEW.html for a simulation.
:failed
echo Check Docker Compose and ports 8000, 3000 and 9090.
pause
exit /b 1
