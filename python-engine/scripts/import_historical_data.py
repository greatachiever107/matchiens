"""Validate and consolidate Football-Data.co.uk season CSVs.

    python scripts/import_historical_data.py --raw data/raw --out data/processed/football_matches.csv.gz

Files are expected to be named like epl_2324.csv (season = the 4 digits). Nothing is invented or repaired:
rows that fail validation are reported and excluded, duplicates are dropped and counted.
"""
import argparse
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.data.historical_loader import load_football_data_csv  # noqa: E402
from app.data.validation import assert_trainable, validate_finished_matches  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="data/raw")
    ap.add_argument("--out", default="data/processed/football_matches.csv.gz")
    a = ap.parse_args()

    rows = []
    for path in sorted(Path(a.raw).glob("*.csv")):
        m = re.search(r"(\d{4})", path.stem)
        if not m:
            print(f"skip {path.name}: no season in file name")
            continue
        r, rep = load_football_data_csv(path, m.group(1))
        print(f"{path.name}: read {rep.rows_read}, usable {len(r)}, not yet played {rep.unplayed}, rejected {len(rep.rejected)}")
        for idx, msg in rep.rejected:
            print(f"   row {idx}: {msg}")
        rows += r

    report = validate_finished_matches(rows)
    print(f"\nvalidation: {len(report.valid)} valid, {len(report.errors)} errors, {len(report.duplicates)} duplicates")
    for i, msg in (report.errors + report.duplicates)[:20]:
        print(f"   row {i}: {msg}")
    assert_trainable(report.valid)        # hard guard: no demo data

    df = pd.DataFrame(report.valid)
    df["id"] = df["provider"] + "|" + df["provider_match_id"]
    stats = pd.json_normalize(df.pop("stats"))
    df = pd.concat([df.reset_index(drop=True), stats.reset_index(drop=True)], axis=1)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    print(f"\nwrote {len(df)} matches, {df.home_id.nunique()} teams, {df.kickoff.min().date()} to {df.kickoff.max().date()} -> {out}")


if __name__ == "__main__":
    main()
