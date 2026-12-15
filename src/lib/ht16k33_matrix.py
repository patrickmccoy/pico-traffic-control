"""Driver for Adafruit's 8x8 bi-color LED matrix with an HT16K33 I2C backpack.

Display RAM is 16 bytes: for each row y, byte 2*y holds the green LEDs and
byte 2*y+1 holds the red LEDs, one bit per column. Green and red together
make yellow.
"""

OFF = 0
GREEN = 1
RED = 2
YELLOW = 3  # GREEN | RED

_CMD_OSCILLATOR_ON = 0x21
_CMD_DISPLAY = 0x80  # | 1 for on, | blink bits
_CMD_BRIGHTNESS = 0xE0  # | 0..15

_COLORS = {".": OFF, "G": GREEN, "R": RED, "Y": YELLOW}


class BicolorMatrix8x8:
    def __init__(self, i2c, address=0x70, brightness=15):
        self._i2c = i2c
        self._address = address
        # Byte 0 is the display RAM start address; the 16 frame bytes follow.
        self._buf = bytearray(17)
        self._command(_CMD_OSCILLATOR_ON)
        self.brightness(brightness)
        self._command(_CMD_DISPLAY | 1)  # display on, no blinking
        self.show()

    def _command(self, cmd):
        self._i2c.writeto(self._address, bytes((cmd,)))

    def brightness(self, level):
        self._command(_CMD_BRIGHTNESS | max(0, min(15, level)))

    def fill(self, color):
        green = 0xFF if color & GREEN else 0
        red = 0xFF if color & RED else 0
        for y in range(8):
            self._buf[1 + 2 * y] = green
            self._buf[2 + 2 * y] = red

    def pixel(self, x, y, color):
        bit = 1 << x
        g = 1 + 2 * y
        r = g + 1
        if color & GREEN:
            self._buf[g] |= bit
        else:
            self._buf[g] &= ~bit
        if color & RED:
            self._buf[r] |= bit
        else:
            self._buf[r] &= ~bit

    def bitmap(self, rows):
        """Draw 8 strings of 8 characters: '.' off, 'G' green, 'R' red, 'Y' yellow."""
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                self.pixel(x, y, _COLORS[ch])

    def show(self):
        """Send the frame to the display."""
        self._i2c.writeto(self._address, self._buf)
