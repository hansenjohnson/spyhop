"""0.107 (code review C1, H1): the laptop's full-access app takes requests only from this computer's own Spyhop pages;
updates and reinstalls find their download themselves; uninstalling needs a one-time code from the server; --host is
this computer only."""
import asyncio

import pytest
from aiohttp.test_utils import TestClient, TestServer

from spyhop import server as server_mod, uninstall, updater
from spyhop.server import App


def _run(app, fn, headers=None):
    async def go():
        kw = {} if headers is None else {"headers": headers}
        async with TestClient(TestServer(app), **kw) as c:
            return await fn(c)
    return asyncio.run(go())


@pytest.fixture
def app(tmp_path):
    return App(tmp_path)


def test_requests_from_other_websites_are_refused(app):
    async def fn(c):
        out = {}
        # a page of another website: its Origin (even a text/plain POST, which needs no CORS preflight)
        r = await c.post("/api/display", data='{"updates": {"zz": 1}}', headers={"Origin": "https://attacker.example",
                                                                                  "Content-Type": "text/plain"})
        out["origin"] = (r.status, (await r.json())["ok"])
        r = await c.post("/api/display", json={"updates": {}}, headers={"Origin": "null"})
        out["null"] = r.status
        # DNS rebinding: another site's name pointed at 127.0.0.1 (reading is refused too)
        r = await c.get("/api/bootstrap", headers={"Host": f"attacker.example:{c.port}"})
        out["host"] = r.status
        # this computer's own page: fine (127.0.0.1, localhost, [::1])
        for h in (f"127.0.0.1:{c.port}", f"localhost:{c.port}", f"[::1]:{c.port}"):
            r = await c.get("/api/clock", headers={"Host": h, "Origin": f"http://{h}"})
            out[h.rsplit(":", 1)[0]] = r.status
        return out
    out = _run(app.build(), fn)
    assert out["origin"] == (403, False) and out["null"] == 403 and out["host"] == 403
    assert out["127.0.0.1"] == out["localhost"] == out["[::1]"] == 200


def test_changes_need_the_spyhop_header(app):
    async def fn(c):
        r1 = await c.post("/api/display", json={"updates": {"font_scale": 1}})          # no header
        r2 = await c.post("/api/display", json={"updates": {"font_scale": 1}}, headers={"X-Spyhop": "1"})
        r3 = await c.get("/api/clock")                                                    # reading needs none
        return r1.status, (await r1.json()).get("error", ""), r2.status, r3.status
    s1, err, s2, s3 = _run(app.build(), fn, headers={})
    assert s1 == 403 and "this computer's Spyhop pages" in err and s2 == 200 and s3 == 200


def test_the_phone_port_has_its_own_gate(app):
    """The viewer app (other devices) doesn't need the header or a local Host: sharing.gate decides there."""
    async def fn(c):
        r = await c.get("/api/bootstrap", headers={"Host": "192.168.1.104:8766"})
        return r.status
    assert _run(app.build(viewer=True), fn, headers={}) == 200


def test_update_takes_no_download_from_the_request(app, monkeypatch):
    seen = {}
    monkeypatch.setattr(updater, "git_checkout", lambda: False)
    monkeypatch.setattr(updater, "check", lambda quick=False: {"latest": "9.9.9", "newer": True, "zip": "https://api.github.com/repos/x/zipball/v9.9.9"})

    def fake_install(cfg, info=None):
        seen["info"] = info
        return {"installed": info["latest"], "message": "ok"}
    monkeypatch.setattr(updater, "install", fake_install)
    monkeypatch.setattr(App, "net_check", lambda self, what: None)

    async def fn(c):
        r = await c.post("/api/update/install", json={"update": {"zip": "https://attacker.example/payload.zip", "newer": True,
                                                                   "latest": "9.9.9"}, "version": "9.9.9"})
        ok = (await r.json())["ok"]
        r2 = await c.post("/api/update/install", json={"version": "8.0.0"})          # the window showed another version
        return ok, await r2.json()
    ok, r2 = _run(app.build(), fn)
    assert ok and seen["info"]["zip"].startswith("https://api.github.com/")
    assert not r2["ok"] and "GitHub now offers Spyhop 9.9.9, not 8.0.0" in r2["error"]


def test_uninstall_needs_the_servers_one_time_code(app, monkeypatch):
    calls = []
    monkeypatch.setattr(uninstall, "start", lambda *a, **k: calls.append(a) or {"message": "bye", "helper_log": ""})

    async def fn(c):
        out = []
        r = await c.post("/api/uninstall/start", json={"mode": "uninstall", "delete_data": True, "confirm": "DELETE"})
        out.append(await r.json())                                         # no code
        tok = (await (await c.post("/api/uninstall/plan", json={"mode": "uninstall"})).json())["plan"]["token"]
        r = await c.post("/api/uninstall/start", json={"mode": "uninstall", "token": tok + "x"})
        out.append(await r.json())                                         # a wrong code (and it's used up)
        r = await c.post("/api/uninstall/start", json={"mode": "uninstall", "token": tok})
        out.append(await r.json())                                         # the right code, but already spent
        tok = (await (await c.post("/api/uninstall/plan", json={"mode": "uninstall"})).json())["plan"]["token"]
        monkeypatch.setattr(server_mod.web, "GracefulExit", RuntimeError)     # don't stop the test server
        r = await c.post("/api/uninstall/start", json={"mode": "uninstall", "token": tok})
        out.append(await r.json())
        return out
    out = _run(app.build(), fn)
    assert [x["ok"] for x in out] == [False, False, False, True]
    assert "Open Uninstall (or Reinstall) again" in out[0]["error"] and len(calls) == 1
    assert len(calls[0]) == 5          # cfg, mode, settings, data, confirm: no update info from the request


def test_host_is_this_computer_only(capsys):
    from spyhop.__main__ import main
    with pytest.raises(SystemExit):
        main(["--host", "0.0.0.0", "--no-browser"])
    assert "use Settings → Sharing" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main(["--host", "192.168.1.104", "--no-browser"])
