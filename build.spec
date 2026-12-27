# PyInstaller spec: two programs in one folder, dist/AcerFanController, wrapped into an installer by installer.iss.
#   AcerFanController.exe  the window, with the user's own rights
#   AcerFanEngine.exe      runs as SYSTEM, so it holds no Qt and no pywin32 (see hardware/wbem.py)
# Build with: pyinstaller build.spec
import os

from PyInstaller.utils.hooks import collect_submodules, copy_metadata

ICON = "src/acerfancontrol/assets/fan.ico"
NOT_IN_ENGINE = ("pyside6", "shiboken6", "qt6", "win32com", "pythoncom", "pywintypes")

# build.ps1 makes the pages first; without them the window stays empty.
if not os.path.isfile("frontend/dist/index.html"):
    raise SystemExit("frontend/dist is missing. Run: pnpm build (in frontend)")

window = Analysis(
    ["run.py"],
    pathex=["src"],
    datas=[("src/acerfancontrol/assets/fan.png", "acerfancontrol/assets"), ("frontend/dist", "frontend/dist"),
           ("pyproject.toml", ".")]
    + copy_metadata("mcp"),
    hiddenimports=collect_submodules("keyring.backends") + collect_submodules("win32ctypes"),
)
# The log module of Python asks for the last two, for the Windows event log. The engine does not use it.
NOT_NEEDED = ["PySide6", "shiboken6", "win32evtlog", "win32evtlogutil"]
engine = Analysis(["src/acerfancontrol/engine/__main__.py"], pathex=["src"], excludes=NOT_NEEDED)

found = [
    name for part in (engine.pure, engine.binaries, engine.datas) for name, *_ in part
    if any(word in name.lower() for word in NOT_IN_ENGINE)
]
if found:
    raise SystemExit(f"The engine must not hold these files: {found[:5]}")


def program(analysis, name):
    return EXE(PYZ(analysis.pure), analysis.scripts, [], exclude_binaries=True, name=name, upx=False, console=False, icon=ICON)


COLLECT(
    program(window, "AcerFanController"),
    window.binaries,
    window.datas,
    program(engine, "AcerFanEngine"),
    engine.binaries,
    engine.datas,
    name="AcerFanController",
    upx=False,
)
