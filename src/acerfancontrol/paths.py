"""Shared filesystem locations: bundled assets and the config file."""

from __future__ import annotations

import os
from pathlib import Path

APP_DIR_NAME = "AcerFanController"


def assets_dir() -> Path:
    return Path(__file__).parent / "assets"


def config_path() -> Path:
    # The engine runs as SYSTEM, whose home folder is the systemprofile, not the
    # signed-in user's. ProgramData is the same for every account. An engine
    # started by hand for development can't write there, so it keeps its own copy.
    if os.environ.get("ACERFANCONTROL_SKIP_ELEVATION") == "1":
        return _dev_config_path()
    base = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    return base / APP_DIR_NAME / "config.json"


def _dev_config_path() -> Path:
    return Path.home() / "AppData" / "Roaming" / APP_DIR_NAME / "config.json"
