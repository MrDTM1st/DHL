"""
Move the local state between machines, without forgetting a file.

On the HOME PC, onto a USB stick:      python collect_state.py backup  D:\\dhl-state
On the WORK PC, from that same stick:  python collect_state.py restore D:\\dhl-state

USB is closed on the work PC (30/11), so the state can also travel as zips through the dashboard's Files:
  home:  python collect_state.py backup  <folder> --push    zips it and puts the zips on the dashboard's Files
  work:  download every zip from the dashboard's FILES strip into one folder, then
         python collect_state.py restore <any one of them>  finds the rest beside it, unpacks, restores
The dashboard takes one file of ~30 MB at most, so a bigger backup is cut into parts: <folder>.1of4.zip ...
(--zip alone writes the zips without putting them anywhere.) Nothing is restored from half a set.
FOLDERS (the ad hoc forms) travel too, their recent files only.

Two flags, both about not arriving hot:
  --no-live      skip the live state (use before cutover, while the home
                 engine is still writing to it)
  --no-optional  skip auto_chase.enabled, auto_recover.enabled and cloud.json,
                 so the new machine's first day is not spent being surprised
                 by jobs that act without asking

The code is on GitHub; the data never is. That data is the whole difference
between an engine that runs and an engine that knows anything - contacts, the
learned corrections, the quote history, the live tracker, and `_metrics.jsonl`,
which goes back to 2026-07-19 and cannot be reconstructed from anything.

The file list is imported from engine_preflight.py rather than repeated here:
two lists is how a backup script ends up not knowing about a file the preflight
is checking for.

Nothing is deleted, ever. `restore` shows you what it is about to overwrite and
makes you confirm; anything it replaces is kept alongside as <name>.bak.
"""
import base64
import json
import os
import re
import shutil
import sys
import tempfile
import time
import urllib.request
import zipfile
from datetime import datetime

from engine_preflight import ENGINE, FOLDERS, STATE_GROUPS

# The dashboard's Files takes one upload of up to 40 MB, which base64 makes ~30 MB of file: parts stay under this.
PART = 24_000_000
PARTS = re.compile(r"^(?P<base>.+)\.(?P<i>\d+)of(?P<n>\d+)\.zip$", re.I)

# Live state is only worth copying once nothing is writing to it - i.e. after
# the home PC engine is stopped. Copying it early gives you a tracker that is
# already stale by the time you cut over.
LIVE = "LIVE STATE"

# The OPTIONAL group is not all cosmetic: auto_chase.enabled and
# auto_recover.enabled are the two switches that make the engine act WITHOUT
# being asked, and cloud.json arms the second agent. Restoring the group
# wholesale therefore turns those on for the new machine's very first tick -
# which is the opposite of the "watch one day with both switches off" step in
# WORK_PC_MIGRATION.md. --no-optional is how you honour that step.
OPTIONAL = "OPTIONAL"


def files_to_move(include_live=True, include_optional=True):
    for title, entries in STATE_GROUPS:
        if not include_live and title.startswith(LIVE):
            continue
        if not include_optional and title.startswith(OPTIONAL):
            continue
        for name, why in entries:
            yield title, name, why


def copy_recent(src, dst, days, now=None):
    """The files in folder src changed in the last `days` days, into dst (made if need be). -> how many."""
    if not os.path.isdir(src):
        return 0
    cut = (now or time.time()) - days * 86400
    n = 0
    for name in os.listdir(src):
        f = os.path.join(src, name)
        if os.path.isfile(f) and os.path.getmtime(f) >= cut:
            os.makedirs(dst, exist_ok=True)
            shutil.copy2(f, os.path.join(dst, name))
            n += 1
    return n


def zip_folder(folder, part=PART):
    """folder -> zips beside it, each under `part` bytes: <folder>.zip when it all fits in one, else
    <folder>.1of3.zip, <folder>.2of3.zip ... (a file bigger than a part goes in one of its own). -> the zips."""
    base = folder.rstrip("\\/")
    files = []
    for b, _dirs, names in os.walk(folder):
        for name in sorted(names):
            full = os.path.join(b, name)
            files.append((full, os.path.relpath(full, folder)))
    made, z, used = [], None, 0
    for full, rel in files:
        size = os.path.getsize(full)
        if z is None or (used and used + size > part):       # size: the most this file can add
            if z is not None:
                z.close()
            z = zipfile.ZipFile(f"{base}.part{len(made) + 1}.tmp", "w", zipfile.ZIP_DEFLATED)
            made.append(z.filename)
            used = 0
        z.write(full, rel)
        used += z.infolist()[-1].compress_size + 200            # + its headers
    if z is not None:
        z.close()
    n = len(made)
    out = [base + ".zip"] if n == 1 else [f"{base}.{i}of{n}.zip" for i in range(1, n + 1)]
    for i, (tmp, final) in enumerate(zip(made, out), 1):
        # each part says inside which it is: a browser that renames a download cannot hide a missing one
        with zipfile.ZipFile(tmp, "a") as z:
            z.writestr(f"_part_{i}of{n}.txt", f"part {i} of {n}\n")
        os.replace(tmp, final)
    return out


def missing_parts(folder):
    """The parts an unpacked set says it has and does not: [] when it is whole (or carries no marks)."""
    marks = [m for m in (re.fullmatch(r"_part_(\d+)of(\d+)\.txt", f) for f in os.listdir(folder)) if m]
    if not marks:
        return []
    n, have = int(marks[0][2]), {int(m[1]) for m in marks}
    return [f"{i} of {n}" for i in range(1, n + 1) if i not in have]


def parts_of(path):
    """One zip of a set -> every zip of the set, in order (a plain <name>.zip is a set of one).
    ValueError naming any part that is not beside it: nothing is restored from half a set."""
    m = PARTS.match(path)
    if not m:
        return [path]
    n = int(m["n"])
    want = [f"{m['base']}.{i}of{n}.zip" for i in range(1, n + 1)]
    missing = [os.path.basename(p) for p in want if not os.path.isfile(p)]
    if missing:
        raise ValueError(f"missing {', '.join(missing)} - download every part into the same folder first")
    return want


def unzip(paths):
    """Backup zips (all the parts of a set) unpacked into one fresh temp folder. -> the folder.
    A path in any of them that would land outside the folder is refused before anything is unpacked."""
    paths = [paths] if isinstance(paths, str) else list(paths)
    dest = tempfile.mkdtemp(prefix="dhl-state-")
    inside = os.path.realpath(dest) + os.sep
    for p in paths:
        with zipfile.ZipFile(p) as z:
            for member in z.namelist():
                if not os.path.realpath(os.path.join(dest, member)).startswith(inside):
                    raise ValueError(f"refused: {member} would land outside the folder")
    for p in paths:
        with zipfile.ZipFile(p) as z:
            z.extractall(dest)
    return dest


def push(paths):
    """The zips onto the dashboard's Files with this PC's key (cloud.json), to download on the other PC.
    -> how many it took. The dashboard keeps Files in memory only: a restart there, or 12 newer files, clears them."""
    sys.path.insert(0, ENGINE)
    from desk_client import desk                                  # the dashboard's address and the key
    url, key = desk()
    took = 0
    for p in paths:
        with open(p, "rb") as f:
            data = f.read()
        body = json.dumps({"name": os.path.basename(p), "size": len(data),
                           "data": base64.b64encode(data).decode()}).encode()
        req = urllib.request.Request(url + "/api/files", data=body, method="POST",
                                     headers={"X-Auth": key, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as r:
            ok = bool(json.loads(r.read() or b"{}").get("ok"))
        print(f"  [{'OK' if ok else '!!'}]  {os.path.basename(p)} {len(data):,} bytes"
              + ("" if ok else " - the dashboard did not take it"))
        took += ok
    return took


def backup(dest, include_live, include_optional=True):
    os.makedirs(dest, exist_ok=True)
    copied = skipped = 0
    for title, name, why in files_to_move(include_live, include_optional):
        src = os.path.join(ENGINE, name)
        if not os.path.exists(src):
            print(f"  [--]  not on this machine: {name}")
            skipped += 1
            continue
        dst = os.path.join(dest, name)
        os.makedirs(os.path.dirname(dst), exist_ok=True)   # config/team.json
        shutil.copy2(src, dst)
        print(f"  [OK]  {name:24} {os.path.getsize(src):>9,} bytes")
        copied += 1
    for folder, days, why in FOLDERS:
        n = copy_recent(os.path.join(ENGINE, folder), os.path.join(dest, folder), days)
        print(f"  [OK]  {folder + chr(92):24} {n} file(s) from the last {days} days - {why}")
    stamp = os.path.join(dest, "_collected_at.txt")
    with open(stamp, "w", encoding="utf-8") as f:
        f.write(f"{datetime.now():%d/%m/%Y %H:%M:%S} from {os.environ.get('COMPUTERNAME', '?')}\n")
        f.write(f"live state included: {include_live}\n")
        f.write(f"optional group included: {include_optional}\n")
    print(f"\n  {copied} copied, {skipped} not present, into {dest}")
    if not include_live:
        print("  Live state was NOT included (--no-live). Take a second backup")
        print("  with live state once the engine here is stopped.")
    if not include_optional:
        print("  OPTIONAL was NOT included (--no-optional): no auto_chase/")
        print("  auto_recover switches, no cloud.json. Copy those by hand later,")
        print("  one at a time, once a day has gone cleanly.")
    return copied


def restore(src, include_optional=True):
    if src.lower().endswith(".zip"):
        try:
            zips = parts_of(src)
        except ValueError as e:
            print(f"  nothing restored: {e}")
            return 0
        if not os.path.isfile(zips[0]):
            print(f"  nothing at {src}")
            return 0
        src = unzip(zips)
        print(f"  {len(zips)} zip(s) unpacked into {src}")
        gone = missing_parts(src)
        if gone:
            print(f"  nothing restored: part {', '.join(gone)} is not here - download every part into one folder")
            return 0
    if not os.path.isdir(src):
        print(f"  nothing at {src}")
        return 0
    stamp = os.path.join(src, "_collected_at.txt")
    if os.path.exists(stamp):
        print("  backup taken: " + open(stamp, encoding="utf-8").read().strip().replace("\n", " | "))
    plan = []
    for title, name, why in files_to_move(True, include_optional):
        s = os.path.join(src, name)
        if os.path.exists(s):
            plan.append((name, os.path.exists(os.path.join(ENGINE, name))))
    if not plan:
        print(f"  no known state files in {src}")
        return 0
    overwrite = [n for n, exists in plan if exists]
    print(f"\n  {len(plan)} file(s) to restore into {ENGINE}")
    if overwrite:
        # Never overwrite live operational state without showing it first - a
        # tracker.json replaced by an older one silently loses orders.
        print(f"  {len(overwrite)} of them ALREADY EXIST and will be replaced")
        print("  (the existing copy is kept as <name>.bak):")
        for n in overwrite:
            print(f"    - {n}")
        if input("\n  Type YES to go ahead: ").strip() != "YES":
            print("  nothing changed.")
            return 0
    done = 0
    for name, exists in plan:
        s, d = os.path.join(src, name), os.path.join(ENGINE, name)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        if exists:
            shutil.copy2(d, d + ".bak")
        shutil.copy2(s, d)
        print(f"  [OK]  {name}")
        done += 1
    for folder, _days, _why in FOLDERS:
        n = copy_recent(os.path.join(src, folder), os.path.join(ENGINE, folder), 10 ** 6)
        if n:
            print(f"  [OK]  {folder + chr(92)} {n} file(s)")
    if not include_optional:
        held = [name for title, name, _why in files_to_move(True, True)
                if title.startswith(OPTIONAL) and os.path.exists(os.path.join(src, name))]
        if held:
            print(f"\n  Not restored (--no-optional), left in {src}:\n    " + ", ".join(held))
            print("  Copy each across by hand when it is wanted (cloud.json first: the dashboard needs it).")
    print(f"\n  {done} restored. Now run:  python work_pc\\engine_preflight.py")
    return done


def main():
    flags = ("--no-live", "--no-optional", "--zip", "--push")
    args = [a for a in sys.argv[1:] if a not in flags]
    include_live = "--no-live" not in sys.argv
    include_optional = "--no-optional" not in sys.argv
    if len(args) != 2 or args[0] not in ("backup", "restore"):
        print(__doc__)
        print("  backup  <folder>  [--no-live] [--no-optional] [--zip | --push]   copy state OUT")
        print("  restore <folder, or one zip of a set> [--no-optional]          copy state IN")
        return 2
    mode, folder = args
    folder = os.path.abspath(folder)
    if os.path.normcase(folder) == os.path.normcase(ENGINE):
        print("  refusing: that is the engine folder itself")
        return 2
    print(f"\n{mode} | engine: {ENGINE}\n")
    if mode == "backup":
        backup(folder, include_live, include_optional)
        if "--zip" in sys.argv or "--push" in sys.argv:
            zips = zip_folder(folder)
            print(f"\n  zipped into {len(zips)}: " + ", ".join(os.path.basename(z) for z in zips))
            if "--push" in sys.argv:
                took = push(zips)
                print(f"  {took} of {len(zips)} on the dashboard's Files" + (
                    " - on the other PC, download them all into one folder" if took == len(zips) else
                    " - NOT all of them: push again before restoring"))
    else:
        restore(folder, include_optional)
    return 0


if __name__ == "__main__":
    sys.exit(main())
