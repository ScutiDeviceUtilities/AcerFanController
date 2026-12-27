"""The WMI calls, tried on harmless classes that every Windows has."""
import ctypes
import winreg

import pytest

from acerfancontrol.hardware import wbem, wmi
from acerfancontrol.hardware.protocol import FanControlError

VERSION_KEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"


def test_a_real_method_call():
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, VERSION_KEY) as key:
        expected = winreg.QueryValueEx(key, "CurrentBuild")[0]
    services = wbem.connect(r"root\cimv2")
    registry = services.class_named("StdRegProv")
    for _ in range(50):  # often enough to show a wrong release
        # The first input is a 32-bit number with its highest bit set.
        answer = services.run("StdRegProv", registry, "GetStringValue", [0x80000002, VERSION_KEY, "CurrentBuild"])
        assert answer == {"ReturnValue": 0, "sValue": expected}


def test_windows_takes_a_list_of_bytes():
    inputs = wbem.connect(r"root\cimv2").class_named("StdRegProv").inputs_of("SetBinaryValue")
    kind = {name: kind for name, _, kind in inputs.fields()}["uValue"]
    for _ in range(50):
        inputs.put("uValue", wbem.to_wmi(bytes([0, 1, 255, 0]), kind))
    text, get_object_text = ctypes.c_void_p(), 13
    assert inputs.call(get_object_text, ctypes.c_long(0), ctypes.cast(ctypes.byref(text), ctypes.c_void_p)) == 0
    assert "uValue = {0, 1, 255, 0};" in ctypes.wstring_at(text.value)


def test_a_real_instance():
    system = wbem.connect(r"root\cimv2").first_instance("Win32_OperatingSystem")
    assert "Win32_OperatingSystem" in system.get("__PATH") and int(system.get("FreePhysicalMemory")) > 0


def test_windows_errors_are_told():
    with pytest.raises(wbem.WbemError, match="0x8004100E"):
        wbem.connect(r"root\nothing")


def test_numbers():
    assert wbem.to_wmi(0x410009, 21) == "4259849"
    assert (wbem.to_wmi(b"\x01\xff\x00\x00", 21), wbem.to_wmi(b"\x01\x02", 0x2011)) == ("65281", b"\x01\x02")
    assert (wbem.to_wmi(0x0A01, 19), wbem.to_wmi(0xFFFFFFFF, 19)) == (0x0A01, -1)
    assert wmi.number({"gmOutput": "9261023232", "ReturnValue": 0}) == 0x228000000
    assert wmi.number({"gmOutput": -1, "gmReturn": 5}) == 0xFFFFFFFF
    assert wmi.number({"Other": 7}) == 7
    for useless in ({}, {"ReturnValue": 0}, {"gmOutput": None}, {"a": 1, "b": 2}):
        with pytest.raises(FanControlError):
            wmi.number(useless)


def test_forbidden_calls_never_reach_windows(monkeypatch):
    monkeypatch.setattr(wmi.AcerWmi, "_find", lambda _self: pytest.fail("reached Windows"))
    for method, value in (("SetGamingMiscSetting", 0x040B), ("GetGamingMiscSetting", 5), ("SetGamingFanTable", 3)):
        with pytest.raises(ValueError, match="not allowed"):
            wmi.AcerWmi().call(method, value)


def test_a_pc_without_acer_firmware_says_so(monkeypatch):
    monkeypatch.setattr(wmi, "CLASS", "NoSuchClassAnywhere")
    with pytest.raises(FanControlError, match="no Acer|refused access"):
        wmi.AcerWmi().call("GetGamingSysInfo", 0)
