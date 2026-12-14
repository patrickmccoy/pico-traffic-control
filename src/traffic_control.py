# traffic_control.py — a red/yellow/green traffic light and a tick-driven controller.
import time

from machine import Pin

# Aspects a light can show. OFF and MIXED are only ever read back from the pins.
RED = "R"
YELLOW = "Y"
GREEN = "G"
OFF = "-"
MIXED = "?"

# Allowed aspect changes for one light between consecutive phases.
# A green must go through yellow before red; red may go straight to green.
ALLOWED_TRANSITIONS = {
    RED: (RED, GREEN),
    GREEN: (GREEN, YELLOW),
    YELLOW: (YELLOW, RED),
}


class Phase:
    def __init__(self, name, primary, secondary, duration_ms):
        self.name = name
        self.primary = primary
        self.secondary = secondary
        self.duration_ms = duration_ms


def standard_cycle(primary_green_ms, secondary_green_ms, yellow_ms, all_red_ms):
    """Two directions taking turns, with an all-red gap between them."""
    return [
        Phase("all red", RED, RED, all_red_ms),
        Phase("primary green", GREEN, RED, primary_green_ms),
        Phase("primary yellow", YELLOW, RED, yellow_ms),
        Phase("all red", RED, RED, all_red_ms),
        Phase("secondary green", RED, GREEN, secondary_green_ms),
        Phase("secondary yellow", RED, YELLOW, yellow_ms),
    ]


def validate_phases(phases, min_yellow_ms):
    """Raise ValueError if the phase table breaks a safety rule. Checked once at startup."""
    if not phases:
        raise ValueError("phase table is empty")
    count = len(phases)
    for i, phase in enumerate(phases):
        for aspect in (phase.primary, phase.secondary):
            if aspect not in ALLOWED_TRANSITIONS:
                raise ValueError(f"{phase.name}: unknown aspect {aspect}")
        if phase.primary != RED and phase.secondary != RED:
            raise ValueError(f"{phase.name}: both directions are released at once")
        if YELLOW in (phase.primary, phase.secondary) and phase.duration_ms < min_yellow_ms:
            raise ValueError(f"{phase.name}: yellow shorter than {min_yellow_ms} ms")
        if phase.duration_ms <= 0:
            raise ValueError(f"{phase.name}: duration must be positive")

        # The table loops, so the last phase must also lead legally into the first.
        nxt = phases[(i + 1) % count]
        for before, after, which in (
            (phase.primary, nxt.primary, "primary"),
            (phase.secondary, nxt.secondary, "secondary"),
        ):
            if after not in ALLOWED_TRANSITIONS[before]:
                raise ValueError(
                    f"{phase.name} -> {nxt.name}: {which} light cannot go {before} to {after}"
                )
        # One direction must not be released in the same phase the other one stops:
        # require an all-red phase between them.
        if (phase.primary != RED and nxt.secondary != RED) or (phase.secondary != RED and nxt.primary != RED):
            raise ValueError(f"{phase.name} -> {nxt.name}: no all-red gap between directions")


class TrafficControl:
    """Steps through a phase table. Call tick() often; it never blocks."""

    FAULT_FLASH_MS = 800

    def __init__(self, primary, secondary, phases, min_yellow_ms, walk_button=None):
        validate_phases(phases, min_yellow_ms)
        self.primary = primary
        self.secondary = secondary
        self.phases = phases
        self.walk_button = walk_button
        self.faulted = False
        self._index = 0
        self._phase_start = time.ticks_ms()
        self._last_flash = self._phase_start
        self._enter(0, self._phase_start)

    @property
    def phase(self):
        return self.phases[self._index]

    def tick(self):
        now = time.ticks_ms()
        if self.faulted:
            self._flash_fault(now)
            return

        if time.ticks_diff(now, self._phase_start) >= self.phase.duration_ms:
            self._enter((self._index + 1) % len(self.phases), now)

        self._check_outputs()

    def _enter(self, index, now):
        self._index = index
        self._phase_start = now
        phase = self.phases[index]
        # Turn the light that is stopping to red first, so the two
        # directions are never both released, even for an instant.
        for light, aspect in self._stop_first(phase):
            light.show(aspect)
        print("phase:", phase.name)

    def _stop_first(self, phase):
        pairs = [(self.primary, phase.primary), (self.secondary, phase.secondary)]
        if phase.primary != RED:
            pairs.reverse()
        return pairs

    def _check_outputs(self):
        """Read the pins back and fault if what is lit breaks the rules."""
        p = self.primary.aspect()
        s = self.secondary.aspect()
        if p in (OFF, MIXED) or s in (OFF, MIXED):
            self.fault(f"bad output: primary={p} secondary={s}")
        elif p != RED and s != RED:
            self.fault(f"conflict: primary={p} secondary={s}")
        elif p != self.phase.primary or s != self.phase.secondary:
            self.fault(f"outputs do not match phase {self.phase.name}")

    def fault(self, reason):
        """Latch into flashing red. Only a reset clears it."""
        if self.faulted:
            return
        print("FAULT:", reason)
        self.faulted = True
        self.primary.all_off()
        self.secondary.all_off()
        self._last_flash = time.ticks_ms()

    def _flash_fault(self, now):
        if time.ticks_diff(now, self._last_flash) >= self.FAULT_FLASH_MS:
            self._last_flash = now
            self.primary.toggle_red()
            self.secondary.toggle_red()


class TrafficLight:
    def __init__(self, red, yellow, green):
        self.red = Pin(red, Pin.OUT)
        self.yellow = Pin(yellow, Pin.OUT)
        self.green = Pin(green, Pin.OUT)

    def show(self, aspect):
        if aspect == RED:
            self.red_active()
        elif aspect == YELLOW:
            self.yellow_active()
        elif aspect == GREEN:
            self.green_active()
        else:
            raise ValueError(f"unknown aspect {aspect}")

    def aspect(self):
        """What the light is actually showing, read back from the pins."""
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

    def toggle_all(self):
        self.red.toggle()
        self.yellow.toggle()
        self.green.toggle()

    def toggle_red(self):
        self.red.toggle()

    def is_green_on(self):
        return self.green.value() == 1

    def all_off(self):
        self.red.off()
        self.yellow.off()
        self.green.off()

    def red_active(self):
        self.green.off()
        self.yellow.off()
        self.red.on()

    def yellow_active(self):
        self.green.off()
        self.red.off()
        self.yellow.on()

    def green_active(self):
        self.red.off()
        self.yellow.off()
        self.green.on()
