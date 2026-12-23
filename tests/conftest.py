import pytest


class FakeHotkeys:
    """Stands in for the Windows hotkeys so no test registers a real key combination."""

    def __init__(self, on_hotkey):
        self.on_hotkey = on_hotkey
        self.bindings: dict[str, str] = {}
        self.busy: set[str] = set()

    def start(self):
        pass

    def apply(self, bindings):
        self.bindings = dict(bindings)
        return {name: ("Another program already uses this key combination." if text in self.busy else None) for name, text in bindings.items()}

    def stop(self):
        pass


@pytest.fixture(autouse=True)
def no_real_hotkeys(monkeypatch):
    monkeypatch.setattr("lumi.api._real_hotkeys", FakeHotkeys)
