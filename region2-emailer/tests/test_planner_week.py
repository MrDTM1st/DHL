"""His week off the Transport Planners sheet: every cell with his name is a duty that day, partners and notes kept,
his region and Serviceable Materials never listed; the newest version of each week's sheet is found wherever its
mail was filed. Made-up names only.

    python tests/test_planner_week.py
"""
import json
import os
import shutil
import sys
import tempfile
from datetime import date, datetime, time, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import planner_week as W  # noqa: E402

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
ROWS = [
    ["w/c 2nd November", datetime(2026, 10, 2), None, None, None, None],     # the sheet's own dates can be wrong
    [None] + DAYS,
    ["Road 06:30 to 09:00", "Sam", "Sam", "Jo", "Jo", "Jo"],
    ["Road 15:00 to 17:30", "Delali", "Kim", "Jo", "Kim", "Pat"],
    [None],
    ["Regional Planning"] + DAYS + [None, "Kim", 3],                        # a side table beside the days
    ["Region 1 - Flats & HIABS", "Pat", "Pat", "Pat", "Pat", "Pat", None, "Delali", 4],
    ["Region 2 - Flats & HIABS"] + ["Delali"] * 5,
    ["Projects"] + DAYS,
    ["Electrification", "Kim (Emergencies Only)", "Jo", "Jo", "Jo", "Delali (Emergencies Only)"],
    ["S&C", "Sam / Delali", "Sam / Kim", None, None, None],
    ["AD HOC"] + DAYS,
    ["Stoneblower", "Kim", "Delali", "Delali", "Jo", "Kim"],
    ["Media Sets", "Pat", "Pat", "Pat", "Pat", "Pat"],
    ["Reports"] + DAYS,
    ["Rail Plan Update (Current week)", "Jo", "Delali", "Sam", "Kim", "Jo"],
    ["Rail Plan Update (Following week)", None, None, None, "Delali", "Pat"],
    ["Uploads:"] + DAYS,
    ["Serviceable Materials"] + ["Delali"] * 5,
    ["HR"] + DAYS,
    [None, "Sam & Kim Off", "Kim Off", None, None, "Delali / Pat Off"],
    ["On call", "Pat", "Pat", "Pat", "Pat", "Delali"],
]


def _book(path, rows=ROWS):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Main"
    for r in rows:
        ws.append(r)
    wb.create_sheet("Shift Patterns").append(["Delali", "Region 2"])        # other tabs are never read
    wb.save(path)


def _shifts(path, rows=ROWS, who="Sam"):
    """A sheet with a Shift Patterns tab like the team's (05/12): a legend, his row with times and fills."""
    import openpyxl
    from openpyxl.styles import PatternFill
    from openpyxl.styles.colors import Color
    from openpyxl.styles.fills import GradientFill, Stop
    blue = PatternFill("solid", fgColor=Color(theme=3, tint=0.4))
    red = PatternFill("solid", fgColor="FFFF0000")
    green = PatternFill("solid", fgColor="FF92D050")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Main"
    for r in rows:
        ws.append(r)
    for title, cells in (("Shift Patterns", [time(8, 0), "H", "H", time(8, 0), time(9, 0)]),
                         ("Shift Patterns wk2", [time(9, 0), "09:00 / HD", "BH", time(6, 30), "07:30 - 12:30"])):
        sp = wb.create_sheet(title)
        sp.append(["2nd November"])
        sp.append(["Planner"] + DAYS + [None, "Shifts", "09:00-17:30"])
        sp.append(["Kim", time(9, 0), time(9, 0), time(9, 0), time(9, 0), time(9, 0)])
        sp.append([who] + cells)
        sp["H6"], sp["H7"] = "Office", "Early"
        sp["I6"].fill, sp["I7"].fill = blue, green
    ws1, ws2 = wb["Shift Patterns"], wb["Shift Patterns wk2"]
    ws1["B4"].fill, ws1["C4"].fill, ws1["D4"].fill = blue, red, red
    ws2["C4"].fill = GradientFill(stop=[Stop("FFFF0000", 0), Stop("FFFFFFFF", 1)])
    ws2["D4"].fill, ws2["E4"].fill = red, green
    wb.save(path)


def test_where_he_works_and_his_hours_come_off_the_shift_patterns_tab():
    # his 05/12: white = home, red = holiday, blue = office; 9 -> 17:30, 8 -> 16:30
    tmp = tempfile.mkdtemp(prefix="planner-test-")
    try:
        path = os.path.join(tmp, "Transport Planners wc 02.11.26 v1.xlsx")
        _shifts(path)
        got = W.shift_weeks(path, date(2026, 11, 2), me="Sam")
        assert sorted(got) == ["02/11/2026", "09/11/2026"]
        wk1 = got["02/11/2026"]
        assert wk1["monday"] == {"where": "office", "start": "08:00", "end": "16:30", "note": ""}
        assert wk1["tuesday"] == wk1["wednesday"] == {"where": "holiday", "start": "", "end": "", "note": ""}
        assert wk1["thursday"] == {"where": "home", "start": "08:00", "end": "16:30", "note": ""}
        assert wk1["friday"] == {"where": "home", "start": "09:00", "end": "17:30", "note": ""}
        wk2 = got["09/11/2026"]
        assert wk2["tuesday"] == {"where": "home", "start": "09:00", "end": "", "note": "half day"}   # red + white
        assert wk2["wednesday"] == {"where": "holiday", "start": "", "end": "", "note": "Bank holiday"}
        assert wk2["thursday"] == {"where": "", "start": "06:30", "end": "15:00", "note": "early shift"}
        assert wk2["friday"]["start"] == "07:30" and wk2["friday"]["end"] == "12:30"            # its own end
        wk = W.read(path, me="Sam")
        assert wk["days"][0]["shift"]["where"] == "office" and "09/11/2026" in wk["later"]
        assert "[Office 08:00-16:30]" in W.say(wk) and "[Holiday]" in W.say(wk)
        assert W.shift_weeks(path, date(2026, 11, 2), me="Nobody") == {}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_next_weeks_shifts_show_before_its_sheet_is_out():
    inbox = _Folder("Inbox", [_Mail(1, ["Transport Planners wc 02.11.26 v1.xlsx"])])
    tmp = tempfile.mkdtemp(prefix="planner-test-")
    keep = sys.modules.get("build_drafts"), W.HERE, W.PATH, _Att.SaveAsFile
    _stub_build_drafts(inbox)
    _Att.SaveAsFile = lambda self, path: _shifts(path, who=W.ME)
    W.HERE, W.PATH = tmp, os.path.join(tmp, "_planner_week.json")
    try:
        out = W.refresh(None, today=date(2026, 11, 3))
        assert [(w["wc"], w.get("shifts_only", False)) for w in out["weeks"]] == [("02/11/2026", False),
                                                                                 ("09/11/2026", True)]
        nxt = out["weeks"][1]["days"]
        assert nxt[0]["date"] == "09/11/2026" and nxt[0]["duties"] == [] and nxt[0]["shift"]["start"] == "09:00"
        assert "later" not in out["weeks"][0]
    finally:
        if keep[0] is None:
            sys.modules.pop("build_drafts", None)
        else:
            sys.modules["build_drafts"] = keep[0]
        W.HERE, W.PATH, _Att.SaveAsFile = keep[1], keep[2], keep[3]
        shutil.rmtree(tmp, ignore_errors=True)


def test_the_week_and_version_come_from_the_file_name():
    assert W.week_of("Transport Planners wc 02.11.26 v2.xlsx") == (date(2026, 11, 2), 2)
    assert W.week_of("Transport Planners wc 28.09.26 v1.xlsx") == (date(2026, 9, 28), 1)
    assert W.week_of("Transport Planner wc 2.11.2026.xlsx") == (date(2026, 11, 2), 1)
    assert W.week_of("Transport Planners wc 31.02.26 v1.xlsx") is None and W.week_of("Rota.xlsx") is None


def test_every_cell_with_his_name_is_his_duty_and_his_region_never_is():
    got = W.duties(ROWS)
    what = {d: [x["what"] for x in got.get(d.lower(), [])] for d in DAYS}
    assert what == {
        "Monday": ["Road 15:00 to 17:30", "S&C"],
        "Tuesday": ["Stoneblower", "Rail Plan Update (Current week)"],
        "Wednesday": ["Stoneblower"],
        "Thursday": ["Rail Plan Update (Following week)"],
        "Friday": ["Electrification", "Delali / Pat Off", "On call"],
    }, what
    snc = got["monday"][1]
    assert snc["with"] == ["Sam"] and snc["section"] == "Projects"
    assert got["friday"][0]["note"] == "(Emergencies Only)"
    assert got["tuesday"][0]["section"] == "AD HOC"


def test_a_sheet_reads_into_dated_days_monday_to_friday():
    tmp = tempfile.mkdtemp(prefix="planner-test-")
    try:
        path = os.path.join(tmp, "Transport Planners wc 02.11.26 v2.xlsx")
        _book(path)
        wk = W.read(path)
        assert wk["wc"] == "02/11/2026" and wk["version"] == 2
        assert [(d["day"], d["date"]) for d in wk["days"]] == [
            ("Monday", "02/11/2026"), ("Tuesday", "03/11/2026"), ("Wednesday", "04/11/2026"),
            ("Thursday", "05/11/2026"), ("Friday", "06/11/2026")]
        assert "Delali" not in W.say(wk).split("\n", 1)[1].replace("Delali / Pat Off", "")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_weeks_already_over_are_left_off_the_card():
    tmp = tempfile.mkdtemp(prefix="planner-test-")
    keep = W.PATH
    W.PATH = os.path.join(tmp, "_planner_week.json")
    try:
        with open(W.PATH, "w", encoding="utf-8") as f:
            json.dump({"at": "x", "weeks": [{"wc": "26/10/2026", "days": []}, {"wc": "02/11/2026", "days": []}]}, f)
        assert [w["wc"] for w in W.load(date(2026, 11, 1))["weeks"]] == ["26/10/2026", "02/11/2026"]   # its Sunday
        assert [w["wc"] for w in W.load(date(2026, 11, 2))["weeks"]] == ["02/11/2026"]
        os.remove(W.PATH)
        assert W.load() == {}
    finally:
        W.PATH = keep
        shutil.rmtree(tmp, ignore_errors=True)


class _Att:
    def __init__(self, name):
        self.FileName = name

    def SaveAsFile(self, path):
        _book(path)


class _Atts:
    def __init__(self, names):
        self.items = [_Att(n) for n in names]
        self.Count = len(self.items)

    def Item(self, i):
        return self.items[i - 1]


class _Mail:
    def __init__(self, days_ago, names, sender="Sam Example"):
        self.ReceivedTime = datetime.now() - timedelta(days=days_ago)
        self.Attachments = _Atts(names)
        self.SenderName = sender


class _Items(list):
    def Restrict(self, q):
        assert "Transport Planner" in q
        return self


class _Folder:
    def __init__(self, name, mails=(), subs=()):
        self.Name, self.Items, self.Folders = name, _Items(mails), list(subs)


def _stub_build_drafts(inbox):
    import types
    sys.modules["build_drafts"] = types.SimpleNamespace(dhl_store=lambda ns: "dhl",
                                                        sub=lambda f, name: inbox if name == "Inbox" else None)


def test_newest_picks_the_highest_version_per_week_across_folders():
    inbox = _Folder("Inbox", [_Mail(2, ["Transport Planners wc 02.11.26 v1.xlsx"])], [
        _Folder("Team", [_Mail(1, ["Transport Planners wc 02.11.26 v2.xlsx", "notes.xlsx"], sender="Kim Example")]),
        _Folder("Completed", [_Mail(9, ["Transport Planners wc 26.10.26 v3.xlsx"]),
                              _Mail(40, ["Transport Planners wc 21.09.26 v9.xlsx"])])])         # too old to look at
    keep = sys.modules.get("build_drafts")
    _stub_build_drafts(inbox)
    try:
        got = W.newest(None)
    finally:
        if keep is None:
            sys.modules.pop("build_drafts", None)
        else:
            sys.modules["build_drafts"] = keep
    assert sorted(got) == [date(2026, 10, 26), date(2026, 11, 2)]
    assert got[date(2026, 11, 2)]["version"] == 2 and got[date(2026, 11, 2)]["from"] == "Kim Example"
    assert got[date(2026, 10, 26)]["name"] == "Transport Planners wc 26.10.26 v3.xlsx"


def test_a_refresh_keeps_this_week_and_next_dated_whatever_the_copy_is_called():
    inbox = _Folder("Inbox", [_Mail(1, ["Transport Planners wc 02.11.26 v2.xlsx"]),
                              _Mail(8, ["Transport Planners wc 26.10.26 v1.xlsx"]),
                              _Mail(3, ["Transport Planners wc 19.10.26 v4.xlsx"])])       # a week already over
    tmp = tempfile.mkdtemp(prefix="planner-test-")
    keep = sys.modules.get("build_drafts"), W.HERE, W.PATH
    _stub_build_drafts(inbox)
    W.HERE, W.PATH = tmp, os.path.join(tmp, "_planner_week.json")
    try:
        out = W.refresh(None, today=date(2026, 10, 29))
        assert [(w["wc"], w["version"], w["file"]) for w in out["weeks"]] == [
            ("26/10/2026", 1, "Transport Planners wc 26.10.26 v1.xlsx"),
            ("02/11/2026", 2, "Transport Planners wc 02.11.26 v2.xlsx")]
        assert out["weeks"][1]["days"][0]["date"] == "02/11/2026"
        assert [w["wc"] for w in W.load(date(2026, 10, 29))["weeks"]] == ["26/10/2026", "02/11/2026"]
    finally:
        if keep[0] is None:
            sys.modules.pop("build_drafts", None)
        else:
            sys.modules["build_drafts"] = keep[0]
        W.HERE, W.PATH = keep[1], keep[2]
        shutil.rmtree(tmp, ignore_errors=True)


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
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
