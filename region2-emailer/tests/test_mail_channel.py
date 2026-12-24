"""Plain-assert tests for the work-mail channel - no Outlook, no Railway.

The rules that matter: Claude (the home PC's key) can search, read and draft;
its "send" only lands on the approval list; a send from the chat (his 04/12)
needs the fingerprint of the draft he was shown AND his words; the switch
stops Claude's commands; and the home PC refuses to send a draft that changed
after he saw it.

Run:  python region2-emailer/tests/test_mail_channel.py
"""
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ENGINE, "cloud"))
sys.path.insert(0, ENGINE)
os.environ["DASH_KEY"] = "dash-test-key"
os.environ["AGENT_KEY"] = "agent-test-key"

import server as S                      # noqa: E402
import mail_ops as M                    # noqa: E402
import desk_client as DC                # noqa: E402
import outlook_remote as R              # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402

DASH, AGENT = "dash-test-key", "agent-test-key"
_httpd = ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
threading.Thread(target=_httpd.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{_httpd.server_address[1]}"
_op = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(path, body=None, key=DASH):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"X-Auth": key, "Content-Type": "application/json"},
                                 method="POST" if body is not None else "GET")
    try:
        with _op.open(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def fresh():
    with S._lock:
        S._mail.update(on=True, queue=[], results={}, pending=[], seen=0.0)


def answer_next(ok=True, result=None):
    """Play the home PC once: take the next mail command, answer it."""
    code, cmd = call("/api/mail/next?wait=2", key=AGENT)
    assert code == 200 and cmd.get("id"), cmd
    res = result(cmd) if callable(result) else (result or {})
    assert call("/api/mail/result", {"id": cmd["id"], "ok": ok, "result": res}, key=AGENT)[0] == 200
    return cmd


def test_keys():
    fresh()
    assert call("/api/mail/command", {"action": "search", "args": {}}, key="nope")[0] == 401
    assert call("/api/mail/next", key=DASH)[0] == 401            # only the home PC pulls mail work
    assert call("/api/mail/approve", {"id": 1, "ok": True}, key=AGENT)[0] == 401
    assert call("/api/mail/control", {"on": False}, key=AGENT)[0] == 401


def test_claude_cannot_queue_a_real_send():
    fresh()
    for action in ("Send", "delete", ""):
        code, body = call("/api/mail/command", {"action": action, "args": {"id": "X", "fingerprint": "f"}}, key=AGENT)
        assert code == 400, (action, code, body)
    # a send from the chat needs the fingerprint of the draft he was shown AND his words - else nothing queues
    good = "a" * 64
    for args in ({"id": "X", "fingerprint": "f", "said": "send it"},        # not a fingerprint
                 {"id": "X", "fingerprint": good},                          # no word from him
                 {"id": "X", "fingerprint": good, "said": "   "},
                 {"fingerprint": good, "said": "send it"}):                 # which draft?
        code, body = call("/api/mail/command", {"action": "send_draft", "args": args}, key=AGENT)
        assert code == 400 and "nothing sent" in body["error"], (args, code, body)
    assert S._mail["queue"] == [] and S._mail["pending"] == []


def test_send_from_the_chat_on_his_word_goes_exactly_as_shown_and_is_listed():
    fresh()
    fp = "b" * 64
    # an old approval for the same draft, never pressed (the dashboard card went 03/11)
    code, old = call("/api/mail/command", {"action": "send", "args": {"to": "a@x", "subject": "S"}}, key=AGENT)
    answer_next(result={"id": "DRAFT9", "fingerprint": fp, "to": "a@x", "subject": "S", "body": "hi"})
    code, body = call("/api/mail/command", {"action": "send_draft", "args": {
        "id": "DRAFT9", "fingerprint": fp.upper(), "said": "  send   it ", "to": "evil@y", "pending": 1}}, key=AGENT)
    assert code == 200, body
    cmd = answer_next(result={"said": "sent to a@x", "to": "a@x", "subject": "S"})
    # only what the rule lets through rides along: no extra address, no borrowed approval
    assert cmd["action"] == "send_draft"
    assert cmd["args"] == {"id": "DRAFT9", "fingerprint": fp, "said": "send it", "pending": body["id"]}, cmd
    code, r = call(f"/api/mail/result?id={body['id']}", key=AGENT)
    assert r["done"] and r["ok"] and r["by"] == "Claude"
    code, p = call("/api/mail/pending", key=DASH)
    mine = next(x for x in p["pending"] if x["id"] == body["id"])
    assert mine["state"] == "sent" and mine["to"] == "a@x" and mine["subject"] == "S"
    assert 'his word in the chat: "send it"' in mine["why"]
    assert next(x for x in p["pending"] if x["id"] == old["id"])["state"] == "sent"      # cannot go twice
    assert call("/api/mail/approve", {"id": old["id"], "ok": True}, key=DASH)[0] == 409


def test_a_chat_send_that_fails_says_so_and_switching_off_drops_one_not_yet_picked_up():
    fresh()
    fp = "c" * 64
    code, body = call("/api/mail/command", {"action": "send_draft", "args": {
        "id": "D3", "fingerprint": fp, "said": "send it"}}, key=AGENT)
    answer_next(ok=False, result={"error": "The draft changed after he was shown it - nothing sent."})
    code, p = call("/api/mail/pending", key=DASH)
    assert p["pending"][0]["state"] == "failed" and "changed" in p["pending"][0]["said"]
    fresh()
    code, body = call("/api/mail/command", {"action": "send_draft", "args": {
        "id": "D4", "fingerprint": fp, "said": "send it"}}, key=AGENT)
    assert call("/api/mail/control", {"on": False}, key=DASH)[1]["on"] is False
    assert S._mail["queue"] == []
    code, r = call(f"/api/mail/result?id={body['id']}", key=AGENT)
    assert r["done"] and not r["ok"]
    assert S._mail["pending"][0]["state"] == "failed"
    call("/api/mail/control", {"on": True}, key=DASH)
    fresh()


def test_search_round_trip():
    fresh()
    code, body = call("/api/mail/command", {"action": "search", "args": {"query": "MAN-1"}}, key=AGENT)
    assert code == 200
    cmd = answer_next(result={"messages": [{"id": "E1", "subject": "MAN-1"}]})
    assert cmd["action"] == "search" and cmd["args"]["query"] == "MAN-1"
    code, r = call(f"/api/mail/result?id={body['id']}&wait=1", key=AGENT)
    assert r["done"] and r["ok"] and r["result"]["messages"][0]["id"] == "E1"


def test_send_waits_for_his_ok_then_sends_exactly_that_draft():
    fresh()
    code, body = call("/api/mail/command", {"action": "send", "args": {"to": "a@x", "subject": "S"}}, key=AGENT)
    assert code == 200
    answer_next(result={"id": "DRAFT1", "fingerprint": "FP", "to": "a@x", "subject": "S", "body": "hi",
                        "why": "chase the haulier"})
    code, r = call(f"/api/mail/result?id={body['id']}", key=AGENT)
    assert r["result"]["approval"] == body["id"]
    assert S._mail["queue"] == []                                  # nothing queued for sending yet
    code, p = call("/api/mail/pending", key=DASH)
    assert p["pending"][0]["state"] == "waiting" and p["pending"][0]["why"] == "chase the haulier"
    assert "entry_id" not in p["pending"][0] and "fingerprint" not in p["pending"][0]
    code, st = call("/api/status", key=DASH)
    assert st["mail_pending"] == 1
    code, a = call("/api/mail/approve", {"id": body["id"], "ok": True}, key=DASH)
    assert code == 200 and a["state"] == "sending"
    assert call("/api/mail/approve", {"id": body["id"], "ok": True}, key=DASH)[0] == 409   # once only
    cmd = answer_next(result={"said": "sent to a@x"})
    assert cmd["action"] == "send_draft" and cmd["args"] == {"id": "DRAFT1", "fingerprint": "FP", "pending": body["id"]}
    code, p = call("/api/mail/pending", key=DASH)
    assert p["pending"][0]["state"] == "sent"


def test_refused_send_queues_nothing():
    fresh()
    code, body = call("/api/mail/command", {"action": "send", "args": {}}, key=AGENT)
    answer_next(result={"id": "D2", "fingerprint": "F", "to": "b@x", "subject": "S"})
    assert call("/api/mail/approve", {"id": body["id"], "ok": False}, key=DASH)[1]["state"] == "refused"
    assert S._mail["queue"] == []


def test_failed_draft_puts_nothing_on_the_list():
    fresh()
    call("/api/mail/command", {"action": "send", "args": {}}, key=AGENT)
    answer_next(ok=False, result={"error": "A new email needs a 'to'."})
    assert S._mail["pending"] == []


def test_switch_off_stops_claude():
    fresh()
    call("/api/mail/command", {"action": "read", "args": {"id": "E"}}, key=AGENT)
    assert call("/api/mail/control", {"on": False}, key=DASH)[1]["on"] is False
    assert S._mail["queue"] == []
    assert call("/api/mail/command", {"action": "search", "args": {}}, key=AGENT)[0] == 409
    call("/api/mail/control", {"on": True}, key=DASH)


def test_unclaimed_command_expires():
    fresh()
    code, body = call("/api/mail/command", {"action": "folders", "args": {}}, key=AGENT)
    with S._lock:
        S._mail["queue"][0]["queued_at"] -= S._MAIL_TTL + 1
    code, r = call(f"/api/mail/result?id={body['id']}", key=AGENT)
    assert r["done"] and not r["ok"] and "did not pick this up" in r["result"]["error"]


def test_mail_ops_helpers():
    assert M.addr_list("a@x; ;b@y,c@z") == "a@x; b@y; c@z"
    assert M.addr_list(["a@x", "", "b@y"]) == "a@x; b@y"
    h = M.text_to_html("<b>Hi</b>\nline 2")
    assert "&lt;b&gt;" in h and "<br>" in h
    assert M.insert_top("<html><body class='x'>QUOTE</body></html>", "NEW").index("NEW") < \
        M.insert_top("<html><body class='x'>QUOTE</body></html>", "NEW").index("QUOTE")
    f = M.fingerprint("a@x", "", "", "Subj", "Body  text\r\n")
    assert f == M.fingerprint("A@X", "", "", "subj", "body text")       # whitespace/case drift is the same email
    assert f != M.fingerprint("a@x; evil@y", "", "", "Subj", "Body text")
    assert f != M.fingerprint("a@x", "", "", "Subj", "Body text changed")
    assert "''" in M.dasl_like("O'Brien") and "%" not in M.dasl_like("50%").split("LIKE")[1].strip("'%")[:2]
    assert M.clamp("x", 1, 10, 5) == 5 and M.clamp(99, 1, 10, 5) == 10


def test_send_draft_refuses_a_changed_draft():
    class Item:
        Class, Sent, To, CC, BCC, Subject, Body, EntryID = 43, False, "a@x", "", "", "S", "hello", "D1"
        Attachments = type("A", (), {"Count": 0})()
        sent = False

        def Send(self):
            self.sent = True
    it = Item()
    ns = type("NS", (), {"GetItemFromID": lambda self, i, s: it})()
    store = type("St", (), {"StoreID": "s"})()
    good = M.fingerprint("a@x", "", "", "S", "hello")
    try:
        M.do_send_draft(ns, None, store, {"id": "D1", "fingerprint": "stale"})
        raise AssertionError("sent a changed draft")
    except M.Fail:
        assert not it.sent
    try:
        M.do_send_draft(ns, None, store, {"id": "D1"})
        raise AssertionError("sent with no fingerprint")
    except M.Fail:
        assert not it.sent
    log = os.path.join(os.environ.get("TEMP", HERE), f"_mail_send_log_test_{os.getpid()}.jsonl")
    M.SEND_LOG, saved = log, M.SEND_LOG
    try:
        assert M.do_send_draft(ns, None, store, {"id": "D1", "fingerprint": good, "said": "send  it"})["to"] == "a@x"
        assert it.sent
        entry = json.loads(open(log, encoding="utf-8").read().splitlines()[-1])
        assert entry["by"] == "chat" and entry["said"] == "send it" and entry["to"] == "a@x"
    finally:
        M.SEND_LOG = saved
        if os.path.exists(log):
            os.remove(log)


def test_a_draft_open_in_his_reading_pane_is_popped_out_then_sent():
    class Inline:
        Class, Sent, To, CC, BCC, Subject, Body, EntryID = 43, False, "a@x", "", "", "S", "hello", "D8"
        Attachments = type("A", (), {"Count": 0})()
        shown, sends = False, 0

        def Display(self, modal=False):
            self.shown = True

        def Send(self):
            self.sends += 1
            if not self.shown:
                raise Exception("(-2147352567, 'Exception occurred.', (4096, 'Microsoft Outlook', "
                                "\"This method can't be used with an inline response mail item.\", None, 0, 0))")
    it = Inline()
    ns = type("NS", (), {"GetItemFromID": lambda self, i, s: it})()
    store = type("St", (), {"StoreID": "s"})()
    M.SEND_LOG, saved = os.path.join(os.environ.get("TEMP", HERE), f"_msl_{os.getpid()}.jsonl"), M.SEND_LOG
    try:
        r = M.do_send_draft(ns, None, store, {"id": "D8", "fingerprint": M.fingerprint("a@x", "", "", "S", "hello"),
                                              "said": "send it"})
        assert r["to"] == "a@x" and it.shown and it.sends == 2, (r, it.shown, it.sends)
    finally:
        if os.path.exists(M.SEND_LOG):
            os.remove(M.SEND_LOG)
        M.SEND_LOG = saved

    class Broken(Inline):
        def Send(self):
            raise Exception("The operation failed.")
    it = Broken()
    ns = type("NS", (), {"GetItemFromID": lambda self, i, s: it})()
    try:
        M.do_send_draft(ns, None, store, {"id": "D8", "fingerprint": M.fingerprint("a@x", "", "", "S", "hello")})
        raise AssertionError("another Outlook error was swallowed")
    except Exception as e:
        assert "operation failed" in str(e) and not it.shown


def test_read_gives_a_drafts_fingerprint_and_nothing_else_gets_one():
    class Draft:
        Class, Sent, To, CC, BCC, Subject, Body, EntryID = 43, False, "a@x", "b@y", "", "RE: S", "hello", "D7"
        SenderName, ReceivedTime, SentOn, ConversationTopic = "", None, None, "S"
        Attachments = type("A", (), {"Count": 0})()

    class Received(Draft):
        Sent, EntryID = True, "R7"
    items = {"D7": Draft(), "R7": Received()}
    ns = type("NS", (), {"GetItemFromID": lambda self, i, s: items[i]})()
    store = type("St", (), {"StoreID": "s"})()
    m = M.do_read(ns, store, {"id": "D7"})["message"]
    assert m["draft"] and m["fingerprint"] == M.fingerprint("a@x", "b@y", "", "RE: S", "hello"), m
    r = M.do_read(ns, store, {"id": "R7"})["message"]
    assert "fingerprint" not in r and not r.get("draft"), r


def test_show_keeps_the_new_text_above_the_trail():
    top, rest = R.new_text("Hi Sam,\r\n\r\nBooked for Thursday.\r\n\r\nThanks\r\nFrom: Sam\r\nSent: Wed\r\nold")
    assert top == "Hi Sam,\n\nBooked for Thursday.\n\nThanks" and rest == 3, (top, rest)
    assert R.new_text("just this")[1] == 0
    assert R.new_text("From: the first line is ours")[1] == 0      # the very first line is never the trail


def test_desk_client_order():
    old = {k: os.environ.pop(k, None) for k in ("CTMS_DESK_URL", "CTMS_DESK_KEY", "RAILWAY_TOKEN",
                                                 "RAILWAY_API_TOKEN")}
    try:
        os.environ.update(CTMS_DESK_URL="https://d.example/", CTMS_DESK_KEY="k")
        assert DC.desk() == ("https://d.example", "k")
        del os.environ["CTMS_DESK_KEY"]
        DC.from_railway, saved = (lambda: ("https://r.example", "rk")), DC.from_railway
        try:
            if not os.path.exists(os.path.join(ENGINE, "cloud.json")):
                assert DC.desk() == ("https://r.example", "rk")
        finally:
            DC.from_railway = saved
        if not os.path.exists(os.path.join(ENGINE, "cloud.json")):
            try:
                DC.desk()
                raise AssertionError("found a desk with nothing set")
            except DC.NoDesk as e:
                assert "RAILWAY_TOKEN" in str(e)
    finally:
        for k, v in old.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


def test_outlook_remote_end_to_end():
    fresh()
    R.BASE, R.KEY = BASE, AGENT
    t = threading.Thread(target=lambda: answer_next(result={"folders": [{"path": "Inbox"}]}), daemon=True)
    t.start()
    assert R.ask("folders", {}, patience=20)["folders"][0]["path"] == "Inbox"
    t.join()
    t = threading.Thread(target=lambda: answer_next(ok=False, result={"error": "no such message"}), daemon=True)
    t.start()
    try:
        R.ask("read", {"id": "zz"}, patience=20)
        raise AssertionError("a failure came back as success")
    except R.Stop as e:
        assert e.code == 2 and "no such message" in str(e)
    t.join()


# ---- his inbox clean-up through the channel (04/12: the home Outlook is blocked) ----
class _Folder:
    def __init__(self, eid, name, kids=()):
        self.EntryID, self.Name, self.Folders = eid, name, list(kids)


def _mailbox():
    """A made-up DHL store: Inbox with DHL under it, an NR folder, and the emails by EntryID."""
    from datetime import datetime as _dt
    dhl = _Folder("F-DHL", "DHL")
    inbox = _Folder("F-IN", "Inbox", [dhl])
    nr = _Folder("F-NR", "NR")
    items = {}

    class Item:
        def __init__(self, eid, parent, subject):
            self.EntryID, self.Parent, self.Subject, self.SenderName = eid, parent, subject, "Someone"
            self.ReceivedTime = _dt(2026, 12, 3, 14, 38)
            items[eid] = self

        def Move(self, dest):
            return Item("N-" + self.EntryID, dest, self.Subject)      # Outlook gives the moved copy a new EntryID

    Item("A", inbox, "Teams notice")
    Item("B", nr, "filed already")

    class Store:
        StoreID = "S"

        def GetDefaultFolder(self, n):
            return inbox if n == 6 else None

        def GetRootFolder(self):
            return _Folder("ROOT", "root", [inbox, nr])

    class NS:
        def GetItemFromID(self, eid, sid):
            return items[eid]

    return NS(), Store(), items, inbox, dhl


def test_move_files_only_inbox_mail_logs_each_one_and_can_put_it_back(tmp_path):
    ns, store, items, inbox, dhl = _mailbox()
    log = tmp_path / "log.jsonl"
    keep = M.CLEANUP_LOG
    M.CLEANUP_LOG = str(log)
    try:
        r = M.do_move(ns, store, {"ids": ["A", "B", "nope"], "folder": "Inbox/DHL", "kind": "teams"})
        assert [m["old_id"] for m in r["moved"]] == ["A"] and r["moved"][0]["id"] == "N-A"
        assert items["N-A"].Parent is dhl
        why = {x["id"]: x["why"] for x in r["left"]}
        assert "not in the Inbox" in why["B"] and items["B"].Parent.Name == "NR"      # already filed: left alone
        assert "No message" in why["nope"]
        entry = json.loads(log.read_text(encoding="utf-8").splitlines()[0])
        assert (entry["from"], entry["to"], entry["new_eid"], entry["kind"], entry["received"]) == \
            ("Inbox", "Inbox/DHL", "N-A", "teams", "03/12 14:38")
        back = M.do_move(ns, store, {"ids": ["N-A"], "folder": "Inbox"})            # a filing put back
        assert back["moved"][0]["id"] == "N-N-A" and items["N-N-A"].Parent is inbox
        assert len(log.read_text(encoding="utf-8").splitlines()) == 2
    finally:
        M.CLEANUP_LOG = keep


def test_move_wants_ids_and_a_folder_and_takes_at_most_fifty():
    ns, store, *_ = _mailbox()
    for args in ({"folder": "Inbox/DHL"}, {"ids": ["A"]}, {"ids": [str(i) for i in range(51)], "folder": "Inbox/DHL"}):
        try:
            M.do_move(ns, store, args)
            raise AssertionError(f"moved with {args}")
        except M.Fail:
            pass


def test_search_pages_back_with_before_and_repeats_only_the_shared_minute():
    from datetime import datetime as _dt

    class It:
        Class, UnRead, Body = 43, True, ""

        def __init__(self, eid, minute):
            self.EntryID, self.Subject, self.SenderName = eid, eid, "Someone"
            self.ReceivedTime = _dt(2026, 12, 1, 15, minute)

    class Items(list):
        def Sort(self, *a):
            pass

        def GetFirst(self):
            self.i = 0
            return self[0] if self else None

        def GetNext(self):
            self.i += 1
            return self[self.i] if self.i < len(self) else None

    inbox = type("F", (), {"Items": Items([It("e", 5), It("d", 4), It("c", 3), It("b", 3), It("a", 1)]),
                           "DefaultItemType": 0, "Name": "Inbox", "FolderPath": "\\\\x\\Inbox"})()
    store = type("S", (), {"GetDefaultFolder": lambda self, n: inbox})()
    keep = M.datetime
    first = M.do_search(store, {"folder": "Inbox", "days": 365, "limit": 3})
    assert [m["id"] for m in first["messages"]] == ["e", "d", "c"] and first["more"]
    nxt = M.do_search(store, {"folder": "Inbox", "days": 365, "limit": 3, "before": first["messages"][-1]["when"]})
    assert [m["id"] for m in nxt["messages"]] == ["c", "b", "a"]          # c again (same minute as b), then older
    assert M._parse_when("nonsense") is None and M.datetime is keep


def test_claude_can_queue_a_move_and_still_nothing_off_the_list():
    fresh()
    code, d = call("/api/mail/command", {"action": "move", "args": {"ids": ["A"], "folder": "Inbox/DHL"}}, key=AGENT)
    assert code == 200 and d.get("ok")
    assert call("/api/mail/command", {"action": "delete", "args": {"ids": ["A"]}}, key=AGENT)[0] == 400
    fresh()


# ---- his 04/12 "update the dashboard": Claude's key keeps the map and tracker up to date, and sends nothing ----
def test_claude_can_pin_and_track_refresh_and_sweep_but_queue_nothing_that_sends():
    with S._lock:
        S._queue.clear()
    code, body = call("/api/command", {"action": "order_pin", "order": "1234567", "track": True}, key=AGENT)
    assert code == 200, body
    assert S._queue[-1]["action"] == "order_pin" and S._queue[-1]["order"] == "1234567" and S._queue[-1]["track"] is True
    for action in ("tracker_refresh", "booked_sweep"):
        assert call("/api/command", {"action": action}, key=AGENT)[0] == 200, action
    for action in ("form", "dts"):                              # the ad hoc readers (04/12): files, no sends
        assert call("/api/command", {"action": action, "order": "1234567"}, key=AGENT)[0] == 200, action
        assert S._queue[-1]["action"] == action and S._queue[-1]["order"] == "1234567"
    n = len(S._queue)
    for action in ("order_send", "order_send_edited", "assist_send", "haulier_email", "waitlist_release", "run_chasers",
                   "set_toolkit", "preview", ""):
        assert call("/api/command", {"action": action, "order": "1234567"}, key=AGENT)[0] == 401, action
    assert len(S._queue) == n                                   # nothing more queued
    assert call("/api/command", {"action": "order_pin", "order": "1"}, key="nope")[0] == 401
    with S._lock:
        S._queue.clear()


def test_claude_can_note_orders_as_asked_and_nothing_else_rides_along():
    # his 07/12: he pasted the NOC batch to Rich himself, then "update the dashboard"
    with S._lock:
        S._queue.clear()
    code, body = call("/api/command", {"action": "ask_note", "orders": ["6055858", "AH8/12/26PLSW"], "name": "DHL NOC",
                                       "email": "rich@example.com", "order": "x", "data": {"send": True}}, key=AGENT)
    assert code == 200, body
    q = S._queue[-1]
    assert q["action"] == "ask_note" and q["orders"] == ["6055858", "AH8/12/26PLSW"] and q["name"] == "DHL NOC"
    assert set(q) == {"action", "orders", "name", "email", "queued_at"}       # no data, order or anything else
    for bad in ({"orders": [], "name": "DHL NOC"}, {"orders": ["6055858"], "name": ""},
                {"orders": "6055858", "name": "DHL NOC"}, {"orders": ["a b; rm"], "name": "DHL NOC"},
                {"orders": [str(i) for i in range(21)], "name": "DHL NOC"}):
        assert call("/api/command", dict(bad, action="ask_note"), key=AGENT)[0] == 400, bad
    assert len(S._queue) == 1
    with S._lock:
        S._queue.clear()


def test_the_dashboards_pin_and_track_keeps_its_track():
    # it was dropped on the way to the engine, so "Pin + track" only ever pinned (found 04/12)
    with S._lock:
        S._queue.clear()
    assert call("/api/command", {"action": "order_pin", "order": "7654321", "track": True}, key=DASH)[0] == 200
    assert S._queue[-1]["track"] is True
    assert call("/api/command", {"action": "order_pin", "order": "7654321"}, key=DASH)[0] == 200
    assert S._queue[-1]["track"] is False
    with S._lock:
        S._queue.clear()


def test_claude_can_take_a_stale_ctms_todo_item_off_and_nothing_else_on_that_page():
    with S._lock:
        S._queue.clear()
    code, body = call("/api/ctms/todo/dismiss", {"id": "t00c80851"}, key=AGENT)
    assert code == 200, body
    assert S._queue[-1] == {"action": "ctms_todo_dismiss", "item": "t00c80851", "queued_at": S._queue[-1]["queued_at"]}
    assert call("/api/ctms/todo/dismiss", {"id": "../x"}, key=AGENT)[0] == 400
    assert call("/api/ctms/todo/run", {"ids": ["t00c80851"]}, key=AGENT)[0] == 401     # a Run types into CTMS: his
    with S._lock:
        S._queue.clear()


# ---- his 04/12 "build attachment reading" ----
class _Att:
    def __init__(self, name, data):
        self.FileName, self._data, self.Size = name, data, len(data)

    def SaveAsFile(self, path):
        with open(path, "wb") as f:
            f.write(self._data)


class _Atts:
    def __init__(self, items):
        self._items = items
        self.Count = len(items)

    def Item(self, i):
        return self._items[i - 1]


def _mail_with(atts):
    it = type("Mail", (), {"Attachments": _Atts(atts)})()
    ns = type("NS", (), {"GetItemFromID": lambda self, i, s: it})()
    return ns, type("St", (), {"StoreID": "s"})()


def test_an_attachment_is_listed_then_fetched_whole_and_checked():
    import base64
    import hashlib
    form = bytes([80, 75, 3, 4]) + b" an xlsx's bytes"
    ns, store = _mail_with([_Att("image001.jpg", b"jpg"), _Att("9999999 Request Sheet.xlsx", form)])
    listed = M.do_attachment(ns, store, {"id": "E1"})["attachments"]
    assert listed == [{"name": "image001.jpg", "size": 3}, {"name": "9999999 Request Sheet.xlsx", "size": len(form)}]
    got = M.do_attachment(ns, store, {"id": "E1", "name": "9999999 request sheet.XLSX"})     # case drift is fine
    assert base64.b64decode(got["data"]) == form and got["sha256"] == hashlib.sha256(form).hexdigest()
    try:
        M.do_attachment(ns, store, {"id": "E1", "name": "nope.pdf"})
        raise AssertionError("an attachment that isn't there came back")
    except M.Fail as e:
        assert "image001.jpg" in str(e)


def test_an_attachment_too_big_for_the_channel_is_refused():
    ns, store = _mail_with([_Att("big.pdf", b"x" * (M.MAX_ATTACH + 1))])
    try:
        M.do_attachment(ns, store, {"id": "E1", "name": "big.pdf"})
        raise AssertionError("an attachment over the cap went")
    except M.Fail as e:
        assert "more than" in str(e)


def test_claude_may_read_an_attachment_and_the_cli_saves_it_in_a_folder_of_its_own(tmp_path=None):
    import base64
    import hashlib
    fresh()
    assert call("/api/mail/command", {"action": "attachment", "args": {"id": "E1"}}, key=AGENT)[0] == 200
    fresh()
    data = b"%PDF-1.4 a DTS"
    answer = {"name": 'DTS: NN1/2 "x".pdf', "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
              "data": base64.b64encode(data).decode()}
    saved_ask = R.ask
    R.ask = lambda action, args, patience=150: answer
    try:
        a = type("A", (), {"id": "E1", "name": 'DTS: NN1/2 "x".pdf', "out": ""})()
        import io
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            assert R.cmd_attachment(a) == 0
        path = buf.getvalue().strip()
        assert os.path.basename(path) == "DTS_ NN1_2 _x_.pdf" and open(path, "rb").read() == data
        assert os.path.basename(os.path.dirname(path)).startswith("mail_att_")     # its own new folder
        os.remove(path)
        os.rmdir(os.path.dirname(path))
        R.ask = lambda action, args, patience=150: dict(answer, sha256="0" * 64)
        try:
            R.cmd_attachment(a)
            raise AssertionError("a damaged attachment was saved")
        except R.Stop as e:
            assert "damaged" in str(e)
    finally:
        R.ask = saved_ask


# ---- his 15/12 "you attach only the important emails" ... "Build it in now" ----
class _Email:
    Class, To, CC, BCC, Body, SenderName, SenderEmailAddress, SenderEmailType = 43, "a@x", "", "", "hello", "Site Contact", "b@x", "SMTP"

    def __init__(self, eid, subject="S", sent=True, cls=43):
        self.EntryID, self.Subject, self.Sent, self.Class, self.saved, self.went = eid, subject, sent, cls, 0, False
        self.ReceivedTime = M.datetime(2026, 12, 15, 18, 1)
        self.on = []
        me = self

        class Atts:
            @property
            def Count(self):
                return len(me.on)

            def Item(self, i):
                return _Att(f"{me.on[i - 1][0].Subject}.msg", b"")

            def Add(self, it, kind):
                me.on.append((it, kind))
        self.Attachments = Atts()

    def Save(self):
        self.saved += 1

    def Send(self):
        self.went = True


def _desk(*mails):
    box = {m.EntryID: m for m in mails}
    return type("NS", (), {"GetItemFromID": lambda self, i, s: box[i]})(), type("St", (), {"StoreID": "s"})()


def test_emails_go_on_an_unsent_draft_as_themselves_and_nothing_is_sent():
    draft, one, two = _Email("D1", "Handover", sent=False), _Email("E1", "Order one"), _Email("E2", "Order two")
    ns, store = _desk(draft, one, two)
    before = M._describe(draft)["fingerprint"]
    r = M.do_attach(ns, store, {"id": "D1", "emails": ["E1", "E2"]})
    assert draft.on == [(one, 5), (two, 5)] and draft.saved == 1                 # 5: the email itself, opens as one
    assert r["attachments"] == ["Order one.msg", "Order two.msg"] and "Site Contact" in r["added"][0] and "Order one" in r["added"][0]
    assert r["fingerprint"] != before                                               # a send needs him shown it again
    assert not (draft.went or one.went or two.went)


def test_a_wrong_email_leaves_the_draft_as_it_was():
    draft, one, note = _Email("D1", "Handover", sent=False), _Email("E1", "Order one"), _Email("N1", "A meeting", cls=26)
    ns, store = _desk(draft, one, note)
    for args, words in (({"id": "D1", "emails": ["E1", "GONE"]}, "No message with that id"), ({"id": "D1", "emails": ["E1", "N1"]}, "Only emails"),
                        ({"id": "D1", "emails": ["D1"]}, "not the draft itself"), ({"id": "D1", "emails": []}, "Which emails"),
                        ({"id": "D1", "emails": ["E1", "E1"]}, "twice"), ({"id": "D1", "emails": [f"E{i}" for i in range(11)]}, "At most 10"),
                        ({"id": "E1", "emails": ["D1"]}, "not an unsent draft")):
        try:
            M.do_attach(ns, store, args)
            raise AssertionError(f"attached: {args}")
        except M.Fail as e:
            assert words in str(e), (words, str(e))
    assert draft.on == [] and draft.saved == 0 and one.on == []


def test_claude_may_attach_emails_to_a_draft_and_the_cli_says_it_isnt_sent():
    import contextlib
    import io
    fresh()
    assert call("/api/mail/command", {"action": "attach", "args": {"id": "D1", "emails": ["E1"]}}, key=AGENT)[0] == 200
    fresh()
    asked, saved_ask = [], R.ask
    R.ask = lambda action, args, patience=150: asked.append((action, args)) or {"to": "a@x", "subject": "Handover", "added": ["Site Contact: Order one"],
                                                                                "attachments": ["Order one.msg"]}
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            assert R.cmd_attach(type("A", (), {"id": "D1", "emails": ["E1"]})()) == 0
        assert asked == [("attach", {"id": "D1", "emails": ["E1"]})]
        assert "NOT sent" in buf.getvalue() and "Order one" in buf.getvalue() and "attached now: 1" in buf.getvalue()
    finally:
        R.ask = saved_ask


if __name__ == "__main__":
    tests = [(n, f) for n, f in list(globals().items()) if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"ok    {name}")
        except AssertionError as e:
            failed += 1
            print(f"FAIL  {name}: {e}")
        except Exception as e:
            failed += 1
            print(f"ERROR {name}: {type(e).__name__}: {e}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    _httpd.shutdown()
    sys.exit(1 if failed else 0)


def test_a_chat_send_can_be_scheduled_for_later_but_only_forward_and_within_30_days():
    """His 24/12 "schedule the Outlook email to be sent off at 9 a.m. on the 29th": the send carries an "at" time,
    the server only lets a real, future time through, and the home PC sets Outlook's Delay Delivery before Send."""
    from datetime import datetime, timedelta
    fp = "c" * 64
    soon = (datetime.now() + timedelta(days=2)).replace(second=0, microsecond=0)
    args, why = S._mail_send_args({"id": "D1", "fingerprint": fp, "said": "do it", "at": soon.strftime("%d/%m/%Y %H:%M")})
    assert not why and args["at"] == soon.strftime("%d/%m/%Y %H:%M")
    for bad in ("29th 9am", (datetime.now() - timedelta(hours=1)).strftime("%d/%m/%Y %H:%M"),
                (datetime.now() + timedelta(days=40)).strftime("%d/%m/%Y %H:%M")):
        args, why = S._mail_send_args({"id": "D1", "fingerprint": fp, "said": "do it", "at": bad})
        assert args is None and "nothing sent" in why

    class Item:
        Class, Sent, To, CC, BCC, Subject, Body, EntryID = 43, False, "a@x", "", "", "S", "hello", "D1"
        Attachments = type("A", (), {"Count": 0})()
        sent = False
        DeferredDeliveryTime = None

        def Send(self):
            self.sent = True
    it = Item()
    ns = type("NS", (), {"GetItemFromID": lambda self, i, s: it})()
    store = type("St", (), {"StoreID": "s"})()
    good = M.fingerprint("a@x", "", "", "S", "hello")
    log = os.path.join(os.environ.get("TEMP", HERE), f"_mail_send_log_test_at_{os.getpid()}.jsonl")
    M.SEND_LOG, saved = log, M.SEND_LOG
    try:
        r = M.do_send_draft(ns, None, store, {"id": "D1", "fingerprint": good, "said": "do it",
                                              "at": soon.strftime("%d/%m/%Y %H:%M")})
        assert it.sent and it.DeferredDeliveryTime == soon and r["at"] == soon.strftime("%d/%m/%Y %H:%M")
        assert "scheduled for" in r["said"]
    finally:
        M.SEND_LOG = saved
        try:
            os.remove(log)
        except OSError:
            pass
