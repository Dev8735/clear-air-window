# Clear Air Window: hackathon writeup

> **Draft.** Fill every `[bracket]` before submitting. The list at the end says where each value comes from.

## Short version (for the submission form)

**Tagline:** Know when to play, and how sure we are.

**Summary:** Clear Air Window helps a campus cricket captain in Delhi pick the cleanest two hours to practise during winter smog. It weighs nearby air-quality stations by distance and by the age of their readings, corrects a 24-hour forecast with that live data, and gives a clear answer: Go, Light practice or Skip. Every number comes with a likely range, and when two grounds are too close to call, it says so.

**Links:** Website https://main.d7fji0spj8g1d.amplifyapp.com · Code https://github.com/Dev8735/clear-air-window · Video `[YouTube URL]`

## The problem

Delhi's winter air changes a lot within a day. In our forecast for 18 December, the AQI late at night was more than four times the mid-afternoon value. A captain planning practice needs to know when to play, and which ground to use.

The obvious step is to check the nearest station, but that number can mislead:

- **Stations disagree.** On 18 December, two of the three stations closest to our Dwarka ground read 184 and 280.
- **Readings can be old.** A station can go quiet for hours and still show its last value.
- **The official AQI is a 24-hour average.** It includes last night's smog, so it can't tell you about this afternoon.

## What it does

1. **Gives one answer first**, such as "Practise today, 2 to 4 pm", with the expected AQI and its likely range.
2. **Shows the next 24 hours** against the Go, Light practice and Skip limits.
3. **Explains itself.** A map and table show which stations it used, how far away they are, how old their readings are and how much it trusts each one.
4. **Compares four grounds**, and only names a cleanest one when the gap is bigger than the likely range.

| Expected AQI | Answer |
|---|---|
| 0 to 100 | Go: full practice |
| 101 to 200 | Light practice: shorter session with breaks |
| Above 200 | Skip: train indoors |

We chose these limits for planning practice. They are not medical advice.

## How it works

![Architecture](architecture.svg)

**Trust score.** Each station gets a weight that falls with distance and with the age of its reading. A station that strongly disagrees with its neighbours, or sends an incomplete reading, counts for less. The estimate is the weighted average. Its range grows when stations are few, far away, old or in disagreement.

**Forecast.** Open-Meteo gives an hourly forecast, but the model is coarse and can read too high or too low. We compare it with live stations, correct it by the same ratio, and let that correction fade over the next hours. Then we look for the cleanest two hours in a row between 6 am and 6 pm.

## AWS services

| Service | What it does here |
|---|---|
| EventBridge | Starts the station fetcher every 15 minutes and the forecast fetcher every hour |
| Lambda | Three Python functions: fetch stations, fetch forecasts, work out the answer |
| DynamoDB | Stores readings, latest station values and forecasts, and deletes old readings and forecasts by itself |
| S3 | Keeps every raw file, so we can test our accuracy later |
| API Gateway | Connects the website to the answer function |
| Systems Manager Parameter Store | Keeps the data.gov.in key encrypted and out of the code |
| CloudWatch and X-Ray | Logs and traces for all three functions |
| Amplify Hosting | Builds and hosts the React website from GitHub |
| SAM | Describes the whole backend in one template |

There are no servers to manage: each function runs only when a schedule or a visitor needs it.

## Does it work?

We hid each station in turn, predicted it from the others, and compared the result with its real AQI. **This is an early result:** 230 predictions at 59 Delhi stations, but only 4 hours of data, from 10 am to 1 pm on 18 December.

| Method | Average error (AQI points) |
|---|---|
| Nearest station | 72.9 |
| Plain average of all stations within 25 km | 55.5 |
| Clear Air Window | 56.4 |

- Our error was 23% lower than using the nearest station (plausible range 9% to 34%).
- Compared with a plain average, we found no clear difference.
- Our range held the real value 84% of the time. We aimed for 80%.
- Correcting the raw forecast with live stations cut its error from 83 to 58 AQI points. We checked this on 24-hour averages.

**Why only 4 hours.** Our laptop collector stopped on the afternoon of 18 December. When we restarted it the next day, the government feed had stopped listing any Delhi stations. The app kept working from the forecast alone, widened its range and marked its answers as low confidence. Our AWS pipeline now saves the feed every 15 minutes, so the same test can run again on more data.

**What this does not prove.** The test covers one city on one winter day. It is too short to show that our distance and age settings beat a simple average. Stations publish 24-hour averages, so we could test our estimate of the official AQI, but not each hour of the forecast.

## What was hard

- **Two numbers that look like a contradiction.** The page could say "AQI 281" and "Go this afternoon" at once. One is a 24-hour average and the other an hourly forecast. We show both, label them and explain the gap.
- **Our first accuracy claim was too simple.** We beat the nearest station early on, then built a stricter test and found that a plain average did about as well for current AQI. So we stopped claiming to be the most accurate, and focused on honest ranges, the forecast and clear reasons.
- **Choosing a ground.** On 18 December, the best windows at all four grounds were within 10 AQI points of each other, far less than our margin of error. A ranking would have looked precise and meant nothing, so the page says "Too close to call".
- **Our main data source went quiet.** By 19 December the government feed had stopped listing every Delhi station. The app fell back to the forecast alone, with a wider range and a low confidence label, instead of showing old readings as if they were fresh.

## What we learned

- Saying "we're not sure" in a useful way takes as much design work as giving the answer.
- Test against the simplest method, not only the one you expect to beat.
- Start saving data on day one. You can't go back and collect yesterday.

## What's next

- Alerts when a clear window opens
- More cities and grounds, including ones that teams add themselves
- A longer test across the whole winter, then better distance and age settings

## Team

- **Dev Chokhawala:** data pipeline, estimator, API and AWS deployment
- **Parthiv Patel:** website, accuracy test, architecture diagram and demo

## Data and tools

- Station readings: CPCB through data.gov.in
- Forecasts: Open-Meteo (CC BY 4.0)
- Map and ground locations: © OpenStreetMap contributors
- Built with Python, React, Vite and Leaflet
- **AI tools:** we used Claude Code (Anthropic) for code, tests, planning, design and drafting this writeup, with design guidance from UI UX Pro Max and Taste Skill.

---

## Before submitting (delete this section)

- [ ] **Links:** add the YouTube link, then open it and the website (already filled in) in a private window
- [ ] **Accuracy numbers:** filled in from the 18 December data. If Delhi readings return in time, rerun `python backend/scripts/backtest.py` and update them here, in the README and in the demo script
- [ ] **Plain average line:** keep the wording that matches the report, even if it isn't in our favour
- [ ] **"What was hard", second point:** check it still matches the final result
- [ ] **AWS table:** remove anything that isn't live on the day
- [ ] **Team:** check the roles with Dev
- [ ] **Format:** compare with the hackathon's required questions and word limit
