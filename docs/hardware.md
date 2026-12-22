# Hardware build

This is the current build, with every part wired straight to the Pico. For the planned plug-in I2C modules, see the [hardware design proposal](design/README.md).

<!-- Photo: overall bench setup (images/setup-overview.jpg). -->

## Parts

- Raspberry Pi Pico W
- 6 LEDs (red, yellow and green for each of two signal heads), each with a current-limiting resistor
- A momentary push button for the walk call
- SparkFun Micro OLED breakout (64×48 SSD1306, the older non-Qwiic version) for the walk signal
- 2 × 4.7 kΩ resistors as I2C pull-ups
- Breadboard and jumper wires, and a USB cable that carries data

## Wiring

| Part                             | Pico W pin                | Notes                                                              |
|----------------------------------|---------------------------|--------------------------------------------------------------------|
| Primary light red/yellow/green   | GP6 / GP7 / GP8           | LED + resistor to GND                                              |
| Secondary light red/yellow/green | GP10 / GP11 / GP12        | LED + resistor to GND                                              |
| Walk button                      | GP9 and GND               | Internal pull-up; pressed reads 0                                  |
| Walk signal OLED SDA / SCL       | GP2 (pin 4) / GP3 (pin 5) | I2C1 at `0x3D`; 4.7 kΩ pull-ups to 3.3 V on both lines             |
| Walk signal OLED RST             | GP14 (pin 19)             | Pulsed low at startup; the older Micro OLED won't answer without it |
| Walk signal OLED 3V3 / GND       | 3V3(OUT) (pin 36) / GND   | **3.3 V only**                                                     |

Pin numbers and timings live in [`src/config.py`](../src/config.py), and [`src/hardware.py`](../src/hardware.py) turns them into devices. To support other hardware, see "Adding hardware" in the [project README](../README.md#how-it-works).

<!-- Photo: close-up of the Pico wiring (images/pico-wiring.jpg). -->

## The walk signal OLED

The OLED is laid out like a combined countdown signal head: the hand or walking person on the left, and during the flashing-hand clearance the seconds left in large seven-segment digits on the right.

<!-- Photos: images/oled-walk.jpg, images/oled-countdown.jpg, images/oled-dont-walk.jpg. -->

Getting the older Micro OLED talking took some work:

- **Pull-ups.** This version of the board has no I2C pull-up resistors, so the bus needs 4.7 kΩ resistors from SDA and SCL to 3.3 V.
- **Reset.** The OLED stays silent on the bus until its RST pin is pulsed low after power-up, so RST is wired to GP14 and the code pulses it at startup.
- **Address.** With D/C tied to 3.3 V, the OLED answers at `0x3D`.
- **Orientation.** The display is mounted upside down, so it is flipped 180° in software (`OLED_FLIP_180` in `config.py`).

## Notes on this board

GP4 on this particular Pico W is damaged: once driven high it can't be pulled low again. That's why I2C uses I2C1 on GP2/GP3 rather than the more common I2C0 on GP4/GP5.
