"""Just enough of MicroPython's machine module to run the controller on a computer."""


class Pin:
    OUT = 1
    IN = 0
    PULL_UP = 1
    IRQ_FALLING = 4

    def __init__(self, pin, mode=OUT, pull=None):
        self.id = pin
        self._value = 1 if (mode == Pin.IN and pull == Pin.PULL_UP) else 0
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
    def __init__(self, *args, **kwargs):
        pass
