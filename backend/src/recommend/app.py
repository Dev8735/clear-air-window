"""Lambda behind API Gateway (HTTP API): what the website calls.

    GET /grounds                          -> the grounds we cover
    GET /grounds/{groundId}/windows       -> estimate now, 24-h timeline, best window, reasons
    GET /stations?city=Delhi              -> station dots for the map
    GET /stations?lat=..&lon=..&radiusKm=25

Data comes from a "source": DynamoDB on AWS, local files when run by
scripts/serve_local.py. The routing and answers are the same for both.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from recommend import estimator as E

IST = timezone(timedelta(hours=5, minutes=30))
GROUNDS_FILE = Path(__file__).resolve().parents[1] / "config" / "grounds.json"
NEARBY_KM = 40.0        # stations loaded around a ground (25 km use + outlier neighbours)
CACHE_SECONDS = 300


def load_grounds() -> list[dict]:
    return json.loads(GROUNDS_FILE.read_text(encoding="utf-8"))


def plain(value):
    """DynamoDB Decimals -> int/float, recursively."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [plain(v) for v in value]
    return value


def station_to_reading(s: dict) -> dict:
    """Stations-table item -> the reading shape the estimator expects."""
    return {"stationId": s["stationId"], "name": s.get("name"), "city": s.get("city"),
            "lat": s.get("lat"), "lon": s.get("lon"), "aqi": s.get("lastAqi"),
            "aqiValid": s.get("lastAqiValid", True), "dominant": s.get("lastDominant"),
            "reportedAt": s["lastReportedAt"]}


class DynamoSource:
    """Reads what the two fetcher Lambdas wrote. Station list is cached for 5 minutes."""

    def __init__(self):
        import boto3
        ddb = boto3.resource("dynamodb")
        self._ddb = ddb
        self._stations = ddb.Table(os.environ["STATIONS_TABLE"])
        self._forecasts_name = os.environ["FORECASTS_TABLE"]
        self._forecasts = ddb.Table(self._forecasts_name)
        self._cache: tuple[float, list[dict]] | None = None

    def stations(self) -> list[dict]:
        if self._cache and time.time() - self._cache[0] < CACHE_SECONDS:
            return self._cache[1]
        items, start = [], None
        while True:
            page = self._stations.scan(**({"ExclusiveStartKey": start} if start else {}))
            items.extend(plain(page["Items"]))
            start = page.get("LastEvaluatedKey")
            if not start:
                break
        readings = [station_to_reading(s) for s in items if s.get("lastReportedAt")]
        self._cache = (time.time(), readings)
        return readings

    def ground_forecast(self, ground_id: str) -> tuple[str | None, list[dict] | None]:
        from boto3.dynamodb.conditions import Key
        page = self._forecasts.query(KeyConditionExpression=Key("locationId").eq(f"ground#{ground_id}"),
                                     ScanIndexForward=False, Limit=1)
        if not page["Items"]:
            return None, None
        item = plain(page["Items"][0])
        return item["issuedAt"], item["hours"]

    def station_forecasts(self, station_ids: list[str], issued_at: str) -> dict[str, list[dict]]:
        """All forecasts of one run share issuedAt, so fetch them by exact key in batches of 100."""
        out: dict[str, list[dict]] = {}
        keys = [{"locationId": f"station#{sid}", "issuedAt": issued_at} for sid in station_ids]
        for i in range(0, len(keys), 100):
            request = {self._forecasts_name: {"Keys": keys[i:i + 100],
                                              "ProjectionExpression": "locationId, #h",
                                              "ExpressionAttributeNames": {"#h": "hours"}}}
            for _ in range(5):  # retry unprocessed keys
                resp = self._ddb.batch_get_item(RequestItems=request)
                for item in resp["Responses"].get(self._forecasts_name, []):
                    item = plain(item)
                    out[item["locationId"].split("#", 1)[1]] = item["hours"]
                request = resp.get("UnprocessedKeys") or {}
                if not request:
                    break
        return out


# ---------- routing ----------

def _response(status: int, body, max_age: int = 300) -> dict:
    return {"statusCode": status,
            "headers": {"Content-Type": "application/json",
                        "Cache-Control": f"public, max-age={max_age}",
                        "Access-Control-Allow-Origin": "*"},
            "body": json.dumps(body)}


def _float(params: dict, key: str) -> float | None:
    try:
        return float(params[key]) if key in params else None
    except ValueError:
        return None


def stations_view(source, params: dict, now: datetime) -> list[dict]:
    readings = source.stations()
    city = (params.get("city") or "").strip().lower()
    lat, lon = _float(params, "lat"), _float(params, "lon")
    radius = _float(params, "radiusKm") or 25.0
    out = []
    for r in readings:
        if r.get("lat") is None:
            continue
        if city and (r.get("city") or "").lower() != city:
            continue
        dist = None
        if lat is not None and lon is not None:
            dist = E.haversine_km(lat, lon, r["lat"], r["lon"])
            if dist > radius:
                continue
        age = round((now - datetime.fromisoformat(r["reportedAt"])).total_seconds() / 60)
        out.append({"id": r["stationId"], "name": r["name"], "city": r.get("city"),
                    "lat": r["lat"], "lon": r["lon"], "aqi": r["aqi"], "aqiValid": r["aqiValid"],
                    "dominant": r.get("dominant"), "reportedAt": r["reportedAt"], "ageMin": max(0, age),
                    **({"distanceKm": round(dist, 2)} if dist is not None else {})})
    out.sort(key=lambda s: (s.get("distanceKm", 0), s["name"] or ""))
    return out


def windows_view(source, ground: dict, now: datetime) -> dict:
    nearby = [r for r in source.stations() if r.get("lat") is not None and
              E.haversine_km(ground["lat"], ground["lon"], r["lat"], r["lon"]) <= NEARBY_KM]
    issued, ground_hours = source.ground_forecast(ground["id"])
    station_fc = {}
    if issued:
        in_range = E.station_weights(ground["lat"], ground["lon"], nearby, now)
        station_fc = source.station_forecasts([s["id"] for s in in_range], issued)
    out = E.recommend(ground, nearby, now, ground_hours=ground_hours, station_forecasts=station_fc)
    out["forecastIssuedAt"] = issued
    return out


def route(event: dict, source, now: datetime | None = None) -> dict:
    now = now or datetime.now(IST)
    route_key = event.get("routeKey", "")
    params = event.get("queryStringParameters") or {}
    path = event.get("pathParameters") or {}
    try:
        if route_key == "GET /grounds":
            return _response(200, [{k: g[k] for k in ("id", "name", "city", "lat", "lon") if k in g}
                                   for g in load_grounds()], max_age=3600)
        if route_key == "GET /grounds/{groundId}/windows":
            ground = next((g for g in load_grounds() if g["id"] == path.get("groundId")), None)
            if not ground:
                return _response(404, {"error": f"unknown ground '{path.get('groundId')}'"}, max_age=60)
            return _response(200, windows_view(source, ground, now))
        if route_key == "GET /stations":
            return _response(200, stations_view(source, params, now))
        return _response(404, {"error": f"no route {route_key}"}, max_age=60)
    except Exception as err:  # never leak a stack trace to the browser
        print(f"ERROR {route_key}: {err!r}")
        return _response(500, {"error": "internal error"}, max_age=0)


_source = None


def handler(event, context):
    global _source
    if _source is None:
        _source = DynamoSource()
    return route(event, _source)
