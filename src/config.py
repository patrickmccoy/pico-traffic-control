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

WALK_BUTTON = 15

# Signal timing, in milliseconds.
PRIMARY_GREEN_MS = 8000
SECONDARY_GREEN_MS = 5000
YELLOW_MS = 2000
MIN_YELLOW_MS = 2000  # safety floor: the controller refuses shorter yellows
ALL_RED_MS = 1000

# How often the controller loop runs.
TICK_MS = 50

# Set to False to skip connecting to Wi-Fi at startup.
WIFI_ENABLED = False
WIFI_TIMEOUT_S = 15
