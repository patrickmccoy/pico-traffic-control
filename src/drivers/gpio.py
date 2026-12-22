# gpio.py — devices wired straight to the Pico's pins.
import time

from machine import Pin

from devices import GREEN, MIXED, OFF, RED, YELLOW, CallInput, SignalHead


class GpioSignalHead(SignalHead):
    """Three LEDs, each on its own pin."""

    def __init__(self, red, yellow, green):
        self.red = Pin(red, Pin.OUT)
        self.yellow = Pin(yellow, Pin.OUT)
        self.green = Pin(green, Pin.OUT)

    def show(self, aspect):
        if aspect not in (RED, YELLOW, GREEN, OFF):
            raise ValueError(f"unknown aspect {aspect}")
        lamps = ((GREEN, self.green), (RED, self.red), (YELLOW, self.yellow))
        for colour, pin in lamps:
            if colour != aspect:
                pin.off()
        for colour, pin in lamps:
            if colour == aspect:
                pin.on()

    def aspect(self):
        lit = (self.red.value(), self.yellow.value(), self.green.value())
        if lit == (1, 0, 0):
            return RED
        if lit == (0, 1, 0):
            return YELLOW
        if lit == (0, 0, 1):
            return GREEN
        if lit == (0, 0, 0):
            return OFF
        return MIXED


class GpioCallInput(CallInput):
    """A push button to ground. Counts each press once, however long it is held.

    An interrupt catches the press, so even a quick one between ticks counts.
    The contacts bounce on release as well as on press, so after a press the
    button is ignored until it has read released for lockout_ms.
    take_request() watches for that: call it every tick.
    """

    def __init__(self, pin, lockout_ms=200):
        self._pin = Pin(pin, Pin.IN, Pin.PULL_UP)
        self._lockout_ms = lockout_ms
        self._requested = False
        self._last_low = time.ticks_ms()  # when the button was last seen pressed
        self._down = self._pin.value() == 0  # held since before startup: not a new press
        self._pin.irq(trigger=Pin.IRQ_FALLING, handler=self._on_press)

    def _on_press(self, pin):
        self._last_low = time.ticks_ms()
        if self._down:
            return  # bounce, from a press we already counted or its release
        self._down = True
        self._requested = True

    def take_request(self):
        """Return True once per press, then clear it."""
        if self._down:
            now = time.ticks_ms()
            if self._pin.value() == 0:
                self._last_low = now
            elif time.ticks_diff(now, self._last_low) >= self._lockout_ms:
                self._down = False
        requested = self._requested
        self._requested = False
        return requested
