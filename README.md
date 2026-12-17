# Clear Air Window 🏏🌫️

Helps a campus cricket captain pick **when and where** to practise during winter smog. It compares nearby air-quality stations, weighs each one by **how far away** it is and **how old** its reading is, and shows an honest estimate with a ± range: 🟢 Go / 🟡 Light practice / 🔴 Skip.

> Built for the AWS × WeMakeDevs hackathon tour. All code was written during the event.

## Status
| Part | Owner | State |
|---|---|---|
| Station data fetcher (CPCB → DynamoDB + S3, every 15 min) | Dev | ✅ working locally, ready to deploy |
| Forecast fetcher (Open-Meteo air quality + weather, hourly) | Dev | ✅ working locally, ready to deploy |
| Trust-weighted estimator (`backend/src/recommend/estimator.py`) | Dev | ✅ working locally |
| Recommend API (Lambda + API Gateway HTTP API) + local server | Dev | ✅ working locally, ready to deploy |
| Hide-a-station backtest | Dev | ⏳ |
| Website: map, timeline, "Why?" panel | Friend | ⏳ (build against `data/mock_windows.json`) |

## Architecture
```
EventBridge (rate 15 min) ─▶ Lambda fetch_stations ─▶ DynamoDB Readings / Stations
                                     └──────────────▶ S3 raw/cpcb/YYYY/MM/DD/HHMM.json
EventBridge (rate 1 h)    ─▶ Lambda fetch_forecast ─▶ DynamoDB Forecasts (past 24 h + next 48 h per ground/station)
                                     └──────────────▶ S3 raw/openmeteo/YYYY/MM/DD/HH.json
Website ─▶ API Gateway (HTTP API) ─▶ Lambda recommend ─▶ reads Stations + Forecasts ─▶ trust-score estimator
```

## API
| Route | Returns |
|---|---|
| `GET /grounds` | grounds we cover: id, name, city, lat, lon |
| `GET /grounds/{groundId}/windows` | `now` (official 24-h AQI ± range), `slots` (current hour + next 24 h), `best` 2-h window, `stationsUsed` (distance, age, weight, flags), `bias`, `reasons` (shape: `data/mock_windows.json`) |
| `GET /stations?city=Delhi` or `?lat=..&lon=..&radiusKm=25` | station dots for the map: AQI, age in minutes, distance |

## Repo layout
```
backend/   template.yaml (AWS SAM) · src/ (one shared code folder for all Lambdas:
           fetch_stations · fetch_forecast · recommend · config/grounds.json) · tests · scripts/
frontend/  React website (friend)
data/      mock_windows.json (API contract sample) · local/ (git-ignored)
docs/      ROADMAP.md
```

## Run locally (no AWS needed)
```bash
python -m unittest discover -s backend/tests -v
python backend/scripts/run_local.py --city Delhi
python backend/scripts/run_forecast_local.py      # also prints model-vs-real gap
python backend/scripts/run_estimate_local.py --check   # windows per ground + quick hide-a-station check
python backend/scripts/serve_local.py              # the API on http://localhost:8000 with local data
```
Without `DATAGOV_API_KEY` set, the script uses the public data.gov.in sample key (10 rows per call), which is fine for one city.

## Deploy to AWS
One-time setup:
```bash
winget install Amazon.AWSCLI
winget install Amazon.SAM-CLI
aws configure                      # IAM user access key, region ap-south-1 (Mumbai)
aws ssm put-parameter --name /clearair/datagov-api-key --type SecureString --value "<your data.gov.in key>"
```
Deploy:
```bash
cd backend
sam build
sam deploy --guided                # first time; later just: sam build && sam deploy
```
Check it works:
```bash
sam remote invoke FetchStationsFunction --stack-name clear-air-window
sam remote invoke FetchForecastFunction --stack-name clear-air-window
curl <ApiUrl>/grounds/arun-jaitley-stadium/windows     # ApiUrl is printed by sam deploy
```
After that, stations refresh every 15 minutes and forecasts every hour on their own.

## Data sources
- **CPCB real-time AQI** via [data.gov.in](https://data.gov.in) ("Real time Air Quality Index from various locations"). Values are CPCB AQI sub-indices; a station's AQI is its highest sub-index (valid when ≥ 3 pollutants incl. PM2.5 or PM10).
- [Open-Meteo](https://open-meteo.com) Air Quality API (CAMS model: PM2.5, PM10, NO2, O3) + Weather API (wind, humidity, boundary-layer height), CC BY 4.0. PM concentrations are converted to Indian NAQI sub-indices.

### Early finding (17 Dec 2026, Delhi, 59 stations)
CPCB station AQI is a **24-hour average**, while the model is hourly with a strong day/night cycle (about 370 at night, about 130 in the afternoon). Compared fairly (model 24-h average vs station), the model's level is close to right in Delhi today (real/model ≈ 0.92). It still can't tell neighbourhoods apart: most stations fall in the same few grid cells. So live stations supply the detail across the city, and the bias-corrected model supplies the hour-by-hour shape.

First hide-a-station check on one snapshot (57 stations, distance only): trust-weighted error 53 AQI (median 44) vs nearest station 73.5 (median 59), **28% more accurate**. The real ±range held the hidden value 51/57 times (89%; target 80%, so the range is slightly too cautious). The full 2-week backtest will tune D, T and the range.

## AI tools used
- Claude Code (Anthropic): helped with code, tests and planning. Listed here as the rules require.
