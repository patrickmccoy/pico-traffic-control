import main
from traffic_control import standard_cycle

PHASES = standard_cycle(8000, 5000, 2000, 1000, 7000, 10000)


def test_fault_is_recorded_and_read_back_once(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main.take_recorded_fault() is None
    main.record_fault("walk signal display error", 12000)
    assert main.take_recorded_fault() == {"reason": "walk signal display error", "at_ms": 12000}
    assert main.take_recorded_fault() is None


def test_corrupt_fault_record_is_ignored(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / main.FAULT_FILE).write_text("{not json")
    assert main.take_recorded_fault() is None


def test_describe_watchdog_reset():
    reset = {"cause": "watchdog", "uptime_ms": 3 * 3600_000 + 12 * 60_000 + 44_000,
             "phase_index": 6, "doing": "Wi-Fi driver"}
    line = main.describe_reset(reset, PHASES)
    assert line == ("last reset: WATCHDOG, controller hung at T+03:12:44 "
                    "in secondary green, during Wi-Fi driver")
    assert reset["phase"] == "secondary green"


def test_describe_other_resets():
    assert main.describe_reset({"cause": "power on"}, PHASES) == "last reset: power on"
    reset = {"cause": "watchdog", "uptime_ms": 1000, "phase_index": None, "doing": "controller tick"}
    assert "in startup flash" in main.describe_reset(reset, PHASES)
