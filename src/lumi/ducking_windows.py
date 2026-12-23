"""Windows volume backend: the per-program volume of the audio sessions on the default speakers."""

import os

ACTIVE = 1  # AudioSessionStateActive


class _WindowsSession:
    def __init__(self, key: str, volume) -> None:
        self.key = key
        self._volume = volume

    def get(self) -> float:
        return float(self._volume.GetMasterVolume())

    def set(self, volume: float) -> None:
        self._volume.SetMasterVolume(min(max(volume, 0.0), 1.0), None)


class WindowsVolumeBackend:
    """Must be used from one thread: ``open`` prepares COM for it."""

    def open(self) -> None:
        import comtypes

        comtypes.CoInitialize()

    def close(self) -> None:
        import comtypes

        comtypes.CoUninitialize()

    def sessions(self) -> list[_WindowsSession]:
        from pycaw.pycaw import AudioUtilities

        mine = os.getpid()
        found = []
        for session in AudioUtilities.GetAllSessions():
            if session.ProcessId in (0, mine) or session.State != ACTIVE:
                continue
            volume = session.SimpleAudioVolume
            if volume is None:
                continue
            found.append(_WindowsSession(f"{session.ProcessId}:{session.InstanceIdentifier}", volume))
        return found
