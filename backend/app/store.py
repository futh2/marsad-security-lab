from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.lock = threading.Lock()
        with self.connection:
            self.connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    tool_id TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    target TEXT NOT NULL,
                    distro TEXT NOT NULL,
                    risk TEXT NOT NULL,
                    status TEXT NOT NULL,
                    output TEXT NOT NULL DEFAULT '',
                    return_code INTEGER,
                    created_at TEXT NOT NULL,
                    finished_at TEXT
                );

                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    base_url TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS crawls (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                    status TEXT NOT NULL,
                    config_json TEXT NOT NULL,
                    pages_count INTEGER NOT NULL DEFAULT 0,
                    requests_count INTEGER NOT NULL DEFAULT 0,
                    blocked INTEGER NOT NULL DEFAULT 0,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    error TEXT
                );

                CREATE TABLE IF NOT EXISTS crawl_pages (
                    id TEXT PRIMARY KEY,
                    crawl_id TEXT NOT NULL REFERENCES crawls(id) ON DELETE CASCADE,
                    url TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT '',
                    status_code INTEGER,
                    depth INTEGER NOT NULL,
                    links_json TEXT NOT NULL DEFAULT '[]',
                    forms_json TEXT NOT NULL DEFAULT '[]',
                    error TEXT,
                    discovered_at TEXT NOT NULL,
                    UNIQUE(crawl_id, url)
                );

                CREATE TABLE IF NOT EXISTS crawl_requests (
                    id TEXT PRIMARY KEY,
                    crawl_id TEXT NOT NULL REFERENCES crawls(id) ON DELETE CASCADE,
                    page_url TEXT NOT NULL,
                    method TEXT NOT NULL,
                    url TEXT NOT NULL,
                    resource_type TEXT NOT NULL,
                    status_code INTEGER,
                    mime_type TEXT,
                    error TEXT,
                    started_at TEXT NOT NULL,
                    finished_at TEXT
                );

                CREATE TABLE IF NOT EXISTS auth_sessions (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    login_url TEXT NOT NULL,
                    status TEXT NOT NULL,
                    encrypted_state BLOB,
                    cookies_count INTEGER NOT NULL DEFAULT 0,
                    origins_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    last_used_at TEXT,
                    error TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_crawls_project ON crawls(project_id, started_at DESC);
                CREATE INDEX IF NOT EXISTS idx_pages_crawl ON crawl_pages(crawl_id, depth, url);
                CREATE INDEX IF NOT EXISTS idx_requests_crawl ON crawl_requests(crawl_id, started_at);
                CREATE INDEX IF NOT EXISTS idx_auth_sessions_project ON auth_sessions(project_id, created_at DESC);
                """
            )
            now = utc_now()
            self.connection.execute(
                """
                UPDATE jobs
                SET status = 'stopped', finished_at = ?,
                    output = output || '\n[توقفت المهمة بسبب إعادة تشغيل الخادم]'
                WHERE status IN ('queued', 'running')
                """,
                (now,),
            )
            self.connection.execute(
                """
                UPDATE auth_sessions
                SET status = 'failed', updated_at = ?,
                    error = 'أغلقت نافذة التسجيل بسبب إعادة تشغيل الخادم'
                WHERE status IN ('opening', 'recording')
                """,
                (now,),
            )
            self.connection.execute(
                """
                UPDATE crawls
                SET status = 'stopped', finished_at = ?,
                    error = COALESCE(error, 'توقف الزحف بسبب إعادة تشغيل الخادم')
                WHERE status IN ('queued', 'running')
                """,
                (now,),
            )

    # Tool jobs
    def create(self, tool_id: str, tool_name: str, target: str, distro: str, risk: str) -> dict:
        job = {
            "id": str(uuid.uuid4()), "tool_id": tool_id, "tool_name": tool_name,
            "target": target, "distro": distro, "risk": risk, "status": "queued",
            "output": "", "return_code": None, "created_at": utc_now(), "finished_at": None,
        }
        with self.lock, self.connection:
            self.connection.execute(
                "INSERT INTO jobs VALUES (:id,:tool_id,:tool_name,:target,:distro,:risk,:status,:output,:return_code,:created_at,:finished_at)", job
            )
        return job

    def update(self, job_id: str, **fields) -> None:
        self._update("jobs", job_id, {"status", "output", "return_code", "finished_at"}, fields)

    def get(self, job_id: str) -> dict | None:
        return self._get("jobs", job_id)

    def list(self, limit: int = 30) -> list[dict]:
        with self.lock:
            rows = self.connection.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(row) for row in rows]

    # Projects
    def create_project(self, name: str, base_url: str) -> dict:
        now = utc_now()
        project = {"id": str(uuid.uuid4()), "name": name, "base_url": base_url, "created_at": now, "updated_at": now}
        with self.lock, self.connection:
            self.connection.execute(
                "INSERT INTO projects (id,name,base_url,created_at,updated_at) VALUES (:id,:name,:base_url,:created_at,:updated_at)", project
            )
        return project

    def get_project(self, project_id: str) -> dict | None:
        return self._get("projects", project_id)

    def list_projects(self) -> list[dict]:
        with self.lock:
            rows = self.connection.execute(
                """
                SELECT p.*,
                       c.id AS last_crawl_id, c.status AS last_crawl_status,
                       c.pages_count, c.requests_count, c.started_at AS last_crawl_at
                FROM projects p
                LEFT JOIN crawls c ON c.id = (
                    SELECT id FROM crawls WHERE project_id = p.id ORDER BY started_at DESC LIMIT 1
                )
                ORDER BY p.updated_at DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    # Authentication sessions
    def create_auth_session(self, project_id: str, name: str, login_url: str) -> dict:
        now = utc_now()
        session = {
            "id": str(uuid.uuid4()), "project_id": project_id, "name": name,
            "login_url": login_url, "status": "opening", "encrypted_state": None,
            "cookies_count": 0, "origins_count": 0, "created_at": now,
            "updated_at": now, "last_used_at": None, "error": None,
        }
        with self.lock, self.connection:
            self.connection.execute(
                """
                INSERT INTO auth_sessions
                (id,project_id,name,login_url,status,encrypted_state,cookies_count,origins_count,
                 created_at,updated_at,last_used_at,error)
                VALUES (:id,:project_id,:name,:login_url,:status,:encrypted_state,:cookies_count,
                        :origins_count,:created_at,:updated_at,:last_used_at,:error)
                """, session
            )
        return self._public_auth_session(session)

    def update_auth_session(self, session_id: str, **fields) -> None:
        fields["updated_at"] = utc_now()
        self._update(
            "auth_sessions", session_id,
            {"status", "encrypted_state", "cookies_count", "origins_count", "updated_at", "last_used_at", "error"},
            fields,
        )

    def get_auth_session(self, session_id: str, include_secret: bool = False) -> dict | None:
        session = self._get("auth_sessions", session_id)
        if not session:
            return None
        return session if include_secret else self._public_auth_session(session)

    def list_auth_sessions(self, project_id: str) -> list[dict]:
        with self.lock:
            rows = self.connection.execute(
                "SELECT * FROM auth_sessions WHERE project_id = ? ORDER BY created_at DESC", (project_id,)
            ).fetchall()
        return [self._public_auth_session(dict(row)) for row in rows]

    def delete_auth_session(self, session_id: str) -> None:
        with self.lock, self.connection:
            self.connection.execute("DELETE FROM auth_sessions WHERE id = ?", (session_id,))

    def mark_auth_session_used(self, session_id: str) -> None:
        self.update_auth_session(session_id, last_used_at=utc_now())

    # Crawls
    def create_crawl(self, project_id: str, config: dict) -> dict:
        crawl = {
            "id": str(uuid.uuid4()), "project_id": project_id, "status": "queued",
            "config_json": json.dumps(config, ensure_ascii=False), "pages_count": 0,
            "requests_count": 0, "blocked": 0, "started_at": utc_now(),
            "finished_at": None, "error": None,
        }
        with self.lock, self.connection:
            self.connection.execute(
                """
                INSERT INTO crawls
                (id,project_id,status,config_json,pages_count,requests_count,blocked,started_at,finished_at,error)
                VALUES (:id,:project_id,:status,:config_json,:pages_count,:requests_count,:blocked,:started_at,:finished_at,:error)
                """, crawl
            )
            self.connection.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (utc_now(), project_id))
        return self._decode_crawl(crawl)

    def update_crawl(self, crawl_id: str, **fields) -> None:
        self._update(
            "crawls", crawl_id,
            {"status", "pages_count", "requests_count", "blocked", "finished_at", "error"}, fields,
        )

    def get_crawl(self, crawl_id: str) -> dict | None:
        row = self._get("crawls", crawl_id)
        return self._decode_crawl(row) if row else None

    def latest_crawl(self, project_id: str) -> dict | None:
        with self.lock:
            row = self.connection.execute(
                "SELECT * FROM crawls WHERE project_id = ? ORDER BY started_at DESC LIMIT 1", (project_id,)
            ).fetchone()
        return self._decode_crawl(dict(row)) if row else None

    def list_project_crawls(self, project_id: str, completed_only: bool = False) -> list[dict]:
        status_filter = "AND c.status = 'completed'" if completed_only else ""
        with self.lock:
            rows = self.connection.execute(
                f"""
                SELECT c.*, a.name AS auth_session_name
                FROM crawls c
                LEFT JOIN auth_sessions a ON a.id = json_extract(c.config_json, '$.auth_session_id')
                WHERE c.project_id = ? {status_filter}
                ORDER BY c.started_at DESC
                """,
                (project_id,),
            ).fetchall()
        return [self._decode_crawl_with_label(dict(row)) for row in rows]

    def project_has_running_crawl(self, project_id: str) -> bool:
        with self.lock:
            row = self.connection.execute(
                "SELECT 1 FROM crawls WHERE project_id = ? AND status IN ('queued','running') LIMIT 1", (project_id,)
            ).fetchone()
        return bool(row)

    def add_crawl_page(self, crawl_id: str, page: dict) -> None:
        record = {
            "id": str(uuid.uuid4()), "crawl_id": crawl_id, "url": page["url"],
            "title": page.get("title", ""), "status_code": page.get("status_code"),
            "depth": page["depth"], "links_json": json.dumps(page.get("links", []), ensure_ascii=False),
            "forms_json": json.dumps(page.get("forms", []), ensure_ascii=False),
            "error": page.get("error"), "discovered_at": utc_now(),
        }
        with self.lock, self.connection:
            self.connection.execute(
                """
                INSERT INTO crawl_pages
                (id,crawl_id,url,title,status_code,depth,links_json,forms_json,error,discovered_at)
                VALUES (:id,:crawl_id,:url,:title,:status_code,:depth,:links_json,:forms_json,:error,:discovered_at)
                ON CONFLICT(crawl_id,url) DO UPDATE SET
                    title=excluded.title, status_code=excluded.status_code, depth=excluded.depth,
                    links_json=excluded.links_json, forms_json=excluded.forms_json,
                    error=excluded.error, discovered_at=excluded.discovered_at
                """, record
            )
            count = self.connection.execute("SELECT COUNT(*) FROM crawl_pages WHERE crawl_id = ?", (crawl_id,)).fetchone()[0]
            self.connection.execute("UPDATE crawls SET pages_count = ? WHERE id = ?", (count, crawl_id))

    def add_crawl_request(self, crawl_id: str, page_url: str, method: str, url: str, resource_type: str) -> str:
        request_id = str(uuid.uuid4())
        with self.lock, self.connection:
            self.connection.execute(
                """
                INSERT INTO crawl_requests
                (id,crawl_id,page_url,method,url,resource_type,status_code,mime_type,error,started_at,finished_at)
                VALUES (?,?,?,?,?,?,NULL,NULL,NULL,?,NULL)
                """, (request_id, crawl_id, page_url, method, url, resource_type, utc_now())
            )
            count = self.connection.execute("SELECT COUNT(*) FROM crawl_requests WHERE crawl_id = ?", (crawl_id,)).fetchone()[0]
            self.connection.execute("UPDATE crawls SET requests_count = ? WHERE id = ?", (count, crawl_id))
        return request_id

    def finish_crawl_request(self, request_id: str, status_code=None, mime_type=None, error=None) -> None:
        with self.lock, self.connection:
            self.connection.execute(
                """
                UPDATE crawl_requests
                SET status_code = ?, mime_type = ?, error = ?, finished_at = ?
                WHERE id = ?
                """, (status_code, mime_type, error, utc_now(), request_id)
            )

    def get_project_map(self, project_id: str) -> dict:
        crawl = self.latest_crawl(project_id)
        if not crawl:
            return {"crawl": None, "pages": [], "requests": []}
        with self.lock:
            page_rows = self.connection.execute(
                "SELECT * FROM crawl_pages WHERE crawl_id = ? ORDER BY depth, url", (crawl["id"],)
            ).fetchall()
            request_rows = self.connection.execute(
                "SELECT * FROM crawl_requests WHERE crawl_id = ? ORDER BY started_at LIMIT 1000", (crawl["id"],)
            ).fetchall()
        pages = []
        for row in page_rows:
            page = dict(row)
            page["links"] = json.loads(page.pop("links_json"))
            page["forms"] = json.loads(page.pop("forms_json"))
            pages.append(page)
        return {"crawl": crawl, "pages": pages, "requests": [dict(row) for row in request_rows]}

    def compare_crawls(self, project_id: str, baseline_crawl_id: str, candidate_crawl_id: str) -> dict | None:
        baseline = self.get_crawl(baseline_crawl_id)
        candidate = self.get_crawl(candidate_crawl_id)
        if not baseline or not candidate:
            return None
        if baseline["project_id"] != project_id or candidate["project_id"] != project_id:
            return None

        baseline_pages = self._crawl_pages(baseline_crawl_id)
        candidate_pages = self._crawl_pages(candidate_crawl_id)
        baseline_requests = self._crawl_requests(baseline_crawl_id)
        candidate_requests = self._crawl_requests(candidate_crawl_id)

        baseline_page_keys = {page["url"]: page for page in baseline_pages}
        candidate_page_keys = {page["url"]: page for page in candidate_pages}
        baseline_request_keys = {self._request_key(request): request for request in baseline_requests}
        candidate_request_keys = {self._request_key(request): request for request in candidate_requests}
        baseline_form_keys = self._form_keys(baseline_pages)
        candidate_form_keys = self._form_keys(candidate_pages)

        return {
            "baseline": self._crawl_summary(baseline),
            "candidate": self._crawl_summary(candidate),
            "summary": {
                "shared_pages": len(set(baseline_page_keys) & set(candidate_page_keys)),
                "baseline_only_pages": len(set(baseline_page_keys) - set(candidate_page_keys)),
                "candidate_only_pages": len(set(candidate_page_keys) - set(baseline_page_keys)),
                "shared_requests": len(set(baseline_request_keys) & set(candidate_request_keys)),
                "candidate_only_requests": len(set(candidate_request_keys) - set(baseline_request_keys)),
                "candidate_only_forms": len(set(candidate_form_keys) - set(baseline_form_keys)),
            },
            "pages": {
                "shared": [baseline_page_keys[url] for url in sorted(set(baseline_page_keys) & set(candidate_page_keys))],
                "baseline_only": [baseline_page_keys[url] for url in sorted(set(baseline_page_keys) - set(candidate_page_keys))],
                "candidate_only": [candidate_page_keys[url] for url in sorted(set(candidate_page_keys) - set(baseline_page_keys))],
            },
            "requests": {
                "candidate_only": [
                    candidate_request_keys[key] for key in sorted(set(candidate_request_keys) - set(baseline_request_keys))
                ][:300],
            },
            "forms": {
                "candidate_only": [
                    candidate_form_keys[key] for key in sorted(set(candidate_form_keys) - set(baseline_form_keys))
                ],
            },
            "findings": self._comparison_findings(baseline, candidate, baseline_page_keys, candidate_page_keys),
        }

    def _crawl_pages(self, crawl_id: str) -> list[dict]:
        with self.lock:
            rows = self.connection.execute(
                "SELECT * FROM crawl_pages WHERE crawl_id = ? ORDER BY depth, url", (crawl_id,)
            ).fetchall()
        pages = []
        for row in rows:
            page = dict(row)
            page["links"] = json.loads(page.pop("links_json"))
            page["forms"] = json.loads(page.pop("forms_json"))
            pages.append(page)
        return pages

    def _crawl_requests(self, crawl_id: str) -> list[dict]:
        with self.lock:
            rows = self.connection.execute(
                "SELECT * FROM crawl_requests WHERE crawl_id = ? ORDER BY method, url LIMIT 2000", (crawl_id,)
            ).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _request_key(request: dict) -> str:
        return f'{request["method"]} {request["url"]} {request["resource_type"]}'

    @staticmethod
    def _form_keys(pages: list[dict]) -> dict[str, dict]:
        forms: dict[str, dict] = {}
        for page in pages:
            for form in page["forms"]:
                key = f'{form.get("method", "GET")} {form.get("action", "")}'
                forms[key] = {"page_url": page["url"], **form}
        return forms

    @staticmethod
    def _crawl_summary(crawl: dict) -> dict:
        return {
            "id": crawl["id"],
            "status": crawl["status"],
            "config": crawl["config"],
            "pages_count": crawl["pages_count"],
            "requests_count": crawl["requests_count"],
            "started_at": crawl["started_at"],
            "finished_at": crawl["finished_at"],
        }

    @staticmethod
    def _comparison_findings(baseline: dict, candidate: dict, baseline_pages: dict, candidate_pages: dict) -> list[dict]:
        baseline_guest = baseline["config"].get("auth_session_id") is None
        candidate_authed = candidate["config"].get("auth_session_id") is not None
        candidate_only_count = len(set(candidate_pages) - set(baseline_pages))
        findings = []
        if baseline_guest and candidate_authed and candidate_only_count:
            findings.append({
                "severity": "info",
                "title": "صفحات تظهر بعد تسجيل الدخول فقط",
                "detail": f"رُصدت {candidate_only_count} صفحة غير موجودة في زحف الزائر. هذا متوقع غالبًا، ويحتاج مراجعة أسماء المسارات الحساسة.",
            })
        candidate_guest = candidate["config"].get("auth_session_id") is None
        if candidate_guest and not baseline_guest and len(set(candidate_pages) - set(baseline_pages)):
            findings.append({
                "severity": "warning",
                "title": "صفحات إضافية ظهرت للزائر",
                "detail": "الزحف الزائر يحتوي صفحات غير موجودة في الزحف المسجل. راجعها لاحتمال كشف صلاحيات أو اختلاف حالة التطبيق.",
            })
        return findings

    def _get(self, table: str, item_id: str) -> dict | None:
        with self.lock:
            row = self.connection.execute(f"SELECT * FROM {table} WHERE id = ?", (item_id,)).fetchone()
        return dict(row) if row else None

    def _update(self, table: str, item_id: str, allowed: set[str], fields: dict) -> None:
        values = {key: value for key, value in fields.items() if key in allowed}
        if not values:
            return
        clause = ", ".join(f"{key} = :{key}" for key in values)
        values["id"] = item_id
        with self.lock, self.connection:
            self.connection.execute(f"UPDATE {table} SET {clause} WHERE id = :id", values)

    @staticmethod
    def _decode_crawl(crawl: dict) -> dict:
        item = dict(crawl)
        item["config"] = json.loads(item.pop("config_json"))
        item["blocked"] = bool(item["blocked"])
        return item

    @classmethod
    def _decode_crawl_with_label(cls, crawl: dict) -> dict:
        item = cls._decode_crawl(crawl)
        auth_name = item.pop("auth_session_name", None)
        item["identity_label"] = auth_name or "زائر"
        return item

    @staticmethod
    def _public_auth_session(session: dict) -> dict:
        item = dict(session)
        item.pop("encrypted_state", None)
        return item
