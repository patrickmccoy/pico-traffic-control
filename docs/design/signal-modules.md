# Signal modules: hardware specification

**Status: proposal, not built.** Read the [overview](README.md) first. "Must" marks a requirement; anything else is a recommendation. Values marked *(estimate)* need measuring.

## Bus and connectors

| Item       | Requirement                                                                                   |
|------------|-----------------------------------------------------------------------------------------------|
| Signals    | I2C, 3.3 V. Must never see 5 V: the Pico's pins aren't 5 V tolerant                            |
| Speed      | 100 kHz                                                                                       |
| Pico pins  | I2C0 on GP16 (SDA, pin 21) and GP17 (SCL, pin 22). Don't use GP4: it is damaged on the current Pico |
| Connector  | JST SH, 1.0 mm, 4-pin (Qwiic / STEMMA QT layout): 1 GND, 2 3.3 V, 3 SDA, 4 SCL                  |
| Per module | Two connectors wired in parallel, so modules can be chained                                   |
| Pull-ups   | 2.2 kΩ to 3.3 V on SDA and SCL, **on the carrier only**. Modules get unpopulated footprints    |

### Why the modules get their own bus

- **400 kHz doesn't suit a long bus.** At the I2C limit of 400 pF, 400 kHz needs pull-ups of 885 Ω or less, but a standard 3 mA device can't pull a 3.3 V line low through less than about 970 Ω. At 100 kHz anything from 970 Ω to 2.9 kΩ works. (Formulas: [TI SLVA689](https://www.ti.com/lit/SLVA689).)
- **The OLED is too slow at 100 kHz.** One frame would take about 35 ms of the controller's 50 ms tick. It stays on I2C1 at 400 kHz.

With 2.2 kΩ, the bus meets the 100 kHz rise time up to the full 400 pF. Other people's breakouts often add their own pull-ups, which act in parallel: keep the total above 1 kΩ.

### Bus length

Plan for up to **16 modules and 2 m of cable in total** on one bus *(estimate: about 10 pF per module and 100 pF per metre)*. Measure the rise time on the longest setup: it must be under 1 µs (30% to 70%).

For longer runs, use a differential extender such as the PCA9615, or a second Pico. SparkFun's [PCA9615 guide](https://learn.sparkfun.com/tutorials/qwiic-differential-i2c-bus-extender-pca9615-hookup-guide/all) describes one for up to 100 ft; that board is retired, so check for its replacement.

### Addresses

Each module has a 16-position rotary or DIP switch that selects `0x10` to `0x1F`, read once at power-up. That range avoids the parts most likely to share a bus:

| Address       | Used by                                                                 |
|---------------|-------------------------------------------------------------------------|
| `0x20`–`0x27` | MCP23017 expander                                                       |
| `0x3C`, `0x3D`| SSD1306 OLED (only these two, so at most two OLEDs per bus)             |
| `0x40` up     | PCA9685 LED driver, which also answers at `0x70` by default             |
| `0x60`–`0x6F` | SparkFun Qwiic Button (`0x6F` by default)                               |
| `0x70`–`0x77` | TCA9548A I2C multiplexer                                                |

Some sensors do use `0x10`–`0x1F` (accelerometers at `0x18`/`0x19`, for example), so the controller must check a module's ID block and never trust an address alone. For more than 16 modules, add a TCA9548A.

## Power

- The Pico's `3V3(OUT)` pin should supply [no more than 300 mA](https://pip-assets.raspberrypi.com/categories/686-raspberry-pi-pico-w/documents/RP-008312-DS-2-pico-w-datasheet.pdf).
- Budget **15 mA per module**: one lamp at 5 mA, the microcontroller, and margin *(estimate)*. Sixteen modules come to 240 mA, which leaves little room.
- So the carrier must have **its own 3.3 V regulator, 500 mA or more, fed from 5 V**, for the module bus. Join only the grounds to the Pico's supply, not the two 3.3 V rails.
- Because the rails are separate, check that neither side feeds the other through SDA and SCL when only one is powered. Take the pull-ups from the Pico's 3.3 V.
- Fit a resettable fuse on the bus supply, so a shorted cable doesn't take the Pico down.
- Qwiic connectors aren't designed for hot-plugging. A module that is unplugged while running must fail safe, but plug modules in with the power off.

## The module microcontroller

### Requirements

- I2C target in hardware, at any 7-bit address chosen at run time
- Runs at 3.3 V, with a watchdog and brown-out detection
- A factory-programmed unique ID
- Enough pins: 2 bus, 3 lamps, 4 address switch, 1 status LED, 1 analog input, 1 programming (12 in all)

### Recommendation: ATtiny1616

| Need             | ATtiny1616                                                                  |
|------------------|-----------------------------------------------------------------------------|
| I2C target       | Hardware TWI with dual address match, SMBus-compatible                       |
| Unique ID        | 10-byte factory serial number (`SIGROW.SERNUM0`–`9`)                         |
| Drive            | 40 mA per pin absolute maximum, so it can drive 5 mA LEDs directly           |
| Pins             | 18 I/O in a 20-pin package, one used for programming (UPDI)                  |
| Clock            | Run at 10 MHz or less at 3.3 V; 20 MHz needs a higher supply                 |

Figures are from the [ATtiny1614/1616/1617 datasheet](https://ww1.microchip.com/downloads/en/DeviceDoc/ATtiny1614-16-17-DataSheet-DS40002204A.pdf). Confirm the clock limit and pin assignments there when drawing the schematic.

Alternatives considered:

- **CH32V003**: much cheaper, with I2C target mode, a watchdog and a unique ID. Its documents disagree on the ID's length (64 or 96 bits), and its tools are less familiar. Worth another look if many modules are made.
- **RP2040**: the same family as the controller, but needs external flash and far more board space than this job deserves.

### Settings

- Brown-out detection on, at about 2.6 V
- Hardware watchdog on, at 250 ms or less
- Internal oscillator; no crystal

## Signal head module

```
 bus in ──┬── bus out          SDA, SCL ──► MCU ──► R ──► red LED ────┐
          │                                     ──► R ──► yellow LED ─┤
          └── 3.3 V, GND       address switch ─►│                     │
                                                └◄── ADC ─────────────┼── 10 Ω ── GND
```

- **Lamps:** one MCU pin and one resistor per LED, lit when the pin is high, about 5 mA each. Example: a red LED with a 2.0 V drop needs (3.3 − 2.0) / 5 mA ≈ 270 Ω.
- **Choose LEDs with a forward voltage of 2.4 V or less.** This matters most for green: many bright "true green" LEDs need about 3 V, which leaves too little for the resistor on a 3.3 V supply. Yellow-green types are around 2.1 V. Brighter lamps need a 5 V supply and a transistor each, which this connector doesn't carry.
- **Dark by default:** every lamp must be off while the MCU is in reset or being programmed. LEDs driven from the pin to ground do this. If transistors are added, each gate needs a pull-down.
- **Lamp sensing:** all three LEDs return to ground through one 10 Ω resistor, read by the ADC. A 5 mA lamp gives 50 mV, about 90 counts on a 10-bit ADC with a 0.55 V reference. It detects an open or unplugged LED, which reading the pin can't. Include the footprint even if the first firmware doesn't use it; fit 0 Ω to bypass it.
- **Status LED:** small and not red, yellow or green, so nobody mistakes it for a lamp.
- **Decoupling:** 100 nF at the MCU and 10 µF at the connector.
- **Programming:** a 3-pin UPDI header (UPDI, 3.3 V, GND), reachable once assembled.
- **Marking:** the address switch must be readable, and the board labelled "3.3 V ONLY".

## Walk signal module

The same circuit, with a display instead of the three lamps. The module draws the icons, flashes the hand and runs the countdown itself, so the controller only sends a few bytes per change rather than full OLED frames. That also removes the limit of two OLEDs per bus: the display hangs off the module, not the shared bus. The ATtiny's only hardware I2C port is taken by the bus, so an OLED would need SPI or software I2C.

If contact is lost it must show the **steady hand** with the countdown dark.

## Button module

The same circuit, with a push button to ground and a "wait" LED. The module debounces the button and counts presses. The controller compares counts, so a press isn't lost if one read fails.

## Carrier board

- Socket for the Pico W, with the BOOTSEL button and USB port reachable
- At least two module bus connectors, the pull-ups, the regulator and the fuse
- The OLED bus on GP2/GP3, with 4.7 kΩ pull-ups and the reset line on GP14
- Headers for today's direct wiring (GP6–8, GP9, GP10–12)
- A reset button on the Pico's RUN pin, and test points for SDA, SCL, 3.3 V and GND

## Prototype with an MCP23017

An [MCP23017](https://ww1.microchip.com/downloads/en/devicedoc/20001952c.pdf) breakout on a breadboard is enough to prove the bus, the wiring and an I2C driver before any firmware exists. One chip runs up to five heads (16 pins, 3 each).

- **Wire its RESET pin to a Pico GPIO, with a 10 kΩ pull-down.** When the Pico resets, its pins float, the pull-down holds the expander in reset, its pins become inputs and the lamps go dark. Remove any pull-up the breakout has on RESET.
- **Limits:** 25 mA per pin, 125 mA into VDD in total.
- **What it can't do:** if the Pico hangs without resetting, the lamps stay as they were until the 3 s watchdog fires, as with today's direct wiring. It has no ID and no lamp sensing.

Bench use only. Don't build finished modules on it.

## Acceptance tests

A signal head module is done when all of these pass on real hardware, with a second module on the bus:

| #  | Test                                                       | Expected                                                             |
|----|------------------------------------------------------------|----------------------------------------------------------------------|
| 1  | Power up with no controller                                | Flashing red within 0.5 s; never green or yellow, even for an instant |
| 2  | Show each aspect in turn                                   | Exactly that lamp lit, and read back correctly                       |
| 3  | Stop the controller during green                           | Flashing red within 1.6 s                                            |
| 4  | Hold SDA low during green, then SCL                        | Flashing red within 1.6 s; bus recovers when released                |
| 5  | Unplug and replug one module during green                  | Controller faults; the other module goes to flashing red             |
| 6  | Reset the module's MCU during green                        | Controller faults within two ticks (100 ms)                          |
| 7  | Dip the supply slowly to 2 V and back                      | Lamps dark or red throughout, then flashing red                      |
| 8  | Disconnect the lit LED                                     | Lamp fault reported, if sensing is fitted                            |
| 9  | Set two modules to the same address                        | Controller reports a clash and doesn't run                           |
| 10 | 16 modules, 2 m of cable, 24 hours                         | No faults; polling takes under 20 ms per tick                        |
| 11 | `make deploy` with the module lit                          | Flashing red while the controller is stopped, then a normal start    |

Use a logic analyzer or oscilloscope for 1, 3 and 7: a brief wrong lamp is easy to miss by eye.
