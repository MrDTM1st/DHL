"""The gate's lighter rules (his 30/11 "you are probably going to have to make the background processes lighter"): a
freshly opened Outlook settles first, a freeze is followed by a rest, background jobs keep a breather between them, and
a timer job that keeps Outlook frozen is stopped - unless it sends. A fake clock and a stand-in job: no Outlook, no
real waiting.

    python -m pytest tests/test_outlook_gate.py
"""
import os
import sys
import time as real_time
import types

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import outlook_gate as G  # noqa: E402


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t
        self.slept = []

    def time(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


@pytest.fixture
def gate(tmp_path, monkeypatch):
    clock = Clock()
    monkeypatch.setattr(G, "time", types.SimpleNamespace(time=clock.time, sleep=clock.sleep,
                                                         strftime=real_time.strftime, localtime=real_time.localtime))
    monkeypatch.setattr(G, "REST", str(tmp_path / "_gate_rest.json"))
    monkeypatch.setattr(G, "JOBS_LOG", str(tmp_path / "_gate_jobs.log"))
    monkeypatch.setattr(G, "outlook_started", lambda: None)
    monkeypatch.setattr(G, "user_idle_seconds", lambda: 10_000)      # he is away: background work may go
    monkeypatch.setattr(G, "_toolkit_off", lambda: False)
    monkeypatch.setattr(G, "single_instance", lambda name: True)
    monkeypatch.setattr(G, "background_slot", lambda wait: object())
    monkeypatch.setattr(G, "release", lambda slot: None)
    killed = []
    monkeypatch.setattr(G, "kill_tree", lambda pid: killed.append(pid))
    G._test = types.SimpleNamespace(clock=clock, killed=killed)
    return G


class Job:
    """A stand-in job: running until `ends` seconds of the fake clock have passed (never, when None)."""

    def __init__(self, clock, ends=None, rc=0):
        self.clock, self.start, self.ends, self.rc, self.pid, self.dead = clock, clock.t, ends, rc, 4242, False

    def poll(self):
        if self.dead:
            return -9
        return self.rc if self.ends is not None and self.clock.t - self.start >= self.ends else None

    def kill(self):
        self.dead = True

    def wait(self, timeout=None):
        return self.poll()


def _popen(gate, monkeypatch, **job):
    made = []

    def popen(argv, **kw):
        made.append(Job(gate._test.clock, **job))
        return made[-1]
    monkeypatch.setattr(gate.subprocess, "Popen", popen)
    return made


def test_a_freshly_opened_outlook_settles_before_any_background_job(gate):
    now = gate._test.clock.t
    assert "only started 60s ago" in gate.rest_reason(now=now, started=now - 60)
    assert gate.rest_reason(now=now, started=now - gate.WARMUP - 1) == ""
    assert gate.rest_reason(now=now, started=None) == ""          # not running: nothing to wait for


def test_after_a_freeze_background_jobs_rest(gate):
    now = gate._test.clock.t
    gate.note_freeze("Outlook was not responding", now=now)
    assert "rest till" in gate.rest_reason(now=now + 60, started=0)
    assert gate.rest_reason(now=now + gate.COOLDOWN + 1, started=0) == ""


def test_the_next_job_waits_out_the_breather(gate):
    clock = gate._test.clock
    assert gate.breathe() == 0                                       # no job before: straight on
    gate.note_end("phase2.py check", 12, now=clock.t - 10)
    assert gate.breathe() == pytest.approx(gate.BREATHER - 10)
    gate.note_end("phase2.py check", 12, now=clock.t - gate.BREATHER - 5)
    assert gate.breathe() == 0


def test_a_job_that_keeps_outlook_frozen_is_stopped_and_the_rest_begins(gate, monkeypatch, capsys):
    monkeypatch.setattr(gate, "outlook_hung", lambda: False)
    made = _popen(gate, monkeypatch, ends=None)                       # it would never finish
    calls = {"n": 0}

    def hung():                                                      # fine at launch, frozen once it runs
        calls["n"] += 1
        return calls["n"] > 2
    monkeypatch.setattr(gate, "outlook_hung", hung)
    assert gate._run(["order_index.py"]) == gate.SKIPPED             # "did not run": the agent tries later
    out = capsys.readouterr().out
    assert "STOPPED order_index.py" in out and "rest till" in out
    assert gate._test.killed == [made[0].pid]
    elapsed = gate._test.clock.t - made[0].start
    assert gate.HANG_KILL <= elapsed < gate.HANG_KILL + 2 * gate.HANG_POLL   # stopped soon after the limit, not at 10 min
    assert "rest till" in gate.rest_reason(started=0)                # nothing else starts on it meanwhile
    assert "STOPPED" in open(gate.JOBS_LOG, encoding="utf-8").read()
    assert gate._rest().get("job") == "order_index.py"               # its end noted for the breather


def test_a_sending_job_is_never_stopped_mid_send(gate, monkeypatch, capsys):
    made = _popen(gate, monkeypatch, ends=200, rc=0)                  # sends for 200s with Outlook frozen
    calls = {"n": 0}

    def hung():
        calls["n"] += 1
        return calls["n"] > 2
    monkeypatch.setattr(gate, "outlook_hung", hung)
    assert gate._run(["--keep-on-hang", "waitlist_release.py", "send"]) == 0
    assert gate._test.killed == [] and not made[0].dead
    assert "left to finish" in capsys.readouterr().out
    assert "rest till" in gate.rest_reason(started=0)                # the freeze still rests the others


def test_a_short_freeze_under_a_job_is_left_alone(gate, monkeypatch):
    _popen(gate, monkeypatch, ends=60, rc=0)
    seq = iter([False, False] + [True] * 6 + [False] * 50)            # frozen 30s, then answering again
    monkeypatch.setattr(gate, "outlook_hung", lambda: next(seq))
    assert gate._run(["inbox_watch.py", "scan"]) == 0
    assert gate._test.killed == []
    assert "inbox_watch.py scan: 60s, exit 0" in open(gate.JOBS_LOG, encoding="utf-8").read()


def test_no_job_starts_while_outlook_rests_or_is_frozen(gate, monkeypatch, capsys):
    made = _popen(gate, monkeypatch, ends=1)
    gate.note_freeze("a test", now=gate._test.clock.t)
    monkeypatch.setattr(gate, "outlook_hung", lambda: False)
    assert gate._run(["inbox_assist.py", "sweep"]) == gate.SKIPPED and not made
    assert "rest till" in capsys.readouterr().out
    gate._test.clock.t += gate.COOLDOWN + 1
    monkeypatch.setattr(gate, "outlook_hung", lambda: True)
    assert gate._run(["inbox_assist.py", "sweep"]) == gate.SKIPPED and not made
    assert "rest till" in gate.rest_reason(started=0)                # finding it frozen starts the rest again


def test_a_tick_takes_its_turn_only_when_outlook_can_have_it(gate, monkeypatch):
    monkeypatch.setattr(gate, "outlook_hung", lambda: True)
    assert gate.tick_turn("monitor_tick", 45) is None
    assert "rest till" in gate.rest_reason(started=0)                # the tick's look noted the freeze
    monkeypatch.setattr(gate, "outlook_hung", lambda: False)
    assert gate.tick_turn("monitor_tick", 45) is None                # still resting
    gate._test.clock.t += gate.COOLDOWN + 1
    gate.note_end("inbox_assist.py sweep", 8, now=gate._test.clock.t - 5)
    registered = []
    monkeypatch.setattr("atexit.register", lambda fn, *a: registered.append((fn, a)))
    assert gate.tick_turn("monitor_tick", 45) is not None
    assert gate._test.clock.slept == [pytest.approx(gate.BREATHER - 5)]   # the last job's breather taken first
    assert registered == [(gate.note_end, ("monitor_tick",))]


def test_background_work_waits_while_he_is_using_the_pc(gate, monkeypatch, capsys):
    # his 30/11: the engine moves onto the work PC, whose Outlook he works in all day
    assert "he is using the PC (30s" in gate.busy_reason(120, idle=30)
    assert gate.busy_reason(120, idle=150) == ""
    assert gate.busy_reason(120, idle=None) == ""                      # can't be told: never blocks the toolkit
    made = _popen(gate, monkeypatch, ends=1)
    monkeypatch.setattr(gate, "outlook_hung", lambda: False)
    monkeypatch.setattr(gate, "user_idle_seconds", lambda: 15)
    assert gate._run(["inbox_assist.py", "sweep"]) == gate.SKIPPED and not made
    assert "he is using the PC" in capsys.readouterr().out
    monkeypatch.setattr(gate, "user_idle_seconds", lambda: gate.IDLE_JOB + 1)
    assert gate._run(["inbox_assist.py", "sweep"]) == 0 and len(made) == 1


def test_the_monitor_looks_once_anyway_after_half_an_hour_of_him_working(gate, monkeypatch):
    monkeypatch.setattr(gate, "outlook_hung", lambda: False)
    monkeypatch.setattr("atexit.register", lambda fn, *a: None)
    clock = gate._test.clock
    monkeypatch.setattr(gate, "user_idle_seconds", lambda: 20)          # busy all along
    gate._rest_save({"tick_monitor_tick": clock.t - 60})
    assert gate.tick_turn("monitor_tick", 45) is None                  # looked a minute ago: waits
    assert gate.tick_turn("home_tick", 40) is None                     # the home tick never starves through
    gate._rest_save({"tick_monitor_tick": clock.t - gate.STARVE - 1})
    assert gate.tick_turn("monitor_tick", 45) is not None              # half an hour busy: one look anyway
    assert gate._rest()["tick_monitor_tick"] == clock.t                # and the half hour starts again
    monkeypatch.setattr(gate, "user_idle_seconds", lambda: gate.IDLE_TICK + 1)
    assert gate.tick_turn("monitor_tick", 45) is not None              # a minute's pause is enough for it
