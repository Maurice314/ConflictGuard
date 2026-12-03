"""One full, read-only scan: probes -> conflicts -> crash analysis -> score."""
from datetime import datetime

from . import __version__
from .crash import analyse as analyse_crashes
from .health import score as health_score
from .paths import data_file
from .probes import build_inventory, run_probe, running_processes
from .rules import detect_products, evaluate, hardware_access_drivers


def full_scan(db, probe_fn=run_probe, process_fn=running_processes, now=None):
    started = datetime.now()
    probe = probe_fn()
    try:
        processes = process_fn()
        processes_ok = True
    except Exception:                 # noqa: BLE001 - reported as a failed check
        processes, processes_ok = [], False
    inventory = build_inventory(probe)
    products = detect_products(db, processes, probe)
    findings = evaluate(db, products, inventory)
    crash = analyse_crashes(probe, db, now=now)
    checks = {
        "processes": processes_ok,
        "software": probe.get("software", {}).get("ok", False),
        "services": probe.get("services", {}).get("ok", False),
        "events": probe.get("events", {}).get("ok", False),
        "installs": probe.get("installs", {}).get("ok", False),
        "kernel_drivers": probe.get("kernel_drivers", {}).get("ok", False),
        "inventory": any(inventory["status"].values()),
    }
    errors = {k: v.get("error") for k, v in probe.items() if not v.get("ok")}
    result = {
        "version": __version__,
        "scanned_at": started,
        "duration_s": round((datetime.now() - started).total_seconds(), 1),
        "checks": checks,
        "errors": errors,
        "inventory": inventory,
        "products": {k: v for k, v in products.items() if v["installed"] or v["running"]},
        "findings": findings,
        "drivers": hardware_access_drivers(probe),
        "startup": [s.get("name") for s in (probe.get("startup", {}).get("data") or [])][:60],
        "crash": crash,
        "health": health_score(findings, crash, checks),
    }
    write_report(result)
    return result


def write_report(result):
    """A plain-text copy for sharing in support threads. Stays on this PC."""
    inv, crash, h = result["inventory"], result["crash"], result["health"]
    lines = [f"Conflict Guard {result['version']} report - {result['scanned_at']:%Y-%m-%d %H:%M}",
             "=" * 60,
             f"Health: {h['score'] if h['score'] is not None else 'not scored'} ({h['label']})"]
    lines += [f"  -{d['points']}: {d['reason']}" for d in h["deductions"]]
    if h["failed_checks"]:
        lines.append("  Couldn't check: " + ", ".join(h["failed_checks"]))
    lines += ["", "System"]
    for c in inv["cpu"]:
        lines.append(f"  CPU: {c.get('name')}")
    for g in inv["gpus"]:
        lines.append(f"  GPU: {g['name']} ({g['type']}, driver {g.get('driver_version')})")
    b = inv["board"] or {}
    lines.append(f"  Motherboard: {b.get('manufacturer')} {b.get('product')} (BIOS {b.get('bios_version')})")
    lines += ["", "Conflicts"]
    for f in result["findings"]:
        lines.append(f"  [{f['state']}] {f['title']} - {f['severity']}, {f['evidence']}")
        for s in f["sources"]:
            lines.append(f"      source: {s['url']}")
    if not result["findings"]:
        lines.append("  None found")
    lines += ["", "Crash history"]
    for i in crash["incidents"][-25:]:
        extra = f" {i['stop_code']} {i.get('stop_name') or ''}" if i.get("stop_code") else ""
        lines.append(f"  {i['time']:%Y-%m-%d %H:%M}  {i['label']}{extra}")
    for a in crash["analyses"]:
        if a["status"] == "analysed":
            lines.append(f"  {a['action']} {a['name']} on {a['time']:%Y-%m-%d}: {a['before']} before vs "
                         f"{a['after']} after in {a['window_days']}-day windows, confidence {a['confidence']}")
    with open(data_file("report.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
