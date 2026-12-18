import Mark from './Mark.jsx';
import { VERDICTS, dayLabel, labelFor, spanLabel, windowDetails } from '../format.js';

const SURE = { high: 'High confidence', medium: 'Medium confidence', low: 'Low confidence' };

function headline(best, now) {
  if (!best) return 'No practice slot to suggest yet';
  if (best.label === 'skip') return 'Skip outdoor practice';
  const when = `${dayLabel(best.start, now)}, ${spanLabel(best.start, best.end)}`;
  return `${best.label === 'go' ? 'Practise' : 'Light practice'} ${when}`;
}

function advice(best, now, hasSlots, hasReading) {
  if (!best) {
    return hasSlots
      ? 'There are no two clear hours in a row between 6 am and 6 pm in this forecast.'
      : `The hourly forecast for this ground has not arrived.${
        hasReading ? ' You can still see the official reading below.' : ' No nearby station is reporting either, so try again later.'}`;
  }
  if (best.label === 'skip') {
    return `Even the cleanest two hours, ${dayLabel(best.start, now)} ${spanLabel(best.start, best.end)}, are expected to be above 200. Train indoors.`;
  }
  const worst = labelFor(best.range?.[1]);
  const base = 'These are the cleanest two hours between 6 am and 6 pm.';
  if (worst && worst !== best.label) {
    return `${base} The air could still reach ${best.range[1]}, which would mean ${
      worst === 'skip' ? 'skipping practice' : 'light practice only'}, so check again before you leave.`;
  }
  if (best.confidence === 'low') return `${base} Our confidence is low, so check again before you leave.`;
  return base;
}

function Fact({ title, aqi, range, label, children }) {
  return (
    <div className="fact">
      <dt>{title}</dt>
      <dd>
        <span className="fact-value">{aqi == null ? 'No reading' : `AQI ${aqi}`}</span>
        {range && <span className="fact-range">likely {range[0]} to {range[1]}</span>}
        {label && <span className="fact-label"><Mark label={label} size={18} /> {VERDICTS[label].word}</span>}
        {children && <span className="fact-note">{children}</span>}
      </dd>
    </div>
  );
}

export default function Verdict({ ground, windows }) {
  const now = windows.generatedAt;
  const best = windowDetails(windows);
  const current = windows.slots[0];
  const official = windows.now;
  return (
    <section className={`verdict verdict-${best?.label ?? 'none'}`} aria-labelledby="verdict-title">
      <div className="wrap">
        <p className="verdict-ground">{ground.name}{ground.city ? `, ${ground.city}` : ''}</p>
        <h1 id="verdict-title">{headline(best, now)}</h1>
        <p className="verdict-advice">{advice(best, now, windows.slots.length > 0, official.aqi != null)}</p>
        <dl className="facts">
          {best && (
            <Fact title="In that window" aqi={best.aqi} range={best.range} label={best.label}>
              {SURE[best.confidence]}
            </Fact>
          )}
          {current && (
            <Fact title="This hour" aqi={current.aqi} range={current.range} label={current.label}>
              {SURE[current.confidence]}
            </Fact>
          )}
          <Fact title="Official AQI, past 24 hours" aqi={official.aqi} range={official.range}
            label={current ? null : official.label}>
            {official.aqi != null && 'An average that includes last night, so it can be far from this hour.'}
          </Fact>
        </dl>
      </div>
    </section>
  );
}
