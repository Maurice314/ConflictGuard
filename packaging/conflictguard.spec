# PyInstaller build recipe for Conflict Guard.exe
# Run from the project root:  python -m PyInstaller --clean --noconfirm packaging\conflictguard.spec
# scripts\build.bat does this for you with pinned tools.
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

a = Analysis(
    [os.path.join(ROOT, "packaging", "launcher.py")],
    pathex=[ROOT],
    datas=[
        (os.path.join(ROOT, "conflictguard", "web"), os.path.join("conflictguard", "web")),
        (os.path.join(ROOT, "conflictguard", "data"), os.path.join("conflictguard", "data")),
        (os.path.join(ROOT, "LICENSE"), "."),
        (os.path.join(ROOT, "THIRD_PARTY_NOTICES.md"), "."),
    ],
    hiddenimports=["openrgb", "openrgb.utils", "openrgb.network", "openrgb.orgb"],
    excludes=["tkinter", "unittest", "pydoc", "test"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Conflict Guard",
    icon=os.path.join(ROOT, "packaging", "conflict_guard.ico"),
    version=os.path.join(ROOT, "packaging", "version_info.txt"),
    console=False,
    upx=False,                    # UPX-packed files trigger more antivirus false positives
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Conflict Guard")
