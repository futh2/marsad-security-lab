from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin, urlparse

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .auth_capture import auth_capture
from .crawler import crawl_project
from .scan_profiles import SCAN_PROFILES
from .security import ScopeError, validate_proxy, validate_url
from .store import JobStore
from .tool_catalog import TOOLS
from .wsl import list_distros, run_tool, tool_available
from .wsl_bridge import loopback_bridge


app = FastAPI(title="Local Security Lab", version="0.5.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5300", "http://localhost:5300",
        "http://127.0.0.1:5173", "http://localhost:5173",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
store = JobStore(Path(__file__).resolve().parents[1] / "data" / "lab.db")
tasks: dict[str, asyncio.Task] = {}
crawl_tasks: dict[str, asyncio.Task] = {}


class TargetInput(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    proxy_url: Optional[str] = Field(default=None, max_length=2048)


class JobInput(BaseModel):
    tool_id: str
    target: str = Field(min_length=8, max_length=2048)
    distro: str = Field(default="kali-linux", min_length=1, max_length=64)
    confirm_authorized: bool = False


class ProfileInput(BaseModel):
    target: str = Field(min_length=8, max_length=2048)
    distro: str = Field(default="kali-linux", min_length=1, max_length=64)
    confirm_authorized: bool = False


class ProjectInput(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    base_url: str = Field(min_length=8, max_length=2048)


class CrawlInput(BaseModel):
    max_pages: int = Field(default=25, ge=1, le=100)
    max_depth: int = Field(default=3, ge=0, le=5)
    max_requests: int = Field(default=500, ge=10, le=2000)
    timeout_seconds: int = Field(default=15, ge=5, le=30)
    stop_on_block: bool = True
    auth_session_id: Optional[str] = None


class AuthSessionInput(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    login_url: str = Field(min_length=8, max_length=2048)


class CrawlCompareInput(BaseModel):
    baseline_crawl_id: str = Field(min_length=1, max_length=80)
    candidate_crawl_id: str = Field(min_length=1, max_length=80)


class PageInspector(HTMLParser):
    def __init__(self, base_url: str):
        super().__init__()
        self.base_url = base_url
        self.links: set[str] = set()
        self.forms: list[dict] = []
        self.current_form: dict | None = None
        self.title = ""
        self.in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "a" and values.get("href"):
            self.links.add(urljoin(self.base_url, values["href"]))
        elif tag == "form":
            self.current_form = {
                "action": urljoin(self.base_url, values.get("action") or self.base_url),
                "method": (values.get("method") or "GET").upper(), "inputs": [],
            }
            self.forms.append(self.current_form)
        elif tag in {"input", "textarea", "select"} and self.current_form is not None:
            self.current_form["inputs"].append({"name": values.get("name") or "", "type": values.get("type") or tag})
        elif tag == "title":
            self.in_title = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "form":
            self.current_form = None
        elif tag == "title":
            self.in_title = False

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title += data.strip()


def detect_technologies(headers: httpx.Headers, body: str) -> list[str]:
    found: set[str] = set()
    server = headers.get("server")
    powered = headers.get("x-powered-by")
    if server:
        found.add(server)
    if powered:
        found.add(powered)
    lowered = body.lower()
    signatures = {
        "WordPress": "wp-content", "Laravel": "laravel_session", "React": "data-reactroot",
        "Vue": "data-v-", "Next.js": "__next_data__", "ASP.NET": "__viewstate",
    }
    for name, marker in signatures.items():
        if marker in lowered or marker in str(headers).lower():
            found.add(name)
    return sorted(found)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "version": app.version}


@app.get("/api/wsl")
def wsl_status() -> dict:
    return {"available": bool(list_distros()), "distros": list_distros()}


@app.get("/api/tools")
def tools(distro: str = "kali-linux") -> dict:
    distros = list_distros()
    if distro not in distros:
        raise HTTPException(400, "توزيعة WSL غير متاحة")
    items = []
    for spec in TOOLS.values():
        item = spec.public()
        item["installed"] = tool_available(distro, spec.binary)
        items.append(item)
    return {"distro": distro, "items": items}


@app.get("/api/scan-profiles")
def scan_profiles(distro: str = "kali-linux") -> dict:
    distros = list_distros()
    if distro not in distros:
        raise HTTPException(400, "توزيعة WSL غير متاحة")
    items = []
    for profile in SCAN_PROFILES.values():
        profile_tools = []
        for tool_id in profile.tool_ids:
            spec = TOOLS[tool_id]
            item = spec.public()
            item["installed"] = tool_available(distro, spec.binary)
            profile_tools.append(item)
        items.append(profile.public(profile_tools))
    return {"distro": distro, "items": items}


@app.post("/api/validate-target")
def validate_target(payload: TargetInput) -> dict:
    try:
        target = validate_url(payload.url)
        proxy = validate_proxy(payload.proxy_url)
    except ScopeError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"valid": True, "target": target.__dict__, "proxy_url": proxy, "scope": "any"}


@app.post("/api/discover")
async def discover(payload: TargetInput) -> dict:
    try:
        target = validate_url(payload.url)
        proxy = validate_proxy(payload.proxy_url)
    except ScopeError as exc:
        raise HTTPException(400, str(exc)) from exc
    try:
        async with httpx.AsyncClient(proxy=proxy, follow_redirects=False, timeout=12.0, verify=False) as client:
            response = await client.get(target.url, headers={"User-Agent": "LocalSecurityLab/0.1"})
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"تعذر الاتصال بالهدف: {exc.__class__.__name__}") from exc

    body = response.text[:1_000_000]
    parser = PageInspector(str(response.url))
    parser.feed(body)
    origin = urlparse(target.url)
    links = sorted(
        link for link in parser.links
        if (urlparse(link).scheme, urlparse(link).hostname, urlparse(link).port or (443 if urlparse(link).scheme == "https" else 80))
        == (origin.scheme, origin.hostname, origin.port or (443 if origin.scheme == "https" else 80))
    )[:200]
    security_headers = [
        "content-security-policy", "strict-transport-security", "x-content-type-options",
        "x-frame-options", "referrer-policy", "permissions-policy",
    ]
    return {
        "url": target.url, "status_code": response.status_code, "title": parser.title,
        "headers": dict(response.headers), "security_headers": {name: response.headers.get(name) for name in security_headers},
        "links": links, "forms": parser.forms[:100], "technologies": detect_technologies(response.headers, body),
        "blocked": response.status_code in {403, 429}, "redirect": response.headers.get("location"),
    }


@app.get("/api/projects")
def list_projects() -> dict:
    return {"items": store.list_projects()}


@app.post("/api/projects")
def create_project(payload: ProjectInput) -> dict:
    try:
        target = validate_url(payload.base_url)
    except ScopeError as exc:
        raise HTTPException(400, str(exc)) from exc
    name = payload.name.strip()
    if len(name) < 2:
        raise HTTPException(400, "اسم المشروع قصير")
    return store.create_project(name, target.url)


@app.get("/api/projects/{project_id}")
def get_project(project_id: str) -> dict:
    project = store.get_project(project_id)
    if not project:
        raise HTTPException(404, "المشروع غير موجود")
    project["latest_crawl"] = store.latest_crawl(project_id)
    return project


@app.get("/api/projects/{project_id}/auth-sessions")
def list_auth_sessions(project_id: str) -> dict:
    if not store.get_project(project_id):
        raise HTTPException(404, "المشروع غير موجود")
    return {"items": store.list_auth_sessions(project_id)}


@app.post("/api/projects/{project_id}/auth-sessions/start")
async def start_auth_session(project_id: str, payload: AuthSessionInput) -> dict:
    project = store.get_project(project_id)
    if not project:
        raise HTTPException(404, "المشروع غير موجود")
    name = payload.name.strip()
    if len(name) < 2:
        raise HTTPException(400, "اسم الجلسة قصير")
    try:
        login_target = validate_url(payload.login_url)
    except ScopeError as exc:
        raise HTTPException(400, str(exc)) from exc
    session = store.create_auth_session(project_id, name, login_target.url)
    try:
        await auth_capture.start(store, session["id"], project["base_url"], login_target.url)
    except ScopeError as exc:
        store.update_auth_session(session["id"], status="failed", error=str(exc))
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        store.update_auth_session(
            session["id"], status="failed",
            error=f"تعذر فتح نافذة تسجيل الدخول: {exc.__class__.__name__}",
        )
        raise HTTPException(502, "تعذر فتح نافذة تسجيل الدخول") from exc
    return store.get_auth_session(session["id"])


@app.post("/api/auth-sessions/{session_id}/capture")
async def capture_auth_session(session_id: str) -> dict:
    session = store.get_auth_session(session_id)
    if not session:
        raise HTTPException(404, "جلسة تسجيل الدخول غير موجودة")
    if session["status"] != "recording":
        raise HTTPException(409, "جلسة تسجيل الدخول ليست قيد التسجيل")
    try:
        return await auth_capture.capture(store, session_id)
    except Exception as exc:
        store.update_auth_session(
            session_id, status="failed",
            error=f"تعذر حفظ الجلسة: {exc.__class__.__name__}",
        )
        raise HTTPException(502, "تعذر حفظ جلسة تسجيل الدخول") from exc


@app.post("/api/auth-sessions/{session_id}/cancel")
async def cancel_auth_session(session_id: str) -> dict:
    if not store.get_auth_session(session_id):
        raise HTTPException(404, "جلسة تسجيل الدخول غير موجودة")
    return await auth_capture.cancel(store, session_id)


@app.post("/api/auth-sessions/{session_id}/delete")
async def delete_auth_session(session_id: str) -> dict:
    if not store.get_auth_session(session_id):
        raise HTTPException(404, "جلسة تسجيل الدخول غير موجودة")
    await auth_capture.cancel(store, session_id)
    store.delete_auth_session(session_id)
    return {"deleted": True}


async def execute_crawl(crawl_id: str, base_url: str, config: dict) -> None:
    try:
        await crawl_project(store, crawl_id, base_url, config)
    finally:
        crawl_tasks.pop(crawl_id, None)


@app.post("/api/projects/{project_id}/crawls")
async def start_crawl(project_id: str, payload: CrawlInput) -> dict:
    project = store.get_project(project_id)
    if not project:
        raise HTTPException(404, "المشروع غير موجود")
    if store.project_has_running_crawl(project_id):
        raise HTTPException(409, "يوجد زحف قيد التشغيل لهذا المشروع")
    config = payload.model_dump()
    if config["auth_session_id"]:
        session = store.get_auth_session(config["auth_session_id"])
        if not session or session["project_id"] != project_id:
            raise HTTPException(400, "جلسة تسجيل الدخول لا تتبع هذا المشروع")
        if session["status"] != "ready":
            raise HTTPException(409, "جلسة تسجيل الدخول غير جاهزة")
    crawl = store.create_crawl(project_id, config)
    task = asyncio.create_task(execute_crawl(crawl["id"], project["base_url"], config))
    crawl_tasks[crawl["id"]] = task
    return crawl


@app.get("/api/projects/{project_id}/crawls")
def list_project_crawls(project_id: str, completed_only: bool = False) -> dict:
    if not store.get_project(project_id):
        raise HTTPException(404, "المشروع غير موجود")
    return {"items": store.list_project_crawls(project_id, completed_only)}


@app.post("/api/projects/{project_id}/crawl-comparison")
def compare_project_crawls(project_id: str, payload: CrawlCompareInput) -> dict:
    if not store.get_project(project_id):
        raise HTTPException(404, "المشروع غير موجود")
    comparison = store.compare_crawls(project_id, payload.baseline_crawl_id, payload.candidate_crawl_id)
    if not comparison:
        raise HTTPException(404, "تعذر العثور على الزحفين داخل هذا المشروع")
    if comparison["baseline"]["status"] != "completed" or comparison["candidate"]["status"] != "completed":
        raise HTTPException(409, "المقارنة تحتاج زحفين مكتملين")
    return comparison


@app.get("/api/crawls/{crawl_id}")
def get_crawl(crawl_id: str) -> dict:
    crawl = store.get_crawl(crawl_id)
    if not crawl:
        raise HTTPException(404, "عملية الزحف غير موجودة")
    return crawl


@app.post("/api/crawls/{crawl_id}/stop")
async def stop_crawl(crawl_id: str) -> dict:
    crawl = store.get_crawl(crawl_id)
    if not crawl:
        raise HTTPException(404, "عملية الزحف غير موجودة")
    task = crawl_tasks.get(crawl_id)
    if task and not task.done():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    return store.get_crawl(crawl_id)


@app.get("/api/projects/{project_id}/map")
def get_project_map(project_id: str) -> dict:
    if not store.get_project(project_id):
        raise HTTPException(404, "المشروع غير موجود")
    return store.get_project_map(project_id)


async def execute_job(job: dict, target, spec) -> None:
    store.update(job["id"], status="running")
    try:
        async with loopback_bridge(target, job["distro"]) as bridged_target:
            result = await run_tool(job["distro"], spec.builder(bridged_target))
            result.output = (
                f"[جسر WSL المحلي: المنفذ {bridged_target.port} يمثل {target.host}:{target.port}]\n"
                + result.output
            )
        status = "stopped" if result.stopped else ("completed" if result.return_code == 0 else "failed")
        store.update(
            job["id"], status=status, output=result.output, return_code=result.return_code,
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
    except Exception as exc:
        store.update(
            job["id"], status="failed", output=f"تعذر تشغيل الأداة: {exc.__class__.__name__}", return_code=1,
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
    finally:
        tasks.pop(job["id"], None)


async def execute_profile_job(job: dict, target, profile) -> None:
    store.update(job["id"], status="running")
    output = [f"[profile] {profile.name}", f"[target] {target.url}"]
    try:
        async with loopback_bridge(target, job["distro"]) as bridged_target:
            output.append(f"[جسر WSL المحلي: المنفذ {bridged_target.port} يمثل {target.host}:{target.port}]")
            for index, tool_id in enumerate(profile.tool_ids, start=1):
                spec = TOOLS[tool_id]
                output.append("")
                output.append(f"===== [{index}/{len(profile.tool_ids)}] {spec.name} =====")
                if not spec.executable or not spec.builder:
                    output.append(f"تخطي: لا يوجد مسار تشغيل آمن لهذه الأداة. أمر التثبيت/الإعداد: {spec.install_command}")
                    store.update(job["id"], output="\n".join(output))
                    continue
                if not tool_available(job["distro"], spec.binary):
                    output.append(f"تخطي: الأداة غير مثبتة. أمر التثبيت: {spec.install_command}")
                    store.update(job["id"], output="\n".join(output))
                    continue
                args = spec.builder(bridged_target)
                output.append("$ " + " ".join(args))
                store.update(job["id"], output="\n".join(output))
                result = await run_tool(job["distro"], args, timeout_seconds=220)
                output.append(result.output or "[لا توجد مخرجات]")
                if result.stopped:
                    output.append("[توقفت هذه الأداة بسبب انتهاء الوقت، وسيكمل profile باقي الأدوات]")
                store.update(job["id"], output="\n".join(output))
        store.update(
            job["id"], status="completed", output="\n".join(output), return_code=0,
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
    except asyncio.CancelledError:
        output.append("\n[أوقف المستخدم حزمة الفحص]")
        store.update(
            job["id"], status="stopped", output="\n".join(output),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        raise
    except Exception as exc:
        output.append(f"\nتعذر تشغيل حزمة الفحص: {exc.__class__.__name__}")
        store.update(
            job["id"], status="failed", output="\n".join(output), return_code=1,
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
    finally:
        tasks.pop(job["id"], None)


@app.post("/api/jobs")
async def create_job(payload: JobInput) -> dict:
    try:
        target = validate_url(payload.target)
    except ScopeError as exc:
        raise HTTPException(400, str(exc)) from exc
    spec = TOOLS.get(payload.tool_id)
    if not spec:
        raise HTTPException(404, "الأداة غير موجودة في الكتالوج")
    if not spec.executable or not spec.builder:
        raise HTTPException(409, "هذه الأداة تحتاج مسار تشغيل مخصصًا ولم تُفعّل بعد")
    if spec.risk != "passive" and not payload.confirm_authorized:
        raise HTTPException(400, "يجب تأكيد ملكية الهدف قبل الاختبار النشط")
    if payload.distro not in list_distros():
        raise HTTPException(400, "توزيعة WSL غير متاحة")
    if not tool_available(payload.distro, spec.binary):
        raise HTTPException(409, "الأداة غير مثبتة؛ المنصة لن تثبتها تلقائيًا")
    job = store.create(spec.id, spec.name, target.url, payload.distro, spec.risk)
    task = asyncio.create_task(execute_job(job, target, spec))
    tasks[job["id"]] = task
    return job


@app.post("/api/scan-profiles/{profile_id}/run")
async def run_scan_profile(profile_id: str, payload: ProfileInput) -> dict:
    try:
        target = validate_url(payload.target)
    except ScopeError as exc:
        raise HTTPException(400, str(exc)) from exc
    profile = SCAN_PROFILES.get(profile_id)
    if not profile:
        raise HTTPException(404, "حزمة الفحص غير موجودة")
    if payload.distro not in list_distros():
        raise HTTPException(400, "توزيعة WSL غير متاحة")
    if profile.requires_confirmation and not payload.confirm_authorized:
        raise HTTPException(400, "يجب تأكيد ملكية الهدف قبل تشغيل حزمة الفحص")
    job = store.create(f"profile:{profile.id}", profile.name, target.url, payload.distro, profile.risk)
    task = asyncio.create_task(execute_profile_job(job, target, profile))
    tasks[job["id"]] = task
    return job


@app.get("/api/jobs")
def list_jobs() -> dict:
    return {"items": store.list()}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "المهمة غير موجودة")
    return job


@app.post("/api/jobs/{job_id}/stop")
async def stop_job(job_id: str) -> dict:
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "المهمة غير موجودة")
    task = tasks.get(job_id)
    if task and not task.done():
        task.cancel()
        store.update(job_id, status="stopped", output=(job.get("output") or "") + "\n[أوقفها المستخدم]", finished_at=datetime.now(timezone.utc).isoformat())
    return store.get(job_id)


@app.on_event("shutdown")
async def shutdown_auth_capture() -> None:
    await auth_capture.cleanup_all()
