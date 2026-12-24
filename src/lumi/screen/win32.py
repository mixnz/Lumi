"""Thin Win32 helpers (ctypes) for listing monitors and windows and measuring a window."""

import ctypes
import ctypes.wintypes as wt
from dataclasses import dataclass

user32 = ctypes.windll.user32
dwmapi = ctypes.windll.dwmapi

user32.IsWindow.argtypes = [wt.HWND]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsIconic.argtypes = [wt.HWND]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
dwmapi.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]

DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14
MIN_WINDOW_SIZE = (200, 120)


@dataclass(frozen=True)
class MonitorRect:
    index: int  # 1-based, in the order Windows enumerates monitors
    left: int
    top: int
    width: int
    height: int


@dataclass(frozen=True)
class WindowGeometry:
    frame_origin: tuple[int, int]
    frame_size: tuple[int, int]
    client_origin: tuple[int, int]
    client_size: tuple[int, int]


def ensure_dpi_aware() -> None:
    """Make Win32 report real pixels (per-monitor DPI aware). Harmless if already set."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (OSError, AttributeError):
        pass


def list_monitors() -> list[MonitorRect]:
    found: list[MonitorRect] = []
    callback_type = ctypes.WINFUNCTYPE(wt.BOOL, wt.HMONITOR, wt.HDC, ctypes.POINTER(wt.RECT), wt.LPARAM)

    def callback(monitor, hdc, rect, data):
        r = rect.contents
        found.append(MonitorRect(len(found) + 1, r.left, r.top, r.right - r.left, r.bottom - r.top))
        return True

    user32.EnumDisplayMonitors(None, None, callback_type(callback), 0)
    return found


def window_pid(hwnd: int) -> int | None:
    """The process that owns a window; None if the window is gone."""
    pid = wt.DWORD(0)
    if not user32.IsWindow(hwnd) or not user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)):
        return None
    return pid.value or None


def window_geometry(hwnd: int) -> WindowGeometry | None:
    """Frame and client rectangles of a window in screen pixels; None if it is gone."""
    if not user32.IsWindow(hwnd):
        return None
    frame, client = wt.RECT(), wt.RECT()
    if dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(frame), ctypes.sizeof(frame)) != 0:
        return None
    if not user32.GetClientRect(hwnd, ctypes.byref(client)):
        return None
    origin = wt.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(origin))
    return WindowGeometry(
        frame_origin=(frame.left, frame.top),
        frame_size=(frame.right - frame.left, frame.bottom - frame.top),
        client_origin=(origin.x, origin.y),
        client_size=(client.right - client.left, client.bottom - client.top),
    )


class _WindowPlacement(ctypes.Structure):
    _fields_ = [
        ("length", wt.UINT), ("flags", wt.UINT), ("showCmd", wt.UINT),
        ("ptMinPosition", wt.POINT), ("ptMaxPosition", wt.POINT), ("rcNormalPosition", wt.RECT),
    ]


def _restored_size(hwnd) -> tuple[int, int]:
    """The size a minimized window has when it is restored."""
    placement = _WindowPlacement()
    placement.length = ctypes.sizeof(placement)
    user32.GetWindowPlacement.argtypes = [wt.HWND, ctypes.POINTER(_WindowPlacement)]
    if not user32.GetWindowPlacement(hwnd, ctypes.byref(placement)):
        return (0, 0)
    rect = placement.rcNormalPosition
    return (rect.right - rect.left, rect.bottom - rect.top)


def list_windows() -> list[tuple[int, str, tuple[int, int], bool]]:
    """Visible, titled top-level windows as ``(hwnd, title, size, minimized)``.

    A minimized window is listed too (its size is the restored size): the user may pick it and
    open it afterwards. Windows hidden by the system (cloaked) are left out.
    """
    found: list[tuple[int, str, tuple[int, int], bool]] = []
    callback_type = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def callback(hwnd, data):
        if not user32.IsWindowVisible(hwnd):
            return True
        minimized = bool(user32.IsIconic(hwnd))
        cloaked = ctypes.c_int(0)
        dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), 4)
        if cloaked.value:
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length == 0:
            return True
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        if minimized:
            width, height = _restored_size(hwnd)
        else:
            geometry = window_geometry(hwnd)
            if geometry is None:
                return True
            width, height = geometry.client_size
        if width < MIN_WINDOW_SIZE[0] or height < MIN_WINDOW_SIZE[1]:
            return True
        found.append((int(hwnd), buffer.value, (width, height), minimized))
        return True

    user32.EnumWindows(callback_type(callback), 0)
    return found


def source_screen_area(source_id: str) -> tuple[int, int, int, int] | None:
    """Where the captured picture lies on screen, as ``(left, top, right, bottom)`` pixels.

    A monitor is the whole monitor; a window is its content area. ``None`` if it is gone.
    """
    from lumi.screen.sources import parse_source_id

    kind, number = parse_source_id(source_id)
    if kind == "monitor":
        monitors = list_monitors()
        if not 1 <= number <= len(monitors):
            return None
        m = monitors[number - 1]
        return m.left, m.top, m.left + m.width, m.top + m.height
    geometry = window_geometry(number)
    if geometry is None:
        return None
    (left, top), (width, height) = geometry.client_origin, geometry.client_size
    return left, top, left + width, top + height
