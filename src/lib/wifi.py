"""Wi-Fi for the Pico W: join a network, or fall back to running our own access point.

WifiManager.run() is an asyncio task, so connecting never holds up the
traffic controller.
"""

import asyncio

import network

OFF = "off"
CONNECTING = "connecting"
STATION = "station"
ACCESS_POINT = "access point"


class WifiManager:
    def __init__(
        self,
        ssid,
        password,
        ap_ssid,
        ap_password,
        hostname=None,
        connect_timeout_ms=15000,
        power_save=True,
        check_ms=5000,
        poll_ms=250,
        retry_ms=60000,
        log=print,
    ):
        self._ssid = ssid
        self._password = password
        self._ap_ssid = ap_ssid
        self._ap_password = ap_password
        self._hostname = hostname
        self._connect_timeout_ms = connect_timeout_ms
        self._power_save = power_save
        self._check_ms = check_ms
        self._poll_ms = poll_ms
        self._retry_ms = retry_ms
        self._log = log
        self._sta = network.WLAN(network.STA_IF)
        self._ap = None
        self.mode = OFF
        # Called with True before and False after blocking driver calls, so a
        # watchdog can record that the board hung in the Wi-Fi driver.
        self.busy = lambda flag: None

    async def run(self):
        """Join the configured network. If that fails, or the connection is
        lost and can't be re-joined, run an access point until reset. With no
        usable access point either, keep trying to join every retry_ms."""
        if self._hostname:
            try:
                network.hostname(self._hostname)
            except (AttributeError, ValueError, OSError):
                pass
        if not self._ssid:
            self._log("wifi: no WIFI_SSID in secrets.py")
        while True:
            if self._ssid and await self._join():
                await self._stay_connected()
            if self._start_access_point() or not self._ssid:
                return
            self._log(f"wifi: trying again in {self._retry_ms // 1000} s")
            await asyncio.sleep(self._retry_ms / 1000)

    async def _stay_connected(self):
        """Return once the connection is lost and can't be re-joined."""
        while True:
            await asyncio.sleep(self._check_ms / 1000)
            self.busy(True)
            connected = self._sta.isconnected()
            self.busy(False)
            if not connected:
                self._log("wifi: connection lost, reconnecting")
                if not await self._join():
                    return

    async def _join(self):
        self.mode = CONNECTING
        sta = self._sta
        self.busy(True)
        sta.active(True)
        if not self._power_save:
            # Must follow active(True); the setting doesn't survive a reset.
            try:
                sta.config(pm=network.WLAN.PM_NONE)
            except (AttributeError, ValueError, OSError) as e:
                self._log(f"wifi: could not turn off power saving: {e}")
        sta.connect(self._ssid, self._password)
        self.busy(False)
        for _ in range(self._connect_timeout_ms // self._poll_ms):
            self.busy(True)
            connected = sta.isconnected()
            self.busy(False)
            if connected:
                self.mode = STATION
                self._log(f"wifi: joined {self._ssid}, ip {sta.ifconfig()[0]}")
                return True
            await asyncio.sleep(self._poll_ms / 1000)
        self.busy(True)
        self._log(f"wifi: could not join {self._ssid} (status {sta.status()})")
        sta.disconnect()
        sta.active(False)
        self.busy(False)
        self.mode = OFF
        return False

    def _start_access_point(self):
        """Returns True if the access point is up."""
        if not self._ap_password or len(self._ap_password) < 8:
            self._log("wifi: no AP_PASSWORD (8+ characters) in secrets.py; access point not started")
            self.mode = OFF
            return False
        self.busy(True)
        ap = network.WLAN(network.AP_IF)
        ap.config(ssid=self._ap_ssid, key=self._ap_password)
        ap.active(True)
        self.busy(False)
        self._ap = ap
        self.mode = ACCESS_POINT
        self._log(f"wifi: access point {self._ap_ssid} up, ip {ap.ifconfig()[0]} (until reset)")
        return True

    def info(self):
        """Wi-Fi state as plain data, for the status page."""
        if self.mode == STATION:
            try:
                rssi = self._sta.status("rssi")
            except (ValueError, OSError):
                rssi = None
            return {"mode": self.mode, "ssid": self._ssid, "ip": self._sta.ifconfig()[0], "rssi": rssi}
        if self.mode == ACCESS_POINT:
            return {"mode": self.mode, "ssid": self._ap_ssid, "ip": self._ap.ifconfig()[0], "rssi": None}
        return {"mode": self.mode, "ssid": self._ssid, "ip": None, "rssi": None}
