Speeds up the fans of an Acer Nitro 5 when it gets hot, and can colour its keyboard by temperature. It cannot change a performance mode or a GPU clock.

**Not yet tested on an Acer laptop.** Follow [First run](https://github.com/ScutiDeviceUtilities/AcerFanController/blob/main/docs/manual.md#first-run) step by step before you rely on it.

## Before you install
1. In NitroSense choose the default mode and normal GPU clocks.
2. Uninstall NitroSense, or stop it from starting. Two fan programs would fight over the fans.
3. Restart Windows.

## Install
Run `AcerFanController-Setup.exe` as administrator. The fan engine then starts with Windows. When the app is already installed, Setup offers to update, repair, move or uninstall it.

## Portable
1. Unpack `AcerFanController-Portable.zip` to a place of your own, for example Documents.
2. Run `Start.bat`. It asks for an administrator to start the fan engine. After a restart of Windows, run it again.
3. Run `Stop fan engine.bat` before you move or delete the folder. Settings stay in Windows, not in the folder.

The files are not code-signed, so SmartScreen may warn. To check a download, compare its SHA256 with the `.sha256` file of the same name.
