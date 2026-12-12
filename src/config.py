# Non-secret configuration shared across modules.

# Onboard LED on the Pico W is wired to the CYW43 wireless chip and is
# addressed by the name "LED" rather than a GPIO number.
STATUS_LED = "LED"

RED_LED = 6
YELLOW_LED = 7
GREEN_LED = 8

# Set to False to skip connecting to Wi-Fi at startup.
WIFI_ENABLED = True
WIFI_TIMEOUT_S = 15
