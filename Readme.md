# MAX7219 LED Matrix MQTT Display

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![ledfx: LGPL v2.1+](https://img.shields.io/badge/ledfx-LGPL%20v2.1%2B-blue.svg)](licenses/lgpl-2.1.txt)
[![Python 3.13](https://img.shields.io/badge/python-3.13-blue.svg)](https://www.python.org/downloads/)
[![MQTT](https://img.shields.io/badge/MQTT-enabled-brightgreen.svg)](https://mqtt.org/)

A Raspberry Pi project that shows the current time and visualizes MQTT events on an 8x MAX7219 LED matrix display. 

## 📺 Demo

Click on the image below to watch a demo video:

[![Demo](https://github.com/aschuma/max7219-led-matrix-clock-mqtt-display/blob/main/img/max-display.jpg)](https://youtu.be/OGFmESPtSfg)

## ✨ Features

- Clock with a blinking colon; on a new minute a wipe redraws only the changed digits
- Weekday or date beside the clock
- Shows the cached MQTT readings twice per minute: short ones behind a cursor, over-wide ones scrolling
- Automatic event processing with standardized message structure

## 🔧 Hardware Requirements

- Raspberry Pi (any model with GPIO pins)
- MAX7219 8x8 LED Matrix (x8 chained modules)
- Logic level converter (3.3V to 5V)
- Power supply
- Jumper wires

## 📋 Software Setup

1. Clone the repository:
   ```bash
   git clone https://github.com/aschuma/max7219-led-matrix-clock-mqtt-display.git
   cd max7219-led-matrix-clock-mqtt-display
   ```

2. Create and activate a Python virtual environment (the project runs on Python 3.13, and the versions pinned in `requirements.txt` are chosen for it):

   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

3. Install dependencies:

   On Raspberry Pi OS / Debian, first install the OpenJPEG system library. Pillow needs it at runtime; without it, importing Pillow fails because its C extension (`_imaging`) cannot load `libopenjp2.so.7`:

   ```bash
   sudo apt install -y libopenjp2-7
   ```

   Then install the Python packages:

   ```bash
   pip install -r requirements.txt
   ```

4. Configure your settings:
   ```bash
   cp config.py.template config.py
   # Edit config.py with your preferred settings
   ```

5. Run the application:
   ```bash
   python __init__.py
   ```

## 🔌 Hardware Setup

This project uses the [luma.led_matrix](https://github.com/rm-hull/luma.led_matrix) driver by Richard Hull. For detailed wiring instructions, please refer to the [official documentation](https://luma-led-matrix.readthedocs.io/en/latest/install.html#pre-requisites), particularly the section on GPIO pin-outs for MAX7219 Devices (SPI).

### 💡 Important Note

As mentioned in the [luma.led_matrix documentation](https://luma-led-matrix.readthedocs.io/en/latest/notes.html), it's recommended to use a logic level converter to bridge the 3.3V (Raspberry Pi) and 5V (MAX7219) gap. I recommend using a bidirectional logic level converter such as [this one](https://www.amazon.com/Level-Conversion-Module-Sensor-Raspberry/dp/B07QC929R4/).

## 📡 MQTT Integration

Submit MQTT events using `display/` as the base path. The payload should be formatted as JSON:

```json
{
  "name": "Temperature",
  "description": "Living room temperature sensor",
  "weight": 1,
  "value": "22.5",
  "unit": "°C",
  "timestamp": "2023-05-03T14:30:00Z"
}
```

### Payload Fields

| Field | Description |
|-------|-------------|
| `name` | Label for the displayed value |
| `description` | Description of the value (currently unused) |
| `weight` | Integer used for sorting multiple values |
| `value` | The value to display |
| `unit` | Unit of the displayed value |
| `timestamp` | ISO timestamp (for debugging purposes) |

### What the display shows

```bash
python __init__.py                   # on the display
python __init__.py --gif clock.gif   # without hardware or MQTT, with sample readings
```

- **Clock** (left five modules): luma's CP437 font with every digit in a cell of the same width, a thin colon that is shown and dark for a second each, a leading zero stays dark but keeps its place. On a new minute a `wipe` from left to right redraws only the digits that changed.
- **Right three modules**: the weekday (`MO` … `SO`, inverted on Saturday and Sunday) or the date (`31 DEZ`) in the tiny font. They change places only while readings cover the display, so the change itself is never seen; without readings the weekday stays.
- **Second 10**: the short readings (those that fit the 64 px display in sysfont) are shown on the whole display for 1.5 s each. A cursor wipes from top to bottom (`wipe_cursor_down`) from the clock to the first reading, from each reading to the next and from the last one back to the clock.
- **Second 40**: the long readings (those wider than the display). A cursor wipes the display empty, each reading scrolls through completely from right to left, and a cursor brings the clock back. Without long readings the short ones are shown instead, as at second 10.

Readings are only shown in these replays, not when they arrive. They are sorted by `weight` and expire after three minutes.

All these cursor wipes are one effect, `CURSOR` in `__init__.py`; set it to another [effect name](#-text-effects-ledfx), e.g. `wipe_cursor_up`, to change them all.

### Earlier display: `clock_display.py`

`python clock_display.py` starts the earlier program (`display_runtime.py`) instead. It keeps the clock visible on the left five modules and queues MQTT readings on the right three. New readings play after the current message and before the next item in the periodic date and sensor recap. The recap sorts cached readings by `weight` and expires them after three minutes; a recap that is still playing is finished before the next one starts.

Only this program reads two more payload fields: `effect_in` and `effect_out`, optional [effect names](#-text-effects-ledfx) that default to `scroll_left`. Over-wide text scrolls in regardless of `effect_in`.

## ✨ Text Effects (`ledfx`)

The `ledfx` package ports text effects from the Arduino library [MD_Parola](https://github.com/MajicDesigns/MD_Parola) to luma (wipe, scroll, diagonal scroll, opening/closing with cursor, grow, slice, mesh, blinds, dissolve, fade, …).

Run the demo on the display:

```bash
python -m ledfx.demo --effects wipe dissolve slice
```

`ledfx/examples/` has one small, commented example per feature: `hello`, `effects`, `cursors`, `open_close`, `alignment`, `scrolling`, `zones`, `clock`, `playlist`, `fonts`, `custom_chars`, `sprites`, `zone_effects`, `speed` and `brightness`. Each runs on the display, or without hardware with `--gif PATH`, which writes an animated GIF. Their shared 64×8 setup (`open_display()` in `ledfx/examples/common.py`) can be reused in your own scripts:

```bash
python -m ledfx.examples.fonts                  # on the display
python -m ledfx.examples.fonts --gif fonts.gif  # without hardware
```

Effects: `print`, `wipe`, `wipe_rl`, `wipe_up`, `wipe_down`, `wipe_cursor`, `wipe_cursor_down`, `wipe_cursor_up`, `opening`, `closing`, `opening_cursor`, `closing_cursor`, `scroll_left`, `scroll_right`, `scroll_up`, `scroll_down`, `scroll_up_left`, `scroll_up_right`, `scroll_down_left`, `scroll_down_right`, `grow_up`, `grow_down`, `slice`, `mesh`, `blinds`, `dissolve`, `random_dots`, `fade`, `checker`, `interlace`, `sprite`, `no_effect` and `random`. Like in Parola, the grow, diagonal, cursor and slice effects leave differently from how they enter (`ledfx.EFFECT_INFO` describes each effect); when one text replaces another, the old text leaves first and then the new one enters. `set_effect_speed("slice", 2.0)` makes one effect faster or slower everywhere.

Use it without blocking, for example next to the clock or from an MQTT callback. Messages wait in a queue and never interrupt each other:

```python
from ledfx import Animator, Message

anim = Animator(device)                      # a luma max7219 device
anim.post(Message("Hello", effect_in="wipe", effect_out="scroll_up"))

while True:
    anim.tick()              # returns at once; advances due animations
    # ... other work, e.g. update the clock ...
    anim.wait_for_work(0.05) # sleeps until the next frame is due
```

`post()` is safe to call from other threads (e.g. paho-mqtt callbacks); call `tick()` from one thread only.

Split the display into zones of whole modules, each with its own queue, font and speed. For example a clock on modules 0–4 and messages on modules 5–7:

```python
anim = Animator(device, zones=[(0, 4), (5, 7)])
anim.post(Message("12:34"), zone=0)
anim.post(Message("21°C", effect_in="blinds", effect_out="fade"), zone=1)
```

Text is centered by default; use `align="left"` or `"right"` per message, or `anim.set_alignment(zone, "left")`. Text wider than its zone is cut off, or scrolls through with `overflow="scroll"`:

```python
anim.post(Message("Living room 21.5°C, humidity 45%", overflow="scroll",
                  effect_out="scroll_left"), zone=1)
```

A zone can show the time by itself and loop a playlist; MQTT messages posted in between come next, without interrupting:

```python
from ledfx import ClockSource, Playlist

anim.set_source(0, ClockSource("%H:%M", effect="scroll_up", blink=":"))  # effect on a new minute, blinking colon
anim.set_playlist(1, Playlist([Message("Weather", "wipe", "wipe"),
                               Message("21°C", "blinds", "fade")]))
anim.post(Message("Door open!"), zone=1, priority=True)       # next, before the playlist
```

Priority messages go before the other waiting messages, in the order they were posted, and are never dropped when the queue is full. When the zone has shown something else (a posted message, `clear()`), the clock comes back as soon as the zone is idle. A looping playlist is never done, so `tick()` keeps returning `False` and `run_until_done()` does not return; use `Playlist(..., loop=False)` for one pass.

`ClockSource(blink=":")` uses `ledfx.render.hidden(text, chars)`, which you can use in your own messages too: the characters are drawn dark but keep their width, so the rest of the text does not move. Blank columns at the start and the end of a text are cut off, so leading and trailing spaces do not shift it.

An overlay is drawn over a zone on its own schedule, whatever the zone shows or animates below it. `Blink` blanks rectangles of the zone in the second half of every second (or, with `interval=1`, in every odd second), so a colon can blink while the text only changes once a minute:

```python
from ledfx import Blink
anim.set_overlay(0, Blink([(17, 0, 18, 8)]))   # (left, top, right, bottom) in the zone
```

Your own overlay needs `advance()` (look at the time, return the seconds until its picture changes) and `__call__(image)` (return the zone's image with the overlay drawn in).

Separate speeds for entry and exit: `anim.set_speed_in_out(zone, 1.0, 2.0)` or `Message(..., delay_in=0.02, delay_out=0.05)`. Also: `on_done` callbacks on messages and playlists, `shutdown(True/False)`, `set_intensity(level)`, `is_animation_advanced()`. `fade` takes 16 brightness steps each way at every intensity.

Control per zone (or for all zones without `z`):

| Call | What it does |
|---|---|
| `anim.clear(z)` | Blanks the zone at the next tick |
| `anim.reset(z)` | Restarts the current message from a blank zone |
| `anim.suspend(True, z)` / `anim.suspend(False, z)` | Freezes the zone and continues it; frozen time does not count towards a pause |
| `anim.synch_zone_start()` | All zones take their next step on the same tick |
| `anim.zone_done(z)`, `anim.done` | Nothing running and nothing waiting |
| `anim.get_text_extent(z)` | First and last display column of the zone's text, or `None` |
| `anim.begin(n)`, `anim.set_zone(z, first, last)` | Parola-style zone setup instead of `zones=[...]`; only while the zones are done |
| `anim.display_zone_text(z, text, align, delay, pause, effect_in, effect_out)` | Parola's argument order; queues the text like `post()` |

#### Fonts

Each zone has its own font, set with `anim.set_font(zone, ...)` (or `Display(..., font_name=...)`). The new font applies from the next message on. All fonts are 8 px high or less.

| Font | How to use it |
|---|---|
| luma's bitmap fonts: `cp437` (default), `lcd`, `sinclair`, `speccy`, `tiny` | `anim.set_font(1, "lcd")`. Only `cp437` has umlauts; the others show `ä` as `ae`. |
| Bundled Parola fonts: `sysfont`, `extascii`, `numeric7seg` (see below) | `anim.set_font(1, "sysfont")` |
| Your own Parola / MD_MAX72XX font table, e.g. made with the [Font Builder](https://github.com/MajicDesigns/MD_MAX72XX/tree/main/Font%20Builder) | `fonts = load_parola_fonts("Font_Data.h")`, then `anim.set_font(1, parola_font=fonts["myFont"])` |
| A BDF/PCF or TTF file (a pixel font) | `anim.set_font(1, bdf_path="5x8.pcf.gz")` or `anim.set_font(1, ttf_path="font.ttf", ttf_size=8)` |

The bundled Parola fonts are in `ledfx/parola_fonts.py`, converted from MD_MAX72XX and MD_Parola; no copy of the Parola sources is needed. They are proportional, so more text fits than with `cp437`, and their glyphs are stored under Unicode characters, so plain Python strings such as `"Grüße 21°C"` or `"5 €"` work as they are:

| Name | Object | Contents |
|---|---|---|
| `sysfont` | `SYSFONT` | Parola's standard font: ASCII, Latin-1 (umlauts, `ß`, `°`) and symbols (`€ ♥ ↑ ↓ ← → α β π ≤ ≥ √ ™`, ...) |
| `extascii` | `EXT_ASCII` | The full Windows-1252 set: Latin-1 plus `€ „ “ ” – — … • ‰ ™ Š š Ž ž Œ œ Ÿ` |
| `numeric7seg` | `NUMERIC_7SEG` | Digits in 7-segment style, `:` `.` `\|`, and `A`–`F` / `a`–`f`; no other letters (for a clock) |

```python
anim.set_font(0, "numeric7seg")          # clock zone
anim.set_font(1, "sysfont")              # message zone
```

A Parola font shows a character it does not have as `?`, or leaves it out if the font has no `?` either (like `numeric7seg`).

Demo: `python -m ledfx.demo --font sysfont --text "Grüße 21°C"`, or with your own font table `--parola-font FILE[:NAME]`.

#### Custom characters and spacing

Custom characters and icons work with every font. A key is a single character or a token, and glyphs use Parola's format (width, then one byte per column, bit 0 = top row). A starter set of icons is included:

```python
from ledfx import ICONS, from_art

anim.add_chars(ICONS)                    # {sun} {cloud} {rain} {snow} {up} {down} {left} {right} {wifi} {bell} {heart} {mqtt} °
anim.add_char("{box}", from_art("###", "#.#", "###"))
anim.post(Message("{sun} 21°"), zone=1)
anim.post(Message("\\{sun}"), zone=1)    # a backslash shows the token itself

anim.set_char_spacing(1, 2)              # blank columns between characters
anim.set_scroll_spacing(1, 8)            # long texts (overflow="scroll") follow each other 8 columns apart
```

Demo: `python -m ledfx.demo --icons --text "{sun} 21°" --char-spacing 2`

#### Sprites and zone effects

The `sprite` effect runs an animated sprite through the zone; on entry it reveals the text, on exit it wipes it out. The effect needs a sprite, set per zone (or per message); without one, the text simply appears or disappears. Three sprites are built in (`arrow`, `chevrons`, `walker`), and you can draw your own:

```python
from ledfx import SPRITES, Sprite

anim.set_sprite_data(1, SPRITES["walker"])                 # built-in sprite
anim.post(Message("Hi", "sprite", "sprite"), zone=1)

ball = Sprite.from_art((".##.", "####", "####", ".##."))   # your own sprite (one frame)
anim.post(Message("Hi", "sprite", "sprite", sprite_in=ball), zone=1)
```

Optionally, `load_sprites()` reads the sprites of Parola's example sketches (pacman, ghost, rocket, ...) from a copy of `Parola_Sprites_Library.ino` from [MD_Parola's examples](https://github.com/MajicDesigns/MD_Parola/tree/main/examples). These are not bundled, so only this needs the file:

```python
from ledfx import load_sprites

pac = load_sprites("Parola_Sprites_Library.ino")["pacman1"]
anim.post(Message("Hi", "sprite", "sprite", sprite_in=pac), zone=1)
```

Demo: `python -m ledfx.demo --effects sprite --sprite walker` (or `--sprite FILE.ino:NAME`)

Per zone, the frame can be inverted, turned upside down or mirrored; this works with every effect:

```python
anim.set_invert(1, True)
anim.set_zone_effect(1, True, "flip_ud")   # or "flip_lr"
```

Try it: `python -m ledfx.demo --mode zones` (or add `--record out/` for a GIF).

Without hardware, write one animated GIF per effect (runs instantly, frame timings match the hardware):

```bash
python -m ledfx.demo --record out/
```

#### Blocking playback and recording

`Display` plays effects and returns when they are done, for scripts that have nothing else to do meanwhile:

```python
from ledfx import Display, display_sequence, display_text, run_effect, scroll_text

d = Display(device, font_name="sysfont")
display_text(d, "Hello", enter="wipe", leave="scroll_up", pause=1.0)
display_sequence(d, ["One", "Two"], enter="opening")       # blank -> One -> Two -> blank
run_effect(d, "mesh", d.render("Old"), d.render("New"))    # one transition between two images
scroll_text(d, "A classic marquee, all the way through")
```

`ledfx.recording` replaces the hardware in tests and scripts. With `FakeClock` everything runs instantly, and the recorded frames keep the timing of real hardware:

```python
from ledfx import Animator, Message
from ledfx.recording import FakeClock, RecordingDevice, save_gif

clock = FakeClock()
device = RecordingDevice(64, 8, clock=clock)
anim = Animator(device, clock=clock, sleep=clock.sleep)
anim.post(Message("Hello", "wipe", "wipe"))
anim.run_until_done()
save_gif(device.frames, "hello.gif")
```

### Tests

The tests run without hardware, also on a Mac. `spidev` cannot be built there, so install only what the tests need:

```bash
pip install luma.core==2.6.0 pillow==13.0.0 paho-mqtt==2.2.0 pytest
pytest
```

The same runs on GitHub for every push (`.github/workflows/tests.yml`).

On the Raspberry Pi, `pip install -r requirements-dev.txt` works too.

A few tests compare against the original Parola sources. They look for a checkout of [MD_Parola](https://github.com/MajicDesigns/MD_Parola) and [MD_MAX72XX](https://github.com/MajicDesigns/MD_MAX72XX) in `_parola/` (not part of this repository) and are skipped without it.

## 🙏 Credits

- [Richard Hull](https://github.com/rm-hull) for the excellent [luma.led_matrix](https://github.com/rm-hull/luma.led_matrix) driver
- [Marco Colli](https://github.com/MajicDesigns) for [MD_Parola](https://github.com/MajicDesigns/MD_Parola) and [MD_MAX72XX](https://github.com/MajicDesigns/MD_MAX72XX), the model for the text effects and the source of the bundled fonts
- All contributors to this project

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details, with one exception:

**Parola notice:** portions of the code in the `ledfx/` package are inspired by, and partly ported from, the Arduino libraries [MD_Parola](https://github.com/MajicDesigns/MD_Parola) and [MD_MAX72XX](https://github.com/MajicDesigns/MD_MAX72XX), Copyright (C) 2012-2023 Marco Colli, which are licensed under the [GNU Lesser General Public License v2.1](licenses/lgpl-2.1.txt). The `ledfx/` package is therefore licensed under the **GNU Lesser General Public License, version 2.1 or later** (`LGPL-2.1-or-later`), as stated in the header of each of its files. This includes the three bundled fonts in `ledfx/parola_fonts.py`. What was ported and what was changed is listed in [licenses/parola-notice.txt](licenses/parola-notice.txt).

Third-party license texts are in the [licenses](licenses) folder.

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

