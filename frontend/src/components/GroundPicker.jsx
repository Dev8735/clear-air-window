import Mark from './Mark.jsx';
import { VERDICTS, compareGrounds, dayLabel, rankGrounds, spanLabel } from '../format.js';

const listNames = new Intl.ListFormat('en', { type: 'conjunction' });

function summary(result) {
  if (!result) return null;
  const { leader, tied, verdict } = result;
  if (verdict === 'clear') return `${leader.name} looks clearly cleaner in its best window.`;
  if (verdict === 'tie') {
    return 'Too close to call. The gaps are smaller than our margin of error, so pick the ground that is easiest to reach.';
  }
  return `${listNames.format([leader, ...tied].map((g) => g.name))} are too close to call. The rest look worse.`;
}

/** Only shown with two or more grounds: compare them and switch. */
export default function GroundPicker({ grounds, selectedId, onSelect }) {
  if (grounds.length < 2) return null;
  const answer = summary(compareGrounds(grounds));
  return (
    <section className="wrap block" aria-labelledby="grounds-title">
      <div className="block-head">
        <h2 id="grounds-title">Compare grounds</h2>
        {answer && <p className="grounds-answer">{answer}</p>}
        <p>Each ground’s best two hours, lowest estimate first. Pick one to see its forecast.</p>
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
