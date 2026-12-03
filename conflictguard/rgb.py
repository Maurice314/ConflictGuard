"""RGB Studio: colour-matched lighting through OpenRGB.

Calibration model: each device has three "gains" (percent of red, green and
blue). To show colour C, Conflict Guard sends C x gains to that device. Gains
come from (in order) your own calibration, the community database, or 100%.
"""
import json
import os
import re
import statistics
import threading
import urllib.request
from datetime import datetime

from . import __version__
from .paths import bundled, data_file
from .storage import read_json, write_json

HEX = re.compile(r"^#?[0-9a-fA-F]{6}$")
DEVICE_NAME_MAX = 160
COMMUNITY_URL = "https://raw.githubusercontent.com/Maurice314/ConflictGuard/main/conflictguard/data/community_calibrations.json"
COMMUNITY_MAX_BYTES = 1_000_000


# ---------------------------------------------------------------------------
# Validation and colour maths
# ---------------------------------------------------------------------------
def valid_hex(value):
    return isinstance(value, str) and bool(HEX.match(value.strip()))


def hex_to_rgb(value):
    if not valid_hex(value):
        raise ValueError("Use a 6-character colour code, like #FF9B4E.")
    h = value.strip().lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(int(c) for c in rgb)


def valid_gains(g):
    return isinstance(g, (list, tuple)) and len(g) == 3 and all(
        isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 100 for v in g)


def hex_to_gains(value):
    """'This code looks white on this device' -> gains."""
    return [round(c * 100 / 255, 2) for c in hex_to_rgb(value)]


def corrected(rgb, gains):
    return tuple(max(0, min(255, round(c * g / 100))) for c, g in zip(rgb, gains))


def make_unique(names):
    seen, out = {}, []
    for n in names:
        seen[n] = seen.get(n, 0) + 1
        out.append(n if seen[n] == 1 else f"{n} #{seen[n]}")
    return out


def normalise(name):
    return " ".join(re.sub(r"[_\-]+", " ", str(name).lower()).split())


def model_key(device_key):
    """'ENE DRAM #2' -> 'ene dram' (the model, without our numbering)."""
    return normalise(re.sub(r"\s#\d+$", "", device_key))


# ---------------------------------------------------------------------------
# Calibration storage (with migration from Conflict Guard 1.0)
# ---------------------------------------------------------------------------
CAL_FILE = "calibration.json"


def load_calibration():
    cal = read_json(CAL_FILE, None)
    if isinstance(cal, dict) and isinstance(cal.get("devices"), dict):
        return {k: v for k, v in cal["devices"].items() if isinstance(k, str) and valid_gains(v)}
    migrated = {}
    for path in (data_file("rgb_profiles.json"),
                 os.path.join(os.path.expanduser("~"), "Downloads", "rgb_profiles.json")):
        try:
            with open(path, encoding="utf-8") as fh:
                old = json.load(fh)
            migrated = {k: v for k, v in old.items() if isinstance(k, str) and valid_gains(v)}
            if migrated:
                break
        except (OSError, ValueError, AttributeError):
            continue
    save_calibration(migrated)
    return migrated


def save_calibration(devices):
    write_json(CAL_FILE, {"version": 1, "devices": devices})


# ---------------------------------------------------------------------------
# Named colour profiles
# ---------------------------------------------------------------------------
PROFILES_FILE = "profiles.json"


def load_profiles():
    data = read_json(PROFILES_FILE, {})
    items = [p for p in data.get("profiles", []) if isinstance(p, dict)
             and isinstance(p.get("name"), str) and valid_hex(p.get("color", ""))]
    return {"profiles": items, "active": data.get("active")}


def save_profile(name, color):
    name = (name or "").strip()
    if not (1 <= len(name) <= 40):
        raise ValueError("Give the profile a name between 1 and 40 characters.")
    if not valid_hex(color):
        raise ValueError("Invalid colour.")
    data = load_profiles()
    data["profiles"] = [p for p in data["profiles"] if p["name"].lower() != name.lower()]
    data["profiles"].append({"name": name, "color": "#" + color.strip().lstrip("#").lower(),
                             "created": datetime.now().isoformat(timespec="seconds")})
    data["profiles"] = data["profiles"][-30:]
    data["active"] = name
    write_json(PROFILES_FILE, data)
    return data


def delete_profile(name):
    data = load_profiles()
    data["profiles"] = [p for p in data["profiles"] if p["name"] != name]
    if data.get("active") == name:
        data["active"] = None
    write_json(PROFILES_FILE, data)
    return data


# ---------------------------------------------------------------------------
# Community calibration database
# ---------------------------------------------------------------------------
def validate_community(data):
    if not isinstance(data, dict) or data.get("schema_version") != 1 or not isinstance(data.get("devices"), dict):
        raise ValueError("Not a Conflict Guard community calibration file.")
    clean = {}
    for name, entry in data["devices"].items():
        if not isinstance(name, str) or len(name) > DEVICE_NAME_MAX or not isinstance(entry, dict):
            continue
        samples = [s for s in entry.get("samples", []) if valid_gains(s)]
        if not samples and valid_gains(entry.get("gains")):
            samples = [entry["gains"]]
        if samples:
            clean[normalise(name)] = {"gains": merge_samples(samples), "reports": int(entry.get("reports") or len(samples)),
                                      "samples": len(samples)}
    return clean


def merge_samples(samples):
    """Median per channel, so one odd report can't drag everyone off."""
    return [round(statistics.median(s[i] for s in samples), 2) for i in range(3)]


def load_community():
    merged = {}
    for path in (bundled("data", "community_calibrations.json"), data_file("community_cache.json")):
        try:
            with open(path, encoding="utf-8") as fh:
                merged.update(validate_community(json.load(fh)))
        except (OSError, ValueError):
            continue
    return merged


def fetch_community(url=None):
    """Download community data. Only called after the user opts in. Sends
    nothing but a normal web request; no PC information is included."""
    url = url or COMMUNITY_URL
    if not url or not url.startswith("https://"):
        raise ValueError("No community database address is configured in this build yet.")
    req = urllib.request.Request(url, headers={"User-Agent": f"ConflictGuard/{__version__}"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        raw = resp.read(COMMUNITY_MAX_BYTES + 1)
    if len(raw) > COMMUNITY_MAX_BYTES:
        raise ValueError("The community file is unexpectedly large; ignoring it.")
    data = json.loads(raw.decode("utf-8"))
    validate_community(data)
    write_json("community_cache.json", data)
    return len(data["devices"])


def community_lookup(device_key, community):
    key = model_key(device_key)
    if key in community:
        return community[key], "exact"
    words = set(key.split())
    best, best_score = None, 0.0
    for k, v in community.items():
        kw = set(k.split())
        s = len(words & kw) / max(len(words | kw), 1)
        if s > best_score:
            best, best_score = v, s
    if best and best_score >= 0.6:
        return best, "similar"
    return None, None


def share_payload(calibration, device_keys):
    """What 'Share' exports: hardware model names and gains only."""
    devices = {}
    for key in device_keys:
        gains = calibration.get(key)
        if gains and list(gains) != [100, 100, 100]:
            devices.setdefault(model_key(key), {"samples": []})["samples"].append(list(gains))
    return {"schema_version": 1, "app_version": __version__,
            "created": datetime.now().strftime("%Y-%m-%d"), "devices": devices}


# ---------------------------------------------------------------------------
# Guided eye test
# ---------------------------------------------------------------------------
EYE_ANSWERS = {
    "bluer": ("warmth", +1), "yellower": ("warmth", -1),
    "greener": ("tint", +1), "pinker": ("tint", -1),
    "brighter": ("level", +1), "dimmer": ("level", -1),
}


def new_eye_state(gains):
    return {"step": 12, "last": {}, "rounds": 0, "history": [], "gains": list(gains)}


def eye_step(state, answer):
    """Apply one answer ("this device looks bluer than the reference", etc.).

    Colour answers remove some of the excess colour and then restore the
    device's overall level, so matching colour doesn't change brightness.
    Brightness answers scale all channels. The step halves each time the
    answer flips direction on the same axis, homing in like a binary search.
    """
    if answer == "undo":
        if state["history"]:
            state["gains"] = state["history"].pop()
            state["rounds"] = max(0, state["rounds"] - 1)
        return state
    if answer not in EYE_ANSWERS:
        raise ValueError("Unknown answer.")
    axis, direction = EYE_ANSWERS[answer]
    prev = state["last"].get(axis)
    if prev is not None and prev != direction:
        state["step"] = max(2, state["step"] // 2)
    state["last"][axis] = direction
    s = state["step"]
    g = list(state["gains"])
    state["history"].append(list(g))
    state["history"] = state["history"][-30:]
    level = max(g) or 1
    if axis == "level":
        factor = 1 - s / 100 if answer == "brighter" else 1 + s / 100
        # "looks brighter than the reference" -> dim it, and vice versa
        new = [min(100.0, max(1.0, v * factor)) for v in g]
        state["at_limit"] = answer == "dimmer" and max(g) >= 100
    else:
        r, gg, b = g
        if answer == "bluer":
            b -= s
        elif answer == "yellower":
            r, gg = r - s, gg - s
        elif answer == "greener":
            gg -= s
        elif answer == "pinker":
            r, b = r - s, b - s
        vals = [max(1.0, v) for v in (r, gg, b)]
        top = max(vals)
        new = [min(100.0, v * level / top) for v in vals]
        state["at_limit"] = False
    state["gains"] = [round(v, 2) for v in new]
    state["rounds"] += 1
    return state


# ---------------------------------------------------------------------------
# OpenRGB connection
# ---------------------------------------------------------------------------
class RGBError(Exception):
    pass


class OpenRGBLink:
    """A thin, defensive wrapper around openrgb-python."""

    def __init__(self, host="127.0.0.1", port=6742, timeout=6):
        self.host, self.port, self.timeout = host, port, timeout
        self.client = None
        self.lock = threading.Lock()

    def _with_timeout(self, fn):
        box = {}

        def run():
            try:
                box["value"] = fn()
            except Exception as exc:          # noqa: BLE001 - reported to the user below
                box["error"] = exc
        t = threading.Thread(target=run, daemon=True)
        t.start()
        t.join(self.timeout)
        if t.is_alive():
            raise RGBError("OpenRGB didn't answer in time.")
        if "error" in box:
            raise box["error"]
        return box.get("value")

    def connect(self):
        try:
            from openrgb import OpenRGBClient
        except ImportError:
            raise RGBError("The OpenRGB add-on is missing from this build.")
        with self.lock:
            try:
                self.client = self._with_timeout(
                    lambda: OpenRGBClient(self.host, self.port, "Conflict Guard"))
            except (ConnectionRefusedError, OSError):
                self.client = None
                raise RGBError("OpenRGB's SDK server isn't running. Open OpenRGB, go to the "
                               "SDK Server tab and click Start Server.")
            except RGBError:
                self.client = None
                raise
            return self.describe()

    def describe(self):
        if not self.client:
            raise RGBError("Not connected to OpenRGB.")
        names = make_unique([d.name for d in self.client.devices])
        out = []
        for key, d in zip(names, self.client.devices):
            zones = getattr(d, "zones", []) or []
            out.append({
                "key": key, "name": d.name,
                "type": str(getattr(getattr(d, "type", None), "name", "") or "").lower() or None,
                "leds": len(getattr(d, "leds", []) or []),
                "empty_zones": [z.name for z in zones if not (getattr(z, "leds", None) or [])],
                "modes": [m.name for m in (getattr(d, "modes", []) or [])],
            })
        return out

    def set_color(self, index, rgb):
        """Returns the mode used. Raises RGBError if OpenRGB went away."""
        if not self.client:
            raise RGBError("Not connected to OpenRGB.")
        from openrgb.utils import RGBColor

        def work():
            device = self.client.devices[index]
            names = [m.name.lower() for m in device.modes]
            used = None
            for wanted in ("direct", "static", "custom"):
                if wanted in names:
                    device.set_mode(names.index(wanted))
                    used = wanted
                    break
            device.set_color(RGBColor(*rgb))
            return used
        with self.lock:
            try:
                return self._with_timeout(work)
            except RGBError:
                raise
            except (OSError, IndexError) as exc:
                self.client = None
                raise RGBError(f"Lost the connection to OpenRGB ({exc}). Click Reconnect.")


def device_problems(info):
    problems = []
    if info.get("leds", 1) == 0:
        problems.append("0 LEDs are set up for this in OpenRGB, so it can't change colour. In OpenRGB, "
                        "select it, click Resize on each zone and enter how many LEDs it has.")
    elif info.get("empty_zones"):
        problems.append("Some zones have 0 LEDs set up in OpenRGB (" + ", ".join(info["empty_zones"][:3])
                        + "). Set their LED count with Resize in OpenRGB.")
    if not any(m.lower() in ("direct", "static", "custom") for m in info.get("modes", [])):
        problems.append("OpenRGB offers no simple colour mode for this device, so RGB Studio can't control it.")
    return problems
