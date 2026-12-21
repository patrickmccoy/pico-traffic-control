from conftest import TICKS_PERIOD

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


def test_a_second_press_after_the_lockout_counts(clock):
    button = WalkButton(9, lockout_ms=200)
    clock.advance(1000)
    button._pin.press()
    button.take_request()
    clock.advance(199)
    button._pin.press()
    assert not button.take_request()
    clock.advance(1)  # 200 ms after the first press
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
    clock.advance(100)
    button._pin.press()
    assert button.take_request()


def test_pin_is_an_input_with_pull_up_reading_released(clock):
    button = WalkButton(9)
    assert button._pin.value() == 1
