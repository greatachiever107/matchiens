"""Run with: python -m unittest discover -s tests   (pytest also works).
All data below is SYNTHETIC and exists only to test code paths; it is never real sports data.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import Settings  # noqa: E402
from app.core.prediction_service import PredictionService  # noqa: E402
from app.core.registry import SportRegistry  # noqa: E402
from app.core.validation import validate_distribution  # noqa: E402
from app.data.validation import DemoDataError, assert_trainable, validate_finished_matches  # noqa: E402
from app.features.football import team_form  # noqa: E402
from app.training.model_registry import ModelRecord, ModelRegistry  # noqa: E402

UTC = timezone.utc
KO = datetime(2026, 3, 1, 15, 0, tzinfo=UTC)
REGISTRY = SportRegistry.from_file(ROOT.parent / "shared" / "sports.json")
SETTINGS = Settings("test", Path("x"), Path("y"), None, None, None, None, True, 50)


def synth_history(team, opp_base, n=10, shift=0):
    out = []
    for i in range(n):
        home = i % 2 == 0
        out.append({"id": f"{team}-{opp_base}-{i}", "date": KO - timedelta(days=7 * (i + 1) + shift),
                    "home_id": team if home else opp_base + i, "away_id": opp_base + i if home else team,
                    "home_goals": (i % 3) + 1 if home else i % 2, "away_goals": i % 2 if home else (i % 3) + 1})
    return out


def request(**kw):
    base = {"sport": "football", "competition": "Test League", "match_id": "m-1", "kickoff": KO,
            "home_team": {"id": 1, "name": "Alpha"}, "away_team": {"id": 2, "name": "Beta"},
            "data_source": "provider", "home_history": synth_history(1, 100), "away_history": synth_history(2, 200),
            "h2h": []}
    base.update(kw)
    return base


class PredictionTests(unittest.TestCase):
    def setUp(self):
        self.svc = PredictionService(REGISTRY, SETTINGS)

    def test_probabilities_valid_and_sum_to_one(self):
        r = self.svc.predict(request())
        self.assertEqual(r["status"], "ok")
        p = r["prediction"]
        validate_distribution({k: p[k] for k in ("home_win", "draw", "away_win")}, tol=1e-9)
        self.assertFalse(r["model"]["trained"])           # baseline is never presented as trained
        self.assertEqual(r["confidence"]["calibration_status"], "unvalidated")

    def test_no_future_leakage(self):
        base = self.svc.predict(request())
        leak = {"id": "future", "date": KO + timedelta(days=1), "home_id": 1, "away_id": 999,
                "home_goals": 9, "away_goals": 0}
        same_day = {**leak, "id": "same", "date": KO}
        r = self.svc.predict(request(home_history=synth_history(1, 100) + [leak, same_day]))
        self.assertEqual(base["prediction"], r["prediction"])

    def test_match_itself_excluded(self):
        own = {"id": "m-1", "date": KO - timedelta(hours=1), "home_id": 1, "away_id": 2, "home_goals": 7, "away_goals": 0}
        r = self.svc.predict(request(home_history=synth_history(1, 100) + [own]))
        self.assertEqual(self.svc.predict(request())["prediction"], r["prediction"])

    def test_missing_history_gives_unavailable_not_a_guess(self):
        r = self.svc.predict(request(home_history=[]))
        self.assertEqual(r["status"], "unavailable")
        self.assertNotIn("prediction", r)

    def test_unsupported_sports_never_fabricate(self):
        for sport in ("basketball", "tennis", "esports", "cricket", "volleyball", "rugby", "other"):
            r = self.svc.predict(request(sport=sport))
            self.assertEqual(r["status"], "unavailable", sport)
            self.assertNotIn("prediction", r)

    def test_unsupported_football_format(self):
        r = self.svc.predict(request(format="5v5"))
        self.assertEqual(r["status"], "unavailable")

    def test_demo_flagged_and_can_be_disabled(self):
        r = self.svc.predict(request(data_source="demo"))
        self.assertEqual(r["data_source"], "demo")
        self.assertTrue(any("DEMO" in n for n in r["explanation"]))
        off = PredictionService(REGISTRY, Settings("test", Path("x"), Path("y"), None, None, None, None, False, 50))
        self.assertEqual(off.predict(request(data_source="demo"))["status"], "unavailable")

    def test_form_only_uses_ten_most_recent(self):
        f = team_form(1, synth_history(1, 100, n=15), KO)
        self.assertEqual(f.games, 10)


class ParityWithExpressTests(unittest.TestCase):
    """The Python baseline must agree with the original JavaScript model (server/analysis.js)."""

    def test_matches_javascript_model(self):
        js = r"""
import { analyseMatch } from '%s';
const d = JSON.parse(process.argv[2]);
const r = analyseMatch({ fixture: d.fixture, homeHistory: d.home, awayHistory: d.away, h2h: [] });
console.log(JSON.stringify({ xg: r.model.xg, result: r.model.result, btts: r.model.probs.BTTS_Y, o25: r.model.probs['G_O2.5'] }));
""" % (ROOT.parent / "server" / "analysis.js").as_uri()
        def conv(h):
            return [{"id": m["id"], "date": m["date"].isoformat(), "league": "t", "homeId": m["home_id"], "awayId": m["away_id"],
                     "homeName": "h", "awayName": "a", "homeGoals": m["home_goals"], "awayGoals": m["away_goals"], "stats": None} for m in h]
        data = {"fixture": {"id": "m-1", "kickoff": KO.isoformat(), "home": {"id": 1, "name": "Alpha"}, "away": {"id": 2, "name": "Beta"}},
                "home": conv(synth_history(1, 100)), "away": conv(synth_history(2, 200))}
        with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False) as f:
            f.write(js)
        try:
            out = subprocess.run(["node", f.name, json.dumps(data)], capture_output=True, text=True, timeout=30)
        except FileNotFoundError:
            self.skipTest("node not installed")
        self.assertEqual(out.returncode, 0, out.stderr)
        j = json.loads(out.stdout)
        p = PredictionService(REGISTRY, SETTINGS).predict(request())["prediction"]
        for a, b in [(p["expected_home_goals"], j["xg"]["home"]), (p["expected_away_goals"], j["xg"]["away"]),
                     (p["home_win"], j["result"]["home"]), (p["draw"], j["result"]["draw"]),
                     (p["away_win"], j["result"]["away"]), (p["both_teams_to_score"], j["btts"]),
                     (p["over_2_5_goals"], j["o25"])]:
            self.assertAlmostEqual(a, b, places=9)


class DataValidationTests(unittest.TestCase):
    def row(self, **kw):
        r = {"provider": "api-football", "provider_match_id": "1", "kickoff": "2026-01-01T12:00:00Z", "home_id": 1, "away_id": 2,
             "home_goals": 2, "away_goals": 1, "data_source": "provider"}
        r.update(kw)
        return r

    def test_rejects_bad_rows_and_duplicates(self):
        rows = [self.row(), self.row(), self.row(provider_match_id="2", home_id=3, away_id=3),
                self.row(provider_match_id="3", kickoff="2999-01-01T00:00:00Z"),
                self.row(provider_match_id="4", home_goals=None), self.row(provider_match_id="5", kickoff="2026-01-01T12:00:00")]
        rep = validate_finished_matches(rows, now=datetime(2026, 6, 1, tzinfo=UTC))
        self.assertEqual(len(rep.valid), 1)
        self.assertEqual(len(rep.duplicates), 1)
        self.assertEqual(len(rep.errors), 4)

    def test_demo_data_blocked_from_training(self):
        with self.assertRaises(DemoDataError):
            assert_trainable([self.row(data_source="demo")])
        assert_trainable([self.row()])


class DeploymentTests(unittest.TestCase):
    def make(self, **m):
        metrics = {"log_loss": 0.95, "baseline_log_loss": 1.00, "ece": 0.02, "n_test": 500, "diff_ci95_hi": -0.01, "prior_log_loss": 1.05}
        metrics.update(m)
        return ModelRecord(sport="football", target="match_result", algorithm="logreg", version="1.0.0",
                           training_dataset="test", training_period=("2020-01-01", "2024-01-01"),
                           data_source="provider", metrics=metrics)

    def setUp(self):
        self.reg = ModelRegistry(Path(tempfile.mkdtemp()) / "reg.json")

    def test_good_model_deploys_and_bad_successor_does_not_replace_it(self):
        good = self.reg.register(self.make())
        self.assertTrue(self.reg.try_deploy(good.id)[0])
        worse = self.reg.register(self.make(log_loss=0.96))   # not enough better than 0.95
        ok, reasons = self.reg.try_deploy(worse.id)
        self.assertFalse(ok, reasons)
        self.assertEqual(self.reg.deployed("football", "match_result").id, good.id)  # old model still serving
        better = self.reg.register(self.make(log_loss=0.90))
        self.assertTrue(self.reg.try_deploy(better.id)[0])
        self.assertEqual(self.reg.deployed("football", "match_result").id, better.id)

    def test_gates(self):
        for bad in (dict(n_test=50), dict(ece=0.2), dict(log_loss=1.01), dict(log_loss=0.999),
                    dict(diff_ci95_hi=0.002), dict(log_loss=0.97, prior_log_loss=0.96)):
            rec = self.reg.register(self.make(**bad))
            self.assertFalse(self.reg.try_deploy(rec.id)[0], bad)
        demo = self.make()
        demo.data_source = "demo"
        self.assertFalse(self.reg.try_deploy(self.reg.register(demo).id)[0])
        nonchron = self.make()
        nonchron.chronological_split = False
        self.assertFalse(self.reg.try_deploy(self.reg.register(nonchron).id)[0])
        self.assertIsNone(self.reg.deployed("football", "match_result"))

    def test_persists_across_restart(self):
        rec = self.reg.register(self.make())
        self.reg.try_deploy(rec.id)
        again = ModelRegistry(self.reg.path)
        self.assertEqual(again.deployed("football", "match_result").id, rec.id)


if __name__ == "__main__":
    unittest.main()
