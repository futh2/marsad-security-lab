import tempfile
import unittest
from pathlib import Path

from app.crawler import normalize_page_url, origin_key
from app.store import JobStore


class CrawlerSafetyTests(unittest.TestCase):
    def test_normalizes_only_same_origin_pages(self):
        origin = origin_key("http://127.0.0.1:8765")
        self.assertEqual(normalize_page_url("http://127.0.0.1:8765", origin), "http://127.0.0.1:8765/")
        self.assertEqual(
            normalize_page_url("http://127.0.0.1:8765/account#profile", origin),
            "http://127.0.0.1:8765/account",
        )
        self.assertIsNone(normalize_page_url("https://example.com", origin))
        self.assertIsNone(normalize_page_url("http://127.0.0.1:8765/logout", origin))

    def test_persists_project_map(self):
        with tempfile.TemporaryDirectory() as directory:
            store = JobStore(Path(directory) / "test.db")
            project = store.create_project("اختبار", "http://127.0.0.1:8765")
            crawl = store.create_crawl(project["id"], {
                "max_pages": 5, "max_depth": 2, "max_requests": 50,
                "timeout_seconds": 10, "stop_on_block": True,
            })
            store.add_crawl_page(crawl["id"], {
                "url": project["base_url"], "title": "الرئيسية", "status_code": 200,
                "depth": 0, "links": [], "forms": [], "error": None,
            })
            result = store.get_project_map(project["id"])
            self.assertEqual(result["pages"][0]["title"], "الرئيسية")
            store.connection.close()


if __name__ == "__main__":
    unittest.main()
