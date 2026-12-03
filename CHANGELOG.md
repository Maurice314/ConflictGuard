# Changelog

## 1.1.0 (unreleased)

### Security
- The local API now requires a random per-launch token, checks the Host and Origin headers, accepts only JSON POST requests, and limits request size.
- Closing programs is restricted to an allowlist of known products with exact process names, a deny list for Windows and security software, and the signed-in user's own processes. It needs a confirmed, single-use plan, warns about cooling software, and can be undone.
- A strict Content-Security-Policy is applied; the UI has no inline scripts.

### Accuracy
- Graphics cards are classified as dedicated or built-in. The iCUE/Radeon note now needs a dedicated AMD card and is marked as an unconfirmed single-user report that never affects the score.
- Crash Detective separates power-button shutdowns (event 41 PowerButtonTimestamp) from crashes, reads blue-screen stop codes, compares equal before/after windows, waits 14 days before judging a change, uses an exact binomial test, flags other changes made at the same time, and reports a confidence level.
- Crash Detective's history start now covers records dated earlier than the first record in the log (seen after a clock change on a real PC).
- The health score only counts running, documented conflicts and recent incidents, lists every deduction, and is withheld when checks fail.
- The conflict database was rebuilt from vendor and developer sources (Corsair, SignalRGB, OpenRGB, NZXT, HWiNFO), with links, symptoms, severity and solutions for 31 conflicts. Unsourced rules from 1.0 were removed.
- Full hardware inventory: CPU, GPUs and drivers, motherboard and BIOS, memory, storage, USB devices, driver versions, services and kernel drivers, gathered in one PowerShell pass.

### RGB Studio
- Calibration is stored per device and migrated from 1.0. Adds saved colour profiles, brightness matching and undo in the eye test, clearer OpenRGB error messages and timeouts, and an opt-in community database with median merging.

### Project
- Five-section interface: Dashboard, Conflict Scanner, Crash Detective, RGB Studio, Community.
- 82 automated tests, pinned dependencies, PyInstaller spec, Inno Setup installer, build scripts, GitHub Actions CI and release workflow with checksums and provenance attestations.
- README, privacy policy, security policy, contribution guide, third-party notices, GPL-3.0 license.

## 1.0.0
- First packaged version.
