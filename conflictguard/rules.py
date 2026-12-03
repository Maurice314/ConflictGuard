"""Conflict detection against the sourced database in data/conflicts.json."""
import json
import re

from .paths import bundled

SEVERITIES = ("info", "low", "medium", "high")
EVIDENCE = ("vendor_documented", "developer_forum", "community_reports", "single_user_report")

# Kernel drivers that give programs raw access to hardware (SMBus, I/O ports,
# memory). Listed for information; their presence alone isn't a problem.
HARDWARE_ACCESS_DRIVERS = [
    ("winring0", "WinRing0", "Used by many fan, RGB and monitoring tools."),
    ("pawnio", "PawnIO", "Used by newer versions of OpenRGB and monitoring tools."),
    ("inpout", "InpOut", "Generic I/O port access."),
    ("asio", "ASUS AsIO", "Installed with ASUS software such as Armoury Crate and AI Suite."),
    ("corsairllaccess", "Corsair LL Access", "Installed with Corsair iCUE."),
    ("rtcore", "RTCore", "Installed with MSI Afterburner."),
    ("glckio", "Gigabyte GLCKIO", "Installed with Gigabyte RGB Fusion and related tools."),
    ("hwinfo", "HWiNFO driver", "Installed with HWiNFO."),
]


def load_db(path=None):
    with open(path or bundled("data", "conflicts.json"), encoding="utf-8") as fh:
        return json.load(fh)


def _boundary_match(pattern, text):
    return re.search(r"(^|[^a-z0-9])" + re.escape(pattern.lower()), text.lower()) is not None


def detect_products(db, processes, probe):
    """For each product: is it running (process or service) and/or installed?"""
    running_names = {}
    for p in processes:
        running_names.setdefault(p["name"].lower(), []).append(p)
    software = []
    for key in ("software", "appx"):
        sec = probe.get(key, {})
        if sec.get("ok"):
            software += [str(s.get("name") or "") for s in sec["data"]]
    services = probe.get("services", {}).get("data") if probe.get("services", {}).get("ok") else []

    found = {}
    for pid, prod in db["products"].items():
        procs = []
        for name in prod.get("process_names", []):
            procs += running_names.get(name.lower(), [])
        svc_running = [s for s in services if s.get("state") == "Running" and any(
            _boundary_match(pat, f"{s.get('name', '')} {s.get('display', '')}")
            for pat in prod.get("service_patterns", []))]
        installed = [name for name in software if any(
            pat.lower() in name.lower() for pat in prod.get("install_patterns", []))]
        found[pid] = {
            "id": pid, "name": prod["name"],
            "running": bool(procs or svc_running),
            "running_processes": sorted({p["name"] for p in procs}),
            "running_services": sorted({s.get("display") or s.get("name") for s in svc_running}),
            "installed": bool(installed) or bool(procs),
            "installed_as": sorted(set(installed))[:5],
            "closable": bool(prod.get("closable")) and bool(prod.get("process_names")),
            # Only processes started by this user can be closed; services and admin/SYSTEM
            # copies are left alone, so the button is shown only when there is one to close.
            "closable_now": bool(prod.get("closable")) and any(p.get("mine") for p in procs),
            "runs_in_background": bool(svc_running) or any(not p.get("mine") for p in procs),
            "controls_cooling": bool(prod.get("controls_cooling")),
            "note": prod.get("note"),
        }
    return found


def evaluate(db, products, inventory):
    """Return findings for every conflict where both sides are at least installed."""
    findings = []
    for c in db["conflicts"]:
        a, b = (products[p] for p in c["products"])
        if not (a["installed"] and b["installed"]):
            continue
        if a["running"] and b["running"]:
            state = "active"
        elif a["running"] or b["running"]:
            state = "one_running"
        else:
            state = "installed"
        findings.append(_finding("conflict", c, [a, b], state))

    for rule in db.get("hardware_rules", []):
        prod = products.get(rule["product"])
        if not prod or not prod["installed"]:
            continue
        gpus = [g for g in inventory.get("gpus", [])
                if g["vendor"] == rule["gpu_vendor"] and g["type"] == rule["gpu_type"]]
        if not gpus:
            continue
        f = _finding("hardware_rule", rule, [prod], "active" if prod["running"] else "installed")
        f["hardware"] = [g["name"] for g in gpus]
        findings.append(f)

    order = {"active": 0, "one_running": 1, "installed": 2}
    sev = {s: i for i, s in enumerate(reversed(SEVERITIES))}
    findings.sort(key=lambda f: (order[f["state"]], sev.get(f["severity"], 9), f["title"]))
    return findings


def _finding(kind, entry, prods, state):
    return {
        "id": entry["id"], "kind": kind, "title": entry["title"], "state": state,
        "products": prods, "severity": entry["severity"], "evidence": entry["evidence"],
        "mechanism": entry["mechanism"], "symptoms": entry["symptoms"],
        "solutions": entry["solutions"], "sources": entry["sources"],
        "affected_versions": entry.get("affected_versions"),
        # Only conflicts that are happening right now, and that a vendor or
        # developer has documented, count against the health score.
        "affects_score": state == "active" and entry["evidence"] in ("vendor_documented", "developer_forum")
                         and kind == "conflict",
    }


def hardware_access_drivers(probe):
    sec = probe.get("kernel_drivers", {})
    if not sec.get("ok"):
        return None
    found = []
    for d in sec["data"]:
        text = f"{d.get('name', '')} {d.get('display', '')}".lower()
        for key, label, why in HARDWARE_ACCESS_DRIVERS:
            if key in text:
                found.append({"driver": d.get("name"), "label": label, "why": why})
                break
    return found
