import pytest
from conftest import FakeOled

from walk_signal import (
    BLANK,
    DIGIT_SEGMENTS,
    HAND,
    PERSON,
    OledWalkDisplay,
    segment_rects,
)


@pytest.mark.parametrize("icon", [HAND, PERSON, BLANK])
def test_icons_are_16x16(icon):
    assert len(icon) == 16
    assert all(len(row) == 16 and set(row) <= {"#", "."} for row in icon)


def test_icon_is_scaled_and_centred_on_the_micro_oled():
    oled = FakeOled(64, 48)
    OledWalkDisplay(oled, scale=3).draw(HAND)
    assert oled.shown == 1
    lit = sum(row.count("#") for row in HAND)
    assert len(oled.pixels) == lit * 9
    xs = [x for x, _ in oled.pixels]
    # 48 px wide icon centred on a 64 px screen starts at x=8.
    assert min(xs) >= 8 and max(xs) < 56


def test_blank_clears_the_screen():
    oled = FakeOled(64, 48)
    display = OledWalkDisplay(oled)
    display.draw(PERSON)
    display.draw(BLANK)
    assert oled.pixels == set()


def lit_digit_area(oled):
    return {(x, y) for x, y in oled.pixels if x >= 32}


def test_countdown_layout_splits_icon_and_digits():
    oled = FakeOled(64, 48)
    display = OledWalkDisplay(oled, countdown=True)
    display.draw(HAND, 10)
    icon = {(x, y) for x, y in oled.pixels if x < 32}
    assert len(icon) == sum(row.count("#") for row in HAND) * 4  # scale 2
    assert lit_digit_area(oled)


def test_no_count_leaves_the_digits_dark():
    oled = FakeOled(64, 48)
    OledWalkDisplay(oled, countdown=True).draw(PERSON, None)
    assert oled.pixels and not lit_digit_area(oled)


def test_every_count_draws_on_screen_and_differs():
    oled = FakeOled(64, 48)  # FakeOled fails the test on any off-screen pixel
    display = OledWalkDisplay(oled, countdown=True)
    seen = set()
    for n in range(100):
        display.draw(BLANK, n)
        seen.add(frozenset(oled.pixels))
    assert len(seen) == 100


def test_single_digit_is_right_aligned():
    oled = FakeOled(64, 48)
    display = OledWalkDisplay(oled, countdown=True)
    display.draw(BLANK, 18)
    tens_and_ones = oled.pixels
    display.draw(BLANK, 8)
    assert oled.pixels < tens_and_ones  # the 8 sits exactly where 18's 8 was


def test_counts_over_99_are_capped():
    oled = FakeOled(64, 48)
    display = OledWalkDisplay(oled, countdown=True)
    display.draw(BLANK, 99)
    capped = set(oled.pixels)
    display.draw(BLANK, 250)
    assert oled.pixels == capped


def test_eight_lights_every_segment():
    rects = segment_rects(DIGIT_SEGMENTS[8], 0, 0, 13, 40, 3)
    assert len(rects) == 7
