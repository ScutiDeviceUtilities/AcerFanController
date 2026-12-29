"""The NitroSense key, heard as raw input so it works while another program is in front."""

from __future__ import annotations

import ctypes
import logging
import time
from collections.abc import Callable
from ctypes import wintypes
from pathlib import PureWindowsPath

from PySide6.QtCore import QByteArray, QTimer, Signal
from PySide6.QtWidgets import QWidget

WM_INPUT = 0x00FF
RID_INPUT = 0x10000003
RIDEV_INPUTSINK = 0x100
KEYBOARD = (1, 6)  # HID usage page and usage
RIM_TYPEKEYBOARD = 1
KEY_UP, EXTENDED = 1, 2
NITRO_SCAN, NITRO_VK = 0x75, 0xFF  # seen on a Nitro AN515-58; Windows has no name for the key
RIVAL = "nitrosense.exe"  # opens on the same key: a splash after 0.3 s, its window after 3 s or more
WATCH_S, WATCH_EVERY_MS = 15, 50
REPEAT_S = 1.2  # Windows waits up to 1 s before a held key repeats
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

log = logging.getLogger(__name__)


class _Device(ctypes.Structure):
    _fields_ = [
        ("usage_page", wintypes.USHORT),
        ("usage", wintypes.USHORT),
        ("flags", wintypes.DWORD),
        ("window", wintypes.HWND),
    ]


class _Header(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("size", wintypes.DWORD),
        ("device", wintypes.HANDLE),
        ("wparam", wintypes.WPARAM),
    ]


class _Keyboard(ctypes.Structure):
    _fields_ = [
        ("scan", wintypes.USHORT),
        ("flags", wintypes.USHORT),
        ("reserved", wintypes.USHORT),
        ("vk", wintypes.USHORT),
        ("message", wintypes.UINT),
        ("extra", wintypes.ULONG),
    ]


class _Input(ctypes.Structure):
    _fields_ = [("header", _Header), ("keyboard", _Keyboard)]


_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.RegisterRawInputDevices.argtypes = [ctypes.POINTER(_Device), wintypes.UINT, wintypes.UINT]
_user32.GetRawInputData.argtypes = [
    wintypes.LPARAM, wintypes.UINT, wintypes.LPVOID, ctypes.POINTER(wintypes.UINT), wintypes.UINT,
]

_user32.GetForegroundWindow.restype = wintypes.HWND
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
]


def front_window() -> tuple[int, str]:
    """The window in front and the file name of its program, in lower case."""
    window = _user32.GetForegroundWindow() or 0
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
    process = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not process:
        return window, ""
    path = ctypes.create_unicode_buffer(1024)
    size = wintypes.DWORD(len(path))
    _kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size))
    _kernel32.CloseHandle(process)
    return window, PureWindowsPath(path.value).name.lower()


def allow_foreground() -> None:
    """Only the program with the last input may open its window in front: send a mouse event that does nothing."""
    _user32.mouse_event(0, 0, 0, 0, 0)


def is_nitro_key(scan: int, flags: int, vk: int) -> bool:
    return scan == NITRO_SCAN and vk == NITRO_VK and bool(flags & EXTENDED)


class NitroKey(QWidget):
    """A window that is never shown: Windows sends raw input to a window."""

    heard = Signal()  # every press, also when the key may not open the window
    pressed = Signal()  # also sent again when NitroSense came in front after a press
    dismissed = Signal()  # a press while the app's window is in use

    def __init__(
        self,
        wanted: Callable[[], bool] = lambda: True,
        in_use: Callable[[], bool] = lambda: False,
        front: Callable[[], tuple[int, str]] = front_window,
    ) -> None:
        super().__init__()
        self._wanted = wanted
        self._in_use = in_use
        self._front = front
        self._passed: set[int] = set()
        self._until = 0.0
        self._down_at: float | None = None
        self._watch = QTimer(self)
        self._watch.setInterval(WATCH_EVERY_MS)
        self._watch.timeout.connect(self._stay_in_front)

    def listen(self) -> bool:
        device = _Device(*KEYBOARD, RIDEV_INPUTSINK, int(self.winId()))
        if _user32.RegisterRawInputDevices(ctypes.byref(device), 1, ctypes.sizeof(_Device)):
            return True
        log.warning("The NitroSense key cannot be used: Windows error %s", ctypes.get_last_error())
        return False

    def nativeEvent(self, kind: QByteArray | bytes | bytearray | memoryview, message: int) -> object:
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == WM_INPUT:
            self._read(msg.lParam)
        return False, 0

    def _key(self, up: bool) -> None:
        now = time.monotonic()
        before, self._down_at = self._down_at, None if up else now
        # The time limit is for a release that Windows did not report, as on the lock screen.
        held = before is not None and now - before < REPEAT_S
        if not up and not held:
            self._press()

    def _press(self) -> None:
        self.heard.emit()
        if not self._wanted():
            return
        if self._in_use():
            self._watch.stop()
            self.dismissed.emit()
            return
        self._passed.clear()
        self._until = time.monotonic() + WATCH_S
        self._watch.start()
        self._come_forward()

    def _come_forward(self) -> None:
        allow_foreground()
        self.pressed.emit()

    def _stay_in_front(self) -> None:
        if time.monotonic() > self._until or not self._wanted():
            self._watch.stop()
            return
        window, program = self._front()
        # Once per window: when it comes back after that, the user chose it.
        if program == RIVAL and window not in self._passed:
            self._passed.add(window)
            self._come_forward()

    def _read(self, handle: int) -> None:
        data = _Input()
        size = wintypes.UINT(ctypes.sizeof(data))
        got = _user32.GetRawInputData(
            handle, RID_INPUT, ctypes.byref(data), ctypes.byref(size), ctypes.sizeof(_Header)
        )
        if got != ctypes.sizeof(data) or data.header.type != RIM_TYPEKEYBOARD:
            return
        key = data.keyboard
        if is_nitro_key(key.scan, key.flags, key.vk):
            self._key(bool(key.flags & KEY_UP))
