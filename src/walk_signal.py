# walk_signal.py — pedestrian signal (hand / walking person) on the 8x8 matrix.
import time

DONT_WALK = "dont_walk"  # steady red hand
WALK = "walk"  # steady green walking person
PED_CLEAR = "ped_clear"  # flashing red hand: finish crossing, don't start

HAND = (
    "..R.R.R.",
    "..R.R.R.",
    "..R.R.R.",
    "R.RRRRR.",
    ".RRRRRR.",
    ".RRRRRR.",
    "..RRRRR.",
    "..RRRR..",
)

PERSON = (
    "....GG..",
    "....GG..",
    "...GG...",
    "..GGGG..",
    ".G.GG.G.",
    "...G.G..",
    "..G...G.",
    ".G.....G",
)

BLANK = ("........",) * 8


class WalkSignal:
    """Shows a pedestrian state on the matrix. Call tick() often while flashing.

    show() and tick() raise OSError if the display can't be reached; the
    controller treats that as a fault. Pass matrix=None when the display
    wasn't found at startup, and every update raises.

    bench=True is for testing without the matrix: nothing is drawn and state
    changes are printed instead. Never use it on a real crossing.
    """

    def __init__(self, matrix, flash_ms=500, bench=False):
        self._matrix = matrix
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
        if self._matrix is None:
            raise OSError("walk signal display not connected")
        self._matrix.bitmap(rows)
        self._matrix.show()
