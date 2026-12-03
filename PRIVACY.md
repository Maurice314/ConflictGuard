# Privacy policy

_Last updated: 3 December 2026 · applies to Conflict Guard 1.1 and later_

Conflict Guard is built to work entirely on your PC. There is no account, no analytics, no telemetry, no ads and no tracking.

## What it reads

To do its job, Conflict Guard reads, on your PC only:

- Running programs (name, file location, and whether they belong to your user account)
- Installed programs and their install dates, Windows services, startup entries and kernel drivers
- Hardware details: processor, graphics cards, motherboard and BIOS version, memory, storage, connected USB devices and driver versions
- Windows event logs for crashes, shutdowns, graphics driver resets, hardware errors, and software installs and removals
- If you use RGB Studio, the device list that OpenRGB reports

## What it stores

In `%LOCALAPPDATA%\ConflictGuard` on your PC:

| File | Contents |
|---|---|
| `report.txt` | The latest scan, as plain text |
| `calibration.json`, `profiles.json` | Your colour corrections and saved colours |
| `actions.json` | Programs you asked Conflict Guard to close, so Undo can reopen them |
| `settings.json` | Your choices, such as whether community updates are on |
| `error_log.txt` | Technical details if something goes wrong |
| `window\` | The app window's browser profile (Microsoft Edge in app mode) |

Nothing in this folder is uploaded. To remove everything, uninstall Conflict Guard and delete the folder.

## When it uses the internet

Only in these cases, and only because you chose to:

1. **Community updates.** Off by default. If you turn them on and press Update, Conflict Guard downloads the community colour database from the project's GitHub. The request contains no information about you or your PC beyond what every web request includes (your IP address, seen by GitHub).
2. **Links you click.** Source links open in a browser window like any other link.

## When it shares information

Never automatically. "Create share file" in Community writes a file containing only part model names (for example "ene dram") and colour percentages. You decide whether to post it, and where.

## The app window

The interface is a local page shown by Microsoft Edge in app mode. It's served from `127.0.0.1` on your PC, protected by a random key created each time the app starts. Edge's own privacy settings and Microsoft's policies apply to Edge itself.

## Children

Conflict Guard collects no personal information from anyone, including children.

## Changes

Changes to this policy are recorded in this file's history on GitHub.

## Contact

Open an issue on the project's GitHub page. For security problems, see [SECURITY.md](SECURITY.md).
