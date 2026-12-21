"""Just enough of MicroPython's machine module to run the controller on a computer."""

from typing import ClassVar


class Pin:
    OUT = 1
    IN = 0
    PULL_UP = 1
    IRQ_FALLING = 4

    def __init__(self, pin, mode=OUT, pull=None, value=None):
        self.id = pin
        self._value = 1 if (mode == Pin.IN and pull == Pin.PULL_UP) else 0
        if value is not None:
            self._value = 1 if value else 0
        self.handler = None

    def value(self, v=None):
        if v is None:
            return self._value
        self._value = 1 if v else 0
        return None

    def on(self):
        self._value = 1

    def off(self):
        self._value = 0

    def toggle(self):
        self._value ^= 1

    def irq(self, trigger=None, handler=None):
        self.handler = handler

    def press(self):
        """Test helper: simulate a falling edge."""
        self._value = 0
        if self.handler:
            self.handler(self)
        self._value = 1


class I2C:
    """An I2C bus. Devices at the addresses in I2C.devices acknowledge; writes
    to any other address fail as on real hardware (OSError ENODEV)."""

    devices: ClassVar[set] = set()  # set by tests: e.g. {0x3D} for the walk OLED

    def __init__(self, *args, **kwargs):
        self.writes = []

    def scan(self):
        return sorted(I2C.devices)

    def writeto(self, addr, buf):
        self._check(addr)
        self.writes.append(bytes(buf))

    def writevto(self, addr, bufs):
        self._check(addr)
        self.writes.append(b"".join(bytes(b) for b in bufs))

    def _check(self, addr):
        if addr not in I2C.devices:
            raise OSError(19, "ENODEV")


class _Memory:
    """machine.mem32: 32-bit registers that read 0 until written."""

    def __init__(self):
        self.regs = {}

    def __getitem__(self, addr):
        return self.regs.get(addr, 0)

    def __setitem__(self, addr, value):
        self.regs[addr] = value & 0xFFFFFFFF


mem32 = _Memory()


class WDT:
    """Records feeds; the real one resets the board if they stop."""

    def __init__(self, id=0, timeout=5000):
        self.timeout = timeout
        self.feeds = 0
        mem32[0x40058000] = mem32[0x40058000] | (1 << 30)

    def feed(self):
        self.feeds += 1
