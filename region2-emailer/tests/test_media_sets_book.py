import media_sets_book as M

QUOTE = """Hi,


B5 4ST     Ibis Birmingham £140
    CA3 8HZ    Crown and Mitre Carlisle (x2) £390
    CW1 6BD    Ibis Styles Crewe (x3)  £120
    ML3 7BL    Holiday Inn Ex Hamilton (x3) £350
    SO50 9PG Holiday Inn Eastleigh (x3) £300
    TN13 3BE Premier Inn Sevenoaks £225

Sam
Telephone: 01000 000000
________________________________
From: Planner
    B5 4ST     Ibis Birmingham
    LE1 4JS    Novotel Leicester £999
"""


def row(ref, pc, collect, deliver):
    return {"cust_ref": ref, "from_post": pc, "from_loc": "Hotel", "to_post": "DE23 8JQ", "collect": collect,
            "deliver": deliver, "weight": "50"}


def test_parse_quote_their_lines_only():
    q = M.parse_quote(QUOTE)
    assert set(q) == {"B5 4ST", "CA3 8HZ", "CW1 6BD", "ML3 7BL", "SO50 9PG", "TN13 3BE"}   # not the quoted chain's
    assert q["ML3 7BL"] == {"price": 350.0, "runs": 3, "name": "Holiday Inn Ex Hamilton"}
    assert q["B5 4ST"]["runs"] == 1 and q["B5 4ST"]["price"] == 140.0


def test_week_and_postcode():
    assert M.week_of("Re: Media sets week 37 - can you cover?") == 37
    assert M.norm_pc("ml37bl") == "ML3 7BL"
    assert M.norm_pc("SO50 9PG") == "SO50 9PG"


def test_services_by_the_todo_rule():
    t = M.well_time
    # Sun 13/12 19:00 -> Mon 02:00: night, Sunday
    assert M.services_for(t("13/12/26 19:00"), t("14/12/26 02:00")) == ["NIGHT", "SUN"]
    assert M.services_for(t("16/12/26 07:00"), t("16/12/26 11:00")) == []            # a weekday daytime run
    assert M.services_for(t("19/12/26 07:00"), t("19/12/26 10:00")) == ["SAT"]
    assert M.services_for(t("16/12/26 01:00"), t("16/12/26 06:00")) == ["NIGHT"]


def test_has_service_by_prefix():
    assert M.has_service(["NIGHT", "SUN/BANK HOL"], "SUN")
    assert not M.has_service(["NIGHT"], "SAT")


def test_plan_matches_flags_and_orders():
    q = M.parse_quote(QUOTE)
    rows = [row("MS37/2/17/12/2026/B5", "B5 4ST", "17/12/26 00:01", "17/12/26 05:00"),
            row("MS37/1/13/12/2026/CA", "CA3 8HZ", "13/12/26 19:00", "14/12/26 02:00"),
            row("MS37/3/19/12/2026/LE", "LE1 4JS", "19/12/26 07:00", "19/12/26 10:00"),   # no price
            row("MS36/9/10/12/2026/B5", "B5 4ST", "10/12/26 07:00", "10/12/26 10:00"),    # last week's
            row("7117390-1-1", "B5 4ST", "17/12/26 07:00", "17/12/26 10:00"),             # not a media set
            row("MS37/5/15/12/2026/B5", "B5 4ST", "15/12/26 07:00", "15/12/26 09:00")]    # a second B5: one priced
    p = M.plan(rows, q, 37)
    assert [r["ref"] for r in p] == ["MS37/1/13/12/2026/CA", "MS37/5/15/12/2026/B5", "MS37/2/17/12/2026/B5",
                                     "MS37/3/19/12/2026/LE"]
    by = {r["ref"]: r for r in p}
    assert by["MS37/1/13/12/2026/CA"]["price"] == 390.0 and by["MS37/1/13/12/2026/CA"]["date"] == "14/12/2026"
    assert by["MS37/1/13/12/2026/CA"]["services"] == ["NIGHT", "SUN"]
    assert by["MS37/5/15/12/2026/B5"]["problem"] == ""
    assert "more runs" in by["MS37/2/17/12/2026/B5"]["problem"]
    assert "no price" in by["MS37/3/19/12/2026/LE"]["problem"]


def test_job_is_pass_dh_total_no_per_order_emails():
    q = M.parse_quote(QUOTE)
    r = M.plan([row("MS37/1/13/12/2026/CA", "CA3 8HZ", "13/12/26 19:00", "14/12/26 02:00")], q, 37)[0]
    j = M.job_for(r, 37)
    assert (j["carrier"], j["trailer"], j["haulage"], j["date"], j["emails"]) == \
        ("PASS_DH", "NR_TRANSIT", 390.0, "14/12/2026", "none")
    assert j["strategy"] == "Strategy 7 - Transit/Courier" and j["region"] == "R2"
    assert j["services"] == ["NIGHT", "SUN"]


def test_email_texts_and_address_checks():
    b = [{"ref": "MS37/1/13/12/2026/CA", "manifest": "MAN-00000001", "from_loc": "Crown", "from_post": "CA3 8HZ",
          "to_post": "DE23 8JQ", "collect": "13/12/26 19:00", "deliver": "14/12/26 02:00", "price": 390.0}]
    t = M.pass_text(b, "Sam")
    assert "MAN-00000001" in t and "ETA" not in t and "£" not in t and "390" not in t
    assert "MAN-00000001" in M.site_text(b) and "£" not in M.site_text(b)
    assert M.pass_ok(["quotes@passlogistics.co.uk"]) and not M.pass_ok(["quotes@passlogistics.co.uk", "x@dhl.com"])
    assert M.site_ok(["requester@networkrail.co.uk"], "me@dhl.com")
    assert not M.site_ok(["dhlroad@networkrail.co.uk"], "me@dhl.com")
    assert not M.site_ok([], "me@dhl.com")
