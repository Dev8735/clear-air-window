# Progress: Clear Air Window

*Last updated: 18 Dec 2026*

## The idea in one line
Smog-aware practice planner: for a campus cricket ground, it tells the captain **AQI right now (with a ± range), whether to play (go / light / skip), and the best 2-hour slot in the next 24 h**. It weighs every nearby CPCB station by how far away it is and how old its reading is, so a stale or faraway station counts less.

## Done (Dev's 60%: backend)

| # | Piece | What it does | Commit |
|---|---|---|---|
| 1 | Repo setup | Folder structure, `.gitignore` (keys never committed), README, roadmap | `9c248b0` |
| 2 | CPCB station fetcher | Pulls live readings for all Delhi stations from data.gov.in every 15 min → DynamoDB + raw copy in S3 | `9c248b0` |
| 3 | Open-Meteo forecast fetcher | Hourly PM2.5/PM10 forecast plus weather (wind, boundary layer) for each ground and station → DynamoDB | `9b83f7d` |
| 4 | Trust-score estimator | Weighs stations by distance and age, drops outlier stations, gives AQI ± range plus a confidence label, corrects the model forecast using real station readings, finds the best 2 h slot | `e816bb9` |
| 5 | Recommend API | `GET /grounds`, `GET /grounds/{id}/windows`, `GET /stations`, plus a local server for testing without AWS | `3c05164` |
| 6 | Tests | 34 unit tests, all passing | — |
| 7 | AWS template | `backend/template.yaml` (SAM): 3 Lambdas, 3 DynamoDB tables, S3, schedules, HTTP API | — |

**Early result (Delhi, 17 Dec):** the AQI estimate was **28% more accurate** than just using the nearest station. Checked by hiding one station at a time and predicting it from the others. The ± range contained the real value **89%** of the time.

## In progress
- **AWS deploy** (Mumbai region, ap-south-1): AWS CLI and SAM CLI are installed. Next: AWS account setup, store the data.gov.in key in AWS, then `sam deploy`.
- The repo is local only so far and will be pushed to a public GitHub repo soon.

## Friend's 40% (frontend + demo)
You can start **now** without waiting for AWS:
1. Read `frontend/README.md`.
2. Build the UI against `data/mock_windows.json`, which has exactly the shape the real API returns.
3. Or run the real API locally: `python backend/scripts/serve_local.py` → `http://localhost:8000`.
4. Replace `backend/src/config/grounds.json` with our real campus grounds (name + lat/lon).
5. After the deploy, point `VITE_API_URL` in `frontend/.env` to the AWS URL Dev sends you, then host it on Amplify.

UI must show: a map with the ground and nearby stations, the "now" AQI with its ± range, a 24 h slot strip coloured go/light/skip, the best window highlighted, and the "why" reasons.

## Still to do (both)
- 2-week backtest once AWS has collected data (the proof for judges)
- Architecture diagram, writeup, and a demo video under 3 min that shows the AWS console
- Writeup must list AI tools used (Claude Code)
