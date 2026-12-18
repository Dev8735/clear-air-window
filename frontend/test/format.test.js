import test from 'node:test';
import assert from 'node:assert/strict';
import * as f from '../src/format.js';

const at = (h, d = 18) => `2026-12-${d}T${String(h).padStart(2, '0')}:00:00+05:30`;
const slot = (h, aqi, range, confidence = 'low') => ({ start: at(h), aqi, range, confidence });

test('spans drop a repeated am/pm', () => {
  assert.equal(f.spanLabel(at(14), at(16)), '2 to 4 pm');
  assert.equal(f.spanLabel(at(11), at(13)), '11 am to 1 pm');
  assert.equal(f.spanLabel(at(10), at(12)), '10 am to 12 pm');
});

test('days are counted in India time', () => {
  assert.equal(f.dayLabel(at(14), at(11)), 'today');
  assert.equal(f.dayLabel(at(0, 19), at(23)), 'tomorrow');
  assert.equal(f.dayLabel('2026-12-18T20:00:00Z', at(11)), 'tomorrow'); // 1:30 am IST on the 19th
});

test('labels match the backend limits', () => {
  assert.deepEqual([100, 101, 200, 201, null].map(f.labelFor), ['go', 'light', 'light', 'skip', null]);
});

test('practice hours match the backend', () => {
  assert.deepEqual([5, 6, 17, 18].map((h) => f.isPracticeHour(at(h))), [false, true, true, false]);
});

test('best window takes the widest range and weakest confidence of its hours', () => {
  const w = {
    best: { start: at(14), end: at(16), aqi: 58, label: 'go' },
    slots: [slot(13, 66, [34, 98]), slot(14, 58, [29, 86], 'medium'), slot(15, 57, [20, 110]), slot(16, 64, [1, 400])],
  };
  const d = f.windowDetails(w);
  assert.deepEqual(d.range, [20, 110]);
  assert.equal(d.confidence, 'low');
  assert.equal(f.windowDetails({ best: null, slots: [] }), null);
});

test('grounds rank cleanest first, missing forecasts last', () => {
  const g = (id, aqi) => ({ id, windows: aqi == null ? null : { best: { aqi } } });
  assert.deepEqual(f.rankGrounds([g('x'), g('b', 140), g('a', 90)]).map((r) => r.id), ['a', 'b', 'x']);
});

test('chart always shows all three zones', () => {
  assert.equal(f.chartMax([slot(1, 50, [20, 80])]), 300);
  assert.equal(f.chartMax([slot(1, 300, [150, 429])]), 500);
  assert.equal(f.chartMax([]), 300);
});
