"""How the agent reaches the dashboard (agent._opener, 30/11 - the engine moving onto the work PC, which sits behind
DHL's PAC-configured proxy that urllib can't read on its own): the local control plane is never proxied, the
dashboard goes through the PAC's proxy when there is one, and a PC with none (the home PC) is as before. No network.

    python -m pytest tests/test_agent_proxy.py
"""
import os
import sys
import types
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import agent  # noqa: E402


def _proxies(opener):
    """The proxies the opener will use - {} when none (an empty ProxyHandler isn't even added: direct)."""
    return next((h.proxies for h in opener.handlers if isinstance(h, urllib.request.ProxyHandler)), {})


def test_the_local_control_plane_is_never_proxied(monkeypatch):
    monkeypatch.setattr(agent, "_OPENER", {})
    monkeypatch.setattr(agent, "BASE", "http://127.0.0.1:8787")
    monkeypatch.setitem(sys.modules, "pip_here", types.SimpleNamespace(proxy_from_pac=lambda: "proxy.example:8080"))
    assert _proxies(agent._opener()) == {}


def test_the_dashboard_goes_through_the_pac_proxy_once(monkeypatch):
    asked = []
    monkeypatch.setattr(agent, "_OPENER", {})
    monkeypatch.setattr(agent, "BASE", "https://desk.example.app")
    monkeypatch.setitem(sys.modules, "pip_here", types.SimpleNamespace(
        proxy_from_pac=lambda: asked.append(1) or "proxy.example:8080"))
    first = agent._opener()
    assert _proxies(first) == {"http": "http://proxy.example:8080", "https": "http://proxy.example:8080"}
    assert agent._opener() is first and asked == [1]                     # worked out once, not on every call


def test_a_pc_with_no_proxy_reaches_the_dashboard_as_before(monkeypatch):
    monkeypatch.setattr(agent, "_OPENER", {})
    monkeypatch.setattr(agent, "BASE", "https://desk.example.app")
    monkeypatch.setitem(sys.modules, "pip_here", types.SimpleNamespace(proxy_from_pac=lambda: None))
    assert isinstance(agent._opener(), urllib.request.OpenerDirector)   # the default handler: environment's proxies


def test_a_pin_with_tracked_on_its_result_line_counts_as_pinned():
    # 04/12: 'PIN_RESULT pinned=1 tracked=0' was read as int('1 tracked') - every pin said NOT pinned
    import agent
    nl = chr(10)
    assert agent.pinned_count(nl.join(['  -> PINNED on the map (map only)', '', 'Pinned 1.',
                                       'PIN_RESULT pinned=1 tracked=0'])) == 1
    assert agent.pinned_count('PIN_RESULT pinned=2 tracked=2' + nl) == 2
    assert agent.pinned_count('PIN_RESULT pinned=1') == 1
    assert agent.pinned_count(nl.join(['NOT FOUND', 'PIN_RESULT pinned=0 tracked=0'])) == 0
    assert agent.pinned_count('') == 0 and agent.pinned_count(None) == 0
