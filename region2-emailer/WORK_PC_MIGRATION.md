# Moving the whole toolkit onto the work PC

**Goal:** everything — engine, dashboard, agents, CTMS automation — runs on the
work PC, and the home PC is no longer in the loop.

**Status (30/11/2026): happening, and not by choice.** DHL has shut the home
PC out of the mailbox: its Outlook has been "cached disconnected" since the
evening of 27/11, and signing in again is refused from that PC. Everything
that touches DHL email moves to the work PC. §0 is what changed for that; the
rest is the runbook as before, brought up to date. Nothing has been run on the
work PC yet.

This is feasible. The engine needs Classic Outlook, four pip packages and
nothing else (see [`requirements.txt`](requirements.txt)) — no external
binaries, no hardcoded paths. But two things decide whether it *works*, and
neither is a dependency problem. Read §1 before doing anything.

---

## 0. What changed on 30/11

**His answers.**

- The work PC may be off at night and at weekends. The timed jobs catch up
  when he logs on (that settles §1.2).
- No Claude on the work PC for now. The inbox assistant uses its word rules
  there; Claude stays at home and works through the dashboard.
- One look-only morning before anything sends (step 9).

**His Outlook comes first.** Classic Outlook answers other programs on the
same thread that draws its window, so while a background job reads mail his
Outlook stutters. On the work PC he is in that Outlook all day, so:

- **Idle gate** (`outlook_gate.py`): a timed job starts only after 120 s with
  no key press or click (the minute monitor: 60 s). After 30 minutes of steady
  work the monitor still runs once, so new mail is never missed for long.
  Presses from the dashboard are never held.
- Already live since 30/11: a newly started Outlook settles for 5 minutes
  before any job, jobs keep a 30 s breather between them, and a job that
  leaves Outlook frozen for 90 s is stopped and Outlook rests for 5 minutes.
- `_gate_jobs.log` records each job's time on Outlook. A job over ~20 s gets
  slimmed before sends go on.

**One way out for email** (`send_guard.py`). Every send in the toolkit goes
through `send_guard.send`, and a test fails the build on a bare `.Send()`
anywhere else. It refuses while Outlook is not connected to the server, so an
email is never reported "sent" while it sits in an Outbox — which is exactly
what the home PC did after 27/11.

**Look-only** — an empty file `look_only.on` in the toolkit folder. Everything
reads and decides, but every would-be email is saved to Drafts as
"[LOOK-ONLY] <subject>" and logged in `_look_only.jsonl`. Nothing leaves, and
no job records a send it did not make. The dashboard shows a Look-only strip.
Delete the file to send for real.

**Getting there without USB or git.**

- Code: the bridge's own update, `python ctms_remote.py update --all` (step 2).
- Packages: `python work_pc\pip_here.py`, pip through DHL's proxy (§4.1).
- State: zips through the dashboard's Files (§2, steps 4 and 7).
- The agent reaches the dashboard through DHL's proxy, read from the same PAC
  file the bridge uses.

---

## 1. The two things that actually decide this

### 1.1 Two machines on one mailbox will double-send. There is no guard.

This is the one that can hurt a real customer, so it comes first.

Every single-instance lock in the codebase binds `127.0.0.1` — watchdog 8785,
supervisor 8786, control plane 8787, agents 8788/8789, chase run 8790,
wait-list release 8791. They are **same-machine locks only**. And the "already
chased today" claim is written to the **local** `tracker.json`:

```python
# phase2.py — claim_chase()
if r.get("last_chased_at") == today:
    return False                 # already claimed by another run
```

Two PCs means two `tracker.json` files. Each claims independently, each sends.
`IS_LOCAL` does not help — it was designed to separate two agents on **one**
PC, and both machines would consider themselves local.

The toolkit has already caused this exact incident once (every chaser sent
twice, a wait-list email twice) and the whole `IS_LOCAL` design exists because
of it. A cross-machine version of it would be worse, because nothing in the
code can currently detect it.

**So the cutover is hard, not gradual.** The home PC engine stops *before* the
work PC engine starts. There is no overlap period, no "run both for a week and
see". §4 is written around that.

One softer spot: the wait-list release is safer than the chasers, because it
re-checks Outlook Sent Items (`find_already_emailed`) before sending, and Sent
Items is mailbox-level, so it *is* shared between machines. It would mostly
catch a duplicate. "Mostly" is not a safety model — do the hard cutover anyway.

### 1.2 A laptop that sleeps is not an always-on machine

The timed jobs assume a PC that never stops:

| Job | Cadence | What a sleeping machine costs |
|---|---|---|
| `monitor_tick.py` | 60s | new extracts and replies aren't noticed until you're back |
| `phase2.py check` | 20 min | bookings don't appear on the tracker |
| order index refresh | 15 min | "send one order" gets slow, not broken |
| wait-list release | 3h | **an order due to auto-send can miss its window** |
| wait-list scan | 12h | far-ahead orders aren't captured |
| auto-chasers | 3h (opt-in) | chasers slip a day |
| untracked-order recovery | daily (opt-in) | backlog drains slower |

Most of that is *delay*, and delay is survivable. The wait-list release is the
one with teeth: it exists to auto-send ~14 days before delivery, and
`waitlist_release.py` marks anything whose date passed while waiting as
**MISSED**. A laptop that is off every evening and weekend will eventually
produce a MISSED that a home PC would not have.

`engine_preflight.py` reads the actual power settings on the machine and tells
you what they are. If the answer is "sleeps after 30 minutes", the options are:

- set sleep and hibernate to **never on AC**, and lid-close to **do nothing**,
  and leave it docked and plugged in overnight (needs to be allowed by policy);
- or accept the delays, and move only the wait-list release to something
  always-on (that would be the cloud — it is the only always-on piece we have);
- or keep the home PC purely as the timer and run everything else here, which
  is not "everything on the work PC" and re-opens §1.1.

**This is the decision the migration hangs on.** Everything else is logistics.

**Decided 30/11: accept the delays.** The work PC can be off at night and at
weekends, and the jobs catch up when he logs on. A wait-list email waiting
over a weekend does not become MISSED; that needs its delivery date to pass.

---

## 2. What has to move

Code comes from GitHub. Data does not — it is gitignored and lives only on the
home PC. `engine_preflight.py` lists exactly what is present and what is not.

**Do not copy by hand from this table.** It has been wrong twice. Use
`work_pc\collect_state.py`, which imports its file list from
`engine_preflight.py`'s `STATE_GROUPS` — one list, so the two cannot drift.
This table is a summary of that list, not the source of truth:

| Group | Files (30/11) | How |
|---|---|---|
| **Irreplaceable** (14) | `_metrics.jsonl`, `_details_learned.json`, `_quotes.json`, `config.json`, `config/team.json`, `synergy_template.xlsx`, `_rail_recipients.json`, **`haulage_request_template.xlsx`**, `_chase_log.jsonl`, `_order_ledger.jsonl`, ... | `backup --no-live` before the cutover |
| **Live state** (37) | `tracker.json`, `waitlist.json`, `_booked_drops.json`, `_adhocs.json`, `order_index.json`, **`_pending_email.json`**, **`_pending_haulier.json`**, **`_pending_batch.json`**, **`_last_recover.txt`**, `_book_journal.json`, `_ctms_todo.json`, `_agent_timers.json`, `_inbox_assist.json`, ... | `backup` again **at cutover**, not before — they change hourly |
| **Rebuildable** (7) | `_hauliers.json`, `_synergy_sites.json`, `_sites.json`, `_ctms_orders.json`, `_road_cache.json`, ... | copied with the rest; rebuilt if lost |
| **Optional** (15) | `cloud.json`, `auto_chase.enabled`, `auto_recover.enabled`, `auto_escalate.enabled`, `bounce_escalate.enabled`, `nr_date.paused`, ... | `--no-optional` on day one; see below |
| **Folder** | `_adhoc_forms\`, the last 30 days only | with every backup |

The list is checked: `tests/test_engine_preflight_state.py` fails the build
when the code names a state file that is in neither `STATE_GROUPS` nor
`NOT_STATE` (files that are in git, the bridge's own, or made fresh on each
PC). On 30/11 it found more than twenty missing — the Book journal, the CTMS
to-do, the chasers' memory and the agent's timers among them.

The **bold** entries were missing when this document was first written, and
each one fails in a way that is hard to attribute:

- `haulage_request_template.xlsx` is 4.4 MB, gitignored by `*.xlsx`, and
  hardcoded at `dts_fill_form.py:17`. Without it **every** Haulage Request Form
  dies with `FileNotFoundError` on a machine that otherwise looks fine.
- The three `_pending_*.json` files each hold an email a human has already
  reviewed and not yet sent. Nothing else records them — the tracker only knows
  about mail that went. Leave them behind and they are gone with no trace.
- `_last_recover.txt` rate-limits the recovery sweep, and the read is wrapped
  in `except: pass`, so its guard **fails open**: arrive without it and the
  sweep runs on the first tick.

**The Optional group is not cosmetic.** `auto_chase.enabled`,
`auto_recover.enabled`, `auto_escalate.enabled` and `bounce_escalate.enabled`
are switches that make the engine act without being asked, and `cloud.json`
arms the second agent against the personal Railway instance (§5). Restoring
the group wholesale turns them all on for the new machine's first tick — the
opposite of step 9. Use `--no-optional`, then add them back one at a time once
a day has gone cleanly: `restore --no-optional` leaves them in the unpacked
folder and says where. (The engine does need `cloud.json` for the dashboard;
copy that one across at step 8.)

`_metrics.jsonl` is the evidence log for the business case — it goes back to
2026-07-19 and cannot be reconstructed. Back it up somewhere that is not either
PC before you start.

**Do not put any of these in the repo.** They are gitignored on purpose.

USB is closed on the work PC, so they travel as zips through the dashboard's
Files. At home, `python work_pc\collect_state.py backup <folder> --push`
copies them into `<folder>`, cuts that into zips of up to 24 MB (the
dashboard takes one file of ~30 MB at most; on 30/11 it came to 5 parts, most
of it forms) and puts each on the dashboard. On the work PC, download every
part from the dashboard's FILES strip into one folder and restore from any one
of them; a missing part stops the restore before anything is copied, even if
the browser renamed a download.

The dashboard keeps Files in its memory only, until it restarts or 12 newer
files push them out. `config/team.json` and `synergy_template.xlsx` carry
colleague and supplier contact details, so do not leave the parts sitting
there: restart the dashboard once the restore is done. Push when nothing in
the FILES strip is still waiting to reach the shared folder, since five parts
push the five oldest files out.

---

## 3. What changes in the topology

Almost nothing, which is the good news:

```
BEFORE                                  AFTER
home PC: engine + 2 agents              work PC: engine + 2 agents + CTMS tools
work PC: CTMS probes only               home PC: Claude only, through the dashboard
Railway: control plane                  Railway: control plane (unchanged)
```

- `supervisor.py`, `agent.py`, `control_plane.py`, the watchdog and every port
  work identically — they were never home-PC-specific, only Windows-specific.
- `IS_LOCAL` keeps working and keeps being necessary: two agents (local + cloud)
  on one PC is exactly the case it was written for.
- The Railway control plane does not change at all. Keep it if you want phone
  access; drop `cloud.json` if you don't, and use `127.0.0.1:8787`.
- The CTMS work stops being a "second agent on a second machine" and becomes
  just another thing this machine does. `CTMS_BOOKING_SPEC.md` §"Where it runs"
  should be updated once this lands — it currently says the rest of the toolkit
  stays on the home PC.

---

## 4. The cutover

Steps 1–5 are safe to do while the home PC carries on working. Step 6 is the
point of no overlap.

1. **Back up** the irreplaceable files from the home PC to somewhere that is
   neither PC.
2. **Code onto the work PC:** the bridge's own update, asked for from home:
   `python ctms_remote.py update --all`. It lays the whole repo into the
   bridge's folder (`%USERPROFILE%\CTMS-bridge`, the toolkit in
   `region2-emailer\` inside it), checks the new code starts, and puts the old
   back if it does not. A GitHub 403 passes; try again a few minutes later. It
   refuses while an engine runs on that PC, so every later update goes: stop
   the watchdog, then the supervisor, update, start the supervisor again.
   Then the packages: `python work_pc\pip_here.py` (§4.1).
3. `python work_pc\engine_preflight.py` — expect green Python/packages/Outlook/
   ports, and read what it says about sleep settings.
4. **State, first pass** (the live state waits for step 7). At home:
   `python work_pc\collect_state.py backup %TEMP%\state-early --no-live --push`.
   On the work PC, download every `state-early` part from the dashboard's
   FILES strip into one folder, then
   `python work_pc\collect_state.py restore <that folder>\state-early.1ofN.zip --no-optional`.
   Any one part finds the rest. `--no-optional` leaves the switches and
   `cloud.json` in the unpacked folder and says where. Re-run the preflight;
   the state list should now be mostly present.
5. **Dry-run what does not send.** Three of these are genuinely inert:
   ```
   python build_drafts.py            (preview only - never sends)
   python metrics.py                 (the evidence summary)
   python tests/test_modules.py      (the modules/ tests)
   python check_sending.py           (reads accounts + Sent Items, sends nothing)
   ```
   Compare the output against the home PC's. Same orders, same counts.

   `python phase2.py check` and `python waitlist_release.py` (no arguments)
   send nothing but still write state: the tracker, and wait-list entries
   marked sent or missed, in the very files copied at step 7. Run them only
   after the cutover, on the work PC, under look-only.
6. **Cutover.** There are **three** ways the engine comes back on the home PC,
   not one, and an earlier version of this step only closed the first. All
   three were confirmed present on the machine:

   | Vector | What it is | Kills it |
   |---|---|---|
   | Startup folder | `DHL Region2 dashboard.vbs` → `desk_watchdog.pyw` → respawns the supervisor within 90s | delete the `.vbs` |
   | Scheduled task | `\DHL Region2 dashboard watchdog`, **Enabled**, daily 08:05, runs `supervisor.py` directly | `schtasks /change /tn "..." /disable` |
   | Desktop icon | `DHL Haulage Desk.lnk` → `desk.pyw open` → `start_desk()` spawns a supervisor if none is running | delete or rename the shortcut |

   Miss the task and the home engine restarts itself at 08:05 the next morning.
   Miss the icon and one habitual double-click does it.

   In this order:
   - close the dashboard,
   - **disable the scheduled task** and **remove the Startup `.vbs`** first —
     while the watchdog is still alive, so nothing can re-arm behind you,
   - kill the watchdog (port 8785), then the supervisor (8786) — watchdog
     first, or it restarts the supervisor within 90 seconds,
   - move the desktop shortcut somewhere harmless,
   - confirm no `python.exe`/`pythonw.exe` with `supervisor.py` in its command
     line remains: `Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'"`.

   **Why this is not "tidy up later".** The engine's timers carry on from
   `_agent_timers.json`, so a home PC that comes back up runs whatever is due
   by its own saved clock — the wait-list release, the chasers, the NR date
   emails — off a copy of the state the work PC is now working from. Without
   that file the "soon" jobs, the wait-list release among them, start within
   minutes. Today the send guard would stop the home PC sending, because its
   Outlook is disconnected, but that is luck, not a lock: the day DHL lets that
   PC back in, nothing stops two machines sending the same email. The only
   cross-machine check is `find_already_emailed`, made once before the send
   loop, and two machines that both make it before either send lands will both
   go ahead.
7. **State, at cutover**, now that nothing at home writes to it:
   `python work_pc\collect_state.py backup %TEMP%\state-cutover --push`
   (the live state is in it this time), and restore it on the work PC as at
   step 4 (with `--no-optional`), from a `state-cutover` part. It lists what it
   will replace and keeps each replaced file as `<name>.bak`. Then restart the
   dashboard (§2).
8. On the work PC: create an empty `look_only.on` in the toolkit folder
   **first**, copy `cloud.json` across from the folder step 7's restore named,
   then `python supervisor.py`, then put the watchdog in the Startup folder.
   The dashboard should show the Look-only strip.
9. **The look-only morning.** Everything reads and decides, and every email
   waits in Drafts as "[LOOK-ONLY] ...". He works as normal and says whether
   Outlook felt slow; `_gate_jobs.log` shows each job's time on Outlook, any
   freeze-guard stop and any wait for him. A job over ~20 s is slimmed before
   sends go on. The drafts are checked against what should have gone, then
   sends come on one kind at a time:
   - create `waitlist_release.paused` and `nr_date.paused`, then delete
     `look_only.on` — the dashboard's presses now send;
   - lift one pause a day: the wait-list release, then the NR date emails;
   - `auto_chase.enabled`, `auto_escalate.enabled`, `bounce_escalate.enabled`
     and `auto_recover.enabled` stay off until a day has gone cleanly, then
     come on one at a time;
   - auto-answers stay in shadow, as at home.

---

### 4.1 When pip cannot reach pypi.org

`WinError 10061 ... actively refused` on a machine whose browser downloads from
GitHub fine is the signature of a corporate proxy: the browser reads the
system proxy (and PAC file) automatically, pip reads neither.

**First try `python work_pc\pip_here.py`.** It reads the PAC file for the
proxy and hands pip the machine's own trusted roots for DHL's certificate, so
checking stays on. What follows is for when it does not get through.

`work_pc\ctms_probe.py` reports the registry proxy settings, the PAC URL and
`netsh winhttp show proxy`, and prints the `pip --proxy` line to try. Three
outcomes:

1. **A real `host:port`** — `pip install --proxy http://host:port -r requirements.txt`.
   Make it permanent in `%APPDATA%\pip\pip.ini`.
2. **A PAC URL only** — pip cannot read a PAC file. Open the PAC URL in the
   browser, read the `PROXY host:port` out of it, and use that. This is also
   the moment to ask IT whether there is an **internal package mirror**
   (Artifactory / Nexus), which is what they will prefer you use anyway:
   `pip install --index-url https://<mirror>/simple -r requirements.txt`.
3. **Blocked outright** — use the offline route below.

**The offline route — wheels on a USB stick.** This works regardless of policy,
and costs nothing extra, because *you have to visit the home PC anyway* for the
state files in §2 and the cutover in step 6. Do both in one trip.

On the **home PC** (which already has all four packages and working internet):

```
cd region2-emailer
pip download -r requirements.txt -d wheels --only-binary :all: ^
    --platform win_amd64 --python-version 312
```

Copy the `wheels` folder onto the same USB stick as the state files. Then on the
**work PC**:

```
pip install --no-index --find-links=wheels -r requirements.txt
```

`--platform`/`--python-version` matter: without them pip downloads wheels for
the machine it is standing on. Both PCs are Windows on Python 3.12 here, so the
values above are right — but check the work PC's version (the preflight prints
it) if that ever stops being true.

USB is closed on the work PC (30/11), so the wheels go the way the state does,
through the dashboard's Files:

```
python -c "import sys; sys.path.insert(0, 'work_pc'); import collect_state as c; c.push(c.zip_folder('wheels'))"
```

Download the zip on the work PC, unpack it into a `wheels` folder, then run
the `pip install --no-index` line above.

---

## 5. Risks specific to a corporate machine

None of these are blockers, but finding them at step 8 instead of step 3 costs
a day.

- **Classic Outlook, not New Outlook.** New Outlook has no COM interface at all.
  If IT migrates the machine to New Outlook, the engine stops dead. This is a
  bigger risk on a managed work PC than on a home one, and it is worth knowing
  the rollout plan before committing.
- **Outlook's programmatic-access guard** can throw a "a program is trying to
  send mail on your behalf" prompt, which stalls an unattended send. It is
  normally suppressed when a registered antivirus is present, which a corporate
  build will have — but confirm it at step 5.
- **EDR / antivirus** may take an interest in a Python process driving Outlook
  and opening localhost listeners. Worth clearing with IT *before* it gets
  quarantined mid-day.
- **Startup folder policy.** The preflight checks whether it is writable. If it
  is locked down, Task Scheduler at logon is the fallback.
- **Governance.** A read-only CTMS probe is one conversation. The full toolkit —
  contact lists, order state, an agent polling a personal Railway instance from
  a corporate machine — is a different and much bigger one.
  `SESSION_CONTEXT.md` §13 already flags moving off the personal Railway
  instance as a prerequisite for team rollout; running it *from* a work machine
  brings that forward. Have that conversation before step 6, not after.

---

## 6. Rollback

Keep the home PC intact — do not delete anything — until the work PC has run
clean for a week. Rolling back is: stop the work PC supervisor and watchdog,
copy the live state back (`collect_state.py` the other way round: backup with
`--push` on the work PC, restore at home), restart the home PC supervisor. The
same hard rule applies in reverse, for the same reason: **only one machine runs
the engine at a time.** And the home PC can only take the engine back once DHL
lets its Outlook connect again: until then the send guard refuses every send
there.
