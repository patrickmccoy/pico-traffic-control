#!/usr/bin/env bash
# Download the MicroPython firmware for the Pico W and copy it to a board in
# BOOTSEL mode (hold BOOTSEL while plugging in USB; it mounts as RPI-RP2).
set -euo pipefail

MICROPYTHON_VERSION="${MICROPYTHON_VERSION:-v1.29.0}"
FIRMWARE_DATE="${FIRMWARE_DATE:-20260824}"
UF2="RPI_PICO_W-${FIRMWARE_DATE}-${MICROPYTHON_VERSION}.uf2"
URL="https://micropython.org/resources/firmware/${UF2}"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST_DIR="${ROOT}/firmware"
FILE="${DEST_DIR}/${UF2}"
MOUNT="${PICO_MOUNT:-/Volumes/RPI-RP2}"

mkdir -p "$DEST_DIR"
if [[ ! -f "$FILE" ]]; then
  echo "Downloading ${UF2}..."
  curl -fL --progress-bar -o "$FILE.part" "$URL"
  mv "$FILE.part" "$FILE"
fi

if [[ ! -d "$MOUNT" ]]; then
  echo "No board found at ${MOUNT}."
  echo "Hold BOOTSEL while plugging the Pico W in over USB, then re-run."
  exit 1
fi

echo "Copying firmware to ${MOUNT}..."
cp "$FILE" "$MOUNT/"
echo "Waiting for the board to reboot into MicroPython..."
# 2e8a:0005 is the USB ID MicroPython uses on the RP2040.
for _ in $(seq 1 30); do
  if uv run --project "$ROOT" mpremote connect list 2>/dev/null | grep -q "2e8a:0005"; then
    echo "Done. MicroPython is running; you can now run 'make deploy'."
    exit 0
  fi
  sleep 1
done
echo "Firmware copied, but no MicroPython serial port appeared within 30s."
echo "Unplug the board and plug it back in WITHOUT holding BOOTSEL, then run 'make deploy'."
exit 1
