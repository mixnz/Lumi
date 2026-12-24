from lumi.events import SpeechStatus, SubtitleEvent


def test_subtitle_event_to_dict():
    e = SubtitleEvent(english="Hello", vietnamese="Xin chào", spoken=True, error=None)
    assert e.to_dict() == {
        "type": "subtitle",
        "english": "Hello",
        "vietnamese": "Xin chào",
        "spoken": True,
        "error": None,
        "source": None,
        "line": None,
    }


def test_speech_status_to_dict():
    s = SpeechStatus(state="speaking", waiting=2, speed=1.2)
    assert s.to_dict() == {"type": "speech", "state": "speaking", "waiting": 2, "speed": 1.2}
