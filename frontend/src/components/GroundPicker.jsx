import Mark from './Mark.jsx';
import { VERDICTS, dayLabel, rankGrounds, spanLabel } from '../format.js';

/** Only shown with two or more grounds: compare them and switch. */
export default function GroundPicker({ grounds, selectedId, onSelect }) {
  if (grounds.length < 2) return null;
  return (
    <section className="wrap block" aria-labelledby="grounds-title">
      <div className="block-head">
        <h2 id="grounds-title">Compare grounds</h2>
        <p>Cleanest first. Pick one to see its forecast.</p>
      </div>
      <ul className="grounds">
        {rankGrounds(grounds).map((g) => {
          const best = g.windows?.best;
          return (
            <li key={g.id}>
              <button type="button" aria-pressed={g.id === selectedId} disabled={!g.windows} onClick={() => onSelect(g.id)}>
                <span className="grounds-name">{g.name}</span>
                {best ? (
                  <>
                    <span className="grounds-when">{dayLabel(best.start, g.windows.generatedAt)}, {spanLabel(best.start, best.end)}</span>
                    <span className="grounds-aqi">AQI {best.aqi}</span>
                    <span className="grounds-verdict"><Mark label={best.label} /> {VERDICTS[best.label].word}</span>
                  </>
                ) : <span className="grounds-when">{g.windows ? 'No forecast yet' : 'Could not load this ground'}</span>}
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
