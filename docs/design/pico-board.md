# Pico board

**Status: planned, not built.** One breadboard that holds only the Pico W, power and connectors. Everything else plugs into it: today's directly wired lights, button and OLED, and the new I2C modules. It is the prototype of the carrier board, so whatever is learned here goes into that design.

## Connectors

| Connector            | Pins | Signals                                             | Pico pins                      |
|----------------------|------|-----------------------------------------------------|--------------------------------|
| Module bus (2 or more) | 4  | GND, 3.3 V (module supply), SDA, SCL                | GP16 (pin 21), GP17 (pin 22)   |
| Walk OLED            | 5    | GND, 3.3 V, SDA, SCL, RST                           | GP2 (4), GP3 (5), GP14 (19)    |
| Direct head, primary | 4    | Red, yellow, green, GND                             | GP6, 7, 8 (9, 10, 11)          |
| Direct head, secondary | 4  | Red, yellow, green, GND                             | GP10, 11, 12 (14, 15, 16)      |
| Direct walk button   | 2    | Signal, GND                                         | GP9 (12)                       |
| Expander reset       | 1    | RESET for the MCP23017 heads (Stage A only)         | GP18 (24)                      |
| Expansion            | 9    | GND, 3.3 V, and the spare pins                      | GP19–22 (25–27, 29), GP26–28 (31, 32, 34) |
| Debug                | 3    | GND, TX, RX                                         | GP0 (1), GP1 (2)               |

These are the pins `src/config.py` already uses, so moving the build needs no code change. GP4 is damaged on the current Pico, and is left unconnected with GP5, GP13 and GP15.

New modules normally plug into the **module bus** and use no more Pico pins. The expansion connector is for things that can't be on I2C: GP26–28 are the analog inputs, and a buzzer needs one ordinary pin.

**Prevent wrong connections.** The module bus and the direct heads both have 4 pins, and plugging one into the other would connect the supply to a GPIO. Use Qwiic connectors for the module bus only, pin headers for everything else, and label every header, including its GND pin.

## Power

```
USB 5 V (VBUS, pin 40) ─┬─ Pico W ── 3V3(OUT), pin 36 ──┬── OLED, both sets of pull-ups
                        │                               └── A ┐
                        └─ fuse ── 3.3 V regulator ──────── B ┴ jumper ── module supply
```

- **The jumper** picks what feeds the modules. Use **A** for the first one or two modules, then **B**. Never connect both: that joins two regulator outputs.
- Use one breadboard power rail for the Pico's 3.3 V and the other for the module supply. Label them. Join the two ground rails. Many full-size breadboards have a gap halfway along each rail that needs bridging.

## What the signal head needs from this board

| Finding | What it means here |
|---------|--------------------|
| Heads run on 3.3 V LEDs, under 2 m of cable in total | No 5 V on the module connector, and no bus extender |
| Walk signals and buttons will be separate modules on the same bus | More bus connectors matter more than more GPIO connectors. Chaining works too, but a pole with three modules is easier to wire with several |
| Each ATtiny1616 breakout adds 10 kΩ pull-ups | With the board's 2.2 kΩ, five breakouts give 1.05 kΩ and six fall below the 1 kΩ minimum. **At most five** unless their pull-ups are removed. Finished modules have none fitted |
| Those pull-ups go to the module supply, not the Pico's | **Back-powering:** if the module supply is off while the Pico is on, current flows through the bus lines into the modules and may half-power them. Feeding both supplies from the same USB 5 V makes them rise and fall together. Measure it with the jumper removed |
| Modules flash red by themselves while the Pico is down | The module supply must stay on through a Pico reset. Both A and B do this, because RUN and watchdog resets don't switch off 3V3(OUT) |
| A shorted module cable must not stop the Pico | In position A it will, because the supply is shared. In position B, check whether the fuse acts before USB 5 V sags enough to reset the Pico |
| The [MCP23017 stage](prototype.md#stage-a-mcp23017-heads) needs a RESET wire | One extra pin beside the bus connectors. The finished carrier doesn't need it; GP18 goes back to expansion |
| Module faults need a logic analyzer to diagnose | Test points for SDA, SCL, both 3.3 V supplies and GND |

Two more for the direct wiring:

- **Put the lamp resistors on this board**, not at the lights. A shorted cable then can't overload a Pico pin.
- **Fit the OLED's 4.7 kΩ pull-ups here**, so the OLED cable carries only signals. They stay separate from the module bus's 2.2 kΩ.

## Layout

- Pico W at one end of a full-size breadboard, USB port facing out and the antenna end clear of wires.
- Regulator, fuse and jumper together, away from the antenna.
- Module bus connectors on the GP16/GP17 side.
- Reset button from RUN (pin 30) to GND. Leave BOOTSEL reachable.

## Parts

| Qty | Part                                                              | Notes                                                                 |
|-----|-------------------------------------------------------------------|-----------------------------------------------------------------------|
| 1   | Full-size (830-point) breadboard                                  |                                                                       |
| 1   | 3.3 V regulator, 500 mA or more, such as an LD1117V33             | Fit the capacitors its datasheet asks for. Check the pin order: its metal tab is the output, not GND |
| 1   | Resettable fuse, about 300 mA hold                                | In the 5 V feed, so its voltage drop doesn't reach the modules        |
| 2   | 2.2 kΩ resistor                                                   | Module bus pull-ups, to the **Pico's** 3.3 V                          |
| 2   | 4.7 kΩ resistor                                                   | OLED pull-ups, reused from today's build                              |
| 6   | Lamp resistors                                                    | Reused from today's build                                             |
| 2   | Qwiic breadboard adapter                                          | Module bus connectors. **Without pull-ups**, or count them            |
| 1   | 3-pin header and jumper                                           | Module supply selection                                               |
| 1   | Push button                                                       | Reset                                                                 |
| —   | 2.54 mm pin headers and labels                                    | All other connectors                                                  |

## Open questions

1. **How many bus connectors** should the finished carrier have? Two is the minimum. Decide once the walk and button modules are laid out on a pole.
2. **Should the Pico be able to switch the module supply off?** That would let it power-cycle a stuck module, but it brings back the back-powering problem. Not planned.
