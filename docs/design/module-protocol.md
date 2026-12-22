# Module protocol, version 1

**Status: proposal.** A simulation of two signal heads following these rules ran against the project's real controller with no controller changes. It covered normal running, a controller hang, a module restart and a cut cable. Nothing has run on real hardware.

The key words are the same as in the [hardware spec](signal-modules.md): "must" is a requirement.

## Rules every module follows

1. **Start in failsafe.** A module powers up in failsafe, never in a normal state.
2. **Failsafe is safe on its own.** Signal heads flash red (500 ms on, 500 ms off), walk signals show the steady hand, button modules turn their LED off.
3. **Losing contact means failsafe.** Enter it after **1.5 s** without a valid `SHOW` or a completed `STATE` read. Other traffic on the bus doesn't count.
4. **Leave failsafe only on a safe command.** `SHOW` red or dark, or steady hand, ends failsafe. Green, yellow and walk are rejected until then.
5. **Never light two lamps.** Turn lamps off before turning one on.
6. **Stopping is always allowed.** `SHOW` red or dark must be obeyed immediately in any state.
7. **Don't enforce sequence or timing.** Green before red, minimum yellow and conflicts between heads are the controller's job. A module can't see the others.
8. **Never block the bus.** Answer from memory, without long clock stretching (under 100 µs). If the bus is stuck for 100 ms, reset the I2C peripheral.

**Why 1.5 s?** In fault mode the controller only writes every 800 ms, so the timeout must be longer than that. It must also be shorter than the controller's 3 s watchdog, so the lights are safe before the Pico restarts. The status page's "worst gap" shows how late ticks really get; a gap over 1.5 s during a green would cause a fault.

## Transactions

- **Write:** `[register, data..., CRC]`
- **Read:** write `[register]`, repeated start, read `[data..., CRC]`

The CRC covers the register number and the data. It is CRC-8 with polynomial `0x07`, initial value `0xFF`, no reflection and no final XOR. The CRC of the ASCII text `123456789` is `0xFB`. The initial value isn't zero, so a dead bus that reads all zeros never looks valid.

A module ignores a write with a bad CRC, an unknown register or an unknown value, and sets the `REJECTED` flag. Multi-byte values are little-endian.

## Registers

| Register      | Access | Data                                                                                  |
|---------------|--------|---------------------------------------------------------------------------------------|
| `0x00` ID     | read   | `0x54 0x43` ("TC"), protocol version, type, hardware revision, firmware major, firmware minor, unique ID (10 bytes) |
| `0x20` STATE  | read   | flags, value, count                                                                   |
| `0x30` SHOW   | write  | code, duration (2 bytes, in units of 100 ms; 0 if not used)                            |
| `0x31` CLEAR  | write  | none. Clears every flag except `FAILSAFE` and `IDENTIFYING`                            |
| `0x40` IDENTIFY | write | seconds to identify itself (0 stops). Rejected outside failsafe                       |

### Types, codes and state

| Type              | `SHOW` code                                                    | `STATE` value               | `STATE` count                          |
|-------------------|----------------------------------------------------------------|-----------------------------|----------------------------------------|
| 1: signal head    | 0 dark, 1 red, 2 yellow, 4 green                               | Lamps really lit, as bits: 1 red, 2 yellow, 4 green | 0              |
| 2: walk signal    | 1 steady hand, 2 walk, 4 flashing hand                         | State shown, same codes     | Seconds on the countdown, or `0xFF` when dark |
| 3: button         | 0 "wait" LED off, 1 on                                         | 1 while pressed, else 0     | Presses since power-up, wrapping at 256 |

- **Signal head value** must come from the hardware (the pins, or the current sense), not from the last command. More than one bit set means a fault.
- **Walk countdown:** the duration sent with "flashing hand" is the length of the clearance. The count rounds up and stays at 1 until the controller sends the next state; the module never changes state by itself. A duration of 0 means no countdown.

### Flags

| Bit | Name          | Meaning                                                      |
|-----|---------------|--------------------------------------------------------------|
| 0   | `FAILSAFE`    | In failsafe now                                              |
| 1   | `RESTARTED`   | Has powered up or reset since the last `CLEAR`               |
| 2   | `TIMED_OUT`   | Has lost contact since the last `CLEAR`                      |
| 3   | `REJECTED`    | Has rejected a write since the last `CLEAR`                  |
| 4   | `LAMP_FAULT`  | A lit lamp draws no current, or a dark one does              |
| 5   | `IDENTIFYING` | Identifying itself now                                       |

While identifying, a head keeps flashing red but fast (4 times a second), a walk signal flashes its hand fast, and a button flashes its LED. It never shows green or walk.

### Example bytes

| Action                              | Bytes                    |
|-------------------------------------|--------------------------|
| Show red                            | write `30 01 00 00 13`   |
| Show green                          | write `30 04 00 00 D3`   |
| Read the state of a head on green   | write `20`, read `00 04 00 4B` |

## How the controller uses it

The driver implements the interfaces in [`src/devices.py`](../../src/devices.py):

| Interface call                   | On the bus                                                                 |
|----------------------------------|----------------------------------------------------------------------------|
| `SignalHead.show(aspect)`        | `SHOW`                                                                     |
| `SignalHead.aspect()`            | Read `STATE`. Return `MIXED` if `FAILSAFE` or `LAMP_FAULT` is set           |
| `PedSignal.show()` and `tick()`  | `SHOW` on a change; read `STATE` every tick for the state and count        |
| `CallInput.take_request()`       | Read `STATE`; a changed count is a request                                 |

- **No heartbeat command is needed.** The controller already calls `aspect()` on every head each tick, which keeps the modules in contact. In fault mode, its red flash does the same.
- **Errors are not hidden.** A missing reply or bad CRC raises `OSError`, which the controller turns into a fault naming the light. Whether to retry once first is a question for bench testing.
- **A restarted module is noticed** because `aspect()` returns `MIXED`, which is already a fault.
- **Bus timeout:** MicroPython allows 50 ms per I2C transaction by default, a whole tick. Create the bus with `timeout=5000` (5 ms).
- **Time per tick:** reading one module's state takes about 0.7 ms at 100 kHz, so 16 modules take about 11 ms plus Python's overhead.

A new driver must pass `tests/test_driver_contract.py`. Its test setup has to send `SHOW` dark first, to take the simulated module out of failsafe.

## Finding modules

1. Scan `0x10`–`0x1F` and read the ID block from every address that answers.
2. Ignore anything without the "TC" marker, a valid CRC and a known protocol version.
3. A CRC error at an address that answers can mean two modules share it: their unique IDs differ, so their replies collide.
4. For each module, the user presses "identify", sees which one flashes, and gives it a role.
5. The saved setup stores each module's address, type and unique ID.

At start-up the controller compares the bus with the saved setup. A missing or different module means flashing red and a clear message. It must never carry on with fewer lights than expected.
