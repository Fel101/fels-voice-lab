"""A Windows notification from the service, for work that ends while nobody watches the page.

The desktop window shows the page in a view that has no notifications of its own, and serve.bat has no window at all, so the
service asks Windows itself: a notification-area icon that is there only while its message shows. Windows decides whether it
appears (Do not disturb, and the notification settings), and nothing here reports that back.
"""

import ctypes
import os
from pathlib import Path
import threading
import time

ICON = Path(__file__).resolve().parents[1] / "assets" / "voice-lab.ico"
SHOWN_SECONDS = 12
AVAILABLE = os.name == "nt"

_one_at_a_time = threading.Lock()


def show(title, text):
    """Show a notification without waiting for it. Does nothing on another system."""
    if AVAILABLE:
        threading.Thread(target=_quietly, args=(title, text), name="windows-notice", daemon=True).start()


def _quietly(title, text):
    with _one_at_a_time:
        try:
            _show(title, text)
        except OSError:  # a session with no taskbar, such as a service account
            pass


def _fit(text, size):
    """The start of `text` that fits a Windows text field of `size` characters, its closing zero included. Windows counts an
    emoji as two, and one that would be cut in half is left out."""
    return text.encode("utf-16-le", "ignore")[: 2 * (size - 1)].decode("utf-16-le", "ignore")


def _show(title, text, seconds=SHOWN_SECONDS):
    """Whether Windows took the notification. Stays until it has been up for `seconds`: it goes when its icon goes."""
    from ctypes import wintypes

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("hWnd", wintypes.HWND),
            ("uID", wintypes.UINT),
            ("uFlags", wintypes.UINT),
            ("uCallbackMessage", wintypes.UINT),
            ("hIcon", wintypes.HICON),
            ("szTip", wintypes.WCHAR * 128),
            ("dwState", wintypes.DWORD),
            ("dwStateMask", wintypes.DWORD),
            ("szInfo", wintypes.WCHAR * 256),
            ("uVersion", wintypes.UINT),
            ("szInfoTitle", wintypes.WCHAR * 64),
            ("dwInfoFlags", wintypes.DWORD),
            ("guidItem", ctypes.c_byte * 16),
            ("hBalloonIcon", wintypes.HICON),
        ]

    user, shell = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("shell32", use_last_error=True)
    user.CreateWindowExW.restype = wintypes.HWND
    user.CreateWindowExW.argtypes = [
        wintypes.DWORD,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.DWORD,
        *[ctypes.c_int] * 4,
        wintypes.HWND,
        wintypes.HMENU,
        wintypes.HINSTANCE,
        wintypes.LPVOID,
    ]
    user.DestroyWindow.argtypes = [wintypes.HWND]
    user.LoadImageW.restype = wintypes.HANDLE
    user.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user.DestroyIcon.argtypes = [wintypes.HICON]
    user.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
    user.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    shell.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
    shell.Shell_NotifyIconW.restype = wintypes.BOOL

    window = user.CreateWindowExW(0, "STATIC", "Fel's Voice Lab notice", 0, 0, 0, 0, 0, None, None, None, None)
    if not window:
        raise ctypes.WinError(ctypes.get_last_error())
    icon = user.LoadImageW(None, str(ICON), 1, 0, 0, 0x10 | 0x40)  # IMAGE_ICON; LR_LOADFROMFILE | LR_DEFAULTSIZE
    data = NOTIFYICONDATAW()
    data.cbSize, data.hWnd, data.uID = ctypes.sizeof(data), window, 1
    data.uFlags = 0x10 | 0x4 | (0x2 if icon else 0)  # NIF_INFO | NIF_TIP | NIF_ICON
    data.hIcon = data.hBalloonIcon = icon
    data.szTip = "Fel's Voice Lab"
    data.szInfoTitle, data.szInfo = _fit(title, 64), _fit(text, 256)
    data.dwInfoFlags = (
        0x4 | 0x20 if icon else 0x1
    ) | 0x80  # NIIF_USER | NIIF_LARGE_ICON, or NIIF_INFO; NIIF_RESPECT_QUIET_TIME
    try:
        if not shell.Shell_NotifyIconW(0, ctypes.byref(data)):  # NIM_ADD
            return False
        message, until = wintypes.MSG(), time.monotonic() + seconds
        while time.monotonic() < until:  # a window's thread answers its messages, or programs that ask every window wait on it
            while user.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
                user.DispatchMessageW(ctypes.byref(message))
            time.sleep(0.1)
        shell.Shell_NotifyIconW(2, ctypes.byref(data))  # NIM_DELETE
        return True
    finally:
        user.DestroyWindow(window)
        if icon:
            user.DestroyIcon(icon)
