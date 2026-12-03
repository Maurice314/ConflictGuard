"""Read-only system probes.

Everything Conflict Guard knows about the PC comes from here. One PowerShell
process gathers all the Windows facts in a single pass (much faster than one
process per question), and each section reports whether it worked, so the rest
of the app can tell "nothing found" apart from "couldn't check".

Nothing here changes the system, and nothing leaves the computer.
"""
import base64
import json
import re
import subprocess
import sys
from datetime import datetime

import psutil

PROBE_TIMEOUT = 120          # seconds; the driver and event queries can be slow

PS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$Days = __DAYS__
$out = [ordered]@{}
function Section([string]$name, [scriptblock]$block) {
  try { $r = & $block; $out[$name] = [ordered]@{ ok = $true; data = @($r) } }
  catch { $out[$name] = [ordered]@{ ok = $false; error = "$($_.Exception.Message)" } }
}
function D($v) { if ($v) { try { return ([datetime]$v).ToString('yyyy-MM-dd') } catch { return "$v" } } return $null }

Section 'os' { $o = Get-CimInstance Win32_OperatingSystem
  [ordered]@{ caption = $o.Caption; version = $o.Version; build = $o.BuildNumber } }

Section 'cpu' { Get-CimInstance Win32_Processor | ForEach-Object {
  [ordered]@{ name = "$($_.Name)".Trim(); cores = $_.NumberOfCores; threads = $_.NumberOfLogicalProcessors; manufacturer = $_.Manufacturer } } }

Section 'gpus' { Get-CimInstance Win32_VideoController | ForEach-Object {
  [ordered]@{ name = $_.Name; driver_version = $_.DriverVersion; driver_date = (D $_.DriverDate); vendor = $_.AdapterCompatibility; pnp_id = $_.PNPDeviceID } } }

Section 'board' { $b = Get-CimInstance Win32_BaseBoard; $bios = Get-CimInstance Win32_BIOS
  [ordered]@{ manufacturer = $b.Manufacturer; product = $b.Product; version = $b.Version; bios_version = $bios.SMBIOSBIOSVersion; bios_date = (D $bios.ReleaseDate) } }

Section 'memory' { Get-CimInstance Win32_PhysicalMemory | ForEach-Object {
  [ordered]@{ slot = $_.DeviceLocator; manufacturer = $_.Manufacturer; part = "$($_.PartNumber)".Trim(); capacity_gb = [math]::Round($_.Capacity / 1GB, 1); speed = $_.ConfiguredClockSpeed } } }

Section 'storage' {
  try { Get-PhysicalDisk | ForEach-Object {
    [ordered]@{ name = $_.FriendlyName; media = "$($_.MediaType)"; bus = "$($_.BusType)"; size_gb = [math]::Round($_.Size / 1GB); health = "$($_.HealthStatus)" } } }
  catch { Get-CimInstance Win32_DiskDrive | ForEach-Object {
    [ordered]@{ name = $_.Model; media = "$($_.MediaType)"; bus = "$($_.InterfaceType)"; size_gb = [math]::Round($_.Size / 1GB); health = "$($_.Status)" } } } }

Section 'usb' { Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like 'USB\VID_*' -or $_.InstanceId -like 'HID\VID_*' } |
  Select-Object -First 300 | ForEach-Object { [ordered]@{ name = $_.FriendlyName; class = $_.Class; id = $_.InstanceId; status = "$($_.Status)" } } }

Section 'drivers' { Get-CimInstance Win32_PnPSignedDriver | Where-Object { $_.DeviceName -and @('DISPLAY','NET','MEDIA','SYSTEM','HIDCLASS','USB') -contains $_.DeviceClass } |
  ForEach-Object { [ordered]@{ device = $_.DeviceName; class = $_.DeviceClass; version = $_.DriverVersion; date = (D $_.DriverDate); provider = $_.DriverProviderName } } }

Section 'kernel_drivers' { Get-CimInstance Win32_SystemDriver -Filter "State='Running'" | ForEach-Object {
  [ordered]@{ name = $_.Name; display = $_.DisplayName; path = $_.PathName } } }

Section 'services' { Get-CimInstance Win32_Service | ForEach-Object {
  [ordered]@{ name = $_.Name; display = $_.DisplayName; state = $_.State; start = $_.StartMode; path = $_.PathName } } }

Section 'software' {
  $paths = 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
           'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*',
           'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*'
  Get-ItemProperty $paths -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName } | ForEach-Object {
    [ordered]@{ name = $_.DisplayName; version = $_.DisplayVersion; publisher = $_.Publisher; installed = $_.InstallDate } } }

Section 'appx' { Get-AppxPackage | ForEach-Object { [ordered]@{ name = $_.Name; version = "$($_.Version)" } } }

Section 'startup' { Get-CimInstance Win32_StartupCommand | ForEach-Object { [ordered]@{ name = $_.Name; command = $_.Command } } }

function EventRows($events) {
  foreach ($e in $events) {
    $d = [ordered]@{}; $i = 0
    try { foreach ($n in ([xml]$e.ToXml()).Event.EventData.Data) {
      if ($n.Name) { $d[$n.Name] = "$($n.'#text')" } else { $d["p$i"] = "$($n.'#text')" }; $i++ } } catch {}
    $msg = ''; try { $msg = "$($e.Message)" } catch {}
    if ($msg.Length -gt 300) { $msg = $msg.Substring(0, 300) }
    [ordered]@{ t = $e.TimeCreated.ToString('s'); id = $e.Id; provider = $e.ProviderName; data = $d; msg = $msg }
  }
}

Section 'events' {
  $since = (Get-Date).AddDays(-$Days)
  $a = Get-WinEvent -FilterHashtable @{ LogName = 'System'; Id = 41, 6008, 1001, 4101; StartTime = $since } -MaxEvents 800 -ErrorAction SilentlyContinue
  $b = Get-WinEvent -FilterHashtable @{ LogName = 'System'; ProviderName = 'Microsoft-Windows-WHEA-Logger'; StartTime = $since } -MaxEvents 200 -ErrorAction SilentlyContinue
  EventRows (@($a) + @($b) | Where-Object { $_ }) }

Section 'event_log_start' { (Get-WinEvent -LogName System -MaxEvents 1 -Oldest).TimeCreated.ToString('s') }

Section 'installs' {
  $since = (Get-Date).AddDays(-400)
  $e = Get-WinEvent -FilterHashtable @{ LogName = 'Application'; ProviderName = 'MsiInstaller'; Id = 11707, 11724, 1033, 1034; StartTime = $since } -MaxEvents 1500 -ErrorAction SilentlyContinue
  EventRows (@($e) | Where-Object { $_ }) }

$out | ConvertTo-Json -Depth 7 -Compress
"""

LIST_SECTIONS = {"cpu", "gpus", "memory", "storage", "usb", "drivers", "kernel_drivers",
                 "services", "software", "appx", "startup", "events", "installs"}
OBJECT_SECTIONS = {"os", "board"}
VALUE_SECTIONS = {"event_log_start"}
ALL_SECTIONS = LIST_SECTIONS | OBJECT_SECTIONS | VALUE_SECTIONS


def _failed(reason):
    return {name: {"ok": False, "error": reason} for name in ALL_SECTIONS}


def normalise(raw):
    """Make every section the right shape, whatever PowerShell did to it.

    PowerShell unwraps one-item arrays and sometimes wraps single objects, so
    each section is coerced to a list, an object or a single value here. A
    section missing from the output counts as failed, never as empty.
    """
    result = {}
    for name in ALL_SECTIONS:
        sec = raw.get(name) if isinstance(raw, dict) else None
        if not isinstance(sec, dict) or not sec.get("ok"):
            err = sec.get("error") if isinstance(sec, dict) else "No result returned"
            result[name] = {"ok": False, "error": str(err or "Unknown error")[:300]}
            continue
        data = sec.get("data")
        items = data if isinstance(data, list) else ([] if data is None else [data])
        items = [i for i in items if i is not None]
        if name in LIST_SECTIONS:
            value = [i for i in items if isinstance(i, dict)]
        elif name in OBJECT_SECTIONS:
            value = items[0] if items and isinstance(items[0], dict) else {}
        else:
            value = items[0] if items else None
        result[name] = {"ok": True, "data": value}
    return result


def run_probe(days=180):
    """Gather Windows facts. Returns {section: {"ok", "data" | "error"}}."""
    if sys.platform != "win32":
        return _failed("Conflict Guard's system checks only run on Windows.")
    script = PS_SCRIPT.replace("__DAYS__", str(int(days)))
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-EncodedCommand", encoded],
            capture_output=True, timeout=PROBE_TIMEOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except FileNotFoundError:
        return _failed("PowerShell wasn't found.")
    except subprocess.TimeoutExpired:
        return _failed(f"The system check took longer than {PROBE_TIMEOUT} seconds.")
    text = proc.stdout.decode("utf-8", errors="replace").strip()
    start = text.find("{")
    if start < 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()[:300]
        return _failed(err or "The system check returned nothing.")
    try:
        return normalise(json.loads(text[start:]))
    except ValueError:
        return _failed("The system check returned data that couldn't be read.")


def running_processes():
    """Running processes with the details needed to identify and safely act on them."""
    me = None
    try:
        me = psutil.Process().username()
    except Exception:
        pass
    procs = []
    for p in psutil.process_iter(["pid", "name", "exe", "username"]):
        info = p.info
        if not info.get("name"):
            continue
        procs.append({"pid": info["pid"], "name": info["name"], "exe": info.get("exe"),
                      "user": info.get("username"), "mine": bool(me) and info.get("username") == me})
    return procs


# ---------------------------------------------------------------------------
# Interpreting the raw facts
# ---------------------------------------------------------------------------
DISCRETE_GPU = re.compile(
    r"\b(geforce|rtx|gtx|quadro|tesla|titan|radeon\s+rx|radeon\s+pro|rx\s?\d{3,4}|"
    r"firepro|arc\s?(\(tm\)\s?)?[ab]\d{3})\b", re.I)
INTEGRATED_GPU = re.compile(
    r"(radeon\s*\(tm\)\s*graphics|^amd radeon graphics$|radeon\s+graphics|radeon\s+vega\s*\d*\s*graphics|"
    r"vega\s*\d+\s*graphics|uhd\s+graphics|iris|intel\(r\)\s+hd\s+graphics|^intel\(r\)\s+graphics|"
    r"arc\s*\(tm\)\s*graphics$|microsoft basic display)", re.I)


def gpu_vendor(name, vendor_field=""):
    text = f"{name} {vendor_field}".lower()
    if "nvidia" in text or "geforce" in text or "quadro" in text:
        return "nvidia"
    if "amd" in text or "radeon" in text or "advanced micro devices" in text or "ati " in text:
        return "amd"
    if "intel" in text:
        return "intel"
    if "microsoft" in text:
        return "microsoft"
    return "unknown"


def classify_gpu(name, vendor_field=""):
    """'discrete', 'integrated' or 'unknown' from the adapter's name.

    The name is the most reliable signal Windows gives without admin rights:
    integrated AMD graphics report as "AMD Radeon(TM) Graphics" with no model
    number, while dedicated cards include a model ("Radeon RX 9070 XT").
    """
    n = (name or "").strip()
    if not n:
        return "unknown"
    if INTEGRATED_GPU.search(n) and not DISCRETE_GPU.search(n):
        return "integrated"
    if DISCRETE_GPU.search(n):
        return "discrete"
    return "unknown"


def parse_install_date(raw):
    s = str(raw or "").strip()
    if len(s) == 8 and s.isdigit():
        try:
            return datetime.strptime(s, "%Y%m%d")
        except ValueError:
            return None
    return None


def parse_time(s):
    try:
        return datetime.fromisoformat(str(s)[:19])
    except (TypeError, ValueError):
        return None


INTERESTING_DRIVER_WORDS = ("chipset", "radeon", "nvidia", "geforce", "intel", "amd", "realtek",
                            "smbus", "usb", "ethernet", "wi-fi", "wireless", "audio")


def build_inventory(probe):
    """A tidy hardware/software inventory for the Dashboard."""
    def sec(name):
        s = probe.get(name, {})
        return s.get("data") if s.get("ok") else None

    gpus = []
    for g in sec("gpus") or []:
        gpus.append({
            "name": g.get("name") or "Unknown adapter",
            "vendor": gpu_vendor(g.get("name"), g.get("vendor") or ""),
            "type": classify_gpu(g.get("name"), g.get("vendor") or ""),
            "driver_version": g.get("driver_version"),
            "driver_date": g.get("driver_date"),
        })
    board = sec("board") or {}
    usb, seen = [], set()
    for d in sec("usb") or []:
        name = (d.get("name") or "").strip()
        m = re.search(r"VID_([0-9A-F]{4})&PID_([0-9A-F]{4})", d.get("id") or "", re.I)
        key = (name.lower(), m.group(0).upper() if m else "")
        if not name or key in seen:
            continue
        seen.add(key)
        usb.append({"name": name, "class": d.get("class"),
                    "vid": m.group(1).upper() if m else None, "pid": m.group(2).upper() if m else None})
    drivers = [d for d in (sec("drivers") or [])
               if d.get("class") != "SYSTEM" or any(w in (d.get("device") or "").lower()
                                                    for w in ("chipset", "smbus", "psp", "gpio"))]
    return {
        "os": sec("os"),
        "cpu": sec("cpu") or [],
        "gpus": gpus,
        "board": board,
        "memory": sec("memory") or [],
        "storage": sec("storage") or [],
        "usb_devices": sorted(usb, key=lambda x: x["name"].lower())[:150],
        "drivers": sorted(drivers, key=lambda x: (x.get("class") or "", x.get("device") or ""))[:150],
        "status": {name: probe.get(name, {}).get("ok", False) for name in
                   ("os", "cpu", "gpus", "board", "memory", "storage", "usb", "drivers")},
    }
