"""Trust-score estimator: AQI at any point (a cricket ground) from nearby stations.

Every station reading gets a trust weight:
    weight = exp(-distance_km / D) * exp(-age_hours / T)  (x penalties for partial or odd readings)
    estimate = trust-weighted average of station AQIs

The ± range grows when stations disagree, are few, are far away, or are old.
The 24-h forecast is the Open-Meteo model corrected by how wrong it is today
at the trusted stations (bias ratio), fading slowly with lead time.

Pure Python, no AWS: the recommend Lambda, local scripts and the backtest all
call recommend() / estimate_point().
"""
from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class Params:
    distance_km: float = 5.0        # D: trust halves every ~3.5 km
    freshness_h: float = 2.0        # T: trust halves every ~1.4 h
    max_radius_km: float = 25.0
    max_age_h: float = 24.0
    partial_penalty: float = 0.5    # AQI from < 3 pollutants or no PM
    outlier_penalty: float = 0.2    # reading far from its neighbours
    outlier_abs: float = 100.0
    outlier_rel: float = 0.5
    neighbour_km: float = 10.0
    min_weight: float = 0.05        # below this, stations can't tell us much
    rel_err_base: float = 0.05      # uncertainty model (tuned by the backtest)
    rel_err_per_km: float = 0.02
    rel_err_per_h: float = 0.04
    rel_err_per_lead_h: float = 0.015
    z: float = 1.28                 # ±range covers ~80%
    bias_half_life_h: float = 24.0
    bias_clamp: float = 3.0
    practice_start_h: int = 6       # practice window search, local time
    practice_end_h: int = 18
    window_h: int = 2


# ---------- basics ----------

def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def label_for(aqi: float | None) -> str | None:
    if aqi is None:
        return None
    return "go" if aqi <= 100 else "light" if aqi <= 200 else "skip"


def confidence_for(half_width: float, aqi: float) -> str:
    rel = half_width / max(aqi, 1.0)
    return "high" if rel <= 0.15 else "medium" if rel <= 0.30 else "low"


def _ts(value: str | datetime) -> datetime:
    return value if isinstance(value, datetime) else datetime.fromisoformat(value)


def latest_per_station(readings: list[dict]) -> list[dict]:
    latest: dict[str, dict] = {}
    for r in readings:
        if r["stationId"] not in latest or r["reportedAt"] > latest[r["stationId"]]["reportedAt"]:
            latest[r["stationId"]] = r
    return list(latest.values())


# ---------- odd-reading check ----------

def flag_outliers(readings: list[dict], p: Params = Params()) -> set[str]:
    """A station far from the median of its neighbours (within neighbour_km) is suspicious."""
    flagged = set()
    usable = [r for r in readings if r.get("aqi") is not None and r.get("lat") is not None]
    for r in usable:
        near = [n["aqi"] for n in usable if n is not r and
                haversine_km(r["lat"], r["lon"], n["lat"], n["lon"]) <= p.neighbour_km]
        if len(near) < 3:
            continue
        med = statistics.median(near)
        if abs(r["aqi"] - med) > max(p.outlier_abs, p.outlier_rel * med):
            flagged.add(r["stationId"])
    return flagged


# ---------- now: estimate at a point ----------

def station_weights(lat: float, lon: float, readings: list[dict], now: datetime,
                    p: Params = Params(), outliers: set[str] = frozenset()) -> list[dict]:
    used = []
    for r in readings:
        if r.get("aqi") is None or r.get("lat") is None:
            continue
        d = haversine_km(lat, lon, r["lat"], r["lon"])
        age_h = max(0.0, (now - _ts(r["reportedAt"])).total_seconds() / 3600)
        if d > p.max_radius_km or age_h > p.max_age_h:
            continue
        w = math.exp(-d / p.distance_km) * math.exp(-age_h / p.freshness_h)
        flags = []
        if not r.get("aqiValid", True):
            w *= p.partial_penalty
            flags.append("partial")
        if r["stationId"] in outliers:
            w *= p.outlier_penalty
            flags.append("outlier")
        used.append({"id": r["stationId"], "name": r.get("name"), "lat": r["lat"], "lon": r["lon"],
                     "aqi": r["aqi"], "distanceKm": round(d, 2), "ageMin": round(age_h * 60),
                     "weight": round(w, 4), "flags": flags, "reportedAt": r["reportedAt"]})
    used.sort(key=lambda s: -s["weight"])
    return used


def estimate_point(lat: float, lon: float, readings: list[dict], now: datetime,
                   p: Params = Params(), outliers: set[str] | None = None) -> dict:
    """Trust-weighted AQI at (lat, lon) with an honest ± range. aqi is None if stations are too weak."""
    if outliers is None:
        outliers = flag_outliers(readings, p)
    used = station_weights(lat, lon, readings, now, p, outliers)
    total = sum(s["weight"] for s in used)
    if total < p.min_weight:
        return {"aqi": None, "range": None, "confidence": "low", "label": None,
                "totalWeight": round(total, 4), "stationsUsed": used}

    est = sum(s["weight"] * s["aqi"] for s in used) / total
    spread = math.sqrt(sum(s["weight"] * (s["aqi"] - est) ** 2 for s in used) / total)
    n_eff = total ** 2 / sum(s["weight"] ** 2 for s in used)
    d_eff = sum(s["weight"] * s["distanceKm"] for s in used) / total
    age_eff = sum(s["weight"] * s["ageMin"] / 60 for s in used) / total
    rel = p.rel_err_base + p.rel_err_per_km * d_eff + p.rel_err_per_h * age_eff
    half = p.z * math.sqrt(spread ** 2 / n_eff + (rel * est) ** 2)
    return {"aqi": round(est), "range": [max(0, round(est - half)), min(500, round(est + half))],
            "confidence": confidence_for(half, est), "label": label_for(est),
            "halfWidth": round(half, 1), "relErr": round(half / max(est, 1) / p.z, 4),
            "totalWeight": round(total, 4), "nEff": round(n_eff, 2),
            "stationsUsed": used}


# ---------- forecast: bias-corrected model ----------

def _hour_at(hours: list[dict], t: str | datetime) -> dict | None:
    target = _ts(t)
    return next((h for h in hours if _ts(h["t"]) == target), None)


def bias_ratio(used: list[dict], station_forecasts: dict[str, list[dict]],
               p: Params = Params()) -> tuple[float, float, int]:
    """How many times too low (>1) or too high (<1) the model is at the trusted stations.

    Compares each station's 24-h-average AQI with the model's 24-h average at the
    same hour. Returns (ratio, spread of log-ratios, stations used).
    """
    pairs = []
    lim = math.log(p.bias_clamp)
    for s in used:
        reported_hour = _ts(s["reportedAt"]).replace(minute=0, second=0, microsecond=0)
        hour = _hour_at(station_forecasts.get(s["id"], []), reported_hour)
        model = hour and (hour.get("aqiModel24h") or hour.get("aqiModel"))
        if model and model > 0 and s["aqi"] > 0:
            pairs.append((s["weight"], max(-lim, min(lim, math.log(s["aqi"] / model)))))
    total = sum(w for w, _ in pairs)
    if not pairs or total <= 0:
        return 1.0, 0.5, 0
    mean = sum(w * lr for w, lr in pairs) / total
    spread = math.sqrt(sum(w * (lr - mean) ** 2 for w, lr in pairs) / total)
    return math.exp(mean), spread, len(pairs)


def forecast_slots(ground_hours: list[dict], ratio: float, spread_log: float, rel_now: float,
                   now: datetime, p: Params = Params(), horizon_h: int = 24) -> list[dict]:
    slots = []
    for h in ground_hours:
        t = _ts(h["t"])
        lead = (t - now).total_seconds() / 3600
        if lead <= -1 or lead > horizon_h or h.get("aqiModel") is None:
            continue  # keep the current hour (lead in (-1, 0]) as the first slot
        lead = max(0.0, lead)
        factor = math.exp(math.log(ratio) * 0.5 ** (lead / p.bias_half_life_h))
        aqi = min(500.0, h["aqiModel"] * factor)
        rel = math.sqrt(rel_now ** 2 + (p.rel_err_per_lead_h * lead) ** 2 + spread_log ** 2)
        half = p.z * rel * aqi
        slots.append({"start": h["t"], "aqi": round(aqi),
                      "range": [max(0, round(aqi - half)), min(500, round(aqi + half))],
                      "confidence": confidence_for(half, aqi), "label": label_for(aqi),
                      "windKmh": h.get("windKmh"), "blhM": h.get("blhM")})
    return slots


def best_window(slots: list[dict], p: Params = Params()) -> dict | None:
    """Cleanest run of window_h consecutive hours inside practice hours (judged by its worst hour)."""
    best = None
    for i in range(len(slots) - p.window_h + 1):
        run = slots[i:i + p.window_h]
        start, last = _ts(run[0]["start"]), _ts(run[-1]["start"])
        if (last - start) != timedelta(hours=p.window_h - 1):
            continue  # gap in the data
        if not (p.practice_start_h <= start.hour and last.hour + 1 <= p.practice_end_h):
            continue
        worst = max(s["aqi"] for s in run)
        mean = sum(s["aqi"] for s in run) / len(run)
        if best is None or (worst, mean) < (best["_worst"], best["aqi"]):
            best = {"start": run[0]["start"],
                    "end": (last + timedelta(hours=1)).isoformat(),
                    "aqi": round(mean), "label": label_for(worst), "_worst": worst}
    if best:
        best.pop("_worst")
    return best


# ---------- plain-language reasons ----------

def build_reasons(now_est: dict, ratio: float, n_bias: int, slots: list[dict],
                  best: dict | None) -> list[str]:
    reasons = []
    used = now_est.get("stationsUsed", [])
    if used:
        top = used[0]
        reasons.append(f"Most trusted reading: {_short(top['name'])} "
                       f"({top['distanceKm']:.1f} km away, {_age(top['ageMin'])} old)")
    old = [s for s in used if s["ageMin"] >= 120 and s["distanceKm"] <= 10]
    if old:
        s = min(old, key=lambda s: s["distanceKm"])
        reasons.append(f"{_short(s['name'])} is close but its reading is {_age(s['ageMin'])} old, "
                       f"so it counts for little")
    odd = [s for s in used if "outlier" in s["flags"]]
    if odd:
        reasons.append(f"{_short(odd[0]['name'])} disagrees strongly with nearby stations, "
                       f"so we trust it less")
    if n_bias and (ratio >= 1.15 or ratio <= 0.87):
        side = "low" if ratio > 1 else "high"
        x = ratio if ratio > 1 else 1 / ratio
        reasons.append(f"The forecast model reads {x:.1f}x too {side} here today; "
                       f"we corrected it with live station data")
    with_blh = [s for s in slots if s.get("blhM") is not None]
    if best and with_blh:
        in_best = [s["blhM"] for s in with_blh if best["start"] <= s["start"] < best["end"]]
        low = min(with_blh, key=lambda s: s["blhM"])
        if in_best and max(in_best) >= 1.5 * low["blhM"]:
            reasons.append(f"The air mixes up to ~{max(in_best):.0f} m around {_clock(best['start'])}, "
                           f"so smog can spread out")
        if low["blhM"] <= 250:
            reasons.append(f"Around {_clock(low['start'])} the air only mixes up to ~{low['blhM']:.0f} m, "
                           f"trapping smog near the ground")
    return reasons[:5]


def _short(name: str | None) -> str:
    return (name or "A station").split(",")[0].strip()


def _age(minutes: int) -> str:
    return f"{minutes} min" if minutes < 90 else f"{minutes / 60:.0f} h"


def _clock(t: str) -> str:
    return _ts(t).strftime("%I %p").lstrip("0").lower()


# ---------- the full answer for one ground ----------

def recommend(ground: dict, readings: list[dict], now: datetime, p: Params = Params(),
              ground_hours: list[dict] | None = None,
              station_forecasts: dict[str, list[dict]] | None = None) -> dict:
    """Output matches data/mock_windows.json (the contract with the frontend)."""
    readings = latest_per_station(readings)
    outliers = flag_outliers(readings, p)
    now_est = estimate_point(ground["lat"], ground["lon"], readings, now, p, outliers)

    ratio, spread_log, n_bias = bias_ratio(now_est["stationsUsed"], station_forecasts or {}, p)
    slots, best = [], None
    if ground_hours:
        rel_now = now_est.get("relErr", 0.35)
        slots = forecast_slots(ground_hours, ratio, spread_log, rel_now, now, p)
        best = best_window(slots, p)
        if now_est["aqi"] is None:  # no useful station: fall back to the corrected model
            current = _hour_at(ground_hours, now.replace(minute=0, second=0, microsecond=0))
            if current and current.get("aqiModel"):
                aqi = current["aqiModel"] * ratio
                half = p.z * max(0.35, spread_log) * aqi
                now_est.update({"aqi": round(aqi), "range": [round(aqi - half), round(aqi + half)],
                                "confidence": "low", "label": label_for(aqi), "source": "model"})

    return {
        "ground": {k: ground[k] for k in ("id", "name", "lat", "lon") if k in ground},
        "generatedAt": now.isoformat(),
        # "now" is the official CPCB-style AQI (24-h average); slots are hour-by-hour,
        # and slots[0] is the current hour.
        "now": {**{k: now_est.get(k) for k in ("aqi", "range", "confidence", "label")},
                "basis": "24h-average"},
        "slots": slots,
        "best": best,
        "stationsUsed": [{k: s[k] for k in ("id", "name", "lat", "lon", "distanceKm", "ageMin",
                                            "weight", "aqi", "flags")}
                         for s in now_est["stationsUsed"][:8]],
        "bias": {"ratio": round(ratio, 2), "stations": n_bias},
        "reasons": build_reasons(now_est, ratio, n_bias, slots, best),
    }
