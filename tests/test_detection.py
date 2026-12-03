"""GPU classification, product detection, conflict rules and the database itself."""
import re

import pytest

from conftest import sample_probe, sample_processes
from conflictguard.probes import build_inventory, classify_gpu, gpu_vendor, normalise
from conflictguard.rules import detect_products, evaluate, hardware_access_drivers, load_db, SEVERITIES, EVIDENCE


@pytest.mark.parametrize("name,expected", [
    ("AMD Radeon(TM) Graphics", "integrated"),
    ("AMD Radeon Graphics", "integrated"),
    ("AMD Radeon RX 9070 XT", "discrete"),
    ("Radeon RX 7900 XTX", "discrete"),
    ("NVIDIA GeForce RTX 5090", "discrete"),
    ("Intel(R) UHD Graphics 770", "integrated"),
    ("Intel(R) Iris(R) Xe Graphics", "integrated"),
    ("Intel(R) Arc(TM) A770 Graphics", "discrete"),
    ("Intel(R) Arc(TM) Graphics", "integrated"),
    ("Microsoft Basic Display Adapter", "integrated"),
    ("Some Future GPU", "unknown"),
    ("", "unknown"),
])
def test_classify_gpu(name, expected):
    assert classify_gpu(name) == expected


def test_gpu_vendor():
    assert gpu_vendor("AMD Radeon RX 9070 XT") == "amd"
    assert gpu_vendor("NVIDIA GeForce RTX 5090") == "nvidia"
    assert gpu_vendor("Intel(R) UHD Graphics") == "intel"


def test_normalise_coerces_shapes_and_marks_missing_sections_failed():
    raw = {"os": {"ok": True, "data": [{"caption": "Win"}]}, "cpu": {"ok": True, "data": {"name": "X"}},
           "event_log_start": {"ok": True, "data": ["2026-01-01T00:00:00"]}, "gpus": {"ok": False, "error": "nope"}}
    out = normalise(raw)
    assert out["os"]["data"] == {"caption": "Win"}
    assert out["cpu"]["data"] == [{"name": "X"}]
    assert out["event_log_start"]["data"] == "2026-01-01T00:00:00"
    assert out["gpus"] == {"ok": False, "error": "nope"}
    assert out["events"]["ok"] is False                      # missing is failed, never "empty"


def test_inventory():
    inv = build_inventory(sample_probe())
    types_ = {g["name"]: g["type"] for g in inv["gpus"]}
    assert types_ == {"AMD Radeon(TM) Graphics": "integrated", "AMD Radeon RX 9070 XT": "discrete"}
    assert len(inv["usb_devices"]) == 1                      # duplicates merged
    assert any(d["device"] == "AMD SMBus" for d in inv["drivers"])
    assert not any(d["device"].startswith("PCI standard") for d in inv["drivers"])


def _findings(probe=None, procs=None):
    db = load_db()
    probe = probe or sample_probe()
    products = detect_products(db, procs if procs is not None else sample_processes(), probe)
    return db, products, evaluate(db, products, build_inventory(probe))


def test_detects_running_documented_conflicts():
    _, products, findings = _findings()
    active = {f["id"] for f in findings if f["state"] == "active"}
    assert "armoury_crate-openrgb" in active
    assert "asus_aura-openrgb" in active                     # service running counts
    assert "nzxt_cam-openrgb" in active
    assert products["asus_aura"]["running_services"] == ["LightingService"]


def test_no_false_service_match_for_short_patterns():
    db, products, _ = _findings()
    assert not products["msi_center"]["running"]              # MSiSCSI must not look like MSI Center


def test_unsourced_pairs_are_not_reported():
    _, _, findings = _findings()
    ids = {f["id"] for f in findings}
    assert "lconnect-openrgb" not in ids                     # was invented in 1.0; no source found
    assert all(f["sources"] for f in findings if f["kind"] == "conflict")


def test_icue_rule_needs_a_discrete_radeon():
    probe = sample_probe()
    probe["software"]["data"].append({"name": "Corsair iCUE5 Software"})
    _, _, findings = _findings(probe)
    assert any(f["id"] == "icue-discrete-radeon" for f in findings)

    probe["gpus"]["data"] = [{"name": "AMD Radeon(TM) Graphics"}, {"name": "NVIDIA GeForce RTX 5090"}]
    _, _, findings = _findings(probe)
    assert not any(f["id"] == "icue-discrete-radeon" for f in findings)


def test_single_user_report_never_affects_score():
    probe = sample_probe()
    probe["software"]["data"].append({"name": "Corsair iCUE5 Software"})
    procs = sample_processes() + [{"pid": 300, "name": "iCUE.exe", "exe": "x", "user": "me", "mine": True}]
    _, _, findings = _findings(probe, procs)
    rule = next(f for f in findings if f["id"] == "icue-discrete-radeon")
    assert rule["state"] == "active" and rule["affects_score"] is False


def test_installed_only_conflicts_do_not_affect_score():
    _, _, findings = _findings(procs=[])
    assert findings and all(not f["affects_score"] for f in findings)
    assert all(f["state"] != "active" for f in findings)      # the Aura service still counts as running


def test_hardware_access_drivers():
    assert [d["label"] for d in hardware_access_drivers(sample_probe())] == ["PawnIO"]
    assert hardware_access_drivers({"kernel_drivers": {"ok": False}}) is None


# --------------------------------------------------------------- the database
def test_database_integrity():
    db = load_db()
    ids = [c["id"] for c in db["conflicts"]]
    assert len(ids) == len(set(ids))
    assert len(db["conflicts"]) >= 25
    for c in db["conflicts"]:
        assert all(p in db["products"] for p in c["products"]), c["id"]
        assert c["severity"] in SEVERITIES and c["evidence"] in EVIDENCE
        assert c["symptoms"] and c["solutions"] and c["mechanism"]
        assert c["sources"], f"{c['id']} has no source"
        for s in c["sources"]:
            assert re.match(r"^https://", s["url"]) and s["title"] and s["publisher"] and s["accessed"]
    for pid, p in db["products"].items():
        if p["closable"]:
            assert p["process_names"], f"{pid} is closable but has no exact process names"
        assert all(n.lower().endswith(".exe") for n in p["process_names"])
        if "virtual_machine" in p["categories"]:
            assert not p["closable"]
