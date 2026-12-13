"""Tests for the historical loader, leakage-safe features, metrics, calibration and the backtest.
All rows here are SYNTHETIC and exist only to exercise code paths; none is real sports data."""
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.data.historical_loader import load_football_data_csv, team_slug  # noqa: E402
from app.data.validation import validate_finished_matches  # noqa: E402
from app.features.football_ml import BASELINE_COLUMNS, ELO_FEATURES, WINDOW_FEATURES, build_feature_table  # noqa: E402
from app.predictions.calibration import apply_temperature, fit_temperature  # noqa: E402
from app.training.backtest import run_backtest  # noqa: E402
from app.training.evaluation import brier, ece, paired_bootstrap_diff, per_match_log_loss  # noqa: E402

UTC = timezone.utc
CSV = ("\ufeffDiv,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HS,AS,B365H,B365D,B365A\r\n"
       "E0,10/08/2018,15:00,Man United,Leicester,2,1,H,8,13,1.57,3.9,7.5\r\n"
       "E0,11/08/18,15:00,Bournemouth,Cardiff,2,0,H,,,2.0,3.4,4.0\r\n"
       "E0,12/08/2018,15:00,Arsenal,Chelsea,,,,,,2.0,3.4,4.0\r\n"          # not played yet
       "E0,12/08/2018,16:00,Spurs,Fulham,1,0,A,1,1,2.0,3.4,4.0\r\n"        # FTR disagrees with score
       "E0,notadate,15:00,Spurs,Fulham,1,0,H,1,1,2.0,3.4,4.0\r\n")


def synth_matches(n_seasons=7, teams=10, seed=0):
    rng = np.random.default_rng(seed)
    strength = rng.normal(0, 0.3, teams)
    rows, start, mid = [], datetime(2018, 8, 1, tzinfo=UTC), 0
    for s in range(n_seasons):
        day = 0
        for rnd in range(2 * (teams - 1)):
            for i in range(0, teams, 2):
                h, a = (i + rnd) % teams, (i + 1 + 2 * rnd) % teams
                if h == a:
                    continue
                hg = rng.poisson(np.exp(0.25 + strength[h] - strength[a] * 0.5))
                ag = rng.poisson(np.exp(0.0 + strength[a] - strength[h] * 0.5))
                rows.append({"id": f"m{mid}", "season": f"{18 + s}{19 + s}", "kickoff": pd.Timestamp(start + timedelta(days=365 * s + 7 * day)),
                             "home_id": f"t{h}", "away_id": f"t{a}", "home_goals": int(hg), "away_goals": int(ag)})
                mid += 1
            day += 1
    return pd.DataFrame(rows)


class LoaderTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "epl_1819.csv"
        self.path.write_bytes(CSV.encode("utf-8"))

    def test_parses_bom_crlf_two_date_formats_and_skips_bad_rows(self):
        rows, rep = load_football_data_csv(self.path, "1819")
        self.assertEqual(len(rows), 2)
        self.assertEqual(rep.unplayed, 1)
        self.assertEqual(len(rep.rejected), 2)               # FTR mismatch + unparseable date
        self.assertEqual(rows[1]["kickoff"], datetime(2018, 8, 11, tzinfo=UTC))
        self.assertEqual(rows[0]["home_id"], "man-united")

    def test_odds_columns_never_loaded(self):
        rows, _ = load_football_data_csv(self.path, "1819")
        flat = str(rows)
        for col in ("B365H", "B365D", "1.57", "odds"):
            self.assertNotIn(col, flat)

    def test_loaded_rows_pass_validation(self):
        rows, _ = load_football_data_csv(self.path, "1819")
        rep = validate_finished_matches(rows)
        self.assertEqual((len(rep.valid), len(rep.errors)), (2, 0))

    def test_slug(self):
        self.assertEqual(team_slug("Nott'm Forest"), "nott-m-forest")


class FeatureLeakageTests(unittest.TestCase):
    def setUp(self):
        self.m = synth_matches(n_seasons=2)
        self.feats = build_feature_table(self.m)

    def test_changing_any_future_result_never_changes_earlier_features(self):
        cutoff = self.m["kickoff"].sort_values().iloc[len(self.m) // 2]
        altered = self.m.copy()
        late = altered["kickoff"] >= cutoff
        altered.loc[late, "home_goals"] = 9
        altered.loc[late, "away_goals"] = 0
        a = build_feature_table(altered)
        cols = WINDOW_FEATURES + ELO_FEATURES + BASELINE_COLUMNS
        early = self.feats["kickoff"] < cutoff
        pd.testing.assert_frame_equal(self.feats.loc[early, cols].reset_index(drop=True), a.loc[a["kickoff"] < cutoff, cols].reset_index(drop=True))

    def test_same_day_matches_do_not_see_each_other(self):
        day = self.m.groupby("kickoff").size().idxmax()
        altered = self.m.copy()
        same = altered["kickoff"] == day
        altered.loc[same, "home_goals"] = 7
        a = build_feature_table(altered)
        cols = WINDOW_FEATURES + ELO_FEATURES
        pd.testing.assert_frame_equal(self.feats.loc[self.feats.kickoff == day, cols].reset_index(drop=True), a.loc[a.kickoff == day, cols].reset_index(drop=True))

    def test_early_matches_are_not_eligible_and_baseline_probs_valid(self):
        self.assertFalse(self.feats.iloc[0]["eligible"])
        ok = self.feats[self.feats.eligible]
        self.assertGreater(len(ok), 50)
        np.testing.assert_allclose(ok[["base_home", "base_draw", "base_away"]].sum(axis=1), 1.0, atol=1e-9)


class MetricTests(unittest.TestCase):
    def test_known_values(self):
        y = np.array([0, 1])
        self.assertAlmostEqual(per_match_log_loss(np.array([[1.0, 0.0], [0.0, 1.0]]), y).mean(), 0.0, places=6)
        self.assertAlmostEqual(per_match_log_loss(np.full((2, 2), 0.5), y).mean(), np.log(2), places=9)
        self.assertAlmostEqual(brier(np.full((2, 2), 0.5), y), 0.5, places=9)
        self.assertAlmostEqual(ece(np.array([[0.9, 0.1]] * 10), np.array([0] * 9 + [1])), 0.0, places=9)

    def test_bootstrap_detects_real_gap_but_not_noise(self):
        rng = np.random.default_rng(1)
        a = rng.normal(1.0, 0.3, 2000)
        self.assertTrue(paired_bootstrap_diff(a - 0.05, a)["significant"])
        self.assertFalse(paired_bootstrap_diff(a + rng.normal(0, 0.3, 2000), a)["significant"])

    def test_temperature_softens_overconfident_probabilities(self):
        rng = np.random.default_rng(2)
        y = rng.integers(0, 3, 3000)
        p = np.full((3000, 3), 0.02)
        p[np.arange(3000), y] = 0.96                         # looks sure...
        flip = rng.random(3000) < 0.5                        # ...but is wrong half the time
        y = np.where(flip, (y + 1) % 3, y)
        t = fit_temperature(p, y)
        self.assertGreater(t, 1.2)
        np.testing.assert_allclose(apply_temperature(p, t).sum(axis=1), 1.0, atol=1e-9)


class BacktestTests(unittest.TestCase):
    def test_walk_forward_runs_and_never_scores_a_season_it_trained_on(self):
        feats = build_feature_table(synth_matches(n_seasons=7, teams=10))
        rep = run_backtest(feats, "result", first_test_index=4)
        for f in rep["folds"]:
            self.assertLess(f["val_season"], f["test_season"])
        np.testing.assert_allclose(rep["_probs"]["logreg_window_elo"].sum(axis=1), 1.0, atol=1e-6)
        self.assertEqual(len(rep["_probs"]["poisson_baseline"]), rep["n_test"])
        self.assertIn("vs_poisson_log_loss", rep["candidates"]["logreg_window_elo"])


if __name__ == "__main__":
    unittest.main()
