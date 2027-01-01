# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (C) 2026 aschuma
# Portions inspired by and ported from MD_Parola / MD_MAX72XX,
# Copyright (C) 2012-2023 Marco Colli (LGPL-2.1-or-later).
# Ported to Python and modified in 2026; see licenses/parola-notice.txt.
"""Opening and closing (Parola: PA_OPENING, PA_CLOSING)."""
from __future__ import annotations

from .base import Canvas, Img, Step, Steps, blend, mask_from


def opening(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Reveal from the center outwards."""
    c = d.W // 2
    for h in range(c + 2):
        yield Step(blend(old, new, mask_from(d, [(c - h, 0, c + h, d.H)])), delay)


def closing(d: Canvas, old: Img, new: Img, delay: float) -> Steps:
    """Reveal from the edges towards the center."""
    for h in range(d.W // 2 + 2):
        yield Step(blend(old, new, mask_from(
            d, [(0, 0, h, d.H), (d.W - h, 0, d.W, d.H)])), delay)
