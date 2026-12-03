# Conflict Guard

**Find the apps fighting over your PC's hardware, understand your crash history, and make all your RGB lighting actually match.** Free, open source, and everything runs on your own PC.

Conflict Guard started when its author spent months swapping GPUs, motherboards and power supplies to fix random crashes, only to find the cause was the software for a CPU cooler's screen. A program like this would have found it in minutes.

## What it does

| Section | What you get |
|---|---|
| **Dashboard** | A health score you can audit line by line, plus your CPU, graphics cards (dedicated vs built-in), motherboard and BIOS, memory, storage, USB devices and driver versions. |
| **Conflict Scanner** | Programs that vendors or developers have *documented* as interfering with each other, whether they're running right now, and a link to the source for every one. Closes a program only after you confirm, and can reopen it with Undo. |
| **Crash Detective** | Sorts Windows' records into blue screens, unexplained shutdowns, graphics driver resets and power-button shutdowns (which aren't crashes). Then it checks whether crashes changed after you installed or removed hardware software, using equal before/after windows and a confidence level. |
| **RGB Studio** | One colour for every part through [OpenRGB](https://openrgb.org), corrected per device so different brands match. Includes calibration, saved profiles, and a guided "eye test" for matching. |
| **Community** | Share colour calibrations (model names and percentages only) and help grow the conflict database. Nothing is sent unless you choose to. |

## What it won't do

- Make up a result. If a check fails, it tells you, and the health score is withheld rather than guessed.
- List a conflict without a source anyone can check.
- Call a correlation proof. Crash Detective says "suggests", not "caused".
- Stop Windows services, uninstall software, or change settings. For those it explains the steps.
- Need administrator rights, an account, or an internet connection.
- Collect or send any data (see [PRIVACY.md](PRIVACY.md)).

## Install

**Easiest:** download `ConflictGuardSetup-x.y.z.exe` from the Releases page and run it. It installs for your user account only.

Unsigned builds may show a Windows SmartScreen warning ("Windows protected your PC") until the project has a code-signing certificate. You can check that a download is genuine:

1. Compare its SHA-256 checksum with `SHA256SUMS.txt` in the release: `Get-FileHash .\ConflictGuardSetup-1.1.0.exe`
2. Check that GitHub built it from this repository: `gh attestation verify .\ConflictGuardSetup-1.1.0.exe --repo Maurice314/ConflictGuard`

Requirements: Windows 10 or 11 (64-bit) and Microsoft Edge, which ships with Windows and draws the app's window. RGB Studio also needs OpenRGB with its SDK server started (OpenRGB > SDK Server > Start Server).

## Build it yourself

You need [Python 3.14](https://www.python.org/downloads/windows/). Optionally install [Inno Setup 6](https://jrsoftware.org/isinfo.php) to build the installer too.

```bat
scripts\build.bat          :: tests, then builds dist\Conflict Guard\Conflict Guard.exe (+ installer)
scripts\install_local.bat  :: optional: installs your build with Start menu and desktop shortcuts
```

All tools are pinned in `requirements-build.txt`; the exact versions used are written to `requirements-lock.txt`. See [docs/signing-and-reproducible-builds.md](docs/signing-and-reproducible-builds.md).

Run from source while developing: `scripts\run_from_source.bat`, or `python -m conflictguard`.
Run the tests (any OS): `python -m pip install -r requirements-dev.txt` and then `python -m pytest`.
Work on the interface without Windows: `python tests/preview_server.py` serves the UI with a sample test PC.

## How it works

- `conflictguard/probes.py` reads the PC with one read-only PowerShell pass (hardware, drivers, services, installed programs, event logs). Every section reports whether it worked.
- `conflictguard/data/conflicts.json` is the sourced conflict database ([format](docs/conflict-database.md)).
- `conflictguard/crash.py` is the Crash Detective ([method](docs/crash-detective.md)).
- `conflictguard/actions.py` is the only code that changes anything (closing a program), with an allowlist, deny list, confirmation and undo.
- `conflictguard/server.py` is a local API on 127.0.0.1 protected by a per-launch token, shown in an Edge app window. See [SECURITY.md](SECURITY.md).

## Status and limits

Version 1.1 is new. The logic is covered by automated tests, but parts that depend on real Windows hardware still need wider testing; see [docs/testing-on-windows.md](docs/testing-on-windows.md). Detection is limited to the programs in the database, and some vendors' process names change between versions. Reports are very welcome.

## Code signing policy

Conflict Guard has applied for free code signing from the SignPath Foundation. **Current releases are not signed yet**; until they are, check downloads with the checksums and attestations described under [Install](#install).

Once approved: Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).

- Committers and reviewers: [Maurice314](https://github.com/Maurice314)
- Approvers: [Maurice314](https://github.com/Maurice314)
- Only files built by this repository's [release workflow](.github/workflows/release.yml) from a tagged commit are signed, and every release is approved by hand.
- Privacy: this program will not transfer any information to other networked systems unless specifically requested by the user or the person installing or operating it. See [PRIVACY.md](PRIVACY.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). The most valuable contributions are sourced conflict reports and colour calibrations for parts not yet in the database.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Conflict Guard isn't affiliated with Corsair, ASUS, NZXT, Lian Li, SignalRGB, OpenRGB or any other vendor mentioned; names are used only to identify their software.
