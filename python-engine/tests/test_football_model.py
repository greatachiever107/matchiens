"""Tests for the exported football model: artifact vs scikit-learn, serving rules, golden file and team names.
Synthetic data only, except the checks that read the real model file and (if present) your local data file."""
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.data.historical_loader import team_slug  # noqa: E402
from app.data.team_names import ALIASES, alias_map, canonical  # noqa: E402
from app.models.football.golden import build_golden  # noqa: E402
from app.models.football.result_model import FEATURES, ResultModel, export_artifact  # noqa: E402
from app.models.football.serving import serve  # noqa: E402
from app.predictions.calibration import apply_temperature  # noqa: E402

UTC = timezone.utc
MODEL_FILE = ROOT.parent / "shared" / "models" / "football_result_v1.json"
GOLDEN_FILE = MODEL_FILE.with_suffix(".golden.json")
DATA_FILE = ROOT / "data" / "processed" / "football_matches.csv.gz"


class ArtifactTests(unittest.TestCase):
    def test_json_artifact_matches_sklearn_pipeline_plus_temperature(self):
        rng = np.random.default_rng(0)
        X = rng.normal(size=(600, len(FEATURES)))
        y = rng.integers(0, 3, 600)
        pipe = make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=2000)).fit(X, y)
        art = export_artifact(pipe, 1.3, {"version": "t", "elo": {"ratings": {}}})
        art = json.loads(json.dumps(art))                       # through JSON, as it is stored
        model = ResultModel(art)
        for i in range(0, 600, 37):
            feats = dict(zip(FEATURES, X[i]))
            want = apply_temperature(pipe.predict_proba(X[[i]]), 1.3)[0]
            np.testing.assert_allclose(model.predict(feats), want, atol=1e-12)


@unittest.skipUnless(MODEL_FILE.exists(), "model file not present")
class DeployedModelTests(unittest.TestCase):
    def setUp(self):
        self.model = ResultModel.from_file(MODEL_FILE)

    def hist(self, team, n=12, base=0):
        ko = datetime(2026, 12, 20, 15, tzinfo=UTC)
        return [{"id": f"{team}{base}{i}", "date": ko - timedelta(days=7 * (i + 1), hours=3), "home_id": team if i % 2 else f"o{i}",
                 "away_id": f"o{i}" if i % 2 else team, "home_goals": (i % 3) + 1, "away_goals": i % 2} for i in range(n)]

    def run_serve(self, home_hist=None, away_hist=None, h2h=None):
        ko = datetime(2026, 12, 20, 15, tzinfo=UTC)
        return serve(self.model, "arsenal", "chelsea", ko, "m1", home_hist if home_hist is not None else self.hist("arsenal"),
                     away_hist if away_hist is not None else self.hist("chelsea", base=1), h2h or [])

    def test_probabilities_valid(self):
        r = self.run_serve()
        self.assertEqual(r["status"], "ok")
        self.assertAlmostEqual(sum(r["probs"]), 1.0, places=12)
        self.assertTrue(all(0 < p < 1 for p in r["probs"]))

    def test_future_same_day_and_self_never_leak(self):
        base = self.run_serve()
        ko = datetime(2026, 12, 20, 15, tzinfo=UTC)
        extra = [{"id": "f", "date": ko + timedelta(days=2), "home_id": "arsenal", "away_id": "x", "home_goals": 9, "away_goals": 0},
                 {"id": "s", "date": ko - timedelta(hours=5), "home_id": "arsenal", "away_id": "y", "home_goals": 8, "away_goals": 0},
                 {"id": "m1", "date": ko - timedelta(days=1), "home_id": "arsenal", "away_id": "chelsea", "home_goals": 7, "away_goals": 0}]
        self.assertEqual(base["probs"], self.run_serve(home_hist=self.hist("arsenal") + extra)["probs"])

    def test_refuses_instead_of_guessing(self):
        self.assertEqual(self.run_serve(home_hist=[])["code"], "not_enough_history")
        ko = datetime(2026, 12, 20, 15, tzinfo=UTC)
        self.assertEqual(serve(self.model, "real-madrid", "chelsea", ko, "m", [], [], [])["code"], "unrated")

    def test_golden_file_is_in_sync_with_the_model(self):
        self.assertTrue(GOLDEN_FILE.exists())
        stored = json.loads(GOLDEN_FILE.read_text())
        fresh = json.loads(json.dumps(build_golden(self.model.a)))
        self.assertEqual(len(stored["scenarios"]), len(fresh["scenarios"]))
        for i, (a, b) in enumerate(zip(stored["scenarios"], fresh["scenarios"])):
            msg = f"scenario {i}: golden file is stale, rerun scripts/train_football_model.py"
            self.assertEqual(a["input"], b["input"], msg)
            self.assertEqual(a["expected"]["status"], b["expected"]["status"], msg)
            if a["expected"]["status"] == "ok":                  # tolerance: BLAS can differ in the last bits across machines
                np.testing.assert_allclose(a["expected"]["probs"], b["expected"]["probs"], rtol=1e-9, err_msg=msg)
                self.assertEqual([f["feature"] for f in a["expected"]["factors"]], [f["feature"] for f in b["expected"]["factors"]], msg)

    def test_artifact_records_how_it_was_evaluated(self):
        ev = self.model.a["evaluation"]
        self.assertGreaterEqual(ev["n_test"], 300)
        self.assertLess(ev["log_loss"], ev["poisson_baseline_log_loss"])
        self.assertTrue(ev["caveat"])
        self.assertNotIn("demo", self.model.a["training"]["data_source"].lower())

    @unittest.skipUnless(DATA_FILE.exists(), "local data file not present")
    def test_ratings_equal_a_fresh_replay_of_the_data(self):
        from app.features.football_ml import build_feature_table
        df = pd.read_csv(DATA_FILE)
        df["kickoff"] = pd.to_datetime(df["kickoff"], utc=True)
        df["season"] = df["season"].astype(str).str.zfill(4)
        _, elo, _ = build_feature_table(df[["id", "season", "kickoff", "home_id", "away_id", "home_goals", "away_goals"]], return_state=True)
        for k, v in self.model.a["elo"]["ratings"].items():
            self.assertAlmostEqual(elo[k], v, places=3)


class TeamNameTests(unittest.TestCase):
    def test_first_alias_is_the_data_source_name(self):
        for slug, names in ALIASES.items():
            self.assertEqual(team_slug(names[0]), slug)

    def test_no_alias_points_at_two_teams(self):
        alias_map()                                              # raises on a conflict

    def test_provider_spellings(self):
        for name, slug in [("Manchester City FC", "man-city"), ("Nottingham", "nott-m-forest"), ("Brighton Hove", "brighton"),
                           ("West Bromwich Albion FC", "west-brom"), ("Spurs", "tottenham")]:
            self.assertEqual(canonical(name), slug)
        self.assertIsNone(canonical("Real Madrid CF"))

    @unittest.skipUnless(MODEL_FILE.exists(), "model file not present")
    def test_every_rated_team_has_aliases(self):
        for slug in json.loads(MODEL_FILE.read_text())["elo"]["ratings"]:
            self.assertIn(slug, ALIASES)


if __name__ == "__main__":
    unittest.main()
