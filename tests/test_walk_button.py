import pytest
from conftest import TICKS_PERIOD
from machine import Pin

from walk_button import WalkButton


def test_a_press_is_reported_once(clock):
    button = WalkButton(9)
    assert not button.take_request()
    button._pin.press()
    assert button.take_request()
    assert not button.take_request()


def test_contact_bounce_within_the_lockout_is_ignored(clock):
    button = WalkButton(9, lockout_ms=200)
    clock.advance(1000)
    button._pin.press()
    assert button.take_request()
    for _ in range(5):  # bounces 10 ms apart
        clock.advance(10)
        button._pin.press()
    assert not button.take_request()


def poll(button, clock, ms, step=50):
    """Look at the button every tick for ms milliseconds; returns the presses seen."""
    presses = 0
    for _ in range(ms // step):
        clock.advance(step)
        presses += button.take_request()
    return presses


def test_a_second_press_after_the_lockout_counts(clock):
    button = WalkButton(9, lockout_ms=200)
    button._pin.press()
    assert button.take_request()
    assert poll(button, clock, 150) == 0
    button._pin.press()  # too soon: could still be bounce
    assert poll(button, clock, 200) == 0  # released for 200 ms: ready again
    button._pin.press()
    assert button.take_request()


@pytest.mark.parametrize("held_ms", [50, 200, 1000, 30_000])
def test_a_held_button_is_one_press_even_if_it_bounces_on_release(clock, held_ms):
    button = WalkButton(9, lockout_ms=200)
    button._pin.hold(bounces=3)
    assert button.take_request()
    assert poll(button, clock, held_ms) == 0
    button._pin.release(bounces=3)
    assert poll(button, clock, 1000) == 0
    button._pin.press()
    assert button.take_request()


def test_a_button_held_since_before_startup_is_not_a_press(clock):
    Pin(9, Pin.IN, Pin.PULL_UP).hold()
    button = WalkButton(9)
    button._pin.release(bounces=2)
    assert poll(button, clock, 1000) == 0
    button._pin.press()
    assert button.take_request()


def test_first_press_right_after_startup_counts(clock):
    button = WalkButton(9, lockout_ms=200)
    button._pin.press()
    assert button.take_request()


def test_presses_before_the_controller_looks_collapse_into_one_request(clock):
    button = WalkButton(9)
    for _ in range(3):
        clock.advance(500)
        button._pin.press()
    assert button.take_request()
    assert not button.take_request()


def test_debounce_works_across_the_tick_wrap(clock):
    clock.now = TICKS_PERIOD - 100
    button = WalkButton(9, lockout_ms=200)
    button._pin.press()
    assert button.take_request()
    clock.advance(150)  # wraps; still inside the lockout
    button._pin.press()
    assert not button.take_request()
    assert poll(button, clock, 200) == 0
    button._pin.press()
    assert button.take_request()


def test_pin_is_an_input_with_pull_up_reading_released(clock):
    button = WalkButton(9)
    assert button._pin.value() == 1
