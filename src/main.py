# main.py — runs automatically after boot.py.
import time

from machine import I2C, Pin

import config
from status_led import StatusLed
from traffic_control import TrafficControl, TrafficLight, standard_cycle
from walk_button import WalkButton
from walk_signal import OledWalkDisplay, WalkSignal


def start_wifi():
    if not config.WIFI_ENABLED:
        return None
    try:
        import secrets
    except ImportError:
        print("wifi: no secrets.py on the board, skipping")
        return None
    import wifi

    return wifi.connect(secrets.WIFI_SSID, secrets.WIFI_PASSWORD, config.WIFI_TIMEOUT_S)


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
    return OledWalkDisplay(oled)


def main():
    status_led = StatusLed(config.STATUS_LED, config.ACK_BLINK_MS, config.ACK_TOGGLE_MS)
    main_light = TrafficLight(config.RED_LED, config.YELLOW_LED, config.GREEN_LED)
    secondary_light = TrafficLight(config.RED2_LED, config.YELLOW2_LED, config.GREEN2_LED)
    if config.WALK_SIGNAL_ENABLED:
        # With no display, WalkSignal raises on every update and the controller
        # goes straight to fault mode rather than run with an unknown walk signal.
        walk_signal = WalkSignal(open_walk_display(), config.PED_FLASH_MS)
    else:
        print("*" * 60)
        print("* BENCH MODE: walk signal display disabled (config.py).")
        print("* Walk signal changes are printed here, not shown.")
        print("*" * 60)
        walk_signal = WalkSignal(None, config.PED_FLASH_MS, bench=True)
    walk_button = WalkButton(config.WALK_BUTTON)
    phases = standard_cycle(
        config.PRIMARY_GREEN_MS,
        config.SECONDARY_GREEN_MS,
        config.YELLOW_MS,
        config.ALL_RED_MS,
        config.WALK_MS,
        config.PED_CLEAR_MS,
    )
    control = TrafficControl(
        main_light,
        secondary_light,
        walk_signal,
        phases,
        config.MIN_YELLOW_MS,
        walk_button=walk_button,
        status_led=status_led,
    )

    start_wifi()
    print("pico-traffic-control running; Ctrl-C to stop")
    while True:
        control.tick()
        time.sleep_ms(config.TICK_MS)


main()
