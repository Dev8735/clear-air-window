# Clear Air Window website

React + Vite + Leaflet. It answers one question first (can we practise, and when?), then shows the evidence.

## Run it
```bash
cd frontend
npm install
npm run dev          # http://localhost:5173
```
With no `.env` the site shows saved sample data and says so at the top.

For real data, run the local API from the repo root and copy the env file:
```bash
python backend/scripts/run_local.py --city Delhi
python backend/scripts/run_forecast_local.py
python backend/scripts/serve_local.py        # http://localhost:8000
cp frontend/.env.example frontend/.env
```
Restart `npm run dev` after changing `.env`. After `sam deploy`, put the `ApiUrl` in `VITE_API_URL`.

`npm test` runs the unit tests, `npm run build` makes the production site in `dist/`.

## Host on AWS Amplify
The repo owner does this once, because Amplify needs admin access to the GitHub repo:
1. Amplify console, **Create new app**, GitHub, pick this repo and the `main` branch.
2. Tick **My app is a monorepo** and enter `frontend`. The build settings come from `amplify.yml`.
3. Add the environment variable `VITE_API_URL` = the `ApiUrl` from `sam deploy`.
4. Deploy. Every push to `main` then updates the site.

## Where things are
| File | What it does |
|---|---|
| `src/App.jsx` | Loads data, refreshes every 5 minutes, handles errors and the sample |
| `src/components/Verdict.jsx` | The coloured answer at the top |
| `src/components/GroundPicker.jsx` | Compares grounds; appears once there are two or more |
| `src/components/Timeline.jsx` | 24-hour chart with ranges and the best window |
| `src/components/StationMap.jsx` | Map: thicker line = more trust, faded = older reading |
| `src/components/Why.jsx` | Reasons and the station table |
| `src/format.js` | Times (always India time), labels, ranking |

## Two numbers that look like they disagree
The official AQI (`now`) is a 24-hour average. The slots are hour by hour. The page shows `slots[0]` as "This hour"
with Go / Light / Skip, and the official AQI beside it with a short explanation.
