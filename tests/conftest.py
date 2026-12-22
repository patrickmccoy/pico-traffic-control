import asyncio
import time

import machine
import pytest

import config
import main

TICKS_PERIOD = 1 << 30  # MicroPython's ticks_ms() wraps at 2**30 ms (about 12.4 days)


@pytest.fixture(autouse=True)
def fresh_board():
    """Pins and the I2C bus keep their state between objects, so clear it per test."""
    machine.Pin.reset_all()
    machine.I2C.devices = set()
    machine.I2C.failing = set()
    machine.I2C.chips = {}


class FakeClock:
    """Stands in for MicroPython's time.ticks_* functions, wrap-around included,
    so code that compares raw tick values instead of using ticks_diff fails."""

    def __init__(self, start=0):
        self.now = start % TICKS_PERIOD

    def ticks_ms(self):
        return self.now

    def ticks_add(self, t, delta):
        return (t + delta) % TICKS_PERIOD

    def ticks_diff(self, a, b):
        half = TICKS_PERIOD // 2
        return (a - b + half) % TICKS_PERIOD - half

    def advance(self, ms):
        self.now = (self.now + ms) % TICKS_PERIOD


@pytest.fixture
def clock(monkeypatch):
    c = FakeClock()
    monkeypatch.setattr(time, "ticks_ms", c.ticks_ms, raising=False)
    monkeypatch.setattr(time, "ticks_add", c.ticks_add, raising=False)
    monkeypatch.setattr(time, "ticks_diff", c.ticks_diff, raising=False)
    return c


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


class FakeMcp23017:
    """The registers of an MCP23017's port A, with an LED to ground on each lamp pin."""

    IODIRA, GPIOA, OLATA = 0x00, 0x12, 0x14

    def __init__(self, address):
        self.lit_history = []
        self.power_cycle()
        machine.I2C.devices.add(address)
        machine.I2C.chips[address] = self

    def power_cycle(self):
        """Also what a low pulse on RESET does: every pin becomes an input."""
        self.registers = {self.IODIRA: 0xFF, self.OLATA: 0x00}

    @property
    def pins(self):
        # An input floats, and its LED pulls it low.
        return self.registers[self.OLATA] & ~self.registers[self.IODIRA] & 0xFF

    def write(self, register, data):
        (self.registers[register],) = data
        self.lit_history.append(self.pins)

    def read(self, register, length):
        assert length == 1
        return bytes([self.pins if register == self.GPIOA else self.registers[register]])


class FakeDisplay:
    """Records what WalkSignal draws; set fail to simulate an I2C error."""

    def __init__(self):
        self.frames = []
        self.counts = []
        self.fail = False

    def draw(self, rows, count=None):
        if self.fail:
            raise OSError(5, "EIO")
        self.frames.append(tuple(rows))
        self.counts.append(count)


class FakeOled:
    """Just the framebuf calls OledWalkDisplay uses."""

    def __init__(self, width=64, height=48):
        self.width = width
        self.height = height
        self.pixels = set()
        self.shown = 0

    def fill(self, c):
        self.pixels = set() if c == 0 else {(x, y) for x in range(self.width) for y in range(self.height)}

    def fill_rect(self, x, y, w, h, c):
        for i in range(x, x + w):
            for j in range(y, y + h):
                assert 0 <= i < self.width and 0 <= j < self.height, "drew off-screen"
                self.pixels.add((i, j))

    def show(self):
        self.shown += 1
