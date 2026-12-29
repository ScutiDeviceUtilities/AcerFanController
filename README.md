# Acer Fan Controller

A Windows app that speeds up the fans of an Acer Nitro 5 when it gets hot. It replaces NitroSense for that one job and
cannot overclock: it has no way to change a performance mode, GPU clock or power limit.

> **Used on one Acer laptop so far, a Nitro AN515-58.** Do the [first run](docs/manual.md#first-run) step by step.

- **Automatic (Default):** Acer's firmware controls the fans.
- **Automatic (Override):** a curve sets extra speed from the hotter of CPU and GPU. Short temperature jumps do not move the fans up and down.
- **Manual:** extra speed per fan. The fans keep it at every temperature.
- **Keyboard light:** follows the colours of the gauges, or your own colour for each range of CPU or GPU temperature, or CPU on the left half and GPU on the right half, with brightness and smooth changes.
- Presets, history, tray icon, a hardware report, and optional access for AI agents (MCP).

A percentage is extra speed on top of Acer's own. 0 % is Acer's automatic speed, so the app does not make fans quieter.

## Start

- Users: [docs/manual.md](docs/manual.md)
- Developers: [docs/technical.md](docs/technical.md)

Not affiliated with Acer. Credits: [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt).
