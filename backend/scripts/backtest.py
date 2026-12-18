"""Hide-a-station backtest: is the trust score really better, and is the ± range honest?

    python backend/scripts/backtest.py                    # readings saved in data/local
    python backend/scripts/backtest.py --raw s3-copy/     # + raw CPCB files copied from S3

To copy the S3 history after the AWS deploy (bucket name: RawDataBucketName output):
    aws s3 sync s3://<bucket>/raw/cpcb s3-copy

Writes docs/backtest/: report.md, results.json and chart.svg.

How it stays fair
  - The hidden station never helps predict itself, not even in the odd-reading check.
  - Each station reading is scored once, however many times it was fetched.
  - All methods are scored on exactly the same cases.
  - The tuned version never scores a station it was tuned on. With enough hours it is
    also tuned on earlier hours and scored on later ones only.
  - The margin of error resamples whole stations, because one station's hours look alike.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "src"))
from fetch_stations import cpcb  # noqa: E402
from recommend import estimator as E  # noqa: E402

LOCAL = ROOT / "data" / "local"
OUT = ROOT / "docs" / "backtest"
IST = timezone(timedelta(hours=5, minutes=30))
BASE = E.Params()
DISTANCES = (2.0, 3.0, 5.0, 8.0, 12.0, 20.0, 40.0)
FRESHNESS = (1.0, 2.0, 4.0, 8.0, 16.0, 1e9)     # 1e9 = ignore age
FOLDS = 5
TARGET = 0.80                # the ± range should hold the real value this often
MIN_HOURS_TIME_SPLIT = 6     # fewer distinct hours than this: split by station only
MIN_HOURS_SOLID = 24         # fewer than this: call the result early
SEED = 7
METHODS = {"nearest": "Nearest station", "average": "Plain average",
           "ours": "Ours, current settings", "tuned": "Ours, tuned"}


# ---------- data ----------

def make_snapshot(now: datetime, readings: list[dict]) -> dict:
    usable = [r for r in E.latest_per_station(readings)
              if r.get("aqi") is not None and r.get("lat") is not None and r.get("lon") is not None]
    return {"now": now.astimezone(IST), "readings": usable}


def load_local(folder: Path) -> list[dict]:
    snaps = []
    for f in sorted(folder.glob("readings-*.json")):
        now = datetime.strptime(f.stem, "readings-%Y%m%d-%H%M").replace(tzinfo=timezone.utc)
        snaps.append(make_snapshot(now, json.loads(f.read_text(encoding="utf-8"))))
    return snaps


def load_raw(folder: Path, cities: set[str]) -> list[dict]:
    """Raw API rows as the AWS Lambda stores them: .../YYYY/MM/DD/HHMM.json (UTC)."""
    snaps = []
    for f in sorted(folder.rglob("*.json")):
        m = re.search(r"(\d{4})/(\d{2})/(\d{2})/(\d{2})(\d{2})\.json$", f.as_posix())
        if not m:
            continue
        now = datetime(*map(int, m.groups()), tzinfo=timezone.utc)
        rows = [r for r in json.loads(f.read_text(encoding="utf-8")) if r.get("city") in cities]
        snaps.append(make_snapshot(now, cpcb.to_readings(rows, now)))
    return snaps


def load_forecasts(folder: Path) -> list[dict]:
    out = []
    for f in sorted(folder.glob("forecast-*.json")):
        issued = datetime.strptime(f.stem, "forecast-%Y%m%d-%H%M").replace(tzinfo=timezone.utc)
        hours = {x["locationId"].split("#", 1)[1]: x["hours"]
                 for x in json.loads(f.read_text(encoding="utf-8")) if x["kind"] == "station"}
        out.append({"issued": issued, "stations": hours})
    return out


def build_cases(snaps: list[dict]) -> list[dict]:
    """One case per (station, reported time). Re-fetches of the same reading are skipped."""
    seen, cases = set(), []
    for snap in sorted((s for s in snaps if s["readings"]), key=lambda s: s["now"]):
        for hidden in snap["readings"]:
            key = (hidden["stationId"], hidden["reportedAt"])
            if key in seen or not hidden.get("aqiValid", True):
                continue
            if (snap["now"] - E._ts(hidden["reportedAt"])).total_seconds() > 3 * 3600:
                continue  # an old reading is no truth for "now"
            seen.add(key)
            others = [r for r in snap["readings"] if r["stationId"] != hidden["stationId"]]
            cases.append({"station": hidden["stationId"], "hour": hidden["reportedAt"],
                          "lat": hidden["lat"], "lon": hidden["lon"], "truth": hidden["aqi"],
                          "now": snap["now"], "others": others, "outliers": E.flag_outliers(others)})
    return cases


# ---------- methods ----------

def estimate(case: dict, p: E.Params, others: list[dict] | None = None) -> dict:
    return E.estimate_point(case["lat"], case["lon"], others or case["others"], case["now"], p, case["outliers"])


def simple_predictions(case: dict) -> tuple[float, float] | None:
    """What a normal app does (nearest station), and the plain average of everything in range."""
    used = E.station_weights(case["lat"], case["lon"], case["others"], case["now"])
    if not used:
        return None
    return min(used, key=lambda s: s["distanceKm"])["aqi"], statistics.mean(s["aqi"] for s in used)


def fold_of(stations: list[str], folds: int = FOLDS) -> dict[str, int]:
    order = sorted(stations)
    random.Random(SEED).shuffle(order)
    return {s: i % folds for i, s in enumerate(order)}


def range_multiplier(misses: list[tuple[float, float]], target: float = TARGET) -> float | None:
    """How much to stretch (>1) or shrink (<1) the ± range to hold `target` of the values."""
    ratios = sorted(err / half for err, half in misses if half > 0)
    if not ratios:
        return None
    return ratios[min(len(ratios) - 1, math.ceil(target * (len(ratios) + 1)) - 1)]


def run_now_test(cases: list[dict]) -> dict | None:
    """Score every method on the same cases."""
    rows = []
    for c in cases:
        simple, ours = simple_predictions(c), estimate(c, BASE)
        if simple is None or ours["aqi"] is None:
            continue
        by_d = {}
        for d in DISTANCES:
            e = estimate(c, replace(BASE, distance_km=d, min_weight=0.0))
            by_d[d] = (abs(e["aqi"] - c["truth"]), e["halfWidth"])
        rows.append({"station": c["station"], "hour": c["hour"], "nearest": abs(simple[0] - c["truth"]),
                     "average": abs(simple[1] - c["truth"]), "ours": abs(ours["aqi"] - c["truth"]),
                     "half": ours["halfWidth"], "confidence": ours["confidence"],
                     "inside": ours["range"][0] <= c["truth"] <= ours["range"][1], "by_d": by_d})
    if len({r["station"] for r in rows}) < FOLDS * 2:
        return None

    hours = sorted({r["hour"] for r in rows})
    time_split = len(hours) >= MIN_HOURS_TIME_SPLIT
    cut = hours[int(len(hours) * 0.6)] if time_split else None
    folds = fold_of(list({r["station"] for r in rows}))
    scored, picks = [], []
    for k in range(FOLDS):
        train = [r for r in rows if folds[r["station"]] != k and (cut is None or r["hour"] < cut)]
        test = [r for r in rows if folds[r["station"]] == k and (cut is None or r["hour"] >= cut)]
        if not train or not test:
            continue
        d = min(DISTANCES, key=lambda d: statistics.mean(r["by_d"][d][0] for r in train))
        stretch = range_multiplier([r["by_d"][d] for r in train])
        picks.append(d)
        for r in test:
            err, half = r["by_d"][d]
            scored.append({**r, "tuned": err, "tunedInside": err <= half * stretch})
    if not scored:
        return None

    return {
        "cases": len(scored), "stations": len({r["station"] for r in scored}), "hours": len(hours),
        "scoredHours": len({r["hour"] for r in scored}), "timeSplit": time_split,
        "firstHour": hours[0], "lastHour": hours[-1],
        "meanError": {m: round(statistics.mean(r[m] for r in scored), 1) for m in METHODS},
        "medianError": {m: round(statistics.median(r[m] for r in scored), 1) for m in METHODS},
        "gain": {f"{m}_vs_{b}": gain(scored, m, b)
                 for m in ("ours", "tuned") for b in ("nearest", "average")},
        "errorByDistanceKm": {str(d): round(statistics.mean(r["by_d"][d][0] for r in rows), 1) for d in DISTANCES},
        "tunedDistanceKm": picks,
        "coverage": {"target": TARGET, "current": round(statistics.mean(r["inside"] for r in scored), 3),
                     "tuned": round(statistics.mean(r["tunedInside"] for r in scored), 3),
                     "currentMultiplier": round(range_multiplier([(r["ours"], r["half"]) for r in rows]), 2)},
        "confidence": dict(Counter(r["confidence"] for r in scored)),
    }


def gain(rows: list[dict], method: str, base: str, draws: int = 2000) -> dict:
    """% less error than `base`, with a 95% interval from resampling whole stations."""
    sums = defaultdict(lambda: [0.0, 0.0])
    for r in rows:
        sums[r["station"]][0] += r[method]
        sums[r["station"]][1] += r[base]
    pairs, rng = list(sums.values()), random.Random(SEED)

    def pct(sample):
        total = sum(b for _, b in sample)
        return 100 * (1 - sum(a for a, _ in sample) / total) if total else 0.0

    boots = sorted(pct(rng.choices(pairs, k=len(pairs))) for _ in range(draws))
    low, high = boots[int(draws * 0.025)], boots[int(draws * 0.975)]
    return {"pct": round(pct(pairs), 1), "low": round(low, 1), "high": round(high, 1),
            "clear": low > 0 or high < 0}


def run_stale_test(cases: list[dict]) -> dict | None:
    """Does counting old readings less help?

    CPCB stations mostly report at the same hour, so age rarely differs by itself. We
    imitate outages: half the other stations are put back to their own real reading from
    2 to 8 hours earlier. The values are real; only the outage is made up.
    """
    history: dict[str, dict[datetime, dict]] = defaultdict(dict)
    for c in cases:
        for r in c["others"]:
            history[r["stationId"]][E._ts(r["reportedAt"])] = r
    errors, used = {t: [] for t in FRESHNESS}, 0
    for c in cases:
        rng = random.Random(f"{SEED}|{c['station']}|{c['hour']}")
        others, swapped = [], 0
        for r in c["others"]:
            old = [v for t, v in history[r["stationId"]].items()
                   if 2 <= (E._ts(c["hour"]) - t).total_seconds() / 3600 <= 8]
            if old and rng.random() < 0.5:
                r, swapped = rng.choice(sorted(old, key=lambda v: v["reportedAt"])), swapped + 1
            others.append(r)
        if swapped < 5:
            continue
        case = {**c, "outliers": E.flag_outliers(others)}
        ests = {t: estimate(case, replace(BASE, freshness_h=t, min_weight=0.0), others) for t in FRESHNESS}
        if any(e["aqi"] is None for e in ests.values()):
            continue
        used += 1
        for t, e in ests.items():
            errors[t].append(abs(e["aqi"] - c["truth"]))
    if used < 100:
        return None
    return {"cases": used, "errorByFreshnessH": {("ignore age" if t > 1e6 else str(t)): round(statistics.mean(v), 1)
                                                 for t, v in errors.items()}}


def run_forecast_test(cases: list[dict], forecasts: list[dict]) -> dict | None:
    """Check the bias-corrected forecast and its range at hidden stations.

    Stations publish 24-h averages, so we compare them with the model's 24-h average. This
    tests the correction and its range, but NOT the hour-by-hour ups and downs.
    """
    truth = {(c["station"], E._ts(c["hour"])): c["truth"] for c in cases}
    groups = defaultdict(list)
    for c in cases:
        near = [f for f in forecasts if abs((f["issued"] - c["now"]).total_seconds()) <= 5400]
        if not near:
            continue
        fc = min(near, key=lambda f: abs((f["issued"] - c["now"]).total_seconds()))["stations"]
        est = estimate(c, BASE)
        if est["aqi"] is None or c["station"] not in fc:
            continue
        ratio, spread, n = E.bias_ratio(est["stationsUsed"], {k: v for k, v in fc.items() if k != c["station"]})
        if not n:
            continue
        issued = E._ts(c["hour"])
        hours = [{"t": h["t"], "aqiModel": h["aqiModel24h"]} for h in fc[c["station"]] if h.get("aqiModel24h")]
        raw = {E._ts(h["t"]): h["aqiModel"] for h in hours}
        for s in E.forecast_slots(hours, ratio, spread, est["relErr"], issued):
            t = E._ts(s["start"])
            real = truth.get((c["station"], t))
            if real is None:
                continue
            lead = (t - issued).total_seconds() / 3600
            group = "same hour" if lead < 1 else "1 to 6 h ahead" if lead <= 6 else "7 to 24 h ahead"
            groups[group].append({"err": abs(s["aqi"] - real), "rawErr": abs(raw[t] - real),
                                  "half": (s["range"][1] - s["range"][0]) / 2, "confidence": s["confidence"],
                                  "inside": s["range"][0] <= real <= s["range"][1]})
    if not groups:
        return None
    return {g: {"cases": len(v), "error": round(statistics.mean(x["err"] for x in v), 1),
                "uncorrectedError": round(statistics.mean(x["rawErr"] for x in v), 1),
                "coverage": round(statistics.mean(x["inside"] for x in v), 3),
                "rangeMultiplier": round(range_multiplier([(x["err"], x["half"]) for x in v]), 2),
                "confidence": dict(Counter(x["confidence"] for x in v))}
            for g in ("same hour", "1 to 6 h ahead", "7 to 24 h ahead") if (v := groups.get(g))}


# ---------- output ----------

def verdict(g: dict, base: str) -> str:
    if not g["clear"]:
        return f"no clear difference from {base} ({g['pct']:+.0f}%, plausible {g['low']:+.0f}% to {g['high']:+.0f}%)"
    word = "less" if g["pct"] > 0 else "more"
    return f"{abs(g['pct']):.0f}% {word} error than {base} (plausible {g['low']:+.0f}% to {g['high']:+.0f}%)"


def report(res: dict) -> str:
    now = res["now"]
    out = ["# Hide-a-station backtest", "",
           f"Generated {res['generatedAt']}. {now['cases']} predictions, {now['stations']} stations, "
           f"{now['hours']} different hours ({now['firstHour'][:16]} to {now['lastHour'][:16]}).", ""]
    if now["hours"] < MIN_HOURS_SOLID:
        out += [f"> **Early result.** Only {now['hours']} hours of data. Hours next to each other look alike, "
                "so do not quote these numbers as final.", ""]
    out += ["We hide one station, predict it from the others, and compare with its real AQI. Lower error is better.", "",
            "| Method | Average error (AQI) | Median error |", "|---|---|---|"]
    out += [f"| {name} | {now['meanError'][m]} | {now['medianError'][m]} |" for m, name in METHODS.items()]
    g = now["gain"]
    out += ["", "## What it says", "",
            f"- Ours, current settings: {verdict(g['ours_vs_nearest'], 'the nearest station')}; "
            f"{verdict(g['ours_vs_average'], 'a plain average')}.",
            f"- Ours, tuned: {verdict(g['tuned_vs_nearest'], 'the nearest station')}; "
            f"{verdict(g['tuned_vs_average'], 'a plain average')}.",
            f"- The ± range held the real value {now['coverage']['current']:.0%} of the time (target {TARGET:.0%}). "
            f"To hit the target, multiply its width by {now['coverage']['currentMultiplier']}.",
            "- Tuned distance setting per fold: " + ", ".join(f"{d:g} km" for d in now["tunedDistanceKm"])
            + f" (now {BASE.distance_km:g} km).", "",
            "| Distance setting (km) | " + " | ".join(f"{float(d):g}" for d in now["errorByDistanceKm"]) + " |",
            "|---" * (len(DISTANCES) + 1) + "|",
            "| Average error | " + " | ".join(str(v) for v in now["errorByDistanceKm"].values()) + " |", "",
            "## Does reading age matter?", ""]
    if res["stale"]:
        s = res["stale"]["errorByFreshnessH"]
        out += [f"{res['stale']['cases']} predictions with imitated outages: half the stations were put back to their own "
                "real reading from 2 to 8 hours earlier.", "",
                "| Freshness setting (h) | " + " | ".join(s) + " |", "|---" * (len(s) + 1) + "|",
                "| Average error | " + " | ".join(str(v) for v in s.values()) + " |", ""]
    else:
        out += ["Not enough hours collected yet to test this.", ""]
    out += ["## Forecast correction and range", ""]
    if res["forecast"]:
        out += ["Checked on 24-hour averages, because that is what stations publish. It does not test the hour-by-hour swings.", "",
                "| Looking ahead | Cases | Error, corrected | Error, raw model | Range held the value | Range width needed | Confidence labels |",
                "|---|---|---|---|---|---|---|"]
        out += [f"| {k} | {v['cases']} | {v['error']} | {v['uncorrectedError']} | {v['coverage']:.0%} | x{v['rangeMultiplier']} | "
                + ", ".join(f"{n} {c}" for c, n in v["confidence"].items()) + " |" for k, v in res["forecast"].items()]
        out += [""]
    else:
        out += ["Not enough matching forecasts yet.", ""]
    how = ("on earlier hours, then scored on later hours at stations it had not seen" if now["timeSplit"]
           else "on some stations, then scored on others (too few hours to also split by time)")
    out += ["## How to read this", "",
            f"- The tuned version picked its settings {how}.",
            "- \"Plausible\" is a 95% interval from resampling stations.",
            "- The data covers one city over a short winter period.",
            "- Re-run: `python backend/scripts/backtest.py`", ""]
    return "\n".join(out)


def chart(now: dict) -> str:
    """Bars from zero, one scale, our current method emphasised."""
    w, left, top, row = 960, 250, 128, 62
    scale = (w - left - 110) / max(now["meanError"].values())
    font = 'font-family="Barlow, Segoe UI, Arial, sans-serif"'
    tag = f"{now['hours']} hours, {now['stations']} stations in Delhi, {now['cases']} predictions"
    if now["hours"] < MIN_HOURS_SOLID:
        tag = "Early result: " + tag
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {top + row * 4 + 46}" role="img" '
             f'aria-label="Average error by method: ' +
             "; ".join(f"{n} {now['meanError'][m]}" for m, n in METHODS.items()) + '">',
             f'<rect width="100%" height="100%" fill="#f3f5f4"/><g {font} fill="#15211d">',
             '<text x="32" y="52" font-size="30" font-weight="600">How far off is each method?</text>',
             '<text x="32" y="84" font-size="18" fill="#4a5853">Average error in AQI points when a station is hidden. Shorter is better.</text>']
    for i, (m, name) in enumerate(METHODS.items()):
        y, v = top + i * row, now["meanError"][m]
        ours = m == "ours"
        parts += [f'<text x="{left - 16}" y="{y + 25}" font-size="18" text-anchor="end" font-weight="{600 if ours else 400}">{name}</text>',
                  f'<rect x="{left}" y="{y}" width="{v * scale:.1f}" height="36" rx="4" fill="{"#007a5e" if ours else "#8b9792"}"/>',
                  f'<text x="{left + v * scale + 12:.1f}" y="{y + 26}" font-size="22" font-weight="600">{v:.1f}</text>']
    parts += [f'<text x="32" y="{top + row * 4 + 20}" font-size="16" fill="#4a5853">{tag}</text>', "</g></svg>"]
    return "\n".join(parts) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, help="folder with raw CPCB files copied from S3")
    ap.add_argument("--city", default="Delhi", help="comma-separated cities to keep from --raw")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()

    snaps = load_local(LOCAL)
    if args.raw:
        snaps += load_raw(args.raw, {c.strip() for c in args.city.split(",")})
    cases = build_cases(snaps)
    now = run_now_test(cases)
    if now is None:
        sys.exit("Not enough station readings yet. Collect some with run_local.py first.")
    res = {"generatedAt": datetime.now(IST).strftime("%d %b %Y, %H:%M IST"), "now": now,
           "stale": run_stale_test(cases), "forecast": run_forecast_test(cases, load_forecasts(LOCAL))}

    args.out.mkdir(parents=True, exist_ok=True)
    text = report(res)
    (args.out / "report.md").write_text(text, encoding="utf-8", newline="\n")
    (args.out / "results.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")
    (args.out / "chart.svg").write_text(chart(now), encoding="utf-8", newline="\n")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(text)
    print(f"Saved report.md, results.json and chart.svg in {args.out}")


if __name__ == "__main__":
    main()
