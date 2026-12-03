"""PC health score: transparent, conservative, and never guessed.

Rules
* The score only reflects problems Conflict Guard actually confirmed:
  documented conflicts that are running right now, and crashes, graphics
  driver resets and fatal hardware errors from the last 30 days.
* Installed-but-not-running conflicts, single-user reports, informational
  drivers and corrected hardware errors never cost points.
* If a check the score depends on failed, there is NO score. A failed check is
  not evidence of a healthy PC.
* Every deduction is listed with its reason, so the number can be audited.
"""

REQUIRED_CHECKS = {
    "processes": "running programs",
    "software": "installed programs",
    "services": "background services",
    "events": "Windows crash records",
}
SEVERITY_POINTS = {"high": 15, "medium": 10, "low": 5, "info": 0}


def score(findings, crash, check_status):
    failed = [label for key, label in REQUIRED_CHECKS.items() if not check_status.get(key)]
    if failed:
        return {"score": None, "label": "Check incomplete", "deductions": [],
                "failed_checks": failed,
                "explanation": "Conflict Guard couldn't read: " + ", ".join(failed)
                               + ". No score is shown, because missing information isn't the "
                                 "same as a healthy PC."}

    deductions = []
    conflict_points = 0
    for f in findings:
        if f["affects_score"]:
            pts = SEVERITY_POINTS.get(f["severity"], 0)
            if pts:
                conflict_points += pts
                deductions.append({"points": pts, "reason": f"Running together right now: {f['title']}"})
    if conflict_points > 40:
        deductions.append({"points": 40 - conflict_points, "reason": "Cap: conflicts can cost at most 40 points"})

    last = crash["last_30_days"]
    for key, each, cap, text in (("crashes", 6, 30, "crash{s} or unexpected shutdown{s} in the last 30 days"),
                                 ("fatal_hardware", 8, 24, "fatal hardware error{s} in the last 30 days"),
                                 ("gpu_resets", 2, 10, "graphics driver reset{s} in the last 30 days")):
        n = last.get(key, 0)
        if n:
            s = "" if n == 1 else "s"
            text_n = text.format(s=s)
            deductions.append({"points": min(cap, n * each), "reason": f"{n} {text_n}"})

    value = max(0, 100 - sum(d["points"] for d in deductions))
    if value >= 90:
        label = "Looking great"
    elif value >= 70:
        label = "Mostly healthy"
    elif value >= 50:
        label = "Needs attention"
    else:
        label = "Needs help"
    return {"score": value, "label": label, "deductions": deductions, "failed_checks": [],
            "explanation": "Based only on what Conflict Guard checks: running conflicts it can "
                           "document, and crashes, graphics driver resets and fatal hardware "
                           "errors in the last 30 days. It isn't a full health check of your PC."}
