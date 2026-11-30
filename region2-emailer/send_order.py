"""
Manual order send.

Give it an order number; it searches your Outlook (Synergy Upload + Inbox) for
the Haulier Extract that contains it, builds the email(s) for that order using
the SAME grouping (one per contact+site+date), and previews them. A pasted order
is a deliberate pick, so the region + supplier-rails filters are NOT applied here.

    python send_order.py 6054999          # find + preview (never sends)
    python send_order.py 6054999 send     # actually send (only after you've okayed the preview)
"""
import sys, os, re, time, zipfile
from collections import OrderedDict
import win32com.client
import build_drafts as bd
import metrics
import order_index
import tracker


# How the last deep scan went. `cut_short` matters: a scan that ran out of
# budget has NOT proved the order is missing, and must never be reported as if
# it had.
LAST_SCAN = {"files": 0, "cut_short": False, "seconds": 0}

SCAN_BUDGET = 150          # seconds, per order, for the whole-mailbox scan

# Which subfolder to walk first. Outlook hands them over in its own order, which
# put a dozen people's name-folders ahead of everything useful: a real search
# spent 124 of its 136 seconds in Tennant, Zoe, Alex, Dario, Eddy, Gulzar,
# Kelly and a huge Completed archive before it ever reached Region 2, NR, Media
# Sets and ADHOC - the four folders extracts actually arrive in. Same scan, same
# files, just the likely ones first.
FIRST = ("region", "synergy", "haulier", "extract", "upload", "nr", "adhoc",
         "ad hoc", "media", "order")
LAST = ("completed", "archive", "old", "done", "deleted")


def _folder_rank(name):
    n = str(name or "").strip().lower()
    if any(k in n for k in LAST):
        return 2
    if any(k in n for k in FIRST):
        return 0
    return 1


def progress(msg):
    """A line the agent relays straight to the dashboard while it works.

    A search that takes minutes and says nothing is indistinguishable from a
    search that is broken - which is how two of them ended up queued behind
    each other. Anything printed with this prefix reaches the browser within a
    couple of seconds, so the wait always shows what is actually happening.

    Never let this be the thing that kills a search: it prints folder names,
    and a console encoding that cannot represent one of them would otherwise
    raise straight through the scan.
    """
    try:
        print(f"PROGRESS {msg}", flush=True)
    except Exception:
        try:
            print("PROGRESS " + str(msg).encode("ascii", "replace").decode(),
                  flush=True)
        except Exception:
            pass


def say(msg):
    """print, for a line after a Send: a subject the console's codepage can't show must never stop SEND_RESULT going
    out, or the agent reads NOTHING SENT, keeps the email, and a resend sends it twice."""
    try:
        print(msg, flush=True)
    except Exception:
        try:
            print(str(msg).encode("ascii", "replace").decode(), flush=True)
        except Exception:
            pass


def extract_contains(path, order):
    """Fast check: is this order number's text inside the xlsx?"""
    try:
        with zipfile.ZipFile(path) as z:
            for name in z.namelist():
                if name.endswith(".xml") and ("sharedstrings" in name.lower() or "sheet" in name.lower()):
                    if order.encode() in z.read(name):
                        return True
    except Exception:
        return False
    return False


def find_extract(ns, order, limit=None, budget=None):
    # A pasted order is a deliberate pick: search EVERY spreadsheet attachment
    # in EVERY folder, whole history, newest first. Inbox tree first (that is
    # where extracts live), then the rest of the mailbox.
    #
    # `budget` caps that in seconds. Uncapped it is genuinely unbounded - an
    # order that is in NO extract costs a walk of the entire mailbox, opening
    # every spreadsheet in it, and the agent runs one job at a time so nothing
    # else moves until it finishes. 5033691 spent five minutes to conclude
    # nothing, twice over, because the second search was queued behind the
    # first. Running out of budget is reported as "searched this far", never as
    # "not in any extract" - a cut-short search must not be able to masquerade
    # as a definitive miss.
    dhl = bd.dhl_store(ns)
    tmp = os.path.join(bd.HERE, "_search.xlsx")
    base = str(order).split("-")[0]
    seen = {"files": 0, "said": 0.0, "cut": False}
    started = time.time()

    def out_of_time():
        if budget is not None and time.time() - started > budget:
            seen["cut"] = True
            return True
        return False

    def scan(folder):
        """This folder's own items only - the tree is walked flat, see below."""
        if out_of_time():
            return None
        try:
            items = folder.Items
        except Exception:
            items = None
        if items is not None:
            try:
                items.Sort("[ReceivedTime]", True)
            except Exception:
                pass
            n = 0
            for it in items:
                n += 1
                if limit and n > limit:
                    break
                if n % 25 == 0 and out_of_time():
                    return None
                try:
                    for j in range(1, it.Attachments.Count + 1):
                        att = it.Attachments.Item(j)
                        fn = str(att.FileName)
                        if not fn.lower().endswith((".xlsx", ".xlsm")):
                            continue
                        att.SaveAsFile(tmp)
                        seen["files"] += 1
                        # Every second or so, not every file: the point is to
                        # show it is moving, not to flood the status endpoint.
                        if time.time() - seen["said"] > 1.5:
                            seen["said"] = time.time()
                            progress(f"searching {folder.Name} — "
                                     f"{seen['files']} spreadsheet(s) opened…")
                        if extract_contains(tmp, base):
                            return fn
                except Exception:
                    continue
        return None

    # Flat, not depth-first. Ranking each folder against its own siblings looked
    # right and did nothing: "Find Haulier" ranks first and CONTAINS the huge
    # Completed archive, so descending into it went straight back to opening
    # hundreds of archived spreadsheets before Region 2 was touched. Collecting
    # every folder first and ordering the whole list means the likely folders
    # really are searched first, wherever they sit in the tree.
    def collect(folder, out, depth=0):
        if depth > 6:
            return
        # Never the Outbox. Reading a queued email's attachments there takes it
        # out of the send queue - it sits in the Outbox, "not submitted", and
        # never goes (two ring-round asks stuck exactly like that on
        # 02/10/2026). The background reply check reaches this search, so it
        # was quietly un-sending mail. order_index already skips it.
        try:
            if str(folder.Name).strip().lower() == "outbox":
                return
        except Exception:
            return
        out.append(folder)
        try:
            for i in range(1, folder.Folders.Count + 1):
                collect(folder.Folders.Item(i), out, depth + 1)
        except Exception:
            pass

    everything = []
    inbox = bd.sub(dhl, "Inbox")
    if inbox is not None:
        collect(inbox, everything)          # Inbox tree first...
    try:
        for i in range(1, dhl.Folders.Count + 1):
            f = dhl.Folders.Item(i)
            if f.Name.strip().lower() != "inbox":
                collect(f, everything)      # ...then the rest of the mailbox
    except Exception:
        pass

    # Stable, so within a rank the Inbox tree still comes first.
    try:
        everything.sort(key=lambda f: _folder_rank(f.Name))
    except Exception:
        pass

    fn = None
    for folder in everything:
        try:
            fn = scan(folder)
        except Exception:
            continue
        if fn or seen["cut"]:
            break
    LAST_SCAN.update(files=seen["files"], cut_short=seen["cut"],
                     seconds=round(time.time() - started))
    return (tmp, fn) if fn else (None, None)


CODE_PAT = re.compile(r"^\d{3,4}/\d{3,}")


def pick_product(r, C):
    """Readable text and short code, whichever columns they sit in.
    Haulier extracts keep text in 'Product / Service Code'; BS/Master batches
    swap the two columns."""
    a = bd.clean(r[C["prod"]]) if C["prod"] is not None else ""
    b = bd.clean(r[C["prod_code"]]) if C["prod_code"] is not None else ""
    if CODE_PAT.match(a) and b and not CODE_PAT.match(b):
        return b, a   # swapped layout: text was in Description
    return a, b


def _gkey(r, C):
    return (bd.email_of(r[C["dcon"]]), bd.clean(r[C["dpc"]]), bd.fdate(r[C["date"]]))


def _rows_for(path, tok):
    """(rows, C, base_rows) if this workbook really carries `tok`, else None.

    A workbook with no "Customer Order No" column cannot answer for any order -
    and indexing a row with C["order"]=None raises TypeError, which used to
    surface as a crash rather than an honest miss.
    """
    if not path:
        return None
    rows, C = bd.load_rows(path)
    if C.get("order") is None:
        return None
    target = tok.split("-")[0]
    base = [r for r in rows if r[C["order"]] and bd.base_order(r[C["order"]]) == target]
    return (rows, C, base) if base else None


def resolve_orders(ns, order_string):
    """Look up every order number typed (space/comma/;/ / /+/& separated) and
    return their rows plus same-recipient siblings from each order's extract.

    Returns (collected, tokens, not_found) where collected is a list of
    (row, C, source_filename) - rows may come from several files/layouts."""
    tokens = [t for t in re.split(r"[\s,;/+&]+", str(order_string).strip()) if t]
    collected, not_found = [], []
    tmp = os.path.join(bd.HERE, "_search.xlsx")
    for tok in tokens:
        # The index is a FAST PATH, never the final word. Each entry points at
        # ONE email's attachment, and that pointer goes stale: the same filename
        # is re-sent with a different layout, or the copy it recorded is a
        # summary sheet with no order column. 7115288 was indexed to an extract
        # whose indexed copy loaded 22 rows and NO order column, while the same
        # filename on another mail had the order in it - and the search said
        # "not in any extract" for an order that was plainly there. So when the
        # indexed copy does not actually yield the order, fall through to the
        # deep scan of every spreadsheet in the mailbox rather than giving up.
        path, fn = order_index.lookup(ns, tok, tmp)
        got = _rows_for(path, tok)
        if got is None:
            # Before paying for the deep scan: bring the index up to date. It is
            # incremental - only mail newer than each folder's last scan is read
            # - and the ordinary reason for a miss is an order that arrived
            # since the last refresh, which is exactly what that picks up.
            # Seconds against minutes: 5033840 was missing from the index and
            # its search spent EIGHT MINUTES walking the whole mailbox, opening
            # every spreadsheet in it, while the dashboard sat there saying
            # nothing. Try the cheap answer before the expensive one.
            progress(f"{tok} not in the index - refreshing it (a few seconds)…")
            try:
                order_index.refresh(ns=ns, budget=45, quiet=True,
                                    max_items_per_folder=400)
            except Exception:
                pass
            path, fn = order_index.lookup(ns, tok, tmp)
            got = _rows_for(path, tok)
        if got is None:
            progress(f"{tok} still not indexed - searching every spreadsheet "
                     f"in the mailbox. This is the slow path.")
            path, fn = find_extract(ns, tok, budget=SCAN_BUDGET)
            got = _rows_for(path, tok)
        if got is None:
            not_found.append(tok)
            continue
        rows, C, base_rows = got
        keys = {_gkey(r, C) for r in base_rows}   # same contact+site+date -> one email
        for r in rows:
            if r[C["order"]] and _gkey(r, C) in keys:
                collected.append((r, C, fn))
        # ... and its lines on any other sheet: an order's British Steel line and its Inframat line come apart (a site
        # was told "x10 rails" of an order that was also 32 bullhead, 09/10). build_from_collected drops true repeats.
        for path2, fn2 in order_index.lookup_all(ns, tok, tmp):
            if fn2 == fn:
                continue
            more = _rows_for(path2, tok)
            if more:
                rows2, C2, base2 = more
                keys2 = {_gkey(r, C2) for r in base2}
                collected += [(r, C2, fn2) for r in rows2 if r[C2["order"]] and _gkey(r, C2) in keys2]
    return collected, tokens, not_found


def build_from_collected(collected):
    """Group collected rows by contact+site+date (like the daily batch) and
    build one email per group. De-duplicates rows that appear in more than one
    file so a repeated order can't double a quantity."""
    groups = OrderedDict()
    seen = set()
    for r, C, fn in collected:
        dedup = (str(r[C["order"]]), bd.clean(r[C["prod"]]), str(r[C["qty"]]),
                 bd.fdate(r[C["date"]]), bd.clean(r[C["dpc"]]))
        if dedup in seen:
            continue
        seen.add(dedup)
        groups.setdefault(_gkey(r, C), []).append((r, C, fn))
    emails = []
    for (em, dpc, dd), bundle in groups.items():
        r0, C0, _ = bundle[0]
        orders = sorted(set(bd.base_order(r[C["order"]]) for r, C, _ in bundle))
        wsite = r0[C0["dpoint"]] if C0.get("dpoint") is not None else ""
        pos = bd.pos_of(bundle)
        subject = bd.subject_for(orders, wsite, r0[C0["daddr"]], dpc, pos)
        picked = [pick_product(r, C) for r, C, _ in bundle]
        items = [(r[C["qty"]], p[0]) for (r, C, _), p in zip(bundle, picked)]
        nm = bd.firstname(r0[C0['dcon']])
        text, html, message = bd._bodies(nm, items, dd, pos)
        pcodes = sorted({p[1] for p in picked if p[1]})
        source = " + ".join(sorted({fn for _, _, fn in bundle if fn}))
        emails.append(dict(to=em, cc="", name=nm, subject=subject, body=text, html=html,
                           message=message, items=len(items), date=dd, area=bd.area(dpc),
                           orders=orders, po=dict(pos), product_codes=pcodes,
                           lines=bd.order_lines(bundle, items, [p[1] for p in picked]),
                           materials=bd.product_summary(items),
                           site=bd.clean(r0[C0['daddr']]), postcode=dpc, source=source,
                           worksite=bd.worksite_of(wsite),
                           collections=bd.collections_of(bundle),
                           collection_site=(bd.collections_of(bundle) or [{"site": ""}])[0]["site"],
                           collection_pc=(bd.collections_of(bundle) or [{"pc": ""}])[0]["pc"]))
    return emails


PENDING = os.path.join(bd.HERE, "_pending_email.json")
PENDING_HAULIER = os.path.join(bd.HERE, "_pending_haulier.json")


def send_haulier(ns):
    """Send a haulier cover-request from the dashboard's haulier list ("would
    you be able to cover the job below"). Deliberately NOT tracker-logged: the
    tracker chases DELIVERY CONTACTS for missing details, and enrolling a
    haulier request would chase the haulier as if they were the customer (the
    untracked-order recovery excludes these for the same reason)."""
    import json as _json
    e = _json.load(open(PENDING_HAULIER, encoding="utf-8"))
    if e.get("what") == "om_alt_contact":
        # a DTS's site can't be reached: Supplier Queries, sent on the DTS's own thread (om_contact, his rule 09/11)
        import om_contact
        ok, said = om_contact.send(ns, e)
        if ok:
            try:
                os.remove(PENDING_HAULIER)   # done - never resendable by accident
            except Exception:
                pass
            say(f"Supplier Queries request {said}")
            say("SEND_RESULT sent=1")
            return 1
        say(f"NOT sent: {said}")
        say("SEND_RESULT sent=0")
        return 0
    to, cc, _removed = bd.clean_to_cc(e.get("to", ""), e.get("cc", ""))
    if not to:
        print("No recipient - nothing sent.")
        print("SEND_RESULT sent=0")
        return 0

    # Every cover request passes through here, so this is where the ask and the
    # order record get held up against each other. It only ever PRINTS. The
    # 7115316 ask on 14/09 read "15x aggregate" and looked doubled against a
    # database that had dropped one of the order's three lines - the ask was
    # right - so a check like this refusing a send would have cost more than
    # it saved. It says what differs; the desk knows which side is right.
    try:
        import ask_check
        for lvl, text in ask_check.check(str(e.get("message") or ""), e.get("orders", [])):
            print(f"  ~~ {text}")
    except Exception as ex:
        print(f"(the ask check did not run: {ex})")

    import win32com.client
    outlook = win32com.client.Dispatch("Outlook.Application")
    acct = dhl_account(ns)
    m = outlook.CreateItem(0)
    m.To = to
    if cc:
        m.CC = cc
    m.Subject = str(e.get("subject") or "Delivery")[:150]
    bd._attach_qr(m)
    # ad hoc cover requests forward the FILLED REQUEST FORM itself - the
    # haulier gets every detail exactly as the requester wrote it
    ff = str(e.get("form_file") or "").strip()
    if ff:
        fpath = os.path.join(bd.HERE, "_adhoc_forms", os.path.basename(ff))
        if os.path.exists(fpath):
            m.Attachments.Add(fpath)
            print(f"attached form: {os.path.basename(fpath)}")
        else:
            print(f"!! form attachment {ff} missing - sending WITHOUT it")
    m.HTMLBody = bd.html_from_message(str(e.get("message") or ""))
    if not bind_account(m, acct):
        print("ABORT: could not bind DHL account - NOT sent.")
        print("SEND_RESULT sent=0")
        return 0
    subject = str(m.Subject)   # the COM item can be invalid after Send
    import send_guard
    ok, why = send_guard.send(m, e.get("what") or "haulier request")
    if not ok:
        print(f"NOT sent: {why}")
        print("SEND_RESULT sent=0")
        return 0
    # From here the email is GONE - nothing below may turn a real send into a
    # reported failure (24/07: metrics.log was called with `kind` twice, the
    # TypeError ate the success line, the dashboard said "failed" for an email
    # already in Sent Items - one press away from double-sending to a haulier).
    try:
        ns.SendAndReceive(False)
        metrics.log("email_sent", what=e.get("what") or "haulier_request", to=to,
                    orders=e.get("orders", []))
        # Remember WHO was asked, so the brief can show it and the same haulier
        # doesn't get asked twice. The Sent Items sweep would find this anyway,
        # but not until the next refresh - and the double-ask usually happens in
        # the same sitting. A materials-team escalation is not a haulier ask (a
        # stand-down must never tell a team to "disregard" a job): it leaves CTMS
        # a " - Escalated DO dd/mm" note to write instead (his rule, 30/10).
        try:
            if e.get("what") == "alt_contact":
                import ctms_todo
                ctms_todo.escalated(e.get("orders", []))
                tracker.escalated(e.get("orders", []))     # no longer shown as due escalating
            else:
                import haulier_asks
                haulier_asks.record(e.get("orders", []), e.get("haulier") or to, to)
        except Exception:
            pass
        os.remove(PENDING_HAULIER)   # done - never resendable by accident
    except Exception as ex:
        say(f"(post-send bookkeeping hiccup, email IS sent: {ex})")
    say(f"Haulier request sent to {to}: {subject}")
    say("SEND_RESULT sent=1")
    return 1


def save_pending(emails):
    import json
    slim = [{k: e.get(k) for k in ("to", "cc", "name", "subject", "message", "date", "area",
                                   "orders", "product_codes", "materials", "site",
                                   "postcode", "source", "po")} for e in emails]
    with open(PENDING, "w", encoding="utf-8") as f:
        json.dump(slim, f, indent=1, default=str)


def send_pending(ns, only=None):
    """Send from _pending_email.json (possibly edited). `only` is the index of
    the ONE staged email to send; None keeps the send-everything behaviour.

    Two things this got wrong, both found on 04/09/2026.

    It sent the whole file. Review & send shows ONE email and asks "Send this
    email?", so a queue that had quietly grown to three would have sent an ad
    hoc date query, a synergy notice to seven colleagues and a haulier cover
    request on a single click, having displayed only the first of them.

    Nothing was removed once sent, which is how the queue grew in the first
    place. A sent email is now dropped from the file, so the same one cannot go
    twice and the panel empties as it is worked through.
    """
    import json
    emails = json.load(open(PENDING, encoding="utf-8"))
    if only is not None and str(only).strip() != "":
        try:
            idx = int(only)
            picked = [emails[idx]]
        except (ValueError, IndexError):
            print(f"ABORT: staged email {only} does not exist ({len(emails)} staged) - nothing sent.")
            print("SEND_RESULT sent=0")
            return 0
    else:
        picked = list(emails)
    for e in picked:
        e["html"] = bd.html_from_message(e.get("message", ""))
        e["body"] = e.get("message", "") + "\n\n\n" + bd.SIGNATURE
    n = send_emails(ns, picked)
    if n:
        keep = [e for e in emails if not any(e is p for p in picked)]
        with open(PENDING, "w", encoding="utf-8") as f:
            json.dump(keep, f, indent=1)
        if keep:
            print(f"  {len(keep)} email(s) still staged for Review & send.")
    return n


def send_batch_pending(ns, sel="all"):
    """Send today's extract batch from _pending_batch.json. `sel` is 'all' or a
    comma-separated list of row indices (the ones ticked on the dashboard), so
    the user can drop any before sending. Each email's HTML is rebuilt from its
    message text, exactly like a single reviewed send."""
    import json
    emails = json.load(open(bd.PENDING_BATCH, encoding="utf-8"))
    if sel and str(sel) != "all":
        idx = {int(x) for x in str(sel).split(",") if x.strip().isdigit()}
        emails = [e for i, e in enumerate(emails) if i in idx]
    for e in emails:
        e["html"] = bd.html_from_message(e.get("message", ""))
        e["body"] = e.get("message", "") + "\n\n\n" + bd.SIGNATURE
    return send_emails(ns, emails)


def me_smtp():
    """The address the toolkit sends AS. team.json's "me" wins over the
    built-in constant, so a mailbox rename doesn't need a code change."""
    try:
        return str(bd.team_config().get("me") or bd.DHL_SMTP).strip().lower()
    except Exception:
        return bd.DHL_SMTP


def acct_smtp(a):
    """An Outlook Account's real SMTP address.

    Account.SmtpAddress comes back EMPTY, or as an X.500 DN, on some Exchange
    configurations - the same quirk home_tick._sender_smtp() already works
    around for message senders. Without a fallback, dhl_account() returns None
    on a perfectly healthy profile, and then EVERY send path in the toolkit
    aborts: site contacts, hauliers, chasers, wait-list releases, the rail
    plan and handover all gate on this one lookup.
    """
    try:
        s = str(a.SmtpAddress or "").strip()
    except Exception:
        s = ""
    if "@" in s:
        return s.lower()
    try:                                    # Exchange DN -> real SMTP
        p = str(a.CurrentUser.AddressEntry.GetExchangeUser().PrimarySmtpAddress or "").strip()
        if "@" in p:
            return p.lower()
    except Exception:
        pass
    try:                                    # some profiles name the account by address
        d = str(a.DisplayName or "").strip()
        if "@" in d:
            return d.lower()
    except Exception:
        pass
    return s.lower()


def dhl_account(ns):
    want = me_smtp()
    seen = []
    accts = ns.Accounts
    for i in range(1, accts.Count + 1):
        a = accts.Item(i)
        got = acct_smtp(a)
        seen.append(got or "(no address)")
        if got == want:
            return a
    # Say WHICH accounts were found. "DHL account not found" on its own sends
    # you looking at Outlook with no idea what it was looking for.
    print(f"!! no Outlook account matches {want!r} - accounts present: "
          f"{', '.join(seen) or 'none'}")
    return None


def bind_account(mail, acct):
    """Set SendUsingAccount reliably. Plain assignment is silently ignored by
    some pywin32 versions (the 5033351 misfire), so use the raw property-put
    and then VERIFY the account actually took."""
    try:
        mail._oleobj_.Invoke(64209, 0, 8, 0, acct)   # DISPID for SendUsingAccount
    except Exception:
        try:
            mail.SendUsingAccount = acct
        except Exception:
            pass
    try:
        return acct_smtp(mail.SendUsingAccount) == me_smtp()
    except Exception:
        return False


def send_emails(ns, emails):
    outlook = win32com.client.Dispatch("Outlook.Application")
    acct = dhl_account(ns)
    if acct is None:
        print("ABORT: DHL account not found in Outlook - nothing sent.")
        return 0
    sent = 0
    for e in emails:
        to, cc, removed = bd.clean_to_cc(e.get("to", ""), e.get("cc", ""))
        if removed:
            print(f"   (removed your own address from recipients: {', '.join(removed)})")
        if not to:
            print(f"   ! no recipient, skipped: {e['subject']}")
            continue
        m = outlook.CreateItem(0)
        m.To = to
        if cc:
            m.CC = cc
        m.Subject = e["subject"]
        bd._attach_qr(m)
        # Optional attachments, by absolute path. send_haulier could already do
        # this; the reviewed-email path could not, so anything that needed a
        # sheet attaching had to go out by hand.
        # A single filename is a list of ONE, not a list of characters. When
        # attach arrived as a bare string this loop walked it letter by
        # letter, and "." is a folder, so Outlook refused the whole send -
        # the seasonal cover request never left, and the failure read like
        # Outlook being broken rather than one wrong key in the queue.
        att = e.get("attach") or []
        if isinstance(att, str):
            att = [att]
        for p in att:
            if p and not os.path.isabs(p):
                p = os.path.join(bd.HERE, p)
            # isfile, not exists: a directory "exists" and Outlook throws on
            # it, taking the email with it.
            if p and os.path.isfile(p):
                m.Attachments.Add(p)
                print(f"   attached: {os.path.basename(p)}")
            else:
                print(f"   !! attachment missing, sending WITHOUT it: {p}")
        # The queue is written by several producers and they do not agree on
        # the key. waitlist stages "body"/"html"; seasonal, media_sets,
        # upload_notice, date_query, bounce_escalate, stand_down and handover
        # all stage "message". e["body"] therefore raised KeyError on most of
        # them - and raised it AFTER the earlier emails in the same batch had
        # already gone, so sending the two seasonal cover requests on 09/10
        # left Revis sent, DEO not sent, and the queue untouched. Only
        # checking Sent Items before the retry stopped Revis going twice.
        text = e.get("message") or e.get("body") or ""
        if not (e.get("html") or text.strip()):
            print(f"   ! no body text, skipped: {e['subject']}")
            continue
        m.HTMLBody = e.get("html") or bd.html_from_message(text)
        if not bind_account(m, acct):
            print(f"   ! could not bind DHL account - NOT sending: {e['subject']}")
            continue
        import send_guard
        ok, why = send_guard.send(m, "email")
        if not ok:
            print(f"   ! NOT sent ({why}): {e['subject']}")
            continue
        # no_track: this is not an email to a DELIVERY contact. The tracker
        # chases delivery contacts for missing details, so enrolling a haulier
        # cover request here would chase the haulier as if they were the
        # customer - the same reason send_haulier is not tracker-logged.
        if not e.get("no_track"):
            try:
                # Only the orders the email that went NAMES (tracker.named): Review & send lets the subject and
                # message be edited before it goes, and an order taken out of them was not asked about.
                said = "\n".join(str(x or "") for x in (e["subject"], text, e.get("html")))
                ords = tracker.named(e.get("orders", []), said)
                left = [o for o in e.get("orders", []) if o not in ords]
                if left:
                    say(f"   !! the email does not name {' / '.join(map(str, left))} - not tracked as emailed")
                if ords:
                    tracker.log(orders=ords, to=to, name=e.get("name", ""),
                                product_codes=e.get("product_codes", []), materials=e.get("materials", ""),
                                site=e.get("site", ""), postcode=e.get("postcode", ""), delivery_date=e["date"],
                                source=e.get("source", ""), status="sent",
                                worksite=e.get("worksite", ""),
                                collection_site=e.get("collection_site", ""),
                                collection_pc=e.get("collection_pc", ""),
                                collections=e.get("collections"),
                                po={o: p for o, p in (e.get("po") or {}).items() if o in ords} if left
                                else e.get("po"))
            except Exception as ex:
                # the email is GONE: still counted, or SEND_RESULT says none went and a resend sends it twice
                say(f"   !! SENT, but the tracker's record of it failed ({ex}): {e.get('subject')}")
        else:
            try:    # but DO remember we asked, so the brief shows it
                import haulier_asks
                haulier_asks.record(e.get("orders", []), e.get("haulier") or to, to)
            except Exception:
                pass
        # a chase passes _metric="chase_sent" so it isn't counted as fresh outreach
        metrics.log(e.get("_metric") or "email_sent", orders=e.get("orders", []), to=to)
        sent += 1
    if sent:
        try:
            ns.SendAndReceive(False)   # flush the outbox immediately
        except Exception:
            pass
    return sent


def main():
    if len(sys.argv) < 2:
        print("Usage: python send_order.py <order#> [send]  |  python send_order.py sendjson")
        return
    order = sys.argv[1].strip()
    mode = sys.argv[2] if len(sys.argv) > 2 else "preview"
    try:
        sys.stdout.reconfigure(errors="replace")   # a name the codepage lacks must never stop a batch half sent
    except Exception:
        pass
    ns = bd.get_ns()
    if order == "sendjson":
        only = sys.argv[2] if len(sys.argv) > 2 else None   # send just that one
        n = send_pending(ns, only)
        print(f"Sent {n} email(s) from your DHL account (edited version).")
        print(f"SEND_RESULT sent={n}")
        return
    if order == "sendhaulier":
        send_haulier(ns)
        return
    if order == "sendbatch":
        sel = sys.argv[2] if len(sys.argv) > 2 else "all"
        n = send_batch_pending(ns, sel)
        print(f"Sent {n} email(s) from your DHL account (batch).")
        print(f"SEND_RESULT sent={n}")
        return

    collected, tokens, not_found = resolve_orders(ns, order)
    if not collected:
        print(f"Not found anywhere in the mailbox: {' '.join(tokens)}. (Check the order reference.)")
        return
    emails = build_from_collected(collected)

    # Grouping guard: several typed orders that resolve to DIFFERENT recipients
    # must not be forced into one send - refuse and let them go separately.
    if len(emails) > 1:
        who = "; ".join(f"{e['to']} ({' / '.join(e['orders'])})" for e in emails)
        print("ERROR: those orders go to DIFFERENT recipients, so they can't be "
              f"one email — nothing prepared. Send them separately:\n  {who}")
        return
    if not_found:
        print(f"(note: not found and skipped: {' '.join(not_found)})")

    for e in emails:
        print("=" * 70)
        print(f"To:      {e['to']}\nSubject: {e['subject']}   [area {e['area']}]")
        if bd.is_past(e.get("date")):
            # Say it on the preview, not just in the wording: the reader needs to
            # know they are looking at a job that has already been and gone
            # before they press Send.
            print(f"!! DELIVERY DATE {e['date']} HAS PASSED - this is a follow-up on"
                  " the outcome, not a request to arrange the delivery. Check it"
                  " is still worth sending.")
        print("-" * 70)
        print(e["body"])
        print()
    if mode == "send":
        print("Sending...")
        n = send_emails(ns, emails)
        print(f"Sent {n} email(s) from your DHL account.")
        print(f"SEND_RESULT sent={n}")
    else:
        save_pending(emails)
        print(f"(preview only - {len(emails)} email(s) ready. Nothing sent.)")


if __name__ == "__main__":
    main()
