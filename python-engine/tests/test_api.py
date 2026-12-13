"""API integration tests. Skipped automatically when FastAPI is not installed."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from fastapi.testclient import TestClient
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from tests.test_core import KO  # noqa: E402,F401


@unittest.skipUnless(HAVE, "fastapi not installed in this environment")
class ApiTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from dataclasses import replace
        from app.config import load_settings
        from app.main import create_app
        s = replace(load_settings(), service_key="k", model_registry_path=Path(tempfile.mkdtemp()) / "r.json")
        self.c = TestClient(create_app(s))
        self.h = {"X-Engine-Key": "k"}

    def payload(self, **kw):
        from tests.test_core import request
        body = request()
        body.update(kw)
        for k in ("kickoff",):
            body[k] = body[k].isoformat()
        for k in ("home_history", "away_history", "h2h"):
            body[k] = [{**m, "date": m["date"].isoformat()} for m in body[k]]
        return body

    def test_health_open_predict_protected(self):
        self.assertEqual(self.c.get("/health").status_code, 200)
        self.assertEqual(self.c.post("/predict", json=self.payload()).status_code, 401)

    def test_predict_ok_and_unavailable(self):
        r = self.c.post("/predict", json=self.payload(), headers=self.h).json()
        self.assertEqual(r["status"], "ok")
        self.assertAlmostEqual(sum(r["prediction"][k] for k in ("home_win", "draw", "away_win")), 1, places=6)
        r = self.c.post("/predict", json=self.payload(sport="tennis"), headers=self.h).json()
        self.assertEqual(r["status"], "unavailable")
        self.assertNotIn("prediction", r)

    def test_validation_and_admin(self):
        self.assertEqual(self.c.post("/predict", json={"sport": "football"}, headers=self.h).status_code, 422)
        self.assertEqual(self.c.post("/models/abc/deploy").status_code, 401)
        self.assertEqual(self.c.get("/models/performance", headers=self.h).json()["models"][0]["trained"], False)


if __name__ == "__main__":
    unittest.main()
