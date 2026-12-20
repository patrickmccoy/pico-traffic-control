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
