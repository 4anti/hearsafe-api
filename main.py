"""Inspect short recordings without saving the uploaded audio."""
import io
import os
import json
import math
import logging
from logging.handlers import RotatingFileHandler
import struct
import sys
import time
import uuid
import wave
from pathlib import Path

import numpy as np
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.concurrency import run_in_threadpool

app = FastAPI(openapi_url=None)
log = logging.getLogger("hearsafe")
log.setLevel(logging.INFO)
log.propagate = False
log.addHandler(logging.StreamHandler(sys.stdout))
if os.getenv("LOG_FILE"):
    log.addHandler(RotatingFileHandler(os.environ["LOG_FILE"], maxBytes=2000000, backupCount=2))
LIMIT = 8 * 1024 * 1024
requests = Counter("hearsafe_requests", "Analysis attempts by HTTP status", ["status"])
latency = Histogram("hearsafe_analysis_seconds", "Successful analysis including upload",
                    buckets=(.001, .005, .01, .025, .05, .1, .25, .5, 1, 2, 5))


def dbfs(amplitude):
    return round(20 * math.log10(amplitude), 2) if amplitude else None


def inspect_wav(data):
    try:
        with wave.open(io.BytesIO(data)) as wav:
            channels, width, rate, frames, kind, _ = wav.getparams()
            if width != 2 or channels not in (1, 2) or kind != "NONE":
                raise HTTPException(422, "Use 16-bit PCM, mono or stereo.")
            if not rate or not frames:
                raise HTTPException(422, "The recording contains no playable frames.")
            raw = wav.readframes(min(frames, LIMIT // (channels * width)))
            if len(raw) != frames * channels * width:
                raise HTTPException(422, "Incomplete audio data.")
    except (wave.Error, EOFError, struct.error, ValueError, OSError):
        raise HTTPException(422, "Invalid WAV header. Try a 16-bit PCM WAV file.")

    samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
    rms = float(np.sqrt(np.mean(samples ** 2, dtype=np.float64)))
    rails = int(np.count_nonzero((samples == -1) | (samples == 32767 / 32768)))
    # Preserve peaks from both channels even if the signals have opposite phase.
    peaks = np.abs(samples).reshape(-1, channels).max(axis=1)
    step = math.ceil(frames / 160)
    envelope = np.maximum.reduceat(peaks, np.arange(0, frames, step))
    return dict(duration_seconds=round(frames / rate, 6), sample_rate_hz=rate,
                channels=channels, peak_dbfs=dbfs(float(peaks.max())), rms_dbfs=dbfs(rms),
                full_scale_samples=rails, silent=bool(peaks.max() == 0),
                envelope=[round(float(v), 4) for v in envelope])


@app.get("/", response_class=HTMLResponse)
def home():
    page = Path(__file__).with_name("index.html").read_text(encoding="utf-8")
    port = os.getenv("GRAFANA_PORT")
    if port:
        page = page.replace('hidden data-monitor', '').replace('GRAFANA_PORT', str(int(port)))
    return page


@app.get("/health")
def health():
    # Run a tiny known signal through the same decoder without counting an upload.
    try:
        probe = io.BytesIO()
        with wave.open(probe, "wb") as wav:
            wav.setparams((1, 2, 8000, 0, "NONE", ""))
            wav.writeframes(struct.pack("<hh", 16384, -16384))
        result = inspect_wav(probe.getvalue())
        if result["rms_dbfs"] != -6.02:
            raise ValueError("Unexpected probe level")
    except Exception:
        return JSONResponse({"status": "degraded"}, status_code=503)
    return {"status": "ok"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


@app.post("/analyze")
async def analyze(request: Request):
    started = time.perf_counter()
    request_id = uuid.uuid4().hex[:12]
    data = bytearray()
    try:
        async for chunk in request.stream():
            if len(chunk) + len(data) > LIMIT:
                raise HTTPException(413, "Maximum upload size is 8 MiB.")
            data.extend(chunk)
        body = await run_in_threadpool(inspect_wav, data)
        status, level, event = 200, "info", "analysis_complete"
        latency.observe(time.perf_counter() - started)
    except HTTPException as exc:
        body = {"detail": exc.detail}
        status, level, event = exc.status_code, "warning", "upload_rejected"
    except Exception as exc:
        body = {"detail": "Analysis failed unexpectedly."}
        status, level, event = 500, "error", type(exc).__name__
    requests.labels(str(status)).inc()
    log.log(getattr(logging, level.upper()), json.dumps(dict(
        level=level, event=event, status=status, request_id=request_id,
        reason=body.get("detail"), elapsed_ms=round(1000 * (time.perf_counter() - started), 2))))
    return JSONResponse({**body, "request_id": request_id}, status_code=status)

