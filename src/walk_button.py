# walk_button.py — a class to control a cross-walk button.
import time

from machine import Pin


class WalkButton:
    """Counts each press once, however long it is held.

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
