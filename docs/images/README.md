# Images

Photos of the build and screenshots of the status page, used by the docs.

## Adding an image

Run every image through the prep script before committing it:

```
uv run scripts/prep_image.py ~/Downloads/IMG_1234.HEIC docs/images/setup-overview.jpg
```

The script:
- turns the image upright;
- shrinks it to at most 1600 px on the long side;
- strips all metadata;
- saves it as an optimized JPEG or PNG (chosen by the extension you give).

Metadata matters: phone photos carry GPS coordinates in their EXIF data, which would publish where the photo was taken. Size matters too: git keeps every version of every image forever, so keep images under about 300 KB. Use `.jpg` for photos and `.png` for screenshots.

Status page screenshots come from the capture script, which masks your Wi-Fi name and IP and waits for the state you ask for:

```
uv run scripts/capture_status.py <pico-ip> docs/images/status-overview.png --when normal   # or walk, fault
```

Before committing, check each picture for anything personal: your Wi-Fi network name, IP addresses, or anything in the background of a photo.

## Planned images

✓ marks the ones already added.

| File                         | Shows                                          | Used in          |
|------------------------------|------------------------------------------------|------------------|
| `setup-overview.jpg` ✓       | The whole bench setup                          | README, hardware |
| `pico-wiring.jpg` ✓          | Close-up of the Pico W wiring                  | hardware         |
| `wiring-overview.jpg` ✓      | Top-down view of the wiring to the breadboard  | hardware         |
| `oled-walk.jpg` ✓            | OLED showing the walking person                | hardware         |
| `oled-countdown.jpg` ✓       | OLED showing the flashing hand and countdown   | hardware         |
| `oled-dont-walk.jpg` ✓       | OLED showing the steady hand                   | hardware         |
| `status-overview.png` ✓      | The status page in normal operation            | status-page      |
| `status-walk-countdown.png` ✓ | The status page during a walk                 | status-page      |
| `status-fault.png` ✓         | The status page in fault mode                  | status-page      |

To add one, replace its `<!-- ... -->` placeholder in the page with `![Description](images/name.jpg)`.
