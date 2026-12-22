# hardware.py — builds the devices described in config.py.
import time

from machine import I2C, Pin

import config
from drivers.gpio import GpioCallInput, GpioSignalHead
from drivers.mcp23017 import Mcp23017SignalHead
from drivers.walk_display import OledWalkDisplay, WalkSignal


def make_signal_heads():
    """The primary and secondary signal heads."""
    if config.MCP23017_ENABLED:
        return make_mcp23017_heads()
    return (
        GpioSignalHead(config.RED_LED, config.YELLOW_LED, config.GREEN_LED),
        GpioSignalHead(config.RED2_LED, config.YELLOW2_LED, config.GREEN2_LED),
    )


def make_mcp23017_heads():
    # A low pulse clears whatever the chips were doing before this reset. Until
    # now the pull-down on this line has held them in reset, with the lamps dark.
    reset = Pin(config.MCP23017_RESET_PIN, Pin.OUT, value=0)
    time.sleep_ms(1)
    reset.on()
    time.sleep_ms(1)
    i2c = I2C(
        config.MODULE_I2C_ID,
        sda=Pin(config.MODULE_I2C_SDA),
        scl=Pin(config.MODULE_I2C_SCL),
        freq=config.MODULE_I2C_FREQ,
        timeout=config.MODULE_I2C_TIMEOUT_US,
    )
    addresses = (config.MCP23017_PRIMARY, config.MCP23017_SECONDARY)
    found = i2c.scan()
    for address in addresses:
        if address not in found:
            # The controller faults on its first write; this says why.
            print(f"signal head not found at {hex(address)} (I2C scan: {[hex(a) for a in found]})")
    return tuple(Mcp23017SignalHead(i2c, address) for address in addresses)


def make_walk_button():
    return GpioCallInput(config.WALK_BUTTON)


def make_walk_signal():
    if config.WALK_SIGNAL_ENABLED:
        # With no display, WalkSignal raises on every update and the controller
        # goes straight to fault mode rather than run with an unknown walk signal.
        return WalkSignal(open_walk_display(), config.PED_FLASH_MS, countdown=config.PED_COUNTDOWN_ENABLED)
    print("*" * 60)
    print("* BENCH MODE: walk signal display disabled (config.py).")
    print("* Walk signal changes are printed here, not shown.")
    print("*" * 60)
    return WalkSignal(None, config.PED_FLASH_MS, bench=True, countdown=config.PED_COUNTDOWN_ENABLED)


def open_walk_display():
    """Returns the walk signal display, or None if it isn't answering on I2C."""
    if config.OLED_RESET_PIN is not None:
        reset = Pin(config.OLED_RESET_PIN, Pin.OUT, value=1)
        time.sleep_ms(1)
        reset.off()
        time.sleep_ms(10)
        reset.on()
    i2c = I2C(config.I2C_ID, sda=Pin(config.I2C_SDA), scl=Pin(config.I2C_SCL), freq=config.I2C_FREQ)
    try:
        import ssd1306

        oled = ssd1306.SSD1306_I2C(config.OLED_WIDTH, config.OLED_HEIGHT, i2c, addr=config.OLED_ADDRESS)
        if config.OLED_FLIP_180:
            # The driver starts in its normal orientation; rotate(False) is the 180° flip.
            oled.rotate(False)
    except OSError as e:
        found = [hex(a) for a in i2c.scan()]
        print(f"walk signal display not found at {hex(config.OLED_ADDRESS)}: {e} (I2C scan: {found})")
        return None
    return OledWalkDisplay(oled, countdown=config.PED_COUNTDOWN_ENABLED)
