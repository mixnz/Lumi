import pytest
from fastapi.testclient import TestClient

from lumi.api import create_app
from lumi.config import Settings
from lumi.hotkeys import HotkeyConfig, HotkeyError, HotkeySettings, normalize_hotkey, parse_hotkey
from lumi.screen.manual_scan import ManualScan
from lumi.overlay.overlay_marker import RegionMarker, marker_image
from lumi.screen.regions import Region
from tests.test_api_engines import Player, Synth
from tests.test_overlay import AREA, REGION, Window


def test_hotkey_text_becomes_modifiers_and_a_key_code():
    assert parse_hotkey("Ctrl+Alt+[") == (0x2 | 0x1, 0xDB)
    assert parse_hotkey("ctrl+alt+]") == (0x3, 0xDD)
    assert parse_hotkey("Shift+F5") == (0x4, 0x74)
    assert parse_hotkey("F9") == (0, 0x78)  # a function key may stand alone
    assert parse_hotkey("Win+Ctrl+7") == (0x8 | 0x2, ord("7"))


@pytest.mark.parametrize("bad", ["", "   ", "A", "Ctrl+", "Ctrl+Nope", "Hyper+A", "[", "Ctrl+F25"])
def test_unusable_hotkeys_are_refused(bad):
    with pytest.raises(HotkeyError):
        parse_hotkey(bad)


def test_the_spelling_is_made_canonical():
    assert normalize_hotkey("alt+ctrl+q") == "Ctrl+Alt+Q"
    assert normalize_hotkey("  ") == ""
    assert normalize_hotkey("ctrl+alt+[") == "Ctrl+Alt+["


def test_settings_default_to_the_bracket_keys_and_are_validated(tmp_path):
    config = HotkeyConfig(tmp_path / "h.json")
    assert config.get() == HotkeySettings("Ctrl+Alt+[", "Ctrl+Alt+]", 4)
    config.save(HotkeySettings("alt+ctrl+1", "", 6))
    assert HotkeyConfig(tmp_path / "h.json").get() == HotkeySettings("Ctrl+Alt+1", "", 6)  # "" = off, kept
    for bad in (HotkeySettings("Ctrl+Alt+1", "Ctrl+Alt+1", 4), HotkeySettings("Ctrl+Alt+1", "Ctrl+Alt+2", 1), HotkeySettings("A", "", 4)):
        with pytest.raises(HotkeyError):
            config.save(bad)


class Scanner:
    def __init__(self, accept=True):
        self.calls, self.accept = [], accept

    def __call__(self, name, seconds):
        self.calls.append((name, seconds))
        return self.accept


class Marker:
    def __init__(self):
        self.shown = []

    def show(self, name, kind, seconds):
        self.shown.append((name, kind, seconds))


def make_scan(tmp_path, watching=True, accept=True, clock=lambda: 0.0):
    scanner, marker = Scanner(accept), Marker()
    scan = ManualScan(HotkeyConfig(tmp_path / "h.json"), scanner, lambda: watching, marker, clock)
    scan.set_regions([Region("Auto", 0, 0, 0.5, 0.5), Region("Hint A", 0.1, 0.1, 0.2, 0.1, mode="manual"), Region("Hint B", 0.5, 0.5, 0.2, 0.1, mode="manual")])
    return scan, scanner, marker


def test_the_cycle_key_walks_through_the_manual_regions_only_and_frames_each(tmp_path):
    scan, _, marker = make_scan(tmp_path)
    assert [scan.cycle() for _ in range(3)] == ["Hint A", "Hint B", "Hint A"]
    assert [m[:2] for m in marker.shown] == [("Hint A", "selected"), ("Hint B", "selected"), ("Hint A", "selected")]


def test_the_scan_key_reads_the_chosen_region_for_the_set_time(tmp_path):
    scan, scanner, marker = make_scan(tmp_path)
    scan.cycle()
    scan.cycle()
    assert scan.start_scan() == "Hint B"
    assert scanner.calls == [("Hint B", 4)] and marker.shown[-1] == ("Hint B", "scanning", 4)


def test_the_scan_key_before_any_choice_takes_the_first_manual_region(tmp_path):
    scan, scanner, _ = make_scan(tmp_path)
    assert scan.start_scan() == "Hint A" and scanner.calls[0][0] == "Hint A"


def test_nothing_happens_before_start_or_without_manual_regions(tmp_path):
    scan, scanner, marker = make_scan(tmp_path, watching=False)
    assert scan.cycle() is None and scan.start_scan() is None and scanner.calls == [] and marker.shown == []
    scan, scanner, _ = make_scan(tmp_path)
    scan.set_regions([Region("Auto", 0, 0, 0.5, 0.5)])
    assert scan.cycle() is None and scan.start_scan() is None


def test_the_choice_survives_a_profile_reload_when_the_region_still_exists(tmp_path):
    scan, _, _ = make_scan(tmp_path)
    scan.cycle()
    scan.cycle()
    scan.set_regions([Region("Hint B", 0.5, 0.5, 0.2, 0.1, mode="manual"), Region("Hint C", 0.1, 0.1, 0.2, 0.1, mode="manual")])
    assert scan.selected == "Hint B"
    scan.set_regions([Region("Hint C", 0.1, 0.1, 0.2, 0.1, mode="manual")])
    assert scan.selected is None


def test_hotkey_names_reach_the_right_action(tmp_path):
    scan, scanner, _ = make_scan(tmp_path)
    scan.on_hotkey("cycle")
    scan.on_hotkey("scan")
    scan.on_hotkey("other")
    assert scanner.calls == [("Hint A", 4)]


def test_the_marker_draws_a_frame_around_the_region_then_hides_it(tmp_path):
    window = Window()
    marker = RegionMarker(lambda name: (REGION, AREA) if name == "Hint A" else None, lambda: window)
    marker.show("Hint A", "selected", 1.5)
    assert marker.step(0.0) <= 0.25 and len(window.shown) == 1
    (width, height), x, y = window.shown[0]
    assert x == REGION[0] and y < REGION[1] and width == REGION[2] - REGION[0]  # the tab sits above the region
    marker.step(0.2)
    assert len(window.shown) == 1  # nothing changed: not drawn again
    assert marker.step(2.0) is None and window.hidden == 1
    marker.show("Elsewhere", "selected", 1.0)
    marker.step(3.0)
    assert len(window.shown) == 1  # an unknown region draws nothing


def test_the_marker_image_is_taller_than_the_region_by_the_name_tab():
    image = marker_image(300, 100, "Hint A", (80, 170, 255))
    assert image.size[0] == 300 and image.size[1] > 100


def test_hotkey_settings_api_saves_applies_and_reports_a_busy_key(tmp_path):
    app = create_app(Settings(data_dir=tmp_path), None, lambda p: Synth(), Player(), overlay_window_factory=Window)
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        assert client.get("/api/hotkeys").json() == {"cycle": "Ctrl+Alt+[", "scan": "Ctrl+Alt+]", "seconds": 4, "errors": {"cycle": None, "scan": None}}
        saved = client.put("/api/hotkeys", json={"cycle": "ctrl+alt+z", "scan": "Ctrl+Alt+X", "seconds": 5}).json()
        assert saved["cycle"] == "Ctrl+Alt+Z" and saved["seconds"] == 5 and saved["errors"] == {"cycle": None, "scan": None}
        assert client.put("/api/hotkeys", json={"cycle": "Q", "scan": "Ctrl+Alt+X", "seconds": 5}).status_code == 400
        assert client.get("/api/hotkeys").json()["cycle"] == "Ctrl+Alt+Z"  # the refused save changed nothing


def test_the_cycle_key_frames_the_last_region_again_when_no_frame_is_showing(tmp_path):
    now = [0.0]
    scan, _, marker = make_scan(tmp_path, clock=lambda: now[0])
    assert scan.cycle() == "Hint A"
    now[0] = 1.0
    assert scan.cycle() == "Hint B"  # the frame of Hint A was still on screen: move on
    now[0] = 5.0
    assert scan.cycle() == "Hint B"  # the frame is gone: show the chosen one again, do not move
    now[0] = 5.5
    assert scan.cycle() == "Hint A"
    assert [m[:2] for m in marker.shown] == [("Hint A", "selected"), ("Hint B", "selected"), ("Hint B", "selected"), ("Hint A", "selected")]


def test_the_frame_of_a_scan_counts_as_showing_until_it_ends(tmp_path):
    now = [0.0]
    scan, _, _ = make_scan(tmp_path, clock=lambda: now[0])
    scan.cycle()
    scan.start_scan()
    now[0] = 3.0
    assert scan.cycle() == "Hint B"  # the scan frame (4 s) is still up
    now[0] = 20.0
    assert scan.cycle() == "Hint B"
