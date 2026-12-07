"""work_pc/teams_read.py: his Teams chats read back on the work PC, nothing typed (his 07/12 "Yes, build it"). A chat is
opened by selecting it in Teams' list and the chat that was showing is selected again after; with the list not showing,
a DHL NOC person's chat opens by Teams' own link and the window that was in front is put back. A made-up Teams - no
Windows, nothing opened. (What the names say - chats, messages - is tested in test_teams_home.py.)

    python -m pytest -q tests/test_teams_read.py
"""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "work_pc"))
import teams_read as T  # noqa: E402

PAT = {"title": "Pat Jones (Example Ltd)", "kind": "Chat", "unread": True, "status": "Away", "flags": []}
SAM = {"title": "Sam Lee (Example Ltd)", "kind": "Chat", "unread": False, "status": "", "flags": []}
ME = {"title": "Robin Doe (Example Ltd)", "kind": "Chat", "unread": False, "status": "(You)", "flags": []}
MSGS = [{"sender": "Pat Jones (Example Ltd)", "when": "Today at 09:1" + str(i), "text": f"message {i}", "reactions": ""}
        for i in range(5)]


def chat_title(c):
    return f"Chat | {c['title']} | Microsoft Teams"


class FakeTeams:
    """Teams as UI Automation sees it: the window's title, the list's entries, what was selected."""

    def __init__(self, showing, entries):
        self.title, self.entries, self.selected, self.links, self.fronted = showing, entries, [], [], []

    def install(self, monkeypatch):
        t = self

        class Session:
            def select(self, el):
                t.selected.append(el["title"])
                t.title = chat_title(el)
                return True

        class Uia:
            def __enter__(self):
                return Session()

            def __exit__(self, *exc):
                return False

        def by_link(email):
            t.links.append(email)
            t.title = chat_title(PAT)
            t.entries = [ME, PAT, SAM]                   # the link moved Teams to its chat page: the list is there
            return 2, t.title

        monkeypatch.setattr(T, "main_window", lambda: (1, t.title))
        monkeypatch.setattr(T, "_Uia", Uia)
        monkeypatch.setattr(T, "_chat_entries", lambda s, hwnd: [(c, c) for c in t.entries])
        monkeypatch.setattr(T, "_window_title", lambda hwnd: t.title)
        monkeypatch.setattr(T, "_messages", lambda s, hwnd, me: list(MSGS) if t.title == chat_title(PAT) else [])
        monkeypatch.setattr(T, "_by_link", by_link)
        monkeypatch.setattr(T, "_foreground", lambda: 99)
        monkeypatch.setattr(T, "_to_front", lambda hwnd: t.fronted.append(hwnd))
        monkeypatch.setattr(T.time, "sleep", lambda s: None)
        return self


def test_page_chat_is_the_chat_the_window_shows():
    assert T.page_chat("Chat | Pat Jones (Example Ltd) | Microsoft Teams") == "Pat Jones (Example Ltd)"
    assert T.page_chat("Activity | Microsoft Teams") == ""
    assert T.page_chat("Calendar | Week | Microsoft Teams") == ""


def test_a_chat_is_opened_from_the_list_read_and_the_one_showing_before_put_back(monkeypatch):
    teams = FakeTeams(chat_title(SAM), [ME, PAT, SAM]).install(monkeypatch)
    chat, msgs = T.read("pat", n=3)
    assert chat is PAT and msgs == MSGS[-3:]                  # the last three, oldest first
    assert teams.selected == [PAT["title"], SAM["title"]]     # opened, read, and Sam's chat showing again
    assert teams.links == [] and teams.fronted == []          # no link, Teams never brought forward


def test_the_chat_already_showing_is_read_where_it_is(monkeypatch):
    teams = FakeTeams(chat_title(PAT), [ME, PAT, SAM]).install(monkeypatch)
    chat, msgs = T.read("Pat Jones", n=15)
    assert chat is PAT and msgs == MSGS and teams.selected == []


def test_with_teams_on_another_page_a_noc_persons_chat_opens_by_its_link(monkeypatch):
    teams = FakeTeams("Activity | Microsoft Teams", []).install(monkeypatch)
    chat, msgs = T.read("pat", n=2, email="pat.jones@example.com")
    assert teams.links == ["pat.jones@example.com"] and chat is PAT and msgs == MSGS[-2:]
    assert teams.fronted == [99]                              # the window that was in front, put back
    assert teams.selected == []                               # Activity wasn't a chat: nothing to select again


def test_a_name_not_in_the_list_falls_back_to_the_link_only_with_an_address(monkeypatch):
    teams = FakeTeams(chat_title(SAM), [ME, SAM]).install(monkeypatch)
    with pytest.raises(T.Stop, match="No chat in Teams' list matches 'pat'"):
        T.read("pat")
    assert teams.links == [] and teams.selected == []
    chat, msgs = T.read("pat", email="pat.jones@example.com")
    assert teams.links == ["pat.jones@example.com"] and chat is PAT and msgs == MSGS
    assert teams.selected == [SAM["title"]] and teams.fronted == [99]


def test_no_list_and_no_address_stops_with_nothing_opened(monkeypatch):
    teams = FakeTeams("Calendar | Microsoft Teams", []).install(monkeypatch)
    with pytest.raises(T.Stop, match="isn't showing its chat list"):
        T.read("pat")
    assert teams.links == [] and teams.selected == [] and teams.fronted == []


def test_a_bad_address_or_no_chat_is_refused_before_teams_is_looked_at(monkeypatch):
    monkeypatch.setattr(T, "main_window", lambda: pytest.fail("Teams was looked at"))
    with pytest.raises(T.Stop, match="isn't an email address"):
        T.read("pat", email="pat jones")
    with pytest.raises(T.Stop, match="Which chat"):
        T.read("  ")


def test_the_list_reads_who_wrote_unread_and_opens_nothing(monkeypatch):
    teams = FakeTeams(chat_title(SAM), [ME, PAT, SAM]).install(monkeypatch)
    assert T.chats() == [ME, PAT, SAM] and T.unread() == [PAT]
    assert teams.selected == [] and teams.links == []
