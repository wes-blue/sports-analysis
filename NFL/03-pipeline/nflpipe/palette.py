"""The colors of every tab that people read (D-072): soft grey-blue, no white. Change a color here and all tabs and charts follow.

The tabs with the tables, and the colors of the sheet tabs themselves (``tab_names.py``), do not use it. ``PAIRS`` names the texts and
the fills they stand on; ``tests/test_one_look.py`` asks for a contrast of at least 4.5 to 1.
"""

from __future__ import annotations

PAGE, CARD, ALT = "#DDE4EC", "#EEF2F6", "#E4EAF1"        # behind everything; cells of a table; every second row, or its first column
SECTION, SECTION_TEXT = "#3B4A5E", "#FFFFFF"             # titles and headings of a section
HEAD, HEAD_TEXT = "#C3CEDB", "#1F2A37"                   # headings of columns
TEXT, QUIET, GRID = "#1F2A37", "#465363", "#B3C0CE"      # numbers and words; notes; lines
INPUT, INPUT_TEXT, INPUT_EDGE = "#FFE9A3", "#1F2A37", "#8A6A00"              # only cells to fill in
INPUT_2 = "#F5D67A"                                      # the same on a highlighted row, and for every second box of a stack
AWAY, AWAY_TEXT, AWAY_TINT = "#1F5A8C", "#FFFFFF", "#CDE1F5"                 # the away team, always on the left
HOME, HOME_TEXT, HOME_TINT = "#85501A", "#FFFFFF", "#F0DFC6"                 # the home team, always on the right
GOOD, GOOD_TEXT = "#BCE7D5", "#0B4A3A"                   # always with a sign or a word
BAD, BAD_TEXT = "#EBAFA9", "#6B1420"
GOOD_2, BAD_2 = "#9AD6BC", "#DE948D"                     # the results on every second row of Checks
NEUTRAL, NEUTRAL_TEXT = "#DCE1E7", "#3A4552"             # over and under; a box that is not used
FEW = "#6B4A00"                                          # few games
LINK = "#0B4A8F"
ASKS = "#FFE9A3"                                         # text of a dark bar that asks for something
SOFT = "#8FB3D6"                                         # columns of a chart, with dark numbers in them
THIRD = "#1F6B4E"                                        # the third line of a chart; the first two have the colors of the teams

# Rows and lines of tables (rows.py): a thin light line below every row, a bold one between groups of columns, and what a color becomes
# on a highlighted row. LIGHT: every second row of a list. STRONG: single rows. CLEAR: every second row of the wide tables.
ROW_LINE, COLUMN_LINE = "#A3B1C1", SECTION
LIGHT = {CARD: "#D7E0EA", AWAY_TINT: "#BBD5EF", HOME_TINT: "#E6CDA8", INPUT: INPUT_2, GOOD: GOOD_2}
STRONG = {CARD: "#C3CFDC", AWAY_TINT: "#A6C6E8", HOME_TINT: "#DFC398", INPUT: INPUT_2}
CLEAR = "#CBD7E4"

PAIRS = {                                                # text: what it stands on
    TEXT: (PAGE, CARD, ALT, HEAD, INPUT, INPUT_2, AWAY_TINT, HOME_TINT, NEUTRAL, SOFT, CLEAR, *LIGHT.values(), *STRONG.values()),
    QUIET: (PAGE, CARD, ALT, AWAY_TINT, HOME_TINT, NEUTRAL, CLEAR, LIGHT[CARD], LIGHT[AWAY_TINT], LIGHT[HOME_TINT], STRONG[CARD]),
    SECTION_TEXT: (SECTION, AWAY, HOME), ASKS: (SECTION,), GOOD_TEXT: (GOOD, GOOD_2), BAD_TEXT: (BAD, BAD_2, PAGE, CARD, CLEAR, LIGHT[CARD], STRONG[CARD]), NEUTRAL_TEXT: (NEUTRAL,),
    FEW: (PAGE, CARD, ALT, AWAY_TINT, HOME_TINT, NEUTRAL, LIGHT[CARD], LIGHT[AWAY_TINT], LIGHT[HOME_TINT], STRONG[CARD], STRONG[AWAY_TINT], STRONG[HOME_TINT]),
    LINK: (PAGE, CARD, ALT), AWAY: (PAGE, CARD, ALT, AWAY_TINT, LIGHT[CARD]), HOME: (PAGE, CARD, ALT, HOME_TINT, LIGHT[CARD]), THIRD: (PAGE, CARD, ALT, LIGHT[CARD])}


def argb(color: str) -> str:
    """As the parts of a workbook write it."""
    return "FF" + color.lstrip("#").upper()


def on(fill: str) -> str:
    """The text color for a fill."""
    return SECTION_TEXT if fill in PAIRS[SECTION_TEXT] else TEXT


def contrast(a: str, b: str) -> float:
    """Of two colors, from 1 to 21, as WCAG 2 defines it."""
    def light(color: str) -> float:
        parts = [int(color.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        return sum(w * (x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for w, x in zip((0.2126, 0.7152, 0.0722), parts))
    high, low = sorted((light(a), light(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)
