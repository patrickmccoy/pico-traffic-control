# Hardware design: plug-in signal modules

**Status: proposal. No hardware here has been built yet.** This is the starting point for designing the next generation of hardware: traffic lights, walk signals and buttons that plug into a shared I2C bus instead of being wired pin by pin to the Pico.

- **[Signal modules](signal-modules.md)**: the hardware. Bus, power, the microcontroller on each module, circuits, prototype and acceptance tests.
- **[Module protocol](module-protocol.md)**: what the module firmware does and how the controller talks to it.
- **[Signal head prototype](prototype.md)**: parts, wiring and steps for the breadboard version.
- **[Pico board](pico-board.md)**: the breadboard with the Pico and every connector, which becomes the carrier.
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

With a microcontroller, a module flashes red by itself when it stops hearing from the controller, and it reports its type and a unique ID.

## Decisions

| Decision                                                            | Status      |
|---------------------------------------------------------------------|-------------|
| Microcontroller on every module, not a plain expander               | Decided     |
| ATtiny1616 as that microcontroller                                  | Decided for the prototype |
| 3.3 V only, Qwiic-compatible 4-pin connector                        | Recommended |
| Modules on their own bus at 100 kHz, separate from the OLED         | Recommended |
| Address set by a 16-position switch, `0x10`–`0x1F`                  | Recommended |
| Module goes to flashing red after 1.5 s without contact             | Recommended; confirm against real tick gaps |
| 5 mm through-hole LEDs in an evenly spaced vertical row, housing later | Decided  |
| Tabletop use: under 2 m of cable in total, no bus extender          | Decided     |
| One function per board; a pole is several modules chained together  | Decided     |
| Hand-soldered boards: SOIC chip, 0805 or larger parts               | Decided     |
| Prototype first with MCP23017 chips already on hand, then the ATtiny1616; the module design doesn't change | Decided |
| Module firmware in C++ with megaTinyCore, in this repo (`modules/`) | Decided     |
| Today's direct GPIO wiring stays supported                          | Decided     |
| Detection only suggests a setup; the user confirms and saves it     | Decided     |

## Open questions

1. **Walk signal display:** a small OLED driven by the module, or LEDs and a two-digit seven-segment display? Decide when the walk module is designed; today's OLED keeps its own connector until then.
2. **Housing:** which scale, and so what spacing between the lamps? Needed before the signal head board is drawn, not for the breadboard.

The Pico board has [two of its own](pico-board.md#open-questions).

## Suggested order

1. Build the [Pico board and two MCP23017 heads](prototype.md#stage-a-mcp23017-heads) on breadboards.
2. Build [two ATtiny1616 modules](prototype.md#stage-b-attiny1616-modules), with their firmware.
3. Run the [acceptance tests](signal-modules.md#acceptance-tests) on them.
4. Draw the signal head schematic and board, then the carrier.
5. Do the button module, then the walk signal.

The controller software for this is planned in the [project roadmap](../../README.md#roadmap). The hardware work doesn't have to wait for it: `src/devices.py` already defines what a driver must do.
