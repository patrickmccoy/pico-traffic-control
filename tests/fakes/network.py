"""Stand-in for MicroPython's network module, for testing WifiManager."""

STA_IF = 0
AP_IF = 1

# Test knobs.
join_succeeds = True
_interfaces = {}
_hostname = None


class _Iface:
    def __init__(self, kind):
        self.kind = kind
        self.is_active = False
        self.connected = False
        self.settings = {}
        self.connect_calls = 0

    def active(self, on=None):
        if on is None:
            return self.is_active
        self.is_active = bool(on)
        return None

    def connect(self, ssid, password):
        self.connect_calls += 1
        self.connected = join_succeeds

    def disconnect(self):
        self.connected = False

    def isconnected(self):
        return self.connected

    def status(self, param=None):
        return -60 if param == "rssi" else (3 if self.connected else -2)

    def config(self, **kwargs):
        self.settings.update(kwargs)

    def ifconfig(self):
        return ("192.168.4.1" if self.kind == AP_IF else "10.0.0.42", "255.255.255.0", "", "")


def WLAN(kind):
    return _interfaces.setdefault(kind, _Iface(kind))


# Power management modes, as constants on the WLAN class in MicroPython.
WLAN.PM_NONE = 0x10
WLAN.PM_PERFORMANCE = 0xA11142
WLAN.PM_POWERSAVE = 0x111022


def hostname(name=None):
    global _hostname
    if name is not None:
        _hostname = name
    return _hostname


def reset():
    global join_succeeds
    join_succeeds = True
    _interfaces.clear()
