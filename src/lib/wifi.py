"""Minimal Wi-Fi helper for the Pico W."""

import time

import network


def connect(ssid, password, timeout_s=15):
    """Connect to Wi-Fi in station mode. Returns the WLAN object, or None on failure."""
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if wlan.isconnected():
        return wlan

    wlan.connect(ssid, password)
    deadline = time.ticks_add(time.ticks_ms(), timeout_s * 1000)
    while not wlan.isconnected():
        if time.ticks_diff(deadline, time.ticks_ms()) <= 0:
            print("wifi: timed out, status =", wlan.status())
            wlan.active(False)
            return None
        time.sleep_ms(250)

    print("wifi: connected, ip =", wlan.ifconfig()[0])
    return wlan
