"""Run the Open-Meteo forecast fetcher on your laptop, no AWS needed.

    python backend/scripts/run_forecast_local.py

Locations: grounds.json + the stations in the newest data/local/readings-*.json
(run run_local.py --city Delhi first). It also prints how far the model is
from the real station readings right now: the gap our bias correction will fix.
"""
from __future__ import annotations

import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "src" / "fetch_forecast"))
import openmeteo  # noqa: E402

LOCAL = ROOT / "data" / "local"


def main() -> None:
    grounds = json.loads((ROOT / "backend/src/fetch_forecast/grounds.json").read_text(encoding="utf-8"))
    locations = [{"locationId": f"ground#{g['id']}", "kind": "ground", "name": g["name"],
                  "lat": g["lat"], "lon": g["lon"]} for g in grounds]

    readings_files = sorted(LOCAL.glob("readings-*.json"))
    readings = json.loads(readings_files[-1].read_text(encoding="utf-8")) if readings_files else []
    if not readings:
        print("No local station readings found: run run_local.py --city Delhi first (grounds only for now).")
    for r in readings:
        if r.get("lat") is not None:
            locations.append({"locationId": f"station#{r['stationId']}", "kind": "station",
                              "name": r["name"], "lat": r["lat"], "lon": r["lon"],
                              "_aqi": r.get("aqi"), "_reportedAt": r["reportedAt"]})

    forecasts = openmeteo.fetch_forecasts(locations)
    issued = datetime.now(timezone.utc)
    LOCAL.mkdir(parents=True, exist_ok=True)
    out = LOCAL / f"forecast-{issued:%Y%m%d-%H%M}.json"
    out.write_text(json.dumps(forecasts, indent=1), encoding="utf-8")
    print(f"{len(forecasts)} locations x {len(forecasts[0]['hours'])} hours -> {out}")

    # Model vs real, at each station's own reporting hour
    gaps = []
    for f in forecasts:
        if f["kind"] != "station" or f.get("_aqi") is None:
            continue
        hour = next((h for h in f["hours"] if h["t"] == f["_reportedAt"]), None)
        if hour and hour.get("aqiModel"):
            gaps.append((f["name"], f["_aqi"], hour["aqiModel"]))
    if gaps:
        ratios = [real / model for _, real, model in gaps]
        print(f"\nModel vs real station AQI at the same hour ({len(gaps)} stations):")
        for name, real, model in gaps[:8]:
            print(f"  {name[:38]:38} real {real:>4}  model {model:>6.0f}")
        print(f"  median real/model ratio: {statistics.median(ratios):.2f}  "
              f"(1.00 = model is right; >1 = model too low)")

    g = forecasts[0]
    print(f"\nNext hours at {g['name']} (model only, before bias correction):")
    now = datetime.now(timezone.utc)
    upcoming = [h for h in g["hours"] if datetime.fromisoformat(h["t"]) >= now][:12:2]
    for h in upcoming:
        print(f"  {h['t'][5:16]}  AQI~{h['aqiModel'] or 0:>4.0f}  wind {h['windKmh']:>4} km/h  "
              f"mixing height {h['blhM']:>5} m")


if __name__ == "__main__":
    main()
