"""The booking journal (03/11): a press of Book never books an order twice, finishes what a booking left undone, picks up
an answer the home PC gave up waiting for, and the timer tries Outlook's failed steps again. Made-up orders and hauliers.

    python -m pytest -q tests/test_book_journal.py
"""
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "work_pc"))
import book_journal as J  # noqa: E402
import book_run as B  # noqa: E402
import book_record  # noqa: E402

ROWS = B.tracker_rows

DATE = "06/11/2026"
JOB = {"record": "9000001|06/11/2026", "orders": ["9000001"], "date": DATE, "carrier": "ABCHAULAGE_DH",
       "trailer": "NR_ARTIC_FL", "haulier": "ABC Haulage", "vehicles": 1}
# a trip as the work PC answers once it is accepted: its carrier costs read back off the Finance tab's Payments
TRIP = {"manifest": "MAN-01000001", "status": "ACCEPTED", "cost": "450.00", "revenue": "600",
        "collect": "06/11/26 07:30", "deliver": "06/11/26 08:30",
        "charges": [{"kind": "Trip Haul Ma", "amount": "450.00"}], "total": "450.00"}
# ...and one whose carrier costs couldn't be read back: only the Create Trip box's figure
UNREAD = {k: v for k, v in TRIP.items() if k not in ("charges", "total")}


@pytest.fixture
def jpath(tmp_path, monkeypatch):
    p = str(tmp_path / "_book_journal.json")
    monkeypatch.setattr(J, "PATH", p)
    return p


# -- the journal on its own
def test_one_job_is_its_orders_and_day_whatever_order_or_spacing_they_come_in():
    assert J.key(["9000002", " 9000001"], DATE) == J.key(["9000001", "9000002"], DATE)
    assert J.key(["9000001"], DATE) != J.key(["9000001"], "07/11/2026")
    assert J.key(["AH30-7-26G5ML"], DATE).startswith("AH30-7-26G5ML@")      # an ad hoc's own dashes are kept


def test_nothing_on_file_books_and_an_accepted_trip_makes_it_booked_with_its_steps(jpath):
    k = J.key(JOB["orders"], DATE)
    assert J.verdict(J.get(k)) == "book"
    J.asking(JOB)
    assert J.verdict(J.get(k)) == "recall"
    e = J.answered(k, True, "Booked", [TRIP], JOB["carrier"])
    assert e["state"] == "booked"
    assert J.left(e) == ["cost", "digihaul", "site_email", "filed", "off_map"]   # cost first; a _DH row, not Parcel Pass
    assert J.verdict(e) == "resume"


def test_parcel_pass_is_told_and_our_own_fleet_has_no_digihaul_row():
    assert J.needs("PASS_DH") == ["cost", "digihaul", "pass_email", "site_email", "filed", "off_map"]
    assert J.needs("DHL_NOC") == ["site_email", "filed", "off_map"]          # our fleet charges nothing to check
    assert J.needs("LAWS_SF") == ["cost", "site_email", "filed", "off_map"]


def test_a_stop_after_the_first_vehicle_is_still_booked_and_says_what_was_left_short(jpath):
    k = J.key(JOB["orders"], DATE)
    J.asking(JOB)
    e = J.answered(k, False, "Stopped after 80s: the carrier box", [TRIP, {"manifest": "MAN-01000002", "status": "PLANNED"}],
                   JOB["carrier"])
    assert e["state"] == "booked" and e["short"] == ["MAN-01000002 PLANNED"]
    assert [t["manifest"] for t in J.accepted(e)] == ["MAN-01000001"]


def test_a_manifest_only_planned_is_held_for_him_and_nothing_made_is_clear(jpath):
    k = J.key(JOB["orders"], DATE)
    J.asking(JOB)
    assert J.answered(k, False, "stopped", [{"manifest": "MAN-01000002", "status": "PLANNED"}])["state"] == "half"
    assert J.verdict(J.get(k)) == "hold"
    J.asking(JOB)
    assert J.answered(k, False, "isn't in the order well", [])["state"] == "clear"
    assert J.verdict(J.get(k)) == "book"


def test_a_failed_outlook_step_comes_round_again_on_the_timer_then_waits_for_him(jpath):
    k = J.key(JOB["orders"], DATE)
    J.asking(JOB)
    J.answered(k, True, "Booked", [TRIP], JOB["carrier"], now=1000.0)
    J.step(k, "site_email", False, "Outlook busy", now=1000.0)
    # the email not yet; the rest straight on - the cost check too, which only reads what the work PC sent back
    assert J.due(now=1000.0 + J.BACKOFF[1] - 1) == [(k, ["cost", "filed", "off_map"])]
    assert ("site_email" in dict(J.due(now=1000.0 + J.BACKOFF[1]))[k])
    J.step(k, "site_email", False, "busy", now=2000.0)
    J.step(k, "site_email", False, "busy", now=3000.0)
    assert all("site_email" not in st for _, st in J.due(now=10 ** 7))          # three tries: his Retry now
    item = next(i for i in J.open_items() if i["key"] == k)
    assert any(t["step"] == "site_email" and not t["auto"] for t in item["todo"])
    assert "Retry" in item["need"]


def test_the_digihaul_row_is_never_the_timers(jpath):
    k = J.key(JOB["orders"], DATE)
    J.asking(JOB)
    J.answered(k, True, "Booked", [TRIP], JOB["carrier"], now=1000.0)
    assert all("digihaul" not in st for _, st in J.due(now=10 ** 7))


def test_every_step_done_or_taken_by_hand_finishes_it(jpath):
    k = J.key(JOB["orders"], DATE)
    J.asking(JOB)
    J.answered(k, True, "Booked", [TRIP], "DHL_NOC")
    J.step(k, "site_email", True, "emailed")
    J.step(k, "filed", True)
    assert J.get(k)["state"] == "booked"
    J.by_hand(k, "off_map")
    assert J.get(k)["state"] == "done" and J.verdict(J.get(k)) == "finished"
    assert not [i for i in J.open_items() if i["key"] == k]


def test_clearing_an_unknown_job_with_nothing_accepted_lets_the_next_press_book(jpath):
    k = J.key(JOB["orders"], DATE)
    J.asking(JOB)
    J.lost(k, "no record")
    assert J.verdict(J.get(k)) == "hold"
    J.by_hand(k)
    assert J.verdict(J.get(k)) == "book"


def test_an_ask_long_unanswered_is_looked_for_again(jpath):
    k = J.key(JOB["orders"], DATE)
    J.asking(JOB, now=1000.0)
    assert J.unanswered(now=1000.0 + 60) == []
    assert J.unanswered(now=1000.0 + J.LOST_AFTER) == [k]


# -- the work PC's own record
def test_the_work_pc_keeps_each_booking_and_hands_back_only_that_commands(tmp_path):
    p = str(tmp_path / "rec.jsonl")
    book_record.keep(41, ["9000001"], DATE, "ABC_DH", False, True, "Booked", [TRIP], path=p)
    book_record.keep(42, ["9000001"], DATE, "ABC_DH", True, True, "Rehearsed", [TRIP], path=p)
    book_record.keep(43, ["9000001"], DATE, "ABC_DH", False, False, "Stopped", [], "box", path=p)
    assert [e["id"] for e in book_record.recall(["9000001"], DATE, path=p)] == [43, 41]     # no rehearsal
    assert [e["id"] for e in book_record.recall(["9000001"], DATE, ask_id=41, path=p)] == [41]
    assert book_record.recall(["9000001"], DATE, ask_id=99, path=p) == []                    # not that press's
    assert book_record.recall(["9000001"], "07/11/2026", path=p) == []


def test_the_work_pc_record_keeps_no_more_than_its_limit(tmp_path, monkeypatch):
    p = str(tmp_path / "rec.jsonl")
    monkeypatch.setattr(book_record, "KEEP", 5)
    for i in range(9):
        book_record.keep(i, ["9000001"], DATE, "X", False, True, "", [], path=p)
    with open(p, encoding="utf-8") as f:
        assert [json.loads(x)["id"] for x in f] == [4, 5, 6, 7, 8]


# -- a press of Book through the journal
class Stop(Exception):
    def __init__(self, msg, code=1):
        super().__init__(msg)
        self.code = code


class FakeR:
    """The work PC as book_run asks it: ctms_book's answer, a lost answer, the dashboard and the work PC's record."""

    def __init__(self, answer=None, timeout=False, held=None, record=None):
        self.answer, self.timeout, self.held, self.record = answer, timeout, held, record
        self.asked = []
        self.Stop = Stop

    def ask_waiting(self, action, wait_total=90, on_id=None, **args):
        self.asked.append((action, args))
        if on_id:
            on_id(77)
        if self.timeout:
            raise Stop("No answer from the work PC in time.", 4)
        return self.answer

    def result_of(self, cid):
        return self.held or (None, None)

    def ask(self, action, wait_total=90, **args):
        self.asked.append((action, args))
        if action == "book_recall":
            return {"ok": True, "detail": ""}, {"found": self.record or []}
        return {"ok": True}, {}


@pytest.fixture
def steps(jpath, monkeypatch):
    """Every step after the booking, recorded instead of done."""
    done = []
    monkeypatch.setattr(B, "_lock", lambda: True)
    monkeypatch.setattr(B, "owed_first", lambda orders: [])
    monkeypatch.setattr(B, "record_of", lambda ident: {"orders": ["9000001"], "to": "site@example.com"})
    monkeypatch.setattr(B, "tracker_rows", lambda R, trips, carrier, now=None: (done.append(("row", trips[0]["manifest"])) or 1, ""))
    monkeypatch.setattr(B, "site_email", lambda rec, job, trips: (done.append(("site", trips[0]["manifest"])) or True, "emailed x"))
    monkeypatch.setattr(B, "pass_email", lambda rec, trips, orders: (done.append(("pass",)) or True, "emailed pass"))
    monkeypatch.setattr(B, "file_away", lambda rec: done.append(("filed",)) or 1)
    monkeypatch.setattr(B, "take_off", lambda ident: (done.append(("off",)) or True, ""))
    monkeypatch.setattr(B, "sent_already", lambda *a, **k: False)
    return done


def _answer(trips, ok=True, detail="Booked 9000001 in 50s: MAN-01000001 ACCEPTED"):
    return {"ok": ok, "detail": detail}, {"trips": trips, "seconds": 50}


def test_a_booking_writes_the_row_emails_the_site_files_and_takes_it_off_in_that_order(steps):
    res = B.book(dict(JOB), R=FakeR(_answer([TRIP])))
    assert res["ok"]
    assert steps == [("row", "MAN-01000001"), ("site", "MAN-01000001"), ("filed",), ("off",)]
    assert J.get(J.key(JOB["orders"], DATE))["state"] == "done"


def test_he_is_told_the_hauliers_own_lines_came_off_his_quote(steps):
    note = ("MAN-01000001: the haulier's own lines (HIAB 70.00, NIGHT 110.00) taken off the 900 quote - haulage 720.00, "
            "total 900.00")
    answer = ({"ok": True, "detail": "Booked 9000001 in 60s: MAN-01000001 ACCEPTED"},
              {"trips": [dict(TRIP, cost="900.00")], "seconds": 60, "priced": [note]})
    res = B.book(dict(JOB, haulage=900), R=FakeR(answer))
    assert res["ok"] and f"Price: {note}." in res["said"]
    check = "CHECK BY HAND: MAN-01000003's lines couldn't be looked at again once it was ACCEPTED (x) - they came to it before"
    answer = ({"ok": True, "detail": "Booked"}, {"trips": [dict(TRIP, manifest="MAN-01000003")], "seconds": 60,
                                                 "notes": ["CTMS had \"x\" up from before: OK'd it", check]})
    res = B.book(dict(JOB, orders=["9000003"], record="9000003|06/11/2026"), R=FakeR(answer))
    assert f"{check}." in res["said"] and "up from before" not in res["said"]
    assert "Price:" not in B.book(dict(JOB, orders=["9000002"], record="9000002|06/11/2026"),
                                  R=FakeR(_answer([dict(TRIP, manifest="MAN-01000002")])))["said"]


def test_pressing_book_again_on_a_finished_job_books_nothing(steps):
    R = FakeR(_answer([TRIP]))
    B.book(dict(JOB), R=R)
    R.asked.clear()
    steps.clear()
    res = B.book(dict(JOB), R=R)
    assert res["ok"] and "Nothing booked again" in res["said"]
    assert R.asked == [] and steps == []


def test_a_second_press_after_a_failed_email_only_sends_the_email(steps, monkeypatch):
    monkeypatch.setattr(B, "site_email", lambda rec, job, trips: (False, "Outlook busy"))
    R = FakeR(_answer([TRIP]))
    B.book(dict(JOB), R=R)
    assert ("filed",) not in steps                           # the chain stays where the email's retry finds its thread
    monkeypatch.setattr(B, "site_email", lambda rec, job, trips: (steps.append(("site", "again")) or True, "emailed"))
    R.asked.clear()
    steps.clear()
    res = B.book(dict(JOB), R=R)
    assert "Nothing booked again" in res["said"]
    assert R.asked == []                                     # CTMS not asked
    assert steps == [("site", "again"), ("filed",)]          # the row is not pasted twice; the chain filed after


def test_a_retried_email_that_had_gone_already_is_not_sent_twice(steps, monkeypatch):
    monkeypatch.setattr(B, "site_email", lambda rec, job, trips: (False, "the run died after Send"))
    B.book(dict(JOB), R=FakeR(_answer([TRIP])))
    monkeypatch.setattr(B, "sent_already", lambda *a, **k: True)
    monkeypatch.setattr(B, "site_email", lambda rec, job, trips: pytest.fail("sent twice"))
    B.book(dict(JOB), R=FakeR(_answer([TRIP])))
    assert J.get(J.key(JOB["orders"], DATE))["steps"]["site_email"]["ok"]


@pytest.mark.parametrize("carrier, step, fake", [("ABCHAULAGE_DH", "site_email", "site_email"),
                                                 ("PASS_DH", "pass_email", "pass_email")])
def test_an_email_whose_run_died_straight_after_the_send_is_looked_for_and_not_sent_again(steps, monkeypatch,
                                                                                          carrier, step, fake):
    def died(*a):
        steps.append(("sent", step))
        raise KeyboardInterrupt              # the agent's kill, after the Send and before the journal heard of it
    monkeypatch.setattr(B, fake, died)
    with pytest.raises(KeyboardInterrupt):
        B.book(dict(JOB, carrier=carrier), R=FakeR(_answer([TRIP])))
    k = J.key(JOB["orders"], DATE)
    assert J.get(k)["steps"][step]["tries"] == 0 and J.get(k)["steps"][step]["started"]
    looked = []
    monkeypatch.setattr(B, "sent_already", lambda *a, **kw: looked.append(a) or True)
    monkeypatch.setattr(B, fake, lambda *a: pytest.fail("sent twice"))
    res = B.book(dict(JOB, carrier=carrier), R=FakeR(_answer([TRIP])))
    assert looked and "Nothing booked again" in res["said"]
    assert J.get(k)["steps"][step]["ok"] and steps.count(("sent", step)) == 1


def test_the_home_pc_giving_up_waiting_books_nothing_twice_and_picks_up_what_was_made(steps):
    R = FakeR(timeout=True)
    res = B.book(dict(JOB), R=R)
    assert not res["ok"] and res.get("pending")
    k = J.key(JOB["orders"], DATE)
    assert J.get(k)["state"] == "asking" and J.get(k)["ask_id"] == 77
    again = B.book(dict(JOB), R=R)                            # pressed again straight away: nothing to be had yet
    assert again.get("pending") and [a for a, _ in R.asked].count("ctms_book") == 1
    R.record = [{"id": 77, "ok": True, "said": "Booked", "trips": [TRIP]}]       # the work PC's own record has it
    res = B.book(dict(JOB), R=R)
    assert res["ok"] and "Already booked in CTMS: MAN-01000001" in res["said"]
    assert [a for a, _ in R.asked].count("ctms_book") == 1
    assert ("site", "MAN-01000001") in steps


def test_a_lost_answer_still_held_by_the_dashboard_is_used(steps):
    R = FakeR(timeout=True)
    B.book(dict(JOB), R=R)
    R.held = _answer([TRIP])
    res = B.book(dict(JOB), R=R)
    assert res["ok"] and res.get("resumed")


def test_the_timer_finds_a_lost_answer_and_sends_what_follows_but_leaves_the_row_to_him(steps, monkeypatch):
    R = FakeR(timeout=True)
    B.book(dict(JOB), R=R)
    k = J.key(JOB["orders"], DATE)
    monkeypatch.setattr(J, "LOST_AFTER", 0)
    R.record = [{"id": 77, "ok": True, "said": "Booked", "trips": [TRIP]}]
    monkeypatch.setattr(B, "_client", lambda: R)
    B.retry()
    e = J.get(k)
    assert e["state"] == "booked"
    assert ("site", "MAN-01000001") in steps and not any(s[0] == "row" for s in steps)
    assert J.left(e) == ["digihaul"]
    assert any("Retry" in i["need"] for i in J.open_items() if i["key"] == k)


def test_a_dashboard_error_after_the_command_was_numbered_is_never_taken_for_nothing_booked(steps):
    class Lost(FakeR):
        def ask_waiting(self, action, wait_total=90, on_id=None, **args):
            if self.timeout:                 # the first press: queued, numbered, then the dashboard falls over
                self.asked.append((action, args))
                on_id(77)
                raise Stop("The dashboard answered HTTP 502.")
            return super().ask_waiting(action, wait_total, on_id, **args)
    R = Lost(timeout=True)
    res = B.book(dict(JOB), R=R)
    k = J.key(JOB["orders"], DATE)
    assert not res["ok"] and res.get("pending") and "Nothing was booked" not in res["said"]
    assert J.get(k)["state"] == "asking" and J.get(k)["ask_id"] == 77
    R.timeout = False
    R.record = [{"id": 77, "ok": True, "said": "Booked", "trips": [TRIP]}]       # the work PC booked it after all
    res = B.book(dict(JOB), R=R)
    assert res["ok"] and "Already booked in CTMS: MAN-01000001" in res["said"]
    assert [a for a, _ in R.asked].count("ctms_book") == 1


def test_an_ask_whose_number_never_came_back_is_held_for_him_never_booked_again(steps, monkeypatch):
    class Unreached(FakeR):
        def ask_waiting(self, action, wait_total=90, on_id=None, **args):
            self.asked.append((action, args))
            raise Stop("Could not reach the dashboard at https://x: timed out", 4)     # the POST's answer lost
    R = Unreached()
    assert B.book(dict(JOB), R=R).get("pending")
    k = J.key(JOB["orders"], DATE)
    assert J.get(k)["state"] == "asking" and J.get(k)["ask_id"] is None
    again = B.book(dict(JOB), R=R)                            # pressed again: not "never asked", not booked again
    assert again.get("pending") and J.get(k)["state"] == "asking"
    monkeypatch.setattr(J, "LOST_AFTER", -1)
    B.retry()                                                 # the timer, once its answer is long overdue
    assert J.get(k)["state"] == "unknown"
    held = B.book(dict(JOB), R=R)
    assert held.get("held") and not held["ok"]
    assert [a for a, _ in R.asked].count("ctms_book") == 1


def test_a_refused_ask_made_nothing_and_the_next_press_books(steps):
    class Off(FakeR):
        def ask_waiting(self, action, wait_total=90, on_id=None, **args):
            raise Stop("Acting is switched off.", 5)
    res = B.book(dict(JOB), R=Off())
    assert not res["ok"] and "Nothing was booked" in res["said"]
    assert J.verdict(J.get(J.key(JOB["orders"], DATE))) == "book"


def test_a_stop_after_the_first_vehicle_still_tells_the_site_about_it(steps):
    res = B.book(dict(JOB, vehicles=2), R=FakeR(_answer([TRIP, {"manifest": "MAN-01000002", "status": "PLANNED"}],
                                                        ok=False, detail="Stopped after 90s: the carrier box")))
    assert res["ok"] and "Then CTMS stopped" in res["said"]
    assert ("site", "MAN-01000001") in steps


def test_a_row_whose_look_after_the_paste_failed_is_kept_as_written_and_never_pasted_again(steps, monkeypatch, tmp_path):
    from PIL import Image
    monkeypatch.setattr(B, "tracker_rows", ROWS)
    monkeypatch.setattr(B, "row_state", lambda im: {"blank": True, "above": True})
    monkeypatch.setattr(B, "picked_row", lambda im: (800, 824))           # and has come to rest on one row (15/12)
    monkeypatch.setattr(B, "in_name_box", lambda before, after: True)     # the Name Box took the address

    class Sheet(FakeR):
        OUT = str(tmp_path)

        def send_batch(self, name, steps_):
            if name == "tracker-check":
                raise Stop("Could not reach the dashboard: timed out", 4)
            Image.new("RGB", (8, 8)).save(os.path.join(self.OUT, "latest.png"))
            return 0

        def save_state(self, payload):
            pass
    R = Sheet(_answer([TRIP]))
    res = B.book(dict(JOB), R=R)
    k = J.key(JOB["orders"], DATE)
    assert res["ok"] and "1 row(s) written, but" in res["said"] and "check it by eye" in res["said"]
    assert J.get(k)["steps"]["digihaul"]["written"] == ["MAN-01000001"] and "digihaul" not in J.left(J.get(k))
    B.follow(k, R=R, only=["digihaul"])                      # his Retry
    assert [a for a, _ in R.asked].count("paste") == 1


def test_a_split_line_and_filters_left_changed_are_passed_on_to_him(steps):
    notes = ["9000001-1-1 split into 2", "PUT BACK BY HAND on the well's filters: Date '06/11/2026'",
             "the well's filters put back as they were", "9000001-1-1_S1 put up to NR_ARTIC_FL"]
    answer = ({"ok": False, "detail": "Stopped after 90s: the carrier box"},
              {"trips": [TRIP, {"manifest": "MAN-01000002", "status": "PLANNED"}], "seconds": 90, "notes": notes})
    res = B.book(dict(JOB, vehicles=2), R=FakeR(answer))
    assert "Then CTMS stopped" in res["said"]
    for n in (notes[0], notes[1], notes[3]):
        assert n in res["said"]
    assert "put back as they were" not in res["said"]


def test_a_rehearsal_never_touches_the_journal(steps, jpath):
    B.book(dict(JOB, dry=True), R=FakeR(_answer([TRIP], detail="Rehearsed")))
    assert not os.path.exists(jpath)


def test_a_trip_with_no_cost_on_file_leaves_the_row_to_him_rather_than_type_it_blank(steps):
    k = J.key(JOB["orders"], DATE)
    J.asking(JOB)
    J.asked(k, 5)
    R = FakeR(held=({"ok": True, "detail": "Booked 9000001 in 50s: MAN-01000009 ACCEPTED"}, None))
    res = B.book(dict(JOB), R=R)                              # the payload had gone: manifests from the words alone
    assert res["ok"] and "MAN-01000009's carrier costs weren't read back" in res["said"]   # held, never blank
    assert not any(s[0] == "row" for s in steps)


# -- the dashboard lets the home PC ask the work PC's record, as a look
def test_the_dashboard_passes_a_recall_as_a_look_with_only_its_orders_day_and_command():
    import importlib
    os.environ.setdefault("DASH_KEY", "dash-test-key")
    os.environ.setdefault("AGENT_KEY", "agent-test-key")
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "cloud"))
    S = importlib.import_module("server")
    assert "book_recall" in S.CTMS_READ and "book_recall" not in S.CTMS_DRIVE
    got = S._ctms_args("book_recall", {"orders": ["9000001", "x; rm"], "date": DATE, "ask": 77, "carrier": "EVIL"})
    assert got == {"orders": ["9000001"], "date": DATE, "ask": 77}


def test_the_bridge_answers_a_recall_from_its_record_without_needing_the_switch():
    import ctms_bridge
    assert "book_recall" in ctms_bridge.READ and "book_recall" not in ctms_bridge.DRIVE


# -- Book approved: his ticked list, one after another
READY = {"orders": ["9000001"], "kind": "delivery", "reply_at": "x", "missing": [], "details": {"time": {"confidence": "high"}}}


def test_strictly_ready_means_answered_nothing_missing_nothing_amber():
    assert B.not_ready(READY) == ""
    assert "missing: pts" in B.not_ready(dict(READY, missing=["pts"]))
    assert "not confirmed yet: offloading" in B.not_ready(dict(READY, details={"offloading": {"confidence": "amber"}}))
    assert "hasn't replied" in B.not_ready(dict(READY, reply_at=""))
    assert B.not_ready(dict(READY, reply_at="", phoned_at="x", missing=["pts"])) == ""     # the phone form asked it all
    assert B.not_ready({"orders": ["AH1"], "kind": "adhoc"}) == ""
    assert "no longer" in B.not_ready({})


def test_the_batch_goes_on_after_a_booking_or_a_clean_stop_and_nowhere_else():
    assert B.go_on({"ok": True})
    assert B.go_on({"ok": False, "said": "9000001 isn't in the order well for 06/11/2026. Nothing was booked."})
    assert B.go_on({"ok": False, "skipped": True, "said": "Not booked: still missing"})
    assert not B.go_on({"ok": False, "said": "Stopped after 80s: the carrier box"})
    assert not B.go_on({"ok": False, "refused": True, "said": "Acting is switched off. Nothing was booked."})
    assert not B.go_on({"ok": False, "pending": True})
    assert not B.go_on({"ok": False, "held": True})
    assert not B.go_on({"ok": False, "stopped": True, "said": "Stopped by you before any trip was made: Nothing was booked."})


class BatchR(FakeR):
    """Each ctms_book answered in turn; progress posts kept."""

    def __init__(self, answers):
        super().__init__()
        self.answers = list(answers)
        self.posts = []

    def ask_waiting(self, action, wait_total=90, on_id=None, **args):
        self.asked.append((action, args))
        if on_id:
            on_id(len(self.asked))
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    def http(self, method, path, body=None, timeout=45):
        self.posts.append((path, body))
        return 200, {"ok": True}


def _jobs(*orders):
    return [dict(JOB, orders=[o], record=f"{o}|{DATE}") for o in orders]


def test_a_batch_books_each_in_turn_and_tells_the_page_as_it_goes(steps, monkeypatch):
    monkeypatch.setattr(B, "record_of", lambda ident: dict(READY, orders=[ident.split("|")[0]], to="s@example.com"))
    t2 = dict(TRIP, manifest="MAN-01000002")
    R = BatchR([_answer([TRIP]), _answer([t2], detail="Booked 9000002: MAN-01000002 ACCEPTED")])
    res = B.batch(_jobs("9000001", "9000002"), run_id=5, R=R)
    assert res["ok"] and res["said"].startswith("2 of 2 booked")
    assert [r["manifests"] for r in res["results"]] == [["MAN-01000001"], ["MAN-01000002"]]
    assert [(b["i"], b["state"]) for _, b in R.posts] == [(0, "running"), (0, "booked"), (1, "running"), (1, "booked")]


def test_a_batch_skips_one_not_ready_any_more_and_books_the_rest(steps, monkeypatch):
    monkeypatch.setattr(B, "record_of", lambda ident: dict(READY, orders=[ident.split("|")[0]],
                                                          missing=["pts"] if ident.startswith("9000001") else []))
    R = BatchR([_answer([dict(TRIP, manifest="MAN-01000002")])])
    res = B.batch(_jobs("9000001", "9000002"), R=R)
    assert [r["state"] for r in res["results"]] == ["skipped", "booked"]
    assert [a for a, _ in R.asked].count("ctms_book") == 1          # the skipped one never reached CTMS


def test_a_batch_stops_at_the_first_that_leaves_ctms_for_him_and_starts_no_more(steps, monkeypatch):
    monkeypatch.setattr(B, "record_of", lambda ident: dict(READY, orders=[ident.split("|")[0]]))
    R = BatchR([_answer([], ok=False, detail="Stopped after 70s: the carrier box wouldn't open")])
    res = B.batch(_jobs("9000001", "9000002", "9000003"), R=R)
    assert not res["ok"] and "stopped at 9000001" in res["said"] and "2 not started" in res["said"]
    assert len(res["results"]) == 1


def test_stop_pressed_during_a_batch_ends_it(steps, monkeypatch):
    monkeypatch.setattr(B, "record_of", lambda ident: dict(READY, orders=[ident.split("|")[0]]))
    R = BatchR([_answer([TRIP]), Stop("Acting is switched off.", 5)])
    res = B.batch(_jobs("9000001", "9000002", "9000003"), R=R)
    assert [r["state"] for r in res["results"]] == ["booked", "not booked"]
    assert "stopped at 9000002" in res["said"]


def test_a_batch_never_books_an_order_the_journal_has_booked(steps, monkeypatch):
    monkeypatch.setattr(B, "record_of", lambda ident: dict(READY, orders=[ident.split("|")[0]]))
    B.book(_jobs("9000001")[0], R=FakeR(_answer([TRIP])))
    R = BatchR([_answer([dict(TRIP, manifest="MAN-01000002")])])
    res = B.batch(_jobs("9000001", "9000002"), R=R)
    assert [r["state"] for r in res["results"]] == ["booked", "booked"]
    assert [a for a, _ in R.asked].count("ctms_book") == 1


def test_the_dashboard_takes_only_good_jobs_for_a_batch_and_arms_for_its_length():
    import importlib
    import io
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "cloud"))
    S = importlib.import_module("server")
    S._ctms["book_run"] = None
    S._ctms["state"] = {"control": True}
    S._queue.clear()
    body = {"jobs": [dict(JOB), dict(JOB, orders=["bad ref!"]), dict(JOB, dry=True), "x"]}
    h = next(v for v in S.__dict__.values() if isinstance(v, type) and hasattr(v, "do_POST"))
    got = {}

    class Fake(h):
        def __init__(self):
            self.path = "/api/ctms/book_batch"
            self.headers = {"X-Auth": os.environ["DASH_KEY"], "Content-Length": "0"}

        def _json(self, code, data):
            got.update(code=code, data=data)
    f = Fake()
    raw = json.dumps(body).encode()
    f.headers["Content-Length"] = str(len(raw))
    f.rfile = io.BytesIO(raw)
    f.do_POST()
    assert got["code"] == 200, got
    cmd = S._queue[-1]
    assert cmd["action"] == "ctms_book_batch" and len(cmd["jobs"]) == 1     # the bad ref, the rehearsal, junk dropped
    assert S._ctms["book_run"]["batch"] and S._ctms["control_until"] > 0
    S._ctms["book_run"]["state"] = "done"


# -- Stop on the dashboard during a Book (16/11: Stop at 13:30:01, all four trips made at 13:31, swapped by hand)
def _stopped(trips, of=4):
    """The work PC's answer to a Book that Stop ended (ctms_bridge.stopped_by_you)."""
    made = ", ".join(f"{t['manifest']} {t['status']}" for t in trips)
    detail = (f"Stopped by you after {len(trips)} of {of} trips: {made}. The other {of - len(trips)} were not booked. "
              "Stop was acted on before trip 2, after 95s." if trips else
              "Stopped by you before any trip was made: nothing was booked. Stop was acted on before trip 1, after 20s.")
    return {"ok": False, "detail": detail}, {"trips": trips, "seconds": 95, "stop_pressed": True, "of": of}


def test_a_stop_part_way_keeps_what_was_made_holds_it_and_sets_nothing_to_follow(jpath):
    k = J.key(JOB["orders"], DATE)
    J.asking(dict(JOB, vehicles=4))
    e = J.answered(k, False, _stopped([TRIP])[0]["detail"], [TRIP], JOB["carrier"], pressed=True)
    assert e["state"] == "stopped" and J.accepted(e) == [TRIP] and e["stop_pressed"]
    assert J.left(e) == [] and J.verdict(e) == "hold" and J.due() == [] and J.unanswered() == []
    item = next(i for i in J.open_items() if i["key"] == k)
    assert item["state"] == "stopped" and item["manifests"] == ["MAN-01000001"] and item["todo"] == []
    assert item["need"].startswith("stopped by you after 1 of 4 trips (MAN-01000001 ACCEPTED)") and "Clear" in item["need"]
    e = J.by_hand(k)                                         # Clear, once CTMS has been looked at
    assert e["state"] == "clear" and J.verdict(e) == "book" and not [i for i in J.open_items() if i["key"] == k]
    # stopped before anything was made: nothing to hold, the next press books
    e = J.answered(k, False, _stopped([])[0]["detail"], [], JOB["carrier"], pressed=True)
    assert e["state"] == "clear" and e["history"][-1][1].startswith("Stop pressed: CTMS booked nothing")


def test_a_stop_part_way_sends_nothing_and_no_press_books_the_rest_till_it_is_cleared(steps):
    R = FakeR(_stopped([TRIP]))
    res = B.book(dict(JOB, vehicles=4), R=R)
    assert not res["ok"] and res["stopped"] and [t["manifest"] for t in res["trips"]] == ["MAN-01000001"]
    assert res["said"].startswith("Stopped by you after 1 of 4 trips: MAN-01000001 ACCEPTED. The other 3 were not booked.")
    assert "no DigiHaul row, no site email, and it stays on the map" in res["said"]
    assert steps == []                                       # no row, no email, not filed, not off the map
    k = J.key(JOB["orders"], DATE)
    assert J.get(k)["state"] == "stopped"
    R.asked.clear()
    again = B.book(dict(JOB, vehicles=4), R=R)               # pressed again: nothing booked, nothing sent
    assert again.get("held") and "you pressed Stop on it after MAN-01000001 ACCEPTED" in again["said"]
    assert R.asked == [] and steps == []
    B.retry()                                                # nor does the timer touch it
    assert steps == [] and J.get(k)["state"] == "stopped"
    J.by_hand(k)                                             # Clear: the next press books what CTMS still has
    R.answer = _answer([dict(TRIP, manifest="MAN-01000002")], detail="Booked 9000001 in 40s: MAN-01000002 ACCEPTED")
    res = B.book(dict(JOB, vehicles=3), R=R)
    assert res["ok"] and [a for a, _ in R.asked].count("ctms_book") == 1 and ("site", "MAN-01000002") in steps


def test_a_stop_before_any_trip_says_so_and_the_next_press_books(steps):
    res = B.book(dict(JOB), R=FakeR(_stopped([])))
    assert not res["ok"] and res["stopped"] and res["said"].startswith("Stopped by you before any trip was made")
    assert J.verdict(J.get(J.key(JOB["orders"], DATE))) == "book" and steps == []


def test_a_stopped_answer_picked_up_late_is_still_held_with_nothing_sent(steps, monkeypatch):
    R = FakeR(timeout=True)
    B.book(dict(JOB, vehicles=4), R=R)
    k = J.key(JOB["orders"], DATE)
    monkeypatch.setattr(J, "LOST_AFTER", 0)
    monkeypatch.setattr(B, "_client", lambda: R)
    words = _stopped([TRIP])[0]["detail"]
    # the work PC's own record, the dashboard's copy, and the dashboard's words alone
    for held, record in ((None, [{"id": 77, "ok": False, "said": words, "trips": [TRIP], "pressed": True}]),
                         (_stopped([TRIP]), []), (({"ok": False, "detail": words}, None), [])):
        J.asking(dict(JOB, vehicles=4))
        J.asked(k, 77)
        R.held, R.record = held, record
        B.retry()
        assert J.get(k)["state"] == "stopped" and steps == [], (held, record)


def test_a_stop_during_a_batchs_booking_ends_the_batch_there(steps, monkeypatch):
    monkeypatch.setattr(B, "record_of", lambda ident: dict(READY, orders=[ident.split("|")[0]]))
    R = BatchR([_stopped([TRIP])])
    res = B.batch(_jobs("9000001", "9000002", "9000003"), R=R)
    assert not res["ok"] and "you pressed Stop during 9000001, 2 not started" in res["said"], res["said"]
    assert res["trips"] == [{"manifest": "MAN-01000001", "status": "ACCEPTED"}] and steps == []
    assert [a for a, _ in R.asked].count("ctms_book") == 1
    R = BatchR([_stopped([])])                               # before anything was made: still the end of it
    res = B.batch(_jobs("9000004", "9000005"), R=R)
    assert not res["ok"] and "you pressed Stop during 9000004, 1 not started" in res["said"] and len(res["results"]) == 1


# -- the cost, checked once a trip is accepted (his 27/11: "double check the costs at the end of you accepting
# something" - an artic HIAB job went on as an artic flat with no HIAB on the order, at a third of the real price, and
# the DigiHaul row carried that figure to the haulier). Made-up prices.
HIAB_JOB = {"orders": ["9000001"], "to": "site@example.com", "details": {"offloading": {"value": "HIAB"}}}


def _charged(*lines, **kw):
    charges = [{"kind": k, "amount": f"{a:.2f}"} for k, a in lines]
    return dict(TRIP, charges=charges, total=f"{sum(a for _, a in lines):.2f}", **kw)


def test_a_trip_whose_charges_fit_the_job_passes_and_its_charges_are_said():
    ok, said = B.cost_check(HIAB_JOB, {}, [_charged(("Trip Haul Ma", 300.0), ("HIAB", 70.0))])
    assert ok and said == "MAN-01000001 370.00 (Trip Haul Ma 300.00, HIAB 70.00), CTMS's own price"
    ok, said = B.cost_check(HIAB_JOB, {"haulage": "370"}, [_charged(("Trip Haul Ma", 300.0), ("HIAB", 70.0))])
    assert ok and said == "MAN-01000001 370.00 (Trip Haul Ma 300.00, HIAB 70.00)"


def test_a_lifting_job_priced_without_its_lifting_gear_fails():
    ok, said = B.cost_check(HIAB_JOB, {}, [_charged(("Trip Haul Ma", 300.0))])
    assert not ok and "MAN-01000001 has no HIAB charge (Trip Haul Ma 300.00), yet the job needs one" in said
    assert "put the service on the order, then send the manifest again" in said
    either = dict(HIAB_JOB, details={"offloading": {"value": "BOTH"}})
    assert B.cost_check(either, {}, [_charged(("Trip Haul Ma", 300.0), ("MOFFETT", 90.0))])[0]   # his Moffett call
    assert B.cost_check({"orders": ["9000001"]}, {}, [_charged(("Trip Haul Ma", 300.0))])[0]       # none asked for


def test_a_quoted_trip_with_only_its_haulage_line_is_not_held_for_a_lifting_charge():
    # his 18/12: a HIAB rail job booked at a typed quote went on, but its DigiHaul row was held back - the haulier's
    # trips carry no service lines in CTMS, so no HIAB line could ever show. The quote is the price, HIAB and all.
    ok, said = B.cost_check(HIAB_JOB, {"haulage": "600"}, [_charged(("Trip Haul Ma", 600.0))])
    assert ok and said == "MAN-01000001 600.00 (Trip Haul Ma 600.00)"
    assert not B.cost_check(HIAB_JOB, {}, [_charged(("Trip Haul Ma", 600.0))])[0]                    # CTMS's own price
    assert not B.cost_check(HIAB_JOB, {"haulage": "650"}, [_charged(("Trip Haul Ma", 600.0))])[0]    # not the quote
    # a haulier that does price services in CTMS, with the quote met but no HIAB line: the order is missing its HIAB
    assert not B.cost_check(HIAB_JOB, {"haulage": "710"}, [_charged(("Trip Haul Ma", 600.0), ("NIGHT", 110.0))])[0]


def test_charges_that_dont_come_to_the_quote_fail():
    ok, said = B.cost_check({}, {"haulage": 900}, [_charged(("Trip Haul Ma", 900.0), ("NIGHT", 50.0))])
    assert not ok and said == "MAN-01000001's charges come to 950.00 (Trip Haul Ma 900.00, NIGHT 50.00), not the 900 quote"


def test_charges_not_read_back_always_fail_so_no_unread_cost_reaches_the_sheet():
    # his 04/12: three manifests' costs went on the DigiHaul sheet wrong - "You read the actual cost in carrier costs in
    # the finance tab". The Create Trip box's figure is never a row's cost, quote or no quote.
    ok, said = B.cost_check({"orders": ["9000001"]}, {}, [UNREAD])
    assert not ok and said.startswith("MAN-01000001's carrier costs weren't read back (its Create Trip box said 450.00, "
                                      "which isn't the carrier cost) - read its carrier costs on the trip's Finance tab")
    ok, said = B.cost_check(HIAB_JOB, {}, [UNREAD])
    assert not ok and "which isn't the carrier cost): check a HIAB charge is on it - read" in said
    ok, said = B.cost_check({}, {"haulage": 900}, [UNREAD])
    assert not ok and "check they come to the 900 quote" in said
    two = [_charged(("Trip Haul Ma", 300.0), ("HIAB", 70.0)), dict(UNREAD, manifest="MAN-01000002", charges=[
        {"kind": "Trip Haul Ma", "amount": "300.00"}, {"kind": "HIAB", "amount": None}])]
    ok, said = B.cost_check(HIAB_JOB, {}, two)
    assert not ok and said == "MAN-01000002: a charge line couldn't be read (Trip Haul Ma 300.00, HIAB ?) - look at its Payments in CTMS"


def test_a_failed_cost_check_holds_the_digihaul_row_and_the_rest_goes_on(steps, monkeypatch):
    monkeypatch.setattr(B, "record_of", lambda ident: dict(HIAB_JOB))
    res = B.book(dict(JOB), R=FakeR(_answer([_charged(("Trip Haul Ma", 300.0))])))
    assert res["ok"] and "COST CHECK FAILED: MAN-01000001 has no HIAB charge" in res["said"]
    assert "DigiHaul NOT written: the cost check didn't pass" in res["said"]
    assert "MAN-01000001, ABCHAULAGE_DH, 300.00" in res["said"]                 # the row to type, with the price to fix
    assert not any(s[0] == "row" for s in steps)                                # CTMS's figure never on the tracker
    assert ("site", "MAN-01000001") in steps and ("off",) in steps               # the site and the map aren't held
    e = J.get(J.key(JOB["orders"], DATE))
    assert J.left(e) == ["cost", "digihaul"] and e["trips"][0]["charges"] == [{"kind": "Trip Haul Ma", "amount": "300.00"}]


def test_a_passed_cost_check_writes_the_row_at_what_ctms_charges(steps, monkeypatch):
    monkeypatch.setattr(B, "record_of", lambda ident: dict(HIAB_JOB))
    res = B.book(dict(JOB), R=FakeR(_answer([_charged(("Trip Haul Ma", 300.0), ("HIAB", 70.0), cost="300.00")])))
    assert "Cost checked: MAN-01000001 370.00 (Trip Haul Ma 300.00, HIAB 70.00), CTMS's own price." in res["said"]
    assert ("row", "MAN-01000001") in steps and J.get(J.key(JOB["orders"], DATE))["state"] == "done"
    assert "cost 370.00" in res["said"]                                          # the booking's own line says it too
    assert B.row_text(_charged(("Trip Haul Ma", 300.0), ("HIAB", 70.0), cost="300.00"), "ABCHAULAGE_DH",
                      __import__("datetime").datetime(2026, 11, 1)).split("\t")[2] == "370.00"


def test_our_own_fleet_has_no_cost_check():
    assert "cost" not in J.needs("DHL_NOC")
