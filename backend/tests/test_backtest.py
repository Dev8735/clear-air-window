import json
import random
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import backtest as B  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
T0 = datetime(2026, 12, 18, 10, 0, tzinfo=IST)


def field(lat, lon):
    """AQI that changes smoothly across the city, so nearby stations really do know more."""
    return 200 + 900 * (lat - 28.6) + 500 * (lon - 77.2)


def snapshot(hour=0, n=40, noise=0.0, shift=0.0, fetched_after_min=70):
    rng = random.Random(1)
    t = T0 + timedelta(hours=hour)
    readings = []
    for i in range(n):
        lat, lon = 28.6 + rng.uniform(-.12, .12), 77.2 + rng.uniform(-.12, .12)
        readings.append({"stationId": f"s{i:02}", "name": f"S{i}", "lat": lat, "lon": lon, "aqiValid": True,
                         "aqi": round(field(lat, lon) + rng.uniform(-noise, noise) + shift * hour),
                         "reportedAt": t.isoformat()})
    return B.make_snapshot(t + timedelta(minutes=fetched_after_min), readings)


class CaseTests(unittest.TestCase):
    def test_same_reading_is_scored_once(self):
        cases = B.build_cases([snapshot(), snapshot(fetched_after_min=100), snapshot(hour=1)])
        self.assertEqual(len(cases), 80)

    def test_hidden_station_never_helps_itself(self):
        for c in B.build_cases([snapshot()]):
            self.assertNotIn(c["station"], [r["stationId"] for r in c["others"]])
            self.assertNotIn(c["station"], c["outliers"])

    def test_partial_and_old_readings_are_not_used_as_truth(self):
        s = snapshot()
        s["readings"][0]["aqiValid"] = False
        s["readings"][1]["reportedAt"] = (T0 - timedelta(hours=5)).isoformat()
        hidden = {c["station"] for c in B.build_cases([s])}
        self.assertEqual(len(hidden), 38)


class ScoreTests(unittest.TestCase):
    def test_distance_weighting_wins_when_nearby_stations_are_alike(self):
        res = B.run_now_test(B.build_cases([snapshot()]))
        self.assertFalse(res["timeSplit"])
        self.assertGreater(res["gain"]["ours_vs_average"]["low"], 0)
        self.assertTrue(all(d <= 5 for d in res["tunedDistanceKm"]))

    def test_no_false_win_on_pure_noise(self):
        s = snapshot()
        rng = random.Random(3)
        for r in s["readings"]:
            r["aqi"] = round(rng.uniform(150, 350))
        gain = B.run_now_test(B.build_cases([s]))["gain"]["ours_vs_average"]
        self.assertLessEqual(gain["low"], 0)

    def test_time_split_scores_only_later_hours(self):
        res = B.run_now_test(B.build_cases([snapshot(hour=h, noise=10) for h in range(10)]))
        self.assertTrue(res["timeSplit"])
        self.assertEqual((res["hours"], res["scoredHours"], res["cases"]), (10, 4, 160))

    def test_too_few_stations(self):
        self.assertIsNone(B.run_now_test(B.build_cases([snapshot(n=5)])))

    def test_range_multiplier(self):
        misses = [(e, 10) for e in range(1, 101)]           # errors 1..100, half-width 10
        self.assertAlmostEqual(B.range_multiplier(misses), 8.1)
        self.assertIsNone(B.range_multiplier([]))

    def test_freshness_helps_when_air_changes_fast(self):
        self.assertIsNone(B.run_stale_test(B.build_cases([snapshot()])))
        res = B.run_stale_test(B.build_cases([snapshot(hour=h, shift=20) for h in range(8)]))
        by_t = res["errorByFreshnessH"]
        self.assertLess(by_t["2.0"], by_t["ignore age"])


class ForecastTests(unittest.TestCase):
    def test_correction_fixes_a_model_that_reads_half(self):
        snaps = [snapshot(hour=h) for h in range(4)]
        hours = lambda r: [{"t": (T0 + timedelta(hours=h)).isoformat(), "aqiModel": 1,  # noqa: E731
                            "aqiModel24h": r["aqi"] / 2} for h in range(-3, 24)]
        fc = {"issued": snaps[0]["now"], "stations": {r["stationId"]: hours(r) for r in snaps[0]["readings"]}}
        res = B.run_forecast_test(B.build_cases(snaps), [fc])
        self.assertLess(res["same hour"]["error"], 5)
        self.assertGreater(res["same hour"]["uncorrectedError"], 60)
        self.assertIn("1 to 6 h ahead", res)


class FileTests(unittest.TestCase):
    def test_reads_raw_s3_layout_and_keeps_one_city(self):
        rows = [{"city": c, "state": "X", "station": f"{c} A", "last_update": "18-12-2026 10:00:00",
                 "latitude": "28.6", "longitude": "77.2", "pollutant_id": p, "avg_value": "120"}
                for c in ("Delhi", "Pune") for p in ("PM2.5", "PM10", "NO2")]
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "2026", "12", "18", "0515.json")
            f.parent.mkdir(parents=True)
            f.write_text(json.dumps(rows), encoding="utf-8")
            snaps = B.load_raw(Path(d), {"Delhi"})
        self.assertEqual(len(snaps), 1)
        self.assertEqual([r["name"] for r in snaps[0]["readings"]], ["Delhi A"])
        self.assertEqual(snaps[0]["now"].isoformat(), "2026-12-18T10:45:00+05:30")

    def test_report_flags_early_results(self):
        res = {"generatedAt": "x", "now": B.run_now_test(B.build_cases([snapshot()])), "stale": None, "forecast": None}
        self.assertIn("Early result", B.report(res))
        self.assertIn("Early result", B.chart(res["now"]))


if __name__ == "__main__":
    unittest.main()
