import pytest
from conftest import FakeOled

from walk_signal import BLANK, HAND, PERSON, OledWalkDisplay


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
