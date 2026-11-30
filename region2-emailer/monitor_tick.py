"""Live Outlook monitor - near-real-time watch of the mailbox.

Run every ~60s by the supervisor; outlook_gate keeps it to one copy at a
time and holds it off while Outlook is Not Responding. Watches the Inbox + the
Synergy Upload folder and reacts the moment something relevant lands:
  * a new Haulier Extract / BS batch  -> auto-BUILD today's batch (never sends)
    and flag it ready-to-review on the dashboard,
  * new mail in or out                -> flag _phase2_due so the local agent runs
    the reply/booking check now (at most every 5 min after the last one
    ended), not on its 20-minute cycle,
  * a new ad-hoc Haulage Request form -> put it straight on the map with its upload CSV, the email it came in kept
    on the job (his ask 01/11: "instead of just notifying me, just put it on the map and then give me an upload
    button"); a DTS form, a PDF or a form that won't process is flagged on the dashboard as before,
  * a bounce on a delivery-details email -> bounce_escalate asks the materials
    team for an alternative contact straight away (the one thing this sends -
    Delali, 05/10/2026: "if something bounces, just immediately escalate it").

Seeds silently on the first run so it never floods on startup. Apart from the
bounce escalation it only builds/notifies. State + watermark live in
_monitor_seen.json.
"""
import os, re, sys, json, time, subprocess
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_drafts as bd

SEEN = os.path.join(HERE, "_monitor_seen.json")
CLOUD = os.path.join(HERE, "cloud.json")
LOCAL_CP = "http://127.0.0.1:8787"
PHASE2_DUE = os.path.join(HERE, "_phase2_due")   # agent.py runs the reply check
BUILD_TRIES = 3           # an extract whose auto-build keeps failing is given up after this
TICK_MAX_AGE = 25 * 60    # a tick alive this long is stuck on a COM call
FORM_HINTS = ("haulage request", "transport request", "request form", "dts")
AUTO_FORMS = os.path.join(HERE, "_adhoc_forms", "from_mail")   # gitignored: forms saved off the mail
PUSH_DUE = os.path.join(HERE, "_push_due")   # touched when the map has something new: the agents push it now
FORM_MAILS_A_TICK = 5     # emails with forms taken in one tick; any more wait, unseen, for the next tick


def _auto_adhoc(ns, eid, fns):
    """The Haulage Request forms of one new email, processed exactly as the dashboard's Ad hoc box does, the email they
    came in kept on the job (to forward on the same chain once it is booked).

    EVERY form in the email. Only the first used to be taken, so a second form never reached the map (16/11: a rails
    form and a switch half set form for one lorry came in one email, and only the rails went on). One form goes through
    process_form.py as before; several go through mail_forms.py, which also makes forms sharing an order number ONE
    order. -> ([(on the map?, its order or why not, the form)], who sent it)"""
    if isinstance(fns, str):
        fns = [fns]
    try:
        it = ns.GetItemFromID(eid)
        sender = str(getattr(it, "SenderName", "") or "")
        mail = {"entryid": eid, "store": str(it.Parent.StoreID), "from": sender,
                "conversation": str(getattr(it, "ConversationID", "") or ""),
                "subject": str(getattr(it, "Subject", "") or ""),
                "received": it.ReceivedTime.strftime("%Y-%m-%d %H:%M")}
        atts = [it.Attachments.Item(i) for i in range(1, it.Attachments.Count + 1)]
    except Exception as e:
        return [(False, f"the form could not be saved off the email ({type(e).__name__})", ", ".join(fns))], ""
    os.makedirs(AUTO_FORMS, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d%H%M%S_")
    want, saved, failed = list(fns), [], []
    for a in atts:                  # by position, not by name: two attachments can have the same name
        fn = str(a.FileName)
        if fn not in want:
            continue
        want.remove(fn)
        lead = stamp + (f"{len(saved) + len(failed) + 1}_" if len(fns) > 1 else "")
        path = os.path.join(AUTO_FORMS, lead + re.sub(r"[^A-Za-z0-9._ -]+", "-", fn))
        try:
            a.SaveAsFile(path)
            with open(path + ".mail.json", "w", encoding="utf-8") as f:
                json.dump(dict(mail, file=fn), f)
            saved.append((fn, path))
        except Exception as e:
            failed.append((False, f"the form could not be saved off the email ({type(e).__name__})", fn))
    failed += [(False, "the form could not be saved off the email (it was not found on it)", fn) for fn in want]
    results = []
    if len(saved) == 1:
        fn, path = saved[0]
        rc, out = run(["process_form.py", path, "--mail", path + ".mail.json"])
        import process_form
        ok, what = process_form.outcome(out)
        results = [(ok, what, fn)]
    elif saved:
        rc, out = run(["mail_forms.py"] + [p for _, p in saved])
        import mail_forms
        results = mail_forms.outcomes(out, [fn for fn, _ in saved])
    if any(ok for ok, _, _ in results):
        try:
            open(PUSH_DUE, "w").close()
        except OSError:
            pass
    return results + failed, sender


def _load():
    try:
        return json.load(open(SEEN, encoding="utf-8"))
    except Exception:
        return None


def _save(d):
    tmp = SEEN + ".tmp"
    json.dump(d, open(tmp, "w", encoding="utf-8"), indent=1)
    os.replace(tmp, SEEN)


def _cps():
    """Control planes to report to: the local one (no key) + the cloud one."""
    out = [(LOCAL_CP, "")]
    try:
        c = json.load(open(CLOUD, encoding="utf-8"))
        if c.get("url") and c.get("agent_key"):
            out.append((c["url"].rstrip("/"), c["agent_key"]))
    except Exception:
        pass
    return out


def _post(path, payload):
    import urllib.request
    for url, key in _cps():
        try:
            body = json.dumps(payload).encode()
            req = urllib.request.Request(url + path, data=body,
                    headers={"Content-Type": "application/json", "X-Auth": key}, method="POST")
            urllib.request.urlopen(req, timeout=8)
        except Exception:
            pass


def report(state, detail, output="", email=None):
    _post("/api/status", {"state": state, "detail": detail, "output": output, "email": email})


def run(args):
    """Run a child job -> (returncode, output). Never raises: a child that
    times out or crashes must not take the tick down with it (the tick's state
    is already saved by then). A timeout or launch failure is returncode -1."""
    try:
        p = subprocess.run([sys.executable] + args, cwd=HERE, capture_output=True,
                           text=True, timeout=600)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as e:
        return -1, f"FAILED {' '.join(args)}: {e}"


def _folders(ns):
    dhl = bd.dhl_store(ns)
    inbox = bd.sub(dhl, "Inbox")
    adhoc = bd.sub(inbox, "ADHOC") if inbox else None
    syn = bd.sub(adhoc, "Synergy Upload") if adhoc else None
    sent = bd.sub(dhl, "Sent Items")
    return inbox, syn, sent


def _scan(folder, limit):
    if folder is None:
        return
    items = folder.Items
    try:
        items.Sort("[ReceivedTime]", True)
    except Exception:
        try:
            items.Sort("[SentOn]", True)
        except Exception:
            pass
    n = 0
    for it in items:
        n += 1
        if n > limit:
            break
        try:
            atts = [str(it.Attachments.Item(j).FileName) for j in range(1, it.Attachments.Count + 1)]
            rt = None
            for attr in ("ReceivedTime", "SentOn", "LastModificationTime"):   # inbox vs sent
                v = getattr(it, attr, None)
                if v is not None and 1990 < getattr(v, "year", 0) < 2100:
                    rt = v
                    break
            if rt is None:
                continue
            riso = datetime(rt.year, rt.month, rt.day, rt.hour, rt.minute).isoformat()
            yield (str(it.EntryID), str(it.Subject or ""), riso, atts)
        except Exception:
            continue


TREE_EVERY = 900     # full Inbox-tree BS sweep cadence (seconds)


def _tree_bs(ns, known_ids, days=30, per_folder=60):
    """BS batch/Ack emails ANYWHERE in the Inbox tree. Emails get filed fast -
    by hand or by rules - and on 21/07 two BS Acks landed straight in
    Regions/Region 2/Completed, which nothing watched, so their orders were
    never emailed. This walks every Inbox subfolder on a slow cadence; the
    per-folder cap plus the age break keeps the COM cost sane, and known_ids
    keeps it incremental."""
    out = []
    dhl = bd.dhl_store(ns)
    inbox = bd.sub(dhl, "Inbox")
    if inbox is None:
        return out
    cutoff = datetime.now() - timedelta(days=days)

    def walk(f, depth):
        if f is None or depth > 4:
            return
        try:
            items = f.Items
            items.Sort("[ReceivedTime]", True)
        except Exception:
            items = None
        if items is not None:
            n = 0
            for it in items:
                n += 1
                if n > per_folder:
                    break
                try:
                    rt = it.ReceivedTime
                    if rt is not None and datetime(rt.year, rt.month, rt.day) < cutoff:
                        break                 # newest-first: the rest is older
                except Exception:
                    pass
                try:
                    eid = str(it.EntryID)
                    if eid in known_ids:
                        continue
                    subj = str(it.Subject or "")
                    for j in range(1, it.Attachments.Count + 1):
                        fn = str(it.Attachments.Item(j).FileName)
                        low = fn.lower()
                        if (bd.is_wanted_extract(fn, subj)
                                and any(m in low or m in subj.lower() for m in bd.BS_MARKERS)):
                            out.append((eid, fn))
                            break
                except Exception:
                    continue
        try:
            for i in range(1, f.Folders.Count + 1):
                c = f.Folders.Item(i)
                if depth == 0 and str(c.Name).strip().lower() == "adhoc":
                    continue                  # Synergy Upload has its own fast path
                walk(c, depth + 1)
        except Exception:
            pass

    walk(inbox, 0)
    return out


def main():
    # The supervisor fires this every 60s whether or not the last one finished.
    # Without these guards ticks piled up (ten at once on 02/10/2026), each one
    # starting its own build / reply check, and Outlook froze and stopped
    # syncing. One tick at a time; none while Outlook is Not Responding; and
    # the tick plus the batch build it may start counts as the ONE background
    # Outlook job (agent.py's timer jobs take turns with it through the slot).
    import toolkit_switch
    if toolkit_switch.is_off():           # the dashboard's Toolkit switch is off: Outlook is left alone
        return
    import outlook_gate as gate
    if not gate.single_instance("monitor_tick"):
        return
    gate.self_destruct(TICK_MAX_AGE)      # stuck on a COM call -> kill this tick and its build
    # 45s, longer than the agent's jobs queue (30s), so the live monitor gets
    # its turn between them instead of going blind behind a queue of waiters.
    # Not while Outlook is frozen, just opened or resting after a freeze, and
    # only after the last job's breather (outlook_gate, his 30/11 "lighter").
    if gate.tick_turn("monitor_tick", 45) is None:
        return
    try:
        import win32com.client
        ns = win32com.client.Dispatch("Outlook.Application").GetNamespace("MAPI")
    except Exception:
        return
    inbox, syn, sent = _folders(ns)
    state = _load()
    seed = state is None
    if seed:
        state = {"ext_ids": [], "adhoc_ids": [], "inbox_hwm": "", "sent_hwm": ""}
    # in the order they arrived (a dict keeps it), so the trim below drops the oldest - a set's was any, and a
    # recent id dropped came back as new: rebuilt, announced again
    ext_ids = dict.fromkeys(state.get("ext_ids", []))
    adhoc_ids = dict.fromkeys(state.get("adhoc_ids", []))
    inbox_hwm = state.get("inbox_hwm", "")
    sent_hwm = state.get("sent_hwm", "")

    new_extracts, new_adhocs, new_mail = [], [], False      # new_extracts: (entry id, file)
    new_inbox_hwm, new_sent_hwm = inbox_hwm, sent_hwm
    for folder in (inbox, syn):
        for eid, subj, riso, atts in _scan(folder, 80):
            if folder is inbox:
                # the Inbox's new-mail watermark, from the same pass (this used
                # to be a second scan of the newest 40 - the same items again)
                if riso > new_inbox_hwm:
                    new_inbox_hwm = riso
                if inbox_hwm and riso > inbox_hwm:
                    new_mail = True
            forms = []
            for fn in atts:
                low = fn.lower()
                if bd.is_wanted_extract(fn, subj):
                    if eid not in ext_ids:
                        ext_ids[eid] = None
                        new_extracts.append((eid, fn))
                elif (low.endswith((".xlsx", ".xlsm", ".pdf"))
                      and any(h in low or h in subj.lower() for h in FORM_HINTS)):
                    forms.append(fn)
            # Every form in the email goes together - one per email used to be taken, the rest never seen again. And
            # an email past what one tick takes is left unseen for the next tick: it used to be marked seen and
            # dropped, unprocessed (the seeding pass still marks everything, as ever).
            if forms and eid not in adhoc_ids and (seed or len(new_adhocs) < FORM_MAILS_A_TICK):
                adhoc_ids[eid] = None
                new_adhocs.append((eid, forms, subj))
    # slow full-tree sweep for BS files filed outside the watched folders
    if time.time() - state.get("last_tree", 0) > TREE_EVERY:
        try:
            for eid, fn in _tree_bs(ns, ext_ids):
                ext_ids[eid] = None
                new_extracts.append((eid, fn))
        except Exception:
            pass
        state["last_tree"] = time.time()
    # ALSO watch Sent Items: when YOU send a "booked in" message, phase2 check's
    # booked-sweep runs live and drops that order from the tracker (never chased).
    for eid, subj, riso, atts in _scan(sent, 40):
        if riso > new_sent_hwm:
            new_sent_hwm = riso
        if sent_hwm and riso > sent_hwm:
            new_mail = True

    # Save what this tick has SEEN before doing anything slow. The state used to
    # be saved only after the build / reply check below (minutes each), so any
    # tick that overlapped read the old state, saw the same "new" extract and
    # the same "new" mail, and started the same heavy job again.
    state["ext_ids"] = list(ext_ids)[-500:]
    state["adhoc_ids"] = list(adhoc_ids)[-500:]
    state["inbox_hwm"] = new_inbox_hwm
    state["sent_hwm"] = new_sent_hwm
    _save(state)

    if seed:
        return
    if new_mail:
        # New mail in or out: ask the local agent for a reply check. It used to
        # run right here under a 600s limit - but a check can take 13 minutes,
        # so it was killed before saving, and it kept the live monitor off the
        # slot for the whole time. The agent runs it under the gate with a
        # proper budget, and never sooner than 5 minutes after the last one.
        try:
            open(PHASE2_DUE, "w").close()
        except OSError:
            pass
        # A bounce is new mail too. Escalate it while the contact's silence still
        # costs something - 7115888's bounce sat unnoticed for three days.
        if os.path.exists(os.path.join(HERE, "bounce_escalate.enabled")):
            _bounces(ns)
    if new_extracts:
        _build(state, new_extracts)
    if new_adhocs:
        mapped, flagged = [], []
        for eid, fns, subj in new_adhocs:
            forms = [fn for fn in fns if fn.lower().endswith((".xlsx", ".xlsm"))
                     and "dts" not in fn.lower() and "dts" not in subj.lower()]
            flagged += [fn for fn in fns if fn not in forms]
            if not forms:
                continue
            try:                            # nothing here may take the tick (extracts, replies) down with it
                results, sender = _auto_adhoc(ns, eid, forms)
            except Exception as e:
                results, sender = [(False, f"{type(e).__name__}: {e}", ", ".join(forms))], ""
            for ok, what, fn in results:
                if ok and not what:             # a form folded into the order named before it
                    continue
                (mapped if ok else flagged).append(
                    f"{what} from {sender or 'the email'}" if ok else f"{fn} ({what})")
        if mapped:
            report("done", "New ad hoc on the map: " + "; ".join(mapped)
                   + " - its brief has the Upload button." + (f" Not processed: {'; '.join(flagged)}"
                                                              " - use the DTS / Ad-hoc box." if flagged else ""))
        elif flagged:
            report("done", "New ad-hoc form arrived: " + "; ".join(flagged)
                   + " - process it from the DTS / Ad-hoc box.")


REVIEW_STATES = ("preview_ready", "batch_ready", "sites_needed", "found")


def _review_open():
    """True if EITHER dashboard is showing something waiting on Delali (or we
    cannot tell) - a monitor notice must never wipe a review he is in."""
    import urllib.request
    for url, key in _cps():
        try:
            req = urllib.request.Request(url + "/api/status", headers={"X-Auth": key})
            st = json.loads(urllib.request.urlopen(req, timeout=8).read() or b"{}")
            if st.get("state") in REVIEW_STATES:
                return True
        except Exception:
            if key:                      # the cloud one matters; the local CP may simply be down
                return True
    return False


def _bounces(ns):
    """Escalate new bounces, then post what is waiting - one combined notice,
    and only when no review is open (notices keep in the state file till then)."""
    try:
        import bounce_escalate
        bounce_escalate.run(ns, send=True)
    except Exception as e:
        try:
            st = bounce_escalate._load() or {}
            bounce_escalate._note(st, f"Bounce check failed: {e}")
            bounce_escalate._save(st)
        except Exception:
            pass
    try:
        import bounce_escalate
        lines = bounce_escalate.take_unreported(clear=False)
        if lines and not _review_open():
            report("done", f"{len(lines)} bounce update(s) - {lines[-1][12:150]}", "\n".join(lines))
            bounce_escalate.take_unreported(clear=True)
    except Exception:
        pass


def _build(state, new_extracts):
    """Auto-build the batch for newly arrived extracts, and only ever announce
    a batch THIS build wrote. If the build fails, put the extracts back as
    unseen so the next tick tries again (up to BUILD_TRIES times) - they are
    already saved as seen, and a one-off error line is easily overwritten."""
    if _review_open():
        # he is reviewing a batch (or there's no telling): a rebuild now would change the file under the rows he
        # ticked, and the send applies his ticks to whatever it holds. Left unseen, no try spent: built once it closes
        held = {eid for eid, _fn in new_extracts}
        state["ext_ids"] = [e for e in state.get("ext_ids", []) if e not in held]
        _save(state)
        return
    batch_path = os.path.join(HERE, "_pending_batch.json")
    names = ", ".join(fn for _eid, fn in new_extracts[:2])

    def mtime():
        try:
            return os.path.getmtime(batch_path)
        except OSError:
            return None

    before = mtime()
    rc, out = run(["build_drafts.py", "batch"])
    tries = state.setdefault("build_tries", {})
    if rc != 0:
        retry = []
        for eid, _fn in new_extracts:
            tries[eid] = tries.get(eid, 0) + 1
            if tries[eid] < BUILD_TRIES:
                retry.append(eid)
        if retry:
            state["ext_ids"] = [e for e in state.get("ext_ids", []) if e not in retry]
        _save(state)
        report("error", f"New extract arrived ({names}) but the automatic batch build did not "
               + ("finish - trying again in a minute." if retry
                  else f"finish after {BUILD_TRIES} tries - press Build to run it."),
               out[-400:])
        return
    for eid, _fn in new_extracts:
        tries.pop(eid, None)
    _save(state)
    batch = []
    if mtime() != before:                 # this build wrote it - not a stale one
        try:
            batch = json.load(open(batch_path, encoding="utf-8"))
        except Exception:
            batch = []
    if batch:
        loose = [e for e in batch if e.get("loose_ballast")]
        pri = ("PRIORITY - LOOSE BALLAST: "
               + "; ".join(" / ".join(e.get("orders", [])) for e in loose[:3]) + ". ") if loose else ""
        report("batch_ready", pri + f"New extract arrived ({names}) - batch built, "
               f"{len(batch)} email(s) to review, then send.", "", batch)
    else:
        report("done", f"New extract arrived ({names}) - nothing new to email.")


if __name__ == "__main__":
    main()
