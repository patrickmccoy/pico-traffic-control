import asyncio
import json
import sys
import time
import types

import machine
import pytest

import config
import hardware
import main
import watchdog
from drivers.walk_display import DONT_WALK, HAND, OledWalkDisplay
from traffic_control import standard_cycle

PHASES = standard_cycle(8000, 5000, 2000, 1000, 7000, 10000)


def test_fault_is_recorded_and_read_back_once(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main.take_recorded_fault() is None
    main.record_fault("walk signal display error", 12000)
    assert main.take_recorded_fault() == {"reason": "walk signal display error", "at_ms": 12000}
    assert main.take_recorded_fault() is None


def test_corrupt_fault_record_is_ignored(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / main.FAULT_FILE).write_text("{not json")
    assert main.take_recorded_fault() is None


def test_describe_watchdog_reset():
    reset = {"cause": "watchdog", "uptime_ms": 3 * 3600_000 + 12 * 60_000 + 44_000,
             "phase_index": 6, "doing": "Wi-Fi driver"}
    line = main.describe_reset(reset, PHASES)
    assert line == ("last reset: WATCHDOG, controller hung at T+03:12:44 "
                    "in secondary green, during Wi-Fi driver")
    assert reset["phase"] == "secondary green"


def test_describe_other_resets():
    assert main.describe_reset({"cause": "power on"}, PHASES) == "last reset: power on"
    reset = {"cause": "watchdog", "uptime_ms": 1000, "phase_index": None, "doing": "controller tick"}
    assert "in startup flash" in main.describe_reset(reset, PHASES)


# --- Wiring: building the controller, the control loop, Ctrl-C, main() -------------

CTRL, CRUMB = 0x40058000, 0x40058018


@pytest.fixture
def board(monkeypatch, clock, tmp_path):
    """A fake Pico: OLED answering on I2C, fresh watchdog registers, MicroPython's
    sleep_ms functions, and a scratch folder as the board's filesystem."""
    monkeypatch.setattr(machine.I2C, "devices", {config.OLED_ADDRESS})
    machine.mem32.regs.clear()
    monkeypatch.setattr(time, "sleep_ms", lambda ms: None, raising=False)
    monkeypatch.setattr(asyncio, "sleep_ms", lambda ms: asyncio.sleep(0), raising=False)
    monkeypatch.chdir(tmp_path)
    main._running.clear()
    return clock


def test_walk_display_opens_when_the_oled_answers(board):
    assert isinstance(hardware.open_walk_display(), OledWalkDisplay)


def test_frames_go_out_through_the_real_oled_driver(board):
    display = hardware.open_walk_display()
    oled = display._oled
    sent = len(oled.i2c.writes)
    display.draw(HAND, 10)
    frame = oled.i2c.writes[-1]
    assert len(oled.i2c.writes) > sent
    # One full frame: a data-mode byte, then 64 x 48 pixels at 8 per byte.
    assert frame[0] == 0x40 and len(frame) == 1 + 64 * 48 // 8
    assert any(frame[1:])  # something is lit


def test_walk_display_missing_reports_the_bus_scan(board, monkeypatch, capsys):
    monkeypatch.setattr(machine.I2C, "devices", {0x70})
    assert hardware.open_walk_display() is None
    out = capsys.readouterr().out
    assert "not found at 0x3d" in out and "I2C scan: ['0x70']" in out


def test_controller_from_config_starts_with_the_startup_flash(board):
    control = main.build_controller()
    assert not control.faulted and control.starting
    assert not control.walk_signal.bench


def test_controller_without_the_oled_faults(board, monkeypatch):
    monkeypatch.setattr(machine.I2C, "devices", set())
    control = main.build_controller()
    assert control.faulted and "display" in control.fault_reason


def test_bench_mode_runs_without_the_oled(board, monkeypatch, capsys):
    monkeypatch.setattr(machine.I2C, "devices", set())
    monkeypatch.setattr(config, "WALK_SIGNAL_ENABLED", False)
    control = main.build_controller()
    assert not control.faulted and control.walk_signal.bench
    assert "BENCH MODE" in capsys.readouterr().out


class FakeDog:
    def __init__(self):
        self.feeds = []

    def feed(self, uptime_ms, phase_index):
        self.feeds.append(phase_index)


async def run_loop_briefly(control, dog, iterations=20):
    task = asyncio.ensure_future(main.control_loop(control, dog))
    for _ in range(iterations):
        await asyncio.sleep(0)
    task.cancel()


def test_control_loop_feeds_the_watchdog_every_tick(board):
    control = main.build_controller()
    dog = FakeDog()
    asyncio.run(run_loop_briefly(control, dog))
    assert len(dog.feeds) >= 10
    assert set(dog.feeds) == {None}  # still in the startup flash
    assert machine.mem32[CRUMB] == watchdog.IDLE


def test_an_exception_in_a_tick_faults_but_the_watchdog_is_still_fed(board, monkeypatch):
    control = main.build_controller()
    monkeypatch.setattr(control, "tick", lambda: 1 / 0)
    dog = FakeDog()
    asyncio.run(run_loop_briefly(control, dog))
    assert control.faulted and "ZeroDivisionError" in control.fault_reason
    assert len(dog.feeds) >= 10


def test_ctrl_c_disarms_the_watchdog_and_holds_red(board):
    control = main.build_controller()
    control.starting = False
    control._enter(1, board.now)  # primary green
    main._running["control"] = control
    watchdog.Watchdog(3000)
    main.stop_safely()
    assert not machine.mem32[CTRL] & (1 << 30)
    for light in (control.primary, control.secondary):
        assert (light.red.value(), light.yellow.value(), light.green.value()) == (1, 0, 0)
    assert control.walk_signal.state == DONT_WALK


def test_ctrl_c_before_the_controller_exists_still_disarms(board):
    watchdog.Watchdog(3000)
    main.stop_safely()
    assert not machine.mem32[CTRL] & (1 << 30)


class FakeServer:
    heap_free = 140_000
    requests = 12
    errors = 1


def test_status_reports_the_system_as_json(board):
    control = main.build_controller()
    boot = {"reset": {"cause": "power on"}, "fault": {"reason": "x", "at_ms": 5}}
    snap = main.status(control, None, FakeServer(), boot)
    system = json.loads(json.dumps(snap))["system"]
    assert system["mem_free"] == 140_000 and system["web_requests"] == 12 and system["web_errors"] == 1
    assert system["wifi"] == {"mode": "disabled"}
    assert system["watchdog_ms"] == config.WATCHDOG_TIMEOUT_MS
    assert system["last_reset"] == {"cause": "power on"}
    assert system["fault_before_reset"] == {"reason": "x", "at_ms": 5}


def test_wifi_off_in_config(board, monkeypatch):
    monkeypatch.setattr(config, "WIFI_ENABLED", False)
    assert main.make_wifi(print) is None


def test_wifi_without_secrets_file(board, monkeypatch):
    monkeypatch.setitem(sys.modules, "secrets", None)  # import fails
    logs = []
    assert main.make_wifi(logs.append) is None
    assert "no secrets.py" in logs[0]


def test_wifi_from_secrets(board, monkeypatch):
    secrets = types.SimpleNamespace(WIFI_SSID="home", WIFI_PASSWORD="pw", AP_PASSWORD="cabinet-pass")
    monkeypatch.setitem(sys.modules, "secrets", secrets)
    wifi = main.make_wifi(print)
    assert wifi._ssid == "home" and wifi._ap_password == "cabinet-pass"
    assert wifi._power_save == config.WIFI_POWER_SAVE


def run_main_briefly():
    async def scenario():
        task = asyncio.ensure_future(main.main())
        for _ in range(30):
            await asyncio.sleep(0)
        task.cancel()

    asyncio.run(scenario())
    return main._running["control"]


def test_main_arms_the_watchdog_and_reports_the_last_reset(board, monkeypatch):
    monkeypatch.setattr(config, "WIFI_ENABLED", False)
    machine.mem32[0x40058008] = 2  # last reset was machine.reset()
    control = run_main_briefly()
    messages = [m for _, _, m in control.events]
    assert "last reset: reset" in messages
    assert f"watchdog armed ({config.WATCHDOG_TIMEOUT_MS} ms)" in messages
    assert machine.mem32[CTRL] & (1 << 30)
    assert control.tick_count > 0


def test_main_reports_and_clears_the_fault_from_before_the_reset(board, monkeypatch):
    monkeypatch.setattr(config, "WIFI_ENABLED", False)
    main.record_fault("walk signal display error", 9000)
    control = run_main_briefly()
    assert "fault before reset: walk signal display error" in [m for _, _, m in control.events]
    assert main.take_recorded_fault() is None


def test_main_saves_a_new_fault_to_flash(board, monkeypatch):
    monkeypatch.setattr(config, "WIFI_ENABLED", False)
    control = run_main_briefly()
    control.fault("test fault")
    assert main.take_recorded_fault()["reason"] == "test fault"


def test_main_without_the_watchdog(board, monkeypatch):
    monkeypatch.setattr(config, "WIFI_ENABLED", False)
    monkeypatch.setattr(config, "WATCHDOG_ENABLED", False)
    control = run_main_briefly()
    assert not any("watchdog armed" in m for _, _, m in control.events)
    assert not machine.mem32[CTRL] & (1 << 30)


def test_describe_reset_in_a_phase_the_table_no_longer_has():
    """The phase table can change between the hang and the next deploy."""
    reset = {"cause": "watchdog", "uptime_ms": 0, "phase_index": 42, "doing": "web request"}
    assert "in unknown phase" in main.describe_reset(reset, PHASES)


@pytest.mark.parametrize("reset_pin, flip", [(None, True), (14, False)])
def test_oled_options(board, monkeypatch, reset_pin, flip):
    monkeypatch.setattr(config, "OLED_RESET_PIN", reset_pin)
    monkeypatch.setattr(config, "OLED_FLIP_180", flip)
    assert isinstance(hardware.open_walk_display(), OledWalkDisplay)


def test_ctrl_c_with_a_broken_display_still_holds_red(board):
    control = main.build_controller()
    main._running["control"] = control
    control.walk_signal._display = None  # the OLED is gone
    watchdog.Watchdog(3000)
    main.stop_safely()
    assert not machine.mem32[CTRL] & (1 << 30)
    assert control.primary.aspect() == "R" and control.secondary.aspect() == "R"


def test_running_main_py_turns_ctrl_c_into_a_safe_stop(board, monkeypatch, capsys):
    import pathlib
    import runpy

    def interrupted(coro):
        coro.close()
        raise KeyboardInterrupt

    monkeypatch.setattr(asyncio, "run", interrupted)
    watchdog.Watchdog(3000)
    runpy.run_path(str(pathlib.Path(main.__file__)), run_name="__main__")
    assert "stopped: watchdog off" in capsys.readouterr().out
    assert not machine.mem32[CTRL] & (1 << 30)


def test_main_with_wifi_serves_the_status_page(board, monkeypatch):
    import network

    network.reset()
    secrets = types.SimpleNamespace(WIFI_SSID="home", WIFI_PASSWORD="pw", AP_PASSWORD="cabinet-pass")
    monkeypatch.setitem(sys.modules, "secrets", secrets)
    monkeypatch.setattr(config, "WEB_PORT", 0)  # any free port, not 80
    monkeypatch.setattr(config, "WIFI_CONNECT_TIMEOUT_MS", 1000)

    async def scenario():
        task = asyncio.ensure_future(main.main())
        await asyncio.sleep(0.3)
        task.cancel()

    asyncio.run(scenario())
    messages = [m for _, _, m in main._running["control"].events]
    assert "web: status page on port 0" in messages
    assert any(m.startswith("wifi: joined home") for m in messages)
    network.reset()


# --- Mistakes and failures must not stop the lights ---------------------------------

def events(control):
    return [m for _, _, m in control.events]


def tick(control, board, ms):
    for _ in range(ms // 50):
        board.advance(50)
        control.tick()


@pytest.mark.parametrize("setting, value, reason", [
    ("YELLOW_MS", 1500, "primary yellow: yellow shorter than 2000 ms"),
    ("ALL_RED_MS", 1, "all red: all red shorter than 1000 ms"),
    ("WALK_MS", 100, "walk: walk shorter than 4000 ms"),
    ("PED_CLEAR_MS", 100, "ped clearance: walk clearance shorter than 3000 ms"),
    ("SECONDARY_GREEN_MS", 0, "secondary green: duration must be positive"),
    ("YELLOW_MS", "2000", "bad signal timing"),
    ("STARTUP_FLASH_MS", "5 s", "bad signal timing"),
])
def test_a_bad_timing_flashes_red_and_says_why(board, monkeypatch, setting, value, reason):
    monkeypatch.setattr(config, setting, value)
    control = main.build_controller()
    assert control.faulted and reason in control.fault_reason
    seen = set()
    for _ in range(40):
        tick(control, board, 50)
        seen.add((control.primary.aspect(), control.secondary.aspect()))
    assert seen == {("R", "R"), ("-", "-")}


def test_a_bad_timing_is_reported_even_if_the_display_is_missing_too(board, monkeypatch):
    monkeypatch.setattr(machine.I2C, "devices", set())
    monkeypatch.setattr(config, "YELLOW_MS", 1500)
    control = main.build_controller()
    assert "display" in control.fault_reason
    assert any("yellow shorter" in m for m in events(control))


def test_a_typo_in_secrets_only_turns_wifi_off(board, monkeypatch, tmp_path):
    (tmp_path / "secrets.py").write_text('WIFI_SSID = "home\n')
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, "secrets", raising=False)
    control = run_main_briefly()
    assert any("secrets.py has an error" in m for m in events(control))
    assert control.tick_count > 0 and not control.faulted


def test_a_status_page_that_cannot_start_leaves_the_lights_running(board, monkeypatch):
    def broken(control, boot):
        raise OSError(98, "EADDRINUSE")

    monkeypatch.setattr(main, "start_network", broken)
    control = run_main_briefly()
    assert any("status page not started" in m for m in events(control))
    assert control.tick_count > 10 and not control.faulted


def test_ctrl_c_with_one_dead_light_still_sets_the_others(board, monkeypatch):
    control = main.build_controller()
    main._running["control"] = control
    control.secondary.show("G")

    def dead(aspect):
        raise OSError(5, "EIO")

    monkeypatch.setattr(control.primary, "show", dead)
    main.stop_safely()
    assert control.secondary.aspect() == "R" and control.walk_signal.state == DONT_WALK


# --- The wiring matches config.py ---------------------------------------------------

@pytest.mark.parametrize("light, lamps", [
    ("primary", {"R": "RED_LED", "Y": "YELLOW_LED", "G": "GREEN_LED"}),
    ("secondary", {"R": "RED2_LED", "Y": "YELLOW2_LED", "G": "GREEN2_LED"}),
])
def test_each_lamp_is_on_its_configured_pin(board, light, lamps):
    control = main.build_controller()
    control.primary.show("-")
    control.secondary.show("-")
    traffic_pins = {getattr(config, n) for n in
                    ("RED_LED", "YELLOW_LED", "GREEN_LED", "RED2_LED", "YELLOW2_LED", "GREEN2_LED")}
    assert len(traffic_pins) == 6
    for aspect, name in lamps.items():
        getattr(control, light).show(aspect)
        assert {p for p in traffic_pins if machine.Pin.levels[p]} == {getattr(config, name)}


def test_oled_is_reset_with_a_low_pulse_before_use(board):
    hardware.open_walk_display()
    assert [v for p, v in machine.Pin.writes if p == config.OLED_RESET_PIN] == [1, 0, 1]


@pytest.mark.parametrize("break_it", [
    lambda: machine.I2C.devices.discard(config.OLED_ADDRESS),
    lambda: machine.I2C.failing.add(config.OLED_ADDRESS),
])
def test_losing_the_oled_mid_cycle_faults_and_its_return_does_not_clear_it(board, break_it):
    control = main.build_controller()
    tick(control, board, config.STARTUP_FLASH_MS + 3000)
    assert control.phase.name == "primary green"
    break_it()
    tick(control, board, config.PRIMARY_GREEN_MS)
    assert control.faulted and "display" in control.fault_reason
    machine.I2C.devices.add(config.OLED_ADDRESS)
    machine.I2C.failing.clear()
    tick(control, board, 5000)
    assert control.faulted
