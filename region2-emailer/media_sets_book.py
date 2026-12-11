"""
Book media sets: the whole week in one press (his 11/12: "code it onto the dashboard. So it's just a script you follow
instead of thinking every single time").

The steps, always the same:

  1. the quote    Parcel Pass's newest "Media sets week N" reply: a price per collection postcode, each price per RUN
                  (his "Go ahead" 11/12 to "£350 for each Hamilton run")
  2. the orders   Planning's order well with Order Filters > Weight = 50 (his way, 11/12 - not line by line in Order
                  Summary): every UNSCHEDULED line whose ref starts MS<week>/. A booked line leaves the well, so a second
                  press books only what is left
  3. the plan     each order matched to its price by its collection postcode; the services its times owe (NIGHT,
                  SAT, SUN - ctms_todo.services_owed, the same rule as the CTMS to-do); anything off - no price, more runs
                  than were quoted - is left out and said
  4. the booking  services put on first (his 11/12 "Remember to put the services in there as well"), then Book
                  (book_run.book: PASS_DH, NR_TRANSIT, the quote as the trip's total, accepted, the cost read back and
                  checked, the DigiHaul row). It stops at the first one that doesn't come out right
  5. the emails   ONE reply to Parcel Pass on their quote's thread with every ref and manifest, and ONE forward of the
                  week's Courier Request to whoever raised it, "These media sets have been booked in" (his 16/10 way) -
                  never DHL Road, never 16 of each. Each address checked before it goes

    python media_sets_book.py plan  [--run N]     steps 1-3: reads only, the table for the dashboard
    python media_sets_book.py book  [--run N]     all five
    python media_sets_book.py quote               step 1 only (Outlook)

Prints what it does and, last, one line of JSON: {"ok", "said", "rows", "trips", ...}.
"""
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(HERE, "work_pc"))

CARRIER = "PASS_DH"
HAULIER = "Parcel Pass"
TRAILER = "NR_TRANSIT"
STRATEGY = "Strategy 7 - Transit/Courier"
REGION = "R2"
WEIGHT = "50"                      # media_sets.WEIGHT_KG: every media set is one item at 50 kg
PASS_DOMAIN = "passlogistics"
WELL_DAYS = 14                     # the well's To moved this far ahead to show next week's runs
SERVICE_CODE = {"NIGHT": "NIGHT", "SATURDAY": "SAT", "SUNDAY": "SUN"}   # what is typed in the Services grid

PC_RE = re.compile(r"\b([A-Z]{1,2}\d[A-Z\d]?)\s*(\d[A-Z]{2})\b")
PRICE_RE = re.compile(r"£\s*([\d,]+(?:\.\d{1,2})?)")
RUNS_RE = re.compile(r"\(\s*x\s*(\d+)\s*\)", re.I)


# ---------- pure: the quote, the plan ----------
def norm_pc(text):
    """'ml3 7bl' / 'ML37BL' -> 'ML3 7BL'; '' when it isn't a postcode."""
    m = PC_RE.search(str(text or "").upper().replace(" ", " "))
    return f"{m.group(1)} {m.group(2)}" if m else ""


def parse_quote(body):
    """Parcel Pass's reply, their own lines only (above the quoted chain): {postcode: {"price", "runs", "name"}}.
    A line is a postcode, a name, an optional (xN) and a £ price."""
    top = re.split(r"\n\s*(?:From:|-----Original|________________)", str(body or ""), maxsplit=1)[0]
    out = {}
    for line in top.splitlines():
        pc, price = norm_pc(line), PRICE_RE.search(line)
        if not pc or not price:
            continue
        runs = RUNS_RE.search(line)
        name = PRICE_RE.sub("", RUNS_RE.sub("", line))
        name = re.sub(re.escape(pc.split()[0]) + r"\s*" + re.escape(pc.split()[1]), "", name, count=1, flags=re.I)
        name = re.sub(r"\s+", " ", name).strip(" -:\t\u00a3\ufffd")
        out[pc] = {"price": float(price.group(1).replace(",", "")), "runs": int(runs.group(1)) if runs else 1,
                   "name": name}
    return out


def week_of(subject):
    """'Re: Media sets week 37 - can you cover?' -> 37; None without one."""
    m = re.search(r"week\s*(\d{1,2})", str(subject or ""), re.I)
    return int(m.group(1)) if m else None


def well_time(text):
    """'13/12/26 19:00' -> datetime; None when it isn't one."""
    for fmt in ("%d/%m/%y %H:%M", "%d/%m/%Y %H:%M"):
        try:
            return datetime.strptime(str(text or "").strip(), fmt)
        except ValueError:
            continue
    return None


def services_for(collect, deliver):
    """The CTMS service codes a run's times owe, by the CTMS to-do's own rule (ctms_todo.services_owed): the run from
    its collection to its delivery, and the delivery itself."""
    import ctms_todo
    legs = [("run", collect, deliver), ("deliver", deliver, None)] if collect else [("deliver", deliver, None)]
    return [SERVICE_CODE[s] for s in ctms_todo.services_owed([lg for lg in legs if lg[1] is not None])]


def has_service(have, code):
    """A CTMS Service Id covers a code typed for it: 'SUN/BANK HOL' is SUN, 'NIGHT' is NIGHT."""
    return any(str(h or "").upper().startswith(code) for h in have or [])


def plan(rows, quote, week):
    """Each media set in the well for that week, matched to its price: [{ref, from_post, from_loc, price, date,
    collect, deliver, services, problem}], earliest first. problem is "" for one that will be booked."""
    mine = [r for r in rows if str(r.get("cust_ref") or "").upper().startswith(f"MS{week}/")]
    mine.sort(key=lambda r: (well_time(r.get("deliver")) or datetime.max, r.get("cust_ref")))
    counts, out, seen = {}, [], set()
    for r in mine:
        ref = str(r.get("cust_ref") or "").strip()
        pc = norm_pc(r.get("from_post"))
        q = quote.get(pc)
        collect, deliver = well_time(r.get("collect")), well_time(r.get("deliver"))
        row = {"ref": ref, "from_post": pc or str(r.get("from_post") or ""), "from_loc": str(r.get("from_loc") or ""),
               "to_post": norm_pc(r.get("to_post")), "collect": r.get("collect") or "", "deliver": r.get("deliver") or "",
               "date": deliver.strftime("%d/%m/%Y") if deliver else "", "price": q["price"] if q else None,
               "services": services_for(collect, deliver) if deliver else [], "problem": ""}
        if ref in seen:
            row["problem"] = "in the well twice"
        elif q is None:
            row["problem"] = f"Parcel Pass gave no price for {row['from_post']}"
        elif not deliver:
            row["problem"] = "its delivery time couldn't be read off the well"
        else:
            counts[pc] = counts.get(pc, 0) + 1
            if counts[pc] > q["runs"]:
                row["problem"] = f"more runs from {pc} than the {q['runs']} Parcel Pass priced"
        seen.add(ref)
        out.append(row)
    return out


def job_for(row, week):
    """The book_run job for one media set: the quote as the trip's TOTAL, the region and strategy known (no card read),
    and the emails left to the one pair this run sends at the end."""
    rec = {"id": row["ref"], "orders": [row["ref"]], "kind": "media_set", "postcode": row["to_post"],
           "site": "EMCC Reception / Security", "collection_site": row["from_loc"], "collection_pc": row["from_post"],
           "week": week}
    return {"record": row["ref"], "record_copy": rec, "orders": [row["ref"]], "date": row["date"], "carrier": CARRIER,
            "haulier": HAULIER, "trailer": TRAILER, "vehicles": 1, "region": REGION, "strategy": STRATEGY,
            "haulage": row["price"], "emails": "none", "services": list(row["services"])}


def pass_text(booked, greet=""):
    """Parcel Pass told every run that is theirs, on their quote's thread: ref, manifest, collection, delivery. Never an
    ETA ask (his 03/11), never a price."""
    lines = [f"Hi {greet or 'there'},", "", "Thanks for covering these, sending them over now. Here are the manifest "
             "numbers:", ""]
    for b in booked:
        lines.append(f"{b['ref']} - {b['manifest']} - collect {b['from_loc']} {b['from_post']} {b['collect']}, "
                     f"deliver EMCC Derby {b['to_post']} {b['deliver']}")
    return "\n".join(lines) + "\n"


def site_text(booked):
    lines = ["Hi,", "", "These media sets have been booked in with Parcel Pass:", ""]
    for b in booked:
        lines.append(f"{b['ref']} - {b['manifest']} - collect {b['from_loc']} {b['collect']}")
    return "\n".join(lines) + "\n"


def pass_ok(addresses):
    """Parcel Pass's reply goes to Parcel Pass alone."""
    return bool(addresses) and all(PASS_DOMAIN in a.lower() for a in addresses)


def site_ok(addresses, ours=""):
    """The requester's forward: someone at Network Rail, never us, DHL Road or a no-reply box."""
    return bool(addresses) and all("@networkrail.co.uk" in a.lower() and "dhlroad" not in a.lower()
                                   and a.lower() != ours.lower() and not re.search(r"no-?reply", a, re.I)
                                   for a in addresses)


# ---------- Outlook: the quote and the request (on the PC that runs the engine) ----------
def _boxes(ns):
    import build_drafts as bd
    import file_chain
    root = bd.dhl_store(ns)
    out = [bd.sub(root, "Inbox"), file_chain.folder(root, file_chain.DEST)]
    inbox = bd.sub(root, "Inbox")
    try:
        out.append(inbox.Folders.Item("Media Sets"))
    except Exception:
        pass
    return [b for b in out if b is not None]


def _when(it):
    try:
        return datetime(*it.ReceivedTime.timetuple()[:6])
    except Exception:
        return datetime.min


def find_quote(ns=None, days=14):
    """Parcel Pass's newest 'Media sets week N' reply: (item, week, quote) - (None, None, {}) when there isn't one."""
    import build_drafts as bd
    ns = ns or bd.get_ns()
    since = datetime.now() - timedelta(days=days)
    best = None
    for box in _boxes(ns):
        for it in box.Items.Restrict('@SQL=("urn:schemas:httpmail:subject" LIKE \'%Media sets week%\')'):
            if PASS_DOMAIN not in str(getattr(it, "SenderEmailAddress", "") or "").lower() or _when(it) < since:
                continue
            if parse_quote(getattr(it, "Body", "")) and (best is None or _when(it) > _when(best)):
                best = it
    if best is None:
        return None, None, {}
    return best, week_of(best.Subject), parse_quote(best.Body)


def find_request(week, ns=None, days=21):
    """The week's Courier Request with its sheet: the newest mail whose subject has 'Week <week>' and 'Courier'."""
    import build_drafts as bd
    ns = ns or bd.get_ns()
    since = datetime.now() - timedelta(days=days)
    best = None
    for box in _boxes(ns):
        for it in box.Items.Restrict('@SQL=("urn:schemas:httpmail:subject" LIKE \'%Courier Request%\')'):
            if not re.search(rf"\bweek\s*{week}\b", str(it.Subject or ""), re.I) or _when(it) < since:
                continue
            if best is None or _when(it) > _when(best):
                best = it
    return best


# ---------- CTMS: the well on Weight = 50 ----------
def _well_dates(C, s):
    pl = s.frame("Planning")
    if pl is None:
        raise C.Fail("Planning isn't open")
    got = {}
    for nm in ("Sched From", "To"):
        c = s.find(role="combo box", name=nm, within=pl)
        if len(c) != 1:
            raise C.Fail(f"Planning shows {len(c)} '{nm}' boxes")
        got[nm] = (str(c[0].get("v") or "").strip(), c[0])
    return got


def _move_date(C, name, want):
    """The well's Sched From or To moved to want (yymmdd) by its own list, a day a row, Enter, read back."""
    for attempt in range(3):
        s = C.read()
        have, box = _well_dates(C, s)[name]
        if have == want:
            return s
        days = (datetime.strptime(want, "%y%m%d") - datetime.strptime(have, "%y%m%d")).days
        x, y, w, h = box["at"]
        C.act([{"action": "click", "screen": [x + w - 8, y + h // 2], "after": 0.8}], f"open {name}")
        s = C.read()
        if C.list_selected(s) != have:
            C.act([C.key("escape", after=0.4)], f"{name}: list not as read")
            if attempt == 2:
                raise C.Fail(f"{name}'s list didn't open on {have}")
            continue
        C.act([C.key("down" if days > 0 else "up", after=0.03)] * abs(days)
              + [C.key("enter", after=0.5), {"action": "settle", "quiet": 0.8, "timeout": 25}], f"{name} to {want}")
    have = _well_dates(C, C.read())[name][0]
    if have != want:
        raise C.Fail(f"{name} reads {have}, not {want}")
    return C.read()


def _filters(C, weight):
    """Order Filters up, Weight typed (= is its default), Refresh, the panel closed. Weight '' clears it."""
    import ctms_filters as F
    import ctms_lines as L
    s = C.read()
    if F.boxes(s.els, F.PANEL) is None:
        btn = next(iter(s.find(role="push button", name="Order Filters", within=s.frame("Planning"))), None)
        if btn is None:
            raise C.Fail("no Order Filters button on Planning")
        C.act([C.click(btn, after=0.8), {"action": "settle", "quiet": 0.3, "timeout": 8}], "open Order Filters")
        s = C.read()
    box = (F.boxes(s.els, F.PANEL) or {}).get("Weight")
    if box is None:
        raise C.Fail("Order Filters has no Weight box")
    eq = [e for e in s.children(s.frame(F.PANEL)) if e.get("r") == "radio button" and e.get("nm") == "="]
    if eq and "checked" not in (eq[0].get("st") or []):
        C.act([C.click(eq[0], after=0.3)], "Weight =")
    typing = C.fill(box, weight) if weight else [C.click(box, after=0.3), C.key("home", after=0.05),
                                                  C.key("shift+end", after=0.05), C.key("delete", after=0.2)]
    C.act(typing + [C.key("tab", after=0.3)], f"Weight {weight or 'cleared'}")
    s = C.read()
    got = F.value((F.boxes(s.els, F.PANEL) or {}).get("Weight") or {})
    if str(got).strip() != weight:
        raise C.Fail(f"Order Filters' Weight reads {got!r}, not {weight!r}")
    btn = L.button(s.els, F.PANEL, "Refresh")
    C.act([C.click(btn, after=1.0), {"action": "settle", "quiet": 0.8, "timeout": 25}], "Order Filters Refresh")
    s = C.read()
    head, _ = F._frame(s.els, F.PANEL)
    if head is not None and F.placed(head):
        x, y, w, _h = head["at"]
        C.act([{"action": "click", "screen": [x + w - 13, y + 11], "after": 0.5}], "close Order Filters")


def well_media(days=WELL_DAYS):
    """Every row the well shows on Weight = 50 from today to `days` ahead. The well's To is left there (Book moves it
    itself for each booking); the Weight filter is left on for the run and cleared by clear_weight()."""
    import ctms_remote as R
    import ctms_routes as C
    _filters(C, WEIGHT)
    _move_date(C, "To", (datetime.now() + timedelta(days=days)).strftime("%y%m%d"))
    R.WELL_PAGES = 20
    rows, _ = R.well_rows(every=True)
    return rows


def clear_weight():
    import ctms_routes as C
    try:
        _filters(C, "")
        return ""
    except Exception as e:
        return f"PUT BACK BY HAND: Order Filters' Weight is still 50 ({e})"


def add_services(ref, codes):
    """The services its times owe put on the order before it's booked (order-services, his routes): (ok, words)."""
    import subprocess
    if not codes:
        return True, "no services owed"
    args = [sys.executable, os.path.join(HERE, "ctms_routes.py"), "order-services", ref]
    for c in codes:
        args += ["--add", c]
    p = subprocess.run(args + ["--commit"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=400, cwd=HERE)
    line = next((ln for ln in reversed(str(p.stdout or "").splitlines()) if ln.startswith("ROUTE_RESULT ")), "")
    try:
        d = json.loads(line[len("ROUTE_RESULT "):]) if line else {}
    except ValueError:
        d = {}
    have = d.get("services") or []
    if d.get("ok") and all(has_service(have, c) for c in codes):
        return True, "services " + ", ".join(have)
    return False, str(d.get("said") or "the services route didn't answer")[:200]


# ---------- the emails ----------
def _addresses(m):
    import book_run
    return [a for _, a in book_run._addresses(m)]


def send_pass(src, booked, send=True):
    """ONE reply on Parcel Pass's quote thread naming every manifest: (ok, words)."""
    import book_run
    import send_guard
    m = src.Reply()
    body = pass_text(booked, book_run.pass_greeting(getattr(src, "SenderName", "")))
    html = body.replace("\n", "<br>")
    new, n = re.subn(r"(<body[^>]*>)", lambda mm: mm.group(1) + f'<div style="{book_run.FONT}">{html}</div>',
                     m.HTMLBody, count=1, flags=re.I)
    if n != 1:
        return False, "couldn't find where the reply's text starts"
    m.HTMLBody = new
    got = _addresses(m)
    top = re.split(r"\n\s*(?:From:|________________)", str(m.Body or ""))[0]
    bad = ([] if pass_ok(got) else [f"it isn't going to Parcel Pass alone ({', '.join(got)})"]) + \
          [f"{b['manifest']} missing" for b in booked if b["manifest"] not in top] + \
          (["it asks for an ETA"] if re.search(r"\bETA\b", top) else [])
    if bad or not send:
        m.Close(1)
        return False, "; ".join(bad) or f"not sent (dry): to {', '.join(got)}"
    m.Display(False)
    ok, why = send_guard.send(m, "Parcel Pass media sets email")
    return (True, "emailed " + ", ".join(got)) if ok else (False, why)


def send_site(src, booked, send=True):
    """ONE forward of the week's Courier Request (its sheet rides along) to whoever raised it: (ok, words)."""
    import build_drafts as bd
    import book_run
    import send_guard
    ours = bd.DHL_SMTP.lower()
    to, who = book_run.requester(src, ours)
    if not site_ok([to], ours):
        return False, f"no Network Rail requester to send it to ({to or 'nobody found'})"
    m = src.Forward()
    m.To = to
    html = site_text(booked).replace("\n", "<br>")
    new, n = re.subn(r"(<body[^>]*>)", lambda mm: mm.group(1) + f'<div style="{book_run.FONT}">{html}</div>',
                     m.HTMLBody, count=1, flags=re.I)
    if n != 1:
        return False, "couldn't find where the forward's text starts"
    m.HTMLBody = new
    got = _addresses(m)
    top = re.split(r"\n\s*(?:From:|________________)", str(m.Body or ""))[0]
    bad = ([] if site_ok(got, ours) else [f"it isn't going to the requester alone ({', '.join(got)})"]) + \
          [f"{b['manifest']} missing" for b in booked if b["manifest"] not in top] + \
          (["a price crept in"] if "£" in top else [])
    if bad or not send:
        m.Close(1)
        return False, "; ".join(bad) or f"not sent (dry): to {', '.join(got)}"
    m.Display(False)
    ok, why = send_guard.send(m, "media sets booked email")
    return (True, f"forwarded to {who or to} ({to})") if ok else (False, why)


# ---------- the run ----------
SERVICES_FROM = 4                  # the bridge version whose Book puts a line's services on (11/12)


def _bridge_version(R):
    try:
        code, st = R.http("GET", "/api/ctms/status")
        v = str(((st or {}).get("state") or {}).get("version") or "").strip()
        return int(v) if code == 200 and v.isdigit() else 0
    except Exception:
        return 0


def _client():
    import book_run
    return book_run._client()


def _post(R, path, data):
    if R is None or data.get("run") in (None, ""):
        return
    try:
        R.http("POST", path, data)
    except Exception:
        pass


def run(mode="plan", run_id=None, R=None):
    t0 = time.time()
    out = {"ok": False, "said": "", "rows": [], "trips": [], "mode": mode}
    src, week, quote = find_quote()
    if not quote:
        out["said"] = "No price list from Parcel Pass ('Media sets week N') in the last fortnight. Nothing was booked."
        return out
    out.update(week=week, quote={k: v["price"] for k, v in quote.items()})
    R = R or _client()
    said = []
    try:
        rows = plan(well_media(), quote, week)
    except Exception as e:
        out["said"] = f"The well couldn't be read on Weight = 50: {e}. Nothing was booked."
        said.append(clear_weight())
        return out
    out["rows"] = rows
    _post(R, "/api/ctms/media_sets/plan", {"run": run_id, "week": week, "rows": rows})
    good = [r for r in rows if not r["problem"]]
    if not rows:
        out.update(ok=True, said=f"No week {week} media sets left in the well: nothing to book.")
        said.append(clear_weight())
        return out
    if mode != "book":
        out.update(ok=True, said=f"Week {week}: {len(good)} of {len(rows)} ready to book"
                                 + "".join(f"; {r['ref']}: {r['problem']}" for r in rows if r["problem"]) + ".")
        out["said"] += " " + " ".join(x for x in [clear_weight()] if x)
        return out
    import book_run
    # the services go on inside Book, on the card it opens anyway (bridge 4, 11/12: about 50 s a run saved); an older
    # bridge would drop them, so it gets them the slow way first
    in_book = book_run.bridge_takes_loads(R) and _bridge_version(R) >= SERVICES_FROM
    booked = []
    for i, r in enumerate(rows):
        if r["problem"]:
            _post(R, "/api/ctms/book/progress", {"run": run_id, "i": i, "state": "skipped", "said": r["problem"]})
            continue
        _post(R, "/api/ctms/book/progress", {"run": run_id, "i": i, "state": "running"})
        ok, how = (True, "") if in_book else add_services(r["ref"], r["services"])
        if not ok:
            _post(R, "/api/ctms/book/progress", {"run": run_id, "i": i, "state": "not booked",
                                                 "said": f"services didn't go on: {how}"})
            said.append(f"Stopped at {r['ref']}: its services didn't go on ({how}). Nothing booked for it.")
            break
        job = job_for(r, week)
        if not in_book:
            job.pop("services", None)
        res = book_run.book(job, R=R)
        acc = [t for t in res.get("trips") or [] if t.get("status") == "ACCEPTED"]
        total = acc[0].get("total") if acc else None
        right = bool(acc) and total not in (None, "") and abs(float(total) - float(r["price"])) < 0.005
        _post(R, "/api/ctms/book/progress", {"run": run_id, "i": i, "state": "booked" if right else "not booked",
                                             "said": res.get("said"), "manifests": [t["manifest"] for t in acc]})
        if acc:
            booked.append(dict(r, manifest=acc[0]["manifest"], total=total))
            out["trips"].append({"manifest": acc[0]["manifest"], "status": "ACCEPTED", "cost": total})
        if not right:
            said.append(f"Stopped at {r['ref']}: " + (f"{acc[0]['manifest']} costs {total}, not the quoted "
                                                      f"{r['price']:.2f} - put it right before anything else"
                                                      if acc else str(res.get("said") or "not booked")[:300]))
            break
    w = clear_weight()
    if w:
        said.append(w)
    if booked:
        for name, fn, s in (("Parcel Pass", send_pass, src), ("Requester", send_site, find_request(week))):
            if s is None:
                said.append(f"{name} email NOT sent: the mail it replies to wasn't found.")
                continue
            try:
                ok, how = fn(s, booked)
            except Exception as e:
                ok, how = False, str(e)[:160]
            said.append(f"{name}: {how}." if ok else f"{name} email NOT sent ({how}).")
    left = [r["ref"] for r in good if r["ref"] not in {b["ref"] for b in booked}]
    out.update(ok=bool(booked) and not left, booked=booked, seconds=round(time.time() - t0, 1),
               said=f"Week {week}: {len(booked)} of {len(good)} booked"
                    + (f" ({', '.join(b['manifest'] for b in booked)})" if booked else "")
                    + (f"; not booked: {', '.join(left)}" if left else "") + ". " + " ".join(said)
                    + "".join(f" {r['ref']}: {r['problem']}." for r in rows if r["problem"]))
    return out


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not argv or argv[0] not in ("plan", "book", "quote"):
        print(__doc__)
        return 2
    if argv[0] == "quote":
        src, week, quote = find_quote()
        res = {"ok": bool(quote), "week": week, "quote": {k: v for k, v in quote.items()},
               "said": f"week {week}: {len(quote)} postcode(s)" if quote else "no quote found"}
    else:
        rid = None
        if "--run" in argv:
            try:
                rid = int(argv[argv.index("--run") + 1])
            except (IndexError, ValueError):
                rid = None
        try:
            res = run(argv[0], rid)
        except Exception as e:
            res = {"ok": False, "said": f"The media sets run failed before it finished: {e}. Look at CTMS.",
                   "rows": [], "trips": []}
    print(res["said"])
    print(json.dumps(res, default=str))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
