"""The NitroSense key, heard as raw input so it works while another program is in front."""

from __future__ import annotations

import ctypes
import logging
from ctypes import wintypes

from PySide6.QtCore import QByteArray, Signal
from PySide6.QtWidgets import QWidget

WM_INPUT = 0x00FF
RID_INPUT = 0x10000003
RIDEV_INPUTSINK = 0x100
KEYBOARD = (1, 6)  # HID usage page and usage
RIM_TYPEKEYBOARD = 1
KEY_UP, EXTENDED = 1, 2
NITRO_SCAN, NITRO_VK = 0x75, 0xFF  # seen on a Nitro AN515-58; Windows has no name for the key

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


def allow_foreground() -> None:
    """Only the program with the last input may open its window in front: send a mouse event that does nothing."""
    _user32.mouse_event(0, 0, 0, 0, 0)


def is_nitro_press(scan: int, flags: int, vk: int) -> bool:
    return scan == NITRO_SCAN and vk == NITRO_VK and bool(flags & EXTENDED) and not flags & KEY_UP


class NitroKey(QWidget):
    """A window that is never shown: Windows sends raw input to a window."""

    pressed = Signal()

    def listen(self) -> bool:
        device = _Device(*KEYBOARD, RIDEV_INPUTSINK, int(self.winId()))
        if _user32.RegisterRawInputDevices(ctypes.byref(device), 1, ctypes.sizeof(_Device)):
            return True
        log.warning("The NitroSense key cannot be used: Windows error %s", ctypes.get_last_error())
        return False

    def nativeEvent(self, kind: QByteArray | bytes | bytearray | memoryview, message: int) -> object:
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == WM_INPUT and self._is_press(msg.lParam):
            allow_foreground()
            self.pressed.emit()
        return False, 0

    def _is_press(self, handle: int) -> bool:
        data = _Input()
        size = wintypes.UINT(ctypes.sizeof(data))
        got = _user32.GetRawInputData(
            handle, RID_INPUT, ctypes.byref(data), ctypes.byref(size), ctypes.sizeof(_Header)
        )
        if got != ctypes.sizeof(data) or data.header.type != RIM_TYPEKEYBOARD:
            return False
        key = data.keyboard
        return is_nitro_press(key.scan, key.flags, key.vk)
