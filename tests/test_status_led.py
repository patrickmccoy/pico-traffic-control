import itertools

from conftest import TICKS_PERIOD

from status_led import StatusLed


def lit_over(led, clock, ms, step=50):
    """The LED's state after each step of a run of ms milliseconds."""
    states = []
    for _ in range(ms // step):
        clock.advance(step)
        led.tick(clock.now)
        states.append(led._led.value())
    return states


def test_steady_on_while_running(clock):
    led = StatusLed("LED")
    assert led._led.value() == 1
    assert set(lit_over(led, clock, 5000)) == {1}


def test_acknowledgement_blinks_rapidly_for_a_second_then_steady(clock):
    led = StatusLed("LED", ack_ms=1000, toggle_ms=100)
    led.acknowledge(clock.now)
    assert led._led.value() == 0
    states = lit_over(led, clock, 1000)
    # Toggles every 100 ms: five full on/off cycles within the second.
    changes = sum(a != b for a, b in itertools.pairwise(states))
    assert changes >= 8
    assert states[-1] == 1  # steady again at the end
    assert set(lit_over(led, clock, 2000)) == {1}


def test_a_second_press_restarts_the_acknowledgement(clock):
    led = StatusLed("LED", ack_ms=1000, toggle_ms=100)
    led.acknowledge(clock.now)
    lit_over(led, clock, 800)
    led.acknowledge(clock.now)
    states = lit_over(led, clock, 900)
    assert 0 in states[-3:]  # still blinking 1.7 s after the first press


def test_blink_works_across_the_tick_wrap(clock):
    clock.now = TICKS_PERIOD - 500
    led = StatusLed("LED", ack_ms=1000, toggle_ms=100)
    led.acknowledge(clock.now)
    states = lit_over(led, clock, 1000)
    assert sum(a != b for a, b in itertools.pairwise(states)) >= 8
    assert set(lit_over(led, clock, 1000)) == {1}
