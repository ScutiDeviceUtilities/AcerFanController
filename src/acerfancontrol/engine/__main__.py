"""The fan engine program: `python -m acerfancontrol.engine [--stop]`."""

from __future__ import annotations

import ctypes
import logging
import os
import signal
import sys
import threading
import time
from ctypes import wintypes
from functools import partial

from acerfancontrol.engine.commands import handle_line
from acerfancontrol.engine.engine import FanEngine
from acerfancontrol.engine.pipe_server import PipeServer
from acerfancontrol.engine.win_pipe import ERROR_FILE_NOT_FOUND, kernel32, open_client_pipe
from acerfancontrol.engine.wire import PIPE_NAME, encode_line
from acerfancontrol.hardware.fans import AcerFans
from acerfancontrol.hardware.keyboard import AcerKeyboard
from acerfancontrol.hardware.wmi import AcerWmi
from acerfancontrol.logging_setup import setup_logging
from acerfancontrol.paths import config_path

log = logging.getLogger("acerfancontrol.engine")

STOP_TIMEOUT_S = 10.0
# Longer than the longest poll interval, during which the engine rests.
STALL_S = 30

EXIT_FAILED = 1
EXIT_ALREADY_RUNNING = 2
EXIT_STALLED = 3

_SYNCHRONIZE = 0x00100000
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _watch(engine: FanEngine) -> None:
    """End the program when a firmware call never returns. The engine thread can't be
    interrupted; the next start of the program hands the fans back first."""
    beats, still_s = engine.beats, 0
    while still_s < STALL_S:
        time.sleep(1)  # counted in ticks, so sleep of the PC does not look like a stall
        still_s = still_s + 1 if engine.beats == beats else 0
        beats = engine.beats
    log.critical("Acer's firmware does not answer; ending so the engine can start again")
    os._exit(EXIT_STALLED)


def run_engine() -> int:
    try:
        server = PipeServer()  # also the lock against a second engine: taken before any firmware call
    except OSError as exc:
        print(f"The fan engine is already running, or its pipe can't be made: {exc}", file=sys.stderr)
        return EXIT_ALREADY_RUNNING

    path = config_path()
    setup_logging(path.parent / "engine.log")
    firmware = AcerWmi()
    fans = AcerFans(firmware)
    engine = FanEngine(fans, AcerKeyboard(firmware), path, server.broadcast)
    try:
        signal.signal(signal.SIGBREAK, signal.default_int_handler)
        threading.Thread(target=_watch, args=(engine,), name="watchdog", daemon=True).start()
        server.start(partial(handle_line, engine))
        engine.run()
        return 0
    except KeyboardInterrupt:
        return 0
    except Exception:  # noqa: BLE001 - last stop; the fans were handed back by run()
        log.exception("Engine ended with an error")
        return EXIT_FAILED
    finally:
        fans.close()
        server.close()  # last, so a new engine can't start before the fans are handed back


def _open_server_process(pipe_handle: int) -> int | None:
    pid = wintypes.DWORD()
    if not kernel32.GetNamedPipeServerProcessId(wintypes.HANDLE(pipe_handle), ctypes.byref(pid)):
        return None
    kernel32.OpenProcess.restype = wintypes.HANDLE
    return kernel32.OpenProcess(_SYNCHRONIZE | _PROCESS_QUERY_LIMITED_INFORMATION, False, pid)


def _wait_for_exit(process: int, deadline: float) -> int:
    handle = wintypes.HANDLE(process)
    left_ms = max(0, int((deadline - time.monotonic()) * 1000))
    code = wintypes.DWORD()
    if kernel32.WaitForSingleObject(handle, left_ms) != 0:
        return EXIT_FAILED
    if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != 0:
        return EXIT_FAILED
    return 0


def _wait_for_pipe_gone(name: str, deadline: float) -> int:
    while time.monotonic() < deadline:
        if not kernel32.WaitNamedPipeW(rf"\\.\pipe\{name}", 1) and ctypes.get_last_error() == ERROR_FILE_NOT_FOUND:
            return 0
        time.sleep(0.1)
    return EXIT_FAILED


def stop_engine(name: str = PIPE_NAME, timeout_s: float = STOP_TIMEOUT_S) -> int:
    """0 when no engine runs any more and it handed the fans back."""
    deadline = time.monotonic() + timeout_s
    try:
        pipe = open_client_pipe(name, timeout_s)
    except FileNotFoundError:
        return 0
    except OSError as exc:
        print(f"Could not reach the fan engine: {exc}", file=sys.stderr)
        return EXIT_FAILED
    process = _open_server_process(pipe.handle)
    try:
        pipe.write(encode_line({"id": 1, "method": "stop", "args": {}}), 2000)
    except OSError as exc:
        print(f"Could not reach the fan engine: {exc}", file=sys.stderr)
        return EXIT_FAILED
    if process:
        return _wait_for_exit(process, deadline)
    # Without admin rights the process can't be watched, only its pipe.
    pipe.close()
    return _wait_for_pipe_gone(name, deadline)


def main() -> int:
    return stop_engine() if "--stop" in sys.argv[1:] else run_engine()


if __name__ == "__main__":
    sys.exit(main())
