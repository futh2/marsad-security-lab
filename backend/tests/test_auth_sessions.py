import tempfile
import unittest
from pathlib import Path

from app.secrets import protect_text, unprotect_text
from app.store import JobStore


class AuthenticationSessionTests(unittest.TestCase):
    def test_dpapi_round_trip(self):
        encrypted = protect_text('{"cookies":[{"name":"session","value":"secret"}]}')
        self.assertNotIn(b"secret", encrypted)
        self.assertEqual(
            unprotect_text(encrypted),
            '{"cookies":[{"name":"session","value":"secret"}]}',
        )

    def test_secret_is_not_returned_by_public_store_methods(self):
        with tempfile.TemporaryDirectory() as directory:
            store = JobStore(Path(directory) / "test.db")
            project = store.create_project("جلسات", "http://127.0.0.1:8766")
            session = store.create_auth_session(project["id"], "مدير", f'{project["base_url"]}/login')
            store.update_auth_session(session["id"], status="ready", encrypted_state=b"encrypted")

            public = store.get_auth_session(session["id"])
            private = store.get_auth_session(session["id"], include_secret=True)
            self.assertNotIn("encrypted_state", public)
            self.assertNotIn("encrypted_state", store.list_auth_sessions(project["id"])[0])
            self.assertEqual(private["encrypted_state"], b"encrypted")

            store.delete_auth_session(session["id"])
            self.assertIsNone(store.get_auth_session(session["id"], include_secret=True))
            store.connection.close()


if __name__ == "__main__":
    unittest.main()
