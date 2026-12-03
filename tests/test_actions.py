"""The safety rules for closing programs."""
import pytest

from conftest import sample_processes
from conflictguard import actions as actions_mod
from conflictguard.actions import ActionError, Actions, DENY
from conflictguard.rules import load_db


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def acts(monkeypatch):
    terminated = []
    monkeypatch.setattr(Actions, "_terminate", staticmethod(lambda pid, ct: terminated.append(pid) or "closed"))
    a = Actions(load_db(), process_lister=sample_processes, now=Clock())
    a.terminated = terminated
    return a


def test_unknown_or_unlisted_programs_are_refused(acts):
    for bad in (["explorer"], ["svchost.exe"], ["asus_aura"], ["msi_center"], ["vmware"], [123], []):
        with pytest.raises(ActionError):
            acts.plan(bad)


def test_deny_list_wins_even_if_database_lists_it(acts):
    acts.db = {"products": {"evil": {"name": "Evil", "closable": True, "process_names": ["lsass.exe", "MsMpEng.exe"]}}}
    with pytest.raises(ActionError):
        acts.plan(["evil"])


def test_deny_list_covers_core_and_security():
    for name in ("lsass.exe", "csrss.exe", "svchost.exe", "msmpeng.exe", "explorer.exe", "conflict guard.exe"):
        assert name in DENY


def test_needs_confirmation_and_is_single_use(acts):
    plan = acts.plan(["armoury_crate"])
    with pytest.raises(ActionError):
        acts.execute(plan["plan_id"], confirm=False)
    plan = acts.plan(["armoury_crate"])
    with pytest.raises(ActionError):                        # cooling warning not acknowledged
        acts.execute(plan["plan_id"], confirm=True)
    plan = acts.plan(["armoury_crate"])
    out = acts.execute(plan["plan_id"], confirm=True, cooling_acknowledged=True)
    assert out["results"] == [{"name": "ArmouryCrate.exe", "status": "closed"}]
    assert acts.terminated == [100]
    with pytest.raises(ActionError):                        # can't replay
        acts.execute(plan["plan_id"], confirm=True, cooling_acknowledged=True)


def test_cooling_warning_only_where_relevant(acts):
    assert acts.plan(["armoury_crate"])["needs_cooling_ack"] is True
    p = acts.plan(["openrgb"])
    assert p["needs_cooling_ack"] is False and p["warnings"] == []
    acts.execute(p["plan_id"], confirm=True)
    assert acts.terminated == [101]


def test_plans_expire(acts):
    plan = acts.plan(["openrgb"])
    acts._now.t += actions_mod.PLAN_TTL + 1
    with pytest.raises(ActionError):
        acts.execute(plan["plan_id"], confirm=True)


def test_never_touches_other_users_processes(monkeypatch):
    procs = [{"pid": 7, "name": "OpenRGB.exe", "mine": False, "exe": "x"}]
    a = Actions(load_db(), process_lister=lambda: procs, now=Clock())
    with pytest.raises(ActionError):
        a.plan(["openrgb"])


def test_process_changed_between_plan_and_execute(monkeypatch, acts):
    plan = acts.plan(["openrgb"])
    acts._list = lambda: [p for p in sample_processes() if p["name"] != "OpenRGB.exe"]
    out = acts.execute(plan["plan_id"], confirm=True)
    assert out["results"][0]["status"] == "not_running" and acts.terminated == []


def test_undo_relaunches_only_what_was_closed(monkeypatch, acts, tmp_path):
    exe = tmp_path / "OpenRGB.exe"
    exe.write_text("")
    procs = sample_processes()
    for p in procs:
        if p["name"] == "OpenRGB.exe":
            p["exe"], p["cmdline"] = str(exe), [str(exe), "--startminimized"]
    acts._list = lambda: procs
    acts.execute(acts.plan(["openrgb"])["plan_id"], confirm=True)
    launched = []
    monkeypatch.setattr(actions_mod.subprocess, "Popen", lambda args, **k: launched.append(args))
    entry = acts.history()[0]
    assert acts.undo(entry["id"]) == {"reopened": "OpenRGB.exe"}
    assert launched == [[str(exe), "--startminimized"]]
    with pytest.raises(ActionError):
        acts.undo(entry["id"])                              # already undone
    with pytest.raises(ActionError):
        acts.undo("missing")


def test_admin_or_service_copy_gets_a_clear_message(monkeypatch):
    """What happened on a real PC: Armoury Crate showed as running, but only as an
    elevated/SYSTEM process, so the Close button could never work."""
    def procs():
        return [dict(p, mine=False) if p["name"] == "ArmouryCrate.exe" else p for p in sample_processes()]
    a = Actions(load_db(), process_lister=procs, now=Clock())
    with pytest.raises(ActionError, match="background service or with admin rights"):
        a.plan(["armoury_crate"])


def test_close_button_only_offered_for_own_processes():
    from conftest import sample_probe
    from conflictguard.rules import detect_products
    procs = [dict(p, mine=False) if p["name"] == "ArmouryCrate.exe" else p for p in sample_processes()]
    found = detect_products(load_db(), procs, sample_probe())
    assert found["armoury_crate"]["running"] is True
    assert found["armoury_crate"]["closable_now"] is False
    assert found["armoury_crate"]["runs_in_background"] is True
    assert found["openrgb"]["closable_now"] is True


def test_undo_always_starts_the_logged_file(monkeypatch, tmp_path):
    """A tampered or odd command line must not make Undo start a different program."""
    from conflictguard.storage import write_json
    exe = tmp_path / "OpenRGB.exe"
    exe.write_text("")
    write_json(actions_mod.LOG_FILE, [{"id": "x", "name": "OpenRGB.exe", "exe": str(exe), "undone": False,
                                       "cmdline": [r"C:\Other\OpenRGB.exe", "--flag"], "cwd": None}])
    launched = []
    monkeypatch.setattr(actions_mod.subprocess, "Popen", lambda args, **k: launched.append(args))
    Actions(load_db(), process_lister=sample_processes).undo("x")
    assert launched == [[str(exe), "--flag"]]


def test_terminate_really_closes_a_process():
    import subprocess
    import sys
    import psutil
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        ct = psutil.Process(child.pid).create_time()
        assert Actions._terminate(child.pid, ct + 50) == "not_running"     # wrong start time: left alone
        assert child.poll() is None
        assert Actions._terminate(child.pid, ct) == "closed"
    finally:
        child.kill()
