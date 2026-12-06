"""The engine's timer jobs take turns on Outlook's one slot (agent.BackgroundJobs._pick): the first due job in priority
order - unless a due one has been passed over agent.BG_STARVED or more, when the one waiting longest goes first. The
list's order alone let the 3-5 minute jobs at its top keep the slot busy while the hourly ones at its foot waited for
ever (06/12: My week's hourly read had not run on the work PC since the Friday). Made-up jobs; nothing is started.

    python -m pytest -q tests/test_bg_turns.py
"""
import os
import sys
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

NOW = 1_800_000_000.0


@pytest.fixture
def make(monkeypatch, tmp_path):
    import agent
    monkeypatch.setattr(agent, "BG_TIMERS", str(tmp_path / "timers.json"))
    monkeypatch.setattr(agent.toolkit_switch, "is_off", lambda: False)

    def build(jobs, last):
        bg = agent.BackgroundJobs()
        bg.jobs = [(k, [k + ".py"], every, 60, enabled) for k, every, enabled in jobs]
        bg.last, bg.retry_at, bg.started = dict(last), {}, []
        monkeypatch.setattr(bg, "_launch", lambda key, *a: bg.started.append(key))
        return bg
    build.agent = agent
    return build


def test_the_first_due_job_in_the_list_goes_first(make):
    bg = make([("fast", 180, lambda: True), ("hourly", 3600, lambda: True)],
              {"fast": NOW - 200, "hourly": NOW - 3700})             # both due, neither passed over long
    assert bg._pick(NOW)[0] == "fast"


def test_a_job_passed_over_long_goes_before_the_frequent_ones(make):
    starved = make.agent.BG_STARVED
    bg = make([("fast", 180, lambda: True), ("hourly", 3600, lambda: True)],
              {"fast": NOW - 200, "hourly": NOW - 3600 - starved})
    assert bg._pick(NOW)[0] == "hourly"
    bg.last["hourly"] = NOW - 3600 - starved + 1                      # a second short of it: the list's order
    assert bg._pick(NOW)[0] == "fast"


def test_of_those_passed_over_the_one_waiting_longest_goes_first(make):
    starved = make.agent.BG_STARVED
    bg = make([("fast", 180, lambda: True), ("mid", 300, lambda: True), ("hourly", 3600, lambda: True)],
              {"fast": NOW - 180 - starved, "mid": NOW - 300 - 2 * starved, "hourly": NOW - 3600 - 4 * 3600})
    assert bg._pick(NOW)[0] == "hourly"                                # four hours past its time
    bg.last["hourly"] = NOW
    assert bg._pick(NOW)[0] == "mid"                                   # then half an hour past beats a quarter


def test_a_job_switched_off_or_resting_after_a_skip_is_not_picked_however_late(make):
    bg = make([("fast", 180, lambda: True), ("chase", 10800, lambda: False), ("hourly", 3600, lambda: True)],
              {"fast": NOW - 200, "chase": NOW - 7 * 86400, "hourly": NOW - 5 * 3600})
    bg.retry_at["hourly"] = NOW + 60                                   # the gate said busy: it tries again soon
    assert bg._pick(NOW)[0] == "fast"
    bg.last["fast"] = NOW
    assert bg._pick(NOW) is None                                       # nothing else due


def test_tick_starts_the_job_picked_and_one_at_a_time(make):
    now = time.time()
    bg = make([("fast", 180, lambda: True), ("hourly", 3600, lambda: True)],
              {"fast": now - 200, "hourly": now - 3600 - 2 * make.agent.BG_STARVED})
    bg.tick()
    assert bg.started == ["hourly"]
    bg.running = ("hourly", type("P", (), {"poll": lambda self: None})(), now, 0)
    bg.tick()                                                          # still running: nothing else starts
    assert bg.started == ["hourly"]
