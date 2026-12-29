# Acer Fan Controller: design

Date: 2026-12-27. Status: approved and built, not yet tried on an Acer laptop.

## 1. Goal

A Windows app that controls the fans of an Acer Nitro 5 and replaces NitroSense for that one job. It speeds the fans up when the laptop gets hot, and it never overclocks the GPU. It looks and works like ASUS Fan Controller, with the ConsoleTemplate design.

**Done means:**
- the fans follow a temperature curve without the window being open;
- the app cannot change a performance mode, GPU clock or power limit;
- the fans go back to Acer's firmware on a normal stop, a handled error, or lost temperature readings;
- there is an installer and a portable ZIP;
- the checks in section 11 pass on the real Nitro 5.

**Left out:** performance modes, GPU overclock, CoolBoost, keyboard effects other than one still colour, battery settings, automatic updates. OpenSense has these. The NitroSense key opens the window, or hides it in the tray when it is the active window (`nitro_key.py`), unless the user turned it off in Settings. That switch shows only on a known model or after the key was heard once (`nitro_choice.py`).

## 2. What is known about the hardware

Sources: `github.com/archivesteak/opensense` at commit `172ea3b` (developed on a Nitro 5 AN515-57), and the Linux kernel driver `acer-wmi.c`. Both agree on every encoding in 2.1. Nothing has been tested by us.

### 2.1 Interface

Windows exposes the firmware as WMI class `AcerGamingFunction` in `root\WMI`. Calls need administrator rights. No extra driver is needed. Every answer has its status in bits 0-7, and 0 means success.

| Call | Input | Answer |
|---|---|---|
| `GetGamingSysInfo` | `0x00` | bits 24-39: supported sensors, where bit n is sensor n+1 |
| `GetGamingSysInfo` | `0x01 \| sensor << 8` | bits 8-23: the value |
| `SetGamingFanBehavior` | bits 0-15: fans; bits 16-17: CPU mode; bits 22-23: GPU mode | status |
| `GetGamingFanBehavior` | fan bits | bits 8-9: CPU mode; bits 14-15: GPU mode |
| `SetGamingFanSpeed` | `fan id \| percent << 8` | status |
| `GetGamingMiscSetting` | `0x0B` | bits 8-15: performance mode (read only here) |

- Sensors: 1 CPU temperature, 2 CPU fan RPM, 6 GPU fan RPM, 10 GPU temperature.
- Fans: CPU is behaviour bit 0 and speed id 1. GPU is behaviour bit 3 and speed id 4.
- Modes: 1 Auto, 2 Max, 3 Custom. Example: both fans on Auto is `0x410009`.

### 2.2 The percentage

On the AN515-57 the percentage is not a speed. It is extra speed above the firmware's own curve: 0 % equals Auto and 100 % equals Max. OpenSense measured 3890 RPM on Auto and 4690 of 5880 RPM at 40 %. It moves in steps of 10.

On a few other Acer models the percentage is the fan's real speed. There, a low number could run a fan slower than Auto. OpenSense lists no Nitro 5 among them, but it has not reviewed every Nitro 5. Section 4.2 is safe for both kinds.

Measured on the AN515-58 on 2026-12-27: +50 % gives about 5000 RPM on both fans at 42 °C, so here too it is extra speed.

### 2.3 Other facts used
- The GPU temperature reads 0 while the GPU is off. After sleep it can stay 0 with the GPU on.
- Acer's quiet mode may ignore custom fan speeds.
- Acer's own software can write over our settings after sleep.

### 2.4 Keyboard light

Sources: OpenSense at the same commit, Linuwu-Sense (`linuwu_sense.c`), and a kernel patch for the AN515-58 (patchew.org, 20260503062131.158944-1). Not tested by us.

| Call | Input |
|---|---|
| `SetGamingLED` | 12 bytes on the AN515-58: `0x08 \| 0x0F << 40`: switches all four zones on. Some models have no switches, so a refusal is ignored |
| `SetGamingKBBacklight` | 16 bytes: effect (0 is still), speed, brightness 0-100, ..., byte 9 is 1 |
| `SetGamingRgbKb` | 4 bytes: zone (1, 2, 4 or 8), red, green, blue |

- A model takes bytes or a number. The engine asks Windows which one.
- The kernel patch dims by the colour itself, and that was tested on an AN515-58. The engine does the same and leaves the brightness byte at 100.

## 3. Structure

New project `DeviceUtilities/AcerFanController`, made from a copy of `AsusFanController`. The two stay separate apps, so a change for one laptop cannot break the other.

| Program | Rights | Job |
|---|---|---|
| `AcerFanEngine.exe` | SYSTEM, started by a scheduled task | reads sensors, sets fans, no Qt |
| `AcerFanController.exe` | normal user | window, tray icon, MCP server |

They talk over the local pipe `AcerFanController`. Closing the window does not change the fans.

| Part | Plan |
|---|---|
| Engine loop, jobs, pipe, watchdog, client, web bridge, tray, single instance, autostart | copy, change names |
| `agents/` (MCP) | copy unchanged; now shared by copy with TapoControl and AsusFanController |
| `fan_control.py` | replace with the three files below |
| `curve.py`, `presets.py`, `config.py`, `commands.py`, `agent_tools.py`, `app_api.py` | copy, change as in sections 4 to 7 |
| `frontend/` | copy, change the fan pages, add the Hardware page |
| Old-version code (settings migration, old app and task checks, driver DLL copy) | leave out |

New files in `src/acerfancontrol/`:
- `hardware/protocol.py`: pure functions that build inputs and read answers;
- `hardware/wmi.py`: the one place that calls WMI;
- `hardware/fans.py`: finds the fans, reads temperatures, sets speeds, hands back.

WMI is called through `ctypes`. (The first design used `pywin32`, but it loads `win32com` by itself, which is not safe in a SYSTEM program.) Only the engine thread makes WMI calls.

`hardware/wmi.py` allows only the methods in 2.1 and 2.4. `SetGamingLED` and `SetGamingKBBacklight` get one fixed input each, and `GetGamingMiscSetting` only with input `0x0B`. Anything else raises an error, and a test proves it. `SetGamingMiscSetting`, which changes performance mode and overclock, is not in the list.

| Name | Value |
|---|---|
| Tasks | `AcerFanEngine`, portable `AcerFanEnginePortable` |
| Engine data | `%ProgramData%\AcerFanController`, read-only for normal users |
| Window data | `%LOCALAPPDATA%\AcerFanController` |
| Ports | 26515 page development, 26516 MCP |
| MCP key | Windows Credential Manager, `Acer Fan Controller MCP` |

## 4. Fan control

### 4.1 Modes

| Mode | Behaviour |
|---|---|
| Automatic (Default) | Acer's firmware controls the fans. First start uses this. |
| Automatic (Override) | The curve sets extra speed from the hotter of CPU and GPU. Both fans get the same value, because the Nitro 5 cools both chips together. |
| Manual | One value per fan. Not kept after an engine restart, as in the ASUS app. |

Default curve: 60 °C 0 %, 75 °C 50 %, 85 °C 100 %.

### 4.2 Values sent
- Values are rounded to the nearest 10.
- 0 % sends Auto for that fan. 100 % sends Max. Anything between sends Custom.
- 10 and 20 become 30, so a fan is never told to run almost stopped on a model where the number is a real speed.
- When a fan enters Custom, its speed is sent before and after the change of mode. Some firmware keeps the first, some the second.
- Custom and Max are sent again every 30 seconds and after sleep.

### 4.3 Heat rules
- The app never goes above the speed the user chose. Until 0.1.7 it forced 100 % from 90 °C; the user had that removed on 2026-12-27. The value is extra speed over the firmware's own, so Acer's cooling stays, and the processor limits itself.
- The curve follows the average temperature of the last 6 seconds, because a processor jumps by 30 °C for a second or two.
- A rise acts at once. The fans then keep the highest speed wanted in the last 30 seconds, and fall by 10 % every 3 seconds. These are seconds and not readings, so the read interval changes nothing.
- A GPU reading of 0 means the GPU is off, and the CPU decides alone. After sleep this can hide a hot GPU until the reading returns.

In Automatic (Default) the app adds no heat rule. The firmware is in charge.

### 4.4 Failures

| Event | Result |
|---|---|
| Engine starts | hands the fans to the firmware first, then loads the saved mode |
| Normal stop or handled error | sends Auto and reads it back, up to 3 tries |
| CPU temperature missing or outside 1-150 °C, 3 times in a row | switches to Automatic (Default) and shows a notice |
| A firmware call never returns | the watchdog ends the engine after 30 seconds; the task starts it again within a minute |
| Engine killed by force | fans keep the last command until the engine starts again |
| No Acer interface on this PC | the engine stays idle and the window says why |

### 4.5 Keyboard light
- Off at first. Follows the CPU (default), the GPU, or both: zones 1 and 2 (left) the CPU, zones 4 and 8 (right) the GPU. With both, a GPU that is off gives its half to the CPU; alone, it counts as cold.
- Same as the gauges (default): the colour of the dial at this temperature, blended between 2 to 8 gauge colours. A small step of colour has no fade.
- My own colours: 2 to 8 ranges (five at first) with a colour and a first temperature each. A cooler range starts 2 °C below the edge.
- A config from before the gauge colours keeps its own ranges if the user had changed them.
- With smooth changes on, a new range fades in over one second, in steps of 0.1 s. A changed setting shows at once.
- Sent again after sleep. A failure is shown on the Keyboard page, tried again after 30 seconds, and never changes the fans.
- When it is turned off or the engine stops, the keyboard keeps its last colour.

## 5. State and settings

Each fan in the state has `name`, `rpm` and `pct` (`null` when the firmware controls it). The state has `cpuTemp`, `gpuTemp` (`null` when the GPU is off) and `temp`, the hotter one. The ASUS field `estimated` goes away.

Settings: presets, curve, last mode, read interval (500 to 10000 ms, default 2000) and lowest and highest RPM (default 3000 and 6000, used only for the RPM scale of the dial on the Fans page). Detect in Settings measures both (`engine/range_test.py`): Acer's own speed for 30 to 120 seconds, then 100 % for 12 to 30 seconds, each until the fans are steady, then the old speeds come back. A change of mode or speed, Stop, sleep or three failed readings end it early. The gauge colours (green 50, yellow 65, orange 75, red 85 °C at first) are stored with the keyboard light.

Built-in presets: Light 30 %, Medium 50 %, Strong 70 %, Maximum 100 %. The ASUS names Performance and Turbo are not used, because Acer uses them for its overclocking modes.

## 6. Pages

ConsoleTemplate shell, no sign-in, same navigation style as the ASUS app: Fans, Presets, Settings, MCP, Hardware.

- **Fans:** CPU and GPU temperature, and RPM of each fan with "Automatic" or "+50 %". Curve and sliders say "Extra speed" and move in steps of 10; 10 and 20 snap to 30. A line explains that 0 % is Acer's own speed, so the app cannot make fans quieter than that. One graph shows temperatures (left scale) and fan speeds (right scale), each line in its own colour, with the toggles below it. It zooms from 30 seconds to 1 hour. The window program records the last hour, at most one reading a second (`history.py`) and sends the page nothing while it is minimized or in the tray; the page gets the whole history when it is shown.
- **Presets, Settings, MCP:** as in the ASUS app, with the new wording.
- **Hardware (new, read-only):** laptop model, BIOS version, sensors found, raw answers, fan modes, and the performance mode Acer's software left behind. A Copy button copies it as text. It holds no serial number, user name or PC name.

## 7. MCP

The same switches (everything, category, tool) with the same defaults: MCP is off at first, and turning it on allows only the reading tools. The same 10 tools. `get_fans` reports CPU and GPU temperature. Tool texts explain extra speed. No tool can stop the engine, change the MCP switches or skip the heat rules.

## 8. Installer and portable ZIP

Same method as the ASUS app: Inno Setup installer in Program Files or another folder that normal users cannot change, a portable ZIP with `Start.bat` and `Stop fan engine.bat`, and a `.sha256` file for each.

Differences:
- no old-version or driver steps;
- Setup and `Start.bat` say that NitroSense must be off before the fan engine starts. They do not close or remove it;
- the files are not signed, so SmartScreen may warn.

## 9. Licence

OpenSense and the kernel driver are both GPL. We use the interface facts and write our own code. `THIRD_PARTY_NOTICES.txt` credits both.

## 10. Tests on this PC

| Test | Proves |
|---|---|
| `test_protocol.py` | every input and answer in 2.1, with the example values |
| `test_fans.py`, with a fake firmware | finding fans, GPU off, steps, order of calls, hand-back, errors |
| `test_wmi.py` | the fixed list refuses `SetGamingMiscSetting`; one harmless call to a standard Windows WMI class shows the call method works |
| `test_engine.py`, `test_curve.py` | hotter chip, chosen speed kept at any heat, no hunting, repeat every 30 seconds, fallback |
| Copied tests for commands, pipe, settings and MCP, adjusted | the copied parts still work |
| Page tests | snapping, extra-speed texts, hardware report |

These tests cannot prove that a real fan changes speed.

## 11. First run on the Nitro 5

Do this with someone at the laptop, idle first, and stop at the first wrong result.

1. In NitroSense choose the default mode and normal GPU clocks. Uninstall NitroSense or turn it off, then restart.
2. Install the app and leave it on Automatic (Default). The Hardware page must show the model, two fans and believable temperatures. Copy the report.
3. Note the RPM of both fans. Set the CPU fan to 100 % in Manual. Only the CPU fan should speed up. Repeat for the GPU fan.
4. Go back to Automatic (Default). Both fans must slow down within a minute or two.
5. Set both fans to 30 %. If RPM falls below the number from step 3, this model uses real speeds. Go back to Automatic (Default) and send the report: the app then needs a change.
6. Use the curve while a game runs. The fans must speed up as the temperature rises.
7. Stop the engine with `AcerFanEngine.exe --stop`, with its task disabled first. The fans must return to Acer's control.
8. Put the laptop to sleep, wake it, and check that the chosen mode still works.
9. Turn on the keyboard light. All four zones must show the colour of the CPU temperature. Move the brightness slider, then repeat step 8 for the colour.

## 12. Limits
- The app does not prove that the overclock caused the bluescreens. If they continue without NitroSense, the cause is something else, such as the GPU driver, memory or heat.
- It does not undo a performance mode that NitroSense left in the firmware. The Hardware page only shows it.
- Firmware readings can be a little late and rounded. Reading the chips directly would need a kernel driver, so it is left out.

## 13. Decisions

1. **Settings file.** Approved: the same JSON file as the ASUS app, an exception to the database rule.
2. **Exact model.** Still open. Run `(Get-CimInstance Win32_ComputerSystem).Model` in PowerShell on the Acer.
