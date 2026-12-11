import { useState, useEffect, useRef } from 'react';
import { I } from '../icons.jsx';
import * as api from '../api.js';
import { SetupPanel } from '../components/WorkPcSetup.jsx';
import RejectionList from '../components/RejectionsCard.jsx';
import CtmsQueueCard from '../components/CtmsQueueCard.jsx';
import MediaSetsCard from '../components/MediaSetsCard.jsx';

// The CTMS page: CTMS as the work PC's bridge (work_pc/ctms_bridge.py) sees
// it, and "Look mum, no hands" - the switch that lets the haulage desk run it.
//
// It talks to its own channel (/api/ctms/*), not the home agent's queue. The
// haulage desk (Claude on the home PC, through ctms_remote.py) can always LOOK;
// it can only click, type and choose while Look mum, no hands mode is on - a
// switch that lives here, that only this page can turn on, and that turns
// itself off again. Anything that books, saves, submits or deletes still waits
// for his go-ahead in the chat.

const MODE = 'Look mum, no hands';

// What the work PC is doing, in words, while it does it.
const DOING = {
  look: 'taking a picture', net: 'switching recording', see: 'looking at the screen', click: 'clicking',
  type: 'typing', key: 'pressing a key', select: 'choosing an option', scroll: 'scrolling', hover: 'pointing',
  goto: 'opening a page', back: 'going back', forward: 'going forward', reload: 'reloading the page',
  dialog: 'answering a dialog box', wait: 'waiting for the page', tabs: 'listing tabs', tab: 'switching tab',
  update: 'updating its code from GitHub', steps: 'working through a run of steps', paste: 'pasting',
  drag: 'dragging', use: 'bringing a window up', fields: 'reading the fields', probe: 'checking the window',
  ctms_item: 'working through the to-do', ctms_book: 'booking an order', ctms_check: 'looking orders up',
};
const DURATIONS = [[15, '15 min'], [60, '1 hour'], [240, '4 hours']];
const leftText = (s) => (s >= 3600 ? Math.floor(s / 3600) + ' h ' + Math.floor((s % 3600) / 60) + ' min'
  : s >= 60 ? Math.ceil(s / 60) + ' min' : s + 's');
const clock = (s) => new Date(Date.now() + s * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

// The work PC's bridge words its own messages, and its code only changes when
// it is updated, so some of them still name Claude and "Claude can act". Say
// them the way this page does.
const deskWords = (t) => String(t || '')
  .replace(/['"]Claude can act['"]/g, MODE + ' mode')
  .replace(/(^|[.!?:]\s+)Claude\b/g, '$1The haulage desk')
  .replace(/\bClaude\b/g, 'the haulage desk');

// True while this tab is on screen. Only then does the page ask for pictures
// (watch=1), so a dashboard left open in a background tab is not streaming
// CTMS screenshots up through the cloud all day.
function usePageVisible() {
  const [v, setV] = useState(document.visibilityState !== 'hidden');
  useEffect(() => {
    const f = () => setV(document.visibilityState !== 'hidden');
    document.addEventListener('visibilitychange', f);
    return () => document.removeEventListener('visibilitychange', f);
  }, []);
  return v;
}

const agoText = (s) => (s == null ? '' : s < 2 ? 'just now' : s < 60 ? Math.round(s) + 's ago'
  : s < 3600 ? Math.floor(s / 60) + ' min ago' : Math.floor(s / 3600) + ' h ago');
const hostOf = (u) => { try { return new URL(u).host; } catch { return ''; } };


// What CTMS still owes, as the desk remembers it (ctms_todo on the home PC): the notes each email and chase leaves,
// escalations, orders to update from a site's reply, bookings. The Run button (his ask 01/11: "turn execute CTMS into
// a button") types the ready ones in - ctms_run_plan says what each would type, and holds whatever it can't be sure
// of with the site's own words and a drop-down for his pick.
const TODO_KIND = { note: 'Note', update: 'Update', booking: 'Book', services: 'Services', other: 'To do' };
const ddmm = (s) => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(s || '')); return m ? m[3] + '/' + m[2] : ''; };
const PLAN_STATUS = { ready: 'Ready', held: 'Needs you', yours: 'Yours', done: 'Done in CTMS' };

function planText(p) {
  const s = p.set || {};
  if (p.kind === 'note') return `Adds "${(s.note || '').trim()}" at the end of ${(p.lines || [])[0]}'s Special Instructions`;
  const svc = s.services ? Object.entries(s.services).map(([k, on]) => (on ? k : 'no ' + k)).join(', ') : '';
  return [(p.lines || []).join(' + '), s.deliver && 'deliver ' + s.deliver,
    s.collect && 'collect ' + s.collect + (s.storage ? ' + STORAGE x' + s.storage : ''),
    { '60ft': '60ft artic', '80ft': '80ft artic', tipper: 'rigid tipper' }[s.veh] || s.veh, svc,
    s.comments && 'comment "' + s.comments + '"'].filter(Boolean).join(' · ');
}

// One doubt on a held item: what the site said, why it's held, and his pick.
function HeldCheck({ item, c, onAnswer, busy }) {
  const [val, setVal] = useState('');
  const can = (c.options || []).length > 0 || c.text;
  return (
    <div className="ctms-held">
      <b>{c.label}</b>{c.quote ? <> - they said: <q>{c.quote}</q></> : null}
      <div className="ctms-muted">{c.why}</div>
      {can && (
        <div className="ctms-held-pick">
          {(c.options || []).length ? (
            <select value={val} onChange={(e) => setVal(e.target.value)}>
              <option value="">Pick…</option>
              {c.options.map((o) => <option key={o} value={o}>{o}</option>)}
            </select>
          ) : (
            <input value={val} onChange={(e) => setVal(e.target.value)}
              placeholder={c.field === 'time' ? 'HH:MM or HH:MM-HH:MM' : c.field === 'date' ? 'DD/MM/YYYY' : 'Name and number'} />
          )}
          <button className="btn mini" disabled={!val.trim() || busy} onClick={() => onAnswer(item, c, val.trim())}>Save</button>
        </div>
      )}
    </div>
  );
}

export default function CtmsPage({ onAuthFail, pushToast, todo = [], plan = [], onSettings, rejections, onCommand,
  queue }) {
  const visible = usePageVisible();
  const [st, setSt] = useState(null);
  const [shot, setShot] = useState(null);
  const shotId = useRef(null);
  const [pending, setPending] = useState({});   // command id -> what was asked
  const [actual, setActual] = useState(false);
  const [mins, setMins] = useState(60);
  const [ctlBusy, setCtlBusy] = useState(false);
  const [answering, setAnswering] = useState(false);
  const [runBusy, setRunBusy] = useState(false);
  const [rjBusy, setRjBusy] = useState(false);
  // his X (16/11): an item taken off is hidden at once - back after two minutes if the home PC never took it off
  const [gone, setGone] = useState({});
  const hidden = (id) => !!gone[id] && Date.now() - gone[id] < 120000;
  const itemOf = (t) => todo.find((x) => x.id === t.id) || t;
  const fromReply = (t) => { const it = itemOf(t); return it.kind === 'update' && it.source === 'reply'; };
  const lastRun = st && st.todo_run;
  const running = !!(lastRun && lastRun.state === 'running');
  const runnable = plan.filter((p) => (p.status === 'ready' || p.status === 'done') && !hidden(p.id));
  const shownTodo = todo.filter((t) => !hidden(t.id));

  async function answer(item, c, value) {
    setAnswering(true);
    try {
      await api.ctmsTodoAnswer(item.id, c.field, value);
      pushToast('Noted', `${c.label}: ${value} - the plan updates in a moment.`, 'go');
    } catch (e) {
      if (e instanceof api.AuthError) onAuthFail();
      else pushToast('Not saved', String((e && e.message) || e), 'warn');
    } finally {
      setAnswering(false);
    }
  }

  // his X (16/11: "... isn't actually an email for details, but you don't know that. I do. So I want to take it off the
  // list"): the item off the list, nothing typed into CTMS. One from a site's reply also puts its order back to
  // waiting for the details, so the real email is read when it comes
  async function dismiss(t) {
    const it = itemOf(t);
    const reply = fromReply(t);
    const what = `${(it.orders || []).join(' / ')}: ${it.what}`;
    if (!window.confirm(reply
      ? `Take "${what}" off the list? That email wasn't their details - nothing is typed into CTMS, and the order goes `
        + 'back to waiting for them: the next email from the site is read as usual.'
      : `Take "${what}" off the list? Nothing is typed into CTMS for it.`)) return;
    setGone((g) => ({ ...g, [t.id]: Date.now() }));
    try {
      await api.ctmsTodoDismiss(t.id);
      pushToast('Taken off the list', reply ? 'The order waits for its details again - the next email from the site '
        + 'is read as usual.' : 'Nothing is typed into CTMS for it.', 'go');
    } catch (e) {
      setGone((g) => { const n = { ...g }; delete n[t.id]; return n; });
      if (e instanceof api.AuthError) onAuthFail();
      else pushToast('Not taken off', String((e && e.message) || e), 'warn');
    }
  }

  async function runTodo() {
    if (!window.confirm(`Type ${runnable.length} to-do item(s) into CTMS now? ${MODE} switches on for the run `
      + 'and back as it was after.')) return;
    setRunBusy(true);
    try {
      await api.ctmsTodoRun(runnable.map((p) => p.id));
      pushToast('CTMS to-do run started', `${runnable.length} item(s) - each read back before it counts.`, 'go');
    } catch (e) {
      if (e instanceof api.AuthError) onAuthFail();
      else pushToast('Not started', String((e && e.message) || e), 'warn');
    } finally {
      setRunBusy(false);
    }
  }

  // the rejection list's Send, as the to-do's Run: the ready ones sent on the work PC one after another (rejections.py)
  async function runRejections(ids) {
    if (!window.confirm(`Send ${ids.length} haulier rejection form(s) now? ${MODE} switches on for the run `
      + 'and back as it was after.')) return;
    setRjBusy(true);
    try {
      await api.ctmsRejectionRun(ids);
      pushToast('Rejection forms going', `${ids.length} - each counts only when the form says it took it.`, 'go');
    } catch (e) {
      if (e instanceof api.AuthError) onAuthFail();
      else pushToast('Not started', String((e && e.message) || e), 'warn');
    } finally {
      setRjBusy(false);
    }
  }

  // Chained timeouts rather than setInterval: fetching a picture can take
  // longer than the gap, and overlapping polls would pile up on a phone.
  useEffect(() => {
    let live = true;
    let timer = null;
    const tick = async () => {
      try {
        const s = await api.ctmsStatus(visible);
        if (!live) return;
        setSt(s);
        if (s.shot && s.shot.id !== shotId.current) {
          const sh = await api.ctmsShot();
          if (live && sh && sh.id) { shotId.current = sh.id; setShot(sh); }
        }
      } catch (e) {
        if (e instanceof api.AuthError) { onAuthFail(); return; }
      }
      if (live) timer = setTimeout(tick, visible ? 1200 : 6000);
    };
    tick();
    return () => { live = false; clearTimeout(timer); };
  }, [visible, onAuthFail]);

  // A finished command answers here - toast it, so an update never just
  // silently happens (or silently doesn't).
  useEffect(() => {
    if (!st) return;
    const done = (st.results || []).filter((r) => pending[r.id]);
    if (!done.length) return;
    done.forEach((r) => {
      if (r.ok && r.action === 'look') return;
      const title = r.ok ? ({ update: 'Work PC updating' }[r.action] || 'Done') : 'CTMS bridge: not done';
      pushToast(title, deskWords(r.detail), r.ok ? 'go' : 'warn');
    });
    setPending((p) => { const n = { ...p }; done.forEach((r) => { delete n[r.id]; }); return n; });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [st]);

  const send = async (body) => {
    try {
      const r = await api.ctmsCommand(body);
      setPending((p) => ({ ...p, [r.id]: body }));
      if (!r.online) {
        pushToast('Work PC bridge offline', 'Held for ' + ((st && st.ttl) || 60)
          + 's: it only runs if the bridge checks in by then, so nothing happens late.', 'warn');
      }
    } catch (e) {
      if (e instanceof api.AuthError) onAuthFail();
      else pushToast('Not sent', String((e && e.message) || e), 'warn');
    }
  };

  const stop = async () => {
    try {
      await api.ctmsStop();
      setPending({});
      pushToast('Stopped', 'Anything queued is cancelled and ' + MODE + ' mode is off.', 'go');
    } catch (e) {
      if (e instanceof api.AuthError) onAuthFail();
    }
  };

  const setControl = async (on) => {
    setCtlBusy(true);
    try {
      await api.ctmsControl(on, mins);
      pushToast(on ? MODE + ' mode is on' : MODE + ' mode is off',
        on ? 'The haulage desk can run CTMS for you until ' + clock(mins * 60) + '. Anything that books, saves, '
            + 'submits or deletes still waits for your go-ahead in the chat.'
          : 'The haulage desk is back to looking only. Anything it had queued is cancelled.', on ? 'warn' : 'go');
    } catch (e) {
      if (e instanceof api.AuthError) onAuthFail();
      else pushToast('Not changed', String((e && e.message) || e), 'warn');
    }
    setCtlBusy(false);
  };

  const getSetup = async (allow, auto) => {
    try {
      await api.downloadCtmsSetup(allow, auto);
      pushToast('Setup downloaded', 'Open "CTMS bridge setup.cmd" from your downloads - on the work PC.', 'go');
    } catch (e) {
      if (e instanceof api.AuthError) onAuthFail();
      else pushToast('Not downloaded', String((e && e.message) || e), 'warn');
    }
  };

  const s = (st && st.state) || {};
  const online = !!(st && st.online);
  const everSeen = !!(st && st.seen_ago != null);
  const attached = online && !!s.attached;
  const shotMeta = st && st.shot;
  const fresh = attached && !!shotMeta && shotMeta.ago < 6;
  // a recipe only looking to see which way to go isn't activity: its "not on the screen" read as a failure (02/11)
  const results = ((st && st.results) || []).filter((r) => !r.look);
  const queued = (st && st.queued) || [];
  const ctl = (st && st.control) || { armed: false, left: 0 };
  // an older bridge does not say - it refuses on its own side anyway
  const allowed = s.control !== false;
  const acting = !!ctl.armed && allowed;
  const updating = queued.some((q) => q.action === 'update') || (st && st.running && st.running.action === 'update');

  let tone = 'off';
  let head = 'Connecting…';
  let body = null;
  if (st && !everSeen) {
    head = 'Set up the work PC';
    body = <SetupPanel onDownload={getSetup} />;
  } else if (st && !online) {
    head = 'Work PC bridge offline';
    body = 'Last checked in ' + agoText(st.seen_ago) + '. '
      + (s.autostart ? 'It starts by itself when the work PC is on and you are logged in. '
        : 'Is it still running on the work PC? ')
      + 'To start it again, run the setup there (Settings > Work PC > Setup file).';
  } else if (st && !attached) {
    tone = 'warn';
    head = 'Bridge online - CTMS not open';
    body = deskWords(s.error) || 'Open CTMS in your Edge as normal; the bridge finds its window by itself.';
  } else if (st && s.view === 'window') {
    // CTMS's own window in his normal Edge - it runs in IE mode, which no
    // automation browser can open, so this is the bridge's main way in
    const w = s.window || {};
    tone = w.minimized ? 'warn' : 'on';
    head = 'Connected to CTMS';
    body = (w.title || 'CTMS') + ' - your own Edge window'
      + (w.minimized ? '. It is minimised: restore it so it can be pictured (it can sit behind other windows).' : '.');
  } else if (st) {
    tone = 'on';
    head = 'Connected to CTMS';
    body = s.tab_title || hostOf(s.tab_url);
  }

  // the to-do card, built once: under the live picture on a desktop - beside it the right-hand column was all of
  // the page (his ask 01/11: "it looks all right-hand side heavy") - and in its old place on a phone, one column
  const todoCard = (
    <div className="card statuscard">
      <div className="statushd">
        <span className="lbl">To do on CTMS</span>
        <span className={'ctms-todo-n' + (shownTodo.length ? ' some' : '')}>{shownTodo.length}</span>
      </div>
      {(plan.length ? plan : todo).filter((t) => !hidden(t.id)).slice(0, 30).map((t) => {
        const p = plan.length ? t : null;
        return (
          <div className="ctms-act ctms-todo" key={t.id}>
            <span className={'ctms-todo-kind ' + t.kind}>{t.source === 'services' ? TODO_KIND.services : (TODO_KIND[t.kind] || t.kind)}</span>
            <span className="d"><b className="mono">{(t.orders || []).join(' / ')}</b> {t.what}
              {p && p.status === 'ready' && <div className="ctms-plan">{planText(p)}</div>}
              {p && (p.explain || []).map((e) => <div className="ctms-plan why" key={e}>{e}</div>)}
              {p && p.status === 'held' && (p.checks || []).map((c) => (
                <HeldCheck key={c.field} item={p} c={c} busy={answering} onAnswer={answer} />))}
            </span>
            {p ? <span className={'ctms-plan-st ' + p.status}>{PLAN_STATUS[p.status] || p.status}</span>
              : <span className="t mono">{ddmm(t.added)}</span>}
            <button className="ctms-todo-x" disabled={running} onClick={() => dismiss(t)} aria-label="Take it off the list"
              title={fromReply(t) ? 'Not their details - take it off the list; the order waits for the real email'
                : 'Not needed - take it off the list'}>×</button>
          </div>
        );
      })}
      {shownTodo.length > 30 && <div className="ctms-muted">… and {shownTodo.length - 30} more.</div>}
      {runnable.length > 0 && (
        <div className="ctms-run">
          <button className="btn primary" disabled={running || runBusy} onClick={runTodo}>
            {running ? 'Running in CTMS…' : `Run ${runnable.length} in CTMS`}
          </button>
          <span className="ctms-muted">{MODE} switches on for the run and back as it was after. Each order
            is read back before it counts as done. One that goes wrong is backed out of, unsaved, and the rest carry on.</span>
        </div>
      )}
      {running && (
        <div className="ctms-runlog">
          <b>Running in CTMS: {(lastRun.results || []).length} of {(lastRun.ids || []).length} done.</b>
          {lastRun.on ? ` Now on ${lastRun.on}.` : ''} Leave CTMS to it for now.
          {(lastRun.results || []).map((r) => (
            <div key={r.id} className={r.ok ? 'ok' : 'bad'}>{r.ok ? '✓' : (r.held ? '–' : '✗')} {r.said}</div>))}
        </div>
      )}
      {lastRun && lastRun.state === 'done' && (
        <div className="ctms-runlog">
          <b>Last run {lastRun.ended || lastRun.at}:</b> {lastRun.said}
          {(lastRun.results || []).map((r) => (
            <div key={r.id} className={r.ok ? 'ok' : 'bad'}>{r.ok ? '✓' : (r.held ? '–' : '✗')} {r.said}</div>))}
        </div>
      )}
      <div className="ctms-muted" style={{ marginTop: shownTodo.length ? 8 : 0 }}>
        {!shownTodo.length ? 'Nothing owed - CTMS is up to date with every email, chase and reply.'
          : plan.some((p) => p.status === 'held') ? 'Held items need your pick above before the button runs them.'
            : ''}
      </div>
    </div>
  );

  // the Haulier Rejection Form's list (his 11/11: "put that on the CTMS page and make it act and look like the CTMS to do
  // list"), with the to-do wherever the to-do is
  const rejectCard = (
    <RejectionList data={rejections} run={st && st.rejection_run} busy={rjBusy} onRun={runRejections}
      onCommand={onCommand} pushToast={pushToast} />
  );

  return (
    <div className="scroll"><div className="container page-anim">
      <div className="pagehead">
        <div>
          <div className="kicker">Work PC · CTMS</div>
          <h1 className="h1">CTMS bridge</h1>
          <p>Let the haulage desk run CTMS for you: turn on {MODE} mode and watch it work here, live from the work PC.</p>
        </div>
        <div className="ctms-headbtns">
          <span className={'ctms-mode' + (acting ? ' act' : '')}
            title={acting ? 'The haulage desk is running CTMS until ' + clock(ctl.left) + '. Anything that books, saves, submits or deletes waits for your go-ahead.'
              : 'The haulage desk can look at CTMS but not click, type or choose anything in it. Turn on ' + MODE + ' mode to let it run CTMS for you.'}>
            {acting ? MODE + ' · ' + leftText(ctl.left) : 'Look only'}
          </span>
          <button className="btn red" disabled={!everSeen} onClick={stop}
            title={'Cancel anything queued and turn ' + MODE + ' mode off'}>Stop</button>
        </div>
      </div>

      <div className="ctmsgrid">
        <div className="ctms-col">
          <div className="card ctms-view">
            <div className="ctms-viewhd">
              <span className={'livepill ' + (fresh ? 'on' : online ? 'wait' : 'off')}>
                <span className="ldot" />{fresh ? 'Live' : !online ? 'Offline' : attached ? 'Waiting' : 'No CTMS tab'}
              </span>
              <span className="ctms-tab">{(shot && shot.title) || s.tab_title || 'CTMS'}</span>
              <span className="ctms-host mono">{hostOf((shot && shot.url) || s.tab_url)}</span>
              <button className="btn mini" disabled={!attached} onClick={() => send({ action: 'look' })}>Refresh</button>
              <button className="btn mini" disabled={!shot} onClick={() => setActual((v) => !v)}>{actual ? 'Fit' : 'Actual size'}</button>
            </div>
            <div className={'ctms-screen' + (actual ? ' actual' : '') + (shot && !fresh ? ' stale' : '')}>
              {shot ? <img src={'data:' + (shot.mime || 'image/jpeg') + ';base64,' + shot.data} alt="CTMS on the work PC" /> : (
                <div className="ctms-empty">
                  {I.ctms}
                  <div>{!st ? 'Connecting…' : !online ? 'Nothing to show until the work PC bridge is running.'
                    : attached ? 'The first picture is on its way…' : (deskWords(s.error) || 'No CTMS tab yet.')}</div>
                </div>
              )}
            </div>
            <div className="ctms-viewft">
              {shotMeta ? 'Picture from ' + agoText(shotMeta.ago) : ''}
              {attached && s.error ? <span className="ctms-err">{shotMeta ? ' · ' : ''}{deskWords(s.error)}</span> : null}
            </div>
          </div>
          <div className="ctms-todo-desk">
            <CtmsQueueCard data={queue} onCommand={onCommand} />
            {todoCard}{rejectCard}
            <MediaSetsCard run={st && st.book_run} onAuthFail={onAuthFail} pushToast={pushToast} />
          </div>
        </div>

        <div className="ctms-col">
          <div className="card statuscard">
            <div className="statushd">
              <span className={'sdot ctms-dot ' + tone} />
              <b className="ctms-head">{head}</b>
              {everSeen && <span className="stime mono">{online ? 'checked in ' + agoText(st.seen_ago) : ''}</span>}
            </div>
            <div className="statusdetail">{body}</div>
            {everSeen && (s.machine || s.browser) && (
              <div className="ctms-muted" style={{ marginTop: 8 }}>
                {[s.machine, s.browser, s.match ? 'tabs matching "' + s.match + '"' : '',
                  s.autostart ? 'starts when you log in' : ''].filter(Boolean).join(' · ')}
              </div>
            )}
            {online && s.dialog && <div className="ctms-warnbox">A dialog box is open in CTMS: {s.dialog}</div>}
            {online && st.running && (
              <div className="ctms-busy"><span className="spin" />
                {st.running.by === 'home PC' ? 'The haulage desk is ' : 'Work PC is '}
                {st.running.action === 'capture' ? 'capturing "' + st.running.name + '"' : DOING[st.running.action] || st.running.action}…
              </div>
            )}
            {everSeen && (
              <div className="ctms-code">
                <span className="ctms-muted">
                  Bridge code: <span className="mono">{s.code || (s.version ? 'v' + s.version : '?')}</span>
                  {s.code_at ? ' · since ' + s.code_at.replace('T', ' ').slice(0, 16) : ''}
                </span>
                <span className="ctms-codebtns">
                  {/* updating it, its setup file and the by-hand way live in Settings now (his ask 03/11) */}
                  <button className="btn mini" onClick={onSettings} title="Update the work PC, its setup file, the code to download">
                    {updating ? <span className="spin" /> : 'Update / setup in Settings'}
                  </button>
                </span>
              </div>
            )}
            {s.rolled_back && <div className="ctms-warnbox">Rolled back: {deskWords(s.rolled_back)}</div>}
          </div>

          <div className={'card statuscard ctms-control' + (acting ? ' on' : '')}>
            <div className="statushd">
              <span className="lbl">{MODE}</span>
              <button className={'switch' + (acting ? ' on' : '')} style={{ marginLeft: 'auto' }}
                role="switch" aria-checked={acting} aria-label={MODE + ' mode'} disabled={!online || !allowed || ctlBusy}
                onClick={() => setControl(!ctl.armed)}>
                <span className="knob" />
                <span className="swlabel">{acting ? leftText(ctl.left) + ' left' : 'Turn on'}</span>
              </button>
            </div>
            <div className="ctms-sub">
              {acting
                ? <>The haulage desk is running CTMS for you until {clock(ctl.left)}, doing what you ask in the chat.
                    Anything that books, saves, submits or deletes waits for your go-ahead. It never touches the sign-in page.</>
                : <>Let the haulage desk run CTMS for you: turn this on and it clicks, types and chooses while you
                    watch, then switches itself off again. Until then it can only look.</>}
            </div>
            {!allowed && online && (
              <div className="ctms-warnbox">This work PC is set to look only. To let the haulage desk run CTMS, run{' '}
                <span className="mono">python ctms_bridge.py --allow-control</span> there.</div>
            )}
            {!acting && allowed && (
              <div className="ctms-durs">
                <span className="ctms-muted">For</span>
                {DURATIONS.map(([m, label]) => (
                  <button key={m} className={'chip' + (mins === m ? ' active' : '')} onClick={() => setMins(m)}>{label}</button>
                ))}
              </div>
            )}
          </div>

          <div className="ctms-todo-phone">{todoCard}{rejectCard}</div>

          <div className="card statuscard">
            <div className="statushd"><span className="lbl">Activity</span></div>
            {queued.map((q) => (
              <div className="ctms-act" key={'q' + q.id}>
                <span className="ctms-actdot wait" />
                <span className="t mono">{q.age}s</span>
                <span className="d">{q.by === 'home PC' && <span className="ctms-by">Haulage desk</span>}
                  {q.action}{q.name ? ' "' + q.name + '"' : ''}: waiting for the work PC</span>
              </div>
            ))}
            {results.slice(0, 10).map((r) => (
              <div className="ctms-act" key={r.id + '-' + r.at}>
                <span className={'ctms-actdot ' + (r.ok ? 'ok' : 'bad')} />
                <span className="t mono">{r.at}</span>
                <span className="d">{r.by === 'home PC' && <span className="ctms-by">Haulage desk</span>}{deskWords(r.detail)}</span>
              </div>
            ))}
            {!queued.length && !results.length && <div className="ctms-muted">Nothing yet.</div>}
          </div>
        </div>
      </div>
    </div></div>
  );
}
