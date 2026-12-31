#!/usr/bin/env python
"""Clock and MQTT readings on a 64x8 MAX7219 display, drawn with ledfx.

Layout: two zones.
- Modules 0-4: the clock in the 7-segment font. The colon blinks, a
  leading zero is dark but keeps its place, and on a new minute only the
  digits that changed are redrawn, with blinds.
- Modules 5-7: the weekday (MO ... SO, inverted on Saturday and Sunday) or
  the date (31 DEZ) in the tiny font, taking turns after every replay.

Replays: twice a minute the cached MQTT readings are shown, sorted by
weight. A reading is short if it fits the right zone, otherwise long.
- At second 10 the short readings: a cursor wipes from the weekday or
  date to the first reading, from each reading to the next and from the
  last one back. The clock keeps running.
- At second 40 the long readings: a cursor wipes the whole display
  empty from top to bottom, each reading scrolls through from right to
  left, and a cursor brings the clock and the weekday or date back from
  bottom to top. Without long readings the short ones are shown instead.

Run:  python clock_display.py                   (on the display)
      python clock_display.py --gif clock.gif   (without hardware or MQTT)
"""
import argparse
import time
from datetime import datetime, timedelta

from ledfx import Animator, Message
from ledfx.effects import (EFFECT_INFO, EFFECTS, EffectInfo, Step, blend,
                           blinds, mask_from)
from ledfx.recording import FakeClock, RecordingDevice, save_gif
from ledfx.render import LEFT, PHANTOM, TextRenderer

ZONES = [(0, 4), (5, 7)]     # clock: 40 px, weekday, date, readings: 24 px
CLOCK, INFO = 0, 1
CLOCK_FONT, TEXT_FONT, REST_FONT = "numeric7seg", "sysfont", "tiny"
# The font's "1" is narrower than its other digits; this one is as wide,
# so the digits never move.
WIDE_ONE = [5, 0x00, 0x00, 0x00, 0x00, 0x7f]

WEEKDAYS = ("MO", "DI", "MI", "DO", "FR", "SA", "SO")
MONTHS = ("JAN", "FEB", "MÄR", "APR", "MAI", "JUN",
          "JUL", "AUG", "SEP", "OKT", "NOV", "DEZ")
# The tiny font has no umlauts: its "A" plus two dots on the top row
TINY_A_UMLAUT = [3, 0x3d, 0x0a, 0x3d]

REPLAY_INTERVAL = 30         # seconds between replays
SHORT_SECOND = 10            # short readings at :10, long ones at :40
SHORT_PAUSE = 1.5            # seconds a short reading stays

CURSOR_NEXT = "wipe_cursor_down"     # to and from short readings
CURSOR_LEAVE = "wipe_cursor_down"    # clock and weekday before a scroll
CURSOR_RETURN = "wipe_cursor_up"     # clock and weekday after a scroll
DIGIT_BLINDS = "digit_blinds"        # registered by ClockDisplay
SCROLL_DELAY = 0.022         # seconds per step of each effect
CURSOR_DELAY = 0.04
BLINDS_DELAY = 0.015


def clock_text(digits, colon=True):
    """`digits` ("HH:MM") as text for the clock zone: a leading zero and,
    with colon=False, the colon are dark but keep their width. The dark
    colon in front keeps the text equally wide for every time, as blank
    columns at the edge of a text do not count."""
    hours = PHANTOM + "0" + digits[1] if digits[0] == "0" else digits[:2]
    middle = ":" if colon else PHANTOM + ":"
    return PHANTOM + ":" + hours + middle + digits[3:]


def digit_cells(renderer, align):
    """Columns (first, end) of the four digits of the clock."""
    sample = "88:88"
    left = renderer.layout(clock_text(sample), align).extent[0]
    width = renderer.layout("8", LEFT).width
    ends = [left + renderer.layout(clock_text(sample)[:i + 1], LEFT).width
            for i in (2, 3, 5, 6)]
    return [(end - width, end) for end in ends]


def digit_blinds(cells):
    """ledfx's blinds, played only on the `cells` that differ between the
    old and the new image."""
    def effect(d, old, new, delay):
        rects = [(a, 0, b, d.H) for a, b in cells]
        mask = mask_from(d, [
            r for r in rects
            if old.crop(r).tobytes() != new.crop(r).tobytes()])
        for step in blinds(d, old, new, delay):
            yield Step(blend(old, step.image, mask), step.delay)
        yield Step(new, 0)
    return effect


def register_effect(name, effect):
    """Make `effect` usable by name in messages (never picked by
    "random")."""
    EFFECT_INFO[name] = EffectInfo(name, effect, effect, "blinds",
                                   in_random=False)
    EFFECTS[name] = effect


class ClockText:
    """Text source of the clock zone."""

    def __init__(self, now):
        self.now = now
        self._text = None
        self._digits = None

    def next_delay(self):
        """Seconds until the colon changes next."""
        return (500_000 - self.now().microsecond % 500_000) / 1_000_000

    def reappear(self):
        """The clock was off the display: the message that brings it back
        behind a cursor."""
        self._text = self._digits = None
        return self._message(CURSOR_RETURN)

    def __call__(self):
        return self._message("print")

    def _message(self, entry):
        t = self.now()
        digits = t.strftime("%H:%M")
        text = clock_text(digits, colon=t.microsecond < 500_000)
        if text == self._text:
            return None
        effect, delay = entry, CURSOR_DELAY
        if self._digits not in (None, digits):
            effect, delay = DIGIT_BLINDS, BLINDS_DELAY
        self._text, self._digits = text, digits
        return Message(text, effect, pause=0, delay=delay)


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
        self.animator.add_char("1", WIDE_ONE, z=CLOCK)
        self.animator.set_alignment(INFO, LEFT)
        # the right zone changes its font with what it shows
        self._reading_font = TextRenderer(self.animator.zone(INFO).W, 8,
                                          font_name=TEXT_FONT)
        self._rest_font = TextRenderer(self.animator.zone(INFO).W, 8,
                                       font_name=REST_FONT)
        self._rest_font.add_char("Ä", TINY_A_UMLAUT)
        clock_zone = self.animator.zone(CLOCK)
        register_effect(DIGIT_BLINDS, digit_blinds(
            digit_cells(clock_zone.renderer, clock_zone.align)))
        self.clock_text = ClockText(now)
        self.animator.set_source(CLOCK, self.clock_text)

        self._takeover = None        # Animator of a full-width scroll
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

    def _set_invert(self, invert):
        """Invert the right zone from now on, without changing what it
        shows at this moment."""
        zone = self.animator.zone(INFO)
        if invert != zone.look.invert:
            zone.image = zone.image.point(lambda p: 0 if p else 255)
            self.animator.set_invert(INFO, invert)

    def _rest(self, effect):
        """Show the weekday or the date until the next replay."""
        t = self.now()
        weekday = not self._show_date
        text = WEEKDAYS[t.weekday()] if weekday \
            else f"{t.day} {MONTHS[t.month - 1]}"
        self._set_invert(weekday and t.weekday() >= 5)
        self.animator.zone(INFO).set_renderer(self._rest_font)
        self._enqueue(Message(text, effect, pause=0, delay=CURSOR_DELAY))

    # -------------------------------------------------------- replays ---
    def _start_replay(self, long_slot):
        short, long = [], []
        for text in self.provider.messages():
            fits = self._reading_font.layout(text).fits
            (short if fits else long).append(text)
        self._replaying = True
        if long_slot and long:
            self._start_takeover(long)
        elif short:
            self._play_short(short)
        else:
            self._end_replay("print")

    def _end_replay(self, effect):
        self._replaying = False
        self._show_date = not self._show_date
        self._rest(effect)

    def _play_short(self, texts):
        """One sweep from what the zone shows to each text in turn, then
        one back to the weekday or date."""
        self._set_invert(False)              # readings are not inverted
        self.animator.zone(INFO).set_renderer(self._reading_font)
        for i, text in enumerate(texts):
            last = i == len(texts) - 1
            self._enqueue(Message(
                text, CURSOR_NEXT, pause=SHORT_PAUSE, delay=CURSOR_DELAY,
                on_done=(lambda _: self._end_replay(CURSOR_NEXT)) if last
                else None))

    def _start_takeover(self, texts):
        """Wipe the display empty, starting from what both zones show
        now, then scroll `texts` through it. Zones cannot overlap, so a
        second animator with one zone takes over until it is done."""
        now = self.clock()
        for zone in self.animator.zones:     # finish a running print or
            while not zone.done:             # blinds: the zones stand
                zone.advance(now)            # still during the takeover
        takeover = Animator(self.device, contrast=0, speed=1.0,
                            max_queue=None, clock=self.clock,
                            image=self.animator.frame(), set_contrast=False)
        takeover.set_font(0, TEXT_FONT)
        takeover.post(Message("", CURSOR_LEAVE, pause=0, delay=CURSOR_DELAY))
        for text in texts:
            takeover.post(Message(text, "scroll_left", "scroll_left",
                                  pause=0, delay=SCROLL_DELAY,
                                  overflow="scroll"))
        self._takeover = takeover

    def _end_takeover(self):
        self._takeover = None
        self.animator.set_invert(INFO, False)
        self.animator.clear()
        # enqueued, not left to the source, so both zones start together
        self._enqueue(self.clock_text.reappear(), CLOCK)
        self._end_replay(CURSOR_RETURN)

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
