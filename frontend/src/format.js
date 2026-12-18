// Pure helpers: times are always shown in India time, whatever the visitor's device says.
const TZ = 'Asia/Kolkata';
const hourFmt = new Intl.DateTimeFormat('en-US', { timeZone: TZ, hour: 'numeric', hour12: true });
const hour24Fmt = new Intl.DateTimeFormat('en-GB', { timeZone: TZ, hour: '2-digit', hourCycle: 'h23' });
const dayKeyFmt = new Intl.DateTimeFormat('en-CA', { timeZone: TZ });
const clockFmt = new Intl.DateTimeFormat('en-US', { timeZone: TZ, hour: 'numeric', minute: '2-digit', hour12: true });
const dateFmt = new Intl.DateTimeFormat('en-GB', { timeZone: TZ, day: 'numeric', month: 'short' });

export const PRACTICE_START = 6; // same practice hours as backend estimator.Params
export const PRACTICE_END = 18;

export const VERDICTS = {
  go: { word: 'Go', meaning: 'Full practice', limit: 'AQI 0 to 100' },
  light: { word: 'Light practice', meaning: 'Shorter session with breaks', limit: 'AQI 101 to 200' },
  skip: { word: 'Skip', meaning: 'Train indoors', limit: 'AQI above 200' },
};

export const labelFor = (aqi) => (aqi == null ? null : aqi <= 100 ? 'go' : aqi <= 200 ? 'light' : 'skip');

const lower = (s) => s.replace(/\s/g, ' ').toLowerCase();
export const hourLabel = (t) => lower(hourFmt.format(new Date(t)));
export const clockLabel = (t) => lower(clockFmt.format(new Date(t)));
export const dateLabel = (t) => dateFmt.format(new Date(t));
export const hourOf = (t) => Number(hour24Fmt.format(new Date(t)));
export const isPracticeHour = (t) => hourOf(t) >= PRACTICE_START && hourOf(t) < PRACTICE_END;

/** "2 to 4 pm", "11 am to 1 pm" */
export function spanLabel(start, end) {
  const a = hourLabel(start);
  const b = hourLabel(end);
  return a.slice(-2) === b.slice(-2) ? `${a.slice(0, -3)} to ${b}` : `${a} to ${b}`;
}

const dayNumber = (t) => Date.parse(dayKeyFmt.format(new Date(t))) / 86400000;

/** "today" / "tomorrow", counted from when the answer was generated. */
export function dayLabel(t, now) {
  const diff = dayNumber(t) - dayNumber(now);
  return diff === 0 ? 'today' : diff === 1 ? 'tomorrow' : dateLabel(t);
}

export function ageLabel(minutes) {
  if (minutes < 90) return `${minutes} min`;
  const hours = Math.round(minutes / 60);
  return `${hours} hours`;
}

export const shortName = (name) => (name || 'Unnamed station').split(',')[0].trim();

/** The hours inside the best window, and the widest range they cover. */
export function windowDetails(windows) {
  const { best, slots = [] } = windows;
  if (!best) return null;
  const from = Date.parse(best.start);
  const to = Date.parse(best.end);
  const hours = slots.filter((s) => Date.parse(s.start) >= from && Date.parse(s.start) < to);
  const ranges = hours.map((s) => s.range).filter(Boolean);
  const order = ['high', 'medium', 'low'];
  return {
    ...best,
    range: ranges.length
      ? [Math.min(...ranges.map((r) => r[0])), Math.max(...ranges.map((r) => r[1]))]
      : null,
    confidence: hours.length
      ? hours.reduce((worst, s) => (order.indexOf(s.confidence) > order.indexOf(worst) ? s.confidence : worst), 'high')
      : 'low',
  };
}

/** Cleanest ground first; grounds with no forecast go last. */
export function rankGrounds(grounds) {
  const aqi = (g) => g.windows?.best?.aqi ?? Infinity;
  return [...grounds].sort((a, b) => (aqi(a) === aqi(b) ? 0 : aqi(a) - aqi(b)));
}

/**
 * Can we really name a cleanest ground? A ground ties with the leader when its estimate
 * sits inside the leader's likely range: the gap is then smaller than our margin of error.
 */
export function compareGrounds(grounds) {
  const ranked = rankGrounds(grounds).filter((g) => g.windows?.best);
  if (ranked.length < 2) return null;
  const [leader, ...rest] = ranked;
  const range = windowDetails(leader.windows).range;
  const tied = range ? rest.filter((g) => g.windows.best.aqi <= range[1]) : rest;
  return { leader, tied, verdict: !tied.length ? 'clear' : tied.length === rest.length ? 'tie' : 'partial' };
}

/** Top of the chart: the next hundred above the data, and never below 300 so all three zones show. */
export const chartMax = (slots) =>
  Math.max(300, Math.ceil(Math.max(0, ...slots.map((s) => s.range?.[1] ?? s.aqi)) / 100) * 100);
