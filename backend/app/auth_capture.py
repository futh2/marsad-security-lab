from __future__ import annotations

import json
from dataclasses import dataclass
from urllib.parse import urlparse

from playwright.async_api import Browser, BrowserContext, Page, Playwright, Route, async_playwright

from .crawler import origin_key
from .secrets import protect_text
from .security import ScopeError, validate_url
from .store import JobStore


@dataclass
class CaptureRuntime:
    playwright: Playwright
    browser: Browser
    context: BrowserContext
    page: Page


class AuthCaptureManager:
    def __init__(self) -> None:
        self._runtimes: dict[str, CaptureRuntime] = {}

    async def start(self, store: JobStore, session_id: str, base_url: str, login_url: str) -> None:
        target = validate_url(login_url)
        expected_origin = origin_key(validate_url(base_url).url)
        if origin_key(target.url) != expected_origin:
            raise ScopeError("رابط تسجيل الدخول يجب أن يكون داخل نفس أصل المشروع")

        playwright = await async_playwright().start()
        browser: Browser | None = None
        try:
            browser = await playwright.chromium.launch(channel="chromium", headless=False)
            context = await browser.new_context(
                ignore_https_errors=True,
                service_workers="block",
                user_agent="MarsadAuthRecorder/0.3",
                locale="ar-SA",
            )

            async def route_guard(route: Route) -> None:
                parsed = urlparse(route.request.url)
                if parsed.scheme in {"data", "blob", "about"}:
                    await route.continue_()
                    return
                if parsed.scheme in {"http", "https"} and origin_key(route.request.url) == expected_origin:
                    await route.continue_()
                    return
                await route.abort("blockedbyclient")

            await context.route("**/*", route_guard)
            page = await context.new_page()
            self._runtimes[session_id] = CaptureRuntime(playwright, browser, context, page)
            await page.goto(target.url, wait_until="domcontentloaded", timeout=30_000)
            store.update_auth_session(session_id, status="recording", error=None)
        except Exception:
            self._runtimes.pop(session_id, None)
            if browser:
                await browser.close()
            await playwright.stop()
            raise

    async def capture(self, store: JobStore, session_id: str) -> dict:
        runtime = self._runtimes.get(session_id)
        if not runtime:
            raise RuntimeError("نافذة تسجيل الدخول غير نشطة")
        try:
            state = await runtime.context.storage_state()
            encrypted = protect_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")))
            store.update_auth_session(
                session_id,
                status="ready",
                encrypted_state=encrypted,
                cookies_count=len(state.get("cookies", [])),
                origins_count=len(state.get("origins", [])),
                error=None,
            )
            return store.get_auth_session(session_id)
        finally:
            await self._close(session_id)

    async def cancel(self, store: JobStore, session_id: str) -> dict | None:
        await self._close(session_id)
        session = store.get_auth_session(session_id)
        if session and session["status"] in {"opening", "recording"}:
            store.update_auth_session(session_id, status="cancelled", error=None)
        return store.get_auth_session(session_id)

    async def cleanup_all(self) -> None:
        for session_id in list(self._runtimes):
            await self._close(session_id)

    async def _close(self, session_id: str) -> None:
        runtime = self._runtimes.pop(session_id, None)
        if not runtime:
            return
        try:
            await runtime.browser.close()
        finally:
            await runtime.playwright.stop()


auth_capture = AuthCaptureManager()
