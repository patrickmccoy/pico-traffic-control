"""Just enough of MicroPython's machine module to run the controller on a computer."""

from typing import ClassVar


class Pin:
    """A GPIO pin. State belongs to the pin number, as on the board: two Pin
    objects for the same number drive the same output."""

    OUT = 1
    IN = 0
    PULL_UP = 1
    IRQ_FALLING = 4

    levels: ClassVar[dict] = {}
    handlers: ClassVar[dict] = {}
    writes: ClassVar[list] = []  # every (pin number, level) written, in order
    on_write = None  # set by tests: called after every write

    @classmethod
    def reset_all(cls):
        cls.levels.clear()
        cls.handlers.clear()
        cls.writes.clear()
        cls.on_write = None

    def __init__(self, pin, mode=OUT, pull=None, value=None):
        self.id = pin
        Pin.levels.setdefault(pin, 1 if (mode == Pin.IN and pull == Pin.PULL_UP) else 0)
        if value is not None:
            self._write(value)

    def _write(self, v):
        Pin.levels[self.id] = 1 if v else 0
        Pin.writes.append((self.id, Pin.levels[self.id]))
        if Pin.on_write:
            Pin.on_write()

    def value(self, v=None):
        if v is None:
            return Pin.levels[self.id]
        self._write(v)
        return None

    def on(self):
        self._write(1)

    def off(self):
        self._write(0)

    def toggle(self):
        self._write(not Pin.levels[self.id])

    def irq(self, trigger=None, handler=None):
        Pin.handlers[self.id] = handler

    # Test helpers: a button to ground on an input with a pull-up.

    def hold(self, bounces=0):
        """Press and keep holding: a falling edge, then any contact bounce."""
        for _ in range(bounces + 1):
            Pin.levels[self.id] = 1
            Pin.levels[self.id] = 0
            if self.id in Pin.handlers:
                Pin.handlers[self.id](self)

    def release(self, bounces=0):
        """Let go. Each bounce is another falling edge."""
        if bounces:
            self.hold(bounces - 1)
        Pin.levels[self.id] = 1

    def press(self):
        """A quick press and release."""
        self.hold()
        self.release()


class I2C:
    """An I2C bus. Devices at the addresses in I2C.devices acknowledge; writes
    to any other address fail as on real hardware (OSError ENODEV). Tests can
    change both sets at any time to unplug a device, plug it back in, or make
    its writes fail part way (OSError EIO).

    chips holds simulated chips by address, for the *_mem calls: anything with
    write(register, data) and read(register, length)."""

    devices: ClassVar[set] = set()  # set by tests: e.g. {0x3D} for the walk OLED
    failing: ClassVar[set] = set()
    chips: ClassVar[dict] = {}

    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs
        self.writes = []

    def scan(self):
        return sorted(I2C.devices)

    def writeto(self, addr, buf):
        self._check(addr)
        self.writes.append(bytes(buf))

    def writevto(self, addr, bufs):
        self._check(addr)
        self.writes.append(b"".join(bytes(b) for b in bufs))

    def writeto_mem(self, addr, register, buf):
        self._check(addr)
        I2C.chips[addr].write(register, bytes(buf))

    def readfrom_mem(self, addr, register, length):
        self._check(addr)
        return I2C.chips[addr].read(register, length)

    def _check(self, addr):
        if addr not in I2C.devices:
            raise OSError(19, "ENODEV")
        if addr in I2C.failing:
            raise OSError(5, "EIO")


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
