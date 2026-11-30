"""The state that moves with the engine (30/11 - the move onto the work PC): every state file the code names is in
engine_preflight.STATE_GROUPS (carried) or NOT_STATE (in git, the bridge's own, or made fresh on each PC), and
collect_state carries it as one zip through the dashboard's Files - USB is closed on the work PC - with only the recent
ad hoc forms. Temp folders and made-up files only.

    python -m pytest tests/test_engine_preflight_state.py
"""
import ast
import base64
import json
import os
import re
import sys
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "work_pc"))
import collect_state as C  # noqa: E402
import engine_preflight as P  # noqa: E402

LOOKS = re.compile(r"^(_[\w.\-]+\.(json|jsonl|txt|cfg|flag|log|csv)|[\w\-]+\.(enabled|paused|off|on)|"
                   r"[\w\-]+\.jsonl?)$")


def _named_in_code():
    found = {}
    skip = {"tests", "node_modules", ".git", "__pycache__", "web", "dist", "py32"}
    for dirpath, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in skip]
        for fn in files:
            if not fn.endswith(".py"):
                continue
            path = os.path.join(dirpath, fn)
            try:
                tree = ast.parse(open(path, encoding="utf-8", errors="replace").read())
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and LOOKS.match(node.value):
                    found.setdefault(node.value, set()).add(os.path.relpath(path, ROOT))
    return found


def test_every_state_file_the_code_names_is_carried_or_said_why_not():
    carried = {os.path.basename(name) for _g, items in P.STATE_GROUPS for name, _why in items}
    left = {name: sorted(where) for name, where in _named_in_code().items()
            if name not in carried and name not in P.NOT_STATE}
    assert not left, ("add these to engine_preflight.STATE_GROUPS (state to carry) or NOT_STATE (with why): "
                      + "; ".join(f"{n} ({', '.join(w)})" for n, w in sorted(left.items())))


def test_the_state_travels_as_one_zip_with_only_the_recent_forms(tmp_path, monkeypatch):
    home, work, bundle = tmp_path / "home", tmp_path / "work", tmp_path / "dhl-state"
    (home / "config").mkdir(parents=True)
    (home / "tracker.json").write_text('{"records": []}', encoding="utf-8")
    (home / "_book_journal.json").write_text('{"jobs": {}}', encoding="utf-8")
    (home / "config" / "team.json").write_text('{"members": []}', encoding="utf-8")
    forms = home / "_adhoc_forms"
    forms.mkdir()
    (forms / "new form.xlsx").write_text("recent", encoding="utf-8")
    old = forms / "old form.xlsx"
    old.write_text("old", encoding="utf-8")
    long_ago = time.time() - 90 * 86400
    os.utime(old, (long_ago, long_ago))
    monkeypatch.setattr(C, "ENGINE", str(home))
    assert C.backup(str(bundle), include_live=True, include_optional=False) == 3
    zips = C.zip_folder(str(bundle))
    assert len(zips) == 1 and zips[0].endswith("dhl-state.zip") and os.path.exists(zips[0])
    work.mkdir()
    monkeypatch.setattr(C, "ENGINE", str(work))
    assert C.restore(zips[0]) == 3
    assert (work / "tracker.json").read_text(encoding="utf-8") == '{"records": []}'
    assert (work / "_book_journal.json").exists() and (work / "config" / "team.json").exists()
    assert (work / "_adhoc_forms" / "new form.xlsx").exists()
    assert not (work / "_adhoc_forms" / "old form.xlsx").exists()        # 90 days old: the job is long done


def _big_backup(tmp_path, monkeypatch):
    """A backup of a made-up engine whose forms do not fit in one part (parts of 3 KB here)."""
    home = tmp_path / "home"
    (home / "_adhoc_forms").mkdir(parents=True)
    (home / "tracker.json").write_text('{"records": []}', encoding="utf-8")
    for i in range(4):
        (home / "_adhoc_forms" / f"form {i}.xlsx").write_bytes(os.urandom(1500))    # does not squeeze
    monkeypatch.setattr(C, "ENGINE", str(home))
    bundle = tmp_path / "out" / "dhl-state"
    C.backup(str(bundle), include_live=True, include_optional=False)
    return C.zip_folder(str(bundle), part=3000)


def test_a_big_backup_is_cut_into_parts_and_any_one_part_restores_the_set(tmp_path, monkeypatch):
    zips = _big_backup(tmp_path, monkeypatch)
    n = len(zips)
    assert n >= 2 and [os.path.basename(z) for z in zips] == [f"dhl-state.{i}of{n}.zip" for i in range(1, n + 1)]
    assert all(os.path.getsize(z) < 3000 + 2000 for z in zips)          # a part, plus its own headers
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setattr(C, "ENGINE", str(work))
    assert C.restore(zips[-1]) == 1                                      # handed the LAST part, finds the rest
    assert len(os.listdir(work / "_adhoc_forms")) == 4 and (work / "tracker.json").exists()


def test_a_set_with_a_part_missing_restores_nothing(tmp_path, monkeypatch):
    zips = _big_backup(tmp_path, monkeypatch)
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setattr(C, "ENGINE", str(work))
    os.remove(zips[1])
    assert C.restore(zips[0]) == 0 and os.listdir(work) == []
    renamed = zips[0].replace(".zip", " (1).zip")                        # a browser's second download of part 1
    os.replace(zips[0], renamed)
    assert C.restore(renamed) == 0 and os.listdir(work) == []            # its mark inside says it is 1 of n


def test_no_optional_holds_the_switches_back_and_says_where_they_wait(tmp_path, monkeypatch, capsys):
    home, work = tmp_path / "home", tmp_path / "work"
    home.mkdir()
    work.mkdir()
    (home / "tracker.json").write_text("{}", encoding="utf-8")
    (home / "cloud.json").write_text("{}", encoding="utf-8")
    (home / "auto_chase.enabled").write_text("", encoding="utf-8")
    monkeypatch.setattr(C, "ENGINE", str(home))
    C.backup(str(tmp_path / "s"), include_live=True, include_optional=True)
    zips = C.zip_folder(str(tmp_path / "s"))
    monkeypatch.setattr(C, "ENGINE", str(work))
    capsys.readouterr()
    assert C.restore(zips[0], include_optional=False) == 1
    assert sorted(os.listdir(work)) == ["tracker.json"]
    said = capsys.readouterr().out
    assert "Not restored (--no-optional)" in said and "cloud.json" in said and "auto_chase.enabled" in said


def test_push_puts_each_zip_on_the_dashboards_files(tmp_path, monkeypatch):
    z = tmp_path / "dhl-state.zip"
    z.write_bytes(b"PK zip bytes")
    monkeypatch.setitem(sys.modules, "desk_client",
                        types.SimpleNamespace(desk=lambda: ("https://dash.example", "agent-key")))
    sent = []

    class Answer:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"ok": true}'

    def urlopen(req, timeout=0):
        sent.append((req.full_url, req.get_header("X-auth"), json.loads(req.data)))
        return Answer()

    monkeypatch.setattr(C.urllib.request, "urlopen", urlopen)
    assert C.push([str(z)]) == 1
    url, key, body = sent[0]
    assert url == "https://dash.example/api/files" and key == "agent-key"
    assert body["name"] == "dhl-state.zip" and body["size"] == 12
    assert base64.b64decode(body["data"]) == b"PK zip bytes"


def test_a_zip_that_would_write_outside_its_folder_is_refused(tmp_path):
    import zipfile
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("../escape.json", "{}")
    try:
        C.unzip(str(bad))
        raise AssertionError("it was unpacked")
    except ValueError as e:
        assert "outside" in str(e)
