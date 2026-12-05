"""
His week from the team's Transport Planners sheet - his ask (01/11): "look at the recent transport planner Excel
sheet, and then you tell me the things that I will be doing ... throughout the week ... because I know I forget
pretty often" - for the dashboard's My week card.

The sheet comes by email each week ("Transport Planners wc 02.11.26 v1.xlsx", then v2, v3 ... as replies whenever
it changes), and those mails end up filed all over the Inbox, so the whole Inbox is searched for the newest version
of this week's and next week's sheet. Its first tab has a row per duty (its name in column A) and a column per
weekday, in sections that start with a row of the day names; a cell names whoever has that duty that day, two of
them as "Sam / Jo", a note as "Sam (Emergencies Only)". Every cell with his name is his duty that day - except what
he does every day and doesn't need telling (his words): his region and Serviceable Materials. A row with no name of
its own (the days-off row) shows the cell as it is.

    python planner_week.py refresh       the newest sheets from the mailbox -> _planner_week.json (the agent, hourly)
    python planner_week.py FILE.xlsx     one sheet, read and printed
"""
import json
import os
import re
import sys
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "_planner_week.json")
ME = "Delali"
SKIP = ("region 2", "serviceable materials")         # every day of his - "you don't need to tell me" (01/11)
SUBJECT = "Transport Planner"
SHEET = re.compile(r"transport planners? wc (\d{1,2})\.(\d{1,2})\.(\d{2}(?:\d{2})?)(?:\s*v(\d+))?.*\.xlsx$", re.I)
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
SCAN_DAYS = 21


def week_of(name):
    """(the Monday the sheet is for, its version) from its file name - None when it isn't one."""
    m = SHEET.search(str(name or "").strip())
    if not m:
        return None
    d, mo, y, v = m.groups()
    try:
        return date(int(y) + (2000 if len(y) == 2 else 0), int(mo), int(d)), int(v or 1)
    except ValueError:
        return None


def _text(v):
    return re.sub(r"\s+", " ", str(v)).strip() if v not in (None, "") else ""


# His 05/12: "I also need you to track when I'm in office and out of office and when my start and end times are. So
# usually if I start at 9 a.m. I would finish at 5:30. If I start at 8 a.m. I'd finish at 4:30. When my cell is
# highlighted in white, that means I'm working from home. If it's highlighted in red, I'm on holiday. If it's
# highlighted in blue, I'm in office." - the sheet's Shift Patterns tabs, one per week ("Shift Patterns" for the
# sheet's own week, then "... wk2", "... wk3"): a "Planner" row of day names, a row per planner, each day his start
# time (or H) and its fill where he works. The tab's own legend says which colour is the Office and which the Early
# shift, so a change of shade is still read right.
SHIFT_TAB = re.compile(r"^\s*shift\s*patterns?(?:\s*wk\s*(\d+))?\s*$", re.I)
SHIFT_LONG = timedelta(hours=8, minutes=30)     # 09:00 -> 17:30, 08:00 -> 16:30 (his words; the tab's Shifts legend too)
RED, WHITE = "rgb:FF0000", ("rgb:FFFFFF", "theme:0")
OFF_CODES = (("BH", "Bank holiday"), ("NP", "Not working"), ("H", ""), ("HOLIDAY", ""))
CLOCK = re.compile(r"(?<!\d)(\d{1,2})[:.](\d{2})(?!\d)")


def _colour(c):
    """A colour's key - "rgb:RRGGBB" or "theme:N" (a theme colour in any tint) - or "" for none / automatic."""
    try:
        if c is None:
            return ""
        if c.type == "rgb" and isinstance(c.rgb, str) and len(c.rgb) >= 6:
            return "rgb:" + c.rgb[-6:].upper()
        if c.type == "theme" and c.theme is not None:
            return f"theme:{int(c.theme)}"
    except Exception:
        pass
    return ""


def _fills(cell):
    """The colour keys a cell is filled with: one for a plain fill, each stop of a gradient (a half day reads as red and
    the colour of the half he works), [] for no fill."""
    f = getattr(cell, "fill", None)
    if f is None:
        return []
    if getattr(f, "tagname", "") == "gradientFill":
        return [k for k in (_colour(getattr(s, "color", None)) for s in (getattr(f, "stop", None) or [])) if k]
    if not getattr(f, "fill_type", None):
        return []
    k = _colour(getattr(f, "fgColor", None))
    return [k] if k else []


def _legend(ws):
    """{"office": keys, "early": keys} from the tab's own legend: the colour beside the word Office / Early."""
    out = {"office": set(), "early": set()}
    for row in ws.iter_rows():
        for i, c in enumerate(row[:-1]):
            word = _text(c.value).lower()
            if word in out:
                out[word].update(_fills(row[i + 1]))
    if not out["office"]:
        out["office"] = {"theme:3"}                 # the sheet's Office blue, when its legend is gone
    if not out["early"]:
        out["early"] = {"rgb:92D050"}
    return out


def _clock(v):
    if hasattr(v, "hour") and hasattr(v, "minute"):
        return f"{v.hour:02d}:{v.minute:02d}"
    return _text(v)


def shift_of(value, keys, legend):
    """One day of his row -> {"where": office / home / holiday / "", "start", "end", "note"}, or None when the cell
    says nothing. A start time with no end gets his 8 1/2 hours; a half day (HD) gets no end - the sheet doesn't say."""
    text = _clock(value)
    codes = set(re.findall(r"[A-Z]+", text.upper()))
    kinds = set()
    for k in keys:
        kinds.add("office" if k in legend["office"] else "early" if k in legend["early"] else
                  "red" if k == RED else "white" if k in WHITE else "other")
    times = ["%02d:%s" % (int(h), m) for h, m in CLOCK.findall(text) if int(h) < 24]
    if not times:
        for code, said in OFF_CODES:
            if code in codes:
                return {"where": "holiday", "start": "", "end": "", "note": said}
        return {"where": "holiday", "start": "", "end": "", "note": ""} if "red" in kinds else None
    start = times[0]
    half = "HD" in codes
    if len(times) > 1:
        end = times[1]
    elif half:
        end = ""
    else:
        end = (datetime.strptime(start, "%H:%M") + SHIFT_LONG).strftime("%H:%M")
    where = "office" if "office" in kinds else "home" if (not keys or "white" in kinds) else ""
    note = ", ".join(n for n, on in (("half day", half), ("early shift", "early" in kinds)) if on)
    return {"where": where, "start": start, "end": end, "note": note}


def shift_weeks(path, monday, me=ME):
    """{Monday's dd/mm/yyyy: {weekday: shift}} for every week the sheet's Shift Patterns tabs cover - his row in each.
    {} when the sheet has no such tab, or no row of his."""
    import openpyxl
    import warnings
    warnings.filterwarnings("ignore")
    if monday is None:
        return {}
    wb = openpyxl.load_workbook(path, data_only=True)          # not read-only: the fills are wanted
    out = {}
    try:
        for ws in wb.worksheets:
            m = SHIFT_TAB.match(ws.title or "")
            if not m:
                continue
            week = monday + timedelta(days=7 * (int(m.group(1)) - 1 if m.group(1) else 0))
            cols, legend = {}, None
            for row in ws.iter_rows():
                head = {i: _text(c.value).lower() for i, c in enumerate(row) if _text(c.value).lower() in DAYS}
                if len(head) >= 3 and _text(row[0].value).lower() == "planner":
                    cols = head
                    continue
                if not cols or _text(row[0].value).lower() != me.lower():
                    continue
                legend = legend or _legend(ws)
                days = {}
                for i, day in cols.items():
                    if i < len(row):
                        got = shift_of(row[i].value, _fills(row[i]), legend)
                        if got:
                            days[day] = got
                if days:
                    out[week.strftime("%d/%m/%Y")] = days
                break
    finally:
        wb.close()
    return out


def shift_days(monday, days):
    """A week known only from an earlier sheet's Shift Patterns (its own sheet isn't out yet): Monday to Friday with
    where he works and no duties - those come with the sheet."""
    return [{"day": d.title(), "date": (monday + timedelta(days=k)).strftime("%d/%m/%Y"), "duties": [],
             "shift": days.get(d)} for k, d in enumerate(DAYS[:5])]


def _day_columns(row):
    """{column index: weekday} when a row is a row of day names (a section's head), else {}."""
    cols = {i: _text(v).lower() for i, v in enumerate(row) if _text(v).lower() in DAYS}
    return cols if len(cols) >= 3 else {}


def _mine(cell, me):
    """(is it his, the note on his name, who else) for one cell: "Sam / Delali", "Delali (Emergencies Only)"."""
    parts = [p.strip() for p in re.split(r"\s*(?:/|&|,|\+|\band\b)\s*", cell) if p.strip()]
    mine, note, others = False, "", []
    for p in parts:
        m = re.match(r"([A-Za-z'-]+)\s*(.*)$", p)
        if not m:
            continue
        if m.group(1).lower() == me.lower():
            mine, note = True, m.group(2).strip()
        else:
            others.append(m.group(1))
    return mine, note, others


def duties(rows, me=ME, skip=SKIP):
    """His duties from the sheet's rows (lists of cell values, column A first) -> {weekday: [{what, section, note,
    with}]} in the sheet's order."""
    out, cols, section = {}, {}, ""
    for row in rows:
        head = _day_columns(row)
        if head:
            cols, section = head, _text(row[0]).rstrip(":").strip() if row else ""
            continue
        if not cols:
            continue
        label = _text(row[0]) if row else ""
        if label and any(s in label.lower() for s in skip):
            continue
        for i, day in cols.items():
            cell = _text(row[i]) if i < len(row) else ""
            if not cell:
                continue
            mine, note, others = _mine(cell, me)
            if not mine:
                continue
            out.setdefault(day, []).append({"what": label or cell, "section": section,
                                            "note": note if label else "", "with": others if label else []})
    return out


def read(path, me=ME, skip=SKIP, week=None):
    """One sheet -> {"wc": dd/mm/yyyy, "version", "days": [{"day", "date", "duties"}]} Monday to Friday (a weekend
    day only when he has something on it). week: (its Monday, version) when the file's own name no longer says."""
    import openpyxl
    import warnings
    warnings.filterwarnings("ignore")
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb["Main"] if "Main" in wb.sheetnames else wb.worksheets[0]
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
    finally:
        wb.close()
    wk = week or week_of(os.path.basename(path))
    monday = wk[0] if wk else None
    got = duties(rows, me, skip)
    try:
        shifts = shift_weeks(path, monday, me)
    except Exception:                                       # where he works is extra: never the week's duties' end
        shifts = {}
    mine = shifts.pop(monday.strftime("%d/%m/%Y"), {}) if monday else {}
    days = []
    for k, day in enumerate(DAYS):
        if k >= 5 and not got.get(day):
            continue
        when = monday + timedelta(days=k) if monday else None
        days.append(dict({"day": day.title(), "date": when.strftime("%d/%m/%Y") if when else "",
                          "duties": got.get(day, [])}, **({"shift": mine[day]} if day in mine else {})))
    return {"wc": monday.strftime("%d/%m/%Y") if monday else "", "version": wk[1] if wk else 0, "days": days,
            "later": shifts}


def newest(ns, days=SCAN_DAYS):
    """{Monday: {"version", "received", "from", "att"}} - the newest version of each week's sheet anywhere in the
    Inbox, from mails of the last `days` days."""
    import build_drafts as bd
    inbox = bd.sub(bd.dhl_store(ns), "Inbox")
    cutoff = datetime.now() - timedelta(days=days)
    found = {}

    def walk(folder, depth):
        try:
            items = folder.Items.Restrict(f"@SQL=\"urn:schemas:httpmail:subject\" LIKE '%{SUBJECT}%'")
        except Exception:
            items = []
        for it in items:
            try:
                got = it.ReceivedTime.replace(tzinfo=None)
                if got < cutoff:
                    continue
                atts = [it.Attachments.Item(i + 1) for i in range(it.Attachments.Count)]
            except Exception:
                continue
            for a in atts:
                wk = week_of(a.FileName)
                if not wk:
                    continue
                best = found.get(wk[0])
                if best is None or (wk[1], got) > (best["version"], best["received"]):
                    found[wk[0]] = {"version": wk[1], "received": got, "att": a, "name": a.FileName,
                                    "from": str(getattr(it, "SenderName", "") or "")}
        if depth < 5:
            try:
                for sub in folder.Folders:
                    walk(sub, depth + 1)
            except Exception:
                pass

    if inbox is not None:
        walk(inbox, 1)
    return found


def refresh(ns, today=None):
    """This week's and next week's newest sheets, read -> what _planner_week.json now holds."""
    today = today or date.today()
    this = today - timedelta(days=today.weekday())
    found = newest(ns)
    weeks, later = [], {}
    for monday in (this, this + timedelta(days=7)):
        f = found.get(monday)
        if not f:
            # next week's sheet not out yet: where he works is on this week's Shift Patterns wk2 already (his 05/12)
            ahead = later.get(monday.strftime("%d/%m/%Y"))
            if ahead and weeks:
                weeks.append({"wc": monday.strftime("%d/%m/%Y"), "version": 0, "days": shift_days(monday, ahead),
                              "shifts_only": True, "file": weeks[-1].get("file", "") + " (Shift Patterns)",
                              "sender": weeks[-1].get("sender", ""), "received": weeks[-1].get("received", "")})
            continue
        path = os.path.join(HERE, f"_planner_wc_{monday:%Y-%m-%d}.xlsx")
        f["att"].SaveAsFile(path)
        wk = read(path, week=(monday, f["version"]))
        later.update(wk.pop("later", {}))
        wk.update(file=f["name"], sender=f["from"], received=f["received"].strftime("%d/%m %H:%M"))
        weeks.append(wk)
    out = {"at": datetime.now().strftime("%Y-%m-%d %H:%M"), "weeks": weeks}
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    os.replace(tmp, PATH)
    return out


def load(today=None):
    """What the dashboard shows: the weeks read last, any already over left out."""
    try:
        with open(PATH, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    today = today or date.today()
    keep = []
    for w in d.get("weeks") or []:
        try:
            if datetime.strptime(w["wc"], "%d/%m/%Y").date() + timedelta(days=6) >= today:
                keep.append(w)
        except (KeyError, ValueError):
            continue
    return dict(d, weeks=keep)


def shift_text(s):
    """A day's shift in words: "Office 08:00-16:30", "Home 09:00-17:30", "Holiday"."""
    if not s:
        return ""
    where = {"office": "Office", "home": "Home", "holiday": "Holiday"}.get(s.get("where"), "")
    times = (s["start"] + ("-" + s["end"] if s.get("end") else "")) if s.get("start") else ""
    return " ".join(x for x in (where, times, f"({s['note']})" if s.get("note") else "") if x)


def say(week):
    lines = [f"w/c {week['wc']} ({week.get('file') or 'v' + str(week.get('version'))})"]
    for d in week["days"]:
        bits = [x["what"] + (f" ({x['note']})" if x["note"] else "") + (f" with {', '.join(x['with'])}"
                                                                        if x["with"] else "") for x in d["duties"]]
        shift = shift_text(d.get("shift"))
        lines.append(f"  {d['day'][:3]} {d['date'][:5]}  " + (f"[{shift}] " if shift else "")
                     + ("; ".join(bits) if bits else "-"))
    return "\n".join(lines)


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(argv) == 2 and argv[1] == "refresh":
        import build_drafts as bd
        out = refresh(bd.get_ns())
        print("\n".join(say(w) for w in out["weeks"]) or "No Transport Planners sheet for this week or next found.")
        return 0
    if len(argv) == 2 and argv[1].lower().endswith(".xlsx"):
        print(say(read(argv[1])))
        return 0
    print(__doc__.strip().splitlines()[-2].strip())
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
