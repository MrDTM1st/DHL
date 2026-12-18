"""The home PC's part of the order panel's Book (02/11): what stops a booking first, the DigiHaul row and the checks on it, the site's
email, the carrier codes. Made-up orders and hauliers only.

    python tests/test_book_run.py
"""
import os
import sys
from datetime import datetime

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import book_run as B  # noqa: E402
import carriers  # noqa: E402

NOW = datetime(2026, 11, 2, 15, 0)
TRIP = {"manifest": "MAN-01000001", "cost": "450.00", "revenue": "600", "collect": "06/11/26 07:30", "deliver": "06/11/26 08:30"}

# The tracker as Excel draws it in Edge at 100% (as on the work PC's pictures, 24-27/11): the row numbers' strip, then
# column A - its width changes, 65 px one booking and 16 px the next - then B to G, each this wide from line to line.
GUTTER = 65
WIDE = {"B": 194, "C": 225, "D": 125, "E": 166, "F": 760, "G": 526}
SHADE, LINE, EDGE = (245, 245, 245), (224, 224, 224), (160, 216, 185)   # a heading, the line between two, a highlighted one's
FRAME = (16, 124, 65)                  # the cursor's green frame, and the underline under its column's heading
WRITING = {"B": 120, "C": 80, "D": 70, "E": 60, "F": 200, "G": 10}      # how wide what's typed in each cell is, centred
GOLD, DARK = (152, 111, 11), (11, 80, 40)                                # a colleague's avatar: as on 27/11, and a dark one


def _columns(a=65, gutter=GUTTER, start="A", lead=0):
    """{letter: (left, right)} as the view lays the columns out from `start` (the view scrolled sideways when it isn't A,
    `lead` px of white before it), each one's right its line with the next."""
    x, out = gutter + 1 + lead, {}
    for c in "ABCDEFGHIJKL"["ABCDEFGHIJKL".index(start):]:
        w = a if c == "A" else WIDE.get(c, 100)
        out[c] = (x, x + w)
        x += w
    return out


def _sheet(row_top=807, row_bottom=831, filled=(), above=True, picked="B", wide=True, size=None, name="B9574",
           formula="MAN-01000000", a=65, gutter=GUTTER, start="A", lead=0, tooltip=True, bubbles=(), picked_head=True):
    """The tracker as the work PC pictures it: the Name Box's text and the formula bar's, each as long as its words; the
    column headings, the cursor's (picked) highlighted and underlined, and the Name Box's tooltip over A's and B's when
    the mouse was left on it; the cursor's row number highlighted; every cell edged in black, the cursor's framed in
    green with its fill handle; whichever yellow cells hold something, the manifest above, colleagues' avatars."""
    im = Image.new("RGB", size or (1910 if wide else 900, 915), (255, 255, 255))
    w, h = im.size
    d = ImageDraw.Draw(im)
    d.rectangle((B.NAME_AT[0] + 4, 245, B.NAME_AT[0] + 4 + 9 * len(name), 257), fill=(30, 30, 30))
    if formula:
        d.rectangle((305, 245, 305 + 9 * len(formula), 257), fill=(30, 30, 30))
    cols = _columns(a, gutter, start, lead)
    picked = picked if picked_head else ""
    # the headings: a line between each two, each one's letter in its middle, the cursor's highlighted and underlined
    d.rectangle((0, 284, w, 305), fill=SHADE)
    d.line((0, 307, w, 307), fill=(189, 189, 189))
    for c, (x0, x1) in cols.items():
        if c in picked:
            d.rectangle((x0 + 1, 284, x1 - 1, 305), fill=B.PICKED)
            d.rectangle((x0, 306, x1, 307), fill=FRAME)
        nxt = chr(ord(c) + 1)
        d.line((x1, 284, x1, 305), fill=EDGE if c in picked or nxt in picked else LINE)
        mid = (x0 + x1) // 2
        d.rectangle((mid - 3, 289, mid + 3, 299), fill=(15, 112, 59) if c in picked else (97, 97, 97))
    if tooltip:
        d.rectangle((38, 274, 137, 305), fill=(255, 255, 255), outline=(200, 198, 196))
        d.rectangle((52, 286, 122, 296), fill=(37, 36, 35))
        for x in range(38, 138):
            if im.getpixel((x, 306)) == FRAME:                       # its shadow on the underline
                im.putpixel((x, 306), (13, 102, 53))
    # the row numbers, the cursor's highlighted
    d.rectangle((0, B.ROW_TOP, gutter - 1, h), fill=SHADE)
    d.line((gutter, B.ROW_TOP, gutter, h), fill=(189, 189, 189))
    d.rectangle((0, row_top, gutter - 1, row_bottom), fill=B.PICKED)
    # every cell edged in black: a line down each column's edge, one between each two rows
    for c, (x0, x1) in cols.items():
        d.line((x1, B.ROW_TOP - 25, x1, h), fill=(0, 0, 0))
    pitch = row_bottom - row_top + 2
    for y in list(range(row_top - 1, B.ROW_TOP - 1, -pitch)) + list(range(row_bottom + 1, h, pitch)):
        d.line((gutter + 1, y, w, y), fill=(0, 0, 0))
    on = [cols[c] for c in picked if c in cols]
    if on:                                                             # the cursor's frame, round what's picked on its row
        x0, x1 = on[0][0], max(r for _, r in on)
        if len(picked) > 1:
            d.rectangle((x0 + 2, row_top, min(x1, w) - 2, row_bottom - 1), fill=(232, 242, 236))
        d.rectangle((x0, row_top - 2, x1 + 1, row_bottom + 1), outline=FRAME, width=2)
        d.rectangle((x1 - 1, row_bottom - 1, x1 + 3, row_bottom + 3), fill=FRAME)
    if above and "B" in cols:
        mid = sum(cols["B"]) // 2
        d.rectangle((mid - 60, row_top - 17, mid + 60, row_top - 7), fill=(0, 0, 0))
    for c in filled:
        x0, x1 = cols[c]
        mid = x0 + 263 if c == "G" else (x0 + x1) // 2                 # G's Y or N sits in its middle, 263 px in
        d.rectangle((mid - WRITING[c] // 2, row_top + 7, mid + WRITING[c] // 2, row_bottom - 6), fill=(0, 0, 0))
    for x, y, colour in bubbles:                                       # a colleague's avatar: a disc with white initials
        d.ellipse((x - 14, y - 14, x + 14, y + 14), fill=colour)
        d.rectangle((x - 7, y - 4, x - 2, y + 4), fill=(255, 255, 255))
        d.rectangle((x + 2, y - 4, x + 7, y + 4), fill=(255, 255, 255))
    return im


def test_the_sheet_reads_the_same_in_the_narrower_taller_window():
    big = (1709, 1275)
    assert B.row_state(_sheet(size=big)) == {"blank": True, "above": True}
    assert B.row_state(_sheet(row_top=1100, row_bottom=1124, size=big)) == {"blank": True, "above": True}    # lower down
    assert B.row_state(_sheet(filled="CDE", size=big))["blank"] is False
    assert B.row_filled(_sheet(filled="BCDE", picked="BCDEFG", size=big)) is True                            # G is off it
    assert B.row_filled(_sheet(filled="BCD", picked="BCDEFG", size=big)) is False
    assert B.row_state(_sheet(size=(1200, 915))) is None                                                     # too narrow to tell


def test_an_empty_row_reads_blank_wherever_column_a_leaves_the_columns():
    # 27/11 17:15 (and 24/11 14:18): column A went from 65 px to 16, every column 49 px left, and the black borders
    # between the cells fell inside the spans B to G had been read at - four empty rows read as written in, "no empty
    # row where one should be". The columns are found on each picture now: from the headings, whatever A's width, the
    # row numbers' (wider from row 10000) or the Name Box's tooltip.
    for a, gutter, tip in ((65, GUTTER, True), (16, GUTTER, True), (16, GUTTER, False), (53, GUTTER, True), (65, 78, True)):
        assert B.row_state(_sheet(a=a, gutter=gutter, tooltip=tip)) == {"blank": True, "above": True}, (a, gutter, tip)
        assert B.row_state(_sheet(a=a, gutter=gutter, tooltip=tip, above=False))["above"] is False
        for c in "BCDEFG":                                    # anything typed in any one of its cells: never blank
            assert B.row_state(_sheet(a=a, gutter=gutter, tooltip=tip, filled=c))["blank"] is False, (a, gutter, c)
    for im, c, want in ((_sheet(a=16), "B", (82, 276)), (_sheet(), "C", (325, 550)),
                        (_sheet(gutter=103), "B", (169, 363))):             # row 1048576's seven digits (23/11)
        assert B.yellow_columns(im, B.picked_row(im))[c] == want


def test_the_cursors_frame_and_a_colleagues_avatar_over_the_rows_above_are_not_writing():
    # 27/11: a colleague's avatar sat over the line between C and D on the filled rows above, the cursor's green frame
    # and fill handle on the row looked at
    over = [(_columns(16)["C"][1], 807 - 26 - 1, GOLD), (_columns(16)["C"][1], 807 - 52 - 1, DARK)]
    assert B.row_state(_sheet(a=16, bubbles=over)) == {"blank": True, "above": True}
    assert B.row_state(_sheet(a=16, bubbles=over, filled="CDE"))["blank"] is False     # a half-typed row stays so


def test_the_tracker_row_goes_on_the_first_empty_row_under_a_narrow_column_a(tmp_path):
    over = [(_columns(16)["C"][1], 807 - 26 - 1, GOLD)]
    R = _Walk(str(tmp_path), [_sheet(a=16, bubbles=over)])
    assert B.tracker_rows(R, [TRIP], "ACME_DH", NOW) == (1, "") and len(R.pasted) == 1
    assert [n for n, _ in R.batches].count("tracker-row") == 1


def test_the_first_empty_row_under_the_last_manifest_reads_as_blank():
    assert B.row_state(_sheet()) == {"blank": True, "above": True}


def test_a_colleagues_half_typed_row_isnt_blank_with_its_manifest_still_empty():
    assert B.row_state(_sheet(filled="CDE"))["blank"] is False


def test_a_row_with_no_manifest_above_it_is_not_where_the_list_ends():
    assert B.row_state(_sheet(above=False))["above"] is False


def test_a_sheet_left_scrolled_sideways_means_no_telling():
    # 03/11: the view scrolled sideways, C first after a 4-px sliver, the cursor on C under a filled C - the right place
    # and width for B, an empty row under writing. No column A to its left: it can't be told for B
    assert B.row_state(_sheet(start="C", picked="C", lead=4)) is None
    assert B.row_state(_sheet(start="B", picked="B")) is None              # B first: A scrolled off, so no telling either
    assert B.row_filled(_sheet(start="C", picked="CDEFGH", lead=4, filled="CDEFG")) is False
    assert B.row_state(_sheet(start="F", picked="F")) is None              # F's wide heading at the left, where B's belongs
    assert B.row_state(_sheet(a=300)) is None                              # the cursor's column too far right to be B


def test_the_cursor_not_plainly_on_column_b_means_no_telling():
    assert B.row_state(_sheet(picked_head=False)) is None
    assert B.row_state(_sheet(picked="BC")) is None                        # on two cells, B and C
    assert B.row_state(_sheet(wide=False)) is None
    assert B.row_state(Image.new("RGB", (1910, 915), (255, 255, 255))) is None


def test_a_pasted_row_shows_in_every_yellow_cell_but_the_notes():
    for a in (65, 16):
        assert B.row_filled(_sheet(a=a, filled="BCDEG", picked="BCDEFG")) is True
        assert B.row_filled(_sheet(a=a, filled="BCDE", picked="BCDEFG")) is False
        assert B.row_filled(_sheet(a=a, picked="BCDEFG")) is False         # the cells' borders are not the row


def test_the_tracker_row_is_the_yellow_cells_in_their_order_with_notes_blank():
    # the cost is only the carrier costs read back (total) - never the Create Trip box's figure (his 04/12)
    assert B.row_text(dict(TRIP, total="512.40"), "ACME_DH", NOW) == "MAN-01000001\tACME_DH\t512.40\tDelali\t\tN"
    assert B.row_text(TRIP, "ACME_DH", NOW) == "MAN-01000001\tACME_DH\t\tDelali\t\tN"
    assert B.hand_row(TRIP, "ACME_DH", NOW) == ("MAN-01000001, ACME_DH, <the carrier costs on its Finance tab>, "
                                              "Delali, , N")
    soon = dict(TRIP, collect="03/11/26 08:00", total="450.00")
    assert B.row_text(soon, "ACME_DH", NOW).endswith("\tY")


class _Tracker:
    """The work PC as tracker_rows works it: the sheet's picture after each move, the paste, the look after it. typed_in:
    where the typed address goes - "name" (the Name Box), "cell" (24/11: the selected cell) or "nowhere"."""

    def __init__(self, out, fail="", typed_in="name"):
        self.OUT, self.fail, self.pasted, self.typed_in, self.batches = out, fail, [], typed_in, []

    def ask(self, action, **args):
        if action == "paste":
            self.pasted.append(args["text"])
        if action == "use" and args.get("target") == "ctms" and self.fail == "use":
            raise RuntimeError("Could not reach the dashboard")
        return {"ok": True}, {}

    def send_batch(self, name, steps):
        self.batches.append((name, steps))
        if name == "tracker-check" and self.fail == "check":
            raise RuntimeError("Could not reach the dashboard")
        if name == "tracker-escape" and self.fail == "escape":
            return 1
        if name == "tracker-address":
            where = self.typed_in.pop(0) if isinstance(self.typed_in, list) else self.typed_in   # a list: one a try
            im = {"name": _sheet(name=B.SHEET_TOP), "cell": _sheet(formula=B.SHEET_TOP), "nowhere": _sheet()}[where]
        else:                          # after the paste the cursor is on the whole row, B to G
            im = _sheet(filled="BCDEG", picked="BCDEFG", tooltip=False) if self.pasted else _sheet()
        im.save(os.path.join(self.OUT, "latest.png"))
        return 0

    def save_state(self, payload):
        pass


def test_a_row_pasted_is_counted_even_when_the_look_after_it_fails(tmp_path):
    R = _Tracker(str(tmp_path), fail="check")
    n, why = B.tracker_rows(R, [TRIP], "ACME_DH", NOW)
    assert n == 1 and len(R.pasted) == 1 and "check it by eye" in why
    R = _Tracker(str(tmp_path), fail="use")                  # CTMS's window not brought back after it
    assert B.tracker_rows(R, [TRIP], "ACME_DH", NOW) == (1, "") and len(R.pasted) == 1


class _Walk(_Tracker):
    """The tracker step by step: each move's picture in turn, every batch kept. again: what the sheet shows when it is only
    looked at again after a move (it has come to rest when there's nothing here)."""

    def __init__(self, out, sheets, again=(), **kw):
        super().__init__(out, **kw)
        self.sheets, self.again = list(sheets), list(again)

    def send_batch(self, name, steps):
        if name == "tracker-row-again":
            self.batches.append((name, steps))
            assert [s["action"] for s in steps] == ["wait"]          # never a key: only waited for and looked at
            if self.again:
                self.again.pop(0).save(os.path.join(self.OUT, "latest.png"))
            return 0
        if name != "tracker-row":
            return super().send_batch(name, steps)
        self.batches.append((name, steps))
        self.sheets.pop(0).save(os.path.join(self.OUT, "latest.png"))
        return 0


def test_the_row_is_found_from_column_bs_end_whatever_row_the_view_was_left_on(tmp_path):
    # 23/11: the view opened on the last filled row, the old click + Ctrl+Down ran off to row 1048576 and the row went on
    # by hand. Now: the Name Box to B's last row, Ctrl+Up to the last manifest, Down - no Ctrl+Down at all.
    R = _Walk(str(tmp_path), [_sheet()])
    assert B.tracker_rows(R, [TRIP], "ACME_DH", NOW) == (1, "") and len(R.pasted) == 1
    assert R.batches[0][0] == "tracker-look"                     # a look for Edge's sign-in bar first (14/12)
    (n1, box), (n2, address), (n3, row) = R.batches[1:4]
    assert n1 == "tracker-name-box" and [s for s in box if s["action"] == "click"] == [{"action": "click", "px": B.NAME_BOX}] * 2
    # its text selected with Ctrl+A once the cursor is in it (tried live 11/12: Home, Shift+End left the old address)
    assert [s["key"] for s in box if s["action"] == "key"] == ["ctrl+a"] and not any(s["action"] == "type" for s in box)
    assert n2 == "tracker-address" and [s.get("text") for s in address if s["action"] != "wait"] == [B.SHEET_TOP]
    assert n3 == "tracker-row" and [s["key"] for s in row if s["action"] == "key"] == ["enter", "ctrl+down", "down"]


def test_an_address_that_lands_in_a_cell_is_escaped_and_never_entered(tmp_path):
    # 24/11, 09:15: right after Edge switched to the tracker's tab the Name Box click didn't take, and "B1048576" + Enter
    # went into the selected cell - over a colleague's manifest (put back with Ctrl+Z). The formula bar changing gives it
    # away before any Enter: Escape throws the typing away, and nothing more is done.
    for where in ("cell", "nowhere"):
        R = _Walk(str(tmp_path), [_sheet()], typed_in=where)
        n, why = B.tracker_rows(R, [TRIP], "ACME_DH", NOW)
        assert n == 0 and R.pasted == [] and "thrown away with Escape - nothing written" in why
        names = [name for name, _ in R.batches]
        assert names == ["tracker-look"] + ["tracker-name-box", "tracker-address", "tracker-escape"] * B.NAME_BOX_TRIES
        assert R.batches[-1][1][0] == {"action": "key", "key": "escape"}
        assert not any(s.get("key") == "enter" for _, steps in R.batches for s in steps)


def test_keys_that_missed_the_name_box_once_are_escaped_and_it_is_tried_again(tmp_path):
    # 11/12: right after the tab switch the clicks didn't reach the Name Box and the address went nowhere; the second
    # try, with the cursor in it, went in and the row went on
    for first in ("nowhere", "cell"):
        R = _Walk(str(tmp_path), [_sheet()], typed_in=[first, "name"])
        assert B.tracker_rows(R, [TRIP], "ACME_DH", NOW) == (1, "") and len(R.pasted) == 1
        names = [name for name, _ in R.batches]
        assert names[1:6] == ["tracker-name-box", "tracker-address", "tracker-escape", "tracker-name-box", "tracker-address"]


def test_an_escape_that_doesnt_go_says_to_look_at_the_tracker_now(tmp_path):
    R = _Walk(str(tmp_path), [_sheet()], typed_in="cell", fail="escape")
    n, why = B.tracker_rows(R, [TRIP], "ACME_DH", NOW)
    assert n == 0 and why.startswith("LOOK AT THE TRACKER NOW") and B.SHEET_TOP in why


def test_the_name_box_is_told_from_a_cell_by_what_changed_on_the_picture():
    for size in ((1910, 915), (1709, 1275)):
        before = _sheet(size=size)
        assert B.in_name_box(before, _sheet(size=size, name=B.SHEET_TOP))                    # the Name Box took it
        assert not B.in_name_box(before, _sheet(size=size, formula=B.SHEET_TOP))             # a cell took it
        assert not B.in_name_box(before, _sheet(size=size, name=B.SHEET_TOP, formula="x"))   # both: never entered
        assert not B.in_name_box(before, _sheet(size=size))                                   # neither


def test_eight_half_typed_rows_of_a_colleagues_are_stepped_over_too(tmp_path):
    # 11/12: eight rows a colleague had started under the last manifest (carrier, cost, name and Y, no manifest yet)
    sheets = [_sheet(filled="CDEG")] + [_sheet(filled="CDEG", above=False) for _ in range(7)] + [_sheet(above=False)]
    R = _Walk(str(tmp_path), sheets)
    assert B.tracker_rows(R, [TRIP], "ACME_DH", NOW) == (1, "") and len(R.pasted) == 1
    assert [n for n, _ in R.batches].count("tracker-row") == 9
    R = _Walk(str(tmp_path), [_sheet(filled="CDE")] + [_sheet(filled="CDE", above=False) for _ in range(B.HALF_TYPED + 1)])
    n, why = B.tracker_rows(R, [TRIP], "ACME_DH", NOW)
    assert n == 0 and R.pasted == [] and why == "no empty row where one should be"      # never pasted over one


def test_a_colleagues_half_typed_rows_under_the_last_manifest_are_stepped_over(tmp_path):
    # under the last manifest: two rows a colleague started (no manifest yet), then the empty one - no manifest above it
    R = _Walk(str(tmp_path), [_sheet(filled="CDE"), _sheet(filled="CDE", above=False), _sheet(above=False)])
    assert B.tracker_rows(R, [TRIP], "ACME_DH", NOW) == (1, "") and len(R.pasted) == 1
    assert [n for n, _ in R.batches].count("tracker-row") == 3


def test_an_empty_row_straight_under_no_manifest_is_never_pasted_on(tmp_path):
    R = _Walk(str(tmp_path), [_sheet(above=False)] * B.ROW_TRIES)
    n, why = B.tracker_rows(R, [TRIP], "ACME_DH", NOW)
    assert n == 0 and R.pasted == []
    assert why == "couldn't be sure of the cursor on the tracker (no manifest showed above the row it stopped on)"


def test_a_sheet_still_on_its_way_up_is_waited_for(tmp_path):
    # 15/12: looked at once, under a second after the keys, the sheet was still at its last row - no manifest above it -
    # and Book gave the row up. The booking and the site's email had gone through; the row went on by hand
    end = _sheet(above=False, gutter=103)                                   # row 1048576: nothing above, seven digits wide
    R = _Walk(str(tmp_path), [end], again=[end, end, _sheet(), _sheet()])
    assert B.tracker_rows(R, [TRIP], "ACME_DH", NOW) == (1, "") and len(R.pasted) == 1
    assert [n for n, _ in R.batches].count("tracker-row") == 1              # the keys once: the rest only looking


def test_keys_the_sheet_never_took_are_gone_through_once_more(tmp_path):
    end = _sheet(above=False)
    R = _Walk(str(tmp_path), [end, _sheet()])                               # still at the end after every look, then there
    assert B.tracker_rows(R, [TRIP], "ACME_DH", NOW) == (1, "") and len(R.pasted) == 1
    names = [n for n, _ in R.batches]
    assert names.count("tracker-row") == 2 and names.count("tracker-address") == 2
    assert names.count("tracker-row-again") == (B.ROW_LOOKS - 1) + 1


def test_a_row_caught_on_the_move_is_not_trusted(tmp_path):
    # Ctrl+Up has landed on the last manifest and Down hasn't gone in yet: that row isn't blank, and stepping down from it
    # would have left a gap. Two looks running have to agree
    moving = _sheet(row_top=700, row_bottom=724, filled="BCDEG")
    R = _Walk(str(tmp_path), [moving], again=[_sheet(), _sheet()])
    assert B.tracker_rows(R, [TRIP], "ACME_DH", NOW) == (1, "") and len(R.pasted) == 1
    assert [n for n, _ in R.batches].count("tracker-row") == 1              # no step down of its own


def test_a_cursor_that_cant_be_found_says_so(tmp_path):
    R = _Walk(str(tmp_path), [_sheet(picked_head=False)] * B.ROW_TRIES)
    n, why = B.tracker_rows(R, [TRIP], "ACME_DH", NOW)
    assert n == 0 and R.pasted == [] and "didn't show it on one cell of column B" in why


def test_urgent_is_collecting_today_or_tomorrow_morning():
    assert B.is_urgent("02/11/26 16:00", NOW) is True
    assert B.is_urgent("03/11/26 11:59", NOW) is True
    assert B.is_urgent("03/11/26 12:00", NOW) is False
    assert B.is_urgent("04/11/26 08:00", NOW) is False
    assert B.is_urgent("", NOW) is False


def test_an_update_or_booking_item_on_the_to_do_stops_it_a_note_doesnt():
    items = [{"kind": "note", "orders": ["9100001"], "what": "Add a note"},
             {"kind": "update", "orders": ["9100002"], "what": "Update 9100002"},
             {"kind": "booking", "orders": ["9100003-1-1"], "what": "Add NIGHT before it's booked"}]
    assert B.owed_first(["9100001"], items) == []
    assert [i["what"] for i in B.owed_first(["9100002-1-1"], items)] == ["Update 9100002"]
    assert [i["what"] for i in B.owed_first(["9100003"], items)] == ["Add NIGHT before it's booked"]
    assert B.owed_first(["9100009"], items) == []


def test_a_services_reminder_goes_on_before_the_booking_by_the_run_not_left_to_him(monkeypatch):
    import ctms_run
    night = {"id": "t1", "kind": "other", "source": "services", "orders": ["9100004"],
             "what": "Add NIGHT before it's booked (deliver Thu 12/11 23:00)"}
    hand = {"id": "t2", "kind": "other", "orders": ["9100004"], "what": "Ring the site"}
    assert B.owed_first(["9100004-1-1"], [night, hand]) == [night]          # a hand-written "other" doesn't hold it
    ran = []
    monkeypatch.setattr(ctms_run, "run", lambda ids: ran.append(ids) or {"ok": True, "said": "1 of 1 done in CTMS"})
    ok, said = B.run_owed([night])
    assert ok and ran == [["t1"]] and "went on first" in said
    upd = {"id": "t3", "kind": "update", "orders": ["9100004"], "what": "Update 9100004"}
    ok, said = B.run_owed([upd, night, dict(hand, kind="booking")])
    assert not ok and said.startswith("Ring the site") and "isn't something Book can type" in said


def test_a_haulier_is_never_taken_for_the_site_on_a_mail_with_the_order_in_its_subject():
    site = "9100001 example yard en1 1aa"
    args = dict(orders=["9100001"], site_topic=site, contact="site@example.net", not_site={"ops@acme-haulage.example"})
    assert B.site_rank("RE: 9100001 Example Yard EN1 1AA", {"site@example.net"}, **args) == 2
    assert B.site_rank("RE: 9100001 Other words", {"site@example.net"}, **args) == 1          # only the contact says so
    assert B.site_rank("9100001 Delivery", {"ops@acme-haulage.example"}, **args) == 0         # a cover request
    assert B.site_rank("9100001 Delivery", {"someone@else.example"}, **args) == 0
    assert B.site_rank("9100001 Yard - alternative contact needed", {"site@example.net"}, **args) == 0
    assert B.site_rank("RE: other words", {"x@y.example"}, orders=["9100001"], site_topic=site, contact="site@example.net",
                       conv="C1", thread_conv="C1") == 2                                      # our first email's own thread


def test_the_site_email_is_his_wording_with_the_window_and_no_price():
    rec = {"details": {"time": {"earliest": "08:00", "latest": "12:00"}}}
    text = B.words("Sam", "ACME_DH", "Acme Haulage", "06/11/2026", [TRIP], rec)
    assert "Hi Sam," in text and "This order has been arranged with Acme Haulage for Friday 06/11/2026" in text
    assert "Thanks. This order" in B.words("Sam", "ACME_DH", "Acme Haulage", "06/11/2026", [TRIP], rec, thanks=True)
    assert "delivering between 08:30 and 12:00" in text and "Here is the ref number MAN-01000001" in text
    assert "450" not in text


def test_our_own_fleet_and_several_lorries_read_as_he_writes_them():
    rec = {"details": {"time": {"earliest": "08:30"}}}
    two = [TRIP, dict(TRIP, manifest="MAN-01000002")]
    text = B.words("", "DHL_NOC", "DHL NOC", "06/11/2026", two, rec)
    assert "Hi there," in text and "our own DHL fleet" in text and "delivering from 08:30" in text
    assert "It will come on two lorries. Here are the ref numbers: MAN-01000001 and MAN-01000002" in text


def test_a_reply_greets_the_name_the_order_has_for_its_contact_never_himself():
    rec = {"to": "christopher.j@example.net", "name": "Chris"}
    assert B.greeting("Christopher J", "Christopher.J@example.net", rec) == "Chris"     # theirs: as he knows them
    assert B.greeting("Delali Opoku", "/O=EXCHANGELABS/CN=X", rec) == "Chris"           # the newest mail is his own
    assert B.greeting("Ray Ellis", "ray@example.net", rec) == "Ray"                     # a colleague answered
    assert B.greeting("Delali Opoku", "/O=EXCHANGELABS/CN=X", {"to": "x@example.net"}) == ""


def test_a_reply_has_to_reach_the_contact():
    assert B.reaches(["sam.smith@example.net", "other@example.net"], "Sam.Smith@example.net")
    assert B.reaches(["sam.smith3@example.net"], "sam.smith@example.net")                 # the order's is a letter out
    assert not B.reaches(["materials.team@example.net"], "sam.smith@example.net")
    assert B.reaches(["anyone@example.net"], "")


def test_ourselves_and_the_dhl_road_mailbox_never_stay_on_a_site_email():
    assert B.left_off_site("me@example.net", "me@example.net")
    assert B.left_off_site("dhlroad@example.net", "me@example.net")
    assert B.left_off_site("zx-dhlroad", "me@example.net")
    assert not B.left_off_site("site@example.net", "me@example.net")


def test_a_forwarded_request_finds_its_contact_in_the_chain_it_quotes():
    chain = ("From: Sam Jones <Sam.Jones@example.net>\r\nTo: Pat Lee ((She,Her)) <Pat.Lee@example.net <mailto:Pat.Lee@example.net> >; "
             "Team <team@example.net>\r\nCc: Christopher Doe <Christopher.Doe@example.net>\r\n")
    assert B.address_in_text(chain, ["chris", "doe"]) == "christopher.doe@example.net"     # he's known by the short name
    assert B.address_in_text(chain, ["pat", "lee"]) == "pat.lee@example.net"
    assert B.address_in_text(chain, ["alex", "doe"]) == ""


def test_parcel_pass_gets_the_manifest_and_the_job_and_is_never_asked_for_an_eta():
    rec = {"site": "Example Depot", "postcode": "EN1 1AA", "collection_site": "Example Store", "collection_pc": "EN2 2BB",
           "details": {"time": {"latest": "14:00"}, "collection_time": {"latest": "08:30"},
                       "contact": {"name": "Sam Jones", "phone": "07700 900000"}}}
    trip = dict(TRIP, collect="06/11/26 07:30", deliver="07/11/26 13:00")
    text = B.pass_words("Pat", [trip], rec)
    assert "Hi Pat," in text and "Here's the manifest number: MAN-01000001" in text
    assert "Collection: Friday 06/11/2026 between 07:30 and 08:30, Example Store EN2 2BB" in text
    assert "Delivery: Saturday 07/11/2026 between 13:00 and 14:00, Example Depot EN1 1AA" in text
    assert "Site contact: Sam Jones 07700 900000" in text
    assert "ETA" not in text


def test_the_checks_on_parcel_pass_s_email_before_it_goes():
    good = ["nr@passlogistics.co.uk"]
    assert B.pass_checks("Here's the manifest number: MAN-01000001", [TRIP], good) == []
    assert B.pass_checks("MAN-01000001", [TRIP], ["site@example.net"])
    assert B.pass_checks("nothing", [TRIP], good)
    assert B.pass_checks("MAN-01000001 send me the ETA", [TRIP], good)
    assert B.pass_greeting("Pat Smith") == "Pat" and B.pass_greeting("NR") == ""


def test_who_is_greeted():
    assert B.first_name("Blake, Steven") == "Steven"
    assert B.first_name("Steven Blake") == "Steven"
    assert B.first_name("") == ""
    assert B.first_name("07700 900000") == ""


def test_the_checks_on_a_site_email_before_it_goes():
    ok = "Hi Sam, Here is the ref number MAN-01000001"
    assert B.checks(ok, [TRIP], ["site@example.net"], {"ops@acme-haulage.example"}) == []
    assert "nobody to send it to" in B.checks(ok, [TRIP], [], set())
    assert "a haulier is on it" in B.checks(ok, [TRIP], ["ops@acme-haulage.example"], {"ops@acme-haulage.example"})
    assert any("missing" in x for x in B.checks("Hi Sam", [TRIP], ["a@b.example"], set()))
    assert "a price slipped in" in B.checks(ok + " £450", [TRIP], ["a@b.example"], set())


def test_a_haulier_is_booked_under_its_digihaul_code_where_ctms_has_one():
    codes = ["ACME", "ACME_DH", "BRAVO", "CHARLIE_T_DH", "DELTA", "DELTA_HAUL_DH", "ECHO"]
    assert carriers.match("ACME", codes) == "ACME_DH"
    assert carriers.match("C_HARLIE_T", codes) == "CHARLIE_T_DH"          # however the list punctuates it
    assert carriers.match("BRAVO", codes) == "BRAVO"                      # no DigiHaul one
    assert carriers.match("DELTA_HAUL", codes) == "DELTA_HAUL_DH"
    assert carriers.match("ECHO", codes) == "ECHO"
    assert carriers.match("", codes) == "" and carriers.match("NOBODY", codes) == ""


def test_his_map_comes_first_then_the_match_then_what_the_contact_list_has():
    data = {"codes": ["ACME_DH"], "book": {"Foxtrot Ltd": "FOX_DH"}}
    assert carriers.book_code({"name": "Foxtrot Ltd", "ctms": "FOXTROT"}, data) == "FOX_DH"
    assert carriers.book_code({"name": "Acme Haulage", "ctms": "ACME"}, data) == "ACME_DH"
    assert carriers.book_code({"name": "Golf", "ctms": "GOLF"}, data) == "GOLF"
    assert carriers.book_code({"name": "Hotel"}, data) == ""


def test_a_dts_booking_email_goes_to_whoever_booked_it_in_on_its_form():
    """His 26/11 (a supplier's DTS sent on to us by a colleague): "you just contact these people that has been booked in"
    - the form's raised-by, never whoever forwarded it. An ad hoc keeps its delivery contact first, as before."""
    import types
    ours = "me@example.net"
    fwd = types.SimpleNamespace(SenderEmailAddress="jo.forwarder@example.org", SenderName="Jo Forwarder", Sender=None,
                                Body="Please can you sort this")
    dts = {"kind": "dts", "details": {"contact": {"name": "Ian Site"}}}
    raised = ["orders@supplier.example.com"]
    assert B.oneoff_to(dts, {}, None, raised, ours) == ("orders@supplier.example.com", "")
    assert B.oneoff_to(dts, {}, fwd, raised, ours)[0] == "orders@supplier.example.com"
    assert B.oneoff_to(dts, {"site_to": "chosen@example.com"}, fwd, raised, ours)[0] == "chosen@example.com"
    assert B.oneoff_to(dts, {}, None, [ours, "noreply@example.com"], ours) == ("", "")
    adhoc = {"kind": "adhoc", "details": {"contact": {"name": "Robin Field"}}}
    assert B.oneoff_to(adhoc, {}, None, ["sam.asker@example.net", "robin.field@site.example.com"], ours) == \
        ("robin.field@site.example.com", "Robin")
    assert B.oneoff_to(adhoc, {}, None, ["sam.asker@example.net"], ours) == ("sam.asker@example.net", "")


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-q"]))


def test_the_well_is_filtered_on_the_delivery_ends_region():
    # his 09/11: Book puts Order Filters on the order's region before it looks for the order
    import book_run as BR
    assert BR.region_for("LU2 9PW") == "R4" and BR.region_for("DN16 1BP") == "R2" and BR.region_for("") == ""


def test_loose_ballast_and_stoneblowers_are_looked_for_on_strategy_4():
    # his 16/11: loose ballast is on Strategy 4, the same as stoneblowers
    import book_run as BR
    assert BR.strategy_for({"materials": "40x loose ballast"}) == "Strategy 4 - Tippers"
    assert BR.strategy_for({"materials": "ballast", "product_codes": ["0057/100500/001"]}) == "Strategy 4 - Tippers"
    assert BR.strategy_for({"materials": "20x stoneblower stone"}) == "Strategy 4 - Tippers"
    assert BR.strategy_for({"materials": "80x ballast", "product_codes": ["0057/100500/002"]}) == ""   # bags
    assert BR.strategy_for({"materials": "37x rails"}) == "" and BR.strategy_for(None) == ""


def test_with_nobody_on_the_request_to_email_whoever_asked_for_it_is_told():
    """His 24/11 (an RDA order): our own forward of DHL Road's copy, the contact only a name and a phone - the person who
    wrote the request gets the confirmation; never us, DHL Road or a no-reply portal, nor a colleague who only sent it on."""
    import types
    ours = "me@example.net"
    me = types.SimpleNamespace(GetExchangeUser=lambda: types.SimpleNamespace(PrimarySmtpAddress=ours))
    own_forward = types.SimpleNamespace(
        SenderEmailAddress="/o=ExchangeLabs/ou=Exchange/cn=Recipients/cn=me", SenderName="Pat Planner", Sender=me,
        Body=("OFFICIAL\r\nFrom: Sam Asker (Example Co) <sam.asker@example.net> On Behalf Of Transport Projects\r\n"
              "Sent: 24 November 2026 11:52\r\nTo: ZX-DHLRoad <DHLRoad@example.org>\r\nCc: Orders <orders@example.org>\r\n"))
    assert B.requester(own_forward, ours) == ("sam.asker@example.net", "Sam Asker (Example Co)")
    assert B.first_name("Sam Asker (Example Co)") == "Sam"
    sent_on = types.SimpleNamespace(
        SenderEmailAddress="jo.colleague@example.org", SenderName="Jo Colleague", Sender=None,
        Body=("Please can you plan\r\nFrom: Jo Colleague <jo.colleague@example.org> On Behalf Of ZX-DHLRoad\r\n"
              "From: Robin Field <robin.field@example.org>\r\nSent: 16 November 2026 09:58\r\n"
              "To: ZX-DHLRoad <DHLRoad@example.org>\r\n"))
    assert B.requester(sent_on, ours)[0] == "robin.field@example.org"          # who wrote it, not who sent it on
    direct = types.SimpleNamespace(SenderEmailAddress="robin.field@example.org", SenderName="Robin Field", Sender=None,
                                   Body="Hi, can you collect a pallet please")
    assert B.requester(direct, ours) == ("robin.field@example.org", "Robin Field")
    portal = types.SimpleNamespace(SenderEmailAddress="", SenderName="", Sender=None,
                                   Body="From: ZX-DHLRoad <DHLRoad@example.org>\r\nFrom: Portal <noreply@service-now.com>\r\n")
    assert B.requester(portal, ours) == ("", "")


def test_the_journal_keeps_the_record_so_what_follows_a_booking_still_knows_the_request(tmp_path):
    """An ad hoc leaves the map once booked: the journal's own copy of the record is what the site email reads then."""
    import book_journal as J
    path = str(tmp_path / "journal.json")
    rec = {"id": "adhoc|9100001|1", "kind": "adhoc", "mail": {"entryid": "E1"}, "details": {"contact": {"name": "Sam"}}}
    e = J.asking({"orders": ["9100001"], "date": "26/11/2026", "carrier": "PASS_DH", "record": rec["id"],
                  "record_copy": rec}, path=path)
    assert J.get(e["key"], path=path)["record_copy"] == rec


def test_an_ad_hoc_over_four_tonnes_is_on_strategy_6_and_its_upload_names_who_raised_it(tmp_path, monkeypatch):
    """His 24/11: an ad hoc the well's Business Type (left on another strategy) hid, and a site email with no request
    email on the job. Its upload says both: NRADHOC_NS imports on Strategy 6, and sub-ref 1002 names who raised it."""
    import outbox
    order = ["ORDER", "AH1/1/26EXEX", "Exa", "Example Yard"] + [""] * 24 + ["NRADHOC_NS", "", "", "0", "Material x"]
    rows = [order, ["ORD_SUB_REFS", "1002", "sam.asker@example.net;Robin.Field@site.example.com"],
            ["ORD_SUB_REFS", "1003", "100001"], ["ORDER", "AH2/1/26EXEX", "Other"] + [""] * 25 + ["NRADHOC"],
            ["ORD_SUB_REFS", "1002", "someone.else@example.net"]]
    (tmp_path / "up.csv").write_text("\n".join(",".join(r) for r in rows) + "\n", encoding="utf-8")
    monkeypatch.setattr(outbox, "path", lambda name: str(tmp_path / name))
    rec = {"orders": ["AH1/1/26EXEX"], "csv": "up.csv"}
    assert B.upload_account(rec) == "NRADHOC_NS" and B.strategy_for(rec) == "Strategy 6 - Ad-Hoc/Projects"
    assert B.raised_by(rec) == ["sam.asker@example.net", "robin.field@site.example.com"]     # its own rows only
    assert B.contact_in(B.raised_by(rec), "Robin Field") == "robin.field@site.example.com"
    assert B.contact_in(B.raised_by(rec), "Jo Colleague") == ""
    other = {"orders": ["AH2/1/26EXEX"], "csv": "up.csv"}
    assert B.strategy_for(other) == "" and B.raised_by(other) == ["someone.else@example.net"]
    assert B.strategy_for({"orders": ["X"], "csv": "missing.csv"}) == "" and B.raised_by({}) == []


def test_an_order_whose_strategy_the_toolkit_cant_tell_has_it_read_off_its_card():
    """His 24/11 "the book button has a gap with not checking the strategy types": the card's Business Type, read by
    the routes' order-read; a bare order number opens its first line; nothing readable is ""."""
    import json as _json
    import types
    said = []

    def run(args, **kw):
        ref = args[-1]
        said.append(ref)
        if ref == "9100001":
            out = 'no line 9100001 in Order Summary (lines found: 9100001-1-1, 9100001-2-1)\nROUTE_RESULT {"ok": false}'
        elif ref in ("9100001-1-1", "AH1/12/26EXEX"):
            out = "ROUTE_RESULT " + _json.dumps({"order": {"business_type": "Strategy 10 - Non NR"}, "ok": True})
        else:
            out = "it fell over"
        return types.SimpleNamespace(stdout=out, returncode=0)

    assert B.order_strategy("AH1/12/26EXEX", run=run) == "Strategy 10 - Non NR" and said == ["AH1/12/26EXEX"]
    said.clear()
    assert B.order_strategy("9100001", run=run) == "Strategy 10 - Non NR" and said == ["9100001", "9100001-1-1"]
    assert B.order_strategy("9100009", run=run) == ""


class _Bar(_Walk):
    """Edge's yellow sign-in bar across the top of the sheet until its X is clicked (14/12) - 43 px in from the window's right
    edge, whatever its width. size: the window's."""

    def __init__(self, out, sheets, stays=False, size=(1910, 915), **kw):
        super().__init__(out, sheets, **kw)
        self.bar, self.stays, self.size = True, stays, size

    def send_batch(self, name, steps):
        if any(s.get("px") == [self.size[0] - 43, 258] for s in steps) and not self.stays:
            self.bar = False
        got = super().send_batch(name, steps)
        if name in ("tracker-look", "tracker-bar"):
            _sheet(size=self.size).save(os.path.join(self.OUT, "latest.png"))
        if self.bar and name in ("tracker-look", "tracker-bar"):
            im = Image.open(os.path.join(self.OUT, "latest.png")).convert("RGB")
            ImageDraw.Draw(im).rectangle((0, 238, im.size[0], 277), fill=B.SIGNIN_BAR)
            im.save(os.path.join(self.OUT, "latest.png"))
        return got


def test_edges_yellow_sign_in_bar_is_closed_before_the_name_box_is_clicked(tmp_path):
    # 14/12: after a browser restart Edge's "Sign in to Microsoft 365" bar pushed the Name Box down - a click where it
    # always is hit the bar and the address went into the selected cell (Escape put it back)
    R = _Bar(str(tmp_path), [_sheet()])
    assert B.tracker_rows(R, [TRIP], "ACME_DH", NOW) == (1, "") and len(R.pasted) == 1
    assert [n for n, _ in R.batches][:3] == ["tracker-look", "tracker-bar", "tracker-name-box"]
    assert R.batches[1][1][0] == {"action": "click", "px": [1867, 258]}
    # one that won't close: nothing clicked on the sheet, nothing typed
    R = _Bar(str(tmp_path), [_sheet()], stays=True)
    n, why = B.tracker_rows(R, [TRIP], "ACME_DH", NOW)
    assert n == 0 and R.pasted == [] and "Sign in to Microsoft 365" in why and "nothing written" in why
    assert [n for n, _ in R.batches] == ["tracker-look", "tracker-bar"]


def test_the_bars_x_is_found_from_the_windows_right_edge(tmp_path):
    # 15/12: the window was 1709 wide, the X at 1666 - and the click set for the wide one went off its edge
    R = _Bar(str(tmp_path), [_sheet()], size=(1709, 1275))
    assert B.tracker_rows(R, [TRIP], "ACME_DH", NOW) == (1, "")
    assert dict(R.batches)["tracker-bar"][0] == {"action": "click", "px": [1666, 258]}


def test_a_sheet_with_no_sign_in_bar_is_not_taken_for_one():
    assert not B.signin_bar(_sheet()) and not B.signin_bar(_sheet(wide=False))
    im = _sheet()
    ImageDraw.Draw(im).rectangle((0, 238, im.size[0], 277), fill=B.SIGNIN_BAR)
    assert B.signin_bar(im)
