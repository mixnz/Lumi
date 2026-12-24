"""The sound of one process tree (WASAPI process loopback), as 16 kHz mono float32 blocks.

Only the picked app is heard: not other programs, and not Lumi's own voice.
"""

import ctypes
import logging
import threading
from collections.abc import Callable
from ctypes import HRESULT, POINTER, byref, c_void_p
from ctypes.wintypes import DWORD, HANDLE, LPCWSTR, WORD

import comtypes
import numpy as np
from comtypes import COMMETHOD, GUID, COMObject, IUnknown

from .base import RATE

logger = logging.getLogger(__name__)

SILENT = 2  # AUDCLNT_BUFFERFLAGS_SILENT: the packet's memory holds nothing
# loopback | event callback | convert to the asked format | default quality resampler
_STREAM_FLAGS = 0x00020000 | 0x00040000 | 0x80000000 | 0x08000000
_BUFFER_100NS = 2_000_000


class CaptureError(RuntimeError):
    pass


class _WaveFormat(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("tag", WORD), ("channels", WORD), ("rate", DWORD), ("bytes_per_sec", DWORD),
                ("block_align", WORD), ("bits", WORD), ("extra", WORD)]


class _LoopbackParams(ctypes.Structure):
    _fields_ = [("activation_type", ctypes.c_int), ("pid", DWORD), ("mode", ctypes.c_int)]


class _BlobVariant(ctypes.Structure):
    _fields_ = [("vt", WORD), ("r1", WORD), ("r2", WORD), ("r3", WORD), ("size", ctypes.c_ulong), ("data", c_void_p)]


class _IAudioClient(IUnknown):
    _iid_ = GUID("{1CB9AD4C-DBFA-4C32-B178-C2F568A703B2}")
    _methods_ = [  # in vtable order; unused ones keep their place
        COMMETHOD([], HRESULT, "Initialize", (["in"], ctypes.c_int), (["in"], DWORD), (["in"], ctypes.c_longlong),
                  (["in"], ctypes.c_longlong), (["in"], POINTER(_WaveFormat)), (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "GetBufferSize", (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "GetStreamLatency", (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "GetCurrentPadding", (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "IsFormatSupported", (["in"], ctypes.c_int), (["in"], c_void_p), (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "GetMixFormat", (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "GetDevicePeriod", (["in"], c_void_p), (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "Start"),
        COMMETHOD([], HRESULT, "Stop"),
        COMMETHOD([], HRESULT, "Reset"),
        COMMETHOD([], HRESULT, "SetEventHandle", (["in"], HANDLE)),
        COMMETHOD([], HRESULT, "GetService", (["in"], POINTER(GUID)), (["in"], POINTER(c_void_p))),
    ]


class _IAudioCaptureClient(IUnknown):
    _iid_ = GUID("{C8ADBD64-E71E-48A0-A4DE-185C395CD317}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetBuffer", (["in"], POINTER(c_void_p)), (["in"], POINTER(ctypes.c_uint32)),
                  (["in"], POINTER(DWORD)), (["in"], c_void_p), (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "ReleaseBuffer", (["in"], ctypes.c_uint32)),
        COMMETHOD([], HRESULT, "GetNextPacketSize", (["in"], POINTER(ctypes.c_uint32))),
    ]


class _IAsyncOperation(IUnknown):
    _iid_ = GUID("{72A22D78-CDE4-431D-B8CC-843A71199B6D}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetActivateResult", (["in"], POINTER(HRESULT)), (["in"], POINTER(POINTER(IUnknown)))),
    ]


class _ICompletionHandler(IUnknown):
    _iid_ = GUID("{41D949AB-9862-444A-80F6-C261334DA5EB}")
    _methods_ = [COMMETHOD([], HRESULT, "ActivateCompleted", (["in"], POINTER(_IAsyncOperation)))]


class _IAgileObject(IUnknown):
    _iid_ = GUID("{94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90}")
    _methods_ = []


class _Handler(COMObject):
    _com_interfaces_ = [_ICompletionHandler, _IAgileObject]

    def __init__(self):
        super().__init__()
        self.done = threading.Event()

    def ActivateCompleted(self, operation):
        self.done.set()
        return 0


def _activate(pid: int):
    """An audio client that records what ``pid`` and its child processes play."""
    params = _LoopbackParams(1, pid, 0)  # process loopback, include the tree
    blob = _BlobVariant(65, 0, 0, 0, ctypes.sizeof(params), ctypes.cast(byref(params), c_void_p))
    handler = _Handler()
    operation = POINTER(_IAsyncOperation)()
    function = ctypes.OleDLL("mmdevapi").ActivateAudioInterfaceAsync
    function.argtypes = [LPCWSTR, POINTER(GUID), c_void_p, POINTER(_ICompletionHandler), POINTER(POINTER(_IAsyncOperation))]
    function("VAD\\Process_Loopback", byref(_IAudioClient._iid_), byref(blob),
             handler.QueryInterface(_ICompletionHandler), byref(operation))
    if not handler.done.wait(5):
        raise OSError("audio interface activation timed out")
    result = HRESULT()
    unknown = POINTER(IUnknown)()
    operation.GetActivateResult(byref(result), byref(unknown))
    if result.value:
        raise OSError(f"audio interface activation failed: {result.value & 0xFFFFFFFF:#x}")
    return unknown.QueryInterface(_IAudioClient)


def _block(address: int | None, frames: int, flags: int) -> np.ndarray:
    """One capture packet as samples of our own."""
    if flags & SILENT:
        return np.zeros(frames, np.float32)
    return np.frombuffer(ctypes.string_at(address, frames * 4), np.float32).copy()


class LoopbackCapture:
    def __init__(self) -> None:
        self.error = ""  # why a running capture stopped by itself
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def start(self, pid: int, on_block: Callable[[np.ndarray], None]) -> None:
        """Call ``on_block`` from a capture thread until ``stop``; raises ``CaptureError``."""
        self.stop()
        self.error = ""
        self._stop = threading.Event()
        ready = threading.Event()
        self._thread = threading.Thread(
            target=self._run, args=(pid, on_block, self._stop, ready), name="listen-capture", daemon=True
        )
        self._thread.start()
        if not ready.wait(10):
            self.stop()
            raise CaptureError("Windows did not answer the capture request.")
        if self.error:
            self.stop()
            raise CaptureError(self.error)

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(5)
            self._thread = None

    def _run(self, pid: int, on_block, stop: threading.Event, ready: threading.Event) -> None:
        comtypes.CoInitializeEx(0)  # multithreaded: the activation answers on another thread
        try:
            self._record(pid, on_block, stop, ready)  # its COM objects are released when it returns
        except Exception as exc:  # noqa: BLE001 - whatever fails is shown to the user
            logger.warning("Audio capture of process %s failed: %s", pid, exc)
            self.error = str(exc) or type(exc).__name__
        finally:
            ready.set()
            comtypes.CoUninitialize()

    def _record(self, pid: int, on_block, stop: threading.Event, ready: threading.Event) -> None:
        client = _activate(pid)
        form = _WaveFormat(3, 1, RATE, RATE * 4, 4, 32, 0)  # IEEE float, mono
        client.Initialize(0, _STREAM_FLAGS, _BUFFER_100NS, 0, byref(form), None)
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateEventW.restype = HANDLE
        event = HANDLE(kernel32.CreateEventW(None, False, False, None))
        try:
            client.SetEventHandle(event)
            pointer = c_void_p()
            client.GetService(byref(_IAudioCaptureClient._iid_), byref(pointer))
            capture = ctypes.cast(pointer, POINTER(_IAudioCaptureClient))
            client.Start()
            ready.set()
            size, frames, flags, data = ctypes.c_uint32(), ctypes.c_uint32(), DWORD(), c_void_p()
            try:
                while not stop.is_set():
                    kernel32.WaitForSingleObject(event, 100)
                    capture.GetNextPacketSize(byref(size))
                    while size.value:
                        capture.GetBuffer(byref(data), byref(frames), byref(flags), None, None)
                        block = _block(data.value, frames.value, flags.value)
                        capture.ReleaseBuffer(frames.value)
                        on_block(block)
                        capture.GetNextPacketSize(byref(size))
            finally:
                client.Stop()
        finally:
            kernel32.CloseHandle(event)
