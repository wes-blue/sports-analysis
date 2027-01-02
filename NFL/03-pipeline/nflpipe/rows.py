"""Rows and lines of the tables on the tabs that people read (D-073).

A tab writes its cells first, in the plain look. Then ``draw`` gives each table its highlighted rows, a thin light line below every row and
bold lines between groups of columns, in the cells themselves: a conditional format could only draw thin lines. So a highlighted cell is
the plain one in a darker shade of its own color, and no other place knows about it.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import NamedTuple

from . import palette

ROW_LINE, COLUMN_LINE = ("thin", palette.argb(palette.ROW_LINE)), ("medium", palette.argb(palette.COLUMN_LINE))
_PLAIN = {palette.argb(x) for x in (palette.PAGE, palette.CARD, palette.ALT)}
_CARD, _INPUT = palette.argb(palette.CARD), palette.argb(palette.INPUT)


class Table(NamedTuple):
    """Rows as Excel counts them; ``columns`` as in "B:I"; ``cuts``: the columns with a bold line on their left, as in "CEG" or ("C", "AA")."""

    head: int                                            # the first row of the headings; the same as ``first`` if there are none
    first: int
    last: int
    columns: str
    cuts: Collection[str] = ""
    high: Collection[int] = ()                           # the highlighted rows
    strong: bool = False                                 # the darker of the two highlights: for single rows that stand out
    closed: bool = False                                 # a bold line on the right of the last column


def every_second(first: int, last: int) -> range:
    """The highlighted rows of a list."""
    return range(first + 1, last + 1, 2)


def shade(color: str, strong: bool = False) -> str:
    """The highlight of a color of palette.py; a color without one stays."""
    return (palette.STRONG if strong else palette.LIGHT).get(color, color)


def _number(column: str) -> int:
    """1 for A, 27 for AA."""
    n = 0
    for x in column:
        n = n * 26 + ord(x) - 64
    return n


def draw(grid, st, *tables: Table) -> None:
    """``grid``: a sheet with ``cells``; ``st``: its styles."""
    for t in tables:
        shades = {palette.argb(a): palette.argb(b) for a, b in (palette.STRONG if t.strong else palette.LIGHT).items()}
        left, right = map(_number, t.columns.split(":"))
        cuts = set(map(_number, t.cuts))
        for r in range(t.head, t.last + 1):
            for c, (value, look) in list(grid.cells.get(r, {}).items()):
                if not left <= c <= right:
                    continue
                fill = st.fill_of(look)
                sides = {}
                if fill == _INPUT:                       # a box to fill in keeps its edge, but not beside a bold line
                    sides = {k: v for k, v in st.sides_of(look).items() if (k, c + 1 in cuts) != ("right", True)}
                elif r >= t.first:
                    sides["bottom"] = ROW_LINE
                if c in cuts:
                    sides["left"] = COLUMN_LINE
                if t.closed and c == right:
                    sides["right"] = COLUMN_LINE
                if r >= t.first:
                    fill = _CARD if fill in _PLAIN else fill
                    fill = shades.get(fill, fill) if r in t.high else fill
                grid.cells[r][c] = value, st.changed(look, fill, sides)


def two_yellows(grid, st, *boxes: tuple[int, int, str]) -> None:
    """Boxes below each other outside a table: every second one in the darker yellow. ``boxes``: first row, last row, columns."""
    second = palette.argb(palette.INPUT_2)
    for first, last, columns in boxes:
        left, right = map(_number, columns.split(":"))
        for r in every_second(first, last):
            for c, (value, look) in grid.cells.get(r, {}).items():
                if left <= c <= right and st.fill_of(look) == _INPUT:
                    grid.cells[r][c] = value, st.changed(look, second, st.sides_of(look))
