"""What the controller relies on from any driver (see src/devices.py).

Add each new driver to the lists below. The device-specific details belong in
the driver's own test file.
"""
import pytest
from conftest import FakeDisplay, FakeMcp23017
from machine import I2C, Pin

from devices import (
    DONT_WALK,
    GREEN,
    MIXED,
    OFF,
    PED_CLEAR,
    RED,
    WALK,
    YELLOW,
    CallInput,
    PedSignal,
    SignalHead,
)
from drivers.gpio import GpioCallInput, GpioSignalHead
from drivers.mcp23017 import Mcp23017SignalHead
from drivers.walk_display import WalkSignal
from traffic_control import Limits, TrafficControl, standard_cycle


class MemoryHead(SignalHead):
    """A head with no hardware behind it. force() sets lamps behind the controller's back."""

    def __init__(self):
        self.lit = set()

    def show(self, aspect):
        if aspect not in (RED, YELLOW, GREEN, OFF):
            raise ValueError(f"unknown aspect {aspect}")
        self.lit = set() if aspect == OFF else {aspect}

    def aspect(self):
        return OFF if not self.lit else MIXED if len(self.lit) > 1 else next(iter(self.lit))

    def force(self, *lit):
        self.lit = set(lit)


class MemoryCall(CallInput):
    def __init__(self):
        self.waiting = False

    def press(self):
        self.waiting = True

    def take_request(self):
        waiting, self.waiting = self.waiting, False
        return waiting


class MemoryPed(PedSignal):
    def show(self, state, now=None, duration_ms=None):
        if state not in (DONT_WALK, WALK, PED_CLEAR):
            raise ValueError(f"unknown walk state {state}")
        self.state = state

    def tick(self, now):
        pass


def gpio_head():
    """Returns a head, and a way to force its lamps from outside the driver."""
    pins = {RED: 6, YELLOW: 7, GREEN: 8}
    head = GpioSignalHead(*pins.values())

    def force(*lit):
        for aspect, pin in pins.items():
            Pin.levels[pin] = int(aspect in lit)

    return head, force


def mcp23017_head():
    chip = FakeMcp23017(0x20)

    def force(*lit):
        chip.registers = {chip.IODIRA: 0x00, chip.OLATA: sum({RED: 1, YELLOW: 2, GREEN: 4}[a] for a in lit)}

    return Mcp23017SignalHead(I2C(0), 0x20), force


def memory_head():
    head = MemoryHead()
    return head, head.force


def gpio_call():
    call = GpioCallInput(9)
    return call, Pin(9, Pin.IN, Pin.PULL_UP).press


def memory_call():
    call = MemoryCall()
    return call, call.press


HEADS = [gpio_head, mcp23017_head, memory_head]
PEDS = [
    lambda: WalkSignal(FakeDisplay()),
    lambda: WalkSignal(FakeDisplay(), countdown=True),
    lambda: WalkSignal(None, bench=True),
    MemoryPed,
]
CALLS = [gpio_call, memory_call]


@pytest.mark.parametrize("make", HEADS)
@pytest.mark.parametrize("before", [(), (RED,), (YELLOW,), (GREEN,), (RED, YELLOW, GREEN)])
@pytest.mark.parametrize("aspect", [RED, YELLOW, GREEN, OFF])
def test_head_shows_exactly_what_was_asked_whatever_was_lit(clock, make, before, aspect):
    head, force = make()
    force(*before)
    head.show(aspect)
    assert head.aspect() == aspect


@pytest.mark.parametrize("make", HEADS)
@pytest.mark.parametrize("lit, seen", [((), OFF), ((GREEN,), GREEN), ((RED, GREEN), MIXED), ((YELLOW, GREEN), MIXED)])
def test_head_reports_the_real_lamps_not_the_last_command(clock, make, lit, seen):
    head, force = make()
    head.show(RED)
    force(*lit)
    assert head.aspect() == seen


@pytest.mark.parametrize("make", HEADS)
@pytest.mark.parametrize("bad", ["B", MIXED, None])
def test_head_refuses_an_unknown_aspect_and_changes_nothing(clock, make, bad):
    head, _ = make()
    head.show(GREEN)
    with pytest.raises(ValueError, match="unknown aspect"):
        head.show(bad)
    assert head.aspect() == GREEN


@pytest.mark.parametrize("make", PEDS)
def test_ped_signal_reports_its_state(clock, make):
    ped = make()
    assert ped.state is None and ped.count is None
    for state in (DONT_WALK, WALK, PED_CLEAR, DONT_WALK):
        ped.show(state, clock.now, 5000)
        ped.tick(clock.now)
        assert ped.state == state
        assert ped.count is None or state == PED_CLEAR
    ped.show(WALK)  # both optional arguments left out
    assert ped.state == WALK
    with pytest.raises(ValueError, match="unknown walk state"):
        ped.show("run")


@pytest.mark.parametrize("make", CALLS)
def test_a_call_is_reported_once(clock, make):
    call, press = make()
    assert not call.take_request()
    press()
    assert call.take_request()
    assert not call.take_request()


@pytest.mark.parametrize("use", [
    lambda: SignalHead().show(RED),
    lambda: SignalHead().aspect(),
    lambda: PedSignal().show(WALK),
    lambda: PedSignal().tick(0),
    lambda: CallInput().take_request(),
])
def test_a_driver_missing_a_method_says_so(use):
    with pytest.raises(NotImplementedError):
        use()


def test_the_controller_needs_nothing_beyond_the_interfaces(clock):
    """A full cycle with a walk, then a fault, on devices that share no code with the real drivers."""
    primary, secondary, ped, call = MemoryHead(), MemoryHead(), MemoryPed(), MemoryCall()
    control = TrafficControl(primary, secondary, ped, standard_cycle(8000, 5000, 2000, 1000, 7000, 10000),
                             Limits(2000, 2000, 1000, 4000, 3000), walk_button=call, startup_flash_ms=5000)
    call.press()
    seen = set()
    for _ in range(60_000 // 50):
        clock.advance(50)
        control.tick()
        seen.add((primary.aspect(), secondary.aspect(), ped.state))
    assert not control.faulted
    assert {(GREEN, RED, DONT_WALK), (RED, GREEN, DONT_WALK), (RED, RED, WALK), (RED, RED, PED_CLEAR)} <= seen
    assert control.snapshot()["walk"]["bench_mode"] is False
    assert not Pin.writes
    secondary.force(GREEN, RED)
    clock.advance(50)
    control.tick()
    assert control.faulted and (primary.aspect(), secondary.aspect()) == (OFF, OFF)
