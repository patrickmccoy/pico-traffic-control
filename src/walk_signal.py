# walk_signal.py — pedestrian signal (hand / walking person) on a small display.
import time

DONT_WALK = "dont_walk"  # steady hand
WALK = "walk"  # steady walking person
PED_CLEAR = "ped_clear"  # flashing hand: finish crossing, don't start

# 16x16 icons: '#' lit, '.' dark.
HAND = (
    "................",
    "........##......",
    ".....##.##.##...",
    ".....##.##.##...",
    "..##.##.##.##...",
    "..##.##.##.##...",
    "..##.##.##.##...",
    "..##.##.##.##...",
    "..###########...",
    "..###########.##",
    "..#############.",
    "..############..",
    "..###########...",
    "...#########....",
    "....#######.....",
    "....#######.....",
)

PERSON = (
    "................",
    ".......##.......",
    "......####......",
    ".......##.......",
    "......###.......",
    ".....#####......",
    "....##.###......",
    "...##..###.#....",
    "...#...#####....",
    ".......###......",
    "......#####.....",
    ".....##...##....",
    "....##.....##...",
    "...##.......##..",
    "..##.........#..",
    "................",
)

BLANK = ("." * 16,) * 16


class OledWalkDisplay:
    """Draws walk-signal icons on a framebuf-based display such as ssd1306.SSD1306_I2C,
    scaled up and centred. On the 64x48 Micro OLED a 16x16 icon at scale 3 fills the height.
    """

    def __init__(self, oled, scale=3):
        self._oled = oled
        self._scale = scale

    def draw(self, rows):
        oled = self._oled
        s = self._scale
        x0 = (oled.width - len(rows[0]) * s) // 2
        y0 = (oled.height - len(rows) * s) // 2
        oled.fill(0)
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if ch == "#":
                    oled.fill_rect(x0 + x * s, y0 + y * s, s, s, 1)
        oled.show()


class WalkSignal:
    """Shows a pedestrian state on a display. Call tick() often while flashing.

    display is anything with draw(rows), e.g. OledWalkDisplay. show() and tick()
    raise OSError if the display can't be reached; the controller treats that
    as a fault. Pass display=None when it wasn't found at startup, and every
    update raises.

    bench=True is for testing without the display: nothing is drawn and state
    changes are printed instead. Never use it on a real crossing.
    """

    def __init__(self, display, flash_ms=500, bench=False):
        self._display = display
        self._flash_ms = flash_ms
        self.bench = bench
        self.state = None
        self._lit = False
        self._last_flash = time.ticks_ms()

    def show(self, state, now=None):
        if state not in (DONT_WALK, WALK, PED_CLEAR):
            raise ValueError(f"unknown walk state {state}")
        if self.bench and state != self.state:
            print("walk signal (bench mode):", state)
        self.state = state
        self._last_flash = time.ticks_ms() if now is None else now
        self._draw(PERSON if state == WALK else HAND)
        self._lit = True

    def tick(self, now):
        if self.state != PED_CLEAR:
            return
        if time.ticks_diff(now, self._last_flash) >= self._flash_ms:
            self._last_flash = now
            self._lit = not self._lit
            self._draw(HAND if self._lit else BLANK)

    def _draw(self, rows):
        if self.bench:
            return
        if self._display is None:
            raise OSError("walk signal display not connected")
        self._display.draw(rows)
