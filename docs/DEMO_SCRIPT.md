# Demo video script

Target: **2 min 40 s** (limit 3 min). Fill in every `[bracket]` on recording day, then read it aloud once with a timer.

| Time | On screen | Say |
|---|---|---|
| 0:00 | Website on a phone, top of the page | It's December in Delhi, and our team wants to practise. The question is simple: when can we play without breathing in the worst of the smog? |
| 0:12 | Map, close on the ground and its stations | You could check the nearest station. But look at this ground. The two closest stations, both about three kilometres away, say `[345]` and `[184]`. Which one do you trust? |
| 0:27 | Scroll to the coloured verdict | Clear Air Window gives the captain one answer. `[Practise today, 2 to 4 pm.]` The expected AQI is `[58]`, likely between `[29 and 87]`. |
| 0:42 | Point at "This hour" and "Official AQI" | The official AQI says `[281]`, but that's an average of the past 24 hours, including last night. So we show this hour separately. |
| 0:54 | 24-hour chart, click two or three hours | Here are the next 24 hours. Each bar is the likely range, not just one number. Green is go, amber is light practice, red is skip. When we're not sure, we say so. |
| 1:11 | "Why this answer", map lines, trust table | And we show why. Closer stations with fresher readings count more, so their lines are thicker. If a station disagrees with its neighbours, we trust it less. |
| 1:27 | Architecture diagram | It all runs on AWS, with no servers to manage. EventBridge starts one Lambda every 15 minutes for live station readings, and another every hour for the forecast. |
| 1:41 | AWS console: Lambda functions, then a DynamoDB table with fresh items | Here they are running. The readings land in DynamoDB, and the raw files go to S3. |
| 1:53 | Console: API Gateway, then Amplify | When a captain opens the site, API Gateway calls a third Lambda, which works out the answer. Amplify hosts the website. |
| 2:05 | Accuracy chart from `docs/backtest/chart.svg` | Does it work? We hid each station and predicted it from the others. In an early test, with 230 predictions over 4 hours, our error was 23 percent lower than using the nearest station. And our range held the real value 84 percent of the time. |
| 2:24 | Back to the verdict on the phone | Next, we want to add more cities and send alerts when a clear window opens. |
| 2:32 | Title card: Clear Air Window, site link, both names | Clear Air Window. Know when to play, and how sure we are. |

## If the day changes the answer
- **Verdict is Light practice:** read the headline as shown and add: "So we keep it short and take breaks."
- **Verdict is Skip:** "Today the answer is skip. Even the cleanest two hours are too polluted, so we train indoors." This is a good demo too: it shows the app doesn't force a yes.
- **The nearby stations agree today:** pick another ground where they differ. If none do, say: "These stations agree today, so the range is narrower. On other days they can be far apart." Check the range really is narrower first.

## Where the numbers come from
| Bracket | Source |
|---|---|
| Station values, verdict, AQI, range | The live site at the moment you record. Say what is on screen. |
| 230 predictions, 4 hours | Top of `docs/backtest/report.md` |
| 23 percent | "Ours, current settings ... less error than the nearest station" in the same report |
| 84 percent | "The ± range held the real value" in the same report |

Always say "early test" while the report still has its "Early result" note.

## Claims to avoid
- **"Most accurate" or "better than an average".** So far we are level with a plain average. The chart shows that bar too, so be ready for the question: "Yes, for AQI right now a plain average does as well. What we add is an honest range, hour-by-hour forecasts and a clear reason."
- **"28% more accurate"** from the early README test. Use the backtest number above.
- **"Safe to play".** Say "cleaner" or "expected AQI". The site is planning guidance, not medical advice.

## Before you record
- [ ] `sam deploy` done and both fetchers have run on schedule at least twice
- [ ] Website live on Amplify with `VITE_API_URL` set, and the top bar says "Updated", not "Sample data"
- [ ] Pick the ground to film. Dwarka Sector 11 works well: its nearby stations disagree
- [ ] Accuracy numbers match `docs/backtest/report.md`
- [ ] Console tabs already open: Lambda, DynamoDB items, S3, API Gateway, Amplify
- [ ] **Hide private details:** AWS account ID, email, billing page, API key in Parameter Store
- [ ] Browser zoom at 125%, notifications off, bookmarks bar hidden

## Recording tips
- Record each row as its own clip, then join them. A mistake then costs one clip, not the whole take.
- Record voice separately if the room is noisy. Add captions, since many judges watch on mute.
- If AWS breaks on the day, use clips recorded earlier. Never show the sample data as if it were live.
- Upload to YouTube and check the link in a private window.
