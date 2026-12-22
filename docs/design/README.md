# Hardware design: plug-in signal modules

**Status: proposal. Nothing here has been built.** This is the starting point for designing the next generation of hardware: traffic lights, walk signals and buttons that plug into a shared I2C bus instead of being wired pin by pin to the Pico.

- **[Signal modules](signal-modules.md)**: the hardware. Bus, power, the microcontroller on each module, circuits, prototype and acceptance tests.
- **[Module protocol](module-protocol.md)**: what the module firmware does and how the controller talks to it.
- **[Current build](../hardware.md)**: what exists today, and must keep working.

## Goal

Someone should be able to plug in the modules they have, from one traffic light to several intersections, tell the controller which is which, and run. No code changes and no pin numbers.

## The pieces

```
                      ┌─ OLED bus, 400 kHz (I2C1: GP2/GP3) ── today's walk OLED
 Pico W on a carrier ─┤
                      └─ module bus, 100 kHz (I2C0: GP16/GP17)
                            ├── signal head module   0x10
                            ├── signal head module   0x11
                            ├── walk signal module   0x12
                            └── button module        0x13
```

| Piece                  | Does                                                                 |
|------------------------|----------------------------------------------------------------------|
| **Carrier board**      | Holds the Pico W; provides bus connectors, pull-ups and 3.3 V power  |
| **Signal head module** | One red/yellow/green light                                           |
| **Walk signal module** | Hand / walking person, with a countdown                              |
| **Button module**      | A walk button, and later a vehicle detector                          |

All three modules share one microcontroller, one bus circuit and one protocol. Design the signal head first; the others reuse it.

## Why each module has its own microcontroller

A plain I/O expander such as the MCP23017 is simpler, but it has two problems here:

1. **It keeps its outputs when the controller dies.** A green stays green while the Pico is hung or restarting. Today's lights go dark on a reset because they hang directly off the Pico's pins.
2. **It can't say what it is.** A bus scan finds an address, not "a signal head".

With a microcontroller, a module flashes red by itself when it stops hearing from the controller, and it reports its type and a unique ID. The expander is still useful as a [prototype](signal-modules.md#prototype-with-an-mcp23017).

## Decisions

| Decision                                                            | Status      |
|---------------------------------------------------------------------|-------------|
| Microcontroller on every module, not a plain expander               | Recommended |
| ATtiny1616 as that microcontroller                                  | Recommended |
| 3.3 V only, Qwiic-compatible 4-pin connector                        | Recommended |
| Modules on their own bus at 100 kHz, separate from the OLED         | Recommended |
| Address set by a 16-position switch, `0x10`–`0x1F`                  | Recommended |
| Module goes to flashing red after 1.5 s without contact             | Recommended; confirm against real tick gaps |
| Today's direct GPIO wiring stays supported                          | Decided     |
| Detection only suggests a setup; the user confirms and saves it     | Decided     |

## Open questions

1. **Lamps:** bare LEDs, or a scale-model housing? This sets the board shape and LED package.
2. **Distance:** how far from the Pico is the farthest light? Beyond about 2 m of total cable, see [bus length](signal-modules.md#bus-length).
3. **Walk signal display:** a small OLED driven by the module, or LEDs and a two-digit seven-segment display?
4. **Combined modules:** should a signal pole carry a head, walk signal and button on one board? Protocol v1 has one function per address, so this would need two or three addresses or a protocol change.
5. **Assembly:** hand-soldered or factory-assembled? This decides between SOIC and QFN parts.
6. **Module firmware tools:** language and build setup, and whether it lives in this repo.

## Suggested order

1. Prove the bus and driver with an [MCP23017 on a breadboard](signal-modules.md#prototype-with-an-mcp23017).
2. Write the signal head firmware on an ATtiny1616 development board, following the [protocol](module-protocol.md).
3. Run the [acceptance tests](signal-modules.md#acceptance-tests) on that breadboard version.
4. Draw the signal head schematic and board, then the carrier.
5. Do the button module, then the walk signal.

The controller software for this is planned in the [project roadmap](../../README.md#roadmap). The hardware work doesn't have to wait for it: `src/devices.py` already defines what a driver must do.
