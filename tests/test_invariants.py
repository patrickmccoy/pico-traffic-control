"""Safety rules checked after every single output write, not just once per tick.

The other tests look at the signals between ticks. These hook every pin write
and every walk signal change, so a wrong order inside a tick (walk shown before
traffic has stopped, say) fails too. The random tests are seeded: a failure
names the seed that reproduces it.
"""
import random

import pytest
from conftest import TICKS_PERIOD, FakeDisplay
from machine import Pin

from traffic_control import (
    GREEN,
    RED,
    YELLOW,
    Limits,
    Phase,
    TrafficControl,
    TrafficLight,
    standard_cycle,
    validate_phases,
)
from walk_button import WalkButton
from walk_signal import DONT_WALK, PED_CLEAR, WALK, WalkSignal

LIMITS = Limits(green_ms=1000, yellow_ms=2000, all_red_ms=1000, walk_ms=1000, ped_clear_ms=1000)
HEADS = {"primary": (6, 7, 8), "secondary": (10, 11, 12)}


class FlakyLight(TrafficLight):
    """A light on a bus: while dead, every write fails and the lamps stay as they were."""

    dead = False

    def show(self, aspect):
        self._reach()
        super().show(aspect)

    def all_off(self):
        self._reach()
        super().all_off()

    def _reach(self):
        if self.dead:
            raise OSError(5, "EIO")


class WatchedWalkSignal(WalkSignal):
    """Reports each state change as it happens."""

    on_change = None

    def show(self, state, *args, **kwargs):
        super().show(state, *args, **kwargs)
        if self.on_change:
            self.on_change()


class Street:
    """A controller with every output watched."""

    def __init__(self, clock, phases, startup_flash_ms=0):
        self.clock = clock
        self.display = FakeDisplay()
        self.walk = WatchedWalkSignal(self.display, countdown=True)
        self.button = WalkButton(9)
        self.now = 0  # never wraps, unlike the clock
        self.released_at = {}  # when each movement was last released
        self.yellow_since = {}
        self.greens = 0
        self.walks = 0
        self.lit = dict.fromkeys(HEADS, ())
        Pin.on_write = self.check
        self.walk.on_change = self.check
        self.control = TrafficControl(
            FlakyLight(*HEADS["primary"]), FlakyLight(*HEADS["secondary"]), self.walk, phases, LIMITS,
            walk_button=self.button, startup_flash_ms=startup_flash_ms,
        )

    def moving(self):
        """The movements released right now: traffic on green or yellow, or people crossing."""
        moving = {h for h, (_, y, g) in HEADS.items() if Pin.levels.get(y) or Pin.levels.get(g)}
        if self.walk.state in (WALK, PED_CLEAR):
            moving.add("walk")
        return moving

    def check(self):
        moving = self.moving()
        assert len(moving) <= 1, f"released together: {sorted(moving)}"
        for head, pins in HEADS.items():
            lit = tuple(c for c, p in zip((RED, YELLOW, GREEN), pins, strict=True) if Pin.levels.get(p))
            assert len(lit) <= 1, f"{head} shows {lit}"
            before = self.lit[head]
            if lit == before:
                continue
            if lit == (GREEN,):
                self.greens += 1
                for other, at in self.released_at.items():
                    if other != head:
                        assert self.now - at >= LIMITS.all_red_ms, f"{head} green {self.now - at} ms after {other}"
            if lit == (YELLOW,):
                self.yellow_since[head] = self.now
            if lit == (RED,) and head in self.yellow_since:
                assert self.now - self.yellow_since.pop(head) >= LIMITS.yellow_ms, f"{head}: short yellow"
            self.lit[head] = lit
        self.walks += self.walk.state == WALK and "walk" not in self.released_at
        self.note(moving)

    def note(self, moving):
        for m in moving:
            self.released_at[m] = self.now

    def tick(self, ms=50):
        self.note(self.moving())  # still released until now
        self.clock.advance(ms)
        self.now += ms
        self.note(self.moving())
        self.control.tick()
        self.check()


def random_table(rng):
    """The standard cycle with timings near the floors and up to three random edits.
    Often unsafe: whether it may run is for the validator to say."""
    def near(floor):
        return max(1, floor + rng.choice((-1, 0, 0, 0, 0, 0, 50, 400, 1500)))

    table = standard_cycle(near(1000), near(1000), near(2000), near(1000), near(1000), near(1000))
    for _ in range(rng.randrange(4)):
        i = rng.randrange(len(table))
        edit = rng.randrange(4)
        if edit == 0 and len(table) > 1:
            del table[i]
        elif edit == 1:
            table.insert(i, rng.choice(table))
        elif edit == 2:
            table = table[i:] + table[:i]
        else:
            p = table[i]
            table[i] = Phase(p.name, rng.choice((RED, YELLOW, GREEN)), rng.choice((RED, YELLOW, GREEN)),
                             p.duration_ms, rng.choice((DONT_WALK, DONT_WALK, WALK, PED_CLEAR)), rng.random() < 0.3)
    return table


def is_accepted(table):
    try:
        validate_phases(table, LIMITS)
    except ValueError:
        return False
    return True


def test_every_table_the_validator_accepts_runs_safely(clock):
    accepted = rejected = greens = walks = 0
    for seed in range(1500):
        rng = random.Random(seed)
        table = random_table(rng)
        if not is_accepted(table):
            rejected += 1
            continue
        accepted += 1
        Pin.reset_all()
        clock.now = rng.randrange(TICKS_PERIOD)
        try:
            street = Street(clock, table)
            for _ in range(250):
                if rng.random() < 0.05:
                    street.button._pin.press()
                street.tick(rng.choice((50, 50, 100, 300)))
        except AssertionError as e:
            raise AssertionError(f"seed {seed}: {e}") from e
        assert not street.control.faulted, f"seed {seed}: {street.control.fault_reason}"
        greens += street.greens
        walks += street.walks
    # The test means nothing unless plenty of tables of both kinds came up and ran.
    assert accepted > 200 and rejected > 200 and greens > 500 and walks > 100


@pytest.mark.parametrize("seed", range(40))
def test_a_failure_at_any_moment_ends_in_flashing_red(clock, seed):
    rng = random.Random(seed)
    street = Street(clock, standard_cycle(2000, 2000, 2000, 1000, 1000, 1000), startup_flash_ms=2000)
    control = street.control
    victim = rng.choice(("primary", "secondary", "display"))
    for _ in range(rng.randrange(1, 400)):
        if rng.random() < 0.02:
            street.button._pin.press()
        street.tick()
    assert not control.faulted
    target, flag = (street.display, "fail") if victim == "display" else (getattr(control, victim), "dead")
    setattr(target, flag, True)
    while not control.faulted:  # every output is written at least once a cycle
        street.tick()
        assert street.now < 60_000, f"never noticed the {victim} failing"
    assert victim in control.fault_reason
    # Whatever the dead one still shows, the other lights are already safe.
    for name in HEADS:
        if name != victim:
            assert getattr(control, name).aspect() in (RED, "-")
    setattr(target, flag, False)  # it comes back: the fault holds, and it joins the flash
    for _ in range(40):
        street.tick()
    seen = set()
    for _ in range(40):
        street.tick()
        seen.add((control.primary.aspect(), control.secondary.aspect()))
    assert control.faulted and seen == {(RED, RED), ("-", "-")}


@pytest.mark.parametrize("victim", ["primary", "secondary"])
def test_a_light_dead_at_startup_faults(clock, victim):
    lights = {name: FlakyLight(*pins) for name, pins in HEADS.items()}
    lights[victim].dead = True
    control = TrafficControl(lights["primary"], lights["secondary"], WalkSignal(FakeDisplay()),
                             standard_cycle(2000, 2000, 2000, 1000, 1000, 1000), LIMITS, startup_flash_ms=2000)
    assert control.faulted and f"{victim} light error" in control.fault_reason
