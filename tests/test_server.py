"""The local API: authentication, request hygiene and the main endpoints."""
import http.client
import json
import threading

import pytest

from conftest import NOW, install_fake_openrgb, sample_devices, sample_probe, sample_processes
from conflictguard import server as srv
from conflictguard.actions import Actions
from conflictguard.rules import load_db
from conflictguard.scan import full_scan


@pytest.fixture
def running(monkeypatch):
    install_fake_openrgb(monkeypatch, sample_devices())
    db = load_db()
    monkeypatch.setattr(Actions, "_terminate", staticmethod(lambda pid, ct: "closed"))
    app = srv.App(db=db, scan_fn=lambda: full_scan(db, probe_fn=sample_probe, process_fn=sample_processes, now=NOW),
                  actions=Actions(db, process_lister=sample_processes))
    server, port = srv.make_server(app)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield app, port
    server.shutdown()


def call(port, path, body=None, token=None, method="POST", headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    h = {"Content-Type": "application/json", "Host": f"127.0.0.1:{port}"}
    if token:
        h["X-CG-Token"] = token
    h.update(headers or {})
    raw = json.dumps(body or {}) if method == "POST" else None
    conn.request(method, path, body=raw, headers=h)
    r = conn.getresponse()
    data = r.read()
    try:
        return r.status, json.loads(data), dict(r.getheaders())
    except ValueError:
        return r.status, data, dict(r.getheaders())


def test_token_required(running):
    app, port = running
    assert call(port, "/api/ping")[0] == 401
    assert call(port, "/api/ping", token="wrong")[0] == 401
    assert call(port, "/api/ping", token=app.token)[0] == 200


def test_host_and_origin_checks(running):
    app, port = running
    assert call(port, "/api/ping", token=app.token, headers={"Host": "evil.com"})[0] == 403
    assert call(port, "/", method="GET", headers={"Host": f"localhost:{port}"})[0] == 403
    assert call(port, "/api/ping", token=app.token, headers={"Origin": "http://evil.com"})[0] == 403
    assert call(port, "/api/ping", token=app.token, headers={"Origin": f"http://127.0.0.1:{port}"})[0] == 200


def test_requires_json_and_limits_size(running):
    app, port = running
    assert call(port, "/api/ping", token=app.token, headers={"Content-Type": "text/plain"})[0] == 415
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("POST", "/api/ping", body="x" * (srv.MAX_BODY + 10),
                 headers={"Content-Type": "application/json", "Host": f"127.0.0.1:{port}", "X-CG-Token": app.token})
    assert conn.getresponse().status == 413
    assert call(port, "/api/ping", token=app.token, method="PUT")[0] == 405


def test_static_files_and_security_headers(running):
    _, port = running
    status, body, headers = call(port, "/", method="GET")
    assert status == 200 and b"Conflict Guard" in body
    assert "script-src 'self'" in headers["Content-Security-Policy"]
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert call(port, "/../server.py", method="GET")[0] == 404
    assert call(port, "/app.js", method="GET")[0] == 200


def test_no_inline_scripts_or_handlers_in_ui():
    html = open(srv.bundled("web", "index.html"), encoding="utf-8").read()
    js = open(srv.bundled("web", "app.js"), encoding="utf-8").read()
    assert "<script>" not in html and " onclick=" not in html.lower()
    assert " onclick=" not in js.lower() and "oninput=" not in js.lower()


def test_scan_and_close_flow(running):
    app, port = running
    status, scan, _ = call(port, "/api/scan", token=app.token)
    assert status == 200
    assert scan["health"]["score"] is not None
    active = [f for f in scan["findings"] if f["state"] == "active"]
    assert active
    s, plan, _ = call(port, "/api/actions/plan", {"products": ["openrgb"]}, token=app.token)
    assert s == 200 and plan["steps"][0]["name"] == "OpenRGB"
    s, out, _ = call(port, "/api/actions/execute", {"plan_id": plan["plan_id"], "confirm": True}, token=app.token)
    assert s == 200 and out["results"][0]["status"] == "closed"
    s, err, _ = call(port, "/api/actions/plan", {"products": ["svchost"]}, token=app.token)
    assert s == 400


def test_rgb_endpoints(running):
    app, port = running
    s, r, _ = call(port, "/api/rgb/connect", token=app.token)
    assert s == 200 and len(r["devices"]) == 6
    keys = [d["key"] for d in r["devices"]]
    assert "ENE DRAM #2" in keys
    assert r["devices"][2]["source"] == "exact"               # bundled community data
    s, r, _ = call(port, "/api/rgb/apply", {"color": "#7c5cff"}, token=app.token)
    assert s == 200 and r["results"]["ENE DRAM"]["mode"] == "direct"
    assert call(port, "/api/rgb/apply", {"color": "purple"}, token=app.token)[0] == 400
    s, r, _ = call(port, "/api/rgb/code", {"device": "ENE DRAM", "code": "#555555"}, token=app.token)
    assert s == 200 and r["device"]["source"] == "yours"
    assert call(port, "/api/rgb/gains", {"device": "ENE DRAM", "gains": [1, 2]}, token=app.token)[0] == 400
    assert call(port, "/api/rgb/code", {"device": "Nope", "code": "#555555"}, token=app.token)[0] == 400
    s, r, _ = call(port, "/api/rgb/eye", {"device": "ENE DRAM #2", "answer": "start"}, token=app.token)
    s, r, _ = call(port, "/api/rgb/eye", {"device": "ENE DRAM #2", "answer": "bluer"}, token=app.token)
    assert s == 200 and r["rounds"] == 1 and r["can_undo"]
    s, r, _ = call(port, "/api/community/share", token=app.token)
    assert s == 200 and "ene dram" in r["payload"]["devices"]


def test_community_updates_are_opt_in(running):
    app, port = running
    s, st, _ = call(port, "/api/community/status", token=app.token)
    assert st["updates_enabled"] is False
    assert call(port, "/api/community/refresh", token=app.token)[0] == 400
    assert call(port, "/api/community/settings", {"updates": "yes"}, token=app.token)[0] == 400
    s, st, _ = call(port, "/api/community/settings", {"updates": True}, token=app.token)
    assert st["updates_enabled"] is True


def test_bye_accepts_token_in_body_only_for_bye(running):
    app, port = running
    assert call(port, "/api/bye", {"token": "wrong"})[0] == 401
    assert call(port, "/api/ping", {"token": app.token})[0] == 401
    assert call(port, "/api/bye", {"token": app.token})[0] == 200
    assert app.closing is True
    call(port, "/api/ping", token=app.token)
    assert app.closing is False


def test_open_tool_is_allowlisted(running, monkeypatch):
    app, port = running
    opened = []
    monkeypatch.setattr(srv.sys, "platform", "win32")
    monkeypatch.setattr(srv.os, "startfile", lambda t: opened.append(t), raising=False)
    assert call(port, "/api/open-tool", {"tool": "services"}, token=app.token)[0] == 200
    assert call(port, "/api/open-tool", {"tool": "cmd.exe"}, token=app.token)[0] == 400
    assert call(port, "/api/open-tool", {"tool": "apps"}, token=app.token)[0] == 200
    assert opened == ["services.msc", "ms-settings:appsfeatures"]
