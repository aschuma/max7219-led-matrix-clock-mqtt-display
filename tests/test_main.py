import random
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from PIL import Image

import clock as main
from ledfx import ICONS
from ledfx.effects import EFFECT_INFO, EFFECTS
from ledfx.recording import FakeClock, RecordingDevice
from ledfx.render import LEFT, TextRenderer

CLOCK, INFO, ClockDisplay = main.CLOCK, main.INFO, main.ClockDisplay
clock_cells, clock_text = main.clock_cells, main.clock_text

THURSDAY = datetime(2026, 12, 31, 12, 0, 0)
SATURDAY = datetime(2027, 1, 2, 12, 0, 0)
SHORT, LONG = "Temp 22.5°C", "Kitchen temperature 21.5°C"


@pytest.fixture(autouse=True)
def unregister_digit_change():
    yield
    EFFECT_INFO.pop(main.DIGIT_CHANGE, None)
    EFFECTS.pop(main.DIGIT_CHANGE, None)


def make(start, messages=()):
    clock = FakeClock()
    device = RecordingDevice(clock=clock)
    provider = SimpleNamespace(messages=lambda: list(messages))
    display = ClockDisplay(device, provider, clock=clock,
                           now=lambda: start + timedelta(seconds=clock.now))
    return display, device, clock


def run(display, clock, until, watch=lambda: None):
    """Tick until `until` (seconds, or a condition); watch() after each."""
    stop = until if callable(until) else lambda: clock.now >= until
    while not stop():
        display.tick()
        watch()
        clock.sleep(max(0.001, display.next_deadline() - clock.now))


def lit(image):
    return sum(image.histogram()[1:])


def info_text(display, text):
    return display.animator.zone(INFO).renderer.render(text, LEFT)


def cells_of(display, colon=False):
    """Rectangles of the four digits, or of the colon."""
    zone = display.animator.zone(CLOCK)
    cells = [(a, 0, b, 8) for a, b in clock_cells(zone.renderer)]
    return cells[2] if colon else cells[:2] + cells[3:]


def test_leading_zero_is_dark_and_no_digit_moves():
    images = []
    for hour in (9, 19):
        display, _, _ = make(THURSDAY.replace(hour=hour, minute=5, second=20))
        display.tick()
        images.append(display.animator.zone(CLOCK).image)
    nine, nineteen = images
    cells = cells_of(display)
    assert nine.crop(cells[0]).getbbox() is None
    assert nineteen.crop(cells[0]).getbbox() is not None
    rest = (cells[1][0], 0, 40, 8)           # "9:05" in both
    assert nine.crop(rest).tobytes() == nineteen.crop(rest).tobytes()


def test_new_minute_scrolls_every_changed_digit_down_at_once():
    display, device, clock = make(THURSDAY.replace(hour=19, minute=59,
                                                   second=59,
                                                   microsecond=400_000))
    run(display, clock, 1.4)
    cells = cells_of(display)
    zone = display.animator.zone(CLOCK)
    old = zone.renderer.render(clock_text("19:59"), LEFT)
    new = zone.renderer.render(clock_text("20:00"), LEFT)

    def scrolled(cell, row):
        """The digit after `row` rows, cut out of new above old."""
        strip = Image.new("1", (cell[2] - cell[0], 16))
        strip.paste(new.crop(cell), (0, 0))
        strip.paste(old.crop(cell), (0, 8))
        return strip.crop((0, 8 - row, strip.width, 16 - row)).tobytes()

    seen = []
    for image in device.images:
        row = next(r for r in range(9) if all(
            image.crop(cell).tobytes() == scrolled(cell, r)
            for cell in cells))
        if row not in seen:
            seen.append(row)
    assert seen == list(range(9))
    assert zone.image.tobytes() == new.tobytes()


def test_new_minute_leaves_unchanged_digits_alone():
    display, device, clock = make(THURSDAY.replace(minute=39, second=59,
                                                   microsecond=400_000))
    run(display, clock, 1.4)
    hours, hour_units, _, _ = cells_of(display)
    kept = (hours[0], 0, hour_units[2], 8)   # "12"
    assert len({image.crop(kept).tobytes() for image in device.images}) == 1


def rows(image, top, bottom):
    return image.crop((0, top, 64, bottom)).tobytes()


def test_short_readings_replace_the_clock_at_second_10():
    display, device, clock = make(
        THURSDAY.replace(second=9, microsecond=500_000), [SHORT, "45%", LONG])
    display.tick()
    before = device.images[-1]
    run(display, clock, lambda: display._takeover is not None)
    zone = display._takeover.zone(0)
    played = [zone.message] + list(zone.queue)
    assert [(m.text, m.effect_in, m.effect_out) for m in played] == [
        (SHORT, "wipe_cursor_down", None), ("45%", "wipe_cursor_down", None)]
    # one sweep from the clock to the first reading, top row first
    assert lit(device.images[-1].crop((0, 0, 64, 1))) == 64
    assert rows(device.images[-1], 1, 8) == rows(before, 1, 8)

    run(display, clock, lambda: display._takeover is None)
    # and one from the last reading back to clock and date, the same way
    reading = display._text_font.render("45%")
    assert lit(device.images[-1].crop((0, 0, 64, 1))) == 64
    assert rows(device.images[-1], 1, 8) == rows(reading, 1, 8)
    assert {z.message.effect_in for z in display.animator.zones} == {
        "wipe_cursor_down"}
    run(display, clock, clock.now + 0.45)
    assert device.images[-1].crop((40, 0, 64, 8)).tobytes() == \
        info_text(display, "31 DEZ").tobytes()
    for cell in cells_of(display):
        assert device.images[-1].crop(cell).tobytes() == \
            before.crop(cell).tobytes()


def test_long_readings_scroll_through_the_emptied_display_at_second_40():
    display, device, clock = make(
        THURSDAY.replace(second=39, microsecond=500_000), [SHORT, LONG])
    display.tick()
    before = device.images[-1]
    run(display, clock, lambda: display._takeover is not None)
    # a cursor wipes clock and weekday away, top row first
    scroll = display._takeover.zone(0)
    assert (scroll.message.text, scroll.message.effect_in) == (
        "", "wipe_cursor_down")
    assert [m.text for m in scroll.queue] == [LONG]
    assert lit(device.images[-1].crop((0, 0, 64, 1))) == 64
    assert rows(device.images[-1], 1, 8) == rows(before, 1, 8)
    # the reading scrolls through the empty display
    run(display, clock, lambda: scroll.message.text == LONG)
    assert device.images[-2].getbbox() is None
    assert scroll.message.overflow == "scroll"

    run(display, clock, lambda: display._takeover is None)
    assert device.images[-2].getbbox() is None       # the text has left
    assert lit(device.images[-1].crop((0, 0, 64, 1))) == 64
    assert device.images[-1].crop((0, 1, 64, 8)).getbbox() is None


def test_second_40_plays_short_readings_when_no_long_one_is_cached():
    display, _, clock = make(THURSDAY.replace(second=39, microsecond=500_000),
                             [SHORT])
    run(display, clock, 1)
    assert display._takeover.zone(0).message.text == SHORT


def test_weekday_and_date_use_the_tiny_font():
    display, _, _ = make(THURSDAY.replace(second=20))
    display.tick()
    tiny = TextRenderer(24, 8, font_name="tiny").render("DO 31", LEFT)
    assert display.animator.zone(INFO).image.tobytes() == tiny.tobytes()


def test_weekday_and_date_look_the_same_on_weekends():
    display, device, clock = make(SATURDAY.replace(second=30), [SHORT])
    display.tick()
    assert device.images[-1].crop((40, 0, 64, 8)).tobytes() == \
        info_text(display, "SA 2").tobytes()

    run(display, clock, 13)          # the replay at :40 has come and gone
    assert device.images[-1].crop((40, 0, 64, 8)).tobytes() == \
        info_text(display, "2 JAN").tobytes()


def test_weekday_stays_when_a_slot_has_nothing_to_show():
    display, device, clock = make(
        THURSDAY.replace(second=9, microsecond=500_000), [LONG])
    display.tick()
    weekday = device.images[-1].crop((40, 0, 64, 8)).tobytes()
    run(display, clock, 25, lambda: device.images[-1].crop(
        (40, 0, 64, 8)).tobytes() == weekday or pytest.fail("changed"))


def test_weekday_follows_the_day_without_readings():
    display, device, clock = make(THURSDAY.replace(hour=23, minute=59,
                                                   second=50))
    run(display, clock, 21)                  # past the slot at 00:00:10
    assert device.images[-1].crop((40, 0, 64, 8)).tobytes() == \
        info_text(display, "FR 1").tobytes()


def test_sweep_back_to_the_weekday_starts_from_the_reading():
    display, device, clock = make(
        SATURDAY.replace(second=39, microsecond=500_000), [SHORT])
    display._show_date = True                # the replay returns to "SA"
    run(display, clock, lambda: display._takeover is not None)
    run(display, clock, lambda: display._takeover is None)
    reading = display._text_font.render(SHORT)
    assert rows(device.images[-1], 1, 8) == rows(reading, 1, 8)


@pytest.mark.parametrize("name", sorted(
    set(EFFECTS) - {"no_effect", "slice"}) + ["random"])
def test_any_effect_can_be_set_for_transitions_and_digits(name, monkeypatch):
    random.seed(0)       # "random" must not pick the slow "slice" here
    monkeypatch.setattr(main, "TRANSITION_EFFECT", name)
    monkeypatch.setattr(main, "DIGIT_EFFECT", name)
    display, device, clock = make(THURSDAY.replace(second=5), [SHORT])
    run(display, clock, 75)                  # a replay and a new minute
    reading = display._text_font.render(SHORT).tobytes()
    assert reading in [image.tobytes() for image in device.images]
    zone = display.animator.zone(CLOCK)
    expected = zone.renderer.render(clock_text("12:01"), LEFT)
    for cell in cells_of(display):
        assert zone.image.crop(cell).tobytes() == \
            expected.crop(cell).tobytes()


@pytest.mark.parametrize("setting", ["TRANSITION_EFFECT", "DIGIT_EFFECT"])
def test_unknown_effect_fails_at_the_start(setting, monkeypatch):
    monkeypatch.setattr(main, setting, "wipe_dwon")
    with pytest.raises(KeyError, match="wipe_dwon"):
        make(THURSDAY)


@pytest.mark.parametrize("font", ["cp437", "lcd", "sinclair", "speccy",
                                  "tiny"])
def test_clock_fonts(font, monkeypatch):
    monkeypatch.setattr(main, "CLOCK_FONT", font)
    display, _, _ = make(THURSDAY.replace(second=20))
    display.tick()
    image = display.animator.zone(CLOCK).image
    assert all(image.crop(cell).getbbox() for cell in cells_of(display))


@pytest.mark.parametrize("token", sorted(set(ICONS) - {"°"}))
def test_readings_show_icons(token):
    display, device, clock = make(THURSDAY.replace(second=9), [token + " 21"])
    plain = TextRenderer(64, 8, font_name=main.TEXT_FONT)
    plain.add_char(token, ICONS[token])
    run(display, clock, 5)
    assert plain.render(token + " 21").tobytes() in [
        image.tobytes() for image in device.images]


@pytest.mark.parametrize("font", ["tiny", "lcd", "sinclair", "speccy"])
def test_degree_sign_is_an_icon_if_the_font_has_none(font, monkeypatch):
    monkeypatch.setattr(main, "TEXT_FONT", font)
    display, _, _ = make(THURSDAY)
    plain = TextRenderer(64, 8, font_name=font)
    plain.add_char("°", ICONS["°"])
    assert display._text_font.render("21°").tobytes() == \
        plain.render("21°").tobytes()


@pytest.mark.parametrize("font", ["sysfont", "extascii", "cp437"])
def test_degree_sign_is_the_one_of_the_font(font, monkeypatch):
    monkeypatch.setattr(main, "TEXT_FONT", font)
    display, _, _ = make(THURSDAY)
    plain = TextRenderer(64, 8, font_name=font)
    assert display._text_font.render("21°").tobytes() == \
        plain.render("21°").tobytes()


@pytest.mark.parametrize("text", [
    "{temp} 21.5°C", "{temp}{range} 12-24°C", "{dust} PM10 18",
    "{train} S1 14:32", "{soccer} BVB 2:1", "{school} 3. Std frei",
    "{pi} 3.14159"])
def test_icon_examples_of_the_readme_fit(text):
    display, _, _ = make(THURSDAY)
    assert display._text_font.layout(text).fits


def test_clock_position_in_its_zone():
    display, _, _ = make(THURSDAY.replace(hour=20, second=20))
    display.tick()
    left, _, right, _ = display.animator.zone(CLOCK).image.getbbox()
    assert (left, 40 - right) == (2, 6)


def test_cells_are_where_the_digits_and_the_colon_are_drawn():
    display, _, _ = make(THURSDAY.replace(hour=20, minute=0, second=20))
    display.tick()
    image = display.animator.zone(CLOCK).image
    cells = clock_cells(display.animator.zone(CLOCK).renderer)
    # "2" at the right of its cell; ":"; "0", 7 columns wide, fills its own
    assert [image.crop((a, 0, b, 8)).getbbox()[2] for a, b in cells] == [
        6, 7, 1, 7, 7]
    assert image.crop((cells[3][0], 0, cells[3][0] + 1, 8)).getbbox()


def test_colon_has_one_blank_column_on_either_side():
    for minute in (0, 15):                   # digits of 7 and of 6 columns
        display, _, _ = make(THURSDAY.replace(hour=20, minute=minute,
                                              second=20))
        display.tick()
        image = display.animator.zone(CLOCK).image
        lit_columns = [lit(image.crop((x, 0, x + 1, 8))) > 0
                       for x in range(15, 20)]
        assert lit_columns == [True, False, True, False, True]


def test_colon_blinks_while_the_clock_text_stays():
    display, device, clock = make(THURSDAY.replace(second=20))
    texts = set()
    run(display, clock, 3.2,
        lambda: texts.add(display.animator.zone(CLOCK).text.image.tobytes()))
    colon = cells_of(display, colon=True)
    assert [(round(t, 3), lit(image.crop(colon)) > 0)
            for t, image, _ in device.frames] == [
        (0, True), (1, False), (2, True), (3, False)]
    assert len(texts) == 1


def test_new_minute_is_not_missed_when_asked_just_before_it():
    times = iter([THURSDAY,
                  THURSDAY.replace(second=30),
                  THURSDAY.replace(second=59, microsecond=999_990)])
    source = main.ClockText(lambda: next(times))
    assert source() is not None
    assert source() is None
    assert source.next_delay() < 0.001       # not a minute later
