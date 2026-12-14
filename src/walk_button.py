# walk_button.py — a class to control a cross-walk button.
import time

from machine import Pin


class WalkButton:
    def __init__(self, pin, lockout_ms=200):
        self._pin = Pin(pin, Pin.IN, Pin.PULL_UP)
        self._lockout_ms = lockout_ms
        self._last_press = time.ticks_add(time.ticks_ms(), -lockout_ms)
        self._requested = False
        self._pin.irq(trigger=Pin.IRQ_FALLING, handler=self._on_press)

    def _on_press(self, pin):
        now = time.ticks_ms()
        if time.ticks_diff(now, self._last_press) < self._lockout_ms:
            return  # bounce from a press we already counted
        self._last_press = now
        self._requested = True

    def take_request(self):
        """Return True once per press, then clear it."""
        requested = self._requested
        self._requested = False
        return requested
