"""Run from the repo root:  python -m unittest discover -s backend/tests -v"""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from recommend import estimator as E  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime(2026, 12, 17, 18, 30, tzinfo=IST)
G = {"id": "g1", "name": "Ground", "lat": 28.60, "lon": 77.20}


def km_north(km):  # latitude offset for ~km north of the ground
    return G["lat"] + km / 111.0


def reading(sid, km, aqi, age_h=0.5, valid=True):
    return {"stationId": sid, "name": f"{sid}, Delhi - X", "lat": km_north(km), "lon": G["lon"],
            "aqi": aqi, "aqiValid": valid, "reportedAt": (NOW - timedelta(hours=age_h)).isoformat()}


class WeightTests(unittest.TestCase):
    def test_distance_and_age_reduce_trust(self):
        used = E.station_weights(G["lat"], G["lon"], [reading("near", 0.5, 300),
                                                      reading("far", 9, 200),
                                                      reading("old", 0.5, 250, age_h=4)], NOW)
        w = {s["id"]: s["weight"] for s in used}
        self.assertAlmostEqual(w["near"], 0.70, places=2)   # exp(-0.5/5) x exp(-0.5/2)
        self.assertLess(w["far"], 0.15)
        self.assertLess(w["old"], 0.15)
        self.assertEqual(used[0]["id"], "near")

    def test_ignores_too_far_too_old_and_missing(self):
        used = E.station_weights(G["lat"], G["lon"], [reading("x", 30, 200), reading("y", 1, 200, age_h=30),
                                                      reading("z", 1, None)], NOW)
        self.assertEqual(used, [])


class EstimateTests(unittest.TestCase):
    def test_close_fresh_station_dominates(self):
        est = E.estimate_point(G["lat"], G["lon"], [reading("near", 0.3, 300), reading("far", 12, 100)], NOW,
                               outliers=set())
        self.assertGreater(est["aqi"], 280)
        self.assertEqual(est["label"], "skip")

    def test_range_wider_when_only_far_old_stations(self):
        good = E.estimate_point(G["lat"], G["lon"], [reading(f"s{i}", 0.5 + i * 0.3, 200) for i in range(3)],
                                NOW, outliers=set())
        weak = E.estimate_point(G["lat"], G["lon"], [reading("far", 6, 200, age_h=2)], NOW, outliers=set())
        self.assertLess(good["halfWidth"], weak["halfWidth"])
        self.assertEqual(good["confidence"], "high")
        self.assertNotEqual(weak["confidence"], "high")

    def test_disagreement_widens_range(self):
        agree = E.estimate_point(G["lat"], G["lon"], [reading("a", 1, 200), reading("b", 1.2, 205)], NOW,
                                 outliers=set())
        clash = E.estimate_point(G["lat"], G["lon"], [reading("a", 1, 100), reading("b", 1.2, 300)], NOW,
                                 outliers=set())
        self.assertGreater(clash["halfWidth"], agree["halfWidth"])

    def test_no_usable_station(self):
        est = E.estimate_point(G["lat"], G["lon"], [reading("far", 24, 200, age_h=20)], NOW)
        self.assertIsNone(est["aqi"])


class OutlierTests(unittest.TestCase):
    def test_flags_station_far_from_neighbours(self):
        rs = [reading("a", 1, 320), reading("b", 2, 340), reading("c", 3, 330),
              reading("d", 4, 350), reading("burari", 2.5, 119)]
        self.assertEqual(E.flag_outliers(rs), {"burari"})


class ForecastTests(unittest.TestCase):
    def hours(self, model=150.0, blh_by_hour=None):
        out = []
        for i in range(-24, 30):
            t = (NOW.replace(minute=0) + timedelta(hours=i))
            out.append({"t": t.isoformat(), "aqiModel": model, "aqiModel24h": model,
                        "windKmh": 5.0, "blhM": (blh_by_hour or {}).get(t.hour, 150.0)})
        return out

    def test_bias_ratio_from_trusted_stations(self):
        rs = [reading("a", 1, 300, age_h=0.5)]
        used = E.station_weights(G["lat"], G["lon"], rs, NOW)
        ratio, spread, n = E.bias_ratio(used, {"a": self.hours(model=150.0)})
        self.assertAlmostEqual(ratio, 2.0, places=2)
        self.assertEqual(n, 1)

    def test_no_forecast_means_no_correction(self):
        self.assertEqual(E.bias_ratio([], {})[0], 1.0)

    def test_correction_fades_with_lead_time(self):
        slots = E.forecast_slots(self.hours(model=100.0), ratio=2.0, spread_log=0.0, rel_now=0.1, now=NOW)
        self.assertEqual(len(slots), 25)   # current hour + next 24
        self.assertGreater(slots[0]["aqi"], slots[-1]["aqi"])   # 2.0x early, ~1.4x after 24 h
        self.assertLess(slots[0]["range"][1] - slots[0]["range"][0],
                        slots[-1]["range"][1] - slots[-1]["range"][0])

    def test_best_window_is_inside_practice_hours(self):
        hours = self.hours()
        for h in hours:   # cleaner air at 11 am - 1 pm tomorrow
            t = datetime.fromisoformat(h["t"])
            if t.date() == (NOW + timedelta(days=1)).date() and 11 <= t.hour < 13:
                h["aqiModel"] = 80.0
        slots = E.forecast_slots(hours, 1.0, 0.0, 0.1, NOW)
        best = E.best_window(slots)
        self.assertEqual(datetime.fromisoformat(best["start"]).hour, 11)
        self.assertEqual(best["label"], "go")


class RecommendTests(unittest.TestCase):
    def test_output_matches_frontend_contract(self):
        rs = [reading("a", 1, 300), reading("b", 3, 280, age_h=3)]
        hrs = ForecastTests().hours(model=150.0, blh_by_hour={11: 600.0, 12: 650.0, 2: 120.0})
        out = E.recommend(G, rs, NOW, ground_hours=hrs, station_forecasts={"a": hrs, "b": hrs})
        for key in ("ground", "generatedAt", "now", "slots", "best", "stationsUsed", "reasons"):
            self.assertIn(key, out)
        self.assertEqual(set(out["now"]), {"aqi", "range", "confidence", "label", "basis"})
        self.assertGreater(out["bias"]["ratio"], 1.5)
        self.assertTrue(any("too low" in r for r in out["reasons"]))
        self.assertTrue(any("trapping smog" in r for r in out["reasons"]))

    def test_model_fallback_when_no_station(self):
        hrs = ForecastTests().hours(model=150.0)
        out = E.recommend(G, [], NOW, ground_hours=hrs)
        self.assertEqual(out["now"]["aqi"], 150)
        self.assertEqual(out["now"]["confidence"], "low")


if __name__ == "__main__":
    unittest.main()
