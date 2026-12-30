#!/usr/bin/env python3
"""
Parola-aehnliche Effekte fuer luma.led_matrix (MAX7219) auf dem Raspberry Pi.
Typisierte Version (mypy-/pyright-tauglich, Python 3.8+).

Jeder Effekt ist ein Uebergang von Bild `old` zu Bild `new`.
- Eintritt:  Uebergang von leer -> Text
- Wechsel:   Uebergang von Text A -> Text B
- Austritt:  Uebergang von Text -> leer
display_sequence() spielt diese drei Schritte nacheinander ab.

Start:
    python3 led_effects.py                  (Standard: 8 Module, 64x8 Pixel)
    python3 led_effects.py --cascaded 4 --orientation -90
Nur bestimmte Effekte:
    python3 led_effects.py --effects wipe dissolve slice
Andere Schrift (eingebaut: cp437, lcd, sinclair, speccy, tiny):
    python3 led_effects.py --font lcd
Eigene TTF-Schrift (z. B. Pixelfont, 8 px hoch):
    python3 led_effects.py --ttf /pfad/zur/schrift.ttf --ttf-size 8
BDF- oder PCF-Schrift (auch .gz, z. B. aus dem Paket xfonts-base):
    python3 led_effects.py --bdf /usr/share/fonts/X11/misc/5x8.pcf.gz
    python3 led_effects.py --bdf spleen-5x8.bdf --text "Hallo Welt"
"""
from __future__ import annotations

import argparse
import gzip
import os
import random
import sys
import tempfile
import time
from typing import (Callable, Dict, Iterable, List, Optional, Sequence, Set,
                    Tuple)

from PIL import (BdfFontFile, Image, ImageChops, ImageDraw, ImageFont,
                 PcfFontFile)

from luma.core.device import device as LumaDevice
from luma.core.interface.serial import spi, noop
from luma.core.legacy import text
from luma.core.legacy.font import (proportional, CP437_FONT, LCD_FONT,
                                   SINCLAIR_FONT, SPECCY_FONT, TINY_FONT)
from luma.led_matrix.device import max7219

Img = Image.Image
Rect = Tuple[int, int, int, int]  # (links, oben, rechts, unten)

# ------------------------------------------------------ Einstellungen ---
# Geschwindigkeit aller Animationen (Effekte und Scrollen):
#   1.0 = normal, 2.0 = doppelt so schnell, 0.5 = halb so schnell.
# Pausen zwischen den Texten (pause=...) bleiben davon unberuehrt.
ANIMATION_SPEED: float = 1.9

# Basis-Pause pro Animationsschritt in Sekunden (bei ANIMATION_SPEED = 1.0).
BASE_DELAY: float = 0.03


# ------------------------------------------------------------------ Fonts ---
# Eingebaute Bitmap-Schriften von Luma (kein Download noetig)
BITMAP_FONTS: Dict[str, Sequence[Sequence[int]]] = {
    "cp437": CP437_FONT,
    "lcd": LCD_FONT,
    "sinclair": SINCLAIR_FONT,
    "speccy": SPECCY_FONT,
    "tiny": TINY_FONT,
}

_TRANSLIT: Dict[str, str] = {
    "ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss",
    "Ä": "Ae", "Ö": "Oe", "Ü": "Ue",
}


def prepare_bitmap_text(msg: str, font_name: str) -> str:
    """Wandelt Text so um, dass ord(zeichen) dem Glyph-Index der Schrift
    entspricht. Nur cp437 enthaelt Umlaute; fuer die anderen Schriften
    werden Umlaute transliteriert (ae, oe, ue, ss)."""
    if font_name == "cp437":
        return msg.encode("cp437", "replace").decode("latin-1")
    for k, v in _TRANSLIT.items():
        msg = msg.replace(k, v)
    return "".join(c if ord(c) < 128 else "?" for c in msg)


def load_bitmap_font(path: str) -> ImageFont.ImageFont:
    """Laedt eine BDF- oder PCF-Schrift (auch .gz) als PIL-Bitmapfont.
    Die Datei wird dazu temporaer ins PIL-Format (.pil/.pbm) konvertiert."""
    low = path.lower()
    is_gz = low.endswith(".gz")
    base = low[:-3] if is_gz else low
    opener = gzip.open if is_gz else open
    with opener(path, "rb") as fp:
        if base.endswith(".pcf"):
            font_file = PcfFontFile.PcfFontFile(fp)
        elif base.endswith(".bdf"):
            font_file = BdfFontFile.BdfFontFile(fp)
        else:
            raise ValueError(f"Unbekanntes Format (erwartet .bdf/.pcf): {path}")
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "font")
        font_file.save(out)
        return ImageFont.load(out + ".pil")


def check_bitmap_font(path: str, max_height: int) -> Tuple[str, int]:
    """Prueft ohne Hardware, ob eine BDF/PCF-Schrift brauchbar ist.
    Rueckgabe: (Status, Hoehe) mit Status OK, TALL, EMPTY oder ERROR."""
    try:
        font = load_bitmap_font(path)
        height = font.getmask("Agjp|").size[1]

        def ink(ch: str) -> Optional[bytes]:
            im = Image.new("1", (40, height + 4), 0)
            ImageDraw.Draw(im).text((0, 0), ch, font=font, fill=1)
            return im.tobytes() if im.getbbox() else None

        glyphs = {ch: ink(ch) for ch in "Aag0i"}
        # Buchstaben und Ziffern muessen vorhanden und unterscheidbar sein
        if any(g is None for g in glyphs.values()):
            return "EMPTY", height
        if glyphs["A"] == glyphs["a"]:
            return "EMPTY", height
        if height > max_height:
            return "TALL", height
        # Brauchbar, aber ohne deutsche Umlaute (leere Platzhalter-Glyphen)
        if any(ink(ch) is None for ch in "äöüß"):
            return "NOUML", height
        return "OK", height
    except Exception:
        return "ERROR", 0


# ---------------------------------------------------------------- Display ---
class Display:
    def __init__(self, device: LumaDevice, contrast: int = 16,
                 font_name: str = "cp437", ttf_path: Optional[str] = None,
                 ttf_size: int = 8, ttf_y: int = 0,
                 bdf_path: Optional[str] = None,
                 speed: float = ANIMATION_SPEED) -> None:
        if speed <= 0:
            raise ValueError("speed muss groesser als 0 sein")
        self.device: LumaDevice = device
        self.W: int = device.width
        self.H: int = device.height
        self.speed: float = speed
        self.contrast: int = contrast
        self.font_name: str = font_name
        self.ttf: Optional[ImageFont.FreeTypeFont] = (
            ImageFont.truetype(ttf_path, ttf_size) if ttf_path else None)
        self.bdf: Optional[ImageFont.ImageFont] = (
            load_bitmap_font(bdf_path) if bdf_path else None)
        # Hoehe der Zeichenzelle der BDF/PCF-Schrift (0 = keine BDF-Schrift)
        self.bdf_height: int = (
            self.bdf.getmask("Agjp|").size[1] if self.bdf else 0)
        self.ttf_y: int = ttf_y
        device.contrast(contrast)

    def blank(self) -> Img:
        return Image.new("1", (self.W, self.H), 0)

    def wait(self, seconds: float) -> None:
        """Wartet die Animationspause, skaliert mit der Geschwindigkeit."""
        time.sleep(seconds / self.speed)

    def frame(self, img: Img, delay: float) -> None:
        self.device.display(img)
        self.wait(delay)

    def _draw(self, msg: str, min_width: int) -> Img:
        """Zeichnet Text mit der gewaehlten Schrift auf ein breites Bild."""
        if self.bdf is not None:
            # PIL-Bitmapfonts kennen nur Latin-1 (Umlaute ok, Rest -> "?")
            t = msg.encode("latin-1", "replace").decode("latin-1")
            width = min_width
            if t:
                width = max(min_width, self.bdf.getmask(t).size[0] + 8)
            big = Image.new("1", (width, self.H), 0)
            ImageDraw.Draw(big).text((0, self.ttf_y), t, font=self.bdf,
                                     fill="white")
            return big
        if self.ttf is not None:
            width = max(min_width, int(self.ttf.getlength(msg)) + 8)
            big = Image.new("1", (width, self.H), 0)
            draw = ImageDraw.Draw(big)
            draw.fontmode = "1"  # kein Antialiasing
            draw.text((0, self.ttf_y), msg, font=self.ttf, fill="white")
            return big
        width = max(min_width, len(msg) * 8 + 8)
        big = Image.new("1", (width, self.H), 0)
        text(ImageDraw.Draw(big), (0, 0),
             prepare_bitmap_text(msg, self.font_name), fill="white",
             font=proportional(BITMAP_FONTS[self.font_name]))
        return big

    def render(self, msg: str) -> Img:
        """Rendert Text zentriert in ein (W, H)-Bild."""
        big = self._draw(msg, self.W)
        box = big.getbbox()
        img = self.blank()
        if box:
            txt = big.crop((box[0], 0, box[2], self.H))
            img.paste(txt, ((self.W - txt.width) // 2, 0))
        return img

    def render_wide(self, msg: str) -> Img:
        """Rendert Text in voller Breite (fuer Scrollen)."""
        big = self._draw(msg, 1)
        box = big.getbbox()
        if not box:
            return Image.new("1", (1, self.H), 0)
        return big.crop((box[0], 0, box[2], self.H))


Effect = Callable[[Display, Img, Img, float], None]


def mask_from(d: Display, rects: Iterable[Rect]) -> Img:
    m = Image.new("1", (d.W, d.H), 0)
    for r in rects:
        m.paste(1, r)
    return m


def blend(old: Img, new: Img, mask: Img) -> Img:
    """Zeigt new, wo mask gesetzt ist, sonst old."""
    return Image.composite(new, old, mask)


# ---------------------------------------------------------------- Effekte ---
def print_(d: Display, old: Img, new: Img, delay: float) -> None:
    d.frame(new, 0)


def wipe(d: Display, old: Img, new: Img, delay: float) -> None:
    """Von links nach rechts aufdecken."""
    for x in range(d.W + 1):
        d.frame(blend(old, new, mask_from(d, [(0, 0, x, d.H)])), delay)


def wipe_right_to_left(d: Display, old: Img, new: Img, delay: float) -> None:
    for x in range(d.W + 1):
        d.frame(blend(old, new, mask_from(d, [(d.W - x, 0, d.W, d.H)])), delay)


def wipe_up(d: Display, old: Img, new: Img, delay: float) -> None:
    """Von unten nach oben aufdecken."""
    for y in range(d.H + 1):
        d.frame(blend(old, new, mask_from(d, [(0, d.H - y, d.W, d.H)])), delay)


def wipe_down(d: Display, old: Img, new: Img, delay: float) -> None:
    for y in range(d.H + 1):
        d.frame(blend(old, new, mask_from(d, [(0, 0, d.W, y)])), delay)


def opening(d: Display, old: Img, new: Img, delay: float) -> None:
    """Von der Mitte nach aussen aufdecken."""
    c = d.W // 2
    for h in range(c + 2):
        d.frame(blend(old, new, mask_from(d, [(c - h, 0, c + h, d.H)])), delay)


def closing(d: Display, old: Img, new: Img, delay: float) -> None:
    """Von den Raendern zur Mitte hin aufdecken."""
    for h in range(d.W // 2 + 2):
        d.frame(blend(old, new, mask_from(
            d, [(0, 0, h, d.H), (d.W - h, 0, d.W, d.H)])), delay)


def scan_horiz(d: Display, old: Img, new: Img, delay: float) -> None:
    """Senkrechte Linie laeuft ueber das Display, dahinter steht new."""
    for x in range(d.W + 1):
        f = blend(old, new, mask_from(d, [(0, 0, x, d.H)]))
        if x < d.W:
            f.paste(1, (x, 0, x + 1, d.H))
        d.frame(f, delay)


def scan_vert(d: Display, old: Img, new: Img, delay: float) -> None:
    """Waagerechte Linie laeuft von oben nach unten."""
    for y in range(d.H + 1):
        f = blend(old, new, mask_from(d, [(0, 0, d.W, y)]))
        if y < d.H:
            f.paste(1, (0, y, d.W, y + 1))
        d.frame(f, delay)


# Parola kennt WIPE_CURSOR: gleiche Idee wie scan_horiz
wipe_cursor: Effect = scan_horiz


def blinds(d: Display, old: Img, new: Img, delay: float) -> None:
    """Jalousie: erst gerade, dann ungerade Zeilen."""
    order: List[int] = list(range(0, d.H, 2)) + list(range(1, d.H, 2))
    rects: List[Rect] = []
    for r in order:
        rects.append((0, r, d.W, r + 1))
        d.frame(blend(old, new, mask_from(d, rects)), delay * 4)


def mesh(d: Display, old: Img, new: Img, delay: float) -> None:
    """Gitter-Aufbau in vier Phasen."""
    done: Set[Tuple[int, int]] = set()
    for p in [(0, 0), (1, 1), (1, 0), (0, 1)]:
        done.add(p)
        m = Image.new("1", (d.W, d.H), 0)
        for x in range(d.W):
            for y in range(d.H):
                if (x % 2, y % 2) in done:
                    m.putpixel((x, y), 1)
        d.frame(blend(old, new, m), delay * 5)


def slice_(d: Display, old: Img, new: Img, delay: float) -> None:
    """Gerade Spalten fahren von oben, ungerade von unten ein."""
    for step in range(d.H, -1, -1):
        lo, ln = d.blank(), d.blank()
        for x in range(d.W):
            sgn = 1 if x % 2 == 0 else -1
            lo.paste(old.crop((x, 0, x + 1, d.H)), (x, sgn * (d.H - step)))
            ln.paste(new.crop((x, 0, x + 1, d.H)), (x, -sgn * step))
        d.frame(ImageChops.lighter(lo, ln), delay)


def push_left(d: Display, old: Img, new: Img, delay: float) -> None:
    """new schiebt old nach links raus."""
    for o in range(d.W + 1):
        f = d.blank()
        f.paste(old, (-o, 0))
        f.paste(new, (d.W - o, 0))
        d.frame(f, delay)


def push_right(d: Display, old: Img, new: Img, delay: float) -> None:
    for o in range(d.W + 1):
        f = d.blank()
        f.paste(old, (o, 0))
        f.paste(new, (o - d.W, 0))
        d.frame(f, delay)


def push_up(d: Display, old: Img, new: Img, delay: float) -> None:
    for o in range(d.H + 1):
        f = d.blank()
        f.paste(old, (0, -o))
        f.paste(new, (0, d.H - o))
        d.frame(f, delay * 3)


def push_down(d: Display, old: Img, new: Img, delay: float) -> None:
    for o in range(d.H + 1):
        f = d.blank()
        f.paste(old, (0, o))
        f.paste(new, (0, o - d.H))
        d.frame(f, delay * 3)


def dissolve(d: Display, old: Img, new: Img, delay: float,
             step: int = 6) -> None:
    """Pixel fuer Pixel zufaellig old durch new ersetzen."""
    px: List[Tuple[int, int]] = [
        (x, y) for x in range(d.W) for y in range(d.H)
    ]
    random.shuffle(px)
    f = old.copy()
    for i in range(0, len(px), step):
        for p in px[i:i + step]:
            f.putpixel(p, new.getpixel(p))
        d.frame(f, delay)


def fade(d: Display, old: Img, new: Img, delay: float) -> None:
    """Ueber die Helligkeit ausblenden, tauschen, einblenden."""
    top = d.contrast
    for c in range(top, -1, -1):
        d.device.contrast(c)
        d.wait(delay * 2)
    d.device.display(new)
    for c in range(0, top + 1):
        d.device.contrast(c)
        d.wait(delay * 2)


EFFECTS: Dict[str, Effect] = {
    "print": print_,
    "wipe": wipe,
    "wipe_rl": wipe_right_to_left,
    "wipe_up": wipe_up,
    "wipe_down": wipe_down,
    "wipe_cursor": wipe_cursor,
    "opening": opening,
    "closing": closing,
    "scan_horiz": scan_horiz,
    "scan_vert": scan_vert,
    "blinds": blinds,
    "mesh": mesh,
    "slice": slice_,
    "push_left": push_left,
    "push_right": push_right,
    "push_up": push_up,
    "push_down": push_down,
    "dissolve": dissolve,
    "fade": fade,
}


def run_effect(d: Display, name: str, old: Img, new: Img,
               delay: float = BASE_DELAY) -> None:
    if name == "random":
        name = random.choice(list(EFFECTS))
    EFFECTS[name](d, old, new, delay)


# ---------------------------------------------------------- Hilfsfunktionen ---
def scroll_text(d: Display, msg: str, delay: float = BASE_DELAY) -> None:
    """Klassisches Laufschrift-Scrollen, Text laeuft komplett durch."""
    img = d.render_wide(msg)
    for off in range(d.W, -img.width - 1, -1):
        f = d.blank()
        f.paste(img, (off, 0))
        d.frame(f, delay)


def display_text(d: Display, msg: str, enter: str = "wipe",
                 leave: Optional[str] = "wipe", pause: float = 1.0,
                 delay: float = BASE_DELAY,
                 current: Optional[Img] = None) -> Img:
    """Parola-aehnlich: Text mit Eintritts- und Austrittseffekt anzeigen.
    Gibt das zuletzt angezeigte Bild zurueck (leer, wenn leave gesetzt)."""
    cur = current if current is not None else d.blank()
    new = d.render(msg)
    run_effect(d, enter, cur, new, delay)
    time.sleep(pause)
    if leave:
        blank = d.blank()
        run_effect(d, leave, new, blank, delay)
        return blank
    return new


def display_sequence(d: Display, texts: Sequence[str], enter: str = "wipe",
                     change: Optional[str] = None,
                     leave: Optional[str] = None, pause: float = 1.0,
                     delay: float = BASE_DELAY,
                     current: Optional[Img] = None) -> Img:
    """Spielt eine Textfolge in getrennten Schritten ab:

        1. leer     -> Text 1          (Effekt `enter`)
        2. Text 1   -> Text 2          (Effekt `change`, je weiterer Text)
        3. letzter  -> leer            (Effekt `leave`)

    `change` und `leave` nutzen standardmaessig denselben Effekt wie `enter`.
    Mit zwei Texten sind es genau drei Schritte. Gibt das leere Bild zurueck.
    """
    if not texts:
        raise ValueError("mindestens ein Text noetig")
    change = change or enter
    leave = leave or enter
    cur = current if current is not None else d.blank()

    # Schritt 1: leer -> erster Text
    first = d.render(texts[0])
    run_effect(d, enter, cur, first, delay)
    time.sleep(pause)
    cur = first

    # Schritt 2 (und weitere): Text -> naechster Text
    for msg in texts[1:]:
        nxt = d.render(msg)
        run_effect(d, change, cur, nxt, delay)
        time.sleep(pause)
        cur = nxt

    # Letzter Schritt: Text -> leer
    blank = d.blank()
    run_effect(d, leave, cur, blank, delay)
    return blank


# --------------------------------------------------------------------- Demo ---
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cascaded", type=int, default=8)
    ap.add_argument("--orientation", type=int, default=-90)
    ap.add_argument("--rotate", type=int, default=0)
    ap.add_argument("--contrast", type=int, default=16)
    ap.add_argument("--delay", type=float, default=BASE_DELAY,
                    help="Basis-Pause pro Animationsschritt (Sekunden)")
    ap.add_argument("--speed", type=float, default=ANIMATION_SPEED,
                    help="Geschwindigkeit: 1.0 normal, 2.0 doppelt, 0.5 halb")
    ap.add_argument("--effects", nargs="*", default=None,
                    help="Liste der Effekte, Standard: alle")
    ap.add_argument("--font", choices=sorted(BITMAP_FONTS), default="cp437",
                    help="Eingebaute Bitmap-Schrift (Standard: cp437)")
    ap.add_argument("--ttf", default=None,
                    help="Pfad zu einer TTF-Datei (ersetzt --font)")
    ap.add_argument("--ttf-size", type=int, default=8)
    ap.add_argument("--ttf-y", "--font-y", dest="ttf_y", type=int, default=0,
                    help="Vertikaler Versatz der TTF/BDF-Schrift in Pixeln")
    ap.add_argument("--bdf", default=None,
                    help="Pfad zu einer BDF- oder PCF-Schrift, auch .gz "
                         "(ersetzt --font)")
    ap.add_argument("--text", default=None,
                    help="Erster Demotext statt der Effektnamen")
    ap.add_argument("--text2", default=None,
                    help="Zweiter Demotext (Standard: 'Abc 0123')")
    ap.add_argument("--skip-tall", action="store_true",
                    help="Beenden mit Code 3, wenn die BDF-Schrift hoeher "
                         "als das Display ist")
    ap.add_argument("--check-fonts", nargs="+", metavar="DATEI",
                    help="Schriftdateien pruefen und beenden (ohne Hardware). "
                         "Ausgabe: STATUS<TAB>HOEHE<TAB>PFAD")
    ap.add_argument("--max-height", type=int, default=8,
                    help="Maximale Schrifthoehe fuer --check-fonts")
    args = ap.parse_args()

    if args.check_fonts:
        for path in args.check_fonts:
            status, height = check_bitmap_font(path, args.max_height)
            print(f"{status}\t{height}\t{path}")
        return

    serial = spi(port=0, device=0, gpio=noop())
    device = max7219(serial, cascaded=args.cascaded,
                     block_orientation=args.orientation, rotate=args.rotate)
    try:
        d = Display(device, args.contrast, font_name=args.font,
                    ttf_path=args.ttf, ttf_size=args.ttf_size,
                    ttf_y=args.ttf_y, bdf_path=args.bdf,
                    speed=args.speed)
    except Exception as exc:  # defekte oder nicht lesbare Schriftdatei
        print(f"Schrift konnte nicht geladen werden: {args.bdf}: {exc}",
              file=sys.stderr)
        sys.exit(4)

    if args.bdf:
        print(f"Schrift: {args.bdf} ({d.bdf_height} px hoch, "
              f"Display: {d.H} px)", file=sys.stderr)
        if d.bdf_height > d.H:
            print("  Warnung: Schrift ist hoeher als das Display.",
                  file=sys.stderr)
            if args.skip_tall:
                sys.exit(3)

    names: List[str] = args.effects or list(EFFECTS)
    try:
        while True:
            # Pro Effekt drei getrennte Schritte:
            #   leer -> Text 1,  Text 1 -> Text 2,  Text 2 -> leer
            for name in names:
                display_sequence(
                    d, [args.text or name, args.text2 or "Abc 0123"],
                    enter=name, pause=1.0, delay=args.delay)

            scroll_text(d, args.text or "Luma LED Matrix Effects", args.delay)
    except KeyboardInterrupt:
        pass
    finally:
        device.contrast(args.contrast)
        device.clear()


if __name__ == "__main__":
    main()
