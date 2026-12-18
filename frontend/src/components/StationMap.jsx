import { useEffect, useMemo } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { MapContainer, Marker, Polyline, Popup, TileLayer, useMap } from 'react-leaflet';
import { VERDICTS, ageLabel, labelFor, shortName } from '../format.js';

// Fresh readings are solid; they fade to 35% by six hours old.
const fade = (ageMin) => Math.max(0.35, 1 - (ageMin / 360) * 0.65);

const groundIcon = L.divIcon({
  className: 'pin-ground',
  html: '<svg width="34" height="42" viewBox="0 0 34 42" aria-hidden="true"><path d="M17 41C17 41 32 26 32 16A15 15 0 0 0 2 16C2 26 17 41 17 41Z"/><rect x="10" y="8" width="3" height="15" rx="1.5"/><rect x="15.5" y="8" width="3" height="15" rx="1.5"/><rect x="21" y="8" width="3" height="15" rx="1.5"/></svg>',
  iconSize: [34, 42], iconAnchor: [17, 41], popupAnchor: [0, -38],
});

const stationIcon = (aqi, ageMin, used) => {
  const size = used ? [44, 26] : [16, 16];
  return L.divIcon({
    className: `pin pin-${labelFor(aqi)} ${used ? 'pin-used' : 'pin-other'}`,
    html: `<i style="opacity:${fade(ageMin)}"></i>${used ? `<b>${Number(aqi)}</b>` : ''}`,
    iconSize: size, iconAnchor: [size[0] / 2, size[1] / 2],
  });
};

function Fit({ ground, used }) {
  const map = useMap();
  const key = [ground.id, ...used.map((s) => s.id)].join();
  useEffect(() => {
    const points = [[ground.lat, ground.lon], ...used.map((s) => [s.lat, s.lon])];
    const fit = () => {
      map.invalidateSize();
      const pad = map.getSize().x < 500 ? 22 : 44;
      if (points.length > 1) map.fitBounds(points, { padding: [pad, pad], maxZoom: 14, animate: false });
      else map.setView(points[0], 12, { animate: false });
    };
    fit();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, key]);
  return null;
}

export default function StationMap({ ground, used, stations }) {
  const usedIds = useMemo(() => new Set(used.map((s) => s.id)), [used]);
  const others = stations.filter((s) => !usedIds.has(s.id) && s.aqi != null);
  const top = Math.max(...used.map((s) => s.weight), 0.0001);
  const here = [ground.lat, ground.lon];
  return (
    // One-finger drag is off on touch screens so the page still scrolls; pinch moves the map.
    <MapContainer className="map" center={here} zoom={12} scrollWheelZoom={false} dragging={!L.Browser.mobile}>
      <TileLayer url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" maxZoom={19}
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' />
      <Fit ground={ground} used={used} />
      {used.map((s) => (
        <Polyline key={s.id} positions={[here, [s.lat, s.lon]]} interactive={false}
          pathOptions={{ color: '#15211D', weight: 1 + 6 * (s.weight / top), opacity: 0.55 }} />
      ))}
      {others.map((s) => (
        <Marker key={s.id} position={[s.lat, s.lon]} icon={stationIcon(s.aqi, s.ageMin, false)}
          keyboard={false} zIndexOffset={-500}>
          <Popup><StationPopup s={s} /></Popup>
        </Marker>
      ))}
      {used.map((s) => (
        <Marker key={s.id} position={[s.lat, s.lon]} icon={stationIcon(s.aqi, s.ageMin, true)}
          title={`${shortName(s.name)}, AQI ${s.aqi}`} alt={`${shortName(s.name)}, AQI ${s.aqi}`}>
          <Popup><StationPopup s={s} used /></Popup>
        </Marker>
      ))}
      <Marker position={here} icon={groundIcon} zIndexOffset={1000} title={ground.name} alt={ground.name}>
        <Popup>{ground.name}</Popup>
      </Marker>
    </MapContainer>
  );
}

function StationPopup({ s, used = false }) {
  return (
    <>
      <strong>{shortName(s.name)}</strong><br />
      24-hour AQI {s.aqi}, {VERDICTS[labelFor(s.aqi)].word.toLowerCase()} level<br />
      {ageLabel(s.ageMin)} old{s.distanceKm != null && `, ${s.distanceKm.toFixed(1)} km away`}
      {used && <><br />Trust {s.weight.toFixed(2)}</>}
    </>
  );
}
