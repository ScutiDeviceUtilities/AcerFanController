# Manual

## Before you install

1. In NitroSense choose the default mode and normal GPU clocks.
2. Uninstall NitroSense, or stop it from starting. Two fan programs would fight over the fans.
3. Restart Windows.

If the bluescreens continue without NitroSense, the overclock was not the only cause. Look at the GPU driver, memory and
heat next.

## Install

Run `AcerFanController-Setup.exe`. It needs an administrator. The fan engine then starts with Windows, also when nobody
opens the window.

- Setup stops on a PC without Acer gaming firmware.
- It asks for the folder. It takes only one that normal users cannot change, because the engine runs with full rights:
  Program Files, or a new folder directly on a drive such as `D:\AcerFanController`.
- It asks who gets the shortcuts: only you, or all users. The engine always works for the whole PC.

Portable: unpack `AcerFanController-Portable.zip` and run `Start.bat`. Nothing starts again after a restart. Run
`Stop fan engine.bat` before you move or delete the folder.

The files are not signed, so SmartScreen may warn.

## Update

Settings, `Check for updates` asks GitHub for the newest version and can open its download page. The app does this only
when you press the button. Installed: run the new Setup and choose Update. The same
Setup can also repair, move the app to another folder, or uninstall. Portable: run `Stop fan engine.bat`, then replace the folder.

## First run

Stay at the laptop, start with it idle, and stop at the first wrong result.

1. Leave the app on Automatic (Default). The Hardware page must show your model, two fans and believable values. Copy the
   report and keep it.
2. Note the RPM of both fans. Under Manual set the CPU fan to +100 %. Only the CPU fan should get faster. Set it back to
   +0 % and do the same with the GPU fan.
3. Choose Automatic (Default). Both fans must slow down within a minute or two.
4. Set both fans to +30 %. If the RPM falls below the numbers you noted, your model uses the percentage as the real speed.
   Choose Automatic (Default) and do not use Manual or the curve: the app needs a change first.
5. Choose Automatic (Override) and start a game. The fans must get faster as the temperature rises.
6. Let the laptop sleep, wake it, and check that the chosen mode still works.
7. Turn on the light on the Keyboard page. All four zones must show the colour of the CPU temperature.
   With `CPU left, GPU right` and a game running, the right half must show the colour of the GPU.
8. Stop the engine as described below. The fans must follow Acer's own control again.

## Fan speed range

The RPM scale on the dial starts and ends at the two speeds under Settings, `Fan speed range`. `Detect` measures them:
Acer's own speed for up to 2 minutes, then full speed for up to 30 seconds. Start it while the laptop is cool and idle,
because Acer's own speed rises with the heat. Your mode comes back at the end. `Stop`, or any change of mode or speed,
ends it early. The range does not limit the fans.

## Keyboard light

The Keyboard page colours the keyboard by the temperature of the CPU or the GPU. It is off at first. Choose one of two:

- **Same as the gauges:** the blended colour that the dial shows at this temperature. Change the colours in Settings.
- **My own colours:** 2 to 8 colours, and where each one starts.

Beside the title, choose what it follows: the CPU, the GPU, or `CPU left, GPU right`. With the last one, the whole
keyboard follows the CPU while the GPU is off.

You can also set the brightness and whether colours fade. It needs a four-zone RGB keyboard.
After you turn it off, the keyboard keeps its last colour.

## NitroSense key

The key opens this app's window while the app runs, also from the tray. Press it again while you use the window to hide
it in the tray. If the window is behind another one, the key brings it to the front. Turn on `Start with Windows` to
have it after every restart. If NitroSense is still installed, the key opens NitroSense too, behind this app's window.
Uninstall NitroSense to stop that; two fan programs should not run together anyway.

Settings, `NitroSense key opens this app` turns this off. The switch shows only on a laptop that has the key. Windows
cannot tell, so the app knows the AN515-58, and any other model after the key was pressed once while the app runs.

## If something is wrong

- Choose Automatic (Default). Acer's firmware then controls the fans.
- To stop the engine: portable, run `Stop fan engine.bat`. Installed, open PowerShell as administrator and run
  (change the path if you chose another folder):

  ```powershell
  Disable-ScheduledTask AcerFanEngine
  ```

  ```powershell
  & "$env:ProgramFiles\AcerFanController\AcerFanEngine.exe" --stop
  ```

- Never end the engine in Task Manager: the fans keep their last setting until it runs again or Windows restarts.
- "This PC has no Acer gaming firmware": the laptop has no interface this app knows.

## AI agents (MCP)

Off at first. The MCP page has a switch for everything, one per category and one per tool. After the first switch only the
reading tools are on. The copied text holds a secret key. Address: `http://127.0.0.1:26516/mcp`.
