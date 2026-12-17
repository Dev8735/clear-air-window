# Frontend (friend's part)

Build the website here with React + Vite, using `../data/mock_windows.json` until the real API is ready. The real API returns the same shape.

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
