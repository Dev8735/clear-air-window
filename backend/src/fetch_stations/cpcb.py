"""Fetch and parse CPCB real-time air quality data from data.gov.in.

The data.gov.in resource returns one row per (station, pollutant). Its
min/avg/max values are CPCB AQI *sub-indices* (0-500 scale), not raw
concentrations, so a station's AQI is the highest available sub-index.
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

RESOURCE_ID = "3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69"
API_URL = f"https://api.data.gov.in/resource/{RESOURCE_ID}"
IST = timezone(timedelta(hours=5, minutes=30))

# CPCB pollutant ids -> short keys we store
POLLUTANTS = {
    "PM2.5": "pm25",
    "PM10": "pm10",
    "NO2": "no2",
    "SO2": "so2",
    "CO": "co",
    "OZONE": "o3",
    "NH3": "nh3",
}


class FetchError(RuntimeError):
    pass


def _get_json(url: str, timeout: int, retries: int) -> dict:
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "clear-air-window/0.1"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as err:
            last_err = err
            time.sleep(2 ** attempt)
    raise FetchError(f"data.gov.in request failed after {retries} tries: {last_err}")


def fetch_all(api_key: str, filters: dict[str, str] | None = None, page_size: int = 1000,
              timeout: int = 30, retries: int = 3, max_pages: int = 50) -> list[dict]:
    """Return every raw row of the resource, following offset paging."""
    rows: list[dict] = []
    offset = 0
    for _ in range(max_pages):
        params = {"api-key": api_key, "format": "json", "limit": page_size, "offset": offset}
        for field, value in (filters or {}).items():
            params[f"filters[{field}]"] = value
        data = _get_json(f"{API_URL}?{urllib.parse.urlencode(params)}", timeout, retries)
        if data.get("status") not in (None, "ok"):
            raise FetchError(f"data.gov.in error: {data.get('message') or data}")
        page = data.get("records") or []
        rows.extend(page)
        total = int(data.get("total") or 0)
        offset += len(page)
        if not page or offset >= total:
            break
    return rows


def station_id(name: str) -> str:
    """'Vivek Vihar, Delhi - DPCC' -> 'vivek-vihar-delhi-dpcc'"""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def parse_ist(text: str) -> datetime:
    """'17-12-2026 18:00:00' (IST) -> aware datetime."""
    return datetime.strptime(text.strip(), "%d-%m-%Y %H:%M:%S").replace(tzinfo=IST)


def _num(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None  # "NA", "", None


def compute_aqi(sub_indices: dict[str, float]) -> tuple[int | None, str | None, bool]:
    """AQI = max sub-index. CPCB only calls it valid with >= 3 pollutants incl. PM2.5 or PM10."""
    if not sub_indices:
        return None, None, False
    dominant = max(sub_indices, key=sub_indices.get)
    valid = len(sub_indices) >= 3 and ("pm25" in sub_indices or "pm10" in sub_indices)
    return round(sub_indices[dominant]), dominant, valid


def to_readings(rows: list[dict], fetched_at: datetime) -> list[dict]:
    """Group raw rows into one reading per (station, last_update)."""
    groups: dict[tuple[str, str], dict] = {}
    for row in rows:
        name = (row.get("station") or "").strip()
        updated = (row.get("last_update") or "").strip()
        if not name or not updated:
            continue
        try:
            reported = parse_ist(updated)
        except ValueError:
            continue
        key = (station_id(name), reported.isoformat())
        g = groups.setdefault(key, {
            "stationId": key[0],
            "reportedAt": key[1],
            "name": name,
            "city": row.get("city"),
            "state": row.get("state"),
            "lat": _num(row.get("latitude")),
            "lon": _num(row.get("longitude")),
            "subIndex": {},
            "subIndexMax": {},
        })
        pol = POLLUTANTS.get((row.get("pollutant_id") or "").strip().upper())
        avg = _num(row.get("avg_value", row.get("pollutant_avg")))
        if pol and avg is not None:
            g["subIndex"][pol] = avg
            mx = _num(row.get("max_value", row.get("pollutant_max")))
            if mx is not None:
                g["subIndexMax"][pol] = mx

    readings = []
    for g in groups.values():
        aqi, dominant, valid = compute_aqi(g["subIndex"])
        reported = datetime.fromisoformat(g["reportedAt"])
        g.update({
            "aqi": aqi,
            "dominant": dominant,
            "aqiValid": valid,
            "fetchedAt": fetched_at.astimezone(IST).isoformat(),
            "ageMinutes": max(0, round((fetched_at - reported).total_seconds() / 60)),
        })
        readings.append(g)
    readings.sort(key=lambda r: (r["stationId"], r["reportedAt"]))
    return readings
