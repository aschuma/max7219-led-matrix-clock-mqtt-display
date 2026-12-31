# Plan: porting the remaining MD_Parola features to luma

This plan covers the Parola features still missing from `led_effects.py` and `led_effects2.py`. It was checked against the C++ sources in `_parola/MD_Parola/src`.

Effort: **S** = a few hours, **M** = about a day, **L** = several days.

## Decisions

| Topic | Decision |
|---|---|
| A message arrives while an animation is running | It **waits in a queue** and never interrupts |
| Zone granularity | **Whole modules only** (Parola-compatible) |
| Hardware | **Always 64×8 for now** (8 MAX7219 modules in one row) |
| Fade inside a zone | **Dither only**; the real contrast fade is used only when one zone covers the whole display |

The deployed service now uses modules 0–4 for the clock and modules 5–7 for
live MQTT readings and periodic recaps. The service and the demo use the same
non-blocking animator.

## Order and dependencies

```
Phase 0 ─► Phase 1 ─► Phase 2 ─┬─► Phase 9 (playlist, MQTT)
                               │
Phase 3 ───────────────────────┼─► Phase 8 (open/close cursor, scan and sprite need text limits)
Phase 4 (independent, after 2) │
Phase 5 (independent)          │
Phase 7 ─► Phase 8a/b ─────────┘
Phase 6 (after 1 + 3)
```

Suggested order: **0 → 7 → 1 → 2 → 3 → 4 → 9 → 5 → 8 → 6**.

---

## Phase 0: Foundation

> **Status: done (2026-12-30).** Package `ledfx/` (fonts, render, display, timing, effects/, sequences, recording, demo); `led_effects.py`/`led_effects2.py` are wrappers. Effects only talk to a `Surface` (`show`, `frame`, `wait`, `set_contrast`), never to the device. 315 tests in `tests/`, including a regression test: every effect produces pixel-identical frames to the original `led_effects.py` (`tests/data/golden_digests.json`).
> Deviations from the plan below: no `luma.emulator` (would need pygame); instead `ledfx.recording` has its own `RecordingDevice` + `FakeClock` + GIF export (`python -m ledfx.demo --record out/`), which also runs instantly and keeps the real frame timings. Effects are not yet tested to start with `old` (not true for e.g. dissolve and print); they are tested to end with `new`, at widths 64, 24 and 8.

**Why:** `led_effects.py` and `led_effects2.py` share about 95% of their code. Every later step would otherwise have to be done twice, and nothing can be tested without the hardware.

1. **Merge the two files into one package**, for example `ledfx/`:
   - `fonts.py`: the built-in fonts, BDF/PCF loading, `check_bitmap_font`, the umlaut transliteration
   - `render.py`: text to image (today's `Display._draw`, `render`, `render_wide`)
   - `effects/`: one module per effect family (wipe, scan, open/close, scroll, misc, sprite, grow, diag)
   - `engine.py`: zones and the animator (Phases 1 and 2)
   - `demo.py`: the CLI and demo loop (today's `main()`)
   - Keep `led_effects.py` as a thin wrapper that re-exports the old API, so existing callers keep working.
2. **Separate the drawing surface from the hardware.** Today, effects read `d.W`/`d.H` and call `d.frame()`, which ties them to the whole display. Add a small `Canvas(width, height)` that effects draw on. Zones need this.
3. **Testing without hardware:**
   - Use luma's `dummy` device for unit tests, recording every frame.
   - Use `luma.emulator` (`gifanim` or `pygame`) on the Mac for visual checks. Add a `--emulator gif` demo flag that exports one GIF per effect.
   - Basic test for every effect: the first frame equals `old`, the last frame equals `new`, there is at least one frame, and the image size never changes.
4. **Fix the timing drift:** schedule frames against deadlines using `time.monotonic()` instead of `sleep(delay)` after each frame. Parola does the same: it saves `_lastRunTime` *before* rendering a frame.

**Effort:** M. **Risk:** low.

---

## Phase 1: Non-blocking animation engine

> **Status: done (2026-12-30).** Effects are generators of `Step(image, delay, contrast)` and never draw or sleep themselves. `Display.play()` runs them blocking; `ledfx/engine.py` has `Message`, `Zone` (state machine `IDLE → IN → PAUSE → OUT`, first-in-first-out queue, max 10, drops the oldest waiting message, optional `drop_duplicates`) and `Animator` (`post()` thread-safe, `tick()` never sleeps and sends the display once per tick, `next_deadline()`, `wait_for_work()`, `run_until_done()`). `display_text`/`display_sequence` now run on the engine; frames and timing are unchanged (tested against the old implementation). Old wrappers keep blocking effect functions via `blocking()`.
> **Changed later (review):** `next_deadline()` also counts idle text sources (a clock zone wakes the loop at the next second), so it is no longer `None` while a source is installed; `run_until_done()` ignores sources.
> Notes: for now the Animator has exactly one zone covering the display (zones come in phase 2). `post()` validates effect names, so typos fail at once instead of in the loop. `scroll_text` stays a blocking marquee (`marquee()` steps); long text in messages is phase 3.

**Goal:** Parola's `displayAnimate()` model. One loop calls `animator.tick()` as often as it can. The call returns at once and moves an animation forward only when its next frame is due. The clock keeps updating and MQTT messages can arrive while an animation runs.

1. **Turn effects into generators.** Instead of calling `d.frame()` themselves, effects yield frames:
   ```
   Effect = Callable[[Canvas, Img old, Img new], Iterator[Tuple[Img, float]]]
   #                                        frame ─┘     └─ delay multiplier
   ```
   The existing `delay * 3`, `delay * 4` and so on become the multiplier. This conversion is mechanical for all 19 current effects.
2. **Fade** changes contrast, not pixels. It yields a special frame object (`ContrastStep(level)`), and the engine applies it. Inside a zone, the dither fallback is used instead (see Phase 2).
3. **Per-zone state machine**, mirroring Parola's `_fsmState`: `IDLE → IN → PAUSE → OUT → END`, plus a `CHANGE` path for `old → new` transitions. Each zone stores: the active generator, `next_due` (monotonic time), `speed_in`, `speed_out`, `pause`, `suspended`.
4. **Message queue per zone (decision: wait in the queue):**
   - A message that arrives during an animation goes to the end of the zone's first-in-first-out queue. It never interrupts.
   - The next message starts only after the current one has finished completely: entry effect, pause, exit effect, END.
   - Maximum queue length per zone, for example 10. When it's full, drop the **oldest** waiting message and log a warning.
   - Optional: drop a message if it is identical to the last one in the queue.
   - When the queue is empty, the zone shows its idle content (for example the clock) or stays blank.
5. **`Animator.tick()`:**
   - For each zone that is due, advance its generator by one frame.
   - If any zone changed, assemble the full image and call `device.display()` **once**. This matches Parola's `update(OFF)` … `update(ON)` batching and avoids tearing between zones.
   - Return `True` when all zones are at END.
   - Also provide `next_deadline()`, so the main loop can sleep exactly until the next frame instead of busy-waiting.
6. **Thread safety for MQTT:** paho's `loop_start()` runs callbacks in its own thread. Callbacks only put messages on a `queue.Queue`, and the main loop moves them into the zone queues before each `tick()`. Only the main thread touches the display.
7. **Keep the blocking API:** `run_effect()`, `display_text()`, `display_sequence()` and `scroll_text()` become small wrappers that call `tick()` until done.

**Tests:** using a fake clock (inject `now()`), the frame sequence must be identical to the blocking version; two zones must run with independent timing; queue order and the overflow rule must hold.

**Effort:** L. **Risk:** medium, because every effect has to be touched.

---

## Phase 2: Zones

> **Status: done (2026-12-30).** `Animator(device, zones=[(0, 4), (5, 7)])` or Parola-style `begin(n)` + `set_zone(z, start, end)` on whole modules, with range and overlap checks (a running zone can't be moved). Each zone has its own queue, font (`set_font`), speed (`set_speed`) and timing; all zones go out in one display update per tick (zones due within 1 ms share a tick). Control: `zone_done`, `clear`, `reset`, `suspend` (suspended time doesn't count towards a pause), `synch_zone_start`, and `display_zone_text` (queues instead of replacing). `fade` changes the device brightness only in a zone that covers the whole display; otherwise it dithers (4×4 Bayer, 16 levels). Demo: `python -m ledfx.demo --mode zones`.
> **Changed later (review):** `display_zone_text(z, text, align, delay, pause, effect_in, effect_out)` has Parola's argument order; `delay` (Parola's speed) and `pause` are seconds.
> Not done here: per-zone invert/flip (phase 4), character spacing (phase 5), separate in/out speeds (phase 9).

**Goal:** split the matrix into independent areas, as with Parola's `setZone` and `displayZoneText`. Example: modules 0–4 (40 px) show the clock, modules 5–7 (24 px) show MQTT messages.

1. **API using whole modules:** `begin(num_zones)` and `set_zone(z, module_start, module_end)` with modules 0–7. Internally, `x0 = start * 8` and `x1 = (end + 1) * 8`, always at full height (8 px). By default one zone covers all 8 modules.
2. **Validation:** modules must be in the range 0–7, start ≤ end, and zones must not overlap.
3. **Per-zone settings:** font, alignment, `speed_in`, `speed_out`, pause, effect in/out, invert, flip, character spacing, scroll spacing.
4. **`display_zone_text(z, text, align, speed, pause, effect_in, effect_out)`**: the same signature as Parola, so Parola sketches translate one to one.
5. **Assembling the frame:** each zone renders onto its own canvas, and the animator pastes the canvases into the full 64×8 frame.
6. **Control per zone:** `zone_done(z)` / `all_done()`, `clear(z)`, `reset(z)`, `suspend(z)`, `synch_zone_start()`.
7. **Fade inside a zone (decision: dither only):**
   - **One zone covers the whole display:** the real contrast fade, as today.
   - **Otherwise:** a dithered fade using a 4×4 Bayer matrix. That gives 16 steps out, swap the image, 16 steps in, with each step showing `pixel AND (bayer < level)`.
   - No per-chip intensity tricks over raw SPI.

**Tests:** two zones with different speeds; no pixel from one zone ever appears in the other; overlapping or out-of-range zones are rejected.

**Effort:** M. **Depends on:** Phases 0 and 1.

---

## Phase 3: Alignment and long text

> **Status: done (2026-12-30).** `TextRenderer.layout(text, align)` returns `RenderedText(image, extent, width)`; `render(text, align)` and `Display.render(text, align)` take `"left"`, `"center"` (default, unchanged pixels) or `"right"`. Too-long text is cut like Parola (LEFT keeps the start, RIGHT the end, CENTER the middle). In the engine: `Message(align=…, overflow="clip"|"scroll")`, per-zone `set_alignment()`, and `get_text_extent(z)` in display columns. `overflow="scroll"` replaces `effect_in` with a scroll from the right until the text's end is visible (the last frame equals the right-aligned text), then pause and `effect_out`; short text still uses `effect_in`.
> Effects that need text limits later (opening/closing cursor, scan, sprite) can take them from the images' bounding boxes, so the effect signature stays `(canvas, old, new, delay)`.

1. Change `render(msg)` to `render(msg, align) -> RenderedText(image, limit_left, limit_right)`, with `align` being `LEFT`, `CENTER` or `RIGHT`. The text limits are Parola's `_limitLeft`/`_limitRight`, the columns the text actually occupies. Opening, closing, scanning and sprite effects use them; for example, `effectOpen` opens from the middle of the *text*, not the middle of the display.
2. **Text wider than the zone:**
   - LEFT: show the start of the text and cut off the right side.
   - RIGHT: show the end of the text and cut off the left side.
   - CENTER: cut off both sides equally (as today).
   - Optional, not in Parola: an `overflow="scroll"` setting that automatically switches to scroll-left when the text doesn't fit.
3. Add `get_text_extent(z)`.
4. The default stays CENTER for backward compatibility; Parola's default is LEFT. Document the difference.

**Effort:** S.

---

## Phase 4: Flip and invert

> **Status: done (2026-12-30).** `ledfx/transform.py` (`ZoneLook`, `FLIP_UD`, `FLIP_LR`) is applied to each zone's finished frame when the display image is assembled, so every effect works flipped, mirrored and inverted (tested for all effects). Engine: `set_invert`/`get_invert`, `set_zone_effect`/`get_zone_effect`; a change redraws the zone at the next tick even without a message. The blocking `Display` has the same `look` (also used by `display_text`/`display_sequence`). Demo flags: `--invert`, `--flip-ud`, `--flip-lr`.

Apply these as a final step per zone, after the effect has produced its frame:

- `FLIP_UD`: `ImageOps.flip`
- `FLIP_LR`: `ImageOps.mirror`
- invert: `ImageChops.invert`

This gives exactly the same result as Parola's `_inverted`: light bars automatically become dark bars, and the background becomes lit.

- Parola says FLIP_LR doesn't work with SLICE or SCROLL_LEFT/RIGHT. With this approach it does work; the movement is simply mirrored.
- FLIP_UD plus FLIP_LR together give a 180° rotation. The alternative for the whole display is luma's `rotate=2`.
- A fade of an inverted zone fades the lit background. That is correct; just document it.

**Effort:** S.

---

## Phase 5: Custom characters, spacing and Parola fonts

> **Status: done (2026-12-30).** `TextRenderer` splits text into runs of plain text and custom glyphs (single characters or tokens such as `{sun}`; the longest key wins), so `add_char`/`del_char` work with luma, Parola, BDF/PCF and TTF fonts. Custom characters are per zone (`Animator.add_char(char, glyph, z=None)`, `add_chars`, `del_char`; `set_font` keeps them). `glyphs.ICONS` (drawn with `from_art`) has the degree sign, arrows, weather, WiFi, MQTT, a bell and a heart. `char_spacing` (luma fonts: trimmed glyphs, which matches luma's output at spacing 1, checked against the old path; Parola fonts: glyphs as they are; PIL fonts: spacing - 1 added to each advance). `scroll_spacing` applies to `overflow="scroll"`: the text starts N columns after the end of the previous text, so a repeated long message runs like a ticker. `fonts.parse_parola_font`/`load_parola_fonts` read header versions 0/1/2 from C/C++ sources; fonts over 8 px are rejected. Three Parola fonts are bundled since 2026-12-31 in `ledfx/parola_fonts.py`, keyed by Unicode (`sysfont`, `extascii`, `numeric7seg`; usable by name in `set_font`/`--font`); any other font table is loaded from its file. Demo: `--parola-font FILE[:NAME]`, `--char-spacing`, `--icons`.
> **Added later (leftovers):** a backslash before a registered key shows the key itself (`"\\{sun}"` → `{sun}`); a backslash before anything else is an ordinary character.
> Also fixed: with luma fonts other than cp437, text with umlauts was cut off at the end (the image width was computed before "ä" became "ae").

### 5a. Custom characters (`addChar`/`delChar`)
1. Add a glyph registry: `add_char(code, columns)`. `columns` uses the Parola format: width followed by the column bytes, **bit 0 = top row** (check this on the hardware).
2. Characters are addressed by Unicode code point: real characters (`°`, `€`) or private-use code points (`\uE000`…) for icons. Optionally support tokens like `{sun}` in MQTT text.
3. The renderer splits the text into runs of normal-font text and custom glyphs and joins them. This works with all font backends (luma legacy, BDF/PCF, TTF).
4. Ship a starter set: degree sign, arrows, weather icons, WiFi and MQTT status, a bell.

### 5b. Character and scroll spacing
- `char_spacing`: a custom proportional renderer for the legacy fonts (trim the empty columns of each glyph, then add N blank columns). For PIL fonts, draw character by character with `getlength()` plus the spacing.
- `scroll_spacing`: the number of blank columns before scrolling text repeats.

### 5c. Reading Parola / MD_MAX72XX font tables
1. Write a parser for the `MD_MAX72xx_font.cpp` format: a header (`'F'`, version, first character, last character, height), then for each character its width followed by its column bytes.
2. Read it straight from `.h`/`.cpp` files (a regex over the `0x..` literals), or convert it once into a `.py` or `.json` file.
3. This makes the Parola system font and every font made with the Font Builder (`_parola/MD_MAX72XX/Font Builder`) usable.
4. **Only single-height fonts** (8 px). Fonts taller than 8 px are rejected, not cut off. Double-height fonts are out of scope.

**Effort:** 5a M, 5b S, 5c M.

---

## Phase 6: Sprite effect (`PA_SPRITE`)

> **Status: done (2026-12-30).** `ledfx/sprites.py`: `Sprite(data, width, frames)` (Parola's format; `from_data`, `from_art`), `load_sprites(path)` reads tables declared as `name[F_X * W_X]` from the example sketches (sizes from `const`/`#define`), and `SPRITES` has three sprites of our own (arrow, chevrons, walker); Parola's tables are not bundled (LGPL, untracked `_parola/`). Effect `sprite` (`effects/parola.py`, `sprite_in`/`sprite_out`), not picked by "random". Sprites per zone (`Animator.set_sprite_data(z, in, out=None)`), per message (`Message.sprite_in/sprite_out`) and on `Display` (`set_sprite_data`, also used by `display_text`). Demo: `--sprite NAME|FILE:NAME`.
> **Correction to the description below:** MD_MAX72XX has column 0 on the right, so on the display the sprite **enters from the left** and moves right (the text appears behind it, ahead is cleared), and **exits from the right** moving left (the text behind it is wiped). Column 0 of the data is always the leading edge, which is why one table faces forwards both ways. Without sprite data the entry prints the text and the exit blanks it (Parola ends the effect at once).

**Data format:** the same as Parola, so the sprite tables from the examples (`Parola_Sprites_*`: Pac-Man, ghost, rocket, fireball, heart, …) can be copied directly. The call is `set_sprite_data(in_data, in_width, in_frames, out_data, out_width, out_frames)`, where `data` holds `frames × width` column bytes. Add a loader that reads the C array straight out of the `.ino` files.

**Behaviour, from `MD_Parola_Sprite.cpp`:**
- **In:** the sprite starts at the right edge (`ZONE_END + 1`) and moves left one column per frame. The text is already visible to its right; columns to its left are cleared. Each tick advances the sprite's animation frame (`_posOffset` wraps at `frames`). The effect ends when the sprite has left the zone on the left (`start - width - 1`).
- **Out:** the sprite enters from the left and moves right, **drawn mirrored** (`_nextPos - i`). It "eats" the text: everything to its left is cleared. The effect ends when it has left the zone on the right.
- If there is no sprite data, the effect ends immediately.

**Implementation:** turn each frame into a `width × 8` image once, in advance; one byte maps to the 8 rows one to one. Sprite data is stored per zone, so each message can use its own sprite.

**Effort:** M.

---

## Phase 7: Fix the naming mix-up

> **Status: done (2026-12-30).** Effects now use Parola names where a Parola counterpart exists: `mesh`, `blinds`, `dissolve`, `random_dots`, `scroll_left/right/up/down`, `wipe_cursor`, plus `wipe_cursor_down`, `checker` and `interlace` (no Parola counterpart). `dissolve` and `blinds` are new implementations of Parola's effects. Old names `push_*`, `slice`, `scan_horiz` and `scan_vert` are aliases in `ALIASES` that log a warning once; old Python names (`slice_`, `push_left`, …) still import.
> Deviation from the table below: `mesh`, `dissolve` and `blinds` are now Parola effects, so these three **old names changed meaning** instead of becoming aliases (an alias can't share a name with a new effect). The app itself didn't use effect names yet. `scan_vert` was treated like `scan_horiz`: the current effect is now `wipe_cursor_down`, and `scan_vert` points to it until phase 8.

Effect names may already appear in MQTT messages or configs, so use an **alias table** instead of renaming outright.

| Today | Actually is | New name | Then |
|---|---|---|---|
| `slice` (columns move up and down alternately) | Parola MESH | `mesh` | New real `slice` in Phase 8 |
| `mesh` (4-phase checkerboard) | similar to Parola DISSOLVE | `checker` (extra effect) | New real `dissolve`: 2 steps, checkerboard `0xAA`/`0x55` OR'd over the old image, then the new image with the opposite pattern, then clean |
| `dissolve` (random pixels) | Parola RANDOM | `random_dots` (`random` already picks a random effect) | — |
| `blinds` (horizontal interlace) | not Parola | `interlace` | New real `blinds`: columns with `i % 4 < n` lit for n = 1…4, then opening (n = 4…1) onto the new text |
| `scan_horiz` (same as `wipe_cursor`) | duplicate | alias of `wipe_cursor` until Phase 8 | Real `scan_horiz` in Phase 8 |
| `push_left` / `right` / `up` / `down` | Parola SCROLL_* | `scroll_left` / … | `push_*` stay as aliases |

Steps: an `ALIASES` dict in `run_effect`; log a deprecation warning once per old name; update the README and the demo.

**Effort:** S.

---

## Phase 8: Missing effects and entry/exit asymmetry

> **Status: done (2026-12-30).** `effects/parola.py` ports PA_SCAN_HORIZ(X), PA_SCAN_VERT(X), PA_GROW_UP/DOWN, the four diagonal scrolls, PA_OPENING/CLOSING_CURSOR, PA_SLICE and PA_NO_EFFECT, each with its own entry and exit (`<name>_in`/`<name>_out`), converted from Parola's right-to-left column numbering. `EFFECT_INFO` (`EffectInfo`: enter, exit, category, uses_contrast, in_random, description) is the registry; the engine runs `exit` for `effect_out`; `EFFECTS[name]` stays one function (`two_way` picks the exit when old shows something and new is blank); `get_effect(name, exiting)` and `run_effect(..., exiting=)` choose explicitly. "random" never picks `no_effect`.
> Differences from Parola: text limits come from the lit columns of the text (bounding box) instead of `_limitLeft/_limitRight`; scans always run left to right (Parola reverses them for PA_RIGHT and its right-aligned scan exit stops after one frame); every exit ends blank (Parola's X variants leave the text standing); slice moves `SLICE_PIXELS` = 3 columns per step at 0.75× the delay (a full display needs ~1000 one-column steps in Parola), and skips empty columns without spending a step; the 8-frame vertical effects use 3× the delay, like `scroll_up`. Kept as they were: the existing scroll effects (they already leave in the direction they came from), `opening`/`closing` (full width, golden frames).
> **Changed meaning:** the old names `slice`, `scan_horiz` and `scan_vert` (aliases since phase 7) and the Python names `slice_`, `scan_horiz`, `scan_vert` now are Parola's effects. The aliases are gone; use `mesh`, `wipe_cursor`, `wipe_cursor_down` for the old look.
> **Changed later (review):** a change of text (old and new both show something) with a two-way effect plays the exit of the old text, then the entry of the new one (`EffectInfo.change`, also in `two_way` and so in `run_effect`). Before, the entry ran and the old text vanished on the first frame.
> **Added later (leftovers):** `EffectInfo.speed` (default 1.0) with `set_effect_speed(name, factor)`; the engine and `run_effect` divide the delay by it, on top of the zone speed. The built-in delay factors (3× vertical, slice) stay in the effects.

### 8a. Entry and exit as separate implementations
- Each effect may provide `enter(blank → text)`, `exit(text → blank)` and, optionally, `change(a → b)`.
- If one is missing, fall back to the current blend logic.
- Effects that really need their own exit: scroll (exits in the **same** direction it entered), slice, sprite, grow, diagonal, scan.

### 8b. New effects

| Effect | In | Out | Frames (64×8) |
|---|---|---|---|
| `scan_horiz` | Only **one** text column is visible and it moves left to right; at the end the full text appears | The same scan, then the text is gone | ~W |
| `scan_horizx` | The full text, with **one blank column** moving through it | the same | ~W |
| `scan_vert` / `scan_vertx` | The same for rows (bit mask `1 << n`, n = 0…7) | the same | ~8 |
| `opening_cursor` / `closing_cursor` | Like opening/closing, with lit columns ahead of the edge. Uses the **text limits** (Phase 3), not the full width | reversed | ~W/2 |
| `scroll_up_left`, `up_right`, `down_left`, `down_right` | Text starts shifted by (n, n) diagonally, n = 7 → 0; the uncovered area is cleared | Shifts by 1 px per frame until it's gone | ~8 in / ~W out |
| `grow_up` / `grow_down` | Row mask grows (`0xFF >> n` or `(m << 1) \| 1`) | Shrinks the opposite way | 8 |
| `slice` | Each non-empty text column flies in from the right edge to its position, one after the other (empty columns are skipped) | Columns fly out | **~1000+** in total: use a fast default speed (factor ~0.2) or move 2 px per frame |
| `no_effect` | Nothing (for "enter only" or "exit only") | — | 0 |

### 8c. Effect metadata
Each effect gets a descriptor: name, category (Parola's `ENA_*` groups), whether it supports `change`, whether it uses contrast (fade: real contrast only on the full display, dither otherwise), and a default speed factor. The demo, the `random` choice and MQTT validation all use it.

**Effort:** 8a M, 8b M–L in total (each effect S, slice M), 8c S.

---

## Phase 9: Timing, playlist and display control

> **Status: done (2026-12-30).** Speeds: per zone `set_speed_in_out()` (factors, `set_speed` sets both) and per message `delay_in`/`delay_out` (seconds, like the existing `delay`; not milliseconds as first planned, to keep one unit across the API). Playlists: `Playlist(messages, loop=True, on_done)` via `set_playlist(z, …)`; posted messages play before the playlist's next item; `post(..., priority=True)` goes to the front of the queue (never dropped for space, never interrupts). `Message.on_done` callbacks (exceptions are logged). Display control: `shutdown()`, `set_intensity()` (new base for fade), `is_animation_advanced()`; `suspend()` existed. Clock helper: `sources.ClockSource(fmt, effect)` via `set_source(z, …)`; a zone asks its source for text whenever it is idle; new seconds are printed, a new minute uses the effect.
> **Changed later (review):** ordinary posts never push out priority messages (the queue limit counts ordinary messages only); `reset()` on a playlist's last item keeps the playlist's `on_done`; a source may have `next_delay()` to say when to ask it again (`ClockSource` does), other sources are asked every 50 ms.
> Not done: `display_sequence` still uses the queue rather than a `Playlist` (same behaviour).
> **Added later (leftovers):** `ClockSource(..., blink=":")` blinks characters (dark in the second half of every second). It uses the renderer's `PHANTOM` marker (`render.hidden(text, chars)`): the character is drawn dark but keeps its width, so the digits never move, with every font.

1. **Speed:** `speed_in` and `speed_out` per zone and per message, in ms per frame as in Parola. The global `ANIMATION_SPEED` stays as a multiplier.
2. **Playlist = the zone queue from Phase 1:**
   - `Message(text, effect_in, effect_out, speed, pause, align, sprite=None)`
   - `Playlist(loop=True)` puts each finished message back at the end of the queue.
   - A message from MQTT is placed **before** the next looped message ("it comes next"), never interrupting the current one.
   - Priority messages go to the front of the queue; they also never interrupt.
   - `on_done` callbacks per message and per playlist.
   - `display_sequence()` becomes a special case of this.
3. **Display control:**
   - `shutdown(bool)` → `device.hide()` / `device.show()`
   - `suspend(z)` → pause the zone's state machine
   - `set_intensity(level)` → global only
   - `is_animation_advanced()`
4. **Clock helper:** a zone mode that refreshes the time every second **without** an effect, and only uses an effect when the minute changes (for example `scroll_up`). Give it its own zone; otherwise time updates would also have to wait in the queue.

**Effort:** M.

---

## Out of scope (for now)

- Zones finer than a whole module, or rectangular zones
- 16 px height, double-height fonts
- Per-module brightness through raw SPI commands
- `MD_MAX72XX` transforms and `MD_MAXPanel` drawing (already covered by PIL and luma)
