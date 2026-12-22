import pytest
from conftest import TICKS_PERIOD, FakeDisplay

from status_led import StatusLed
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
from walk_signal import BLANK, DONT_WALK, HAND, PED_CLEAR, PERSON, WALK, WalkSignal

TIMES = {"primary_green_ms": 8000, "secondary_green_ms": 5000, "yellow_ms": 2000, "all_red_ms": 1000,
             "walk_ms": 7000, "ped_clear_ms": 10000}
LIMITS = Limits(green_ms=1000, yellow_ms=2000, all_red_ms=1000, walk_ms=1000, ped_clear_ms=1000)


def make_controller(clock, display=True, countdown=False, startup_flash_ms=0):
    display = FakeDisplay() if display else None
    walk_signal = WalkSignal(display, flash_ms=500, countdown=countdown)
    button = WalkButton(9)
    led = StatusLed("LED", ack_ms=1000, toggle_ms=100)
    control = TrafficControl(
        TrafficLight(6, 7, 8), TrafficLight(10, 11, 12), walk_signal,
        standard_cycle(**TIMES), LIMITS, walk_button=button, status_led=led,
        startup_flash_ms=startup_flash_ms,
    )
    return control, button, led, display


def run(control, clock, ms, step=50):
    """Tick for ms milliseconds, returning the names of phases entered, in order."""
    seen = []
    for _ in range(ms // step):
        clock.advance(step)
        before = control._index
        control.tick()
        if control._index != before:
            seen.append(control.phase.name)
    return seen


def test_standard_cycle_is_valid():
    validate_phases(standard_cycle(**TIMES), LIMITS)


@pytest.mark.parametrize("phases, message", [
    ([Phase("r", RED, RED, 1000), Phase("c", RED, RED, 1000, ped=PED_CLEAR)],
     "cannot go dont_walk to ped_clear"),
    ([Phase("w", GREEN, RED, 1000, ped=WALK)], "walk signal on while traffic is released"),
    ([Phase("r", RED, RED, 1000), Phase("w", RED, RED, 1000, ped=WALK)], "cannot go walk to dont_walk"),
    ([Phase("r", RED, RED, 1000), Phase("w", RED, RED, 1000, ped=WALK),
      Phase("c", RED, RED, 1000, ped=PED_CLEAR), Phase("g", GREEN, RED, 1000), Phase("y", YELLOW, RED, 2000)],
     "no all-red gap after the walk"),
    ([Phase("w", RED, RED, 1000, ped=WALK, on_demand=True)], "every phase is on demand"),
])
def test_validation_rejects_unsafe_walk_tables(phases, message):
    with pytest.raises(ValueError, match=message):
        validate_phases(phases, LIMITS)


def test_walk_slots_are_skipped_without_a_request(clock):
    control, *_ = make_controller(clock)
    seen = run(control, clock, 30000)
    assert "walk" not in seen
    assert seen[:6] == ["primary green", "primary yellow", "all red", "secondary green",
                        "secondary yellow", "all red"]
    assert not control.faulted


def test_request_is_served_once_at_the_next_slot(clock):
    control, button, *_ = make_controller(clock)
    run(control, clock, 2000)  # into primary green
    button._pin.press()
    seen = run(control, clock, 60000)
    assert seen[:5] == ["primary yellow", "walk", "ped clearance", "all red", "secondary green"]
    assert seen.count("walk") == 1
    assert not control.faulted


def test_second_slot_serves_a_request_made_during_secondary_green(clock):
    control, button, *_ = make_controller(clock)
    run(control, clock, 13500)  # past primary yellow, into secondary green
    assert control.phase.name == "secondary green"
    button._pin.press()
    seen = run(control, clock, 8000)
    assert seen == ["secondary yellow", "walk"]


def test_walk_signal_follows_phases(clock):
    control, button, *_ = make_controller(clock)
    assert control.walk_signal.state == DONT_WALK
    button._pin.press()
    run(control, clock, 11000)  # through primary green and yellow
    assert control.phase.name == "walk"
    assert control.walk_signal.state == WALK
    assert control.walk_signal._display.frames[-1] == PERSON
    run(control, clock, 7000)
    assert control.walk_signal.state == PED_CLEAR
    run(control, clock, 10000)
    assert control.phase.name == "all red"
    assert control.walk_signal.state == DONT_WALK


def test_press_during_walk_is_ignored(clock):
    control, button, _led, _ = make_controller(clock)
    button._pin.press()
    run(control, clock, 11000)
    assert control.phase.name == "walk"
    clock.advance(500)  # get past the button lockout
    button._pin.press()
    control.tick()
    assert not control.walk_pending


def test_press_acknowledged_by_rapid_blink_then_steady(clock):
    control, button, led, _ = make_controller(clock)
    assert led._led.value() == 1
    button._pin.press()
    values = []
    for _ in range(20):  # 1 s at 50 ms ticks
        clock.advance(50)
        control.tick()
        values.append(led._led.value())
    assert 0 in values and 1 in values
    clock.advance(100)
    control.tick()
    assert led._led.value() == 1


def test_missing_display_faults_at_startup(clock):
    control, *_ = make_controller(clock, display=False)
    assert control.faulted
    assert "display" in control.fault_reason


def test_display_error_mid_cycle_faults_with_traffic_red_flashing(clock):
    control, button, _, display = make_controller(clock)
    run(control, clock, 2000)
    display.fail = True
    button._pin.press()
    run(control, clock, 15000)  # reaches the walk slot, display write fails
    assert control.faulted
    assert control.primary.green.value() == 0 and control.secondary.green.value() == 0
    reds = set()
    for _ in range(40):
        clock.advance(50)
        control.tick()
        reds.add(control.primary.red.value())
    assert reds == {0, 1}


def test_ped_clearance_flashes_the_hand(clock):
    control, button, _, display = make_controller(clock)
    button._pin.press()
    run(control, clock, 18000)  # into ped clearance
    assert control.phase.name == "ped clearance"
    frames = set()
    for _ in range(40):
        clock.advance(50)
        control.tick()
        frames.add(display.frames[-1])
    assert frames == {HAND, BLANK}


def test_countdown_runs_through_the_clearance_only(clock):
    control, button, _, display = make_controller(clock, countdown=True)
    button._pin.press()
    run(control, clock, 11000)
    assert control.phase.name == "walk"
    assert control.walk_signal.count is None and display.counts[-1] is None
    run(control, clock, 7000)
    assert control.phase.name == "ped clearance"
    assert display.counts[-1] == 10
    shown = []
    while control.phase.name == "ped clearance":
        clock.advance(50)
        control.tick()
        shown.append(control.walk_signal.count)
    # Every second from 10 down to 1, each for a full second, then dark.
    assert [n for i, n in enumerate(shown) if i == 0 or n != shown[i - 1]] == [10, 9, 8, 7, 6, 5, 4, 3, 2, 1, None]
    assert shown.count(5) == 20
    assert control.walk_signal.state == DONT_WALK and display.counts[-1] is None
    assert control.snapshot()["walk"]["countdown"] is None


def test_countdown_stays_lit_while_the_hand_flashes(clock):
    control, button, _, display = make_controller(clock, countdown=True)
    button._pin.press()
    run(control, clock, 18000)
    start = len(display.frames)
    run(control, clock, 3000)
    frames = list(zip(display.frames[start:], display.counts[start:]))
    assert {f for f, _ in frames} == {HAND, BLANK}
    assert all(n is not None for _, n in frames)
    # The count changes on a flash, so there's no extra redraw: two per second.
    assert len(frames) == 6
    assert control.snapshot()["walk"]["countdown"] == control.walk_signal.count


def test_no_countdown_unless_enabled(clock):
    control, button, _, display = make_controller(clock)
    button._pin.press()
    run(control, clock, 20000)
    assert control.phase.name == "ped clearance"
    assert set(display.counts) == {None}


def test_bench_mode_runs_walks_without_a_display(clock, capsys):
    walk_signal = WalkSignal(None, flash_ms=500, bench=True)
    button = WalkButton(9)
    control = TrafficControl(
        TrafficLight(6, 7, 8), TrafficLight(10, 11, 12), walk_signal,
        standard_cycle(**TIMES), LIMITS, walk_button=button,
    )
    button._pin.press()
    seen = run(control, clock, 30000)
    assert not control.faulted
    assert "walk" in seen and "ped clearance" in seen
    out = capsys.readouterr().out
    assert "walk signal (bench mode): walk" in out
    assert "walk signal (bench mode): ped_clear" in out


def test_snapshot_reports_state_and_is_json_serialisable(clock):
    import json

    control, button, *_ = make_controller(clock)
    run(control, clock, 2000)
    button._pin.press()
    run(control, clock, 100)
    snap = control.snapshot()
    json.dumps(snap)
    assert snap["phase"]["name"] == "primary green"
    assert snap["lights"]["primary"] == {"commanded": GREEN, "actual": GREEN}
    assert snap["lights"]["secondary"] == {"commanded": RED, "actual": RED}
    assert snap["walk"]["pending"] is True
    assert snap["walk"]["last_press_ms"] is not None
    assert snap["fault"]["active"] is False
    assert len(snap["phases"]) == 10
    assert [e["msg"] for e in snap["events"]][-1] == "walk requested"
    assert snap["uptime_ms"] == 2100


def test_event_log_is_capped(clock):
    control, *_ = make_controller(clock)
    run(control, clock, 20 * 60 * 1000, step=500)
    assert len(control.events) == control.MAX_EVENTS


def test_late_ticks_are_counted(clock):
    control, *_ = make_controller(clock)
    run(control, clock, 1000)
    clock.advance(400)
    control.tick()
    assert control.max_gap_ms == 400
    assert control.late_ticks == 1


def test_fault_is_logged_with_time(clock):
    control, *_ = make_controller(clock)
    run(control, clock, 3000)
    control.primary.red.on()  # mixed output on the green light
    control.tick()
    snap = control.snapshot()
    assert snap["fault"]["active"] and "bad output" in snap["fault"]["reason"]
    assert snap["fault"]["at_ms"] == 3000
    assert snap["events"][-1]["msg"].startswith("FAULT")


def test_snapshot_since_returns_only_new_events_and_skips_phase_table(clock):
    control, *_ = make_controller(clock)
    run(control, clock, 2000)
    first = control.snapshot()
    seq = first["event_seq"]
    assert first["phases"] is not None
    run(control, clock, 8000)  # primary green -> primary yellow
    later = control.snapshot(since=seq)
    assert later["phases"] is None
    assert [e["msg"] for e in later["events"]] == ["phase: primary yellow"]
    assert all(e["seq"] > seq for e in later["events"])
    assert control.snapshot(since=later["event_seq"])["events"] == []


def test_startup_flashes_red_then_starts_the_cycle(clock):
    control, *_ = make_controller(clock, startup_flash_ms=5000)
    assert control.starting and control.walk_signal.state == DONT_WALK
    reds, others = set(), set()
    for _ in range(4900 // 50):
        clock.advance(50)
        control.tick()
        for light in (control.primary, control.secondary):
            reds.add(light.red.value())
            others.add(light.yellow.value() or light.green.value())
    assert reds == {0, 1} and others == {0}  # flashing red, nothing else
    assert control.starting and not control.faulted
    run(control, clock, 200)
    assert not control.starting and control.phase.name == "all red"
    assert run(control, clock, 1000) == ["primary green"]
    assert not control.faulted


def test_both_reds_flash_together(clock):
    control, *_ = make_controller(clock, startup_flash_ms=5000)
    for _ in range(60):
        clock.advance(50)
        control.tick()
        assert control.primary.red.value() == control.secondary.red.value()


def test_walk_pressed_during_startup_is_served(clock):
    control, button, *_ = make_controller(clock, startup_flash_ms=5000)
    button._pin.press()
    run(control, clock, 1000)
    assert control.walk_pending
    assert "walk" in run(control, clock, 5000 + 11500)


@pytest.mark.parametrize("which", ["primary", "secondary"])
@pytest.mark.parametrize("lamps, shown", [((0, 0, 1), GREEN), ((0, 1, 0), YELLOW), ((1, 0, 1), "?")])
def test_startup_flash_faults_if_anything_but_red_lights(clock, which, lamps, shown):
    control, *_ = make_controller(clock, startup_flash_ms=5000)
    light = getattr(control, which)
    for pin, on in zip((light.red, light.yellow, light.green), lamps, strict=True):
        pin.value(on)
    clock.advance(50)
    control.tick()
    assert control.faulted and control.fault_reason == f"startup flash: {which} showing {shown}"


def test_snapshot_during_startup_flash(clock):
    control, *_ = make_controller(clock, startup_flash_ms=5000)
    run(control, clock, 2000)
    snap = control.snapshot()
    assert snap["starting"] is True
    assert snap["phase"] == {"index": None, "name": "startup flash", "elapsed_ms": 2000,
                             "duration_ms": 5000, "remaining_ms": 3000}
    assert snap["lights"]["primary"]["commanded"] is None
    assert snap["walk"]["commanded"] == DONT_WALK


def test_snapshot_in_fault_commands_flashing_red(clock):
    control, *_ = make_controller(clock)
    run(control, clock, 2000)  # primary green
    control.fault("test")
    snap = control.snapshot()
    assert snap["lights"]["primary"]["commanded"] is None
    assert snap["lights"]["secondary"]["commanded"] is None
    assert snap["walk"]["commanded"] == DONT_WALK


def test_long_gaps_between_ticks_are_logged(clock):
    control, *_ = make_controller(clock)
    run(control, clock, 2000)  # into primary green
    clock.advance(21398)
    control.tick()
    assert any(m == "late tick: 21398 ms in primary green" for _, _, m in control.events)
    run(control, clock, 1000)
    assert sum("late tick" in m for _, _, m in control.events) == 1


def test_fault_hook_records_the_fault(clock):
    control, *_ = make_controller(clock)
    recorded = []
    control.on_fault = lambda reason, at: recorded.append((reason, at))
    run(control, clock, 1000)
    control.fault("display gone")
    assert recorded == [("display gone", 1000)]


def test_lights_are_safe_before_a_fault_is_recorded(clock):
    """Recording writes to flash, which is slow; the green must not stay lit meanwhile."""
    control, *_ = make_controller(clock)
    run(control, clock, 2000)
    seen = []
    control.on_fault = lambda reason, at: seen.append((control.primary.aspect(), control.secondary.aspect()))
    control.fault("test")
    assert seen == [("-", "-")]


@pytest.mark.parametrize("ms, phase", [(12_000, "walk"), (19_000, "ped clearance")])
def test_a_fault_during_a_walk_shows_the_steady_hand(clock, ms, phase):
    control, button, _, display = make_controller(clock)
    button._pin.press()
    run(control, clock, ms)
    assert control.phase.name == phase
    control.fault("test")
    assert control.walk_signal.state == DONT_WALK and display.frames[-1] == HAND


def test_failing_fault_hook_still_faults(clock):
    control, *_ = make_controller(clock)

    def broken(reason, at):
        raise OSError(28, "ENOSPC")

    control.on_fault = broken
    control.fault("display gone")
    assert control.faulted
    assert any("could not record fault" in m for _, _, m in control.events)
    run(control, clock, 2000)  # keeps flashing
    assert control.faulted



# --- Startup validation: every safety rule in the phase table -------------------

R0 = Phase("all red", RED, RED, 1000)
PG = Phase("primary green", GREEN, RED, 8000)
PY = Phase("primary yellow", YELLOW, RED, 2000)
R1 = Phase("all red 2", RED, RED, 1000)
SG = Phase("secondary green", RED, GREEN, 5000)
SY = Phase("secondary yellow", RED, YELLOW, 2000)


def test_minimal_two_way_table_is_valid():
    validate_phases([R0, PG, PY, R1, SG, SY], LIMITS)


@pytest.mark.parametrize("phases, message", [
    ([], "phase table is empty"),
    ([Phase("x", "B", RED, 1000)], "unknown aspect B"),
    ([Phase("x", RED, RED, 1000, ped="run")], "unknown walk state run"),
    ([Phase("x", GREEN, GREEN, 1000)], "both directions are released at once"),
    ([R0, PG, Phase("short yellow", YELLOW, RED, 1999)], "yellow shorter than 2000 ms"),
    ([Phase("x", RED, RED, 0)], "duration must be positive"),
    ([Phase("x", RED, RED, 999)], "all red shorter than 1000 ms"),
    ([R0, Phase("x", GREEN, RED, 999), PY], "green shorter than 1000 ms"),
    ([R0, Phase("x", RED, RED, 999, ped=WALK)], "walk shorter than 1000 ms"),
    ([R0, Phase("x", RED, RED, 999, ped=PED_CLEAR)], "walk clearance shorter than 1000 ms"),
    # after a reset the cycle starts at the first phase, so it must be all red
    ([PG, PY, R1, SG, SY, R0], "the first phase must be an all-red"),
    ([Phase("x", RED, RED, 1000, on_demand=True), R0, PG, PY], "the first phase must be an all-red"),
    # a walk needs both directions stopped
    ([R0, Phase("x", GREEN, RED, 1000, ped=WALK)], "walk signal on while traffic is released"),
    ([R0, Phase("x", RED, GREEN, 1000, ped=WALK)], "walk signal on while traffic is released"),
    # green must go through yellow, and red can't go straight to yellow
    ([R0, PG, R1], "primary light cannot go G to R"),
    ([R0, Phase("y", YELLOW, RED, 2000)], "primary light cannot go R to Y"),
    ([R0, SG, R1], "secondary light cannot go G to R"),
    # the table loops: the last phase must lead legally into the first
    ([R0, PG, PY, R1, SG], "secondary green -> all red: secondary light cannot go G to R"),
    # one direction stopping and the other starting need an all-red phase between
    ([R0, PG, PY, SG, SY], "primary yellow -> secondary green: no all-red gap between directions"),
    ([R0, SG, SY, PG, PY], "secondary yellow -> primary green: no all-red gap between directions"),
])
def test_validation_rejects_unsafe_tables(phases, message):
    with pytest.raises(ValueError, match=message):
        validate_phases(phases, LIMITS)


def test_table_must_be_safe_with_walk_slots_skipped_too():
    # Here the on-demand phase is the only all-red gap between the directions,
    # so the table is unsafe whenever nobody presses the button.
    gap = Phase("all red (on demand)", RED, RED, 1000, on_demand=True)
    validate_phases([R0, PG, PY, gap, R1, SG, SY], LIMITS)  # an always-run gap as well: fine
    with pytest.raises(ValueError, match="no all-red gap between directions"):
        validate_phases([R0, PG, PY, gap, SG, SY], LIMITS)


def test_controller_refuses_an_unsafe_table(clock):
    with pytest.raises(ValueError):
        TrafficControl(TrafficLight(6, 7, 8), TrafficLight(10, 11, 12), WalkSignal(FakeDisplay()),
                       [R0, PG, R1], LIMITS)


# --- The runtime monitor: pins read back every tick ------------------------------

def into_primary_green(clock):
    control, *_ = make_controller(clock)
    run(control, clock, 2000)
    assert control.phase.name == "primary green" and not control.faulted
    return control


def tick(control, clock):
    clock.advance(50)
    control.tick()


@pytest.mark.parametrize("tamper, reason", [
    (lambda c: c.primary.green.off(), "bad output: primary=- secondary=R"),  # a lamp went dark
    (lambda c: c.primary.red.on(), "bad output: primary=? secondary=R"),  # two lamps lit
    (lambda c: (c.secondary.red.off(), c.secondary.green.on()), "conflict: primary=G secondary=G"),
    (lambda c: c.walk_signal.show(WALK), "conflict: walk signal walk with primary=G"),
    (lambda c: (c.primary.green.off(), c.primary.yellow.on()), "outputs do not match phase primary green"),
])
def test_monitor_faults_on_bad_outputs(clock, tamper, reason):
    control = into_primary_green(clock)
    tamper(control)
    tick(control, clock)
    assert control.faulted
    assert control.fault_reason.startswith(reason)


def test_fault_mode_shows_only_flashing_red_and_the_hand(clock):
    control = into_primary_green(clock)
    control.fault("test")
    reds = set()
    for _ in range(40):
        tick(control, clock)
        for light in (control.primary, control.secondary):
            assert light.yellow.value() == 0 and light.green.value() == 0
        assert control.primary.red.value() == control.secondary.red.value()
        reds.add(control.primary.red.value())
    assert reds == {0, 1}
    assert control.walk_signal.state == DONT_WALK


def test_fault_is_latched(clock):
    control = into_primary_green(clock)
    control.fault("first")
    control.fault("second")
    assert control.fault_reason == "first"
    assert sum("FAULT" in m for _, _, m in control.events) == 1
    run(control, clock, 120_000)  # minutes later: still faulted, still in the same phase
    assert control.faulted and control.phase.name == "primary green"


def test_walk_presses_are_ignored_in_fault_mode(clock):
    control, button, *_ = make_controller(clock)
    control.fault("test")
    button._pin.press()
    run(control, clock, 1000)
    assert not control.walk_pending
    assert not any("walk requested" in m for _, _, m in control.events)


def test_display_error_while_the_hand_flashes_faults(clock):
    control, button, _, display = make_controller(clock)
    button._pin.press()
    run(control, clock, 18500)
    assert control.phase.name == "ped clearance"
    display.fail = True
    run(control, clock, 1000)  # the next flash redraw fails
    assert control.faulted and "walk signal display error" in control.fault_reason


# --- Startup flash edge cases ---------------------------------------------------

def test_missing_display_during_startup_flash_faults(clock):
    control, *_ = make_controller(clock, display=False, startup_flash_ms=5000)
    assert control.faulted and "display" in control.fault_reason


def test_startup_flash_faults_if_the_walk_signal_changes(clock):
    control, *_ = make_controller(clock, startup_flash_ms=5000)
    control.walk_signal.show(WALK)
    tick(control, clock)
    assert control.faulted and control.fault_reason == "startup flash: walk signal walk"


@pytest.mark.parametrize("setup, where", [
    (lambda c: None, "startup flash"),
    (lambda c: c.fault("test"), "fault flash"),
])
def test_late_ticks_name_the_flash_they_happened_in(clock, setup, where):
    control, *_ = make_controller(clock, startup_flash_ms=5000)
    setup(control)
    clock.advance(800)
    control.tick()
    assert control.events[-1][2] == f"late tick: 800 ms in {where}"


# --- ticks_ms() wraps every 2**30 ms (about 12.4 days) ---------------------------

def phase_log(control):
    return [(t, m) for _, t, m in control.events]


def test_cycle_is_unaffected_by_the_tick_counter_wrapping(clock):
    def run_from(start):
        clock.now = start
        control, button, _, _ = make_controller(clock, countdown=True, startup_flash_ms=5000)
        run(control, clock, 2000)
        button._pin.press()
        run(control, clock, 60_000)
        assert not control.faulted
        return phase_log(control), control.uptime_ms

    reference = run_from(0)
    assert run_from(TICKS_PERIOD - 7000) == reference  # wraps during the first cycle


def test_snapshot_times_are_right_across_the_wrap(clock):
    clock.now = TICKS_PERIOD - 1000
    control, *_ = make_controller(clock)
    run(control, clock, 1500)  # 1 s all red, then 0.5 s into primary green
    phase = control.snapshot()["phase"]
    assert phase["name"] == "primary green" and phase["elapsed_ms"] == 500


# --- TrafficLight ------------------------------------------------------------

@pytest.mark.parametrize("aspect, lamps", [(RED, (1, 0, 0)), (YELLOW, (0, 1, 0)), (GREEN, (0, 0, 1))])
def test_light_shows_exactly_one_lamp(aspect, lamps):
    light = TrafficLight(6, 7, 8)
    light.show(GREEN)
    light.show(aspect)
    assert (light.red.value(), light.yellow.value(), light.green.value()) == lamps
    assert light.aspect() == aspect


def test_light_refuses_an_unknown_aspect():
    with pytest.raises(ValueError, match="unknown aspect"):
        TrafficLight(6, 7, 8).show("B")
