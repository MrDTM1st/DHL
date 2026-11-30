"""One way out for every email the toolkit sends (his 30/11 move of the engine onto the work PC).

Two refusals, both before anything leaves:

  - Outlook isn't connected to the mail server. From Fri 27/11 evening the home PC's Outlook sat "cached
    disconnected" (DHL had blocked its sign-in). A send there went into its Outbox and nowhere else, while the toolkit
    said "sent" - a cover request to a haulier on 30/11 among them. ExchangeConnectionMode 500 and up is connected,
    as chase_guard.mailbox_fresh tells it.
  - The look-only switch (look_only.on - the trial morning on the work PC): the email is saved to Drafts with
    "[LOOK-ONLY]" in front of its subject, once (the same email again isn't saved twice), and logged to
    _look_only.jsonl, so the morning's would-be emails can be gone through with him. Nothing leaves.

    send(m, what)               -> (True, "") gone; (False, why) refused - nothing left the PC
    refusal(m, what)            -> why it may not go ("" = it may) - for the places that write "sending" or
                                   "chased today" before the Send: they ask first and write nothing when refused,
                                   then send(m, what, checked=True), which doesn't ask again
    draft_copy=False            for an email that is a draft already (his approved send, the backlog): look-only
                                leaves it as it is, unrenamed

Outlook's own error from Send still raises, as before: each caller keeps its handling of that. Nothing else in the
code may call .Send() - tests/test_send_guard.py fails on one anywhere else.
"""
import hashlib
import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FLAG = os.path.join(HERE, "look_only.on")
LOG = os.path.join(HERE, "_look_only.jsonl")
MARK = "[LOOK-ONLY] "
CONNECTED = 500                    # ExchangeConnectionMode: 500-700 cached and connected, 800 online


def look_only():
    """The look-only switch is on: nothing is sent, would-be emails wait in Drafts."""
    return os.path.exists(FLAG)


def _connection(m):
    """"" when the email's Outlook is connected to the mail server, else why not. When it can't be told: "" - the
    check itself never stops a send."""
    try:
        ns = m.Session
        mode = int(ns.ExchangeConnectionMode)
        if bool(ns.Offline) or mode < CONNECTED:
            return (f"Outlook isn't connected to the mail server (connection mode {mode}) - not sent: it would only "
                    "sit in the Outbox")
    except Exception:
        pass
    return ""


def _fingerprint(m):
    try:
        text = f"{m.To or ''}|{m.Subject or ''}|{str(m.Body or '')[:400]}"
    except Exception:
        return ""
    return hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()[:16]


def _logged(key, path=None):
    try:
        with open(path or LOG, encoding="utf-8") as f:
            return any(json.loads(line).get("key") == key for line in f if line.strip())
    except Exception:
        return False


def _discard(m):
    try:
        m.Close(1)                 # olDiscard: an inspector its sender opened with Display(False) goes too
    except Exception:
        pass


def _look_only(m, what, draft_copy=True):
    if not draft_copy:
        return "LOOK-ONLY: not sent - it stays in Drafts as it is"
    key = _fingerprint(m)
    if key and _logged(key):
        _discard(m)
        return "LOOK-ONLY: not sent (its [LOOK-ONLY] draft is in Drafts already)"
    try:
        to, subject = str(m.To or ""), str(m.Subject or "")
    except Exception:
        to, subject = "", ""
    try:
        m.Subject = MARK + subject
        m.Save()                   # into Drafts
    except Exception as e:
        _discard(m)
        return f"LOOK-ONLY: not sent (and its draft couldn't be saved: {e})"
    _discard(m)
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": time.strftime("%d/%m/%Y %H:%M:%S"), "what": str(what)[:60], "to": to,
                                "subject": subject[:200], "key": key}) + "\n")
    except Exception:
        pass
    return "LOOK-ONLY: not sent - saved to Drafts as [LOOK-ONLY]"


def refusal(m, what="", draft_copy=True):
    """Why this email may not go now - "" when it may. A refusal has closed it (and, look-only, saved its draft)."""
    if look_only():
        return _look_only(m, what, draft_copy)
    why = _connection(m)
    if why and draft_copy:
        _discard(m)                # a new email or reply: thrown away - the caller tries again later
    return why


def send(m, what="", checked=False, draft_copy=True):
    """The one Send in the toolkit. -> (True, "") when it went, (False, why) when it was refused."""
    if not checked:
        why = refusal(m, what, draft_copy)
        if why:
            return False, why
    m.Send()
    return True, ""
