# Signal head prototype on a breadboard

**Status: planned, not built.** This builds the [signal head module](signal-modules.md#signal-head-module) with its real microcontroller on a breadboard, connected to the [Pico board](pico-board.md). Values marked *(estimate)* need measuring.

## Parts

Build **two** modules: several acceptance tests need a second one on the bus.

| Qty | Part                                                                                     | Notes                                                        |
|-----|------------------------------------------------------------------------------------------|--------------------------------------------------------------|
| 2   | [Adafruit 5690](https://www.adafruit.com/product/5690), ATtiny1616 breakout              | Two Qwiic connectors, 10 kΩ bus pull-ups, no bootloader       |
| 1   | [Adafruit 5879](https://www.adafruit.com/product/5879), UPDI Friend                      | Programmer. Set its switch to 3V                             |
| 2   | 5 mm red, yellow and green LEDs (one set per module)                                     | Diffused, forward voltage 2.4 V or less; green 565–575 nm, **not** "true green" |
| 2   | 5 mm blue LED                                                                            | Status LED                                                   |
| 6   | 270 Ω resistor                                                                           | One per lamp                                                 |
| 2   | 470 Ω resistor                                                                           | Status LED                                                   |
| 2   | 10 Ω resistor, 1%                                                                        | Lamp sensing                                                 |
| 2   | 4-position DIP switch                                                                    | Address                                                      |
| 2   | 10 µF capacitor                                                                          | Across the module's supply                                   |
| 1   | Qwiic cable with male jumper ends                                                        | Pico board to first module                                   |
| 1   | Qwiic cable, 100 mm or longer                                                            | First module to second                                       |
| 2   | Half-size breadboard                                                                     | One per module                                               |
| 1   | Logic analyzer, 4 channels or more                                                       | For the timing tests                                         |

The Pico board has [its own parts list](pico-board.md#parts).

## Module wiring

Numbers are the ones printed on the breakout, which are also megaTinyCore's pin numbers.

| Function        | Breakout pin | Chip pin           | Connect to                                          |
|-----------------|--------------|--------------------|-----------------------------------------------------|
| Red lamp        | 0            | PA4                | 270 Ω → LED → lamp return                           |
| Yellow lamp     | 1            | PA5                | 270 Ω → LED → lamp return                           |
| Green lamp      | 2            | PA6                | 270 Ω → LED → lamp return                           |
| Lamp sense      | 3            | PA7 (AIN7)         | Lamp return, which goes to GND through 10 Ω         |
| Address bit 0–2 | 4, 5, 6      | PB5, PB4, PB3      | DIP switch to GND, internal pull-ups                |
| Address bit 3   | 11           | PC1                | DIP switch to GND, internal pull-up                 |
| Status LED      | 12           | PC2                | 470 Ω → blue LED → GND                              |
| Spare           | 13, 14, 15, 16 | PC3, PA1, PA2, PA3 | Keep 14 and 15 free: they can be a debug serial port |
| SDA, SCL        | SDA, SCL     | PB1, PB0           | Qwiic connector                                     |
| Programming     | UPDI         | PA0                | UPDI Friend                                         |

- All three lamps are on port A, so the firmware can change them with one register write.
- A closed switch is a 1. All open is `0x10`, all closed is `0x1F`.
- Only the lamps return through the 10 Ω resistor. The status LED goes straight to GND.
- Leave the breakout's voltage jumper alone, and power **Vin** with 3.3 V only. The bus pull-ups go to Vin, so 5 V there would put 5 V on the Pico's pins.
- The breakout's own red LED (pin 10) must stay off, so it can't be mistaken for a lamp.
- **While programming, connect only UPDI and GND** if the module is powered from the Pico board. Connecting the programmer's PWR pin as well joins two supplies.

## Firmware

C++ with [megaTinyCore](https://github.com/SpenceKonde/megaTinyCore), in `modules/signal_head/` in this repo (`firmware/` already holds the Pico's MicroPython downloads). Build with the internal clock at **10 MHz**, brown-out detection at 2.6 V and the hardware watchdog on.

**Uncertain, so test it first:** protocol reads use a repeated start. megaTinyCore's documentation doesn't say whether its Wire library passes on the register number before asking for the reply. If it doesn't, handle the I2C interrupt directly.

## Steps

Finish each one before starting the next.

1. **Pico board.** Move today's build onto [its own breadboard](pico-board.md) with nothing on the module bus. *Done when* the normal cycle, a walk and the status page work as before.
2. **Program a module.** Blink the status LED with no lamps fitted. This also replaces the breakout's factory firmware. *Done when* it blinks from a `make` command.
3. **Lamps, no bus.** Fit the lamps and sensing. The firmware flashes red, and a test build steps through each lamp. *Done when* each lamp draws 4–6 mA, and the sense reading clearly separates lit, dark and unplugged.
4. **One module on the bus.** Add the ID, `SHOW` and `STATE` registers, driven by a bench script on the Pico rather than the controller. *Done when* 10,000 reads have no errors, and SDA and SCL rise in under 1 µs.
5. **Failsafe.** Add the 1.5 s timeout, the watchdog and stuck-bus recovery. *Done when* tests 1–4 and 6 pass from the bench script.
6. **Two modules.** Chain the second, then switch the module supply from the Pico to the regulator. *Done when* tests 5, 8 and 9 pass from the bench script.
7. **Real controller.** Write the driver, passing `tests/test_driver_contract.py`, and run the cycle on the modules.

Then draw the schematic.

## Which acceptance tests apply

| [Test](signal-modules.md#acceptance-tests) | On the breadboard                                                                |
|-------|-----------------------------------------------------------------------------------------------------|
| 1–6, 8, 9 | Yes. Until step 7, the bench script stands in for the controller and reports the fault itself   |
| 7     | Only with an adjustable supply feeding the module, disconnected from the Pico board                 |
| 10    | Partly: two modules, the longest cables available, 24 hours. Sixteen modules waits for real boards   |
| 11    | Yes, after step 7                                                                                   |

## Measure and record

These settle estimates in the spec:

- Current per module, lit and dark (the breakout's power LED adds to it), against the 15 mA budget
- Lamp current and brightness for each color with 270 Ω
- Bus rise time with one and two modules
- Voltage on the module supply when it is disconnected but the bus isn't (see [back-powering](pico-board.md#what-the-signal-head-needs-from-this-board))
