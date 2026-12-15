# traffic_control.py — a red/yellow/green traffic light and a tick-driven controller.
import time

from machine import Pin

from walk_signal import DONT_WALK, PED_CLEAR, WALK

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

# Allowed walk-signal changes between consecutive phases.
# WALK must always be followed by the flashing-hand clearance interval.
ALLOWED_PED_TRANSITIONS = {
    DONT_WALK: (DONT_WALK, WALK),
    WALK: (WALK, PED_CLEAR),
    PED_CLEAR: (PED_CLEAR, DONT_WALK),
}


class Phase:
    """One step of the cycle.

    on_demand phases only run when a walk has been requested; a run of
    consecutive on_demand phases is skipped (or run) as a group.
    """

    def __init__(self, name, primary, secondary, duration_ms, ped=DONT_WALK, on_demand=False):
        self.name = name
        self.primary = primary
        self.secondary = secondary
        self.duration_ms = duration_ms
        self.ped = ped
        self.on_demand = on_demand


def walk_slot(walk_ms, ped_clear_ms):
    """An exclusive pedestrian interval: all traffic red, walk then flashing hand."""
    return [
        Phase("walk", RED, RED, walk_ms, ped=WALK, on_demand=True),
        Phase("ped clearance", RED, RED, ped_clear_ms, ped=PED_CLEAR, on_demand=True),
    ]


def standard_cycle(primary_green_ms, secondary_green_ms, yellow_ms, all_red_ms, walk_ms, ped_clear_ms):
    """Two directions taking turns, with an on-demand walk slot after each one."""
    return (
        [
            Phase("all red", RED, RED, all_red_ms),
            Phase("primary green", GREEN, RED, primary_green_ms),
            Phase("primary yellow", YELLOW, RED, yellow_ms),
        ]
        + walk_slot(walk_ms, ped_clear_ms)
        + [
            Phase("all red", RED, RED, all_red_ms),
            Phase("secondary green", RED, GREEN, secondary_green_ms),
            Phase("secondary yellow", RED, YELLOW, yellow_ms),
        ]
        + walk_slot(walk_ms, ped_clear_ms)
    )


def validate_phases(phases, min_yellow_ms):
    """Raise ValueError if the phase table breaks a safety rule. Checked once at startup.

    The sequence is checked twice, with every walk slot run and with every one
    skipped, so it is legal whether or not anyone presses the button.
    """
    if not phases:
        raise ValueError("phase table is empty")
    if all(p.on_demand for p in phases):
        raise ValueError("every phase is on demand")
    for phase in phases:
        _validate_phase(phase, min_yellow_ms)
    _validate_sequence(phases)
    _validate_sequence([p for p in phases if not p.on_demand])


def _validate_phase(phase, min_yellow_ms):
    for aspect in (phase.primary, phase.secondary):
        if aspect not in ALLOWED_TRANSITIONS:
            raise ValueError(f"{phase.name}: unknown aspect {aspect}")
    if phase.ped not in ALLOWED_PED_TRANSITIONS:
        raise ValueError(f"{phase.name}: unknown walk state {phase.ped}")
    if phase.primary != RED and phase.secondary != RED:
        raise ValueError(f"{phase.name}: both directions are released at once")
    if phase.ped != DONT_WALK and (phase.primary != RED or phase.secondary != RED):
        raise ValueError(f"{phase.name}: walk signal on while traffic is released")
    if YELLOW in (phase.primary, phase.secondary) and phase.duration_ms < min_yellow_ms:
        raise ValueError(f"{phase.name}: yellow shorter than {min_yellow_ms} ms")
    if phase.duration_ms <= 0:
        raise ValueError(f"{phase.name}: duration must be positive")


def _validate_sequence(phases):
    count = len(phases)
    for i, phase in enumerate(phases):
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
        if nxt.ped not in ALLOWED_PED_TRANSITIONS[phase.ped]:
            raise ValueError(f"{phase.name} -> {nxt.name}: walk signal cannot go {phase.ped} to {nxt.ped}")
        # One direction must not be released in the same phase the other one stops:
        # require an all-red phase between them.
        if (phase.primary != RED and nxt.secondary != RED) or (phase.secondary != RED and nxt.primary != RED):
            raise ValueError(f"{phase.name} -> {nxt.name}: no all-red gap between directions")
        # Traffic must not be released straight out of the pedestrian clearance.
        if phase.ped != DONT_WALK and (nxt.primary != RED or nxt.secondary != RED):
            raise ValueError(f"{phase.name} -> {nxt.name}: no all-red gap after the walk")


class TrafficControl:
    """Steps through a phase table. Call tick() often; it never blocks."""

    FAULT_FLASH_MS = 800

    def __init__(
        self, primary, secondary, walk_signal, phases, min_yellow_ms, walk_button=None, status_led=None
    ):
        validate_phases(phases, min_yellow_ms)
        self.primary = primary
        self.secondary = secondary
        self.walk_signal = walk_signal
        self.phases = phases
        self.walk_button = walk_button
        self.status_led = status_led
        self.faulted = False
        self.fault_reason = None
        self.walk_pending = False
        self._index = 0
        self._phase_start = time.ticks_ms()
        self._last_flash = self._phase_start
        self._enter(0, self._phase_start)

    @property
    def phase(self):
        return self.phases[self._index]

    def tick(self):
        now = time.ticks_ms()
        if self.status_led is not None:
            self.status_led.tick(now)
        if self.faulted:
            self._flash_fault(now)
            return

        self._poll_walk_button(now)

        if time.ticks_diff(now, self._phase_start) >= self.phase.duration_ms:
            self._enter(self._next_index(), now)
            if self.faulted:
                return

        try:
            self.walk_signal.tick(now)
        except OSError as e:
            self.fault(f"walk signal display error: {e}")
            return

        self._check_outputs()

    def _poll_walk_button(self, now):
        if self.walk_button is None or not self.walk_button.take_request():
            return
        if self.phase.ped == WALK:
            return  # already walking; nothing to request
        self.walk_pending = True
        print("walk requested")
        if self.status_led is not None:
            self.status_led.acknowledge(now)

    def _next_index(self):
        """The next phase, skipping a walk slot nobody asked for."""
        count = len(self.phases)
        nxt = (self._index + 1) % count
        starting_slot = self.phases[nxt].on_demand and not self.phase.on_demand
        if starting_slot:
            if self.walk_pending:
                self.walk_pending = False  # this slot serves the request
            else:
                while self.phases[nxt].on_demand:
                    nxt = (nxt + 1) % count
        return nxt

    def _enter(self, index, now):
        self._index = index
        self._phase_start = now
        phase = self.phases[index]
        print("phase:", phase.name)
        # Stop pedestrians before releasing traffic, and stop traffic before
        # releasing pedestrians, so the two are never both released.
        if phase.ped == DONT_WALK and not self._show_ped(phase.ped, now):
            return
        # Turn the light that is stopping to red first, so the two
        # directions are never both released, even for an instant.
        for light, aspect in self._stop_first(phase):
            light.show(aspect)
        if phase.ped != DONT_WALK:
            self._show_ped(phase.ped, now)

    def _show_ped(self, state, now):
        """Set the walk signal. Returns False (after faulting) if the display failed."""
        try:
            self.walk_signal.show(state, now)
        except OSError as e:
            self.fault(f"walk signal display error: {e}")
            return False
        return True

    def _stop_first(self, phase):
        pairs = [(self.primary, phase.primary), (self.secondary, phase.secondary)]
        if phase.primary != RED:
            pairs.reverse()
        return pairs

    def _check_outputs(self):
        """Read the pins back and fault if what is lit breaks the rules."""
        p = self.primary.aspect()
        s = self.secondary.aspect()
        ped = self.walk_signal.state
        if p in (OFF, MIXED) or s in (OFF, MIXED):
            self.fault(f"bad output: primary={p} secondary={s}")
        elif p != RED and s != RED:
            self.fault(f"conflict: primary={p} secondary={s}")
        elif ped != DONT_WALK and (p != RED or s != RED):
            self.fault(f"conflict: walk signal {ped} with primary={p} secondary={s}")
        elif p != self.phase.primary or s != self.phase.secondary or ped != self.phase.ped:
            self.fault(f"outputs do not match phase {self.phase.name}")

    def fault(self, reason):
        """Latch into flashing red with a steady don't-walk hand. Only a reset clears it."""
        if self.faulted:
            return
        print("FAULT:", reason)
        self.faulted = True
        self.fault_reason = reason
        self.walk_pending = False
        self.primary.all_off()
        self.secondary.all_off()
        try:
            self.walk_signal.show(DONT_WALK)
        except OSError:
            pass  # display is unreachable; nothing more we can do with it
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
