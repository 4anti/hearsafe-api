import io
import struct
import wave

import pytest
from fastapi.testclient import TestClient

import main
from demo import recording

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def capture_logs(caplog):
    main.log.addHandler(caplog.handler)
    yield
    main.log.removeHandler(caplog.handler)


def upload(data):
    return client.post("/analyze", content=data, headers={"Content-Type": "audio/wav"})


def pcm(values, channels=1, width=2):
    out = io.BytesIO()
    with wave.open(out, "wb") as wav:
        wav.setparams((channels, width, 8000, 0, "NONE", ""))
        wav.writeframes(struct.pack(f"<{len(values)}h", *values))
    return out.getvalue()


def test_home_and_health():
    assert "HearSafe" in client.get("/").text
    assert client.get("/health").json() == {"status": "ok"}


def test_health_detects_bad_measurement(monkeypatch):
    monkeypatch.setattr(main, "inspect_wav", lambda data: {"rms_dbfs": 0})
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"status": "degraded"}


def test_tone():
    result = upload(recording(1)).json()
    assert result["duration_seconds"] == 1
    assert result["sample_rate_hz"] == 16000
    assert len(result["envelope"]) == 160
    assert result["peak_dbfs"] == pytest.approx(-0.92, abs=.02)


def test_opposite_channels():
    result = upload(pcm([16384, -16384] * 40, 2)).json()
    assert result["channels"] == 2
    assert result["duration_seconds"] == .005
    assert result["rms_dbfs"] == result["peak_dbfs"] == -6.02


def test_silence():
    result = upload(pcm([0] * 10)).json()
    assert result["silent"] and result["rms_dbfs"] is None


def test_rails():
    assert upload(pcm([-32768, 32767, 1])).json()["full_scale_samples"] == 2


@pytest.mark.parametrize("data", [b"", b"not audio", pcm([]), pcm([1], width=1), recording(1)[:-10]])
def test_reject(data, caplog):
    response = upload(data)
    assert response.status_code == 422
    logs = caplog.text
    assert "warning" in logs and response.json()["request_id"] in logs


def test_limit():
    assert upload(bytes(main.LIMIT + 1)).status_code == 413


def test_metrics():
    upload(recording(1))
    metrics = client.get("/metrics").text
    assert 'hearsafe_requests_total{status="200"}' in metrics
    assert "hearsafe_analysis_seconds_bucket" in metrics


def test_error(monkeypatch, caplog):
    def fail(data):
        raise RuntimeError("private details")
    monkeypatch.setattr(main, "inspect_wav", fail)
    response = upload(b"test")
    assert response.status_code == 500
    assert "private details" not in response.text
    assert '"level": "error"' in caplog.text




def test_activity_counts_and_privacy():
    before = client.get("/activity").json()["statuses"]
    upload(recording(1))
    upload(b"invalid")
    data = client.get("/activity").json()
    for code in ("200", "422"):
        assert data["statuses"][code] == before.get(code, 0) + 1
    assert 0 < len(data["times"]) <= 100
    assert set(data) == {"uptime", "statuses", "times"}


def test_service_status_without_compose(monkeypatch):
    monkeypatch.delenv("GRAFANA_PORT", raising=False)
    assert client.get("/services").json() == {"FastAPI": True}


def test_reports_unavailable_dependency(monkeypatch):
    monkeypatch.setenv("GRAFANA_PORT", "3000")
    monkeypatch.setattr(main, "probe", lambda url: "loki" not in url)
    assert client.get("/services").json() == {
        "FastAPI": True, "Prometheus": True, "Grafana": True, "Alloy": True, "Loki": False}


def test_browser_assets_and_upload_schema():
    assert "Start guided demo" in client.get("/").text
    assert "run(" in client.get("/lab.js").text
    schema = client.get("/openapi.json").json()
    assert "audio/wav" in schema["paths"]["/analyze"]["post"]["requestBody"]["content"]
