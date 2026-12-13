"""Refresh Premier League data from Football-Data.co.uk, re-import it and (optionally) re-run the backtest.

    python scripts/update_football_data.py                 # refresh, import, backtest
    python scripts/update_football_data.py --skip-backtest # refresh and import only

What it does
  1. Works out which season files exist (from --first-season to the current season, by today's date).
  2. Downloads missing files, and re-downloads the current and previous season (results arrive weekly and are
     occasionally corrected). Finished older seasons are static, so they are fetched only if missing or with --force.
  3. Checks every download BEFORE replacing anything: it must parse as the expected CSV and must not contain fewer
     usable matches than the copy you already have. A bad download never overwrites good data.
  4. Runs scripts/import_historical_data.py (validation, duplicate checks) and scripts/run_backtest.py.
Exit code is 0 only if everything succeeded, so a scheduler can tell when something went wrong.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from app.data.historical_loader import load_football_data_csv  # noqa: E402

BASE_URL = "https://www.football-data.co.uk/mmz4281"
USER_AGENT = "Matchiens-data-updater/1.0 (research use)"


def season_code(start_year: int) -> str:
    return f"{start_year % 100:02d}{(start_year + 1) % 100:02d}"


def season_codes(first: str, today: date) -> list[str]:
    """['1819', ..., '2627']. The season starts in July/August, so before July we are still in last year's season."""
    first_year = 2000 + int(first[:2])
    current_year = today.year if today.month >= 7 else today.year - 1
    return [season_code(y) for y in range(first_year, current_year + 1)]


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def usable_rows(path: Path, season: str) -> int:
    rows, _ = load_football_data_csv(path, season)
    return len(rows)


def fetch(url: str, timeout: int) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def refresh_season(code: str, raw_dir: Path, base_url: str, league: str, timeout: int) -> str:
    """Returns 'downloaded', 'unchanged', or 'kept_existing:<reason>'. Raises if there is no usable local copy at all."""
    dest = raw_dir / f"epl_{code}.csv"
    have = usable_rows(dest, code) if dest.exists() else None
    try:
        data = fetch(f"{base_url}/{code}/{league}.csv", timeout)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        if have is None:
            raise RuntimeError(f"{code}: download failed ({e}) and there is no local copy") from e
        return f"kept_existing:download failed ({e})"

    fd, tmp = tempfile.mkstemp(dir=raw_dir, suffix=".part")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        try:
            new = usable_rows(Path(tmp), code)       # raises if it is not the expected CSV (e.g. an HTML error page)
        except (ValueError, UnicodeDecodeError, KeyError) as e:
            if have is None:
                raise RuntimeError(f"{code}: downloaded file is not valid match data ({e})") from e
            return f"kept_existing:downloaded file invalid ({e})"
        if new == 0 and have is None:
            raise RuntimeError(f"{code}: downloaded file contains no finished matches")
        if have is not None and new < have:
            return f"kept_existing:new copy has fewer matches ({new} < {have})"
        if dest.exists() and dest.read_bytes() == data:
            return "unchanged"
        os.replace(tmp, dest)                         # atomic: readers never see a half-written file
        tmp = None
        return f"downloaded ({new} matches" + (f", +{new - have}" if have is not None and new > have else "") + ")"
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)


def update_raw_files(raw_dir: Path, first_season: str = "1819", today: date | None = None, force: bool = False,
                     base_url: str = BASE_URL, league: str = "E0", timeout: int = 30) -> dict[str, str]:
    raw_dir.mkdir(parents=True, exist_ok=True)
    codes = season_codes(first_season, today or date.today())
    refresh = set(codes[-2:])                         # current + previous season
    results = {}
    for code in codes:
        exists = (raw_dir / f"epl_{code}.csv").exists()
        if not (force or code in refresh or not exists):
            results[code] = "skipped (finished season already downloaded)"
        else:
            results[code] = refresh_season(code, raw_dir, base_url, league, timeout)
        log(f"{code}: {results[code]}")
    return results


def run_step(args: list[str]) -> None:
    log("running: " + " ".join(Path(a).name if os.sep in a else a for a in args))
    subprocess.run([sys.executable, *args], check=True, cwd=HERE.parent)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", default="data/raw")
    ap.add_argument("--processed", default="data/processed/football_matches.csv.gz")
    ap.add_argument("--first-season", default="1819", help="oldest season code to keep, e.g. 1819")
    ap.add_argument("--force", action="store_true", help="re-download every season")
    ap.add_argument("--skip-backtest", action="store_true")
    ap.add_argument("--base-url", default=BASE_URL)
    ap.add_argument("--timeout", type=int, default=30)
    a = ap.parse_args()

    raw, processed = Path(a.raw), Path(a.processed)
    before = None
    if processed.exists():
        import pandas as pd
        before = len(pd.read_csv(processed, usecols=["id"]))
    try:
        results = update_raw_files(raw, a.first_season, force=a.force, base_url=a.base_url, timeout=a.timeout)
        run_step([str(HERE / "import_historical_data.py"), "--raw", str(raw), "--out", str(processed)])
        import pandas as pd
        after = len(pd.read_csv(processed, usecols=["id"]))
        log(f"matches in dataset: {after}" + (f" ({after - before:+d} since last import)" if before is not None else ""))
        if not a.skip_backtest:
            run_step([str(HERE / "run_backtest.py"), "--data", str(processed)])
    except (RuntimeError, subprocess.CalledProcessError) as e:
        log(f"FAILED: {e}")
        return 1
    status = {"updated_at": datetime.now(timezone.utc).isoformat(), "matches": after, "files": results}
    (processed.parent / "last_update.json").write_text(json.dumps(status, indent=2))
    log("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
