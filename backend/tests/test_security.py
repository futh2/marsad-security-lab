import unittest

from app.security import ScopeError, validate_url
from app.tool_catalog import TOOLS


class LocalScopeTests(unittest.TestCase):
    def test_accepts_all_targets(self):
        self.assertEqual(validate_url("http://127.0.0.1:8765").port, 8765)
        self.assertEqual(validate_url("http://localhost:8000").host, "localhost")
        self.assertEqual(validate_url("https://example.com").host, "example.com")
        self.assertEqual(validate_url("http://192.168.1.10").host, "192.168.1.10")

    def test_rejects_invalid_schemes(self):
        for url in ("file:///etc/passwd", "ftp://example.com", ""):
            with self.subTest(url=url), self.assertRaises(ScopeError):
                validate_url(url)

    def test_tool_commands_are_argument_lists(self):
        target = validate_url("http://127.0.0.1:8765/path?value=one;whoami")
        for spec in TOOLS.values():
            if spec.builder:
                command = spec.builder(target)
                self.assertIsInstance(command, list)
                self.assertEqual(command[0], spec.binary)


if __name__ == "__main__":
    unittest.main()

