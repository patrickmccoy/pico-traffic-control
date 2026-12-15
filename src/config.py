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

# Walk signal: Adafruit 8x8 bi-color matrix (HT16K33) on I2C0.
# Power the backpack from 3V3(OUT), not 5 V: the Pico's pins aren't 5 V tolerant.
I2C_ID = 0
I2C_SDA = 4
I2C_SCL = 5
I2C_FREQ = 400000
MATRIX_ADDRESS = 0x70
MATRIX_BRIGHTNESS = 15  # 0..15

# BENCH TESTING ONLY. False runs without the matrix: walk signal changes are
# printed to the console instead of shown. Set back to True once the matrix works.
WALK_SIGNAL_ENABLED = True

# Signal timing, in milliseconds.
PRIMARY_GREEN_MS = 8000
SECONDARY_GREEN_MS = 5000
YELLOW_MS = 2000
MIN_YELLOW_MS = 2000  # safety floor: the controller refuses shorter yellows
ALL_RED_MS = 1000
WALK_MS = 7000  # steady walking person
PED_CLEAR_MS = 10000  # flashing hand
PED_FLASH_MS = 500

# Onboard LED blinks rapidly for this long to acknowledge a walk request.
ACK_BLINK_MS = 1000
ACK_TOGGLE_MS = 100

# How often the controller loop runs.
TICK_MS = 50

# Set to False to skip connecting to Wi-Fi at startup.
WIFI_ENABLED = False
WIFI_TIMEOUT_S = 15
