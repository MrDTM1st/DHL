"""One line going on several vehicles: Book fills each to the most it carries before the next one is used - his 31/10, and again
15/12 "the script should be split to max vehicle weight", on 150 t of loose ballast CTMS had split as seven of 18 and a 24 (its
Split Orders rounds every part down and puts what's left over on one). Where a vehicle's maximum isn't known, or he says
Split equally, the quantity is shared out evenly instead. Made-up orders.

    python -m pytest -q tests/test_split_loads.py
"""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "work_pc"))
import book_run as R  # noqa: E402
import ctms_book as CB  # noqa: E402
from test_ballast_loads import A, LOADS, StatusR, Stubbed, pressed  # noqa: E402,F401

T = "NR_R_TIP26_8"
REF = "9100001-1-1"


# -- each vehicle to its maximum
@pytest.mark.parametrize("total, kg, most, loads", [
    (150, "150000", 21000, [21] * 7 + [3]),            # his case: 150 t on tippers of 21
    ("60.000", "60,000.00", 21000, [21, 21, 18]),      # as CTMS writes them
    (42, 42000, 21000, [21, 21]),
    (218, 68016, 25500, [81, 81, 56]),                 # sleepers of 312 kg on an artic with no crane
    (10, 10000, 21000, [10]),
])
def test_each_vehicle_is_filled_to_the_most_it_carries_before_the_next(total, kg, most, loads):
    plan = CB.full_loads(total, kg, T, most)
    assert [q for q, _ in plan] == loads and {t for _, t in plan} == {T} and sum(loads) == CB.whole(total)


@pytest.mark.parametrize("total, kg, most", [
    (150, "", 21000), (150, 0, 21000), ("", 150000, 21000), (150, 150000, None), (150, "abc", 21000),
    (2, 60000, 21000),                                 # one of them alone is over it
])
def test_no_loads_are_made_up_when_something_isnt_known(total, kg, most):
    assert CB.full_loads(total, kg, T, most) is None


# -- or shared out evenly
@pytest.mark.parametrize("total, vehicles, loads", [
    (150, 8, [19] * 6 + [18] * 2), (7, 2, [4, 3]), (100, 6, [17] * 4 + [16] * 2), ("1,000", 3, [334, 333, 333]),
])
def test_an_even_share_never_leaves_the_remainder_on_one_vehicle(total, vehicles, loads):
    plan = CB.even_loads(total, vehicles, T)
    assert [q for q, _ in plan] == loads and sum(loads) == CB.whole(total) and max(loads) - min(loads) == 1


@pytest.mark.parametrize("total, vehicles", [(60, 3), (150, 1), (150, 0), ("", 8), (None, 8), ("18.75", 2), ("abc", 2), (3, 8)])
def test_a_split_ctms_gets_right_or_a_quantity_nobody_knows_is_left_alone(total, vehicles):
    assert CB.even_loads(total, vehicles, T) is None


def test_the_loads_in_a_few_words():
    assert CB.sizes_said(CB.full_loads(150, 150000, T, 21000)) == "7 x 21, 1 x 3"
    assert CB.sizes_said(CB.even_loads(150, 8, T)) == "6 x 19, 2 x 18"


# -- the booking
class Line(Stubbed):
    """The same stand-in with the well's quantity and weight: the line's own, then the parts as CTMS's split leaves them."""

    def __init__(self, dus, kg="", over_on=1, parts=0, dry=False, refs=(REF,)):
        super().__init__(list(refs), dry=dry)
        self.dus, self.kg, self.after = dus, kg, {}
        if parts:
            each = int(float(dus)) // parts
            self.after = {f"{REF}_S{i}": each for i in range(1, parts + 1)}
            self.after[f"{REF}_S{over_on}"] += int(float(dus)) - each * parts

    def lines(self, orders, date):
        return [dict(r, dus=self.dus, weight=self.kg) for r in super().lines(orders, date)]

    def well(self):
        return [{"cust_ref": ref, "dus": str(q)} for ref, q in self.after.items()]

    def prepare_line(self, ref, want=None, reweigh=False):
        self.log.append(("card", ref, want, reweigh))
        return want is not None


def go(job, vehicles, **more):
    job.book(["9100001"], "04/12/2026", "ABCHAULAGE_DH", T, None, vehicles, **more)
    return [x for x in job.log if x[0] == "card"][len(job._lines):]       # the first are the lines, checked before the split


@pytest.mark.parametrize("over_on", [1, 4, 8])            # whichever part CTMS leaves the remainder on
def test_the_parts_are_set_before_any_trip_and_never_take_the_order_over(over_on):
    job = Line("150", "150000", over_on=over_on, parts=8)
    cards = go(job, 8, most_kg=21000)
    assert {ref: want for _, ref, want, _ in cards} == {f"{REF}_S{i}": (21.0 if i < 8 else 3.0) for i in range(1, 9)}
    assert all(reweigh for *_, reweigh in cards)          # CTMS shared the weight evenly, so each is worked out again
    now = dict(job.after)
    for _, ref, want, _ in cards:
        now[ref] = want
        assert sum(now.values()) <= 150
    assert sum(now.values()) == 150
    kinds = [x[0] for x in job.log]
    assert kinds.index("trip") > max(i for i, k in enumerate(kinds) if k == "card") and kinds.count("trip") == 8
    assert "each vehicle filled to its maximum: 7 x 21, 1 x 3" in job.said


def test_too_few_vehicles_for_the_weight_stop_before_anything_is_touched():
    # 15/12: a first press on one vehicle made a trip of all 150 t
    for vehicles in (1, 7):
        job = Line("150", "150000")
        with pytest.raises(CB.Stop, match=rf"needs 8 vehicles \(7 x 21, 1 x 3\), not {vehicles}\. Nothing was booked"):
            go(job, vehicles, most_kg=21000)
        assert job.log == []


def test_one_vehicle_a_shade_over_its_figure_still_goes():
    job = Line("34", "10200")
    go(job, 1, most_kg=10000)
    assert [x[0] for x in job.log] == ["card", "trip"]


def test_an_order_already_split_is_booked_as_it_is():
    refs = [f"{REF}_S{i}" for i in range(1, 9)]
    job = Line("21", "21000", refs=refs)
    assert go(job, 8, most_kg=21000) == []
    assert [x[1] for x in job.log if x[0] == "trip"] == [[r] for r in refs] and not [x for x in job.log if x[0] == "split"]


def test_more_vehicles_than_the_weight_needs_no_figure_or_split_equally_is_an_even_share():
    for vehicles, more, sizes in ((10, {"most_kg": 21000}, [15] * 10), (9, {"most_kg": 21000}, [17] * 6 + [16] * 3),
                                  (8, {}, [19] * 6 + [18] * 2), (8, {"most_kg": 21000, "equal": True}, [19] * 6 + [18] * 2)):
        job = Line("150", "150000", parts=vehicles)
        cards = go(job, vehicles, **more)
        want = [] if len(set(sizes)) == 1 else sorted(sizes)          # 10 x 15: CTMS's own split is right, no card opened
        assert sorted(w for _, _, w, _ in cards) == want, (vehicles, more)
        assert [x[0] for x in job.log].count("trip") == vehicles


def test_the_desks_own_quantity_is_used_when_the_well_shows_none():
    cards = go(Line("", "150000"), 8, qty={"9100001": 150}, most_kg=21000)
    assert sorted(w for _, _, w, _ in cards) == [3.0] + [21.0] * 7


def test_loads_he_gave_win_over_the_maximum():
    job = Stubbed([REF])
    job.book(["9100001"], "04/12/2026", "DHL_NOC", A, None, 2, loads=LOADS, most_kg=25500)
    assert [x[2] for x in job.log if x[0] == "card"][1:] == [10.0, 20.0]


def test_a_dry_run_says_the_loads_and_splits_nothing():
    job = Line("150", "150000", dry=True)
    go(job, 8, most_kg=21000)
    assert f"{REF} would be split into 8, each vehicle filled to its maximum: 7 x 21, 1 x 3: rehearsing one of them" in job.said
    assert [x for x in job.log if x[0] == "split"] == []


# -- the desk: which maximum goes with the booking
def test_the_maximum_is_his_own_figure_and_a_flats_goes_by_its_offloading():
    off = lambda v: {"details": {"offloading": {"value": v}}}  # noqa: E731
    assert R.most_kg(T, {}) == 21000 and R.most_kg(T, off("HIAB")) == 21000
    assert R.most_kg("NR_ARTIC_FL", off("HIAB")) == 20280 and R.most_kg("NR_ARTIC_FL", off("SITE/NONE")) == 25500
    assert R.most_kg("NR_FLAT_RIG", off("HIAB")) == 10000
    for trailer, rec in (("NR_ARTIC_FL", {}), ("NR_ARTIC_FL", off("MOFFETT")), ("NR_FLAT_RIG", off("SITE/NONE")), ("NR_OTHER", {}),
                         ("", {}), ("NR_TRANSIT", off("HIAB"))):
        assert R.most_kg(trailer, rec) is None               # no figure from him: never guessed


def test_book_sends_the_maximum_unless_the_loads_are_given_or_split_equally(pressed, monkeypatch):  # noqa: F811
    monkeypatch.setattr(R, "record_of", lambda ident: {"id": ident, "orders": ["9100001"], "materials": "150x loose ballast",
                                                       "loose_ballast": True, "postcode": "EX1 1AA"})
    job = dict(pressed, carrier="ABCHAULAGE_DH", trailer=T, vehicles=8)
    desk = StatusR("4")
    R.book(dict(job), R=desk)
    assert desk.asked[0][1]["most_kg"] == 21000 and "loads" not in desk.asked[0][1] and "equal" not in desk.asked[0][1]
    desk = StatusR("4")
    R.book(dict(job, equal=True, date="05/12/2026"), R=desk)
    assert "most_kg" not in desk.asked[0][1] and desk.asked[0][1]["equal"] is True
