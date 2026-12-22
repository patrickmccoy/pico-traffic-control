# devices.py — what the controller needs from the hardware, however it is wired.
#
# The controller only uses the three interfaces below. A driver (see drivers/)
# implements one of them for a particular kind of hardware, and hardware.py
# picks the drivers. To support new hardware, write a driver, add it to
# hardware.py, and add it to tests/test_driver_contract.py.
#
# Rules for every driver:
# - Any call may raise OSError if the device can't be reached. Don't hide it:
#   the controller turns it into a fault.
# - Return quickly. Calls run inside the controller's tick (50 ms), so never
#   wait for a device to come back.

# Aspects a signal head can show. OFF is dark. MIXED is only ever read back.
RED = "R"
YELLOW = "Y"
GREEN = "G"
OFF = "-"
MIXED = "?"

# States of a pedestrian signal.
DONT_WALK = "dont_walk"  # steady hand
WALK = "walk"  # steady walking person
PED_CLEAR = "ped_clear"  # flashing hand: finish crossing, don't start


class SignalHead:
    """A red/yellow/green traffic light."""

    def show(self, aspect):
        """Light RED, YELLOW or GREEN alone, or nothing for OFF. Raises
        ValueError for anything else.

        Turn lamps off before turning one on, and set all of them every time:
        the controller relies on this to correct a head that was out of reach.
        """
        raise NotImplementedError

    def aspect(self):
        """What the head is really showing: an aspect, OFF, or MIXED for any
        other combination of lamps. Read it back from the hardware rather than
        remember what was asked for, or the controller can't spot a failure."""
        raise NotImplementedError


class PedSignal:
    """A walk / don't walk signal, with an optional countdown."""

    state = None  # the state last shown, or None before the first show()
    count = None  # seconds on the countdown, or None when dark
    bench = False  # True if nothing is really displayed (bench testing only)

    def show(self, state, now=None, duration_ms=None):
        """Change state, at tick time now (default: the current time).
        duration_ms is how long the state will last, for the countdown."""
        raise NotImplementedError

    def tick(self, now):
        """Called every tick, to flash the hand and update the countdown."""
        raise NotImplementedError


class CallInput:
    """Something that asks for a phase, such as a walk button."""

    def take_request(self):
        """True if there was a new request since the last call. Called every
        tick. Count one press once, however long it is held."""
        raise NotImplementedError
