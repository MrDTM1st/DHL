"""
The order panel's Book button, run here on the work PC in one go (his 02/11: "It takes me around 40 seconds to 1 minute
to book in something like that. That needs to be the target for you ... you've got to be faster than I am").

No picture is read between the steps: CTMS's own words on its menus and box titles are found by exact pixels
(ctms_book_templates.json) and what only the screen knows - which row is the order, which manifest is new - is read
through the Access Bridge. In order, the way he books:

  1. the order well's own To and the manifest tree's Sched both on the delivery day - one doesn't reliably follow the other
  2. the order's unscheduled lines for that day found in the well: as it stands, then with the Deliver column pressed
     (his tip: latest first, so the day's orders are on top), then with the well's own Refresh
  3. the delivery type put up when the real date makes it more urgent than the order says - "the delivery type has to
     be set before you create the trip"
  4. one line going on several vehicles: split equally through Order Summary, which brings the weight down with it
     (his rule: "whatever weight it had when it initially came into CTMS is the original weight you're supposed to be
     splitting it down to" - nothing is typed into a weight here). The parts are then set to their loads: each vehicle
     filled to the most it carries before the next (his 15/12 "the script should be split to max vehicle weight"), or shared
     out evenly where its maximum isn't known - CTMS leaves what doesn't divide on one of them
  5. each vehicle's trip: its lines selected in one go (his way 03/11: Shift-click down to the last, Ctrl-click when
     others sit between them), Create New Trip, the carrier, the trailer, the haulage (typed only when he gave one: tier 1
     comes off the matrix, DHL NOC stays 0), Create Trip, Yes once the box names the right carrier and a real cost; Save;
     Planned Orders says what the trip took - a line of ours it didn't gets Apply to Trip, one that isn't ours stops it
  6. every line checked on the manifest; with his quote, the trip's carrier lines made to add up to it (his 09/11: a quote
     is the TOTAL - CTMS's own lines for the haulier's HIAB, NIGHT, SAT, SUN stay, the haulage takes what's left); set
     Accepted, Save, read back

Anything not as expected stops there with what was done so far, and any box left open is backed out of so nothing goes
on half made. dry runs it all but presses No at the last box, so a run can be tried with nothing booked - but CTMS keeps a
trailer picked on the carrier screen as that line's Veh Type, whatever the last box is answered (seen 02/11).

Stop on the dashboard stops it too (16/11: Stop pressed at 13:30:01, and all four trips were still made at 13:31). It is
asked about only where stopping leaves nothing half made: before the lines are touched, before a split, before each trip,
and at the Confirm Create Trip box before its Yes (answered No then). A trip once confirmed is finished - saved, its lines
on, Accepted - and the booking stops before the next one.

Every px point is on the recipes' pictures - the batch's anchor moves it to wherever CTMS sits now; a screen point is
where the Access Bridge placed the thing.
"""
import json
import os
import re
import time
from datetime import datetime, timedelta

import ctms_filters
import ctms_lines
import ctms_orders
import ctms_rows

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(HERE, "ctms_book_templates.json")

CARRIER_FRAME = "Select a Carrier"
# A right-click menu opens beside where it was asked for: upwards on the 1910 x 915 window the recipes were measured
# on, DOWNWARDS on his 1720 x 1380 one at work, where Create New Trip sat at y 924 - under these boxes' old foot of
# 880 - and Book stopped at 'wm-create-trip' with nothing made (17/11). So a menu is looked for down to the foot of
# whatever window CTMS has: find clips a box to the picture.
FOOT = 10000
ROW_MENU = (430, 25, 810, FOOT)     # a well row's menu: beside the row, up or down as far as it has to go
TREE_MENU = (190, 25, 430, FOOT)    # a manifest's menu, likewise
STATUS_MENU = (400, 25, 520, FOOT)  # its Set Status list
SUMMARY_MENU = (150, 200, 345, FOOT)  # an Order Summary line's menu
PAYMENT_FRAME = "Confirm Payment"
TYPES_FRAME = "Delivery Types"
SPLIT_WORD = "split"               # in the Split window's name (not seen on the CTMS app yet, 11/11)
# The carrier screen, the payment box, the Delivery Types list and the Split window are worked by what the Access Bridge
# names their boxes and buttons, never by points (his 11/11): CTMS's window isn't one size at home and at work, and a box
# CTMS puts in the middle of its window moves with it - the Delivery Types list did, on the app (10/11).

MENU_BAR = (1000, 37)              # an empty bit of it: gives Java the focus, closes a menu left open
SCHED_ARROW = (162, 133)
TYPE_LIST = (273, 252)             # the card's Delivery Type list button: the card opens at CTMS's top left and stays
PLANNING_SAVE = (1337, 98)
ORDERS_BUTTON = (1360, 166)
PLANNED_X, PLANNED_Y = 13, 10      # Planned Orders' own X, from its top right corner: the panel doesn't open in one place
ORDER_SAVE, ORDER_CLOSE = (337, 733), (424, 733)
CURRENT_ROW = "#FFCC00"            # the well's current row, from its From Loc across

RANK = {"STANDARD": 0, "NEXT DAY": 1, "EMERGENCY": 2}
NOC = "DHL_NOC"
PICK_DOWNS = 30                         # Down presses after a list's first letter, looking for the row wanted (26/11)
CONFIRM_READS, CONFIRM_PAUSE = 5, 0.4   # the Confirm Create Trip box read again while its words aren't in (16/11)
NIGHT_FROM = 20                    # a delivery starting this late sits on the next day's schedule (seen 30/10, 02/11)
PAGES = 6                          # pages of the well looked through
LIST_PAGES = 8                     # looks down a drop-down: a letter of the carrier list can run to dozens
MANIFEST = re.compile(r"(MAN-\d+)\s*\((\w+)\)")
SCHEDULED_ON = re.compile(r"scheduled on trip:\s*(\d+)\s*/\s*(MAN-\d+)", re.I)
TYPE_ROW = re.compile(r"[^:\t]+:([^\t]*)")   # a list's row as the Access Bridge names it: "Column:value" (live 03/11)
ANCHOR = {"action": "anchor", "window": True}
# a copied line or a re-upload: a line that adds to its order unless it replaces one (his 26/11, a sleeper order's copy)
ADDED = re.compile(r"_(?:C\d+|RB\d*)$", re.I)
# What a read leaves out (03/11, measured live): Planning's Stops and Resources tab pages, never read by Book; with an
# order's card up, Planning and the OPOKUD window behind it altogether - the card is all that's wanted then
PLANNING_SKIP = ("Stops", "Resources")
CARD_SKIP = ("Planning", "OPOKUD")


class Stop(RuntimeError):
    """Not as expected: stop here. Its words are what he is told."""


class StopPressed(Stop):
    """Stop pressed on the dashboard while the booking ran. Raised only where nothing is left half made; its words say
    where that was ("before trip 2")."""


def templates():
    with open(TEMPLATES, encoding="utf-8") as f:
        t = json.load(f)
    t.update(ctms_orders.templates())
    return t


def _find(t, name, box, timeout, **extra):
    return ctms_orders._find(t, name, box, timeout, **extra)


def _click(pt, **extra):
    return dict({"action": "click", "px": list(pt)}, **extra)


def _key(name, after=0.05):
    return {"action": "key", "key": name, "after": after}


def _at(element):
    """The screen point at the middle of something the Access Bridge placed."""
    x, y, w, h = element["at"]
    return [x + w // 2, y + h // 2]


def placed(element):
    """Whether it is on the screen: what isn't comes with -1s."""
    at = element.get("at") or []
    return len(at) == 4 and at[2] > 0 and at[3] > 0


COPY_SUFFIX = re.compile(r"_(?:C\d+|RB|R)(?=$|_)", re.I)    # a Copy Orders copy, a re-book or a return


def belongs(ref, orders):
    """A well line is one of these orders'. A copy (_C1, Copy Orders), a re-book (_RB) or a return (_R) of an order is a
    job of its own: Book takes it only when it is one of the orders asked for - on 17/11 the tandem's copy
    AH18/11/26UB_C1 was picked up with AH18/11/26UB by the prefix alone."""
    if COPY_SUFFIX.search(str(ref or "")) and not any(COPY_SUFFIX.search(str(o or "")) for o in orders):
        return False
    return any(ctms_orders.belongs(ref, o) for o in orders)


def lines_of(rows, orders, date=""):
    """The well's rows that are these orders' lines, and on that day when one is given - his dated records: another day's
    lines of one order are another delivery."""
    got = (r for r in rows if belongs(r.get("cust_ref"), orders))
    return sorted((r for r in got if not date or ctms_orders.day(r.get("deliver")) == date), key=lambda r: r["cust_ref"])


def wait_days(collect, deliver):
    """Whole days from a line's collection day to its delivery day ("27/11/26 09:00", "30/11/26 09:00" -> 3); None when
    either can't be read."""
    try:
        c = datetime.strptime(str(collect or "").strip()[:8], "%d/%m/%y")
        d = datetime.strptime(str(deliver or "").strip()[:8], "%d/%m/%y")
    except ValueError:
        return None
    return (d - c).days


def sched_for_day(date):
    """The tree's yymmdd for a dd/mm/yyyy."""
    return datetime.strptime(date, "%d/%m/%Y").strftime("%y%m%d")


def sched_for_delivery(deliver):
    """The schedule a well row's "dd/mm/yy HH:MM" sits on: its own day - a night delivery's the next ("CTMS puts a night
    delivery on the NEXT day's schedule"). None when it can't be read."""
    try:
        when = datetime.strptime(str(deliver or "").strip()[:14], "%d/%m/%y %H:%M")
    except ValueError:
        return None
    return (when + timedelta(days=1 if when.hour >= NIGHT_FROM else 0)).strftime("%y%m%d")


def wanted_type(current, deliver, now):
    """The delivery type to set, or None when the order's will do. His bands, from now to the delivery's start: under 24
    hours EMERGENCY, up to 72 NEXT DAY, else STANDARD - only ever moved up: a Friday order for Monday can sit at 75 hours
    and he leaves it NEXT DAY as it came (30/10)."""
    try:
        when = datetime.strptime(str(deliver or "").strip()[:14], "%d/%m/%y %H:%M")
    except ValueError:
        return None
    hours = (when - now).total_seconds() / 3600
    want = "EMERGENCY" if hours < 24 else "NEXT DAY" if hours <= 72 else "STANDARD"
    have = next((k for k in RANK if str(current or "").strip().upper().startswith(k[:6])), "STANDARD")
    return want if RANK[want] > RANK[have] else None


def manifests(els):
    """Every manifest on the tree: {MAN-...: {"status", "at", "selected"}} - its labels read 'Level 0 05/11/26 08:00
    MAN-01000036  (ACCEPTED)', with their place on the screen (off it above or below when scrolled away)."""
    out = {}
    for e in els:
        nm = str(e.get("nm") or "")
        if e.get("r") == "label" and nm.startswith("Level "):
            m = MANIFEST.search(nm)
            if m:
                out[m.group(1)] = {"status": m.group(2), "at": e.get("at"), "selected": "selected" in (e.get("st") or [])}
    return out


def tree_box(els):
    return next((e.get("at") for e in els if e.get("r") == "tree"), None)


def new_manifest(els, before):
    """The manifest a Create Trip just made: CTMS's own status line if it still shows, else the one the tree didn't have."""
    for e in els:
        m = SCHEDULED_ON.search(str(e.get("nm") or "") + " " + str(e.get("v") or ""))
        if m:
            return m.group(2)
    now = manifests(els)
    new = [m for m in now if m not in before]
    picked = [m for m in new if now[m]["selected"]]     # a colleague's can turn up at the same moment
    return new[0] if len(new) == 1 else picked[0] if len(picked) == 1 else None


def card_ref(els):
    """The Customer Ref on the open order's card - its window is named by the internal number, not the ref."""
    return next((str(e.get("v") or "").strip() for e in ctms_rows._frame(els, "Order details for") or []
                 if e.get("r") == "text" and str(e.get("nm") or "").strip() == "Customer Ref"), "")


def planned_refs(els):
    """The customer refs on the Planned Orders panel, a window of its own."""
    return {str(e.get("v") or "").strip() for e in ctms_rows._frame(els, "Planned Orders") or []
            if e.get("r") == "text" and e.get("nm") == "Cust Ref"} - {""}


def frames(els):
    return [str(e.get("nm") or "") for e in els if e.get("r") == "internal frame"]


def sched_of(els):
    """The tree's Sched as it stands."""
    return next((str(e.get("v") or "").strip() for e in els if e.get("r") == "text" and e.get("nm") == "Sched"), "")


def carrier_cell(els, name):
    """His carrier's row on the carrier screen, by its cell - None when it isn't one of the lane's rows."""
    want = str(name).strip().upper()
    return next((e for e in ctms_rows._frame(els, CARRIER_FRAME) or [] if e.get("r") == "text" and placed(e)
                 and str(e.get("v") or "").strip().upper() == want), None)


def list_row(els, name):
    """An open drop-down's row with exactly these words, or None. Its rows come as labels with their places; those of a
    list opened earlier stay among them, placed nowhere."""
    want = str(name).strip().upper()
    return next((e for e in ctms_rows._frame(els, CARRIER_FRAME) or []
                 if e.get("r") == "label" and placed(e) and str(e.get("nm") or "").strip().upper() == want), None)


def confirm_box(els):
    """{"carrier", "revenue", "cost"} off the Confirm Create Trip box, or None when it can't be read. A Forms question comes
    as a window of its own, its words in its name: "Confirm Create Trip Carrier  X\\nRevenue  1.00\\nCost  2.00\\n...", and
    in its pane and label as well - read from all of them (16/11: one read had the window named and nothing more)."""
    q = ctms_rows.question(els)
    m = re.search(r"Confirm Create Trip\s+Carrier\s+(\S+)\s+Revenue\s+([\d,.]+)\s+Cost\s+([\d,.]+)",
                  " ".join(frames(els)) + " " + (q[0] if q else ""))
    if not m:
        return None
    return {"carrier": m.group(1), "revenue": m.group(2).replace(",", ""), "cost": m.group(3).replace(",", "")}


def carrier_up(els):
    """The carrier screen up in front: its Select Carrier there to press, or None. The window never goes - one left behind
    Planning reads with its buttons disabled (11/11) - so its being there says nothing."""
    return ctms_lines.button(els, CARRIER_FRAME, "Select Carrier")


def drop_downs(els):
    """The carrier screen's drop-downs, the trailer's then the Alternative Carrier's, each with the list it opens (None
    till it's open). They have no names of their own - each reads as what it holds (11/11) - so their order tells them
    apart. [] when the screen isn't up."""
    win = ctms_rows._frame(els, CARRIER_FRAME) or []
    out = []
    for i, e in enumerate(win):
        if e.get("r") == "combo box" and placed(e):
            after = win[i + 1] if i + 1 < len(win) else {}
            out.append((e, after if after.get("r") == "list" and placed(after) else None))
    return out


def window_with(els, word):
    """The first window with this word in its name - its frame, then what's inside it - or None when none is open."""
    i0 = next((i for i, e in enumerate(els) if e.get("r") == "internal frame"
               and word.lower() in str(e.get("nm") or "").lower()), None)
    if i0 is None:
        return None
    lv0, out = els[i0].get("lv", 0), [els[i0]]
    for e in els[i0 + 1:]:
        if e.get("lv", 0) <= lv0:
            break
        out.append(e)
    return out


def button_in(win, name):
    """A push button among these, enabled and on the screen, by its words before any ALT shortcut, any case."""
    return next((e for e in win or [] if e.get("r") == "push button" and placed(e) and "disabled" not in (e.get("st") or [])
                 and re.sub(r"\s+ALT\s+\w$", "", str(e.get("nm") or "")).strip().lower() == name.lower()), None)


def edit_box(win):
    """The first box among these that takes typing: on the screen, neither disabled nor read-only."""
    return next((e for e in win or [] if e.get("r") == "text" and placed(e)
                 and not {"disabled", "read-only"} & set(e.get("st") or [])), None)


# -- a trip's carrier lines (Planning > Finance > the left-hand Payments). His rule 09/11: a quote is the trip's TOTAL, yet
# CTMS puts the haulier's own lines for the order's services (HIAB, NIGHT, SAT, SUN...) on top of the haulage typed: on
# 23/11 four of them went on over a quote, so the manifest went out at far more than it and was put right by hand.
PAYMENTS_FRAME = "Payments for Trip"
HAULAGE = re.compile(r"\s*trip haul", re.I)       # "Trip Haulage" - or "Trip Haul Ma", the line a typed haulage makes
TAB_PREFIX = re.compile(r"^(?:[\w &/]+? tab page )+")
DATE = re.compile(r"^\d{2}/\d{2}/\d{4}$")


def clean(name):
    """A name without the "<tab> tab page " the Access Bridge puts before it - once more on every visit to the tab - nor an
    ALT shortcut after it."""
    name = re.sub(r"\s+", " ", re.sub(r"\s+(?:mnemonic|ALT)\s+\S+$", "", str(name or ""))).strip()
    return TAB_PREFIX.sub("", name).strip()


def cut_short(name, tab):
    """Whether a name is only what is left of "<tab> tab page" once the Access Bridge cut it off: late on 23/11 the carrier's
    Payments read "Finance tab page" eleven times over and ended before its own word."""
    n = str(name or "").strip()
    return bool(n) and f"{tab} tab page".startswith(n)


def under(els, el):
    """Everything under el in the Access Bridge's tree: the elements after it with a deeper level."""
    i = next((k for k, e in enumerate(els) if e is el), None)
    if i is None:
        return []
    out = []
    for e in els[i + 1:]:
        if e.get("lv", 0) <= el.get("lv", 0):
            break
        out.append(e)
    return out


def amount(text):
    try:
        return float(str(text).replace(",", "").strip())
    except ValueError:
        return None


def carrier_payments(page):
    """The carrier's Payments on Planning's Finance tab, or None: the button on the Trip Revenue row, left of it - the one
    right of it is the revenue's, and Calc Costs (never pressed) sits under that. Its name reads "Payments", or is cut
    short (23/11: the old by-name pick opened Order Revenue instead)."""
    pays = [e for e in page if e.get("r") == "push button" and placed(e)
            and (clean(e.get("nm")) == "Payments" or cut_short(clean(e.get("nm")), "Finance"))]
    rev = next((e for e in page if clean(e.get("nm")) == "Trip Revenue" and placed(e)), None)
    if rev is not None:
        mid = rev["at"][1] + rev["at"][3] / 2
        row = [e for e in pays if abs(e["at"][1] + e["at"][3] / 2 - mid) <= 10 and e["at"][0] + e["at"][2] <= rev["at"][0]]
        return row[0] if len(row) == 1 else None
    named = sorted((e for e in pays if clean(e.get("nm")) == "Payments"), key=lambda e: e["at"][0])
    return named[0] if len(named) == 2 else None


def payment_rows(win):
    """The lines on a trip's Payments window, top first: [{"cells", "amount", "el"}]. A line is the texts level with an
    AMOUNT cell that holds a figure - two a line, the amount and then its VAT - read by their place: the grid's cells have
    no other names (30/10, 23/11)."""
    part = [e for e in win or [] if e.get("r") == "text" and placed(e)]
    figures = sorted((e for e in part if "AMOUNT" in str(e.get("nm") or "") and str(e.get("v") or "").strip()),
                     key=lambda e: (e["at"][1], e["at"][0]))
    rows, top = [], None
    for e in figures:
        if top is None or e["at"][1] - top > 3:
            rows.append([])
            top = e["at"][1]
        rows[-1].append(e)
    out = []
    for line in rows:
        first = min(line, key=lambda e: e["at"][0])
        cells = sorted((e for e in part if abs(e["at"][1] - first["at"][1]) <= 3), key=lambda e: e["at"][0])
        out.append({"cells": [str(e.get("v") or "").strip() for e in cells], "amount": amount(first.get("v")),
                    "el": cells[0]})
    return out


def line_kind(row):
    """What a payment line is: its first cell that isn't a date ("HIAB", "NIGHT", "Trip Haul Ma")."""
    return next((c for c in row["cells"] if c and not DATE.match(c)), "?")


def charges_of(rows, changed=None):
    """A trip's payment lines as the home PC checks them (his 27/11: costs checked once a trip is accepted) -
    [{"kind", "amount"}], top first; `changed` gives a line's new amount by id(row), for one just typed over."""
    changed = changed or {}
    out = []
    for r in rows:
        a = changed.get(id(r), r["amount"])
        out.append({"kind": line_kind(r), "amount": None if a is None else f"{a:.2f}"})
    return out


def price_plan(rows, quote):
    """How the trip's lines come to the quote: (the haulage line, the other lines' sum, the haulage's new amount). The other
    lines stay as CTMS made them; only the haulage moves. Stop unless there is one haulage line and the others leave it
    something."""
    haul = [r for r in rows if any(HAULAGE.match(c) for c in r["cells"])]
    if len(haul) != 1:
        raise Stop(f"it has {len(haul)} haulage lines ({', '.join(line_kind(r) for r in rows) or 'no lines'}), and only "
                   "one can be set.")
    others = round(sum(r["amount"] or 0 for r in rows if r is not haul[0]), 2)
    new = round(quote - others, 2)
    if new <= 0:
        raise Stop(f"the haulier's own lines already come to {others:.2f}, more than the quote.")
    return haul[0], others, new


def pressable(win, name):
    """A push button among these, on the screen and enabled, by its name as clean reads it."""
    return next((e for e in win or [] if e.get("r") == "push button" and placed(e) and "disabled" not in (e.get("st") or [])
                 and clean(e.get("nm")).lower() == name.lower()), None)


def payment_box(els):
    """The box Edit opens on one payment ("Payment " and its number): its frame and what's in it, or None."""
    for e in els:
        nm = str(e.get("nm") or "")
        if e.get("r") == "internal frame" and nm.startswith("Payment ") and not nm.startswith(PAYMENTS_FRAME):
            return [e] + under(els, e)
    return None


def type_rows(els):
    """The Delivery Types list's rows, top first, each as its first column reads - None when the list isn't up."""
    win = ctms_rows._frame(els, TYPES_FRAME)
    if win is None:
        return None
    rows = (TYPE_ROW.match(str(e.get("nm") or "")) for e in win if e.get("r") == "label")
    return [m.group(1).strip() for m in rows if m]


def split_window(els):
    """The Split window's number box, Process and Exit as {"box", "process", "exit"} - None while one of them isn't
    there by its name."""
    win = window_with(els, SPLIT_WORD)
    parts = {"box": edit_box(win), "process": button_in(win, "Process"), "exit": button_in(win, "Exit")}
    return parts if all(v is not None for v in parts.values()) else None


def load_plan(loads, vehicles):
    """A booking's loads ([{"qty", "trailer"}], a vehicle each) as [(qty, trailer)], or None when there are none. Wrong
    ones stop the booking before CTMS is touched: one for every vehicle, each a whole number over 0 on a trailer."""
    if not loads:
        return None
    try:
        plan = [(float(x["qty"]), str(x["trailer"]).strip()) for x in loads]
    except (KeyError, TypeError, ValueError):
        raise Stop(f"The loads ({loads!r}) aren't a quantity and a trailer each. Nothing was booked.")
    n = max(1, int(vehicles or 1))
    if len(plan) != n or n < 2 or any(q <= 0 or q != int(q) or not t for q, t in plan):
        raise Stop(f"The loads ({loads_said(plan)}) don't fit a booking of {n} vehicle(s): one load a vehicle, two or "
                   "more, each a whole quantity on a trailer. Nothing was booked.")
    return plan


def loads_said(plan):
    """Loads in a line: "20 on NR_ARTIC_FL, 10 on NR_FLAT_RIG"."""
    return ", ".join(f"{q:g} on {t}" for q, t in plan or [])


def whole(v):
    """A quantity as a whole number ("150", "150.000", 150.0), or None when it isn't one."""
    try:
        n = float(str(v if v is not None else "").replace(",", "").strip())
    except ValueError:
        return None
    return int(n) if n > 0 and n == int(n) else None


def full_loads(total, kg, trailer, most_kg):
    """One line's quantity with each vehicle filled to the most it carries before the next one is used (his 31/10, and 15/12
    "the script should be split to max vehicle weight"): 150 t on tippers of 21 is seven of 21 and a 3. kg: the line's own
    weight in CTMS, so what one of them weighs. -> [(qty, trailer)], as many as the weight needs, or None when its weight,
    its quantity or the vehicle's maximum isn't known."""
    total = whole(total)
    try:
        kg, most = float(str(kg or 0).replace(",", "")), float(most_kg or 0)
    except (TypeError, ValueError):
        return None
    if total is None or kg <= 0 or most <= 0:
        return None
    each = int(most * total / kg + 1e-6)            # how many of them one vehicle carries
    if each < 1:
        return None                                 # one of them alone is over it: not for Book to settle
    out = [each] * (total // each) + ([total % each] if total % each else [])
    return [(float(q), str(trailer or "")) for q in out]


def even_loads(total, vehicles, trailer):
    """One line's quantity shared out evenly over its vehicles in whole units, the bigger loads first: 150 over 8 is six of
    19 and two of 18. For a vehicle whose maximum nobody has given, a Split equally, or more vehicles picked than the weight
    needs. CTMS's Split Orders rounds every part down and puts what's left over on one (15/12: seven of 18 and a 24, over
    what a tipper takes). None when it divides exactly, which CTMS gets right by itself, or when the quantity isn't a whole
    number anyone knows."""
    n, total = max(1, int(vehicles or 1)), whole(total)
    if n < 2 or total is None or total < n or total % n == 0:
        return None
    more = total % n
    return [(float(total // n + (1 if i < more else 0)), str(trailer or "")) for i in range(n)]


def sizes_said(plan):
    """Loads of one trailer in a few words: "7 x 21, 1 x 3"."""
    sizes = [q for q, _ in plan or []]
    return ", ".join(f"{sizes.count(q)} x {q:g}" for q in sorted(set(sizes), reverse=True))


def line_wants(refs, orders, qty):
    """Each line's quantity as the desk knows the order's: an order of one line has the order's whole quantity; an order
    over several lines has no figure a line (only the total could be checked, and which line is short can't be told), so
    those lines are checked Detail against Order Items alone."""
    out = {}
    for o in orders:
        if qty.get(str(o)) in (None, ""):
            continue
        mine = [r for r in refs if belongs(r, [o])]
        if len(mine) == 1:
            out[mine[0]] = float(qty[str(o)])
    return out



SERVICE_CODES = ("NIGHT", "SAT", "SUN")     # the services Book puts on a line itself (his 11/12): its times owe them


def service_cells(els):
    """The open card's Services tab: its Service Id cells, top down."""
    frame = ctms_lines._frame(els, ctms_lines.CARD) or []
    head = next((e for e in frame if e.get("r") == "push button" and str(e.get("nm") or "").strip() == "Service Id"
                 and ctms_lines.placed(e)), None)
    if head is None:
        return []
    x, y, w, _h = head["at"]
    return sorted((e for e in frame if e.get("r") == "text" and ctms_lines.placed(e) and e["at"][1] > y
                   and x <= e["at"][0] + e["at"][2] // 2 < x + w and str(e.get("v") or "").strip()),
                  key=lambda e: e["at"][1])


def blank_qty(els, cell):
    """The Qty box on a service's row when it is empty or 0 (a service CTMS takes with Qty 0 charges nothing - seen
    11/12): the row's editable text, right of the Id, holding "" or 0. None when it's set already."""
    frame = ctms_lines._frame(els, ctms_lines.CARD) or []
    return next((e for e in frame if e.get("r") == "text" and ctms_lines.placed(e) and e is not cell
                 and abs(e["at"][1] - cell["at"][1]) <= 3 and e["at"][0] > cell["at"][0]
                 and str(e.get("v") or "").strip() in ("", "0", "0.00") and "read-only" not in (e.get("st") or [])),
                None)


def service_ids(els):
    """The open card's Services tab: every Service Id on it, upper case, top down - the cells under its "Service Id"
    heading."""
    frame = ctms_lines._frame(els, ctms_lines.CARD) or []
    head = next((e for e in frame if e.get("r") == "push button" and str(e.get("nm") or "").strip() == "Service Id"
                 and ctms_lines.placed(e)), None)
    if head is None:
        return []
    x, y, w, _h = head["at"]
    cells = sorted((e for e in frame if e.get("r") == "text" and ctms_lines.placed(e) and e["at"][1] > y
                    and x <= e["at"][0] + e["at"][2] // 2 < x + w and str(e.get("v") or "").strip()),
                   key=lambda e: e["at"][1])
    return [str(e.get("v")).strip().upper() for e in cells]


class Booking:
    """One Book press. run(steps): steps carried out in CTMS's window, raising when one fails; read(): the Access Bridge's
    elements; seen(name, box): whether a template shows there now; t: the templates; stopped(): whether Stop has been
    pressed on the dashboard since the booking began (asked only at halt's points - none given, it never stops)."""

    def __init__(self, run, read, seen, t, now=None, dry=False, stopped=None):
        self.run, self.read, self.seen, self.t = run, read, seen, t
        self.now = now or datetime.now()
        self.dry = dry
        self.stopped = stopped or (lambda: False)
        self.of = 1                # the trips this booking is to make: one a vehicle
        self.els = []
        self.sched = ""
        self.flipped = False       # the Deliver column pressed: pressed again at the end, so it's as he left it
        self.to_was = ""           # the well's To as he had it: put back at the end
        self.trips = []
        self.reads = 0             # Access Bridge reads this booking took: the seconds he waits are mostly these
        self.filters_was = {}      # the well's filters as he had them, while Book has them cleared: {window: {name: value}}
        self.has_tree = False
        self.veh_kept = ""         # what CTMS now keeps as the Veh Type of the line taken to the carrier screen
        self.said = []
        self.priced = []           # each trip whose haulage was set so its lines add up to his quote, in words
        self.stages = []
        self._t = time.time()

    def stage(self, name):
        """How long that part took, for the seconds he is shown."""
        now = time.time()
        self.stages.append([name, round(now - self._t, 1)])
        self._t = now

    def halt(self, where):
        """Stop pressed on the dashboard: the booking ends here. Called only where stopping leaves nothing half made -
        before the lines are touched, before a split, before each trip (the Confirm box asks for itself, so as to answer
        No first) - never between the Yes and Planning's Save, nor while a confirmed trip's lines go on and it is
        accepted."""
        if self.stopped():
            raise StopPressed(where)

    def look(self, tree=False, asking=False, card=False):
        """CTMS as it is now, through the Access Bridge. tree: Planning's manifest tree as well - only wanted around a
        trip being made (the manifests before, the new one after, Accepted): 112 rows on a weekday (03/11), read for
        nothing everywhere else. asking: a question of CTMS's is expected on this read (Confirm Create Trip, "discard
        your changes?") - any other one stops the booking, answered the way that changes nothing. card: an order's card
        is what's wanted - Planning behind it isn't read (850 things, 03/11)."""
        for _ in range(3):
            self.els = self.read(tree, CARD_SKIP if card else PLANNING_SKIP)
            self.has_tree = tree
            self.reads += 1
            if not self.notice():                         # CTMS's harmless notice: OK'd, read again
                break
        if not asking:
            self.unasked()
        return self.els

    def notice(self):
        """A notice CTMS gives only for information (ctms_rows.harmless: "Missed delivery window", 25/11) OK'd where the
        Access Bridge places its OK, and said - the booking carries on. True if one was up."""
        q = ctms_rows.question(self.els)
        if not ctms_rows.harmless(q) or not placed(q[1]["ok"]):
            return False
        self.run([{"action": "click", "screen": _at(q[1]["ok"]), "after": 0.6}])
        said = re.sub(r"\s+", " ", q[0]).strip()
        self.said.append(f'CTMS said "{said[:160]}": OK\'d it and carried on')
        return True

    def unasked(self):
        """A Forms question nobody asked for (03/11, live: "A schedule must be selected." when a list ran off its end):
        read, answered OK when that's all it offers, else No / Cancel - never Yes - and the booking stopped with CTMS's
        own words, so nothing goes on over it."""
        q = ctms_rows.question(self.els)
        if not q:
            return
        words, buttons = q
        said = re.sub(r"\s+", " ", words).strip()
        pick = next((buttons[k] for k in ("ok", "no", "cancel") if k in buttons), None)
        if pick is not None and placed(pick):
            try:
                self.run([{"action": "click", "screen": _at(pick), "after": 0.5}])
            except Exception:
                pass
        raise Stop(f"CTMS asked something unexpected: \"{said[:200]}\" - answered "
                   f"{(str(pick.get('nm')).split() or ['nothing'])[0] if pick is not None else 'nothing'} and stopped "
                   "there.")

    def asked(self, words="", seconds=8):
        """A Forms question with these words, once it's up, found through the Access Bridge: these sit in the middle of CTMS's
        window, so they move with its size (his 04/11). None if none came; one with other words stops the booking."""
        end = time.time() + seconds
        while True:
            self.look(asking=True)
            q = ctms_rows.question(self.els)
            if q and words.lower() in q[0].lower():
                return q
            if q:
                self.unasked()
            if time.time() >= end:
                return None
            time.sleep(0.2)

    def ok_step(self, q, **extra):
        """The step that presses a question's OK. One without an OK is not what was expected: it stops the booking."""
        ok = q[1].get("ok")
        if ok is None or not placed(ok):
            self.unasked()
            raise Stop(f"CTMS asked \"{q[0][:200]}\" and its OK couldn't be found - look at it.")
        return dict({"action": "click", "screen": _at(ok)}, **extra)

    def until(self, check, seconds, what, card=False):
        """CTMS read until check(els) gives its answer - the boxes that move with CTMS's window found by their names (his
        11/11: the window isn't one size at home and at work) - or the booking stopped there, nothing more done."""
        end = time.time() + seconds
        while True:
            got = check(self.look(card=card))
            if got:
                return got
            if time.time() >= end:
                raise Stop(f"{what} didn't come up, so nothing more was done. On the screen: "
                           + " | ".join(frames(self.els))[:200])
            time.sleep(0.3)

    # -- getting about
    def start(self):
        """CTMS with Planning up and nothing open over it - an order left open with changes stops the run, untouched."""
        self.run([{"action": "anchor"}, _click(MENU_BAR, after=0.4), ANCHOR])
        self.look(asking=True)
        left = ctms_rows.question(self.els)
        if left and set(left[1]) == {"ok"} and placed(left[1]["ok"]):
            # a notice already up before this booking began (live 03/11: "FRM-92220: access to system clipboard
            # denied"): not this booking's - OK'd, said, and on we go
            self.run([{"action": "click", "screen": _at(left[1]["ok"]), "after": 0.5}, ANCHOR])
            words = re.sub(r"\s+", " ", left[0]).strip()[:120]
            self.said.append(f"CTMS had \"{words}\" up from before: OK'd it")
            self.look()
        else:
            self.unasked()
        if not any(f.startswith("Planning") for f in frames(self.els)):
            self.summary_away()            # first: once Planning opens over it, its Close can't be seen (26/11)
            self.run([{"action": "anchor"}, _click((121, 36), react=True, box=[60, 45, 300, 150], quiet=0.2, timeout=5),
                      _click((128, 87), react=True, box=[280, 60, 460, 300], quiet=0.2, timeout=5),
                      _click((249, 258), after=0.3), ANCHOR])                      # Trip Management > Planning
            for _ in range(10):
                if any(f.startswith("Planning") for f in frames(self.look())):
                    break
            else:
                raise Stop("Planning would not open in CTMS.")
        if any(f.startswith("Order details for") for f in frames(self.els)):
            self.run([_click(ORDER_CLOSE, after=1.0)])
            self.look(asking=True)
            asked = next((f for f in frames(self.els) if "discard your changes" in f), None)
            if asked:
                cancel = next((e for e in ctms_rows._frame(self.els, asked) or [] if e.get("r") == "push button"
                               and str(e.get("nm") or "").startswith("Cancel")), None)
                if cancel is not None:
                    self.run([{"action": "click", "screen": _at(cancel), "after": 0.5}])
                raise Stop("An order is open in CTMS with changes not saved. Nothing was touched: save or close it and "
                           "press Book again.")
        self.summary_away()
        self.carrier_window_away()

    def summary_away(self):
        """Order Summary left up - the routes and the to-do's Run leave it, with its search card - shut by its own Close,
        the card first, while nothing but that card is in front of it. Under Planning its Close can't be seen (26/11:
        Book opened Planning over one and stopped on 'os-close'), and there it hides nothing Book needs: left alone."""
        names = frames(self.els)
        at = next((i for i, f in enumerate(names) if f.startswith("Order Summary")), None)
        if at is None or any(not f.startswith("Order Search") for f in names[:at]):
            return
        if self.seen("os-card", ctms_orders.CARD_BOX) or ctms_orders.card_up(self.els):
            self.run(ctms_orders.card_close_at(self.els))
        self.run(ctms_orders.close_summary(self.t))
        self.look()

    def carrier_window_away(self):
        """A carrier window up in front is closed by its own Exit, which changes nothing. One behind Planning is left for
        the end of the booking (carrier_window_behind): the Window menu is never opened before or during one."""
        if not any(f.startswith(CARRIER_FRAME) for f in frames(self.els)):
            return
        leave = ctms_lines.button(self.els, CARRIER_FRAME, "Exit")       # enabled only with the screen in front (11/11)
        if leave is not None:
            self.run([{"action": "click", "screen": _at(leave), "after": 0.8}])
            self.look()

    def menu_bar(self):
        """CTMS read with its menus in - Book's reads leave them out to be quick. [] from a reader that can't."""
        try:
            return self.read(False, PLANNING_SKIP, menus=True)
        except TypeError:
            return []

    def carrier_window_behind(self):
        """A carrier window CTMS left BEHIND Planning: it puts Planning over it once a trip is confirmed (every real
        booking 16/11), and there its Exit can't be pressed. Brought forward by CTMS's Window menu and closed by its own
        Exit, which changes nothing. His call 16/11: only here, at the end of a booking that made a trip, and only when
        one is there - never at the start of a Run or a Book (his 04/11 still stands). What can't be done is said, for
        him to close by hand; the booking stands either way."""
        for _ in range(2):                                   # a second one, should CTMS have stacked them
            self.look()
            if not any(f.startswith(CARRIER_FRAME) for f in frames(self.els)):
                return
            self.carrier_window_away()                       # up in front after all: its own Exit
            if not any(f.startswith(CARRIER_FRAME) for f in frames(self.els)):
                return
            menu = next((e for e in self.menu_bar() if e.get("r") == "menu" and str(e.get("nm") or "").startswith("Window")
                         and placed(e)), None)
            if menu is None:
                break
            self.run([{"action": "click", "screen": _at(menu), "after": 0.5}])
            item = next((e for e in self.menu_bar() if e.get("r") in ("radio button", "menu item")
                         and CARRIER_FRAME in str(e.get("nm") or "") and placed(e)), None)
            if item is None:
                self.run([_click(MENU_BAR, after=0.3)])      # the menu shut again, nothing picked
                break
            self.run([{"action": "click", "screen": _at(item), "after": 0.8}])
            self.look()
            leave = ctms_lines.button(self.els, CARRIER_FRAME, "Exit")
            if leave is None:
                break
            self.run([{"action": "click", "screen": _at(leave), "after": 0.8}])
        self.look()
        if any(f.startswith(CARRIER_FRAME) for f in frames(self.els)):
            self.said.append("CLOSE BY HAND: a carrier window is left behind Planning (Window > Select a Carrier > Exit)")

    def set_sched(self, want):
        """The tree on that schedule: its list runs newest first, a day a row, so Up once per day ahead, Enter, read
        back (his walkthrough 29/10; a click on an open list's row can pick nothing)."""
        for _ in range(3):
            have = sched_of(self.els)
            if have == want:
                self.sched = want
                return
            try:
                days = (datetime.strptime(want, "%y%m%d") - datetime.strptime(have, "%y%m%d")).days
            except ValueError:
                raise Stop(f"Could not read the manifest tree's Sched ('{have}').")
            self.run([ANCHOR, _click(SCHED_ARROW, after=0.5)] + [_key("up" if days > 0 else "down")] * abs(days)
                     + [_key("enter", 0.3), {"action": "settle", "quiet": 0.6, "timeout": 15}])
            self.look()
        raise Stop(f"The manifest tree wouldn't go to schedule {want}: it shows {sched_of(self.els)}.")

    def to_box(self):
        """The well's To: its arrow, and its list's rows when open. Only an open list hands over what To says."""
        frame = ctms_rows._frame(self.els) or []
        at = next((i for i, e in enumerate(frame) if e.get("r") == "combo box" and e.get("nm") == "To" and placed(e)), None)
        if at is None:
            raise Stop("Could not find the order well's To date in Planning. Nothing was booked.")
        rows = []
        for e in frame[at + 1:]:
            if e.get("lv", 0) <= frame[at].get("lv", 0):
                break
            if e.get("r") == "label" and placed(e) and re.fullmatch(r"\d{6}", str(e.get("nm") or "")):
                rows.append(e)
        x, y, w, h = frame[at]["at"]
        return [x + w - 10, y + h // 2], rows

    def move_to(self, want):
        """The well's To on that schedule, the way the tree's goes: its list runs oldest first, a day a row, so Down once per
        day ahead, Enter (seen live 02/11). True when it was there already, the list shut again; the well re-queries if not."""
        arrow, rows = self.to_box()[0], []
        for _ in range(3):                               # a click without the focus may only give it the focus
            self.run([{"action": "click", "screen": arrow, "after": 0.5}])
            self.look()
            arrow, rows = self.to_box()
            if rows:
                break
        have = next((str(e["nm"]) for e in rows if "selected" in (e.get("st") or [])), "")
        if not have:
            if rows:
                self.run([{"action": "click", "screen": arrow, "after": 0.3}])
            raise Stop("Could not read the order well's To date. Nothing was booked.")
        self.to_was = self.to_was or have
        if have == want:
            self.run([{"action": "click", "screen": arrow, "after": 0.3}])
            return True
        days = (datetime.strptime(want, "%y%m%d") - datetime.strptime(have, "%y%m%d")).days
        self.run([_key("down" if days > 0 else "up")] * abs(days)
                 + [_key("enter", 0.3), {"action": "settle", "quiet": 0.6, "timeout": 15}])
        return False

    def set_day(self, want):
        """The well's To and the tree's Sched on that schedule (his 02/11: the order is found by the well's own date, and "the
        manifest tree, you have to do the same thing"). To is read back last: a change of the tree's Sched can move it."""
        self.move_to(want)
        self.set_sched(want)
        for _ in range(3):
            if self.move_to(want):
                return
        raise Stop(f"The order well's To wouldn't go to {want}. Nothing was booked.")

    def well(self):
        return ctms_rows.rows(self.els)

    def page_down(self, rows):
        self.run([{"action": "click", "screen": ctms_rows.point(rows[0]), "after": 0.3}, _key("pagedown", 0.8)])
        self.look()

    def scan(self, orders, date, hunt=True):
        """The orders' lines for that day from the page on the screen on, downwards. hunt False: only further down when
        this page has some of them and they run off its end."""
        got, rows = {}, self.well()
        for _ in range(PAGES):
            got.update((r["cust_ref"], r) for r in lines_of(rows, orders, date))
            if not rows or (not got and not hunt):
                break
            if got and not belongs(rows[-1]["cust_ref"], orders) and not self.ends_on(rows, date):
                break                          # the last of them is above the page's end: there are no more under it
            # (a page that still ends on their day reads on: on a busy day other orders' lines sit between this one's -
            # the scan stopped at the first of them, and the rest of the order was "missing", 13/11)
            if not got and date and self.all_before(rows, date):
                break                          # latest first and this page is already before that day
            top = rows[0]["cust_ref"]
            self.page_down(rows)
            rows = self.well()
            if not rows or rows[0]["cust_ref"] == top:
                break
        return [got[k] for k in sorted(got)]

    def well_days(self, rows):
        """The delivery days of these rows, in the order they show."""
        return [datetime.strptime(r["deliver"][:8], "%d/%m/%y") for r in rows
                if re.match(r"\d{2}/\d{2}/\d{2}", str(r.get("deliver") or ""))]

    def all_before(self, rows, date):
        """Whether a page running latest first has nothing as late as that dd/mm/yyyy."""
        days = self.well_days(rows)
        return bool(days) and days[0] >= days[-1] and days[0] < datetime.strptime(date, "%d/%m/%Y")

    def ends_on(self, rows, date):
        """Whether the page's last row delivers on that dd/mm/yyyy (no date given: no)."""
        last = self.well_days(rows[-1:])
        return bool(date and last and last[0].strftime("%d/%m/%Y") == date)

    def latest_first(self, date=""):
        """His way to an order in the well: "put the schedule to date on the delivery date, and then you press the deliver
        column, it reverses the sort order" - the latest first, so with To on its day the order is on top. Pressed only
        when the page runs earliest first: a page all on one day can't show which way it runs, so it is turned round
        only when that day is before the one wanted - one already on the day was turned the wrong way, and the day's
        lines went to the bottom past the hunt (seen in main at 8863347)."""
        days = self.well_days(self.well())
        if not days:
            return
        if days[0] < days[-1]:
            self.press_deliver()
        elif days[0] == days[-1] and date and days[0] < datetime.strptime(date, "%d/%m/%Y"):
            self.press_deliver()

    def press_deliver(self):
        """The Deliver column's heading pressed: it turns the well's order round."""
        hdr = next((e for e in self.els if e.get("r") == "push button" and e.get("nm") == "Deliver From" and placed(e)), None)
        if hdr is None:
            return False
        self.run([{"action": "click", "screen": _at(hdr), "after": 0.3}, {"action": "settle", "quiet": 0.5, "timeout": 15}])
        self.flipped = not self.flipped
        self.look()
        return True

    def refresh_well(self):
        """The well's own Refresh, off a row's menu - it isn't live: an import or a split only shows after it."""
        rows = self.well()
        if not rows:
            return                         # nothing delivering by that day as it is filtered: no row to right-click
        pt = ctms_rows.point(rows[0])
        self.run([{"action": "click", "screen": pt, "after": 0.7}, {"action": "click", "screen": pt, "right": True, "after": 0.3},
                  _find(self.t, "wm-refresh", ROW_MENU, 3, click=True, after=0.3),
                  {"action": "settle", "quiet": 0.6, "timeout": 20}])
        self.look()

    def lines(self, orders, date):
        """The orders' lines for that day - as the well stands, then latest first, then refreshed. [] when it hasn't got
        them."""
        got = self.scan(orders, date, hunt=False)
        if not got:
            self.latest_first(date)
            got = self.scan(orders, date)
        if not got:
            self.refresh_well()
            got = self.scan(orders, date)
        return got

    def on_screen(self, ref):
        """A line's row on the screen now, the well paged to it."""
        row = ctms_rows.find(self.well(), ref)
        if row:
            return row
        rows = self.well()
        if rows:
            self.run([{"action": "click", "screen": ctms_rows.point(rows[0]), "after": 0.3}] + [_key("pageup", 0.2)] * PAGES
                     + [{"action": "wait", "seconds": 0.5}])
            self.look()
        for _ in range(PAGES):
            rows = self.well()
            row = ctms_rows.find(rows, ref)
            if row or not rows:
                break
            top = rows[0]["cust_ref"]
            self.page_down(rows)
            if self.well() and self.well()[0]["cust_ref"] == top:
                break
        row = ctms_rows.find(self.well(), ref)
        if not row:
            raise Stop(f"{ref} went from the order well.")
        return row

    def row_menu(self, row, template, keep=False):
        """The row made current - shown by its colour, as a right-click works on the current record - then its menu's
        item (the menu's place moves with the row). keep: it was the last of several selected, and a plain click would
        lose the others."""
        pt = ctms_rows.point(row)
        self.run(([] if keep else self.make_current(row)) + [{"action": "click", "screen": pt, "right": True, "after": 0.3},
                                                             _find(self.t, template, ROW_MENU, 3, click=True, after=0.2)])

    def make_current(self, row):
        x, y = row["cell"][:2]
        return [{"action": "click", "screen": ctms_rows.point(row), "after": 0.2},
                {"action": "waitfor", "screen": [x + ctms_rows.OFFSETS["to_reg"] + 30, y + 2], "color": CURRENT_ROW, "timeout": 5}]

    def showing(self, refs):
        """Those of these lines the well shows now, top down."""
        return [r for r in self.well() if r.get("cust_ref") in refs]

    def select_lines(self, refs):
        """His way: all of a vehicle's lines selected before Create New Trip. Returns (the row for the menu, the refs
        selected). Lines a page apart can't all be clicked: the trip then picks them up by Apply to Trip."""
        first = self.on_screen(refs[0])
        got = self.showing(refs)
        if len(refs) == 1 or len(got) == len(refs):
            pass
        else:
            self.page_down(self.well())
            below = self.showing(refs)
            if len(below) > len(got):
                got = below
            else:
                first = self.on_screen(refs[0])
                got = self.showing(refs)
        if len(got) < 2:
            return first, [refs[0]]
        rows = self.well()
        at = [i for i, r in enumerate(rows) if r.get("cust_ref") in refs]
        steps = self.make_current(got[0])
        if at[-1] - at[0] == len(at) - 1:
            steps.append({"action": "click", "screen": ctms_rows.point(got[-1]), "hold": ["shift"], "after": 0.3})
        else:
            steps += [{"action": "click", "screen": ctms_rows.point(r), "hold": ["ctrl"], "after": 0.2} for r in got[1:]]
        self.run(steps)
        return got[-1], [r["cust_ref"] for r in got]

    def back_out(self):
        """Any box of the trip still up closed without booking, each looked for first: a click that finds its box gone lands
        on Planning behind it (the Confirm's No shuts the payment box too). A menu left open goes with the first click;
        on a box that wants an answer that click does nothing."""
        self.run([{"action": "anchor"}, _click(MENU_BAR, after=0.3), ANCHOR])
        q = ctms_rows.question(self.look(asking=True))
        if q and "confirm create trip" in q[0].lower() and placed(q[1].get("no") or {}):
            self.run([{"action": "click", "screen": _at(q[1]["no"]), "after": 0.8}])
            self.look(asking=True)
        cancel = ctms_lines.button(self.els, PAYMENT_FRAME, "Cancel")
        if cancel is not None:
            self.run([{"action": "click", "screen": _at(cancel), "after": 0.8}])
            self.look(asking=True)
        leave = ctms_lines.button(self.els, CARRIER_FRAME, "Exit")
        if leave is not None:
            self.run([{"action": "click", "screen": _at(leave), "after": 0.8}])

    def tidy(self):
        """As he left it: the Deliver column back, the well's To back, no carrier window left - one CTMS put behind
        Planning when a trip was confirmed goes last (his 16/11). A trip not saved keeps the well as it is: a new To
        re-queries it."""
        self.run([ANCHOR])
        self.look()
        self.carrier_window_away()
        self.restore_filters()
        if self.to_was and not self.unsaved():
            self.move_to(self.to_was)
            self.look()
        days = self.well_days(self.well())             # the carrier screen can put the sort back itself (seen 02/11)
        if self.flipped and (len(days) < 2 or days[0] >= days[-1]):
            self.press_deliver()
        self.flipped = False
        if not self.dry and any(t.get("manifest") for t in self.trips):
            self.carrier_window_behind()

    def unsaved(self):
        """Whether Planning's Save is lit."""
        save = next((e for e in ctms_rows._frame(self.els) or [] if e.get("r") == "push button" and e.get("nm") == "Save"), None)
        return save is not None and "disabled" not in (save.get("st") or [])

    # -- what goes on the order first: each line's card, once
    def open_card(self, ref):
        """A line's own card, opened from the well and proved by its Customer Ref before anything goes in - the well can
        move under a stored place."""
        row = self.on_screen(ref)
        self.run([{"action": "click", "screen": ctms_rows.point(row), "double": True, "react": True,
                   "box": [20, 121, 1250, 171], "timeout": 20},
                  ANCHOR, _find(self.t, "od-vehtype", (940, 250, 1100, 380), 5)])
        got = card_ref(self.look(card=True))
        if got.upper() != ref.upper():
            self.run([_click(ORDER_CLOSE, react=True, timeout=15), ANCHOR])
            raise Stop(f"The well opened {got or 'no order'} for {ref}: closed it again, unchanged. Nothing was booked.")
        return row

    def card_tab(self, name):
        """One of the card's tabs, clicked where the Access Bridge places it, and read."""
        t = ctms_lines.tab(self.els, name)
        if t is None:
            raise Stop(f"The order's {name} tab couldn't be found on its card. Nothing was booked.")
        self.run([{"action": "click", "screen": ctms_lines.point(t), "react": True, "box": [20, 200, 1250, 700],
                   "quiet": 0.2, "timeout": 8}])
        return self.look(card=True)

    def type_into(self, box, text):
        """A box clicked where the Access Bridge places it, what it holds selected, the text typed over it."""
        self.run([{"action": "click", "screen": ctms_lines.point(box), "after": 0.15}, _key("home"), _key("shift+end"),
                  {"action": "type", "text": str(text), "after": 0.15}])

    def fix_item(self, ref, it, identifier, ordered):
        """One Order Items row put right in its own window (Edit/Delete): the Identifier through Ctrl+L's list, its top
        choice taken (his rule 03/11); Ordered typed. Read back, Save, Exit."""
        self.run([{"action": "click", "screen": ctms_lines.point(it["cell"]), "after": 0.3}])
        edit = ctms_lines.button(self.look(card=True), ctms_lines.CARD, "Edit/Delete")
        if edit is None:
            raise Stop(f"{ref}: Order Items' Edit/Delete couldn't be found. Nothing was booked.")
        self.run([{"action": "click", "screen": ctms_lines.point(edit), "react": True, "box": [20, 50, 850, 560],
                   "quiet": 0.2, "timeout": 10}])
        win = ctms_lines.item_window(self.look(card=True))
        if win is None or win["identifier"].upper() != it["identifier"].upper():
            raise Stop(f"{ref}: the item window that opened isn't {it['identifier']}'s. Nothing was changed.")
        if identifier:
            self.type_into(ctms_lines.field(self.els, ctms_lines.ITEM_WINDOW, "Identifier"), identifier)
            self.run([_key("ctrl+l", 0.3), {"action": "settle", "quiet": 0.3, "timeout": 8}])
            listed = ctms_lines.choices(self.look(asking=True, card=True))
            if not listed:
                cancel = ctms_lines.button(self.els, ctms_lines.LIST_WINDOW, "Cancel")
                if cancel is not None:
                    self.run([{"action": "click", "screen": ctms_lines.point(cancel), "after": 0.4}])
                raise Stop(f"{ref}: CTMS has no product item for {identifier} (Ctrl+L listed none). Nothing was saved.")
            ok = ctms_lines.button(self.els, ctms_lines.LIST_WINDOW, "OK")
            if ok is None:
                raise Stop(f"{ref}: Ctrl+L's list had no OK to press. Nothing was saved.")
            self.run([{"action": "click", "screen": ctms_lines.point(ok), "after": 0.4}])  # its top row is the one picked
            identifier = listed[0][0]
        if ordered is not None:
            self.type_into(ctms_lines.field(self.look(card=True), ctms_lines.ITEM_WINDOW, "Ordered"), f"{ordered:g}")
            self.run([_key("tab", 0.2)])
            # his rule (03/11, forgotten on 7116293 06/11): a new quantity means the weight is cleared, so the Save fills it
            # back in from the quantity - a split copies the old weight into every part otherwise. A Delivered 0 goes too,
            # and FIRST, each box left with Tab: Weight first was refused at the item Save - "You must enter To Deliver
            # before the Delivered quantity" - the order that works is Ordered, Delivered, Weight (09/11)
            for name in ("Delivered", "Weight"):
                box = ctms_lines.field(self.look(card=True), ctms_lines.ITEM_WINDOW, name)
                if box is not None and (name == "Weight" or str(box.get("v") or "").strip() in ("0", "0.0", ".0")):
                    self.run([{"action": "click", "screen": ctms_lines.point(box), "after": 0.15}, _key("home"),
                              _key("shift+end"), _key("delete", 0.2), _key("tab", 0.2)])
        win = ctms_lines.item_window(self.look(card=True))
        if (identifier and win["identifier"].upper() != identifier.upper()) or (
                ordered is not None and not ctms_lines.same(win["ordered"], ordered)):
            raise Stop(f"{ref}: the item didn't read back as typed (Identifier {win['identifier']}, Ordered "
                       f"{win['ordered']}). Nothing was saved.")
        save = ctms_lines.button(self.els, ctms_lines.ITEM_WINDOW, "Save")
        self.run([{"action": "click", "screen": ctms_lines.point(save), "after": 0.6},
                  {"action": "settle", "quiet": 0.4, "timeout": 10}])
        self.answer_schedule(self.look(asking=True, card=True))
        leave = ctms_lines.button(self.els, ctms_lines.ITEM_WINDOW, "Exit")
        if leave is not None:
            self.run([{"action": "click", "screen": ctms_lines.point(leave), "after": 0.5}])
        if ctms_lines.item_window(self.look(asking=True, card=True)) is not None:
            raise Stop(f"{ref}: the item window wouldn't close after its Save - look at it in CTMS.")
        self.unasked()

    def answer_schedule(self, els):
        """CTMS's "Change schedule to ...?" after a save is answered OK, as the to-do update does; anything else asked
        stops the booking (answered the safe way)."""
        q = ctms_rows.question(els)
        if q and "schedule" in q[0].lower() and "ok" in q[1]:
            self.run([{"action": "click", "screen": _at(q[1]["ok"]), "after": 0.6}])
            self.look(asking=True, card=True)
        self.unasked()

    def check_line(self, ref, want=None, reweigh=False):
        """His line checks on the card that is open (03/11): every item the Detail tab's product, the quantity the
        order's. What can't be settled stops before anything is typed. reweigh: the weight worked out again by CTMS even
        where the quantity is right already. Returns whether anything was changed."""
        rows = ctms_lines.detail(self.els)
        if rows is None:
            rows = ctms_lines.detail(self.card_tab("Detail"))
        its = ctms_lines.items(self.card_tab("Order Items"))
        try:
            todo = ctms_lines.plan(ref, rows, its, want)
        except ctms_lines.Doubt as e:
            raise Stop(f"{e} Nothing was booked.")
        if reweigh and want is not None and not todo["items"] and len(its) == 1:
            todo["items"] = [(0, None, want)]
            todo["said"].append(f"{ref}: weight worked out again for {want:g}")
        if self.dry:
            self.said += [w.replace(" put right", " would be put right") for w in todo["said"]]
            return False
        for i, identifier, ordered in todo["items"]:
            self.fix_item(ref, its[i], identifier, ordered)
            its = ctms_lines.items(self.look(card=True))
        if todo["qty"] is not None:
            box = (ctms_lines.detail(self.card_tab("Detail")) or [{}])[0].get("qty_box")
            if box is None:
                raise Stop(f"{ref}: the Detail tab's Qty couldn't be found. Nothing more was typed.")
            self.type_into(box, f"{todo['qty']:g}")
            self.run([_key("tab", 0.2)])
            got = ctms_lines.detail(self.look(card=True))
            if not got or not ctms_lines.same(got[0]["qty"], todo["qty"]):
                raise Stop(f"{ref}: the Detail tab's Qty didn't read back as {todo['qty']:g}. Not saved.")
        self.said += todo["said"]
        return bool(todo["items"] or todo["qty"] is not None)

    def set_type(self, ref, typ):
        """The delivery type up to his band on the card that is open (Add Detail), not saved yet. The Delivery Types list
        opens in the middle of CTMS's window, so it moves with the window's size (seen 10-11/11): its Find box, Find and
        OK are found by their names, and the top row its Find gives must read the code exactly - "Emergency" sits in the
        list beside "EMERGENCY". Anything else: the list cancelled and the booking stopped, the card not saved."""
        self.look(card=True)
        self.card_tab("Add Detail")
        self.run([_click(TYPE_LIST, after=0.3)])
        win = self.until(lambda els: ctms_rows._frame(els, TYPES_FRAME), 8, "The Delivery Types list", card=True)
        box, find = edit_box(win), button_in(win, "Find")
        if box is None or find is None:
            self.leave_types()
            raise Stop(f"{ref}: the Delivery Types list's Find couldn't be found by its name. The card was left unsaved "
                       "and nothing was booked.")
        self.type_into(box, typ + "%")
        self.run([{"action": "click", "screen": _at(find), "after": 0.4}, {"action": "settle", "quiet": 0.3, "timeout": 8}])
        rows = type_rows(self.look(card=True)) or []
        ok = ctms_lines.button(self.els, TYPES_FRAME, "OK")
        if not rows or rows[0] != typ or ok is None:
            self.leave_types()
            raise Stop(f"{ref}: the Delivery Types list gave {rows[0] if rows else 'no row'} for {typ}"
                       + ("" if ok is not None else ", and its OK couldn't be found")
                       + ". The card was left unsaved and nothing was booked.")
        self.run([{"action": "click", "screen": _at(ok), "after": 0.4}, ANCHOR])
        if ctms_rows._frame(self.look(card=True), TYPES_FRAME) is not None:
            raise Stop(f"{ref}: the Delivery Types list wouldn't close. The card was left unsaved and nothing was booked.")
        self.said.append(f"{ref} put up to {typ}")

    def leave_types(self):
        """The Delivery Types list shut by its Cancel with nothing picked - Escape when its Cancel can't be found."""
        cancel = ctms_lines.button(self.els, TYPES_FRAME, "Cancel")
        self.run([{"action": "click", "screen": _at(cancel), "after": 0.4}] if cancel is not None else [_key("escape", 0.4)])
        self.look(card=True)

    def add_services(self, ref, codes):
        """The services its times owe (his 11/12, the media sets) put on the card that is open, on its Services tab: New, the
        code, Tab, each read back as a Service Id starting with it (SUN goes on as SUN/BANK HOL). Not saved here - the
        card's own Save follows. Returns the codes added."""
        els = self.card_tab("Services")
        have = service_ids(els)
        todo = [c for c in codes if not any(h.startswith(c) for h in have)]
        for code in todo:
            new = ctms_lines.button(els, ctms_lines.CARD, "New")
            if new is None:
                raise Stop(f"{ref}: the Services tab's New couldn't be found. The card was left unsaved and nothing was booked.")
            self.run([{"action": "click", "screen": ctms_lines.point(new), "after": 0.8},
                      {"action": "type", "text": code, "after": 0.3}, _key("tab", 0.8)])
            els = self.look(card=True)
            cell = next((c for c in service_cells(els) if str(c.get("v")).strip().upper().startswith(code)), None)
            if cell is None:
                raise Stop(f"{ref}: {code} didn't take on the Services tab. The card was left unsaved and nothing was booked.")
            qty = blank_qty(els, cell)
            if qty is not None:
                self.type_into(qty, "1")
                self.run([_key("tab", 0.4)])
                els = self.look(card=True)
                cell = next((c for c in service_cells(els) if str(c.get("v")).strip().upper().startswith(code)), cell)
                if blank_qty(els, cell) is not None:
                    raise Stop(f"{ref}: {code}'s Qty wouldn't take 1. The card was left unsaved and nothing was booked.")
        if todo:
            self.said.append(f"{ref}: {', '.join(todo)} put on")
        return todo

    def prepare_line(self, ref, want=None, reweigh=False):
        """One line made ready to book on its own card, opened once: the checks (Order Items' product, the quantity), the
        delivery type when the date makes it more urgent, one Save, Close. Returns whether anything was changed."""
        row = self.open_card(ref)
        typ = wanted_type(row.get("del_type"), row.get("deliver"), self.now)
        try:
            changed = self.check_line(ref, want, reweigh) if reweigh else self.check_line(ref, want)
        except Stop:
            self.close_card(saved=False)
            raise
        if getattr(self, "services", None) and not self.dry:
            try:
                changed = bool(self.add_services(ref, self.services)) or changed
            except Stop:
                self.close_card(saved=False)
                raise
        if typ and not self.dry:
            try:
                self.set_type(ref, typ)
            except Stop:
                self.close_card(saved=False)
                raise
            changed = True
        elif typ:
            self.said.append(f"{ref} would be put up to {typ}")
        if changed:
            self.run([_click(ORDER_SAVE, react=True, quiet=1, timeout=15), ANCHOR])
            self.answer_schedule(self.look(asking=True, card=True))
        self.close_card(saved=changed)
        return changed

    def close_card(self, saved):
        """The card's Close. A "discard your changes?" means what was typed didn't save: Yes, it goes - and if the card
        was meant to be saved, the booking stops there."""
        self.run([_click(ORDER_CLOSE, react=True, timeout=15), ANCHOR])
        self.look(asking=True)
        asked = ctms_rows.question(self.els)
        if asked and "discard" in asked[0].lower():
            yes = asked[1].get("yes") or asked[1].get("ok")
            if yes is not None:
                self.run([{"action": "click", "screen": _at(yes), "after": 0.6}, ANCHOR])
                self.look(asking=True)
            if saved:
                raise Stop("The order's changes didn't save, so they were thrown away and nothing was booked: look at it "
                           "in CTMS.")
        self.unasked()

    # -- why the well hasn't got it: Order Summary asked, the filters cleared when they're what hides it
    def search_card(self, card=False):
        """Order Search's card up after to_orders: known by its labels where Edge drew it, or through the Access Bridge
        wherever the app opens it (10/11). The read taken with it up, for where its boxes are."""
        try:
            self.run(ctms_orders.card(self.t))
        except RuntimeError:
            if not ctms_orders.card_up(self.look(card=card)):
                raise
            return self.els
        return self.look(card=card)

    def summary_lines(self, orders):
        """Every line of these orders as Order Summary lists them (searches and reads only), then back to Planning."""
        self.run([{"action": "anchor"}, _click(MENU_BAR, after=0.4)] + ctms_orders.to_orders(self.t))
        card = self.search_card(card=True)            # Order Summary's dates left as they are (his 24/11)
        got = []
        for o in orders:
            try:
                self.run(ctms_orders.search_at(card, ctms_orders.search_ref(o)))
            except RuntimeError:
                pass                           # nothing found leaves the list empty
            got += [r for r in ctms_orders.lines({"elements": self.look(card=True)}) or [] if ctms_orders.belongs(r["ref"], o)]
        self.run(ctms_orders.card_close_at(card) + ctms_orders.close_summary(self.t) + [ANCHOR])
        self.look()
        return got

    def why_missing(self, orders, date):
        """What Order Summary says about orders the well hasn't shown for that day: "hidden" when they ARE there,
        unscheduled, on that day - the well's filters must be keeping them out - else the words he is told."""
        rows = self.summary_lines(orders)
        named = " / ".join(orders)
        mine = [r for r in rows if ctms_orders.day(r.get("deliver_by")) == date]
        if any(r["status"] == ctms_orders.OPEN for r in mine):
            return "hidden"
        if mine:
            return f"{named} is booked in already on {date} (CTMS: {', '.join(sorted({r['status'] for r in mine}))})."
        other = sorted({f"{r['ref']} on {ctms_orders.day(r.get('deliver_by'))}" for r in rows if r["status"] == ctms_orders.OPEN})
        if other:
            return f"CTMS has {', '.join(other)}, not {date}: run its update first or check the date."
        return f"{named} isn't in CTMS for {date} at all: its upload may not have gone in yet."

    def filter_window(self, window):
        """Order Filters (Planning's button) or Advanced Order Filters (the panel's button) up: their boxes read."""
        if ctms_filters.boxes(self.els, window) is not None:
            return self.els
        if window == ctms_filters.PANEL:
            btn = next((e for e in ctms_rows._frame(self.els) or [] if e.get("r") == "push button"
                        and e.get("nm") == "Order Filters" and placed(e)), None)
        else:
            btn = ctms_lines.button(self.els, ctms_filters.PANEL, "Advanced Filters")
        if btn is None:
            raise Stop(f"Planning's {window} couldn't be found to look at.")
        self.run([{"action": "click", "screen": _at(btn), "after": 0.8}, {"action": "settle", "quiet": 0.3, "timeout": 8}])
        if ctms_filters.boxes(self.look(), window) is None:
            raise Stop(f"{window} didn't open.")
        return self.els

    def set_box(self, window, name, want):
        """One filter box to want - a tick clicked, words typed, a drop-down moved by its keys - and read back."""
        box = (ctms_filters.boxes(self.els, window) or {}).get(name)
        if box is None:
            return False
        have = ctms_filters.value(box)
        if have == want:
            return True
        if box.get("r") == "check box":
            self.run([{"action": "click", "screen": _at(box), "after": 0.3}])
        elif box.get("r") == "text":
            self.type_into(box, want or "")
            self.run([_key("tab", 0.2)])
        else:
            rows = None
            for _ in range(2):                         # a click without the focus may only give it the focus
                self.run([{"action": "click", "screen": [box["at"][0] + box["at"][2] - 10, box["at"][1] + box["at"][3] // 2],
                           "after": 0.5}])
                box = (ctms_filters.boxes(self.look(), window) or {}).get(name) or box
                rows = ctms_filters.list_rows(self.els, box) or ctms_filters.frame_rows(self.els, window, box)
                if rows:
                    break
            keys = ctms_filters.moves(rows or [], want or "")
            if keys is None and rows and want and self.pick_by_letter(window, name, want):
                keys = []                      # its first letter and Down got there: Enter is all that's left
            if keys is None:
                if rows:
                    self.run([_key("escape", 0.3)])
                return False
            self.run([_key(k, 0.04) for k in keys] + [_key("enter", 0.3), {"action": "settle", "quiet": 0.4, "timeout": 10}])
        got = (ctms_filters.boxes(self.look(), window) or {}).get(name)
        return got is not None and ctms_filters.value(got) == want

    def pick_by_letter(self, window, name, want, tries=PICK_DOWNS):
        """An open list brought to want when want isn't among the rows it shows - a long list opens on its last row (26/11:
        Strategy 1 sat above the rows Business Type's list showed, and Book stopped) - the routes' way, which reached it
        live: its first letter typed, then Down a row at a time until the picked row reads want. True when it does; the
        list is left open for the caller's Enter or Escape."""
        self.run([{"action": "type", "text": want[0], "after": 0.5}])
        for _ in range(tries):
            box = (ctms_filters.boxes(self.look(), window) or {}).get(name)
            rows = (ctms_filters.list_rows(self.els, box) or ctms_filters.frame_rows(self.els, window, box)) if box else None
            if next((n for n, on in rows or [] if on), None) == want:
                return True
            self.run([_key("down", 0.3)])
        return False

    def apply_filters(self, window):
        """The window's own button that puts its filters on the well: Advanced's Search, the panel's Refresh. Advanced's
        Search closes its window when it runs (seen 16/11): still up, the click only gave CTMS's Java the focus - pressed
        again, and a Search that never runs stops the booking rather than looking through the wrong filters."""
        name = "Search" if window == ctms_filters.ADVANCED else "Refresh"
        for _ in range(3 if window == ctms_filters.ADVANCED else 1):
            btn = ctms_lines.button(self.els, window, name)
            if btn is None:
                return
            self.run([{"action": "click", "screen": _at(btn), "after": 0.6}, {"action": "settle", "quiet": 0.6, "timeout": 20}])
            self.look()
            if window != ctms_filters.ADVANCED or ctms_filters.boxes(self.els, window) is None:
                return
        raise Stop("Advanced Order Filters' Search wouldn't run, so the well isn't on the order's filters. Nothing was booked.")

    def close_filters(self):
        """Advanced's Close, then the panel by its own X (where it sits: it doesn't open in one place)."""
        btn = ctms_lines.button(self.els, ctms_filters.ADVANCED, "Close")
        if btn is not None:
            self.run([{"action": "click", "screen": _at(btn), "after": 0.5}])
            self.look()
        head, _ = ctms_filters._frame(self.els, ctms_filters.PANEL)
        if head is not None and placed(head):
            x, y, w, _h = head["at"]
            self.run([{"action": "click", "screen": [x + w - 13, y + 11], "after": 0.5}])
            self.look()

    def clear_filters(self):
        """The filters he has on, kept, then cleared the way a clean well has them, and the well re-queried. True when
        any were on (and are off now); False when none were - a filter isn't what hides the order."""
        self.filter_window(ctms_filters.PANEL)
        self.filter_window(ctms_filters.ADVANCED)
        was = {w: ctms_filters.set_ones(ctms_filters.values(self.els, w)) for w in (ctms_filters.ADVANCED, ctms_filters.PANEL)}
        # Business Type and To Plan Reg have no blank row to go to (16/11): left as they are, and said
        self.kept_filters = {n: v for vs in was.values() for n, v in vs.items() if n in ctms_filters.NO_BLANK}
        was = {w: {n: v for n, v in vs.items() if n not in ctms_filters.NO_BLANK} for w, vs in was.items()}
        was = {w: v for w, v in was.items() if v}
        if not was:
            self.close_filters()
            return False
        if self.dry:
            self.said.append("the well's filters would be cleared and put back: " + "; ".join(
                ctms_filters.said(v) for v in was.values()))
            self.close_filters()
            return False
        self.filters_was = was
        stuck = []
        for w in (ctms_filters.ADVANCED, ctms_filters.PANEL):
            for name in was.get(w, {}):
                if w == ctms_filters.PANEL and ctms_filters.boxes(self.els, w) is None:
                    self.filter_window(w)
                if not self.set_box(w, name, ctms_filters.CLEAN.get(name, False if isinstance(was[w][name], bool) else "")):
                    stuck.append(name)
            if w in was:
                self.apply_filters(w)
                if w == ctms_filters.ADVANCED and ctms_filters.boxes(self.els, ctms_filters.PANEL) is None:
                    self.filter_window(ctms_filters.PANEL)
        self.close_filters()
        self.said.append("the well's filters cleared to find it: " + "; ".join(ctms_filters.said(v) for v in was.values())
                         + (f" (left on {ctms_filters.said(self.kept_filters)}: those can't be emptied)" if self.kept_filters else ""))
        if ctms_filters.REGION in stuck:
            # its nameless blank row didn't take (three Books stopped on it 24/11, each with the real cause elsewhere - a
            # night job's date, a Business Type left on by an earlier booking): left on and said, like Business Type, so
            # a still-hidden order is told plainly further on
            stuck.remove(ctms_filters.REGION)
            self.kept_filters[ctms_filters.REGION] = was.get(ctms_filters.PANEL, {}).get(ctms_filters.REGION)
        if stuck:
            raise Stop(f"The well's filters wouldn't all clear ({', '.join(stuck)}). Nothing was booked.")
        return True

    def set_filters(self, region=None, strategy=None):
        """His way to an order (02/11, again 09/11: "you know what region it belongs to ... you go to order filters, you put
        on a region, and you go to a strategy if you know what strategy it is. Instead of just like blindly going into the
        order while hoping it's going to be there"): To Plan Reg on the delivery end's region, Business Type on the
        order's strategy when it's known - each only when it isn't on it already - applied, closed. Left as set: the next
        booking sets its own."""
        reg = ctms_filters.plan_reg(region)
        if not reg and not strategy:
            return
        self.look()
        self.filter_window(ctms_filters.PANEL)
        changed, stuck = [], []
        if reg and ctms_filters.values(self.els, ctms_filters.PANEL).get(ctms_filters.REGION) != reg:
            if self.set_box(ctms_filters.PANEL, ctms_filters.REGION, reg):
                changed.append(ctms_filters.PANEL)
            else:
                stuck.append(f"{ctms_filters.REGION} {reg}")
        if strategy:
            self.filter_window(ctms_filters.ADVANCED)
            if ctms_filters.values(self.els, ctms_filters.ADVANCED).get(ctms_filters.STRATEGY) != strategy:
                if self.set_box(ctms_filters.ADVANCED, ctms_filters.STRATEGY, strategy):
                    changed.append(ctms_filters.ADVANCED)
                else:
                    stuck.append(f"{ctms_filters.STRATEGY} {strategy}")
        if ctms_filters.ADVANCED in changed:
            self.apply_filters(ctms_filters.ADVANCED)
        if ctms_filters.PANEL in changed:  # a new region: the panel's Refresh (Advanced's Search re-queries the well itself)
            if ctms_filters.boxes(self.els, ctms_filters.PANEL) is None:
                self.filter_window(ctms_filters.PANEL)
            self.apply_filters(ctms_filters.PANEL)
        self.close_filters()
        if stuck:
            raise Stop(f"The well's filters wouldn't go to {', '.join(stuck)}. Nothing was booked.")
        self.said.append(f"the well on {' / '.join(x for x in (reg, strategy) if x)}"
                         + ("" if changed else " already"))

    def restore_filters(self):
        """His filters put back as he had them, each read back. What won't go back is said, for him to put back."""
        if not self.filters_was:
            return
        was, self.filters_was, missed = self.filters_was, {}, []
        try:
            self.look()
            self.filter_window(ctms_filters.PANEL)
            for w in (ctms_filters.ADVANCED, ctms_filters.PANEL):
                if w not in was:
                    continue
                self.filter_window(w)
                for name, v in was[w].items():
                    if not self.set_box(w, name, v):
                        missed.append(f"{name} {v!r}")
                self.apply_filters(w)
            self.close_filters()
        except (Stop, RuntimeError) as e:
            missed.append(f"(stopped: {e})")
        if missed:
            self.said.append("PUT BACK BY HAND on the well's filters: " + ", ".join(missed))
        else:
            self.said.append("the well's filters put back as they were")

    def split_parts(self, orders, date, ref, parts):
        """The parts a split made, as the refreshed well shows the order's lines on that day. CTMS numbers them on from
        the order's last part, not from _S1 (S1 in two made S4 and S5; 7116293 ran to S135-S184), so they are read,
        never worked out - Book "lost" them on 09/11 and 13/11 looking for _S1.._Sn."""
        got = [r["cust_ref"] for r in self.lines(orders, date) if r["cust_ref"] != ref]
        if len(got) != parts:
            raise Stop(f"{ref} was split, but the order well shows {len(got)} of its lines on {date} "
                       f"({', '.join(got) or 'none'}), not {parts}: look at Order Summary before anything else. "
                       "Nothing was booked.")
        return got

    def split(self, ref, parts, orders=None, date=""):
        """One line into equal parts, through Order Summary: its menu's Split Orders, the number, Process, OK, Exit, and
        back to Planning with the well refreshed - then the parts as CTMS made them (split_parts). CTMS halves the
        weight itself."""
        self.run([{"action": "anchor"}, _click(MENU_BAR, after=0.4)] + ctms_orders.to_orders(self.t))
        card = self.search_card()                     # Order Summary's dates left as they are (his 24/11)
        try:
            self.run(ctms_orders.search_at(card, ref))
        except RuntimeError:
            pass                               # the same line listed already: nothing changes on the screen
        self.look()
        one = [r for r in ctms_orders.lines({"elements": self.els}) or [] if r["ref"] == ref]
        if len(one) != 1 or one[0]["status"] != ctms_orders.OPEN:
            raise Stop(f"Order Summary doesn't show {ref} as one unscheduled line - nothing was split.")
        self.run(ctms_orders.card_close_at(card) + [       # the card closed
                  _click((155, 238), after=0.3), _click((155, 238), right=True, after=0.3),
                  _find(self.t, "os-split", SUMMARY_MENU, 3, click=True, after=0.2)])
        self.split_into(ref, parts)
        self.look()
        if any(f.startswith("Order details for") for f in frames(self.els)):       # Exit opens a part's card: nothing done on it
            self.run([_click(ORDER_CLOSE, react=True, timeout=15), ANCHOR])
        self.run(ctms_orders.close_summary(self.t) + [ANCHOR])
        self.look()
        self.refresh_well()
        self.said.append(f"{ref} split into {parts}")
        if orders and date:
            got = self.split_parts(orders, date, ref, parts)
            self.said[-1] += f": {', '.join(got)}"
            return got
        return [f"{ref}_S{i}" for i in range(1, parts + 1)]

    def split_into(self, ref, parts):
        """The Split window, opened off Order Summary's menu: the number typed, Process, CTMS's answer OK'd, Exit. It
        sits in the middle of CTMS's window, so it moves with the window's size (11/11): its box and buttons are found
        by their names. One that hasn't them stops with nothing split, saying what it has."""
        win = self.until(lambda els: window_with(els, SPLIT_WORD), 8, "The Split window")
        got = split_window(self.els)
        if got is None:
            has = [re.sub(r"\s+ALT\s+\w$", "", str(e.get("nm") or "")).strip() for e in win if e.get("r") == "push button"]
            raise Stop(f"The Split window's number box, Process or Exit couldn't be found by name (its buttons: "
                       f"{', '.join(h for h in has if h) or 'none'}) - nothing was split, and it's left open.")
        self.type_into(got["box"], parts)
        self.run([{"action": "click", "screen": _at(got["process"]), "after": 0.2}])
        q = self.asked(seconds=20)
        if q is None:
            raise Stop(f"Split gave no answer for {ref}: look at it in CTMS.")
        self.run([self.ok_step(q, after=0.8), {"action": "click", "screen": _at(got["exit"]), "after": 1.5}, ANCHOR])

    # -- the trip
    def pick_from(self, which, name, what, letter="", up=False):
        """One row of the carrier screen's drop-downs, by its words: opened, jumped by its first letter when it takes one
        (never a whole word: each letter jumps again), read, clicked. The trailer list opens at its end, so looks further
        up by its own scroll arrow; the carrier list, jumped, further down. which: 0 the trailer's drop-down, 1 the
        Alternative Carrier's - where the Access Bridge places them (11/11). Its read is the screen's, for whoever needs
        it next."""
        boxes = drop_downs(self.els)
        if len(boxes) < 2:
            raise Stop(f"The carrier screen's {what} drop-down couldn't be found - nothing was booked.")
        self.run([{"action": "click", "screen": _at(boxes[which][0]), "after": 0.5}]
                 + ([{"action": "type", "text": letter, "after": 0.4}] if letter else []))
        for _ in range(LIST_PAGES):
            row = list_row(self.look(), name)
            if row:
                self.run([{"action": "click", "screen": [row["at"][0] + 40, row["at"][1] + row["at"][3] // 2], "after": 0.7}])
                return
            if up:
                shown = drop_downs(self.els)
                opened = shown[which][1] if len(shown) > which else None
                if opened is None:
                    break
                x, y, w, _ = opened["at"]
                self.run([{"action": "click", "screen": [x + w - 10, y + 9], "after": 0.1}] * 6)   # its up arrow
            else:
                self.run([_key("down", 0.03)] * 7)
        self.run([_key("escape", 0.4)])
        raise Stop(f"{name} isn't on CTMS's {what} list for this order - nothing was booked.")

    def carrier(self, name, trailer):
        """The carrier screen: the trailer, then his carrier's row (picking a trailer moves off it) - or the Alternative
        Carrier list when his carrier isn't one of the lane's rows. Select Carrier."""
        self.run([ANCHOR])
        if trailer:
            self.pick_from(0, trailer, "trailer", up=True)
        else:
            self.look()
        cell = carrier_cell(self.els, name)
        if cell is not None:
            self.run([{"action": "click", "screen": _at(cell), "after": 0.3}])
        else:
            self.pick_from(1, name, "carrier", letter=name[:1])
        pick = carrier_up(self.els)
        if pick is None:
            raise Stop("The carrier screen's Select Carrier couldn't be found by its name, so nothing was booked.")
        self.run([{"action": "click", "screen": _at(pick), "after": 0.1}])
        self.until(lambda els: ctms_lines.button(els, PAYMENT_FRAME, "Create Trip"), 8, "The payment box")
        self.veh_kept = trailer

    def create(self, row, carrier, trailer, haulage, keep=False):
        """Create New Trip for this row, up to the manifest. Returns {"manifest", "carrier", "revenue", "cost"} - on a
        dry run the box's figures, the last box answered No."""
        before = manifests(self.els if self.has_tree else self.look(tree=True))
        self.row_menu(row, "wm-create-trip", keep=keep)
        self.until(carrier_up, 10, "The carrier screen")
        self.carrier(carrier, trailer)
        self.stage("the carrier")
        steps = []
        if haulage is not None:          # the cursor sits in Haulage Amount, its 0.00 selected
            steps = [{"action": "type", "text": f"{float(haulage):g}", "after": 0.1}, _key("tab", 0.3)]
        make = ctms_lines.button(self.els, PAYMENT_FRAME, "Create Trip")      # the payment box as carrier() read it
        if make is None:
            raise Stop("The payment box's Create Trip couldn't be found by its name, so nothing was booked.")
        self.run(steps + [{"action": "click", "screen": _at(make), "after": 0.1}])
        asked = self.asked("Confirm Create Trip")
        box = confirm_box(self.els)
        for _ in range(CONFIRM_READS):   # its words can come a moment after its window (16/11: Book stopped on one so read)
            if box is not None:
                break
            time.sleep(CONFIRM_PAUSE)
            asked = self.asked("Confirm Create Trip", seconds=2) or asked
            box = confirm_box(self.els)
        if box is None:
            raise Stop("CTMS's Confirm Create Trip box could not be read, so nothing was booked. On the screen: "
                       + " | ".join(frames(self.els))[:240])
        if box["carrier"].upper() != carrier.upper():
            raise Stop(f"CTMS's box says the carrier is {box['carrier']}, not {carrier} - nothing was booked.")
        if float(box["cost"]) <= 0 and carrier.upper() != NOC:
            raise Stop(f"CTMS has a cost of {box['cost']} for {carrier}: no matrix price, so nothing was booked. "
                       "Press Book again with the price.")
        if haulage is not None and float(box["cost"]) + 0.005 < float(haulage):
            raise Stop(f"CTMS's box says the cost is {box['cost']}, under the {float(haulage):g} typed - nothing was booked.")
        self.stage("the price")
        if self.dry:
            self.back_out()
            return box
        if self.stopped():               # Stop pressed: the last moment this trip can still not be made
            where = f"at trip {len(self.trips) + 1}'s Confirm Create Trip box"
            try:
                self.back_out()
            except Exception as e:       # still the Stop, whatever came of backing out: the box is never answered Yes
                raise StopPressed(f"{where} - backing out of it stopped there ({e}), so look at CTMS") from e
            raise StopPressed(f"{where}, answered No")
        yes = asked[1].get("yes")
        if yes is None or not placed(yes):
            self.back_out()
            raise Stop("CTMS's Confirm Create Trip box had no Yes to press, so nothing was booked.")
        self.run([{"action": "click", "screen": _at(yes), "react": True, "timeout": 20, "quiet": 0.4},
                  _click(PLANNING_SAVE, after=0.8)])
        for _ in range(4):
            man = new_manifest(self.look(tree=True), before)
            if man:
                return dict(box, manifest=man)
        raise Stop("The trip was confirmed and saved, but no new manifest showed on the tree - look at Planning. "
                   "Pressing Book again would not make another: the line has gone from the well.")

    def stops_tab(self):
        """Planning's Stops tab up: its Orders button opens Planned Orders, and no other tab has it (16/11: Finance left
        showing, so Accept found no Planned Orders and the trip stayed PLANNED). A first click may only give Java the focus."""
        for _ in range(2):
            tab = next((e for e in ctms_rows._frame(self.els) or [] if e.get("r") == "page tab" and e.get("nm") == "Stops"),
                       None)
            if tab is None or not placed(tab) or "selected" in (tab.get("st") or []):
                return
            self.run([{"action": "click", "screen": _at(tab), "after": 0.5}])
            self.look(tree=True)

    def planned(self):
        """The lines Planned Orders shows on the manifest just made."""
        self.stops_tab()
        self.run([_click(ORDERS_BUTTON, after=0.9)])
        self.look()
        there = planned_refs(self.els)
        panel = next((e for e in self.els if e.get("r") == "internal frame" and str(e.get("nm") or "").startswith("Planned Orders")
                      and placed(e)), None)
        if panel is None:
            raise Stop("Planned Orders didn't open on the manifest, so it's still PLANNED: look at it before anything else.")
        x, y, w, _ = panel["at"]
        self.run([{"action": "click", "screen": [x + w - PLANNED_X, y + PLANNED_Y], "after": 0.4}])
        self.look(tree=True)                       # what Accepted works from next
        if any(f.startswith(("Planned Orders", "Order details for")) for f in frames(self.els)):
            raise Stop("Planned Orders wouldn't close, so the manifest is still PLANNED: look at it before anything else.")
        return there

    def check_order(self, manifest, refs):
        """Planned Orders: the manifest's lines are the ones meant."""
        there = self.planned()
        for ref in refs:
            if ref not in there:
                raise Stop(f"{manifest} doesn't show {ref} in Planned Orders, so it's still PLANNED: look at it before anything else.")

    def accept(self, manifest):
        """Set Status > Accepted, its OK, Save, read back. The manifest has to be on the screen: it is the one just made."""
        self.set_status(manifest, "ACCEPTED")

    def set_status(self, manifest, status):
        """Set Status > Accepted or Planned on the manifest just made: its OK, Save, read back - never tried twice."""
        got = manifests(self.els if self.has_tree else self.look(tree=True)).get(manifest)
        was = (got or {}).get("status") or "PLANNED"
        box = tree_box(self.els)
        if not got or not placed(got) or (box and not box[1] <= got["at"][1] <= box[1] + box[3] - got["at"][3]):
            raise Stop(f"{manifest} is made, but isn't on the screen in the tree to "
                       f"{'accept' if status == 'ACCEPTED' else 'set ' + status}: it's still {was}.")
        pt = _at(got)
        self.run([{"action": "click", "screen": pt, "after": 0.5}, {"action": "click", "screen": pt, "right": True, "after": 0.3},
                  _find(self.t, "mt-set-status", TREE_MENU, 3, click=True, after=0.3),
                  _find(self.t, f"st-{status.lower()}", STATUS_MENU, 3, click=True, after=0.2)])
        q = self.asked(seconds=5)
        if q is None:
            raise Stop(f"{manifest}: Set Status asked nothing, so it's still {was}: look at it before anything else.")
        self.run([self.ok_step(q, react=True, timeout=10), _click(PLANNING_SAVE, after=0.8)])
        for _ in range(4):
            if (manifests(self.look(tree=True)).get(manifest) or {}).get("status") == status:
                return
        raise Stop(f"{manifest} did not read back as {status}: look at it in Planning.")

    def resend(self, trip, quote):
        """The manifest sent to the haulier again now its price has changed - his way (30/10): Planned, Save, then
        Accepted, Save. One that can't be stops the booking saying where it was left."""
        man = trip["manifest"]
        try:
            self.set_status(man, "PLANNED")
            self.set_status(man, "ACCEPTED")
        except StopPressed:
            raise
        except RuntimeError as e:                     # a Stop, or a step the work PC couldn't take
            try:
                now = (manifests(self.look(tree=True)).get(man) or {}).get("status")
            except Exception:
                now = None
            trip["status"] = now or trip.get("status")
            raise Stop(f"{man}'s lines now add up to the {quote:g} quote, but it couldn't be sent to the haulier again "
                       f"(it reads {now or 'as nothing'} now): {str(e).rstrip('.')}. By hand: Set Status Planned, Save, "
                       "then Accepted, Save.") from e

    # -- the price: a quote is the trip's TOTAL (his 09/11)
    def to_quote(self, trip, quote, accepted=False):
        """The trip's carrier lines made to add up to his quote: CTMS's own lines for the haulier's services stay, and the
        haulage line takes what's left. Done before Accepted, so the manifest goes out once and right; looked at again
        after when nothing was there to take off yet, in case CTMS only puts them on with Accepted. True when the haulage
        was changed. A trip whose lines can't be made to add up stops the booking there, said."""
        man = trip["manifest"]
        try:
            try:
                self.select_trip(man)
                rows = self.open_payments(man)
            except RuntimeError as e:                 # a Stop, or a step the work PC couldn't take
                if not accepted or isinstance(e, StopPressed):
                    raise
                # only a second look, its lines having come to the quote before Accepted: said, the booking goes on
                self.said.append(f"CHECK BY HAND: {man}'s lines couldn't be looked at again once it was ACCEPTED ({e}) - "
                                 f"they came to the {quote:g} quote before")
                return False
            unread = [line_kind(r) for r in rows if r["amount"] is None]
            if unread:
                raise Stop(f"the amount on its {', '.join(unread)} line couldn't be read.")
            total = round(sum(r["amount"] for r in rows), 2)
            trip["total"] = f"{total:.2f}"
            trip["charges"] = charges_of(rows)
            if abs(total - quote) < 0.005:
                return False
            line, others, new = price_plan(rows, quote)
            self.set_haulage(line, new, quote)
            trip.update(total=f"{quote:.2f}", extras=f"{others:.2f}", haulage=f"{new:.2f}",
                        charges=charges_of(rows, {id(line): new}))
            kinds = ", ".join(f"{line_kind(r)} {r['amount']:.2f}" for r in rows if r is not line)
            self.priced.append(f"{man}: the haulier's own lines ({kinds}) taken off the {quote:g} quote - haulage "
                               f"{new:.2f}, total {quote:.2f}")
            return True
        except StopPressed:
            raise
        except RuntimeError as e:
            raise Stop(f"{man} is made and {'ACCEPTED' if accepted else 'still PLANNED'}, but its price couldn't be "
                       f"made the {quote:g} quote: {str(e).rstrip('.')}. By hand: Finance > Payments, the haulage line "
                       f"set so the lines add up to {quote:g}" + (", then Planned and Accepted to send it again." if accepted
                                                                  else ", then accept it.")) from e
        finally:
            self.payments_away()

    def read_charges(self, trip):
        """His 27/11: "double check the costs at the end of you accepting something". An artic HIAB job went on as an
        artic flat with no HIAB on the order, CTMS charged the flat's matrix price, and the toolkit kept the Create Trip
        box's figure - a third of the real charge - for the DigiHaul row; the haulier asked why. So an accepted trip with
        no quote to make it up to has its own charge lines read back off its Payments and kept on it ("charges" and
        "total") for the home PC to check against the job. Never in the way: one that can't be read is said, and the
        booking goes on."""
        man = trip["manifest"]
        try:
            self.select_trip(man)
            rows = self.open_payments(man)
            trip["charges"] = charges_of(rows)
            if all(r["amount"] is not None for r in rows):
                trip["total"] = f"{round(sum(r['amount'] for r in rows), 2):.2f}"
        except StopPressed:
            raise
        except RuntimeError as e:                     # a Stop, or a step the work PC couldn't take
            self.said.append(f"CHECK THE COST BY HAND: {man}'s charges couldn't be read back once it was ACCEPTED "
                             f"({str(e).rstrip('.')}) - look at its Payments in CTMS")
        finally:
            self.payments_away()

    def select_trip(self, manifest):
        """The manifest selected in the tree - the Finance tab shows the selected trip's money. The trip just made comes
        selected; if it isn't, it is clicked, as Accepted's own first click does."""
        got = manifests(self.look(tree=True)).get(manifest)
        if got and got["selected"]:
            return
        box = tree_box(self.els)
        if not got or not placed(got) or (box and not box[1] <= got["at"][1] <= box[1] + box[3] - got["at"][3]):
            raise Stop("it isn't on the screen in the tree to select.")
        self.run([{"action": "click", "screen": _at(got), "after": 0.6}])
        if not (manifests(self.look(tree=True)).get(manifest) or {}).get("selected"):
            raise Stop("clicking it in the tree didn't select it.")

    def finance_page(self):
        """Planning's Finance tab up, and what's on it. The top one of that name: Planning has a second Finance tab lower
        down. A first click may only give Java the focus."""
        for _ in range(3):
            tabs = [e for e in ctms_rows._frame(self.els) or [] if e.get("r") == "page tab" and clean(e.get("nm")) == "Finance"
                    and placed(e)]
            if not tabs:
                raise Stop("Planning's Finance tab couldn't be found.")
            tab = min(tabs, key=lambda e: e["at"][1])
            if "selected" in (tab.get("st") or []):
                return under(self.els, tab)
            self.run([{"action": "click", "screen": _at(tab), "after": 0.8}])
            self.look()
        raise Stop("Planning's Finance tab wouldn't come up.")

    def open_payments(self, manifest):
        """The trip's carrier Payments open, proved to be this manifest's: its lines, as payment_rows reads them."""
        page = self.finance_page()
        pay = carrier_payments(page)
        if pay is None:
            raise Stop("the carrier's Payments couldn't be told on the Finance tab (buttons: "
                       + ", ".join(repr(clean(e.get("nm"))) for e in page if e.get("r") == "push button") + ").")
        self.run([{"action": "click", "screen": _at(pay), "after": 1.5}])
        win = self.until(lambda els: window_with(els, PAYMENTS_FRAME), 10, "The trip's Payments")
        name = str(win[0].get("nm") or "")
        if manifest not in name:
            raise Stop(f"the Payments that opened are \"{name}\", not {manifest}'s.")
        rows = payment_rows(win)
        if not rows:
            raise Stop("its Payments show no lines at all.")
        return rows

    def set_haulage(self, line, new, quote):
        """The haulage line's Edit: the Type proved to be the haulage, its amount box (the one holding the old figure) typed
        over, read back, OK - which saves it there and then - and the lines read back adding up to the quote."""
        win = window_with(self.els, PAYMENTS_FRAME)
        edit = pressable(win, "Edit")
        if edit is None:
            raise Stop("the Payments window's Edit couldn't be found.")
        self.run([{"action": "click", "screen": _at(line["el"]), "after": 0.6},
                  {"action": "click", "screen": _at(edit), "after": 1.5}])
        box = self.until(payment_box, 8, "The haulage line's own box")
        kind = next((e for e in box if e.get("r") == "combo box" and clean(e.get("nm")) == "Type"), None)
        if kind is None or not HAULAGE.match(str(kind.get("v") or "")):
            raise Stop(f"the box Edit opened is for \"{(kind or {}).get('v', '?')}\", not the haulage line.")
        was = line["amount"] or 0
        boxes = [e for e in box if e.get("r") == "text" and placed(e) and not {"read-only", "disabled"} & set(e.get("st") or [])
                 and amount(e.get("v")) is not None and abs(amount(e.get("v")) - was) < 0.005]
        if len(boxes) != 1:
            raise Stop(f"its amount box couldn't be told ({len(boxes)} boxes hold {was:.2f}).")
        self.run([{"action": "click", "screen": _at(boxes[0]), "after": 0.3}, _key("home"), _key("shift+end"),
                  {"action": "type", "text": f"{new:.2f}", "after": 0.2}, _key("tab", 0.5)])
        box = payment_box(self.look()) or []
        if not any(e.get("r") == "text" and abs((amount(e.get("v")) or -1) - new) < 0.005 and
                   not {"read-only", "disabled"} & set(e.get("st") or []) for e in box):
            raise Stop(f"the amount didn't read back as {new:.2f}, so it wasn't OK'd.")
        ok = pressable(box, "OK")
        if ok is None:
            raise Stop("the box's OK couldn't be found, so the new amount wasn't saved.")
        self.run([{"action": "click", "screen": _at(ok), "after": 1.5}])
        for _ in range(8):                            # anything CTMS asks now stops it, answered the way that changes nothing
            if payment_box(self.look()) is None:
                break
            time.sleep(0.5)
        else:
            raise Stop("the haulage line's box didn't close on its OK.")
        got = round(sum(r["amount"] or 0 for r in payment_rows(window_with(self.els, PAYMENTS_FRAME))), 2)
        if abs(got - quote) > 0.005:
            raise Stop(f"the lines read back adding up to {got:.2f}, not {quote:.2f}.")

    def payments_away(self):
        """The Payments window and any box of it closed, by their own Cancel and Close, and the Stops tab put back up -
        Planned Orders and the next trip want it. Never in the way of what stopped the booking."""
        try:
            self.look(asking=True)
            box = payment_box(self.els)
            if box:
                cancel = pressable(box, "Cancel")
                self.run([{"action": "click", "screen": _at(cancel), "after": 0.8} if cancel is not None else _key("escape", 0.8)])
                self.look(asking=True)
            close = pressable(window_with(self.els, PAYMENTS_FRAME), "Close")
            if close is not None:
                self.run([{"action": "click", "screen": _at(close), "after": 1.0}])
                self.look()
            self.stops_tab()
        except Exception as e:                      # said for him to look at; what stopped the booking stays what's said
            self.said.append(f"CLOSE BY HAND: the trip's Payments window ({str(e)[:80]})")

    def trip(self, refs, carrier, trailer, haulage):
        """One vehicle: its first line's new trip, the others applied to it, the check, Accepted. Once its Confirm box
        is answered Yes it is seen through to Accepted, Stop or not: the next trip is where a Stop comes in."""
        self.halt(f"before trip {len(self.trips) + 1}")
        self.carrier_window_away()         # the last vehicle's, if it's in front
        row, picked = self.select_lines(refs)
        when = {"collect": row.get("collect", ""), "deliver": row.get("deliver", "")}
        got = self.create(row, carrier, trailer, haulage, keep=len(picked) > 1)
        if self.dry:
            self.trips.append(dict(got, lines=list(refs), status="rehearsed", picked=len(picked), **when))
            return
        done = dict(got, lines=refs[:1], status="PLANNED", picked=len(picked), **when)
        self.trips.append(done)
        if len(refs) > 1:
            there = self.planned()
            strays = sorted(there - set(refs))
            if strays:
                raise Stop(f"{got['manifest']} has {', '.join(strays)} on it as well as what was meant, so it's still PLANNED: "
                           "look at it before anything else.")
            done["lines"] = [r for r in refs if r in there] or refs[:1]
            done["took"] = len(done["lines"])
            left = [r for r in refs if r not in done["lines"]]
            if left:
                self.refresh_well()        # the well isn't live: what the trip took has to go from it first
            for ref in left:
                try:
                    row = self.on_screen(ref)
                except StopPressed:
                    raise
                except Stop:
                    # gone from the well: the trip may have taken it after all - 11/12 (an order of two lines for one artic):
                    # both went on the new trip, Planned Orders' first look showed the first alone, and the hunt for the
                    # second in the well stopped a right trip PLANNED, so its DigiHaul row and site email never went.
                    # Only a line on neither the trip nor the well stops it.
                    if ref in self.planned():
                        done["lines"].append(ref)
                        done["took"] += 1
                        continue
                    raise
                self.row_menu(row, "wm-apply-trip")
                self.run([{"action": "settle", "quiet": 0.4, "timeout": 15}, _click(PLANNING_SAVE, after=0.8)])
                self.look()
                done["lines"].append(ref)
        self.stage("the trip")
        self.check_order(got["manifest"], refs)
        quote = float(haulage) if haulage not in (None, "") and float(haulage) > 0 else None
        took_off = quote is not None and self.to_quote(done, quote)
        if quote is not None:
            self.stage("the quote")
        self.accept(got["manifest"])
        done["status"] = "ACCEPTED"
        self.stage("accepted")
        if quote is not None and not took_off and self.to_quote(done, quote, accepted=True):
            self.resend(done, quote)       # CTMS put the haulier's lines on only with Accepted: it goes again, right
            self.priced[-1] += ", then sent to the haulier again (Planned, then Accepted)"
            self.stage("sent again")
        if "charges" not in done and str(carrier).upper() != NOC:
            self.read_charges(done)        # no quote read them: what CTMS charges, for the home PC to check (27/11)
            self.stage("the charges read")
        try:                               # the booking's carrier window goes too, if it's in front
            self.look()
            self.carrier_window_away()
        except (Stop, RuntimeError) as e:
            self.said.append(str(e))

    def book(self, orders, date, carrier, trailer, haulage, vehicles, qty=None, region=None, strategy=None, known=None,
             loads=None, services=None, most_kg=None, equal=False):
        """The whole booking. self.trips says what was made, however it ended. known: the copies and re-uploads of these
        orders the home PC's ledger knows of (made there, or cleared by him) - any other is never booked. loads: a load
        a vehicle ([{"qty", "trailer"}], his 10 + 20 of 27/11) for one line going on several - it is split, each part set
        to its load and booked on its own trailer, never halved and all on one. most_kg: the most one vehicle of this
        trailer carries, where he has given it: with no loads of its own, a line fills each vehicle to that before the next
        (his 15/12), and one that can't go on the vehicles picked stops here. equal: his say-so to share it out evenly."""
        plan = load_plan(loads, vehicles)
        self.services = [str(c).upper() for c in services or [] if str(c).upper() in SERVICE_CODES]
        self.of = max(1, int(vehicles or 1))
        self.start()
        self.set_filters(region, strategy)
        self.set_day(sched_for_day(date))
        self.stage("the date")
        lines = self.lines(orders, date)
        if not lines:
            # a night delivery pressed by the day it ENDS (his 24/11: 30/11 23:30 - 01/12 01:30, pressed for 01/12, went
            # looking on 01/12 and blamed the filters): it is on this day's schedule, its Deliver column on the evening
            # before - booked as that day, the one it starts on, as the rule book has it
            before = (datetime.strptime(date, "%d/%m/%Y") - timedelta(days=1)).strftime("%d/%m/%Y")
            lines = self.lines(orders, before)
            if lines:
                self.said.append(f"{' / '.join(orders)} delivers overnight from the evening of {before}: booked as "
                                 f"{before}, the day it starts")
                date = before
        if not lines:
            ahead = (datetime.strptime(date, "%d/%m/%Y") + timedelta(days=1)).strftime("%y%m%d")
            self.set_day(ahead)            # a night delivery sits on the next day's schedule, past the well's To
            lines = self.lines(orders, date)
        named = " / ".join(orders)
        if not lines:
            if self.to_was:                # a later date than the day asked for sits past that To
                self.move_to(self.to_was)
                self.look()
            other = sorted({f"{r['cust_ref']} on {ctms_orders.day(r.get('deliver'))}" for r in self.scan(orders, "")})
            if other:
                raise Stop(f"CTMS has {', '.join(other)}, not {date}: run its update first or check the date. "
                           "Nothing was booked.")
            why = self.why_missing(orders, date)          # Order Summary asked, not guessed (03/11)
            if why == "hidden" and self.clear_filters():
                self.set_day(sched_for_day(date))
                lines = self.lines(orders, date)
            if not lines:
                kept = getattr(self, "kept_filters", None) or {}
                raise Stop((f"{named} is in CTMS, unscheduled for {date}, but the order well won't show it with the well on "
                            f"{ctms_filters.said(kept)} - check the order's region and Business Type in CTMS (those two "
                            "can't be emptied)." if why == "hidden" and kept else
                            f"{named} is in CTMS, unscheduled for {date}, but the order well won't show it even with its "
                            "filters as a clean well has them - look at the well's layout." if why == "hidden" else why)
                           + " Nothing was booked.")
        want = sched_for_delivery(lines[0].get("deliver"))
        if want and want != sched_of(self.els):
            self.set_day(want)
        if vehicles > 1 and len(lines) > 1 and len(lines) != vehicles:
            raise Stop(f"{named} has {len(lines)} lines to share over {vehicles} vehicles: the button can't split that yet. "
                       "Nothing was booked.")
        if plan and len(lines) != 1:
            # which of several lines takes which load can't be told from the well: loads are for the one line Book splits
            raise Stop(f"{named} has {len(lines)} lines on {date}, and the loads ({loads_said(plan)}) are for one line "
                       "that Book splits itself: book each part on its own, or put the order back on one line. "
                       "Nothing was booked.")
        self.stage("the order")
        refs = [r["cust_ref"] for r in lines]
        # a copy or a re-upload nobody here made can add to the order: a sleeper order's copy (26/11) was a load over
        odd = [r for r in refs if ADDED.search(r) and r not in set(known or ())]
        if odd:
            raise Stop(f"{', '.join(odd)} is a copy (or a re-upload) the toolkit didn't make, so it may add to the order: "
                       f"check the order isn't over (ctms_routes.py order-audit {odd[0]}), then clear it (order_ledger.py "
                       "allow LINE \"why\") and press Book again. Nothing was booked.")
        # CTMS won't plan one trip that waits more than a day (Friday to Monday 12/11, Friday to a Sunday night 24/11): it
        # puts the drop on the collection evening, and its "Missed delivery window" is OK'd since 26/11 - so never that far
        for r in lines:
            gap = wait_days(r.get("collect"), r.get("deliver"))
            if gap is not None and gap > 1:
                raise Stop(f"{r['cust_ref']} collects {r.get('collect')} for a {r.get('deliver')} delivery: CTMS won't plan "
                           "one trip that waits more than a day - it puts the drop on the collection evening (12/11, "
                           "24/11). Move the collection nearer the delivery, then press Book again. Nothing was booked.")
        wants = line_wants(refs, orders, qty or {})
        share, how = plan, ""
        if len(lines) == 1 and not plan:
            total = whole(wants.get(refs[0])) or whole(lines[0].get("dus"))
            full = full_loads(total, lines[0].get("weight"), trailer, most_kg)
            kg = float(str(lines[0]["weight"]).replace(",", "")) if full else 0.0
            # 15/12: one trip was made for 150 t, then given up by hand. One vehicle a shade over its figure still goes
            if full and len(full) > vehicles and (vehicles > 1 or kg > float(most_kg) * 1.05):
                raise Stop(f"{refs[0]} is {total:,} at {kg:,.0f} kg, and a {trailer} "
                           f"carries {full[0][0]:g} of them ({float(most_kg):,.0f} kg): that needs {len(full)} vehicles "
                           f"({sizes_said(full)}), not {vehicles}. Nothing was booked.")
            if vehicles > 1 and full and len(full) == vehicles and not equal:
                share = full if len({q for q, _ in full}) > 1 else None      # all the same size: CTMS's own split is right
                how = f"each vehicle filled to its maximum: {sizes_said(full)}"
            elif vehicles > 1:
                share = even_loads(total, vehicles, trailer)
                how = f"shared out evenly: {sizes_said(share)}" if share else ""
        self.halt("before anything was changed on the order")
        if sum([self.prepare_line(ref, wants.get(ref)) for ref in refs]):
            self.stage("the lines put right")
        else:
            self.stage("the lines checked")
        if vehicles > 1 and len(lines) == 1:
            if self.dry:
                self.said.append(f"{refs[0]} would be split into {vehicles}"
                                 + (f", the parts set to {loads_said(plan)}" if plan else f", {how}" if how else "")
                                 + ": rehearsing one of them")
                self.trip(refs, carrier, plan[0][1] if plan else trailer, haulage)
                return self.trips
            self.halt(f"before {refs[0]} was split")
            refs = self.split(refs[0], vehicles, orders, date)
            self.stage("the split")
            if share:
                self.set_loads(refs, share, how=how)
                self.stage("the loads")
        if vehicles > 1:
            for i, ref in enumerate(refs):
                self.trip([ref], carrier, plan[i][1] if plan else trailer, haulage)
                self.look()
        else:
            self.trip(refs, carrier, trailer, haulage)
        return self.trips

    def set_loads(self, refs, plan, how=""):
        """Each part of a split set to its vehicle's load - CTMS's Split Orders only halves a line (his recipe, 02/11:
        "update the quantity and the weight on each individual order to make one say 20 and then the other one say 10").
        The quantity goes on the part's card as any put-right does (Order Items' Ordered, its Weight cleared for CTMS
        to fill from it, the Detail tab's Qty, Save). The parts going down are set first, so the order never shows more
        than it holds on the way. Part i takes load i, the trip after it the same load's trailer. how: loads Book worked out
        itself (full_loads, even_loads), in words - CTMS shared the line's WEIGHT out to the kilo whatever the quantities
        came to, so every part's weight is worked out again, the ones whose quantity is right already too."""
        if len(refs) != len(plan):
            raise Stop(f"The split made {len(refs)} parts ({', '.join(refs)}), not the {len(plan)} loads "
                       f"({loads_said(plan)}): look at Order Summary before anything else. Nothing was booked.")
        have = {r["cust_ref"]: whole(r.get("dus")) for r in self.well() or []}     # the refreshed well: what the split made

        def first(i):
            return (plan[i][0] - have[refs[i]] if have.get(refs[i]) else 0, plan[i][0])
        for i in sorted(range(len(refs)), key=first):
            if how:
                self.prepare_line(refs[i], float(plan[i][0]), True)
            else:
                self.prepare_line(refs[i], float(plan[i][0]))
        if how:
            self.said.append(how)
        else:
            self.said.append("the parts set to their loads: " + ", ".join(f"{ref} {q:g} for {t}"
                                                                         for ref, (q, t) in zip(refs, plan)))
