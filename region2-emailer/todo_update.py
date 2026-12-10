"""
A site's reply that the desk never saw, put on the CTMS to-do from the chat - his ask 10/12: "can you put the ready to go
ctms replies in my to do list please?" The replies had gone to colleagues' emails, or were for an order the tracker
doesn't hold, so the reply check never put them on the list. Claude reads the email and fills in the same
answers his "Updated over the phone" form takes (phone_update.details_from checks every one of them); the order then
owes CTMS an update like any reply's, for the Run button. Nothing is typed into CTMS and nothing is sent here.

    python todo_update.py ANSWERS.json      prints {"ok", "said"} last

ANSWERS.json: {"orders": ["9000001"], "who": "Sam Example", "form": {date, from, to, offloading, artic_access,
rear_steer, pts, vehicle, contact_name, contact_phone, alt_name, alt_phone, what3words, notes, collect}, "flag": "..."}
`flag` is a warning for him, shown on the item's line (a postcode the reply gives that isn't the order's).
"""
import json
import re
import sys
from datetime import datetime

import ctms_todo
import delivery_details as dd
import phone_update as pu

LOCK_WAIT = 30
ORDER = re.compile(r"[A-Za-z0-9/_\-]{1,40}")


def build(data):
    """The answers -> (orders, who, details, answers, flag) or an error string."""
    orders = data.get("orders")
    if not isinstance(orders, list) or not 0 < len(orders) <= 10 or not all(
            isinstance(o, str) and ORDER.fullmatch(o) for o in orders):
        return "which orders? (1-10 order refs)"
    who = re.sub(r"\s+", " ", str(data.get("who") or "")).strip()
    if not who or len(who) > 60:
        return "who replied? (a name, up to 60 characters)"
    form = data.get("form") if isinstance(data.get("form"), dict) else {}
    rails = bool(str(form.get("pts") or "").strip())
    got, problems = pu.details_from(form, rails)
    if problems:
        return "check " + ", ".join(pu.LABELS.get(p, p) for p in problems)
    alt_name = re.sub(r"\s+", " ", str(form.get("alt_name") or "")).strip()
    alt_phone = pu._phone(form.get("alt_phone"))
    if alt_name or form.get("alt_phone"):
        if not alt_phone or not alt_name or len(alt_name) > 60:
            return "check the second contact (a name and a UK number)"
        got["alt_contact"] = {"name": alt_name, "phone": alt_phone, "confidence": dd.HIGH,
                              "raw": f"{alt_name} {alt_phone}"}
    answers = {}
    import ctms_run_plan as plan
    collect = str(form.get("collect") or "").strip()
    if collect:
        if collect not in plan.COLLECT_DAYS:
            return "check the collection day (" + " / ".join(plan.COLLECT_DAYS) + ")"
        answers["collect"] = collect
    if str(form.get("vehicle") or "").strip() in plan.VEHICLES:
        answers["veh"] = str(form["vehicle"]).strip()
    flag = re.sub(r"\s+", " ", str(data.get("flag") or "")).strip()
    if len(flag) > 200:
        return "the warning is too long (200 characters at most)"
    return orders, who, got, answers, flag


def add(data, path=None, when=None):
    """The reply's update onto the CTMS to-do -> {"ok", "said"}. The caller holds the tracker's lock."""
    built = build(data)
    if isinstance(built, str):
        return {"ok": False, "said": "Not added - " + built + "."}
    orders, who, got, answers, flag = built
    day = datetime.now().strftime("%d/%m") if not when else when[8:10] + "/" + when[5:7]
    what = f"{who} replied - update the order from it (added from the chat {day})"
    if flag:
        what += f" - CHECK: {flag}"
    it = ctms_todo.add("update", orders, what,
                       details={"details": got, "missing": [m for m in dd.missing(got) if m != "What3Words"],
                                "site": "", "to": "", "from_chat": True},
                       source="reply", path=path, when=when)
    for field, value in answers.items():
        it = ctms_todo.answer(it["id"], field, value, path=path) or it
    ctms_todo.services_due(orders, ctms_todo._reply_legs(got), path=path, when=when)
    return {"ok": True, "said": f"{' / '.join(orders)}: on the CTMS to-do - \"{what}\"."}


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(argv) != 2:
        print(__doc__.strip().splitlines()[-1].strip())
        return 2
    try:
        with open(argv[1], encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = None
    if not isinstance(data, dict):
        out = {"ok": False, "said": "Not added - the answers didn't read."}
    else:
        import outlook_gate as gate
        if gate.named_lock("phase2_tracker", wait=LOCK_WAIT) is None:
            out = {"ok": False, "said": "Not added - the reply check is updating the to-do; try again in a minute."}
        else:
            out = add(data)
    print(json.dumps(out))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
