$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (!$env:GRAFANA_PASSWORD) { $env:GRAFANA_PASSWORD = [guid]::NewGuid().ToString("N") }
docker compose up --build -d --wait --wait-timeout 180
if ($LASTEXITCODE) { throw "Compose failed. Check Docker and ports 8000, 9090 and 3000." }
uv run demo.py 4
if ($LASTEXITCODE) { throw "Traffic generation failed." }
uv run verify_stack.py
if ($LASTEXITCODE) { throw "Telemetry verification failed." }
