"""Run from the repo root:  python -m unittest discover -s backend/tests -v"""
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from fetch_forecast import openmeteo  # noqa: E402


def fake_response(n_hours=3, pm25=82.9):
    times = [f"2026-12-17T{18 + i:02d}:00" for i in range(n_hours)]
    aq = {"latitude": 28.6, "longitude": 77.2,
          "hourly": {"time": times, "pm2_5": [pm25] * n_hours, "pm10": [84.1] * n_hours,
                     "nitrogen_dioxide": [40.0] * n_hours, "ozone": [10.0] * n_hours}}
    wx = {"latitude": 28.6, "longitude": 77.2,
          "hourly": {"time": times, "temperature_2m": [15.4] * n_hours,
                     "relative_humidity_2m": [69] * n_hours, "wind_speed_10m": [5.7] * n_hours,
                     "wind_direction_10m": [294] * n_hours, "boundary_layer_height": [120.0] * n_hours,
                     "precipitation": [0.0] * n_hours}}
    return aq, wx


class NaqiTests(unittest.TestCase):
    def test_band_edges(self):
        self.assertEqual(openmeteo.sub_index("pm25", 30), 50)
        self.assertEqual(openmeteo.sub_index("pm25", 60), 100)
        self.assertEqual(openmeteo.sub_index("pm10", 100), 100)
        self.assertEqual(openmeteo.sub_index("pm10", 250), 200)

    def test_inside_band_is_linear(self):
        self.assertAlmostEqual(openmeteo.sub_index("pm25", 82.9), 176.3, places=1)

    def test_extremes(self):
        self.assertEqual(openmeteo.sub_index("pm25", 900), 500.0)
        self.assertIsNone(openmeteo.sub_index("pm25", None))
        self.assertIsNone(openmeteo.sub_index("pm25", -1))

    def test_model_aqi_takes_worse_pm(self):
        self.assertEqual(openmeteo.model_aqi(30, 250), 200)
        self.assertEqual(openmeteo.model_aqi(None, 50), 50)
        self.assertIsNone(openmeteo.model_aqi(None, None))


class MergeTests(unittest.TestCase):
    def test_merges_air_and_weather_per_hour(self):
        aq, wx = fake_response()
        hours = openmeteo.merge_hours(aq, wx)
        self.assertEqual(len(hours), 3)
        h = hours[0]
        self.assertEqual(h["t"], "2026-12-17T18:00:00+05:30")
        self.assertEqual(h["pm25"], 82.9)
        self.assertEqual(h["blhM"], 120.0)
        self.assertEqual(h["windKmh"], 5.7)
        self.assertAlmostEqual(h["aqiModel"], 176.3, places=1)


class Rolling24hTests(unittest.TestCase):
    def test_trailing_mean_needs_enough_hours(self):
        hours = [{"pm25": 30.0 if i < 12 else 90.0, "pm10": None} for i in range(30)]
        openmeteo.add_24h_average(hours)
        self.assertIsNone(hours[16]["aqiModel24h"])          # only 17 hours so far
        self.assertEqual(hours[23]["aqiModel24h"], 100.0)    # (12 x 30 + 12 x 90) / 24 = 60 -> 100
        # hour 29: window 6..29 = 6 x 30 + 18 x 90 -> mean 75 -> 150
        self.assertEqual(hours[29]["aqiModel24h"], 150.0)


class FetchTests(unittest.TestCase):
    def test_chunks_locations_and_keeps_order(self):
        locs = [{"locationId": f"station#s{i}", "kind": "station", "name": f"S{i}",
                 "lat": 28.6, "lon": 77.2} for i in range(60)]

        def fake_call(base, variables, chunk, past, future):
            aq, wx = fake_response(n_hours=1)
            return [aq if base == openmeteo.AQ_URL else wx for _ in chunk]

        with mock.patch.object(openmeteo, "_call", side_effect=fake_call) as call:
            out = openmeteo.fetch_forecasts(locs)
        self.assertEqual(len(out), 60)
        self.assertEqual(call.call_count, 4)  # 2 chunks (50 + 10) x 2 APIs
        self.assertEqual(out[59]["locationId"], "station#s59")
        self.assertEqual(out[0]["modelLat"], 28.6)

    def test_location_count_mismatch_raises(self):
        aq, _ = fake_response()
        with mock.patch.object(openmeteo, "_get_json", return_value=[aq]):
            with self.assertRaises(openmeteo.FetchError):
                openmeteo._call(openmeteo.AQ_URL, ["pm2_5"], [{"lat": 1, "lon": 1}] * 2, 1, 2)


if __name__ == "__main__":
    unittest.main()
