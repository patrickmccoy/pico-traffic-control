# pico-traffic-control
Traffic signal controls on a Raspberry Pi Pico W board, written in MicroPython.

## Layout

```
src/                   Everything here is copied to the board's filesystem
  boot.py              Runs first on every reset (keep minimal)
  main.py              Application entry point (runs after boot.py)
  config.py            Pin assignments, signal timing and other settings
  traffic_control.py   Phase table, safety validation and the tick-driven controller
  walk_signal.py       Walk / flashing hand / don't-walk icons on the OLED
  walk_button.py       Debounced, interrupt-driven walk button
  status_led.py        Onboard LED: steady while running, rapid blink to acknowledge a walk press
  secrets.example.py   Template for src/secrets.py (Wi-Fi credentials, git-ignored)
  lib/                 Modules importable on the board (on sys.path by default)
    ssd1306.py         SSD1306 OLED driver, vendored from micropython-lib
    wifi.py            Wi-Fi connect helper
tests/                 Host-side pytest tests (run on your computer, not the board)
  fakes/machine.py     Stand-in for MicroPython's machine module
scripts/
  flash-firmware.sh    Downloads MicroPython for the Pico W and flashes it
firmware/              Downloaded .uf2 files (git-ignored)
```

## Hardware

| Part                          | Pico W pin                     | Notes                                      |
|-------------------------------|--------------------------------|--------------------------------------------|
| Primary light red/yellow/green | GP6 / GP7 / GP8               | LED + resistor to GND                      |
| Secondary light red/yellow/green | GP10 / GP11 / GP12          | LED + resistor to GND                      |
| Walk button                   | GP9 and GND                    | Internal pull-up; pressed reads 0          |
| Walk signal OLED SDA / SCL    | GP2 (pin 4) / GP3 (pin 5)      | SparkFun Micro OLED, 64x48 SSD1306, I2C1 at `0x3D`; 4.7 kΩ pull-ups to 3.3 V on both lines |
| Walk signal OLED RST          | GP14 (pin 19)                  | Pulsed low at startup; the older Micro OLED won't answer without it |
| Walk signal OLED 3V3 / GND    | 3V3(OUT) (pin 36) / GND        | **3.3 V only**                             |

Pin numbers and timings live in `src/config.py`. GP4 on the current Pico W is damaged (it can't drive low after being driven high), so don't use it.

## How it works

The controller steps through a table of phases (`standard_cycle()` in `traffic_control.py`), one tick every 50 ms:

```
all red → primary green → primary yellow → [walk → flashing hand]
        → all red → secondary green → secondary yellow → [walk → flashing hand] → (repeat)
```

The bracketed walk slots are exclusive pedestrian intervals (all traffic red). They only run when the walk button has been pressed; otherwise they are skipped. A press is acknowledged by a one-second rapid blink of the onboard LED.

Safety rules are enforced twice:

- **At startup**, the phase table is validated (with walk slots both run and skipped): no conflicting greens, green → yellow → red only, minimum yellow time, an all-red gap between directions and after a walk, walk only while all traffic is red, and walk always followed by the flashing hand.
- **Every tick**, the light outputs are read back from the pins and compared with the walk signal state. Any conflict, a dark or mixed light, a mismatch with the current phase, or a walk signal display error latches the controller into fault mode: both red lights flash and the walk display shows a steady hand until the board is reset.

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
| `make lint`   | Lint `src/` and `tests/` with ruff                       |
| `make test`   | Run the host-side tests (no board needed)                |

If more than one board is connected, pick one with `PORT`, e.g. `make deploy PORT=/dev/cu.usbmodem1101` (list ports with `uv run mpremote connect list`).


## Editor support

VS Code with Pylance picks up the MicroPython stubs from `.venv` (see `.vscode/`), so `machine`, `network`, `rp2` etc. autocomplete and type-check.

## Roadmap

- **Web status page, served by the Pico W.** A page on the local network that shows the live state of the system, the way a service tech checks a real signal cabinet: current phase and time remaining, each light's commanded and read-back state, walk signal state, pending walk requests, fault status and reason, and uptime. It should update live (e.g. polling a small JSON endpoint or a WebSocket) without slowing the controller's tick loop.
- **Pedestrian countdown display.** A separate display that counts down the flashing-hand clearance interval.
