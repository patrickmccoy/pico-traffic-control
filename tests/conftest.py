import time

import pytest


class FakeClock:
    """Stands in for MicroPython's time.ticks_* functions."""

    def __init__(self):
        self.now = 0

    def ticks_ms(self):
        return self.now

    def ticks_add(self, t, delta):
        return t + delta

    def ticks_diff(self, a, b):
        return a - b

    def advance(self, ms):
        self.now += ms


@pytest.fixture
def clock(monkeypatch):
    c = FakeClock()
    monkeypatch.setattr(time, "ticks_ms", c.ticks_ms, raising=False)
    monkeypatch.setattr(time, "ticks_add", c.ticks_add, raising=False)
    monkeypatch.setattr(time, "ticks_diff", c.ticks_diff, raising=False)
    return c


class FakeI2C:
    def __init__(self):
        self.writes = []
        self.fail = False

    def writeto(self, address, data):
        if self.fail:
            raise OSError(5, "EIO")
        self.writes.append((address, bytes(data)))
