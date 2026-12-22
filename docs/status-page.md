# Status page

The Pico W serves a read-only status page, the way a service tech checks a real signal cabinet. It updates twice a second, and nothing on it can change the signals.

![The status page in normal operation: both signal heads, the current phase with time remaining, pedestrian and monitor status, system info, the phase table and the event log](images/status-overview.png)

## Getting to it

1. Fill in `src/secrets.py` (see Setup in the [project README](../README.md)) and run `make deploy`.
2. The Pico joins `WIFI_SSID`. The console (`make repl`) and the event log show its IP: open `http://<that IP>/`. `http://traffic-cabinet.local/` may also work, depending on your network.
3. If it can't join (wrong password, out of range), or loses the connection and can't get it back, it starts its own network instead: join **`traffic-cabinet`** with `AP_PASSWORD` and open **`http://192.168.4.1/`**. It stays in access-point mode until it is reset.

## What it shows

- **Signal heads**: each light as commanded by the controller, next to what the pins actually read back. A mismatch is highlighted.
- **Controller**: the current phase, time elapsed and remaining, and a progress bar.
- **Pedestrian**: the walk signal state, the countdown during the flashing hand, whether a walk call is pending, and when the button was last pressed.
- **Monitor**: normal or fault, and the reason and time of any fault.
- **Tick timing**: the controller's target tick, the last and worst tick-to-tick gaps, and how many ticks ran late.
- **System**: uptime, Wi-Fi mode and signal strength, free memory, firmware version, web request and error counts, the watchdog, why the board last reset, and the fault (if any) that was latched before that reset. After a watchdog reset, "Last reset" says when the controller hung, in which phase, and what the firmware was doing.
- **Phase table**: the full cycle, with the current phase highlighted and on-demand walk slots marked.
- **Event log**: the last 100 events (phase changes, walk calls, Wi-Fi, faults, late ticks and the reason for the last reset).

### During a walk

All traffic is red and the flashing-hand clearance is counting down. The event log shows the button press that called the walk.

![The status page during a walk: both heads red, the ped clearance phase highlighted, and the countdown at 9 seconds](images/status-walk-countdown.png)

### In fault mode

Unplugging the OLED's data wire made the walk display fail, which latched the controller into fault mode. The red lights flash (this shot caught them dark), and the reason is shown under Monitor and in the event log. Only a reset clears a fault.

The page has changed since this screenshot: in fault mode the signal heads now say "flashing red" rather than flagging a mismatch with the phase, and the System panel also shows the watchdog, the last reset and the fault before it.

A timing in `config.py` that breaks a safety rule also starts the controller in fault mode, with the rule as the reason.

![The status page in fault mode: a red FAULT badge, both heads dark mid-flash, and the walk signal display error as the reason](images/status-fault.png)

## The API

`GET /api/status` returns the same data as JSON. Add `?since=<event_seq>` to get only newer events and skip the unchanging phase table. The page does this, so each poll stays at about 0.7 KB.

## How it stays out of the way

The controller, Wi-Fi and web server run as separate asyncio tasks, so connecting or serving the page never holds up the lights. Request handling is kept light for the Pico's small heap:
- Each request is read in a few chunks under one timeout.
- Each response goes out in a single write.
- The heap is collected after every request.

Wi-Fi power saving is turned off, since it adds up to about 200 ms to every packet.
