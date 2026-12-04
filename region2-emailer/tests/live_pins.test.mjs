// The map's pins less the ones the tracker has too (cloud/web/src/lib/orders.js livePins, his 04/12): a pinned AND tracked
// order would show twice, and only the tracker record's brief has the Call number, the phone update and Book.
// Made-up orders only.
//
//     node tests/live_pins.test.mjs
import assert from 'node:assert/strict';
import { livePins } from '../cloud/web/src/lib/orders.js';

const pin = (o) => ({ id: 'pin|' + o + '|13/11/2026', kind: 'pinned', orders: [o] });
const rec = (o, kind) => ({ id: o + '|13/11/2026', kind, orders: [o] });

assert.deepEqual(livePins([pin('9100801'), pin('9100802')], [rec('9100801', 'delivery')]).map((p) => p.orders[0]),
  ['9100802']);                                                          // tracked: the tracker record shows it
assert.deepEqual(livePins([pin('9100803')], [rec('9100803', 'collection')]).length, 1);   // a supplier's ask isn't it
assert.deepEqual(livePins([{ ...pin('9100804'), orders: ['9100804', '9100805'] }], [rec('9100805')]).length, 0);
assert.deepEqual(livePins([pin('9100806')], null).length, 1);           // no tracker yet: every pin shows
assert.deepEqual(livePins(null, [rec('9100806')]), []);
console.log('live pins: 5 checks passed');
