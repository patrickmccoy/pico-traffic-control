# main.py — runs automatically after boot.py.
import asyncio
import json
import os

import config
import hardware
import watchdog
from devices import DONT_WALK, RED
from status_led import StatusLed
from traffic_control import (
    Limits,
    Phase,
    TrafficControl,
    standard_cycle,
)


def make_wifi(log):
    """Returns a WifiManager, or None if Wi-Fi is disabled."""
    if not config.WIFI_ENABLED:
        return None
    try:
        import secrets
    except ImportError:
        log("wifi: no secrets.py on the board; Wi-Fi and the status page are off")
        return None
    except Exception as e:  # noqa: BLE001 — e.g. a missing quote; the lights must run without Wi-Fi
        log(f"wifi: secrets.py has an error; Wi-Fi and the status page are off: {e!r}")
        return None
    from wifi import WifiManager

    return WifiManager(
        getattr(secrets, "WIFI_SSID", None),
        getattr(secrets, "WIFI_PASSWORD", None),
        config.AP_SSID,
        getattr(secrets, "AP_PASSWORD", None),
        hostname=config.HOSTNAME,
        connect_timeout_ms=config.WIFI_CONNECT_TIMEOUT_MS,
        power_save=config.WIFI_POWER_SAVE,
        log=log,
    )


def build_controller():
    status_led = StatusLed(config.STATUS_LED, config.ACK_BLINK_MS, config.ACK_TOGGLE_MS)
    primary, secondary = hardware.make_signal_heads()
    walk_signal = hardware.make_walk_signal()
    walk_button = hardware.make_walk_button()

    def controller(phases, limits, tick_ms, startup_flash_ms):
        return TrafficControl(
            primary,
            secondary,
            walk_signal,
            phases,
            limits,
            walk_button=walk_button,
            status_led=status_led,
            tick_ms=tick_ms,
            startup_flash_ms=startup_flash_ms,
        )

    try:
        phases = standard_cycle(
            config.PRIMARY_GREEN_MS,
            config.SECONDARY_GREEN_MS,
            config.YELLOW_MS,
            config.ALL_RED_MS,
            config.WALK_MS,
            config.PED_CLEAR_MS,
        )
        limits = Limits(
            config.MIN_GREEN_MS,
            config.MIN_YELLOW_MS,
            config.MIN_ALL_RED_MS,
            config.MIN_WALK_MS,
            config.MIN_PED_CLEAR_MS,
        )
        return controller(phases, limits, config.TICK_MS, config.STARTUP_FLASH_MS)
    except Exception as e:  # noqa: BLE001 — a bad setting must flash red, not leave the lights dark
        problem = f"bad signal timing in config.py: {e}"
    # Nothing to run: an all-red table that is never stepped, faulted from the start.
    control = controller([Phase("all red", RED, RED, 1000)], Limits(1, 1, 1, 1, 1), 50, 0)
    if control.faulted:
        control.log(problem)  # already faulted, e.g. no walk display: report this too
    control.fault(problem)
    return control


async def control_loop(control, dog):
    while True:
        watchdog.crumb(watchdog.TICK)
        try:
            control.tick()
        except Exception as e:  # noqa: BLE001
            # An unexpected error must not leave the lights frozen mid-phase.
            control.fault("controller error: " + repr(e))
        if dog is not None:
            # Fed even in fault mode: the watchdog guards against hangs, and
            # the fault flash must keep running.
            dog.feed(control.uptime_ms, None if control.starting else control._index)
        watchdog.crumb(watchdog.IDLE)
        await asyncio.sleep_ms(config.TICK_MS)


FAULT_FILE = "last_fault.json"


def record_fault(reason, at_ms):
    """Save a latched fault's reason to flash, so it is still known after the
    reset that clears it."""
    with open(FAULT_FILE, "w") as f:
        json.dump({"reason": reason, "at_ms": at_ms}, f)


def take_recorded_fault():
    """The fault saved before the last reset, or None. Removes the record."""
    try:
        with open(FAULT_FILE) as f:
            fault = json.load(f)
        os.remove(FAULT_FILE)
    except (OSError, ValueError):
        return None
    return fault


def clock(ms):
    s = ms // 1000
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}"


def describe_reset(reset, phases):
    """Add the phase name to a watchdog reset, and return a one-line summary."""
    if reset["cause"] != "watchdog":
        return f"last reset: {reset['cause']}"
    index = reset["phase_index"]
    if index is None:
        where = "startup flash"
    elif index < len(phases):
        where = phases[index].name
    else:
        where = "unknown phase"
    reset["phase"] = where
    return (
        f"last reset: WATCHDOG, controller hung at T+{clock(reset['uptime_ms'])} "
        f"in {where}, during {reset['doing']}"
    )


FIRMWARE = os.uname().release


def status(control, wifi, server, boot, since=None):
    snap = control.snapshot(since)
    watchdog.crumb(watchdog.WIFI)
    wifi_info = wifi.info() if wifi else {"mode": "disabled"}
    watchdog.crumb(watchdog.WEB)
    snap["system"] = {
        "firmware": FIRMWARE,
        # Free heap after the last request's collection: steady and cheap,
        # where gc.mem_free() here would scan the whole heap (about 6 ms).
        "mem_free": server.heap_free,
        "wifi": wifi_info,
        "web_requests": server.requests,
        "web_errors": server.errors,
        "watchdog_ms": config.WATCHDOG_TIMEOUT_MS if config.WATCHDOG_ENABLED else None,
        "last_reset": boot["reset"],
        "fault_before_reset": boot["fault"],
    }
    return snap


def mark_busy(code):
    """A busy(flag) callback that drops the given breadcrumb while busy."""
    return lambda busy: watchdog.crumb(code if busy else watchdog.IDLE)


# The running controller, for stop_safely() after Ctrl-C.
_running = {}


async def main():
    # Read why we (re)started before arming the watchdog overwrites the record.
    reset = watchdog.last_reset()
    boot = {"reset": reset, "fault": take_recorded_fault()}
    control = build_controller()
    _running["control"] = control
    control.on_fault = record_fault
    control.log(describe_reset(reset, control.phases))
    if boot["fault"]:
        control.log("fault before reset: " + boot["fault"]["reason"])
    dog = None
    if config.WATCHDOG_ENABLED:
        dog = watchdog.Watchdog(config.WATCHDOG_TIMEOUT_MS)
        control.log(f"watchdog armed ({config.WATCHDOG_TIMEOUT_MS} ms)")
    asyncio.create_task(control_loop(control, dog))
    print("pico-traffic-control running; Ctrl-C to stop")

    try:
        await start_network(control, boot)
    except Exception as e:  # noqa: BLE001 — returning from main() would stop the control loop
        control.log(f"network: status page not started: {e!r}")
    while True:
        await asyncio.sleep(3600)


async def start_network(control, boot):
    """Start Wi-Fi and the status page, if configured."""
    wifi = make_wifi(control.log)
    if wifi is None:
        return

    from web_status import StatusServer

    server = StatusServer(
        lambda since: status(control, wifi, server, boot, since),
        config.WEB_PORT,
        log=control.log,
        busy=mark_busy(watchdog.WEB),
    )
    wifi.busy = mark_busy(watchdog.WIFI)
    asyncio.create_task(wifi.run())
    await server.start()


def stop_safely():
    """After a deliberate stop (Ctrl-C, as mpremote sends): disarm the watchdog
    so the REPL and deploys aren't cut short, and hold every signal on red with
    the steady hand rather than leave them frozen mid-phase."""
    watchdog.disarm()
    control = _running.get("control")
    if control is not None:
        # Each on its own: one that can't be reached must not leave the others lit.
        for show, state in (
            (control.primary.show, RED),
            (control.secondary.show, RED),
            (control.walk_signal.show, DONT_WALK),
        ):
            try:
                show(state)
            except Exception as e:  # noqa: BLE001
                print(f"could not set {state}: {e!r}")
    print("stopped: watchdog off, all signals red. Reset the board to restart.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        stop_safely()
