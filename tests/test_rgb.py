"""RGB Studio: colour maths, eye test, profiles, community data, OpenRGB link."""
import json
import os

import pytest

from conftest import install_fake_openrgb, sample_devices
from conflictguard import rgb


def test_hex_and_gains_roundtrip():
    for code in ("#483027", "#404055", "#555555", "#444444", "#FF9B4E"):
        assert rgb.rgb_to_hex(rgb.corrected((255, 255, 255), rgb.hex_to_gains(code))).lower() == code.lower()


@pytest.mark.parametrize("bad", ["", "#12345", "zzzzzz", "#1234567", None, 5])
def test_invalid_hex(bad):
    assert not rgb.valid_hex(bad)
    with pytest.raises(ValueError):
        rgb.hex_to_rgb(bad)


def test_gains_validation():
    assert rgb.valid_gains([0, 50.5, 100])
    for bad in ([1, 2], [101, 0, 0], [-1, 0, 0], ["1", 0, 0], [True, 0, 0], None):
        assert not rgb.valid_gains(bad)


def test_unique_names_and_model_keys():
    assert rgb.make_unique(["ENE DRAM", "ENE DRAM", "X"]) == ["ENE DRAM", "ENE DRAM #2", "X"]
    assert rgb.model_key("ENE DRAM #2") == "ene dram"
    assert rgb.model_key("Lian Li Uni Hub - SL Infinity") == "lian li uni hub sl infinity"


def test_eye_test_colour_steps_keep_brightness_and_home_in():
    st = rgb.new_eye_state([80, 80, 80])
    rgb.eye_step(st, "bluer")
    assert max(st["gains"]) == pytest.approx(80) and st["gains"][2] < st["gains"][0]
    rgb.eye_step(st, "yellower")
    assert st["step"] == 6                                   # direction flipped: halve
    rgb.eye_step(st, "undo")
    assert st["rounds"] == 1


def test_eye_test_brightness():
    st = rgb.new_eye_state([50, 50, 50])
    rgb.eye_step(st, "brighter")                             # looks brighter -> dim it
    assert st["gains"][0] < 50
    st = rgb.new_eye_state([100, 100, 100])
    rgb.eye_step(st, "dimmer")
    assert st["gains"] == [100, 100, 100] and st["at_limit"] is True
    with pytest.raises(ValueError):
        rgb.eye_step(st, "purple")


def test_profiles(data_dir):
    rgb.save_profile("Night", "#7C5CFF")
    rgb.save_profile("night", "#ff0000")                     # same name replaces
    data = rgb.load_profiles()
    assert [p["name"] for p in data["profiles"]] == ["night"] and data["profiles"][0]["color"] == "#ff0000"
    with pytest.raises(ValueError):
        rgb.save_profile("", "#ffffff")
    with pytest.raises(ValueError):
        rgb.save_profile("x", "red")
    assert rgb.delete_profile("night")["profiles"] == []


def test_calibration_migrates_from_v1(data_dir):
    with open(os.path.join(data_dir, "rgb_profiles.json"), "w") as fh:
        json.dump({"ENE DRAM": [33.33, 33.33, 33.33], "bad": [500, 1, 1]}, fh)
    assert rgb.load_calibration() == {"ENE DRAM": [33.33, 33.33, 33.33]}
    assert rgb.load_calibration() == {"ENE DRAM": [33.33, 33.33, 33.33]}   # now from calibration.json


def test_bundled_community_data_is_valid():
    community = rgb.load_community()
    entry, how = rgb.community_lookup("ENE DRAM #2", community)
    assert how == "exact" and entry["gains"] == [30.0, 30.0, 30.0]       # median of two samples
    entry, how = rgb.community_lookup("Lian Li Uni Hub - SL Infinity Reverse", community)
    assert how == "similar"
    assert rgb.community_lookup("Totally Different Thing", community) == (None, None)


def test_community_validation_rejects_junk():
    with pytest.raises(ValueError):
        rgb.validate_community({"devices": {}})
    clean = rgb.validate_community({"schema_version": 1, "devices": {"A": {"samples": [[1, 2, 3], [999, 0, 0]]}, "B": "x"}})
    assert clean == {"a": {"gains": [1, 2, 3], "reports": 1, "samples": 1}}


def test_median_resists_outliers():
    assert rgb.merge_samples([[100, 60, 30], [100, 62, 31], [10, 10, 10]]) == [100, 60, 30]


def test_fetch_requires_https_and_configuration(monkeypatch):
    monkeypatch.setattr(rgb, "COMMUNITY_URL", "")      # never touch the network in tests
    with pytest.raises(ValueError):
        rgb.fetch_community("")
    with pytest.raises(ValueError):
        rgb.fetch_community("http://example.com/x.json")


def test_share_contains_only_models_and_gains():
    payload = rgb.share_payload({"ENE DRAM": [33, 33, 33], "ENE DRAM #2": [26, 26, 26], "X": [100, 100, 100]},
                                ["ENE DRAM", "ENE DRAM #2", "X"])
    assert set(payload) == {"schema_version", "app_version", "created", "devices"}
    assert payload["devices"] == {"ene dram": {"samples": [[33, 33, 33], [26, 26, 26]]}}


def test_openrgb_link_modes_and_problems(monkeypatch):
    devices = sample_devices()
    install_fake_openrgb(monkeypatch, devices)
    link = rgb.OpenRGBLink()
    info = link.connect()
    assert [d["key"] for d in info][2:4] == ["ENE DRAM", "ENE DRAM #2"]
    assert link.set_color(0, (1, 2, 3)) == "direct"
    assert link.set_color(1, (1, 2, 3)) == "static"
    assert link.set_color(5, (1, 2, 3)) is None
    assert devices[0].sent == [("mode", "Direct"), ("color", (1, 2, 3))]
    assert "Resize" in rgb.device_problems(info[0])[0]
    assert "no simple colour mode" in rgb.device_problems(info[5])[0]


def test_openrgb_not_running(monkeypatch):
    import sys
    import types
    mod = types.ModuleType("openrgb")

    def refuse(*a, **k):
        raise ConnectionRefusedError()
    mod.OpenRGBClient = refuse
    monkeypatch.setitem(sys.modules, "openrgb", mod)
    with pytest.raises(rgb.RGBError, match="SDK server"):
        rgb.OpenRGBLink().connect()
