"""Tests the updater against a local HTTP server (no internet needed). Data files here are copies of the
test CSV fixture, not real sports data."""
import functools
import http.server
import sys
import tempfile
import threading
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import update_football_data as u  # noqa: E402

CSV_HEAD = "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR\r\n"


def csv_with(n):
    return CSV_HEAD + "".join(f"E0,{(i % 27) + 1:02d}/08/2026,Team{i},Other{i},1,0,H\r\n" for i in range(n))


class Handler(http.server.BaseHTTPRequestHandler):
    files: dict = {}
    hits: list = []

    def do_GET(self):
        Handler.hits.append(self.path)
        body = Handler.files.get(self.path)
        if body is None:
            self.send_response(404); self.end_headers(); return
        self.send_response(200); self.end_headers(); self.wfile.write(body)

    def log_message(self, *a):
        pass


class UpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}/mmz4281"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        Handler.hits = []
        Handler.files = {f"/mmz4281/{c}/E0.csv": csv_with(10).encode() for c in ("2425", "2526", "2627")}
        self.raw = Path(tempfile.mkdtemp())
        self.today = date(2026, 12, 12)

    def run_update(self, **kw):
        return u.update_raw_files(self.raw, "2425", self.today, base_url=self.base, **kw)

    def test_season_codes_follow_the_calendar(self):
        self.assertEqual(u.season_codes("1819", date(2026, 12, 12))[-1], "2627")
        self.assertEqual(u.season_codes("1819", date(2027, 3, 1))[-1], "2627")   # before July: still last season
        self.assertEqual(u.season_codes("1819", date(2027, 8, 1))[-1], "2728")
        self.assertEqual(len(u.season_codes("1819", date(2026, 12, 12))), 9)

    def test_first_run_downloads_all_then_only_recent_seasons_are_refreshed(self):
        self.run_update()
        self.assertEqual(len(Handler.hits), 3)
        Handler.hits.clear()
        r = self.run_update()
        self.assertEqual(sorted(Handler.hits), ["/mmz4281/2526/E0.csv", "/mmz4281/2627/E0.csv"])
        self.assertTrue(r["2425"].startswith("skipped"))

    def test_new_results_replace_the_file_and_report_the_gain(self):
        self.run_update()
        Handler.files["/mmz4281/2627/E0.csv"] = csv_with(14).encode()
        self.assertIn("+4", self.run_update()["2627"])
        self.assertEqual(u.usable_rows(self.raw / "epl_2627.csv", "2627"), 14)

    def test_bad_download_never_overwrites_good_data(self):
        self.run_update()
        Handler.files["/mmz4281/2627/E0.csv"] = b"<html>503 Service Unavailable</html>"
        self.assertTrue(self.run_update()["2627"].startswith("kept_existing"))
        Handler.files["/mmz4281/2627/E0.csv"] = csv_with(3).encode()           # shrunk file
        self.assertIn("fewer matches", self.run_update()["2627"])
        self.assertEqual(u.usable_rows(self.raw / "epl_2627.csv", "2627"), 10)

    def test_missing_remote_file_without_local_copy_is_an_error(self):
        Handler.files.pop("/mmz4281/2425/E0.csv")
        with self.assertRaises(RuntimeError):
            self.run_update()

    def test_server_down_keeps_local_copies(self):
        self.run_update()
        r = u.update_raw_files(self.raw, "2425", self.today, base_url="http://127.0.0.1:9/mmz4281", timeout=2)
        self.assertTrue(r["2627"].startswith("kept_existing"))
        self.assertEqual(len(list(self.raw.glob("*.part"))), 0)                 # no temp files left behind


if __name__ == "__main__":
    unittest.main()
