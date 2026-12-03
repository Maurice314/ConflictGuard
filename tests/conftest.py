"""Shared test fixtures: a realistic sample PC.

This is test data only. The app never uses it; it always reads the real PC.
"""
import os
import sys
import tempfile
import types
from datetime import datetime

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

NOW = datetime(2026, 12, 3, 12, 0)


@pytest.fixture(autouse=True)
def data_dir(monkeypatch):
    d = tempfile.mkdtemp(prefix="cg-test-")
    monkeypatch.setenv("CONFLICTGUARD_DATA_DIR", d)
    monkeypatch.setenv("USERPROFILE", d)
    monkeypatch.setenv("HOME", d)
    return d


def ok(data):
    return {"ok": True, "data": data}


def k41(t, bugcheck="0", power="0"):
    return {"t": t, "id": 41, "provider": "Microsoft-Windows-Kernel-Power",
            "data": {"BugcheckCode": bugcheck, "PowerButtonTimestamp": power}, "msg": "The system has rebooted without cleanly shutting down first."}


def k6008(t):
    return {"t": t, "id": 6008, "provider": "EventLog", "data": {}, "msg": "The previous system shutdown was unexpected."}


def msi(t, name, action):
    verb = "Installation" if action == "installed" else "Removal"
    return {"t": t, "id": 11707 if action == "installed" else 11724, "provider": "MsiInstaller", "data": {},
            "msg": f"Product: {name} -- {verb} completed successfully."}


CRASHES = ["2026-08-10T17:14:00", "2026-08-13T21:39:00", "2026-08-13T22:53:00", "2026-08-14T05:06:00",
           "2026-09-10T09:53:00", "2026-09-12T15:52:00", "2026-09-13T16:40:00", "2026-09-13T17:27:00",
           "2026-10-10T18:31:00", "2026-10-11T20:34:00", "2026-10-19T12:22:00", "2026-10-20T08:44:00"]


def sample_probe(events_ok=True, software_ok=True):
    events = []
    for t in CRASHES:
        events.append(k41(t))
        events.append(k6008(t[:-2] + "30"))                 # same incident, 30 s later
    events += [k41("2026-11-26T00:27:00", power="133777"), k41("2026-11-26T23:58:00", power="133778")]
    events.append({"t": "2026-09-20T10:00:00", "id": 1001, "provider": "Microsoft-Windows-WER-SystemErrorReporting",
                   "data": {"p0": "0x00000116 (0xffff, 0x1, 0x2, 0x3)"}, "msg": "The computer has rebooted from a bugcheck."})
    events.append({"t": "2026-11-30T21:00:00", "id": 4101, "provider": "Display", "data": {},
                   "msg": "Display driver amdkmdag stopped responding and has successfully recovered."})
    return {
        "os": ok({"caption": "Microsoft Windows 11 Pro", "version": "10.0.26200", "build": "26200"}),
        "cpu": ok([{"name": "AMD Ryzen 7 9800X3D 8-Core Processor", "cores": 8, "threads": 16, "manufacturer": "AuthenticAMD"}]),
        "gpus": ok([{"name": "AMD Radeon(TM) Graphics", "driver_version": "32.0.21025.1024", "vendor": "Advanced Micro Devices, Inc."},
                    {"name": "AMD Radeon RX 9070 XT", "driver_version": "32.0.21025.1024", "vendor": "Advanced Micro Devices, Inc."}]),
        "board": ok({"manufacturer": "ASUSTeK COMPUTER INC.", "product": "ROG STRIX X870-A GAMING WIFI", "bios_version": "1503", "bios_date": "2026-06-01"}),
        "memory": ok([{"slot": "DIMM_A2", "manufacturer": "Kingston", "part": "KF560C30-16", "capacity_gb": 16, "speed": 6000},
                      {"slot": "DIMM_B2", "manufacturer": "Kingston", "part": "KF560C30-16", "capacity_gb": 16, "speed": 6000}]),
        "storage": ok([{"name": "Samsung SSD 990 PRO 2TB", "media": "SSD", "bus": "NVMe", "size_gb": 1863, "health": "Healthy"}]),
        "usb": ok([{"name": "Lian Li Uni Hub", "class": "HIDClass", "id": "HID\\VID_0CF2&PID_A102\\7&1", "status": "OK"},
                   {"name": "Lian Li Uni Hub", "class": "HIDClass", "id": "HID\\VID_0CF2&PID_A102\\7&2", "status": "OK"}]),
        "drivers": ok([{"device": "AMD Radeon RX 9070 XT", "class": "DISPLAY", "version": "32.0.21025.1024", "date": "2026-10-01", "provider": "Advanced Micro Devices, Inc."},
                       {"device": "AMD SMBus", "class": "SYSTEM", "version": "5.12.0.38", "date": "2025-01-01", "provider": "Advanced Micro Devices, Inc"},
                       {"device": "PCI standard host CPU bridge", "class": "SYSTEM", "version": "10.0.1", "date": "2006-06-21", "provider": "Microsoft"}]),
        "kernel_drivers": ok([{"name": "PawnIO", "display": "PawnIO"}, {"name": "disk", "display": "Disk Driver"}]),
        "services": ok([{"name": "LightingService", "display": "LightingService", "state": "Running", "start": "Auto"},
                        {"name": "MSiSCSI", "display": "Microsoft iSCSI Initiator Service", "state": "Running", "start": "Manual"}]),
        "software": ok([{"name": "Armoury Crate Service", "installed": "20260814"}, {"name": "AURA Service", "installed": "20261014"},
                        {"name": "OpenRGB", "installed": "20261201"}, {"name": "L-Connect 3", "installed": "20260814"},
                        {"name": "NZXT CAM 4.76.5"}, {"name": "Razer Synapse"}]) if software_ok else {"ok": False, "error": "Access denied"},
        "appx": ok([]),
        "startup": ok([{"name": "NZXT.CAM", "command": "x"}, {"name": "OpenRGB", "command": "y"}]),
        "events": ok(events) if events_ok else {"ok": False, "error": "The event log service is unavailable."},
        "event_log_start": ok("2026-06-01T00:00:00"),
        "installs": ok([msi("2026-08-09T12:00:00", "Corsair iCUE5 Software", "installed"),
                        msi("2026-08-12T12:00:00", "AMD Software", "installed"),
                        msi("2026-10-21T10:00:00", "Corsair iCUE5 Software", "removed")]),
    }


def sample_processes():
    def p(pid, name, mine=True, exe=None):
        return {"pid": pid, "name": name, "exe": exe or f"C:\\Apps\\{name}", "user": "PC\\me" if mine else "NT AUTHORITY\\SYSTEM",
                "mine": mine, "cmdline": [exe or f"C:\\Apps\\{name}"], "cwd": None, "create_time": 1000.0 + pid}
    return [p(100, "ArmouryCrate.exe"), p(101, "OpenRGB.exe"), p(102, "L-Connect 3.exe"), p(103, "NZXT CAM.exe"),
            p(104, "RazerAppEngine.exe"), p(105, "LightingService.exe", mine=False), p(4, "System", mine=False),
            p(106, "svchost.exe", mine=False), p(107, "explorer.exe"), p(108, "MsMpEng.exe", mine=False)]


class FakeDevice:
    def __init__(self, name, modes, leds=10, zones=None):
        self.name = name
        self.modes = [types.SimpleNamespace(name=m) for m in modes]
        self.leds = [object()] * leds
        self.zones = zones or []
        self.sent = []

    def set_mode(self, i):
        self.sent.append(("mode", self.modes[i].name))

    def set_color(self, c):
        self.sent.append(("color", c))


def install_fake_openrgb(monkeypatch, devices):
    utils = types.ModuleType("openrgb.utils")
    utils.RGBColor = lambda r, g, b: (r, g, b)
    mod = types.ModuleType("openrgb")
    mod.OpenRGBClient = lambda *a, **k: types.SimpleNamespace(devices=devices)
    monkeypatch.setitem(sys.modules, "openrgb", mod)
    monkeypatch.setitem(sys.modules, "openrgb.utils", utils)


def sample_devices():
    return [FakeDevice("ASUS ROG STRIX X870-A GAMING WIFI", ["Direct", "Static"], 12,
                       [types.SimpleNamespace(name="Aura Addressable 1", leds=[])]),
            FakeDevice("Sapphire Radeon RX 9070 XT Pure", ["Static"], 8),
            FakeDevice("ENE DRAM", ["Direct"], 10), FakeDevice("ENE DRAM", ["Direct"], 10),
            FakeDevice("Lian Li Uni Hub - SL Infinity", ["Static"], 48),
            FakeDevice("Mystery Strip", ["Rainbow"], 30)]
