# traffic_control.py — a single red/yellow/green traffic light and a control class
import time

from machine import Pin

class TrafficControl:
    def __init__(self, primary, secondary):
        self.primary = primary
        self.secondary = secondary
        self.deconfliction_time = 1.0
        self.yellow_time = 2.0

    def cycle(self):
        self.deconfliction()

        self.primary.green_active()
        self.check_for_fault()
        time.sleep(8.0)

        self.primary.yellow_active()
        time.sleep(self.yellow_time)

        self.deconfliction()

        self.secondary.green_active()
        self.check_for_fault()
        time.sleep(5.0)

        self.secondary.yellow_active()
        time.sleep(self.yellow_time)

    def deconfliction(self):
        self.primary.red_active()
        self.secondary.red_active()
        time.sleep(self.deconfliction_time)

    def fault_mode(self):
        self.primary.all_off()
        self.secondary.all_off()

        while True:
            self.primary.toggle_red()
            self.secondary.toggle_red()
            time.sleep(0.8)

    def check_for_fault(self):
        if self.primary.is_green_on() and self.secondary.is_green_on():
            self.fault_mode()


class TrafficLight:
    def __init__(self, red, yellow, green):
        self.red = Pin(red, Pin.OUT)
        self.yellow = Pin(yellow, Pin.OUT)
        self.green = Pin(green, Pin.OUT)

    def toggle_all(self):
        self.red.toggle()
        self.yellow.toggle()
        self.green.toggle()

    def toggle_red(self):
        self.red.toggle()

    def is_green_on(self):
       return self.green.value() == 1

    def all_off(self):
        self.red.off()
        self.yellow.off()
        self.green.off()

    def red_active(self):
        self.green.off()
        self.yellow.off()
        self.red.on()

    def yellow_active(self):
        self.green.off()
        self.red.off()
        self.yellow.on()

    def green_active(self):
        self.red.off()
        self.yellow.off()
        self.green.on()
