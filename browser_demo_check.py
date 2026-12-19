"""Run with uv run --with playwright python browser_demo_check.py against a local Compose stack."""
import csv
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory


def main():
    from playwright.sync_api import sync_playwright

    port = int(os.getenv("API_PORT", "8000"))
    with sync_playwright() as playwright, TemporaryDirectory() as tmp:
        browser = playwright.chromium.launch(channel="chrome")
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"http://127.0.0.1:{port}/")
        assert page.inner_text("#theme") == "Dark mode"
        page.click("#tools summary")
        assert page.locator('#tools a[href="/metrics"]').is_visible()
        page.keyboard.press("Escape")
        assert not page.locator("#tools nav").is_visible()
        page.wait_for_selector("#kpis b")
        assert "Server errors" in page.inner_text("#kpis")
        assert "Rejected" in page.inner_text("#kpis")
        page.wait_for_selector("#recheck:enabled")
        page.route("**/services", lambda route: route.abort())
        page.click("#recheck")
        page.wait_for_selector("#recheck:enabled")
        assert page.locator("#services .good").count() == 0
        assert "unknown" in page.inner_text("#services")
        page.unroute("**/services")
        page.click("#recheck")
        page.wait_for_selector("#recheck:enabled")
        assert "FastAPI ready" in page.inner_text("#services")
        page.click("#traceBad")
        page.wait_for_function("document.querySelector('#traceInfo').textContent.includes('422')")
        page.click("#traceOk")
        page.wait_for_function("document.querySelector('#traceInfo').textContent.includes('200')")
        page.click("#clear")
        page.select_option("#count", "10")
        page.select_option("#delay", "500")
        rows = page.locator("#rows tr")
        for profile, rejected in [("mixed", 2), ("valid", 0), ("edge", 0), ("invalid", 10)]:
            page.select_option("#profile", profile)
            page.click("#start")
            page.get_by_text("Completed", exact=True).wait_for(timeout=30000)
            assert page.inner_text("#pass") == "10", profile
            assert rows.count() == 10
            assert rows.filter(has_text="Rejected").count() == rejected
            if profile == "mixed":
                with page.expect_download() as download:
                    page.click("#save")
                path = Path(tmp) / "requests.csv"
                download.value.save_as(path)
                with path.open(encoding="utf-8", newline="") as stream:
                    records = list(csv.DictReader(stream))
                assert len(records) == 10
                assert len({row["request_id"] for row in records}) == 10
            page.click("#clear")
            print(profile, "passed")

        page.select_option("#delay", "1000")
        page.click("#start")
        rows.first.wait_for()
        page.click("#start")
        page.wait_for_timeout(1300)
        assert rows.count() == 1
        page.set_viewport_size({"width": 375, "height": 840})
        assert page.locator("#demo").evaluate("e => e.getBoundingClientRect().bottom + scrollY < innerHeight")
        page.click("#demo")
        page.locator("#note").get_by_text("HTTP 200", exact=False).wait_for()
        page.click("#theme")
        assert page.inner_text("#theme") == "Light mode"
        page.click("#suite")
        page.wait_for_selector("#report:enabled")
        assert "10/10 passed" in page.inner_text("#jobState")
        with page.expect_download() as report:
            page.click("#report")
        assert json.loads(report.value.path().read_text())["passed"] == 10
        rows.first.locator("button").click()
        assert "request_id" in page.inner_text("#payload")
        count = rows.count()
        page.click("#retry")
        page.wait_for_function("n => document.querySelectorAll('#rows tr').length > n", arg=count)
        page.select_option("#scenario", label="Concurrent users")
        page.click("#launch")
        page.wait_for_selector("#report:enabled")
        assert "12/12 passed" in page.inner_text("#jobState")
        page.click("#guide")
        page.click("#stop")
        page.wait_for_selector("#report:enabled")
        assert "Stopped" in page.inner_text("#jobState")
        assert page.evaluate("document.body.scrollWidth") == 375
        assert not errors, errors
        browser.close()
        print("Stop, export and mobile layout passed")


if __name__ == "__main__":
    main()
