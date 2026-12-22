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


class Limits:
    """The shortest each kind of phase may be, in milliseconds."""

    def __init__(self, green_ms, yellow_ms, all_red_ms, walk_ms, ped_clear_ms):
        self.green_ms = green_ms
        self.yellow_ms = yellow_ms
        self.all_red_ms = all_red_ms
        self.walk_ms = walk_ms
        self.ped_clear_ms = ped_clear_ms

    def minimum(self, phase):
        """(what the phase is, the shortest it may be)."""
        if phase.ped == WALK:
            return "walk", self.walk_ms
        if phase.ped == PED_CLEAR:
            return "walk clearance", self.ped_clear_ms
        if YELLOW in (phase.primary, phase.secondary):
            return "yellow", self.yellow_ms
        if GREEN in (phase.primary, phase.secondary):
            return "green", self.green_ms
        return "all red", self.all_red_ms


def validate_phases(phases, limits):
    """Raise ValueError if the phase table breaks a safety rule. Checked once at startup.

    The sequence is checked twice, with every walk slot run and with every one
    skipped, so it is legal whether or not anyone presses the button.
    """
    if not phases:
        raise ValueError("phase table is empty")
    if all(p.on_demand for p in phases):
        raise ValueError("every phase is on demand")
    for phase in phases:
        _validate_phase(phase, limits)
    first = phases[0]
    if first.primary != RED or first.secondary != RED or first.ped != DONT_WALK or first.on_demand:
        raise ValueError(f"{first.name}: the first phase must be an all-red that always runs")
    _validate_sequence(phases)
    _validate_sequence([p for p in phases if not p.on_demand])


def _validate_phase(phase, limits):
    for aspect in (phase.primary, phase.secondary):
        if aspect not in ALLOWED_TRANSITIONS:
            raise ValueError(f"{phase.name}: unknown aspect {aspect}")
    if phase.ped not in ALLOWED_PED_TRANSITIONS:
        raise ValueError(f"{phase.name}: unknown walk state {phase.ped}")
    if phase.primary != RED and phase.secondary != RED:
        raise ValueError(f"{phase.name}: both directions are released at once")
    if phase.ped != DONT_WALK and (phase.primary != RED or phase.secondary != RED):
        raise ValueError(f"{phase.name}: walk signal on while traffic is released")
    if phase.duration_ms <= 0:
        raise ValueError(f"{phase.name}: duration must be positive")
    kind, minimum = limits.minimum(phase)
    if phase.duration_ms < minimum:
        raise ValueError(f"{phase.name}: {kind} shorter than {minimum} ms")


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
    MAX_EVENTS = 100
    LATE_LOG_MS = 500  # gaps this long between ticks go in the event log

    def __init__(
        self,
        primary,
        secondary,
        walk_signal,
        phases,
        limits,
        walk_button=None,
        status_led=None,
        tick_ms=50,
        startup_flash_ms=0,
    ):
        validate_phases(phases, limits)
        self.primary = primary
        self.secondary = secondary
        self.walk_signal = walk_signal
        self.phases = phases
        self.walk_button = walk_button
        self.status_led = status_led
        self.faulted = False
        self.fault_reason = None
        self.fault_at_ms = None
        self.on_fault = None  # called with (reason, uptime_ms) when a fault latches
        self.walk_pending = False
        self.last_walk_press_ms = None
        # Event log for the status page: (seq, uptime_ms, message), oldest first.
        self.events = []
        self._event_seq = 0
        # Uptime is accumulated tick by tick, so it survives ticks_ms wrapping.
        self._uptime_ms = 0
        self._last_tick = time.ticks_ms()
        # Tick timing: a tick is "late" if the gap since the last one is over twice the target.
        self._tick_ms = tick_ms
        self.tick_count = 0
        self.last_gap_ms = 0
        self.max_gap_ms = 0
        self.late_ticks = 0
        self._index = 0
        self._phase_start = self._last_tick
        self._last_flash = self._phase_start
        self._reds_lit = False  # which half of the red flash we are in
        self.log("controller started")
        # Like a real controller, flash red for a while after every power-up or
        # reset before starting the cycle.
        self._startup_flash_ms = startup_flash_ms
        self.starting = startup_flash_ms > 0
        if self.starting:
            self.log(f"startup flash ({startup_flash_ms // 1000} s)")
            dark = self._command("primary", self.primary, OFF) and self._command("secondary", self.secondary, OFF)
            if dark and self._show_ped(DONT_WALK, self._phase_start):
                self._flash_reds(self._phase_start, force=True)
        else:
            self._enter(0, self._phase_start)

    @property
    def phase(self):
        return self.phases[self._index]

    @property
    def uptime_ms(self):
        return self._uptime_ms + time.ticks_diff(time.ticks_ms(), self._last_tick)

    def log(self, message):
        """Print a message and keep it in the event log."""
        print(message)
        self._event_seq += 1
        self.events.append((self._event_seq, self.uptime_ms, message))
        if len(self.events) > self.MAX_EVENTS:
            self.events.pop(0)

    def tick(self):
        now = time.ticks_ms()
        self._record_tick(now)
        if self.status_led is not None:
            self.status_led.tick(now)
        if self.faulted:
            self._flash_reds(now)
            return

        self._poll_walk_button(now)

        if self.starting:
            self._startup_tick(now)
            return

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

    def _record_tick(self, now):
        gap = time.ticks_diff(now, self._last_tick)
        self._last_tick = now
        self._uptime_ms += gap
        self.tick_count += 1
        self.last_gap_ms = gap
        self.max_gap_ms = max(self.max_gap_ms, gap)
        if gap > 2 * self._tick_ms:
            self.late_ticks += 1
        if gap >= self.LATE_LOG_MS:
            self.log(f"late tick: {gap} ms in {self.state_name}")

    @property
    def state_name(self):
        if self.faulted:
            return "fault flash"
        if self.starting:
            return "startup flash"
        return self.phase.name

    def _startup_tick(self, now):
        if time.ticks_diff(now, self._phase_start) >= self._startup_flash_ms:
            self.starting = False
            self.log("startup flash done")
            self._enter(0, now)
            return
        self._flash_reds(now)
        if self.faulted:
            return
        # Only red may light during the startup flash, with the hand steady.
        for name, light in (("primary", self.primary), ("secondary", self.secondary)):
            aspect = light.aspect()
            if aspect not in (RED, OFF):
                self.fault(f"startup flash: {name} showing {aspect}")
                return
        if self.walk_signal.state != DONT_WALK:
            self.fault(f"startup flash: walk signal {self.walk_signal.state}")

    def _poll_walk_button(self, now):
        if self.walk_button is None or not self.walk_button.take_request():
            return
        if self.phase.ped == WALK:
            return  # already walking; nothing to request
        self.walk_pending = True
        self.last_walk_press_ms = self.uptime_ms
        self.log("walk requested")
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
        self.log("phase: " + phase.name)
        # Stop pedestrians before releasing traffic, and stop traffic before
        # releasing pedestrians, so the two are never both released.
        if phase.ped == DONT_WALK and not self._show_ped(phase.ped, now):
            return
        # Turn the light that is stopping to red first, so the two
        # directions are never both released, even for an instant.
        for name, light, aspect in self._stop_first(phase):
            if not self._command(name, light, aspect):
                return
        if phase.ped != DONT_WALK:
            self._show_ped(phase.ped, now)

    def _command(self, name, light, aspect):
        """Set a light (OFF for dark). Returns False (after faulting) if it can't be written.

        GPIO writes don't fail, but lights on a bus can. In fault mode this
        still contains the error, so one dead light never stops the others.
        """
        try:
            if aspect == OFF:
                light.all_off()
            else:
                light.show(aspect)
        except Exception as e:  # noqa: BLE001 — whatever went wrong, the other lights must still be made safe
            self.fault(f"{name} light error: {e!r}")
            return False
        return True

    def _show_ped(self, state, now):
        """Set the walk signal. Returns False (after faulting) if the display failed."""
        try:
            self.walk_signal.show(state, now, self.phase.duration_ms)
        except OSError as e:
            self.fault(f"walk signal display error: {e}")
            return False
        return True

    def _stop_first(self, phase):
        steps = [("primary", self.primary, phase.primary), ("secondary", self.secondary, phase.secondary)]
        if phase.primary != RED:
            steps.reverse()
        return steps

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
        """Latch into flashing red with a steady don't-walk hand. Only a reset clears it.

        The signals are made safe before anything else: logging and on_fault
        (which writes to flash) can be slow, and a conflict must not stay lit
        while they run. Each output is handled on its own, so one that can't
        be reached doesn't stop the rest.
        """
        if self.faulted:
            return
        self.faulted = True
        self.fault_reason = reason
        self.fault_at_ms = self.uptime_ms
        self.walk_pending = False
        self._reds_lit = False
        self._last_flash = time.ticks_ms()
        self._command("primary", self.primary, OFF)
        self._command("secondary", self.secondary, OFF)
        try:
            self.walk_signal.show(DONT_WALK)
        except Exception:  # noqa: BLE001, S110 — display is unreachable; nothing more we can do with it
            pass
        self.log("FAULT: " + reason)
        if self.on_fault is not None:
            try:
                self.on_fault(reason, self.fault_at_ms)
            except Exception as e:  # noqa: BLE001 — recording a fault must never stop the fault flash
                self.log(f"could not record fault: {e!r}")

    def snapshot(self, since=None):
        """The controller's state as plain data, for the status page.

        With since (an event sequence number), only newer events are included
        and the unchanging phase table is left out, which keeps polling cheap.
        """
        phase = self.phase
        elapsed = time.ticks_diff(time.ticks_ms(), self._phase_start)
        duration = self._startup_flash_ms if self.starting else phase.duration_ms
        # While flashing (startup or fault) no phase is in command: both heads
        # flash red (commanded None) and the walk signal shows the steady hand.
        flashing = self.starting or self.faulted
        return {
            "uptime_ms": self.uptime_ms,
            "starting": self.starting,
            "phase": {
                "index": None if self.starting else self._index,
                "name": "startup flash" if self.starting else phase.name,
                "elapsed_ms": elapsed,
                "duration_ms": duration,
                "remaining_ms": max(0, duration - elapsed),
            },
            "phases": None
            if since is not None
            else [
                {
                    "name": p.name,
                    "primary": p.primary,
                    "secondary": p.secondary,
                    "ped": p.ped,
                    "duration_ms": p.duration_ms,
                    "on_demand": p.on_demand,
                }
                for p in self.phases
            ],
            "lights": {
                "primary": {"commanded": None if flashing else phase.primary, "actual": self.primary.aspect()},
                "secondary": {"commanded": None if flashing else phase.secondary, "actual": self.secondary.aspect()},
            },
            "walk": {
                "commanded": DONT_WALK if flashing else phase.ped,
                "state": self.walk_signal.state,
                "countdown": self.walk_signal.count,
                "pending": self.walk_pending,
                "last_press_ms": self.last_walk_press_ms,
                "bench_mode": self.walk_signal.bench,
            },
            "fault": {
                "active": self.faulted,
                "reason": self.fault_reason,
                "at_ms": self.fault_at_ms,
            },
            "ticks": {
                "target_ms": self._tick_ms,
                "count": self.tick_count,
                "last_gap_ms": self.last_gap_ms,
                "max_gap_ms": self.max_gap_ms,
                "late": self.late_ticks,
            },
            "event_seq": self._event_seq,
            "events": [
                {"seq": n, "t_ms": t, "msg": m} for n, t, m in self.events if since is None or n > since
            ],
        }

    def _flash_reds(self, now, force=False):
        if force or time.ticks_diff(now, self._last_flash) >= self.FAULT_FLASH_MS:
            self._last_flash = now
            self._reds_lit = not self._reds_lit
            # Set every lamp rather than toggle the reds, so a light that was
            # out of reach when the fault latched is put right once it answers.
            aspect = RED if self._reds_lit else OFF
            self._command("primary", self.primary, aspect)
            self._command("secondary", self.secondary, aspect)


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
