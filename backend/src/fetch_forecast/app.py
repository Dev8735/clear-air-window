"""Lambda: hourly Open-Meteo forecast for every ground and every station in our cities.

Runs every hour (EventBridge schedule in template.yaml).
  - locations = grounds.json + stations from the Stations table in CITIES
  - one item per location per run -> DynamoDB Forecasts (locationId, issuedAt)
      hours = past 24 h + next 48 h: PM2.5, PM10, model AQI, wind, humidity, boundary layer...
  - raw merged result -> S3 raw/openmeteo/YYYY/MM/DD/HH.json
Station locations let us measure how wrong the model is against real readings
(for bias correction); ground locations are what the captain sees.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import boto3
from boto3.dynamodb.conditions import Attr

from fetch_forecast import openmeteo

log = logging.getLogger()
log.setLevel(logging.INFO)

FORECAST_TTL_DAYS = 30
GROUNDS_FILE = Path(__file__).resolve().parents[1] / "config" / "grounds.json"

_s3 = boto3.client("s3")
_ddb = boto3.resource("dynamodb")


def _ddb_safe(value):
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {k: _ddb_safe(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_ddb_safe(v) for v in value]
    return value


def load_grounds() -> list[dict]:
    grounds = json.loads(GROUNDS_FILE.read_text(encoding="utf-8"))
    return [{"locationId": f"ground#{g['id']}", "kind": "ground", "refId": g["id"],
             "name": g["name"], "city": g.get("city"), "lat": float(g["lat"]), "lon": float(g["lon"])}
            for g in grounds]


def load_stations(cities: list[str]) -> list[dict]:
    table = _ddb.Table(os.environ["STATIONS_TABLE"])
    scan = {"FilterExpression": Attr("city").is_in(cities)} if cities else {}
    items, start = [], None
    while True:
        page = table.scan(**scan, **({"ExclusiveStartKey": start} if start else {}))
        items.extend(page["Items"])
        start = page.get("LastEvaluatedKey")
        if not start:
            break
    return [{"locationId": f"station#{s['stationId']}", "kind": "station", "refId": s["stationId"],
             "name": s["name"], "city": s.get("city"), "lat": float(s["lat"]), "lon": float(s["lon"])}
            for s in items if s.get("lat") is not None and s.get("lon") is not None]


def handler(event, context):
    issued = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    cities = [c.strip() for c in os.environ.get("CITIES", "").split(",") if c.strip()]
    locations = load_grounds() + load_stations(cities)

    forecasts = openmeteo.fetch_forecasts(locations)

    raw_key = issued.strftime("raw/openmeteo/%Y/%m/%d/%H.json")
    _s3.put_object(Bucket=os.environ["RAW_BUCKET"], Key=raw_key,
                   Body=json.dumps(forecasts).encode("utf-8"), ContentType="application/json")

    issued_iso = issued.astimezone(openmeteo.IST).isoformat()
    expires = int((issued + timedelta(days=FORECAST_TTL_DAYS)).timestamp())
    table = _ddb.Table(os.environ["FORECASTS_TABLE"])
    with table.batch_writer(overwrite_by_pkeys=["locationId", "issuedAt"]) as batch:
        for f in forecasts:
            batch.put_item(Item=_ddb_safe({**f, "issuedAt": issued_iso, "expiresAt": expires}))

    summary = {"locations": len(locations),
               "grounds": sum(1 for l in locations if l["kind"] == "ground"),
               "stations": sum(1 for l in locations if l["kind"] == "station"),
               "issuedAt": issued_iso, "rawKey": raw_key}
    log.info(json.dumps(summary))
    return summary
