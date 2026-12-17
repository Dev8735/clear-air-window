"""Lambda: fetch every CPCB station reading and store it.

Runs every 15 minutes (EventBridge schedule in template.yaml).
  - raw API response -> S3  raw/cpcb/YYYY/MM/DD/HHMM.json  (kept for the backtest)
  - one item per station reading -> DynamoDB Readings (stationId, reportedAt)
  - station location + latest AQI -> DynamoDB Stations (stationId)
Re-fetching an unchanged reading overwrites the same item, so it never duplicates.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import boto3

from fetch_stations import cpcb

log = logging.getLogger()
log.setLevel(logging.INFO)

READINGS_TTL_DAYS = 60

_ssm = boto3.client("ssm")
_s3 = boto3.client("s3")
_ddb = boto3.resource("dynamodb")
_api_key: str | None = None


def _get_api_key() -> str:
    global _api_key
    if _api_key is None:
        _api_key = os.environ.get("DATAGOV_API_KEY") or _ssm.get_parameter(
            Name=os.environ["API_KEY_PARAM"], WithDecryption=True)["Parameter"]["Value"]
    return _api_key


def _ddb_safe(value):
    """DynamoDB needs Decimal instead of float and rejects None inside maps."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {k: _ddb_safe(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_ddb_safe(v) for v in value]
    return value


def handler(event, context):
    fetched_at = datetime.now(timezone.utc)
    rows = cpcb.fetch_all(_get_api_key())
    readings = cpcb.to_readings(rows, fetched_at)

    raw_key = fetched_at.strftime("raw/cpcb/%Y/%m/%d/%H%M.json")
    _s3.put_object(Bucket=os.environ["RAW_BUCKET"], Key=raw_key,
                   Body=json.dumps(rows).encode("utf-8"), ContentType="application/json")

    expires = int((fetched_at + timedelta(days=READINGS_TTL_DAYS)).timestamp())
    readings_table = _ddb.Table(os.environ["READINGS_TABLE"])
    stations_table = _ddb.Table(os.environ["STATIONS_TABLE"])

    latest: dict[str, dict] = {}
    with readings_table.batch_writer(overwrite_by_pkeys=["stationId", "reportedAt"]) as batch:
        for r in readings:
            batch.put_item(Item=_ddb_safe({**r, "expiresAt": expires}))
            if r["stationId"] not in latest or r["reportedAt"] > latest[r["stationId"]]["reportedAt"]:
                latest[r["stationId"]] = r

    with stations_table.batch_writer(overwrite_by_pkeys=["stationId"]) as batch:
        for r in latest.values():
            batch.put_item(Item=_ddb_safe({
                "stationId": r["stationId"], "name": r["name"], "city": r["city"],
                "state": r["state"], "lat": r["lat"], "lon": r["lon"],
                "lastReportedAt": r["reportedAt"], "lastAqi": r["aqi"],
                "lastAqiValid": r["aqiValid"], "lastDominant": r["dominant"],
                "source": "cpcb",
            }))

    stale = sum(1 for r in latest.values() if r["ageMinutes"] > 120)
    summary = {"rows": len(rows), "readings": len(readings), "stations": len(latest),
               "staleOver2h": stale, "rawKey": raw_key}
    log.info(json.dumps(summary))
    return summary
