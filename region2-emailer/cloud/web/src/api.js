// Thin client over the cloud control plane's REST API (region2-emailer/cloud/
// server.py). Auth is the DASH_KEY typed once at login, sent as the X-Auth
// header on every request and stored in this browser only — exactly the model
// the original inline page used, so the same deployment keeps working.

const KEY_STORE = 'r2key';

// Storage the browser refuses (a SecurityError: blocked site data, some private
// windows) must not blank the app - the key is then held for this tab only.
let heldKey = '';
export const getKey = () => {
  try { return localStorage.getItem(KEY_STORE) || heldKey; } catch { return heldKey; }
};
export const setKey = (k) => {
  heldKey = (k || '').trim();
  try { localStorage.setItem(KEY_STORE, heldKey); } catch { /* held for this tab only */ }
};
export const clearKey = () => {
  heldKey = '';
  try { localStorage.removeItem(KEY_STORE); } catch { /* nothing stored */ }
};

// Thrown on 401 so callers can trigger the login screen.
export class AuthError extends Error {
  constructor() { super('auth'); this.name = 'AuthError'; }
}

async function req(path, opts = {}) {
  opts.headers = Object.assign({}, opts.headers || {}, { 'X-Auth': getKey() });
  const r = await fetch(path, opts);
  if (r.status === 401) throw new AuthError();
  return r;
}

async function getJSON(path) {
  const r = await req(path);
  return r.json();
}

// ---- reads ----
export const getStatus   = () => getJSON('/api/status');
export const getTracker  = () => getJSON('/api/tracker');
export const getWaitlist = () => getJSON('/api/waitlist');
export const getFiles    = () => getJSON('/api/files');
export const getFile     = (name) => getJSON('/api/file?name=' + encodeURIComponent(name));

// ---- writes ----
// Enqueue a command for the home PC agent. Body carries whichever of
// {action, order, email, sel, mode, week, sites, data} the action needs.
// A refusal (400/413/5xx) throws with the server's own words - it used to
// resolve as if the command had gone.
export async function command(body) {
  const r = await req('/api/command', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!r.ok) {
    const d = await r.json().catch(() => ({}));
    throw new Error(d.error || 'HTTP ' + r.status);
  }
}

// Upload a file (rail-plan CSV / Synergy .xlsx) for the agent to pull and run.
// Throws on a refusal too, so the caller never fires its command at an empty or
// stale upload slot.
export async function upload(name, dataB64) {
  const r = await req('/api/upload', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, data: dataB64 }),
  });
  if (!r.ok) {
    const d = await r.json().catch(() => ({}));
    throw new Error(d.error || 'HTTP ' + r.status);
  }
}

export async function clearDropped() {
  await req('/api/dropped_clear', { method: 'POST' });
}

// Read a File object as base64 (strips the data: prefix), for /api/upload.
export function fileToB64(file) {
  return new Promise((res, rej) => {
    const r = new FileReader();
    r.onload = () => res(String(r.result).split(',')[1]);
    r.onerror = rej;
    r.readAsDataURL(file);
  });
}

function saveB64(name, b64) {
  const bin = atob(b64);
  const arr = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
  const url = URL.createObjectURL(new Blob([arr]));
  const a = document.createElement('a');
  a.href = url; a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  URL.revokeObjectURL(url);
}

// Trigger a browser download of an agent-produced file (from /api/file).
export async function downloadFile(name) {
  const d = await getFile(name);
  saveB64(d.name || name, d.data);
}

// ---- CTMS bridge (the work PC's own channel - see server.py _ctms) ----
// watch=true while the CTMS page is on screen: that is what keeps the work PC
// sending pictures, and it stops by itself ~10s after the page closes.
export const ctmsStatus = (watch) => getJSON('/api/ctms/status' + (watch ? '?watch=1' : ''));
export const ctmsShot = () => getJSON('/api/ctms/shot');

// Unlike command(), this one says when the server turned it down - a refused
// CTMS action has to read as refused, not as a button that did nothing.
export async function ctmsCommand(body) {
  const r = await req('/api/ctms/command', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || 'HTTP ' + r.status);
  return d;
}

// The map's Upload: an ad hoc's upload CSV into CTMS in one click. The server
// switches Look mum, no hands on for this import only (when it is off) and
// refuses a CSV that went in already - so a second click makes no duplicate.
export async function ctmsImport(name) {
  const r = await req('/api/ctms/import', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name }),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || 'HTTP ' + r.status);
  return d;
}

// The map's "Check CTMS now": every order on the map looked up in CTMS - booked ones come off, dates follow CTMS,
// a Veh Type filled after a call shows ready. Searches and reads only; the server switches Look mum, no hands on
// for this look-up alone when it is off.
export async function ctmsCheck() {
  const r = await req('/api/ctms/check', { method: 'POST' });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || 'HTTP ' + r.status);
  return d;
}

// The CTMS to-do's Run (his ask 01/11: "turn execute CTMS into a button"): the ready items typed into CTMS by the
// home PC one at a time, each read back. Look mum, no hands is switched on for the run, back as it was after.
export async function ctmsTodoRun(ids) {
  const r = await req('/api/ctms/todo/run', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ids }),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || 'HTTP ' + r.status);
  return d;
}

// The Rail plan card's Export from CTMS (his "where is the execute rail plan button on the dashboard", 01/11): the
// week's Short Rail Report exported by the home PC driving CTMS - and with send (his 16/11 "do it all in one go from
// one button") the plans built from it and emailed to each chain; without, only previewed into Files. Look mum, no
// hands is switched on for the export, back as it was after.
export async function ctmsRail(week, send = false) {
  const r = await req('/api/ctms/rail', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ week, send }),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || 'HTTP ' + r.status);
  return d;
}

// The brief's Book (his design 02/11): one order booked in CTMS on the work PC - the home PC follows it with the DigiHaul
// row, the site's email and taking it off the map. Look mum, no hands is switched on for this booking, back as it was after.
export async function ctmsBook(job) {
  const r = await req('/api/ctms/book', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(job),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || 'HTTP ' + r.status);
  return d;
}

// Book approved (his 03/11: "it proposes, I approve"): the orders he ticked, each with the haulier, trailer and price he
// saw, booked one after another on the work PC through the booking journal. Look mum, no hands on for the run.
export async function ctmsBookBatch(jobs) {
  const r = await req('/api/ctms/book_batch', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ jobs }),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || 'HTTP ' + r.status);
  return d;
}

// Media sets (his 11/12): 'plan' reads the well on Weight = 50 and Parcel Pass's prices; 'book' books them all
export async function ctmsMediaSets(mode) {
  const r = await req('/api/ctms/media_sets', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ mode }),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || 'HTTP ' + r.status);
  return d;
}

// The brief's Send in Teams for DHL NOC (his ask 01/11): the message sent in the work PC's Teams, to someone on the
// home PC's NOC list only. Look mum, no hands is switched on for this one message when it is off.
export async function ctmsTeams(email, text, dry = false, orders = [], haulier = '') {
  const r = await req('/api/ctms/teams', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, text, dry, orders, haulier }),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || 'HTTP ' + r.status);
  return d;
}

// His pick for one of a held item's doubts, from its drop-down - the home PC keeps it on the item.
export async function ctmsTodoAnswer(id, field, value) {
  const r = await req('/api/ctms/todo/answer', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ id, field, value }),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || 'HTTP ' + r.status);
  return d;
}

// His X on a CTMS to-do item (16/11): taken off the list by the home PC - one from a site's reply also puts its order
// back to waiting for the details, so the real email is read when it comes.
export async function ctmsTodoDismiss(id) {
  const r = await req('/api/ctms/todo/dismiss', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ id }),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || 'HTTP ' + r.status);
  return d;
}

export async function ctmsStop() {
  await req('/api/ctms/stop', { method: 'POST' });
}

// "Set up this PC": the work PC's whole setup as one file to double-click,
// made for THIS dashboard (the bridge's own key is inside it), so nothing is
// typed on the work PC. Fetched with the login key, then handed to the browser.
export async function downloadCtmsSetup(allow, autostart) {
  const q = new URLSearchParams({ allow: allow ? '1' : '0', autostart: autostart ? '1' : '0',
    desk: window.location.origin });
  const r = await req('/api/ctms/setup?' + q.toString());
  if (!r.ok) {
    const d = await r.json().catch(() => ({}));
    throw new Error(d.error || 'HTTP ' + r.status);
  }
  const url = URL.createObjectURL(await r.blob());
  const a = document.createElement('a');
  a.href = url; a.download = 'CTMS bridge setup.cmd';
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

// "Look mum, no hands" - on for a set number of minutes, or off. Only the
// dashboard's own key can do this; the home PC's cannot.
export async function ctmsControl(on, minutes) {
  const r = await req('/api/ctms/control', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ on, minutes }),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || 'HTTP ' + r.status);
  return d;
}

// ---- work mail channel (Claude's drafts waiting for his OK) ----
export const mailPending = () => getJSON('/api/mail/pending');
export async function mailApprove(id, ok) {
  const r = await req('/api/mail/approve', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id, ok }),
  });
  return r.json();
}
export async function mailControl(on) {
  const r = await req('/api/mail/control', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ on }),
  });
  return r.json();
}

// The CTMS page's rejection Send (his 11/11: "act and look like the CTMS to do list"): the ready ones filled in and
// submitted on the work PC by the home PC, one after another. Look mum, no hands is switched on for the run, back after.
export async function ctmsRejectionRun(ids) {
  const r = await req('/api/ctms/rejection', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ids }),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || 'HTTP ' + r.status);
  return d;
}
