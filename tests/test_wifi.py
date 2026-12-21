import asyncio

import network
import pytest

from wifi import ACCESS_POINT, CONNECTING, OFF, STATION, WifiManager


@pytest.fixture(autouse=True)
def fresh_network():
    network.reset()
    yield
    network.reset()


def manager(ssid="home", ap_password="cabinet-pass", log=None, power_save=True):
    return WifiManager(
        ssid, "pw", "traffic-cabinet", ap_password, hostname="traffic-cabinet",
        connect_timeout_ms=40, power_save=power_save, check_ms=5, poll_ms=10,
        retry_ms=30, log=log or (lambda m: None),
    )


async def run_briefly(m, seconds=0.1):
    task = asyncio.ensure_future(m.run())
    await asyncio.sleep(seconds)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


def test_joins_network():
    m = manager()
    asyncio.run(run_briefly(m))
    assert m.mode == STATION
    assert m.info() == {"mode": STATION, "ssid": "home", "ip": "10.0.0.42", "rssi": -60}
    assert network.hostname() == "traffic-cabinet"


def test_busy_marks_are_balanced():
    m = manager()
    marks = []
    m.busy = marks.append
    asyncio.run(run_briefly(m))
    assert marks and marks.count(True) == marks.count(False) and marks[-1] is False


def test_power_saving_left_alone_by_default():
    asyncio.run(run_briefly(manager()))
    assert "pm" not in network.WLAN(network.STA_IF).settings


def test_power_saving_turned_off_when_asked():
    asyncio.run(run_briefly(manager(power_save=False)))
    assert network.WLAN(network.STA_IF).settings["pm"] == network.WLAN.PM_NONE


def test_falls_back_to_access_point_when_join_fails():
    network.join_succeeds = False
    m = manager()
    asyncio.run(run_briefly(m))
    assert m.mode == ACCESS_POINT
    ap = network.WLAN(network.AP_IF)
    assert ap.is_active and ap.settings == {"ssid": "traffic-cabinet", "key": "cabinet-pass"}
    assert m.info()["ip"] == "192.168.4.1"
    assert not network.WLAN(network.STA_IF).is_active


def test_no_ssid_goes_straight_to_access_point():
    m = manager(ssid=None)
    asyncio.run(run_briefly(m))
    assert m.mode == ACCESS_POINT
    assert network.WLAN(network.STA_IF).connect_calls == 0


def test_lost_connection_rejoins():
    m = manager()

    async def scenario():
        task = asyncio.ensure_future(m.run())
        await asyncio.sleep(0.03)
        network.WLAN(network.STA_IF).connected = False  # drop it; rejoin succeeds
        await asyncio.sleep(0.05)
        task.cancel()

    asyncio.run(scenario())
    assert m.mode == STATION
    assert network.WLAN(network.STA_IF).connect_calls == 2


def test_lost_connection_that_cannot_rejoin_falls_back_to_access_point():
    m = manager()

    async def scenario():
        task = asyncio.ensure_future(m.run())
        await asyncio.sleep(0.03)
        network.join_succeeds = False
        network.WLAN(network.STA_IF).connected = False
        await asyncio.sleep(0.15)
        task.cancel()

    asyncio.run(scenario())
    assert m.mode == ACCESS_POINT


def test_short_access_point_password_never_starts_the_access_point():
    network.join_succeeds = False
    logs = []
    m = manager(ap_password="short", log=logs.append)
    asyncio.run(run_briefly(m))
    assert m.mode in (OFF, CONNECTING)  # between join attempts
    assert not network.WLAN(network.AP_IF).is_active
    assert any("AP_PASSWORD" in line for line in logs)


def test_without_an_access_point_it_keeps_trying_to_join():
    network.join_succeeds = False
    logs = []
    m = manager(ap_password="short", log=logs.append)

    async def scenario():
        task = asyncio.ensure_future(m.run())
        await asyncio.sleep(0.4)  # several 70 ms attempts, with room for a slow CI runner
        assert m.mode != STATION
        attempts = network.WLAN(network.STA_IF).connect_calls
        network.join_succeeds = True  # e.g. the router lets us back in
        await asyncio.sleep(0.4)
        task.cancel()
        return attempts

    attempts = asyncio.run(scenario())
    assert attempts >= 2
    assert m.mode == STATION
    assert any("trying again" in line for line in logs)
    assert not network.WLAN(network.AP_IF).is_active


def test_firmware_without_hostname_support_still_joins(monkeypatch):
    def unsupported(name=None):
        raise AttributeError("hostname")

    monkeypatch.setattr(network, "hostname", unsupported)
    m = manager()
    asyncio.run(run_briefly(m))
    assert m.mode == STATION


def test_power_saving_that_cannot_be_changed_is_logged_not_fatal():
    logs = []
    m = manager(power_save=False, log=logs.append)

    def refuse(**kwargs):
        raise ValueError("pm")

    network.WLAN(network.STA_IF).config = refuse
    asyncio.run(run_briefly(m))
    assert m.mode == STATION
    assert any("could not turn off power saving" in line for line in logs)


def test_info_survives_rssi_errors():
    m = manager()
    asyncio.run(run_briefly(m))

    def no_rssi(param=None):
        raise OSError("rssi")

    network.WLAN(network.STA_IF).status = no_rssi
    assert m.info() == {"mode": STATION, "ssid": "home", "ip": "10.0.0.42", "rssi": None}


def test_info_before_wifi_starts():
    assert manager().info() == {"mode": OFF, "ssid": "home", "ip": None, "rssi": None}


def test_access_point_mode_is_permanent_until_reset():
    network.join_succeeds = False
    m = manager()

    async def scenario():
        task = asyncio.ensure_future(m.run())
        await asyncio.sleep(0.1)
        attempts = network.WLAN(network.STA_IF).connect_calls
        network.join_succeeds = True
        await asyncio.sleep(0.2)
        task.cancel()
        return attempts

    attempts = asyncio.run(scenario())
    assert m.mode == ACCESS_POINT
    assert network.WLAN(network.STA_IF).connect_calls == attempts  # no more join attempts
