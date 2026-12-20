# Clear Air Window 🏏🌫️

Helps a campus cricket captain pick **when and where** to practise during winter smog. It compares nearby air-quality stations, weighs each one by **how far away** it is and **how old** its reading is, and shows an honest estimate with a ± range: 🟢 Go / 🟡 Light practice / 🔴 Skip.

> Built for the AWS × WeMakeDevs hackathon tour. All code was written during the event.

## Roadmap
✅ done · 🔄 in progress · ⏳ pending

### Phase 1: Data collection
- ✅ Repo setup (structure, `.gitignore`, README)
- ✅ Station data fetcher: CPCB live AQI → DynamoDB + raw copy in S3, every 15 min
- ✅ Forecast fetcher: Open-Meteo air quality + weather, hourly

### Phase 2: Estimation
- ✅ Trust-weighted estimator: weight by distance and age, outlier check, AQI ± range, confidence label
- ✅ Model bias correction using live stations
- ✅ Best 2-hour play window (6:00–18:00)
- ✅ Hide-a-station check: 23% less error than the nearest station (early result, 4 hours of data)
- ✅ Unit tests (46 passing)

### Phase 3: API
- ✅ Recommend API: `/grounds`, `/grounds/{id}/windows`, `/stations`
- ✅ Local API server for testing without AWS
- ✅ API contract sample (`data/mock_windows.json`)

### Phase 4: AWS deploy
- ✅ AWS SAM template (3 Lambdas, 3 DynamoDB tables, S3, EventBridge schedules, HTTP API)
- ✅ AWS CLI + SAM CLI installed
- ✅ Code pushed to GitHub
- ✅ Template validation and build
- ✅ AWS account, IAM user, budget alert
- ✅ Store data.gov.in API key in SSM Parameter Store
- ✅ `sam deploy` to ap-south-1 (Mumbai)
- ✅ Run both fetchers once and test the live API URL

### Phase 5: Website
- ✅ React + Vite app with map (Leaflet): ground + nearby stations
- ✅ "Now" AQI card with ± range and Go / Light / Skip
- ✅ 24-hour slot timeline with the best window highlighted
- ✅ "Why?" panel (stations used, reasons)
- ✅ Four Delhi grounds in `backend/src/config/grounds.json`
- ✅ Host on AWS Amplify: https://main.d7fji0spj8g1d.amplifyapp.com

### Phase 6: Proof and submission
- ✅ Hide-a-station backtest: first run on 18 Dec data ([report](docs/backtest/report.md))
- ⏳ Longer backtest on the data AWS collects; tune distance/age scales and the ± range
- ✅ Architecture diagram
- ✅ Writeup ([read it](docs/WRITEUP.md))
- ✅ Demo video under 3 minutes, showing AWS ([watch it](https://youtu.be/74epDnt2ciM))

## Architecture
![Outside data flows from CPCB and Open-Meteo through scheduled Lambdas into DynamoDB and S3. The captain's phone loads the site from Amplify and calls API Gateway, which runs the recommend Lambda.](docs/architecture.svg)

- **S3 paths:** `raw/cpcb/YYYY/MM/DD/HHMM.json` and `raw/openmeteo/YYYY/MM/DD/HH.json` (UTC)
- **For slides or video:** `docs/architecture.png`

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
frontend/  React website
data/      mock_windows.json (API contract sample) · local/ (git-ignored)
docs/      ROADMAP.md · architecture.svg · DEMO_SCRIPT.md · backtest/
```

## Run locally (no AWS needed)
```bash
python -m unittest discover -s backend/tests -v
python backend/scripts/run_local.py --city Delhi
python backend/scripts/run_forecast_local.py      # also prints model-vs-real gap
python backend/scripts/run_estimate_local.py --check   # windows per ground + quick hide-a-station check
python backend/scripts/serve_local.py              # the API on http://localhost:8000 with local data
python backend/scripts/backtest.py                 # accuracy test on all saved readings -> docs/backtest/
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
curl <ApiUrl>/grounds/yamuna-sports-complex/windows     # ApiUrl is printed by sam deploy
```
After that, stations refresh every 15 minutes and forecasts every hour on their own.

## Data sources
- **CPCB real-time AQI** via [data.gov.in](https://data.gov.in) ("Real time Air Quality Index from various locations"). Values are CPCB AQI sub-indices; a station's AQI is its highest sub-index (valid when ≥ 3 pollutants incl. PM2.5 or PM10).
- Ground locations and map tiles: © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors.
- [Open-Meteo](https://open-meteo.com) Air Quality API (CAMS model: PM2.5, PM10, NO2, O3) + Weather API (wind, humidity, boundary-layer height), CC BY 4.0. PM concentrations are converted to Indian NAQI sub-indices.

### Early finding (17 Dec 2026, Delhi, 59 stations)
CPCB station AQI is a **24-hour average**, while the model is hourly with a strong day/night cycle (about 370 at night, about 130 in the afternoon). Compared fairly (model 24-h average vs station), the model's level is close to right in Delhi today (real/model ≈ 0.92). It still can't tell neighbourhoods apart: most stations fall in the same few grid cells. So live stations supply the detail across the city, and the bias-corrected model supplies the hour-by-hour shape.

### Accuracy so far (early result)
We hid each station and predicted it from the others: 230 predictions at 59 Delhi stations, 4 hours on 18 Dec 2026. Average error was 56.4 AQI points, against 72.9 for the nearest station: **23% less error** (plausible 9% to 34%). A plain average of nearby stations did about as well (55.5). The ± range held the real value 84% of the time (target 80%). Four hours is too short to be final. Details: [docs/backtest/report.md](docs/backtest/report.md).

## AI tools used
- Claude Code (Anthropic): helped with code, tests and planning. Listed here as the rules require.
- Design guidance while building the website: [UI UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) and [Taste Skill](https://github.com/leonxlnx/taste-skill).
