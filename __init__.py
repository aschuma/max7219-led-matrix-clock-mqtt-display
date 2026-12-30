#!/usr/bin/env python
from luma.core.interface.serial import noop, spi
from luma.led_matrix.device import max7219

from display_runtime import DisplayLoop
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
