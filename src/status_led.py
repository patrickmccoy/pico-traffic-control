# status_led.py — onboard LED: steady on while running, rapid blink to acknowledge a walk request.
import time

from machine import Pin


class StatusLed:
    def __init__(self, pin, ack_ms=1000, toggle_ms=100):
        self._led = Pin(pin, Pin.OUT)
        self._ack_ms = ack_ms
        self._toggle_ms = toggle_ms
        self._ack_until = None
        self._last_toggle = 0
        self._led.on()

    def acknowledge(self, now):
        """Start (or restart) the rapid-blink acknowledgement."""
        self._ack_until = time.ticks_add(now, self._ack_ms)
        self._last_toggle = now
        self._led.off()

    def tick(self, now):
        if self._ack_until is None:
            return
        if time.ticks_diff(now, self._ack_until) >= 0:
            self._ack_until = None
            self._led.on()
        elif time.ticks_diff(now, self._last_toggle) >= self._toggle_ms:
            self._last_toggle = now
            self._led.toggle()
