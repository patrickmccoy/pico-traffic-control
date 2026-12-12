# main.py — runs automatically after boot.py.
import time

from machine import Pin

import config

status_led = Pin(config.STATUS_LED, Pin.OUT)

red_led = Pin(config.RED_LED, Pin.OUT)
yellow_led = Pin(config.YELLOW_LED, Pin.OUT)
green_led = Pin(config.GREEN_LED, Pin.OUT)

red2_led = Pin(config.RED2_LED, Pin.OUT)
yellow2_led = Pin(config.YELLOW2_LED, Pin.OUT)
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

def all_off():
    red_led.off()
    yellow_led.off()
    green_led.off()

def toggle_all():
    for led in [red_led, yellow_led, green_led]:
        led.toggle()

def cycle_light(red_led, yellow_led, green_led, state):
    if state == "RED":
        green_led.off()
        yellow_led.off()
        red_led.on()
    elif state == "YELLOW":
        green_led.off()
        red_led.off()
        yellow_led.on()
    elif state == "GREEN":
        yellow_led.off()
        red_led.off()
        green_led.on()
    else:
        all_off()


def main():
    status_led.on()
    all_off()
    start_wifi()
    print("pico-traffic-control running; Ctrl-C to stop")
    while True:
        cycle_light(red_led, yellow_led, green_led, "RED")
        cycle_light(red2_led, yellow2_led, green2_led, "RED")
        time.sleep(1.0)
        cycle_light(red_led, yellow_led, green_led, "GREEN")
        time.sleep(5.0)
        cycle_light(red_led, yellow_led, green_led, "YELLOW")
        time.sleep(2.0)

        cycle_light(red_led, yellow_led, green_led, "RED")
        cycle_light(red2_led, yellow2_led, green2_led, "RED")
        time.sleep(1.0)
        cycle_light(red2_led, yellow2_led, green2_led, "GREEN")
        time.sleep(5.0)
        cycle_light(red2_led, yellow2_led, green2_led, "YELLOW")
        time.sleep(2.0)


main()
