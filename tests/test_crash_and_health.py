"""Crash Detective statistics and the health score."""
from datetime import datetime, timedelta

from conftest import NOW, k41, sample_probe, sample_processes
from conflictguard.crash import analyse, analyse_change, binom_cdf, build_incidents, classify_event
from conflictguard.health import score
from conflictguard.rules import load_db
from conflictguard.scan import full_scan


def test_event41_classification():
    assert classify_event(k41("2026-01-01T00:00:00", bugcheck="278"))[0] == "bugcheck"
    assert classify_event(k41("2026-01-01T00:00:00", power="13377"))[0] == "power_button"
    long_press = k41("2026-01-01T00:00:00")
    long_press["data"]["LongPowerButtonPressDetected"] = "true"
    assert classify_event(long_press)[0] == "power_button"
    assert classify_event(k41("2026-01-01T00:00:00"))[0] == "unexpected_shutdown"


def test_duplicate_records_merge_and_power_button_is_not_a_crash():
    inc = build_incidents(sample_probe()["events"]["data"])
    crashes = [i for i in inc if i["counts_as_crash"]]
    power = [i for i in inc if i["kind"] == "power_button"]
    assert len(crashes) == 13                 # 12 shutdowns + 1 blue screen, 6008 duplicates merged
    assert len(power) == 2
    bsod = next(i for i in inc if i["kind"] == "bugcheck")
    assert bsod["stop_code"] == "0x00000116" and bsod["stop_name"] == "VIDEO_TDR_FAILURE"
    reset = next(i for i in inc if i["kind"] == "gpu_reset")
    assert reset["driver"] == "amdkmdag"


def test_binomial():
    assert binom_cdf(0, 8) == 0.5 ** 8
    assert abs(binom_cdf(4, 8) - 0.63671875) < 1e-9
    assert binom_cdf(0, 0) == 1.0


def _incidents(times):
    return [{"time": t, "kind": "unexpected_shutdown", "counts_as_crash": True} for t in times]


def test_removal_too_early_is_not_called_a_fix():
    removed = NOW - timedelta(days=3)
    inc = _incidents([removed - timedelta(days=d) for d in range(1, 10)])
    a = analyse_change(inc, {"time": removed, "action": "removed", "name": "X"}, NOW, NOW - timedelta(days=200), [])
    assert a["status"] == "too_early" and a["days_needed"] == 14


def test_equal_windows_are_used():
    removed = NOW - timedelta(days=20)
    # many crashes long before the change must not count: the window is only 20 days
    inc = _incidents([removed - timedelta(days=d) for d in (1, 2, 3, 40, 41, 42, 43, 44)])
    change = {"time": removed, "action": "removed", "name": "X"}
    a = analyse_change(inc, change, NOW, NOW - timedelta(days=200), [])
    assert a["window_days"] == 20 and a["before"] == 3 and a["after"] == 0
    assert a["confidence"] in ("moderate", "weak")           # only 3 crashes: not strong


def test_not_enough_crashes():
    removed = NOW - timedelta(days=30)
    a = analyse_change(_incidents([removed - timedelta(days=2)]), {"time": removed, "action": "removed", "name": "X"},
                       NOW, NOW - timedelta(days=200), [])
    assert a["status"] == "not_enough_crashes"


def test_no_improvement_means_no_confidence():
    removed = NOW - timedelta(days=30)
    times = [removed - timedelta(days=d) for d in (1, 5, 9)] + [removed + timedelta(days=d) for d in (1, 5, 9, 12)]
    a = analyse_change(_incidents(times), {"time": removed, "action": "removed", "name": "X"}, NOW, NOW - timedelta(days=200), [])
    assert a["confidence"] == "none"


def test_history_too_short():
    removed = NOW - timedelta(days=30)
    a = analyse_change(_incidents([removed]), {"time": removed, "action": "removed", "name": "X"}, NOW, removed - timedelta(days=5), [])
    assert a["status"] == "not_enough_history"


def test_history_start_covers_records_older_than_first_in_file():
    # Seen on a real PC: after a clock change the first record in the log was
    # dated later than some crash records. History must start at the earliest.
    probe = sample_probe()
    first = min(build_incidents(probe["events"]["data"]), key=lambda i: i["time"])["time"]
    probe["event_log_start"] = {"ok": True, "data": (first + timedelta(hours=7)).isoformat()}
    assert analyse(probe, load_db(), now=NOW)["history_start"] == first


def test_real_world_icue_story():
    db = load_db()
    c = analyse(sample_probe(), db, now=NOW)
    removal = next(a for a in c["analyses"] if a["action"] == "removed")
    assert removal["status"] == "analysed"
    assert removal["before"] == 9 and removal["after"] == 0  # 8 shutdowns + the blue screen; power-button ones excluded
    assert removal["confidence"] == "strong"
    install = next(a for a in c["analyses"] if a["action"] == "installed" and "iCUE" in a["name"])
    assert install["confidence"] == "moderate"               # AMD driver install 3 days later is a confounder
    assert any("AMD Software" in x["name"] for x in install["confounders"])
    assert c["last_30_days"] == {"crashes": 0, "gpu_resets": 1, "fatal_hardware": 0, "power_button": 2}


def test_failed_event_log_means_no_crash_conclusions():
    c = analyse(sample_probe(events_ok=False), load_db(), now=NOW)
    assert c["ok"] is False and c["incidents"] == [] and c["error"]


# --------------------------------------------------------------- health score
def test_score_is_withheld_when_checks_fail():
    r = full_scan(load_db(), probe_fn=lambda: sample_probe(events_ok=False), process_fn=sample_processes, now=NOW)
    assert r["health"]["score"] is None
    assert "Windows crash records" in r["health"]["failed_checks"]


def test_score_lists_every_deduction():
    r = full_scan(load_db(), probe_fn=sample_probe, process_fn=sample_processes, now=NOW)
    h = r["health"]
    assert h["score"] == 100 - sum(d["points"] for d in h["deductions"])
    reasons = " ".join(d["reason"] for d in h["deductions"])
    assert "graphics driver reset" in reasons
    assert "crash" not in reasons.replace("graphics", "")    # power-button shutdowns cost nothing


def test_score_caps_conflicts_and_crashes():
    findings = [{"affects_score": True, "severity": "high", "title": f"c{i}"} for i in range(6)]
    crash = {"last_30_days": {"crashes": 20, "gpu_resets": 0, "fatal_hardware": 0}}
    checks = {"processes": True, "software": True, "services": True, "events": True}
    h = score(findings, crash, checks)
    assert h["score"] == 100 - 40 - 30


def test_process_listing_failure_withholds_score():
    def boom():
        raise RuntimeError("no access")
    r = full_scan(load_db(), probe_fn=sample_probe, process_fn=boom, now=NOW)
    assert r["health"]["score"] is None and r["checks"]["processes"] is False


def test_repeated_install_entries_become_one_change():
    """Seen on a real PC: one OpenRGB install showed up as four separate changes."""
    from datetime import datetime, timedelta
    from conflictguard.crash import merge_changes
    from conflictguard.rules import load_db
    t = datetime(2026, 12, 1, 15, 0)
    rows = [{"time": t + timedelta(minutes=i), "action": "installed", "name": n, "product": "openrgb",
             "source": "installer log"} for i, n in enumerate(["OpenRGB", "OpenRGB 1.0", "openrgb", "OpenRGB"])]
    rows.append({"time": t + timedelta(days=3), "action": "installed", "name": "OpenRGB", "product": "openrgb",
                 "source": "installer log"})
    rows.append({"time": t + timedelta(minutes=5), "action": "removed", "name": "OpenRGB", "product": "openrgb",
                 "source": "installer log"})
    out = merge_changes(rows, load_db())
    assert [(c["action"], c["time"]) for c in out] == [
        ("installed", t), ("removed", t + timedelta(minutes=5)), ("installed", t + timedelta(days=3))]
    assert out[0]["parts"] == 4
