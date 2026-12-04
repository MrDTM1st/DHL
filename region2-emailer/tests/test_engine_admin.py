"""The engine's chores as named bridge jobs (work_pc/engine_admin.py, his ask 04/12 to stop the copy-and-paste): which
processes count as the engine (never the bridge), the stop order (watchdog first), start only when it isn't running,
the switch files (those named, nothing else), the Startup line, the preflight's report. Made-up processes and temp
folders only - nothing is started, stopped or written on this PC.

    python -m pytest tests/test_engine_admin.py
"""
import json
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "work_pc"))
import engine_admin as E  # noqa: E402

BRIDGE = r'"C:\Py\python.exe" C:\Users\x\CTMS-bridge\region2-emailer\work_pc\ctms_bridge.py'


class Box:
    """A made-up PC: python processes by pid, and what taskkill /T took."""
    def __init__(self, procs):
        self.procs = dict(procs)
        self.killed = []

    def run(self, _command):
        rows = [{"ProcessId": pid, "ParentProcessId": 1, "CommandLine": line} for pid, line in self.procs.items()]
        return types.SimpleNamespace(stdout=json.dumps(rows))

    def kill(self, pid):
        self.killed.append(pid)
        self.procs.pop(pid, None)
        for child in [p for p, line in self.procs.items() if "child-of-" + str(pid) in line]:
            self.procs.pop(child)        # /T: its children go with it


def _engine_box():
    return Box({
        11: r'"C:\Py\pythonw.exe" C:\Users\x\CTMS-bridge\region2-emailer\desk_watchdog.pyw',
        12: r'"C:\Py\pythonw.exe" C:\Users\x\CTMS-bridge\region2-emailer\supervisor.py child-of-11',
        13: r'"C:\Py\pythonw.exe" agent.py http://127.0.0.1:8787 child-of-12',
        14: r'"C:\Py\pythonw.exe" control_plane.py child-of-12',
        20: BRIDGE,
        30: r'"C:\Py\python.exe" some_other_script.py',
    })


def test_the_engine_is_its_four_parts_never_the_bridge_or_another_python():
    box = _engine_box()
    parts = E.engine_parts(E.processes(box.run), me=99)
    assert parts == {"desk_watchdog.pyw": [11], "supervisor.py": [12], "agent.py": [13], "control_plane.py": [14]}
    assert E.engine_parts(E.processes(box.run), me=11).get("desk_watchdog.pyw") is None      # never itself


def test_stop_takes_the_watchdog_first_and_leaves_the_bridge_running():
    box = _engine_box()
    ok, said, payload = E.stop(run=box.run, kill=box.kill, settle=0)
    assert ok and box.killed[0] == 11                       # the watchdog first, or it starts the supervisor again
    assert 20 in box.procs and 30 in box.procs              # the bridge and the other python untouched
    assert not E.engine_parts(E.processes(box.run))
    assert "desk_watchdog.pyw (11)" in said


def test_stop_says_so_when_something_is_left():
    box = _engine_box()
    ok, said, payload = E.stop(run=box.run, kill=lambda pid: None, settle=0)   # a kill that does nothing
    assert not ok and "Still running" in said and payload["left"]


def test_start_only_when_not_running_and_waits_for_the_supervisor(tmp_path):
    box = _engine_box()
    spawned = []
    ok, said, _ = E.start(run=box.run, spawn=lambda argv, cwd: spawned.append((argv, cwd)), wait=0, engine=str(tmp_path))
    assert ok and "already" in said and not spawned
    empty = Box({20: BRIDGE})

    def spawn(argv, cwd):
        spawned.append((argv, cwd))
        empty.procs[41] = r'"C:\Py\pythonw.exe" ' + argv[-1]
        empty.procs[42] = r'"C:\Py\pythonw.exe" C:\x\supervisor.py'
    ok, said, payload = E.start(run=empty.run, spawn=spawn, wait=0, engine=str(tmp_path))
    assert ok and spawned[0][0][-1] == os.path.join(str(tmp_path), "desk_watchdog.pyw") and spawned[0][1] == str(tmp_path)
    assert payload["parts"].get("supervisor.py") == [42]


def test_switches_are_only_the_named_files(tmp_path):
    said = E.set_switch("look_only.on", True, engine=str(tmp_path))
    assert (tmp_path / "look_only.on").exists() and "ON" in said
    E.set_switch("auto_escalate.enabled", True, "LIVE", engine=str(tmp_path))
    assert (tmp_path / "auto_escalate.enabled").read_text(encoding="utf-8") == "LIVE"
    E.set_switch("look_only.on", False, engine=str(tmp_path))
    assert not (tmp_path / "look_only.on").exists()
    for bad in ("../look_only.on", "evil.on", "tracker.json", "", None):
        try:
            E.set_switch(bad, True, engine=str(tmp_path))
            raise AssertionError(f"{bad!r} was switched")
        except ValueError:
            pass
    assert sorted(os.listdir(tmp_path)) == ["auto_escalate.enabled"]


def test_autostart_writes_and_removes_the_engines_startup_line(tmp_path):
    folder = tmp_path / "Startup"
    said = E.autostart(True, folder=str(folder), engine=r"C:\Users\x\CTMS-bridge\region2-emailer")
    text = (folder / E.STARTUP_NAME).read_text(encoding="ascii")
    assert "desk_watchdog.pyw" in text and "@start" in text and "now starts" in said
    assert "no longer" in E.autostart(False, folder=str(folder)) and not (folder / E.STARTUP_NAME).exists()


def test_preflight_brings_back_the_report_and_its_verdict(tmp_path):
    out = ("noise\n----- BEGIN ENGINE PREFLIGHT -----\nPYTHON\n  [OK] 3.12\nVERDICT\n  The engine can run on this "
           "machine.\n----- END ENGINE PREFLIGHT -----\n(also saved)")
    ok, said, payload = E.preflight(run=lambda *a, **k: types.SimpleNamespace(stdout=out), engine=str(tmp_path))
    assert ok and said == "Preflight: The engine can run on this machine."
    assert payload["report"].startswith("PYTHON") and "END" not in payload["report"]
