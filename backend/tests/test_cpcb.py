"""Run from the repo root:  python -m unittest discover -s backend/tests -v"""
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from fetch_stations import cpcb  # noqa: E402

ROWS = json.loads((HERE / "fixtures" / "cpcb_sample.json").read_text(encoding="utf-8"))
FETCHED = datetime(2026, 12, 17, 13, 0, tzinfo=timezone.utc)  # 18:30 IST


class ParseTests(unittest.TestCase):
    def setUp(self):
        self.by_id = {r["stationId"]: r for r in cpcb.to_readings(ROWS, FETCHED)}

    def test_station_id_slug(self):
        self.assertEqual(cpcb.station_id("Vivek Vihar, Delhi - DPCC"), "vivek-vihar-delhi-dpcc")

    def test_groups_rows_into_one_reading_per_station(self):
        self.assertEqual(set(self.by_id), {"vivek-vihar-delhi-dpcc",
                                           "vasundhara-enclave-delhi-dpcc",
                                           "imd-lodhi-road-delhi-iitm"})

    def test_aqi_is_max_sub_index(self):
        r = self.by_id["vivek-vihar-delhi-dpcc"]
        self.assertEqual(r["aqi"], 392)
        self.assertEqual(r["dominant"], "pm25")
        self.assertTrue(r["aqiValid"])
        self.assertEqual(r["subIndex"], {"pm25": 392.0, "pm10": 260.0, "co": 84.0})

    def test_na_values_skipped_and_partial_aqi_flagged(self):
        r = self.by_id["vasundhara-enclave-delhi-dpcc"]
        self.assertEqual(r["subIndex"], {"o3": 22.0})
        self.assertFalse(r["aqiValid"])  # no PM, fewer than 3 pollutants

    def test_reported_time_and_age(self):
        r = self.by_id["imd-lodhi-road-delhi-iitm"]
        self.assertEqual(r["reportedAt"], "2026-12-17T14:00:00+05:30")
        self.assertEqual(r["ageMinutes"], 270)  # 14:00 -> 18:30 IST
        self.assertAlmostEqual(r["lat"], 28.591825)


class FetchTests(unittest.TestCase):
    def test_follows_paging_until_total(self):
        pages = [
            {"status": "ok", "total": 3, "records": ROWS[:2]},
            {"status": "ok", "total": 3, "records": ROWS[2:3]},
        ]
        with mock.patch.object(cpcb, "_get_json", side_effect=pages) as get:
            rows = cpcb.fetch_all("k", page_size=2)
        self.assertEqual(len(rows), 3)
        self.assertEqual(get.call_count, 2)
        self.assertIn("offset=2", get.call_args_list[1].args[0])

    def test_api_error_raises(self):
        with mock.patch.object(cpcb, "_get_json", return_value={"status": "error", "message": "Invalid key"}):
            with self.assertRaises(cpcb.FetchError):
                cpcb.fetch_all("bad")


if __name__ == "__main__":
    unittest.main()
