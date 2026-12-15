# HearSafe WAV inspector

This API is a companion to [HearSafe](https://github.com/4anti/HearSafe), the original desktop app for exploring WAV files and live microphone input.

Inspect short 16-bit PCM recordings and follow an upload from HTTP response to metrics and structured logs. All audio processing happens in memory. Digital levels cannot measure the loudness reaching a person's ears.

## Start the full lab

Install Docker with Compose v2 and uv. Start the Linux container engine and verify that `docker info` shows a server. Run commands from this directory with ports 8000, 3000 and 9090 available.

On Windows PowerShell run `.\start.ps1`. It creates a session password if necessary, builds the image, starts Compose, generates four batches and checks Grafana. For manual startup in PowerShell use the following commands.

```powershell
$env:GRAFANA_PASSWORD = [guid]::NewGuid().ToString("N")
docker compose up --build -d --wait
uv run demo.py 4
uv run verify_stack.py
```

On Linux or macOS use `export GRAFANA_PASSWORD="$(openssl rand -hex 20)"` before the same three commands. Keep that terminal open for Compose commands. Use `docker compose down` to stop, retaining named volumes. Grafana allows local viewer access. Do not expose this lab to the internet.

1. Open [the inspector](http://127.0.0.1:8000) and click **Try a test tone**.
   Compare HTTP 200 with **Try invalid file** (HTTP 422). Expand **What happens after an upload?** and use the header links to check the dashboard and alerts. The monitoring links appear when running with Compose.
2. Check [Prometheus targets](http://127.0.0.1:9090/targets) for the hearsafe job.
3. Open [Grafana](http://127.0.0.1:3000/d/hearsafe). Allow a few scrape intervals. Repeat `uv run demo.py 4` after 15 seconds to get meaningful changes in the latency histogram.
4. In Grafana Explore select Loki and search `{job="hearsafe"} |= "upload_rejected"`. Filter with `{job="hearsafe"} | json | level="warning"`. Use a request ID from the page to locate an individual upload.
5. To exercise the availability alert, run `docker compose stop api`. Watch [Prometheus alerts](http://127.0.0.1:9090/alerts) for about 35 seconds. Run `docker compose start api` and check that the alert clears. This tests scrape availability, not every API function.

## Run just the application

With uv installed, run `uv sync --locked`, `uv run pytest -q` and `uv run uvicorn main:app --no-access-log`. Use a second terminal to run `uv run demo.py 1`. Stop the standalone server before starting Compose.

| Request | Result |
| --- | --- |
| GET / | Browser interface |
| GET /health | Decode a known signal and check RMS. Returns 503 if the probe fails |
| GET /metrics | Prometheus exposition format |
| POST /analyze | Send raw WAV bytes, not multipart form data |

```sh
curl --data-binary @../lab-samples/tone-1s.wav -H "Content-Type: audio/wav" http://127.0.0.1:8000/analyze
```

The demo writes synthetic files to a sibling lab-samples directory. Each round sends one invalid recording and three valid tones of 1, 10 and 60 seconds. Expect one 422 and three 200 responses. Uploads above 8 MiB return 413. A null dBFS value represents digital silence. Full-scale samples suggest possible clipping but cannot establish distortion on their own.

## How the pieces fit

```mermaid
flowchart LR
  Push --> Actions --> Tests --> Image --> Compose
  Compose --> Check[Verify metrics and logs]
  Check -->|main only| GHCR
  Browser --> API
  Prometheus -->|GET /metrics| API
  API -->|JSON lines| Volume --> Alloy --> Loki
  Grafana --> Prometheus
  Grafana --> Loki
```

Docker packages a single Uvicorn worker. Compose provides service names for internal connections. The shared log volume lets Alloy follow the application file without mounting the Docker socket. Prometheus reads counters and latency buckets every five seconds. The failed uploads panel counts HTTP 4xx and 5xx events in Loki over the selected time range. Each verification sends one additional invalid file and checks for its exact request ID in the warning stream. The dashboard uses the 95th percentile of successful requests over two minutes. A quiet interval can have no percentile.

The workflow builds Python bytecode, runs tests, packages the image and checks a temporary Compose deployment. Only a successful push to main can publish the same image to GHCR with a commit SHA tag. This requires package write permission. The workflow does not deploy to a permanent host.

If checks fail, inspect `docker compose ps` and `docker compose logs --tail 40 api alloy loki`. Check that the app has received traffic. Use `promtool test rules monitoring/test-alert.yml` to verify alert timing independently. Keep personal information, local settings, reports and real recordings out of version control.
