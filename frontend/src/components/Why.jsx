import { ageLabel, shortName } from '../format.js';

const FLAGS = { partial: 'Incomplete reading', outlier: 'Disagrees with its neighbours' };

export function Reasons({ reasons }) {
  if (!reasons.length) return null;
  return (
    <ul className="reasons">
      {reasons.map((r) => <li key={r}>{r}</li>)}
    </ul>
  );
}

export function StationTable({ stations }) {
  if (!stations.length) return <p>No station within 25 km has reported in the last 24 hours.</p>;
  const top = Math.max(...stations.map((s) => s.weight), 0.0001);
  return (
    <div className="table-scroll" tabIndex={0} role="region" aria-label="Stations used">
      <table className="stations">
        <thead>
          <tr>
            <th scope="col">Station</th><th scope="col">Distance</th><th scope="col">Reading age</th>
            <th scope="col">24-hour AQI</th><th scope="col">Trust</th>
          </tr>
        </thead>
        <tbody>
          {stations.map((s) => (
            <tr key={s.id}>
              <th scope="row">
                {shortName(s.name)}
                {s.flags?.map((f) => <em key={f}>{FLAGS[f] ?? f}</em>)}
              </th>
              <td>{s.distanceKm.toFixed(1)} km</td>
              <td>{ageLabel(s.ageMin)}</td>
              <td>{s.aqi}</td>
              <td>
                <span className="trust">
                  <span className="trust-track"><i style={{ width: `${(s.weight / top) * 100}%` }} /></span>
                  {s.weight.toFixed(2)}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
