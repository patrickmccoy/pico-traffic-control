import machine
import pytest
from conftest import FakeMcp23017

import config
import hardware
import main
from devices import GREEN, OFF, RED, YELLOW
from drivers.mcp23017 import Mcp23017SignalHead

RED_PIN, YELLOW_PIN, GREEN_PIN = 1, 2, 4  # GPA0, GPA1, GPA2
P, S = config.MCP23017_PRIMARY, config.MCP23017_SECONDARY


def test_each_lamp_is_on_its_pin_and_the_others_stay_inputs():
    chip = FakeMcp23017(P)
    head = Mcp23017SignalHead(machine.I2C(0), P)
    for aspect, pin in ((RED, RED_PIN), (YELLOW, YELLOW_PIN), (GREEN, GREEN_PIN), (OFF, 0)):
        head.show(aspect)
        assert chip.pins == pin
        assert chip.registers[chip.IODIRA] == 0b11111000


def test_two_lamps_are_never_lit_at_once():
    chip = FakeMcp23017(P)
    head = Mcp23017SignalHead(machine.I2C(0), P)
    for aspect in (RED, GREEN, YELLOW, RED, OFF, GREEN, RED):
        head.show(aspect)
    assert set(chip.lit_history) <= {0, RED_PIN, YELLOW_PIN, GREEN_PIN}


def test_a_chip_that_lost_power_reads_dark_and_is_restored_by_the_next_show():
    chip = FakeMcp23017(P)
    head = Mcp23017SignalHead(machine.I2C(0), P)
    head.show(GREEN)
    chip.power_cycle()
    chip.lit_history.clear()
    assert head.aspect() == OFF
    head.show(RED)
    assert head.aspect() == RED
    assert GREEN_PIN not in chip.lit_history


def test_a_missing_chip_raises_from_show_and_aspect_but_not_from_the_constructor():
    head = Mcp23017SignalHead(machine.I2C(0), P)
    with pytest.raises(OSError):
        head.show(RED)
    with pytest.raises(OSError):
        head.aspect()


# --- With the real controller, chosen in config.py ----------------------------------

@pytest.fixture
def chips(board, monkeypatch):
    monkeypatch.setattr(config, "MCP23017_ENABLED", True)
    return FakeMcp23017(P), FakeMcp23017(S)


def run(control, clock, ms):
    for _ in range(ms // 50):
        clock.advance(50)
        control.tick()


def to_primary_green(control, clock):
    run(control, clock, config.STARTUP_FLASH_MS + config.ALL_RED_MS + 500)
    assert control.phase.name == "primary green" and not control.faulted


def test_a_full_cycle_with_a_walk(chips, board):
    primary, secondary = chips
    control = main.build_controller()
    machine.Pin(config.WALK_BUTTON).press()
    seen = set()
    for _ in range(50_000 // 50):
        run(control, board, 50)
        seen.add((primary.pins, secondary.pins))
    assert not control.faulted
    green_or_yellow = {(GREEN_PIN, RED_PIN), (YELLOW_PIN, RED_PIN), (RED_PIN, GREEN_PIN), (RED_PIN, YELLOW_PIN)}
    assert seen == green_or_yellow | {(RED_PIN, RED_PIN), (0, 0)}  # (0, 0) is the startup flash
    # The six direct pins aren't touched.
    assert not {p for p, _ in machine.Pin.writes} & {config.RED_LED, config.GREEN_LED, config.GREEN2_LED}


def test_the_bus_is_set_up_from_config_after_a_reset_pulse(chips):
    primary, _ = hardware.make_signal_heads()
    assert primary._i2c.args == (config.MODULE_I2C_ID,)
    settings = primary._i2c.kwargs
    assert (settings["sda"].id, settings["scl"].id) == (16, 17)
    assert (settings["freq"], settings["timeout"]) == (100_000, 5000)
    assert [v for p, v in machine.Pin.writes if p == config.MCP23017_RESET_PIN] == [0, 1]


@pytest.mark.parametrize("missing, name, other", [(P, "primary", 1), (S, "secondary", 0)])
def test_a_head_missing_at_startup_faults_and_the_other_flashes_red(chips, board, capsys, missing, name, other):
    machine.I2C.devices.discard(missing)
    control = main.build_controller()
    assert control.faulted and f"{name} light error" in control.fault_reason
    assert f"signal head not found at {hex(missing)}" in capsys.readouterr().out
    seen = set()
    for _ in range(40):
        run(control, board, 50)
        seen.add(chips[other].pins)
    assert seen == {0, RED_PIN}


@pytest.mark.parametrize("lost, name", [(P, "primary"), (S, "secondary")])
def test_unplugging_a_head_faults_on_the_next_tick(chips, board, lost, name):
    control = main.build_controller()
    to_primary_green(control, board)
    machine.I2C.devices.discard(lost)
    run(control, board, 50)
    assert control.faulted and f"{name} light error" in control.fault_reason
    # The status page still works, and says which light can't be read.
    lights = control.snapshot()["lights"]
    assert lights[name]["actual"] is None
    assert lights["secondary" if name == "primary" else "primary"]["actual"] == OFF
    # Plugged back in, it joins the red flash; only a reset clears the fault.
    chips[lost == S].power_cycle()
    machine.I2C.devices.add(lost)
    seen = set()
    for _ in range(40):
        run(control, board, 50)
        seen.add((chips[0].pins, chips[1].pins))
    assert {(0, 0), (RED_PIN, RED_PIN)} <= seen
    assert not any(pin & (YELLOW_PIN | GREEN_PIN) for pair in seen for pin in pair)
    assert control.faulted


@pytest.mark.parametrize("lost, name", [(P, "primary"), (S, "secondary")])
def test_unplugging_a_head_during_the_startup_flash_faults(chips, board, lost, name):
    control = main.build_controller()
    run(control, board, 100)
    assert control.starting
    machine.I2C.devices.discard(lost)
    run(control, board, 50)
    assert control.faulted and f"{name} light error" in control.fault_reason


def test_a_chip_that_resets_during_green_faults(chips, board):
    control = main.build_controller()
    to_primary_green(control, board)
    chips[0].power_cycle()
    run(control, board, 50)
    assert control.faulted and "bad output: primary=-" in control.fault_reason
