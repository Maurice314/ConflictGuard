# Third-party notices

Conflict Guard's Windows build includes or uses the following software. Licenses were checked on 3 December 2026.

| Component | Version | License | Notes |
|---|---|---|---|
| [Python](https://www.python.org/) | 3.14 | PSF License | Runtime bundled into the app |
| [psutil](https://github.com/giampaolo/psutil) | 7.2.2 | BSD-3-Clause | Lists running programs |
| [openrgb-python](https://github.com/jath03/openrgb-python) | 0.3.6 | GPL-3.0-only | Talks to OpenRGB's SDK server. Because it's GPL-3.0 and bundled into the app, Conflict Guard as a whole is distributed under the GPL-3.0. |
| [PyInstaller](https://pyinstaller.org/) | 6.22.3 | GPL-2.0-or-later with the Bootloader Exception | Build tool. The exception allows the resulting app to use any license. |
| [Inno Setup](https://jrsoftware.org/isinfo.php) | 6 | Inno Setup License | Builds the installer; not part of the app |

**Not bundled, used at run time if present:**

- **Microsoft Edge** draws the app window in app mode. It's part of Windows.
- **[OpenRGB](https://openrgb.org)** (GPL-2.0) is a separate program that Conflict Guard talks to over its network SDK. Conflict Guard doesn't include or link OpenRGB's code.
- **Windows PowerShell** is used for read-only system queries.

Product and company names (Corsair, iCUE, ASUS, Armoury Crate, Aura, NZXT, CAM, Lian Li, L-Connect, SignalRGB, Razer, Logitech, SteelSeries, MSI, Gigabyte, ASRock, Cooler Master, Dell, Alienware, HWiNFO, VMware, VirtualBox, AMD, Radeon, NVIDIA, Intel) are trademarks of their owners. They're used only to identify software and hardware, and their use doesn't imply endorsement.
