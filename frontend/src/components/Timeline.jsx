import { useEffect, useRef, useState } from 'react';
import Mark from './Mark.jsx';
import {
  VERDICTS, chartMax, dayLabel, hourLabel, isPracticeHour, spanLabel,
} from '../format.js';

const cap = (s) => s[0].toUpperCase() + s.slice(1);

function Readout({ slot, now }) {
  return (
    <div className="readout" aria-live="polite">
      <p className="readout-time">{cap(dayLabel(slot.start, now))}, {hourLabel(slot.start)}</p>
      <p className="readout-main">
        <Mark label={slot.label} size={22} />
        <strong>{VERDICTS[slot.label].word}</strong>
        <span>AQI {slot.aqi}, likely {slot.range[0]} to {slot.range[1]}</span>
      </p>
      <p className="readout-weather">
        {slot.windKmh != null && <span>Wind {Math.round(slot.windKmh)} km/h</span>}
        {slot.blhM != null && <span>Smog can rise to {Math.round(slot.blhM)} m (higher is better)</span>}
        {!isPracticeHour(slot.start) && <span>Outside practice hours</span>}
      </p>
    </div>
  );
}

export default function Timeline({ windows }) {
  const { slots, best, generatedAt: now } = windows;
  const inBest = (s) => best && Date.parse(s.start) >= Date.parse(best.start) && Date.parse(s.start) < Date.parse(best.end);
  const [chosen, setChosen] = useState(null);
  const [hovered, setHovered] = useState(null); // mouse only: preview without choosing
  const scroller = useRef(null);
  const buttons = useRef([]);

  const found = slots.findIndex((s) => s.start === chosen);
  const selected = found >= 0 ? found : Math.max(0, slots.findIndex(inBest));

  // On phones the chart scrolls sideways: bring the best window into view first.
  const bestStart = best?.start;
  useEffect(() => {
    const box = scroller.current;
    const target = box?.querySelector('[data-best]');
    if (target) box.scrollLeft = target.offsetLeft - box.clientWidth / 2 + target.offsetWidth;
  }, [bestStart]);

  const max = chartMax(slots);
  const pct = (v) => `${(Math.min(v, max) / max) * 100}%`;

  function onKeyDown(e) {
    const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key];
    let next = step ? selected + step : e.key === 'Home' ? 0 : e.key === 'End' ? slots.length - 1 : null;
    if (next == null) return;
    e.preventDefault();
    next = (next + slots.length) % slots.length;
    setChosen(slots[next].start);
    buttons.current[next]?.focus();
  }

  return (
    <section className="wrap block" aria-labelledby="timeline-title">
      <div className="block-head">
        <h2 id="timeline-title">Next 24 hours</h2>
        <p>Each bar is the likely range and the mark is our best estimate. Pick an hour for details.</p>
      </div>

      <Readout slot={slots.find((s) => s.start === hovered) ?? slots[selected]} now={now} />

      <div className="chart">
        <div className="chart-axis" aria-hidden="true">
          {[0, 100, 200, 300, 400, 500].filter((v) => v <= max).map((v) => (
            <span key={v} style={{ bottom: pct(v) }}>{v}</span>
          ))}
          <b style={{ bottom: pct(50) }}>Go</b>
          <b style={{ bottom: pct(150) }}>Light</b>
          <b style={{ bottom: pct(250) }}>Skip</b>
        </div>
        <div className="chart-scroll" ref={scroller}>
          <div className="chart-plot" style={{ '--cols': slots.length }}
            role="radiogroup" aria-label="Hour by hour forecast" onKeyDown={onKeyDown}>
            <div className="zones" aria-hidden="true">
              <i style={{ bottom: 0 }} />
              <i style={{ bottom: pct(100) }} />
              <i style={{ bottom: pct(200) }} />
            </div>
            {slots.map((s, i) => {
              const newDay = i > 0 && dayLabel(s.start, now) !== dayLabel(slots[i - 1].start, now);
              return (
                <button key={s.start} type="button" role="radio" aria-checked={i === selected}
                  ref={(el) => { buttons.current[i] = el; }}
                  tabIndex={i === selected ? 0 : -1}
                  data-best={inBest(s) ? best.label : undefined}
                  className={`hour${isPracticeHour(s.start) ? '' : ' hour-off'}`}
                  onClick={() => setChosen(s.start)}
                  onPointerEnter={(e) => { if (e.pointerType === 'mouse') setHovered(s.start); }}
                  onPointerLeave={() => setHovered(null)}
                  aria-label={`${cap(dayLabel(s.start, now))} ${hourLabel(s.start)}: ${VERDICTS[s.label].word}, AQI ${s.aqi}, likely ${s.range[0]} to ${s.range[1]}${inBest(s) ? ', best window' : ''}`}>
                  <span className="hour-plot">
                    <span className={`range range-${s.label}`}
                      style={{ bottom: pct(s.range[0]), height: pct(s.range[1] - s.range[0]) }} />
                    <span className="point" style={{ bottom: pct(s.aqi) }}><Mark label={s.label} size={18} /></span>
                  </span>
                  <span className="hour-label">
                    {i === 0 ? 'Now' : hourLabel(s.start)}
                    {newDay && <em>{cap(dayLabel(s.start, now))}</em>}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      </div>

      <p className="chart-note">
        {best && <span><b className="swatch" data-best={best.label} /> Best window, {spanLabel(best.start, best.end)}</span>}
        <span><b className="swatch swatch-off" /> Outside practice hours (6 am to 6 pm)</span>
      </p>

      <details className="as-table">
        <summary>Show the hours as a table</summary>
        <div className="table-scroll">
          <table>
            <thead><tr><th scope="col">Time</th><th scope="col">Verdict</th><th scope="col">AQI</th><th scope="col">Likely range</th><th scope="col">Confidence</th></tr></thead>
            <tbody>
              {slots.map((s) => (
                <tr key={s.start}>
                  <th scope="row">{cap(dayLabel(s.start, now))}, {hourLabel(s.start)}</th>
                  <td>{VERDICTS[s.label].word}</td><td>{s.aqi}</td>
                  <td>{s.range[0]} to {s.range[1]}</td><td>{cap(s.confidence)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  );
}
