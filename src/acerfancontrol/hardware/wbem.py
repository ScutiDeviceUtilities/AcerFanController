"""Windows Management Instrumentation through plain COM calls.

No pywin32: it loads its `win32com` part by itself, which runs generated code from the temp folder, where any user could
plant files for this SYSTEM program.
"""

from __future__ import annotations

import ctypes
import uuid
from ctypes import POINTER, byref, c_long, c_ulong, c_ushort, c_void_p, c_wchar_p
from typing import Any, Iterator

_ole32 = ctypes.WinDLL("ole32")
_oleaut32 = ctypes.WinDLL("oleaut32")
_oleaut32.SysAllocString.restype = c_void_p
_oleaut32.SysAllocString.argtypes = [c_wchar_p]
_oleaut32.SysFreeString.argtypes = [c_void_p]
_oleaut32.SafeArrayCreateVector.restype = c_void_p
_oleaut32.SafeArrayCreateVector.argtypes = [c_ushort, c_long, c_ulong]
_oleaut32.SafeArrayAccessData.argtypes = [c_void_p, c_void_p]
_oleaut32.SafeArrayUnaccessData.argtypes = [c_void_p]

_LOCATOR_CLASS = uuid.UUID("4590f811-1d3a-11d0-891f-00aa004b2e24")
_LOCATOR = uuid.UUID("dc12a687-737f-11cf-884d-00aa004b2e24")
_CLSCTX_INPROC_SERVER = 1
_CHANGED_MODE = -2147417850  # the thread already uses COM in another mode, which works too

# Places in the function tables of wbemcli.h.
_RELEASE = 2
_CONNECT_SERVER = 3
_GET_OBJECT, _CREATE_INSTANCE_ENUM, _EXEC_METHOD = 6, 18, 24
_ENUM_NEXT = 4
_GET, _PUT, _BEGIN_ENUMERATION, _NEXT, _SPAWN_INSTANCE, _GET_METHOD = 4, 5, 8, 9, 15, 19

_NON_SYSTEM_ONLY = 0x40
_NO_MORE_DATA = 0x40005
_WAIT_FOREVER = -1

_VT_I2, _VT_I4, _VT_BSTR, _VT_BOOL, _VT_UI1 = 2, 3, 8, 11, 17
_CIM_UINT64 = 21
_ARRAY = 0x2000  # with a type: a list of it, in both VT_ and CIM_ numbers

ACCESS_DENIED = frozenset({-2147217405, -2147024891})  # WBEM_E_ACCESS_DENIED, E_ACCESSDENIED


class WbemError(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"Windows error 0x{code & 0xFFFFFFFF:08X}")
        self.code = code


class _Value(ctypes.Union):
    _fields_ = [("long", c_long), ("short", ctypes.c_short), ("byte", ctypes.c_ubyte), ("text", c_void_p),
                ("room", c_void_p * 2)]


class _Variant(ctypes.Structure):
    _fields_ = [("kind", c_ushort), ("reserved", c_ushort * 3), ("value", _Value)]

    def read(self) -> int | str | None:
        if self.kind == _VT_BSTR:
            return ctypes.wstring_at(self.value.text) if self.value.text else ""
        if self.kind in (_VT_I2, _VT_BOOL):
            return int(self.value.short)
        if self.kind == _VT_I4:
            return int(self.value.long)
        return int(self.value.byte) if self.kind == _VT_UI1 else None


def _check(code: int) -> int:
    if code < 0:
        raise WbemError(code)
    return code


class _Text:
    """A text in the form COM takes, freed at the end of the block."""

    def __init__(self, text: str) -> None:
        self._text = text

    def __enter__(self) -> c_void_p:
        self._pointer = c_void_p(_oleaut32.SysAllocString(self._text))
        return self._pointer

    def __exit__(self, *_: object) -> None:
        _oleaut32.SysFreeString(self._pointer)


class _ComObject:
    def __init__(self, pointer: c_void_p) -> None:
        self.pointer = pointer

    def __del__(self) -> None:
        if self.pointer:
            self.call(_RELEASE)

    def call(self, place: int, *args: Any) -> int:
        """Every argument must be a ctypes value, so none is cut to 32 bits."""
        table = ctypes.cast(self.pointer, POINTER(POINTER(c_void_p))).contents
        function = ctypes.WINFUNCTYPE(c_long, c_void_p, *map(type, args))(table[place] or 0)
        return function(self.pointer, *args)


def _pointer_to(target: Any) -> c_void_p:
    return ctypes.cast(byref(target), c_void_p)


class WbemObject(_ComObject):
    def get(self, name: str) -> int | str | None:
        value = _Variant()
        _check(self.call(_GET, c_wchar_p(name), c_long(0), _pointer_to(value), c_void_p(), c_void_p()))
        return _taken(value)

    def put(self, name: str, value: int | str | bytes) -> None:
        variant = _Variant()
        if isinstance(value, str):
            variant.kind, variant.value.text = _VT_BSTR, _oleaut32.SysAllocString(value)
        elif isinstance(value, bytes):
            variant.kind, variant.value.text = _ARRAY | _VT_UI1, _byte_array(value)
        else:
            variant.kind, variant.value.long = _VT_I4, value
        try:
            _check(self.call(_PUT, c_wchar_p(name), c_long(0), _pointer_to(variant), c_long(0)))
        finally:
            _oleaut32.VariantClear(byref(variant))

    def fields(self) -> Iterator[tuple[str, int | str | None, int]]:
        """Name, value and WMI type."""
        _check(self.call(_BEGIN_ENUMERATION, c_long(_NON_SYSTEM_ONLY)))
        while True:
            name, value, kind = c_void_p(), _Variant(), c_long()
            code = self.call(_NEXT, c_long(0), _pointer_to(name), _pointer_to(value), _pointer_to(kind), c_void_p())
            if _check(code) == _NO_MORE_DATA:
                return
            text = ctypes.wstring_at(name.value or 0)
            _oleaut32.SysFreeString(name)
            yield text, _taken(value), kind.value

    def inputs_of(self, method: str) -> WbemObject:
        """An empty set of inputs for a method of this class."""
        definition, inputs = c_void_p(), c_void_p()
        _check(self.call(_GET_METHOD, c_wchar_p(method), c_long(0), _pointer_to(definition), c_void_p()))
        _check(WbemObject(definition).call(_SPAWN_INSTANCE, c_long(0), _pointer_to(inputs)))
        return WbemObject(inputs)


def _byte_array(data: bytes) -> int:
    """A COM list of bytes, freed with the variant that holds it."""
    array, start = _oleaut32.SafeArrayCreateVector(_VT_UI1, 0, len(data)), c_void_p()
    if not array:
        raise MemoryError
    _check(_oleaut32.SafeArrayAccessData(array, byref(start)))
    ctypes.memmove(start, data, len(data))
    _oleaut32.SafeArrayUnaccessData(array)
    return array


def _taken(variant: _Variant) -> int | str | None:
    try:
        return variant.read()
    finally:
        _oleaut32.VariantClear(byref(variant))


class WbemServices(_ComObject):
    """One namespace of WMI."""

    def class_named(self, name: str) -> WbemObject:
        found = c_void_p()
        with _Text(name) as path:
            _check(self.call(_GET_OBJECT, path, c_long(0), c_void_p(), _pointer_to(found), c_void_p()))
        return WbemObject(found)

    def first_instance(self, name: str) -> WbemObject | None:
        pointer, found, count = c_void_p(), c_void_p(), c_ulong()
        with _Text(name) as path:
            _check(self.call(_CREATE_INSTANCE_ENUM, path, c_long(0), c_void_p(), _pointer_to(pointer)))
        instances = _ComObject(pointer)
        _protect(pointer)
        _check(instances.call(_ENUM_NEXT, c_long(_WAIT_FOREVER), c_ulong(1), _pointer_to(found), _pointer_to(count)))
        return WbemObject(found) if count.value else None

    def run(self, path: str, definition: WbemObject, method: str, values: list[int | str | bytes]) -> dict[str, Any]:
        """`values` go to the inputs in the order Windows lists them. Returns the outputs by name."""
        inputs, answer = definition.inputs_of(method), c_void_p()
        for (name, _, kind), value in zip(list(inputs.fields()), values, strict=True):
            inputs.put(name, to_wmi(value, kind))
        with _Text(path) as target, _Text(method) as called:
            code = self.call(_EXEC_METHOD, target, called, c_long(0), c_void_p(), inputs.pointer, _pointer_to(answer),
                             c_void_p())
        _check(code)
        return {name: value for name, value, _ in WbemObject(answer).fields()} if answer else {}


def to_wmi(value: int | str | bytes, kind: int) -> int | str | bytes:
    """WMI takes 64-bit numbers as text and 32-bit ones as signed. Bytes become a number where the model wants one."""
    if isinstance(value, str) or (isinstance(value, bytes) and kind & _ARRAY):
        return value
    if isinstance(value, bytes):
        value = int.from_bytes(value, "little")
    if kind == _CIM_UINT64:
        return str(value)
    return value - (1 << 32) if value >= 1 << 31 else value


def _protect(pointer: c_void_p) -> None:
    """Lets WMI act with our rights, on an encrypted connection."""
    authentication, no_authorization, privacy, impersonate = 10, 0, 6, 3
    _check(_ole32.CoSetProxyBlanket(pointer, authentication, no_authorization, None, privacy, impersonate, None, 0))


def connect(namespace: str) -> WbemServices:
    code = _ole32.CoInitializeEx(None, 0)
    if code != _CHANGED_MODE:
        _check(code)
    locator, services = c_void_p(), c_void_p()
    _check(_ole32.CoCreateInstance(_LOCATOR_CLASS.bytes_le, None, _CLSCTX_INPROC_SERVER, _LOCATOR.bytes_le,
                                   byref(locator)))
    with _Text(namespace) as path:
        _check(_ComObject(locator).call(_CONNECT_SERVER, path, c_void_p(), c_void_p(), c_void_p(), c_long(0),
                                        c_void_p(), c_void_p(), _pointer_to(services)))
    found = WbemServices(services)
    _protect(services)
    return found
