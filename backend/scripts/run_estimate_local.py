"""Try the trust-score estimator on the latest local data, no AWS needed.

    python backend/scripts/run_estimate_local.py              # every ground in grounds.json
    python backend/scripts/run_estimate_local.py --check      # + quick hide-a-station check

Needs data/local/readings-*.json (run_local.py) and forecast-*.json
(run_forecast_local.py). Saves each ground's answer to data/local/windows-<id>.json.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "src" / "recommend"))
import estimator as E  # noqa: E402

LOCAL = ROOT / "data" / "local"


def newest(pattern: str):
    files = sorted(LOCAL.glob(pattern))
    if not files:
        sys.exit(f"No data/local/{pattern}: run the fetch scripts first.")
    return json.loads(files[-1].read_text(encoding="utf-8"))


def hide_a_station_check(readings: list[dict], now: datetime) -> None:
    """Hide each station, predict it from the others, compare 3 methods.

    One snapshot only (all stations report at the same hour), so this tests the
    distance part of the trust score. The real backtest runs over 2 weeks.
    """
    errors = {"nearest station": [], "plain average (25 km)": [], "trust-weighted (ours)": []}
    inside = 0
    for hidden in readings:
        if hidden.get("aqi") is None or not hidden.get("aqiValid", True):
            continue
        others = [r for r in readings if r is not hidden]
        est = E.estimate_point(hidden["lat"], hidden["lon"], others, now)
        if est["aqi"] is None:
            continue
        near = sorted(E.station_weights(hidden["lat"], hidden["lon"], others, now),
                      key=lambda s: s["distanceKm"])
        errors["nearest station"].append(abs(near[0]["aqi"] - hidden["aqi"]))
        errors["plain average (25 km)"].append(abs(statistics.mean(s["aqi"] for s in near) - hidden["aqi"]))
        errors["trust-weighted (ours)"].append(abs(est["aqi"] - hidden["aqi"]))
        inside += est["range"][0] <= hidden["aqi"] <= est["range"][1]

    n = len(errors["trust-weighted (ours)"])
    print(f"\nHide-a-station check ({n} stations, one snapshot):")
    print(f"  {'method':24} {'mean error':>10} {'median':>7}")
    for name, errs in errors.items():
        print(f"  {name:24} {statistics.mean(errs):>10.1f} {statistics.median(errs):>7.1f}")
    base = statistics.mean(errors["nearest station"])
    ours = statistics.mean(errors["trust-weighted (ours)"])
    print(f"  -> ours is {100 * (base - ours) / base:+.0f}% vs nearest station "
          f"(positive = more accurate)")
    print(f"  -> hidden value fell inside our +/- range {inside}/{n} times "
          f"(target ~80%: tells us if the range is honest)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="run the quick hide-a-station check")
    args = ap.parse_args()

    readings = newest("readings-*.json")
    forecasts = newest("forecast-*.json")
    grounds = json.loads((ROOT / "backend/src/fetch_forecast/grounds.json").read_text(encoding="utf-8"))
    station_fc = {f["locationId"].split("#", 1)[1]: f["hours"]
                  for f in forecasts if f["kind"] == "station"}
    ground_fc = {f["locationId"].split("#", 1)[1]: f["hours"]
                 for f in forecasts if f["kind"] == "ground"}
    now = datetime.now(timezone.utc).astimezone(E._ts(readings[0]["reportedAt"]).tzinfo)

    for g in grounds:
        out = E.recommend(g, readings, now, ground_hours=ground_fc.get(g["id"]), station_forecasts=station_fc)
        (LOCAL / f"windows-{g['id']}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
        n = out["now"]
        print(f"\n=== {g['name']} ===")
        print(f"Now (24-h average, official AQI): {n['aqi']} (range {n['range'][0]}-{n['range'][1]}, {n['confidence']} confidence) "
              f"-> {n['label'].upper()}")
        print(f"Model bias: real/model = {out['bias']['ratio']} from {out['bias']['stations']} stations")
        print("Stations trusted most:")
        for s in out["stationsUsed"][:5]:
            flags = f" [{', '.join(s['flags'])}]" if s["flags"] else ""
            print(f"  {s['name'][:34]:34} {s['distanceKm']:>5.1f} km {s['ageMin']:>4} min "
                  f"AQI {s['aqi']:>3}  weight {s['weight']:.2f}{flags}")
        print("Hour by hour (every 3rd hour, first = current hour):")
        for s in out["slots"][::3]:
            print(f"  {s['start'][5:16]}  AQI {s['aqi']:>3} ({s['range'][0]}-{s['range'][1]})  "
                  f"{s['label']:5} {s['confidence']}")
        if out["best"]:
            b = out["best"]
            print(f"Best window: {b['start'][5:16]} to {b['end'][11:16]}, AQI ~{b['aqi']} -> {b['label'].upper()}")
        print("Why:")
        for r in out["reasons"]:
            print(f"  - {r}")

    if args.check:
        hide_a_station_check(E.latest_per_station(readings), now)


if __name__ == "__main__":
    main()
