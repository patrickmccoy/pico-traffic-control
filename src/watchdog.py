# watchdog.py — RP2040 hardware watchdog, and a record of why the board last reset.
#
# If the controller stops ticking (a hang anywhere in the asyncio loop), the
# watchdog resets the board, which goes dark and then starts over with the
# startup flash. Lights frozen mid-phase are worse than a restart.
#
# The watchdog's scratch registers survive a watchdog reset, so they carry a
# little state across it. On every feed the loop records the uptime and the
# current phase. A breadcrumb records what the firmware is busy with. After a
# hang, last_reset() reports when and where it hung, and in what code.
#
# Register addresses are for the RP2040 (Pico W), not the RP2350 (Pico 2 W).
from machine import WDT, mem32

_BASE = 0x40058000
_CTRL = _BASE
_REASON = _BASE + 0x08
_ARMED_REG = _BASE + 0x0C  # SCRATCH0-3 are free; the SDK uses SCRATCH4-7
_UPTIME_REG = _BASE + 0x10
_PHASE_REG = _BASE + 0x14
_CRUMB_REG = _BASE + 0x18
_ENABLE = 1 << 30
_REASON_TIMER = 1  # the watchdog timed out
_REASON_FORCE = 2  # machine.reset(), e.g. make deploy / make reset
ARMED = 0x7AFF1C00

# Breadcrumbs: what the firmware is doing right now.
IDLE = 0  # in the asyncio scheduler: waiting on timers or the network stack
TICK = 1
WIFI = 2
WEB = 3
CRUMBS = {
    IDLE: "asyncio scheduler / network stack",
    TICK: "controller tick",
    WIFI: "Wi-Fi driver",
    WEB: "web request",
}


def crumb(code):
    """Record what the firmware is about to do; a watchdog reset preserves it."""
    mem32[_CRUMB_REG] = code


def last_reset():
    """Why the board last started, as plain data. Call before Watchdog() arms."""
    reason = mem32[_REASON]
    if reason & _REASON_TIMER and mem32[_ARMED_REG] == ARMED:
        phase = mem32[_PHASE_REG]
        return {
            "cause": "watchdog",
            "uptime_ms": mem32[_UPTIME_REG] * 1000,
            "phase_index": phase - 1 if phase else None,
            "doing": CRUMBS.get(mem32[_CRUMB_REG], "unknown"),
        }
    if reason & _REASON_FORCE:
        return {"cause": "reset"}
    if reason & _REASON_TIMER:
        return {"cause": "watchdog (not armed by this app)"}
    return {"cause": "power on"}  # power-up, or the RUN pin / a reset button


class Watchdog:
    """Arms the hardware watchdog. Call feed() every tick; once armed it can
    only be stopped by disarm() (or a reset)."""

    MAX_TIMEOUT_MS = 8388  # the RP2040's limit

    def __init__(self, timeout_ms):
        self._wdt = WDT(timeout=min(timeout_ms, self.MAX_TIMEOUT_MS))
        mem32[_ARMED_REG] = ARMED

    def feed(self, uptime_ms, phase_index):
        self._wdt.feed()
        mem32[_UPTIME_REG] = uptime_ms // 1000
        mem32[_PHASE_REG] = 0 if phase_index is None else phase_index + 1


def disarm():
    """Stop the watchdog. Only for a deliberate stop (Ctrl-C), so the REPL and
    deploys aren't cut short by a reset."""
    mem32[_CTRL] = mem32[_CTRL] & ~_ENABLE
    mem32[_ARMED_REG] = 0
