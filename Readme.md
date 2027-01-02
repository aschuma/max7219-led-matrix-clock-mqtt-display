# MAX7219 LED Matrix Clock with MQTT Display

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![ledfx: LGPL v2.1+](https://img.shields.io/badge/ledfx-LGPL%20v2.1%2B-blue.svg)](licenses/parola-lgpl-2.1.txt)
[![Python 3.13](https://img.shields.io/badge/python-3.13-blue.svg)](https://www.python.org/downloads/)
[![MQTT](https://img.shields.io/badge/MQTT-enabled-brightgreen.svg)](https://mqtt.org/)

A clock for the Raspberry Pi on an LED matrix display that also shows your MQTT events. Send it a temperature, a humidity or any other reading in a [simple format](#-sending-mqtt-events), and the clock shows it once a minute.

## 📺 Demo

Click on the image below to watch a demo video:

[![Demo](https://github.com/aschuma/max7219-led-matrix-clock-mqtt-display/blob/main/img/max-display.jpg)](https://youtu.be/OGFmESPtSfg)

## 🕐 What It Shows

Most of the time you see the clock, with the weekday and day (`FR 1`) or the date (`1 JAN`) beside it. Twice a minute the clock makes room for the MQTT events received recently. They come in two classes, and the display sorts them by itself:

| Class | When | How |
|-------|------|-----|
| **Short messages** fit completely on the display, e.g. `Kitchen 21°C` | Once a minute, at second 10 | One after the other, each stays for a moment |
| **Long messages** are too wide for the display, e.g. `Living room 21.5°C` | Once a minute, at second 40 | One after the other, each scrolls through from right to left |

If there are no long messages, the short ones are shown a second time instead. If there are no messages at all, the clock simply stays. The clock also runs while the MQTT broker is unreachable, and keeps trying to connect.

Events are not shown the moment they arrive. They are kept for **three minutes** and repeated every minute during that time. A new event on the same topic replaces the previous one and starts a new three minutes, so a sensor that reports regularly stays on the display, and one that falls silent disappears.

### ⚠️ Open Issue

With very many messages, one of the two classes may no longer be shown. If showing one class takes longer than 30 seconds, the turn of the other class is skipped, and this repeats every minute. As a rough guide, this happens with about 10 long or 17 short messages at the same time. Until this is fixed, keep the number of messages below that.

## 📡 Sending MQTT Events

Publish your events to any topic below `display/`, for example `display/livingroom/temperature`. Use a separate topic for each value. The payload is JSON:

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

| Field | Required | Description |
|-------|----------|-------------|
| `name` | yes | Label in front of the value |
| `value` | yes | The value to display |
| `unit` | yes | Unit behind the value; may be empty (`""`) |
| `weight` | yes | Number that sets the order; lower numbers are shown first |
| `description` | no | For your own information, not displayed |
| `timestamp` | no | For your own information, not displayed |

This example is displayed as `Temperature 22.5°C`. Events that do not follow the format are ignored.

### Icons

Write the name of an icon in braces to show it, in `name`, `value` or `unit`. For example, the name `{temp}` with the value `21.5` and the unit `°C` shows a thermometer and `21.5°C`.

| Icon | Shows | Example |
|------|-------|---------|
| `{temp}` | Thermometer | `{temp} 21.5°C` |
| `{range}` | Triangles pointing up and down, for a range | `{temp}{range} 12-24°C` |
| `{dust}` | Factory with smoke, for fine dust | `{dust} PM10 18` |
| `{train}` | Train | `{train} S1 14:32` |
| `{soccer}` | Football | `{soccer} BVB 2:1` |
| `{school}` | Calendar page with an exclamation mark, for timetable changes | `{school} 3. Std frei` |
| `{sun}` `{cloud}` `{rain}` `{snow}` | Weather | `{rain} 80%` |
| `{up}` `{down}` `{left}` `{right}` | Arrows | `{up} 3%` |
| `{wifi}` `{bell}` `{heart}` `{mqtt}` | Symbols | `{bell} 07:30` |
| `{pi}` | Greek letter π | `{pi} 3.14159` |

The icons are drawn in [ledfx/glyphs.py](ledfx/glyphs.py), where you can add your own.

## 🔧 Hardware Requirements

- Raspberry Pi (any model with GPIO pins)
- MAX7219 8x8 LED Matrix (x8 chained modules)
- Logic level converter (3.3V to 5V)
- Power supply
- Jumper wires

## 🔌 Hardware Setup

This project uses the [luma.led_matrix](https://github.com/rm-hull/luma.led_matrix) driver by Richard Hull. For detailed wiring instructions, please refer to the [official documentation](https://luma-led-matrix.readthedocs.io/en/latest/install.html#pre-requisites), particularly the section on GPIO pin-outs for MAX7219 Devices (SPI).

### 💡 Important Note

As mentioned in the [luma.led_matrix documentation](https://luma-led-matrix.readthedocs.io/en/latest/notes.html), it's recommended to use a logic level converter to bridge the 3.3V (Raspberry Pi) and 5V (MAX7219) gap. I recommend using a bidirectional logic level converter such as [this one](https://www.amazon.com/Level-Conversion-Module-Sensor-Raspberry/dp/B07QC929R4/).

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
   # Edit config.py: address, user and password of your MQTT broker
   ```

5. Run the application:
   ```bash
   python clock.py
   ```

To see the clock without a display or an MQTT broker, let it write an animated GIF with sample messages:

```bash
python clock.py --gif clock.gif
```

## 🎨 Make It Your Own

The text effects, fonts and animations come from `ledfx`, a package in this repository that you can also use without the clock. If you want to change the clock or build your own display project, these are good starting points:

- [clock.py](clock.py): the clock; its effects, fonts and timing are set at the top of the file, with the possible values
- [ledfx/Readme.md](ledfx/Readme.md): the documentation of the package
- [ledfx/demo.py](ledfx/demo.py): a demo program that plays the effects
- [ledfx/examples](ledfx/examples): short sample programs, one per feature

The demo and the samples also run without a display and then write animated GIFs.

> **Side note:** the first version of the clock (v1) is still in this repository. It uses the same `config.py`; start it with `python clock_display_v1.py`.

## 🙏 Credits

- [Richard Hull](https://github.com/rm-hull) for the excellent [luma.led_matrix](https://github.com/rm-hull/luma.led_matrix) driver
- [Marco Colli](https://github.com/MajicDesigns) for [MD_Parola](https://github.com/MajicDesigns/MD_Parola) and [MD_MAX72XX](https://github.com/MajicDesigns/MD_MAX72XX), the model for the text effects and the source of the bundled fonts
- All contributors to this project

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details, with one exception:

**Parola notice:** portions of the code in the `ledfx/` package are inspired by, and partly ported from, the Arduino libraries [MD_Parola](https://github.com/MajicDesigns/MD_Parola) and [MD_MAX72XX](https://github.com/MajicDesigns/MD_MAX72XX), Copyright (C) 2012-2023 Marco Colli, which are licensed under the [GNU Lesser General Public License v2.1](licenses/parola-lgpl-2.1.txt). The `ledfx/` package is therefore licensed under the **GNU Lesser General Public License, version 2.1 or later** (`LGPL-2.1-or-later`), as stated in the header of each of its files. This includes the three bundled fonts in `ledfx/parola_fonts.py`. What was ported and what was changed is listed in [licenses/parola-notice.txt](licenses/parola-notice.txt).

Third-party license texts are in the [licenses](licenses) folder.

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.
