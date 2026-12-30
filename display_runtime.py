"""Drive the clock and MQTT message zones on the display thread."""
import time
from datetime import datetime

from ledfx import Animator, ClockSource, Message, Playlist

MESSAGE_ZONE = 1
RECAP_INTERVAL = 30


class DisplayLoop:
    def __init__(self, device, provider, *, clock=time.monotonic,
                 now=datetime.now):
        self.provider = provider
        self.clock = clock
        self.now = now
        self.animator = Animator(device, zones=[(0, 4), (5, 7)], contrast=0,
                                 clock=clock, drop_duplicates=True)
        self.animator.set_source(0, ClockSource(blink=":", now=now))
        self._recap_running = False
        wall = now()
        self._next_recap = (clock() + RECAP_INTERVAL
                            - (wall.second - 10) % RECAP_INTERVAL
                            - wall.microsecond / 1_000_000)

    def _reading_message(self, reading):
        effect_in = reading.get("effect_in", "scroll_left")
        effect_out = reading.get("effect_out", "scroll_left")
        if not isinstance(effect_in, str) or (
                effect_out is not None and not isinstance(effect_out, str)):
            raise TypeError("MQTT effect names must be strings")
        return Message(self.provider.format_reading(reading), effect_in,
                       effect_out, pause=1.5, delay=0.022, overflow="scroll")

    def post_reading(self, reading):
        """Called on the MQTT thread; only the animator inbox is touched."""
        self.animator.post(self._reading_message(reading), zone=MESSAGE_ZONE)

    def tick(self):
        now = self.clock()
        if now >= self._next_recap:
            missed = (now - self._next_recap) // RECAP_INTERVAL
            self._next_recap += (missed + 1) * RECAP_INTERVAL
            if not self._recap_running:      # never cut a recap short
                self._start_recap()
        self.animator.tick()

    def _recap_done(self, _playlist):
        self._recap_running = False

    def _start_recap(self):
        messages = [Message(self.now().strftime("%d.%m.%Y"), "scroll_left",
                            "scroll_left", pause=1.5, delay=0.022,
                            overflow="scroll")]
        messages.extend(self._reading_message(r)
                        for r in self.provider.readings())
        self._recap_running = True
        self.animator.set_playlist(MESSAGE_ZONE, Playlist(
            messages, loop=False, on_done=self._recap_done))

    def run(self):
        try:
            self.provider.loop_start(on_reading=self.post_reading)
            while True:
                self.tick()
                self.animator.wait_for_work(
                    max_wait=max(0, self._next_recap - self.clock()))
        finally:
            self.provider.loop_stop()
