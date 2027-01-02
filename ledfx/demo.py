# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Demo of all effects, on hardware or as GIFs without hardware.

Start:
    python3 -m ledfx.demo                    (default: 8 modules, 64x8 px)
    python3 -m ledfx.demo --cascaded 4 --orientation -90
Only some effects:
    python3 -m ledfx.demo --effects wipe dissolve slice
Other font (built in: cp437, lcd, sinclair, speccy, tiny, and the
Parola fonts sysfont, extascii, numeric7seg):
    python3 -m ledfx.demo --font lcd
    python3 -m ledfx.demo --font sysfont --text "Grüße 21°C"
Your own TTF font (e.g. a pixel font, 8 px high):
    python3 -m ledfx.demo --ttf /path/to/font.ttf --ttf-size 8
BDF or PCF font (also .gz, e.g. from the xfonts-base package):
    python3 -m ledfx.demo --bdf /usr/share/fonts/X11/misc/5x8.pcf.gz
Without hardware: one pass, one GIF per effect in the folder out/
    python3 -m ledfx.demo --record out/
Flow:
    --mode sequence  blank -> text 1 -> text 2 -> blank (default)
    --mode single    text in and out, then Hello/World via random_dots
    --mode zones     two zones at once: a clock on the left modules,
                     each effect on the right 3 modules, then a long text
"""
from __future__ import annotations

import argparse
import os
import sys
from typing import Callable, List, Optional, Sequence

from luma.core.device import device as LumaDevice

from .display import Display
from .effects import ALIASES, EFFECTS, run_effect
from .engine import Animator, Message
from .fonts import (BITMAP_FONTS, ParolaFont, check_bitmap_font,
                    load_parola_fonts)
from .glyphs import ICONS
from .parola_fonts import PAROLA_FONTS
from .sprites import SPRITES, Sprite, load_sprites
from .recording import FakeClock, RecordingDevice, save_gif
from .sequences import display_sequence, display_text, scroll_text
from .timing import ANIMATION_SPEED, BASE_DELAY

MODES = ("sequence", "single", "zones")



def _sprite(spec: str) -> Sprite:
    """NAME (built-in) or FILE:NAME (from a Parola sketch)."""
    if spec in SPRITES:
        return SPRITES[spec]
    path, _, name = spec.rpartition(":")
    sprites = load_sprites(path or spec)
    if not sprites:
        raise ValueError(f"no sprite table in {path or spec}")
    if name not in sprites:
        raise ValueError(f"no sprite {name!r}; found {sorted(sprites)}")
    return sprites[name]


def _parola_font(spec: str) -> ParolaFont:
    """FILE or FILE:NAME -> one font table from a C/C++ file."""
    path, _, name = spec.partition(":")
    if not os.path.exists(path) and ":" in spec:   # e.g. C:\ paths
        path, name = spec, ""
    fonts = load_parola_fonts(path)
    if not fonts:
        raise ValueError("no font table found")
    if name:
        if name not in fonts:
            raise ValueError(f"no font {name!r}; found {sorted(fonts)}")
        return fonts[name]
    return next(iter(fonts.values()))

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Parola-style effects for MAX7219 with luma")
    ap.add_argument("--cascaded", type=int, default=8)
    ap.add_argument("--orientation", type=int, default=-90)
    ap.add_argument("--rotate", type=int, default=0)
    ap.add_argument("--contrast", type=int, default=16)
    ap.add_argument("--delay", type=float, default=BASE_DELAY,
                    help="Base delay per animation step (seconds)")
    ap.add_argument("--speed", type=float, default=ANIMATION_SPEED,
                    help="Speed: 1.0 normal, 2.0 double, 0.5 half")
    ap.add_argument("--effects", nargs="*", default=None,
                    help="List of effects, default: all. Old names "
                         "(e.g. push_left) still work")
    ap.add_argument("--mode", choices=MODES, default="sequence",
                    help="Demo flow (default: %(default)s)")
    ap.add_argument("--font", choices=sorted(BITMAP_FONTS) +
                    sorted(PAROLA_FONTS), default="cp437",
                    help="Built-in bitmap font or bundled Parola font "
                         "(default: cp437)")
    ap.add_argument("--ttf", default=None,
                    help="Path to a TTF file (replaces --font)")
    ap.add_argument("--ttf-size", type=int, default=8)
    ap.add_argument("--ttf-y", "--font-y", dest="ttf_y", type=int, default=0,
                    help="Vertical offset of the TTF/BDF font in pixels")
    ap.add_argument("--bdf", default=None,
                    help="Path to a BDF or PCF font, also .gz "
                         "(replaces --font)")
    ap.add_argument("--parola-font", default=None, metavar="FILE[:NAME]",
                    help="Font table from a Parola/MD_MAX72XX .h/.cpp file "
                         "(e.g. Font Builder output); NAME picks the array "
                         "if the file has several")
    ap.add_argument("--char-spacing", type=int, default=1,
                    help="Blank columns between characters (default: 1)")
    ap.add_argument("--icons", action="store_true",
                    help="Enable the starter icons: {sun}, {cloud}, {rain}, "
                         "{snow}, {up}, {down}, {left}, {right}, {wifi}, "
                         "{bell}, {heart}, {mqtt}, {temp}, {range}, {dust}, "
                         "{train}, {soccer}, {school}, {pi} and °")
    ap.add_argument("--sprite", default="arrow", metavar="NAME|FILE:NAME",
                    help="Sprite for the 'sprite' effect: one of "
                         "arrow, chevrons, walker, or a table from a Parola "
                         "sketch, e.g. Parola_Sprites_Library.ino:pacman1")
    ap.add_argument("--text", default=None,
                    help="(First) demo text instead of the effect names")
    ap.add_argument("--text2", default=None,
                    help="Second demo text in sequence mode "
                         "(default: 'Abc 0123')")
    ap.add_argument("--invert", action="store_true",
                    help="Show everything inverted (lit and dark swapped)")
    ap.add_argument("--flip-ud", action="store_true",
                    help="Show everything upside down")
    ap.add_argument("--flip-lr", action="store_true",
                    help="Show everything mirrored")
    ap.add_argument("--record", metavar="DIR", default=None,
                    help="Without hardware: write one pass as GIFs "
                         "(one GIF per effect) to DIR")
    ap.add_argument("--skip-tall", action="store_true",
                    help="Exit with code 3 if the BDF font is taller "
                         "than the display")
    ap.add_argument("--check-fonts", nargs="+", metavar="FILE",
                    help="Check font files and exit (no hardware needed). "
                         "Output: STATUS<TAB>HEIGHT<TAB>PATH")
    ap.add_argument("--max-height", type=int, default=8,
                    help="Maximum font height for --check-fonts")
    return ap


def open_hardware(args: argparse.Namespace) -> LumaDevice:
    # Import here only, so --record and the tests run without spidev
    from luma.core.interface.serial import noop, spi
    from luma.led_matrix.device import max7219
    serial = spi(port=0, device=0, gpio=noop())
    return max7219(serial, cascaded=args.cascaded,
                   block_orientation=args.orientation, rotate=args.rotate)


def make_display(args: argparse.Namespace, device: LumaDevice,
                 **timing: object) -> Display:
    try:
        parola = _parola_font(args.parola_font) if args.parola_font else None
        d = Display(device, args.contrast, font_name=args.font,
                    ttf_path=args.ttf, ttf_size=args.ttf_size,
                    ttf_y=args.ttf_y, bdf_path=args.bdf,
                    speed=args.speed, parola_font=parola,
                    char_spacing=args.char_spacing,
                    **timing)  # type: ignore[arg-type]
    except Exception as exc:  # broken or unreadable font file
        print(f"Could not load font: "
              f"{args.bdf or args.ttf or args.parola_font}: {exc}",
              file=sys.stderr)
        sys.exit(4)
    try:
        d.set_sprite_data(_sprite(args.sprite))
    except (OSError, ValueError) as exc:
        print(f"Could not load sprite {args.sprite}: {exc}", file=sys.stderr)
        sys.exit(4)
    if args.icons:
        d.add_chars(ICONS)
    d.look.invert = args.invert
    d.look.flip_ud = args.flip_ud
    d.look.flip_lr = args.flip_lr
    return d


def demo_effect(d: Display, args: argparse.Namespace, name: str) -> None:
    """One effect in the selected flow."""
    if args.mode == "sequence":
        # blank -> text 1,  text 1 -> text 2,  text 2 -> blank
        display_sequence(d, [args.text or name, args.text2 or "Abc 0123"],
                         enter=name, pause=1.0, delay=args.delay)
    else:
        # text in and out with the same effect
        display_text(d, args.text or name, enter=name, leave=name,
                     pause=1.0, delay=args.delay)


def demo_finale(d: Display, args: argparse.Namespace) -> None:
    """End of one pass."""
    if args.mode == "single":
        # change from text A to text B via random_dots
        a, b = d.render("Hello"), d.render("World")
        run_effect(d, "wipe", d.blank(), a, args.delay)
        d.hold(1)
        run_effect(d, "random_dots", a, b, args.delay)
        d.hold(1)
        run_effect(d, "random_dots", b, d.blank(), args.delay)
    scroll_text(d, args.text or "Luma LED Matrix Effects", args.delay)


def demo_zones(d: Display, args: argparse.Namespace,
               names: Sequence[str]) -> None:
    """Two zones animating independently: a clock on modules 0..n-4 that
    changes every 2 s, and every effect in turn on the last 3 modules."""
    if args.cascaded < 4:
        print("--mode zones needs at least 4 modules", file=sys.stderr)
        sys.exit(2)
    last = args.cascaded - 1
    anim = Animator(d.device, d.renderer, d.contrast, d.speed,
                    zones=[(0, last - 3), (last - 2, last)], max_queue=None,
                    clock=d._clock, sleep=d._sleep, set_contrast=False)
    for zone in anim.zones:
        zone.look = d.look
        zone.sprites = (d.sprite_in, d.sprite_out)
    for name in names:
        anim.post(Message(args.text2 or "Hi!", name, name, pause=0.5,
                          delay=args.delay), zone=1)
    # a text too long for the zone scrolls through, then leaves to the left
    anim.post(Message("Long messages scroll", overflow="scroll", pause=0.5,
                      effect_out="scroll_left", delay=args.delay), zone=1)
    minutes = max(2, len(names) // 2)
    for i in range(minutes):
        anim.post(Message(f"12:{34 + i:02d}", "print" if i == 0 else
                          "scroll_up", pause=2.0, delay=args.delay), zone=0)
    anim.run_until_done()


def record(args: argparse.Namespace, names: Sequence[str]) -> None:
    """One pass without hardware, one GIF per effect."""
    os.makedirs(args.record, exist_ok=True)
    width = args.cascaded * 8

    def run(label: str, action: Callable[[Display], None]) -> None:
        clock = FakeClock()
        dev = RecordingDevice(width, 8, clock=clock)
        d = make_display(args, dev, clock=clock, sleep=clock.sleep)
        action(d)
        if not dev.frames:          # no_effect shows nothing
            dev.display(d.blank())
        path = os.path.join(args.record, f"{label}.gif")
        save_gif(dev.frames, path, max_level=args.contrast)
        print(f"{path}\t{len(dev.images)} Frames\t{clock.now:.2f} s")

    if args.mode == "zones":
        run("zones", lambda d: demo_zones(d, args, names))
        return
    for name in names:
        run(name, lambda d, n=name: demo_effect(d, args, n))
    run("finale", lambda d: demo_finale(d, args))


def main(argv: Optional[List[str]] = None) -> None:
    args = build_parser().parse_args(argv)

    if args.check_fonts:
        for path in args.check_fonts:
            status, height = check_bitmap_font(path, args.max_height)
            print(f"{status}\t{height}\t{path}")
        return

    names: List[str] = args.effects or list(EFFECTS)
    unknown = [n for n in names
               if n not in EFFECTS and n not in ALIASES and n != "random"]
    if unknown:
        print(f"Unknown effects: {' '.join(unknown)}", file=sys.stderr)
        sys.exit(2)

    if args.record:
        record(args, names)
        return

    device = open_hardware(args)
    d = make_display(args, device)

    if args.bdf:
        bdf_height = d.renderer.bdf_height
        print(f"Font: {args.bdf} ({bdf_height} px high, "
              f"display: {d.H} px)", file=sys.stderr)
        if bdf_height > d.H:
            print("  Warning: the font is taller than the display.",
                  file=sys.stderr)
            if args.skip_tall:
                sys.exit(3)

    try:
        while True:
            if args.mode == "zones":
                demo_zones(d, args, names)
                continue
            for name in names:
                demo_effect(d, args, name)
            demo_finale(d, args)
    except KeyboardInterrupt:
        pass
    finally:
        device.contrast(args.contrast)
        device.clear()


if __name__ == "__main__":
    main()
