# walk_signal.py — pedestrian signal (hand / walking person) on a small display,
# with an optional countdown of the flashing-hand clearance interval.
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


# Seven-segment digits for the countdown: which of segments a-g each digit lights.
#    a
#  f   b
#    g
#  e   c
#    d
DIGIT_SEGMENTS = ("abcdef", "bc", "abdeg", "abcdg", "bcfg", "acdfg", "acdefg", "abc", "abcdefg", "abcdfg")
MAX_COUNT = 99


def segment_rects(segments, x, y, w, h, t):
    """The (x, y, w, h) rectangles that draw the given segments of a w x h digit
    with strokes t thick, its top-left corner at (x, y)."""
    half = h // 2
    rects = {
        "a": (x, y, w, t),
        "b": (x + w - t, y, t, half),
        "c": (x + w - t, y + half, t, h - half),
        "d": (x, y + h - t, w, t),
        "e": (x, y + half, t, h - half),
        "f": (x, y, t, half),
        "g": (x, y + half - t // 2, w, t),
    }
    return [rects[seg] for seg in segments]


class OledWalkDisplay:
    """Draws walk-signal icons on a framebuf-based display such as ssd1306.SSD1306_I2C.

    Without a countdown the icon is scaled up and centred; on the 64x48 Micro
    OLED a 16x16 icon at scale 3 fills the height. With countdown=True the
    screen is split like a combined countdown signal head: the icon at half
    size on the left, and the seconds left on the right in seven-segment
    digits, which are dark whenever there is no count to show.
    """

    DIGIT_W = 13
    DIGIT_H = 40
    STROKE = 3
    DIGIT_GAP = 4

    def __init__(self, oled, scale=3, countdown=False):
        self._oled = oled
        self._countdown = countdown
        self._scale = 2 if countdown else scale

    def draw(self, rows, count=None):
        oled = self._oled
        oled.fill(0)
        if self._countdown:
            half = oled.width // 2
            self._draw_icon(rows, half, 0)
            if count is not None:
                self._draw_count(count, half)
        else:
            self._draw_icon(rows, oled.width, 0)
        oled.show()

    def _draw_icon(self, rows, area_w, area_x):
        oled = self._oled
        s = self._scale
        x0 = area_x + (area_w - len(rows[0]) * s) // 2
        y0 = (oled.height - len(rows) * s) // 2
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if ch == "#":
                    oled.fill_rect(x0 + x * s, y0 + y * s, s, s, 1)

    def _draw_count(self, count, area_x):
        oled = self._oled
        w, h, gap = self.DIGIT_W, self.DIGIT_H, self.DIGIT_GAP
        count = max(0, min(MAX_COUNT, count))
        x0 = area_x + (oled.width - area_x - (2 * w + gap)) // 2
        y0 = (oled.height - h) // 2
        # Right-aligned: a single digit takes the ones place, as on a real signal.
        digits = ((0, count // 10), (1, count % 10)) if count >= 10 else ((1, count),)
        for slot, digit in digits:
            x = x0 + slot * (w + gap)
            for rect in segment_rects(DIGIT_SEGMENTS[digit], x, y0, w, h, self.STROKE):
                oled.fill_rect(*rect, 1)


class WalkSignal:
    """Shows a pedestrian state on a display. Call tick() often while flashing.

    display is anything with draw(rows, count), e.g. OledWalkDisplay. show()
    and tick() raise OSError if the display can't be reached; the controller
    treats that as a fault. Pass display=None when it wasn't found at startup,
    and every update raises.

    With countdown=True, the flashing-hand clearance shows the whole seconds
    left (rounded up, so it reaches 1, not 0, before the hand goes steady).
    The count is shown only during the clearance, and stays lit while the
    hand flashes.

    bench=True is for testing without the display: nothing is drawn and state
    changes are printed instead. Never use it on a real crossing.
    """

    def __init__(self, display, flash_ms=500, bench=False, countdown=False):
        self._display = display
        self._flash_ms = flash_ms
        self.bench = bench
        self.countdown = countdown
        self.state = None
        self.count = None  # seconds shown on the countdown, or None when dark
        self._lit = False
        self._last_flash = time.ticks_ms()
        self._clear_end = None

    def show(self, state, now=None, duration_ms=None):
        """Change state. duration_ms is how long a PED_CLEAR lasts, for the countdown."""
        if state not in (DONT_WALK, WALK, PED_CLEAR):
            raise ValueError(f"unknown walk state {state}")
        now = time.ticks_ms() if now is None else now
        if self.countdown and state == PED_CLEAR and duration_ms is not None:
            self._clear_end = time.ticks_add(now, duration_ms)
        else:
            self._clear_end = None
        count = self._count_at(now)
        if self.bench and (state != self.state or count != self.count):
            print("walk signal (bench mode):", state, "" if count is None else count)
        self.state = state
        self.count = count
        self._last_flash = now
        self._lit = True
        self._draw(PERSON if state == WALK else HAND)

    def tick(self, now):
        if self.state != PED_CLEAR:
            return
        changed = False
        if time.ticks_diff(now, self._last_flash) >= self._flash_ms:
            self._last_flash = now
            self._lit = not self._lit
            changed = True
        count = self._count_at(now)
        if count != self.count:
            if self.bench:
                print("walk signal (bench mode): countdown", count)
            self.count = count
            changed = True
        if changed:
            self._draw(HAND if self._lit else BLANK)

    def _count_at(self, now):
        if self._clear_end is None:
            return None
        left = time.ticks_diff(self._clear_end, now)
        return max(0, (left + 999) // 1000)

    def _draw(self, rows):
        if self.bench:
            return
        if self._display is None:
            raise OSError("walk signal display not connected")
        self._display.draw(rows, self.count)
