Acer Fan Controller, portable version

1. Turn NitroSense off: choose its default mode and normal GPU clocks, then
   close or uninstall it. Two fan programs would fight over the fans.
2. Unpack the whole folder to a place of your own, for example Documents.
3. Run Start.bat. Windows asks for an administrator, because only Windows
   itself may talk to the laptop's firmware. The window opens.

The fan engine keeps running when you quit the window. Run "Stop fan engine.bat"
to give the fans back to Acer's firmware, and always before you move or delete
this folder. Never end the engine in Task Manager.

Nothing starts by itself after a restart of Windows: run Start.bat again. The
switch "Start with Windows" in Settings opens only the window, not the engine.
For an engine that starts with Windows, use the installer.

Presets, curve and log are in %ProgramData%\AcerFanController, window settings
in %LOCALAPPDATA%\AcerFanController. The key for AI agents, if you made one, is
in Windows Credential Manager.
