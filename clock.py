#!/usr/bin/env python
"""Clock and MQTT readings on a 64x8 MAX7219 display, drawn with ledfx.

Layout: two zones.
- Modules 0-4: the clock in luma's CP437 font. The colon
  is shown and dark for a second each (an overlay, the text only changes
  once a minute), a leading zero is dark but keeps its place, and on a
  new minute each digit that changed scrolls down, all at the same time.
- Modules 5-7: the weekday with the day of the month (DO 31) or the date
  (31 DEZ) in the tiny font. They change places only while readings cover
  the display, so the change itself is never seen.

Replays: twice a minute the cached MQTT readings are shown on the whole
display, sorted by weight. A reading is short if it fits the display,
otherwise long.
- At second 10 the short readings: a cursor wipes from top to bottom
  from the clock to the first reading, from each reading to the next and
  from the last one back to the clock.
- At second 40 the long readings: a cursor wipes the display empty, each
  reading scrolls through from right to left, and a cursor brings the
  clock back. Without long readings the short ones are shown instead.
The cursor is only the default: TRANSITION_EFFECT sets the effect of all
these changes. Effects, fonts and timing, with their possible values, are
at the top of this file, under "settings".

Run:  python clock.py                   (on the display)
      python clock.py --gif clock.gif   (without hardware or MQTT)
"""
import argparse
import time
from datetime import datetime, timedelta

from luma.core.legacy.font import proportional
from PIL import Image

from ledfx import ICONS, Animator, Blink, Message
from ledfx.effects import EFFECT_INFO, EFFECTS, EffectInfo, Step
from ledfx.fonts import BITMAP_FONTS
from ledfx.recording import FakeClock, RecordingDevice, save_gif
from ledfx.render import LEFT, PHANTOM, TextRenderer

# ======================================================== settings ======
# Change the look and the timing of the clock here. MQTT is set up in
# config.py.

# --- Fonts ---
# Time. One of luma's fonts: "cp437" (bold), "lcd", "sinclair", "speccy"
# or "tiny" (thin). The Parola fonts below do not work here.
CLOCK_FONT = "cp437"
# MQTT readings. The narrower the font, the more readings fit the display
# and do not have to scroll.
#   "sysfont"      narrow, with umlauts, ß, ° and € (Parola)
#   "extascii"     like sysfont, but wider lowercase letters (Parola)
#   "tiny"         narrowest, only 5 rows high; ä is shown as ae
#   "lcd", "sinclair", "speccy"    wider; ä is shown as ae
#   "cp437"        widest and bold, with umlauts and °
# "numeric7seg" is for digits only, it has hardly any letters.
# ° and the icons (see Readme.md) work with every font.
TEXT_FONT = "sysfont"
# Weekday and date. Keep "tiny": in the other fonts texts like "30 NOV" are
# too wide for the 24 columns of this zone and would be cut off, and
# "numeric7seg" lacks the letters.
DATE_FONT = "tiny"

# --- Transition ---
# The effect of every change on the whole display: from the clock to a
# short reading or to the empty display before the long ones, from reading
# to reading, and back to the clock. Possible values:
#   cursor     "wipe_cursor_down", "wipe_cursor_up", "wipe_cursor",
#              "opening_cursor", "closing_cursor"
#   wipe       "wipe", "wipe_rl", "wipe_up", "wipe_down"
#   open/close "opening", "closing"
#   scroll     "scroll_left", "scroll_right", "scroll_up", "scroll_down",
#              "scroll_up_left", "scroll_up_right", "scroll_down_left",
#              "scroll_down_right"
#   grow       "grow_up", "grow_down"
#   patterns   "mesh", "checker", "blinds", "interlace", "dissolve",
#              "random_dots", "fade"
#   other      "print" (no animation), "random" (another one every time)
# Do not use "no_effect" (the readings would never be shown) or "slice"
# (so slow that a replay may take half a minute; "random" can pick it).
# See them all:  python -m ledfx.demo
TRANSITION_EFFECT = "wipe_cursor_down"
# Seconds per step. Effects that move sideways need up to 64 steps, those
# that move up or down about 8: use a smaller value for "wipe", e.g. 0.015.
TRANSITION_DELAY = 0.04

# --- New minute ---
# "digit_change" scrolls down only the digits that changed. Any effect
# listed above works too, but moves the whole time.
DIGIT_EFFECT = "digit_change"
DIGIT_DELAY = 0.06           # seconds per step

# --- Timing ---
SHORT_SECOND = 10            # short readings at second 10 and ...
REPLAY_INTERVAL = 30         # ... long ones 30 seconds later, at 40. Keep
                             # 30: with 60 the long ones are never shown
SHORT_PAUSE = 1.5            # seconds a short reading stays
SCROLL_DELAY = 0.022         # seconds per column a long reading scrolls
COLON_INTERVAL = 1           # seconds the colon is shown, then dark

# --- Names of the days and months ---
# At most 2 and 3 letters; "Ä" is the only umlaut available.
WEEKDAYS = ("MO", "DI", "MI", "DO", "FR", "SA", "SO")
MONTHS = ("JAN", "FEB", "MÄR", "APR", "MAI", "JUN",
          "JUL", "AUG", "SEP", "OKT", "NOV", "DEZ")

# ========================================================== layout ======
ZONES = [(0, 4), (5, 7)]     # clock: 40 px, weekday or date: 24 px
CLOCK, INFO = 0, 1
# The font's digits are 6 or 7 columns wide. In the clock each one has a
# cell of 7 columns, so the digits never move: the hours sit at the right
# of their cells and the minutes at the left, which leaves one blank
# column on either side of the colon. The first digit of the hours is
# only ever 1 or 2 (or dark), which need 6 columns. The colon is the
# thin one of COLON_FONT.
DIGIT_WIDTH, COLON_WIDTH, TENS_WIDTH = 7, 1, 6
COLON_FONT = "tiny"
# Two dark columns in front of the clock are its left margin (the clock is
# aligned left; at least 6 columns stay free behind it). Dark, not blank: blank
# columns at the edge of a text do not count.
EDGE = PHANTOM + "|"

# The tiny font has no umlauts: its "A" plus two dots on the top row
TINY_A_UMLAUT = [3, 0x3d, 0x0a, 0x3d]
DIGIT_CHANGE = "digit_change"        # registered by ClockDisplay


def clock_glyphs():
    """Custom characters of the clock zone, each in a cell of a fixed
    width: the digits of the clock font at the right of their cells (for
    the hours; the first one as "H0", "H1" and "H2"), at the left as "M0"
    to "M9" (for the minutes), the colon and the dark column of EDGE."""
    def cell(char, width, font_name=CLOCK_FONT, left=False):
        font = proportional(BITMAP_FONTS[font_name])
        columns = font[ord(char)][:-1]       # luma adds a blank column
        blank = [0] * (width - len(columns))
        return [width] + (columns + blank if left else blank + columns)

    glyphs = {digit: cell(digit, DIGIT_WIDTH) for digit in "0123456789"}
    glyphs.update({"M" + digit: cell(digit, DIGIT_WIDTH, left=True)
                   for digit in "0123456789"})
    glyphs.update({"H" + digit: cell(digit, TENS_WIDTH) for digit in "12"})
    glyphs["H0"] = [TENS_WIDTH] + [0] * TENS_WIDTH       # only shown dark
    glyphs[":"] = cell(":", COLON_WIDTH, COLON_FONT)
    glyphs["|"] = [1, 0x7f]          # only lit columns hold a dark place
    return glyphs


# the pieces of a clock text behind EDGE and the widths of their cells
CLOCK_SAMPLE = (("H2", TENS_WIDTH), ("8", DIGIT_WIDTH), (":", COLON_WIDTH),
                ("M8", DIGIT_WIDTH), ("M8", DIGIT_WIDTH))


def clock_text(digits):
    """`digits` ("HH:MM") as text for the clock zone: a leading zero is
    dark but keeps its width."""
    dark = PHANTOM if digits[0] == "0" else ""
    return (EDGE + dark + "H" + digits[:3]
            + "M" + digits[3] + "M" + digits[4])


def clock_cells(renderer):
    """Columns (first, end) of the four digits and the colon (in the
    middle) of the clock, aligned left."""
    spacing = renderer.char_spacing
    start, cells = 1 + spacing, []           # behind EDGE
    for _, width in CLOCK_SAMPLE:
        cells.append((start, start + width))
        start += width + spacing
    return cells


def digit_change(cells):
    """Scroll down, in each of the `cells` that differ between the old and
    the new image, all at the same time: the new digit pushes the old one
    out at the bottom."""
    def effect(d, old, new, delay):
        boxes = [(a, 0, b, d.H) for a, b in cells]
        changed = [(box, old.crop(box), new.crop(box)) for box in boxes
                   if old.crop(box).tobytes() != new.crop(box).tobytes()]
        for row in range(1, d.H + 1) if changed else ():
            frame = old.copy()
            for box, old_digit, new_digit in changed:
                cell = Image.new("1", old_digit.size, 0)
                cell.paste(old_digit, (0, row))
                cell.paste(new_digit, (0, row - d.H))
                frame.paste(cell, box)
            yield Step(frame, delay)
        yield Step(new, 0)
    return effect


def register_effect(name, effect):
    """Make `effect` usable by name in messages (never picked by
    "random")."""
    EFFECT_INFO[name] = EffectInfo(name, effect, effect, "scroll",
                                   in_random=False)
    EFFECTS[name] = effect


class ClockText:
    """Text source of the clock zone: a new text every minute."""

    def __init__(self, now):
        self.now = now
        self._digits = None
        self._asked = now()

    def next_delay(self):
        """Seconds until the next minute, counted from the time the text
        was last made for: asked just before a new minute, the text is
        still the old one, and a later time here would skip the change."""
        t = self._asked
        return 60 - t.second - t.microsecond / 1_000_000

    def reappear(self, on_done):
        """The clock was off the display: the message that brings it back
        with the TRANSITION_EFFECT."""
        self._digits = None
        return self._message(TRANSITION_EFFECT, on_done)

    def __call__(self):
        return self._message("print")

    def _message(self, entry, on_done=None):
        self._asked = self.now()
        digits = self._asked.strftime("%H:%M")
        if digits == self._digits:
            return None
        effect, delay = entry, TRANSITION_DELAY
        if self._digits is not None:
            effect, delay = DIGIT_EFFECT, DIGIT_DELAY
        self._digits = digits
        return Message(clock_text(digits), effect, pause=0, delay=delay,
                       on_done=on_done)


class ClockDisplay:
    def __init__(self, device, provider, *, clock=time.monotonic,
                 now=datetime.now):
        self.device = device
        self.provider = provider
        self.clock = clock
        self.now = now
        self.animator = Animator(device, zones=ZONES, contrast=0, speed=1.0,
                                 max_queue=None, clock=clock)
        self.animator.set_font(CLOCK, CLOCK_FONT)
        self.animator.add_chars(clock_glyphs(), z=CLOCK)
        self.animator.set_alignment(CLOCK, LEFT)
        self.animator.set_font(INFO, DATE_FONT)
        self.animator.add_char("Ä", TINY_A_UMLAUT, z=INFO)
        self.animator.set_alignment(INFO, LEFT)
        self._text_font = TextRenderer(device.width, device.height,
                                       font_name=TEXT_FONT)
        # icons in readings, e.g. "{sun}"; "°" only if the font has none
        font = self._text_font
        has_degree = (font.render("°").tobytes()
                      != font.render("?").tobytes())
        for token, glyph in ICONS.items():
            if token != "°" or not has_degree:
                font.add_char(token, glyph)
        clock_zone = self.animator.zone(CLOCK)
        *hours, colon, tens, units = clock_cells(clock_zone.renderer)
        register_effect(DIGIT_CHANGE, digit_change([*hours, tens, units]))
        for effect in (TRANSITION_EFFECT, DIGIT_EFFECT):
            Message("", effect).validate()   # a typo fails now, not later
        self.clock_text = ClockText(now)
        self.animator.set_source(CLOCK, self.clock_text)
        self.colon = Blink([(colon[0], 0, colon[1], device.height)], now,
                           COLON_INTERVAL)
        self.animator.set_overlay(CLOCK, self.colon)

        self._takeover = None        # Animator of a running replay
        self._replaying = False
        self._show_date = False
        self._rest("print")
        wall = now()
        self._next_replay = (clock() + REPLAY_INTERVAL
                             - (wall.second - SHORT_SECOND) % REPLAY_INTERVAL
                             - wall.microsecond / 1_000_000)

    # ----------------------------------------------------- right zone ---
    def _enqueue(self, message, zone=INFO):
        # Not post(): from a callback inside tick(), the message then
        # starts in the same tick, before the blank zone is shown.
        message.validate()
        self.animator.zone(zone).enqueue(message)

    def _rest(self, effect):
        """Show the weekday or the date."""
        t = self.now()
        text = f"{t.day} {MONTHS[t.month - 1]}" if self._show_date \
            else f"{WEEKDAYS[t.weekday()]} {t.day}"
        self._enqueue(Message(text, effect, pause=0, delay=TRANSITION_DELAY))

    # -------------------------------------------------------- replays ---
    def _start_replay(self, long_slot):
        short, long = [], []
        for text in self.provider.messages():
            fits = self._text_font.layout(text).fits
            (short if fits else long).append(text)
        self._replaying = True
        if long_slot and long:
            # empty the display, then each text scrolls in and out again
            self._start_takeover(
                [Message("", TRANSITION_EFFECT, pause=0,
                         delay=TRANSITION_DELAY)]
                + [Message(text, "scroll_left", "scroll_left", pause=0,
                           delay=SCROLL_DELAY, overflow="scroll")
                   for text in long])
        elif short:
            self._start_takeover(
                [Message(text, TRANSITION_EFFECT, pause=SHORT_PAUSE,
                         delay=TRANSITION_DELAY) for text in short])
        else:
            self._replaying = False
            self._rest("print")              # the same text, or a new day

    def _start_takeover(self, messages):
        """Play `messages` on the whole display, starting from what both
        zones show now. Zones cannot overlap, so a second animator with
        one zone takes over until it is done."""
        now = self.clock()
        for zone in self.animator.zones:     # finish a running print or
            while not zone.done:             # digit change: the zones stand
                zone.advance(now)            # still during the takeover
        takeover = Animator(self.device, self._text_font, contrast=0,
                            speed=1.0, max_queue=None, clock=self.clock,
                            image=self.animator.frame(), set_contrast=False)
        for message in messages:
            takeover.post(message)
        self._takeover = takeover

    def _end_takeover(self):
        """Back to the zones: from what the takeover shows last, a cursor
        wipes to the clock and to the weekday or date, whichever was not
        there before."""
        last = self._takeover.frame()
        self._takeover = None
        for zone in self.animator.zones:
            zone.image = last.crop((zone.x0, 0, zone.x0 + zone.W, zone.H))
        # the colon rests while the wipe replaces what is in its place
        self.colon.enabled = False
        # enqueued, not left to the source, so both zones start together
        self._enqueue(self.clock_text.reappear(self._clock_is_back), CLOCK)
        self._replaying = False
        self._show_date = not self._show_date
        self._rest(TRANSITION_EFFECT)

    def _clock_is_back(self, _message):
        self.colon.enabled = True
        self.animator.zone(CLOCK).dirty = True

    # ----------------------------------------------------------- loop ---
    def tick(self):
        now = self.clock()
        if now >= self._next_replay:
            missed = (now - self._next_replay) // REPLAY_INTERVAL
            self._next_replay += (missed + 1) * REPLAY_INTERVAL
            long_slot = ((self.now().second - SHORT_SECOND) % 60
                         >= REPLAY_INTERVAL)
            if not self._replaying:          # never cut a replay short
                self._start_replay(long_slot)
        if self._takeover is not None:
            if not self._takeover.tick():
                return
            self._end_takeover()
        self.animator.tick()

    def _active(self):
        return self.animator if self._takeover is None else self._takeover

    def next_deadline(self):
        """When tick() next has something to do."""
        deadline = self._active().next_deadline()
        if deadline is None:
            return self._next_replay
        return min(deadline, self._next_replay)

    def run(self):
        try:
            self.provider.loop_start()
            while True:
                self.tick()
                self._active().wait_for_work(
                    max_wait=max(0, self._next_replay - self.clock()))
        finally:
            self.provider.loop_stop()


class DemoReadings:
    """Stands in for the MQTT readings when recording a GIF."""

    def messages(self):
        return ["21°", "45%", "Wohnzimmer 21.5°C", "Luftdruck 1013hPa"]


def record(path, seconds):
    """Write `seconds` of the display as a GIF, starting 5 seconds before
    a full minute."""
    clock = FakeClock()
    device = RecordingDevice(64, 8, clock=clock)
    start = datetime.now().replace(second=55, microsecond=0)
    display = ClockDisplay(
        device, DemoReadings(), clock=clock,
        now=lambda: start + timedelta(seconds=clock.now))
    while clock.now < seconds:
        display.tick()
        clock.sleep(max(0.001, min(display.next_deadline(), seconds)
                        - clock.now))
    save_gif(device.frames, path)
    print(f"written: {path} ({len(device.frames)} frames)")


def run_on_hardware():
    from luma.core.interface.serial import noop, spi
    from luma.led_matrix.device import max7219

    import config
    from messageprovider import MessageProvider

    device = max7219(
        spi(port=0, device=0, gpio=noop()),
        cascaded=8,
        block_orientation=-90,
        blocks_arranged_in_reverse_order=False,
    )
    try:
        ClockDisplay(device, MessageProvider(config)).run()
    except KeyboardInterrupt:
        pass


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--gif", metavar="PATH",
                        help="run without hardware and MQTT and write an "
                             "animated GIF with sample readings")
    parser.add_argument("--seconds", type=float, default=70,
                        help="length of the GIF in seconds (default 70)")
    args = parser.parse_args(argv)
    if args.gif:
        record(args.gif, args.seconds)
    else:
        run_on_hardware()


if __name__ == "__main__":
    main()
