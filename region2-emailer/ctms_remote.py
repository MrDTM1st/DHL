"""
CTMS on the work PC, from the home PC - how Claude sees it and works it.

    python ctms_remote.py status                  is the bridge there, may Claude act
    python ctms_remote.py see [--all]             picture with numbers + the numbered list + words
    python ctms_remote.py text                    every word on the screen
    python ctms_remote.py find WORDS              numbered things and lines that mention WORDS
    python ctms_remote.py click N                 click a numbered thing   [--double] [--commit]
    python ctms_remote.py click --at X,Y          ...or a point on the latest picture   [--right]
    python ctms_remote.py type N "text"           replace what is in N     [--enter] [--append] [--commit]
    python ctms_remote.py key Tab|Enter|Escape|ctrl+a|...                  [--commit]
    python ctms_remote.py select N "option"       choose in a dropdown list
    python ctms_remote.py scroll down|up|left|right [--amount PX] [--in N]  |  scroll to N
    python ctms_remote.py hover N
    python ctms_remote.py goto ADDRESS | back | forward | reload           [--commit]
    python ctms_remote.py dialog accept|dismiss [--text T]                 [--commit]
    python ctms_remote.py wait SECONDS  |  wait --for "Saved" [--timeout S]
    python ctms_remote.py tabs  |  tab N
    python ctms_remote.py fields [--all]          CTMS's fields by name, through Java's Access Bridge -
                                                  works with CTMS behind other windows or minimised
    python ctms_remote.py fields-setup            the work PC fetches the 32-bit Python that fields needs
    python ctms_remote.py drag --from X,Y --to X,Y   move a Forms window aside by its title bar
    python ctms_remote.py use ctms|tracker        which window the bridge works: CTMS's, or the DigiHaul
                                                  Job Tracker's page; every start is CTMS. Its tab not the
                                                  selected one: with Claude can act on, Edge brings it up
    python ctms_remote.py teams --to Rich --file MSG.txt --said "Send it" [--orders A,B] [--dry]
                                                  one message to DHL NOC in the work PC's Teams, on his word
                                                  (needs his Look mum, no hands on - never switched on for it)
    python ctms_remote.py teams-read "Pat" [--n 15]   one chat in the work PC's Teams read back, nothing typed -
                                                  Teams marks it read (07/12); a DHL NOC person's chat can open
                                                  by Teams' own link when its list isn't showing
    python ctms_remote.py teams-chats [--unread]  the chat list there, unread ones starred - opens nothing
    python ctms_remote.py steps "click X,Y" "key tab" "type 977.50" "wait 1.5" ...
                                                  run on the work PC in one go, one picture at the end
                                                  (also double/right X,Y, drag X,Y X,Y, paste TEXT)
    python ctms_remote.py paste "MAN-1\\tPASS_DH\\t325\\tDelali\\t\\tY"   rows into the tracker at the
                                                  cursor (\\t cells, \\n rows) - or --file ROWS.txt
    python ctms_remote.py prompt                  the "open or save?" box CTMS's browser puts up after an
                                                  export - its picture, words and buttons
    python ctms_remote.py prompt-press Save       press Save on it (Cancel / Close too - never Open)
    python ctms_remote.py prompt-click --at X,Y   ...or a point on its picture, when it has no buttons to name
    python ctms_remote.py export-fetch [NAME]     the file an export opened in a tab, taken from its address
                                                  into the work PC's Downloads (newest, or the one called NAME);
                                                  then its tab closed and CTMS's brought back - or, with no such
                                                  tab, the export Edge saved into Downloads by itself (18/11)
    python ctms_remote.py export-close            close export tabs left open (they blank CTMS's window)

The CTMS note run (CTMS's own window; each answers with a picture to check):
    python ctms_remote.py orders-page             C-TMS Modules > Order Management > Orders
    python ctms_remote.py order-find 1234567      the order's lines (then double-click -1-1's Status cell)
    python ctms_remote.py order-note " - Emailed DO 28/10"   at the END of Special Instructions
    python ctms_remote.py order-save | order-close
    python ctms_notes.py                          which notes are owed; ctms_notes.py done REF "NOTE"

An upload into CTMS, and the weight after it (CTMS's import reads no weight):
    python ctms_remote.py uploads [TEXT]          the dashboard's CSVs, newest first - the exact name
    python ctms_remote.py import-open             Administration > File Interfaces > Imports, NRHEAVY
    python ctms_remote.py import-file PATH        the CSV's full path on the work PC into Input file
    python ctms_remote.py import-go               Import - then its Yes / Yes / OK, read off the picture
    python ctms_remote.py import-close            the Import card's Close
    python ctms_remote.py import-csv NAME [--commit]   all of it in one go, as the map's Upload does: the CSV
                                                  from the dashboard into Downloads, Imports, NRHEAVY, the path,
                                                  Import, Yes, Yes, the result, OK, Close - without --commit a
                                                  dry run that stops before Import
    python upload_weights.py CSV                  each order's weight in the CSV, or why there isn't one
    python ctms_remote.py order-weight 12         the open order's item weight, typed (check the picture)
    python ctms_remote.py order-weight-save       item Save + Exit, then the order's Save; then order-close
    python ctms_remote.py update [--branch B] [--all]    the work PC pulls new code from GitHub
    python ctms_remote.py engine [status|stop|start|restart]   the toolkit's engine on the work PC (04/12)
    python ctms_remote.py engine log [--job planner_week] [--lines 40]   its own notes read back: when each
                                                  timer job last ran, the Outlook gate's timings, one job's log
    python ctms_remote.py switch NAME on|off [--text T]          one switch file there, e.g. look_only.on off
    python ctms_remote.py preflight               engine_preflight.py on the work PC, its report printed
    python ctms_remote.py autostart on|off        the engine starting at logon on the work PC
    python ctms_remote.py state-fetch             the work PC saves the engine's state zips (collect_state.py
                                                  backup --push) from the dashboard's Files into its toolkit
                                                  folder, for collect_state.py restore there
    python ctms_remote.py shared-folder [FOLDER] [--off] where the work PC files each new upload CSV
    python ctms_remote.py shared-folder [FOLDER] [--off] --rail [--map "master=F; BS=F"]
                                                  ... and each emailed rail plan, into its chain's folder

A booking, from the order well (Planning):
    python ctms_remote.py planning-open           C-TMS Modules > Trip Management > Planning
    python ctms_remote.py planning-save           Planning's Save - after Create Trip, after Accepted
    python ctms_remote.py well [--all]            the order well's rows, read as text (--all: page through)
    python ctms_remote.py well --find REF         page through until that order number turns up
    python ctms_remote.py well --open REF         ... and double-click its row: its order card opens

N is a number from the latest picture. Every action answers with a fresh one,
so the numbers to use next are always the ones just printed.

Anything that would save, book, submit, confirm, send or delete is refused
unless --commit is given, and --commit is only ever given after Delali has
said go in the chat. Looking needs nothing switched on; acting needs "Claude
can act" switched on on the dashboard's CTMS page - which only he can do, and
which this script cannot.

Everything is kept: ctms_remote/latest.jpg is the newest picture, and
ctms_remote/trace/<day>/ keeps every step - the picture, what was on the
screen, what was asked and what happened. That is the record the booking
automation gets written from.

Reads the dashboard's address and the home PC's key from cloud.json, like the
cloud agent (CTMS_DESK_URL / CTMS_DESK_KEY override both). In a Claude cloud
session, with neither, it asks the Railway CLI (RAILWAY_TOKEN) - desk_client.py.

Exit codes: 0 done, 3 not done (refused, or needs his go-ahead), 4 the work
PC did not answer, 5 acting is switched off, 1 anything else.
"""
import argparse
import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "ctms_remote")          # gitignored
STATE = os.path.join(OUT, "state.json")          # the latest picture's snap id
# Small pictures of CTMS's own words (a list item, a label), cut from its screen: a batch's find step clicks
# wherever one appears. CTMS draws in one font, so they match pixel for pixel. UI text only - no order data.
TEMPLATES = os.path.join(HERE, "ctms_templates.json")
NEEDS_SNAP = ("click", "type", "select", "scroll", "hover")


class Stop(Exception):
    def __init__(self, msg, code=1):
        super().__init__(msg)
        self.code = code


def _desk():
    # env, then cloud.json, then the Railway CLI (a cloud session) - desk_client.py
    import desk_client
    try:
        return desk_client.desk()
    except desk_client.NoDesk as e:
        raise Stop(str(e))


BASE, KEY = "", ""


def http(method, path, body=None, timeout=45):
    host = (urlsplit(BASE).hostname or "").lower()
    handlers = [urllib.request.ProxyHandler({})] if host in ("127.0.0.1", "localhost") else []
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"X-Auth": KEY, "Content-Type": "application/json"}, method=method)
    try:
        with urllib.request.build_opener(*handlers).open(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {"error": f"HTTP {e.code}"}
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise Stop(f"Could not reach the dashboard at {BASE}: {getattr(e, 'reason', e)}", 4)


def load_state():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(p):
    os.makedirs(OUT, exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump({"snap": p.get("snap"), "ppc": p.get("ppc"), "url": p.get("url"),
                   "kind": p.get("kind"), "img_w": p.get("img_w"), "img_h": p.get("img_h"),
                   "at": datetime.now().isoformat(timespec="seconds")}, f)


def ask(action, wait_total=90, on_id=None, **args):
    """Send one command to the work PC and wait for its answer: (result, payload). on_id(id) is told the dashboard's
    number for the command as soon as it has one - the booking journal keeps it, so an answer that comes after this
    gives up waiting can still be found (result_of)."""
    body = {k: v for k, v in args.items() if v is not None}
    body["action"] = action
    if action in NEEDS_SNAP and ("ref" in body or "at" in body):
        body["snap"] = load_state().get("snap") or ""
    code, r = http("POST", "/api/ctms/command", body)
    if code == 401:
        raise Stop("The dashboard did not accept the home PC's key (cloud.json / CTMS_DESK_KEY / Railway's AGENT_KEY).")
    if code == 404:
        raise Stop("This dashboard has no CTMS channel yet - it needs redeploying.")
    if code == 409:
        raise Stop(r.get("error") or "Acting is switched off.", 5)
    if code != 200:
        raise Stop(r.get("error") or f"The dashboard answered HTTP {code}.")
    cid = r["id"]
    if on_id is not None:
        try:
            on_id(cid)
        except Exception:
            pass                        # the journal failing to note it must not lose the command
    if not r.get("online"):
        print("(the work PC bridge is offline right now - it gets 60s to check in and pick this up)")
    deadline = time.time() + wait_total
    while True:
        left = deadline - time.time()
        if left <= 0:
            raise Stop("No answer from the work PC in time. It may still have done it - run see "
                       "before trying the same thing again.", 4)
        code, w = http("GET", f"/api/ctms/result?id={cid}&wait={max(1, min(20, int(left)))}", timeout=45)
        if code != 200:
            raise Stop(w.get("error") or f"The dashboard answered HTTP {code}.")
        if w.get("done"):
            return w["result"], w.get("payload")


def result_of(cid):
    """A command's answer if the dashboard still holds it: (result, payload), or (None, None). Asks nothing of the work PC."""
    code, w = http("GET", f"/api/ctms/result?id={int(cid)}&wait=0", timeout=45)
    if code != 200 or not w.get("done"):
        return None, None
    return w["result"], w.get("payload")


def ask_waiting(action, wait_total=90, patience=420, **args):
    """ask, when it's a job that can wait its turn: a command the work PC doesn't pick up in a minute expires unrun, and a
    look-up can have it busy for six. Nothing was done when that comes back, so it's asked again, up to patience seconds."""
    started = time.time()
    while True:
        result, payload = ask(action, wait_total=wait_total, **args)
        if "did not pick this up" not in str(result.get("detail")) or time.time() - started > patience:
            return result, payload


# ---- what gets printed ---------------------------------------------------------
def fmt_el(e):
    s = f"[{e['n']}] {e.get('r', '?')}"
    if e.get("t"):
        s += f"({e['t']})"
    if e.get("l"):
        s += f' "{e["l"]}"'
    elif e.get("id"):
        s += f" #{e['id']}"
    elif e.get("nm"):
        s += f" [name={e['nm']}]"
    if "v" in e:
        s += f' = "{e["v"]}"'
    if "on" in e:
        s += " [x]" if e["on"] else " [ ]"
    if e.get("o"):
        s += "  {" + " | ".join(e["o"][:12]) + (" | ..." if len(e["o"]) > 12 else "") + "}"
    flags = []
    if e.get("c"):
        flags.append("SAVES/SUBMITS - needs his go-ahead")
    if e.get("pw"):
        flags.append("PASSWORD - never typed into")
    for k, word in (("dis", "disabled"), ("ro", "read-only"), ("req", "required")):
        if e.get(k):
            flags.append(word)
    if e.get("f"):
        flags.append("in frame " + e["f"])
    if e.get("off"):
        flags.append(e["off"] + " - not in view")
    href = e.get("href") or ""
    if href and not href.lower().startswith("javascript") and href != "#":
        flags.append("-> " + href[:70])
    return s + ("  (" + "; ".join(flags) + ")" if flags else "")


def _squeeze(text):
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in (text or "").splitlines()]
    out, blank = [], False
    for ln in lines:
        if not ln:
            if not blank and out:
                out.append("")
            blank = True
        else:
            out.append(ln)
            blank = False
    return "\n".join(out).strip()


def _ext(p):
    return ".png" if (p or {}).get("mime") == "image/png" else ".jpg"


def save_picture(p, action):
    if not p.get("img"):
        return None
    raw = base64.b64decode(p["img"])
    os.makedirs(OUT, exist_ok=True)
    latest = os.path.join(OUT, "latest" + _ext(p))
    with open(latest, "wb") as f:
        f.write(raw)
    return latest


def trace(action, args, result, payload):
    """Keep the step: the picture, the screen, what was asked, what happened."""
    try:
        now = datetime.now()
        d = os.path.join(OUT, "trace", now.strftime("%Y-%m-%d"))
        os.makedirs(d, exist_ok=True)
        # no ':' in the name - "steps:steps" on Windows made a hidden stream, not a file (found 30/10)
        stem = os.path.join(d, now.strftime("%H%M%S") + "-" + re.sub(r"[^A-Za-z0-9._-]+", "-", action))
        if payload and payload.get("img"):
            with open(stem + _ext(payload), "wb") as f:
                f.write(base64.b64decode(payload["img"]))
        screen = {k: v for k, v in (payload or {}).items() if k not in ("img", "snaps")}
        if (payload or {}).get("snaps"):
            screen["snaps"] = [s.get("name") for s in payload["snaps"]]
        rec = {"at": now.isoformat(timespec="seconds"), "action": action, "args": args, "result": result,
               "screen": screen}
        with open(stem + ".json", "w", encoding="utf-8") as f:
            json.dump(rec, f, indent=1)
    except Exception as e:
        print(f"(could not keep this step in the trace: {e})")


def print_screen(p, action, full=False, words=2500):
    if p.get("kind") == "prompt":
        # the browser's own "open or save?" box: a picture, and what it says (prompt-click --at X,Y aims on it)
        if p.get("img"):
            save_state(p)
            pic = save_picture(p, action)
            print(f"\nThe browser's box: {p.get('title') or '?'}")
            print(f"Picture: {pic}  ({p.get('img_w')}x{p.get('img_h')}, taken {p.get('how')})")
        for q in p.get("prompts") or []:
            print(f"  {q.get('process')}: '{q.get('title')}'{'' if q.get('foreground') else ' (behind)'}"
                  f"  buttons: {', '.join(q.get('buttons') or []) or '-'}  |  {' / '.join(q.get('words') or [])}")
        print(p.get("note") or "")
        return
    if p.get("kind") == "window":
        # CTMS's own window in his Edge: a picture, read by eye - no numbered list.
        # Saved so a following click --at X,Y knows the picture its X,Y are from.
        save_state(p)
        pic = save_picture(p, action)
        w = p.get("window") or {}
        print(f"\nCTMS's window: {p.get('title') or '?'}  ({w.get('process') or w.get('kind')}, "
              f"{w.get('java', 0)} Java part(s){', in front' if w.get('foreground') else ', behind other windows'})")
        if pic:
            print(f"Picture: {pic}  ({p.get('img_w')}x{p.get('img_h')}, taken {p.get('how')})")
        print(p.get("note") or "")
        return
    if p.get("dialog"):
        d = p["dialog"]
        print(f"\nDIALOG BOX OPEN ({d.get('type')}): \"{d.get('message')}\"")
        print("  -> dialog dismiss, or dialog accept (OK on a confirm needs his go-ahead: --commit)")
    if p.get("note") and not p.get("snap"):
        print(p["note"])
    if not p.get("snap"):
        if p.get("picture_error"):
            print("No picture: " + p["picture_error"])
        return
    save_state(p)
    print(f"\n{p.get('title') or '(no title)'}  |  {p.get('url', '')}")
    pic = save_picture(p, action)
    if pic:
        print(f"Picture: {pic}  ({p.get('img_w')}x{p.get('img_h')}, numbers drawn on)  [{p['snap']}]")
    elif p.get("picture_error"):
        print("No picture: " + p["picture_error"])
    if p.get("sign_in"):
        print("SIGN-IN PAGE: a password box is showing. Delali signs in himself - nothing is "
              "clicked or typed here.")
    if p.get("focus"):
        print("Cursor in: " + p["focus"])
    els = p.get("elements") or []
    inview = [e for e in els if not e.get("off")]
    print(f"\nOn screen ({len(inview)}):")
    for e in (els if full else inview):
        print("  " + fmt_el(e))
    off = [e for e in els if e.get("off")]
    if off and not full:
        counts = {}
        for e in off:
            counts[e["off"]] = counts.get(e["off"], 0) + 1
        print("Not in view: " + ", ".join(f"{n} {w}" for w, n in counts.items())
              + " - scroll, or use the number (it scrolls by itself); see --all lists them.")
    if (p.get("total") or 0) > len(els):
        print(f"({p['total'] - len(els)} more clickable things not listed - the page is crowded)")
    for o in p.get("opaque") or []:
        print(f"A frame the bridge cannot read: {o['frame']} at {o['x']},{o['y']} ({o['w']}x{o['h']} "
              f"page px) - only click --at works inside it.")
    tabs = p.get("tabs") or []
    if len(tabs) > 1:
        print("Tabs: " + "  |  ".join(f"{t['n']}{' (this one)' if t.get('current') else ''}: "
                                      f"{t.get('title', '')[:40]}" for t in tabs))
    text = _squeeze(p.get("text"))
    if text and words:
        print("\nWords on the screen" + (" (start of)" if len(text) > words else "") + ":")
        print(text[:words])


def print_probe(p):
    wins = p.get("windows") or []
    print("\nWindows CTMS could be in:" if wins else "\nNo window CTMS could be in - is CTMS open in Edge?")
    for w in wins:
        ie = (f"  IE content: {w.get('ie')} ({'on show' if w.get('ie_showing') else 'tab not selected'}),"
              if w.get("kind") in ("edge", "ie") else "")
        print(f"  {w.get('title')[:70] or '(no title)'}  [{w.get('kind')}, {w.get('process') or w.get('class')}]"
              f"{ie} Java parts: {w.get('java')} {w.get('java_classes')}"
              + ("  MINIMISED" if w.get("minimized") else "") + ("  in front" if w.get("foreground") else ""))
    j = p.get("java") or {}
    print(f"\nJava on the work PC: {len(j.get('installs') or [])} install(s)")
    for i in j.get("installs") or []:
        print(f"  {i.get('version')} ({i.get('bits')}-bit) {i.get('home')}  jabswitch: "
              f"{'yes' if i.get('jabswitch') else 'no'}; bridge files: {', '.join(i.get('bridge_dlls') or []) or 'none'}"
              + ("; switched on for everyone" if i.get("jre_switch") else ""))
    print(f"Windows' own Access Bridge files: {j.get('system_dlls')}")
    print(f"Access Bridge switched on for this user: {'yes' if j.get('user_switch') else 'no'}")
    print(f"Processes: {p.get('processes')}")
    print(f"Access Bridge, asked live: {json.dumps(p.get('access_bridge') or {})}")


def fmt_field(e):
    s = f"[{e.get('n')}] {e.get('r', '?')}"
    if e.get("nm"):
        s += f' "{e["nm"]}"'
    if e.get("secret"):
        s += " = (withheld)"
    elif "v" in e:
        s += f" = {e['v']!r}"
    if e.get("st"):
        s += f"  ({', '.join(e['st'])})"
    return s


def print_fields(p, full=False):
    """CTMS's fields as the Access Bridge read them - and kept whole in ctms_remote/latest_fields.json."""
    els = p.get("elements") or []
    wins = {w.get("w"): w for w in p.get("windows") or []}
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "latest_fields.json"), "w", encoding="utf-8") as f:
        json.dump(p, f, indent=1)
    print(f"\n{len(els)} thing(s) in {len(wins)} Java window(s) - Java {p.get('java') or '?'}, "
          f"read in {p.get('took', '?')}s" + ("  CUT SHORT" if p.get("cut") else ""))
    cur = next((e for e in els if e.get("n") == p.get("focus")), None)
    print("Cursor: " + (fmt_field(cur) if cur else "no field reports it (CTMS is not the active window?)"))
    shown = els if full else els[:300]
    w = None
    for e in shown:
        if e.get("w") != w:
            w = e.get("w")
            win = wins.get(w) or {}
            print(f"-- window {w}: {win.get('title') or '(no title)'} [{win.get('class', '')}]")
        print("  " + "  " * min(int(e.get("lv") or 0), 10) + fmt_field(e))
    if len(els) > len(shown):
        print(f"  ... {len(els) - len(shown)} more - fields --all, or ctms_remote/latest_fields.json")


def report(action, args, result, payload, full=False, words=2500):
    trace(action, args, result, payload)
    print(("DONE  " if result.get("ok") else "NOT DONE  ") + str(result.get("detail") or ""))
    if payload and payload.get("needs_commit"):
        print("  -> ask Delali first. If he says go, run the same command again with --commit.")
    if payload:
        if payload.get("tabs") and not payload.get("snap") and action == "tabs":
            for t in payload["tabs"]:
                print(f"  {t['n']}{' *' if t.get('current') else '  '} {t.get('title', '')}  |  {t.get('url', '')}")
        print_screen(payload, action, full=full, words=words)
    return 0 if result.get("ok") else 3


# ---- the commands ------------------------------------------------------------------
def cmd_uploads(text=""):
    """The dashboard's CSVs, newest first - the exact name of the one to import. The
    work PC's browser saves a download under that same name in its Downloads folder."""
    code, body = http("GET", "/api/files")
    if code == 401:
        raise Stop("The dashboard did not accept the home PC's key (cloud.json / CTMS_DESK_KEY / Railway's AGENT_KEY).")
    if code != 200:
        raise Stop(f"The dashboard would not list its files ({code}: {body.get('error', '')}).")
    want = str(text or "").lower()
    rows = [f for f in body.get("files") or []
            if str(f.get("name", "")).lower().endswith(".csv") and want in str(f.get("name", "")).lower()]
    for f in rows[:20]:
        print(f"{f.get('at', '?'):>11}  {f.get('size', '?'):>7}  {f['name']}")
    print(f"({len(rows)} CSV{'' if len(rows) == 1 else 's'}{' matching ' + repr(text) if text else ''})")
    return 0


def cmd_status(_a):
    code, st = http("GET", "/api/ctms/status")
    if code == 401:
        raise Stop("The dashboard did not accept the home PC's key (cloud.json / CTMS_DESK_KEY / Railway's AGENT_KEY).")
    if code == 404:
        raise Stop("This dashboard has no CTMS channel yet - it needs redeploying.")
    s, c = st.get("state") or {}, st.get("control") or {}
    if not st.get("online"):
        seen = st.get("seen_ago")
        print("Work PC bridge: OFFLINE" + (f" (last seen {seen}s ago)" if seen is not None else " (never seen)"))
    else:
        print(f"Work PC bridge: online - {s.get('machine', '?')}, {s.get('browser', '?')}")
    win = s.get("window") or {}
    if s.get("target") == "page":
        print("Working: the DigiHaul Job Tracker (use ctms to go back to CTMS)")
    elif s.get("target") == "form":
        print("Working: the Haulier Rejection Form (use ctms to go back to CTMS)")
    if s.get("view") == "window":
        print(f"CTMS: its own window{' in Edge' if win.get('kind') == 'edge' else ''} - {win.get('title') or '?'}"
              + (" (MINIMISED - cannot be pictured)" if win.get("minimized") else "")
              + (", in front" if win.get("foreground") else ", behind other windows"))
    else:
        print("CTMS tab: " + (f"{s.get('tab_title') or '?'}  |  {s.get('tab_url', '')}" if s.get("attached")
                              else (s.get("error") or "none attached")))
    if isinstance(s.get("idle"), int) and s["idle"] >= 0 and st.get("online"):
        print(f"Work PC last used: {s['idle']}s before its last check-in")
    if s.get("dialog"):
        print("DIALOG BOX OPEN: " + s["dialog"])
    allowed = s.get("control")
    if c.get("armed"):
        print(f"Claude can act: ON - {c['left'] // 60} min {c['left'] % 60}s left"
              + ("" if allowed is not False else " (but the work PC is observe only)"))
    else:
        print("Claude can act: off (look only) - Delali switches it on from the dashboard's CTMS page")
    if allowed is False:
        print("Work PC setting: observe only (python ctms_bridge.py --allow-control on the work PC to allow acting)")
    print("Bridge code: " + (s.get("code") or "not known until its first remote update")
          + (f", v{s['version']}" if s.get("version") else "")
          + (f", since {s['code_at']}" if s.get("code_at") else ""))
    if s.get("rolled_back"):
        print("ROLLED BACK: " + s["rolled_back"])
    f = s.get("filing") or {}
    if f.get("on") or f.get("rail"):
        what = " and ".join(w for k, w in (("on", "the upload CSVs"), ("rail", "the rail plans")) if f.get(k))
        print("Shared folder: " + (f"NOT FILING - {f['error']}" if f.get("error") else f"filing {what}")
              + (f" (last in: {f['last']} at {f['at']})" if f.get("last") else ""))
    if st.get("running"):
        r = st["running"]
        print(f"Doing now: {r['action']} ({r.get('age', 0)}s)")
    for r in (st.get("results") or [])[:6]:
        who = {"home PC": "Claude", "dashboard": "dash"}.get(r.get("by"), r.get("by") or "")
        print(f"  {r.get('at')} {'ok ' if r.get('ok') else 'NO '} {who:6} {r.get('action', ''):8} {str(r.get('detail'))[:110]}")
    return 0


def _ref(v):
    try:
        return int(str(v).strip("[]"))
    except ValueError:
        raise Stop(f"'{v}' is not a number from the picture.")


def _xy(text, flag):
    try:
        x, y = (float(v) for v in str(text).split(","))
        return x, y
    except ValueError:
        raise Stop(f"{flag} takes X,Y - a point on the latest picture, e.g. {flag} 640,300")


def _window_point(x, y):
    """A point read off the latest picture of CTMS's own window, as the fraction the
    bridge takes - so it lands right even if the window has moved or resized since."""
    st = load_state()
    iw, ih = st.get("img_w") or 0, st.get("img_h") or 0
    if st.get("kind") != "window" or not (iw and ih):
        raise Stop("Take a picture of CTMS's window first (see), then aim at a point on it.")
    return [max(0.0, min(1.0, x / iw)), max(0.0, min(1.0, y / ih))]


def _prompt_point(x, y):
    """A point read off the latest picture of the browser's box (prompt), as the fraction the bridge takes."""
    st = load_state()
    iw, ih = st.get("img_w") or 0, st.get("img_h") or 0
    if st.get("kind") != "prompt" or not (iw and ih):
        raise Stop("Take a picture of the browser's box first (prompt), then aim at a point on it.")
    return [max(0.0, min(1.0, x / iw)), max(0.0, min(1.0, y / ih))]


# ---- the CTMS note run, one fixed step-sequence at a time ---------------------------
# Where things are on CTMS's screens, in pixels of the work PC's picture. Forms lays its
# windows out at fixed positions from the top left, so these hold until someone moves a
# window - and every sequence answers with a picture, so a moved one is seen before the
# next sequence types anything. Calibrated on the live screens 29/10.
CTMS_AT = {
    "menu_modules": (121, 37), "menu_order_mgmt": (135, 63), "menu_orders": (240, 67),
    "search_clear": (626, 226), "search_custref": (728, 123), "search_refresh": (742, 226),
    "si_end": (1200, 682), "order_save": (337, 733), "order_close": (424, 733),
    # Administration > File Interfaces > Imports, and the Import card (File Type's list
    # opens downward from AUTO, so NRHEAVY_Order_Import is its second line)
    "menu_admin": (230, 37), "menu_file_ifaces": (231, 159), "menu_imports": (362, 163),
    "imp_type_arrow": (575, 226), "imp_type_nrheavy": (217, 251), "imp_file": (357, 267),
    "imp_import": (405, 438), "imp_close": (1030, 139),
    # an open order's Order Items tab and its "Create, Edit or Delete Order Item" box
    "items_tab": (136, 187), "item_edit": (200, 525), "item_weight": (182, 405),
    "item_save": (182, 499), "item_exit": (663, 499),
    # C-TMS Modules > Trip Management > Planning, and Planning's own Save (29/10)
    "menu_trip_mgmt": (128, 87), "menu_planning": (249, 258), "planning_save": (1337, 98),
}


def _at(name):
    return {"at_px": CTMS_AT[name]}


def _search_ref(order):
    """What goes in Order Search's Customer Ref box, ahead of the %. An NR order is
    searched by its 7-digit base so every line comes back (1234567-1-1 -> 1234567).
    Any other ref - an ad hoc's AH01/01/2026/AB-CD, a DTS's - goes in whole: cut at
    its first dash, it would bring back every other job sharing the front of it."""
    order = str(order).strip()
    m = re.fullmatch(r"(\d{7})(?:-\d+)*", order)
    return m.group(1) if m else order


RUN_STEPS = {
    # Order Management > Orders: the Order Summary page with its Order Search card
    "orders-page": lambda a: [("click", _at("menu_modules")), ("click", _at("menu_order_mgmt")),
                              ("click", _at("menu_orders")), ("wait", {"seconds": 8})],
    # the order's lines, by customer ref with a % (all its lines come back - NOT in line
    # order, so pick the -1-1 row off the picture and double-click its Status cell).
    # The card's Clear empties the results, not the Customer Ref box - so select the box's
    # text (Home, then Shift+End) and let the new ref replace it, rather than appending.
    "order-find": lambda a: [("click", _at("search_custref")), ("key", {"key": "home"}),
                             ("key", {"key": "shift+end"}),
                             ("type", {"text": _search_ref(a.order) + "%"}),
                             ("click", _at("search_refresh")), ("wait", {"seconds": 4})],
    # the contact note at the END of Special Instructions on the open order: the box's bottom right, then Ctrl+End -
    # End alone stops at the end of the line clicked, and a long one wraps (02/11 6055818's landed mid-text)
    "order-note": lambda a: [("click", _at("si_end")), ("key", {"key": "ctrl+end"}), ("type", {"text": a.note})],
    "order-save": lambda a: [("click", _at("order_save")), ("wait", {"seconds": 3})],
    "order-close": lambda a: [("click", _at("order_close")), ("wait", {"seconds": 2})],
    # Administration > File Interfaces > Imports with File Type NRHEAVY_Order_Import.
    # Picking it fills Input file with a default c:\temp path - never import that;
    # import-file replaces it.
    "import-open": lambda a: [("click", _at("menu_admin")), ("click", _at("menu_file_ifaces")),
                              ("click", _at("menu_imports")), ("wait", {"seconds": 8}),
                              ("click", _at("imp_type_arrow")), ("wait", {"seconds": 1}),
                              ("click", _at("imp_type_nrheavy")), ("wait", {"seconds": 2})],
    # the CSV's full path, typed. Browse opens a file window outside CTMS that Claude
    # can neither see nor click, and a typed path imports just the same (29/10).
    "import-file": lambda a: [("click", _at("imp_file")), ("key", {"key": "home"}),
                              ("key", {"key": "shift+end"}), ("type", {"text": a.path})],
    # Import. CTMS then asks twice - send the file to the server? import it now? - and
    # reports how many lines went in. Each answer sits where its message puts it, so
    # they are read off the picture and clicked one at a time, never blind.
    "import-go": lambda a: [("click", _at("imp_import")), ("wait", {"seconds": 4})],
    "import-close": lambda a: [("click", _at("imp_close")), ("wait", {"seconds": 2})],
    # The weight on the open order's item. CTMS's import reads no weight, so an order
    # comes in at its quantity (upload_weights says what it should be). Typed only -
    # the picture is checked before order-weight-save.
    "order-weight": lambda a: [("click", _at("items_tab")), ("wait", {"seconds": 2}),
                               ("click", _at("item_edit")), ("wait", {"seconds": 3}),
                               ("click", _at("item_weight")), ("key", {"key": "home"}),
                               ("key", {"key": "shift+end"}), ("type", {"text": str(a.kg)})],
    # Save and Exit the item box, then Save the order: its Planned line and total follow
    # the item. order-close after - no discard prompt means it saved.
    # Trip Management > Planning - the order well, the manifest tree, Create New Trip (closing the
    # Orders page closes Planning too, 29/10)
    "planning-open": lambda a: [("click", _at("menu_modules")), ("click", _at("menu_trip_mgmt")),
                                ("click", _at("menu_planning")), ("wait", {"seconds": 8})],
    # Planning's Save: after Create Trip, and after Set Status > Accepted
    "planning-save": lambda a: [("click", _at("planning_save")), ("wait", {"seconds": 4})],
    "order-weight-save": lambda a: [("click", _at("item_save")), ("wait", {"seconds": 3}),
                                    ("click", _at("item_exit")), ("wait", {"seconds": 2}),
                                    ("click", _at("order_save")), ("wait", {"seconds": 3})],
}


# ---- the fast recipes: a whole job as ONE batch, with no picture in between ---------------------
# Points are on the pictures measured 29-30/10 (the menu bar's bottom row at 50); the batch's anchor moves
# them to wherever CTMS sits now, so a scrolled page no longer sends a click astray (30/10). A step that waits
# on CTMS waits for the part of the screen its answer lands in to change, then for the screen to hold still -
# so nothing is clicked before the window it belongs to is up, and nothing waits longer than CTMS takes.
# Each recipe keeps small snaps of what it did; the save is a separate recipe, run once they have been read.
def _when(text, flag):
    """(from date, from time, to date, to time) from "DD/MM/YY HH:MM-HH:MM" or "DD/MM/YY HH:MM-DD/MM/YY HH:MM"."""
    m = re.fullmatch(r"\s*(\d{2}/\d{2}/\d{2})\s+(\d{1,2}:\d{2})\s*-\s*(?:(\d{2}/\d{2}/\d{2})\s+)?(\d{1,2}:\d{2})\s*",
                     text or "")
    if not m:
        raise Stop(f'{flag} takes "DD/MM/YY HH:MM-HH:MM", or "DD/MM/YY HH:MM-DD/MM/YY HH:MM" past midnight.')
    d1, t1, d2, t2 = m.groups()
    return d1, t1.zfill(5), d2 or d1, t2.zfill(5)


def load_templates():
    try:
        with open(TEMPLATES, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def cut_template(name, box, src=None):
    """Keep part of a picture of CTMS (the latest one, or a snap) as a template - X0,Y0,X1,Y1 in that picture's
    own pixels. Only ever CTMS's own words: a list item, a label - never an order's data."""
    try:
        from PIL import Image
    except ImportError:
        raise Stop("Cutting a template needs Pillow on this PC (pip install pillow).")
    if not re.fullmatch(r"[A-Za-z0-9._()-]{1,40}", name or ""):
        raise Stop("A template's name is letters, digits and . _ ( ) - only.")
    im = Image.open(src or os.path.join(OUT, "latest.png")).convert("RGB").crop(tuple(int(v) for v in box))
    w, h = im.size
    if not (0 < w <= 400 and 0 < h <= 200):
        raise Stop("A template is a small part of the screen - at most 400 x 200.")
    t = load_templates()
    t[name] = {"w": w, "h": h, "rgb": base64.b64encode(im.tobytes()).decode()}
    with open(TEMPLATES, "w", encoding="utf-8") as f:
        json.dump(t, f, indent=1, sort_keys=True)
    return w, h


# Vehicle types: the template of each one's line in an order's Veh Type list, and how many presses of the list's
# down arrow (after its thumb is dragged up the list) bring that line into view - found live 29-30/10.
# The only vehicles an update picks (his rule 01/11): "the vehicle tab, we don't use that rigid Moffett thing ...
# We just use the 40-foot rigid" - a HIAB or a Moffett goes in Services, never in the vehicle - and the 60ft and 80ft
# artics long rails need, and the stoneblowers' rigid tipper (02/11). The list is scrolled
# from an EMPTY box, where it opens at its end; on a filled box it opens at its own value and the downs land elsewhere
# (6055920, 01/11) - so the CTMS to-do run reads the box first (ctms_run.veh_now) and leaves a set one alone.
VEH = {"rigid": ("veh-rigid-40ft", 20), "artic": ("veh-artic-40ft-flatbed", 6), "60ft": ("veh-artic-60ft", 6),
       "80ft": ("veh-artic-80ft", 9), "tipper": ("veh-tipper-26ft-8x4", 6)}
SERVICE_ROW_Y = 295            # the Services grid's first row; each next row 23 px lower
# Where the Order Search card shows, and the box CTMS asks "Change schedule to: <yymmdd>?" in (31/10).
CARD_BOX = "430,50,830,270"
SCHEDULE_ASK_BOX = "790,370,1100,530"


def order_update_items(a, card_open=False):
    """Open an order by its whole customer ref and put the site's details in - collection and delivery times,
    the Order Comments (replaced whole), services off and on, the vehicle - keeping a snap of each part. Does NOT
    save (order-save-close does, once the snaps have been read). `card_open`: the Order Search card is up
    already, left from a search before - CTMS's menu does nothing then, so the run starts at the card."""
    comments = getattr(a, "comments", None)
    adds = [s.strip().upper() for s in (getattr(a, "add_service", None) or [])]
    removes = sorted({int(r) for r in (getattr(a, "remove_service_row", None) or [])}, reverse=True)
    veh = (getattr(a, "veh", None) or "").lower()
    if comments and "," in comments:
        raise Stop("No commas in CTMS comments - his habit (30/10): ' - ' between the parts.")
    if veh and veh not in VEH:
        raise Stop(f"--veh is one of {', '.join(VEH)}.")
    if veh in ("rigid", "tipper") and ("REAR STEER" in adds or "rear steer" in (comments or "").lower()):
        raise Stop("A rigid never needs rear steer (his rule 30/10) - leave it out of the comments and services.")
    if getattr(a, "ballast", False) and "PTS" in adds:
        raise Stop("A ballast order never gets PTS, whatever the site said (his rule 30/10) - leave it off.")
    if any(s.startswith("STOR") for s in adds) and getattr(a, "collect", None) and getattr(a, "deliver", None) \
            and _when(a.collect, "--collect")[0] == _when(a.deliver, "--deliver")[0]:
        raise Stop("Storage is for a load collected before its delivery day - this one is collected and delivered "
                   "the same day (the AP06-B clean up sent eleven of those back). Leave it off.")
    items = ["anchor",
             # an empty bit of the menu bar first: the first click after CTMS comes to the front only gives
             # its Java the focus, and it closes any menu left open (30/10)
             "click 1000,37 after=0.4"]
    if not card_open:
        # C-TMS Modules > Order Management > Orders brings up Order Summary (or does nothing when it is up
        # already) - so wait for ITS Search button to show, whichever, and press it for the card. Each menu click
        # waits for its dropdown to draw - Java's menus take longer than 0.3 s (30/10)
        items += ["click 121,36 react box=60,45,300,150 quiet=0.2 timeout=5",
                  "click 135,63 react box=280,50,460,170 quiet=0.2 timeout=5",
                  "click 245,67 after=0.3",
                  "anchor window",              # CTMS's own area can scroll its windows (8 px, 30/10)
                  "find os-search click react box=300,600,500,680 timeout=25"]
    items += ["anchor window",
              # the card, known by its labels: its Customer Ref box is white, light cyan with the focus - or blue,
              # the last search's ref still in it highlighted (31/10), so the box's colour can't say it is up
              f"find os-card box={CARD_BOX} timeout=12",
              # the order by its whole customer ref: Clear empties the last search; the one line comes back alone
              "click 626,226 after=0.4",
              "click 728,122 after=0.15", "key home after=0.05", "key shift+end after=0.05", f"type {a.order}",
              "click 742,226 react box=30,228,395,250 timeout=20",
              # the card closed BEFORE the order opens: left open it sits over the order's tabs (30/10)
              "click 509,226 after=0.5",
              "double 267,238 react box=20,121,1250,171 timeout=20",
              "anchor window",
              "snap order 15,120,1255,166"]
    for flag, val, y in (("--collect", getattr(a, "collect", None), 357), ("--deliver", getattr(a, "deliver", None), 380)):
        if val:
            for x, v in zip((185, 250, 333, 398), _when(val, flag)):
                items += [f"click {x},{y} after=0.15", "key home after=0.05", "key shift+end after=0.05", f"type {v}"]
    items.append("snap times 15,345,520,392")
    if comments:
        # where he reads them (his correction 30/10): LOC Detail > Comments > the DELIVER side's Edit - an
        # "Order Information" box whose first line takes them, saved by its own Save. Only there: Add Detail's
        # Order Comments is not needed ("it makes it slightly quicker for you").
        items += ["click 365,187 react box=20,200,1250,700 timeout=10",            # LOC Detail tab
                  "click 180,643 after=0.6",                                        # its Comments sub-tab
                  "click 1080,676 react timeout=10",                                # Edit, deliver side
                  "click 575,258 after=0.3", "key home after=0.05", "key shift+end after=0.05", f"type {comments}",
                  "snap loc-box 230,220,925,300",                                   # the whole line, as typed
                  "click 470,578 react timeout=10",                                 # the box's Save
                  "snap loc-comments 30,625,1160,705"]
    if adds or removes:
        items.append("click 750,186 react box=20,200,1250,700 timeout=10")      # Services tab
        for row in removes:                                                        # bottom first: rows move up
            items += [f"click 174,{SERVICE_ROW_Y + 23 * (row - 1)} after=0.2",
                      "click 734,648 react timeout=8"]                            # Delete
        for code in adds:
            code, _, qty = code.partition(":")                                     # "STORAGE:2" - a quantity of its own
            items += ["click 378,648 react box=100,270,1100,600 timeout=8",        # New: a blank row, in Service Id
                      f"type {code}", "key tab react timeout=8",                   # CTMS fills its name and value
                      f"type {qty or 1}", "key tab after=0.2"]                     # Qty, 1 unless given
        items.append("snap services 90,250,1150,420")
    if veh:
        name, downs = VEH[veh]
        items += ["click 57,187 react box=20,200,1250,700 timeout=10",            # Detail tab
                  "click 1212,310 react timeout=8",                                # the Veh Type list opens
                  "drag 1195,299 1195,228 after=0.4"]
        items += ["click 1195,312 after=0.08"] * downs
        items += [f"find {name} click react box=880,100,1235,330 timeout=3", "snap vehtype 900,295,1240,325"]
    return items


def order_save_close():
    """The open order's Save, then Close. A delivery moved to another day makes the Save ask "Change schedule to:
    <yymmdd>?" - answered OK, the schedule following the delivery date (the recipe used to stop under it, 31/10). A plain save CTMS answers by moving the cursor (no message), and a Close with no 'discard your
    changes?' box means it saved. One line in the run log, however many batches it took."""
    name, started = "order-save-close", time.time()
    rc, result, _ = _send(name, parse_steps(["anchor", "click 1000,37 after=0.4",    # a first click only focuses Java
                                             "anchor window", "click 337,733 react quiet=1 timeout=15"]))
    if rc == 0 and _on_screen("schedule-ask", SCHEDULE_ASK_BOX, timeout=1.5):
        rc, result, _ = _send(name, parse_steps(["anchor", "anchor window", f"snap ask {SCHEDULE_ASK_BOX}",
                                                 "click 952,505 react timeout=15"]))      # its OK
    if rc == 0:
        rc, result, _ = _send(name, parse_steps(["anchor", "click 1000,37 after=0.4", "anchor window",
                                                 "snap saved 15,120,1215,420", "click 424,733 react timeout=15",
                                                 "snap closed 15,100,1215,400"]))
    _log_run(name, None, result, round(time.time() - started, 1))
    return rc


def _on_screen(name, box, timeout=0.0):
    """Whether a template shows in that part of CTMS's screen - one look, or a short wait; neither printed nor
    logged, and marked "look" so the dashboard's Activity doesn't show a plain "no" as something that went wrong (his
    02/11: "you said something about the OS card not being where it should be"). How a recipe picks its way, where a
    batch only ever runs straight through."""
    result, _ = ask("steps", wait_total=60, look=True,
                    steps=parse_steps(["anchor", "anchor window", f"find {name} box={box} timeout={timeout:g}"]))
    return bool(result.get("ok"))


def run_steps(name, steps):
    """A fixed sequence of steps in CTMS's own window, sent as ONE batch (send_batch), lined up on where CTMS sits now: with
    no anchor its page sitting 21 px up put a note into Cost Centre (02/11)."""
    batch = [{"action": "anchor"}]
    for action, args in steps:
        args = dict(args)
        if "at_px" in args:
            args["px"] = list(args.pop("at_px"))
            args["at"] = _window_point(*args["px"])
        batch.append(dict(args, action=action))
    return send_batch(name, batch)


def _unescape(text):
    """\\t between cells and \\n between rows, as typed on a command line."""
    return str(text or "").replace("\\t", "\t").replace("\\n", "\n")


def _step_opts(item, words):
    """The options a step can carry after its point: react (wait for CTMS to answer it), not, quiet=S,
    after=S, timeout=S, tol=N, box=X0,Y0,X1,Y1."""
    out = {}
    for w in words:
        k, eq, v = w.partition("=")
        k = k.lower()
        try:
            if not eq and k in ("react", "not", "click", "double"):
                out[k] = True
            elif eq and k in ("quiet", "after", "timeout"):
                out[k] = float(v)
            elif eq and k == "tol":
                out[k] = int(v)
            elif eq and k == "box" and len(v.split(",")) == 4:
                out["box"] = [float(n) for n in v.split(",")]
            else:
                raise ValueError
        except ValueError:
            raise Stop(f"steps: '{item}' - '{w}' is not an option (react, not, quiet=S, after=S, timeout=S, "
                       f"tol=N, box=X0,Y0,X1,Y1).")
    return out


def parse_steps(items, commit=False):
    """The steps command's shorthand, one step an item: "click X,Y", "double X,Y", "right X,Y",
    "drag X,Y X,Y", "key K", "type TEXT", "wait S", "paste TEXT" - points off the latest picture,
    as for click --at. Points go both as the fraction (at) and as the picture's own pixels (px), which
    a batch that starts with "anchor" moves to wherever CTMS sits now.

    Looking between the steps, on the work PC: "anchor", "waitfor X,Y #RRGGBB [tol=N] [timeout=S] [not]",
    "check X,Y #RRGGBB [tol=N] [not]", "snap NAME X0,Y0,X1,Y1", "settle [quiet=S] [timeout=S]"; and a
    click, drag or key can end with options: react [box=X0,Y0,X1,Y1] [quiet=S] [timeout=S], after=S."""
    out = []
    for item in items:
        verb, _, rest = str(item).strip().partition(" ")
        verb = verb.lower()
        words = rest.split()
        if verb in ("click", "double", "right") and words:
            x, y = _xy(words[0], verb)
            step = {"action": "click", "at": _window_point(x, y), "px": [x, y]}
            if verb != "click":
                step[verb] = True
            step.update(_step_opts(item, words[1:]))
        elif verb == "drag" and len(words) >= 2:
            s, e = _xy(words[0], "drag"), _xy(words[1], "drag")
            step = {"action": "drag", "at": _window_point(*s), "to": _window_point(*e), "px": list(s), "px2": list(e)}
            step.update(_step_opts(item, words[2:]))
        elif verb == "key" and words:
            step = {"action": "key", "key": words[0], "commit": commit}
            step.update(_step_opts(item, words[1:]))
        elif verb == "type":
            step = {"action": "type", "text": rest}
        elif verb == "wait":
            try:
                step = {"action": "wait", "seconds": float(rest)}
            except ValueError:
                raise Stop(f"steps: '{item}' - wait how many seconds?")
        elif verb == "paste" and rest:
            step = {"action": "paste", "text": _unescape(rest)}
        elif verb == "anchor" and words in ([], ["window"]):
            step = {"action": "anchor", "window": True} if words else {"action": "anchor"}
        elif verb == "find" and words:
            tpl = load_templates().get(words[0])
            if not tpl:
                raise Stop(f"steps: '{item}' - no template called '{words[0]}' (cut one with: template NAME X0,Y0,X1,Y1).")
            step = {"action": "find", "name": words[0], "tpl": tpl["rgb"], "tw": tpl["w"], "th": tpl["h"]}
            step.update(_step_opts(item, words[1:]))
            if "box" not in step:
                raise Stop(f"steps: '{item}' - find needs box=X0,Y0,X1,Y1, the part of the screen to look in.")
        elif verb in ("waitfor", "check") and len(words) >= 2 and re.fullmatch(r"#?[0-9A-Fa-f]{6}", words[1]):
            step = {"action": verb, "px": list(_xy(words[0], verb)), "color": "#" + words[1].lstrip("#").upper()}
            step.update(_step_opts(item, words[2:]))
        elif verb == "snap" and len(words) == 2 and len(words[1].split(",")) == 4:
            try:
                step = {"action": "snap", "name": words[0], "box": [float(n) for n in words[1].split(",")]}
            except ValueError:
                raise Stop(f"steps: '{item}' - snap NAME X0,Y0,X1,Y1.")
        elif verb == "settle":
            step = {"action": "settle"}
            step.update(_step_opts(item, words))
        else:
            raise Stop(f"steps: '{item}' - each is click|double|right X,Y, drag X,Y X,Y, key K, type TEXT, "
                       f"wait S, paste TEXT, anchor, waitfor|check X,Y #RRGGBB, snap NAME X0,Y0,X1,Y1 or settle.")
        out.append(step)
    return out


def print_batch(payload):
    """What a batch brings back besides its picture: how long it took, step by step, and the snaps it kept
    (saved next to the picture so they can be read)."""
    if not payload:
        return
    if payload.get("took") is not None:
        times = payload.get("times") or []
        print(f"Took {payload['took']}s on the work PC - step times: {times}")
    snaps = payload.get("snaps") or []
    if snaps:
        d = os.path.join(OUT, "snaps")
        os.makedirs(d, exist_ok=True)
        stamp = datetime.now().strftime("%H%M%S")
        for s in snaps:
            path = os.path.join(d, f"{stamp}-{re.sub(r'[^A-Za-z0-9._-]+', '-', s.get('name') or 'snap')}.png")
            with open(path, "wb") as f:
                f.write(base64.b64decode(s.get("img") or ""))
            print(f"Snap {s.get('name')}: {path}  ({s.get('w')}x{s.get('h')})")


LOGGED_RUNS = ("order-update", "order-save-close", "book")   # recipes whose every run goes in ctms_runlog


def send_batch(name, batch, refs=None):
    """Steps the work PC runs by itself, one after another, with ONE picture at the end - a round
    trip and a picture per step was most of a booking's time (29/10). It stops at the first step that
    is refused or fails, and says which. A bridge or dashboard from before batches gets them one by one.
    A recipe's run is logged, clean or not - the record his "make it automatic" is to be judged on."""
    rc, result, seconds = _send(name, batch)
    _log_run(name, refs, result, seconds)
    return rc


def _send(name, batch):
    """One batch on the work PC: (exit code, its result, the seconds it took) - the result None from a bridge
    that took the steps one by one."""
    started = time.time()
    try:
        result, payload = ask("steps", wait_total=90 + 10 * len(batch), steps=batch)
    except Stop as e:
        if "does not do 'steps'" not in str(e):
            raise
        return _one_by_one(name, batch), None, 0.0
    if not result.get("ok") and "is not something this bridge does" in str(result.get("detail")):
        return _one_by_one(name, batch), None, 0.0
    trace(f"{name}-steps", {"steps": batch}, result, payload)
    if payload and payload.get("kind") == "window":
        save_state(payload)
    print(("DONE  " if result.get("ok") else "STOPPED  ") + f"{name}: {result.get('detail')}")
    if payload:
        print_screen(payload, name)
        print_batch(payload)
    return (0 if result.get("ok") else 3), result, round(time.time() - started, 1)


def _log_run(name, refs, result, seconds):
    """A recipe's run into ctms_runlog, where it ended - clean, or the step it stopped at."""
    if result is None or not name.startswith(LOGGED_RUNS):
        return
    try:
        import ctms_runlog
        ctms_runlog.record(name, refs, result.get("ok"), result.get("detail"), seconds,
                           path=os.path.join(OUT, "runs.jsonl"))
    except Exception:
        pass


def _one_by_one(name, batch):
    result = payload = None
    for step in batch:
        args = {k: v for k, v in step.items() if k != "action"}
        action = step["action"]
        if action == "anchor":             # only a batch can line itself up
            continue
        result, payload = ask(action, **args)
        trace(f"{name}:{action}", args, result, payload)
        if payload and payload.get("kind") == "window":
            save_state(payload)
        if not result.get("ok"):
            print(f"STOPPED at {action}: {result.get('detail')}")
            if payload:
                print_screen(payload, name)
            return 3
    print(f"DONE  {name}: {result.get('detail') if result else 'nothing to do'}")
    if payload:
        print_screen(payload, name)
    return 0


def main(argv=None):
    global BASE, KEY
    if hasattr(sys.stdout, "reconfigure"):
        # piped (as Claude runs it), Windows would write the codepage, and
        # CTMS's middle dots and pound signs arrive as question marks
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="ctms_remote.py", description="CTMS on the work PC, from the home PC.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("prompt", help="the browser's \"open or save?\" box after an export")
    p = sub.add_parser("prompt-press", help="press a button on it by what it says: Save, Cancel or Close")
    p.add_argument("button")
    p = sub.add_parser("prompt-click", help="click a point on its picture")
    p.add_argument("--at", required=True, help="X,Y on the latest picture of the box")
    p = sub.add_parser("import-csv", help="an upload CSV into CTMS in one go (the map's Upload)")
    p.add_argument("name")
    p.add_argument("--commit", action="store_true", help="really import - without it, a dry run up to Import")
    p = sub.add_parser("export-fetch", help="the export's file, from its tab's address or from Downloads")
    p.add_argument("name", nargs="?", default="")
    sub.add_parser("export-close", help="close export tabs left open, bring CTMS's tab back")
    p = sub.add_parser("see")
    p.add_argument("--all", action="store_true", help="list what is out of view too")
    p.add_argument("--no-marks", action="store_true", help="a picture without the numbers drawn on")
    sub.add_parser("text")
    p = sub.add_parser("find")
    p.add_argument("words", nargs="+")
    p = sub.add_parser("click")
    p.add_argument("ref", nargs="?")
    p.add_argument("--at", help="X,Y on the latest picture")
    p.add_argument("--double", action="store_true")
    p.add_argument("--right", action="store_true", help="right-click: opens CTMS's right-click menu there")
    p.add_argument("--commit", action="store_true")
    p = sub.add_parser("type")
    p.add_argument("ref", nargs="?")
    p.add_argument("text", nargs="?")
    p.add_argument("--focused", metavar="TEXT", help="type into whatever has the cursor")
    p.add_argument("--enter", action="store_true")
    p.add_argument("--append", action="store_true", help="add to what is there instead of replacing it")
    p.add_argument("--paste", action="store_true", help="put it in at once instead of key by key")
    p.add_argument("--commit", action="store_true")
    p = sub.add_parser("key")
    p.add_argument("key")
    p.add_argument("--commit", action="store_true")
    p = sub.add_parser("select")
    p.add_argument("ref")
    p.add_argument("option")
    p.add_argument("--commit", action="store_true")
    p = sub.add_parser("scroll")
    p.add_argument("dir", nargs="?", default="down", choices=["down", "up", "left", "right", "to"])
    p.add_argument("ref", nargs="?")
    p.add_argument("--amount", type=int)
    p.add_argument("--in", dest="inside", help="scroll inside numbered thing N (a list, a panel)")
    p = sub.add_parser("hover")
    p.add_argument("ref")
    p = sub.add_parser("goto")
    p.add_argument("url")
    p.add_argument("--commit", action="store_true")
    for name in ("back", "forward", "reload"):
        sub.add_parser(name).add_argument("--commit", action="store_true")
    p = sub.add_parser("dialog")
    p.add_argument("answer", choices=["accept", "dismiss"])
    p.add_argument("--text")
    p.add_argument("--commit", action="store_true")
    p = sub.add_parser("wait")
    p.add_argument("seconds", nargs="?", type=float)
    p.add_argument("--for", dest="text")
    p.add_argument("--timeout", type=float, default=10)
    sub.add_parser("tabs")
    sub.add_parser("probe", help="what the work PC has for reading CTMS's fields (Java's Access Bridge)")
    p = sub.add_parser("fields", help="CTMS's fields by name, through Java's Access Bridge")
    p.add_argument("--all", action="store_true", help="every one, not just the first 300")
    sub.add_parser("fields-setup", help="the work PC fetches the 32-bit Python that reading fields needs")
    sub.add_parser("form-read", help="the Haulier Rejection Form's questions and boxes by name (use form first)")
    p = sub.add_parser("form-fill", help="answers put into the rejection form by name, read back (use form first)")
    p.add_argument("answers", help='a JSON file: [{"q": "Haulier Name", "tick": ["DHL NOC"]}, '
                                   '{"q": "Date of Job", "text": "11/16/2026"}, {"q": "Rear-Steer", "pick": "No"}]')
    p.add_argument("--submit", action="store_true", help="press Submit once every answer reads back")
    p = sub.add_parser("drag", help="press at one point of CTMS's picture and let go at another")
    p.add_argument("--from", dest="start", required=True, help="X,Y on the latest picture")
    p.add_argument("--to", dest="end", required=True, help="X,Y on the latest picture")
    sub.add_parser("orders-page", help="C-TMS Modules > Order Management > Orders (the Order Search card)")
    sub.add_parser("order-find", help="list an order's lines by customer ref").add_argument("order")
    sub.add_parser("order-note", help="add a note at the END of the open order's Special Instructions"
                   ).add_argument("note")
    sub.add_parser("order-save", help="the open order's Save button")
    sub.add_parser("order-close", help="the open order's Close button")
    sub.add_parser("uploads", help="the dashboard's CSVs, newest first").add_argument("text", nargs="?", default="")
    sub.add_parser("use", help="which window the bridge works").add_argument("target", choices=["ctms", "tracker", "form"])
    sub.add_parser("import-open", help="Administration > File Interfaces > Imports, File Type NRHEAVY_Order_Import")
    sub.add_parser("import-file", help="the CSV's full path on the work PC, typed into Input file"
                   ).add_argument("path")
    sub.add_parser("import-go", help="the Import button (its questions are answered off the picture)")
    sub.add_parser("import-close", help="the Import card's Close button")
    sub.add_parser("order-weight", help="type the open order's item weight (not saved)").add_argument("kg")
    sub.add_parser("order-weight-save", help="item Save + Exit, then the order's Save")
    sub.add_parser("planning-open", help="C-TMS Modules > Trip Management > Planning")
    sub.add_parser("planning-save", help="Planning's Save button")
    p = sub.add_parser("well", help="the order well (Planning) read as text - order numbers, places, dates")
    p.add_argument("--all", action="store_true", help="page through the whole list, not just the rows on screen")
    p.add_argument("--find", default="", help="an order number (Cust Ref) to look for, a page at a time")
    p.add_argument("--open", default="", help="an order number to find and double-click - its card opens")
    p = sub.add_parser("order-update", help="open an order by its customer ref and type the site's details in "
                                            "(one batch, snaps of each part, NOT saved)")
    p.add_argument("order", help="the whole customer ref, e.g. 1234567-1-1")
    p.add_argument("--collect", help='"DD/MM/YY HH:MM-HH:MM"')
    p.add_argument("--deliver", help='"DD/MM/YY HH:MM-HH:MM"')
    p.add_argument("--comments", help="the Order Comments (replaces what is there), no commas")
    p.add_argument("--add-service", action="append", help='a service to add, e.g. "REAR STEER" (Qty 1), or '
                                                          '"STORAGE:2" with a quantity of its own')
    p.add_argument("--remove-service-row", action="append", type=int, help="a Services row to delete (1 = top)")
    p.add_argument("--veh", help="the vehicle: " + " | ".join(VEH))
    p.add_argument("--ballast", action="store_true", help="a ballast order: PTS is never added (his rule)")
    sub.add_parser("order-save-close", help="the open order's Save - OK to CTMS's 'Change schedule to' when it asks - "
                                            "then Close (no discard question = saved)")
    p = sub.add_parser("template", help="keep part of the latest picture (or a snap) as a find template")
    p.add_argument("name")
    p.add_argument("box", help="X0,Y0,X1,Y1 in that picture's own pixels")
    p.add_argument("--from", dest="src", help="a snap's file instead of the latest picture")
    p = sub.add_parser("steps", help="several steps run on the work PC in one go, one picture at the end")
    p.add_argument("items", nargs="+", help='"click X,Y" "key tab" "type 977.50" "wait 1.5" ...')
    p.add_argument("--commit", action="store_true")
    p = sub.add_parser("paste", help="paste text where the cursor is: \\t between cells, \\n between rows")
    p.add_argument("text", nargs="?")
    p.add_argument("--file", help="a text file of the rows (tab-separated cells)")
    p = sub.add_parser("tab")
    p.add_argument("n", type=int)
    p = sub.add_parser("update")
    p.add_argument("--branch", default="main")
    p.add_argument("--all", action="store_true", help="the whole toolkit, not just the bridge's folder")
    sub.add_parser("state-fetch", help="the engine's state zips from the dashboard into the work PC's toolkit folder")
    p = sub.add_parser("engine", help="the toolkit's engine on the work PC: status, stop, start, restart or log")
    p.add_argument("what", nargs="?", default="status", choices=("status", "stop", "start", "restart", "log"))
    p.add_argument("--job", default="", help="log: that timer job's own log too, e.g. planner_week")
    p.add_argument("--lines", type=int, default=40, help="log: the last this many lines of each log (200 at most)")
    p = sub.add_parser("switch", help="one of the engine's switch files on the work PC, e.g. look_only.on off")
    p.add_argument("name")
    p.add_argument("state", choices=("on", "off"))
    p.add_argument("--text", default="", help="what the switch file says, e.g. LIVE")
    sub.add_parser("preflight", help="run engine_preflight.py on the work PC and print its report")
    p = sub.add_parser("autostart", help="the engine starting at logon on the work PC")
    p.add_argument("state", choices=("on", "off"))
    p = sub.add_parser("shared-folder", help="where the work PC files the upload CSVs - no FOLDER: where it does now")
    p.add_argument("folder", nargs="?", default="")
    p.add_argument("--off", action="store_true", help="stop filing (what is there stays)")
    p.add_argument("--rail", action="store_true", help="the folder (or --off) is for the emailed rail plans")
    p.add_argument("--map", default="", help='with --rail: which folder inside it each plan goes in, '
                                             'e.g. "master=Haulage; BS=British Steel"')
    p = sub.add_parser("teams", help="one message to DHL NOC in the work PC's Teams, on his word in the chat")
    p.add_argument("--to", default="", help="a first name or address on the dashboard's DHL NOC list")
    p.add_argument("--group", default="", help='a group chat instead, by its name in Teams, e.g. "DigiHaul - Network '
                                               'Rail Planning" (its id from config.json teams_groups)')
    p.add_argument("--file", required=True, help="the message exactly as he read it in the chat (UTF-8 text)")
    p.add_argument("--said", required=True, help='his words in the chat, e.g. "Send it"')
    p.add_argument("--orders", default="", help="the orders it asks about, comma-separated (noted as asked NOC)")
    p.add_argument("--haulier", default="DHL NOC")
    p.add_argument("--dry", action="store_true", help="everything but Send, then the box emptied again")
    p = sub.add_parser("teams-read", help="one chat in the work PC's Teams read back - nothing typed (Teams marks it read)")
    p.add_argument("chat", help="the chat's name as Teams lists it, or enough of it to pick one")
    p.add_argument("--n", type=int, default=15, help="how many of its last messages (60 at most)")
    p = sub.add_parser("teams-chats", help="the chat list in the work PC's Teams - opens nothing")
    p.add_argument("--unread", action="store_true", help="only the chats with unread messages")
    a = ap.parse_args(argv)
    try:
        BASE, KEY = _desk()
        return run(a)
    except Stop as e:
        print(str(e))
        return e.code


def run(a):
    c = a.cmd
    if c == "status":
        return cmd_status(a)
    if c == "prompt":
        return report(c, {}, *ask("prompt"))
    if c == "prompt-press":
        args = {"option": a.button}
        return report(c, args, *ask("prompt_press", **args))
    if c == "prompt-click":
        args = {"at": _prompt_point(*_xy(a.at, "--at"))}
        return report(c, args, *ask("prompt_click", **args))
    if c == "export-fetch":
        args = {"option": a.name} if a.name else {}
        return report(c, args, *ask("export_fetch", wait_total=180, **args))
    if c == "export-close":
        return report(c, {}, *ask("export_close", wait_total=120))
    if c == "import-csv":
        args = {"option": a.name, "commit": a.commit}
        return report(c, args, *ask("import_csv", wait_total=420, **args))
    if c == "see":
        args = {"marks": not a.no_marks}
        return report(c, args, *ask("see", **args), full=a.all)
    if c in ("text", "find"):
        result, payload = ask("see", picture=False, marks=False)
        trace(c, {"words": getattr(a, "words", None)}, result, payload)
        if not result.get("ok") or not payload:
            return report(c, {}, result, payload)
        save_state(payload)
        text = _squeeze(payload.get("text"))
        if c == "text":
            print(f"{payload.get('title') or '(no title)'}  |  {payload.get('url', '')}  [{payload.get('snap')}]\n")
            print(text or "(no words on the screen)")
            return 0
        want = " ".join(a.words).lower()
        hits = [e for e in payload.get("elements") or []
                if want in " ".join(str(e.get(k) or "") for k in ("l", "v", "id", "nm", "href")).lower()
                or any(want in str(o).lower() for o in e.get("o") or [])]
        print(f"Numbered things mentioning \"{want}\" [{payload.get('snap')}]:")
        for e in hits:
            print("  " + fmt_el(e))
        if not hits:
            print("  none")
        lines = [ln for ln in text.splitlines() if want in ln.lower()]
        print(f"\nLines of text mentioning it ({len(lines)}):")
        for ln in lines[:40]:
            print("  " + ln[:200])
        return 0
    if c == "click":
        args = {"commit": a.commit, "double": a.double, "right": getattr(a, "right", False)}
        if a.at:
            x, y = _xy(a.at, "--at")
            args["at"] = _window_point(x, y) if load_state().get("kind") == "window" else [x, y]
        elif a.ref is not None:
            args["ref"] = _ref(a.ref)
        else:
            raise Stop("Click what? A number from the picture, or --at X,Y.")
        return report(c, args, *ask("click", **args))
    if c == "drag":
        args = {"at": _window_point(*_xy(a.start, "--from")), "to": _window_point(*_xy(a.end, "--to"))}
        return report(c, args, *ask("drag", **args))
    if c in RUN_STEPS:
        return run_steps(c, RUN_STEPS[c](a))
    if c == "steps":
        return send_batch("steps", parse_steps(a.items, commit=a.commit))
    if c == "order-update":
        card = _on_screen("os-card", CARD_BOX)              # left open by a search before?
        return send_batch(c, parse_steps(order_update_items(a, card_open=card)), refs=[a.order])
    if c == "order-save-close":
        return order_save_close()
    if c == "template":
        try:
            box = [int(float(v)) for v in a.box.split(",")]
        except ValueError:
            box = []
        if len(box) != 4:
            raise Stop("template NAME X0,Y0,X1,Y1")
        w, h = cut_template(a.name, box, a.src)
        print(f"Kept template '{a.name}' ({w}x{h}) in {TEMPLATES}")
        return 0
    if c == "paste":
        if a.file:
            with open(a.file, encoding="utf-8") as f:
                text = f.read()
        else:
            text = _unescape(a.text)
        args = {"text": text}
        return report(c, args, *ask("paste", **args))
    if c == "uploads":
        return cmd_uploads(a.text)
    if c == "use":
        args = {"target": {"tracker": "page"}.get(a.target, a.target)}
        return report(c, args, *ask("use", **args))
    if c == "type":
        if a.focused is not None:
            args = {"text": a.focused}
        else:
            if a.ref is None or a.text is None:
                raise Stop('type N "text" - or type --focused "text" for wherever the cursor is.')
            args = {"ref": _ref(a.ref), "text": a.text}
        args.update(enter=a.enter, append=a.append, paste=a.paste, commit=a.commit)
        return report(c, args, *ask("type", **args))
    if c == "key":
        args = {"key": a.key, "commit": a.commit}
        return report(c, args, *ask("key", **args))
    if c == "select":
        args = {"ref": _ref(a.ref), "option": a.option, "commit": a.commit}
        return report(c, args, *ask("select", **args))
    if c == "scroll":
        args = {"dir": a.dir, "amount": a.amount}
        if a.dir == "to":
            if a.ref is None:
                raise Stop("scroll to N - which number?")
            args["ref"] = _ref(a.ref)
        elif a.inside is not None:
            args["ref"] = _ref(a.inside)
        return report(c, args, *ask("scroll", **args))
    if c == "hover":
        args = {"ref": _ref(a.ref)}
        return report(c, args, *ask("hover", **args))
    if c == "goto":
        args = {"url": a.url, "commit": a.commit}
        return report(c, args, *ask("goto", **args))
    if c in ("back", "forward", "reload"):
        args = {"commit": a.commit}
        return report(c, args, *ask(c, **args))
    if c == "dialog":
        args = {"accept": a.answer == "accept", "text": a.text, "commit": a.commit}
        return report(c, args, *ask("dialog", **args))
    if c == "wait":
        args = {"seconds": a.seconds, "text": a.text, "timeout": a.timeout}
        return report(c, args, *ask("wait", wait_total=120, **args))
    if c == "tabs":
        return report(c, {}, *ask("tabs"))
    if c == "probe":
        result, payload = ask("probe", wait_total=120)
        trace(c, {}, result, payload)
        print(("DONE  " if result.get("ok") else "NOT DONE  ") + str(result.get("detail") or ""))
        if payload:
            print_probe(payload)
        return 0 if result.get("ok") else 3
    if c == "well":
        return cmd_well(a)
    if c == "fields":
        result, payload = ask("fields", wait_total=150)
        trace(c, {}, result, payload)
        print(("DONE  " if result.get("ok") else "NOT DONE  ") + str(result.get("detail") or ""))
        if payload and payload.get("kind") == "fields":
            print_fields(payload, full=a.all)
        return 0 if result.get("ok") else 3
    if c in ("form-read", "form-fill"):
        args = {}
        if c == "form-fill":
            with open(a.answers, encoding="utf-8") as f:
                args = {"answers": json.load(f), "submit": bool(a.submit)}
        result, payload = ask(c.replace("-", "_"), wait_total=150, **args)
        trace(c, args, result, payload)
        print(("DONE  " if result.get("ok") else "NOT DONE  ") + str(result.get("detail") or ""))
        for it in (payload or {}).get("items") or []:
            state = "" if "on" not in it else (" [x]" if it["on"] else " [ ]")
            held = f" = {it['v']!r}" if it.get("v") else (" (empty)" if "v" in it else "")
            print(f"{'  ' * min(int(it.get('d') or 0), 12)}{it.get('k')}: {it.get('nm')}{state}{held}")
        return 0 if result.get("ok") else 3
    if c == "fields-setup":
        result, payload = ask("fields_setup", wait_total=400)
        return report(c, {}, result, payload)
    if c == "tab":
        args = {"tab": a.n}
        return report(c, args, *ask("tab", **args))
    if c == "update":
        return cmd_update(a)
    if c == "engine":
        if a.what == "log":                     # read only: nothing on the work PC is changed
            args = {"option": "log", "text": a.job, "amount": max(1, min(a.lines, 200))}
            result, payload = ask("engine", wait_total=120, **args)
            rc = report(c, args, result, None)
            print((payload or {}).get("report") or "")
            return rc
        return report(c, {"option": a.what}, *ask("engine", wait_total=240, option=a.what))
    if c == "switch":
        args = {"option": a.name, "on": a.state == "on", "text": a.text}
        return report(c, args, *ask("switch", wait_total=60, **args))
    if c == "preflight":
        result, payload = ask("preflight", wait_total=300)
        rc = report(c, {}, result, None)
        print((payload or {}).get("report") or "")
        return rc
    if c == "autostart":
        return report(c, {"on": a.state == "on"}, *ask("autostart", wait_total=60, on=a.state == "on"))
    if c == "state-fetch":
        return report(c, {}, *ask("state_fetch", wait_total=600))
    if c == "shared-folder":
        args = dict({"on": False} if a.off else {"folder": a.folder} if a.folder else {},
                    **({"kind": "rail"} if a.rail else {}), **({"text": a.map} if a.rail and a.map else {}))
        return report(c, args, *ask("shared_folder", wait_total=120, **args))
    if c == "teams":
        return cmd_teams(a)
    if c in ("teams-read", "teams-chats"):
        return cmd_teams_read(a)
    raise Stop(f"Unknown command {c}")


NOC_DASHES = ("—", "–")       # em and en dash: never in a message to NOC (his rule, 02/10)


def cmd_teams(a):
    """One message to DHL NOC in the work PC's Teams, from the chat (his 04/12: "send a batch message to NOC ... via
    Teams", "through the work PC"). The dashboard sends it only to someone on its NOC list, only with his words (--said),
    and only while his Look mum, no hands is on - it is never switched on for this. Then waits for the work PC's answer."""
    with open(a.file, encoding="utf-8") as f:
        text = f.read().strip()
    if not text:
        raise Stop("The message file is empty - nothing sent.")
    if any(d in text for d in NOC_DASHES):
        raise Stop("The message has an em or en dash in it - none go to NOC (his rule). Nothing sent.")
    if bool(a.group) == bool(a.to):
        raise Stop("Say who it goes to: --to (someone on the NOC list) or --group (a group chat), not both.")
    if a.group:
        return _send_teams({"group": a.group, "chat_id": group_chat_id(a.group), "text": text, "said": a.said,
                            "dry": bool(a.dry)}, a.group, a.dry)
    code, st = http("GET", "/api/status")
    people = ((st or {}).get("panel") or {}).get("noc_teams") or [] if code == 200 else []
    want = a.to.strip().lower()
    who = [p for p in people if want in (str(p.get("email") or "").strip().lower(), str(p.get("name") or "").strip().lower())]
    if len(who) != 1:
        names = ", ".join(str(p.get("name") or "?") for p in people) or "nobody"
        raise Stop(f"'{a.to}' is not one person on the DHL NOC list (it has: {names}) - nothing sent.")
    orders = [o.strip() for o in a.orders.split(",") if o.strip()]
    return _send_teams({"email": who[0]["email"], "text": text, "said": a.said, "orders": orders,
                        "haulier": a.haulier, "dry": bool(a.dry)}, who[0].get("name") or who[0]["email"], a.dry)


def group_chat_id(name):
    """A group chat's Teams id from the home config.json (teams_groups: {name: "19:...@thread.v2"}) - kept there, not
    in the repo. Stop when it isn't known."""
    try:
        with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
            groups = (json.load(f) or {}).get("teams_groups") or {}
    except (OSError, ValueError):
        groups = {}
    cid = str(groups.get(name) or "").strip()
    if not cid:
        raise Stop(f"No Teams id for the group chat '{name}' in config.json teams_groups - nothing sent.")
    return cid


def _send_teams(body, who, dry):
    """The message to the dashboard's Teams endpoint, then the work PC's answer waited for."""
    code, r = http("POST", "/api/ctms/teams", body)
    if code != 200:
        raise Stop(r.get("error") or f"The dashboard answered HTTP {code}.", 5 if code == 409 else 1)

    class a:                                    # the rest reads like it did when it was one function
        pass
    a.dry = dry
    print(f"Queued for the work PC's Teams (#{r['id']}), to {who}"
          + (" - a DRY RUN: everything but Send" if a.dry else "")
          + ("" if r.get("online") else " - the work PC bridge is offline right now"))
    deadline = time.time() + 240
    while time.time() < deadline:
        left = max(1, min(20, int(deadline - time.time())))
        code, w = http("GET", f"/api/ctms/result?id={r['id']}&wait={left}", timeout=45)
        if code != 200:
            raise Stop(w.get("error") or f"The dashboard answered HTTP {code}.")
        if not w.get("done"):
            continue
        res, payload = w.get("result") or {}, w.get("payload") or {}
        ok = bool(res.get("ok"))
        print(("DRY RUN OK: " if ok and a.dry else "SENT: " if ok else "NOT SENT: ") + str(res.get("detail") or ""))
        if payload.get("img"):
            os.makedirs(OUT, exist_ok=True)
            path = os.path.join(OUT, "teams_latest.png")
            with open(path, "wb") as f:
                f.write(base64.b64decode(payload["img"]))
            print("Picture of Teams: " + path)
        return 0 if ok else 3
    raise Stop("No answer from the work PC in 4 minutes - look at Teams before sending it again.", 4)


def noc_person(people, want):
    """The one person on the dashboard's DHL NOC list `want` names - their address or whole name, else the one name
    starting with it, else the one containing it -> that entry, or None (nobody, or more than one)."""
    w = " ".join(str(want or "").split()).lower()
    if not w:
        return None
    rows = [(p, str(p.get("email") or "").strip().lower(), str(p.get("name") or "").strip().lower()) for p in people]
    for test in (lambda e, n: w in (e, n), lambda e, n: n.startswith(w), lambda e, n: w in n):
        hits = [p for p, e, n in rows if test(e, n)]
        if hits:
            return hits[0] if len(hits) == 1 else None
    return None


def cmd_teams_read(a):
    """His Teams read back on the work PC - nothing typed (his 07/12 "Yes, build it"). teams-chats: the chat list, opens
    nothing. teams-read CHAT: that chat's last messages - Teams marks it read; for someone on the DHL NOC list their
    address goes too, so Teams' own link can open the chat when its list isn't showing."""
    if a.cmd == "teams-chats":
        args = {"option": "unread" if a.unread else "chats"}
        result, payload = ask("teams_read", wait_total=90, **args)
        rc = report(a.cmd, args, result, None)
        for c in (payload or {}).get("chats") or []:
            print(("* " if c.get("unread") else "  ") + str(c.get("title") or "") + f"  [{c.get('kind') or ''}"
                  + (f", {c['status']}" if c.get("status") else "") + "]")
        return rc
    code, st = http("GET", "/api/status")
    person = noc_person(((st or {}).get("panel") or {}).get("noc_teams") or [] if code == 200 else [], a.chat)
    args = {"option": "read", "text": a.chat, "amount": max(1, min(a.n, 60))}
    if person and person.get("email"):
        args["email"] = person["email"]
    result, payload = ask("teams_read", wait_total=120, **args)
    rc = report(a.cmd, {k: v for k, v in args.items() if k != "email"}, result, None)
    for m in (payload or {}).get("messages") or []:
        print(f"  [{m.get('when')}] {m.get('sender')}: {m.get('text')}"
              + (f"  ({m['reactions']})" if m.get("reactions") else ""))
    return rc


# ---- the order well, read as text (his "yes, build it", 02/11) -------------------------------
WELL_PAGES = 15                    # Page Downs at most - 15 rows a page


def well_read():
    """The order well's rows on screen, through the Access Bridge. Stops when Planning isn't open."""
    import ctms_well
    result, payload = ask("fields", wait_total=150)
    if not result.get("ok") or not payload:
        raise Stop(f"CTMS's fields could not be read: {result.get('detail')}")
    els = payload.get("elements") or []
    if ctms_well._frame(els) is None:
        raise Stop("Planning is not open in CTMS - open it first: python ctms_remote.py planning-open")
    return ctms_well.rows(els), els


def well_rows(every=False, until=""):
    """(every row seen, the page on screen now): the rows on screen - and, with every or until, a page at a time: the
    first row's order number clicked (the grid's own cursor - nothing is changed by it) then Page Down, until a page
    brings nothing new or `until` turns up. A row's place on the screen is right for the page on screen now only."""
    import ctms_well
    page, _ = well_read()
    seen = list(page)
    if not page or not (every or until) or (until and ctms_well.find(page, until)):
        return seen, page
    if send_batch("well-cursor", [{"action": "click", "screen": ctms_well.point(page[0])}]):
        raise Stop("The order well would not take the cursor - nothing else was done.")
    for _ in range(WELL_PAGES):
        if send_batch("well-page", [{"action": "key", "key": "pagedown"}, {"action": "wait", "seconds": 1.5}]):
            raise Stop("Page Down did not go through in the order well.")
        page, _ = well_read()
        new = ctms_well.merge(seen, page)
        if until and ctms_well.find(page, until):
            break
        if not new:
            break
    return seen, page


def print_well(rows_):
    print(f"{len(rows_)} order(s) in the order well:")
    for r in rows_:
        print(f"  {r.get('cust_ref', ''):<14} {r.get('booking_ref', ''):<17} {r.get('from_post', ''):>8} -> "
              f"{r.get('to_post', ''):<8} {r.get('to_reg', ''):<4} collect {r.get('collect', '') or '?':<9} "
              f"deliver {r.get('deliver', '') or '?':<9} {r.get('del_type', ''):<9} {r.get('weight', ''):>7} "
              f"{r.get('product', '')} {r.get('vehicle', '')}".rstrip())


def well_open(ref):
    """Find an order in the order well and double-click its row - then its card must be the one that opened."""
    import ctms_well
    seen, page = well_rows(until=ref)
    row = ctms_well.find(page, ref)
    if not row:
        raise Stop(f"{ref} is not in the order well as it is filtered now ({len(seen)} order(s) looked at) - "
                   "nothing opened. Its schedule (the delivery day) may be outside Sched From / To.")
    if send_batch("well-open", [{"action": "click", "screen": ctms_well.point(row), "double": True},
                                {"action": "wait", "seconds": 4}], [ref]):
        raise Stop(f"The double-click on {ref}'s row did not go through.")
    result, payload = ask("fields", wait_total=150)
    els = (payload or {}).get("elements") or []
    card = ctms_well._frame(els, "Order details for") or []
    got = next((str(e.get("v") or "").strip() for e in card
                if e.get("r") == "text" and str(e.get("nm") or "").strip() == "Customer Ref"), "")
    if got.upper() != ref.upper():
        raise Stop(f"Double-clicked {ref}'s row, but the card that is open reads {got or 'no order'} - look at CTMS.")
    print(f"DONE  {ref} found in the order well and opened - its card reads Customer Ref {got}.")
    return 0


def cmd_well(a):
    import ctms_well
    if a.open:
        return well_open(a.open.strip())
    seen, page = well_rows(every=a.all, until=a.find.strip())
    print_well(seen)
    if a.find:
        row = ctms_well.find(page, a.find.strip())
        print(f"{a.find}: " + (f"on screen now, its order number at screen point {ctms_well.point(row)}" if row
                               else "not in the order well as it is filtered now"))
        return 0 if row else 3
    return 0


def cmd_update(a):
    """The work PC fetches the branch from GitHub, tries it, restarts on it - then wait to hear from it."""
    args = {"branch": a.branch, "scope": "all" if a.all else "bridge"}
    code, before = http("GET", "/api/ctms/status")
    old = ((before or {}).get("state") or {}).get("code", "")
    result, payload = ask("update", wait_total=300, **args)
    rc = report("update", args, result, payload)
    if not result.get("ok") or "Restarting" not in str(result.get("detail")):
        return rc
    print("Waiting for the bridge to come back on the new code...")
    deadline = time.time() + 120
    time.sleep(5)
    while time.time() < deadline:
        code, st = http("GET", "/api/ctms/status")
        s = (st or {}).get("state") or {}
        if code == 200 and st.get("online") and s.get("code") and s.get("code") != old:
            print(f"Back, running {s['code']}.")
            return 0
        if s.get("rolled_back") and s.get("code") == old:
            print("ROLLED BACK: " + s["rolled_back"])
            return 3
        time.sleep(3)
    print("Not heard from the bridge on the new code yet - check status in a minute "
          "(if it would not start, it rolls itself back).")
    return 4


if __name__ == "__main__":
    sys.exit(main())
