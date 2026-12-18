import { Suspense, lazy, useCallback, useEffect, useRef, useState } from 'react';
import { hasApi, loadGrounds, loadSample, loadStations } from './api.js';
import { clockLabel, dateLabel, rankGrounds } from './format.js';
import GroundPicker from './components/GroundPicker.jsx';
import Timeline from './components/Timeline.jsx';
import Verdict from './components/Verdict.jsx';
import { Reasons, StationTable } from './components/Why.jsx';

const StationMap = lazy(() => import('./components/StationMap.jsx'));
const REFRESH_MS = 5 * 60 * 1000; // same as the API's cache time
const groundFromUrl = () => new URLSearchParams(window.location.search).get('ground');

export default function App() {
  const [data, setData] = useState(null); // { source: 'live' | 'sample', grounds, stations? }
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [chosenId, setChosenId] = useState(groundFromUrl);
  const [nearby, setNearby] = useState({ id: null, list: [] });
  const request = useRef(null);

  const showSample = useCallback(async () => {
    request.current?.abort();
    setBusy(false);
    const sample = await loadSample();
    setData({ source: 'sample', ...sample });
    setError(null);
  }, []);

  const refresh = useCallback(async (fresh = true) => {
    request.current?.abort();
    const ctrl = new AbortController();
    request.current = ctrl;
    setBusy(true);
    try {
      const grounds = await loadGrounds(ctrl.signal, fresh);
      if (ctrl.signal.aborted) return;
      setData({ source: 'live', grounds });
      setError(null);
    } catch (err) {
      if (!ctrl.signal.aborted) setError(err); // keep whatever is already on screen
    } finally {
      if (!ctrl.signal.aborted) setBusy(false);
    }
  }, []);

  useEffect(() => {
    if (hasApi) refresh(false); else showSample();
    return () => request.current?.abort();
  }, [refresh, showSample]);

  const live = data?.source !== 'sample';
  useEffect(() => {
    if (!hasApi || !live) return undefined;
    const timer = setInterval(() => { if (!document.hidden) refresh(); }, REFRESH_MS);
    return () => clearInterval(timer);
  }, [live, refresh]);

  const grounds = data?.grounds ?? [];
  const usable = grounds.filter((g) => g.windows);
  const ground = usable.find((g) => g.id === chosenId) ?? rankGrounds(usable)[0] ?? null;
  const generatedAt = ground?.windows.generatedAt;

  useEffect(() => {
    if (!ground || data.source === 'sample') return undefined;
    const ctrl = new AbortController();
    loadStations(ground, ctrl.signal)
      .then((list) => setNearby({ id: ground.id, list }))
      .catch(() => {}); // the stations in use still show from the windows answer
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ground?.id, generatedAt, data?.source]);

  function choose(id) {
    setChosenId(id);
    const url = new URL(window.location.href);
    url.searchParams.set('ground', id);
    window.history.replaceState(null, '', url);
    window.scrollTo({ top: 0, behavior: 'auto' });
  }

  const stations = data?.source === 'sample' ? data.stations : nearby.id === ground?.id ? nearby.list : [];

  return (
    <>
      <a className="skip-link" href="#main">Skip to the forecast</a>
      <header className="top">
        <div className="wrap top-row">
          <span className="brand">Clear Air Window</span>
          {ground && (
            <span className="updated">
              {data.source === 'sample'
                ? `Sample data from ${dateLabel(generatedAt)}, ${clockLabel(generatedAt)}`
                : `Updated ${clockLabel(generatedAt)}`}
              {hasApi && (
                <button type="button" onClick={() => refresh()} disabled={busy}>
                  {busy ? 'Loading' : data.source === 'sample' ? 'Try live data' : 'Refresh'}
                </button>
              )}
            </span>
          )}
        </div>
      </header>

      {error && data && (
        <p className="notice" role="status">
          <span className="wrap">Could not refresh. You are still seeing {data.source === 'sample' ? 'the sample' : `data from ${clockLabel(generatedAt)}`}.</span>
        </p>
      )}

      <main id="main">
        {!data && !error && (
          <div className="wrap state" role="status"><h1>Checking the air</h1><p>Loading the latest station readings.</p></div>
        )}
        {!data && error && (
          <div className="wrap state" role="alert">
            <h1>Could not load the air data</h1>
            <p>The service did not answer. Check your connection and try again, or look around with saved sample data.</p>
            <p className="state-actions">
              <button type="button" className="button" onClick={() => refresh()} disabled={busy}>{busy ? 'Loading' : 'Try again'}</button>
              <button type="button" className="button button-quiet" onClick={showSample}>Show sample data</button>
            </p>
          </div>
        )}
        {data && !ground && (
          <div className="wrap state"><h1>No grounds yet</h1><p>Add your grounds to backend/src/config/grounds.json and deploy again.</p></div>
        )}
        {ground && (
          <>
            <Verdict ground={ground} windows={ground.windows} />
            <GroundPicker grounds={grounds} selectedId={ground.id} onSelect={choose} />
            {ground.windows.slots.length > 0 && <Timeline key={ground.id} windows={ground.windows} />}
            <section className="wrap block why" aria-labelledby="why-title">
              <div className="why-text">
                <h2 id="why-title">Why this answer</h2>
                <Reasons reasons={ground.windows.reasons} />
              </div>
              <figure className="why-map">
                <Suspense fallback={<div className="map map-loading">Loading the map</div>}>
                  <StationMap ground={ground} used={ground.windows.stationsUsed} stations={stations} />
                </Suspense>
                <figcaption>
                  Thicker lines mean we trust that station more. Numbers are 24-hour AQI. Stations fade as their readings get older.
                </figcaption>
              </figure>
              <div className="why-table">
                <h3>Stations we trust most</h3>
                <p>Close stations with fresh readings score higher. A perfect score is 1.00.</p>
                <StationTable stations={ground.windows.stationsUsed} />
              </div>
            </section>
          </>
        )}
      </main>

      <footer className="foot">
        <div className="wrap">
          <p>This is planning guidance, not medical advice. Follow official health advisories, and stop if anyone has trouble breathing.</p>
          <p>
            Station readings: CPCB through <a href="https://data.gov.in">data.gov.in</a>. Forecast:{' '}
            <a href="https://open-meteo.com">Open-Meteo</a> (CC BY 4.0).
          </p>
        </div>
      </footer>
    </>
  );
}
