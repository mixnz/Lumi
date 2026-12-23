"""A transparent, click-through window that stays on top (Windows only).

Create it and call every method from one thread: the window belongs to the thread that made it.
"""

import ctypes
import ctypes.wintypes as wt

import numpy as np
from PIL import Image

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

WS_POPUP = 0x80000000
WS_EX_TOPMOST, WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW = 0x8, 0x20, 0x80
WS_EX_LAYERED, WS_EX_NOACTIVATE = 0x80000, 0x08000000
SW_HIDE, SW_SHOWNOACTIVATE = 0, 4
ULW_ALPHA, AC_SRC_OVER, AC_SRC_ALPHA = 2, 0, 1
PM_REMOVE = 1
WDA_EXCLUDEFROMCAPTURE = 0x11
CLASS_NAME = "LumiSubtitleOverlay"
_WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class _WndClass(ctypes.Structure):
    _fields_ = [
        ("style", wt.UINT), ("lpfnWndProc", _WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
        ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON), ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
        ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR),
    ]


class _BitmapInfoHeader(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG), ("biPlanes", wt.WORD),
        ("biBitCount", wt.WORD), ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
        ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD),
    ]


class _Blend(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_byte), ("BlendFlags", ctypes.c_byte), ("SourceConstantAlpha", ctypes.c_byte), ("AlphaFormat", ctypes.c_byte)]


user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.RegisterClassW.argtypes = [ctypes.POINTER(_WndClass)]
user32.CreateWindowExW.argtypes = [
    wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID,
]
user32.CreateWindowExW.restype = wt.HWND
user32.GetDC.argtypes = [wt.HWND]
user32.GetDC.restype = wt.HDC
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.DestroyWindow.argtypes = [wt.HWND]
user32.SetWindowDisplayAffinity.argtypes = [wt.HWND, wt.DWORD]
user32.PeekMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT]
user32.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
user32.UpdateLayeredWindow.argtypes = [
    wt.HWND, wt.HDC, ctypes.POINTER(wt.POINT), ctypes.POINTER(wt.SIZE), wt.HDC, ctypes.POINTER(wt.POINT),
    wt.COLORREF, ctypes.POINTER(_Blend), wt.DWORD,
]
gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.CreateDIBSection.argtypes = [wt.HDC, ctypes.POINTER(_BitmapInfoHeader), wt.UINT, ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD]
gdi32.CreateDIBSection.restype = wt.HBITMAP
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wt.HDC]


def _default_proc(hwnd, message, wparam, lparam):
    return user32.DefWindowProcW(hwnd, message, wparam, lparam)


_PROC = _WNDPROC(_default_proc)  # kept alive for the life of the process


class LayeredWindow:
    def __init__(self) -> None:
        instance = ctypes.windll.kernel32.GetModuleHandleW(None)
        wndclass = _WndClass()
        wndclass.lpfnWndProc, wndclass.hInstance, wndclass.lpszClassName = _PROC, instance, CLASS_NAME
        user32.RegisterClassW(ctypes.byref(wndclass))  # fails harmlessly when the class already exists
        style = WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        self._hwnd = user32.CreateWindowExW(style, CLASS_NAME, "Lumi subtitle", WS_POPUP, 0, 0, 1, 1, None, None, instance, None)
        if not self._hwnd:
            raise OSError(ctypes.get_last_error(), "Cannot create the subtitle window.")
        self._visible = False
        # Keep this window out of screen captures, so a captured monitor never shows Lumi's own overlay to the OCR.
        try:
            user32.SetWindowDisplayAffinity(self._hwnd, WDA_EXCLUDEFROMCAPTURE)
        except (OSError, AttributeError):
            pass

    def show(self, image: Image.Image, x: int, y: int) -> None:
        """Show ``image`` (RGBA) with its top-left corner at screen pixel ``(x, y)``."""
        width, height = image.size
        pixels = np.asarray(image.convert("RGBA"), dtype=np.uint16)
        premultiplied = np.empty((height, width, 4), dtype=np.uint8)
        alpha = pixels[..., 3]
        for source, target in ((2, 0), (1, 1), (0, 2)):  # BGRA order, colours scaled by alpha
            premultiplied[..., target] = (pixels[..., source] * alpha + 127) // 255
        premultiplied[..., 3] = alpha
        screen_dc = user32.GetDC(None)
        memory_dc = gdi32.CreateCompatibleDC(screen_dc)
        header = _BitmapInfoHeader(ctypes.sizeof(_BitmapInfoHeader), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
        bits = ctypes.c_void_p()
        bitmap = gdi32.CreateDIBSection(memory_dc, ctypes.byref(header), 0, ctypes.byref(bits), None, 0)
        try:
            ctypes.memmove(bits, premultiplied.tobytes(), width * height * 4)
            previous = gdi32.SelectObject(memory_dc, bitmap)
            blend = _Blend(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
            ok = user32.UpdateLayeredWindow(
                self._hwnd, screen_dc, ctypes.byref(wt.POINT(x, y)), ctypes.byref(wt.SIZE(width, height)),
                memory_dc, ctypes.byref(wt.POINT(0, 0)), 0, ctypes.byref(blend), ULW_ALPHA,
            )
            gdi32.SelectObject(memory_dc, previous)
            if not ok:
                raise OSError(ctypes.get_last_error(), "Cannot draw the subtitle window.")
        finally:
            gdi32.DeleteObject(bitmap)
            gdi32.DeleteDC(memory_dc)
            user32.ReleaseDC(None, screen_dc)
        if not self._visible:
            user32.ShowWindow(self._hwnd, SW_SHOWNOACTIVATE)
            self._visible = True

    def hide(self) -> None:
        if self._visible:
            user32.ShowWindow(self._hwnd, SW_HIDE)
            self._visible = False

    def pump(self) -> None:
        """Handle the window's pending messages (call now and then from the owning thread)."""
        message = wt.MSG()
        while user32.PeekMessageW(ctypes.byref(message), None, 0, 0, PM_REMOVE):
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))

    def close(self) -> None:
        if self._hwnd:
            user32.DestroyWindow(self._hwnd)
            self._hwnd = None
            self._visible = False
