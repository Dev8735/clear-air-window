"""Run the recommend API on your laptop with the latest local data (no AWS).

    python backend/scripts/serve_local.py            # http://localhost:8000
    python backend/scripts/serve_local.py --port 9000

Try:
    http://localhost:8000/grounds
    http://localhost:8000/grounds/yamuna-sports-complex/windows
    http://localhost:8000/stations?city=Delhi

Same routes and answers as the AWS API, so the frontend can switch by changing
VITE_API_URL. Needs data/local/readings-*.json and forecast-*.json
(run run_local.py --city Delhi and run_forecast_local.py first).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "src"))
from recommend import app  # noqa: E402

LOCAL = ROOT / "data" / "local"


class LocalSource:
    """Same methods as app.DynamoSource, backed by the newest local JSON files."""

    @staticmethod
    def _newest(pattern: str) -> list:
        files = sorted(LOCAL.glob(pattern))
        if not files:
            raise FileNotFoundError(f"no data/local/{pattern}: run the fetch scripts first")
        return json.loads(files[-1].read_text(encoding="utf-8"))

    def stations(self) -> list[dict]:
        latest: dict[str, dict] = {}
        for r in self._newest("readings-*.json"):
            if r["stationId"] not in latest or r["reportedAt"] > latest[r["stationId"]]["reportedAt"]:
                latest[r["stationId"]] = r
        return list(latest.values())

    def _forecasts(self) -> list[dict]:
        return self._newest("forecast-*.json")

    def ground_forecast(self, ground_id: str):
        for f in self._forecasts():
            if f["locationId"] == f"ground#{ground_id}":
                return "local", f["hours"]
        return None, None

    def station_forecasts(self, station_ids: list[str], issued_at: str) -> dict[str, list[dict]]:
        wanted = set(station_ids)
        return {f["locationId"].split("#", 1)[1]: f["hours"] for f in self._forecasts()
                if f["kind"] == "station" and f["locationId"].split("#", 1)[1] in wanted}


ROUTES = [
    (re.compile(r"^/grounds/?$"), "GET /grounds", []),
    (re.compile(r"^/grounds/([^/]+)/windows/?$"), "GET /grounds/{groundId}/windows", ["groundId"]),
    (re.compile(r"^/stations/?$"), "GET /stations", []),
]


def to_event(path: str, query: str) -> dict:
    """Build the same event API Gateway (HTTP API, payload v2) sends the Lambda."""
    for pattern, route_key, names in ROUTES:
        m = pattern.match(path)
        if m:
            return {"routeKey": route_key, "pathParameters": dict(zip(names, m.groups())) or None,
                    "queryStringParameters": dict(parse_qsl(query)) or None}
    return {"routeKey": f"GET {path}"}


class Handler(BaseHTTPRequestHandler):
    source = LocalSource()

    def do_GET(self):
        url = urlsplit(self.path)
        resp = app.route(to_event(url.path, url.query), self.source)
        body = resp["body"].encode("utf-8")
        self.send_response(resp["statusCode"])
        for k, v in resp["headers"].items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.end_headers()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Clear Air Window API on http://localhost:{args.port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
