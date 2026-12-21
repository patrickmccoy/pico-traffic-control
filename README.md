# pico-traffic-control
Traffic signal controls on a Raspberry Pi Pico W board, written in MicroPython.

## Layout

```
src/                   Everything here is copied to the board's filesystem
  boot.py              Runs first on every reset (keep minimal)
  main.py              Application entry point (runs after boot.py)
  config.py            Pin assignments, signal timing and other settings
  traffic_control.py   Phase table, safety validation and the tick-driven controller
  walk_signal.py       Walk / flashing hand / don't-walk icons and countdown on the OLED
  walk_button.py       Debounced, interrupt-driven walk button
  status_led.py        Onboard LED: steady while running, rapid blink to acknowledge a walk press
  web_status.py        Read-only status web server (HTTP routing + asyncio server)
  secrets.example.py   Template for src/secrets.py (Wi-Fi and access point passwords, git-ignored)
  www/index.html       The status page
  lib/                 Modules importable on the board (on sys.path by default)
    ssd1306.py         SSD1306 OLED driver, vendored from micropython-lib
    wifi.py            Wi-Fi: join a network, fall back to an access point, reconnect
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

The walk OLED is laid out like a countdown signal head: the hand or walking person on the left, and during the flashing-hand clearance the seconds left in large seven-segment digits on the right (counting down to 1, then the steady hand). The digits are dark at all other times. Set `PED_COUNTDOWN_ENABLED = False` in `config.py` for the full-size icon alone.

Safety rules are enforced twice:

- **At startup**, the phase table is validated (with walk slots both run and skipped): no conflicting greens, green → yellow → red only, minimum yellow time, an all-red gap between directions and after a walk, walk only while all traffic is red, and walk always followed by the flashing hand.
- **Every tick**, the light outputs are read back from the pins and compared with the walk signal state. Any conflict, a dark or mixed light, a mismatch with the current phase, or a walk signal display error latches the controller into fault mode: both red lights flash and the walk display shows a steady hand until the board is reset.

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

If more than one board is connected, pick one with `PORT`, e.g. `make deploy PORT=/dev/cu.usbmodem1101` (list ports with `uv run mpremote connect list`).


## Editor support

VS Code with Pylance picks up the MicroPython stubs from `.venv` (see `.vscode/`), so `machine`, `network`, `rp2` etc. autocomplete and type-check.

## Status page

The Pico W serves a read-only status page, the way a service tech checks a real signal cabinet. It shows each signal head (commanded vs. read back from the pins), the current phase and time remaining, the walk signal and pending walk calls, monitor/fault status, tick timing, the phase table, an event log, and system info (uptime, Wi-Fi, memory). It updates twice a second. Nothing on the page can change the signals.

**Getting to it:**

1. Fill in `src/secrets.py` (see Setup) and `make deploy`.
2. The Pico joins `WIFI_SSID`. The console (`make repl`) and the event log show its IP: open `http://<that IP>/`. `http://traffic-cabinet.local/` may also work, depending on your network.
3. If it can't join (wrong password, out of range) or loses the connection and can't get it back, it starts its own network instead: join **`traffic-cabinet`** with `AP_PASSWORD` and open **`http://192.168.4.1/`**. It stays in access-point mode until it is reset.

`GET /api/status` returns the same data as JSON. Add `?since=<event_seq>` to get only newer events (the page does this so each poll stays small).

The controller, Wi-Fi and web server run as separate asyncio tasks, so connecting or serving the page never stops the lights. The page's tick timing shows the controller's worst tick-to-tick gap; opening the page can cause one slightly late tick while the full snapshot is built.

## Roadmap

Planned, roughly in priority order:

1. **Hardware watchdog.** Use the RP2040 watchdog (`machine.WDT`) so a hung control loop resets the board instead of leaving the lights frozen. Record the last fault and reset reason in flash for the status page, and start every boot with a few seconds of flashing red before normal operation.
2. **Vehicle detection (actuated control).** Buttons act as detectors on the secondary street. Its green is served only when a vehicle is waiting, and is extended while vehicles keep arriving (gap-out), up to a maximum (max-out).
3. **Accessible pedestrian signal.** A piezo buzzer on a spare pin: a slow locator tone at the button and a rapid tick during WALK.
4. **Time-of-day plans.** Get the time over Wi-Fi (NTP) and switch timing plans by schedule: longer greens at peak times, flashing operation late at night.
5. **Web controls.** Place a walk call, force flash, or clear a fault from the status page. This ends the read-only design, so it needs a password.
6. **Emergency vehicle preemption.** An input that safely ends the current phase (through yellow and all red) and holds one direction green until it is released.
