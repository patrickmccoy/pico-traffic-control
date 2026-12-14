# main.py — runs automatically after boot.py.
import time

from machine import Pin

import config
from traffic_control import TrafficControl, TrafficLight, standard_cycle
from walk_button import WalkButton

status_led = Pin(config.STATUS_LED, Pin.OUT)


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


def main():
    status_led.on()
    main_light = TrafficLight(config.RED_LED, config.YELLOW_LED, config.GREEN_LED)
    secondary_light = TrafficLight(config.RED2_LED, config.YELLOW2_LED, config.GREEN2_LED)
    walk = WalkButton(config.WALK_BUTTON)
    phases = standard_cycle(
        config.PRIMARY_GREEN_MS, config.SECONDARY_GREEN_MS, config.YELLOW_MS, config.ALL_RED_MS
    )
    control = TrafficControl(main_light, secondary_light, phases, config.MIN_YELLOW_MS, walk)

    start_wifi()
    print("pico-traffic-control running; Ctrl-C to stop")
    while True:
        control.tick()
        time.sleep_ms(config.TICK_MS)


main()
