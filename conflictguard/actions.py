"""Safe, confirmed, undoable actions.

The only thing Conflict Guard ever changes on the PC is closing a program, and
only when ALL of these hold:

1. The program is a known product in the conflict database marked closable,
   and the process name exactly matches one listed for it (strict allowlist).
2. The name isn't on the deny list (Windows core processes, security
   software, Conflict Guard itself), whatever the database says.
3. The process belongs to the signed-in user. Services and processes owned by
   SYSTEM or other users are never touched.
4. The user saw a plan of exactly what will close, including warnings for
   apps that also control fans or pumps, and confirmed it. Plans are
   single-use and expire after two minutes.

Every close is logged with the program's path, so it can be reopened with
Undo. Services are never stopped and nothing is uninstalled or disabled;
for those, Conflict Guard explains the steps and the user does them.
"""
import os
import secrets
import subprocess
import threading
import time
from datetime import datetime

import psutil

from .storage import read_json, write_json

DENY = {
    # Windows core
    "system", "registry", "smss.exe", "csrss.exe", "wininit.exe", "winlogon.exe", "services.exe",
    "lsass.exe", "lsaiso.exe", "svchost.exe", "dwm.exe", "explorer.exe", "fontdrvhost.exe",
    "sihost.exe", "ctfmon.exe", "taskhostw.exe", "runtimebroker.exe", "searchhost.exe",
    "startmenuexperiencehost.exe", "shellexperiencehost.exe", "spoolsv.exe", "audiodg.exe",
    "conhost.exe", "dllhost.exe", "wudfhost.exe", "memory compression", "system idle process",
    # Security software
    "msmpeng.exe", "mpdefendercoreservice.exe", "nissrv.exe", "securityhealthservice.exe",
    "securityhealthsystray.exe", "smartscreen.exe", "msseces.exe", "avp.exe", "avastsvc.exe",
    "avgsvc.exe", "bdservicehost.exe", "mbamservice.exe", "ekrn.exe", "egui.exe", "mcshield.exe",
    "ccsvchst.exe", "norton.exe",
    # Ourselves and the window that shows us
    "conflict guard.exe", "msedge.exe", "msedgewebview2.exe", "python.exe", "pythonw.exe",
}
PLAN_TTL = 120
LOG_FILE = "actions.json"


class ActionError(Exception):
    pass


class Actions:
    def __init__(self, db, process_lister=None, now=time.time):
        self.db = db
        self._list = process_lister or self._live_processes
        self._now = now
        self._plans = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------ discovery
    @staticmethod
    def _live_processes():
        me = None
        try:
            me = psutil.Process().username()
        except Exception:
            pass
        out = []
        for p in psutil.process_iter(["pid", "name", "exe", "username", "cmdline", "cwd", "create_time"]):
            i = p.info
            if i.get("name"):
                out.append({"pid": i["pid"], "name": i["name"], "exe": i.get("exe"),
                            "user": i.get("username"), "mine": bool(me) and i.get("username") == me,
                            "cmdline": i.get("cmdline") or [], "cwd": i.get("cwd"),
                            "create_time": i.get("create_time")})
        return out

    def _allowed_names(self, product_id):
        prod = self.db["products"].get(product_id)
        if not prod or not prod.get("closable"):
            raise ActionError("Conflict Guard doesn't close this program. You can close it yourself.")
        names = {n.lower() for n in prod.get("process_names", [])} - DENY
        if not names:
            raise ActionError("This program can't be closed safely by Conflict Guard.")
        return prod, names

    # ------------------------------------------------------------ planning
    def plan(self, product_ids):
        if not isinstance(product_ids, list) or not product_ids or len(product_ids) > 10:
            raise ActionError("Choose between 1 and 10 programs.")
        steps, warnings, elsewhere = [], [], []
        procs = self._list()
        for pid in product_ids:
            if not isinstance(pid, str):
                raise ActionError("Invalid program.")
            prod, names = self._allowed_names(pid)
            matches = [p for p in procs if p["name"].lower() in names]
            mine = [p for p in matches if p.get("mine")]
            skipped = len(matches) - len(mine)
            if not mine:
                if matches:
                    elsewhere.append(prod["name"])
                continue
            steps.append({"product": pid, "name": prod["name"],
                          "processes": [{"pid": p["pid"], "name": p["name"]} for p in mine],
                          "skipped_other_users": skipped})
            if prod.get("controls_cooling"):
                warnings.append(f"{prod['name']} can control fans, pumps or other cooling. While it's "
                                "closed, those devices normally fall back to their built-in or BIOS "
                                "settings. If your PC runs unusually hot, reopen it with Undo.")
        if not steps:
            if elsewhere:
                raise ActionError(f"{', '.join(elsewhere)} is running as a background service or with "
                                  "admin rights, so Conflict Guard can't close it. See More info for "
                                  "how to turn it off.")
            raise ActionError("That program isn't running any more. Press Check again.")
        plan_id = secrets.token_urlsafe(16)
        with self._lock:
            self._expire()
            self._plans[plan_id] = {"steps": steps, "created": self._now(),
                                    "needs_cooling_ack": bool(warnings)}
        return {"plan_id": plan_id, "steps": steps, "warnings": warnings,
                "expires_in": PLAN_TTL, "needs_cooling_ack": bool(warnings)}

    def _expire(self):
        now = self._now()
        for k in [k for k, v in self._plans.items() if now - v["created"] > PLAN_TTL]:
            del self._plans[k]

    # ------------------------------------------------------------ executing
    def execute(self, plan_id, confirm, cooling_acknowledged=False):
        if confirm is not True:
            raise ActionError("Confirmation is required.")
        with self._lock:
            self._expire()
            plan = self._plans.pop(plan_id, None) if isinstance(plan_id, str) else None
        if not plan:
            raise ActionError("That plan expired or was already used. Please try again.")
        if plan["needs_cooling_ack"] and cooling_acknowledged is not True:
            raise ActionError("Please confirm you understand the cooling warning.")

        current = {p["pid"]: p for p in self._list()}
        results, log = [], read_json(LOG_FILE, [])
        for step in plan["steps"]:
            _, names = self._allowed_names(step["product"])         # re-check: DB may not change, but be safe
            for proc in step["processes"]:
                live = current.get(proc["pid"])
                # The PID must still be the same program, still ours.
                if not live or live["name"].lower() not in names or not live.get("mine") \
                        or live["name"].lower() in DENY:
                    results.append({"name": proc["name"], "status": "not_running"})
                    continue
                status = self._terminate(live["pid"], live.get("create_time"))
                results.append({"name": live["name"], "status": status})
                if status == "closed":
                    entry = {"id": secrets.token_urlsafe(8), "time": datetime.now().isoformat(timespec="seconds"),
                             "product": step["product"], "name": live["name"], "exe": live.get("exe"),
                             "cmdline": live.get("cmdline") or [], "cwd": live.get("cwd"), "undone": False}
                    log.append(entry)
        write_json(LOG_FILE, log[-200:])
        return {"results": results}

    @staticmethod
    def _terminate(pid, create_time):
        """Ask the program to close; only end it if it ignores the request."""
        asked = False
        try:
            p = psutil.Process(pid)
            if create_time and abs(p.create_time() - create_time) > 1:
                return "not_running"                     # PID was reused by something else
            if os.name == "nt":
                asked = True
                # taskkill without /F sends a normal close request to the program's
                # windows, like clicking X, so it can save its settings first.
                try:
                    subprocess.run(["taskkill", "/PID", str(pid)], capture_output=True, timeout=5,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    p.wait(timeout=5)
                    return "closed"
                except (psutil.TimeoutExpired, subprocess.TimeoutExpired, OSError):
                    pass
                if not p.is_running():
                    return "closed"
            p.terminate()                                # like End task in Task Manager
            try:
                p.wait(timeout=5)
            except psutil.TimeoutExpired:
                return "still_closing"
            return "closed"
        except psutil.NoSuchProcess:
            return "closed" if asked else "not_running"   # it may exit while we wait
        except psutil.AccessDenied:
            return "access_denied"

    # ------------------------------------------------------------ undo
    def history(self):
        return list(reversed(read_json(LOG_FILE, [])))[:30]

    def undo(self, entry_id):
        log = read_json(LOG_FILE, [])
        entry = next((e for e in log if e.get("id") == entry_id), None)
        if not entry:
            raise ActionError("That action wasn't found.")
        if entry.get("undone"):
            raise ActionError("That program was already reopened.")
        exe = entry.get("exe")
        # Only relaunch what we closed: an existing .exe whose name matches the log.
        if not exe or not os.path.isfile(exe) or os.path.basename(exe).lower() != entry["name"].lower():
            raise ActionError(f"Couldn't find {entry['name']} to reopen. Please open it from the Start menu.")
        # Always start the exact file we closed; keep its original arguments.
        args = [exe] + [str(a) for a in (entry.get("cmdline") or [])[1:]]
        try:
            subprocess.Popen(args, cwd=entry.get("cwd") if entry.get("cwd") and os.path.isdir(entry["cwd"]) else None,
                             close_fds=True)
        except OSError as exc:
            raise ActionError(f"Windows couldn't reopen it ({exc.strerror}). Please open it from the Start menu.")
        entry["undone"] = True
        write_json(LOG_FILE, log)
        return {"reopened": entry["name"]}
