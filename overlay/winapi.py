"""Windows input hooks for the overlay's own hotkeys.

ToS note: these hooks only *observe* keyboard/mouse input. Nothing here sends input to
the game. The one thing they do besides observing is swallow Alt+mouse-wheel while
PoE2 is the foreground window, so scrolling the overlay's history doesn't also reach
the game.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from typing import Callable

if sys.platform != "win32":  # pragma: no cover
    raise ImportError("overlay.winapi is Windows-only")

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wintypes.UINT]
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE

WH_KEYBOARD_LL, WH_MOUSE_LL = 13, 14
WM_KEYDOWN, WM_SYSKEYDOWN, WM_MOUSEWHEEL = 0x0100, 0x0104, 0x020A
VK_CONTROL, VK_MENU = 0x11, 0x12
VK_LMENU, VK_RMENU, VK_RCONTROL = 0xA4, 0xA5, 0xA1
HWND_TOPMOST = wintypes.HWND(-1)
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x1, 0x2, 0x10

GAME_TITLE = "Path of Exile 2"
GAME_CLASS = "POEWindowClass"     # the game's window class: an Explorer window on a folder
                                  # called "Path of Exile 2" has the same title, not this class


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


def _down(vk: int) -> bool:
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def is_hotkey_combo(ctrl: bool, left_alt: bool, right_alt: bool, right_ctrl: bool) -> bool:
    """Ctrl+Alt, but not AltGr. Windows reports AltGr as Left Ctrl + Right Alt, and on many
    layouts AltGr+letter types a character (German AltGr+Q = @, Polish AltGr+S = ś), so
    Right Alt only counts together with Right Ctrl."""
    if not ctrl:
        return False
    return left_alt or (right_alt and right_ctrl)


def foreground_title() -> str:
    hwnd = user32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, buf, 256)
    return buf.value


user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]


def window_class(hwnd) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND


kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = wintypes.HANDLE
ERROR_ALREADY_EXISTS = 183
APP_MUTEX = "PathOfSpeed2_SingleInstance"   # also named in packaging/installer.iss (AppMutex)


def claim_single_instance(name: str = APP_MUTEX):
    """Returns a handle to keep for the app's lifetime, or None if another copy runs."""
    h = kernel32.CreateMutexW(None, False, name)
    if h and ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(h)
        return None
    return h


kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


def game_running() -> bool:
    """True while a Path of Exile 2 window exists (also when minimised). A read-only lookup."""
    return bool(user32.FindWindowW(GAME_CLASS, GAME_TITLE))


user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
kernel32.GetCurrentProcessId.restype = wintypes.DWORD


def own_window_focused() -> bool:
    """True when the window in front is one of ours (settings, move panel)."""
    pid = wintypes.DWORD()
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return False
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value == kernel32.GetCurrentProcessId()


def game_focused() -> bool:
    hwnd = user32.GetForegroundWindow()
    return bool(hwnd) and foreground_title() == GAME_TITLE and window_class(hwnd) == GAME_CLASS


def keep_topmost(hwnd: int) -> None:
    user32.SetWindowPos(wintypes.HWND(hwnd), HWND_TOPMOST, 0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)


class Hooks:
    """Low-level hooks. Callbacks run on the thread that called install() (the Qt GUI
    thread, whose event loop pumps the hook messages), so they must return quickly."""

    def __init__(self, on_hotkey: Callable[[str], None], on_scroll: Callable[[int], None],
                 hotkeys: dict[int, str], scroll_enabled: Callable[[], bool],
                 active: Callable[[], bool] = lambda: True) -> None:
        self.on_hotkey, self.on_scroll = on_hotkey, on_scroll
        self.active = active              # False while dormant: every key passes straight through
        self.hotkeys = hotkeys            # virtual key -> name, used with Ctrl+Alt
        self.scroll_enabled = scroll_enabled
        self._kb = self._ms = None
        # keep references so the callbacks aren't garbage collected
        self._kb_proc = HOOKPROC(self._keyboard)
        self._ms_proc = HOOKPROC(self._mouse)

    def install(self) -> None:
        hmod = kernel32.GetModuleHandleW(None)
        self._kb = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._kb_proc, hmod, 0)
        self._ms = user32.SetWindowsHookExW(WH_MOUSE_LL, self._ms_proc, hmod, 0)
        if not self._kb or not self._ms:
            raise OSError(ctypes.get_last_error(), "SetWindowsHookExW failed")

    def uninstall(self) -> None:
        for h in (self._kb, self._ms):
            if h:
                user32.UnhookWindowsHookEx(h)
        self._kb = self._ms = None

    def _keyboard(self, code: int, wparam: int, lparam: int) -> int:
        if code == 0 and wparam in (WM_KEYDOWN, WM_SYSKEYDOWN):
            kb = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            name = self.hotkeys.get(kb.vkCode)
            if name and is_hotkey_combo(_down(VK_CONTROL), _down(VK_LMENU), _down(VK_RMENU),
                                        _down(VK_RCONTROL)) and self.active():
                try:
                    self.on_hotkey(name)
                except Exception as e:  # never let an exception escape a hook
                    print("hotkey error:", e, file=sys.stderr)
                return 1  # swallow our own hotkey
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def _mouse(self, code: int, wparam: int, lparam: int) -> int:
        if code == 0 and wparam == WM_MOUSEWHEEL and _down(VK_MENU):
            try:
                if self.scroll_enabled():
                    ms = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                    delta = ctypes.c_short(ms.mouseData >> 16).value  # +120 = wheel up
                    self.on_scroll(delta)
                    return 1  # don't pass Alt+wheel to the game
            except Exception as e:
                print("scroll error:", e, file=sys.stderr)
        return user32.CallNextHookEx(None, code, wparam, lparam)
