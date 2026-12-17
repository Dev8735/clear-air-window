"""Run the station fetcher on your laptop, no AWS needed.

    python backend/scripts/run_local.py                  # all of India (needs your own key)
    python backend/scripts/run_local.py --city Delhi     # one city

The API key comes from the DATAGOV_API_KEY environment variable. Without it the
public data.gov.in sample key is used, which returns at most 10 rows per call,
so use --city with it. Output goes to data/local/ (ignored by git).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "src"))
from fetch_stations import cpcb  # noqa: E402

SAMPLE_KEY = "579b464db66ec23bdd000001cdd3946e44ce4aad7209ff7b23ac571b"  # public demo key


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", help="filter to one city, e.g. Delhi")
    args = ap.parse_args()

    key = os.environ.get("DATAGOV_API_KEY")
    page_size = 1000
    if not key:
        key, page_size = SAMPLE_KEY, 10
        print("DATAGOV_API_KEY not set: using the public sample key (10 rows per call).")
        if not args.city:
            sys.exit("With the sample key, pass --city (e.g. --city Delhi).")

    fetched_at = datetime.now(timezone.utc)
    rows = cpcb.fetch_all(key, filters={"city": args.city} if args.city else None,
                          page_size=page_size, max_pages=500)
    readings = cpcb.to_readings(rows, fetched_at)

    out_dir = ROOT / "data" / "local"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"readings-{fetched_at:%Y%m%d-%H%M}.json"
    out.write_text(json.dumps(readings, indent=1), encoding="utf-8")

    print(f"{len(rows)} rows -> {len(readings)} station readings -> {out}")
    print(f"{'station':42} {'AQI':>4} {'main':5} {'age':>6}")
    for r in sorted(readings, key=lambda r: -(r["aqi"] or 0))[:15]:
        flag = "" if r["aqiValid"] else "  (partial)"
        print(f"{r['name'][:42]:42} {r['aqi'] or '-':>4} {r['dominant'] or '-':5} "
              f"{r['ageMinutes']:>4}m{flag}")


if __name__ == "__main__":
    main()
