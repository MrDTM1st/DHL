"""The one way out for email (send_guard - his 30/11 move of the engine onto the work PC): nothing is sent into an
Outlook that isn't connected to the mail server (the home PC's sends sat in its Outbox from Fri 27/11 while the
toolkit said "sent"), the look-only switch saves a draft instead of sending, and no other code calls .Send().
Stand-in mail items - no Outlook.

    python -m pytest tests/test_send_guard.py
"""
import ast
import json
import os
import sys
import types

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import send_guard as G  # noqa: E402


class Mail:
    def __init__(self, mode=700, offline=False, to="site@example.com", subject="9100001 Delivery", body="Hi there"):
        self.Session = types.SimpleNamespace(ExchangeConnectionMode=mode, Offline=offline)
        self.To, self.Subject, self.Body = to, subject, body
        self.sent = self.saved = 0
        self.closed = []

    def Send(self):
        self.sent += 1

    def Save(self):
        self.saved += 1

    def Close(self, how):
        self.closed.append(how)


@pytest.fixture
def guard(tmp_path, monkeypatch):
    monkeypatch.setattr(G, "FLAG", str(tmp_path / "look_only.on"))
    monkeypatch.setattr(G, "LOG", str(tmp_path / "_look_only.jsonl"))
    return G


def test_a_connected_outlook_sends(guard):
    m = Mail(700)
    assert guard.send(m, "site email") == (True, "") and m.sent == 1


def test_nothing_goes_into_an_outlook_that_isnt_connected(guard):
    m = Mail(400)                                  # cached disconnected, as the home PC was from 27/11
    ok, why = guard.send(m, "site email")
    assert not ok and "isn't connected" in why and "mode 400" in why
    assert m.sent == 0 and m.closed == [1]         # thrown away: the caller tries again later
    off = Mail(700, offline=True)
    assert guard.send(off, "site email")[0] is False and off.sent == 0


def test_a_connection_that_cant_be_read_never_stops_a_send(guard):
    m = Mail()
    m.Session = None
    assert guard.send(m, "site email") == (True, "") and m.sent == 1


def test_look_only_saves_one_draft_and_sends_nothing(guard):
    open(guard.FLAG, "w").close()
    m = Mail(700)
    ok, why = guard.send(m, "wait-list email")
    assert not ok and "LOOK-ONLY" in why and m.sent == 0 and m.saved == 1
    assert m.Subject == "[LOOK-ONLY] 9100001 Delivery" and m.closed == [1]
    log = [json.loads(line) for line in open(guard.LOG, encoding="utf-8")]
    assert log[0]["what"] == "wait-list email" and log[0]["subject"] == "9100001 Delivery"
    again = Mail(700)                              # the next run builds the same email again
    ok, why = guard.send(again, "wait-list email")
    assert not ok and again.saved == 0 and again.sent == 0 and "already" in why
    assert len(open(guard.LOG, encoding="utf-8").readlines()) == 1


def test_look_only_leaves_his_own_draft_as_it_is(guard):
    open(guard.FLAG, "w").close()
    m = Mail(700, subject="RE: his own draft")
    ok, why = guard.send(m, "approved send", draft_copy=False)
    assert not ok and "stays in Drafts" in why
    assert m.Subject == "RE: his own draft" and m.saved == 0 and m.sent == 0 and m.closed == []


def test_the_check_comes_before_what_is_written_ahead_of_a_send(guard):
    down = Mail(400)
    assert "isn't connected" in guard.refusal(down, "escalation") and down.sent == 0
    up = Mail(700)
    assert guard.refusal(up, "escalation") == "" and up.sent == 0      # asked first: nothing sent yet
    assert guard.send(up, "escalation", checked=True) == (True, "") and up.sent == 1


def _bare_sends():
    """Every call `x.Send()` in the toolkit's own code, outside send_guard.py - read from the syntax tree, so a
    comment or a docstring that names it doesn't count."""
    found = []
    skip = {"tests", "node_modules", ".git", "__pycache__", "web", "dist", "py32"}
    for dirpath, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in skip]
        for fn in files:
            if not fn.endswith(".py") or fn == "send_guard.py":
                continue
            path = os.path.join(dirpath, fn)
            try:
                tree = ast.parse(open(path, encoding="utf-8", errors="replace").read(), path)
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "Send"
                        and not node.args and not node.keywords):
                    found.append(f"{os.path.relpath(path, ROOT)}:{node.lineno}")
    return found


def test_no_code_but_the_guard_sends_an_email():
    bad = _bare_sends()
    assert not bad, "send through send_guard.send(m, what), not .Send(): " + ", ".join(bad)
