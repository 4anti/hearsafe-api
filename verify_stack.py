"""Verify real data through the local Grafana and Prometheus HTTP APIs."""
import json
import os
import time
from urllib.parse import urlencode
from urllib.request import urlopen, Request
from urllib.error import HTTPError

grafana = "http://127.0.0.1:%d/api/" % int(os.getenv("GRAFANA_PORT", "3000"))


def fetch(url, **params):
    with urlopen(url + "?" + urlencode(params), timeout=4) as response:
        return json.load(response)


def reject_sample():
    port = int(os.getenv("API_PORT", "8000"))
    request = Request(f"http://127.0.0.1:{port}/analyze", data=b"invalid header",
                      headers={"Content-Type": "audio/wav"})
    try:
        with urlopen(request, timeout=5):
            raise RuntimeError("Invalid WAV was accepted")
    except HTTPError as error:
        if error.code != 422:
            raise
        return json.load(error)["request_id"]


def check(request_id):
    dashboard = fetch(grafana + "dashboards/uid/hearsafe")
    assert len(dashboard["dashboard"]["panels"]) >= 2, "Dashboard missing"
    proxy = grafana + "datasources/proxy/uid/"
    for code in ("200", "422"):
        query = 'hearsafe_requests_total{status="' + code + '"}'
        result = fetch(proxy + "metrics/api/v1/query", query=query)["data"]["result"]
        assert result and float(result[0]["value"][1]) > 0, "No metric for " + code
    query = ('{job="hearsafe"} | json | level="warning" | status="422" '
             f'| request_id={json.dumps(request_id)}')
    logs = fetch(proxy + "events/loki/api/v1/query_range", query=query, since="10m")
    assert logs["data"]["result"], "Waiting for warning " + request_id


if __name__ == "__main__":
    request_id = reject_sample()
    for attempt in range(36):
        try:
            check(request_id)
            print("Dashboard, metrics and matching Loki warning verified:", request_id)
            break
        except (OSError, AssertionError, KeyError, ValueError) as error:
            if attempt == 35:
                raise
            print("Waiting for telemetry:", error)
            time.sleep(3)
