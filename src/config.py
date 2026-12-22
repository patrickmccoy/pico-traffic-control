# Non-secret configuration shared across modules.

# Onboard LED on the Pico W is wired to the CYW43 wireless chip and is
# addressed by the name "LED" rather than a GPIO number.
STATUS_LED = "LED"

RED_LED = 6
YELLOW_LED = 7
GREEN_LED = 8

RED2_LED = 10
YELLOW2_LED = 11
GREEN2_LED = 12

WALK_BUTTON = 9

# True puts the two signal heads on MCP23017 expanders on the module bus
# instead of the six pins above. See docs/design/prototype.md for the wiring.
MCP23017_ENABLED = False
MCP23017_PRIMARY = 0x20
MCP23017_SECONDARY = 0x21
# Wired to every chip's RESET, with a 10k pull-down at each one, so the lamps
# go dark whenever the Pico resets.
MCP23017_RESET_PIN = 18

# The module bus (I2C0), separate from the walk OLED's: 3.3 V, 2.2k pull-ups.
MODULE_I2C_ID = 0
MODULE_I2C_SDA = 16
MODULE_I2C_SCL = 17
MODULE_I2C_FREQ = 100000
# Give up on a stuck bus after 5 ms; the default 50 ms is a whole tick.
MODULE_I2C_TIMEOUT_US = 5000

# Walk signal: SparkFun Micro OLED (64x48, SSD1306) on I2C1. 3.3 V only.
# The board has no pull-ups of its own: add 4.7k from SDA and SCL to 3.3 V.
# Don't use GP4 on this Pico: its output can't drive low after being driven high.
I2C_ID = 1
I2C_SDA = 2
I2C_SCL = 3
I2C_FREQ = 400000
OLED_WIDTH = 64
OLED_HEIGHT = 48
OLED_ADDRESS = 0x3D  # SparkFun default; 0x3C if the address jumper is changed
OLED_RESET_PIN = 14  # wired to the OLED's RST; it must be pulsed low at startup or the OLED won't answer
OLED_FLIP_180 = True  # turn the picture upside down to suit how the OLED is mounted

# BENCH TESTING ONLY. False runs without the walk display: walk signal changes
# are printed to the console instead of shown. Keep True on the real setup.
WALK_SIGNAL_ENABLED = True

# Signal timing, in milliseconds.
PRIMARY_GREEN_MS = 8000
SECONDARY_GREEN_MS = 5000
YELLOW_MS = 2000
ALL_RED_MS = 1000
WALK_MS = 7000  # steady walking person
PED_CLEAR_MS = 10000  # flashing hand
PED_FLASH_MS = 500

# Safety floors, in milliseconds. If a timing above is shorter than its floor,
# the controller flashes red and reports it instead of running the cycle.
MIN_GREEN_MS = 2000
MIN_YELLOW_MS = 2000
MIN_ALL_RED_MS = 1000
MIN_WALK_MS = 4000
MIN_PED_CLEAR_MS = 3000

# Count down the flashing-hand clearance in seconds, beside a half-size icon
# on the walk OLED. False shows the full-size icon only.
PED_COUNTDOWN_ENABLED = True

# Onboard LED blinks rapidly for this long to acknowledge a walk request.
ACK_BLINK_MS = 1000
ACK_TOGGLE_MS = 100

# How often the controller loop runs.
TICK_MS = 50
# Flash red for this long after every power-up or reset before the cycle starts.
STARTUP_FLASH_MS = 5000

# Wi-Fi and the read-only status page. Joins WIFI_SSID from secrets.py; if
# that fails, runs its own access point (AP_SSID, password AP_PASSWORD from
# secrets.py) at http://192.168.4.1 until reset.
WIFI_ENABLED = True
WIFI_CONNECT_TIMEOUT_MS = 15000
# The radio's default power saving sleeps between beacons, adding up to ~200 ms
# to every packet (and worse under load). Off costs a little current, which is
# fine on wall power, and keeps the status page responsive.
WIFI_POWER_SAVE = False
AP_SSID = "traffic-cabinet"
HOSTNAME = "traffic-cabinet"
WEB_PORT = 80

# Hardware watchdog: resets the board if the controller stops ticking for this
# long (RP2040 maximum 8388 ms). After the reset, the board runs the startup
# flash and the status page reports where it hung. Ctrl-C (and so mpremote)
# turns it off until the next reset.
WATCHDOG_ENABLED = True
WATCHDOG_TIMEOUT_MS = 3000
