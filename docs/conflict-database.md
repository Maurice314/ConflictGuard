# The conflict database

File: `conflictguard/data/conflicts.json`. It's validated by `tests/test_detection.py::test_database_integrity`, which CI runs on every change.

## Products

```json
"icue": {
  "name": "Corsair iCUE",
  "vendor": "Corsair",
  "categories": ["rgb", "fan_control", "monitoring"],
  "process_names": ["iCUE.exe"],
  "install_patterns": ["icue"],
  "service_patterns": ["corsair"],
  "closable": true,
  "controls_cooling": true,
  "note": "optional text shown to users"
}
```

- `process_names`: exact executable names from Task Manager > Details. These are used to detect that the program is **running** and are the only names Conflict Guard may close. Leave it empty if you aren't sure; the product is then detected by its installed name only and never closed automatically.
- `install_patterns`: lowercase text found in the name under Settings > Apps (or the Store package name). Used to detect that it's **installed**.
- `service_patterns`: text matched at the start of a word in a Windows service's name or display name. Keep these specific; short patterns like "msi" cause false matches (MSiSCSI).
- `closable`: may Conflict Guard offer to close it? Never true for services, security software or virtual machine software.
- `controls_cooling`: shows the fan/pump warning before closing.

## Conflicts

```json
{
  "id": "hwinfo-icue",
  "products": ["hwinfo", "icue"],
  "title": "HWiNFO and Corsair iCUE",
  "mechanism": "Why they interfere, in plain language.",
  "symptoms": ["What users notice"],
  "severity": "medium",
  "affected_versions": "Which versions, or that the source doesn't say",
  "solutions": ["What to do, from the source where possible"],
  "evidence": "developer_forum",
  "sources": [{"title": "...", "publisher": "...", "type": "developer-forum", "url": "https://...", "accessed": "2026-12-03"}]
}
```

- `id` is the two product ids sorted and joined with `-`.
- `severity`: `high` (crashes, data loss, overheating risk), `medium` (things stop working), `low` (minor or occasional), `info`.
- `evidence`: `vendor_documented` (vendor docs or support), `developer_forum` (a developer of one program, on record), `community_reports` (several independent reports), or `single_user_report`. Only `vendor_documented` and `developer_forum` conflicts affect the health score, and only while both programs are running.
- At least one `https` source is required. Record the date you checked it.

## Hardware rules

Like conflicts, but between one product and a type of hardware (for example a dedicated AMD GPU, matched with `gpu_vendor` and `gpu_type`). The single rule in 1.1 is a `single_user_report` and never affects the score.

## Sources used in 1.1

- Corsair, "List of programs known to conflict with CORSAIR iCUE"
- SignalRGB documentation, "Conflicting Programs"
- OpenRGB wiki, Frequently Asked Questions
- NZXT Support articles on RAM RGB software and CAM device conflicts
- HWiNFO forum (developer statement) and Corsair forum (workaround) on HWiNFO and iCUE

Several vendors don't publish process names; those products are detected by installed name only.
