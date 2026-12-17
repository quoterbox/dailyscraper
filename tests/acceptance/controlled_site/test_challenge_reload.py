# Copyright (c) 2026 JQ.
#
# DailyScraper - https://dailyscraper.com
# Source: https://github.com/quoterbox/dailyscraper
#
# SPDX-License-Identifier: MIT

"""An anti-bot check answers 403, sets a cookie and reloads itself into the real page."""

from __future__ import annotations

import http.server
import threading
import time

import pytest

from dailyscraper.settings.models import BrowserSettings, PlaywrightSettings
from dailyscraper.transport.browser import PlaywrightBrowser

pytestmark = pytest.mark.browser

CHECK = """<!doctype html><html><body>Checking your browser
<script>setTimeout(() => { document.cookie = "passed=1; path=/"; location.reload(); }, 700);
</script></body></html>"""
CATALOG = "<!doctype html><html><body><h1>Ring 1</h1></body></html>"


@pytest.fixture
def checked_site():
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/forbidden":
                self._send(403, "<!doctype html><html><body>Access denied</body></html>")
            elif "passed=1" in (self.headers.get("Cookie") or ""):
                self._send(200, CATALOG)
            else:
                self._send(403, CHECK)

        def _send(self, status: int, body: str) -> None:
            data = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def browser_settings() -> BrowserSettings:
    return BrowserSettings(playwright=PlaywrightSettings(challenge_wait_ms=3_000))


def test_a_page_that_passes_its_check_reports_the_real_document(checked_site: str) -> None:
    with PlaywrightBrowser(browser_settings()) as browser:
        navigation = browser.page.open(f"{checked_site}/catalog/")

        assert navigation.ok and navigation.status == 200
        assert "Ring 1" in browser.page.body_text()
        assert browser.page.open(f"{checked_site}/catalog/?page=2").status == 200


def test_a_real_refusal_stays_403_after_the_wait(checked_site: str) -> None:
    with PlaywrightBrowser(browser_settings()) as browser:
        started = time.monotonic()
        navigation = browser.page.open(f"{checked_site}/forbidden")

        assert navigation.status == 403
        assert 2.5 < time.monotonic() - started < 10
