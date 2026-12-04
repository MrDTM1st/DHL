// Domain helpers, ported from the logic the original inline dashboard ran in
// the browser (region2-emailer/cloud/server.py) and kept faithful to the real
// tracker-record shape the home agent pushes:
//   { id, orders[], materials, product_codes[], to, delivery_date (dd/mm/yyyy),
//     emailed_at, chases, reply_at, ooo_at, sendoff_ready, site, worksite,
//     postcode, collection_site, collection_pc, details{}, missing[], loose_ballast }

// ONE postcode normaliser lives in geo.js (it owns the geocode cache these keys
// index). Re-exported here so existing importers don't have to change - two
// copies is exactly how cache keys drift apart and pins go missing.
import { pcNorm, outcodeOf } from './geo.js';
import { namedPhones, phonesIn } from './phone.js';
export { pcNorm };

// Every collection point on the record, one shape regardless of age: newer
// records carry a `collections` list (a job can load at SEVERAL sites - e.g.
// 6055263 collects at Trackwork Moll AND Cemex Somercotes), older ones only
// the single collection_site/pc pair.
export function collectionsOf(r) {
  const list = (r.collections || []).filter((c) => c && (c.site || c.pc));
  if (list.length) return list;
  if (r.collection_site || r.collection_pc) {
    return [{ site: r.collection_site || '', pc: r.collection_pc || '' }];
  }
  return [];
}

// Days from today to a dd/mm/yyyy string. null if unparseable.
export function wlDays(dd) {
  const m = String(dd || '').match(/(\d{2})\/(\d{2})\/(\d{4})/);
  if (!m) return null;
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const dt = new Date(+m[3], +m[2] - 1, +m[1]);
  return Math.round((dt - today) / 86400000);
}

export function within3(dd) {
  const n = wlDays(dd);
  return n !== null && n >= 0 && n <= 3;
}

// The redesign's chosen urgency trigger: a delivery inside 3 days, or a loose
// ballast job (which always needs booking attention).
export function isUrgent(r) {
  return within3(r.delivery_date || r.date) || !!r.loose_ballast;
}

// Ready to book (his colours, 31/10): the site has replied and nothing it must tell us is missing, so the job only
// wants booking - purple on the map. The rest are still being chased - red, a reply that left something out
// included. An ad hoc or DTS job comes with its details on the form. Booked jobs are not here at all: the home PC
// takes them off.
// A Network Rail date email still to send, or an earlier day still waiting on their answer (nr_date.py, his 09/11).
export function nrOpen(r) {
  const s = ((r && r.nr_date) || {}).state;
  return s === 'to_send' || s === 'sent';
}

// Held on the day we offered while Network Rail is asked about the site's earlier day - not ready to book.
export function nrHeld(r) {
  return nrOpen(r) && r.nr_date.kind === 'earlier';
}

// Working days (Mon-Fri) from today to a dd/mm/yyyy day: 0 today, negative once it has gone; null if unparseable.
export function workdaysTo(dd) {
  const n = wlDays(dd);
  if (n === null) return null;
  const day = new Date(); day.setHours(0, 0, 0, 0);
  let count = 0;
  const step = n >= 0 ? 1 : -1;
  for (let i = 0; i !== n; i += step) {
    day.setDate(day.getDate() + step);
    if (day.getDay() !== 0 && day.getDay() !== 6) count += step;
  }
  return count;
}

// A Network Rail date change that needs him (nr_date.py, since 25/11 run by itself): held for him with the reason, a
// "no" the site still has to hear about, an email that would not send, an ask close to the day with no answer - or,
// while it isn't running by itself (auto: panel.nr_auto), one still to send.
export function nrNeedsYou(r, auto) {
  const n = (r && r.nr_date) || null;
  if (!n) return false;
  if (n.held || n.tell_site) return true;
  if (n.state === 'to_send' && (n.send_failed || (auto && auto.mode !== 'live'))) return true;
  if (n.state === 'sent' && n.kind === 'earlier') {
    const d = workdaysTo(n.asked);
    return d !== null && d <= 2;
  }
  return false;
}

// What the desk did about it lately - sent, answered, told - so the card shows what happened for a couple of days.
export function nrRecent(r, days = 2) {
  const n = (r && r.nr_date) || {};
  const last = [n.sent_at, n.answered_at, n.told_site_at].filter(Boolean).sort().pop();
  if (!last) return false;
  const t = new Date(String(last).replace(' ', 'T'));
  return !Number.isNaN(t.getTime()) && Date.now() - t.getTime() < days * 86400000;
}

export function isReady(r) {
  if (r.kind === 'adhoc' || r.kind === 'dts') return true;
  if (r.kind === 'pinned' || r.kind === 'collection') return false;
  if (nrHeld(r)) return false;
  if (r.ctms_veh) return true;      // a Veh Type filled in CTMS - the details are in, by phone or otherwise (30/10)
  if (r.phoned_at) return true;     // updated over the phone: its form asks everything the job needs (03/11)
  return !!r.reply_at && Array.isArray(r.missing) && r.missing.length === 0;
}

export function urgScore(r) {
  return (within3(r.delivery_date || r.date) ? 2 : 0) + (r.loose_ballast ? 1 : 0);
}

export function ordLabel(r) {
  return (r.orders || []).join(' / ');
}

// Pipeline stage 0..3 (Drafted -> Emailed -> Reply -> Sent off) from the real
// timestamp fields.
export function stageOf(r) {
  if (r.sendoff_ready) return 3;
  if (r.reply_at) return 2;
  if (r.emailed_at) return 1;
  return 0;
}

export const STAGES = ['Drafted', 'Emailed', 'Reply in', 'Sent off'];

export function statusLabel(r) {
  if (r.kind === 'adhoc') return 'Ad hoc — CSV ready';
  if (r.kind === 'dts') return 'DTS — CSV ready';
  // pinned by hand: there is no tracker record behind it, so none of the
  // stage fields below mean anything for one of these
  if (r.kind === 'pinned') return r.booked ? 'By hand — booked in'
    : (r.tracked ? 'By hand — tracked' : 'By hand — map only');
  if (nrHeld(r)) return 'Waiting on Network Rail - earlier day asked (' + dateShort(r.nr_date.asked) + ')';
  if (isReady(r)) return 'Ready to book';
  // an email came in about it before anyone asked (his 27/11): no ask went - he checks it and puts the details in CTMS
  if (r.details_in) return 'Email in about it - check it, then CTMS';
  if (r.reply_at) return (r.missing || []).length ? 'Replied — still needs ' + r.missing.join(', ') : 'Replied';
  if (r.ooo_at) return 'Out of office';
  if ((r.chases || 0) > 0) return 'Chased ×' + r.chases;
  if (r.emailed_at) return 'Awaiting reply';
  return 'Drafted';
}

export function isAmberStatus(r) {
  return !!r.ooo_at || (r.chases || 0) > 0;
}

// Human due text from delivery_date.
export function dueText(r) {
  const n = wlDays(r.delivery_date || r.date);
  if (n === null) return r.delivery_date ? 'due ' + r.delivery_date : '';
  if (n < 0) return Math.abs(n) + 'd overdue';
  if (n === 0) return 'due today';
  if (n === 1) return 'due tomorrow';
  return 'due in ' + n + 'd';
}

// dd/mm short form for compact display.
export function dateShort(dd) {
  const m = String(dd || '').match(/(\d{2})\/(\d{2})\/(\d{4})/);
  return m ? m[1] + '/' + m[2] : String(dd || '');
}

// "2026-11-02 07:42" -> "02/11 07:42"
export function stamp(at) {
  const s = String(at || '');
  return s.length >= 16 ? s.slice(8, 10) + '/' + s.slice(5, 7) + ' ' + s.slice(11, 16) : s;
}

// The email that came in about an order before anyone asked (build_drafts, his 27/11): who, when, what it is called,
// where it is filed - and the delivery's orders it doesn't name. Never said to be the details: which mail of a
// forwarded thread holds them can't be told for sure, so he checks it.
export function mailInText(r) {
  const m = (r && r.details_in) || null;
  if (!m) return '';
  const named = m.named || r.orders || [];
  const unnamed = (r.orders || []).filter((o) => !named.includes(o));
  return [m.who || m.sender, stamp(m.when)].filter(Boolean).join(' ')
    + (m.subject ? ': "' + m.subject + '"' : '') + (m.folder ? ' (' + m.folder + ')' : '')
    + (unnamed.length ? ' - it doesn\'t name ' + unnamed.join(' / ') + ', check it covers them' : '');
}

// The materials team's answer to an escalation, in a line (his 02/11: "usually when we escalate, the people from
// the network rail team will either give us a screenshot of another email contact or like type in another email
// contact ... it's best you tell us") - who, when, and what they gave.
export function answerText(e) {
  if (!e || !e.at) return '';
  const what = (e.contacts || []).length ? 'contact: ' + e.contacts.join(', ')
    : e.pictures ? 'a screenshot of the contacts - open their email'
      : 'no contact in their words - open their email';
  return (e.team || 'The materials team') + (e.from ? ' (' + e.from + ')' : '') + ' answered ' + stamp(e.at)
    + ' with ' + what;
}

// A reply without details that we have since emailed back about - the order is waiting on them again.
export function emailedBack(r) {
  return !!(r && r.needs_info && r.needs_info.at && r.last_emailed_at && r.last_emailed_at > r.needs_info.at);
}

// Detail-field helpers for the tracker's parsed delivery-detail chips.
export const DFIELDS = [
  ['date', 'Date'], ['time', 'Time'], ['offloading', 'Offload'], ['artic_access', 'Artic'],
  ['rear_steer', 'Rear steer'], ['vehicle', 'Vehicle'], ['pts', 'PTS'],
  ['what3words', 'W3W'], ['contact', 'Contact'],
];

export function detVal(k, v) {
  if (!v) return '';
  if (k === 'time') return v.earliest ? (v.latest ? v.earliest + '-' + v.latest : v.earliest) : '';
  if (k === 'contact') return [v.name, v.phone].filter(Boolean).join(' ');
  return v.value || '';
}

// Who to ring at the site, and on which numbers: { name, calls: [{number, name}], from }.
// The site's REPLY wins - that is the person who answered, often with a better
// number or a second contact. Before a reply, the contact on the order itself
// (site_phone / site_contact, which the home PC adds from the extract). Ad hocs
// carry the request form's contact in details.contact, the same as a reply.
// The map's pins (order_pin.py) less the ones the tracker has too: a pinned AND tracked order would show twice, and
// the pin's brief can't do what the tracker record's does - the Call number, the phone update, Book (his 04/12).
// Collection records don't count: their orders are the supplier's ask, not the delivery.
export function livePins(pins, records) {
  const tracked = new Set();
  (records || []).forEach((r) => {
    if (r && r.kind !== 'collection') (r.orders || []).forEach((o) => tracked.add(String(o).trim()));
  });
  return (pins || []).filter((p) => !(p.orders || []).some((o) => tracked.has(String(o).trim())));
}

export function siteContactOf(r) {
  const c = (r && r.details && r.details.contact) || {};
  let calls = namedPhones([c.raw, c.phone].filter(Boolean).join(' / '));
  let from = 'reply';
  if (calls.length && c.name) calls[0] = { ...calls[0], name: c.name };
  if (!calls.length) {
    calls = phonesIn(r && r.site_phone).map((number) => ({ number, name: (r && r.site_contact) || '' }));
    from = calls.length ? 'order' : '';
  }
  return { name: c.name || (r && r.site_contact) || '', calls, from };
}

// What a job can need from a haulier, in the contact sheet's OWN capability
// names, matched EXACTLY. A need is met by ANY one of its `any` list. Matching
// on bits of words is how "artic" found Artic Tipper and "rigid" found Rigid
// Tipper, so firms that run nothing but tippers were offered
// bagged ballast and pallets they cannot carry (Delali, 30/10: "some of the
// hauliers that are listed for certain orders are not even supposed to be on
// there").
const needOf = (label, ...any) => ({ label, any });
const TIPPER = needOf('tipper', 'Rigid Tipper', 'Artic Tipper');
const RIGID_TIPPER = needOf('rigid tipper', 'Rigid Tipper');
const HIAB = needOf('rigid or artic hiab', 'Rigid Hiab', 'Artic Hiab');
const RIGID_HIAB = needOf('rigid hiab', 'Rigid Hiab');
const ARTIC_HIAB = needOf('artic hiab', 'Artic Hiab');
const HIAB_OR_MOFFETT = needOf('hiab or moffett', 'Rigid Hiab', 'Artic Hiab', 'Moffett');
const MOFFETT = needOf('moffett', 'Moffett');
// a hiab wagon is a flatbed with a crane, so it carries flat work too
const RIGID_FLAT = needOf('rigid flat', 'Short Flat', 'Rigid Hiab');
const ARTIC_FLAT = needOf('artic flat', 'Artic Flat', 'Artic Hiab', '60ft Flat', 'Trombone (80ft +)');
const FLAT_60 = needOf('60ft flat', '60ft Flat', 'Trombone (80ft +)');
const TROMBONE = needOf('trombone (80ft+)', 'Trombone (80ft +)');
const ANY_FLAT = needOf('flatbed', 'Artic Flat', 'Short Flat', '60ft Flat', 'Rigid Hiab', 'Artic Hiab', 'Wagon & Drag');
// no stated material or vehicle: still a load on a flatbed, a curtain or a
// van - never a tipper-only or log-grab-only firm
const GENERAL = needOf('flatbed, curtain or van', ...ANY_FLAT.any, 'Artic Curtain', 'Vans', '7.5T', 'Trombone (80ft +)');
// a luton or a tail-lift wagon: a van or a 7.5-tonner
const SMALL = needOf('van or 7.5t', 'Vans', '7.5T');
const RAIL = needOf('rail / S&C', 'Rail / S&C');
const WHEELSETS = needOf('wheelsets', 'Wheelsets');
const REAR_STEER = needOf('rear steer', 'Rear Steer', 'Remote Rear Steer');
const PTS = needOf('PTS', 'PTS');

// CTMS vehicle codes, decoded. Delali (24/07): "NR_ART_40_CT means artic
// curtain". The codes compose: ART(IC)=artic, CT=curtain, FL=flat,
// TAIL=tail-lift, TIP=tipper, TROM=trombone, RIG=rigid, a bare number =
// trailer length in ft, <n>T = tonnage. Known examples: NR_ART_40_CT (artic
// curtain 40ft), NR_ARTIC_FL / NR_40ft Artic Flatbed (artic flat),
// NR_60_ART_FL (artic flat 60ft), NR_TROM_80ft (trombone), NR_FLAT_RIG (rigid
// flat), NR_7.5T_TAIL (7.5t tail-lift), NR_R_TIP26_8 (26t rigid tipper - the
// stoneblower wagon), NR_TRANSIT. A reply's own word ("rigid", "18t") lands
// here too. `need` is only set when the code says exactly which vehicle,
// because needsFor treats it as a HARD filter.
export function vehicleInfo(code) {
  const c = String(code || '').toUpperCase().trim();
  if (!c) return { label: '', need: null, weight: null, rigid: false, artic: false };
  const artic = /ART/.test(c);
  const curtain = /(^|_)CT(_|$)|CURT/.test(c);
  const flat = /(^|_)FL(_|$)|FLAT/.test(c);
  const tail = /TAIL|_TL(_|$)/.test(c);
  const trombone = /TROM/.test(c);
  const tipper = /TIP/.test(c);
  const van = /TRANSIT|(^|_)VAN/.test(c);
  const weight = (c.match(/(\d+(?:\.\d+)?)\s?T(_|$|\s)/) || [])[1] || null;
  const len = (c.match(/(^|_)(\d{2})(_|$|FT)/) || [])[2] || null;
  // a tonnage is a rigid's (7.5t, 18t, 26t) - artics are never coded by weight
  const rigid = !artic && !van && (/RIG|R_TIP/.test(c) || !!weight);
  const bits = [];
  if (weight) bits.push(weight + 't');
  if (artic) bits.push('artic');
  else if (rigid && !weight) bits.push('rigid');
  if (trombone) bits.push('trombone');
  else if (tipper) bits.push('tipper');
  else if (curtain) bits.push('curtain');
  else if (flat) bits.push('flat');
  if (van) bits.push('van');
  if (len && !weight) bits.push(len + 'ft');
  if (tail) bits.push('tail-lift');
  let vneed = null;
  if (trombone || (len && +len >= 80)) vneed = TROMBONE;
  else if (tipper) vneed = rigid ? RIGID_TIPPER : TIPPER;
  else if (artic && curtain) vneed = needOf('artic curtain', 'Artic Curtain');
  else if (artic && flat) vneed = len === '60' ? FLAT_60 : ARTIC_FLAT;
  else if (van) vneed = needOf('van', 'Vans');
  else if (weight === '7.5') vneed = needOf('7.5t', '7.5T');
  else if (rigid && !weight) vneed = RIGID_FLAT;      // NR_FLAT_RIG, NR_Rigid, "rigid"
  return { label: bits.join(' '), need: vneed, weight, rigid, artic };
}

// "72x ballast", "15x ballast, 7x aggregate", "10x 1t bags of ballast" ->
// how many 1t bags. 0 when the summary gives no count.
function bagsIn(mats) {
  let n = 0;
  for (const m of mats.matchAll(/(\d+)\s*x\s*[^,;]*?(ballast|aggregate|bag)/g)) n += +m[1];
  return n;
}

// Bagged ballast weighs its bag count in tonnes: "if it's 60 bags of ballast,
// it will always be 60 tons" (Delali, 01/11). The bags of ballast on an order
// that is nothing else - 0 when anything else is on it (an aggregate bag's
// weight isn't known), so its weight then comes from CTMS.
const BAG_KG = 1000;
function ballastBags(materials) {
  const parts = String(materials || '').split(/[,;]/).filter((p) => p.trim());
  let n = 0;
  for (const p of parts) {
    const m = p.match(/^\s*(\d+)\s*x\s*.*\bballast\b/i);
    if (!m) return 0;
    n += +m[1];
  }
  return n;
}

// The longest length named in the materials, in metres ("18.288m", "36 m",
// "60ft"), or null.
function longestMetres(mats) {
  const ms = [...mats.matchAll(/(\d+(?:\.\d+)?)\s*m\b/g)].map((m) => +m[1]);
  const fs = [...mats.matchAll(/(\d+(?:\.\d+)?)\s*(?:ft|feet)\b/g)].map((m) => +m[1] * 0.3048);
  const all = ms.concat(fs).filter((x) => x > 0 && x < 200);
  return all.length ? Math.max(...all) : null;
}

// Which vehicle a job needs, from its materials and the site's answers - the
// way Delali books them:
//   * bagged ballast/aggregate: a HIAB wagon (the site offloads it with ours),
//     and over 20 bags it is artics - "an artic HIAB only takes 20 bags; the
//     booking splits it later" (30/10). Bags never needed the 'Bags' flag
//     (only 27 firms carry it - two dozen able firms were being left out).
//   * loose ballast and stoneblower stone: TIPPED, so a tipper. Stoneblowers
//     book on NR_R_TIP26_8, the 26t rigid tipper (29/10).
//   * sleepers, bearers and troughing: "sleepers go on rigids and artics,
//     rigid hiabs and artic hiabs" (15/09) - a hiab of either size, or any
//     flatbed when the site offloads them itself.
//   * rails and S&C: the Rail / S&C fleet. Over 60ft (18.3m) only a trombone
//     takes them.
//   * wheelsets: the firms flagged for wheelsets.
//   * PTS only ever for rails (S&C with them) - "PTS is only for Rails" (his
//     rule, 01/11); rear steer never on a rigid (his rule, 30/10) - it is an
//     artic thing.
//   * a HIAB load's WEIGHT - bagged ballast's bag count in tonnes, else off its
//     order card in CTMS (the CTMS look-up reads it) - decides rigid or artic
//     where nobody named a vehicle - his figures
//     (31/10): a rigid HIAB takes up to 10,000 kg, an artic HIAB 20,280 kg. A
//     5.1t load the site asked rear steer for goes on a rigid, which never needs
//     it - and then our fleet's rigids can take it (01/11). No HIAB, or a
//     Moffett: those limits aren't set, so nothing is decided by weight there.
// Returns the needs ({label, any[]}) plus what the job is, for the ranking, and
// what the brief must say: `notes` (facts it went on) and `checks` - anything
// it could not be sure of. "If you ever need to make a guess, you have to tell
// me" (Delali, 01/11): a guess is never passed off as fact.
const RIGID_HIAB_KG = 10000;
const ARTIC_HIAB_KG = 20280;
const kgText = (kg) => `${Math.round(kg).toLocaleString('en-GB')} kg`;

export function jobOf(r) {
  const d = r.details || {};
  const mats = ((r.materials || '') + ' ' + (r.product_codes || []).join(' ')).toLowerCase();
  const vi = vehicleInfo((d.vehicle || {}).value || '');
  const off = (d.offloading || {}).value || '';
  const noArtics = (d.artic_access || {}).value === 'no';
  // Mirrors is_loose_ballast() in build_drafts.py: ballast AND loose. The stock
  // code is the last resort and the only one that works on records written
  // before the summary kept the word: the tracker keeps product_codes even when
  // materials has collapsed to "80x ballast". Verified against
  // Synergy_DHL_Haulier_Extract_260826a:
  //     0057/100500/001 = Track ballast (50mm) - Loose
  //     0057/100500/002 = Track ballast (50mm) - 1 tonne bags
  const looseCode = (r.product_codes || []).some((c) => String(c).trim().endsWith('100500/001'));
  const stoneblower = /stone\s*-?\s*blower/.test(mats);
  // his 24/11: "if a ballast order is loose, its a loose ballast order" - loose aggregate / MOT Type 1 too (7116946)
  const loose = !!r.loose_ballast || looseCode
    || (/\bloose\b/.test(mats) && /ballast|aggregate|\bmot\b|type\s*1\b|scalping|chipping|\bstone\b/.test(mats));
  const bagged = !loose && !stoneblower && /ballast|aggregate|\bbags?\b/.test(mats);
  const bags = bagged ? bagsIn(mats) : 0;
  // the load's weight: bagged ballast's bags in tonnes ("always"), else what CTMS says
  const bagKg = bagged ? ballastBags(r.materials) * BAG_KG : 0;
  const kg = bagKg || (Number(r.ctms_weight) > 0 ? Number(r.ctms_weight) : null);
  const whence = () => (bagKg ? `${bagKg / BAG_KG} bags of ballast at 1 t each - ${kgText(kg)}` : `${kgText(kg)} in CTMS`);
  // each line on its own: a sleeper's stock line can name the rail it is for
  // ("... BASEPLATE FOR INCLINED CEN56 RAIL", "GUARD RAIL SLEEPER", "SWITCH
  // BEARER") and is still a sleeper
  const items = String(r.materials || '').split(/[,;]/).concat(r.product_codes || [])
    .map((x) => String(x).toLowerCase());
  const isSleeper = (x) => /sleeper|bearer|trough/.test(x);
  const sleepers = items.some(isSleeper);
  const railItems = items.filter((x) => !isSleeper(x) && /\brails?\b|s&c|switch|crossing|half set/.test(x));
  const rails = railItems.length > 0;
  const metres = rails ? longestMetres(railItems.join(' ')) : null;
  const wheelsets = /wheelset/.test(mats);
  // lifted off by our HIAB: said so, or not said on bags and sleepers
  const lifted = !loose && !stoneblower && !rails && (off === 'HIAB' || (!off && (bagged || sleepers)));
  const byWeight = !vi.need && !noArtics && lifted && kg !== null
    ? (kg <= RIGID_HIAB_KG ? 'rigid' : 'artic') : null;
  const rigid = vi.rigid || noArtics || byWeight === 'rigid';
  const out = [];
  if (loose || stoneblower) out.push(vi.need === RIGID_TIPPER ? RIGID_TIPPER : TIPPER);
  if (rails) {
    out.push(RAIL);
    if (metres !== null && metres > 18.3) out.push(TROMBONE);
    else if (metres !== null && metres > 13.72) out.push(FLAT_60);   // longer than 45 ft: 13.716 m short rails go on a 40ft artic (his 10/11)
  }
  if (wheelsets) out.push(WHEELSETS);
  // offloading - what lifts it off at the site
  if (!loose && !stoneblower) {
    // more than an artic hiab's 20 bags, an artic named outright, or over a rigid HIAB's weight
    const big = (bags > 20 && !noArtics) || vi.artic || byWeight === 'artic';
    const hiab = big ? ARTIC_HIAB : (rigid ? RIGID_HIAB : (rails && !noArtics ? ARTIC_HIAB : HIAB));
    if (off === 'MOFFETT') out.push(MOFFETT);
    else if (off === 'BOTH') out.push(HIAB_OR_MOFFETT);
    else if (off === 'HIAB') out.push(hiab);
    else if (off === 'SITE/NONE') {
      if (bagged || sleepers) out.push(big ? ARTIC_FLAT : (rigid ? RIGID_FLAT : ANY_FLAT));
    } else if (bagged || sleepers) out.push(hiab);   // not said: they need our lifting gear
  }
  const rearSaid = ((d.rear_steer || {}).value) === 'yes';
  if (rearSaid && !rigid) out.push(REAR_STEER);
  if (((d.pts || {}).value) === 'yes' && rails) out.push(PTS);
  // a stated vehicle is a requirement too - unless a need already there is
  // stricter (an artic hiab is an artic flat with a crane)
  if (vi.need && !out.some((n) => n.any.every((c) => vi.need.any.includes(c)))) out.push(vi.need);
  // an ad hoc form often names its vehicle in the free text instead
  // ("3.5 - 7.5 tonne luton with tail lift required")
  const said = (mats + ' ' + String(r.weight || '') + ' ' + String(r.product || '')).toLowerCase();
  if (!vi.need && /luton|tail\s*-?\s*lift/.test(said)) out.push(SMALL);
  if (!out.length) out.push(GENERAL);
  const notes = [], checks = [];
  const counted = ctmsCount(r);          // CTMS's weight against the extract's count (his 27/11): the NOT CERTAIN box
  if (counted) checks.push(counted.said);
  if (byWeight === 'rigid') notes.push(`${whence()} - a rigid HIAB (up to ${kgText(RIGID_HIAB_KG)})`);
  if (byWeight === 'artic') {
    notes.push(`${whence()} - ` + (kg > ARTIC_HIAB_KG
      ? `more than one artic HIAB (${kgText(ARTIC_HIAB_KG)} each) - the booking splits it`
      : `an artic HIAB (over ${kgText(RIGID_HIAB_KG)})`));
  }
  if (rearSaid && rigid) notes.push('Rear steer left off: the site said yes, but this goes on a rigid - a rigid never needs it');
  // only once the site has answered - before that the whole brief is still being chased
  if (r.reply_at) {
    const oc = d.offloading || {};
    if (off === 'BOTH') checks.push('Offloading: the site named a HIAB and a Moffett - which one?');
    else if (off && oc.confidence === 'amber') checks.push(`Offloading read as ${off} from "${oc.raw || ''}" - not certain`);
    if (!off && (bagged || sleepers) && !loose && !stoneblower) checks.push('Offloading not answered - taken as our HIAB');
    if (lifted && !vi.need && !noArtics && kg === null) {
      checks.push(`Weight not read from CTMS yet - rigid or artic is open (a rigid HIAB takes up to ${kgText(RIGID_HIAB_KG)})`
        + (rearSaid ? '; rear steer only counts on an artic' : ''));
    }
    if (off === 'MOFFETT') checks.push("The most a Moffett carries isn't set - check the weight fits");
    if (off === 'SITE/NONE' && (bagged || sleepers) && !vi.need && !noArtics) {
      checks.push("No HIAB: rigid or artic is open - the most a rigid takes without a HIAB isn't set");
    }
  }
  // ballastBags: the 1 t bags when the order is nothing but bagged ballast - the Book form shares them out by his 10 + 20
  return { need: out, rails, metres, rearSteer: out.includes(REAR_STEER), kg, byWeight, notes, checks,
    ballastBags: bagKg ? bagKg / BAG_KG : 0 };
}

// What a job needs from a haulier - [{label, any[]}], each met by ANY of its
// capabilities. Drives the haulier capability match.
export function needsFor(r) {
  return jobOf(r).need;
}

// Which NR materials team owns this order's product - the escalation route
// when the site contact can't be reached ("ask the steel materials people for
// an alternative contact"). Mirrors build_drafts.product_type's keywords.
// Returns 'rails' | 'ballast' | 'sleepers' | null.
export function materialsTypeFor(r) {
  const d = ((r.materials || '') + ' ' + (r.product_codes || []).join(' ')).toUpperCase();
  // troughing belongs to the sleepers team (it's literally in their name);
  // S&C call-offs come FROM Steel Materials, so switches/crossings go there
  if (d.includes('SLEEPER') || d.includes('TROUGH')) return 'sleepers';
  if (d.includes('BALLAST')) return 'ballast';
  if (d.includes('RAIL') || d.includes('SWITCH') || d.includes('CROSSING') || d.includes('S&C')) return 'rails';
  return null;
}

// A DTS whose delivery site can't be reached: the email to Network Rail's
// Supplier Queries team asking for another contact (his rule 09/11/2026; Supplier Queries, not Order Management, 10/11).
// `om` is the agent's panel.om ({team, dts: {ref: {tried, asked}}}): tried =
// our emails about the DTS to someone outside DHL (Sent Items). The DTS's own
// contact is usually just a name and a phone number, so the call is written
// in for him to check before he sends. Returns {to, subject, message}.
export function omAltContact(r, om) {
  const refs = (r.orders || []).map(String);
  const ref = refs.join(' / ');
  const site = r.worksite || r.site || '';
  const t = (r.details || {}).time || {};
  const win = t.earliest ? ` (${t.earliest}${t.latest ? ' - ' + t.latest : ''})` : '';
  const c = (r.details || {}).contact || {};
  const name = String(c.name || r.name || '').trim();
  const nice = name.toLowerCase().replace(/\b\w/g, (ch) => ch.toUpperCase());
  const tried = [];
  if (name || c.phone) tried.push(`- ${[nice, c.phone].filter(Boolean).join(', ')} (the contact on the DTS): called, no answer`);
  const seen = new Set();
  refs.forEach((o) => (((om && om.dts) || {})[o] || {}).tried?.forEach((x) => {
    const k = `${x.to}|${x.at}`;
    if (seen.has(k)) return;
    seen.add(k);
    tried.push(`- ${x.name && x.name.toLowerCase() !== x.to ? x.name + ' <' + x.to + '>' : x.to}: emailed ${String(x.at || '').slice(0, 16)}, no reply`);
  }));
  const coll = (r.collections && r.collections[0]) || { site: r.collection_site, pc: r.collection_pc };
  const lines = ['Hi,', '',
    `I have been trying to reach the delivery site contact for DTS ${ref} but I have not managed to get hold of them.`, '',
    `DTS: ${ref}`,
    `Delivery site: ${[site, r.postcode].filter(Boolean).join(', ')}`,
    `Delivery date: ${r.delivery_date || 'not given'}${win}`];
  if (coll && (coll.site || coll.pc)) lines.push(`Collection: ${[coll.site, coll.pc].filter(Boolean).join(', ')}${r.collection_date ? ' on ' + r.collection_date : ''}`);
  lines.push('', 'Who I have tried:', ...(tried.length ? tried : ['- (nobody named on the DTS)']), '',
    'Could you send me an alternative contact for the delivery site so I can get the delivery booked in?', '',
    'Kind regards');
  return {
    to: ((om && om.team) || {}).email || 'supplierqueries@networkrail.co.uk',
    subject: `${ref} ${site} ${r.postcode || ''} - alternative contact needed`.replace(/\s+/g, ' ').trim(),
    message: lines.join('\n'),
  };
}

// Is any leg of this job at night (window starting 20:00-05:59) or on a
// weekend? Some carriers avoid that work - DHL NOC in particular - so the
// ranking needs to know. Returns e.g. ['night', 'weekend'] or [].
export function nightWeekendFor(r) {
  const d = r.details || {};
  const rl = r.return_leg || null;
  const dates = [r.delivery_date, r.collection_date,
    rl && rl.collection_date, rl && rl.delivery_date].filter(Boolean);
  const weekend = dates.some((dd) => {
    const m = String(dd).match(/(\d{2})\/(\d{2})\/(\d{4})/);
    if (!m) return false;
    const day = new Date(+m[3], +m[2] - 1, +m[1]).getDay();
    return day === 0 || day === 6;
  });
  const wins = [d.time, d.collection_time, rl && rl.time, rl && rl.collection_time].filter(Boolean);
  const night = wins.some((t) => {
    const h = parseInt(String(t.earliest || '').split(':')[0], 10);
    return !Number.isNaN(h) && (h >= 20 || h < 6);
  });
  const out = [];
  if (night) out.push('night');
  if (weekend) out.push('weekend');
  return out;
}

// Ad hoc routing rule: Parcel Pass is the default carrier for small ad hoc
// loads (boxes, parcels, pallets) moving on a transit van, 7.5t or 18t with
// no lifting kit. Anything needing a HIAB/Moffett, PTS, a rear steer or a
// bigger/special vehicle goes to the normal haulier ring-round instead.
// Returns null for non-adhoc records; {ok, reasons, vehicle} otherwise.
export function parcelPassFor(r) {
  // Parcel Pass is judged on the load, and a DTS is the same shape of job as an
  // ad hoc - both arrive as a one-off with a CSV, neither is a tracked order.
  if (r.kind !== 'adhoc' && r.kind !== 'dts') return null;
  const d = r.details || {};
  const off = (d.offloading || {}).value || '';
  const veh = ((d.vehicle || {}).value || '').trim();
  const vi = vehicleInfo(veh);
  const reasons = [];
  if (off === 'HIAB') reasons.push('needs a HIAB');
  if (off === 'MOFFETT') reasons.push('needs a Moffett');
  if ((d.pts || {}).value === 'yes') reasons.push('needs PTS');
  if ((d.rear_steer || {}).value === 'yes') reasons.push('needs a rear steer');
  // Parcel Pass runs transits, 7.5-tonners and 18-tonners - anything bigger
  // or more specialist is a no (named readably, not as the raw CTMS code)
  const smallVehicle = !veh || /transit|van|sprinter/i.test(veh)
    || vi.weight === '7.5' || vi.weight === '18';
  if (!smallVehicle) reasons.push('needs a ' + (vi.label || veh));
  return { ok: reasons.length === 0, reasons, vehicle: vi.label || veh };
}

export function milesBetween(a, b) {
  if (!a || !b) return null;
  const R = 3958.8, t = Math.PI / 180;
  const dla = (b.la - a.la) * t, dlo = (b.lo - a.lo) * t;
  const h = Math.sin(dla / 2) ** 2 + Math.cos(a.la * t) * Math.cos(b.la * t) * Math.sin(dlo / 2) ** 2;
  return Math.round(2 * R * Math.asin(Math.sqrt(h)) * 10) / 10;
}

// Rank hauliers for a job. Order of approach is DHL's OWN fleet -> tier 1 ->
// tier 2; distance only breaks ties inside a band. `geo` is the postcode->
// {la,lo} cache; hauliers come from the agent-pushed panel.
//
// Distance is measured from WHICHEVER END IS NEARER - collection or delivery.
// A haulier based near the drop is just as workable as one near the pick-up
// (they can run empty to collect, or be coming back that way), so ranking only
// off the collection end hides good local options. `nearEnd` says which one it
// is, so the reason a haulier is near is never a mystery.
//
// DHL NOC (our fleet) is left off - not just ranked lower - where it cannot take
// the job (Delali, 02/10): rails over 18.3m, rear steer, night or weekend work.
// `leftOff` says who was left off and why, so the drawer can say so.
//
// `nearMiss` names firms that meet all but ONE of the job's needs and are nearer
// than anyone who fits, with what they lack. The sheet can simply lack a
// capability: DE O'Reilly had rear steer all along, but a rear steer job on
// their doorstep listed seven firms further away and never said why (01/11).
// On a one-need job only a firm with the same kit in another size counts (`has`)
// - Agrihaul, at 7115211's pick-up, has a rigid HIAB but no artic HIAB on the
// sheet (01/11); a tipper-only firm is never a near miss for a HIAB job.
const SIZE_WORDS = new Set(['artic', 'rigid', 'short', 'remote', 'small', 'wagon', 'drag', 'vans']);
const kitWords = (names) => new Set(names.flatMap((c) => String(c).toLowerCase().split(/[^a-z]+/))
  .filter((w) => w.length > 2 && !SIZE_WORDS.has(w)));

export function recommendFor(r, hauliers, geo) {
  const job = jobOf(r);
  const need = job.need;
  const nw = nightWeekendFor(r);
  const fleetCant = (h) => {
    if (!h.fleet && !h.avoid_nw) return '';
    if (h.avoid_nw && nw.length) return nw.join(' & ') + ' work';
    if (!h.fleet) return '';
    if (job.rearSteer) return 'rear steer';
    if (job.metres !== null && job.metres > 18.3) return 'rails over 18.3m';
    return '';
  };
  const leftOff = [];
  const colls = collectionsOf(r);
  const cgs = colls.map((c) => geo[pcNorm(c.pc || '')]).filter(Boolean);
  const dg = geo[pcNorm(r.postcode || '')];
  // coverage is a hard filter like capability, from either side: no_go is the
  // areas a haulier won't work, only the patch they DO work and nowhere else
  // (areas like 'CB', or districts like 'PE15' where an area is too big to
  // take whole). Each scope says WHICH end it applies to: HHL happily COLLECTS
  // from the north (loads originate at the steelworks and flow south) but only
  // DELIVERS in their own patch, so their scope is 'delivery'; the default is
  // 'both'. A multi-collection job needs the haulier at EVERY pick-up, so one
  // collection outside them rules them out. An unknown postcode rules nobody out.
  const areaOf = (p) => { const m = pcNorm(p).match(/^[A-Z]+/); return m ? m[0] : ''; };
  // a bare district ('PE15') is its own district - outcodeOf would read P + inward
  const districtOf = (p) => { const s = pcNorm(p).replace(/ /g, ''); return /^[A-Z]{1,2}\d[A-Z\d]?$/.test(s) ? s : outcodeOf(p); };
  const endOf = (p) => ({ area: areaOf(p), district: districtOf(p) });
  const cEnds = colls.map((c) => endOf(c.pc || '')).filter((e) => e.area);
  const dEnd = endOf(r.postcode || '');
  const outsideCoverage = (h) => {
    const no = h.no_go || [];
    const noScope = h.no_go_scope || 'both';
    if (no.length) {
      if ((noScope === 'both' || noScope === 'collection') && cEnds.some((e) => no.includes(e.area))) return true;
      if ((noScope === 'both' || noScope === 'delivery') && dEnd.area && no.includes(dEnd.area)) return true;
    }
    const only = h.only || [];
    const onlyScope = h.only_scope || 'both';
    const outside = (e) => !only.includes(e.area) && !only.includes(e.district);
    if (only.length) {
      if ((onlyScope === 'both' || onlyScope === 'collection') && cEnds.some(outside)) return true;
      if ((onlyScope === 'both' || onlyScope === 'delivery') && dEnd.area && outside(dEnd)) return true;
    }
    return false;
  };
  const distOf = (h) => {
    const g = geo[pcNorm(h.pc || '')];
    // nearest of the collection points - the run starts wherever suits them
    const mcs = g ? cgs.map((c) => milesBetween(c, g)).filter((x) => x !== null) : [];
    const mc = mcs.length ? Math.min(...mcs) : null;
    const md = g && dg ? milesBetween(dg, g) : null;
    const both = [['collection', mc], ['delivery', md]].filter((x) => x[1] !== null);
    both.sort((a, b) => a[1] - b[1]);
    return {
      miles: both.length ? both[0][1] : null,
      nearEnd: both.length ? both[0][0] : null,
      milesCollection: mc, milesDelivery: md,
    };
  };
  const oneShort = [];
  const out = (hauliers || []).filter((h) => {
    if (h.parcel) return false;   // Parcel Pass is a booking service, never ranked
    if (outsideCoverage(h)) return false;
    // every need met by one of its capabilities, named exactly as the sheet does
    const caps = new Set((h.caps || []).map((c) => String(c).trim().toLowerCase()));
    const missing = need.filter((n) => !n.any.some((c) => caps.has(c.toLowerCase())));
    if (missing.length) {
      if (missing.length === 1) {
        const want = kitWords(missing[0].any);
        const has = (h.caps || []).filter((c) => [...kitWords([c])].some((w) => want.has(w)));
        if (need.length > 1 || has.length) oneShort.push({ h, missing: missing[0].label, has: has.join(', ') });
      }
      return false;
    }
    const why = fleetCant(h);
    if (why) leftOff.push({ name: h.name, why });
    return !why;
  }).map((h) => Object.assign({}, h, distOf(h)));
  out.forEach((h) => { h.rank = h.fleet ? 0 : (h.tier === 'tier1' ? 1 : 2); });
  // Band order is the order of APPROACH, but a haulier that is much closer than
  // everyone ahead of it is worth surfacing rather than burying - a tier 2 at
  // 18mi against tier 1s at 115mi+ is usually the cheaper run, and you'd want
  // to know before ringing round in band order.
  // "Closer" is measured against the band IMMEDIATELY above (the nearest band
  // that actually has anyone in it) - not against the overall best.
  //
  // Comparing against the overall best is wrong because our own fleet is always
  // approached first regardless of distance: a DHL depot next door to the job
  // would set a bar no external haulier could beat, and a tier 2 sitting 18mi
  // away against tier 1s at 115mi+ would never light up. The real question a
  // tier 2 answers is "am I better than the tier 1s you'd otherwise ring?", so
  // that is what it is compared with. (Once quote history is deep enough,
  // cheapest supersedes distance here.)
  const bandBest = (rank) => {
    const m = out.filter((h) => h.rank === rank && h.miles !== null).map((h) => h.miles);
    return m.length ? Math.min(...m) : null;
  };
  const best = [bandBest(0), bandBest(1), bandBest(2)];
  out.forEach((h) => {
    if (h.miles === null || h.rank === 0) return;   // the fleet leads by policy, never "closer"
    let above = null;
    for (let b = h.rank - 1; b >= 0 && above === null; b -= 1) above = best[b];
    if (above !== null && h.miles < above) h.closerThanAbove = true;
  });
  // a firm we rarely use stays in its band but last in it, however near - AHT
  // Logistics: "although they're a tier one, put them below all the other tier
  // ones" (Delali, 01/11)
  out.sort((a, b) => a.rank - b.rank
    || !!a.rarely - !!b.rarely
    || (a.miles === null) - (b.miles === null)
    || (a.miles == null ? 9e9 : a.miles) - (b.miles == null ? 9e9 : b.miles)   // 0 miles off is nearest, not last
    || a.name.localeCompare(b.name));
  // nearer than everyone who fits (or anyone at all when nobody fits); without
  // distances there's no "near" to speak of, so nothing until they geocode
  const fitMiles = out.filter((h) => h.miles !== null).map((h) => h.miles);
  const bestFit = fitMiles.length ? Math.min(...fitMiles) : (out.length ? -1 : Infinity);
  const nearMiss = oneShort.map(({ h, missing, has }) => Object.assign({
    name: h.name, missing, has, rank: h.fleet ? 0 : (h.tier === 'tier1' ? 1 : 2),
  }, distOf(h)))
    .filter((x) => x.miles !== null && x.miles < bestFit)
    .sort((a, b) => a.miles - b.miles || a.name.localeCompare(b.name))
    .slice(0, 3);
  return { need, list: out, nw, leftOff, nearMiss, notes: job.notes, checks: job.checks };
}

// The map's order list: soonest delivery first (so the urgent ones lead), then
// orders with no date, then those already past their delivery date - most
// recent first - which still sit on the map until someone presses Booked.
// Delali (30/10): shown to his manager, "it looks pretty embarrassing because
// things weren't in order".
export function byDeliveryDate(records) {
  const key = (r) => {
    const n = wlDays(r.delivery_date || r.date);
    if (n === null) return [1, 0];
    return n >= 0 ? [0, n] : [2, -n];
  };
  return [...records].sort((a, b) => {
    const ka = key(a), kb = key(b);
    return ka[0] - kb[0] || ka[1] - kb[1] || ordLabel(a).localeCompare(ordLabel(b));
  });
}

export const RANK_TAG = ['fleet', 't1', 't2'];
export const RANK_LABEL = ['OUR FLEET', 'TIER 1', 'TIER 2'];

// ---- drive time / ETA formatting ----
export function fmtDur(seconds) {
  if (seconds == null) return null;
  const m = Math.round(seconds / 60);
  if (m < 60) return `${m}m`;
  const h = Math.floor(m / 60);
  return `${h}h ${String(m % 60).padStart(2, '0')}m`;
}

export function metersToMiles(m) {
  return m == null ? null : Math.round((m / 1609.344) * 10) / 10;
}

// Clock time `seconds` from now, e.g. an arrival if you left this minute.
export function clockIn(seconds, from = new Date()) {
  if (seconds == null) return null;
  const t = new Date(from.getTime() + seconds * 1000);
  const same = t.toDateString() === from.toDateString();
  const hhmm = `${String(t.getHours()).padStart(2, '0')}:${String(t.getMinutes()).padStart(2, '0')}`;
  return same ? hhmm : `${hhmm} +${Math.round((t - from) / 86400000) || 1}d`;
}

// The whole job as a haulier actually drives it: their base -> the collection
// (repositioning, running empty) -> the delivery. `repo` and `leg` are
// routeBetween results. Returns nulls rather than guessing when a leg is
// missing, so the UI can say "—" instead of inventing a time.
export function journeyFor(repo, leg) {
  const s = (x) => (x && x.seconds != null ? x.seconds : null);
  const m = (x) => (x && x.meters != null ? x.meters : null);
  const repoS = s(repo), legS = s(leg);
  return {
    repoSeconds: repoS, repoMiles: metersToMiles(m(repo)),
    legSeconds: legS, legMiles: metersToMiles(m(leg)),
    totalSeconds: repoS != null && legS != null ? repoS + legS : null,
    totalMiles: m(repo) != null && m(leg) != null ? metersToMiles(m(repo) + m(leg)) : null,
    estimated: !!((repo && repo.road === false) || (leg && leg.road === false)),
  };
}


// A count told by CTMS's own weight (his 27/11: an ask to NOC said 6 rails on a delivery CTMS holds 4 for - the 6 was
// the extract's, CTMS's lines weighed 2 + 2). Rails weigh their profile's kg a metre times their length; bagged ballast a
// tonne a bag. Mirrors ask_quantities.py. kg a metre by profile, as the rail codes name them:
const RAIL_KG_M = { '56E1': 56.0, '60E2': 60.03, '113A': 56.4, CEN56: 56.0, CEN60: 60.0, UIC60: 60.0 };

function railUnits(r) {
  const out = [];
  for (const raw of (r && r.product_codes) || []) {
    const code = String(raw || '').toUpperCase();
    if (!/\bRAIL\b/.test(code) || /S&C|SWITCH|CROSSING/.test(code)) continue;
    const prof = Object.keys(RAIL_KG_M).find((p) => new RegExp('\\b' + p + '\\b').test(code));
    const len = code.match(/(\d+(?:\.\d+)?)\s*M\b/);
    if (!prof || !len) return null;                     // a rail whose weight can't be worked out: no count from it
    out.push(RAIL_KG_M[prof] * parseFloat(len[1]));
  }
  return out;
}

// {count, what, said} - what CTMS's weight says this job holds, when it can tell and it isn't what the extract says;
// null when they agree, or CTMS hasn't been looked at, or the weight can't tell (sleepers, mixed loads).
export function ctmsCount(r) {
  const kg = Number(r && r.ctms_weight);
  const m = String((r && r.materials) || '').match(/^(\d+)x (rails|ballast)$/);
  if (!kg || !m) return null;
  const said = Number(m[1]);
  if (m[2] === 'ballast') {
    if (r.loose_ballast || /\bloose\b|100500\/001/i.test(`${r.materials} ${(r.product_codes || []).join(' ')}`)) return null;
    const count = Math.round(kg / 1000);
    return count !== said ? { count, what: 'ballast', said: `CTMS weighs it ${kgText(kg)}: ${count} bags of ballast, `
      + `not the ${said} the extract says - check the count in CTMS before you ask` } : null;
  }
  const units = railUnits(r);
  if (!units || !units.length) return null;
  const lo = Math.min(...units), hi = Math.max(...units);
  if (lo === hi) {
    const count = Math.round(kg / lo);
    return count !== said ? { count, what: 'rails', said: `CTMS weighs them ${kgText(kg)}: ${count} rails, not the ${said} `
      + 'the extract says - check the count in CTMS before you ask' } : null;
  }
  // rails of more than one length: how many of each can't be told, only whether the weight fits the extract's count
  return kg < said * lo * 0.95 || kg > said * hi * 1.05 ? { count: null, what: 'rails', said: `CTMS weighs them `
    + `${kgText(kg)}, which isn't ${said} rails (they'd weigh ${kgText(said * lo)} to ${kgText(said * hi)}) - check the `
    + 'count in CTMS before you ask' } : null;
}

// The Materials an ask states: CTMS's count when its weight tells it and the extract's differs, else the extract's.
export function askMaterials(r) {
  const c = ctmsCount(r);
  return c && c.count !== null ? `${c.count}x ${c.what}` : String((r && r.materials) || '');
}

// What a haulier needs to know about the RAILS on a job (his ask 24/11, after Gundel had to ask "What rails are they
// please ... if it is NOT zinoco it can be load & go"): profile, grade, length, drilling and Zinoco or not, read off
// the order's own CTMS product code ("RAIL SHORT, 56E1, 260 GRADE, 18.288M, UNDRILLED"). Zinoco is always IN the code
// when it applies ("56E1, ZINOCO COATED, 18.288M" / "56E1, HP, ZINOCO, ..."), so a rail code without it is standard
// rail. One line per distinct rail code; [] for a job with no rail on it (S&C is not rail here).
export function railDetails(r) {
  const out = [];
  for (const raw of (r && r.product_codes) || []) {
    const code = String(raw || '').toUpperCase();
    if (!/\bRAIL\b/.test(code) || /S&C|SWITCH|CROSSING/.test(code)) continue;
    const parts = code.split(',').map((p) => p.trim()).filter(Boolean)
      .filter((p) => !/^RAIL(\s+RAIL)?(\s+SHORT|\s+LONG)?$/.test(p));
    const bits = [];
    for (const p of parts) {
      if (/ZINOCO/.test(p)) continue;
      const len = p.match(/^(\d+(?:\.\d+)?)\s*M$/);
      if (len) { bits.push(`${len[1]}m`); continue; }
      const grade = p.match(/^(\d{3})\s*GRADE$/);
      if (grade) { bits.push(`${grade[1]} grade`); continue; }
      bits.push(/^\d+E\d$/.test(p) ? p : p.toLowerCase());
    }
    bits.push(/ZINOCO/.test(code) ? 'ZINOCO coated' : 'not Zinoco');
    const line = bits.join(', ');
    if (!out.includes(line)) out.push(line);
  }
  return out;
}
