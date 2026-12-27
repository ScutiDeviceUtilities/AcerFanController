# Technical

Two programs. `AcerFanEngine.exe` runs as SYSTEM and sets the fans. `AcerFanController.exe` is the window, tray icon and
MCP server, with normal rights. They talk over the local pipe `AcerFanController`.

```
src/acerfancontrol/
  hardware/protocol.py  number format of the firmware calls, and the list of allowed calls
  hardware/wbem.py      Windows Management Instrumentation (WMI) through ctypes
  hardware/wmi.py       the only place that calls the firmware
  hardware/fans.py      finds, reads and sets the fans, hands them back
  hardware/keyboard.py  sets the keyboard colour
  engine/               loop, commands, pipe server, heat guard, keyboard light (no Qt)
  curve.py              temperature to extra speed
  agents/               MCP server (same files as in TapoControl and AsusFanController)
  web/, tray.py, main.py, ...  the window program
frontend/               the pages (Vue, TypeScript, Vite), from ConsoleTemplate
```

The facts about the firmware and their sources are in `.agents/plans/fan-controller-spec.md`, section 2.

## Data

| What | Where |
|---|---|
| Presets, curve, mode, keyboard light and engine log | `%ProgramData%\AcerFanController` (users may only read it) |
| Theme, MCP switches, window log | `%LOCALAPPDATA%\AcerFanController` |
| Start with Windows | `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, value `AcerFanController` |
| MCP key | Windows Credential Manager, `Acer Fan Controller MCP` |
| Engine | scheduled task `AcerFanEngine`, portable `AcerFanEnginePortable` |

## Develop

```bash
uv sync
cd frontend && pnpm install && pnpm build && cd ..
uv run run.py
```

`pnpm dev` in `frontend/` serves the pages at http://localhost:26515 with sample data. `?demo=missing`, `starting` and
`hot` show the other states.

Tests: `uv run python -m pytest`, and `pnpm test` in `frontend/`. They use a fake firmware.

## Build

`build.bat` makes the pages, both programs, `dist\AcerFanController-Portable.zip` and `dist\AcerFanController-Setup.exe`.
A pushed version tag runs the Release workflow. The version is in `pyproject.toml` and `installer.iss`.
`installer_existing.iss` (update, repair, move, uninstall, one Setup at a time) and `installer_engine.iss` (safe folder, users)
are parts of `installer.iss`.
The build puts `pyproject.toml` beside the pages, and `web/updates.py` compares its version with the newest release on GitHub.
