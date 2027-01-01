#!/usr/bin/env python
"""The earlier display (display_runtime_v1.py): the clock on modules 0-4,
MQTT readings as they arrive and a recap twice a minute on modules 5-7.
The default program is clock.py.

Run:  python clock_display_v1.py
"""
from luma.core.interface.serial import noop, spi
from luma.led_matrix.device import max7219

from display_runtime_v1 import DisplayLoop
from messageprovider import MessageProvider


def main():
    import config

    device = max7219(
        spi(port=0, device=0, gpio=noop()),
        cascaded=8,
        block_orientation=-90,
        blocks_arranged_in_reverse_order=False,
    )
    try:
        DisplayLoop(device, MessageProvider(config)).run()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
