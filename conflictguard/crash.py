"""Crash Detective: turn Windows' event records into an honest crash history.

Key ideas
* Event 41 (Kernel-Power) is classified using its own data: a non-zero
  BugcheckCode means a blue screen; a non-zero PowerButtonTimestamp (or
  LongPowerButtonPressDetected) means someone held the power button, which is
  NOT a crash and is excluded from crash counts. (Microsoft: "Advanced
  troubleshooting for Event ID 41".)
* Windows often writes several records for one crash, so records within ten
  minutes are merged into one incident.
* "Did removing app X fix the crashes?" is answered by comparing two windows
  of EQUAL length before and after the change, only once enough time has
  passed, using an exact binomial test. The answer is a confidence level, and
  the wording always says this is correlation, not proof.
"""
import math
import re
from datetime import datetime, timedelta

from .probes import parse_install_date, parse_time

BUGCHECK_NAMES = {
    0x0A: "IRQL_NOT_LESS_OR_EQUAL", 0x19: "BAD_POOL_HEADER", 0x1A: "MEMORY_MANAGEMENT",
    0x1E: "KMODE_EXCEPTION_NOT_HANDLED", 0x3B: "SYSTEM_SERVICE_EXCEPTION",
    0x50: "PAGE_FAULT_IN_NONPAGED_AREA", 0x7E: "SYSTEM_THREAD_EXCEPTION_NOT_HANDLED",
    0x7F: "UNEXPECTED_KERNEL_MODE_TRAP", 0x9F: "DRIVER_POWER_STATE_FAILURE",
    0xC2: "BAD_POOL_CALLER", 0xD1: "DRIVER_IRQL_NOT_LESS_OR_EQUAL", 0xEF: "CRITICAL_PROCESS_DIED",
    0x101: "CLOCK_WATCHDOG_TIMEOUT", 0x116: "VIDEO_TDR_FAILURE", 0x117: "VIDEO_TDR_TIMEOUT_DETECTED",
    0x124: "WHEA_UNCORRECTABLE_ERROR", 0x12B: "FAULTY_HARDWARE_CORRUPTED_PAGE",
    0x133: "DPC_WATCHDOG_VIOLATION", 0x139: "KERNEL_SECURITY_CHECK_FAILURE",
}
BUGCHECK_REFERENCE = "https://learn.microsoft.com/windows-hardware/drivers/debugger/bug-check-code-reference2"

KIND_LABEL = {
    "bugcheck": "Blue screen (Windows stopped with an error)",
    "unexpected_shutdown": "Shut off or restarted unexpectedly, cause not recorded",
    "power_button": "Switched off by holding the power button",
    "hardware_error_fatal": "Fatal hardware error reported",
    "gpu_reset": "Graphics driver stopped responding and recovered",
    "hardware_error_corrected": "Corrected hardware error (handled automatically)",
    "hardware_error": "Hardware error reported (type not recorded)",
}
PRIORITY = ["bugcheck", "power_button", "hardware_error_fatal", "unexpected_shutdown",
            "gpu_reset", "hardware_error", "hardware_error_corrected"]
COUNTS_AS_CRASH = {"bugcheck", "unexpected_shutdown", "hardware_error_fatal"}
WHEA_FATAL_IDS = {18}                # "A fatal hardware error has occurred"
WHEA_CORRECTED_IDS = {17, 19, 47}     # corrected PCIe / machine-check / memory errors


def _int(value):
    try:
        s = str(value).strip()
        return int(s, 16) if s.lower().startswith("0x") else int(s)
    except (TypeError, ValueError):
        return 0


def classify_event(row):
    """One event record -> (kind, details) or None if it's not relevant."""
    eid, provider = row.get("id"), (row.get("provider") or "")
    data, msg = row.get("data") or {}, row.get("msg") or ""
    if eid == 41 and "Kernel-Power" in provider:
        code = _int(data.get("BugcheckCode"))
        if code:
            return "bugcheck", {"code": code}
        if _int(data.get("PowerButtonTimestamp")) or str(data.get("LongPowerButtonPressDetected")).lower() == "true":
            return "power_button", {}
        return "unexpected_shutdown", {}
    if eid == 6008:
        return "unexpected_shutdown", {}
    if eid == 1001 and ("SystemErrorReporting" in provider or "BugCheck" in provider):
        m = re.search(r"0x[0-9a-fA-F]{8}", " ".join(str(v) for v in data.values()) + " " + msg)
        return "bugcheck", {"code": int(m.group(0), 16) if m else 0}
    if eid == 4101:
        m = re.search(r"[Dd]isplay driver (\S+) stopped", msg)
        return "gpu_reset", {"driver": m.group(1) if m else None}
    if "WHEA-Logger" in provider:
        text = msg.lower()
        if "fatal" in text or (eid in WHEA_FATAL_IDS and "corrected" not in text):
            return "hardware_error_fatal", {"event_id": eid}
        if "corrected" in text or eid in WHEA_CORRECTED_IDS:
            return "hardware_error_corrected", {"event_id": eid}
        return "hardware_error", {"event_id": eid}
    return None


def build_incidents(rows, gap_minutes=10):
    """Classify records and merge those belonging to the same incident."""
    items = []
    for row in rows or []:
        when = parse_time(row.get("t"))
        res = classify_event(row)
        if when and res:
            items.append((when, res[0], res[1]))
    items.sort(key=lambda x: x[0])
    groups = []
    for when, kind, details in items:
        g = groups[-1] if groups else None
        # corrected hardware errors are frequent and harmless; keep them separate
        minor = {"hardware_error_corrected", "hardware_error"}
        mergeable = g and kind not in minor and g["kinds"] - minor \
            and when - g["last"] <= timedelta(minutes=gap_minutes)
        if mergeable:
            g["kinds"].add(kind)
            g["last"] = when
            g["details"].update({k: v for k, v in details.items() if v})
        else:
            groups.append({"time": when, "last": when, "kinds": {kind}, "details": dict(details)})
    incidents = []
    for g in groups:
        kind = next(k for k in PRIORITY if k in g["kinds"])
        code = g["details"].get("code")
        inc = {"time": g["time"], "kind": kind, "label": KIND_LABEL[kind],
               "counts_as_crash": kind in COUNTS_AS_CRASH}
        if kind == "bugcheck" and code:
            inc["stop_code"] = f"0x{code:08X}"
            inc["stop_name"] = BUGCHECK_NAMES.get(code)
        if g["details"].get("driver"):
            inc["driver"] = g["details"]["driver"]
        incidents.append(inc)
    return incidents


# ---------------------------------------------------------------------------
# Install / removal history
# ---------------------------------------------------------------------------
MSI_PATTERNS = [
    (re.compile(r"Product:\s*(.+?)\s*--\s*Installation completed", re.I), "installed"),
    (re.compile(r"Product:\s*(.+?)\s*--\s*Removal completed", re.I), "removed"),
    (re.compile(r"installed the product\.\s*Product Name:\s*(.+?)\.\s*Product Version", re.I), "installed"),
    (re.compile(r"removed the product\.\s*Product Name:\s*(.+?)\.\s*Product Version", re.I), "removed"),
]
CONFOUNDER_WORDS = ("amd software", "radeon", "nvidia graphics driver", "geforce", "chipset",
                    "intel graphics", "bios", "firmware")


def parse_install_event(message):
    for pattern, action in MSI_PATTERNS:
        m = pattern.search(message or "")
        if m:
            return m.group(1).strip(), action
    return None, None


def match_product(name, db):
    low = (name or "").lower()
    for pid, prod in db["products"].items():
        if any(p.lower() in low for p in prod.get("install_patterns", [])):
            return pid
    return None


def change_history(probe, db):
    """Installs and removals of hardware-related software (and GPU/chipset
    drivers, which matter as possible alternative explanations)."""
    changes = []
    sec = probe.get("installs", {})
    if sec.get("ok"):
        for row in sec["data"]:
            name, action = parse_install_event(row.get("msg") or "")
            when = parse_time(row.get("t"))
            if not name or not when:
                continue
            pid = match_product(name, db)
            if pid or any(w in name.lower() for w in CONFOUNDER_WORDS):
                changes.append({"time": when, "action": action, "name": name, "product": pid,
                                "source": "installer log"})
    seen = {(c["name"].lower(), c["action"]) for c in changes}
    seen_products = {(c["product"], c["action"]) for c in changes if c["product"]}
    soft = probe.get("software", {})
    if soft.get("ok"):
        for s in soft["data"]:
            name = s.get("name") or ""
            pid = match_product(name, db)
            date = parse_install_date(s.get("installed"))
            if pid and date and (name.lower(), "installed") not in seen \
                    and (pid, "installed") not in seen_products:
                changes.append({"time": date, "action": "installed", "name": name, "product": pid,
                                "source": "installed programs list (date only)"})
    return merge_changes(changes, db)


MERGE_WINDOW_HOURS = 24


def merge_changes(changes, db):
    """One install often writes several log entries (Windows logs the start and
    the end, and suites like Armoury Crate install many parts). Treat the same
    product with the same action within a day as one change, named after the
    product."""
    changes = sorted(changes, key=lambda c: c["time"])
    merged = []
    for c in changes:
        key = (c["product"] or c["name"].lower(), c["action"])
        prev = next((m for m in reversed(merged) if (m["product"] or m["name"].lower(), m["action"]) == key), None)
        if prev and (c["time"] - prev["time"]).total_seconds() <= MERGE_WINDOW_HOURS * 3600:
            prev["parts"] = prev.get("parts", 1) + 1
            continue
        c = dict(c)
        if c["product"]:
            c["name"] = db["products"][c["product"]]["name"]
        merged.append(c)
    return merged


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------
def binom_cdf(k, n, p=0.5):
    """P(X <= k) for X ~ Binomial(n, p)."""
    if n <= 0:
        return 1.0
    return min(1.0, sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(0, k + 1)))


MIN_OBSERVATION_DAYS = 14
MAX_WINDOW_DAYS = 60


def analyse_change(incidents, change, now, history_start, all_changes):
    """Compare crash counts in equal windows before and after one change."""
    t = change["time"]
    crashes = [i["time"] for i in incidents if i["counts_as_crash"]]
    observed_after = (now - t).total_seconds() / 86400
    result = {"name": change["name"], "action": change["action"], "time": t,
              "product": change.get("product")}
    if observed_after < MIN_OBSERVATION_DAYS:
        result.update(status="too_early", days_observed=max(0, int(observed_after)),
                      days_needed=MIN_OBSERVATION_DAYS)
        return result
    available_before = (t - history_start).total_seconds() / 86400 if history_start else MAX_WINDOW_DAYS
    window = int(min(MAX_WINDOW_DAYS, observed_after, available_before))
    if window < MIN_OBSERVATION_DAYS:
        result.update(status="not_enough_history", window_days=max(0, window))
        return result
    start, end = t - timedelta(days=window), t + timedelta(days=window)
    before = sum(1 for c in crashes if start <= c < t)
    after = sum(1 for c in crashes if t <= c < end)
    n = before + after
    result.update(window_days=window, before=before, after=after)
    if n < 3:
        result.update(status="not_enough_crashes")
        return result
    # Under "the change made no difference", each crash is equally likely to
    # fall in either window: a fair coin. p = chance of a split this lopsided.
    if change["action"] == "removed":
        p = binom_cdf(after, n)
        direction_ok = after < before
    else:
        p = binom_cdf(before, n)
        direction_ok = after > before
    if not direction_ok:
        confidence = "none"
    elif p < 0.01 and n >= 6:
        confidence = "strong"
    elif p < 0.05:
        confidence = "moderate"
    elif p < 0.2:
        confidence = "weak"
    else:
        confidence = "none"
    confounders = [c for c in all_changes if c is not change
                   and abs((c["time"] - t).total_seconds()) <= 7 * 86400]
    if confounders and confidence == "strong":
        confidence = "moderate"
    result.update(status="analysed", p_value=round(p, 4), confidence=confidence,
                  confounders=[{"name": c["name"], "action": c["action"], "time": c["time"]}
                               for c in confounders])
    return result


def analyse(probe, db, now=None):
    now = now or datetime.now()
    events_ok = probe.get("events", {}).get("ok", False)
    incidents = build_incidents(probe["events"]["data"]) if events_ok else []
    history_start = parse_time(probe.get("event_log_start", {}).get("data")) \
        if probe.get("event_log_start", {}).get("ok") else None
    # The "oldest" record is the first one in the file, not the earliest time:
    # after a clock or time zone change, records can carry earlier times.
    # History reaches back at least as far as any record we actually read.
    if history_start and incidents:
        history_start = min(history_start, incidents[0]["time"])
    changes = change_history(probe, db)
    hw_changes = [c for c in changes if c.get("product")]
    analyses = [analyse_change(incidents, c, now, history_start, changes) for c in hw_changes
                if (now - c["time"]).days <= 365]

    timeline = []
    for back in range(5, -1, -1):
        y, m = now.year, now.month - back
        while m <= 0:
            m += 12
            y -= 1
        key = f"{y}-{m:02d}"
        month = [i for i in incidents if i["time"].strftime("%Y-%m") == key]
        timeline.append({
            "key": key, "label": datetime(y, m, 1).strftime("%b"),
            "crashes": sum(1 for i in month if i["counts_as_crash"]),
            "gpu_resets": sum(1 for i in month if i["kind"] == "gpu_reset"),
            "power_button": sum(1 for i in month if i["kind"] == "power_button"),
        })
    recent = now - timedelta(days=30)
    return {
        "ok": events_ok,
        "error": None if events_ok else probe.get("events", {}).get("error"),
        "history_start": history_start,
        "incidents": incidents,
        "changes": changes,
        "analyses": analyses,
        "timeline": timeline,
        "last_30_days": {
            "crashes": sum(1 for i in incidents if i["counts_as_crash"] and i["time"] >= recent),
            "gpu_resets": sum(1 for i in incidents if i["kind"] == "gpu_reset" and i["time"] >= recent),
            "fatal_hardware": sum(1 for i in incidents if i["kind"] == "hardware_error_fatal" and i["time"] >= recent),
            "power_button": sum(1 for i in incidents if i["kind"] == "power_button" and i["time"] >= recent),
        },
        "bugcheck_reference": BUGCHECK_REFERENCE,
    }
