# Hide-a-station backtest

Generated 18 Dec 2026, 11:45 IST. 115 predictions, 59 stations, 2 different hours (2026-12-18T10:00 to 2026-12-18T11:00).

> **Early result.** Only 2 hours of data. Hours next to each other look alike, so do not quote these numbers as final.

We hide one station, predict it from the others, and compare with its real AQI. Lower error is better.

| Method | Average error (AQI) | Median error |
|---|---|---|
| Nearest station | 78.7 | 55 |
| Plain average | 56.9 | 60.4 |
| Ours, current settings | 57.8 | 59 |
| Ours, tuned | 57.7 | 60 |

## What it says

- Ours, current settings: 27% less error than the nearest station (plausible +14% to +36%); no clear difference from a plain average (-2%, plausible -6% to +3%).
- Ours, tuned: 27% less error than the nearest station (plausible +12% to +37%); no clear difference from a plain average (-2%, plausible -5% to +1%).
- The ± range held the real value 83% of the time (target 80%). To hit the target, multiply its width by 0.98.
- Tuned distance setting per fold: 40 km, 8 km, 40 km, 8 km, 40 km (now 5 km).

| Distance setting (km) | 2 | 3 | 5 | 8 | 12 | 20 | 40 |
|---|---|---|---|---|---|---|---|
| Average error | 61.7 | 59.5 | 57.8 | 57.2 | 57.2 | 57.0 | 56.9 |

## Does reading age matter?

Not enough hours collected yet to test this.

## Forecast correction and range

Checked on 24-hour averages, because that is what stations publish. It does not test the hour-by-hour swings.

| Looking ahead | Cases | Error, corrected | Error, raw model | Range held the value | Range width needed | Confidence labels |
|---|---|---|---|---|---|---|
| same hour | 115 | 59.6 | 78.7 | 96% | x0.74 | 115 low |
| 1 to 6 h ahead | 56 | 60.8 | 82.5 | 95% | x0.82 | 56 low |

## How to read this

- The tuned version picked its settings on some stations, then scored on others (too few hours to also split by time).
- "Plausible" is a 95% interval from resampling stations.
- The data covers one city over a short winter period.
- Re-run: `python backend/scripts/backtest.py`
