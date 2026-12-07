"""
His Teams chats read back on the work PC, nothing typed. His 07/12 "Yes, build it", after his question about a
message in Teams couldn't be answered: Teams on the home PC is off limits for now, and the work PC's Send in Teams
(ctms_teams) only sends. The reading is teams_home.py's (26/11), moved here so the bridge can do
it too. Teams answers Windows' UI Automation - the screen-reader layer - once it has been asked (the first look switches
its page's accessibility on, the second sees everything):

  the chat list   a tree of entries: "Unread message Chat Pat Jones (Example Ltd) Away", "Group chat Some Team",
                  "Meeting chat Weekly Catch Up" - who, what kind, unread or not, nothing of the messages
  an open chat    a group "Message List" whose messages are groups named "<text> <sender> [N Like reaction.] Today at
                  HH:MM." with, beside each, texts "<start of the text...> by <sender>", "<sender>" and "Today at HH:MM."

Never a key, never the mouse. `chats` / `unread` only read the list: nothing is opened, nothing marked read. `read`
opens the chat it is given by selecting its entry in Teams' own list (UI Automation; Teams isn't brought forward) -
Teams then marks it read - reads its last messages, and selects again the chat that was showing before. When the list
isn't there to choose from (Teams on another page, or the chat not in it) and the person's address is known, the chat
is opened by Teams' own link instead: that brings Teams forward, so the window that was in front is put back after.

Standard library only, like everything else in work_pc\\.
"""
import os
import re
import time

TREE_ITEM, GROUP, TEXT = 50024, 50026, 50020
UNREAD = "Unread message "
KINDS = ("Group chat", "Meeting chat", "Chat")          # longest first: "Group chat X" is not a "Chat"
STATUSES = ("Available", "Away", "Busy", "Do not disturb", "Offline", "Out of office", "Be right back", "Appear away",
            "Appear offline", "In a meeting", "In a call", "Presenting", "Focusing", "Off work", "(You)")
FLAGS = ("Has external participants", "Has pinned messages", "Has context menu", "Has draft", "Muted", "Pinned",
         "Personal at mention")
DAYS = r"(?:Today|Yesterday|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|\d{1,2}/\d{1,2}(?:/\d{2,4})?)"
WHEN = re.compile(r"^" + DAYS + r"(?: at)? \d{1,2}:\d{2}\.?$")
RECEIPTS = ("Sent", "Seen", "Delivered", "Sending")    # Teams puts its delivery status before his own newest message
WALK_CAP = 15000                                        # UI Automation elements looked at, at most, per walk
OPEN_SECONDS = 12                                       # Teams showing a chat chosen in its list
LINK_SECONDS = 25                                       # ... or opened by its link (ctms_teams.OPEN_SECONDS)
MOST = 60                                               # messages sent back, at most
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


class Stop(Exception):
    pass


# ---------- what the names say (no Windows needed: these are what the tests check)

def _squash(s):
    return " ".join(str(s or "").split())


def parse_chat(name):
    """A chat-list entry's name -> {"title", "kind", "unread", "status", "flags"}; None for anything that isn't a chat
    ("Mentions", "Drafts", "See more", a team or a channel)."""
    n = _squash(name)
    unread = n.startswith(UNREAD)
    if unread:
        n = n[len(UNREAD):]
    kind = next((k for k in KINDS if n.startswith(k + " ")), None)
    if not kind:
        return None
    rest, status, flags = n[len(kind) + 1:], "", []
    changed = True
    while changed:                                       # the status and flags sit at the end, in any order
        changed = False
        for word in STATUSES + FLAGS:
            if rest.endswith(" " + word) or rest == word:
                rest = rest[: -len(word)].rstrip()
                if word in STATUSES and not status:
                    status = word
                elif word in FLAGS:
                    flags.insert(0, word)
                changed = True
    if not rest:
        return None
    return {"title": rest, "kind": kind, "unread": unread, "status": status, "flags": flags}


def pick_chat(chats, want):
    """The one chat `want` names: its whole title (any case), else the one title starting with it, else the one
    containing it. -> the chat, or Stop naming the choices."""
    w = _squash(want).lower()
    if not w:
        raise Stop("Which chat?")
    for test in (lambda t: t == w, lambda t: t.startswith(w), lambda t: w in t):
        hits = [c for c in chats if test(c["title"].lower())]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            raise Stop(f"{len(hits)} chats match {want!r}: " + "; ".join(c["title"] for c in hits[:8]) + " - say which.")
    raise Stop(f"No chat in Teams' list matches {want!r} (the list has {len(chats)}: "
               + "; ".join(c["title"] for c in chats[:12]) + ").")


def senders_in(items):
    """The people the message list names: each message has a text "<start...> by <sender>" and a text "<sender>"."""
    texts = [_squash(n) for k, n in items if k == TEXT and n]
    alone = set(texts)
    out = set()
    for t in texts:
        if " by " in t:
            who = t.rpartition(" by ")[2].strip()
            if who in alone:                              # seen on its own too: a sender, not a message saying "by"
                out.add(who)
    return sorted(out, key=len, reverse=True)


def parse_messages(items, me=""):
    """The open chat's messages, oldest first -> [{"sender", "when", "text", "reactions"}], out of its UI Automation
    elements (control type, name) under "Message List". A message group is named "<text> <sender> [N Like reaction.]
    Today at HH:MM." - its sender is one the list names, so text and sender part where that name ends. A deleted
    message, a date line or anything else that names nobody is left out. His own messages (`me`) lose the "Sent " /
    "Seen " Teams puts in front of the newest one."""
    senders = senders_in(items)
    out = []
    for kind, name in items:
        if kind != GROUP or not name:
            continue
        n = _squash(name)
        for who in senders:
            m = re.search(re.escape(" " + who) + r"(?: (?P<r>\d+ [^.]*? reactions?\.))? (?P<when>" + DAYS
                          + r"(?: at)? \d{1,2}:\d{2})\.?$", n)
            if m and m.start() > 0:
                text = n[:m.start()].strip()
                if me and who == me:
                    first, _, rest = text.partition(" ")
                    if first in RECEIPTS and rest:
                        text = rest
                out.append({"sender": who, "when": m.group("when"), "text": text,
                            "reactions": (m.group("r") or "").rstrip(".")})
                break
    return out


def title_is(window_title, chat_title):
    """Is Teams' window showing that chat? "Chat | <title> | Microsoft Teams" - his own chat adds "(You)" after the
    name, so the middle part is the title or starts with it and a space."""
    parts = [p.strip().lower() for p in _squash(window_title).split(" | ")]
    want = _squash(chat_title).lower()
    return len(parts) >= 3 and (parts[1] == want or parts[1].startswith(want + " "))


def page_chat(window_title):
    """The chat Teams' window is showing ("Chat | <title> | Microsoft Teams" -> "<title>"); "" on any other page."""
    parts = [p.strip() for p in _squash(window_title).split(" | ")]
    return parts[1] if len(parts) >= 3 and parts[0].lower() == "chat" else ""


# ---------- Teams itself (Windows only)

def _teams():
    import ctms_tabs
    import ctms_teams
    return ctms_tabs, ctms_teams


def main_window():
    """Teams' main window -> (hwnd, title), the one showing a chat when there are several; Stop when Teams isn't up."""
    _, ctms_teams = _teams()
    wins = ctms_teams.windows()
    if not wins:
        raise Stop("Teams isn't open on this PC (no Teams window) - nothing read.")
    return next((w for w in wins if page_chat(w[1])), wins[0])


class _Uia:
    """UI Automation for one job on this thread, released at the end."""

    def __enter__(self):
        ctms_tabs, _ = _teams()
        self.ole = ctms_tabs.ole32
        self.hr = self.ole.CoInitializeEx(None, 0)
        self.s = ctms_tabs._Session()
        return self.s

    def __exit__(self, *exc):
        try:
            self.s.close()
        finally:
            if self.hr >= 0:
                self.ole.CoUninitialize()
        return False


def _walk(s, root, keep, cap=WALK_CAP):
    """Breadth first from root -> [(element, control type, name)] of what `keep(type, name)` wants, in that order."""
    out, seen, level = [], 0, [root]
    while level and seen < cap:
        deeper = []
        for el in level:
            for ch in s.children(el):
                seen += 1
                kind = s.control_type(ch)
                nm = s.name(ch) or ""
                if keep(kind, nm):
                    out.append((ch, kind, nm))
                deeper.append(ch)
                if seen >= cap:
                    break
        level = deeper
    return out


def _chat_entries(s, hwnd):
    """[(element, chat)] for each chat in the list, top first."""
    found = _walk(s, s.element(hwnd), lambda k, n: k == TREE_ITEM and bool(n))
    out = []
    for el, _, nm in found:
        c = parse_chat(nm)
        if c:
            out.append((el, c))
    return out


def _entries(s, hwnd):
    """The chat list's entries, looked at twice if need be: the first look switches Teams' accessibility on."""
    got = _chat_entries(s, hwnd)
    if not got:
        time.sleep(1.0)
        got = _chat_entries(s, hwnd)
    return got


def _window_title(hwnd):
    import ctms_window
    return ctms_window._text(hwnd)


def _select(s, hwnd, el, title, seconds=OPEN_SECONDS):
    """Select a chat's entry in Teams' list (no keys, no mouse) -> whether Teams then shows that chat."""
    if title_is(_window_title(hwnd), title):
        return True
    if not s.select(el):
        return False
    end = time.time() + seconds
    while time.time() < end:
        if title_is(_window_title(hwnd), title):
            return True
        time.sleep(0.4)
    return False


def _message_items(s, hwnd):
    """(control type, name) of everything under the open chat's "Message List", breadth first."""
    lists = _walk(s, s.element(hwnd), lambda k, n: k == GROUP and n == "Message List", cap=WALK_CAP)
    if not lists:
        return []
    return [(k, n) for _, k, n in _walk(s, lists[0][0], lambda k, n: k in (TEXT, GROUP) and bool(n))]


def _messages(s, hwnd, me):
    msgs = []
    for _ in range(4):                                  # Teams draws the messages for UI Automation on asking
        msgs = parse_messages(_message_items(s, hwnd), me)
        if msgs:
            break
        time.sleep(1.0)
    return msgs


def _by_link(email):
    """Teams' own link for the chat with that address -> (hwnd, title) of the window once it shows that chat."""
    _, ctms_teams = _teams()
    words = ctms_teams.name_words(email)
    os.startfile(ctms_teams.chat_link(email))
    end = time.time() + LINK_SECONDS
    while time.time() < end:
        hit = next(((h, t) for h, t in ctms_teams.windows() if ctms_teams.is_chat_with(t, words)), None)
        if hit:
            return hit
        time.sleep(0.5)
    raise Stop(f"Teams didn't open the chat with {email} in time - nothing read.")


def _foreground():
    import ctms_window
    return ctms_window.user32.GetForegroundWindow()


def _to_front(hwnd):
    import ctms_act
    ctms_act.to_front(hwnd)


def chats():
    """Every chat in Teams' list -> [chat]. Reads only: nothing opened, nothing marked read."""
    hwnd, _ = main_window()
    with _Uia() as s:
        return [c for _, c in _entries(s, hwnd)]


def unread():
    return [c for c in chats() if c["unread"]]


def read(want, n=15, email=""):
    """The last `n` messages of the chat `want` names -> (chat, [message]). It is opened by selecting it in Teams' list
    (Teams marks it read), else - Teams not on its chat list, or the chat not in it - by Teams' link for `email`. The
    chat that was showing before is selected again after, and a window the link brought Teams over is put back."""
    want = _squash(want)
    email = str(email or "").strip()
    if email and not EMAIL.fullmatch(email):
        raise Stop(f"{email[:60]!r} isn't an email address - nothing read.")
    if not want and not email:
        raise Stop("Which chat?")
    n = max(1, min(int(n or 15), MOST))
    hwnd, before = main_window()
    front = None
    try:
        with _Uia() as s:
            entries = _entries(s, hwnd)
            me = next((c["title"] for _, c in entries if c["status"] == "(You)"), "")
            chat = None
            if entries and want:
                try:
                    chat = pick_chat([c for _, c in entries], want)
                except Stop:
                    if not email:
                        raise
            if chat is not None:
                el = next(e for e, c in entries if c is chat)
                if not _select(s, hwnd, el, chat["title"]):
                    raise Stop(f"Teams' list wouldn't open the chat {chat['title']!r} - nothing read.")
            elif email:
                front = _foreground()
                hwnd, shown = _by_link(email)
                entries = _entries(s, hwnd)
                me = me or next((c["title"] for _, c in entries if c["status"] == "(You)"), "")
                chat = next((c for _, c in entries if title_is(shown, c["title"])), None) or {
                    "title": page_chat(shown) or email, "kind": "Chat", "unread": False, "status": "", "flags": []}
            else:
                raise Stop("Teams isn't showing its chat list (it's on another page, or minimised) - nothing read. "
                           "Open Teams' Chat page, or ask for one of the DHL NOC people, whose address opens the chat "
                           "by Teams' own link.")
            msgs = _messages(s, hwnd, me)
            # Teams left as it was: the chat that was showing before, selected again
            if page_chat(before) and not title_is(before, chat["title"]):
                back = next(((e, c) for e, c in entries if title_is(before, c["title"])), None)
                if back is not None:
                    try:
                        _select(s, hwnd, back[0], back[1]["title"], seconds=4)
                    except Exception:
                        pass                             # never a reason to lose what was read
    finally:
        if front and int(front) != int(hwnd):
            try:
                _to_front(front)                         # the screen handed back as it was
            except Exception:
                pass
    return chat, msgs[-n:]
