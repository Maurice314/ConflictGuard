# Contributing to Conflict Guard

Thanks for helping. Conflict Guard is a passion project, and its value depends on being accurate and trustworthy, so a few rules matter more than usual.

## Ground rules

1. **Sources over memory.** Every conflict needs a link to a vendor support page, documentation, release notes, or a statement by a developer of one of the programs. Forum posts by ordinary users can support a report but can't be its only source.
2. **No fake results.** Never add code that shows a result it didn't measure. If something can't be checked, say so.
3. **Correlation isn't causation.** Wording in Crash Detective must stay cautious.
4. **Privacy first.** No telemetry, no automatic uploads, no new network calls without an explicit opt-in.
5. **Safety first.** Changes to `actions.py` or `server.py` need tests for the new behaviour and a careful review.

## Ways to help

### Report or add a conflict

Open a **Report a software conflict** issue, or edit `conflictguard/data/conflicts.json` directly (format: [docs/conflict-database.md](docs/conflict-database.md)) and open a pull request. Run `python -m pytest tests/test_detection.py` first; it validates the database.

### Share colour calibration

In the app: Community > **Create share file**, then open a **Share colour calibration** issue with the contents, or add the samples to `conflictguard/data/community_calibrations.json` ([format](docs/community-calibration.md)).

### Code

```bat
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
.venv\Scripts\python -m conflictguard           :: run the app (Windows)
python tests\preview_server.py                  :: UI with a sample PC (any OS)
```

- Keep the interface free of inline scripts and handlers (the CSP blocks them). Use `data-act` attributes; see `web/app.js`.
- Escape every value shown in the UI with `esc()`.
- Add or update tests for behaviour changes. Pull requests must pass CI on Windows and Linux.
- Write user-facing text in plain, friendly language.

### Test on real hardware

The checklist in [docs/testing-on-windows.md](docs/testing-on-windows.md) lists what needs checking on real PCs. Reports from different hardware are very valuable.

## License

By contributing, you agree that your contributions are licensed under GPL-3.0-or-later.
