"""
The engine's chores on the work PC as named bridge jobs - his ask 04/12: "can you control Python on my work PC from here
so I can stop doing all this copy and pasting stuff?". Never a general command line into a DHL machine: each job does one
fixed thing, its answer says what it did, and the bridge's log keeps it.

    engine status | stop | start | restart     the toolkit's engine: its watchdog, supervisor, agents, control plane
    switch NAME on | off [text]                one of the switch files in the toolkit folder (SWITCHES, nothing else)
    preflight                                  engine_preflight.py, and its report back
    autostart on | off                         the engine's line in his Startup folder (it starts when he logs on)

Standard library only, like the rest of the bridge: the processes are read from WMI through PowerShell.
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.dirname(HERE)                       # the toolkit folder (region2-emailer)
# The engine's long-running parts, in the order they are stopped: the watchdog first, or it brings the supervisor back
ENGINE_SCRIPTS = ("desk_watchdog.pyw", "supervisor.py", "agent.py", "control_plane.py")
SWITCHES = {
    "look_only.on": "look-only: every email waits in Drafts as [LOOK-ONLY], nothing is sent",
    "waitlist_release.paused": "the wait-list release paused",
    "nr_date.paused": "the Network Rail date emails paused",
    "auto_chase.enabled": "the chasers sending by themselves (its text: live, shadow or off)",
    "auto_escalate.enabled": "escalations sending by themselves (its text LIVE to send)",
    "bounce_escalate.enabled": "bounce escalations sending by themselves",
    "auto_recover.enabled": "the daily untracked-order sweep",
    "toolkit.off": "the whole toolkit off: nothing touches Outlook",
    "daily_update.enabled": "the Region 2 Updates reply drafted at 15:30 (off since his 04/12)",
}
STARTUP_NAME = "DHL engine watchdog.cmd"
NO_WINDOW = 0x08000000
DETACHED = 0x00000008 | 0x00000200                   # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
BREAKAWAY = 0x01000000                               # CREATE_BREAKAWAY_FROM_JOB: outlives the bridge's own restarts


def _flags(extra=0):
    return (NO_WINDOW | extra) if os.name == "nt" else 0


def _powershell(command, timeout=40):
    return subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True,
                          timeout=timeout, creationflags=_flags())


def processes(run=_powershell):
    """[{pid, parent, line}] for every python.exe / pythonw.exe on the PC."""
    out = run("Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe' or Name='python.exe'\" | "
              "Select-Object ProcessId,ParentProcessId,CommandLine | ConvertTo-Json -Compress")
    text = (getattr(out, "stdout", "") or "").strip()
    if not text:
        return []
    rows = json.loads(text)
    rows = rows if isinstance(rows, list) else [rows]
    return [{"pid": int(r.get("ProcessId") or 0), "parent": int(r.get("ParentProcessId") or 0),
             "line": str(r.get("CommandLine") or "")} for r in rows if isinstance(r, dict)]


def engine_parts(procs, me=None):
    """{script: [pid, ...]} for the engine's own processes - never the bridge, never this process, no other python."""
    me = os.getpid() if me is None else me
    parts = {}
    for p in procs:
        low = p["line"].lower()
        if p["pid"] == me or "ctms_bridge.py" in low:
            continue
        for script in ENGINE_SCRIPTS:
            if script in low:
                parts.setdefault(script, []).append(p["pid"])
                break
    return parts


def _said(parts):
    return ", ".join(f"{s} x{len(v)}" if len(v) > 1 else s for s, v in parts.items())


def switches(engine=None):
    engine = engine or ENGINE
    return {name: os.path.exists(os.path.join(engine, name)) for name in SWITCHES}


def status(run=_powershell, engine=None):
    parts = engine_parts(processes(run))
    on = switches(engine)
    said = (f"The engine is running ({_said(parts)})" if parts else "The engine is not running") + \
        f". Switches on: {', '.join(n for n, v in on.items() if v) or 'none'}."
    return said, {"kind": "engine", "parts": parts, "switches": on}


def _taskkill(pid):
    return subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, text=True, timeout=30,
                          creationflags=_flags())


def stop(run=_powershell, kill=_taskkill, settle=1.0):
    """The watchdog first (or it starts the supervisor again within 90 s), then the supervisor, then whatever of the
    engine is left - each with its children (taskkill /T), so the jobs it started go with it."""
    stopped = []
    for script in ENGINE_SCRIPTS:
        for pid in engine_parts(processes(run)).get(script, []):
            kill(pid)
            stopped.append(f"{script} ({pid})")
        if stopped and settle:
            time.sleep(settle)
    left = engine_parts(processes(run))
    if left:
        return False, f"Still running after the stop: {_said(left)}. Nothing else was touched.", \
            {"kind": "engine", "stopped": stopped, "left": left}
    return True, ("Stopped: " + ", ".join(stopped) + "." if stopped else "The engine wasn't running."), \
        {"kind": "engine", "stopped": stopped, "left": {}}


def _pythonw():
    exe = sys.executable
    cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return cand if os.path.exists(cand) else exe


def _spawn(argv, cwd):
    try:
        return subprocess.Popen(argv, cwd=cwd, close_fds=True, creationflags=_flags(DETACHED | BREAKAWAY))
    except OSError:                                  # a job that won't let its children break away
        return subprocess.Popen(argv, cwd=cwd, close_fds=True, creationflags=_flags(DETACHED))


def start(run=_powershell, spawn=_spawn, wait=20.0, engine=None):
    """The watchdog, the way his Startup line starts it; it starts the supervisor itself, which starts the rest."""
    engine = engine or ENGINE
    parts = engine_parts(processes(run))
    if parts.get("desk_watchdog.pyw") or parts.get("supervisor.py"):
        return True, f"The engine is running already ({_said(parts)}).", {"kind": "engine", "parts": parts}
    spawn([_pythonw(), os.path.join(engine, "desk_watchdog.pyw")], engine)
    end = time.time() + wait
    while True:
        parts = engine_parts(processes(run))
        if parts.get("supervisor.py"):
            return True, f"Started: {_said(parts)}.", {"kind": "engine", "parts": parts}
        if time.time() >= end:
            return bool(parts), ("The watchdog started but the supervisor isn't up yet - look again in a minute "
                                 f"({_said(parts) or 'nothing seen'})."), {"kind": "engine", "parts": parts}
        time.sleep(2)


def set_switch(name, on, text="", engine=None):
    """One of SWITCHES on (the file there, with its text) or off (the file gone). Any other name is refused."""
    engine = engine or ENGINE
    name = str(name or "").strip()
    if name not in SWITCHES:
        raise ValueError(f"'{name[:60]}' isn't one of the switches: {', '.join(SWITCHES)}")
    path = os.path.join(engine, name)
    if on:
        with open(path, "w", encoding="utf-8") as f:
            f.write(str(text or ""))
    elif os.path.exists(path):
        os.remove(path)
    return f"{name} {'ON' if on else 'off'} ({SWITCHES[name]})" + (f", text '{text}'" if on and text else "") + "."


def preflight(run=subprocess.run, engine=None):
    """engine_preflight.py, from the toolkit folder; its report comes back whole."""
    engine = engine or ENGINE
    p = run([sys.executable, os.path.join(engine, "work_pc", "engine_preflight.py")], cwd=engine, capture_output=True,
            text=True, timeout=240, creationflags=_flags())
    out = (getattr(p, "stdout", "") or "")
    begin, end = "----- BEGIN ENGINE PREFLIGHT -----", "----- END ENGINE PREFLIGHT -----"
    start_at, end_at = out.find(begin), out.find(end)
    report = out[start_at + len(begin):end_at].strip() if 0 <= start_at < end_at else out.strip()[-12000:]
    verdict = report[report.find("VERDICT"):].split("\n")[1].strip() if "VERDICT" in report else "no verdict printed"
    return bool(report), f"Preflight: {verdict}", {"kind": "preflight", "report": report[-12000:]}


def startup_folder():
    return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Microsoft", "Windows", "Start Menu",
                        "Programs", "Startup")


def autostart(on, folder=None, engine=None):
    """The engine's line in his Startup folder: a one-line .cmd, no admin rights, deleted to undo."""
    engine = engine or ENGINE
    path = os.path.join(folder or startup_folder(), STARTUP_NAME)
    if on:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="ascii", errors="replace", newline="\r\n") as f:
            f.write("@rem Starts the toolkit's engine (its watchdog) when you log in - made by the bridge. "
                    "Delete this file to stop that.\n")
            f.write(f'@start "" "{_pythonw()}" "{os.path.join(engine, "desk_watchdog.pyw")}"\n')
        return f"The engine now starts at logon ({path})."
    if os.path.exists(path):
        os.remove(path)
        return "The engine no longer starts at logon."
    return "The engine wasn't set to start at logon."
