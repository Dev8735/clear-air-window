# Frontend (friend's part)

Build the website here with React + Vite. Three ways to get data, all the same shape:
1. `../data/mock_windows.json`: fixed sample, no setup
2. **Local API with real data** (ask Dev or run it yourself):
   `python backend/scripts/serve_local.py` → `http://localhost:8000`
3. The AWS API (after Dev deploys): URL printed by `sam deploy` as `ApiUrl`

Read the API address from an env variable so switching is one line in `frontend/.env`:
```
VITE_API_URL=http://localhost:8000
```
```js
const API = import.meta.env.VITE_API_URL;
const grounds  = await fetch(`${API}/grounds`).then(r => r.json());
const windows  = await fetch(`${API}/grounds/${id}/windows`).then(r => r.json());
const stations = await fetch(`${API}/stations?city=Delhi`).then(r => r.json());
```
Labels: `now.aqi` is the **official AQI (24-h average)**; `slots` are **hour by hour** and `slots[0]` is the current hour. They can differ a lot, so label them e.g. "Today's AQI" vs "Hour-by-hour forecast".

Start:
```bash
npm create vite@latest . -- --template react
npm install
npm install leaflet react-leaflet
npm run dev
```
Then connect this repo to **AWS Amplify Hosting** (app root: `frontend`), so every push to `main` redeploys the site.

What to build (see `docs/ROADMAP.md`, section 5):
1. Map (Leaflet + OpenStreetMap): grounds as pins, stations as dots coloured by AQI that fade as the reading ages, lines from ground to station (thicker = more trusted)
2. 24-hour timeline: 🟢 Go / 🟡 Light / 🔴 Skip slots with ± range, highlight the best window
3. "Why?" panel: stations used (distance, age, weight) + reasons
4. Phone-friendly layout
