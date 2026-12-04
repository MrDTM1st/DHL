import { useState, useEffect, useRef, useCallback } from 'react';
import TopNav from './components/TopNav.jsx';
import Toasts from './components/Toasts.jsx';
import Drawer from './components/Drawer.jsx';
import NotifPop from './components/NotifPop.jsx';
import Login from './components/Login.jsx';
import Dashboard from './pages/Dashboard.jsx';
import MapPage from './pages/MapPage.jsx';
import TrackerPage from './pages/TrackerPage.jsx';
import Notifications from './pages/Notifications.jsx';
import CtmsPage from './pages/CtmsPage.jsx';
import SettingsPage from './pages/SettingsPage.jsx';
import EmailsPage from './pages/EmailsPage.jsx';
import { emailSummary } from './lib/emails.js';
import { ToolkitStrip } from './components/Toolkit.jsx';
import AssistFocus from './components/AssistFocus.jsx';
import { useStatus, useTracker } from './hooks.js';
import { isUrgent, within3, ordLabel, dueText, stamp, answerText, emailedBack, livePins } from './lib/orders.js';
import * as api from './api.js';

function ago(ms) {
  const s = Math.max(0, Math.round((Date.now() - ms) / 1000));
  if (s < 60) return 'just now';
  if (s < 3600) return Math.floor(s / 60) + ' min ago';
  if (s < 86400) return Math.floor(s / 3600) + ' h ago';
  return Math.floor(s / 86400) + ' d ago';
}

let _tid = 0;

export default function App() {
  const [authed, setAuthed] = useState(!!api.getKey());
  const onAuthFail = useCallback(() => { api.clearKey(); setAuthed(false); }, []);

  // a tap on a phone alert lands on the Emails page (25/11), where that email's list is, with it open over the top
  const [page, setPage] = useState(() => {
    try { return new URLSearchParams(window.location.search).has('assist') ? 'emails' : 'dash'; } catch { return 'dash'; }
  });
  const [bellOpen, setBellOpen] = useState(false);
  const [selectedId, setSelectedId] = useState(null);
  const [pickedHaulier, setPickedHaulier] = useState(null);
  const [currentOrder, setCurrentOrder] = useState('');
  const [toasts, setToasts] = useState([]);
  const [uploadBusy, setUploadBusy] = useState(false);

  // Deal with it (his 24/11): a tap on a phone alert opens the desk on that email - /?assist=ID, or, with the desk open
  // already, the service worker says which in a message. The address goes back to plain / so a reload doesn't reopen it.
  const ASSIST_ID = /^[0-9a-f]{12}$/;
  const [assistFocus, setAssistFocus] = useState(() => {
    try {
      const id = new URLSearchParams(window.location.search).get('assist') || '';
      return ASSIST_ID.test(id) ? id : '';
    } catch { return ''; }
  });
  useEffect(() => {
    try {
      if (new URLSearchParams(window.location.search).has('assist')) {
        window.history.replaceState(null, '', window.location.pathname);
      }
    } catch { /* an old browser: the address stays as it is */ }
    if (!('serviceWorker' in navigator)) return undefined;
    const onMsg = (e) => {
      const id = e.data && e.data.type === 'assist-open' ? String(e.data.id || '') : '';
      if (ASSIST_ID.test(id)) { setAssistFocus(id); setPage('emails'); }
    };
    // a phone can bring a sleeping desk back without that message: back at the front, it asks which email was tapped
    const ask = () => {
      const sw = navigator.serviceWorker.controller;
      if (document.visibilityState === 'visible' && sw) sw.postMessage({ type: 'assist-pending' });
    };
    navigator.serviceWorker.addEventListener('message', onMsg);
    document.addEventListener('visibilitychange', ask);
    return () => {
      navigator.serviceWorker.removeEventListener('message', onMsg);
      document.removeEventListener('visibilitychange', ask);
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // notifications derived from urgent orders (persisted read/dismiss in state)
  const [notes, setNotes] = useState([]);
  const knownUrgent = useRef(new Set());
  const bootstrapped = useRef(false);
  const lastStatusAt = useRef(null);

  const { status, refreshStatus } = useStatus(authed ? onAuthFail : null);
  const { records, refreshTracker } = useTracker(authed ? onAuthFail : null);

  const panel = (status && status.panel) || {};
  const hauliers = panel.hauliers || [];
  // recently processed ad hoc forms - shown on the map beside the tracked
  // orders, but never in the tracker (they're not emailed orders)
  const adhocs = panel.adhocs || [];
  // orders emailed BY HAND and pinned with the map search. The toolkit never
  // saw those emails, so they are in neither the tracker nor the ad hocs - and
  // the map was blankest on exactly the days with the most manual work.
  const pins = livePins(panel.pins || [], records);   // a tracked order shows once, as its tracker record
  const mapRecords = records.concat(adhocs).concat(pins);
  const agentOnline = !!(status && status.agent_online);
  const ttlText = status && status.queue_ttl
    ? (status.queue_ttl >= 60 ? Math.floor(status.queue_ttl / 60) + ' minutes' : status.queue_ttl + ' seconds')
    : '10 minutes';
  // the Toolkit switch (21/11): the home PC keeps it and says how it is on its panel - off, it leaves Outlook alone
  const toolkit = panel.toolkit || null;
  const toolkitOff = !!(toolkit && toolkit.on === false);
  // short, or the top bar runs off a laptop's screen: the amber dot says the home PC is there, the strip says the rest
  const agentText = agentOnline && toolkitOff ? 'Toolkit off' : 'Home PC ' + (agentOnline ? 'online' : 'offline');
  // the work PC's CTMS bridge - a separate machine on its own channel
  const ctmsOnline = !!(status && status.ctms_online);

  // ---- toasts ----
  const pushToast = useCallback((title, msg, kind) => {
    const id = 't' + (++_tid);
    setToasts((ts) => [...ts, { id, title, msg, kind }]);
    setTimeout(() => setToasts((ts) => ts.map((t) => t.id === id ? { ...t, out: true } : t)), 4200);
    setTimeout(() => setToasts((ts) => ts.filter((t) => t.id !== id)), 4600);
  }, []);
  const dismissToast = (id) => setToasts((ts) => ts.filter((t) => t.id !== id));

  // ---- derive notifications when orders enter the <=3-day window ----
  useEffect(() => {
    if (!records) return;
    const urgent = records.filter(isUrgent);
    const fresh = [];
    urgent.forEach((r) => {
      if (knownUrgent.current.has(r.id)) return;
      knownUrgent.current.add(r.id);
      fresh.push(r);
    });
    if (!fresh.length) return;
    const created = Date.now();
    const newNotes = fresh.map((r) => ({
      id: 'u-' + r.id,
      kind: 'urgent',
      title: (r.worksite || r.site || ordLabel(r)) + ': ' + dueText(r),
      msg: ordLabel(r) + ' is inside the 3-day window. Book a haulier.',
      createdAt: created,
      read: false,
      orderId: r.id,
    }));
    setNotes((ns) => {
      const have = new Set(ns.map((n) => n.id));
      return [...newNotes.filter((n) => !have.has(n.id)), ...ns];
    });
    // Don't toast the initial backlog on first load — only genuinely new ones.
    if (bootstrapped.current) {
      fresh.forEach((r) => pushToast('Urgent order', ordLabel(r) + ', ' + (r.worksite || r.site || '') + ' is ' + dueText(r) + '.'));
    }
    bootstrapped.current = true;
  }, [records, pushToast]);

  // ---- and when an order falls due escalating: no reply 4 working days after the ask (his rule 01/11) ----
  const knownEscalate = useRef(new Set());
  useEffect(() => {
    if (!records) return;
    const fresh = records.filter((r) => r.escalate_due && !knownEscalate.current.has(r.id));
    fresh.forEach((r) => knownEscalate.current.add(r.id));
    if (!fresh.length) return;
    const created = Date.now();
    setNotes((ns) => {
      const have = new Set(ns.map((n) => n.id));
      return [...fresh.map((r) => ({
        id: 'e-' + r.id,
        kind: 'urgent',
        title: (r.worksite || r.site || ordLabel(r)) + ': escalate',
        msg: 'No reply from ' + (r.name || r.to || 'the site') + ' in 4 working days - ask the materials team for '
          + 'another contact (' + ordLabel(r) + ').',
        createdAt: created,
        read: false,
        orderId: r.id,
      })).filter((n) => !have.has(n.id)), ...ns];
    });
  }, [records]);

  // ---- and when an order turns up that no email can go to: the sheet's address is mistyped or missing ----
  const knownNoAddress = useRef(new Set());
  useEffect(() => {
    const fresh = ((panel && panel.no_address) || []).filter((e) => !knownNoAddress.current.has(e.id));
    fresh.forEach((e) => knownNoAddress.current.add(e.id));
    if (!fresh.length) return;
    const created = Date.now();
    setNotes((ns) => {
      const have = new Set(ns.map((n) => n.id));
      return [...fresh.map((e) => ({
        id: 'a-' + e.id,
        kind: 'urgent',
        title: (e.orders || []).join(' / ') + ': no address to email',
        msg: 'The sheet says "' + (e.contact_said || 'nothing we can read') + '". It stays on the Dashboard until the '
          + 'right address is given.',
        createdAt: created,
        read: false,
      })).filter((n) => !have.has(n.id)), ...ns];
    });
  }, [panel]);

  // ---- and an email past its time (inbox_watch, his managers' 11/11 "urgent emails and queries are not missed"): the
  // bell once a conversation has waited longer than its priority allows - and again only if someone writes on it again ----
  // ---- and his Region 2 Updates reply in Drafts (daily_update, 11/11): one note when a draft lands ----
  const knownUpdate = useRef('');
  useEffect(() => {
    const u = panel && panel.update_reply;
    if (!u || !u.draft_at) return;
    const id = 'u-' + (u.for || '') + '-' + u.draft_at;
    if (knownUpdate.current === id) return;
    knownUpdate.current = id;
    const s = u.summary || {};
    setNotes((ns) => (ns.some((n) => n.id === id) ? ns : [{
      id,
      kind: 'info',
      title: 'Your Region 2 Updates reply is in Drafts',
      msg: (s.orders || 0) + ' order(s)' + (s.checks ? ', ' + s.checks + ' marked [check]' : '')
        + ' - read it, add your words, then send it from Outlook.',
      createdAt: Date.now(),
      read: false,
    }, ...ns]));
  }, [panel]);

  // ---- the inbox assistant (inbox_assist, 23/11): an email that needs him rings when it's due - "now" at once, with a
  // toast; today's after an hour, the week's after four. While it's on, the older "Emails waiting" bell below is quiet ----
  const knownAssist = useRef(null);
  useEffect(() => {
    const a = panel && panel.assist;
    if (!a || !a.mode || a.mode === 'off') return;
    const ring = (a.needs || []).filter((i) => i.alarm);
    const first = knownAssist.current === null;       // a page load: notes, but no burst of toasts
    if (first) knownAssist.current = new Set();
    const fresh = ring.filter((i) => !knownAssist.current.has(i.id));
    fresh.forEach((i) => knownAssist.current.add(i.id));
    if (!fresh.length) return;
    const created = Date.now();
    const made = fresh.length > 3 ? [{
      id: 'a-' + fresh.map((i) => i.id).join('-').slice(0, 60),
      kind: fresh.some((i) => i.urgency === 'now') ? 'urgent' : 'info',
      title: fresh.length + ' emails need you',
      msg: fresh.slice(0, 3).map((i) => i.from + ': ' + i.ask).join(' · ')
        + ' - and ' + (fresh.length - 3) + ' more on the Emails page.',
      createdAt: created,
      read: false,
    }] : fresh.map((i) => ({
      id: 'a-' + i.id,
      kind: i.urgency === 'now' ? 'urgent' : 'info',
      title: (i.urgency === 'now' ? 'Needs you now: ' : 'Needs you: ') + i.from,
      msg: i.ask + (i.by_when ? ' (by ' + i.by_when + ')' : '') + '.',
      createdAt: created,
      read: false,
    }));
    setNotes((ns) => {
      const have = new Set(ns.map((n) => n.id));
      return [...made.filter((n) => !have.has(n.id)), ...ns];
    });
    if (!first) {
      fresh.filter((i) => i.urgency === 'now').slice(0, 2)
        .forEach((i) => pushToast('Needs you now: ' + i.from, i.ask, 'urgent'));
    }
  }, [panel, pushToast]);

  const knownInbox = useRef(new Set());
  useEffect(() => {
    if (panel && panel.assist && panel.assist.mode && panel.assist.mode !== 'off') return;
    const late = ((panel && panel.inbox && panel.inbox.items) || []).filter((i) => i.alarm);
    const fresh = late.filter((i) => !knownInbox.current.has(i.id));
    fresh.forEach((i) => knownInbox.current.add(i.id));
    if (!fresh.length) return;
    const created = Date.now();
    // a burst (the first look of the day, say) is one note, not a dozen
    const fresh_notes = fresh.length > 3 ? [{
      id: 'm-' + fresh.map((i) => i.id).join('-').slice(0, 60),
      kind: fresh.some((i) => i.pri === 'urgent') ? 'urgent' : 'info',
      title: fresh.length + ' emails waiting past their time',
      msg: fresh.slice(0, 3).map((i) => i.from + ': ' + i.subject).join(' · ')
        + ' - and ' + (fresh.length - 3) + ' more on the Emails page.',
      createdAt: created,
      read: false,
    }] : fresh.map((i) => ({
      id: 'm-' + i.id,
      kind: i.pri === 'urgent' ? 'urgent' : 'info',
      title: 'Email waiting ' + i.waited + ': ' + i.from,
      msg: i.subject + ' - ' + i.why + (i.n > 1 ? ' (' + i.n + ' emails in the thread)' : '') + '.',
      createdAt: created,
      read: false,
    }));
    setNotes((ns) => {
      const have = new Set(ns.map((n) => n.id));
      return [...fresh_notes.filter((n) => !have.has(n.id)), ...ns];
    });
  }, [panel]);

  // ---- and when an order's email is answered by someone other than the site with the details (his 02/11): the
  // materials team answering an escalation (a contact typed in, or a screenshot of one), or a reply with nothing to
  // book with ("is the delivery date still ok?") - told as what they are, never as "Danny replied" ----
  const knownAnswers = useRef(new Set());
  useEffect(() => {
    if (!records) return;
    const fresh = [];
    records.forEach((r) => {
      if (r.reply_at) return;                       // the site's details are in - nothing to tell
      const site = r.worksite || r.site || ordLabel(r);
      const e = r.escalation_reply, n = r.needs_info;
      if (e && e.at && !(n && n.at > e.at) && !knownAnswers.current.has('x' + r.id + e.at)) {
        knownAnswers.current.add('x' + r.id + e.at);
        fresh.push({ id: 'x-' + r.id + '-' + e.at, title: site + ': the materials team answered',
          msg: answerText(e) + ' (' + ordLabel(r) + ') - not ' + (r.name || 'the site') + "'s reply.", orderId: r.id });
      }
      if (n && n.at && !emailedBack(r) && !knownAnswers.current.has('i' + r.id + n.at)) {
        knownAnswers.current.add('i' + r.id + n.at);
        fresh.push({ id: 'i-' + r.id + '-' + n.at, title: site + ': replied without details',
          msg: (n.from || r.name || 'The site') + ' replied ' + stamp(n.at) + ' but gave no delivery details'
            + (n.said ? ' ("' + n.said + '")' : '') + ' - email back for them (' + ordLabel(r) + ').', orderId: r.id });
      }
    });
    if (!fresh.length) return;
    const created = Date.now();
    setNotes((ns) => {
      const have = new Set(ns.map((x) => x.id));
      return [...fresh.filter((f) => !have.has(f.id)).map((f) => ({ ...f, kind: 'urgent', createdAt: created,
        read: false })), ...ns];
    });
  }, [records]);

  // ---- a freshly processed ad hoc takes you straight to the map ----
  // The first panel we see is the baseline (old ad hocs shouldn't hijack the
  // screen on page load); anything appearing AFTER that is a form you just
  // uploaded, so jump to the map with the job framed and the brief open.
  const knownAdhocs = useRef(null);
  const adhocSig = adhocs.map((a) => a.id).join(',');
  useEffect(() => {
    if (!status) return;
    const ids = adhocs.map((a) => a.id);
    if (knownAdhocs.current === null) { knownAdhocs.current = new Set(ids); return; }
    const fresh = ids.find((id) => !knownAdhocs.current.has(id));
    ids.forEach((id) => knownAdhocs.current.add(id));
    const rec = fresh && adhocs.find((a) => a.id === fresh);
    if (rec && rec.mail) {
      // one the desk took off an email by itself (his ask 01/11) - said, never a jump away from what you're doing
      pushToast('New ad hoc on the map', `${(rec.orders || []).join(' / ')} from ${rec.mail.from || 'an email'}`
        + ' - its brief has the Upload button.', 'go');
    } else if (fresh) {
      pushToast('Ad hoc processed', 'CSV is in Files — here\'s the job on the map.', 'go');
      setSelectedId(fresh);
      setPickedHaulier(null);
      setPage('map');
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [adhocSig, status === null]);

  // ---- toast on command completion / expiry ----
  useEffect(() => {
    if (!status) return;
    if (lastStatusAt.current === null) { lastStatusAt.current = status.at; return; }
    if (status.at && status.at !== lastStatusAt.current) {
      lastStatusAt.current = status.at;
      if (status.state === 'done') pushToast('Done', status.detail || '', 'go');
      else if (status.state === 'error') pushToast('Action failed', status.detail || '', 'warn');
    }
  }, [status, pushToast]);

  const unread = notes.filter((n) => !n.read).length;

  // ---- command / upload plumbing ----
  // TRUE once the server has the command; a refusal is said, not swallowed
  const onCommand = useCallback(async (body) => {
    try {
      await api.command(body);
      setTimeout(refreshStatus, 250);
      return true;
    } catch (e) {
      if (e instanceof api.AuthError) onAuthFail();
      else pushToast('Not sent', String(e && e.message || e), 'warn');
      return false;
    }
  }, [refreshStatus, onAuthFail, pushToast]);

  // the Toolkit switch pressed: {on, at} until the home PC's panel says it is so, or a minute and a half has gone
  // (the home PC offline, say - the command then waits in the queue like any other)
  const [toolkitAsk, setToolkitAsk] = useState(null);
  const toolkitOn = toolkit ? toolkit.on !== false : null;
  useEffect(() => {
    if (!toolkitAsk) return undefined;
    if (toolkitOn === toolkitAsk.on) { setToolkitAsk(null); return undefined; }
    const t = setTimeout(() => setToolkitAsk(null), Math.max(0, toolkitAsk.at + 90000 - Date.now()));
    return () => clearTimeout(t);
  }, [toolkitOn, toolkitAsk]);
  const onToolkit = useCallback(async (on) => {
    if (await onCommand({ action: 'set_toolkit', on })) setToolkitAsk({ on, at: Date.now() });
  }, [onCommand]);

  // Returns TRUE only if the file actually reached the control plane.
  //
  // It used to swallow the failure and return undefined either way, and every
  // caller then fired its command regardless - so a failed upload still sent
  // form_upload/order_upload/rail_plan to the agent. The agent would pull an
  // empty slot and report "No form received", which reads as "the form is
  // broken" rather than "the upload never arrived". Worse, if an earlier file
  // was still sitting unpulled in the slot, the agent would pull THAT and
  // cheerfully process the wrong form under the new one's name.
  const onUpload = useCallback(async (file) => {
    if (!file) return false;
    setUploadBusy(true);
    try {
      const b64 = await api.fileToB64(file);
      await api.upload(file.name, b64);
      return true;
    } catch (e) {
      if (e instanceof api.AuthError) onAuthFail();
      else pushToast('Upload failed', String(e && e.message || e), 'warn');
      return false;
    } finally {
      setUploadBusy(false);
    }
  }, [onAuthFail, pushToast]);

  const onClearDropped = useCallback(async () => {
    try { await api.clearDropped(); refreshStatus(); } catch { /* ignore */ }
  }, [refreshStatus]);

  const onLearn = useCallback((id, field, value) => {
    onCommand({ action: 'learn_detail', id, field, value });
    setTimeout(refreshTracker, 1800);
  }, [onCommand, refreshTracker]);

  // the brief's "Updated over the phone" (his ask 01/11): the site's answers from a call - the home PC puts them on
  // the order like a reply and adds its update to the CTMS to-do list (phone_update.py)
  const onPhoneUpdate = useCallback((r, answers) => {
    onCommand({ action: 'phone_update', order: r.id, data: answers });
    setTimeout(refreshTracker, 4000);
  }, [onCommand, refreshTracker]);

  // what a Call button did: dialled (a phone), or copied the number (a computer)
  const onCall = useCallback(({ who, number, how }) => {
    if (how === 'dial') pushToast('Calling ' + (who || number), number, 'go');
    else if (how === 'copied') pushToast('Number copied', (who ? who + ' · ' : '') + number
      + ' — paste it into your phone or Teams.', 'go');
    else pushToast(who || 'Phone number', number);
  }, [pushToast]);

  // upload an ad hoc's CSV into CTMS from its brief - the work PC does the whole
  // import (Imports > NRHEAVY > the file > Import > Yes > Yes) and says how it went
  const onUploadCsv = useCallback(async (name) => {
    let id;
    try {
      ({ id } = await api.ctmsImport(name));
    } catch (e) {
      pushToast('Not uploaded', e.message, 'warn');
      return;
    }
    pushToast('Uploading to CTMS…', name + ' — the work PC is doing the import; this takes a minute or two.');
    const until = Date.now() + 6 * 60 * 1000;
    while (Date.now() < until) {
      await new Promise((ok) => setTimeout(ok, 3000));
      let st;
      try { st = await api.ctmsStatus(false); } catch { continue; }
      const r = (st.results || []).find((x) => x.id === id);
      if (r) {
        pushToast(r.ok ? 'Uploaded to CTMS' : 'Upload needs a look', r.detail || '', r.ok ? 'go' : 'warn');
        return;
      }
    }
    pushToast('Upload still going', name + ' — no answer from the work PC yet; check the CTMS page.', 'warn');
  }, [pushToast]);

  // the brief's Book: the work PC books it, the home PC follows up; followed here until the home PC says how it went
  const [bookRun, setBookRun] = useState(null);
  const onBook = useCallback(async (r, job) => {
    setBookRun({ record: r.id, state: 'running', carrier: job.carrier });
    let run;
    try {
      ({ run } = await api.ctmsBook({ ...job, record: r.id }));
    } catch (e) {
      setBookRun({ record: r.id, state: 'done', ok: false, said: e.message });
      return;
    }
    const until = Date.now() + 15 * 60 * 1000;
    while (Date.now() < until) {
      await new Promise((ok) => setTimeout(ok, 2500));
      let st;
      try { st = await api.ctmsStatus(false); } catch { continue; }
      const b = st.book_run;
      if (b && b.id === run && b.state !== 'running') {
        setBookRun({ record: r.id, ...b });
        pushToast(b.ok ? 'Booked' : 'Not booked', b.said || '', b.ok ? 'go' : 'warn');
        setTimeout(refreshTracker, 1500);
        return;
      }
    }
    setBookRun({ record: r.id, state: 'done', ok: false, said: 'No answer from the home PC yet: look at CTMS before pressing it again.' });
  }, [pushToast, refreshTracker]);

  // Book approved, in the map's own booking (his 03/11): approved from a brief's Book form, booked from the order list's
  // bar, one after another through the booking journal. Kept in this browser only - a list he is building, nothing more
  const [approved, setApproved] = useState(() => {
    try { return JSON.parse(localStorage.getItem('r2approved') || '[]'); } catch { return []; }
  });
  useEffect(() => { try { localStorage.setItem('r2approved', JSON.stringify(approved)); } catch { /* none */ } }, [approved]);
  const [batch, setBatch] = useState(null);
  const onApprove = useCallback((r, job) => {
    setApproved((a) => a.filter((x) => x.id !== r.id).concat([{ id: r.id, label: ordLabel(r), date: r.delivery_date, job }]));
    pushToast('Approved', ordLabel(r) + ' with ' + job.carrier + ' - book it with the others from the order list.', 'go');
  }, [pushToast]);
  const onUnapprove = useCallback((id) => setApproved((a) => a.filter((x) => x.id !== id)), []);
  const onBookApproved = useCallback(async () => {
    const list = approved;
    if (!list.length) return;
    if (!window.confirm(`Book ${list.length === 1 ? 'this one' : `these ${list.length}, one after another,`} in CTMS?\n\n`
      + list.map((a) => `${a.label} ${a.date}: ${a.job.haulier || ''} (${a.job.carrier}), ${a.job.trailer}`
        + (a.job.vehicles > 1 ? `, ${a.job.vehicles} vehicles` : '') + (a.job.haulage ? `, £${a.job.haulage}` : '')).join('\n')
      + '\n\nEach one is emailed to the site after. It stops at the first one CTMS needs you to look at.')) return;
    let run;
    try {
      ({ run } = await api.ctmsBookBatch(list.map((a) => a.job)));
    } catch (e) {
      pushToast('Not booked', e.message, 'warn');
      return;
    }
    setBatch({ id: run, state: 'running', jobs: list.map((a) => ({ orders: a.job.orders, carrier: a.job.carrier, state: 'waiting' })) });
    setApproved([]);
    const until = Date.now() + 90 * 60 * 1000;
    while (Date.now() < until) {
      await new Promise((ok) => setTimeout(ok, 2500));
      let st;
      try { st = await api.ctmsStatus(false); } catch { continue; }
      const b = st.book_run;
      if (!b || b.id !== run) break;            // the dashboard restarted, or another run since: this one is lost
      if (b && b.id === run) {
        setBatch(b);
        if (b.state !== 'running') {
          pushToast(b.ok ? 'Approved ones booked' : 'Book approved stopped', b.said || '', b.ok ? 'go' : 'warn');
          setTimeout(refreshTracker, 1500);
          return;
        }
      }
    }
    // given up, or the server no longer knows the run: never left on "Booking on the work PC..." for good
    setBatch((x) => ({ ...(x || {}), state: 'done', ok: false,
      said: 'No answer from the home PC yet: check the bookings in CTMS before booking any of these again.' }));
  }, [approved, pushToast, refreshTracker]);

  // booked ad hocs leave the map (they were never in the tracker)
  const onAdhocBooked = useCallback((r) => {
    if (!window.confirm('Mark ' + ordLabel(r) + ' as booked and remove it from the map?')) return;
    onCommand({ action: 'adhoc_booked', order: r.id });
    setSelectedId(null);
    setPickedHaulier(null);
  }, [onCommand]);

  // ---- notifications actions ----
  const openNote = (n) => {
    setNotes((ns) => ns.map((x) => x.id === n.id ? { ...x, read: true } : x));
    setBellOpen(false);
    // its brief opens on the map - the only page a brief stays open on
    if (n.orderId) { setPage('map'); setPickedHaulier(null); setSelectedId(n.orderId); }
    // an email note ("Needs you", "past its time") opens the Emails page (25/11); one email opens over it as well
    else if (/^[am]-/.test(String(n.id))) {
      setPage('emails');
      const one = String(n.id).slice(2);
      if (String(n.id).startsWith('a-') && ASSIST_ID.test(one)) setAssistFocus(one);
    }
  };
  const markAll = () => setNotes((ns) => ns.map((n) => ({ ...n, read: true })));
  const clearAll = () => setNotes([]);
  const dismissNote = (id) => setNotes((ns) => ns.filter((n) => n.id !== id));

  // Opening a brief ALWAYS lands you on the map with that job framed - the
  // brief and the place it's going are the same question, so viewing one
  // without the other is half an answer. Works from the tracker too.
  // The picked haulier lives here because both the brief and the map need it:
  // it re-times the job from that haulier's base and draws their approach leg.
  const selectOrder = (o) => { setSelectedId(o.id); setPickedHaulier(null); setPage('map'); setPhoneFor(null); };
  // the Tracker's "Updated over the phone": its brief opens with the call's questions already showing
  const [phoneFor, setPhoneFor] = useState(null);
  const phoneFromList = (o) => { selectOrder(o); setPhoneFor(o.id); };
  // the brief belongs to the map: leaving the map closes it (his ask 01/11 - it stayed open over the Tracker and CTMS)
  useEffect(() => {
    if (page !== 'map') { setSelectedId(null); setPickedHaulier(null); setPhoneFor(null); }
  }, [page]);
  const selectedRecord = mapRecords.find((r) => r.id === selectedId);
  // a selected record can vanish on refresh (booked orders drop off, old ad
  // hocs rotate out) - clear the selection or the map stays focused on nothing
  useEffect(() => {
    if (selectedId && records.length + adhocs.length > 0 && !selectedRecord) {
      setSelectedId(null); setPickedHaulier(null);
    }
  }, [selectedId, selectedRecord, records.length, adhocs.length]);

  // decorate notes with a display time + older flag at render
  const shownNotes = notes.map((n) => ({ ...n, time: ago(n.createdAt), older: (Date.now() - n.createdAt) > 4 * 3600 * 1000 }));

  if (!authed) {
    return <Login onUnlock={(k) => { api.setKey(k); setAuthed(true); bootstrapped.current = false; knownUrgent.current = new Set(); }} />;
  }

  return (
    <div className="app" onClick={() => bellOpen && setBellOpen(false)}>
      <TopNav
        page={page}
        setPage={(p) => { setPage(p); setBellOpen(false); }}
        unread={unread}
        agentOnline={agentOnline}
        agentText={agentText}
        ctmsOnline={ctmsOnline}
        bellOpen={bellOpen}
        onBell={(e) => { e.stopPropagation(); setBellOpen((v) => !v); }}
        paused={agentOnline && toolkitOff}
        emails={emailSummary(panel)}
      />
      <ToolkitStrip toolkit={toolkit} asked={toolkitAsk} onSet={onToolkit} />
      {bellOpen && (
        <NotifPop notes={shownNotes} onOpen={openNote} markAll={markAll}
          seeAll={() => { setPage('notifications'); setBellOpen(false); }} />
      )}
      <div className="body">
        {page === 'dash' && (
          <Dashboard
            records={records} status={status} panel={panel} setPage={setPage}
            onCommand={onCommand} onUpload={onUpload} currentOrder={currentOrder} setCurrentOrder={setCurrentOrder}
            agentOnline={agentOnline} ttlText={ttlText} onClearDropped={onClearDropped} uploadBusy={uploadBusy}
          />
        )}
        {page === 'emails' && <EmailsPage panel={panel} onCommand={onCommand} onAssistOpen={setAssistFocus} />}
        {page === 'map' && (
          <MapPage records={mapRecords} hauliers={hauliers} onSelect={selectOrder} selectedId={selectedId}
            pickedHaulier={pickedHaulier} status={status} onCall={onCall}
            approved={approved} batch={batch} onBookApproved={onBookApproved} onUnapprove={onUnapprove} />
        )}
        {page === 'tracker' && (
          <TrackerPage records={records} onSelect={selectOrder} onCommand={onCommand} onLearn={onLearn}
            onPhone={phoneFromList} onCall={onCall} autoChase={!!(panel && panel.auto_chase)} />
        )}
        {page === 'notifications' && (
          <Notifications notes={shownNotes} onOpen={openNote} onDismiss={dismissNote} markAll={markAll} clearAll={clearAll} />
        )}
        {page === 'ctms' && <CtmsPage onAuthFail={onAuthFail} pushToast={pushToast} todo={panel.ctms_todo || []}
          queue={panel.ctms_queue}
          plan={panel.ctms_plan || []} onSettings={() => setPage('settings')}
          rejections={panel.rejections} onCommand={onCommand} />}
        {page === 'settings' && <SettingsPage panel={panel} status={status} agentOnline={agentOnline}
          onCommand={onCommand} onAuthFail={onAuthFail} pushToast={pushToast}
          toolkit={toolkit} toolkitAsk={toolkitAsk} onToolkit={onToolkit} />}
        {selectedRecord && (
          <Drawer key={selectedId} record={selectedRecord} hauliers={hauliers}
            onClose={() => { setSelectedId(null); setPickedHaulier(null); setPhoneFor(null); }}
            onCall={onCall} onPhoneUpdate={onPhoneUpdate} openPhone={phoneFor === selectedId}
            onAdhocBooked={onAdhocBooked} onBook={onBook}
            bookRun={bookRun && bookRun.record === selectedId ? bookRun : null} onBookDone={() => setBookRun(null)}
            onCommand={onCommand} matTeams={panel.mat_teams || {}} om={panel.om || {}} onUploadCsv={onUploadCsv}
            pickedHaulier={pickedHaulier} onPickHaulier={setPickedHaulier}
            asks={panel.asks || {}} nocTeams={panel.noc_teams || []}
            todo={panel.ctms_todo || []} bookings={panel.bookings || []} nrAuto={panel.nr_auto || null}
            approved={approved.some((a) => a.id === selectedId)} onApprove={onApprove} onUnapprove={onUnapprove} />
        )}
      </div>
      {assistFocus && (
        <AssistFocus id={assistFocus} assist={panel.assist} loaded={!!status} onCommand={onCommand}
          onClose={() => setAssistFocus('')} />
      )}
      <Toasts toasts={toasts} dismiss={dismissToast} />
    </div>
  );
}
