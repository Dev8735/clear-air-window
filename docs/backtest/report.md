# Hide-a-station backtest

Generated 20 Dec 2026, 00:30 IST. 230 predictions, 59 stations, 4 different hours (2026-12-18T10:00 to 2026-12-18T13:00).

> **Early result.** Only 4 hours of data. Hours next to each other look alike, so do not quote these numbers as final.

We hide one station, predict it from the others, and compare with its real AQI. Lower error is better.

| Method | Average error (AQI) | Median error |
|---|---|---|
| Nearest station | 72.9 | 56.0 |
| Plain average | 55.5 | 59.5 |
| Ours, current settings | 56.4 | 55.0 |
| Ours, tuned | 55.3 | 56.5 |

## What it says

- Ours, current settings: 23% less error than the nearest station (plausible +9% to +34%); no clear difference from a plain average (-2%, plausible -7% to +4%).
- Ours, tuned: 24% less error than the nearest station (plausible +10% to +36%); no clear difference from a plain average (+0%, plausible -3% to +3%).
- The ± range held the real value 84% of the time (target 80%). To hit the target, multiply its width by 0.92.
- Tuned distance setting per fold: 40 km, 40 km, 40 km, 40 km, 40 km (now 5 km).

| Distance setting (km) | 2 | 3 | 5 | 8 | 12 | 20 | 40 |
|---|---|---|---|---|---|---|---|
| Average error | 59.9 | 58.0 | 56.4 | 55.8 | 55.7 | 55.4 | 55.3 |

## Does reading age matter?

115 predictions with imitated outages: half the stations were put back to their own real reading from 2 to 8 hours earlier.

| Freshness setting (h) | 1.0 | 2.0 | 4.0 | 8.0 | 16.0 | ignore age |
|---|---|---|---|---|---|---|
| Average error | 56.2 | 55.7 | 55.4 | 55.3 | 55.2 | 55.2 |

## Forecast correction and range

Checked on 24-hour averages, because that is what stations publish. It does not test the hour-by-hour swings.

| Looking ahead | Cases | Error, corrected | Error, raw model | Range held the value | Range width needed | Confidence labels |
|---|---|---|---|---|---|---|
| same hour | 230 | 58.0 | 82.6 | 96% | x0.68 | 230 low |
| 1 to 6 h ahead | 336 | 59.9 | 86.3 | 92% | x0.82 | 336 low |

## How to read this

- The tuned version picked its settings on some stations, then scored on others (too few hours to also split by time).
- "Plausible" is a 95% interval from resampling stations.
- The data covers one city over a short winter period.
- Re-run: `python backend/scripts/backtest.py`
