from lumi.watch import WatchSwitch, overlay_locator


class FakeScreen:
    def __init__(self):
        self.calls = []
        self.watching = False

    def start(self):
        self.calls.append("start")
        self.watching = True

    def stop(self):
        self.calls.append("stop")
        self.watching = False

    def status(self):
        return {"watching": self.watching, "error": None}


class FakeListen(FakeScreen):
    source_id = None

    def start(self, source_id):
        self.calls.append(("start", source_id))
        self.watching = True
        self.source_id = source_id


def test_screen_is_the_default_and_ignores_the_source_id():
    screen, listen = FakeScreen(), FakeListen()
    watch = WatchSwitch(screen, listen)
    watch.start("window:1")
    assert screen.calls == ["start"] and listen.calls == []
    assert watch.status() == {"watching": True, "error": None}


def test_switching_kind_stops_the_other_source():
    screen, listen = FakeScreen(), FakeListen()
    watch = WatchSwitch(screen, listen)
    watch.start()
    watch.select("screen")
    assert screen.calls == ["start"]  # the same kind goes on
    watch.select("audio")
    assert screen.calls == ["start", "stop"]
    assert watch.status()["watching"] is False
    watch.start("window:5")
    assert listen.calls == [("start", "window:5")]
    watch.select("screen")
    assert listen.calls[-1] == "stop"


def test_stop_stops_both():
    screen, listen = FakeScreen(), FakeListen()
    WatchSwitch(screen, listen).stop()
    assert screen.calls == ["stop"] and listen.calls == ["stop"]


def test_audio_line_shows_on_overlay_above_window_bottom():
    listen = FakeListen()
    area = (100, 50, 1100, 1050)
    locate = overlay_locator(lambda name: ("region of", name), listen, lambda source_id: area)
    assert locate("audio") == ("region of", "audio")  # not listening: a screen region may have that name
    listen.source_id = "window:5"
    box, placed = locate("audio")
    assert placed == area
    assert box == (250, 910, 950, 1030)
    assert locate("Dialogue") == ("region of", "Dialogue")


def test_overlay_has_no_place_for_a_window_that_is_gone():
    listen = FakeListen()
    listen.source_id = "window:5"
    assert overlay_locator(lambda name: None, listen, lambda source_id: None)("audio") is None


def test_overlay_has_no_place_for_a_minimized_window():
    listen = FakeListen()
    listen.source_id = "window:5"
    empty = (-32000, -32000, -32000, -32000)  # what Windows gives for a minimized one
    assert overlay_locator(lambda name: None, listen, lambda source_id: empty)("audio") is None
