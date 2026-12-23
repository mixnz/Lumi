

def test_opencv_stand_in_is_installed_only_when_opencv_is_missing(monkeypatch):
    import importlib.util
    import sys

    from lumi.capture import grabber

    monkeypatch.delitem(sys.modules, "cv2", raising=False)
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: None)
    grabber._stub_opencv_if_missing()
    assert sys.modules["cv2"].__name__ == "cv2"
    grabber._stub_opencv_if_missing()  # a second capture must not fail on the stand-in
    assert sys.modules["cv2"].__name__ == "cv2"
    monkeypatch.delitem(sys.modules, "cv2")
