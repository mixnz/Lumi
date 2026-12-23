"""Thin Win32 helpers (ctypes) for listing monitors and windows and measuring a window."""

import ctypes
import ctypes.wintypes as wt
from dataclasses import dataclass

user32 = ctypes.windll.user32
dwmapi = ctypes.windll.dwmapi

user32.IsWindow.argtypes = [wt.HWND]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsIconic.argtypes = [wt.HWND]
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


def list_windows() -> list[tuple[int, str, tuple[int, int]]]:
    """Visible, titled, non-minimized top-level windows as ``(hwnd, title, client_size)``."""
    found: list[tuple[int, str, tuple[int, int]]] = []
    callback_type = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def callback(hwnd, data):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        cloaked = ctypes.c_int(0)
        dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), 4)
        if cloaked.value:
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length == 0:
            return True
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        geometry = window_geometry(hwnd)
        if geometry is None:
            return True
        width, height = geometry.client_size
        if width < MIN_WINDOW_SIZE[0] or height < MIN_WINDOW_SIZE[1]:
            return True
        found.append((int(hwnd), buffer.value, (width, height)))
        return True

    user32.EnumWindows(callback_type(callback), 0)
    return found
