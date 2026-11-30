"""One background Outlook job at a time - and none while Outlook is frozen.

Classic Outlook answers COM calls from other processes on its one UI thread,
so every script talking to it queues behind the others and behind the window
itself. On 02/10/2026 the supervisor's 60-second monitor tick was taking more
than 60 seconds, so ticks piled up - ten at once within ten minutes of a
restart - and each started its own batch build or reply check. Outlook went
"Not Responding", stopped syncing mail for over an hour (hauliers' replies
looked like silence) and sends sat waiting. Three guards stop that:

  single_instance(name)   a second copy of the same job exits at once
  background_slot(wait)   only ONE background Outlook job runs at a time;
                          if the slot stays busy past `wait`, skip this cycle
  outlook_hung()          Outlook's window is Not Responding: don't pile on

All three are Windows kernel objects or window state, so a crash or a kill
can never leave a stale lock behind - Windows frees a mutex the moment the
process holding it dies.

Lighter on Outlook (his 30/11 "you are probably going to have to make the
background processes lighter"). That morning Outlook was opened at 07:46, two
jobs were on it within a minute and it froze; once it came back, every job the
switch had held fired back to back and froze it again, and a job that froze it
ran on until its own 10-30 minute limit. So background work (the timer jobs
through `run` and the two ticks - never a press from the desk) also keeps to:

  rest_reason()           Outlook started under WARMUP ago, or froze in the last
                          COOLDOWN: nothing starts ("" = go ahead)
  breathe()               at least BREATHER seconds of quiet after the last
                          background job before the next one
  the freeze guard        a timer job that keeps Outlook Not Responding for
                          HANG_KILL is stopped (a sending job is waited out,
                          never stopped mid-send) and the cool-down begins

Their state is one small file, REST (gitignored): when the last job ended, how
long it took, and until when the cool-down runs.

User-initiated work from the dashboard (sends, builds, searches) must never
go through background_slot: it would be skipped, and a skipped send is a
silent failure. At most one background job runs alongside it.

    python outlook_gate.py run [--wait SECS] [--timeout SECS] <script.py> [args...]

is the launcher for background jobs fired from timers (agent.py): it takes
the slot (waiting up to SECS, default 0), runs the script, and frees the slot
when it exits. Busy, hung or the dashboard's Toolkit switch off (toolkit_switch)
-> prints SKIP and exits SKIPPED (75) without running, so the caller can tell
"did not run, try again soon" from "ran".

The names are Local\\ (this logon session). That is deliberate: a process in
another session cannot drive this session's Outlook over COM anyway.
"""
import os
import sys
import time
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))

# R2_GATE_SLOT lets a test use its own slot without fighting the live toolkit.
SLOT = os.environ.get("R2_GATE_SLOT") or "Local\\R2_outlook_background_job"
JOB_TIMEOUT = 900          # a background job still running after 15 min is stuck
SKIPPED = 75               # exit code: busy / Outlook hung - nothing was run
WARMUP = 300               # a freshly opened Outlook gets this long to sync before any background job
BREATHER = 30              # quiet seconds between two background jobs
HANG_KILL = 90             # Outlook Not Responding this long under one timer job: it is stopped
COOLDOWN = 300             # after Outlook froze, background jobs rest this long
HANG_POLL = 5              # how often a running job's Outlook is looked at
REST = os.path.join(HERE, "_gate_rest.json")
# He comes first (his 30/11, the engine moving onto the work PC, whose Outlook he works in all day: "I hope it doesn't
# slow my application down on Outlook"). Background work starts only once his keyboard and mouse have been still:
IDLE_JOB = 120             # ...this long, for a timer job
IDLE_TICK = 60             # ...this long, for the light minute monitor
STARVE = 1800              # busy this long with no monitor look: it looks once anyway - new mail never waits for hours

_held = []                 # handles must stay referenced for the process lifetime


def _mutex(name, own):
    import win32event, win32api, winerror
    h = win32event.CreateMutex(None, own, name)
    existed = win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS
    return h, existed


def single_instance(name):
    """True if this is the only copy of `name` running; hold it until exit."""
    try:
        h, existed = _mutex("Local\\R2_single_" + name, True)
    except Exception:
        return True                     # no pywin32: never block the toolkit
    if existed:
        return False
    _held.append(h)
    return True


def named_lock(name, wait=0):
    """Take the lock `name`, waiting up to `wait` seconds. Returns a handle
    (keep it) or None if someone else still holds it after the wait."""
    try:
        import win32event
        h, _ = _mutex(name if "\\" in name else "Local\\R2_lock_" + name, False)
        r = win32event.WaitForSingleObject(h, int(max(0, wait) * 1000))
    except Exception:
        return True                     # no pywin32: behave as before
    # WAIT_ABANDONED (0x80): the last holder died mid-job - the lock is ours.
    if r in (win32event.WAIT_OBJECT_0, getattr(win32event, "WAIT_ABANDONED", 0x80)):
        _held.append(h)
        return h
    return None


def background_slot(wait=0):
    """Take the one background-Outlook slot, waiting up to `wait` seconds.
    Returns a handle (keep it) or None if another background job holds it."""
    return named_lock(SLOT, wait)


def kill_tree(pid):
    """Kill a process AND everything it started. Killing only the parent left
    its child job still hammering Outlook - and, with the parent's lock gone,
    the next job started alongside it."""
    try:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                       capture_output=True, timeout=30,
                       creationflags=0x08000000)
    except Exception:
        pass


def release(slot):
    """Free the slot early (it is freed anyway when the process exits)."""
    try:
        import win32event
        if slot not in (None, True):
            win32event.ReleaseMutex(slot)
    except Exception:
        pass


def self_destruct(seconds):
    """Kill this process and everything it started after `seconds`. A tick
    blocked on a COM call (behind an Outlook prompt, say) holds the slot and
    its single-instance lock until it dies; the supervisor only knows about
    ticks it started itself, so after a supervisor restart nothing would ever
    kill it. This way every tick puts a limit on itself."""
    import threading
    t = threading.Timer(seconds, kill_tree, args=(os.getpid(),))
    t.daemon = True
    t.start()


def outlook_hung():
    """True when Outlook's main window is Not Responding (no input handled for
    5s - the same test Windows uses to grey the window out). Outlook not
    running counts as not hung."""
    try:
        import ctypes
        hwnd = ctypes.windll.user32.FindWindowW("rctrl_renwnd32", None)
        return bool(hwnd) and bool(ctypes.windll.user32.IsHungAppWindow(hwnd))
    except Exception:
        return False


def outlook_started():
    """When the running Outlook started (epoch seconds), from its main window's process - None when it isn't running
    or can't be read. Read through the window, as outlook_hung() is: no extra module, no COM call into Outlook."""
    try:
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        hwnd = user32.FindWindowW("rctrl_renwnd32", None)
        if not hwnd:
            return None
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        h = kernel32.OpenProcess(0x1000, False, pid.value)        # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return None
        try:
            made, gone, kern, user = (wintypes.FILETIME() for _ in range(4))
            if not kernel32.GetProcessTimes(h, ctypes.byref(made), ctypes.byref(gone), ctypes.byref(kern),
                                            ctypes.byref(user)):
                return None
            ticks = (made.dwHighDateTime << 32) | made.dwLowDateTime        # 100 ns since 1601
            return ticks / 1e7 - 11644473600
        finally:
            kernel32.CloseHandle(h)
    except Exception:
        return None


def _rest(path=None):
    import json
    try:
        with open(path or REST, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _rest_save(changes, path=None):
    import json
    d = _rest(path)
    d.update(changes)
    try:
        tmp = os.path.splitext(path or REST)[0] + ".tmp.json"     # ignored by git like the file itself
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
        os.replace(tmp, path or REST)
    except Exception:
        pass                            # never stop the toolkit over its own note
    return d


def _hhmm(t):
    return time.strftime("%H:%M", time.localtime(t))


def rest_reason(now=None, started=None, path=None):
    """Why no background job may start now - "" when one may. Outlook opened under WARMUP ago is still syncing (30/11
    07:46: two jobs on it within a minute and it froze), and after a freeze it gets COOLDOWN to recover before the
    next job (it came back at 08:14 and the next job froze it again at 08:15)."""
    now = time.time() if now is None else now
    until = float(_rest(path).get("until") or 0)
    if until > now:
        return f"Outlook froze lately - background jobs rest till {_hhmm(until)}"
    started = outlook_started() if started is None else started
    if started and 0 <= now - started < WARMUP:
        return f"Outlook only started {int(now - started)}s ago - it settles first"
    return ""


def user_idle_seconds():
    """How long since anyone touched this PC's keyboard or mouse (GetLastInputInfo - as the work PC's
    ctms_window.idle_seconds() tells the CTMS look-ups) - None where that can't be asked."""
    try:
        import ctypes
        from ctypes import wintypes

        class LastInput(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]
        li = LastInput(ctypes.sizeof(LastInput), 0)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
            return None
        return ((ctypes.windll.kernel32.GetTickCount() - li.dwTime) & 0xFFFFFFFF) / 1000.0
    except Exception:
        return None


def busy_reason(need=IDLE_JOB, idle=None):
    """"" when he has left the PC alone for `need` seconds (or it can't be told) - else why background work waits.
    A press from the desk never asks: only the timer jobs and the ticks."""
    idle = user_idle_seconds() if idle is None else idle
    if idle is None or idle >= need:
        return ""
    return f"he is using the PC ({int(idle)}s since the last key or click) - it waits for a {need}s pause"


def note_freeze(why, now=None, path=None):
    """Outlook was found Not Responding: background jobs rest COOLDOWN from now (each look while it stays frozen moves
    the end on, so the rest is counted from when it last was)."""
    now = time.time() if now is None else now
    return _rest_save({"until": now + COOLDOWN, "why": str(why)[:160], "froze_at": now}, path)


def note_end(job, seconds=None, now=None, path=None):
    """A background job is over: the breather before the next counts from now."""
    now = time.time() if now is None else now
    return _rest_save({"ended": now, "job": str(job)[:120],
                       "seconds": None if seconds is None else round(float(seconds), 1)}, path)


def breathe(now=None, sleep=None, path=None):
    """Wait out the rest of the BREATHER since the last background job ended. -> the seconds waited."""
    now = time.time() if now is None else now
    sleep = sleep or time.sleep
    ended = float(_rest(path).get("ended") or 0)
    left = min(BREATHER, ended + BREATHER - now)
    if left > 0:
        sleep(left)
        return left
    return 0


def _watch(p, job, timeout, keep_on_hang, started, now=None, sleep=None, hung=None):
    """A running timer job, its Outlook looked at every HANG_POLL. -> its exit code, "hang" (stopped: Outlook frozen for
    HANG_KILL under it), or "timeout". A job that must not be cut short (one that sends) is never stopped for a freeze:
    the freeze is noted - nothing else starts - and it is left to finish or reach its timeout."""
    now, sleep, hung = now or time.time, sleep or time.sleep, hung or outlook_hung
    frozen_since = None
    noted = False
    while True:
        rc = p.poll()
        if rc is not None:
            return rc
        t = now()
        if t - started >= timeout:
            return "timeout"
        if hung():
            frozen_since = frozen_since or t
            if t - frozen_since >= HANG_KILL:
                note_freeze(f"{job} kept Outlook frozen for {int(t - frozen_since)}s", now=t)
                if not keep_on_hang:
                    return "hang"
                if not noted:
                    print(f"Outlook frozen for {int(t - frozen_since)}s under {job} - it sends, so it is left to "
                          "finish; nothing else starts meanwhile")
                    noted = True
        else:
            frozen_since = None
        sleep(HANG_POLL)


def tick_turn(name, wait):
    """A tick's turn on Outlook (monitor_tick, home_tick - the supervisor fires both every minute): never while Outlook
    is frozen (the freeze is noted, so the cool-down starts), resting or busy with another job; the breather after the
    last job taken; the tick's end noted when it exits, for the next one's breather. -> the slot (keep it) or None."""
    if outlook_hung():
        note_freeze("Outlook was not responding")
        return None
    if rest_reason():
        return None
    if busy_reason(IDLE_TICK if name == "monitor_tick" else IDLE_JOB):
        last = float(_rest().get("tick_" + name) or 0)
        if not (name == "monitor_tick" and time.time() - last >= STARVE):
            return None                 # he is working: the next minute's tick asks again
    slot = background_slot(wait)
    if slot is None:
        return None
    _rest_save({"tick_" + name: time.time()})
    breathe()
    if outlook_hung():                  # it froze while we waited: the slot goes when the tick exits
        note_freeze("Outlook was not responding")
        return None
    import atexit
    atexit.register(note_end, name)
    return slot


def _std(stream):
    """`stream` if it is a real file the child can inherit, else None."""
    try:
        stream.flush()
        stream.fileno()
        return stream
    except Exception:
        return None


def job_lock(argv):
    """The single-instance name of the timer job `argv` (["phase2.py", "check"] -> "job_phase2_py_check"): it
    never runs twice, and toolkit_switch looks at it to say the job is still going."""
    return "job_" + "_".join(os.path.basename(a) for a in argv).replace(".", "_")


def _toolkit_off():
    try:
        import toolkit_switch
        return toolkit_switch.is_off()
    except Exception:
        return False


JOBS_LOG = os.path.join(HERE, "_gate_jobs.log")


def _jobs_log(line):
    """How long each timer job held Outlook - a line each, kept apart from the job's own output (the agent reads that)."""
    try:
        if os.path.exists(JOBS_LOG) and os.path.getsize(JOBS_LOG) > 256 * 1024:
            os.remove(JOBS_LOG)
        with open(JOBS_LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%d/%m %H:%M:%S')} {line}\n")
    except Exception:
        pass


def _stop(p):
    """A job stopped: it AND everything it started. The slot is kept until it has really gone: releasing it while a job
    that would not die is still talking to Outlook puts two background jobs on it at once - the thing this gate
    prevents. -> whether it is still alive."""
    kill_tree(p.pid)
    try:
        p.kill()
        p.wait(timeout=120)
    except Exception:
        pass
    return p.poll() is None


def _run(argv):
    wait, timeout, keep_on_hang = 0.0, JOB_TIMEOUT, False
    while argv[:1] and argv[0] in ("--wait", "--timeout", "--keep-on-hang"):
        if argv[0] == "--keep-on-hang":         # a job that sends: never stopped mid-send for a freeze
            keep_on_hang, argv = True, argv[1:]
            continue
        if argv[0] == "--wait":
            wait = float(argv[1])
        else:
            timeout = float(argv[1])
        argv = argv[2:]
    if not argv:
        print("usage: outlook_gate.py run [--wait SECS] [--timeout SECS] [--keep-on-hang] <script.py> [args...]")
        return 2
    job = " ".join(argv)
    if _toolkit_off():                  # the dashboard's Toolkit switch is off: Outlook is left alone
        print(f"SKIP {job}: the toolkit is switched off")
        return SKIPPED
    if not single_instance(job_lock(argv)):
        print(f"SKIP {job}: already running")
        return SKIPPED
    why = rest_reason() or busy_reason(IDLE_JOB)
    if why:                             # just opened, recovering from a freeze, or he is working
        print(f"SKIP {job}: {why}")
        return SKIPPED
    if outlook_hung():
        note_freeze("Outlook was not responding")
        print(f"SKIP {job}: Outlook is not responding")
        return SKIPPED
    slot = background_slot(wait)
    if slot is None:
        print(f"SKIP {job}: another background Outlook job is running")
        return SKIPPED
    started = None
    try:
        breathe()                       # the last job's breather first
        if outlook_hung():              # it may have frozen while we waited
            note_freeze("Outlook was not responding")
            print(f"SKIP {job}: Outlook is not responding")
            return SKIPPED
        started = time.time()
        # Hand our stdout/stderr to the job EXPLICITLY. The agent runs under
        # pythonw.exe, and a windowless process does not pass its standard
        # handles on by default - the job's output vanished, so the agent never
        # saw the sweep's SWEEP_RESULT or the wait-list send's sent/missed lines.
        p = subprocess.Popen([sys.executable] + argv, cwd=HERE,
                             stdout=_std(sys.stdout), stderr=_std(sys.stderr))
        rc = _watch(p, job, timeout, keep_on_hang, started)
        took = int(time.time() - started)
        if rc == "hang":
            alive = _stop(p)
            _jobs_log(f"{job}: STOPPED after {took}s - Outlook frozen {HANG_KILL}s under it")
            print(f"STOPPED {job}: Outlook stopped responding for {HANG_KILL}s while it ran - background jobs rest till "
                  f"{_hhmm(time.time() + COOLDOWN)}" + (" - and it would not die" if alive else ""))
            return SKIPPED
        if rc == "timeout":
            alive = _stop(p)
            _jobs_log(f"{job}: KILLED after {took}s (its limit)")
            print(f"KILLED {job}: still running after {took}s" + (" - and it would not die" if alive else ""))
            return 1
        _jobs_log(f"{job}: {took}s, exit {rc}")
        return rc
    finally:
        if started is not None:
            note_end(job, time.time() - started)
        release(slot)


if __name__ == "__main__":
    if sys.argv[1:2] == ["run"]:
        sys.exit(_run(sys.argv[2:]))
    print(__doc__)
