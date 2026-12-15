"""Verify real data through the local Grafana and Prometheus HTTP APIs."""
import json
import os
import time
from urllib.parse import urlencode
from urllib.request import urlopen

grafana = "http://127.0.0.1:%d/api/" % int(os.getenv("GRAFANA_PORT", "3000"))


def fetch(url, **params):
    with urlopen(url + "?" + urlencode(params), timeout=4) as response:
        return json.load(response)


def check():
    dashboard = fetch(grafana + "dashboards/uid/hearsafe")
    assert len(dashboard["dashboard"]["panels"]) >= 2, "Dashboard missing"
    proxy = grafana + "datasources/proxy/uid/"
    for code in ("200", "422"):
        query = 'hearsafe_requests_total{status="' + code + '"}'
        result = fetch(proxy + "metrics/api/v1/query", query=query)["data"]["result"]
        assert result and float(result[0]["value"][1]) > 0, "No metric for " + code
    logs = fetch(proxy + "events/loki/api/v1/query_range",
                 query='{job="hearsafe"} | json | level="warning"', since="10m")
    assert logs["data"]["result"], "No warning logs yet"


if __name__ == "__main__":
    for attempt in range(36):
        try:
            check()
            print("Dashboard, metrics and Loki warnings verified.")
            break
        except (OSError, AssertionError, KeyError, ValueError) as error:
            if attempt == 35:
                raise
            print("Waiting for telemetry:", error)
            time.sleep(3)
