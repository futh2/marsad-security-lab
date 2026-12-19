import tempfile
import unittest
from pathlib import Path

from app.store import JobStore


class CrawlComparisonTests(unittest.TestCase):
    def test_compares_guest_and_authenticated_crawls(self):
        with tempfile.TemporaryDirectory() as directory:
            store = JobStore(Path(directory) / "test.db")
            project = store.create_project("مقارنة", "http://127.0.0.1:8766")
            session = store.create_auth_session(project["id"], "مستخدم", f'{project["base_url"]}/login')
            store.update_auth_session(session["id"], status="ready", encrypted_state=b"encrypted")

            guest = store.create_crawl(project["id"], {
                "max_pages": 5, "max_depth": 2, "max_requests": 50,
                "timeout_seconds": 10, "stop_on_block": True, "auth_session_id": None,
            })
            authed = store.create_crawl(project["id"], {
                "max_pages": 5, "max_depth": 2, "max_requests": 50,
                "timeout_seconds": 10, "stop_on_block": True, "auth_session_id": session["id"],
            })

            store.add_crawl_page(guest["id"], {
                "url": f'{project["base_url"]}/', "title": "الرئيسية",
                "status_code": 200, "depth": 0, "links": [], "forms": [], "error": None,
            })
            store.add_crawl_page(authed["id"], {
                "url": f'{project["base_url"]}/', "title": "الرئيسية",
                "status_code": 200, "depth": 0, "links": [], "forms": [], "error": None,
            })
            store.add_crawl_page(authed["id"], {
                "url": f'{project["base_url"]}/private', "title": "خاص",
                "status_code": 200, "depth": 1, "links": [],
                "forms": [{"action": f'{project["base_url"]}/private/save', "method": "POST", "inputs": []}],
                "error": None,
            })
            request_id = store.add_crawl_request(authed["id"], f'{project["base_url"]}/private', "GET", f'{project["base_url"]}/api/private', "fetch")
            store.finish_crawl_request(request_id, 200, "application/json", None)
            store.update_crawl(guest["id"], status="completed")
            store.update_crawl(authed["id"], status="completed")

            comparison = store.compare_crawls(project["id"], guest["id"], authed["id"])
            self.assertIsNotNone(comparison)
            self.assertEqual(comparison["summary"]["shared_pages"], 1)
            self.assertEqual(comparison["summary"]["candidate_only_pages"], 1)
            self.assertEqual(comparison["summary"]["candidate_only_requests"], 1)
            self.assertEqual(comparison["summary"]["candidate_only_forms"], 1)
            self.assertEqual(comparison["pages"]["candidate_only"][0]["url"], f'{project["base_url"]}/private')
            self.assertEqual(comparison["findings"][0]["severity"], "info")

            crawls = store.list_project_crawls(project["id"], completed_only=True)
            self.assertEqual(crawls[0]["identity_label"], "مستخدم")
            store.connection.close()


if __name__ == "__main__":
    unittest.main()
