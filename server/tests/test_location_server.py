"""Testy serwera trackera: python3 -m unittest discover -s server/tests"""

import base64
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import location_server  # noqa: E402

TOKEN = "0123456789abcdef0123456789abcdef"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class ServerTestCase(unittest.TestCase):
    view_password = "sekret"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config = location_server.Config(TOKEN, self.tmp.name, "tracker", self.view_password)
        self.server = location_server.make_server(self.config, 0, host="127.0.0.1")
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def get(self, path, headers=None, auth=None):
        """Zwraca (kod, body, naglowki); bledy HTTP i przekierowania nie sa wyjatkami."""
        request = urllib.request.Request(self.base + path, headers=headers or {})
        if auth:
            request.add_header("Authorization", "Basic " + base64.b64encode(auth.encode()).decode())
        opener = urllib.request.build_opener(NoRedirect)
        try:
            with opener.open(request, timeout=5) as response:
                return response.status, response.read(), response.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def csv_lines(self):
        if not self.config.csv_path.exists():
            return []
        return self.config.csv_path.read_text(encoding="utf-8").splitlines()


class ReportTest(ServerTestCase):
    def test_valid_report_is_stored_and_answers_200_ok(self):
        # dokladnie taki URL wysyla firmware (AT+SHREQ) - kontrakt z gps-tracker.c
        code, body, _ = self.get(f"/api/location?token={TOKEN}&lat=52.237049&lon=21.017532")
        self.assertEqual(code, 200)
        self.assertEqual(body, b"OK")
        lines = self.csv_lines()
        self.assertEqual(len(lines), 1)
        stamp, lat, lon = lines[0].split(";")
        self.assertRegex(stamp, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual((lat, lon), ("52.237049", "21.017532"))

    def test_wrong_or_missing_token_is_403_and_stores_nothing(self):
        for path in ("/api/location?token=zly&lat=52.2&lon=21.0", "/api/location?lat=52.2&lon=21.0"):
            code, body, _ = self.get(path)
            self.assertEqual(code, 403)
            self.assertEqual(body, b"FORBIDDEN")
        self.assertEqual(self.csv_lines(), [])

    def test_bad_coordinates_are_400_and_store_nothing(self):
        bad = ["lat=&lon=21.0", "lat=52.2", "lat=abc&lon=21.0", "lat=91.0&lon=21.0",
               "lat=52.2&lon=181.0", "lat=52.2%3B1&lon=21.0", "lat=52.2%0A&lon=21.0", "lat=1e3&lon=21.0"]
        for query in bad:
            code, _, _ = self.get(f"/api/location?token={TOKEN}&{query}")
            self.assertEqual(code, 400, query)
        self.assertEqual(self.csv_lines(), [])

    def test_negative_coordinates_are_accepted(self):
        code, _, _ = self.get(f"/api/location?token={TOKEN}&lat=-33.86&lon=-151.2")
        self.assertEqual(code, 200)

    def test_report_works_over_plain_http_behind_proxy(self):
        # modem do F7 wysyla czysty HTTP - endpoint raportu nie moze przekierowywac na HTTPS
        code, _, _ = self.get(f"/api/location?token={TOKEN}&lat=52.2&lon=21.0",
                              headers={"X-Forwarded-Proto": "http"})
        self.assertEqual(code, 200)

    def test_device_token_does_not_open_the_viewer(self):
        code, _, _ = self.get(f"/api/positions?token={TOKEN}")
        self.assertEqual(code, 401)


class ViewerTest(ServerTestCase):
    def test_positions_require_basic_auth(self):
        self.assertEqual(self.get("/api/positions")[0], 401)
        self.assertEqual(self.get("/api/positions", auth="tracker:zle")[0], 401)
        self.assertEqual(self.get("/api/positions", auth="ktos:sekret")[0], 401)
        self.assertEqual(self.get("/")[0], 401)
        self.assertEqual(self.get("/app.js")[0], 401)

    def test_positions_return_stored_points_oldest_first(self):
        self.get(f"/api/location?token={TOKEN}&lat=52.1&lon=21.1")
        self.get(f"/api/location?token={TOKEN}&lat=52.2&lon=21.2")
        code, body, _ = self.get("/api/positions", auth="tracker:sekret")
        self.assertEqual(code, 200)
        positions = json.loads(body)
        self.assertEqual([(p["lat"], p["lon"]) for p in positions], [(52.1, 21.1), (52.2, 21.2)])
        code, body, _ = self.get("/api/positions?limit=1", auth="tracker:sekret")
        self.assertEqual([p["lat"] for p in json.loads(body)], [52.2])

    def test_map_page_is_served_with_auth(self):
        code, body, headers = self.get("/", auth="tracker:sekret")
        self.assertEqual(code, 200)
        self.assertIn(b"KMA Tracker", body)
        self.assertIn("Content-Security-Policy", headers)
        self.assertEqual(self.get("/app.js", auth="tracker:sekret")[0], 200)

    def test_viewer_over_plain_http_behind_proxy_redirects_to_https(self):
        code, _, headers = self.get("/api/positions", auth="tracker:sekret",
                                    headers={"X-Forwarded-Proto": "http", "Host": "tracker.example.com"})
        self.assertEqual(code, 301)
        self.assertEqual(headers["Location"], "https://tracker.example.com/api/positions")

    def test_health_and_unknown_paths(self):
        self.assertEqual(self.get("/health")[0], 200)
        self.assertEqual(self.get("/cokolwiek")[0], 404)


class ViewerDisabledTest(ServerTestCase):
    view_password = ""

    def test_viewer_is_404_without_password_but_reports_still_work(self):
        self.assertEqual(self.get("/")[0], 404)
        self.assertEqual(self.get("/api/positions", auth="tracker:")[0], 404)
        self.assertEqual(self.get(f"/api/location?token={TOKEN}&lat=52.2&lon=21.0")[0], 200)


class ConfigTest(unittest.TestCase):
    def test_placeholder_token_is_rejected(self):
        for token in ("", "twoj-tajny-token"):
            with self.assertRaises(ValueError):
                location_server.Config(token, "/tmp")


if __name__ == "__main__":
    unittest.main()
