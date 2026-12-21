# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow", "pillow-heif"]
# ///
"""Screenshot the live status page for docs/images, with private details masked.

    uv run scripts/capture_status.py PICO_IP DEST [--when normal|walk|fault]

Waits until the board is in the requested state and takes one snapshot from
/api/status, with the Wi-Fi network name and the Pico's IP replaced everywhere
(event log included). A local server then serves src/www/index.html and that
frozen snapshot to headless Chrome, so the shot shows exactly the state waited
for. The empty background below the page is trimmed, and the image is saved
through prep_image (metadata stripped).

  normal  running normally, not in a walk
  walk    flashing-hand clearance with the countdown showing (press the button)
  fault   fault mode (cause a real fault, e.g. unplug the OLED's SDA wire)
"""

import argparse
import json
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image
from prep_image import prepare  # sibling script; its folder is on sys.path when run

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGE = ROOT / "src" / "www" / "index.html"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
MASKED_SSID = "home-network"
MASKED_IP = "192.168.1.50"
WIDTH = 1600  # wide enough for all five cards in one row
TALL = 3000  # screenshot this tall, then trim the empty background
SETTLE_MS = 2500  # let the page poll and render before the shot

READY = {
    "normal": lambda s: not s["fault"]["active"] and s["walk"]["state"] == "dont_walk",
    "walk": lambda s: s["walk"]["state"] == "ped_clear" and (s["walk"]["countdown"] or 0) >= 8,
    "fault": lambda s: s["fault"]["active"],
}
HINTS = {
    "normal": "waiting for normal operation",
    "walk": "press the walk button; waiting for the flashing-hand countdown",
    "fault": "cause a fault (e.g. unplug the OLED's SDA wire); waiting for fault mode",
}


def fetch_status(pico, query=""):
    # Through curl rather than urllib: macOS's Local Network privacy can block
    # Python from reaching LAN devices even when curl and the browser can.
    result = subprocess.run(
        ["curl", "--silent", "--fail", "--max-time", "3", f"http://{pico}/api/status{query}"],
        capture_output=True, check=False,
    )
    if result.returncode != 0:
        raise OSError(f"curl exit {result.returncode}")
    return result.stdout


def make_masker(wifi, pico):
    secrets = [(s, MASKED_SSID) for s in [wifi.get("ssid")] if s] + [(pico, MASKED_IP)]
    if wifi.get("ip") and wifi["ip"] != pico:
        secrets.append((wifi["ip"], MASKED_IP))

    def mask(text):
        for real, fake in secrets:
            text = text.replace(real, fake)
        return text

    return mask


def serve_snapshot(snapshot):
    """Serve the page, with snapshot as every /api/status answer. Later polls
    (?since=) get it with no new events and no phase table, as the Pico does."""
    full = json.dumps(snapshot).encode()
    update = json.dumps(snapshot | {"events": [], "phases": None}).encode()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path, _, query = self.path.partition("?")
            if path == "/api/status":
                body, ctype = (update if "since=" in query else full), "application/json"
            elif path in ("/", "/index.html"):
                body, ctype = PAGE.read_bytes(), "text/html; charset=utf-8"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def wait_for(pico, when, timeout_s):
    """Return the first full snapshot (as text) taken in the requested state."""
    print(HINTS[when], f"(up to {timeout_s} s)...")
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        try:
            text = fetch_status(pico).decode()
            if READY[when](json.loads(text)):
                return text
        except OSError:
            pass  # a dropped poll; try again
        time.sleep(0.3)
    sys.exit(f"gave up: the board never reached '{when}'")


def screenshot(url, raw):
    subprocess.run(
        [CHROME, "--headless", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
         f"--window-size={WIDTH},{TALL}", f"--virtual-time-budget={SETTLE_MS}", f"--screenshot={raw}", url],
        check=True, capture_output=True, timeout=60,
    )


def trim_bottom(path, margin=12):
    """Cut off the plain background below the page content."""
    with Image.open(path) as img:
        rgb = img.convert("RGB")
    bg = rgb.getpixel((0, rgb.height - 1))
    bottom = rgb.height
    while bottom > 1 and all(rgb.getpixel((x, bottom - 1)) == bg for x in range(0, rgb.width, 4)):
        bottom -= 1
    rgb.crop((0, 0, rgb.width, min(rgb.height, bottom + margin))).save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pico", help="the Pico's IP address or hostname")
    parser.add_argument("dest", type=pathlib.Path, help="output .png, e.g. docs/images/status-overview.png")
    parser.add_argument("--when", choices=READY, default="normal")
    parser.add_argument("--timeout", type=int, default=180, help="seconds to wait for the state")
    args = parser.parse_args()

    text = wait_for(args.pico, args.when, args.timeout)
    mask = make_masker(json.loads(text)["system"]["wifi"], args.pico)
    server = serve_snapshot(json.loads(mask(text)))
    with tempfile.TemporaryDirectory() as tmp:
        raw = pathlib.Path(tmp) / "raw.png"
        screenshot(f"http://127.0.0.1:{server.server_address[1]}/", raw)
        trim_bottom(raw)
        width, height = prepare(raw, args.dest, max_px=10_000)  # keep screenshots at 1:1
    server.shutdown()
    print(f"{args.dest}: {width}x{height}, {args.dest.stat().st_size / 1024:.0f} KB (Wi-Fi name and IP masked)")


if __name__ == "__main__":
    main()
