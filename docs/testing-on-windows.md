# Testing on real Windows hardware

The automated tests cover the logic with sample data on any operating system. These parts can only be checked on real Windows PCs. Please report results in an issue, including your Windows build and hardware.

## Must check before a public release

- [ ] `scripts\build.bat` completes: tests pass, the exe builds, and the installer builds when Inno Setup is installed
- [ ] The installer installs without administrator rights, creates shortcuts, and uninstalls cleanly from Settings > Apps
- [ ] The app window opens (Edge app mode), and the app exits within ~15 seconds of closing the window
- [ ] The PowerShell probe completes, and each Dashboard section shows real data (or an honest "couldn't read")
- [ ] Graphics cards are labelled correctly (built-in vs dedicated) on AMD, Intel and NVIDIA systems
- [ ] Known running conflicts are detected (for example OpenRGB + Armoury Crate)
- [ ] Closing a program works only after confirmation; Undo reopens it. Try a Microsoft Store app, which may not reopen from its path
- [ ] Programs run by another account or as services are never offered for closing
- [ ] Crash Detective: event 41 records from holding the power button are labelled correctly
- [ ] Blue screen stop codes appear, if the PC has any
- [ ] The installer-log install/removal history appears (some installers don't log)
- [ ] RGB Studio connects to OpenRGB (SDK server on), colours apply, and "0 LEDs" warnings are accurate
- [ ] Each Store-installed vendor app (for example Armoury Crate) is detected

## Known unknowns

- Exact process names for MSI Center, Gigabyte RGB Fusion, ASRock Polychrome, Cooler Master MasterPlus+, Alienware Command Center and JackNet RGB aren't confirmed, so they're detected only when installed and never closed.
- `Get-PhysicalDisk` and `Get-PnpDevice` may need permissions on some locked-down PCs; failures are reported as "couldn't read".
- Some antivirus products may flag PyInstaller-built programs (a known false positive); signing reduces this.
