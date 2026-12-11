import { useState } from 'react';
import * as api from '../api.js';

// Media sets (his 11/12: "code it onto the dashboard. So it's just a script you follow"): Parcel Pass's price list for
// the week, the order well on Weight = 50, each run matched to its price with the services its times owe - then one
// press books them all (media_sets_book.py on the work PC): services first, Book at the quote, the cost read back, the
// DigiHaul row, and at the end ONE email to Parcel Pass and ONE to whoever raised the week's request.

const MODE = 'Look mum, no hands';
const STATE = { waiting: 'Waiting', running: 'Booking…', booked: 'Booked', 'not booked': 'Not booked', skipped: 'Left out' };

export default function MediaSetsCard({ run, onAuthFail, pushToast }) {
  const [busy, setBusy] = useState(false);
  const mine = run && run.media ? run : null;
  const going = mine && mine.state === 'running';
  const rows = (mine && mine.jobs) || [];

  async function go(mode) {
    const ask = mode === 'book'
      ? `Book this week's media sets with Parcel Pass now? Services go on first, each is booked at Parcel Pass's price and `
        + `its cost read back; then one email to Parcel Pass and one to the requester. ${MODE} switches on for the run.`
      : `Look at this week's media sets? The work PC reads the well on Weight = 50 and matches Parcel Pass's prices - `
        + `nothing is booked. ${MODE} switches on for the look.`;
    if (!window.confirm(ask)) return;
    setBusy(true);
    try {
      await api.ctmsMediaSets(mode);
      pushToast && pushToast(mode === 'book' ? 'Media sets booking' : 'Media sets: looking',
        mode === 'book' ? 'One after another - it stops at the first that doesn\'t come out right.' : 'The table fills in here.', 'go');
    } catch (e) {
      if (e instanceof api.AuthError) onAuthFail && onAuthFail();
      else pushToast && pushToast('Not started', String((e && e.message) || e), 'warn');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card ctms-todo">
      <div className="ctms-todohd">
        <b>Media sets</b>
        <span className="ctms-muted">{mine ? (mine.week ? 'Week ' + mine.week : '') + (going ? ' · working' : mine.said ? '' : '') : 'Parcel Pass · Weight = 50'}</span>
      </div>
      {rows.length > 0 && (
        <table className="ms-table">
          <thead><tr><th>Order</th><th>From</th><th>Price</th><th>Services</th><th>State</th></tr></thead>
          <tbody>
            {rows.map((j, i) => (
              <tr key={i} title={j.said || ''}>
                <td className="mono">{(j.orders || [])[0]}</td>
                <td>{j.from_post}</td>
                <td>{j.price != null ? '£' + Number(j.price).toFixed(2) : '-'}</td>
                <td>{(j.services || []).join(', ') || '-'}</td>
                <td>{(j.manifests || []).join(', ') || STATE[j.state] || j.state}{j.problem ? ' · ' + j.problem : ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {mine && !going && mine.said && <div className="ctms-muted">{mine.said}</div>}
      <div className="ctms-todoft">
        <button className="btn" disabled={busy || going} onClick={() => go('plan')}>Look at this week</button>
        <button className="btn go" disabled={busy || going} onClick={() => go('book')}>Book them all</button>
      </div>
    </div>
  );
}
