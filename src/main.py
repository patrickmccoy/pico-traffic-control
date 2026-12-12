# main.py — runs automatically after boot.py.
import time

from machine import Pin

import config

led = Pin(config.STATUS_LED, Pin.OUT)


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
    led.on()
    start_wifi()
    print("pico-traffic-control running; Ctrl-C to stop")
    while True:
        led.toggle()
        if led.value() == 1:
            time.sleep(1.5)
        else:
            time.sleep(0.5)


main()
