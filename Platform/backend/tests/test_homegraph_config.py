import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from main import app, session_token_store
from utils.local_security import TOKEN_HEADER

session_token_store.load_or_create()
client = TestClient(app)
_TOKEN = session_token_store.token
_HOST_HEADERS = {"host": "127.0.0.1:21002"}


class HomeGraphConfigTests(unittest.TestCase):
    def test_homegraph_status_reports_missing_cli(self):
        with patch("routes.config.shutil.which", return_value=None):
            response = client.get("/api/config/homegraph", headers=_HOST_HEADERS)
        self.assertEqual(200, response.status_code)
        self.assertEqual({"installed": False, "compatible": False, "version": None}, response.json())

    def test_homegraph_install_requires_npm(self):
        with patch("routes.config.shutil.which", return_value=None):
            response = client.post(
                "/api/config/homegraph/install",
                headers={**_HOST_HEADERS, TOKEN_HEADER: _TOKEN},
            )
        self.assertEqual(400, response.status_code)
        self.assertIn("npm", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()
