# HearSafe API

[![Build, test and package](https://github.com/4anti/hearsafe-api/actions/workflows/ci.yml/badge.svg)](https://github.com/4anti/hearsafe-api/actions/workflows/ci.yml)

HearSafe analyzes WAV recordings and shows how an API handles both valid and damaged files. You can send a recording from the browser, inspect the response and find the same request in Grafana.

This project adapts the audio analysis in the [original HearSafe desktop app](https://github.com/4anti/HearSafe) for a containerized web service.

## Get started

Download and extract the repository ZIP, then choose how to run the project.

| Goal | What to do |
| --- | --- |
| Explore without installing anything | Double-click `PREVIEW.html`. It simulates the request flow and recovery sequence offline. |
| Run the full lab on Windows | With Docker Desktop installed, double-click `START.bat`. The browser opens after startup. Use `STOP.bat` when finished. |
| Run from a terminal | Start Docker with Compose v2 or later. In the folder containing `docker-compose.yml`, run the command below. |

```sh
docker compose up --build -d --wait
```

The first build needs internet access. Docker runs all five services, so you can use the full lab without installing Python. Open the [audio lab](http://127.0.0.1:8000/) and select **Check again** to verify readiness. To stop the services and retain their data, run `docker compose stop`.

## Check the lab from Windows CMD

Open the extracted folder containing `docker-compose.yml` in File Explorer. Type `cmd` in the address bar and press Enter. With the lab running on its default ports, run these commands one at a time.

```bat
docker compose ps --services --status running
curl.exe -fsS http://127.0.0.1:8000/health
curl.exe -fsS http://127.0.0.1:8000/services
```

Expect five containers (`api`, `prometheus`, `grafana`, `loki`, `alloy`), then `{"status":"ok"}` and five `true` values. A container can be running while its service is still starting. If a probe returns `false`, wait a few seconds and repeat the last command.

<details>
<summary><strong>Verify a rejection, its log entry and the Prometheus counter</strong></summary>

Send a deliberately invalid recording. The first command should return **HTTP 422** and a `request_id`. Look for that ID in the second command's output.

```bat
curl.exe -i -H "Content-Type: audio/wav" --data-binary "invalid" http://127.0.0.1:8000/analyze
docker compose logs --tail 20 api | findstr /C:"upload_rejected"
curl.exe -fsS http://127.0.0.1:8000/metrics | findstr /B "hearsafe_requests_total"
```

The counter for `status="422"` increases with each rejection. To check that Prometheus can scrape the API, run the following query and look for a final sample value of `"1"` for the `hearsafe` job.

```bat
curl.exe -fsS "http://127.0.0.1:9090/api/v1/query?query=up"
```

</details>

## Follow one rejected upload

1. Select **Start guided demo** and keep the tab active for about 90 seconds. The demo sends valid recordings, introduces six malformed files and resumes valid traffic.
2. Select **Download report** to review the checks. In [Request history](http://127.0.0.1:8000/#history), select **Inspect** on a **422** response, then **Copy request ID**.
3. Open the [Grafana dashboard](http://127.0.0.1:3000/d/hearsafe) and find that ID under **Rejected uploads**. Allow a few seconds for the log to arrive.

**Why does a 422 count as a passing test?** The test sent a damaged file and expected the API to reject it. Grafana records the rejection, while the test confirms that validation worked. An unexpected 500 response would fail the check.

The [Activity](http://127.0.0.1:8000/#overview) section separates rejected uploads (4xx) from server errors (5xx). Totals cover the API's uptime. The graph shows up to 60 seconds of traffic observed in the current tab. Open **Tools** for Grafana, alerts, health, metrics and Swagger.

## What we learned

- **Testing** taught us to define the expected result for each input. A silent recording is valid audio, a damaged header should return 422 and a file over 8 MiB should return 413.
- **Monitoring** taught us how to investigate a failure. Prometheus shows when rejections increased. The request ID leads to the individual warning that Alloy forwarded to Loki.
- **Deployment** taught us to check the running system after building it. Docker Compose starts the services together. The [CI workflow](.github/workflows/ci.yml) then checks the API, browser behavior and delivery of a specific log entry before publishing an image.

## Technical reference

[API documentation](http://127.0.0.1:8000/docs) · [Prometheus targets](http://127.0.0.1:9090/targets) · [Alert rules](http://127.0.0.1:9090/alerts)

<details>
<summary><strong>Audio requirements and API example</strong></summary>

Send a mono or stereo 16-bit PCM WAV file up to 8 MiB. The API processes it in memory and returns duration, sample rate, channel count, peak and RMS levels, full-scale samples and a request ID.

```sh
curl --data-binary @recording.wav -H "Content-Type: audio/wav" http://127.0.0.1:8000/analyze
```

Digital levels describe the recording. They cannot establish whether playback is safe for hearing.

</details>

<details>
<summary><strong>Service checks and troubleshooting</strong></summary>

The browser checks readiness every ten seconds. **Check again** requests fresh results. **Unavailable** means a probe failed. **Unknown** means the browser could not verify the service.

| Symptom | Next step |
| --- | --- |
| Docker cannot connect | Start Docker and confirm that `docker info` shows a server. |
| Port conflict | Check ports 8000, 3000 and 9090. |
| Empty latency graph | Generate traffic and wait for several five-second Prometheus scrapes. |
| Missing logs | Run `docker compose ps`, then `docker compose logs --tail 40 api alloy loki`. |

The browser calculates P95 from the latest 100 successful uploads. Grafana estimates P95 over a two-minute window, so the figures can differ.

</details>

<details>
<summary><strong>Run the automated tests</strong></summary>

Install [uv](https://docs.astral.sh/uv/) for development. Run these commands from the project directory. The last three require the full lab, and the browser check also requires Google Chrome.

```sh
uv run pytest -q
uv run demo.py 4
uv run verify_stack.py
uv run --with playwright python browser_demo_check.py
```

The demo generates sample traffic. The verification script checks the dashboard and metrics, submits a malformed file and looks for its exact request ID in Loki.

</details>
