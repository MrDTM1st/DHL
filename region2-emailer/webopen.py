"""Web calls from the toolkit's own Python that work on either PC (14/12).

The work PC sits behind DHL's PAC-configured proxy, which urllib can't read by itself, so a plain urlopen there never
reaches postcodes.io or OSRM. Since the engine moved to the work PC (30/11) the road miles behind the 65-mile same-day
rule had quietly come out as "couldn't be worked out" there: on 14/12 a Monday 10:00 delivery 37 miles from its
yard was put down for a Friday collection and held as "Waiting on Network Rail" for nothing. The proxy comes out of the
PAC the way work_pc/pip_here finds it (the bridge and agent._opener do the same); a PC with no proxy - the home PC - goes
direct, as before. Worked out once a process.
"""
import contextlib
import importlib.util
import io
import os
import ssl
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
_OPENER = []


def _proxy():
    """host:port of this PC's proxy, None when it has none (or it can't be read)."""
    try:
        spec = importlib.util.spec_from_file_location("pip_here", os.path.join(HERE, "work_pc", "pip_here.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with contextlib.redirect_stdout(io.StringIO()):      # it talks for pip's sake - nothing for our callers' output
            return mod.proxy_from_pac()
    except Exception:
        return None


def opener():
    """The opener every web call goes through: this PC's proxy when it has one."""
    if not _OPENER:
        proxy = _proxy()
        handler = (urllib.request.ProxyHandler({"http": f"http://{proxy}", "https": f"http://{proxy}"}) if proxy
                   else urllib.request.ProxyHandler())
        _OPENER.append(urllib.request.build_opener(handler,
                                                   urllib.request.HTTPSHandler(context=ssl.create_default_context())))
    return _OPENER[0]


def urlopen(req, timeout=20):
    """urllib.request.urlopen (a URL or a Request), through this PC's proxy when it has one."""
    return opener().open(req, timeout=timeout)
