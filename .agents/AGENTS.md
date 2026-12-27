# AcerFanController

Fan controller for the Acer Nitro 5. The design is in `.agents/plans/fan-controller-spec.md`.

## Safety around the fans
- The app never writes a performance mode, GPU clock, power limit or any other Acer setting. It writes fan behaviour, fan speed and the keyboard colour only.
- The hardware cannot be tested on the development PC, which is an ASUS laptop. Say so in every report about hardware behaviour.
- Write code from the interface facts in the spec. Never copy code from `opensense` or the Linux kernel: both are GPL.
- Never end `AcerFanEngine.exe` by force: disable its task, then run `AcerFanEngine.exe --stop`.
- `engine/` and `hardware/` import no Qt; `build.spec` stops the build otherwise.
- `hardware/wbem.py` calls COM with `ctypes`. Never use pywin32 in the engine: `pythoncom` loads `win32com`, which can run generated code from the temp folder, where any user can plant files.

## Shared parts
- `src/acerfancontrol/agents/` is shared by copy with AsusFanController and TapoControl: change all three. So is `installer_existing.iss`; `installer_engine.iss` is shared with AsusFanController only.
- The MCP server runs in the window program only, on `127.0.0.1:26516`. Never add a tool that stops the engine or changes the MCP switches, and never send the key to the page.
- The layout follows AsusFanController, not preset 5, so fixes can be carried over.

## Releases
- Every release has an installer and a portable ZIP, each with a `.sha256` file.
- The release text is `.github/release-notes.md` plus the changelog of GitHub. Keep it equal to `docs/manual.md`, and remove its "not yet tested" line after the first good run on an Acer.
- Settings stay in one JSON file: the user approved this exception to the database rule on 2026-12-27.
