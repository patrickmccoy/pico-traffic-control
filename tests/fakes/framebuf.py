"""Stand-in for MicroPython's framebuf, enough for the ssd1306 driver: draws
into the buffer in MONO_VLSB layout (each byte is a column of 8 pixels)."""

MONO_VLSB = 0


class FrameBuffer:
    def __init__(self, buffer, width, height, fmt):
        self._buf = buffer
        self._w = width
        self._h = height

    def pixel(self, x, y, c=None):
        if not (0 <= x < self._w and 0 <= y < self._h):
            return None
        i, bit = (y // 8) * self._w + x, 1 << (y % 8)
        if c is None:
            return 1 if self._buf[i] & bit else 0
        if c:
            self._buf[i] |= bit
        else:
            self._buf[i] &= ~bit & 0xFF
        return None

    def fill(self, c):
        value = 0xFF if c else 0
        for i in range(len(self._buf)):
            self._buf[i] = value

    def fill_rect(self, x, y, w, h, c):
        for xx in range(x, x + w):
            for yy in range(y, y + h):
                self.pixel(xx, yy, c)
