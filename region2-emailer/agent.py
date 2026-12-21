"""
Home agent for the Region 2 emailer.

Runs on your always-on home PC. Polls the control plane for commands, runs the
engine locally, and posts the result back. Only ever makes OUTBOUND requests to
the control plane - nothing connects in to this PC.

    python agent.py                 # points at the local control plane
    python agent.py https://your-hosted-url   # points at the deployed one
"""
import sys, time, json, subprocess, os, threading, socket, re
import urllib.request
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8787"
KEY = sys.argv[2] if len(sys.argv) > 2 else os.environ.get("R2_AGENT_KEY", "")
# Two agents run side by side (local CP + cloud CP) on the SAME PC/Outlook.
# Timed jobs that SEND or WRITE must run on only one of them - the local one -
# or everything fires twice (Darren got the same wait-list email twice, Paul
# got every chaser twice). Command handling and data pushes stay on both.
IS_LOCAL = BASE.startswith("http://127.0.0.1")
POLL_SECONDS = 2
HEARTBEAT_SECONDS = 5

sys.path.insert(0, HERE)   # local modules importable no matter the cwd
from modules import site_matching, profiles, handover   # pure-python, no COM
import toolkit_switch      # the dashboard's Toolkit switch: off = nothing here starts on Outlook (pure python)
STARTED = time.time()       # an update asked for the agents to start again after this: home_update.restart_due
CONFIG_DIR = os.path.join(HERE, "config")
HANDOVER_PATH = os.path.join(HERE, "_handover.json")


def pinned_count(out):
    """How many order_pin.py says it pinned. Its last line grew a "tracked=" (PIN_RESULT pinned=1 tracked=0) and the
    old int(line.split("=")[1]) choked on "1 tracked", so every pin was reported NOT pinned (found 04/12)."""
    for line in reversed(str(out or "").splitlines()):
        m = re.match(r"\s*PIN_RESULT pinned=(\d+)", line)
        if m:
            return int(m.group(1))
    return 0


def site_store():
    """Fresh store each call so we never race the upload subprocess's writes."""
    return site_matching.SiteStore(os.path.join(HERE, "_sites.json"))


def team_config():
    try:
        return profiles.load_team(os.path.join(CONFIG_DIR, "team.json"))
    except Exception:
        return {"members": [], "me": ""}


_OPENER = {}


def _opener():
    """How this PC reaches the dashboard, worked out once. The work PC sits behind DHL's PAC-configured proxy, which
    urllib can't read on its own (the bridge met it first - ctms_bridge.Desk): its proxy comes out of the PAC as
    work_pc/pip_here does it. The local control plane is never proxied; a PC with no proxy (the home PC) is as before.
    The machine's own certificate stores are trusted, so TLS inspection needs nothing extra."""
    if BASE in _OPENER:
        return _OPENER[BASE]
    import ssl
    from urllib.parse import urlsplit
    host = (urlsplit(BASE).hostname or "").lower()
    proxy = None
    if host not in ("127.0.0.1", "localhost"):
        try:
            sys.path.insert(0, os.path.join(HERE, "work_pc"))
            import pip_here
            proxy = pip_here.proxy_from_pac()
        except Exception:
            proxy = None
    handler = (urllib.request.ProxyHandler({}) if host in ("127.0.0.1", "localhost") else
               urllib.request.ProxyHandler({"http": f"http://{proxy}", "https": f"http://{proxy}"}) if proxy else
               urllib.request.ProxyHandler())
    _OPENER[BASE] = urllib.request.build_opener(handler,
                                                urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    return _OPENER[BASE]


def _req(path, data=None, timeout=15):
    url = BASE + path
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body,
                                 headers={"Content-Type": "application/json", "X-Auth": KEY},
                                 method="POST" if data is not None else "GET")
    with _opener().open(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def heartbeat():
    """Keep the cloud's 'home PC online' fresh even while the main loop is
    blocked running a long command (a deep search can take minutes). Any
    agent-authenticated request refreshes the server's last-seen clock, so a
    steady background ping means the pill never flickers offline while we're
    alive - it only goes offline if this whole process actually stops."""
    tag = "cloud" if BASE.lower().startswith("https") else "local"
    hbfile = os.path.join(HERE, f"_heartbeat_{tag}.txt")
    while True:
        try:
            _req("/api/heartbeat", timeout=8)
            try:
                with open(hbfile, "w") as f:
                    f.write(f"{time.strftime('%H:%M:%S')} ok {BASE}\n")
            except Exception:
                pass
        except Exception as e:
            try:
                with open(hbfile, "w") as f:
                    f.write(f"{time.strftime('%H:%M:%S')} FAIL {type(e).__name__}: {e}\n")
            except Exception:
                pass
        time.sleep(HEARTBEAT_SECONDS)


def push_tracker():
    try:
        with open(os.path.join(HERE, "tracker.json"), encoding="utf-8") as f:
            data = json.load(f)
        try:   # each order's site number, for the map's Call button - the push goes ahead without it
            import site_contacts
            site_contacts.enrich(data)
        except Exception:
            pass
        try:   # who is due escalating: no reply with 4 working days left to the delivery (his rule 02/11) - worked out fresh
            from datetime import datetime
            from modules import chase_rules
            from services import BANK_HOLIDAYS
            hol = {datetime.strptime(h, "%Y-%m-%d").date() for h in BANK_HOLIDAYS}
            now = datetime.now()
            for r in data.get("records") or []:
                r["escalate_due"] = chase_rules.escalate_due(r, now, hol)
        except Exception:
            pass
        _req("/api/tracker", data)
    except Exception:
        pass


def push_waitlist():
    try:
        with open(os.path.join(HERE, "waitlist.json"), encoding="utf-8") as f:
            _req("/api/waitlist", json.load(f))
    except Exception:
        pass


def outbox_dir():
    return os.path.join(os.path.expanduser("~"), "Documents", "DHL", "outbox")


def snap_outbox():
    try:
        d = outbox_dir()
        return {n: os.path.getmtime(os.path.join(d, n)) for n in os.listdir(d)}
    except Exception:
        return {}


RAIL_SENT = os.path.join(HERE, "_rail_sent.json")   # rail_plan.py notes each plan it emails here
RAIL_RAW = os.path.join(HERE, "_rail_raw.csv")      # the CSV the last rail plan was built from
RAIL_LAST = os.path.join(HERE, "_rail_last.json")   # ... what it was, and whether it was built as an update


def rail_plan_input(cmd):
    """The CSV a rail plan is built from -> (path, update?, what it was). ValueError says why there is none.

    Three places: a CTMS export the work PC took ("export" - the file rides in the command, and the plan is
    built as an update: compared with the latest plan that went round for its week, so a week nothing has
    gone round for yet is greened nowhere); the one last previewed ("source": "last" - Build & send with no
    file picked sends what he has just looked at, built the same way); or the file picked on the card."""
    import base64
    if cmd.get("source") == "last":
        try:
            with open(RAIL_LAST, encoding="utf-8") as f:
                last = json.load(f)
        except Exception:
            last = None
        if not (isinstance(last, dict) and os.path.exists(RAIL_RAW)):
            raise ValueError("No rail plan has been previewed yet — pick the CTMS CSV, or export it from CTMS.")
        return RAIL_RAW, bool(last.get("update")), str(last.get("what") or "the CSV last previewed")
    up = cmd.get("export")
    if isinstance(up, dict) and up.get("data"):
        update, what = True, f"the CTMS export {str(up.get('name') or '')[:120]}"
    else:
        try:
            up = _req("/api/pull_upload")
        except Exception:
            up = None
        if not up or not up.get("data"):
            raise ValueError("No rail-plan CSV received — pick the file and try again.")
        update = (cmd.get("week") or "next").strip().lower() == "current"
        what = str(up.get("name") or "the CSV you picked")[:120]
    with open(RAIL_RAW, "wb") as f:
        f.write(base64.b64decode(up["data"]))
    try:
        with open(RAIL_LAST, "w", encoding="utf-8") as f:
            json.dump({"what": what, "update": update, "at": time.strftime("%Y-%m-%d %H:%M:%S")}, f)
    except OSError:
        pass
    return RAIL_RAW, update, what


def _rail_result(out):
    """The RAIL_RESULT line rail_plan.py send prints last -> its dict, or None."""
    for line in reversed((out or "").splitlines()):
        if line.startswith("RAIL_RESULT "):
            try:
                got = json.loads(line[len("RAIL_RESULT "):])
            except ValueError:
                return None
            return got if isinstance(got, dict) else None
    return None


def rail_send_export(rid, res):
    """The second half of the Rail plan card's one go (his 16/11: "do it all in one go from one button, which is
    export from CTMS"), once ctms_rail_export.py says the export checked out: the file this run took - the cloud
    holds it for the run - built into the plans and emailed to each chain, as a current-week update would be (green
    = new since the latest issue; a week nothing has gone round for yet greens nothing). rail_plan.py sends nothing
    when the export has no rows, is for another week or this week's issues can't be read. -> (ok, said, output)."""
    try:
        got = _req("/api/ctms/rail/file", {"run": rid}, timeout=60) or {}
    except Exception:
        got = {}
    name = str(got.get("name") or "")
    if not got.get("data"):
        return False, ("The export's file did not reach the home PC - nothing sent. It is in the work PC's "
                       "Downloads."), ""
    if name != str(res.get("file") or ""):
        return False, f"The file the cloud holds ({name}) is not the export just made - nothing sent.", ""
    m = re.match(r"\s*(\d{2})/(\d{2})/(\d{4})", str(res.get("week") or ""))
    if not m:
        return False, "Which week the export was for could not be read - nothing sent.", ""
    raw, _, _ = rail_plan_input({"export": {"name": name, "data": got["data"]}})
    before = snap_outbox()
    try:
        out = run(["rail_plan.py", "send", raw, "go", "--update", "--week", f"{m[3]}-{m[2]}-{m[1]}"], timeout=600)
    except subprocess.TimeoutExpired:
        out = ""
    push_new_files(before)
    r = _rail_result(out)
    if r is None:
        return False, ("The plans were built, but the send-off did not say how it went - look in Sent Items before "
                       "pressing again."), out
    if r.get("held"):
        return False, f"Nothing sent - {r['held']}. The plans are in Files to look at.", out
    sent = [f"{str(p.get('name') or '')[:-5]} ({p.get('rows')} rows, {p.get('to')} people)" for p in r.get("sent") or []]
    said = ("Sent " + ", ".join(sent) + ".") if sent else "Nothing was sent."
    if r.get("new") is not None:
        said += f" {len(r['new'])} new manifest(s) green."
    if r.get("cancelled"):
        said += f" {len(r['cancelled'])} cancelled (red): " + ", ".join(str(c) for c in r["cancelled"][:6]) + "."
    if r.get("regs"):
        said += f" {len(r['regs'])} vehicle reg update(s) orange."
    if r.get("no_plan"):
        said += (" On the master only, its depot in no supplier's plan: "
                 + "; ".join(str(x) for x in r["no_plan"][:4]) + ".")
    if r.get("check"):
        said += (" Commas split the text of " + ", ".join(str(x) for x in r["check"][:4])
                 + " - check its contact and notes on the plan.")
    if r.get("unmatched"):
        said += " No haulier email for " + ", ".join(str(u) for u in r["unmatched"][:6]) + "."
    if r.get("failed"):
        said += " NOT sent: " + "; ".join(f"{str(f.get('name') or '')[:-5]} ({f.get('why')})"
                                          for f in r["failed"]) + "."
    return bool(sent) and not r.get("failed"), said, out


def ctms_rail_job(cmd):
    """The Rail plan card's Export from CTMS: the week's Short Rail Report exported by driving CTMS on the work PC
    (ctms_rail_export.py) - and, for a run the card sent with "send" (each of its two buttons, 16/11), the plans
    built from that very file and emailed (rail_send_export). A run without it - a page from before the change -
    leaves the export to be previewed, as it always was. The dashboard switched Look mum, no hands on for the run;
    the cloud puts it back as it was once the export is over, before the send-off."""
    week = "current" if cmd.get("week") == "current" else "next"
    send, rid = cmd.get("send") is True, cmd.get("run")
    report("running", f"Exporting the rail plan ({week} week) from CTMS on the work PC…")
    try:
        out = run(["ctms_rail_export.py", "run", week], timeout=900)
    except subprocess.TimeoutExpired:
        out = ""
    res = None
    for line in reversed(out.splitlines()):
        if line.startswith("{"):
            try:
                res = json.loads(line)
            except ValueError:
                pass
            break
    if not isinstance(res, dict):
        res = {"ok": False, "said": "The export did not finish - CTMS is left as it stopped; see the output. "
                                    "Nothing was emailed."}
    ok, said, more = bool(res.get("ok")), str(res.get("said") or ""), ""
    if ok and send:
        try:
            _req("/api/ctms/rail/ran", {"run": rid, "phase": "sending", "said": said})
        except Exception:
            pass
        report("running", "Rail plan exported from CTMS - building and sending the plans…")
        ok, sent, more = rail_send_export(rid, res)
        said = (f"Exported {res.get('file') or 'the Short Rail Report'} ({res.get('rows')} rows) from CTMS."
                + ("" if res.get("closed", True) else " The Export card did not close - close it yourself.")
                + " " + sent)
    elif ok:
        said += " Its plan is being previewed into Files (nothing sent)."
    try:
        _req("/api/ctms/rail/ran", {"run": rid, "ok": ok, "said": said, "file": res.get("file") or ""})
    except Exception:
        pass
    report("done" if ok else "error", "Rail plan: " + said, tail(more or out, 34 if more else 8))


def push_new_files(before):
    """Upload outbox files created/changed since `before` to the control
    plane, so they can be downloaded from the dashboard at work. A rail plan
    that went out by email - rail_plan.py noted it, these very bytes - is
    marked for the work PC to file in the team's Rail Plans folder; a preview
    never is."""
    import base64, hashlib
    try:
        with open(RAIL_SENT, encoding="utf-8") as f:
            sent = json.load(f)
    except Exception:
        sent = {}
    d = outbox_dir()
    for n, m in snap_outbox().items():
        if n in before and m <= before.get(n, 0):
            continue
        p = os.path.join(d, n)
        try:
            size = os.path.getsize(p)
            if size > 8_000_000:
                continue
            with open(p, "rb") as f:
                data = f.read()
            body = {"name": n, "size": size, "data": base64.b64encode(data).decode()}
            r = sent.get(n) if isinstance(sent, dict) else None
            if isinstance(r, dict) and r.get("sha256") == hashlib.sha256(data).hexdigest():
                body["file"] = True
            _req("/api/files", body)
        except Exception:
            pass


# The work PC's CTMS bridge (work_pc/ctms_bridge.py) sends every "Capture this
# screen" to the cloud, which holds them in memory only - a redeploy would lose
# any nobody had fetched. Collect them here, where the booking selectors get
# written from them. Only the cloud agent can see them (the local control plane
# has no CTMS channel), and fetching by name is idempotent, so this is a data
# pull, not one of the IS_LOCAL send/write jobs. Never raises.
CTMS_CAPTURE_DIR = os.path.join(HERE, "work_pc", "ctms_capture")


def pull_ctms_captures():
    import base64
    import zipfile
    from urllib.parse import quote
    try:
        lst = _req("/api/ctms/captures").get("captures") or []
    except Exception:
        return
    for c in lst:
        name = str(c.get("name") or "")
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}\.zip", name):
            continue
        dest = os.path.join(CTMS_CAPTURE_DIR, name)
        if os.path.exists(dest):
            continue
        try:
            d = _req("/api/ctms/capture?name=" + quote(name), timeout=120)
            os.makedirs(CTMS_CAPTURE_DIR, exist_ok=True)
            with open(dest + ".part", "wb") as f:
                f.write(base64.b64decode(d.get("data") or ""))
            os.replace(dest + ".part", dest)
            # unpacked beside it, so a screen can be read without a zip tool
            # (extractall strips absolute paths and ".." from member names)
            with zipfile.ZipFile(dest) as z:
                z.extractall(dest[:-4])
        except Exception:
            pass


# States that hold a review panel open on the dashboard. A "done" report
# replaces the state, and with it the panel: a batch waiting to be ticked or an
# email waiting to be sent simply disappears. Background jobs must not do that.
REVIEW_STATES = ("preview_ready", "batch_ready", "sites_needed", "found")


def _review_pending():
    """True when the dashboard is showing something that is waiting on you."""
    try:
        return (_req("/api/status") or {}).get("state") in REVIEW_STATES
    except Exception:
        return True          # cannot tell - do not risk wiping someone's review


def report(state, detail, output="", email=None):
    try:
        _req("/api/status", {"state": state, "detail": detail, "output": output,
                             "email": email})
    except Exception:
        pass


def _slim_hauliers():
    """Just enough for the map's haulier layer. DO-NOT-USE hauliers are never
    published - they must not show up as an option anywhere."""
    try:
        import carriers
        import hauliers
        out = []
        _d = hauliers.load()           # couriers with a depot postcode (Fast-R) are on the layer too
        for h in _d.get("hauliers", []) + _d.get("couriers", []):
            if h.get("do_not_use") or not h.get("postcode"):
                continue
            out.append({"name": h["name"], "loc": h.get("location", ""),
                        "pc": h.get("postcode", ""), "tier": h.get("tier", ""),
                        "phone": (h.get("phone") or "")[:40],
                        "email": (h.get("emails") or [""])[0],
                        "ctms": h.get("ctms", ""),           # the contact list's carrier code, and the one it's
                        "book": carriers.book_code(h),       # booked under in CTMS (the panel's Book)
                        "fleet": bool(h.get("own_fleet")),   # DHL NOC - approached first
                        "no_go": h.get("no_go_areas", []),   # areas they don't cover
                        "no_go_scope": h.get("no_go_scope", "both"),  # which end it applies to
                        "only": h.get("only_areas", []),     # the patch they work and nowhere else
                        "only_scope": h.get("only_scope", "both"),
                        "avoid_nw": bool(h.get("avoid_night_weekend")),  # DHL NOC: no nights/weekends
                        "rarely": bool(h.get("rarely")),     # tier 1 but rarely used: last of the tier 1s
                        "caps": h.get("caps", [])})   # capability match happens in the browser
        # booking services (Parcel Pass): published for their contact details
        # only - no postcode, never ranked, flagged so the browser knows
        for s in hauliers.load().get("services", []):
            out.append({"name": s["name"], "loc": "", "pc": "", "tier": "",
                        "phone": (s.get("phone") or "")[:40],
                        "email": (s.get("emails") or [""])[0],
                        "fleet": False, "no_go": [], "no_go_scope": "both",
                        "book": carriers.book_code(s),
                        "caps": [], "parcel": True})
        return out
    except Exception:
        return []


def _adhocs():
    """Recently processed ad hoc forms (map-ready records written by
    process_form.py) - published so the dashboard can pin them on the map."""
    try:
        with open(os.path.join(HERE, "_adhocs.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _orders_from_id(ident):
    """The order numbers inside a record id, whatever store it came from.

    Three id shapes exist and they do not overlap:
        tracker   '5033691|15/08/2026'
        pin       'pin|7115301|17/08/2026'
        adhoc/dts 'adhoc|AH18/8/26MLML|20260813125159'
    Matching on the id alone is brittle - the ad hoc id carries a timestamp
    minted at write time, so reprocessing a form changes it and a dashboard
    holding the old one matches nothing. The ORDER NUMBERS are stable, so they
    are the fallback.
    """
    parts = [p for p in str(ident or "").split("|") if p.strip()]
    if not parts:
        return set()
    body = parts[1] if parts[0] in ("pin", "adhoc", "dts") and len(parts) > 1 else parts[0]
    return {o.strip() for o in body.split("-") if o.strip()}


def _book_off(ident):
    """Remove a booked job from wherever it lives. Returns (count, [stores]).

    Tries every store rather than guessing from the id: a job can be a tracker
    record, a map pin or an ad hoc/DTS record, and the button that was pressed
    is not a reliable guide to which.
    """
    removed, where = 0, []
    want = _orders_from_id(ident)

    try:                                        # 1. the tracker
        import tracker
        n = tracker.book(ident)
        if n:
            removed += n
            where.append("the tracker")
    except Exception:
        pass

    try:                                        # 2. a by-hand map pin
        import pins
        n = pins.remove(ident)
        if not n and want:                      # stale id - fall back to orders
            keep = [p for p in pins.load()
                    if not ({str(o).strip() for o in p.get("orders", [])} & want)]
            n = len(pins.load()) - len(keep)
            if n:
                pins.save(keep)
        if n:
            removed += n
            where.append("the map pins")
    except Exception:
        pass

    try:                                        # 3. an ad hoc or DTS record
        p = os.path.join(HERE, "_adhocs.json")
        with open(p, encoding="utf-8") as f:
            recs = json.load(f)
        keep = [r for r in recs
                if r.get("id") != ident
                and not (want and ({str(o).strip() for o in r.get("orders", [])} & want))]
        n = len(recs) - len(keep)
        if n:
            tmp = p + ".tmp"                    # atomic, like every other writer
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(keep, f, indent=1)
            os.replace(tmp, p)
            removed += n
            where.append("the map")
    except Exception:
        pass

    if removed and want:
        # Remember it, so an enrol sweep or a reprocess cannot put it back.
        try:
            import tracker
            tracker.remember_drops(sorted(want))
        except Exception:
            pass
    return removed, where


def _backwards_in(out):
    """How many backwards dates the run reported (0 if it said nothing)."""
    for line in (out or "").splitlines():
        if line.strip().startswith("BACKWARDS_DATES"):
            try:
                return int(line.split()[-1])
            except Exception:
                return 0
    return 0


def _backwards_msg(n):
    return (f"{n} run(s) have the delivery BEFORE the collection — check the dates "
            f"before uploading. The CSV is in Files, but do not upload it until "
            f"this is answered.")


def _staged_email():
    """The query email date_query staged, for the Review & send panel."""
    try:
        with open(os.path.join(HERE, "_pending_email.json"), encoding="utf-8") as f:
            return json.load(f) or None
    except Exception:
        return None


def _teams_blocks(out):
    """The Teams message(s) seasonal.py just wrote, as a panel payload.

    seasonal.py prints each message between TEAMS_BEGIN <who> and TEAMS_END.
    Nothing is written to disk: the message is read off the dashboard once and
    pasted into Teams, so a file would only clutter the Files card. The text
    between the markers IS the message - no indent to strip, no header to
    trim - and one block comes back per allocation, so each gets its own Copy
    button.
    """
    blocks, who, buf = [], None, []
    for ln in out.splitlines():
        t = ln.strip()
        if t.startswith("TEAMS_BEGIN"):
            who, buf = t[len("TEAMS_BEGIN"):].strip(), []
        elif t == "TEAMS_END" and who is not None:
            if any(x.strip() for x in buf):
                blocks.append({"to": "", "subject": who,
                               "message": "\n".join(buf).strip(), "teams": True})
            who, buf = None, []
        elif who is not None:
            buf.append(ln)
    return blocks


def _asks():
    """Which hauliers have already been asked about each order - worked out
    from Sent Items, so it counts the ones emailed by hand too."""
    try:
        import haulier_asks
        return haulier_asks.load()
    except Exception:
        return {}


def _om():
    """A DTS whose site can't be reached goes to Supplier Queries (his rule 09/11, corrected 10/11): who they are, and per DTS who we
    have emailed and when Order Management was last asked (om_contact sweep, Sent Items)."""
    try:
        import om_contact
        return {"team": om_contact.ORDER_MANAGEMENT, "dts": om_contact.load()}
    except Exception:
        return {}


def _synergy_sites():
    """Collection sites from the template's Supplier Details tab, so the unknown
    -site pop-up can offer them as a dropdown instead of six blank boxes. The
    details are already in the sheet; retyping them by hand only ever created a
    near-duplicate of a site that was there all along."""
    try:
        import synergy_map
        return synergy_map.site_options()
    except Exception:
        return []


def _pins():
    """Orders emailed BY HAND and pinned on the map (order_pin.py). The tool
    never saw the email, so they are in neither the tracker nor the ad hocs.
    Each with its site's number where the extract gave one (his 04/12)."""
    try:
        import pins
        got = pins.load()
    except Exception:
        return []
    try:
        import site_contacts
        site_contacts.enrich({"records": got})
    except Exception:
        pass
    return got


def _noc_teams():
    """Who DHL NOC is messaged on Teams, first the usual one (config.json "noc_teams", kept off GitHub): [{name, email,
    note}] - the brief's Teams button for our own fleet instead of an email (his ask 01/11)."""
    try:
        with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
            people = json.load(f).get("noc_teams") or []
        return [{"name": str(p.get("name") or "")[:40], "email": str(p.get("email") or "")[:120],
                 "note": str(p.get("note") or "")[:80]} for p in people if isinstance(p, dict) and p.get("email")][:6]
    except Exception:
        return []


def _mat_teams():
    """Materials-team escalation contacts (rails / ballast / sleepers)."""
    try:
        import hauliers
        return hauliers.MATERIALS_TEAMS
    except Exception:
        return {}


AUTO_CHASE_FLAG = os.path.join(HERE, "auto_chase.enabled")


def auto_chase_on():
    return os.path.exists(AUTO_CHASE_FLAG)


def set_auto_chase(on):
    """Flip automatic follow-ups. The flag is a FILE because the chase job is a
    separate process - it re-reads the switch each run, so a change takes effect
    without restarting anything."""
    if on:
        with open(AUTO_CHASE_FLAG, "w", encoding="utf-8") as f:
            f.write("LIVE\nAutomatic follow-ups ON. The local agent runs "
                    "`phase2.py chase send` every 3h.\nDelete this file (or use the "
                    "dashboard switch) to turn them off.\n")
    else:
        try:
            os.remove(AUTO_CHASE_FLAG)
        except FileNotFoundError:
            pass
    return auto_chase_on()


def push_panel():
    """Persistent dashboard panel: site decisions, known sites, handover, team,
    hauliers, switches. Separate from /api/status so job chatter never wipes it."""
    try:
        ss = site_store()
        team = team_config()
        _req("/api/panel", {
            "decisions": ss.pending(),
            "sites": ss.sites(),
            "handover": handover.panel_state(handover.load(HANDOVER_PATH)),
            "team": [{"name": m.get("name", ""), "email": m.get("email", "")}
                     for m in team.get("members", [])],
            "hauliers": _slim_hauliers(),
            "auto_chase": auto_chase_on(),
            "nr_auto": _nr_auto(),
            "adhocs": _adhocs(),
            "synergy_sites": _synergy_sites(),
            "pins": _pins(),
            "asks": _asks(),
            "mat_teams": _mat_teams(),
            "om": _om(),
            "ctms_todo": _ctms_todo(),
            "ctms_plan": _ctms_plan(),
            "planner_week": _planner_week(),
            "noc_teams": _noc_teams(),
            "no_address": _no_address(),
            "bookings": _bookings(),
            "rejections": _rejections(),
            "inbox": _inbox(),
            "assist": _assist(),
            "ctms_queue": _ctms_queue(),
            "push": _push(),
            "update_reply": _update_reply(),
            "home_code": _home_code(),
            "toolkit": _toolkit(),
        })
    except Exception:
        pass


def _update_reply():
    """His Region 2 Updates reply (daily_update) - today's draft, or when their email came in."""
    try:
        import daily_update
        return daily_update.panel()
    except Exception:
        return {}


def _inbox():
    """Emails nobody has answered yet (inbox_watch) - the Dashboard's "Emails waiting for you" card and its bell."""
    try:
        import inbox_watch
        return inbox_watch.panel()
    except Exception:
        return {}


def _ctms_queue():
    """The CTMS job queue (ctms_queue) - the CTMS page's "CTMS jobs" card."""
    try:
        import ctms_queue
        return ctms_queue.panel()
    except Exception:
        return {}


def _assist():
    """The inbox assistant (inbox_assist) - the Dashboard's "Needs you" card, what it would file, and its bell."""
    try:
        import inbox_assist
        return inbox_assist.panel()
    except Exception:
        return {}


def _push():
    """Phone alerts (push_notify) - the public key a browser subscribes with and how many devices get alerts. The
    private key and the devices stay on this PC: the cloud forgets everything on a redeploy, so this goes up each time."""
    try:
        import push_notify
        return push_notify.panel()
    except Exception:
        return {}


def _push_command(action, cmd):
    """Settings / the Needs-you card's phone alerts (push_notify): a browser turned them on (push_subscribe, its
    PushSubscription in data.sub) or off (push_unsubscribe, data.endpoint), or asked for a test (push_test).
    -> {"ok", "said"}. Never raises: push must never take the agent down."""
    try:
        import push_notify
        d = cmd.get("data") if isinstance(cmd.get("data"), dict) else {}
        if action == "push_subscribe":
            return push_notify.subscribe(d.get("sub"))
        if action == "push_unsubscribe":
            gone = push_notify.unsubscribe(d.get("endpoint"))
            return {"ok": True, "said": "that device won't get alerts any more." if gone
                    else "that device wasn't on the home PC's list."}
        res = push_notify.notify("Test alert", "Phone alerts are working", "/")
        sent, dropped, err = res.get("sent") or 0, res.get("dropped") or 0, res.get("error")
        if not sent and err:
            return {"ok": False, "said": "the test didn't go: " + err}
        if not sent:
            return {"ok": False, "said": "no device has alerts on" + (" any more" if dropped else "")
                    + " - turn them on first."}
        return {"ok": True, "said": f"test alert sent to {sent} device{'' if sent == 1 else 's'}"
                + (f", {dropped} gone off the list" if dropped else "") + (f" ({err})" if err else "") + "."}
    except Exception as e:
        return {"ok": False, "said": f"the home PC couldn't do it: {e}"}


def _judge_tick(proc):
    """Claude reads the emails the inbox assistant's sweep queued (inbox_assist.py judge). It never touches Outlook,
    so it runs outside the Outlook gate - one run at a time, whenever the sweep says there is something to read."""
    if proc is not None and proc.poll() is None:
        return proc
    if not os.path.exists(ASSIST_JUDGE_DUE):
        return None
    try:
        os.remove(ASSIST_JUDGE_DUE)
        with open(os.path.join(HERE, "_assist_judge.txt"), "a", encoding="utf-8", errors="replace") as log:
            log.write(f"\n=== {time.strftime('%d/%m %H:%M:%S')} judge\n")
            log.flush()
            return subprocess.Popen([sys.executable, "inbox_assist.py", "judge"], cwd=HERE, stdout=log,
                                    stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                                    creationflags=0x08000000)
    except Exception as e:
        print(f"inbox assistant: Claude's read could not start: {e}")
        return None


def _queue_tick(proc, last):
    """The CTMS job queue (ctms_queue.py, his 26/11 faster CTMS): its runner - one at a time, outside the Outlook gate -
    the moment a job is added, and a minute after the last try while jobs wait for CTMS to be ready. -> (proc, last)."""
    if proc is not None and proc.poll() is None:
        return proc, last
    due = os.path.exists(CTMS_QUEUE_DUE)
    if not due and time.time() - last < 60:
        return None, last
    try:
        import ctms_queue
        if due:
            os.remove(CTMS_QUEUE_DUE)
        if not ctms_queue.waiting():
            return None, time.time()
        with open(os.path.join(HERE, "_ctms_queue.txt"), "a", encoding="utf-8", errors="replace") as log:
            log.write(f"\n=== {time.strftime('%d/%m %H:%M:%S')} run\n")
            log.flush()
            return subprocess.Popen([sys.executable, "ctms_queue.py", "run"], cwd=HERE, stdout=log,
                                    stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                                    creationflags=0x08000000), time.time()
    except Exception as e:
        print(f"CTMS queue: could not start: {e}")
        return None, time.time()


def _work_tick(proc):
    """The background Claude takes a "Deal with it" he pressed (inbox_assist.py work): one job at a time, outside the
    Outlook gate - its one tool, assist_tools.py, takes Outlook's turn for each call it makes."""
    if proc is not None and proc.poll() is None:
        return proc
    if not os.path.exists(ASSIST_WORK_DUE):
        return None
    try:
        os.remove(ASSIST_WORK_DUE)
        with open(os.path.join(HERE, "_assist_work.txt"), "a", encoding="utf-8", errors="replace") as log:
            log.write(f"\n=== {time.strftime('%d/%m %H:%M:%S')} work\n")
            log.flush()
            return subprocess.Popen([sys.executable, "inbox_assist.py", "work"], cwd=HERE, stdout=log,
                                    stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                                    creationflags=0x08000000)
    except Exception as e:
        print(f"inbox assistant: Deal with it could not start: {e}")
        return None


def _plan_tick(proc):
    """The planner makes the next plan (inbox_assist.py plan, his 24/11 "pre-plan what to do ... so when I say deal
    with it, it's more of just a one-shot execution"): one email at a time, reading only, outside the Outlook gate."""
    if proc is not None and proc.poll() is None:
        return proc
    if not os.path.exists(ASSIST_PLAN_DUE):
        return None
    try:
        os.remove(ASSIST_PLAN_DUE)
        with open(os.path.join(HERE, "_assist_plan.txt"), "a", encoding="utf-8", errors="replace") as log:
            log.write(f"\n=== {time.strftime('%d/%m %H:%M:%S')} plan\n")
            log.flush()
            return subprocess.Popen([sys.executable, "inbox_assist.py", "plan"], cwd=HERE, stdout=log,
                                    stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                                    creationflags=0x08000000)
    except Exception as e:
        print(f"inbox assistant: the planner could not start: {e}")
        return None


def _rejections():
    """The Haulier Rejection Form's responses and the Auto switch (rejections.py) - the dashboard's rejection card."""
    try:
        import rejections
        return rejections.panel()
    except Exception:
        return {}


def _bookings():
    """Bookings still being finished or waiting on him (book_journal) - the dashboard's Bookings card."""
    try:
        import book_journal
        return book_journal.open_items()
    except Exception:
        return []


def _no_address():
    """Held orders no email can go to (waitlist.no_address) - they stay on the dashboard until the address is given."""
    try:
        import waitlist
        keys = ("id", "orders", "site", "postcode", "date", "name", "contact_said")
        return [dict({k: e.get(k) for k in keys}, days=waitlist.days_until(e.get("date")),
                     due=(waitlist.days_until(e.get("date")) or 0) <= waitlist.LEAD_DAYS)
                for e in waitlist.no_address()]
    except Exception:
        return []


def _planner_week():
    """His week off the team's Transport Planners sheet (planner_week) - the dashboard's My week card."""
    try:
        import planner_week
        return planner_week.load()
    except Exception:
        return {}


def _ctms_todo():
    """What CTMS still owes - notes, updates from replies, bookings (ctms_todo) - for the CTMS page's list."""
    try:
        import ctms_todo
        return [{k: v for k, v in it.items() if k != "details"} for it in ctms_todo.listing()][:60]
    except Exception:
        return []


def _ctms_plan():
    """What the Run button would type for each to-do item, and what it is holding for him (ctms_run_plan)."""
    try:
        import ctms_run_plan
        return ctms_run_plan.load()[:60]
    except Exception:
        return []


def run(args, timeout=600):
    # UTF-8 both ways, as run_live does: a child printing a subject the console codepage lacks raised after its Send,
    # so no SEND_RESULT came back and the agent said NOTHING SENT and kept the batch for a resend
    proc = subprocess.run([sys.executable] + args, cwd=HERE,
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=dict(os.environ, PYTHONIOENCODING="utf-8"), timeout=timeout)
    return (proc.stdout or "") + (proc.stderr or "")


def run_live(args, on_progress, timeout=600):
    """Same as run(), but PROGRESS lines are relayed while it is still working.

    subprocess.run() hands back the output only once the process has exited, so
    a search that takes minutes tells the dashboard nothing until it is over.
    That silence is the whole complaint: it looks broken, so you press Find
    again, and the second search queues behind the first one that is still
    running. Reading the pipe line by line costs nothing and makes the wait
    honest.
    """
    # Force the child to write UTF-8 rather than the console codepage, or every
    # non-ASCII character comes back as a replacement box: site names out of the
    # spreadsheets are full of them, and "searching Tennant - 217 spreadsheets"
    # arrived on the dashboard with the dashes and ellipses mangled.
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    proc = subprocess.Popen([sys.executable] + args, cwd=HERE, text=True,
                            encoding="utf-8", errors="replace", env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            bufsize=1)
    # subprocess.run(timeout=) covered the whole call; iterating the pipe does
    # not, so a child that hangs without printing would block the agent for
    # ever. Kill it on a timer instead - the read then ends at EOF.
    killer = threading.Timer(timeout, proc.kill)
    killer.daemon = True
    killer.start()
    out = []
    try:
        for line in proc.stdout:
            out.append(line)
            if line.startswith("PROGRESS "):
                try:
                    on_progress(line[len("PROGRESS "):].strip())
                except Exception:
                    pass
        proc.wait()
    except Exception:
        proc.kill()
        raise
    finally:
        killer.cancel()
    return "".join(out)


def send_verdict(out):
    """(ok, n) from a send_order.py run - never guessed.

    24/07 taught us that everything after m.Send() is dangerous; 03/08 taught
    us the opposite half. extract_send, order_send and order_send_edited all
    reported "done - Batch sent from your DHL account" WITHOUT ever looking at
    what happened, so an abort inside send_order (most easily "DHL account not
    found", which gates every send path there is) showed on the dashboard as a
    successful send, with the ABORT line buried in the output blob. Emails
    silently stopped going out and the desk said everything was fine.

    So the verdict comes from an explicit SEND_RESULT line, not from prose:
    wording can change, this can't drift back into a false success. No line at
    all is a failure too - it means send_order died before it got there.
    """
    m = re.findall(r"SEND_RESULT sent=(\d+)", out or "")
    if not m:
        return False, 0
    n = sum(int(x) for x in m)
    return n > 0, n


def _last_json(out, prefix=""):
    """The last JSON line a script printed - its {"ok", "said"} - or None. prefix: only a line that starts with it,
    the JSON after it (nr_date's "NR_RESULT {...}")."""
    for line in reversed((out or "").splitlines()):
        if not line.startswith(prefix):
            continue
        line = line[len(prefix):]
        if line.startswith("{"):
            try:
                got = json.loads(line)
                return got if isinstance(got, dict) else None
            except ValueError:
                continue
    return None


NR_LINES = ("DRAFT", "SENT", "SEEN", "YES", "NO", "THANKS", "HOLD", "WAIT", "FAIL", "ABORT", "STOP")


def _nr_headline(lines):
    """What a Network Rail date run did, in one line: "sent 9100501 / 9100502, hold 9100503"."""
    bits = []
    for x in lines:
        head = x.split(":", 1)[0].split(None, 1)
        if len(head) == 2 and head[0] in NR_LINES:
            bits.append(f"{head[0].lower()} {head[1].strip()}")
    return ", ".join(bits[:4]) + (f" and {len(bits) - 4} more" if len(bits) > 4 else "")


def tail(out, n=8):
    return "\n".join(out.strip().splitlines()[-n:])


def single_instance():
    """Refuse to run a second agent for the same target. If the supervisor is
    restarted while an old agent is still alive, the fresh copy would otherwise
    double-poll and double-send. Local and cloud agents use different ports so
    both legitimately run. Returns the held socket (keep the reference alive)."""
    port = 8789 if BASE.lower().startswith("https") else 8788
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", port))
    except OSError:
        print("Another agent for this target is already running - exiting.")
        sys.exit(0)
    return s


# --- Background Outlook jobs (local agent only) ------------------------------
# These used to be fired straight from the loop: some with run(), which blocked
# the agent and sat outside its try/except, so when Outlook was slow the 5-min
# ad-hoc sweep hit its 600s timeout and KILLED the agent (69 times in
# agent.log, 151 restarts in supervisor.log - every ~10 minutes on 30/09). The
# rest were Popen'd with no handle, so a copy stuck on a busy Outlook was
# joined by another every cycle. Every restart also reset all the timers to
# zero and fired the sweep, reply check, wait-list scan, haulier-asks sweep
# and wait-list send together. Outlook answers COM on one thread, so it froze,
# stopped syncing mail, and sends queued behind it.
#
# Now: each job goes through outlook_gate (one background Outlook job at a
# time, none while Outlook is Not Responding), runs detached so the agent
# keeps answering the dashboard, is never started again while its last run
# is alive, retries in BG_RETRY when the gate skipped it, and its timer
# survives an agent restart (_agent_timers.json). Nothing here can raise into
# the loop.
BG_TIMERS = os.path.join(HERE, "_agent_timers.json")
BG_RETRY = 120          # the gate said busy / Outlook hung: try again this soon
BG_FAIL_RETRY = 600     # a SENDING job died or was killed: report it, retry this soon
BG_GATE_WAIT = 30       # seconds a job queues for the slot before giving way
# A due job passed over this long goes next, the longest waiting first: the list's order alone let the 3-5 minute
# jobs at its top keep Outlook's one slot busy, and the hourly ones at its foot could wait for ever (06/12: My
# week's hourly read had not run on the work PC since Fri 04/12 18:11)
BG_STARVED = 900
GATE_SKIPPED = 75       # outlook_gate / phase2 "did not run" exit code
PHASE2_DUE = os.path.join(HERE, "_phase2_due")   # monitor_tick: new mail, check replies
PUSH_DUE = os.path.join(HERE, "_push_due")       # monitor_tick: an ad hoc went on the map - push its CSV and pin now
ASSIST_PUSH_DUE = os.path.join(HERE, "_assist_push_due")    # inbox_assist: the Needs-you card changed - push it now
ASSIST_JUDGE_DUE = os.path.join(HERE, "_assist_judge_due")  # inbox_assist: emails queued for Claude to read
CTMS_QUEUE_DUE = os.path.join(HERE, "_ctms_queue_due")      # ctms_queue: a CTMS job was added - run the queue now
ASSIST_WORK_DUE = os.path.join(HERE, "_assist_work_due")    # inbox_assist: a "Deal with it" queued for the worker
ASSIST_PLAN_DUE = os.path.join(HERE, "_assist_plan_due")    # inbox_assist: emails that need him without a plan yet
PHASE2_MIN_GAP = 300    # ...but never sooner than this after the last check ENDED
NR_DATE_EVERY = 900     # the Network Rail date emails (nr_date.py auto): a look this often, and straight after a check
NR_DATE_MIN_GAP = 300   # ...but never sooner than this after its last run
SEND_JOBS = ("waitlist_release", "chase", "nr_date")
SEND_LABELS = {"waitlist_release": "Wait-list auto-send", "chase": "Automatic chasers",
               "nr_date": "The Network Rail date emails"}
_said_today = {}        # a job's failure said once a day, not every run


def _nr_auto():
    """How the automatic Network Rail date emails run - {"mode": live|shadow|off, "why"} (nr_date.mode)."""
    try:
        import nr_date
        return nr_date.mode()
    except Exception as e:
        return {"mode": "off", "why": f"could not be read ({e})"}


def _bg_jobs():
    """(key, args, every, timeout, enabled) for each timer job, in PRIORITY
    order: when several are due, the first one listed runs first."""
    recover_on = lambda: os.path.exists(os.path.join(HERE, "auto_recover.enabled"))  # noqa: E731
    return [
        # auto-SEND any wait-list order now within its window
        ("waitlist_release", ["waitlist_release.py", "send"], 10800, 600, lambda: True),
        # auto-chasers: OPT-IN via auto_chase.enabled (re-checked inside
        # phase2 right before sending, in case it is switched off meanwhile)
        ("chase", ["phase2.py", "chase", "send"], 10800, 1800, auto_chase_on),
        # escalations between the chase runs (his 11/11): one held only until CTMS has been looked at today goes
        # once the work PC's look-up lands (phase2.py escalate: auto_escalate through the Outlook gate, one job at
        # a time, as in the chase run). Off with
        # the automatic chasers; outside working hours it returns at once
        ("escalate", ["phase2.py", "escalate"], 1200, 900, auto_chase_on),
        # the Network Rail date emails (his 25/11 "make that automatic"): a site's other day asked about or told, in
        # working hours, and Network Rail's yes / no read off their reply - what isn't clear is held on the card. With
        # the Auto follow-ups switch: off = nothing, shadow = says what it would do. Also run straight after a reply
        # check (_done), so a reply - the site's or theirs - is acted on within minutes
        ("nr_date", ["nr_date.py", "auto"], NR_DATE_EVERY, 600, lambda: _nr_auto()["mode"] != "off"),
        # bookings: an answer the home PC gave up waiting for looked for again, and a site / Parcel Pass email, the
        # filing or off-the-map that failed tried again a few minutes on (book_run.py retry, the booking journal).
        # Nothing is booked from here - CTMS is only asked for its own record of what it made
        ("book_retry", ["book_run.py", "retry"], 180, 600, lambda: True),
        # ad hocs whose manifest has come back leave the map
        ("adhoc_sweep", ["adhoc_booked_sweep.py", "apply"], 900, 600, lambda: True),        # was 5 min (his 30/11 "lighter")
        # hauliers' plain "no" replies to a ring-round go to Region 2 > Completed
        # (05/10/2026: "so it doesn't absolutely clutter my inbox")
        ("decline_sweep", ["decline_sweep.py", "apply"], 1200, 300, lambda: True),          # was 10 min
        # Phase 2: replies + OOO flags. Also run when monitor_tick
        # flags new mail (_phase2_due). A check after a backlog took 803s on
        # 02/10/2026, so it gets 30 minutes - a killed check saves nothing.
        ("phase2_check", ["phase2.py", "check"], 1200, 1800, lambda: True),
        # who has already been asked to cover each job (read-only, Sent Items)
        ("haulier_asks", ["haulier_asks.py"], 1800, 600, lambda: True),
        # the Haulier Rejection Form: Tier 1 no's read from their replies onto the rejection card (rejections.py,
        # read-only in the mailbox). Nothing is sent from here - the card's Send does that, or the dashboard's Auto
        ("rejections", ["rejections.py", "refresh"], 1800, 600, lambda: True),
        # the inbox assistant (inbox_assist.py, his 23/11 "sit in my inbox and notify me when things need to be
        # actioned"): each new email sorted - needs him (the Needs-you card), filed (live mode only), or the desk's -
        # and the rest queued for Claude, which the agent runs outside the gate (_judge_tick)
        ("inbox_assist", ["inbox_assist.py", "sweep"], 300, 240, lambda: True),             # was 2 min: Outlook froze under the pile, 30/11
        # emails nobody has answered yet - the Dashboard's "Emails waiting for you" and its bell (inbox_watch.py, his
        # managers' 11/11 "make sure ... urgent emails and queries are not missed"). Read-only; ~10 s a look
        ("inbox_watch", ["inbox_watch.py", "scan"], 600, 240, lambda: True),                # was 5 min (its bell is 30/60/120 min)
        # his reply to the day's Region 2 Updates, drafted into Outlook's Drafts at 15:30 on a working day once their
        # email is in (daily_update.py due - once a day; never sent, he reads it and sends it)
        ("daily_update", ["daily_update.py", "due"], 600, 600, lambda: True),
        # who each open DTS's site has been emailed by, and whether Order Management was asked (read-only, Sent Items)
        ("om_tries", ["om_contact.py", "sweep"], 1800, 300, lambda: True),
        # a booked DTS onto the team's DTS sheet, through the work PC (his 03/11)
        ("dts_sheet", ["dts_sheet.py", "run"], 300, 180, lambda: True),
        # keep the order index fresh
        ("order_index", ["order_index.py"], 1800, 900, lambda: True),                       # was 15 min
        # capture far-ahead orders onto the wait list (no drafts, no sends)
        ("waitscan", ["build_drafts.py", "waitscan"], 43200, 900, lambda: True),
        # daily safety net: re-enrol emailed-but-untracked orders. OPT-IN via
        # auto_recover.enabled - it writes to the tracker. Slow.
        ("recover", ["phase2.py", "recover"], 86400, 1800, recover_on),
        # his week off the newest Transport Planners sheet in the mailbox (read-only) - the My week card
        ("planner_week", ["planner_week.py", "refresh"], 3600, 300, lambda: True),
    ]


class BackgroundJobs:
    """Runs the local agent's timer jobs ONE AT A TIME, highest priority first,
    each through outlook_gate so it also takes turns with monitor_tick and
    home_tick. One agent job at a time means at most one agent job is ever
    queued on the slot, so the per-minute ticks are not starved behind a pile
    of long waiters (they were, for 14 minutes, on 02/10/2026)."""

    # First start with no saved timers: the jobs that used to run "soon after
    # start" are spread a minute apart instead of all firing at once; the rest
    # wait a full interval, as before.
    SOON = ("book_retry", "adhoc_sweep", "phase2_check", "haulier_asks", "waitlist_release",
            "waitscan", "recover", "planner_week", "rejections", "inbox_watch")
    LOG_MAX = 256 * 1024

    def __init__(self):
        now = time.time()
        try:
            saved = json.load(open(BG_TIMERS, encoding="utf-8"))
        except Exception:
            saved = {}
        if not isinstance(saved, dict):
            saved = {}
        self.jobs = _bg_jobs()
        self.last, self.retry_at, self.logs = {}, {}, {}
        self.running = None      # (key, Popen, launched_at, log_offset)
        for i, (key, _args, every, *_rest) in enumerate(self.jobs):
            v = saved.get(key)
            if isinstance(v, (int, float)):
                self.last[key] = min(float(v), now)          # a clock that ran ahead
            elif key in self.SOON:
                self.last[key] = now - every + 60 * (i + 1)
            else:
                self.last[key] = now
            self.logs[key] = os.path.join(HERE, f"_bg_{key}.log")

    def _save(self):
        try:
            tmp = BG_TIMERS + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.last, f, indent=1)
            os.replace(tmp, BG_TIMERS)
        except Exception:
            pass

    def _due(self, key, every, now):
        if now < self.retry_at.get(key, 0):
            return False
        if now >= self.last[key] + every:
            return True
        return (key == "phase2_check" and os.path.exists(PHASE2_DUE)
                and now >= self.last[key] + PHASE2_MIN_GAP)

    def tick(self):
        now = time.time()
        if self.running is not None:
            key, p, launched, offset = self.running
            if p.poll() is None:
                return                                   # one at a time
            self.running = None
            self._done(key, p.returncode, launched, offset, now)
            return
        if toolkit_switch.is_off():                     # the dashboard's Toolkit switch: nothing new on Outlook
            return
        job = self._pick(now)
        if job:
            key, args, _every, timeout = job
            self._launch(key, args, timeout, now)

    def _pick(self, now):
        """The job to start now (key, args, every, timeout), or None: the first due one in priority order - unless a
        due one has been passed over BG_STARVED or more past its time, when the one waiting longest goes first."""
        due = [(key, args, every, timeout) for key, args, every, timeout, enabled in self.jobs
               if self._due(key, every, now) and enabled()]
        late = [j for j in due if now - (self.last[j[0]] + j[2]) >= BG_STARVED]
        if late:
            return min(late, key=lambda j: self.last[j[0]] + j[2])
        return due[0] if due else None

    def _launch(self, key, args, timeout, now):
        log = self.logs[key]
        try:
            if os.path.exists(log) and os.path.getsize(log) > self.LOG_MAX:
                os.remove(log)
        except OSError:
            pass
        try:
            # append, and read back only this run's part: an orphaned run left
            # by an agent restart may still be writing the same file
            out = open(log, "a", encoding="utf-8", errors="replace")
            out.write(f"\n=== {time.strftime('%d/%m %H:%M:%S')} {' '.join(args)}\n")
            out.flush()
            offset = out.tell()
            env = dict(os.environ, PYTHONIOENCODING="utf-8",
                       R2_PHASE2_WAIT="0",               # never wait inside the job timeout
                       R2_AUTO_CHASE="1" if key == "chase" else "")
            try:
                p = subprocess.Popen(
                    [sys.executable, "outlook_gate.py", "run", "--wait", str(BG_GATE_WAIT),
                     "--timeout", str(timeout)]
                    + (["--keep-on-hang"] if key in SEND_JOBS else [])   # a sending job is never stopped mid-send
                    + args,
                    cwd=HERE, stdout=out, stderr=subprocess.STDOUT, env=env,
                    creationflags=0x08000000)
            finally:
                out.close()                              # the child holds its own handle
            self.running = (key, p, now, offset)
        except Exception as e:
            self.retry_at[key] = now + BG_RETRY
            print(f"background job {key} could not start: {e}")

    def _output(self, key, offset=0):
        try:
            with open(self.logs[key], encoding="utf-8", errors="replace") as f:
                f.seek(offset)
                return f.read()
        except Exception:
            return ""

    def _done(self, key, rc, launched, offset, now):
        out = self._output(key, offset)
        if rc == GATE_SKIPPED:                           # busy / Outlook hung: did not run
            self.retry_at[key] = now + BG_RETRY
            return
        if rc != 0 and key in SEND_JOBS:
            # A sending job that crashed or was killed has NOT finished its
            # sends. Say so, and try again soon - waiting the full 3 hours is
            # how due wait-list emails went out late. Already-sent entries are
            # recorded, so a retry does not send them twice.
            self.retry_at[key] = now + BG_FAIL_RETRY
            what = SEND_LABELS.get(key, key)
            report("error", f"{what} did not finish - trying again in "
                   f"{BG_FAIL_RETRY // 60} minutes.", tail(out, 14))
            if key == "nr_date":
                push_tracker()                # what did go before it stopped is on the card
            return
        self.last[key] = now
        self._save()
        if key == "phase2_check":
            # the monitor's "new mail" flag is answered - unless more mail
            # arrived (and re-flagged) while this check was running
            try:
                if rc == 0 and os.path.getmtime(PHASE2_DUE) <= launched:
                    os.remove(PHASE2_DUE)
            except OSError:
                pass
            if rc == 0:
                push_tracker()
                # new mail was read: the Network Rail date emails look next - a site's reply just parsed may want its
                # email, a reply from Network Rail may be the answer
                if "nr_date" in self.last and now - self.last["nr_date"] >= NR_DATE_MIN_GAP:
                    self.last["nr_date"] = now - NR_DATE_EVERY
        elif key == "nr_date":
            push_tracker()
            res = _last_json(out, "NR_RESULT ") or {}
            lines = [x for x in out.splitlines() if x.split(None, 1)[:1] and x.split(None, 1)[0] in NR_LINES
                     or x.startswith("WOULD")]
            stopped = [x for x in lines if x.startswith("ABORT")]
            if (stopped or res.get("did") or res.get("mode") == "shadow") and _review_pending():
                pass        # never over a review waiting on him: the card says what happened anyway
            elif stopped and not res.get("did"):
                # a mailbox it couldn't read (or one gone quiet): nothing was sent or decided, and it looks again at
                # the next run - said once a day, not every quarter of an hour
                if _said_today.get("nr_date") != time.strftime("%Y-%m-%d"):
                    _said_today["nr_date"] = time.strftime("%Y-%m-%d")
                    report("error", "Network Rail date emails: nothing sent or read this time - "
                           + stopped[0].split(None, 1)[-1], tail(out, 6))
            elif res.get("mode") == "shadow":
                said = "\n".join(x for x in lines if x.startswith("WOULD"))
                if said and said != getattr(self, "_nr_said", ""):
                    self._nr_said = said     # shadow says what it would do once, not every quarter of an hour
                    report("done", "Network Rail date emails (shadow - nothing sent or changed).", tail(out, 18))
            elif res.get("did"):
                if any(x.startswith(("YES", "NO")) for x in lines):
                    push_panel()              # Network Rail's answer changes what the CTMS to-do will type
                bad = not res.get("ok") or any(x.startswith(("FAIL", "ABORT")) for x in lines)
                report("error" if bad else "done", f"Network Rail date emails: {_nr_headline(lines)}.",
                       tail(out, 18))
        elif key == "rejections":
            if rc == 0:
                push_panel()                  # new no's onto the rejection card - and in front of the dashboard's Auto
        elif key == "inbox_watch":
            if rc == 0:
                push_panel()                  # what's waiting, onto the Dashboard - the bell rings from it
        elif key == "daily_update":
            res = _last_json(out) or {}
            if res.get("summary"):            # the reply was drafted just now
                push_panel()
                report("done", res.get("said", ""), tail(out, 3))
            elif rc != 0 and "couldn't be drafted" in str(res.get("said")):
                if _said_today.get(key) != time.strftime("%Y-%m-%d"):
                    _said_today[key] = time.strftime("%Y-%m-%d")
                    report("error", res["said"] + " The Dashboard's Draft it now tries again.", tail(out, 8))
        elif key == "adhoc_sweep":
            n = 0
            for line in out.splitlines():
                if line.startswith("SWEEP_RESULT removed="):
                    try:
                        n = int(line.split("=")[1].strip())
                    except Exception:
                        n = 0
            if n:
                push_panel()
                # say WHICH ones and why - a pin that vanishes with no
                # explanation is worse than one that lingers. But not over a
                # review that is waiting on you: at a 5-minute cadence this
                # would otherwise wipe a pending batch or email off the
                # dashboard. _adhoc_booked.json still records every removal.
                if not _review_pending():
                    report("done", f"{n} ad hoc(s)/pin(s) booked in - removed from the map.",
                           tail(out, 16))
        elif key == "waitlist_release":
            push_waitlist()
            low = out.lower()
            # closing an entry without sending is the one outcome that takes it
            # off the list for good - always say so
            if any(k in low for k in ("sent:", "missed", "failed", "held -", "skipped (already handled)")):
                report("error" if ("missed" in low or "failed" in low or "held -" in low) else "done",
                       "Wait-list auto-send ran.", tail(out, 14))
        elif key == "chase":
            # say what the automatic chaser did - or, in shadow mode, what it
            # WOULD have done - whenever it touched anyone
            if "SKIP chasers" not in out and any(k in out for k in ("SENT", "WOULD CHASE", "HOLD",
                                                                    "ABORT", "FAIL")):
                bad = "ABORT" in out or "FAIL" in out
                report("error" if bad else "done",
                       "Automatic chasers (shadow - nothing sent)." if "SHADOW" in out
                       else "Automatic chasers ran.", tail(out, 18))



def _mail_answer(cmd):
    """Run one mail command (mail_ops.py, its own process: Outlook's COM stays
    out of this thread) and return (ok, result). The verdict is mail_ops's
    MAIL_RESULT line - no line means it died, which is a failure."""
    try:
        proc = subprocess.run([sys.executable, "mail_ops.py"], cwd=HERE, input=json.dumps(cmd),
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=180, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        out = proc.stdout or ""
    except subprocess.TimeoutExpired:
        return False, {"error": "Outlook took more than 3 minutes - is it frozen?"}
    for line in reversed(out.splitlines()):
        if line.startswith("MAIL_RESULT "):
            try:
                got = json.loads(line[len("MAIL_RESULT "):])
                return bool(got.get("ok")), got.get("result") or {}
            except ValueError:
                break
    return False, {"error": "mail_ops.py gave no answer: " + tail((out or "") + (proc.stderr or ""), 4)}


_mail_job = {"on": ""}      # the work-mail ask mail_worker is answering now: the Toolkit switch's "still finishing"


def _mail_reply(cmd):
    """One work-mail ask answered - or, while the Toolkit switch is off, turned down with Outlook left alone."""
    if toolkit_switch.is_off():
        return False, {"error": toolkit_switch.OFF_SAID}
    _mail_job["on"] = "a work-mail " + str(cmd.get("action") or "ask").replace("_", " ")
    try:
        return _mail_answer(cmd)
    finally:
        _mail_job["on"] = ""


def mail_worker():
    """The cloud's work-mail channel (/api/mail/*): Claude's searches, reads and
    drafts, and the sends Delali approved on the dashboard. A thread of its own
    so a mail look-up never waits behind a ten-minute extract in the main loop."""
    while True:
        try:
            cmd = _req("/api/mail/next?wait=20", timeout=35)
        except urllib.error.HTTPError as e:
            if e.code == 404:          # a dashboard without the mail channel yet
                time.sleep(300)
            else:
                time.sleep(10)
            continue
        except Exception:
            time.sleep(5)
            continue
        if not cmd or not cmd.get("id"):
            continue
        ok, res = _mail_reply(cmd)
        print(f"mail: {cmd.get('action')} #{cmd.get('id')} -> {'ok' if ok else res.get('error', 'failed')}")
        for _ in range(3):
            try:
                _req("/api/mail/result", {"id": cmd["id"], "ok": ok, "result": res}, timeout=30)
                break
            except Exception:
                time.sleep(3)


def _restart_now(bg):
    """The dashboard's Update the home PC asked the agents to start again on the new code, and this one isn't in the
    middle of a timer job: a job left running would be run again by the next agent while the old one still writes."""
    try:
        import home_update
        return home_update.restart_due(STARTED) and (bg is None or bg.running is None)
    except Exception:
        return False


_code = {"at": 0.0, "v": {}}


def _home_code():
    """What the home PC runs - Settings shows it. git looked at once a minute at most."""
    if time.time() - _code["at"] > 60:
        try:
            import home_update
            _code.update(at=time.time(), v=home_update.version())
        except Exception:
            _code.update(at=time.time(), v={})
    return _code["v"]


def _toolkit():
    """The Toolkit switch for the dashboard's panel - and while it is off, what is still finishing on Outlook."""
    try:
        return toolkit_switch.state([(key, args) for key, args, *_ in _bg_jobs()],
                                    [_mail_job["on"]] if _mail_job["on"] else [])
    except Exception:
        return {"on": not toolkit_switch.is_off()}


# the dashboard follows these as runs of its own: told the run is over, or its card says "running" till its time is up
_RUN_ENDS = {"ctms_todo_run": "/api/ctms/todo/ran", "ctms_book": "/api/ctms/book/ran",
             "ctms_book_batch": "/api/ctms/book/ran", "rejection_run": "/api/ctms/rejection/ran",
             "ctms_rail": "/api/ctms/rail/ran", "media_sets": "/api/ctms/book/ran"}


def _toolkit_command(cmd):
    """The Toolkit switch itself - and while it is off, every other command but Update the home PC, turned down and
    said, never left to look like a dead button. -> True when the command was dealt with here."""
    action = (cmd or {}).get("action")
    if action == "set_toolkit":
        if cmd.get("on") is None:
            report("error", "The Toolkit switch's on/off didn't arrive - nothing changed.")
            return True
        try:
            on = toolkit_switch.switch(bool(cmd.get("on")))
        except OSError as e:
            report("error", f"The Toolkit switch could not be changed on the home PC: {e}")
            return True
        push_panel()
        report("done", "Toolkit ON - the home PC is working with Outlook again: replies, chasers, the wait list "
                       "and the live monitor carry on where they left off." if on else
               "Toolkit OFF - nothing on the home PC will touch Outlook until it is turned back on. Anything "
               "already running finishes by itself; the banner says when it has.")
        return True
    if not action or action in toolkit_switch.ALWAYS or not toolkit_switch.is_off():
        return False
    end = _RUN_ENDS.get(action)
    if end and cmd.get("run") is not None:
        try:
            _req(end, {"run": cmd.get("run"), "ok": False, "said": toolkit_switch.OFF_SAID})
        except Exception:
            pass
    report("error", f"Not done ({action}): {toolkit_switch.OFF_SAID}")
    return True


def main():
    _lock = single_instance()   # noqa: F841 - held for process lifetime
    print(f"Agent polling {BASE} every {POLL_SECONDS}s. Ctrl+C to stop.")
    threading.Thread(target=heartbeat, daemon=True).start()
    if not IS_LOCAL:                # work mail rides on the cloud dashboard only
        threading.Thread(target=mail_worker, daemon=True).start()
    report("idle", "Agent connected." + (" The toolkit is switched off - turn it on with the Toolkit switch on "
                                         "the Dashboard." if toolkit_switch.is_off() else ""))
    push_tracker()
    push_waitlist()
    push_panel()
    # The cloud keeps the Files list in MEMORY, so every Railway redeploy wipes
    # it while the generated files still sit in the outbox. Push everything
    # current at startup and re-push periodically (server replaces by name, and
    # the outbox purges at 48h, so this stays a handful of small files). A data
    # push, so it runs on BOTH agents - each fills its own control plane.
    push_new_files({})
    last_files = time.time()
    last_push = time.time()
    last_panel = time.time()
    last_ctms = 0.0
    try:
        pushed_due = os.path.getmtime(PUSH_DUE)
    except OSError:
        pushed_due = 0.0
    try:
        assist_pushed = os.path.getmtime(ASSIST_PUSH_DUE)
    except OSError:
        assist_pushed = 0.0
    judge_proc = None
    work_proc = None
    queue_proc, queue_last = None, 0.0
    plan_proc = None
    bg = None
    if IS_LOCAL:                    # the cloud agent runs no timer jobs
        try:
            bg = BackgroundJobs()
        except Exception as e:
            print(f"background jobs disabled: {e}")
    while True:
        if _restart_now(bg):
            report("idle", "Starting again on the home PC's new code…")
            print("restarting on the new code (home_update)")
            sys.exit(0)             # the supervisor starts this agent again within 20 s
        try:
            cmd = _req("/api/next")
        except Exception:
            time.sleep(POLL_SECONDS)
            continue
        action = cmd.get("action") if cmd else None
        order = (cmd.get("order") or "").strip() if cmd else ""
        try:
            if _toolkit_command(cmd):
                pass                    # the Toolkit switch, or a command it turned down while it is off
            elif action in ("preview", "commit"):
                report("running", f"Running {action}…")
                out = run(["build_drafts.py", action])
                report("done", f"{action} finished.", tail(out))
            elif action == "extract_preview":
                wk = (cmd.get("week") or "").strip().lower()
                if wk in ("next", "after"):
                    label = "week after" if wk == "after" else "next week"
                    report("running", f"Building the {label} batch…")
                    out = run(["build_drafts.py", "week", wk])
                else:
                    report("running", "Building today's extract batch…")
                    out = run(["build_drafts.py", "batch"])
                batch = None
                try:
                    pend = os.path.join(HERE, "_pending_batch.json")
                    if os.path.exists(pend):
                        batch = json.load(open(pend, encoding="utf-8"))
                except Exception:
                    batch = None
                if batch:
                    report("batch_ready",
                           f"Batch ready — {len(batch)} email(s) to review, then send.",
                           tail(out, 30), email=batch)
                else:
                    report("done", "Nothing to send — no Region 2 emails in today's extract.",
                           tail(out, 30))
            elif action == "week_drafts":
                wk = (cmd.get("week") or "next").strip().lower()
                wk = wk if wk in ("next", "after") else "next"
                label = "week after" if wk == "after" else "next week"
                report("running", f"Building {label} drafts…")
                out = run(["build_drafts.py", "week", wk, "commit"])
                report("done", f"{label} drafts created in your DHL Drafts folder.", tail(out, 20))
            elif action == "extract_send":
                sel = (cmd.get("sel") or "all").strip() or "all"
                report("running", "Sending today's extract batch…")
                out = run(["send_order.py", "sendbatch", sel])
                push_tracker()
                ok, n = send_verdict(out)
                # Only discard the prepared batch once it has actually gone.
                # This used to run unconditionally, so a failed send threw away
                # the very thing you would want to retry - the batch was built,
                # reviewed, and then deleted for failing to send.
                if ok:
                    try:
                        os.remove(os.path.join(HERE, "_pending_batch.json"))
                    except Exception:
                        pass
                if ok:
                    report("done", f"Batch sent from your DHL account - {n} email(s).", tail(out, 12))
                else:
                    report("error", "NOTHING SENT - the batch did not go out. See below.", tail(out, 12))
            elif action == "learn_detail":
                # one-click confirm/correct of a parsed delivery detail - the
                # wording is remembered so it's never guessed again
                rid = str(cmd.get("id") or "")
                fld = str(cmd.get("field") or "")
                val = str(cmd.get("value") or "")
                out = run(["phase2.py", "learn", rid, fld, val])
                push_tracker()
                report("done", f"Noted — {fld} = {val}. I'll remember that wording.", tail(out, 6))
            elif action == "rail_plan":
                # a CTMS export arriving here on its own (one taken by hand) is only ever previewed - the card's
                # Export from CTMS sends its own export itself (ctms_rail_job), and the cloud holds that one for it
                mode = "preview" if cmd.get("export") else (cmd.get("mode") or "preview").lower()
                report("running", f"Rail plan — {mode}…")
                try:
                    raw, update, what = rail_plan_input(cmd)
                except ValueError as e:
                    report("error", str(e))
                else:
                    before = snap_outbox()
                    args = (["rail_plan.py", "send", raw]
                            + (["go"] if mode == "send" else [])
                            + (["--update"] if update else []))
                    out = run(args)
                    push_new_files(before)
                    verb = "sent" if mode == "send" else "previewed (nothing sent)"
                    extra = " New manifests are highlighted green." if update else ""
                    report("done", f"Rail plan {verb} from {what} — plans are in Files below.{extra}",
                           tail(out, 34))
            elif action == "order_upload":
                report("running", "Processing order upload…")
                up = None
                try:
                    up = _req("/api/pull_upload")
                except Exception:
                    up = None
                if not up or not up.get("data"):
                    report("error", "No file received — pick the Synergy extract and try again.")
                else:
                    import base64
                    raw = os.path.join(HERE, "_synergy_raw.xlsx")
                    with open(raw, "wb") as f:
                        f.write(base64.b64decode(up["data"]))
                    before = snap_outbox()
                    out = run(["synergy_map.py", raw])
                    push_new_files(before)
                    try:
                        unmatched = json.load(open(os.path.join(HERE, "_synergy_unmatched.json"), encoding="utf-8"))
                    except Exception:
                        unmatched = []
                    if unmatched:
                        report("sites_needed", f"{len(unmatched)} unknown collection site(s) — add their details to finish.",
                               tail(out, 20), email=unmatched)
                    elif _backwards_in(out):
                        report("preview_ready", _backwards_msg(_backwards_in(out)),
                               tail(out, 20), email=_staged_email())
                    else:
                        report("done", "Order upload processed — NR upload CSV is in Files.", tail(out, 20))
                    push_panel()   # surface any delivery-site decisions the mapping raised
            elif action == "resend_files":
                # The cloud holds the Files list in memory, so a restart or a
                # redeploy empties it while every file is still sitting in the
                # outbox here. The 30-minute heal is a long wait when you are
                # after one CSV, so this is the same push on demand.
                report("running", "Re-sending the outbox…")
                push_new_files({})          # {} = nothing seen before, send the lot
                n = len(snap_outbox())
                report("done", f"Re-sent {n} file(s) from the outbox."
                       + (" The cloud keeps the newest 12." if n > 12 else ""))
            elif action == "media_sets":
                # A week of courier runs -> the NR upload CSV, through the Media
                # Sets Input Sheet. Deliberately NOT reported as 'sites_needed'
                # however it goes: that state's Save button posts add_sites,
                # which re-runs the SYNERGY job on a stale _synergy_raw.xlsx.
                report("running", "Processing media sets…")
                up = None
                try:
                    up = _req("/api/pull_upload")
                except Exception:
                    up = None
                if not up or not up.get("data"):
                    report("error", "No file received — pick the weekly courier sheet and try again.")
                else:
                    import base64
                    ext = os.path.splitext(up.get("name") or "")[1].lower()
                    if ext not in (".xlsx", ".xlsm"):
                        ext = ".xlsx"
                    raw = os.path.join(HERE, "_media_raw" + ext)
                    with open(raw, "wb") as f:
                        f.write(base64.b64decode(up["data"]))
                    before = snap_outbox()
                    out = run(["media_sets.py", raw])
                    push_new_files(before)
                    n = back = 0
                    for line in out.splitlines():
                        if line.startswith("MEDIA_RESULT"):
                            for part in line.split():
                                if part.startswith("orders="):
                                    n = int(part.split("=")[1] or 0)
                                elif part.startswith("backwards="):
                                    back = int(part.split("=")[1] or 0)
                    if not n:
                        report("error", "Media sets NOT processed — see below.", tail(out, 24))
                    elif back:
                        # Dates running backwards need answering before any of it
                        # is uploaded. media_sets staged the email that asks, so
                        # hand it to the SAME Review & send panel every other
                        # email goes through - read it, edit it, then send it.
                        email = None
                        try:
                            with open(os.path.join(HERE, "_pending_email.json"), encoding="utf-8") as f:
                                email = json.load(f)
                        except Exception:
                            email = None
                        report("preview_ready",
                               f"{back} run(s) have the delivery BEFORE the collection — "
                               f"check the dates before uploading. The CSV is in Files, "
                               f"but do not upload it until this is answered.",
                               tail(out, 24), email=email)
                    elif "COVER_READY 1" in out:
                        # Clean week: the cover request to Parcel Pass is staged.
                        # Same Review & send panel - read it, then send it.
                        report("preview_ready",
                               f"Media sets processed — {n} order(s), CSV is in Files. "
                               f"A cover request to Parcel Pass is ready below, with the "
                               f"sheet attached.",
                               tail(out, 24), email=_staged_email())
                    else:
                        # the run's own warnings (UNKNOWN regions, over-capacity)
                        # are in the tail - show enough of it
                        report("done", f"Media sets processed — {n} order(s), CSV is in Files.",
                               tail(out, 24))
            elif action == "seasonal":
                # A Seasonal Treatment Order -> the NR upload CSV, plus a cover
                # request to whichever haulier that delivery site is allocated
                # to on the season's allocation sheet. seasonal.py sends
                # nothing; the email lands in the same Review & send panel as
                # every other one.
                report("running", "Processing seasonal treatment order…")
                try:
                    up = _req("/api/pull_upload")
                except Exception:
                    up = None
                if not up or not up.get("data"):
                    report("error", "No file received — pick the Seasonal Treatment Order and try again.")
                else:
                    import base64
                    ext = os.path.splitext(up.get("name") or "")[1].lower()
                    if ext not in (".xlsx", ".xlsm"):
                        ext = ".xlsx"
                    raw = os.path.join(HERE, "_seasonal_raw" + ext)
                    with open(raw, "wb") as f:
                        f.write(base64.b64decode(up["data"]))
                    before = snap_outbox()
                    out = run(["seasonal.py", raw])
                    push_new_files(before)
                    n = hauliers_n = unmatched = 0
                    for line in out.splitlines():
                        if line.startswith("SEASONAL_RESULT"):
                            for part in line.split():
                                if part.startswith("orders="):
                                    n = int(part.split("=")[1] or 0)
                                elif part.startswith("hauliers="):
                                    hauliers_n = int(part.split("=")[1] or 0)
                                elif part.startswith("unmatched="):
                                    unmatched = int(part.split("=")[1] or 0)
                    if not n:
                        report("error", "Seasonal order NOT processed — see below.", tail(out, 24))
                    elif "COVER_READY 1" in out:
                        # Orders with no allocated haulier are ON the CSV but
                        # nobody has been asked to cover them - say so here
                        # rather than let a quiet success imply otherwise.
                        extra = (f" {unmatched} order(s) have no allocated haulier and "
                                 f"nobody has been emailed about them." if unmatched else "")
                        if "TRACKER:" in out:
                            extra += " The tracker is updated and in Files."
                        report("preview_ready",
                               f"Seasonal order processed — {n} order(s), CSV is in Files. "
                               f"Cover request(s) to {hauliers_n} haulier(s) ready below.{extra}",
                               tail(out, 24), email=_staged_email())
                    elif "TEAMS:" in out:
                        # An internal allocation (NOC): no email to review, the
                        # deliverable is text to paste. It needs a state and a
                        # panel of ITS OWN. FlowPanels only renders for
                        # sites_needed / batch_ready / preview_ready, each
                        # gated on a non-empty email list - so reporting this
                        # as plain "done" with no email drew nothing at all,
                        # and a run that had actually worked looked like a
                        # dead card.
                        blocks = _teams_blocks(out)
                        msg = (f"Seasonal order processed — {n} order(s), CSV is in Files. "
                               f"This site is allocated to an internal team, so there is no "
                               f"email — copy the Teams message below."
                               + (" The tracker is updated and in Files."
                                  if "TRACKER:" in out else ""))
                        if blocks:
                            report("teams_ready", msg, tail(out, 30), email=blocks)
                        else:
                            report("done", msg, tail(out, 30))
                    else:
                        report("done",
                               f"Seasonal order processed — {n} order(s), CSV is in Files. "
                               f"No cover request staged — check the allocation below.",
                               tail(out, 24))
            elif action == "add_sites":
                report("running", "Learning new sites & re-processing…")
                sites = cmd.get("sites") or {}
                try:
                    json.dump(sites, open(os.path.join(HERE, "_synergy_newsites.json"), "w", encoding="utf-8"))
                except Exception:
                    pass
                run(["synergy_map.py", "addsites"])
                raw = os.path.join(HERE, "_synergy_raw.xlsx")
                before = snap_outbox()
                out = run(["synergy_map.py", raw]) if os.path.exists(raw) else ""
                push_new_files(before)
                try:
                    unmatched = json.load(open(os.path.join(HERE, "_synergy_unmatched.json"), encoding="utf-8"))
                except Exception:
                    unmatched = []
                if unmatched:
                    report("sites_needed", f"Still {len(unmatched)} unknown site(s) — add the rest.",
                           tail(out, 20), email=unmatched)
                else:
                    report("done", f"Learned {len(sites)} site(s) — order upload re-processed, CSV in Files.", tail(out, 20))
            elif action == "order_preview" and order:
                report("running", f"Finding order {order}…")
                out = run(["send_order.py", order])
                email = None
                try:
                    pend = os.path.join(HERE, "_pending_email.json")
                    if "preview only" in out and os.path.exists(pend):
                        email = json.load(open(pend, encoding="utf-8"))
                except Exception:
                    email = None
                if email:
                    report("preview_ready",
                           f"Preview ready for {order} — edit below if needed, then Send.",
                           out[:4000], email=email)
                else:
                    report("done", f"No email built for {order}.", tail(out, 10))
            elif action == "order_find" and order:
                # Look an order up WITHOUT building or sending anything - for
                # orders emailed by hand, which the toolkit never saw.
                report("running", f"Looking up {order}…")
                out = run_live(["order_pin.py", order],
                               lambda m: report("running", m))
                if "NOT FINISHED" in out:
                    # Cut short, not proved missing - the wording has to keep
                    # those apart or a slow search reads as a wrong answer.
                    report("error", f"Search for {order} was cut short - press "
                           f"Find again to carry on.", tail(out, 6))
                elif "NOT FOUND" in out:
                    report("error", f"{order} is not in the index or any extract.",
                           tail(out, 6))
                else:
                    report("found", f"Found {order} — pin it on the map?", out[:4000])
            elif action == "order_pin" and order:
                track = bool(cmd.get("track"))
                report("running", f"Pinning {order}…")
                args = ["order_pin.py", order, "pin"] + (["track"] if track else [])
                # an order on the booked list by mistake (his 21/12): off it first, or it is never tracked again
                if track and isinstance(cmd.get("data"), dict) and cmd["data"].get("unbook") is True:
                    args.append("unbook")
                out = run_live(args, lambda m: report("running", m))
                n = pinned_count(out)
                push_panel()          # the pin rides on the panel, like the ad hocs
                if n:
                    report("done", f"{order} pinned on the map"
                           + (" and tracked." if "and tracked" in out else
                              ", but NOT tracked - see below." if track else " (map only)."), tail(out, 14))
                    if track:
                        push_tracker()
                else:
                    report("error", f"{order} was NOT pinned - see below.", tail(out, 10))
            elif action == "order_send" and order:
                report("running", f"Sending order {order}…")
                out = run(["send_order.py", order, "send"])
                ok, n = send_verdict(out)
                if ok:
                    report("done", f"Order {order} sent.", tail(out))
                else:
                    report("error", f"Order {order} NOT SENT - see below.", tail(out, 10))
            elif action == "order_send_edited":
                report("running", "Sending (with your edits)…")
                try:
                    pend = os.path.join(HERE, "_pending_email.json")
                    emails = json.load(open(pend, encoding="utf-8"))
                    edits = cmd.get("email") or {}
                    # WHICH staged email. This wrote the edits into emails[0]
                    # and sent the whole file, while the panel showed one email
                    # and asked "Send this email?" - so three staged emails went
                    # out on one click, two of them never displayed.
                    # ...and clamping a missing or stale index to 0 was not a
                    # safe default either. A browser on an older bundle sends
                    # no index at all, so the edits were written onto whatever
                    # happened to sit at the top of the queue: a seasonal cover
                    # request landed on a three-day-old Synergy notice and went
                    # out under the wrong order carrying the wrong sheet.
                    # Cross-check the index against the order and refuse when
                    # they disagree - guessing sends the wrong email to real
                    # hauliers, and the panel says it succeeded.
                    want = str(cmd.get("order") or "").strip()
                    try:
                        idx = int(cmd.get("index"))
                    except (TypeError, ValueError):
                        idx = None

                    def _holds(entry):
                        return bool(want) and want in [
                            str(o).strip() for o in (entry.get("orders") or [])]

                    match = [i for i, en in enumerate(emails) if _holds(en)]
                    agreed = (idx is not None and 0 <= idx < len(emails)
                              and (not want or _holds(emails[idx])))
                    if not agreed:
                        # One unambiguous match by order is as good as an
                        # index; anything else is a guess, so stop.
                        if len(match) == 1:
                            idx = match[0]
                        elif len(emails) == 1:
                            # One staged email is not a guess. An older bundle
                            # sends no index at all, and refusing THAT would
                            # break the everyday case to fix the rare one.
                            idx = 0
                        else:
                            raise ValueError(
                                "could not tell WHICH staged email you meant"
                                + (f" for {want}" if want else "")
                                + f" ({len(emails)} staged, {len(match)} matching)."
                                " Nothing was sent. Reload the page and send it again.")
                    if emails and edits:
                        e = emails[idx]
                        e["to"] = edits.get("to", e["to"])
                        e["cc"] = edits.get("cc", e.get("cc", ""))
                        e["subject"] = edits.get("subject", e["subject"])
                        e["message"] = edits.get("message", e["message"])
                        json.dump(emails, open(pend, "w", encoding="utf-8"), indent=1)
                    out = run(["send_order.py", "sendjson", str(idx)])
                    ok, n = send_verdict(out)
                    if ok:
                        report("done", "Email sent (with your edits).", tail(out))
                    else:
                        report("error", "NOT SENT - see below.", tail(out, 10))
                except Exception as e:
                    report("error", f"Edited send failed: {e}")
            elif action == "discard_pending":
                # Drop a staged email nobody intends to send. Without this the
                # only ways out of the queue were to send it or to edit the
                # json by hand, so unwanted drafts sat there for days and made
                # the panel harder to read than it needed to be.
                pend = os.path.join(HERE, "_pending_email.json")
                try:
                    emails = json.load(open(pend, encoding="utf-8"))
                except Exception:
                    emails = []
                try:
                    idx = int(cmd.get("index", -1))
                except Exception:
                    idx = -1
                if not (0 <= idx < len(emails)):
                    report("error", "That staged email is no longer there - "
                                    "the list has moved on. Reload and try again.")
                else:
                    gone = emails.pop(idx)
                    # Keep a copy. Discarding is one click and an email that
                    # took a whole upload to build should not be unrecoverable.
                    try:
                        binp = os.path.join(HERE, "_pending_discarded.json")
                        old = json.load(open(binp, encoding="utf-8")) if os.path.exists(binp) else []
                        gone["discarded_at"] = time.strftime("%Y-%m-%d %H:%M")
                        old.insert(0, gone)
                        json.dump(old[:40], open(binp, "w", encoding="utf-8"), indent=1)
                    except Exception:
                        pass
                    json.dump(emails, open(pend, "w", encoding="utf-8"), indent=1)
                    left = (f" {len(emails)} still staged." if emails
                            else " Nothing staged now.")
                    report("preview_ready" if emails else "done",
                           f"Discarded: {str(gone.get('subject'))[:60]}.{left}",
                           "", email=emails)
            elif action == "dts" and order:
                report("running", f"Processing DTS {order}…")
                before = snap_outbox()
                out = run(["process_dts.py", order])
                push_new_files(before)
                # process_dts prints NOT FOUND and exits 0 when the reference
                # matches nothing, so a bare "done" claimed success for a run
                # that produced no files at all.
                if "NOT FOUND" in out or "Usage:" in out:
                    report("error", f"DTS {order} not found - nothing produced.", tail(out, 10))
                else:
                    report("done", f"DTS {order} processed - files below and in the outbox.", tail(out, 10))
            elif action == "dts_upload":
                # The DTS itself, dropped on the dashboard. process_dts.py takes
                # a path as readily as a reference, so this is the same job with
                # the mailbox hunt skipped - which is the point when the DTS was
                # forwarded to you, or never came to this mailbox at all.
                report("running", "Processing dropped DTS…")
                up = None
                try:
                    up = _req("/api/pull_upload")
                except Exception:
                    up = None
                if not up or not up.get("data"):
                    report("error", "No file received - pick the DTS and try again.")
                else:
                    import base64
                    ext = os.path.splitext(up.get("name") or "")[1].lower()
                    if ext not in (".pdf", ".xls", ".xlsx"):
                        report("error", f"A DTS is a .pdf, .xls or .xlsx - got '{ext or 'no extension'}'.")
                    else:
                        raw = os.path.join(HERE, "_dts_dropped" + ext)
                        with open(raw, "wb") as f:
                            f.write(base64.b64decode(up["data"]))
                        before = snap_outbox()
                        out = run(["process_dts.py", raw])
                        push_new_files(before)
                        if "CSV  :" in out:
                            report("done", f"DTS processed from {up.get('name') or 'the dropped file'}"
                                   " - files below and in the outbox.", tail(out, 12))
                        else:
                            report("error", "Dropped DTS NOT processed - see below.", tail(out, 12))
            elif action == "form" and order:
                report("running", f"Processing filled form ({order})…")
                before = snap_outbox()
                out = run(["process_form.py", order])
                push_new_files(before)
                if "Nothing written" in out or "INCOMPLETE ORDER" in out or "NOT FOUND" in out:
                    report("error", "Form NOT processed - see below (likely a missing order number).", tail(out, 10))
                elif _backwards_in(out):
                    push_panel()
                    report("preview_ready", _backwards_msg(_backwards_in(out)),
                           tail(out, 14), email=_staged_email())
                else:
                    push_panel()   # the new map record rides on the panel
                    report("done", "Form processed - upload CSV below and in the outbox.", tail(out, 10))
            elif action == "form_upload":
                report("running", "Processing ad hoc form upload…")
                up = None
                try:
                    up = _req("/api/pull_upload")
                except Exception:
                    up = None
                if not up or not up.get("data"):
                    report("error", "No form received — pick the filled haulage request form and try again.")
                else:
                    import base64
                    ext = os.path.splitext(up.get("name") or "")[1].lower()
                    if ext not in (".xlsx", ".xlsm"):
                        ext = ".xlsx"
                    raw = os.path.join(HERE, "_adhoc_form_raw" + ext)
                    with open(raw, "wb") as f:
                        f.write(base64.b64decode(up["data"]))
                    before = snap_outbox()
                    out = run(["process_form.py", raw])
                    push_new_files(before)
                    if "Nothing written" in out or "INCOMPLETE ORDER" in out or "NOT FOUND" in out:
                        report("error", "Form NOT processed - see below (likely a missing order number).", tail(out, 10))
                    else:
                        push_panel()   # the new map record rides on the panel
                        # "map shows the job" used to be unconditional, so a
                        # form refused by the booked-off guard reported exactly
                        # like one that worked. The map is the whole reason for
                        # this upload; claiming it when it did not happen is
                        # worse than saying nothing.
                        if "MAP : NOT on the map" in out or ("SKIP:" in out
                                                             and "MAP : job saved" not in out):
                            report("error",
                                   "Ad hoc processed and the CSV is below - but it is NOT on "
                                   "the map: this job was booked off earlier, so it was "
                                   "refused. Tell me to put it back if that was wrong.",
                                   tail(out, 12))
                        else:
                            report("done", "Ad hoc form processed - CSV below; map shows the job.",
                                   tail(out, 10))
            elif action == "tracker_refresh":
                report("running", "Checking replies…")
                out = run(["phase2.py", "check"])
                if "SKIP phase2" in out:
                    # phase2 waits 30s for a check already running, then says so
                    report("done", "A reply check is already running in the background - "
                           "the tracker will update when it finishes.", tail(out, 4))
                else:
                    report("done", "Replies checked - tracker updated.", tail(out, 6))
            elif action in ("booked_call", "adhoc_booked") and order:
                # ONE path for "this job is booked, take it off", whatever kind
                # of record it is. It used to be two, split by which button the
                # drawer happened to render, and each only knew about its own
                # store: booked_call only ever called tracker.book, so a map PIN
                # (id 'pin|7115301|17/08/2026') was compared against tracker ids
                # ('5033691|15/08/2026') and could never match. Both then
                # reported "done" without looking, so the press produced a green
                # toast and the job stayed put.
                report("running", "Marking booked…")
                removed, where = _book_off(order)
                push_tracker()
                push_panel()
                if removed:
                    try:
                        import metrics
                        metrics.log("booked_removed", id=order, what=", ".join(where))
                    except Exception:
                        pass
                    report("done", f"Booked - removed from {' and '.join(where)}.")
                else:
                    report("error", "NOT removed - nothing on the tracker, the map or "
                           "the pins has that id. If the job was reprocessed since this "
                           "brief was opened the id will have changed: refresh the "
                           "dashboard and press it again.")
            elif action == "booked_sweep":
                # The map's "Check booked in". Same sweep as the 5-minute timer,
                # but the timer is deliberately quiet - it says nothing when it
                # removes nothing, and nothing at all while a review is waiting
                # on the dashboard - so there was no way to ASK the question and
                # get an answer. This always answers, including "none of them".
                report("running", "Checking the map against your sent mail…")
                out = run(["adhoc_booked_sweep.py", "apply"])
                n, answered, checked = 0, False, 0
                for line in out.splitlines():
                    if line.startswith("SWEEP_RESULT removed="):
                        answered = True
                        try:
                            n = int(line.split("=")[1].strip())
                        except Exception:
                            n = 0
                    # "Checking 7 ad hoc(s), 1 pin(s) and 19 tracker delivery(ies)
                    # against the mailbox..." - say HOW MANY were looked at. The
                    # usual answer is that nothing has a manifest yet, and "none
                    # of them" on its own reads like the button did nothing.
                    elif line.startswith("Checking ") and "against the mailbox" in line:
                        checked = sum(int(x) for x in re.findall(r"\d+", line))
                if not answered:
                    # n starts at 0, so a sweep that died - Outlook closed, a COM
                    # error, the run timeout - used to come back as a confident
                    # "nothing to remove". A button whose whole purpose is to
                    # answer a question must never answer it by failing.
                    report("error", "The booked-in check did not finish - is Outlook running "
                           "on the home PC?", tail(out, 16))
                elif n:
                    push_panel()
                    report("done", f"{n} booked in - taken off the map "
                           f"({checked} job(s) checked against your sent mail).",
                           tail(out, 16))
                else:
                    report("done", f"Checked {checked} job(s) against your sent mail: "
                           f"none of them has a manifest yet.", tail(out, 16))
            elif action == "ctms_orders":
                # What the work PC found in CTMS about the map's orders (his ask 01/11): booked ones off the map,
                # dates following CTMS, a Veh Type filled after a call shown ready. ctms_sync.py decides and writes
                # the tracker under its lock; the ad hocs and pins it finds booked go the Booked button's way.
                report("running", "Putting what CTMS says on the map…")
                p = os.path.join(HERE, "_ctms_orders.json")
                with open(p, "w", encoding="utf-8") as f:
                    json.dump(cmd.get("data") or {}, f)
                out = run(["ctms_sync.py", "apply", p])
                res = None
                for line in reversed(out.splitlines()):
                    if line.startswith("{"):
                        try:
                            res = json.loads(line)
                        except ValueError:
                            pass
                        break
                if res is None:
                    report("error", "What CTMS said could not be put on the map.", tail(out, 12))
                else:
                    off = list(res["booked"])
                    for job in res["jobs"]:
                        if _book_off(job)[0]:
                            off.append(str(job).split("|")[1] if "|" in str(job) else str(job))
                    push_tracker()
                    push_panel()
                    ready = sum(1 for v in res["veh"].values() if v)
                    bits = ([f"{len(off)} booked in CTMS - taken off the map ({', '.join(off[:6])})"] if off else []) \
                        + ([f"{len(res['moved'])} date(s) moved to CTMS's"] if res["moved"] else []) \
                        + ([f"{ready} with a Veh Type - ready to book"] if ready else []) \
                        + ([f"{len(res['unknown'])} not in CTMS yet ({', '.join(res['unknown'][:4])})"]
                           if res["unknown"] else []) \
                        + ([f"{len(res['todo_done'])} CTMS to-do item(s) ticked off - CTMS shows them done"]
                           if res.get("todo_done") else []) \
                        + ([f"weight read on {len(res['weight'])} - rigid or artic follows it on the map"]
                           if res.get("weight") else [])
                    report("done", "CTMS looked up: " + ("; ".join(bits) if bits else "nothing has changed") + ".",
                           tail(out, 6))
            elif action == "ctms_todo_answer":
                # his pick from a held item's drop-down on the CTMS page - kept on the item, so the plan stops
                # asking (his 01/11: "tell me exactly what they said ... give me like a drop down menu")
                import ctms_todo
                it = ctms_todo.answer(str(cmd.get("item") or ""), str(cmd.get("field") or ""),
                                      str(cmd.get("value") or ""))
                push_panel()
                report("done" if it else "error",
                       f"Noted: {cmd.get('field')} = {cmd.get('value')}." if it else
                       "That to-do item is no longer open - nothing noted.")
            elif action == "ctms_todo_dismiss":
                # his X on a CTMS to-do item (16/11): off the list, never typed in - one from a site's reply also puts
                # its order back to waiting for the details. todo_dismiss.py takes the tracker's lock, so it runs on
                # its own and lets go when it ends
                try:
                    out = run(["todo_dismiss.py", str(cmd.get("item") or "")], timeout=90)
                except subprocess.TimeoutExpired:
                    out = ""
                res = None
                for line in reversed(out.splitlines()):
                    if line.startswith("{"):
                        try:
                            res = json.loads(line)
                        except ValueError:
                            pass
                        break
                if not isinstance(res, dict):
                    res = {"ok": False, "said": "The to-do item could not be taken off - see the output."}
                if res.get("tracker"):
                    push_tracker()
                push_panel()
                report("done" if res.get("ok") else "error", str(res.get("said") or ""), tail(out, 4))
            elif action == "todo_update":
                # his 10/12 "put the ready to go ctms replies in my to do list": a reply the desk never saw (sent to a
                # colleague's email), its answers read by Claude, onto the CTMS to-do for his Run - nothing typed in
                # CTMS, nothing sent. todo_update.py checks every answer and takes the tracker's lock
                import tempfile
                fd, answers = tempfile.mkstemp(prefix="todo_update_", suffix=".json")
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(cmd.get("data") if isinstance(cmd.get("data"), dict) else {}, f)
                try:
                    out = run(["todo_update.py", answers], timeout=90)
                except subprocess.TimeoutExpired:
                    out = ""
                finally:
                    os.remove(answers)
                res = None
                for line in reversed(out.splitlines()):
                    if line.startswith("{"):
                        try:
                            res = json.loads(line)
                        except ValueError:
                            pass
                        break
                if not isinstance(res, dict):
                    res = {"ok": False, "said": "Not added to the CTMS to-do - see the output."}
                push_panel()
                report("done" if res.get("ok") else "error", str(res.get("said") or ""), tail(out, 4))
            elif action == "ctms_todo_run":
                # the Run button: the ready items typed into CTMS one at a time, each read back (ctms_run.py);
                # the dashboard switched Look mum, no hands on for this run, and switches it off when told it ended
                ids = [str(i) for i in cmd.get("ids") or [] if i][:40]
                report("running", f"Running {len(ids)} CTMS to-do item(s) on the work PC…")
                out = run(["ctms_run.py", "run", "--run", str(cmd.get("run") or "")] + ids, timeout=1800) if ids else ""
                res = None
                for line in reversed(out.splitlines()):
                    if line.startswith("{"):
                        try:
                            res = json.loads(line)
                        except ValueError:
                            pass
                        break
                if res is None:
                    res = {"ok": False, "said": "The run did not finish - see the output.", "results": []}
                try:
                    _req("/api/ctms/todo/ran", {"run": cmd.get("run"), "ok": res["ok"], "said": res["said"],
                                                "results": res["results"], "seconds": res.get("seconds")})
                except Exception:
                    pass
                push_panel()
                push_tracker()
                report("done" if res["ok"] else "error", "CTMS to-do run: " + res["said"] + ".", tail(out, 12))
            elif action == "ctms_book":
                # the order panel's Book: the trips made on the work PC, then what follows them from here - the DigiHaul
                # row, the site's email, off the map (book_run.py). The dashboard switched Look mum, no hands on for it
                job = {k: cmd.get(k) for k in ("record", "orders", "date", "carrier", "haulier", "trailer", "haulage",
                                               "vehicles", "dry", "site_to")}
                report("running", f"Booking {' / '.join(job['orders'] or [])} with {job['carrier']} on the work PC…")
                try:
                    out = run(["book_run.py", "run", json.dumps(job)], timeout=840)
                except subprocess.TimeoutExpired:
                    out = ""
                res = None
                for line in reversed(out.splitlines()):
                    if line.startswith("{"):
                        try:
                            res = json.loads(line)
                        except ValueError:
                            pass
                        break
                if res is None:
                    res = {"ok": False, "said": "The booking did not finish - look at CTMS before pressing it again.",
                           "trips": []}
                try:
                    _req("/api/ctms/book/ran", dict(res, run=cmd.get("run")))
                except Exception:
                    pass
                push_panel()
                push_tracker()
                report("done" if res["ok"] else "error", "Book: " + res["said"], tail(out, 12))
            elif action == "media_sets":
                # the CTMS page's Media sets card (his 11/12): the week's media sets read off the well on Weight = 50
                # against Parcel Pass's prices ('plan'), or booked one after another with their services and one email
                # each to Parcel Pass and the requester at the end ('book') - media_sets_book.py
                mode = "book" if cmd.get("mode") == "book" else "plan"
                report("running", ("Booking" if mode == "book" else "Looking at") + " this week's media sets on the work PC…")
                try:
                    out = run(["media_sets_book.py", mode, "--run", str(cmd.get("run") or "")], timeout=5400)
                except subprocess.TimeoutExpired:
                    out = ""
                res = None
                for line in reversed(out.splitlines()):
                    if line.startswith("{"):
                        try:
                            res = json.loads(line)
                        except ValueError:
                            pass
                        break
                if res is None:
                    res = {"ok": False, "said": "The media sets run did not finish - look at CTMS before pressing it again.",
                           "trips": []}
                try:
                    _req("/api/ctms/book/ran", {"run": cmd.get("run"), "ok": res.get("ok"), "said": res.get("said"),
                                                "trips": res.get("trips") or [], "seconds": res.get("seconds")})
                except Exception:
                    pass
                push_panel()
                report("done" if res.get("ok") else "error", "Media sets: " + str(res.get("said") or ""), tail(out, 12))
            elif action == "ctms_book_batch":
                # Book approved: the orders he ticked, each booked in turn on the work PC through the booking journal,
                # stopping at the first that leaves CTMS needing a look (book_run.py batch). The dashboard switched Look
                # mum, no hands on for the run
                keys = ("record", "orders", "date", "carrier", "haulier", "trailer", "haulage", "vehicles", "site_to")
                jobs = [{k: j.get(k) for k in keys} for j in (cmd.get("jobs") or []) if isinstance(j, dict)][:12]
                report("running", f"Booking {len(jobs)} approved order(s) on the work PC, one after another…")
                try:
                    out = run(["book_run.py", "batch", json.dumps(jobs), "--run", str(cmd.get("run") or "")],
                              timeout=840 * max(1, len(jobs)))
                except subprocess.TimeoutExpired:
                    out = ""
                res = None
                for line in reversed(out.splitlines()):
                    if line.startswith("{"):
                        try:
                            res = json.loads(line)
                        except ValueError:
                            pass
                        break
                if res is None:
                    res = {"ok": False, "said": "The batch did not finish - the Bookings card says what each got to.",
                           "trips": []}
                try:
                    _req("/api/ctms/book/ran", dict(res, run=cmd.get("run")))
                except Exception:
                    pass
                push_panel()
                push_tracker()
                report("done" if res["ok"] else "error", "Book approved: " + res["said"], tail(out, 12))
            elif action == "home_update":
                # Settings > Update the home PC (his ask 03/11): main from GitHub by fast-forward only, refused over
                # hand edits, put back if it won't compile; then both agents start again on it once idle
                report("running", "Updating the home PC's code from GitHub (main)…")
                try:
                    out = run(["home_update.py", "update"], timeout=420)
                except subprocess.TimeoutExpired:
                    out = ""
                res = None
                for line in reversed(out.splitlines()):
                    if line.startswith("{"):
                        try:
                            res = json.loads(line)
                        except ValueError:
                            pass
                        break
                if res is None:
                    res = {"ok": False, "said": "The update didn't finish - nothing is known to have changed.",
                           "changed": []}
                _code["at"] = 0.0
                push_panel()
                report("done" if res["ok"] else "error",
                       "Home PC: " + res["said"] + (" The agents start again on it in a moment." if res.get("changed")
                                                     and res["ok"] else ""), tail(out, 6))
            elif action == "update_draft":
                # the Dashboard's Region 2 Updates card: Draft it now / Draft it again - into Drafts, never sent
                d = cmd.get("data") if isinstance(cmd.get("data"), dict) else {}
                report("running", "Drafting your Region 2 Updates reply…")
                try:
                    out = run(["daily_update.py", "draft"] + (["--force"] if d.get("again") else []), timeout=300)
                except subprocess.TimeoutExpired:
                    out = ""
                res = _last_json(out) or {"ok": False, "said": "The reply didn't finish drafting - look in Drafts "
                                                                "before trying again."}
                push_panel()
                report("done" if res.get("ok") else "error", res.get("said", ""), tail(out, 4))
            elif action == "assist_send":
                # one tap on the Needs-you card (his 24/11 "Alerts + one-tap replies"): the suggested reply - or his edit
                # of it - to all on the email's thread but DHL Road, checked, sent, the email filed as answered. A
                # check that fails leaves it in Drafts. Outlook takes turns with the other jobs
                d = cmd.get("data") if isinstance(cmd.get("data"), dict) else {}
                sid = str(d.get("id") or "")[:20]
                text, tmp = d.get("text"), None
                if isinstance(text, str) and text.strip():
                    import tempfile
                    fd, tmp = tempfile.mkstemp(prefix="_assist_reply_", suffix=".txt", dir=HERE)   # gitignored _*.txt
                    with os.fdopen(fd, "w", encoding="utf-8") as f:
                        f.write(text[:6000])
                try:
                    out = run(["outlook_gate.py", "run", "--wait", "90", "inbox_assist.py", "send", sid]
                              + ([tmp] if tmp else []), timeout=400) if sid else ""
                finally:
                    if tmp:
                        try:
                            os.remove(tmp)
                        except OSError:
                            pass
                res = _last_json(out) or {"ok": False, "said": "Outlook is busy - try again in a minute." if "SKIP " in out
                                          else "The reply didn't finish - look in Drafts before trying again."}
                push_panel()
                report("done" if res.get("ok") else "error", "Inbox: " + res.get("said", ""), tail(out, 3))
            elif action == "assist_deal":
                # Deal with it (his 24/11: "one button that just says either dealt with or deal with it. The deal with
                # it button lets you deal with it"): a ready reply sent (his edit if he made one), a no-action email
                # filed, or the job queued for the background Claude with his note. Outlook's turn is taken inside
                d = cmd.get("data") if isinstance(cmd.get("data"), dict) else {}
                sid = str(d.get("id") or "")[:20]
                tmps, extra = [], []
                import tempfile
                for key, flag in (("text", "--text"), ("note", "--note")):
                    v = d.get(key)
                    if isinstance(v, str) and v.strip():
                        fd, tmp = tempfile.mkstemp(prefix="_assist_" + key + "_", suffix=".txt", dir=HERE)  # gitignored
                        with os.fdopen(fd, "w", encoding="utf-8") as f:
                            f.write(v[:6000])
                        tmps.append(tmp)
                        extra += [flag, tmp]
                if d.get("group"):
                    extra.append("--group")                # the card's Deal with it: every email about the order
                try:
                    out = run(["inbox_assist.py", "deal", sid] + extra, timeout=400) if sid else ""
                finally:
                    for tmp in tmps:
                        try:
                            os.remove(tmp)
                        except OSError:
                            pass
                res = _last_json(out) or {"ok": False, "said": "It didn't finish - look in Drafts before trying again."}
                push_panel()
                report("done" if res.get("ok") else "error", "Inbox: " + res.get("said", ""), tail(out, 3))
            elif action in ("assist_yes", "assist_no"):
                # his one tap on something Deal with it held for his yes: a drafted email sent as it stands, a CTMS
                # change committed (the dashboard switched Look mum, no hands on for it), or left undone
                d = cmd.get("data") if isinstance(cmd.get("data"), dict) else {}
                sid = str(d.get("id") or "")[:20]
                try:
                    n = str(int(d.get("n")))
                except (TypeError, ValueError):
                    n = ""
                if action == "assist_yes":
                    report("running", "Doing what you said yes to…")
                out = run(["inbox_assist.py", action[len("assist_"):], sid, n], timeout=960) if sid and n else ""
                res = _last_json(out) or {"ok": False, "said": "It didn't finish - look before trying again."}
                push_panel()
                report("done" if res.get("ok") else "error", "Inbox: " + res.get("said", ""), tail(out, 3))
            elif action in ("assist_file", "assist_fileall", "assist_putback", "assist_keep", "assist_dealt",
                            "assist_mode", "assist_auto", "assist_list"):
                # the Needs-you card (inbox_assist.py): file one or all it would file, put one back, keep one in the
                # Inbox, dealt with, the off / shadow / live switch, and the auto-answers' own (25/11). Moves take
                # turns with the other Outlook jobs
                d = cmd.get("data") if isinstance(cmd.get("data"), dict) else {}
                sub = action[len("assist_"):]
                arg = str((d.get("mode") if sub in ("mode", "auto") else d.get("id")) or "")[:20]
                args = ["inbox_assist.py", sub] + ([arg] if arg else []) + (
                    ["--group"] if sub == "dealt" and d.get("group") else [])   # a card's Dealt with: the lot (26/11)
                if sub in ("file", "fileall", "putback"):
                    out = run(["outlook_gate.py", "run", "--wait", "90"] + args, timeout=400)
                else:
                    out = run(args, timeout=60)
                res = _last_json(out) or {"ok": False, "said": "Outlook is busy - try again in a minute." if "SKIP " in out
                                          else "The inbox assistant didn't answer - try again."}
                push_panel()
                report("done" if res.get("ok") else "error", "Inbox: " + res.get("said", ""), tail(out, 3))
            elif action in ("push_subscribe", "push_unsubscribe", "push_test"):
                # phone alerts (push_notify.py): turned on or off on a device, or Send a test - the keys and the list of
                # devices live on this PC only
                res = _push_command(action, cmd)
                push_panel()
                report("done" if res.get("ok") else "error", "Phone alerts: " + res.get("said", ""))
            elif action == "inbox_dealt":
                # the inbox card's Dealt with: answered another way (a call, Teams) - it stays off unless they write again
                d = cmd.get("data") if isinstance(cmd.get("data"), dict) else {}
                iid = str(d.get("id") or "")[:20]
                out = run(["inbox_watch.py", "dealt", iid], timeout=60) if iid else ""
                res = _last_json(out) or {"ok": False, "said": "That email couldn't be taken off the list."}
                push_panel()
                report("done" if res.get("ok") else "error", "Emails waiting: " + res.get("said", ""), tail(out, 3))
            elif action == "rejection":
                # the rejection card: a no he was told by phone or Teams (add), his changes (edit), Not needed
                # (drop), the Auto switch - the store changed, nothing sent
                d = cmd.get("data") if isinstance(cmd.get("data"), dict) else {}
                do, rid = str(d.get("do") or ""), str(d.get("id") or "")[:20]
                rec = d.get("rec") if isinstance(d.get("rec"), dict) else {}
                args = (["rejections.py", "add", json.dumps(rec)] if do == "add" else
                        ["rejections.py", "edit", rid, json.dumps(rec)] if do == "edit" and rid else
                        ["rejections.py", "drop", rid] if do == "drop" and rid else
                        ["rejections.py", "auto", "on" if d.get("on") else "off"] if do == "auto" else None)
                out = run(args, timeout=60) if args else ""
                res = _last_json(out) or {"ok": False, "said": "The rejection card's change didn't go through."}
                push_panel()
                report("done" if res.get("ok") else "error", res.get("said", ""), tail(out, 4))
            elif action == "rejection_run":
                # the CTMS page's rejection Send, or the dashboard's Auto: the ready ones filled in and submitted on the
                # work PC one after another, as the to-do's Run goes (rejections.py run). Look mum, no hands was switched
                # on for the run by the dashboard - back as it was once it is told the end
                ids = [str(i) for i in cmd.get("ids") or [] if i][:20]
                report("running", f"Sending {len(ids)} haulier rejection form(s) on the work PC…")
                try:
                    out = run(["rejections.py", "run", "--run", str(cmd.get("run") or "")] + ids,
                              timeout=60 + 240 * max(1, len(ids))) if ids else ""
                except subprocess.TimeoutExpired:
                    out = ""
                res = _last_json(out) or {"ok": False, "results": [],
                                          "said": "the run didn't finish - look at the form on the work PC before "
                                                  "sending again"}
                push_panel()
                try:
                    _req("/api/ctms/rejection/ran", {"run": cmd.get("run"), "ok": bool(res.get("ok")),
                                                     "said": str(res.get("said") or "")[:400],
                                                     "results": res.get("results") or []})
                except Exception:
                    pass
                report("done" if res.get("ok") else "error", "Haulier rejection forms: " + res.get("said", "") + ".",
                       tail(out, 6))
            elif action == "ctms_queue":
                # the CTMS page's CTMS jobs card: a waiting job taken off, or a stopped one run again from where it
                # stopped (his tap, after a look)
                d = cmd.get("data") if isinstance(cmd.get("data"), dict) else {}
                do, jid = str(d.get("do") or ""), str(d.get("id") or "")[:20]
                out = run(["ctms_queue.py", do, jid], timeout=60) if do in ("drop", "again") and jid else ""
                res = _last_json(out) or {"ok": False, "said": "The CTMS queue didn't answer - try again."}
                push_panel()
                report("done" if res.get("ok") else "error", "CTMS jobs: " + res.get("said", ""), tail(out, 3))
            elif action == "book_clear":
                # the Bookings card's Done by hand / Clear: he has looked in CTMS or done the step himself
                d = cmd.get("data") if isinstance(cmd.get("data"), dict) else {}
                key = str(d.get("key") or "")[:200]
                step = str(d.get("step") or "")[:20]
                out = run(["book_run.py", "clear", key] + ([step] if step else []), timeout=60) if key else ""
                push_panel()
                report("done" if '"ok": true' in out else "error",
                       ("Booking: noted - " + (step.replace("_", " ") if step else "cleared") + ".") if '"ok": true' in out
                       else "That booking is no longer on file.", tail(out, 4))
            elif action == "ctms_rail":
                # the Rail plan card's Export from CTMS - with "send", its one go: exported, built and emailed
                ctms_rail_job(cmd)
            elif action == "ask_note":
                # a Teams message to DHL NOC has gone (his 03/11: "you don't note down that I've sent ... a message"):
                # on the brief with the emails Sent Items shows, which it can never see
                import haulier_asks
                haulier_asks.record(cmd.get("orders") or [], cmd.get("name") or "DHL NOC", cmd.get("email") or "", how="teams")
                push_panel()
            elif action == "phone_update" and order:
                # the brief's "Updated over the phone" (his ask 01/11): what the site said on a call, picked from
                # drop-downs - onto the order like a reply, and the order owes CTMS an update from it. phone_update.py
                # takes the tracker's lock, so it runs on its own and lets go when it ends
                import tempfile
                report("running", "Saving what the site said on the phone…")
                fd, answers = tempfile.mkstemp(prefix="phone_update_", suffix=".json")
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(cmd.get("data") if isinstance(cmd.get("data"), dict) else {}, f)
                try:
                    out = run(["phone_update.py", "apply", order, answers], timeout=120)
                except subprocess.TimeoutExpired:
                    out = ""
                finally:
                    os.remove(answers)
                res = None
                for line in reversed(out.splitlines()):
                    if line.startswith("{"):
                        try:
                            res = json.loads(line)
                        except ValueError:
                            pass
                        break
                if res is None:
                    res = {"ok": False, "said": "Not saved - the phone update did not finish; see the output."}
                push_tracker()
                push_panel()
                report("done" if res["ok"] else "error", res["said"], tail(out, 6))
            elif action == "nr_date":
                # the Network Rail team email when a site asks for another day than we offered (his rule 09/11,
                # nr_date.py): data {rid, do: send|yes|no|dismiss|seen|told, to, cc, subject, message}. It takes the
                # tracker's lock itself. Since 25/11 the desk sends and reads the answers by itself (the nr_date timer
                # job); these are his buttons for what it held for him
                import tempfile
                data = cmd.get("data") if isinstance(cmd.get("data"), dict) else {}
                do = str(data.get("do") or "")
                rid = str(data.get("rid") or "")
                args, edits = None, None
                if do == "send":
                    fd, edits = tempfile.mkstemp(prefix="nr_date_", suffix=".json")
                    with os.fdopen(fd, "w", encoding="utf-8") as f:
                        json.dump({k: data.get(k) for k in ("to", "cc", "subject", "message") if k in data}, f)
                    args = ["nr_date.py", "send", rid, edits]
                elif do in ("yes", "no"):
                    args = ["nr_date.py", "answer", rid, do]
                elif do in ("dismiss", "seen", "told"):
                    args = ["nr_date.py", do, rid]
                if not (rid and args):
                    report("error", "Network Rail email: which order, and send / yes / no?")
                else:
                    report("running", {"send": "Emailing Network Rail…", "seen": "Noting it…",
                                       "told": "Noting the site knows…"}.get(do, "Saving Network Rail's answer…"))
                    try:
                        out = run(args, timeout=120)
                    except subprocess.TimeoutExpired:
                        out = ""
                    finally:
                        if edits:
                            os.remove(edits)
                    res = None
                    for line in reversed(out.splitlines()):
                        if line.startswith("{"):
                            try:
                                res = json.loads(line)
                            except ValueError:
                                pass
                            break
                    if res is None:
                        res = {"ok": False, "said": "Network Rail email: it did not finish - see the output."}
                    push_tracker()
                    if do in ("yes", "no"):
                        push_panel()          # their answer changes what the CTMS to-do will type
                    report("done" if res["ok"] else "error", res["said"], tail(out, 6))
            elif action == "haulier_email":
                # cover-request to a haulier from the brief's contact list -
                # user-reviewed text, sent once, never tracker-enrolled
                e = cmd.get("email") or {}
                if not (e.get("to") and e.get("message")):
                    report("error", "Haulier email needs a recipient and a message.")
                else:
                    report("running", f"Emailing {e.get('haulier') or e['to']}…")
                    with open(os.path.join(HERE, "_pending_haulier.json"), "w",
                              encoding="utf-8") as f:
                        json.dump(e, f, indent=1)
                    out = run(["send_order.py", "sendhaulier"])
                    label = ("Alternative-contact request" if e.get("what") == "alt_contact"
                             else "Supplier Queries request" if e.get("what") == "om_alt_contact"
                             else "Cover request")
                    if "sent to" in out:
                        report("done", f"{label} sent to {e.get('haulier') or e['to']}.",
                               tail(out, 4))
                    else:
                        report("error", f"{label} NOT sent - see below.", tail(out, 6))
            elif action == "resend_backlog":
                # emails the tool prepared but never sent. mode 'send' actually
                # sends; anything else is a dry run that only lists them.
                mode = str(cmd.get("mode") or "preview")
                args = ["resend_backlog.py"] + (["send"] if mode == "send" else [])
                report("running", "Checking the unsent backlog…" if mode != "send"
                       else "Sending the backlog…")
                out = run(args)
                push_tracker()
                ok, n = send_verdict(out)
                if mode != "send":
                    report("done", "Backlog checked - nothing sent (dry run).", tail(out, 20))
                elif ok:
                    report("done", f"Backlog sent - {n} email(s).", tail(out, 20))
                else:
                    report("error", "Backlog NOT sent - see below.", tail(out, 20))
            elif action == "run_chasers":
                report("running", "Running chasers (2-business-day follow-ups)…")
                out = run(["phase2.py", "chase", "send"])
                # "0 sent" here is legitimate - nothing may be due. An ABORT is
                # not, and used to read identically on the dashboard.
                if "ABORT" in out or "not found in Outlook" in out:
                    report("error", "Chasers could NOT send - see below.", tail(out, 10))
                elif "SKIP phase2" in out or "another chase run is already in progress" in out:
                    # it did NOT run - must not read as "Chasers run."
                    report("error", "Chasers did NOT run - a reply check or chase is already "
                           "running. Try again in a few minutes.", tail(out, 4))
                else:
                    report("done", "Chasers run.", tail(out, 10))
            elif action == "set_auto_chase" and cmd.get("on") is None:
                # The switch's on/off never arrived (the cloud server used to
                # drop it). Guessing "off" made the switch look broken - it
                # turned follow-ups OFF on every click. Say so and change nothing.
                push_panel()
                report("error", "The Auto follow-ups switch did not say ON or OFF - nothing "
                       "changed. Refresh the page and try again.")
            elif action == "set_auto_chase":
                on = bool(cmd.get("on"))
                now = set_auto_chase(on)
                push_panel()
                report("done", "Automatic follow-ups are now "
                       + ("ON — every 3h (working hours), anyone quiet for 2+ business days "
                          "is chased, at most twice; anyone who has replied anywhere in the "
                          "mailbox is never chased."
                          if now else
                          "OFF — nothing is chased unless you press Run chasers."))
            elif action == "waitlist_release":
                report("running", "Releasing any due wait-list emails…")
                out = run(["waitlist_release.py", "send"])
                push_waitlist()
                low = out.lower()
                if "another wait-list release is already running" in low:
                    # the automatic one is mid-send; this click did NOT run
                    report("done", "The automatic wait-list release is running right now - "
                           "check the wait list again in a minute.", tail(out, 4))
                else:
                    state = "error" if ("missed" in low or "failed" in low) else "done"
                    report(state, "Wait-list release run.", tail(out, 14))
            elif action == "waitlist_address":
                d = cmd.get("data") or {}
                import waitlist
                if waitlist.set_address(d.get("id"), d.get("to")):
                    report("done", f"{d.get('to')} saved. The email goes with the next wait-list send, in working hours"
                                   f" once it is within {waitlist.LEAD_DAYS} days of delivery.")
                else:
                    report("error", f"Not saved - {d.get('to')} isn't one email address, or the order has gone off the "
                                    "wait list.")
                push_waitlist()
                push_panel()
            elif action == "waitlist_dealt_with":
                import waitlist
                if waitlist.dealt_with((cmd.get("data") or {}).get("id")):
                    report("done", "Taken off the wait list - the desk won't email it.")
                else:
                    report("error", "Nothing changed - that order has gone off the list already, or has an address now.")
                push_waitlist()
                push_panel()
            elif action == "waitlist_scan":
                report("running", "Scanning for far-ahead orders to hold…")
                out = run(["build_drafts.py", "waitscan"])
                push_waitlist()
                report("done", "Wait-list scan done.", tail(out, 10))
            elif action == "site_decision":
                d = cmd.get("data") or {}
                site_store().resolve(d.get("raw", ""), d.get("site", ""))
                push_panel()
                report("done", f"Site saved: {d.get('raw')} -> {d.get('site')} (remembered).")
            elif action == "handover_start":
                d = cmd.get("data") or {}
                report("running", "Setting up handover…")
                out = run(["handover_cli.py", "start", str(d.get("days", 5)),
                           str(d.get("cover", "")), "1" if d.get("forward", True) else "0",
                           str(d.get("notes", ""))])
                push_panel()
                report("done" if "SENT handover" in out else "error", tail(out, 5))
            elif action == "handover_stop":
                handover.end(HANDOVER_PATH)
                push_panel()
                report("done", "Handover ended — you're back in charge.")
            elif action:
                # An action this agent has never heard of used to fall straight
                # off the end of the chain: no branch, no report, nothing. The
                # dashboard sat on "queued" until the command expired, which
                # reads exactly like a dead button. It happens for one reason -
                # the dashboard has been redeployed with a new card while this
                # agent is still running older code - so say that, because the
                # fix is to restart the agent.
                report("error", f"This home PC does not know the action '{action}'. "
                       "It is running older code than the dashboard - restart the "
                       "desk (or the agent) and try again.")
        except Exception as e:
            report("error", str(e))
        if action or time.time() - last_push > 60:
            push_tracker()
            push_waitlist()
            last_push = time.time()
        if action or time.time() - last_panel > 30:
            push_panel()   # keep decisions / handover / team fresh on the dashboard
            last_panel = time.time()
        if time.time() - last_files > 1800:   # heal the Files list after a redeploy
            push_new_files({})
            last_files = time.time()
        try:                                   # an ad hoc the monitor put on the map: its CSV and pin go up now
            due = os.path.getmtime(PUSH_DUE)
        except OSError:
            due = 0.0
        if due > pushed_due:
            pushed_due = due
            push_new_files({})
            push_panel()
            last_panel = time.time()
        try:                                   # the Needs-you card changed: up it goes now, not in 30 s
            adue = os.path.getmtime(ASSIST_PUSH_DUE)
        except OSError:
            adue = 0.0
        if adue > assist_pushed:
            assist_pushed = adue
            push_panel()
            last_panel = time.time()
        if IS_LOCAL:                           # Claude reads what the inbox assistant queued (one run at a time)
            try:
                judge_proc = _judge_tick(judge_proc)
            except Exception as e:
                print(f"inbox assistant: {e}")
            try:                               # a "Deal with it" he pressed: the background Claude takes it
                work_proc = _work_tick(work_proc)
            except Exception as e:
                print(f"inbox assistant: {e}")
            try:                               # CTMS jobs, one after another while CTMS is ready (26/11)
                queue_proc, queue_last = _queue_tick(queue_proc, queue_last)
            except Exception as e:
                print(f"CTMS queue: {e}")
            try:                               # what needs him gets its plan made before he taps
                plan_proc = _plan_tick(plan_proc)
            except Exception as e:
                print(f"inbox assistant: {e}")
        if not IS_LOCAL and time.time() - last_ctms > 60:   # CTMS captures come home
            pull_ctms_captures()
            last_ctms = time.time()
        # Background Outlook jobs - see BackgroundJobs. Guarded so that nothing
        # a timer job does can ever take the agent (and the dashboard) down.
        if bg is not None:
            try:
                bg.tick()
            except Exception as e:
                print(f"background jobs: {e}")
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
