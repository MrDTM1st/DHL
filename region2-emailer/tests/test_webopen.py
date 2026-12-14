"""The toolkit's own web calls go through the PC's proxy (14/12): on the work PC a plain urlopen never got out, so the
engine had no road miles and the 65-mile same-day rule never applied (a near Monday delivery held for Network Rail for
nothing).

    python -m pytest tests/test_webopen.py
"""
import io
import json
import os
import sys
import tempfile
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import pytest  # noqa: E402

import hauliers  # noqa: E402
import same_day  # noqa: E402
import webopen  # noqa: E402


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    monkeypatch.setattr(webopen, "_OPENER", [])


def _proxies(op):
    # a ProxyHandler with nothing to proxy isn't kept by the opener at all: direct
    return next((h.proxies for h in op.handlers if isinstance(h, urllib.request.ProxyHandler)), {})


def test_a_pc_behind_a_proxy_goes_through_it(monkeypatch):
    monkeypatch.setattr(webopen, "_proxy", lambda: "proxy.example:8080")
    assert _proxies(webopen.opener()) == {"http": "http://proxy.example:8080", "https": "http://proxy.example:8080"}
    assert webopen.opener() is webopen.opener()               # worked out once


def test_a_pc_with_no_proxy_goes_direct(monkeypatch):
    monkeypatch.setattr(webopen, "_proxy", lambda: None)
    assert "proxy.example" not in json.dumps(_proxies(webopen.opener()))


def test_the_pac_helper_says_nothing_into_our_callers_output(monkeypatch, capsys):
    # pip_here talks ("  PAC: ...") for pip's sake; a caller's stdout may be read as JSON
    webopen._proxy()
    assert capsys.readouterr().out == ""


class _Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_the_road_run_and_the_postcodes_go_through_it(monkeypatch):
    asked = []

    def fake(req, timeout=20):
        url = req if isinstance(req, str) else req.full_url
        asked.append(url)
        if "project-osrm" in url:
            return _Answer(json.dumps({"routes": [{"distance": 59870, "duration": 2810}]}).encode())
        if url.endswith("/postcodes"):
            return _Answer(json.dumps({"result": [
                {"query": "EX9 9ZZ", "result": {"latitude": 54.09, "longitude": -1.39}},
                {"query": "EX1 1AA", "result": {"latitude": 53.71, "longitude": -1.02}}]}).encode())
        raise AssertionError(url)
    monkeypatch.setattr(webopen, "urlopen", fake)
    assert same_day._osrm((54.09, -1.39), (53.71, -1.02)) == {"miles": 37.2, "seconds": 2810}
    with tempfile.TemporaryDirectory() as tmp:
        monkeypatch.setattr(hauliers, "HERE", tmp)
        got = hauliers.geocode(["EX9 9ZZ", "EX1 1AA"])
    assert got["EX9 9ZZ"] == [54.09, -1.39] and got["EX1 1AA"] == [53.71, -1.02]
    assert any("project-osrm" in u for u in asked) and any(u.endswith("/postcodes") for u in asked)


def test_no_way_out_is_not_remembered_as_no_such_outcode(monkeypatch):
    # the outcode fallback cached None on ANY failure, so a postcode it met while the work PC couldn't get out stayed
    # unresolved for good; only postcodes.io's own "not found" is kept now
    def offline(req, timeout=20):
        raise urllib.error.URLError("no route out")
    monkeypatch.setattr(webopen, "urlopen", offline)
    with tempfile.TemporaryDirectory() as tmp:
        monkeypatch.setattr(hauliers, "HERE", tmp)
        got = hauliers.geocode(["ZZ1 9ZZ"])
        assert "OUTCODE:ZZ1" not in got and not got.get("ZZ1 9ZZ")

        def not_found(req, timeout=20):
            url = req if isinstance(req, str) else req.full_url
            if url.endswith("/postcodes"):
                return _Answer(json.dumps({"result": [{"query": "ZZ1 9ZZ", "result": None}]}).encode())
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        monkeypatch.setattr(webopen, "urlopen", not_found)
        got = hauliers.geocode(["ZZ1 9ZZ"])
        assert "OUTCODE:ZZ1" in got and got["OUTCODE:ZZ1"] is None
