# Signal head prototype on a breadboard

**Status: planned, not built.** The [signal head module](signal-modules.md#signal-head-module) on breadboards, connected to the [Pico board](pico-board.md), in two stages:

- **Stage A: MCP23017 expanders.** The chips are on hand and the driver is written, so this can start now. It proves the Pico board, the bus and the controller running lights over I2C.
- **Stage B: ATtiny1616 modules.** The real design, with its own firmware, failsafe, ID and lamp sensing.

Stage A doesn't change the design. An MCP23017 holds its last output if the Pico hangs or the data wires fail, can't say what it is, and can't detect a dead LED. See [why each module has its own microcontroller](README.md#why-each-module-has-its-own-microcontroller).

## Stage A: MCP23017 heads

One MCP23017-E/SP (28-pin DIP) per head, so each acts like a separate module. Two are used, and the third is a spare.

| Chip pin   | Name     | Connect to                                                                 |
|------------|----------|----------------------------------------------------------------------------|
| 9          | VDD      | Module supply, **3.3 V only**, with 100 nF to GND close to the chip         |
| 10         | VSS      | GND                                                                        |
| 12         | SCL      | GP17                                                                       |
| 13         | SDA      | GP16                                                                       |
| 15, 16, 17 | A0–A2    | Primary, `0x20`: all to GND. Secondary, `0x21`: A0 to 3.3 V, A1 and A2 to GND. Never leave them floating |
| 18         | RESET    | GP18, **with 10 kΩ to GND** at each chip                                   |
| 21         | GPA0     | 470 Ω → red LED → GND                                                      |
| 22         | GPA1     | 470 Ω → yellow LED → GND                                                   |
| 23         | GPA2     | 470 Ω → green LED → GND                                                    |

Leave the other pins unconnected. The bus needs the Pico board's 2.2 kΩ pull-ups, as bare chips have none.

- **The RESET wire makes this safe enough for the bench.** Whenever the Pico resets, GP18 floats, the 10 kΩ holds the chips in reset, and the lamps go dark. It is a fifth wire that the 4-pin module connector doesn't have, so it is for Stage A only.
- **Why 470 Ω:** the driver reads the real pin levels, and the chip needs 0.8 × VDD (2.64 V) to see a lit lamp as high. The [datasheet](https://ww1.microchip.com/downloads/en/devicedoc/20001952c.pdf) guarantees only VDD − 0.7 V (2.6 V) at 3 mA. Too much lamp current makes a lit lamp read as dark, which is a false fault. 470 Ω gives about 2.5 mA.

**Steps**

1. **Pico board.** Move today's build onto [its own breadboard](pico-board.md) with nothing on the module bus. *Done when* the normal cycle, a walk and the status page work as before.
2. **Find the chips.** Wire both, then scan the bus: `uv run mpremote exec "from machine import I2C, Pin; Pin(18, Pin.OUT, value=1); print(I2C(0, sda=Pin(16), scl=Pin(17), freq=100000, timeout=5000).scan())"`. *Done when* it prints `[32, 33]`. Run `make reset` afterwards.
3. **Run the cycle.** Set `MCP23017_ENABLED = True` in `src/config.py` and `make deploy`. *Done when* the lights cycle, a walk works, and each lit lamp pin measures **2.8 V or more**. If not, use larger resistors.
4. **Break it.** Reset the board after each:

| During a green            | Expected                                                                       |
|---------------------------|--------------------------------------------------------------------------------|
| Unplug one head's SDA     | Fault naming that head, whose green stays lit; the other flashes red; the status page still works. Plugged back in, it joins the flash |
| Unplug one head's supply  | The same, but note whether its lamps go out: the bus and RESET wires may half-power the chip |
| Reset the Pico            | Lamps dark, then the startup flash                                             |
| Unplug the RESET wire     | Both heads dark, and a fault                                                   |
| Unplug SDA at the Pico    | Fault. **Both heads stay as they were**, green included: the limit Stage B removes |

5. **Leave it running overnight.** *Done when* there are no faults. The controller faults on a single failed read, so this shows whether it should retry once first.

## Stage B: ATtiny1616 modules

Order these parts once Stage A works. Set `MCP23017_ENABLED = False` or leave the MCP23017 heads on the bus: the addresses don't clash.

### Parts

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

### Module wiring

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

### Firmware

C++ with [megaTinyCore](https://github.com/SpenceKonde/megaTinyCore), in `modules/signal_head/` in this repo (`firmware/` already holds the Pico's MicroPython downloads). Build with the internal clock at **10 MHz**, brown-out detection at 2.6 V and the hardware watchdog on.

**Uncertain, so test it first:** protocol reads use a repeated start. megaTinyCore's documentation doesn't say whether its Wire library passes on the register number before asking for the reply. If it doesn't, handle the I2C interrupt directly.

### Steps

Finish each one before starting the next.

1. **Program a module.** Blink the status LED with no lamps fitted. This also replaces the breakout's factory firmware. *Done when* it blinks from a `make` command.
2. **Lamps, no bus.** Fit the lamps and sensing. The firmware flashes red, and a test build steps through each lamp. *Done when* each lamp draws 4–6 mA, and the sense reading clearly separates lit, dark and unplugged.
3. **One module on the bus.** Add the ID, `SHOW` and `STATE` registers, driven by a bench script on the Pico rather than the controller. *Done when* 10,000 reads have no errors, and SDA and SCL rise in under 1 µs.
4. **Failsafe.** Add the 1.5 s timeout, the watchdog and stuck-bus recovery. *Done when* tests 1–4 and 6 pass from the bench script.
5. **Two modules.** Chain the second, then switch the module supply from the Pico to the regulator. *Done when* tests 5, 8 and 9 pass from the bench script.
6. **Real controller.** Write the driver, passing `tests/test_driver_contract.py`, and run the cycle on the modules.

Then draw the schematic.

### Which acceptance tests apply

| [Test](signal-modules.md#acceptance-tests) | On the breadboard                                                                |
|-------|-----------------------------------------------------------------------------------------------------|
| 1–6, 8, 9 | Yes. Until step 6, the bench script stands in for the controller and reports the fault itself   |
| 7     | Only with an adjustable supply feeding the module, disconnected from the Pico board                 |
| 10    | Partly: two modules, the longest cables available, 24 hours. Sixteen modules waits for real boards   |
| 11    | Yes, after step 6                                                                                   |

### Measure and record

These settle estimates in the spec:

- Current per module, lit and dark (the breakout's power LED adds to it), against the 15 mA budget
- Lamp current and brightness for each color with 270 Ω
- Bus rise time with one and two modules
- Voltage on the module supply when it is disconnected but the bus isn't (see [back-powering](pico-board.md#what-the-signal-head-needs-from-this-board))
