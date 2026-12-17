"""Fetch hourly air-quality + weather forecasts from Open-Meteo (free, no key).

For each location we keep the past 24 h (for comparing with real station
readings) and the next 48 h. Open-Meteo gives raw concentrations (µg/m³), so
we convert PM2.5/PM10 into Indian NAQI sub-indices, the same scale CPCB uses.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
WX_URL = "https://api.open-meteo.com/v1/forecast"
IST = timezone(timedelta(hours=5, minutes=30))

AQ_VARS = {"pm2_5": "pm25", "pm10": "pm10", "nitrogen_dioxide": "no2", "ozone": "o3"}
WX_VARS = {
    "temperature_2m": "tempC",
    "relative_humidity_2m": "rh",
    "wind_speed_10m": "windKmh",
    "wind_direction_10m": "windDir",
    "boundary_layer_height": "blhM",   # low = smog trapped near the ground
    "precipitation": "rainMm",
}
CHUNK = 50  # locations per request

# Indian NAQI breakpoints: (conc_lo, conc_hi, index_lo, index_hi)
NAQI_BREAKPOINTS = {
    "pm25": [(0, 30, 0, 50), (30, 60, 50, 100), (60, 90, 100, 200),
             (90, 120, 200, 300), (120, 250, 300, 400), (250, 500, 400, 500)],
    "pm10": [(0, 50, 0, 50), (50, 100, 50, 100), (100, 250, 100, 200),
             (250, 350, 200, 300), (350, 430, 300, 400), (430, 600, 400, 500)],
}


class FetchError(RuntimeError):
    pass


def sub_index(pollutant: str, conc: float | None) -> float | None:
    """Concentration (µg/m³) -> NAQI sub-index (0-500), linear within each band."""
    if conc is None or conc < 0:
        return None
    for c_lo, c_hi, i_lo, i_hi in NAQI_BREAKPOINTS[pollutant]:
        if conc <= c_hi:
            return round(i_lo + (conc - c_lo) * (i_hi - i_lo) / (c_hi - c_lo), 1)
    return 500.0


def model_aqi(pm25: float | None, pm10: float | None) -> float | None:
    values = [v for v in (sub_index("pm25", pm25), sub_index("pm10", pm10)) if v is not None]
    return max(values) if values else None


def _get_json(url: str, timeout: int = 30, retries: int = 3):
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "clear-air-window/0.1"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            if err.code < 500 and err.code != 429:
                raise FetchError(f"Open-Meteo {err.code}: {err.read()[:300]!r}") from err
            last_err = err
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as err:
            last_err = err
        time.sleep(2 ** attempt)
    raise FetchError(f"Open-Meteo request failed after {retries} tries: {last_err}")


def _call(base: str, variables: list[str], locs: list[dict], past_days: int, forecast_days: int) -> list[dict]:
    params = {
        "latitude": ",".join(f"{l['lat']:.4f}" for l in locs),
        "longitude": ",".join(f"{l['lon']:.4f}" for l in locs),
        "hourly": ",".join(variables),
        "timezone": "Asia/Kolkata",
        "past_days": past_days,
        "forecast_days": forecast_days,
    }
    data = _get_json(f"{base}?{urllib.parse.urlencode(params)}")
    data = data if isinstance(data, list) else [data]  # one location -> single object
    if len(data) != len(locs):
        raise FetchError(f"asked for {len(locs)} locations, got {len(data)}")
    return data


def _local_iso(t: str) -> str:
    """'2026-12-17T18:00' (IST) -> '2026-12-17T18:00:00+05:30'"""
    return datetime.fromisoformat(t).replace(tzinfo=IST).isoformat()


def merge_hours(aq: dict, wx: dict) -> list[dict]:
    """Join the air-quality and weather responses for one location hour by hour."""
    hours: dict[str, dict] = {}
    for src, names in ((aq, AQ_VARS), (wx, WX_VARS)):
        h = src.get("hourly") or {}
        for i, t in enumerate(h.get("time") or []):
            row = hours.setdefault(t, {"t": _local_iso(t)})
            for api_name, key in names.items():
                values = h.get(api_name) or []
                row[key] = values[i] if i < len(values) else None
    out = []
    for t in sorted(hours):
        row = hours[t]
        row["aqiModel"] = model_aqi(row.get("pm25"), row.get("pm10"))
        out.append(row)
    add_24h_average(out)
    return out


def _mean(values: list, min_count: int) -> float | None:
    vals = [v for v in values if v is not None]
    return sum(vals) / len(vals) if len(vals) >= min_count else None


def add_24h_average(hours: list[dict], min_count: int = 18) -> None:
    """aqiModel24h = AQI of the trailing 24-h mean PM, matching how CPCB reports stations.

    Station values are 24-h averages while aqiModel is hourly; compare like with like.
    Needs >= min_count of the 24 hours present, else None (the first hours of the series).
    """
    for i, row in enumerate(hours):
        window = hours[max(0, i - 23): i + 1]
        if len(window) < min_count:
            row["aqiModel24h"] = None
            continue
        row["aqiModel24h"] = model_aqi(_mean([h.get("pm25") for h in window], min_count),
                                       _mean([h.get("pm10") for h in window], min_count))


def fetch_forecasts(locations: list[dict], past_days: int = 1, forecast_days: int = 2) -> list[dict]:
    """locations: [{locationId, kind, name, lat, lon}] -> same dicts plus 'hours' and model grid point."""
    results = []
    for start in range(0, len(locations), CHUNK):
        chunk = locations[start:start + CHUNK]
        aq_list = _call(AQ_URL, list(AQ_VARS), chunk, past_days, forecast_days)
        wx_list = _call(WX_URL, list(WX_VARS), chunk, past_days, forecast_days)
        for loc, aq, wx in zip(chunk, aq_list, wx_list):
            results.append({**loc,
                            "modelLat": aq.get("latitude"), "modelLon": aq.get("longitude"),
                            "hours": merge_hours(aq, wx)})
    return results
