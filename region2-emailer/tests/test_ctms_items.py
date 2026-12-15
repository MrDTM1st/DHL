"""One item of the CTMS to-do on the work PC (02/11): a pretend order card, its boxes handed over the way the Access Bridge hands them,
the steps it is told to take moving it on. A note goes in only with the cursor in the right box and everything else unchanged; an
update reads what's there first; a stop backs out without saving. Made-up orders only.

    python tests/test_ctms_items.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "work_pc"))
import ctms_items as I  # noqa: E402

SI_AT = [152, 700, 1066, 66]
COST_AT = [156, 281, 117, 23]
UP_TO_AT = (216, 251, 67, 27)                  # Order Summary's "up to", as read live


class Templates(dict):
    def __missing__(self, name):
        return {"rgb": "", "w": 1, "h": 1}


class FakeOrder:
    """The screen: an order card over Order Summary. `lands_in` is where a click on Special Instructions really puts the cursor."""

    def __init__(self, ref="9100001-1-1", si="BPA ref", veh="", comment="", have=(), lands_in="si", save_works=True, ready="", deliver_by="",
                 status="UNSCHEDULED"):
        self.ref, self.si, self.veh, self.comment, self.have = ref, si, veh, comment, list(have)
        self.lands_in, self.save_works = lands_in, save_works
        self.ready, self.deliver_by = ready, deliver_by
        self.status = status            # Order Summary's Status for the line
        self.cost = "NRCC"
        self.open_card = False
        self.tab = "detail"
        self.cursor = "cost"
        self.asked = ""
        self.saved = 0
        self.steps = []
        self.typed = []
        self.asks_on_save = self.asks_on_close = ""
        self.takes = {"N": "NIGHT", "SAT": "SATURDAY", "SUN": "SUNDAY"}
        self.dirty = False
        self.opens_as = None
        self.missing = set()
        self.found = True
        self.discarded = 0
        self.once_saved = None          # (ready, deliver_by) Order Summary shows after the save
        # Order Summary itself (14/12): a card thrown away can leave its typing in the form, and Order Summary's Close
        # then asks Forms' "Do you want to save the changes you have made?" (Yes / No / Cancel)
        self.summary_keeps_typing = False
        self.summary_dirty = self.save_ask = False
        self.summary_open, self.summary_saved = True, 0
        # the deliver comment's own box (LOC Detail > Comments > Edit), as it was 15/12: it wraps, Home and Shift+End keep to
        # one wrapped line, and its Save puts it on the order there and then
        self.box, self.caret, self.picked = None, 0, None
        self.box_stuck = False          # a box that won't let go of what's in it

    BOX_WIDE = 98

    def box_lines(self):
        """Where each line of the box starts and ends as it shows: broken at its own line ends, and wrapped after a space or a stop."""
        out, at = [], 0
        for part in self.box.split("\n"):
            end = at + len(part)
            while end - at > self.BOX_WIDE:
                cut = max(self.box.rfind(c, at, at + self.BOX_WIDE) for c in " .") + 1
                cut = cut if cut > at else at + self.BOX_WIDE
                out.append((at, cut))
                at = cut
            out.append((at, end))
            at = end + 1
        return out

    def box_key(self, key):
        start, end = [(a, b) for a, b in self.box_lines() if a <= self.caret][-1]
        if key == "home":
            self.caret, self.picked = start, None
        elif key == "shift+end":
            self.picked = (self.caret, end) if end > self.caret else None
        elif key == "delete" and not self.box_stuck:
            a, b = self.picked or (self.caret, min(self.caret + 1, len(self.box)))
            self.box, self.caret, self.picked = self.box[:a] + self.box[b:], a, None

    def box_type(self, text):
        a, b = (self.picked if self.picked and not self.box_stuck else None) or (self.caret, self.caret)
        self.box, self.caret, self.picked = self.box[:a] + text + self.box[b:], a + len(text), None

    # -- what the Access Bridge hands over
    def read(self):
        els = []
        if self.open_card:
            els += [{"r": "internal frame", "nm": "Order details for 11000001", "lv": 0},
                    {"r": "text", "nm": "Customer Ref", "v": self.opens_as or self.ref, "lv": 3, "at": [594, 200, 150, 24]},
                    {"r": "text", "nm": "Detail tab page Cost Centre", "v": self.cost, "lv": 3, "at": COST_AT,
                     "st": ["focused"] if self.cursor == "cost" else None},
                    {"r": "text", "nm": "Special \nInstructions Multiline", "v": self.si, "lv": 3, "at": SI_AT,
                     "st": ["focused"] if self.cursor == "si" else None}]
            if self.tab == "loc":
                els += [{"r": "page tab", "nm": "Comments", "lv": 2, "st": ["selected"], "at": [139, 729, 91, 26]},
                        {"r": "text", "nm": "Comments tab page null", "v": "Please contact supplier", "lv": 3, "at": [66, 765, 416, 23]},
                        {"r": "text", "nm": "", "v": self.comment, "lv": 3, "at": [602, 765, 417, 23]},
                        {"r": "page tab", "nm": "Detail", "lv": 2, "at": [25, 274, 76, 23]}]
            if self.tab == "services":
                rows = self.have + [""] * (I.SERVICE_ROWS - len(self.have))
                els += [{"r": "push button", "nm": "Charge Revenue", "lv": 3}]
                els += [{"r": "text", "nm": "", "v": v, "lv": 3, "at": [100, 400, 50, 20]} for v in rows]
        if self.save_ask:               # Forms' own question, as it came 14/12
            els += [{"r": "internal frame", "nm": "Forms", "lv": 1},
                    {"r": "option pane", "nm": "", "lv": 2, "at": [731, 466, 443, 165]},
                    {"r": "label", "nm": "Do you want to save the changes you have made?", "lv": 3, "at": [836, 520, 330, 24]},
                    {"r": "push button", "nm": "Yes", "lv": 3, "at": [867, 590, 96, 31]},
                    {"r": "push button", "nm": "No", "lv": 3, "at": [967, 590, 94, 31]},
                    {"r": "push button", "nm": "Cancel", "lv": 3, "at": [1065, 590, 95, 31]}]
        if self.asked:                  # as CTMS hands it over (02/11): a window inside the one that asked
            els += [{"r": "internal frame", "nm": f"Orders {self.asked}", "lv": 1},
                    {"r": "option pane", "nm": self.asked, "lv": 2, "at": [771, 473, 357, 135]},
                    {"r": "push button", "nm": "OK ALT O", "lv": 3, "at": [938, 569, 91, 31]},
                    {"r": "push button", "nm": "Cancel ALT C", "lv": 3, "at": [1029, 569, 91, 31]},
                    {"r": "label", "nm": self.asked, "lv": 3, "at": [871, 505, 249, 60]}]
        els += [{"r": "internal frame", "nm": "Order Summary", "lv": 0},
                {"r": "text", "nm": "up to", "v": "25/11/26", "lv": 2, "at": list(UP_TO_AT)},    # its date, as he keeps it
                {"r": "text", "nm": "Enter value for : EXTERNAL_REF", "v": self.ref, "lv": 3, "at": [0, 100]},
                {"r": "text", "nm": "Enter value for : EARLY_AVAIL", "v": self.ready, "lv": 3, "at": [0, 100]},
                {"r": "text", "nm": "Enter value for : LATE_DEL", "v": self.deliver_by, "lv": 3, "at": [0, 100]},
                {"r": "text", "nm": "Enter value for : STATUS Required", "v": self.status, "lv": 3, "at": [0, 100]},
                {"r": "internal frame", "nm": "Planning", "lv": 0}]
        return els

    def seen(self, name, box):
        if name == "box-veh-empty":
            return self.veh == ""
        if name.startswith("box-veh-"):
            return self.veh == name[len("box-veh-"):]
        if name == "os-card":
            return True
        return False

    # -- a step
    def run(self, steps):
        for s in steps:
            self.steps.append(s)
            a = s["action"]
            if a == "find":
                self.find(s)
            elif a == "click":
                self.click(s)
            elif a == "key" and self.box is not None:
                self.box_key(s["key"])
            elif a == "type" and self.box is not None:
                self.typed.append(s["text"])
                self.box_type(s["text"])
            elif a == "type":
                self.typed.append(s["text"])
                if self.tab == "services" and s["text"] in self.takes:
                    self.have = list(self.have) + [self.takes[s["text"]]]
                if self.open_card and self.cursor == "si" and self.tab == "detail":
                    self.si += s["text"]
                    self.dirty = True
                elif self.open_card and self.cursor == "cost" and self.tab == "detail":
                    self.cost += s["text"]
                    self.dirty = True

    def find(self, s):
        name = s["name"]
        if name in self.missing:
            raise RuntimeError(f"'{name}' is not on the screen")
        if name == "od-vehtype":
            self.open_card = True
            self.tab = "detail"
            self.cursor = "cost"
        if name == "od-discard" and not self.asked:
            raise RuntimeError("'od-discard' is not on the screen")
        if name == "schedule-ask":
            raise RuntimeError("'schedule-ask' is not on the screen")
        if name == "os-close":
            if self.summary_dirty:
                self.save_ask = True
            else:
                self.summary_open = False

    def click(self, s):
        px, sc = tuple(s.get("px") or ()), s.get("screen")
        if sc:
            if self.save_ask:
                self.save_ask = False
                if sc[0] < 966:                 # Yes
                    self.summary_saved += 1
                    self.summary_dirty, self.summary_open = False, False
                elif sc[0] < 1064:              # No
                    self.summary_dirty, self.summary_open = False, False
                return
            if self.asked:
                if sc[0] < 1029:                # OK
                    if "discard" in self.asked:
                        self.discarded += 1
                        self.open_card, self.dirty = False, False
                        self.summary_dirty = self.summary_dirty or self.summary_keeps_typing
                self.asked = ""
                return
            if SI_AT[0] <= sc[0] <= SI_AT[0] + SI_AT[2] and SI_AT[1] <= sc[1] <= SI_AT[1] + SI_AT[3]:
                self.cursor = self.lands_in
            return
        if s.get("react") and px == (742, 226) and not self.found:
            raise RuntimeError("CTMS did not answer")
        if px == I.TAB_DETAIL:
            self.tab = "detail"
        elif px == I.TAB_LOC:
            self.tab = "loc"
        elif px == I.TAB_SERVICES:
            self.tab = "services"
        elif px == I.LOC_EDIT:
            self.box, self.caret, self.picked = self.comment, 0, None
        elif self.box is not None and 100 < px[0] < 810 and 228 <= px[1] < 290:
            # the line clicked on, 20 px each from the box's top (seen 15/12: 238 is its first line, 258 its second)
            lines, k = self.box_lines(), (px[1] - 228) // 20
            self.caret, self.picked = (lines[k][0] if k < len(lines) else len(self.box)), None
        elif px == I.LOC_BOX_SAVE:
            self.dirty = True
            if self.box is not None:
                self.comment, self.box = self.box, None
        elif px == I.SERVICE_NEW or px == I.SERVICE_DELETE:
            self.dirty = True
        elif px == I.ORDER_SAVE:
            if self.save_works:
                self.saved += 1
                self.dirty = False
                self.asked = self.asks_on_save
                if self.once_saved:
                    self.ready, self.deliver_by = self.once_saved
        elif px == I.ORDER_CLOSE:
            if self.asks_on_close:
                self.asked, self.asks_on_close = self.asks_on_close, ""
            if "schedule" in self.asked:
                raise RuntimeError("CTMS did not answer")
            if self.dirty:
                self.asked = "Do you want to discard your changes?"
            else:
                self.open_card = False

    def clicks(self, *points):
        return [tuple(s["px"]) for s in self.steps if s["action"] == "click" and tuple(s.get("px") or ()) in points]


def _items(order):
    return I.Items(order.run, order.read, order.seen, Templates())


NOTE = " - Emailed DO 28/10"


def test_a_note_goes_in_at_the_end_of_special_instructions_and_is_saved():
    o = FakeOrder()
    said = _items(o).note(o.ref, NOTE)
    assert o.si == "BPA ref" + NOTE and o.saved == 1 and not o.open_card and "added" in said
    # aimed where the Access Bridge places the box, whatever the page's scroll, not at a point on a picture
    aim = [s for s in o.steps if s["action"] == "click" and s.get("screen")][0]["screen"]
    assert SI_AT[0] < aim[0] < SI_AT[0] + SI_AT[2] and SI_AT[1] < aim[1] < SI_AT[1] + SI_AT[3]
    keys = [s["key"] for s in o.steps if s["action"] == "key"]
    assert "ctrl+end" in keys


def test_a_dry_run_note_is_typed_read_back_and_thrown_away_never_saved():
    # 23/11: the dry flag never reached a note, so a rehearsal saved it - here it is typed, checked, then discarded
    o = FakeOrder()
    job = _items(o)
    said = job.do({"kind": "note", "lines": [o.ref], "set": {"note": NOTE}}, dry=True)
    assert "nothing kept" in said and NOTE in o.typed
    assert o.saved == 0 and o.discarded == 1 and not o.open_card         # backed out of: CTMS keeps nothing


def test_a_note_already_there_is_not_typed_again():
    o = FakeOrder(si="BPA ref" + NOTE + "  ")
    said = _items(o).note(o.ref, NOTE)
    assert "there already" in said and o.typed.count(NOTE) == 0 and o.saved == 0 and not o.open_card


def test_the_note_that_landed_in_cost_centre_cant_happen_nothing_is_typed_without_the_cursor_in_the_box():
    o = FakeOrder(lands_in="cost")
    job = _items(o)
    try:
        job.refs = [o.ref]
        job.note(o.ref, NOTE)
        raise AssertionError("should have stopped")
    except I.Stop as e:
        assert "nothing was typed" in str(e)
    assert o.cost == "NRCC" and NOTE not in o.typed and o.saved == 0
    assert job.clear_up() is True and not o.open_card                   # closed, nothing to discard


def test_a_note_that_doesnt_read_back_or_touches_another_box_is_never_saved():
    o = FakeOrder()
    real = o.run

    def typed_elsewhere(steps):
        real(steps)
        if any(s["action"] == "type" and s["text"] == NOTE for s in steps):      # it reads as if the box took it, and the other changed too
            o.cost = "NRCC junk"
    o.run = typed_elsewhere
    job = _items(o)
    job.refs = [o.ref]
    try:
        job.note(o.ref, NOTE)
        raise AssertionError("should have stopped")
    except I.Stop as e:
        assert "not saved" in str(e)
    assert o.saved == 0
    assert job.clear_up() is True and o.discarded == 1 and not o.open_card


def test_a_save_that_doesnt_take_is_said_and_backed_out_of():
    o = FakeOrder(save_works=False)
    job = _items(o)
    job.refs = [o.ref]
    try:
        job.note(o.ref, NOTE)
        raise AssertionError("should have stopped")
    except I.Stop as e:
        assert "did not go through" in str(e)
    assert job.clear_up() is True and o.discarded == 1


def test_clearing_up_never_discards_a_card_thats_not_this_items():
    o = FakeOrder()
    o.open_card, o.dirty, o.asked = True, True, "Do you want to discard your changes?"
    job = _items(o)
    job.refs = ["9999999-1-1"]
    assert job.clear_up() is False and o.discarded == 0 and o.open_card


def test_a_run_wont_start_on_top_of_an_order_someone_has_changed():
    o = FakeOrder()
    o.open_card, o.dirty = True, True
    job = _items(o)
    try:
        job.begin()
        raise AssertionError("should have stopped")
    except I.Busy as e:
        assert "changes not saved" in str(e)
    assert o.discarded == 0 and o.open_card and not o.asked             # its Cancel pressed, the order still up


def test_a_carrier_window_left_up_is_closed_by_its_exit_and_the_run_goes_on():
    class WithCarrier(FakeOrder):
        """Booking's carrier screen left up in front, its Exit placed by the Access Bridge. read() takes no
        arguments - the Run's own read, as the bridge hands it over."""
        carrier = True

        def read(self):
            els = super().read()
            if self.carrier:
                els = [{"r": "internal frame", "nm": "Select a Carrier", "lv": 0},
                       {"r": "push button", "nm": "Exit ALT X", "lv": 2, "at": [900, 700, 80, 26]}] + els
            return els

        def click(self, s):
            if s.get("screen") and list(s["screen"]) == [940, 713]:
                self.carrier = False
                return
            super().click(s)
    o = WithCarrier()
    _items(o).begin()
    assert not o.carrier


def test_an_order_with_nothing_changed_is_closed_out_of_the_way_to_start():
    o = FakeOrder()
    o.open_card = True
    _items(o).begin()
    assert not o.open_card and o.discarded == 0


def test_a_line_ctms_cant_find_stops_that_item():
    o = FakeOrder()
    o.found = False
    try:
        _items(o).note(o.ref, NOTE)
        raise AssertionError("should have stopped")
    except I.Stop as e:
        assert "found nothing" in str(e)
    assert NOTE not in o.typed


def test_the_wrong_card_is_never_typed_on():
    o = FakeOrder()
    o.opens_as = "9999999-1-1"
    try:
        _items(o).note(o.ref, NOTE)
        raise AssertionError("should have stopped")
    except I.Stop as e:
        assert "reads 9999999-1-1" in str(e)
    assert NOTE not in o.typed


SET = {"collect": "04/11/26 08:00-15:45", "deliver": "05/11/26 08:00-12:00", "comments": "05/11/26 08:00 - Sam", "veh": "rigid",
       "services": {"HIAB": True, "REAR STEER": False, "PTS": False}}


def _updated(have=("REAR STEER", "PTS", "HIAB"), **kw):
    return FakeOrder(ready="04/11/26 08:00", deliver_by="05/11/26 12:00", have=have, **kw)


def test_order_summarys_date_is_never_touched_by_a_note_or_an_update():
    # his 24/11: the Run moved Order Summary's "up to" four months on before each search, and updates missed orders as
    # the dates moved - its date is left as he keeps it, here on tomorrow, and the search goes by the ref alone
    for o, go in ((FakeOrder(), lambda o: _items(o).note(o.ref, NOTE)), (_updated(), lambda o: _items(o).update(o.ref, SET))):
        go(o)
        on_it = [s for s in o.steps if s["action"] == "click" and s.get("screen")
                 and UP_TO_AT[0] <= s["screen"][0] <= UP_TO_AT[0] + UP_TO_AT[2]
                 and UP_TO_AT[1] <= s["screen"][1] <= UP_TO_AT[1] + UP_TO_AT[3]]
        assert on_it == [] and o.saved == 1


def test_an_update_types_what_it_should_and_reads_the_times_back_from_order_summary():
    o = _updated()
    said = _items(o).update(o.ref, SET)
    assert o.saved == 1 and not o.open_card
    assert o.typed[:0] == [] and [t for t in o.typed if ":" in t or "/" in t][:4] == ["04/11/26", "08:00", "04/11/26", "15:45"]
    assert "05/11/26 08:00 - Sam" in o.typed
    assert "collect 04/11/26 08:00-15:45" in said and "NR_Rigid (Up to 40ft)" in said and "-2 service(s)" in said
    # bottom rows off first, rows moving up
    rows = [s["px"][1] for s in o.steps if s["action"] == "click" and s.get("px") and s["px"][0] == I.SERVICE_ROW_X]
    assert rows == [I.SERVICE_ROW_Y + 23, I.SERVICE_ROW_Y]


ONLY_NIGHT = {"services": {"NIGHT": True, "SATURDAY": True}, "anyway": True}


def test_night_and_saturday_alone_go_on_by_his_short_codes_and_nothing_else_is_typed():
    o = _updated(have=[])
    said = _items(o).update(o.ref, ONLY_NIGHT)
    assert o.saved == 1 and not o.open_card and said.endswith("+NIGHT+SATURDAY")
    assert [t for t in o.typed if t not in (1, "1", o.ref)] == ["N", "SAT"]


def test_a_night_on_it_already_is_left_with_nothing_saved():
    o = _updated(have=["NIGHT", "SATURDAY"])
    said = _items(o).update(o.ref, ONLY_NIGHT)
    assert o.saved == 0 and o.typed == [o.ref] and "already" in said


def test_a_night_that_doesnt_read_back_is_not_saved():
    o = _updated(have=[])
    o.takes = {}
    try:
        _items(o).update(o.ref, ONLY_NIGHT)
        raise AssertionError("it went on")
    except I.Stop as e:
        assert "did not read back" in str(e)
    assert o.saved == 0


SCHEDULE = "Change schedule to: 261110?"


def test_the_schedule_question_is_pressed_ok_wherever_it_shows():
    o = _updated()
    o.asks_on_save = SCHEDULE
    _items(o).update(o.ref, SET)
    assert o.saved == 1 and not o.asked and not o.open_card


def test_a_schedule_question_that_comes_up_late_is_pressed_ok_too():
    o = _updated()
    o.asks_on_close = SCHEDULE
    _items(o).update(o.ref, SET)
    assert o.saved == 1 and not o.asked and not o.open_card


def test_a_service_missing_goes_on_and_one_there_is_left():
    o = _updated(have=["PTS"])
    s = dict(SET, services={"HIAB": True, "PTS": True, "MOFFETT": False})
    _items(o).update(o.ref, s)
    assert "HIAB" in o.typed and "PTS" not in o.typed and "MOFFETT" not in o.typed


def test_the_veh_type_is_only_picked_on_an_empty_box():
    o = _updated()
    _items(o).update(o.ref, SET)
    assert any(s.get("name") == "veh-rigid-40ft" for s in o.steps)
    o = _updated(veh="rigid", comment="")
    s = dict(SET, anyway=True)
    said = _items(o).update(o.ref, s)
    assert not any(st.get("name") == "veh-rigid-40ft" for st in o.steps) and "NR_Rigid (Up to 40ft) already" in said


def test_another_vehicle_on_it_stops_before_anything_is_typed():
    for veh, words in (("artic", "NR_40ft Artic Flatbed"), ("other", "a vehicle other than")):
        o = _updated(veh=veh)
        try:
            _items(o).update(o.ref, dict(SET, anyway=True))
            raise AssertionError("should have stopped")
        except I.Stop as e:
            assert words in str(e) and "nothing typed" in str(e)
        assert o.typed.count("05/11/26 08:00 - Sam") == 0 and o.saved == 0


def test_an_update_ctms_already_has_is_held_with_nothing_typed():
    for veh, comment, words in (("artic", "", "Veh Type NR_40ft Artic Flatbed"), ("", "05/11/26 08:00 - Sam / Jo 07700900124", "deliver comment")):
        o = _updated(veh=veh, comment=comment)
        try:
            _items(o).update(o.ref, SET)
            raise AssertionError("should have been held")
        except I.Held as e:
            assert words in str(e) and "nothing typed" in str(e)
        assert o.saved == 0 and not o.open_card and "05/11/26 08:00 - Sam" not in o.typed


def test_this_very_update_already_in_counts_as_done():
    # a run stopped part way through an order's lines, then run again: the lines that went in aren't a doubt
    o = _updated(comment="05/11/26 08:00 - Sam ", veh="rigid")
    said = _items(o).update(o.ref, SET)
    assert "has this update already" in said and o.saved == 0 and o.typed.count("05/11/26 08:00 - Sam") == 0


LONG = ("Delivery Thursday 5th 0800hrs to 1200hrs - HIAB is needed - Call 1 hour before arrival - w3w table.chairs.lamps - "
        "Rigid or Artic RS is needed")


def test_typing_over_a_comment_replaces_all_of_it_however_many_lines_it_wraps_over():
    # 15/12: typed over one that wrapped, the new comment went in behind the first line of the old - "...w3w table.05/11/26
    # 08:00 - Sam" - and the job called it done
    for old in ("", "Sam", LONG, " / ".join([LONG] * 6), "Gate code 1\n\nAsk for Sam - " + LONG):
        o = _updated(comment=old)
        said = _items(o).update(o.ref, dict(SET, anyway=True))
        assert o.comment == SET["comments"], (old[:40], o.comment)
        assert o.saved == 1 and not o.open_card
        # and what it went over is said, so nothing of his is lost without a word
        assert ("over '" in said) is bool(old) and (not old or " ".join(old.split())[:60] in said), said


def test_the_box_is_emptied_whichever_line_the_cursor_is_on():
    # the click that puts the cursor in it landed on the second line: the first was what stayed behind on 15/12. One with line
    # ends of its own, which Delete can't go back over, from its first line - where the click lands now
    for old in ("Sam", LONG, " / ".join([LONG] * 6), "Gate code 1\n\nAsk for Sam - " + LONG, "x" * 1500):
        o = FakeOrder()
        o.box = old
        for start, _ in o.box_lines()[:1 if "\n" in old else None]:
            o.box, o.caret, o.picked = old, start, None
            for s in I.clear_lines(old):
                o.box_key(s["key"])
            assert o.box == "", (old[:30], start, o.box[:60])


def test_a_comment_that_doesnt_read_back_is_never_called_done():
    o = _updated(comment=LONG)
    o.box_stuck = True
    job = _items(o)
    try:
        job.update(o.ref, dict(SET, anyway=True))
        raise AssertionError("should have stopped")
    except I.Stop as e:
        assert "deliver comment reads" in str(e) and LONG[:40] in str(e) and "by hand" in str(e)
    assert o.saved == 0                                                  # the times and services with it: not kept


def test_typing_it_anyway_leaves_a_comment_that_is_right_already():
    o = _updated(comment=SET["comments"], have=("REAR STEER",))
    said = _items(o).update(o.ref, dict(SET, anyway=True))
    assert o.comment == SET["comments"] and o.typed.count(SET["comments"]) == 0
    assert o.saved == 1 and "HIAB" in o.typed and "over '" not in said


DELIVER_ONLY = {"deliver": "18/11/26 09:00-11:00", "comments": "18/11/26 09:00 - Sam", "veh": "rigid",
                "services": {"HIAB": True, "REAR STEER": False, "PTS": False}}


def test_a_collection_left_after_the_new_delivery_moves_to_the_day_before():
    o = FakeOrder(ready="19/11/26 08:00", deliver_by="19/11/26 16:46", have=("HIAB",))   # a Wednesday's delivery
    o.once_saved = ("17/11/26 08:00", "18/11/26 11:00")
    said = _items(o).update(o.ref, DELIVER_ONLY)
    dated = [t for t in o.typed if "/" in t]
    assert dated[:2] == ["17/11/26", "17/11/26"] and dated[2] == "18/11/26"     # its dates first, and only its dates
    assert "08:00" not in o.typed
    assert "collection moved to 17/11/26 (it was 19/11/26 08:00" in said


def test_a_monday_delivery_pulled_forward_collects_friday_with_storage():
    s = dict(DELIVER_ONLY, deliver="16/11/26 09:00-11:00", comments="16/11/26 09:00 - Sam")
    o = FakeOrder(ready="17/11/26 08:00", deliver_by="17/11/26 16:00", have=("HIAB",))
    o.once_saved = ("13/11/26 08:00", "16/11/26 11:00")
    _items(o).update(o.ref, s)
    assert "13/11/26" in o.typed and "STORAGE" in o.typed and "2" in [str(t) for t in o.typed]


def test_a_sunday_delivery_collects_friday_with_storage_x1():
    # the day before is a Saturday: back to the Friday, one day's STORAGE ("move it to Friday and add storage", 17/11)
    s = dict(DELIVER_ONLY, deliver="15/11/26 01:00-03:00", comments="15/11/26 01:00 - Sam")
    o = FakeOrder(ready="15/11/26 08:00", deliver_by="15/11/26 16:00", have=("HIAB",))
    o.once_saved = ("13/11/26 08:00", "15/11/26 03:00")
    said = _items(o).update(o.ref, s)
    assert "13/11/26" in o.typed and "STORAGE" in o.typed and "1" in [str(t) for t in o.typed]
    assert "14/11/26" not in o.typed
    assert "collection moved to 13/11/26 (it was 15/11/26 08:00)" in said


def test_a_collection_never_lands_on_a_weekend():
    def fix(deliver, ready, **k):
        return I.collection_fix("X", dict(DELIVER_ONLY, deliver=deliver, **k), {"ready_at": ready})
    got = fix("16/11/26 09:00-11:00", "16/11/26 08:00")                                  # a Monday's: Friday, x2
    assert (got["day"], got["storage"]) == ("13/11/26", 2)
    got = fix("15/11/26 09:00-11:00", "16/11/26 08:00")                                  # a Sunday's: Friday, x1
    assert (got["day"], got["storage"]) == ("13/11/26", 1)
    got = fix("14/11/26 09:00-11:00", "16/11/26 08:00")                                  # a Saturday's: Friday
    assert (got["day"], got["storage"]) == ("13/11/26", 0)
    got = fix("18/11/26 09:00-11:00", "19/11/26 08:00")                                  # a weekday's: the day before
    assert (got["day"], got["storage"]) == ("17/11/26", 0)
    got = fix("15/11/26 10:00-12:00", "16/11/26 07:30", collect_same_day=True)           # near, but a Sunday
    assert (got["day"], got["storage"], got["ready_at"]) == ("13/11/26", 1, "13/11/26 07:30")


def test_a_morning_delivery_isnt_collected_that_same_morning():
    o = FakeOrder(ready="18/11/26 08:00", deliver_by="18/11/26 16:46", have=("HIAB",))
    o.once_saved = ("17/11/26 08:00", "18/11/26 11:00")
    said = _items(o).update(o.ref, DELIVER_ONLY)
    assert "collection moved to 17/11/26 (it was 18/11/26 08:00)" in said


def test_an_afternoon_delivery_can_be_collected_that_morning():
    s = dict(DELIVER_ONLY, deliver="18/11/26 13:00-15:00", comments="18/11/26 13:00 - Sam")
    o = FakeOrder(ready="18/11/26 08:00", deliver_by="18/11/26 16:46", have=("HIAB",))
    o.once_saved = ("18/11/26 08:00", "18/11/26 15:00")
    assert "collection moved" not in _items(o).update(o.ref, s)


def test_a_collection_already_before_the_delivery_is_left_alone():
    o = FakeOrder(ready="17/11/26 08:00", deliver_by="19/11/26 16:46", have=("HIAB",))
    o.once_saved = ("17/11/26 08:00", "18/11/26 11:00")
    said = _items(o).update(o.ref, DELIVER_ONLY)
    assert [t for t in o.typed if "/" in t][0] == "18/11/26" and "collection moved" not in said


def test_a_plan_with_the_collection_after_the_delivery_types_nothing():
    o = FakeOrder(ready="17/11/26 08:00", deliver_by="19/11/26 16:46", have=("HIAB",))
    try:
        _items(o).update(o.ref, dict(DELIVER_ONLY, collect="19/11/26 08:00-16:00"))
        raise AssertionError("should have stopped")
    except I.Stop as e:
        assert "isn't before the delivery" in str(e)
    assert o.typed == [o.ref]


def test_going_later_types_the_delivery_first():
    o = _updated()
    o.ready, o.deliver_by = "01/11/26 08:00", "02/11/26 12:00"
    o.once_saved = ("04/11/26 08:00", "05/11/26 12:00")
    _items(o).update(o.ref, SET)
    assert [t for t in o.typed if "/" in t][0] == "05/11/26"


def test_the_deliver_comment_reads_on_a_monitor_left_of_and_above_the_main_one():
    els = [{"r": "internal frame", "nm": "Order details for 11000001", "lv": 0, "at": [-768, -1289, 1200, 600]},
           {"r": "page tab", "nm": "Comments", "lv": 2, "st": ["selected"], "at": [-650, -700, 91, 26]},
           {"r": "text", "nm": "Comments tab page null", "v": "Please contact supplier", "lv": 3, "at": [-720, -660, 416, 23]},
           {"r": "text", "nm": "", "v": "05/11/26 08:00 - Sam", "lv": 3, "at": [-180, -660, 417, 23]},
           {"r": "text", "nm": "", "v": "hidden", "lv": 3, "at": [-1, -1, -1, -1]}]
    assert I.deliver_comment(els) == "05/11/26 08:00 - Sam"


def test_the_same_comment_with_the_dates_not_kept_is_typed_again_not_ticked():
    o = FakeOrder(ready="17/11/26 08:00", deliver_by="19/11/26 16:46", have=("HIAB",), comment="18/11/26 09:00 - Sam", veh="rigid")
    o.once_saved = ("17/11/26 08:00", "18/11/26 11:00")
    said = _items(o).update(o.ref, DELIVER_ONLY)
    assert "has this update already" not in said and o.saved == 1 and "18/11/26" in o.typed


def test_times_that_dont_read_back_are_said():
    o = FakeOrder(ready="04/11/26 09:00", deliver_by="05/11/26 12:00", have=())
    try:
        _items(o).update(o.ref, SET)
        raise AssertionError("should have stopped")
    except I.Stop as e:
        assert "Ready At 04/11/26 09:00" in str(e)


def test_his_rules_stop_what_shouldnt_be_typed():
    for s, words in ((dict(SET, comments="08:00, Sam"), "No commas"),
                     (dict(SET, services={"REAR STEER": True}), "rigid never needs rear steer"),
                     (dict(SET, collect="05/11/26 07:00-15:00", services={}, storage=2), "Storage")):
        o = _updated(have=())
        try:
            _items(o).update(o.ref, s)
            raise AssertionError("should have stopped")
        except I.Stop as e:
            assert words in str(e) and "Nothing was typed" in str(e)
        assert o.saved == 0


def test_a_step_failing_part_way_keeps_nothing():
    o = _updated()
    o.missing.add("veh-rigid-40ft")
    job = _items(o)
    job.refs = [o.ref]
    try:
        job.update(o.ref, SET)
        raise AssertionError("should have stopped")
    except I.Stop as e:
        assert "part way" in str(e) and "nothing of this line was saved" in str(e)
    assert o.saved == 0


def test_a_rehearsal_types_a_line_and_throws_it_away():
    o = _updated()
    job = _items(o)
    said = job.do({"kind": "update", "lines": [o.ref, "9100001-2-1"], "set": SET}, dry=True)
    assert "rehearsed" in said and o.saved == 0 and o.discarded == 1 and not o.open_card
    assert "04/11/26" in o.typed and "05/11/26 08:00 - Sam" not in o.typed        # the comment's box saves by itself


def test_an_item_does_each_of_its_lines():
    o = _updated()
    job = _items(o)
    refs = []

    def one(ref, s):
        refs.append(ref)
        return f"{ref}: done"
    job.update = one
    said = job.do({"kind": "update", "lines": ["9100001-1-1", "9100001-2-1"], "set": SET})
    assert refs == ["9100001-1-1", "9100001-2-1"] and said == "9100001-1-1: done; 9100001-2-1: done"
    assert job.refs == ["9100001-1-1", "9100001-2-1"]


def test_a_cancelled_line_is_never_opened_or_noted_and_the_note_comes_off_the_to_do():
    # his 24/11: "on ctms to do, avoid updating cancelled orders"
    for status in ("CANCELLED", "ABORTED"):
        o = FakeOrder(status=status)
        said = _items(o).do({"kind": "note", "lines": ["9100001-1-1"], "set": {"note": NOTE}})
        assert said == f"9100001-1-1 is {status} in CTMS - left alone, nothing typed"
        assert not any(s.get("name") == "od-vehtype" for s in o.steps)       # its card was never opened
        assert NOTE not in o.typed and o.si == "BPA ref" and o.saved == 0


def test_a_cancelled_line_gets_no_update_and_a_rehearsal_says_so():
    o = FakeOrder(status="CANCELLED")
    assert _items(o).do({"kind": "update", "lines": ["9100001-1-1"], "set": SET}) == \
        "9100001-1-1 is CANCELLED in CTMS - left alone, nothing typed"
    assert not any(s.get("name") == "od-vehtype" for s in o.steps) and o.saved == 0 and o.typed == ["9100001-1-1"]
    o = FakeOrder(status="CANCELLED")
    assert "left alone" in _items(o).do({"kind": "update", "lines": ["9100001-1-1"], "set": SET}, dry=True)
    assert o.saved == 0


def test_an_items_cancelled_line_is_left_alone_and_its_others_done():
    job = _items(_updated())

    def one(ref, s):
        if ref == "9100001-2-1":
            raise I.Gone(f"{ref} is CANCELLED in CTMS - left alone, nothing typed")
        return f"{ref}: done"
    job.update = one
    said = job.do({"kind": "update", "lines": ["9100001-1-1", "9100001-2-1", "9100001-3-1"], "set": SET})
    assert said == ("9100001-1-1: done; 9100001-3-1: done; "
                    "9100001-2-1 is CANCELLED in CTMS - left alone, nothing typed")

    def then_stops(ref, s):
        if ref == "9100001-3-1":
            raise I.Stop(f"{ref}: its card wouldn't open.")
        return one(ref, s)
    job.update = then_stops
    try:
        job.do({"kind": "update", "lines": ["9100001-1-1", "9100001-2-1", "9100001-3-1"], "set": SET})
        raise AssertionError("should have stopped")
    except I.Stop as e:
        assert str(e).startswith("Saved first: 9100001-1-1: done. Then 9100001-3-1 was not: ")
        assert str(e).endswith("Left alone: 9100001-2-1 is CANCELLED in CTMS - left alone, nothing typed.")


def test_a_line_that_stops_after_one_was_saved_says_which_was_saved_and_which_wasnt():
    job = _items(_updated())
    lines = ["9100001-1-1", "9100001-2-1", "9100001-3-1"]
    for stop in (I.Stop("9100001-2-1: the update stopped part way (x), so nothing of this line was saved."),
                 I.Held("9100001-2-1: CTMS has it already (Veh Type set) - nothing typed"),
                 RuntimeError("CTMS did not answer within 15s")):
        def one(ref, s):
            if ref == lines[1]:
                raise stop
            return f"{ref}: deliver 05/11/26 08:00-12:00"
        job.update = one
        try:
            job.do({"kind": "update", "lines": lines, "set": SET})
            raise AssertionError("should have stopped")
        except (I.Stop, I.Held) as e:
            assert type(e) is (type(stop) if isinstance(stop, (I.Stop, I.Held)) else I.Stop)
            assert str(e).startswith("Saved first: 9100001-1-1: deliver 05/11/26 08:00-12:00. Then 9100001-2-1 was not: "), e
            assert str(stop) in str(e) and str(e).endswith("Not tried: 9100001-3-1."), e
    # the first line stopping: as it always was, nothing saved to tell of
    def first(ref, s):
        raise I.Stop(f"{ref}: its card wouldn't open.")
    job.update = first
    try:
        job.do({"kind": "update", "lines": lines, "set": SET})
        raise AssertionError("should have stopped")
    except I.Stop as e:
        assert str(e) == "9100001-1-1: its card wouldn't open."


def test_the_parsers():
    assert I.window_parts("05/11/26 8:00-12:00") == ("05/11/26", "08:00", "05/11/26", "12:00")
    assert I.window_parts("05/11/26 22:00-06/11/26 06:00") == ("05/11/26", "22:00", "06/11/26", "06:00")
    assert I.ends("05/11/26 08:00-12:00") == ("05/11/26 08:00", "05/11/26 12:00") and I.ends(None) == ("", "")
    o = FakeOrder(ready="a", deliver_by="b")
    assert I.summary_line(o.read(), o.ref) == {"ready_at": "a", "deliver_by": "b", "status": "UNSCHEDULED"}
    assert I.summary_line(o.read(), "x") is None
    assert I.question(o.read()) is None
    o.open_card, o.asked = True, "Do you want to discard your changes?"
    words, buttons = I.question(o.read())
    assert words == "Orders Do you want to discard your changes?" and sorted(buttons) == ["cancel", "ok"]
    # the app's required columns come as "... Required" (10/11)
    req = [{"r": "internal frame", "nm": "Order Summary", "lv": 0},
           {"r": "text", "nm": "Enter value for : EXTERNAL_REF", "v": "9100001-1-1", "lv": 3, "at": [0, 100]},
           {"r": "text", "nm": "Enter value for : LATE_DEL Required", "v": "b", "lv": 3, "at": [0, 100]}]
    assert I.summary_line(req, "9100001-1-1") == {"ready_at": "", "deliver_by": "b", "status": ""}


class AppCardOrder(FakeOrder):
    """CTMS as its own app (10/11): the Search card open over on the right, where Edge's never was - its picture isn't
    found where Edge's showed, and its boxes and buttons are where the Access Bridge places them."""
    CARD = [{"r": "internal frame", "nm": "Order Search", "lv": 0},
            {"r": "text", "nm": "Enter a Customer Ref to search for", "lv": 2, "at": [1600, 180, 160, 22]},
            {"r": "push button", "nm": "Close", "lv": 2, "at": [1580, 255, 70, 24]},
            {"r": "push button", "nm": "Clear", "lv": 2, "at": [1660, 255, 70, 24]},
            {"r": "push button", "nm": "Refresh", "lv": 2, "at": [1740, 255, 70, 24]}]

    def __init__(self, card=None, **kw):
        super().__init__(**kw)
        self.card = list(self.CARD if card is None else card)

    def read(self):
        return super().read() + ([] if self.open_card else list(self.card))


def test_the_apps_card_is_searched_where_the_access_bridge_places_it():
    o = AppCardOrder()
    o.missing = {"os-card"}
    said = _items(o).note(o.ref, NOTE)
    assert o.si == "BPA ref" + NOTE and o.saved == 1 and "added" in said
    aimed = [s["screen"] for s in o.steps if s["action"] == "click" and s.get("screen")]
    assert aimed[:4] == [[1695, 267], [1680, 191], [1775, 267], [1615, 267]]      # Clear, Customer Ref, Refresh, Close
    assert not o.clicks((626, 226), (728, 122), (742, 226), (509, 226))            # none of Edge's stored points
    # the card up without its Customer Ref box (its fields folded away): said so, nothing searched or typed
    o = AppCardOrder(card=[e for e in AppCardOrder.CARD if "Customer Ref" not in e["nm"]])
    o.missing = {"os-card"}
    try:
        _items(o).note(o.ref, NOTE)
        raise AssertionError("should have stopped")
    except I.Stop as e:
        assert "without its Customer Ref box" in str(e) and o.typed == [] and o.saved == 0
    # no card anywhere: what it always said
    o = AppCardOrder(card=[])
    o.missing = {"os-card"}
    try:
        _items(o).note(o.ref, NOTE)
        raise AssertionError("should have stopped")
    except RuntimeError as e:
        assert "os-card" in str(e) and o.typed == []



# -- his 65-mile same-day rule (16/11): only the day moves, the time CTMS has stays
def test_a_same_day_collection_moves_only_its_day_onto_the_delivery_day():
    s = dict(DELIVER_ONLY, collect_same_day=True)
    o = FakeOrder(ready="17/11/26 07:30", deliver_by="17/11/26 16:46", have=("HIAB",))
    o.once_saved = ("18/11/26 07:30", "18/11/26 11:00")
    said = _items(o).update(o.ref, s)
    assert "18/11/26" in o.typed and "07:30" not in o.typed
    assert "collection moved to 18/11/26 (it was 17/11/26 07:30)" in said


def test_a_same_day_collection_already_that_morning_is_left_alone():
    assert I.collection_fix("X", dict(DELIVER_ONLY, collect_same_day=True), {"ready_at": "18/11/26 07:00"}) == {}


def test_a_same_day_collection_after_the_delivery_time_stops_with_nothing_typed():
    try:
        I.collection_fix("X", dict(DELIVER_ONLY, collect_same_day=True), {"ready_at": "17/11/26 10:00"})
        raise AssertionError("should have stopped")
    except I.Stop as e:
        assert "same-day collection at its 10:00" in str(e)


def test_a_price_is_never_typed_into_a_line():
    # his 26/11: no price, charge or percentage in Special Instructions or a comment
    for item in ({"kind": "note", "lines": ["9100001-1-1"], "set": {"note": " - Cancelled: charge 75% = £123.45 per load"}},
                 {"kind": "update", "lines": ["9100001-1-1"], "set": dict(SET, comments="Haulier quoted £500")}):
        o = FakeOrder()
        try:
            _items(o).do(item)
            raise AssertionError("typed")
        except I.Stop as e:
            assert "no prices" in str(e)
        assert o.typed == [] and o.saved == 0


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-q"]))


def test_a_rehearsal_says_no_to_saving_on_its_way_out_so_the_next_item_isnt_stuck():
    # 14/12: the rehearsal threw its card away, but Order Summary still held the typing - its Close asked Forms' "Do you
    # want to save the changes you have made?", the question stayed up, and the next three items stopped behind it
    o = _updated()
    o.summary_keeps_typing = True
    job = _items(o)
    assert "rehearsed" in job.do({"kind": "update", "lines": [o.ref], "set": SET}, dry=True)
    assert o.summary_dirty
    job.finish()
    assert not o.save_ask and not o.summary_dirty and not o.summary_open and o.summary_saved == 0 and o.saved == 0


def test_a_save_question_this_run_had_no_hand_in_is_left_up_for_a_look():
    o = _updated()
    o.summary_dirty = True              # someone's own typing, before the run came
    job = _items(o)
    job.finish()
    assert o.save_ask and o.summary_dirty and o.summary_saved == 0
