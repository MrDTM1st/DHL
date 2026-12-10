"""todo_update.py: a reply read in the chat goes onto the CTMS to-do as a checked update the Run can type."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ctms_run_plan as plan  # noqa: E402
import ctms_todo  # noqa: E402
import todo_update  # noqa: E402

FORM = {"date": "15/12/2026", "from": "08:00", "to": "", "offloading": "HIAB", "artic_access": "yes",
        "rear_steer": "no", "vehicle": "", "contact_name": "Sam Example", "contact_phone": "07700 900123",
        "alt_name": "Alex Sample", "alt_phone": "07700900456", "what3words": "one.two.three", "notes": ""}


def _add(tmp_path, **over):
    data = {"orders": ["9000001"], "who": "Sam Example", "form": dict(FORM), "flag": ""}
    data.update(over)
    store = str(tmp_path / "todo.json")
    return todo_update.add(data, path=store, when="2026-12-10 09:30"), store


def test_a_morning_reply_is_ready_to_run(tmp_path):
    out, store = _add(tmp_path, form=dict(FORM, collect="the day before"))
    assert out["ok"]
    it = [i for i in ctms_todo.load(store)["items"] if i["kind"] == "update"][0]
    p = plan.plan_update(it, {}, {})
    assert p["status"] == "ready"
    assert p["set"]["deliver"] == "15/12/26 08:00-10:00"
    assert p["set"]["comments"] == ("15/12/26 08:00 - Sam Example 07700900123 / Alex Sample 07700900456 - "
                                    "HIAB required - W3W ///one.two.three")


def test_no_collection_day_is_his_drop_down(tmp_path):
    out, store = _add(tmp_path)
    it = [i for i in ctms_todo.load(store)["items"] if i["kind"] == "update"][0]
    p = plan.plan_update(it, {}, {})
    assert p["status"] == "held"
    assert [c["options"] for c in p["checks"]] == [plan.COLLECT_DAYS]


def test_the_warning_rides_on_the_line(tmp_path):
    out, store = _add(tmp_path, flag="postcode AB1 2CD on the reply, AB1 9ZZ on the order")
    assert "CHECK: postcode AB1 2CD" in out["said"]


def test_a_night_delivery_owes_its_night(tmp_path):
    out, store = _add(tmp_path, form=dict(FORM, **{"from": "21:00"}))
    assert any(i["source"] == "services" and "NIGHT" in i["what"] for i in ctms_todo.load(store)["items"])


def test_bad_answers_add_nothing(tmp_path):
    out, store = _add(tmp_path, form=dict(FORM, contact_phone="not a number"))
    assert not out["ok"] and "contact" in out["said"]
    out, store = _add(tmp_path, orders=["9000001; rm"])
    assert not out["ok"]
    out, store = _add(tmp_path, form=dict(FORM, alt_phone="123"))
    assert not out["ok"] and "second contact" in out["said"]
    assert not os.path.exists(store) or not ctms_todo.load(store)["items"]
