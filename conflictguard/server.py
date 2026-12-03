"""Local API and window launcher.

Security model
* Listens on 127.0.0.1 only, on a random port.
* A random 256-bit token is created at launch and handed to the window in the
  URL fragment (never sent over the network, never logged). Every API call
  must carry it in the X-CG-Token header; comparison is constant-time.
* The Host header must be exactly 127.0.0.1:<port> (blocks DNS rebinding),
  any Origin must match, API calls must be POST with application/json (blocks
  cross-site form posts), and bodies are limited to 64 KB.
* Only a fixed list of static files is served. Responses carry a strict
  Content-Security-Policy.
* Inputs are validated per endpoint; anything that changes the PC goes
  through actions.Actions (allowlist + plan + confirmation).
"""
import hmac
import json
import os
import secrets
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__
from . import rgb
from .actions import ActionError, Actions
from .paths import bundled, data_dir, data_file
from .rules import load_db
from .scan import full_scan
from .storage import read_json, write_json

STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
          "/index.html": ("index.html", "text/html; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/app.css": ("app.css", "text/css; charset=utf-8"),
          "/icon.png": ("icon.png", "image/png")}
MAX_BODY = 64 * 1024
CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def _json_default(o):
    if isinstance(o, datetime):
        return o.isoformat(timespec="seconds")
    if isinstance(o, set):
        return sorted(o)
    raise TypeError(type(o).__name__)


class BadRequest(Exception):
    pass


# Windows tools the UI may open. Fixed list: nothing from the request reaches startfile.
SYSTEM_TOOLS = {
    "services": "services.msc",
    "apps": "ms-settings:appsfeatures",
}


def need(body, key, kind, max_len=200):
    v = body.get(key)
    if kind is str:
        if not isinstance(v, str) or not v or len(v) > max_len:
            raise BadRequest(f"'{key}' is missing or invalid.")
    elif kind is bool:
        if not isinstance(v, bool):
            raise BadRequest(f"'{key}' must be true or false.")
    elif kind is list:
        if not isinstance(v, list) or len(v) > 20:
            raise BadRequest(f"'{key}' must be a short list.")
    return v


class App:
    """All app state. Created once per launch; tests create their own."""

    def __init__(self, db=None, scan_fn=None, link=None, actions=None):
        self.db = db or load_db()
        self.scan_fn = scan_fn or (lambda: full_scan(self.db))
        self.link = link or rgb.OpenRGBLink()
        self.actions = actions or Actions(self.db)
        self.token = secrets.token_urlsafe(32)
        self.result = None
        self.scan_lock = threading.Lock()
        self.calibration = rgb.load_calibration()
        self.community = rgb.load_community()
        self.devices = []                       # from OpenRGB.describe()
        self.color = (255, 255, 255)
        self.eye = {}
        self.last_ping = time.time()
        self.closing = False

    # ---------------------------------------------------------------- RGB helpers
    def gains_for(self, key):
        if key in self.calibration:
            return self.calibration[key], "yours", None
        entry, how = rgb.community_lookup(key, self.community)
        if entry:
            return entry["gains"], how, entry.get("reports")
        return [100, 100, 100], "none", None

    def device_json(self, info):
        gains, source, reports = self.gains_for(info["key"])
        return {"key": info["key"], "name": info["name"], "type": info.get("type"),
                "gains": [round(g, 1) for g in gains], "source": source, "reports": reports,
                "problems": rgb.device_problems(info), "leds": info.get("leds")}

    def device_index(self, key):
        for i, d in enumerate(self.devices):
            if d["key"] == key:
                return i
        raise BadRequest("Unknown device. Try reconnecting.")

    def send(self, key, color=None):
        i = self.device_index(key)
        try:
            mode = self.link.set_color(i, rgb.corrected(color or self.color, self.gains_for(key)[0]))
            return {"ok": True, "mode": mode}
        except rgb.RGBError as exc:
            return {"ok": False, "error": str(exc)}

    def devices_payload(self):
        return [self.device_json(d) for d in self.devices]

    # ---------------------------------------------------------------- routing
    def handle(self, path, body):
        if path == "/api/ping":
            self.last_ping = time.time()
            self.closing = False
            return {"ok": True, "version": __version__}

        if path == "/api/scan":
            if not self.scan_lock.acquire(blocking=False):
                raise BadRequest("A scan is already running.")
            try:
                self.result = self.scan_fn()
            finally:
                self.scan_lock.release()
            return self.result

        if path == "/api/actions/plan":
            return self.actions.plan(need(body, "products", list))
        if path == "/api/actions/execute":
            return self.actions.execute(need(body, "plan_id", str, 64), body.get("confirm"),
                                        body.get("cooling_acknowledged", False))
        if path == "/api/actions/history":
            return {"history": self.actions.history()}
        if path == "/api/actions/undo":
            return self.actions.undo(need(body, "id", str, 64))

        if path == "/api/rgb/connect":
            self.devices = self.link.connect()
            return {"devices": self.devices_payload(), "profiles": rgb.load_profiles()}
        if path == "/api/rgb/apply":
            self.color = rgb.hex_to_rgb(need(body, "color", str, 7))
            results = {d["key"]: self.send(d["key"]) for d in self.devices}
            return {"results": results}
        if path == "/api/rgb/white":
            return {"results": {d["key"]: self.send(d["key"], (255, 255, 255)) for d in self.devices}}
        if path == "/api/rgb/code":
            key = need(body, "device", str, rgb.DEVICE_NAME_MAX)
            self.device_index(key)
            self.calibration[key] = rgb.hex_to_gains(need(body, "code", str, 7))
            rgb.save_calibration(self.calibration)
            self.send(key, (255, 255, 255))
            return {"device": self.device_json(self.devices[self.device_index(key)])}
        if path == "/api/rgb/gains":
            key = need(body, "device", str, rgb.DEVICE_NAME_MAX)
            gains = body.get("gains")
            if not rgb.valid_gains(gains):
                raise BadRequest("Gains must be three numbers from 0 to 100.")
            self.device_index(key)
            self.calibration[key] = [float(g) for g in gains]
            rgb.save_calibration(self.calibration)
            self.send(key, (255, 255, 255))
            return {"device": self.device_json(self.devices[self.device_index(key)])}
        if path == "/api/rgb/reset":
            key = need(body, "device", str, rgb.DEVICE_NAME_MAX)
            self.calibration.pop(key, None)
            rgb.save_calibration(self.calibration)
            return {"device": self.device_json(self.devices[self.device_index(key)])}
        if path == "/api/rgb/eye":
            key = need(body, "device", str, rgb.DEVICE_NAME_MAX)
            answer = need(body, "answer", str, 20)
            self.device_index(key)
            if answer == "start":
                self.eye[key] = rgb.new_eye_state(self.gains_for(key)[0])
            elif key not in self.eye:
                raise BadRequest("Start the eye test for this device first.")
            else:
                rgb.eye_step(self.eye[key], answer)
            state = self.eye[key]
            if answer != "start":
                self.calibration[key] = list(state["gains"])
                rgb.save_calibration(self.calibration)
            sent = self.send(key, (255, 255, 255))
            return {"rounds": state["rounds"], "step": state["step"], "at_limit": state.get("at_limit", False),
                    "can_undo": bool(state["history"]), "sent": sent}
        if path == "/api/rgb/profiles":
            return rgb.load_profiles()
        if path == "/api/rgb/profiles/save":
            return rgb.save_profile(need(body, "name", str, 40), need(body, "color", str, 7))
        if path == "/api/rgb/profiles/delete":
            return rgb.delete_profile(need(body, "name", str, 40))

        if path == "/api/community/status":
            settings = read_json("settings.json", {})
            return {"updates_enabled": bool(settings.get("community_updates")),
                    "configured": bool(rgb.COMMUNITY_URL), "models": len(self.community),
                    "last_refresh": settings.get("community_last_refresh")}
        if path == "/api/community/settings":
            settings = read_json("settings.json", {})
            settings["community_updates"] = need(body, "updates", bool)
            write_json("settings.json", settings)
            return {"updates_enabled": settings["community_updates"]}
        if path == "/api/community/refresh":
            settings = read_json("settings.json", {})
            if not settings.get("community_updates"):
                raise BadRequest("Turn on community updates first.")
            try:
                n = rgb.fetch_community()
            except Exception as exc:          # noqa: BLE001 - shown to the user
                raise BadRequest(f"Couldn't update: {exc}")
            settings["community_last_refresh"] = datetime.now().isoformat(timespec="seconds")
            write_json("settings.json", settings)
            self.community = rgb.load_community()
            return {"models": n}
        if path == "/api/community/share":
            payload = rgb.share_payload(self.calibration, [d["key"] for d in self.devices])
            path_out = data_file("my_calibration_to_share.json")
            with open(path_out, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2)
            return {"payload": payload, "path": path_out, "count": len(payload["devices"])}
        if path == "/api/open-tool":
            tool = SYSTEM_TOOLS.get(need(body, "tool", str, 20))
            if not tool:
                raise BadRequest("Unknown tool.")
            if sys.platform == "win32":
                os.startfile(tool)                # noqa: S606 - fixed allowlist, no user input
            return {"opened": body["tool"]}
        if path == "/api/open-data-folder":
            if sys.platform == "win32":
                os.startfile(data_dir())          # noqa: S606 - our own folder
            return {"path": data_dir()}
        return None


def make_handler(app, port_ref):
    class Handler(BaseHTTPRequestHandler):
        server_version = "ConflictGuard"
        sys_version = ""

        def log_message(self, *args):
            pass

        def _send(self, code, payload, ctype="application/json; charset=utf-8"):
            raw = payload if isinstance(payload, bytes) else json.dumps(payload, default=_json_default).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", CSP)
            self.end_headers()
            self.wfile.write(raw)

        def _host_ok(self):
            return self.headers.get("Host") == f"127.0.0.1:{port_ref[0]}"

        def do_GET(self):
            if not self._host_ok():
                return self._send(403, {"error": "forbidden"})
            target = STATIC.get(self.path.split("?")[0])
            if not target:
                return self._send(404, {"error": "not found"})
            name, ctype = target
            with open(bundled("web", name), "rb") as fh:
                self._send(200, fh.read(), ctype)

        def do_POST(self):
            if not self._host_ok():
                return self._send(403, {"error": "forbidden"})
            origin = self.headers.get("Origin")
            if origin is not None and origin != f"http://127.0.0.1:{port_ref[0]}":
                return self._send(403, {"error": "forbidden"})
            if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                return self._send(415, {"error": "JSON required"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return self._send(400, {"error": "bad length"})
            if length > MAX_BODY:
                return self._send(413, {"error": "too large"})
            try:
                body = json.loads(self.rfile.read(length) or b"{}") if length else {}
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                return self._send(400, {"error": "Invalid JSON."})
            token = self.headers.get("X-CG-Token", "")
            if self.path == "/api/bye" and not token:      # sent by navigator.sendBeacon on window close
                token = str(body.get("token", ""))
            if not hmac.compare_digest(token.encode("utf-8", "replace"), app.token.encode()):
                return self._send(401, {"error": "unauthorised"})
            if self.path == "/api/bye":
                app.closing = True
                return self._send(200, {"ok": True})
            try:
                out = app.handle(self.path, body)
            except (BadRequest, ActionError, rgb.RGBError, ValueError) as exc:
                return self._send(400, {"error": str(exc)})
            except Exception:                   # noqa: BLE001 - logged, generic message to UI
                with open(data_file("error_log.txt"), "a", encoding="utf-8") as fh:
                    fh.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] {self.path}\n{traceback.format_exc()}")
                return self._send(500, {"error": "Something went wrong. Details were saved to error_log.txt."})
            if out is None:
                return self._send(404, {"error": "unknown endpoint"})
            self._send(200, out)

        def do_PUT(self):
            self._send(405, {"error": "method not allowed"})
        do_DELETE = do_PATCH = do_PUT

    return Handler


def make_server(app, port=0):
    port_ref = [0]
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app, port_ref))
    port_ref[0] = server.server_address[1]
    return server, port_ref[0]


def find_edge():
    for base in (os.environ.get("PROGRAMFILES(X86)"), os.environ.get("PROGRAMFILES"),
                 os.environ.get("LOCALAPPDATA")):
        if base:
            path = os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")
            if os.path.exists(path):
                return path
    return None


def open_window(url):
    edge = find_edge()
    if edge:
        subprocess.Popen([edge, f"--app={url}", f"--user-data-dir={os.path.join(data_dir(), 'window')}",
                          "--window-size=1240,880", "--no-first-run", "--no-default-browser-check",
                          "--disable-features=Translate"], close_fds=True)
    else:
        webbrowser.open(url)


def run():
    app = App()
    server, port = make_server(app)
    open_window(f"http://127.0.0.1:{port}/#token={app.token}")
    app.last_ping = time.time() + 90                  # time for the window to open

    def watchdog():
        # The window says goodbye when it closes. As a fallback, quit if it
        # hasn't been heard from for a while (generous, because Edge slows
        # timers in minimised windows).
        while True:
            time.sleep(2)
            if app.closing:
                time.sleep(3)                         # a reload sends bye, then pings again
                if app.closing and time.time() - app.last_ping > 3:
                    server.shutdown()
                    return
                app.closing = False
            if time.time() - app.last_ping > 180:
                server.shutdown()
                return
    threading.Thread(target=watchdog, daemon=True).start()
    server.serve_forever()


def main():
    try:
        run()
    except Exception:                                  # noqa: BLE001
        with open(data_file("error_log.txt"), "a", encoding="utf-8") as fh:
            fh.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] startup\n{traceback.format_exc()}")
        raise
