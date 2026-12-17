"""Run from the repo root:  python -m unittest discover -s backend/tests -v"""
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from recommend import app  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime(2026, 12, 17, 18, 30, tzinfo=IST)
GROUND = app.load_grounds()[0]


class FakeSource:
    def __init__(self):
        self.asked_for = None

    def stations(self):
        def r(sid, dlat, aqi, city="Delhi"):
            return {"stationId": sid, "name": f"{sid}, Delhi - X", "city": city,
                    "lat": GROUND["lat"] + dlat, "lon": GROUND["lon"], "aqi": aqi, "aqiValid": True,
                    "reportedAt": (NOW - timedelta(minutes=40)).isoformat()}
        return [r("a", 0.01, 300), r("b", 0.03, 280), r("far", 2.0, 100, city="Elsewhere")]

    def ground_forecast(self, ground_id):
        hours = [{"t": (NOW.replace(minute=0) + timedelta(hours=i)).isoformat(),
                  "aqiModel": 150.0, "aqiModel24h": 150.0, "windKmh": 5.0, "blhM": 300.0}
                 for i in range(-24, 30)]
        return "2026-12-17T18:00:00+05:30", hours

    def station_forecasts(self, ids, issued):
        self.asked_for = sorted(ids)
        return {sid: self.ground_forecast(None)[1] for sid in ids}


def call(route_key, source=None, path=None, query=None):
    resp = app.route({"routeKey": route_key, "pathParameters": path, "queryStringParameters": query},
                     source or FakeSource(), now=NOW)
    return resp["statusCode"], json.loads(resp["body"]), resp["headers"]


class ApiTests(unittest.TestCase):
    def test_grounds(self):
        status, body, headers = call("GET /grounds")
        self.assertEqual(status, 200)
        self.assertEqual(body[0]["id"], GROUND["id"])
        self.assertEqual(headers["Access-Control-Allow-Origin"], "*")

    def test_windows(self):
        src = FakeSource()
        status, body, _ = call("GET /grounds/{groundId}/windows", src, path={"groundId": GROUND["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(body["now"]["label"], "skip")
        self.assertTrue(280 / 150 < body["bias"]["ratio"] < 300 / 150)   # between the two stations
        self.assertEqual(src.asked_for, ["a", "b"])          # far station not loaded
        self.assertEqual(body["forecastIssuedAt"], "2026-12-17T18:00:00+05:30")
        self.assertEqual(len(body["slots"]), 25)

    def test_unknown_ground_is_404(self):
        status, body, _ = call("GET /grounds/{groundId}/windows", path={"groundId": "nope"})
        self.assertEqual(status, 404)

    def test_stations_by_city_and_radius(self):
        _, by_city, _ = call("GET /stations", query={"city": "delhi"})
        self.assertEqual([s["id"] for s in by_city], ["a", "b"])
        _, near, _ = call("GET /stations", query={"lat": str(GROUND["lat"]), "lon": str(GROUND["lon"]),
                                                  "radiusKm": "2"})
        self.assertEqual([s["id"] for s in near], ["a"])
        self.assertEqual(near[0]["ageMin"], 40)

    def test_errors_do_not_leak(self):
        class Broken(FakeSource):
            def stations(self):
                raise RuntimeError("secret detail")
        status, body, _ = call("GET /stations", Broken())
        self.assertEqual(status, 500)
        self.assertNotIn("secret", json.dumps(body))

    def test_plain_converts_decimals(self):
        self.assertEqual(app.plain({"a": Decimal("3"), "b": [Decimal("2.5")]}), {"a": 3, "b": [2.5]})


if __name__ == "__main__":
    unittest.main()
