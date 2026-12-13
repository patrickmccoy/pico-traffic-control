# main.py — runs automatically after boot.py.
import time

from machine import Pin

import config
from traffic_control import TrafficLight, TrafficControl

status_led = Pin(config.STATUS_LED, Pin.OUT)

green_led = Pin(config.GREEN_LED, Pin.OUT)
green2_led = Pin(config.GREEN2_LED, Pin.OUT)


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
    control = TrafficControl(main_light, secondary_light)

    start_wifi()
    print("pico-traffic-control running; Ctrl-C to stop")
    while True:
       control.cycle()


main()
