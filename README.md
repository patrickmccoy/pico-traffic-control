# pico-traffic-control
[![CI](https://github.com/patrickmccoy/pico-traffic-control/actions/workflows/ci.yml/badge.svg)](https://github.com/patrickmccoy/pico-traffic-control/actions/workflows/ci.yml)

Traffic signal controls on a Raspberry Pi Pico W board, written in MicroPython.

**[Documentation](docs/README.md)**: the hardware build, a tour of the status page, and the design proposal for plug-in I2C signal modules.

## Layout

```
src/                   Everything here is copied to the board's filesystem
  boot.py              Runs first on every reset (keep minimal)
  main.py              Application entry point (runs after boot.py)
  config.py            Pin assignments, signal timing and other settings
  traffic_control.py   Phase table, safety validation and the tick-driven controller
  devices.py           The interfaces the controller uses: signal head, pedestrian signal, call input
  hardware.py          Builds the devices described in config.py
  drivers/             Implementations of those interfaces, one file per kind of hardware
    gpio.py            LEDs and a debounced, interrupt-driven button on the Pico's pins
    mcp23017.py        Lights on MCP23017 I2C expanders (prototype, off by default)
    walk_display.py    Walk / flashing hand / don't-walk icons and countdown on the OLED
  status_led.py        Onboard LED: steady while running, rapid blink to acknowledge a walk press
  web_status.py        Read-only status web server (HTTP routing + asyncio server)
  watchdog.py          Hardware watchdog, and why the board last reset (survives the reset)
  secrets.example.py   Template for src/secrets.py (Wi-Fi and access point passwords, git-ignored)
  www/index.html       The status page
  lib/                 Modules importable on the board (on sys.path by default)
    ssd1306.py         SSD1306 OLED driver, vendored from micropython-lib
    wifi.py            Wi-Fi: join a network, fall back to an access point, reconnect
tests/                 Host-side pytest tests (run on your computer, not the board)
  fakes/               Stand-ins for MicroPython's modules (machine, network and others)
  test_driver_contract.py  What every hardware driver must do
  test_invariants.py   Safety rules checked after every output write, with random tables and failures
scripts/
  flash-firmware.sh    Downloads MicroPython for the Pico W and flashes it
  prep_image.py        Shrinks and strips metadata from images for docs/images
  capture_status.py    Screenshots the live status page for the docs, Wi-Fi name and IP masked
docs/                  Public docs: hardware build, status page tour, images
  design/              Design proposal for plug-in I2C signal modules (not built yet)
firmware/              Downloaded .uf2 files (git-ignored)
```

## Hardware

A Pico W, six LEDs for two signal heads (GP6–8 and GP10–12), a walk button (GP9), and a SparkFun Micro OLED on I2C1 (GP2/GP3, reset on GP14) for the walk signal. See **[docs/hardware.md](docs/hardware.md)** for the full wiring table, photos and the OLED's quirks. Pin numbers and timings live in `src/config.py`. GP4 on the current Pico W is damaged, so don't use it.

## How it works

The controller steps through a table of phases (`standard_cycle()` in `traffic_control.py`), one tick every 50 ms:

```
all red → primary green → primary yellow → [walk → flashing hand]
        → all red → secondary green → secondary yellow → [walk → flashing hand] → (repeat)
```

The bracketed walk slots are exclusive pedestrian intervals (all traffic red). They only run when the walk button has been pressed; otherwise they are skipped. A press is acknowledged by a one-second rapid blink of the onboard LED.

The walk OLED is laid out like a countdown signal head: the hand or walking person on the left, and during the flashing-hand clearance the seconds left in large seven-segment digits on the right (counting down to 1, then the steady hand). The digits are dark at all other times. Set `PED_COUNTDOWN_ENABLED = False` in `config.py` for the full-size icon alone.

Safety rules are enforced twice:

- **At startup**, the phase table is validated (with walk slots both run and skipped): no conflicting greens, green → yellow → red only, minimum times for every kind of phase (`MIN_*_MS` in `config.py`), starting from all red, an all-red gap between directions and after a walk, walk only while all traffic is red, and walk always followed by the flashing hand. If the timings in `config.py` break a rule, the lights flash red and the fault says which one.
- **Every tick**, the light outputs are read back from the pins and compared with the walk signal state. Any conflict, a dark or mixed light, a light that doesn't answer, a mismatch with the current phase, or a walk signal display error latches the controller into fault mode: both red lights flash and the walk display shows a steady hand until the board is reset. The fault's reason is saved to flash, so after the reset the status page still shows what it was.
- **The hardware watchdog** resets the board if the controller stops ticking for 3 seconds (a hang anywhere in the firmware), rather than leaving the lights frozen. Every boot starts with 5 seconds of flashing red before the cycle, as on a real controller. After a watchdog reset, the status page and event log say when the controller hung, in which phase, and what the firmware was doing at the time (controller tick, Wi-Fi driver, web request, or the asyncio scheduler/network stack). Late ticks of 500 ms or more go in the event log.

**Stopping the app with Ctrl-C** (which `mpremote`, and so `make deploy`, `make run` and `make repl`, all do) turns the watchdog off and holds every signal on red, so the REPL and deploys aren't cut short. `make reset` (or a power cycle) starts it again.

**Adding hardware.** The controller only knows the three interfaces in `devices.py`. To support a new kind of light, walk signal or button, write a driver in `src/drivers/`, choose it in `hardware.py`, and add it to `tests/test_driver_contract.py`, which checks the behavior the controller relies on.

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (`brew install uv`)
- A USB cable that carries data, not just power

## Setup

```sh
make setup                              # installs mpremote, MicroPython type stubs, ruff into .venv
cp src/secrets.example.py src/secrets.py   # then add your Wi-Fi name/password and an access point password
```

### Install MicroPython on the board (one time)

1. Hold the **BOOTSEL** button on the Pico W while plugging it into USB. It mounts as a drive named `RPI-RP2`.
2. Run `make flash`. This downloads MicroPython v1.29.0 for the Pico W into `firmware/` and copies it to the board, which then reboots into MicroPython.

To use another release, set `MICROPYTHON_VERSION` and `FIRMWARE_DATE` to match a file listed at https://micropython.org/download/RPI_PICO_W/, and update the `micropython-rp2-rpi_pico_w-stubs` version in `pyproject.toml` to match.

## Everyday use

| Command       | What it does                                             |
|---------------|----------------------------------------------------------|
| `make deploy` | Copy `src/` to the board and restart it                  |
| `make run`    | Run `src/main.py` from your computer without copying it  |
| `make repl`   | Open the MicroPython REPL (`Ctrl-]` to exit)             |
| `make ls`     | List files on the board                                  |
| `make reset`  | Restart the board (hard reset, so `main.py` runs)        |
| `make wipe`   | Delete every file from the board                         |
| `make lint`   | Lint `src/` and `tests/` with ruff                       |
| `make test`   | Run the host-side tests (no board needed)                |
| `make coverage` | Run the tests with a coverage report (fails under 98%) |
| `make mpy-check` | Compile `src/` with MicroPython's own compiler, to catch code that only runs on CPython |
| `make ci`     | Everything CI runs: lint, `mpy-check` and coverage       |

If more than one board is connected, pick one with `PORT`, e.g. `make deploy PORT=/dev/cu.usbmodem1101` (list ports with `uv run mpremote connect list`).


## Editor support

VS Code with Pylance picks up the MicroPython stubs from `.venv` (see `.vscode/`), so `machine`, `network`, `rp2` etc. autocomplete and type-check.

## Status page

The Pico W serves a read-only status page, the way a service tech checks a real signal cabinet. Fill in `src/secrets.py` and `make deploy`, then open `http://<the Pico's IP>/` (shown in the event log and on the console). If it can't join your Wi-Fi, it starts its own network: join **`traffic-cabinet`** with `AP_PASSWORD` and open **`http://192.168.4.1/`**. `GET /api/status` returns the same data as JSON.

See **[docs/status-page.md](docs/status-page.md)** for screenshots and what each section shows.

## Roadmap

### Plug-in hardware and multiple intersections

The aim is to plug in whatever lights, walk signals and buttons you have, and configure them without editing code. Done so far: faults that fail safe when a device stops responding, and driver interfaces (`src/devices.py`). Next, in order:

1. **Signal groups.** Replace the fixed primary/secondary pair with any number of named groups and a table of which ones conflict.
2. **Multiple intersections.** Run several controllers on one Pico, each with its own fault state, and show them all on the status page.
3. **Saved setup.** Keep devices, roles and timings in a file on the board, separate from `config.py`. Today's wiring is the default.
4. **I2C modules.** A driver for lights on MCP23017 expanders is written and awaiting its [breadboard prototype](docs/design/prototype.md) (`MCP23017_ENABLED` in `config.py`). Next: drivers, detection and handling of missing devices, for the hardware in the [design proposal](docs/design/README.md).
5. **Setup page.** Find modules, identify each one by flashing it, assign roles, and save. This needs a password.

### Features

Planned, roughly in priority order:

1. **Vehicle detection (actuated control).** Buttons act as detectors on the secondary street. Its green is served only when a vehicle is waiting, and is extended while vehicles keep arriving (gap-out), up to a maximum (max-out).
2. **Accessible pedestrian signal.** A piezo buzzer on a spare pin: a slow locator tone at the button and a rapid tick during WALK.
3. **Time-of-day plans.** Get the time over Wi-Fi (NTP) and switch timing plans by schedule: longer greens at peak times, flashing operation late at night.
4. **Web controls.** Place a walk call, force flash, or clear a fault from the status page. This ends the read-only design, so it needs a password.
5. **Emergency vehicle preemption.** An input that safely ends the current phase (through yellow and all red) and holds one direction green until it is released.

## Tests and CI

The tests run on your computer, not the board. `tests/fakes/` stands in for MicroPython's `machine`, `network`, `framebuf` and `micropython` modules, and the fake clock wraps at 2³⁰ ms like the Pico's `ticks_ms()`, so timing code that would break after 12 days of uptime fails a test. They cover the phase-table safety rules, the runtime output monitor, fault latching, the hardware driver contract, the startup flash, the watchdog, the walk button's debounce, the walk signal and countdown, Wi-Fi fallback and retries, the web server, and the wiring in `main.py`.

GitHub Actions runs `make lint`, `make mpy-check` and `make coverage` on every push to `main` and every pull request (`.github/workflows/ci.yml`). Keep the `mpy-cross` version in `pyproject.toml` in step with the firmware version in `scripts/flash-firmware.sh`.
