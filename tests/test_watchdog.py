import machine
import pytest

import watchdog

CTRL, REASON = 0x40058000, 0x40058008
ENABLE = 1 << 30


@pytest.fixture(autouse=True)
def fresh_registers():
    machine.mem32.regs.clear()
    yield
    machine.mem32.regs.clear()


def hang(reason=1):
    """Simulate the board resetting: registers other than scratch are reset."""
    machine.mem32[CTRL] = 0
    machine.mem32[REASON] = reason


def test_power_on():
    assert watchdog.last_reset() == {"cause": "power on"}


def test_deliberate_reset():
    hang(reason=2)
    assert watchdog.last_reset() == {"cause": "reset"}


def test_hang_is_reported_with_where_and_what():
    dog = watchdog.Watchdog(3000)
    assert machine.mem32[CTRL] & ENABLE
    dog.feed(uptime_ms=12_345_678, phase_index=6)
    watchdog.crumb(watchdog.WIFI)
    hang()
    assert watchdog.last_reset() == {
        "cause": "watchdog",
        "uptime_ms": 12_345_000,
        "phase_index": 6,
        "doing": "Wi-Fi driver",
    }


def test_hang_during_startup_flash_has_no_phase():
    watchdog.Watchdog(3000).feed(1000, None)
    hang()
    assert watchdog.last_reset()["phase_index"] is None


def test_disarm_stops_it_and_forgets_it_was_armed():
    watchdog.Watchdog(3000)
    watchdog.disarm()
    assert not machine.mem32[CTRL] & ENABLE
    hang()
    assert watchdog.last_reset() == {"cause": "watchdog (not armed by this app)"}


def test_timeout_is_capped_at_the_rp2040_limit():
    assert watchdog.Watchdog(20_000)._wdt.timeout == 8388


def test_feeds_reach_the_hardware():
    dog = watchdog.Watchdog(3000)
    for _ in range(3):
        dog.feed(0, 0)
    assert dog._wdt.feeds == 3
