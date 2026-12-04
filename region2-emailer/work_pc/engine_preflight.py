"""
Can this machine run the WHOLE toolkit, not just the CTMS tools?

    python engine_preflight.py

start_here.py answers "can we automate CTMS here". This answers the bigger
question: could the engine itself - extracts, sends, replies, tracker, briefs -
move off the home PC and run here instead. It checks the four pip packages,
Outlook and Excel over COM, the ports the supervisor needs, whether the local
state files have been brought across, and whether this machine actually STAYS
AWAKE, because every timed job dies with the session.

READ-ONLY. It opens Outlook and Excel to prove they answer, reads nothing but
folder names, sends nothing and changes nothing. No addresses are printed - the
report is meant to be pasted into a chat, so accounts come out masked.
"""
import os
import socket
import subprocess
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.dirname(HERE)          # region2-emailer/, one level up
LINES = []


def say(line=""):
    print(line)
    LINES.append(line)


def mask(addr):
    """Never print a full address - this report gets pasted into a chat."""
    addr = str(addr or "")
    if "@" not in addr:
        return addr[:1] + "***" if addr else "(none)"
    user, _, dom = addr.partition("@")
    return f"{user[:1]}***@{dom}"


def section(name):
    say()
    say(name)


def packages():
    section("ENGINE DEPENDENCIES")
    missing = []
    for mod, why in (("win32com.client", "pywin32 - Outlook and Excel over COM"),
                     ("openpyxl", "the .xlsx work"),
                     ("pdfplumber", "DTS PDFs"),
                     ("xlrd", "legacy .xls")):
        try:
            __import__(mod)
            say(f"  [OK]   {mod:16} {why}")
        except Exception:
            missing.append(mod)
            say(f"  [NO]   {mod:16} {why}")
    if missing:
        # Absolute, not "..\requirements.txt" - that hint is only right if you
        # happen to be standing in work_pc\, and the natural place to run this
        # from is the engine folder, where it sent you looking for a file that
        # is already in front of you.
        say(f"         -> pip install -r \"{os.path.join(ENGINE, 'requirements.txt')}\"")
    return not missing


def store_name(ns):
    """Does a top-level store DISPLAY NAME equal the sending address exactly?

    This is the migration's quietest failure. build_drafts.dhl_store(),
    phase2._dhl(), order_index and tracker all locate the mailbox with

        if f.Name.lower() == DHL_SMTP:      # the store's display name

    - the name Outlook shows in the folder pane, which is a property of how the
    mailbox was added to THIS profile, not of the account. The home profile
    happens to display it as the address. A managed corporate profile very
    often displays it as "Opoku, Delali" or "DHL Supply Chain" instead, and
    then dhl_store() returns None and every caller degrades in silence: no
    extracts found, no replies matched, nothing filed, no error raised. The
    engine looks perfectly alive and knows nothing.

    config/team.json's "me" does NOT fix this - it feeds the sending identity
    on a different code path.
    """
    say("")
    want = "delali.opoku@dhl.com"
    try:                                     # team.json wins if it is here yet
        cfg = os.path.join(ENGINE, "config", "team.json")
        if os.path.exists(cfg):
            import json
            want = str(json.load(open(cfg, encoding="utf-8")).get("me") or want)
    except Exception:
        pass
    want = want.strip().lower()
    names = []
    for store in ns.Folders:
        try:
            names.append(str(store.Name).strip())
        except Exception:
            continue
    if any(n.lower() == want for n in names):
        say(f"  [OK]   a store is displayed as {mask(want)} - dhl_store() will find it")
        return True
    say(f"  [NO]   NO store is displayed as {mask(want)}.")
    say(f"         Stores are displayed as: {', '.join(names) or '(none readable)'}")
    say("         dhl_store() matches the DISPLAY NAME against that address, so")
    say("         it will return None and the engine will run and find nothing,")
    say("         silently. Fix before starting the supervisor: rename the")
    say("         account in Outlook (File > Account Settings > double-click the")
    say("         account > change the display name) to exactly that address.")
    return False


def outlook():
    section("OUTLOOK (required - there is no substitute for this one)")
    try:
        import win32com.client
    except Exception as e:
        say(f"  [NO]   pywin32 not importable: {type(e).__name__}: {e}")
        return False
    try:
        ns = win32com.client.Dispatch("Outlook.Application").GetNamespace("MAPI")
        accounts = list(ns.Accounts)
        say(f"  [OK]   Outlook answered COM - {len(accounts)} account(s):")
        for a in accounts:
            say(f"         - {mask(getattr(a, 'SmtpAddress', ''))}")
        # The engine files finished chains into "Region 2 > Completed". Finding it is the
        # difference between "Outlook works" and "this is the right mailbox".
        #
        # This has to RECURSE. The first version looked one level down from
        # each store, but "Region 2" is normally a subfolder of the Inbox, not
        # a top-level folder of the mailbox - so it reported "no Region 2
        # folder seen" on a mailbox that has one. A false negative on the one
        # check that confirms the right mailbox is worse than no check.
        found, tops, budget = [], [], [400]
        def walk(folder, path, depth):
            if depth > 3 or budget[0] <= 0:
                return
            try:
                subs = list(folder.Folders)
            except Exception:
                return
            for f in subs:
                budget[0] -= 1
                if budget[0] <= 0:
                    return
                try:
                    name = f.Name.strip()
                except Exception:
                    continue
                here = f"{path}\\{name}"
                if depth == 1:
                    tops.append(name)
                if name.lower() == "region 2":
                    try:
                        kids = [s.Name for s in f.Folders]
                    except Exception:
                        kids = []
                    found.append((here, kids))
                walk(f, here, depth + 1)
        for store in ns.Folders:
            try:
                walk(store, store.Name, 1)
            except Exception:
                continue
        if found:
            for path, kids in found:
                say(f"  [OK]   folder found -> {path}")
                say(f"         subfolders: {', '.join(kids) or 'none'}")
        else:
            say("  [--]   no 'Region 2' folder within 3 levels. Top-level folders:")
            say(f"         {', '.join(tops[:20]) or '(none readable)'}")
            say("         Either a different mailbox, or the folders have not")
            say("         been made on this profile yet.")
        store_name(ns)
        return True
    except Exception as e:
        say(f"  [NO]   Outlook COM failed: {type(e).__name__}: {e}")
        say("         Is Classic Outlook open and signed in? (New Outlook has no COM)")
        return False


def excel():
    section("EXCEL (wanted - ad hoc forms evaluate their own formulas)")
    try:
        import win32com.client
        xl = win32com.client.Dispatch("Excel.Application")
        try:
            say(f"  [OK]   Excel answered COM - version {xl.Version}")
        finally:
            xl.Quit()
        return True
    except Exception as e:
        say(f"  [--]   Excel COM unavailable: {type(e).__name__}: {e}")
        say("         Not fatal: process_form.py falls back to openpyxl's cached")
        say("         values, which are only as good as the workbook's last save.")
        return False


def ports():
    section("PORTS (the supervisor's single-instance locks)")
    names = {8785: "watchdog", 8786: "supervisor", 8787: "control plane",
             8788: "local agent", 8789: "cloud agent", 8790: "chase run",
             8791: "wait-list release", 8793: "escalation run"}
    clash = []
    for p, what in sorted(names.items()):
        s = socket.socket()
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 0)
        try:
            s.bind(("127.0.0.1", p))
            say(f"  [OK]   {p} free ({what})")
        except OSError:
            clash.append(p)
            say(f"  [NO]   {p} IN USE ({what}) - something already holds it")
        finally:
            s.close()
    return not clash


def state_files():
    section("LOCAL STATE (not in the repo - it has to be copied across)")
    groups = STATE_GROUPS
    have = missing = 0
    for title, files in groups:
        say(f"  {title}")
        for name, why in files:
            if os.path.exists(os.path.join(ENGINE, name)):
                have += 1
                say(f"    [OK]   {name:24} {why}")
            else:
                missing += 1
                say(f"    [--]   {name:24} {why}")
    say(f"  -> {have} present, {missing} not here yet")
    return have, missing


# The one list of what has to travel between machines. collect_state.py imports
# it rather than keeping its own copy - two lists is how the backup script ends
# up not knowing about the file the preflight is checking for.
STATE_GROUPS = [
        ("IRREPLACEABLE - copy these or lose them", [
            ("_metrics.jsonl", "the evidence log for the business case"),
            ("_details_learned.json", "every parser correction you've confirmed"),
            ("_quotes.json", "haulier quotes per lane"),
            ("config.json", "region, postcode areas, extract rules"),
            ("config/team.json", "roster + never-email-yourself"),
            ("synergy_template.xlsx", "the Supplier Details contact book"),
            ("_rail_recipients.json", "rail-plan distribution chains"),
            # Gitignored by *.xlsx like everything else, so GitHub does not carry
            # it - and dts_fill_form.py:17 hardcodes it and copies it for EVERY
            # Haulage Request Form. Without it that path dies with FileNotFound
            # on a machine that otherwise looks perfectly set up.
            ("haulage_request_template.xlsx", "the blank Haulage Request Form"),
            # added 30/11 (the move onto the work PC): learned or logged here and nowhere else
            ("_chase_log.jsonl", "every chase decision - the chasers' audit trail"),
            ("_order_ledger.jsonl", "every split, copy and cancel - Book books no copy nobody here made"),
            ("_carriers.json", "the CTMS carrier codes, read off CTMS"),
            ("_nr_teams.json", "Network Rail teams learned per material (date-change emails)"),
            ("_site_phones.json", "site contacts' numbers learned from replies"),
            ("_stand_down_notes.json", "per-haulier greeting names for stand-downs"),
        ]),
        ("LIVE STATE - copy at cutover, not before", [
            ("tracker.json", "open orders being chased"),
            ("waitlist.json", "far-ahead orders held back"),
            ("_booked_drops.json", "booked drops, so sweeps can't resurrect them"),
            ("_adhocs.json", "ad hoc map records"),
            ("order_index.json", "order -> extract (rebuilds itself, slowly)"),
            # Missed on the first pass. If a holiday handover is running, this
            # file IS the handover - lose it and replies stop being forwarded
            # to the cover person, silently, while you are away.
            ("_handover.json", "holiday cover: who is covering, until when"),
            ("_monitor_seen.json", "watermarks so the live monitor doesn't re-fire"),
            # The three "composed, awaiting your confirm" files. Each one is an
            # email a human already reviewed and has not yet pressed send on.
            # Leave them behind and they vanish with no trace anywhere - the
            # tracker never saw them, because they were never sent.
            ("_pending_email.json", "a composed site email awaiting confirm"),
            ("_pending_haulier.json", "a composed haulier request awaiting confirm"),
            ("_pending_batch.json", "a built extract batch awaiting confirm"),
            # phase2.py:293 rate-limits the recovery sweep on this stamp and the
            # read is wrapped in except:pass, so the guard FAILS OPEN: arrive
            # without it and the sweep runs on the new machine's first tick.
            ("_last_recover.txt", "when the recovery sweep last ran"),
            # added 30/11: the jobs' own memory - without it they repeat or forget what they did
            ("_agent_timers.json", "when each timer job last ran (without it the wait-list release fires at start)"),
            ("_book_journal.json", "every Book press and what is still to follow it"),
            ("_ctms_todo.json", "the CTMS to-do"),
            ("_ctms_queue.json", "CTMS jobs queued for the work PC"),
            ("_chase_state.json", "the chasers' memory: blocks and last looks"),
            ("_inbox_assist.json", "the inbox assistant's verdicts"),
            ("_inbox_assist.cfg.json", "the inbox assistant's mode (off / shadow / live)"),
            ("_inbox_watch.json", "emails waiting: what was rung about"),
            ("_inbox_watch.cfg.json", "emails waiting: the bell's settings"),
            ("_inbox_cleanup_log.jsonl", "every email the clean-up filed, for putting it back"),
            ("_mail_send_log.jsonl", "every send through the mail channel, and on whose word"),
            ("_haulier_asks.json", "which hauliers were asked about which order"),
            ("_rejections.json", "the Haulier Rejection Form's state"),
            ("_bounce_escalations.json", "bounce escalations sent or waiting"),
            ("_adhoc_booked.json", "booked ad hoc refs and manifests"),
            ("_pins.json", "orders pinned on the map by hand"),
            ("ctms_notes_done.json", "CTMS notes already written"),
            ("_dts_lines.json", "DTS sheet lines already written"),
            ("_om_tries.json", "who each open DTS's site was emailed by"),
            ("_daily_update.json", "today's Region 2 Updates reply"),
            ("_date_queries.json", "date queries waiting on an answer"),
            ("_pending_discarded.json", "drafts he threw away - never offered again"),
            ("_rail_sent.json", "rail plans already sent"),
            ("_rail_last.json", "the last rail plan built"),
            ("_rail_raw.csv", "the last Short Rail export"),
            ("_synergy_newsites.json", "Synergy sites still to be matched"),
            ("_synergy_unmatched.json", "Synergy lines with no site yet"),
        ]),
        ("REBUILDABLE - from a source sheet, but not quickly", [
            ("_hauliers.json", "hauliers.py import <contact list.xlsx>"),
            ("_synergy_sites.json", "seeded from Supplier Details"),
            ("_sites.json", "self-learning delivery sites"),
            ("_seasonal_sites.json", "seasonal treatment sites"),
            ("_planner_week.json", "his week off the planner sheet (read again from the mailbox)"),
            ("_ctms_orders.json", "the map's last CTMS look-ups (looked up again)"),
            ("_road_cache.json", "road distances (safe to lose, just slower)"),
        ]),
        ("OPTIONAL", [
            ("cloud.json", "Railway URL + agent key (phone access)"),
            ("qr.png", "feedback QR in the signature"),
            ("auto_chase.enabled", "switch: chasers send by themselves"),
            ("auto_escalate.enabled", "switch: escalations send by themselves"),
            ("_auto_escalations.json", "escalations already sent, so none goes twice"),
            ("auto_recover.enabled", "switch: daily untracked-order sweep"),
            # Not cosmetic: self_update skips any R2 UPDATE email whose id is
            # already in this ledger. Arrive without it and every update email
            # still sitting in the inbox gets applied again on the new machine
            # - including a "team remove" that was since undone.
            ("_updates_seen.json", "R2 UPDATE emails already applied - stops replays"),
            ("_settings.json", "settings set by R2 UPDATE emails"),
            ("_pc_geo.json", "postcode coordinate cache (safe to lose, just slower)"),
            # added 30/11: more switches that make a job act on its own - copied later, one at a time
            ("bounce_escalate.enabled", "switch: bounce escalations send by themselves"),
            ("nr_date.paused", "switch: the Network Rail date emails paused"),
            ("waitlist_release.paused", "switch: the wait-list release paused"),
            ("daily_update.enabled", "switch: the Region 2 Updates reply drafted (off since his 04/12)"),
            ("_ctms_fast_reads.on", "switch: CTMS routes' faster reads"),
            ("_push_subs.json", "phones subscribed to the dashboard's notifications"),
            ("_vapid.json", "the dashboard notifications' signing key"),
        ]),
]


# Folders that travel too, only their recent files: the forms of jobs still on the map are what is needed.
FOLDERS = [
    ("_adhoc_forms", 30, "ad hoc request forms (the last 30 days - older jobs are done)"),
]

# Files the code names that are NOT state to carry between machines - so the test that every state file the code
# opens is in STATE_GROUPS can tell them apart (tests/test_engine_preflight_state.py). Each with why.
NOT_STATE = {
    # in git: the code brings them
    "ctms_templates.json": "in git", "nr_regions.json": "in git", "postcode_regions.json": "in git",
    "ctms_digits.json": "in git", "ctms_book_templates.json": "in git", "ctms_check_templates.json": "in git",
    "ctms_import_templates.json": "in git", "ctms_item_templates.json": "in git",
    "team.json": "config/team.json above",
    # the CTMS bridge's own, made on the work PC
    "ctms_bridge.json": "the bridge's key, made by its setup", "ctms_bridge_log.jsonl": "the bridge's log",
    "_code_version.json": "the bridge's update", "_update_pending.json": "the bridge's update",
    "_update_rolled_back.json": "the bridge's update", "manifest.json": "the bridge's update",
    "stamp.json": "the bridge's update", "meta.json": "a bridge capture", "fields.json": "a bridge capture",
    "network.json": "a bridge capture", "_fields.json": "a bridge capture", "_network.json": "a bridge capture",
    "shared_folder.json": "the bridge's shared folder setting", "_book_journal.jsonl": "the bridge's Book record",
    # made fresh on each PC: never carried
    "_gate_jobs.log": "this PC's Outlook timings", "_gate_rest.json": "this PC's Outlook rest",
    "toolkit.off": "this PC's switch", "look_only.on": "this PC's switch (set by hand for a trial)",
    "_look_only.jsonl": "this PC's look-only drafts", "_restart_agents.flag": "a one-off signal",
    "_rejections.lock.json": "a lock", "_ctms_queue.txt": "a running note", "runs.jsonl": "this PC's CTMS run log",
    "state.json": "ctms_remote's last answer", "latest_fields.json": "ctms_remote's last read",
    "_assist_judge.txt": "a Claude helper's output", "_assist_plan.txt": "a Claude helper's output",
    "_assist_work.txt": "a Claude helper's output", "_collected_at.txt": "collect_state's own stamp",
}


def power():
    section("STAYING AWAKE (every timed job dies with the session)")
    if os.name != "nt":
        say("  [--]   not Windows - skipped")
        return
    def setting(sub, item, label):
        try:
            out = subprocess.run(["powercfg", "/query", "SCHEME_CURRENT", sub, item],
                                 capture_output=True, text=True, timeout=30).stdout
            ac = None
            for line in out.splitlines():
                if "Current AC Power Setting Index" in line:
                    ac = int(line.split(":")[1].strip(), 16)
                    break
            if ac is None:
                say(f"  [--]   {label}: could not read")
            elif ac == 0:
                say(f"  [OK]   {label}: never (plugged in)")
            else:
                say(f"  [NO]   {label}: after {ac // 60} min (plugged in)")
        except Exception as e:
            say(f"  [--]   {label}: {type(e).__name__}: {e}")
    setting("SUB_SLEEP", "STANDBYIDLE", "sleep when idle")
    setting("SUB_SLEEP", "HIBERNATEIDLE", "hibernate when idle")
    setting("SUB_BUTTONS", "LIDACTION", "closing the lid")
    say("         Anything other than 'never' means the 60s monitor, the 20-min")
    say("         reply check, the 3-hourly chasers and the wait-list release")
    say("         all stop until you log back in.")


def autostart():
    section("AUTOSTART (the watchdog has to come back at logon)")
    if os.name != "nt":
        say("  [--]   not Windows - skipped")
        return
    startup = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows",
                           "Start Menu", "Programs", "Startup")
    if not os.path.isdir(startup):
        say(f"  [NO]   Startup folder not found at {startup}")
        return
    say(f"  [OK]   Startup folder: {startup}")
    try:
        probe = os.path.join(startup, ".dhl_write_test")
        with open(probe, "w") as f:
            f.write("")
        os.remove(probe)
        say("  [OK]   it is writable - the watchdog can be put there")
    except Exception as e:
        say(f"  [NO]   not writable ({type(e).__name__}) - policy may be locking it;")
        say("         Task Scheduler at logon is the fallback")
    # desktop.ini is Windows' own folder-metadata file and is in EVERY Startup
    # folder. Matching it on "desk" reported "already there: ['desktop.ini']",
    # which reads as "the watchdog is installed" when nothing is installed.
    existing = [f for f in os.listdir(startup)
                if f.lower() != "desktop.ini"
                and ("desk_watchdog" in f.lower() or "dhl" in f.lower())]
    say(f"  [{'OK' if existing else '--'}]   watchdog already installed: {existing or 'no - nothing yet'}")


def main():
    say(f"Engine preflight - {datetime.now().strftime('%d/%m/%Y %H:%M')}")
    say(f"machine: {os.environ.get('COMPUTERNAME') or 'unknown'}")
    say(f"engine folder: {ENGINE}")
    say()
    say("PYTHON")
    say(f"  [OK]   {sys.version.split()[0]} at {sys.executable}")
    if sys.version_info < (3, 9):
        say("  [NO]   too old - the engine is written against 3.12")

    deps = packages()
    ol = outlook()
    excel()
    free = ports()
    have, missing = state_files()
    power()
    autostart()

    section("VERDICT")
    if ol and deps and free:
        say("  The engine can run on this machine.")
    else:
        say("  Not yet:")
        if not deps:
            say("    - install the missing packages")
        if not ol:
            say("    - Outlook has to answer COM (Classic, signed in)")
        if not free:
            say("    - a port is taken; something may already be running")
    if missing:
        say(f"  {missing} local state file(s) still to copy across - the engine")
        say("  will start without them but it will not know anything yet.")
    say()
    say("  BEFORE STARTING THE ENGINE HERE: stop it on the home PC first.")
    say("  The single-instance locks are all 127.0.0.1 ports and the chase")
    say("  claim is written to the LOCAL tracker.json, so neither one can see")
    say("  another machine. Two PCs on one mailbox = every chaser sent twice.")

    out = os.path.join(HERE, "engine_preflight_report.txt")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(LINES) + "\n")
    print("\n" + "=" * 62)
    print("COPY EVERYTHING BETWEEN THE MARKERS INTO THE CHAT")
    print("=" * 62)
    print("----- BEGIN ENGINE PREFLIGHT -----")
    print("\n".join(LINES))
    print("----- END ENGINE PREFLIGHT -----")
    print(f"\n(also saved to {out})")


if __name__ == "__main__":
    main()
