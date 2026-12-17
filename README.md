# Clear Air Window 🏏🌫️

Helps a campus cricket captain pick **when and where** to practise during winter smog. It compares nearby air-quality stations, weighs each one by **how far away** it is and **how old** its reading is, and shows an honest estimate with a ± range: 🟢 Go / 🟡 Light practice / 🔴 Skip.

> Built for the AWS × WeMakeDevs hackathon tour. All code was written during the event.

## Status
| Part | Owner | State |
|---|---|---|
| Station data fetcher (CPCB → DynamoDB + S3, every 15 min) | Dev | ✅ working locally, ready to deploy |
| Forecast fetcher (Open-Meteo) | Dev | ⏳ next |
| Trust-weighted estimator + API | Dev | ⏳ |
| Hide-a-station backtest | Dev | ⏳ |
| Website: map, timeline, "Why?" panel | Friend | ⏳ (build against `data/mock_windows.json`) |

## Architecture (so far)
```
EventBridge (rate 15 min) ─▶ Lambda fetch_stations ─▶ DynamoDB Readings / Stations
                                     └──────────────▶ S3 raw/cpcb/YYYY/MM/DD/HHMM.json
```

## Repo layout
```
backend/   template.yaml (AWS SAM) · src/fetch_stations · tests · scripts/run_local.py
frontend/  React website (friend)
data/      mock_windows.json (API contract sample) · local/ (git-ignored)
docs/      ROADMAP.md
```

## Run locally (no AWS needed)
```bash
python -m unittest discover -s backend/tests -v
python backend/scripts/run_local.py --city Delhi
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
```
After that, it runs on its own every 15 minutes.

## Data sources
- **CPCB real-time AQI** via [data.gov.in](https://data.gov.in) ("Real time Air Quality Index from various locations"). Values are CPCB AQI sub-indices; a station's AQI is its highest sub-index (valid when ≥ 3 pollutants incl. PM2.5 or PM10).
- Open-Meteo Air Quality + Weather API (forecast, planned)

## AI tools used
- Claude Code (Anthropic): helped with code, tests and planning. Listed here as the rules require.
