# pico-traffic-control documentation

A model traffic signal controller on a Raspberry Pi Pico W, written in MicroPython. It runs two signal heads, an exclusive pedestrian crossing with a countdown, and a status page served over Wi-Fi. A latched fault mode flashes red whenever the outputs break the safety rules.

![The bench setup: two signal heads, the walk signal OLED and the walk button, run by a Pico W](images/setup-overview.jpg)

- **[Hardware build](hardware.md)**: parts, wiring and photos of the setup.
- **[Status page](status-page.md)**: a tour of the web UI, with screenshots.
- **[Hardware design proposal](design/README.md)**: plug-in I2C signal modules, each with its own microcontroller. Not built yet.
- **[Project README](../README.md)**: code layout, setup, everyday commands, how the controller works, and the roadmap.

## At a glance

- **Signal cycle**: all red → primary green → yellow → all red → secondary green → yellow, with an on-demand walk slot after each direction.
- **Pedestrians**: a debounced walk button, acknowledged by a quick blink of the Pico's LED. Walks are exclusive (all traffic red), shown on a 64×48 OLED: walking person, then flashing hand with a seconds countdown, then steady hand.
- **Safety**: the phase table is validated at startup, including minimum times, and every 50 ms tick reads the lights back from the pins. Any conflict, or a light or display that stops responding, latches into flashing red until reset.
- **Status page**: a read-only cabinet view that updates twice a second. It joins your Wi-Fi, or starts its own access point if it can't.
