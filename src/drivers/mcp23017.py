# mcp23017.py — signal heads on MCP23017 I2C expanders, one chip per head.
#
# For the prototype in docs/design/prototype.md. The chip keeps its outputs if
# the Pico hangs or the bus fails, so wire its RESET pin to the Pico with a
# pull-down (see MCP23017_RESET_PIN in config.py).
from devices import GREEN, MIXED, OFF, RED, YELLOW, SignalHead

# Register addresses in the chip's power-on layout (IOCON.BANK = 0).
IODIRA = 0x00  # 1 = input, 0 = output; all inputs after a reset
GPIOA = 0x12  # the levels really on the pins
OLATA = 0x14  # the levels asked for

# Lamps on GPA0-2 (pins 21-23), lit when high.
LAMPS = {OFF: 0b000, RED: 0b001, YELLOW: 0b010, GREEN: 0b100}
LAMP_MASK = 0b111


class Mcp23017SignalHead(SignalHead):
    """Three LEDs on port A of an MCP23017. Raises OSError if it doesn't answer."""

    def __init__(self, i2c, address):
        # Don't touch the chip here: if it is missing, the controller's first
        # show() faults and the other head still flashes red.
        self._i2c = i2c
        self._address = address

    def show(self, aspect):
        if aspect not in LAMPS:
            raise ValueError(f"unknown aspect {aspect}")
        # One write changes all three lamps together, so two are never lit at once.
        self._write(OLATA, LAMPS[aspect])
        # Every time, not only at startup: a chip that lost power comes back
        # with its pins as inputs. After OLATA, so no old value is driven.
        self._write(IODIRA, 0xFF & ~LAMP_MASK)

    def aspect(self):
        lit = self._i2c.readfrom_mem(self._address, GPIOA, 1)[0] & LAMP_MASK
        for aspect, lamps in LAMPS.items():
            if lit == lamps:
                return aspect
        return MIXED

    def _write(self, register, value):
        self._i2c.writeto_mem(self._address, register, bytes((value,)))
