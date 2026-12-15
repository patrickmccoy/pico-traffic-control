from conftest import FakeI2C

from ht16k33_matrix import GREEN, RED, YELLOW, BicolorMatrix8x8


def test_init_turns_display_on_and_clears_it():
    i2c = FakeI2C()
    BicolorMatrix8x8(i2c, 0x70, brightness=7)
    assert [w[1] for w in i2c.writes[:3]] == [b"\x21", b"\xe7", b"\x81"]
    assert i2c.writes[3] == (0x70, bytes(17))


def test_pixel_colors_map_to_green_and_red_bytes():
    i2c = FakeI2C()
    m = BicolorMatrix8x8(i2c)
    m.pixel(0, 0, GREEN)
    m.pixel(7, 1, RED)
    m.pixel(3, 7, YELLOW)
    m.show()
    frame = i2c.writes[-1][1]
    assert frame[0] == 0x00  # RAM start address
    assert frame[1] == 0x01 and frame[2] == 0x00  # row 0: green bit 0
    assert frame[3] == 0x00 and frame[4] == 0x80  # row 1: red bit 7
    assert frame[15] == 0x08 and frame[16] == 0x08  # row 7: both bit 3
