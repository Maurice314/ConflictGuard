# How Crash Detective works

## 1. Reading the records

From the Windows System log (last 180 days, read-only):

| Record | Meaning in Conflict Guard |
|---|---|
| Kernel-Power 41 with `BugcheckCode` not 0 | Blue screen, with its stop code |
| Kernel-Power 41 with `PowerButtonTimestamp` not 0 or `LongPowerButtonPressDetected` true | **Power button held.** Shown, never counted as a crash |
| Kernel-Power 41 with both 0, or EventLog 6008 | Unexpected shutdown, cause not recorded |
| WER 1001 (BugCheck) | Blue screen, with its stop code |
| Display 4101 | Graphics driver stopped responding and recovered |
| WHEA-Logger, "fatal" | Fatal hardware error |
| WHEA-Logger, "corrected" | Corrected hardware error (informational) |

The interpretation of event 41 follows Microsoft's article "Advanced troubleshooting for Event ID 41". Stop codes link to Microsoft's Bug Check Code Reference.

Records less than 10 minutes apart are merged into one incident, because Windows usually writes several records per crash.

## 2. Finding changes

Installs and removals of hardware software come from the Windows Installer log (MsiInstaller events 11707, 11724, 1033, 1034) and from install dates in the installed-programs list. Graphics, chipset, BIOS and firmware updates are also collected, as possible alternative explanations.

Some installers don't write to these logs, and uninstalled programs only appear if their installer did. In that case Conflict Guard can't see the change.

## 3. Comparing before and after

For each change:

1. **Wait.** Nothing is concluded until at least 14 days have passed since the change.
2. **Equal windows.** Count crashes (blue screens, unexplained shutdowns and fatal hardware errors) in a window before the change and an equally long window after it. The window is as long as possible, up to 60 days, limited by how long ago the change was and how far back Windows' records go.
3. **Enough data.** Fewer than 3 crashes in total: "not enough crashes to compare".
4. **Test.** If the change made no difference, each crash is equally likely to fall in either window, like a fair coin. The exact binomial probability of a split at least this lopsided gives `p`.
5. **Confidence.**
   - strong: p < 0.01 and at least 6 crashes
   - moderate: p < 0.05
   - weak: p < 0.2
   - none: otherwise, or if crashes moved the wrong way
6. **Other changes.** Any other relevant install or removal within 7 days is listed, and a strong result is lowered to moderate, since that change could explain the difference.

## 4. Wording

Results are described as a correlation that *suggests* a cause, never as proof. For example: removing a program and seeing crashes stop is strong evidence, but a driver update the same week, or simply not playing a game that triggered crashes, could also explain it.

## Limits

- Windows keeps a limited amount of log history; on some PCs it covers only weeks.
- Event 41 can't always record a cause, for example after a sudden power loss.
- Crash frequency also depends on how the PC is used, which Conflict Guard can't see.
