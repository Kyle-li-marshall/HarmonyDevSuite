import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from main import app


client = TestClient(app)


class HomeGraphConfigTests(unittest.TestCase):
    def test_homegraph_status_reports_missing_cli(self):
        with patch("routes.config.shutil.which", return_value=None):
            response = client.get("/api/config/homegraph")
        self.assertEqual(200, response.status_code)
        self.assertEqual({"installed": False, "compatible": False, "version": None}, response.json())

    def test_homegraph_install_requires_npm(self):
        with patch("routes.config.shutil.which", return_value=None):
            response = client.post("/api/config/homegraph/install")
        self.assertEqual(400, response.status_code)
        self.assertIn("npm", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()
