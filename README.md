# pico-traffic-control
Traffic signal controls on a Raspberry Pi Pico W board, written in MicroPython.

## Layout

```
src/                   Everything here is copied to the board's filesystem
  boot.py              Runs first on every reset (keep minimal)
  main.py              Application entry point (runs after boot.py)
  config.py            Non-secret settings
  secrets.example.py   Template for src/secrets.py (Wi-Fi credentials, git-ignored)
  lib/                 Modules importable on the board (on sys.path by default)
    wifi.py            Wi-Fi connect helper
scripts/
  flash-firmware.sh    Downloads MicroPython for the Pico W and flashes it
firmware/              Downloaded .uf2 files (git-ignored)
```

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (`brew install uv`)
- A USB cable that carries data, not just power

## Setup

```sh
make setup                              # installs mpremote, MicroPython type stubs, ruff into .venv
cp src/secrets.example.py src/secrets.py   # then add your Wi-Fi name and password
```

### Install MicroPython on the board (one time)

1. Hold the **BOOTSEL** button on the Pico W while plugging it into USB. It mounts as a drive named `RPI-RP2`.
2. Run `make flash`. This downloads MicroPython v1.29.0 for the Pico W into `firmware/` and copies it to the board, which then reboots into MicroPython.

To use another release, set `MICROPYTHON_VERSION` and `FIRMWARE_DATE` to match a file listed at https://micropython.org/download/RPI_PICO_W/, and update the `micropython-rp2-rpi_pico_w-stubs` version in `pyproject.toml` to match.

## Everyday use

| Command       | What it does                                             |
|---------------|----------------------------------------------------------|
| `make deploy` | Copy `src/` to the board and soft-reset it               |
| `make run`    | Run `src/main.py` from your computer without copying it  |
| `make repl`   | Open the MicroPython REPL (`Ctrl-]` to exit)             |
| `make ls`     | List files on the board                                  |
| `make reset`  | Soft-reset the board                                     |
| `make wipe`   | Delete every file from the board                         |
| `make lint`   | Lint `src/` with ruff                                    |

If more than one board is connected, pick one with `PORT`, e.g. `make deploy PORT=/dev/cu.usbmodem1101` (list ports with `uv run mpremote connect list`).

The starter `main.py` connects to Wi-Fi (if `src/secrets.py` exists) and blinks the onboard LED, which confirms the toolchain works end to end.

## Editor support

VS Code with Pylance picks up the MicroPython stubs from `.venv` (see `.vscode/`), so `machine`, `network`, `rp2` etc. autocomplete and type-check.
