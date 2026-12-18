// The API and the saved sample return the same shapes, so the UI never cares which it got.
const BASE = (import.meta.env.VITE_API_URL || '').trim().replace(/\/+$/, '');
const TIMEOUT_MS = 15000;

export const hasApi = Boolean(BASE);

async function getJson(path, signal, cache = 'default') {
  const limit = AbortSignal.timeout(TIMEOUT_MS);
  const res = await fetch(`${BASE}${path}`, {
    cache,
    signal: signal ? AbortSignal.any([signal, limit]) : limit,
  });
  if (!res.ok) throw new Error(`The air-quality service answered with error ${res.status}.`);
  return res.json();
}

/**
 * Every ground with its windows. One failing ground must not hide the others.
 * The API lets browsers cache answers for 5 minutes; `fresh` skips that cache.
 */
export async function loadGrounds(signal, fresh = false) {
  const cache = fresh ? 'reload' : 'default';
  // Never reuse a cached list: after a deploy it can name grounds that no longer exist.
  const grounds = await getJson('/grounds', signal, 'no-cache');
  const results = await Promise.allSettled(
    grounds.map((g) => getJson(`/grounds/${encodeURIComponent(g.id)}/windows`, signal, cache)),
  );
  const loaded = grounds.map((g, i) => ({ ...g, windows: results[i].value ?? null }));
  if (grounds.length && loaded.every((g) => !g.windows)) throw results[0].reason;
  return loaded;
}

export function loadStations(ground, signal) {
  return getJson(`/stations?lat=${ground.lat}&lon=${ground.lon}&radiusKm=25`, signal);
}

export async function loadSample() {
  const [grounds, windows, stations] = await Promise.all([
    import('./sample/grounds.json'),
    import('./sample/windows.json'),
    import('./sample/stations.json'),
  ]);
  return {
    grounds: grounds.default.map((g) => ({ ...g, windows: windows.default[g.id] ?? null })),
    stations: stations.default,
  };
}
