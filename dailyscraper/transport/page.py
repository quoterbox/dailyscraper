# Copyright (c) 2026 JQ.
#
# DailyScraper - https://dailyscraper.com
# Source: https://github.com/quoterbox/dailyscraper
#
# SPDX-License-Identifier: MIT

from __future__ import annotations

import time
from dataclasses import dataclass, replace
from pathlib import Path

from playwright.sync_api import Page, Response

from dailyscraper.settings.models import PlaywrightSettings
from dailyscraper.transport.errors import is_browser_closed_error

# Anti-bot challenges answer with one of these and reload the page once they pass.
CHALLENGE_STATUSES = frozenset({403, 429, 503})
DOCUMENT_POLL_MS = 250


@dataclass(frozen=True)
class Navigation:
    requested_url: str
    final_url: str
    status: int | None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


class BrowserPage:
    def __init__(self, page: Page, settings: PlaywrightSettings) -> None:
        self._page = page
        self.settings = settings
        self.last_navigation: Navigation | None = None
        self._documents = 0
        self._document: Response | None = None
        page.on("response", self._on_response)

    @property
    def playwright_page(self) -> Page:
        """Raw Playwright page for package hooks that need the full API."""
        return self._page

    @property
    def url(self) -> str:
        return self._page.url

    def open(self, url: str) -> Navigation:
        return self._navigate(
            url,
            lambda: self._page.goto(
                url,
                wait_until=self.settings.wait_until,
                timeout=self.settings.navigation_timeout_ms,
            ),
        )

    def reload(self) -> Navigation:
        return self._navigate(
            self._page.url,
            lambda: self._page.reload(
                wait_until=self.settings.wait_until,
                timeout=self.settings.navigation_timeout_ms,
            ),
        )

    def forget_navigation_status(self) -> None:
        if self.last_navigation is not None:
            self.last_navigation = Navigation(
                requested_url=self.last_navigation.requested_url,
                final_url=self._page.url,
                status=None,
            )

    def title(self) -> str:
        return self._safe(lambda: self._page.title(), "")[:300]

    def body_text(self) -> str:
        return self._safe(
            lambda: self._page.locator("body").inner_text(timeout=2_000),
            "",
        )

    def content(self) -> str:
        return self._page.content()

    def screenshot(self, path: Path) -> None:
        self._page.screenshot(path=str(path), timeout=self.settings.action_timeout_ms)

    def wait(self, milliseconds: float) -> None:
        if milliseconds > 0:
            self._page.wait_for_timeout(milliseconds)

    def scroll_by(self, delta_x: int, delta_y: int) -> None:
        self._page.mouse.wheel(delta_x, delta_y)

    def scroll_to_bottom(self) -> None:
        self._page.evaluate("window.scrollTo(0, document.body.scrollHeight)")

    def _navigate(self, url: str, action) -> Navigation:
        documents = self._documents
        try:
            response = action()
        except Exception as error:
            if is_browser_closed_error(error):
                raise
            self.last_navigation = Navigation(url, self._page.url, None, str(error))
            return self.last_navigation
        status = response.status if response is not None else None
        self.last_navigation = Navigation(url, self._page.url, status)
        if status in CHALLENGE_STATUSES:
            self._wait_for_replacement(response, documents)
        return self.last_navigation

    def _wait_for_replacement(self, first: Response, documents: int) -> None:
        def replaced() -> bool:
            return self._documents > documents and self._document != first

        deadline = time.monotonic() + self.settings.challenge_wait_ms / 1000
        while not replaced() and time.monotonic() < deadline:
            self._page.wait_for_timeout(DOCUMENT_POLL_MS)
        if not replaced() or self.settings.wait_until == "commit":
            return
        try:
            self._page.wait_for_load_state(
                self.settings.wait_until, timeout=self.settings.navigation_timeout_ms
            )
        except Exception as error:
            if is_browser_closed_error(error):
                raise

    def _on_response(self, response: Response) -> None:
        """Keep the status of the document the page shows now, not of the first one."""
        try:
            if response.frame != self._page.main_frame:
                return
            if not response.request.is_navigation_request() or 300 <= response.status < 400:
                return
        except Exception:
            return
        self._documents += 1
        self._document = response
        if self.last_navigation is not None and self.last_navigation.ok:
            self.last_navigation = replace(
                self.last_navigation, final_url=response.url, status=response.status
            )

    @staticmethod
    def _safe[T](read, default: T) -> T:
        try:
            return read()
        except Exception as error:
            if is_browser_closed_error(error):
                raise
            return default
