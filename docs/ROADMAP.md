# AWS Hackathon — Team Roadmap
## Chosen idea: **Clear Air Window** 🏏🌫️
*(Other plans: `AWS_Idea_ShaadiSeating_backup.md`, `AWS_Idea_AndaazSe_TAKEN.md`)*

> Help a campus cricket captain pick a time and ground for practice during a spell of winter smog. Compare nearby air-quality readings and show when each station last reported.
> **Hard part:** making a useful comparison when one ground has a station next door and another has only a distant reading from hours ago.
> **Stack:** EventBridge · Lambda · DynamoDB · Amplify

---

## 1. The idea in brief

**Problem:** in December smog, practising at the wrong time or place means hard breathing at AQI 300+. Air-quality apps show the nearest station's number, but that station may be 8 km away or may not have reported for 4 hours. The captain can't tell which number to trust.

**Our product:** a web app where the captain picks the team's grounds and sees, for the next 24 hours:
- **For each ground and each time slot:** estimated AQI + **how sure we are** → 🟢 Go / 🟡 Light practice / 🔴 Skip
- **The best window**: *"Ground B, tomorrow 7–9 am, AQI ≈ 135 ± 20 (high confidence)"*
- **Why:** which stations were used, how far away they are, and how old their readings are

**What makes us win:**
1. **Honest uncertainty:** every number comes with a ± range and a confidence level. Other teams will just show the nearest reading.
2. **Forecast, not only "now":** the captain needs to know about *tomorrow morning*.
3. **Proof with numbers:** we hide a real station, predict it from the others, and show that **our method beats the simple "nearest station" approach by X%**.

---

## 2. How we solve the hard part

### a) Trust score for each reading
For a ground G and each station S:
```
distance trust  = exp(− distance_km / 5)
freshness trust = exp(− age_hours / 2)
weight(S)       = distance trust × freshness trust
AQI estimate(G) = Σ weight × reading / Σ weight          (trust-weighted average)
```
- A station 0.5 km away reporting 10 min ago → weight ≈ 0.86 (very trusted)
- A station 9 km away reporting 4 h ago → weight ≈ 0.02 (barely counts)
- **Confidence** is based on the total weight and how much the stations disagree: few or old or far stations, or stations that disagree, mean a wider ± range and 🟡 "low confidence".
- The 5 km and 2 h settings are **tuned on real data** using the hide-a-station test (section 2c).

### b) Forecast for the next 24 h
- Get the model forecast for each ground location from **Open-Meteo Air Quality API** (free, no key needed, hourly PM2.5/PM10/AQI). It's smooth but often biased.
- **Bias-correct it with live stations:** if the stations show the model reading 40% low today, scale it up. Fade the correction gradually over the coming hours.
- Add weather from Open-Meteo (wind, humidity, temperature): low wind + high humidity in early morning = smog builds up. Show this as a reason in the "why" panel.
- Optional ML upgrade: a small LightGBM model on recent history + weather, if time allows.

### c) Proof: hide-a-station test (backtest)
For each station: hide it → estimate its value from the others → compare with the real value. Do this for 2 weeks of history and compare 3 methods:
1. Nearest station only (what normal apps do)
2. Plain average of all stations
3. **Ours (distance + freshness trust)**

Make a chart of the error for each → **the winning slide.**

### Safety bands (for intense outdoor exercise)
| Estimated AQI | Label |
|---|---|
| 0–100 | 🟢 Go: full practice |
| 101–200 | 🟡 Light practice, shorter session, take breaks |
| 201+ | 🔴 Skip outdoor practice / train indoors |
| Low confidence | Shown with a ⚠️ "uncertain" tag, whatever the colour |

---

## 3. Data sources (all free)

| Source | What it gives | Use |
|---|---|---|
| **data.gov.in: CPCB "Real time Air Quality Index from various locations"** | Live pollutant readings per Indian station + **last update time** | Main live data (free API key; register on data.gov.in) |
| **OpenAQ API (v3)** | Stations, coordinates, readings, history | Station locations + history for the backtest (free API key) |
| **Open-Meteo Air Quality + Weather API** | Hourly AQI forecast + wind/humidity for any lat/long | Forecast + weather reasons (no key needed) |

**Demo city:** **Delhi** (about 40 stations: rich data, worst smog, judges know the story) + **your own college city** for real local relevance.
**Backup:** the scheduled fetcher saves everything to DynamoDB/S3 from Day 2, so even if an API is down on demo day, the app works with recent saved data.

---

## 4. Architecture

```
 EventBridge (every 15 min) ──▶ Lambda "fetchStations"  ──▶ DynamoDB: Readings  (+ raw JSON to S3)
 EventBridge (every 1 h)    ──▶ Lambda "fetchForecast"  ──▶ DynamoDB: Forecasts
                                       │
 Website (React + map) ── Amplify Hosting + Auth
     │ GET /grounds/{id}/windows
     ▼
 API Gateway ──▶ Lambda "recommend": trust-weighted estimate + bias-corrected forecast
                 → 24-h slots with AQI, ± range, Go/Light/Skip, reasons
```
- **Backend** (Python Lambdas, EventBridge schedules, DynamoDB, API) → deployed with **AWS SAM**
- **Frontend + login** → **Amplify**, linked to GitHub (auto-deploys on push)
- Optional: **SNS** sends a "🟢 Window opened at Ground B" alert to the captain

### DynamoDB tables
- `Stations` { stationId, name, lat, lon, source }
- `Readings` { stationId (PK), timestamp (SK), pm25, pm10, aqi, reportedAt }
- `Forecasts` { locationId (PK), hour (SK), aqiModel, wind, humidity }
- `Grounds` { groundId, teamId, name, lat, lon }

### API contract (freeze on Day 2)
```json
// GET /grounds/g1/windows
{ "ground": {"id":"g1","name":"Main Ground","lat":28.61,"lon":77.21},
  "now": {"aqi": 212, "range": [190, 236], "confidence": "high", "label": "skip"},
  "slots": [
    {"start":"2026-12-18T07:00+05:30","aqi":138,"range":[118,160],"confidence":"medium","label":"light"}
  ],
  "best": {"start":"2026-12-18T07:00+05:30","end":"2026-12-18T09:00+05:30","aqi":138},
  "stationsUsed": [
    {"id":"s12","name":"ITO","distanceKm":0.6,"ageMin":12,"weight":0.81,"aqi":205},
    {"id":"s7","name":"Lodhi Road","distanceKm":6.2,"ageMin":240,"weight":0.04,"aqi":260}
  ],
  "reasons": ["Wind picks up after 7 am", "Lodhi Road reading is 4 h old, so it counts very little"]
}
```

---

## 5. Roles: 60% Dev / 40% Friend (~100 h total)

Dev owns the **critical path** (data, algorithm, AWS). The friend has other commitments, so they get **independent, flexible work** built against the mock JSON and never wait on Dev.

### 🧠 Dev: Data, Algorithm & Backend Lead (~60 h)
| # | Task | Hours |
|---|---|---|
| 1 | GitHub repo, AWS/IAM/billing alert, SAM setup, API keys (data.gov.in, OpenAQ) | 4 |
| 2 | Write a mock `windows` JSON by hand for the friend (Day 2) | 1 |
| 3 | `fetchStations` Lambda + EventBridge every 15 min → DynamoDB/S3 (**start collecting by Day 3**) | 8 |
| 4 | `fetchForecast` Lambda (Open-Meteo AQI + weather) every hour | 4 |
| 5 | Trust-weighted estimator + confidence/± range + unit tests | 10 |
| 6 | Bias-corrected 24-h forecast + "reasons" generator | 10 |
| 7 | `recommend` Lambda + API Gateway (SAM) + Go/Light/Skip windows | 6 |
| 8 | **Hide-a-station backtest** (3 methods) + tune the 5 km / 2 h settings + charts | 9 |
| 9 | Connect the friend's UI to the real API, Amplify Auth, deploy, fix bugs | 5 |
| 10 | Architecture diagram + technical README | 3 |
| | **Total** | **60** |

### 🎨 Friend: Frontend, Map & Pitch (~40 h, flexible timing)
| # | Task | Hours | When |
|---|---|---|---|
| 1 | Grounds data: lat/long of 4–5 cricket grounds in Delhi + your college's ground(s) → `grounds.json` | 2 | Days 1–3 |
| 2 | React app (Vite) + Amplify Hosting linked to GitHub (live URL on Day 1) | 2 | Day 1 |
| 3 | **Map view** (Leaflet + OpenStreetMap, free): grounds as pins; stations as dots coloured by AQI that **fade as their reading ages**; lines from a ground to the stations it uses, thicker = more trusted | 10 | Days 3–8 |
| 4 | **24-hour timeline** per ground: coloured slots (🟢🟡🔴) with ± range, "Best window" highlight | 7 | Days 5–9 |
| 5 | "Why?" panel: stations used, distance, age, reasons. Plus the ground comparison view | 5 | Days 8–10 |
| 6 | Mobile-friendly layout (captains use phones) | 2 | Day 10 |
| 7 | Pitch deck + demo video (2–3 min) + README intro | 9 | Days 11–13 |
| 8 | Test as a "captain" and report bugs | 3 | Days 11–12 |
| | **Total** | **40** | |

### Together (~1 h each)
- **Day 2:** freeze the API contract · **Day 7:** load real API output into the UI · **Day 11:** full integration · **Day 13:** rehearse the demo ×2

**If the friend falls behind:** Dev takes the "Why?" panel and video editing; the friend keeps the map + timeline + deck.

---

## 6. Timeline (~2 weeks; fit to the real deadline)

| Phase | Days | Dev (60%) | Friend (40%) | Done when |
|---|---|---|---|---|
| 0. Setup | 1–2 | Repo, AWS, API keys, mock JSON | React app live on Amplify, grounds list | Both URLs work |
| 1. Data flowing | 3–4 | fetchStations + fetchForecast on EventBridge | Map view with mock data | Readings arriving every 15 min in DynamoDB |
| 2. Brain | 5–8 | Trust estimator + bias-corrected forecast | Timeline view | Real estimates for each ground (locally) |
| 3. API | 9–10 | recommend Lambda + API deployed | "Why?" panel, mobile layout | Website shows real windows |
| 4. Proof | 10–11 | Backtest + tuning + charts | Testing, bug list, deck draft | "Ours beats nearest-station by X%" |
| 5. Submit | 12–14 | Architecture diagram, technical README | Demo video, final deck | Submitted 1 day early |

---

## 7. Demo script (2–3 min)

1. **Hook:** a photo of a smoggy Delhi ground: "Our captain has 3 grounds and 1 question: where and when can we practise without choking?"
2. **The trap:** "The nearest station says AQI 180. But it last reported 4 hours ago, and it's 7 km away. Can you trust it?"
3. **Open the map:** stations fade by age; lines show which ones we trust for each ground.
4. **The timeline:** "Ground B, tomorrow 7–9 am, AQI ≈ 135 ± 20, high confidence 🟡 Light practice."
5. Click **"Why?"**: "Wind picks up after 7 am; the old Lodhi Road reading barely counts."
6. **Proof slide:** the hide-a-station chart: "our method is X% more accurate than the nearest station."
7. **Architecture slide:** EventBridge → Lambda → DynamoDB → Amplify, fully serverless, costs about ₹0 in the free tier.
8. **Close:** "Clear Air Window: practise smart, breathe safe."

---

## 8. Deploying (GitHub + AWS)

```
 Dev + Friend ──git push──▶ GitHub ──auto──▶ Amplify Hosting (website + login)
 Dev laptop  ──sam deploy─────────────────▶ Lambdas + EventBridge schedules + DynamoDB + API Gateway
```
Repo layout:
```
clear-air-window/
├── frontend/   ← React + Leaflet map (friend)
├── backend/    ← fetch/, estimator/, recommend/, backtest/, template.yaml (Dev)
├── data/       ← grounds.json, mock_windows.json
└── README.md
```
Dev's laptop: `winget install Amazon.AWSCLI` + `winget install Amazon.SAM-CLI` → `aws configure` (IAM user, not root). Set a billing alert. Keep API keys in AWS SSM Parameter Store / `.env`, **never in Git**.

---

## 9. Risks & fixes
| Risk | Fix |
|---|---|
| CPCB/OpenAQ API is down or late | Saved data in DynamoDB/S3 + Open-Meteo as a fallback; demo with recent saved data |
| Too little history for the backtest | Start collecting on Day 3; use OpenAQ history for older days |
| Station locations missing from CPCB data | Match station names to OpenAQ coordinates once and save them in `Stations` |
| Judges ask "is this medical advice?" | Show a note: "AQI guidance for planning; follow official advisories" |
| Live demo fails | Recorded backup video + saved snapshot mode |

## 10. Submission checklist
- [ ] Live Amplify URL · [ ] GitHub repo + README · [ ] 2–3 min demo video
- [ ] Architecture diagram · [ ] Backtest accuracy chart · [ ] "What's next": WhatsApp/SMS alerts, school sports days, running clubs, low-cost sensors on campus
