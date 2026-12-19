from __future__ import annotations

import asyncio
import json
from collections import deque
from urllib.parse import urlparse

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Request, Response, Route, async_playwright

from .security import validate_url
from .secrets import unprotect_text
from .store import JobStore, utc_now


SKIP_PATH_WORDS = {"logout", "log-out", "signout", "sign-out", "delete", "destroy", "remove"}


def origin_key(url: str) -> tuple[str, str, int]:
    parsed = urlparse(url)
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    return parsed.scheme, (parsed.hostname or "").lower(), port


def normalize_page_url(url: str, expected_origin: tuple[str, str, int]):
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or origin_key(url) != expected_origin:
        return None
    path_words = {part.lower() for part in parsed.path.split("/") if part}
    if path_words & SKIP_PATH_WORDS:
        return None
    return parsed._replace(path=parsed.path or "/", fragment="").geturl()


async def crawl_project(store: JobStore, crawl_id: str, base_url: str, config: dict) -> None:
    target = validate_url(base_url)
    expected_origin = origin_key(target.url)
    max_pages = config["max_pages"]
    max_depth = config["max_depth"]
    max_requests = config["max_requests"]
    timeout_ms = config["timeout_seconds"] * 1000
    stop_on_block = config["stop_on_block"]
    storage_state = None
    auth_session_id = config.get("auth_session_id")
    if auth_session_id:
        session = store.get_auth_session(auth_session_id, include_secret=True)
        if not session or session["status"] != "ready" or not session.get("encrypted_state"):
            raise RuntimeError("جلسة تسجيل الدخول غير متاحة")
        storage_state = json.loads(unprotect_text(session["encrypted_state"]))
        store.mark_auth_session_used(auth_session_id)
    start_url = normalize_page_url(target.url, expected_origin)
    queue = deque([(start_url, 0)])
    queued = {start_url}
    visited = set()
    traffic_count = 0
    blocked = False
    current_page_url = start_url
    request_ids: dict[int, str] = {}
    event_tasks: set[asyncio.Task] = set()

    def allowed_request(url: str) -> bool:
        parsed = urlparse(url)
        if parsed.scheme in {"data", "blob", "about"}:
            return True
        return parsed.scheme in {"http", "https"} and origin_key(url) == expected_origin

    async def route_guard(route: Route) -> None:
        nonlocal traffic_count
        request = route.request
        parsed = urlparse(request.url)
        if parsed.scheme in {"data", "blob", "about"}:
            await route.continue_()
            return
        if not allowed_request(request.url) or traffic_count >= max_requests:
            await route.abort("blockedbyclient")
            return
        traffic_count += 1
        await route.continue_()

    def on_request(request: Request) -> None:
        if urlparse(request.url).scheme not in {"http", "https"} or not allowed_request(request.url):
            return
        if len(request_ids) >= max_requests:
            return
        request_ids[id(request)] = store.add_crawl_request(
            crawl_id, current_page_url, request.method, request.url, request.resource_type
        )

    async def on_response(response: Response) -> None:
        request_id = request_ids.get(id(response.request))
        if not request_id:
            return
        mime_type = await response.header_value("content-type")
        store.finish_crawl_request(request_id, response.status, mime_type, None)

    def on_failed(request: Request) -> None:
        request_id = request_ids.get(id(request))
        if request_id:
            store.finish_crawl_request(request_id, None, None, request.failure or "تعذر الطلب")

    def schedule(coroutine) -> None:
        task = asyncio.create_task(coroutine)
        event_tasks.add(task)
        task.add_done_callback(event_tasks.discard)

    store.update_crawl(crawl_id, status="running")
    try:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(channel="chromium", headless=True)
            try:
                context = await browser.new_context(
                    ignore_https_errors=True,
                    service_workers="block",
                    user_agent="MarsadLocalCrawler/0.3",
                    locale="ar-SA",
                    storage_state=storage_state,
                )
                await context.route("**/*", route_guard)
                page = await context.new_page()
                page.on("request", on_request)
                page.on("response", lambda response: schedule(on_response(response)))
                page.on("requestfailed", on_failed)

                while queue and len(visited) < max_pages and traffic_count < max_requests:
                    requested_url, depth = queue.popleft()
                    if requested_url in visited:
                        continue
                    visited.add(requested_url)
                    current_page_url = requested_url
                    page_record = {
                        "url": requested_url, "title": "", "status_code": None,
                        "depth": depth, "links": [], "forms": [], "error": None,
                    }
                    try:
                        response = await page.goto(requested_url, wait_until="domcontentloaded", timeout=timeout_ms)
                        try:
                            await page.wait_for_load_state("networkidle", timeout=min(timeout_ms, 2500))
                        except PlaywrightError:
                            pass
                        final_url = normalize_page_url(page.url, expected_origin)
                        if not final_url:
                            page_record["error"] = "أوقف انتقال خارج نطاق المشروع"
                            store.add_crawl_page(crawl_id, page_record)
                            continue
                        page_record["url"] = final_url
                        page_record["title"] = (await page.title())[:300]
                        page_record["status_code"] = response.status if response else None
                        extracted = await page.evaluate(
                            """
                            () => ({
                              links: Array.from(document.querySelectorAll('a[href]'), a => a.href),
                              forms: Array.from(document.forms, form => ({
                                action: form.action || location.href,
                                method: (form.method || 'GET').toUpperCase(),
                                inputs: Array.from(form.elements, element => ({
                                  name: element.name || '',
                                  type: element.type || element.tagName.toLowerCase()
                                })).slice(0, 100)
                              }))
                            })
                            """
                        )
                        links = []
                        for raw_link in extracted["links"][:1000]:
                            normalized = normalize_page_url(raw_link, expected_origin)
                            if normalized and normalized not in links:
                                links.append(normalized)
                        page_record["links"] = links[:300]
                        page_record["forms"] = extracted["forms"][:100]
                        if page_record["status_code"] in {403, 429}:
                            blocked = True
                        store.add_crawl_page(crawl_id, page_record)
                        if blocked and stop_on_block:
                            break
                        if depth < max_depth:
                            for link in links:
                                if link not in visited and link not in queued:
                                    queued.add(link)
                                    queue.append((link, depth + 1))
                    except PlaywrightError as exc:
                        page_record["error"] = str(exc).splitlines()[0][:500]
                        store.add_crawl_page(crawl_id, page_record)
            finally:
                if event_tasks:
                    await asyncio.gather(*list(event_tasks), return_exceptions=True)
                await browser.close()
        crawl = store.get_crawl(crawl_id)
        store.update_crawl(
            crawl_id, status="completed", blocked=int(blocked),
            pages_count=crawl["pages_count"], requests_count=crawl["requests_count"],
            finished_at=utc_now(),
        )
    except asyncio.CancelledError:
        store.update_crawl(crawl_id, status="stopped", finished_at=utc_now(), error="أوقف المستخدم عملية الزحف")
        raise
    except Exception as exc:
        store.update_crawl(
            crawl_id, status="failed", finished_at=utc_now(),
            error=f"{exc.__class__.__name__}: {str(exc)[:500]}",
        )
