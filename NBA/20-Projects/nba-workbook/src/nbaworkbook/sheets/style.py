"""What every sheet shares: colors, formats, and the helpers that write a title, a heading, a yellow cell or a mark."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from xlsxwriter.utility import quote_sheetname, xl_rowcol_to_cell

from .stats import is_share

FIRST = 2                                   # the first row of every list on the Lists sheet, counted from 0
THROUGH = 0, 3                              # "Games through Dec 29, 2026" on the analysis sheets: D1
LONG = 5                                    # games missed in a row from which a sheet says so
NO_DATA = "No data yet. Click Data > Refresh All."
TYPE_A_NAME = "Pick a name from the list, or type the full name. Microsoft 365 shortens the list while you type."

# Tabs: navy for Start, blue for sheets with yellow cells, red for sheets nobody should edit
NAVY, BLUE, RED_TAB = "#1D2B4F", "#2F5D9B", "#D00000"
BAND, LINE, GROUP, PANEL = "#DCE6F1", "#95B3D7", "#B8CCE4", "#EEF2F8"
INPUT, INPUT_EDGE = "#FFF6D6", "#C9B458"
GOOD, BAD, AMBER = ("#BCE4C6", "#0B4F24"), ("#F8C9C2", "#7A1410"), ("#FFE3B3", "#7A4A00")        # fill, text
NOTE, LEAGUE, WARNING = "#4F5B6B", "#5B6675", "#B42318"


@dataclass(frozen=True)
class Value:
    """One formula on the Lists sheet, known to all sheets by its name. `shown` is its result before the first refresh."""
    name: str
    formula: str
    shown: object = ""


@dataclass(frozen=True)
class Column:
    """A column of texts or formulas on the Lists sheet. A sheet finds its cells with page.book.area(head). "{above}" in a
    formula stands for the cell above, "{above:Head}" for the one above in the column with that head, "{here:Head}" for the one
    beside it. A formula must not name the column it is in, nor one that names its own, or Excel may see a circle."""
    head: str
    cells: list             # texts, formulas or numbers
    name: str = ""
    shown: object = ""      # one result for all cells, or a list


@dataclass(frozen=True)
class Typed:
    """Yellow cells in which a person types or pastes the names of players. See names.py."""
    name: str
    cells: list[str]
    shown: tuple[str, ...] = ()         # what they hold when the file is new


@dataclass(frozen=True)
class Sheet:
    """An analysis sheet. Listed in SHEETS (__init__.py), it gets its tab, its helpers on Lists and its line on Start."""
    name: str
    about: str
    write: Callable[[Page], None]
    values: tuple[Value, ...] = ()
    columns: tuple[Column, ...] = ()
    tab: str = BLUE
    typed: tuple[Typed, ...] = ()


def clock(time: str) -> str:
    """Formula, without "=": 7:30 pm from the text 19:30."""
    return f'MOD(LEFT({time},2)+11,12)+1&RIGHT({time},3)&IF(LEFT({time},2)+0<12," am"," pm")'


def number(key: str, mark: str = "", room: str = "_)") -> str:
    """The number format of a statistic, with an arrow in front for a marked cell. `room` keeps it off the right edge."""
    return (f'"{mark}" ' if mark else "") + ("0.0%" if is_share(key) else "0.0") + room


def band(i: int, end: str = "") -> dict:
    """The look of row i (from 0) of a table: every second row tinted, a thin line below, a dark one at the end of
    a "group" of rows and a thick one at the end of the "table"."""
    style, color = {"": (1, LINE), "group": (1, NAVY), "table": (2, NAVY)}[end]
    return {"bottom": style, "bottom_color": color, **({"bg_color": BAND} if i % 2 else {})}


class Page:
    """One worksheet and the helpers to write it. Rows and columns count from 0."""

    def __init__(self, book, ws) -> None:
        self.book, self.ws = book, ws

    def fmt(self, **options):
        return self.book.fmt(**options)

    @property
    def note(self):
        return self.fmt(font_color=NOTE, italic=True)

    def name(self, name: str, row: int, col: int) -> None:
        self.book.wb.define_name(name, f"={quote_sheetname(self.ws.get_name())}!{xl_rowcol_to_cell(row, col, True, True)}")

    def write(self, row: int, col: int, content, look=None, last: int | None = None, below: int = 0) -> None:
        """A text, a number, or a formula with the result it shows before the first refresh: ("=...", shown).
        "{=...}" is an array formula: only there does Excel give whole columns to functions like ROUND wherever they stand.
        `last` and `below` merge the cell with those up to that column and with that many rows below."""
        if last is not None or below:
            self.ws.merge_range(row, col, row + below, col if last is None else last, "", look)
        if isinstance(content, tuple) and content[0].startswith("{="):
            self.ws.write_array_formula(row, col, row, col, content[0], look, content[1])
        elif isinstance(content, tuple):
            self.ws.write_formula(row, col, content[0], look, content[1])
        elif content is None or content == "":
            self.ws.write_blank(row, col, None, look)
        else:
            self.ws.write(row, col, content, look)

    def title(self, text: str, wide: int, through: bool = False) -> None:
        """The bar on top. `through`: with the date of the latest game in the data, on every analysis sheet in the same cell."""
        self.ws.set_row(0, 30)
        for c in range(1, wide + 1):
            self.write(0, c, text if c == 1 else None,
                       self.fmt(bg_color=NAVY, font_color="white", bold=True, font_size=18, valign="vcenter"))
        if through:
            self.write(*THROUGH, ("=GamesThrough", ""), self.fmt(bg_color=NAVY, font_color=GROUP, italic=True, font_size=10, valign="vcenter"))

    def heading(self, row: int, cells: list, first: int = 1, color: str = BLUE, align: str = "center", dividers=(), centered=(), **more) -> None:
        """The header row of a table. The first cell is on the left; `dividers` are columns with a white line before them,
        `centered` those that differ from `align`."""
        for c, content in enumerate(cells, start=first):
            edge = {"left": 1, "left_color": "#FFFFFF"} if c in dividers else {}
            side = "left" if c == first else "center" if c in centered else align
            room = {"num_format": "@_)"} if side == "right" else {}
            self.write(row, c, content, self.fmt(bg_color=color, font_color="white", bold=True, align=side, **edge, **room, **more))

    def pick(self, name: str, row: int, col: int, value, source=None, message: str = "", last: int | None = None, least: float = 0, refuse: bool = True, most: int | None = None, named: bool = True, **more) -> None:
        """A yellow cell, known to the formulas by its name, with a list to pick from. Without a source: a number from `least` up,
        or a whole one from `least` to `most`.
        `more`: for its look. `refuse`: Excel takes only what is in the list. Not for names of players: names.py also finds those spelled another way.
        `named`: not for a cell that the formulas read by way of another one, which then has the name, see PICKS in fantasy.py.
        A number stays a number: in a cell with the text format, Excel would store even a picked one as text."""
        if named:
            self.name(name, row, col)
        numbers = not source or isinstance(value, int) or isinstance(source, list) and any(isinstance(one, int) for one in source)
        look = {"bg_color": INPUT, "border": 1, "border_color": INPUT_EDGE, "bold": True, **more}
        self.write(row, col, self.book.picks.get(name, value),
                   self.fmt(**look, align="left" if source else "center",
                            num_format="General" if numbers else "@"), last)
        rule = ({"validate": "list", "source": source, "ignore_blank": True, "error_title": "Not in the list", "error_message": message, "show_error": refuse} if source
                else {"validate": "decimal", "criteria": ">=", "value": least, "error_title": "Not a number", "error_message": message} if most is None
                else {"validate": "integer", "criteria": "between", "minimum": least, "maximum": most, "error_title": "Not a number that fits", "error_message": message})
        self.ws.data_validation(row, col, row, col, rule)

    def link(self, row: int, col: int, to: tuple[int, int, int, int], look, text: str, tip: str = "", last: int | None = None) -> None:
        """A link to cells of this sheet, first and last row and column. Excel selects them and brings them into view."""
        if last is not None:
            self.ws.merge_range(row, col, row, last, "", look)
        cells = ":".join(xl_rowcol_to_cell(r, c) for r, c in (to[:2], to[2:]))
        self.ws.write_url(row, col, f"internal:{quote_sheetname(self.ws.get_name())}!{cells}", look, text, tip or None)

    def key(self, row: int, col: int, key: str) -> None:
        """The column to look up, in a hidden row or column. An empty key means the chosen fantasy scoring."""
        self.write(row, col, key or ("=ScoringKey", f"fp_{self.book.scoring[0]}_pg"))

    def rule(self, area: tuple[int, int, int, int], criteria: str, **look) -> None:
        """A conditional format. `criteria` is written for the first cell of the area: rows and columns from 0, last ones included."""
        self.ws.conditional_format(*area, {"type": "formula", "criteria": criteria, "format": self.book.wb.add_format(look)})

    def mark(self, area: tuple[int, int, int, int], criteria: str, good: bool, num_format: str | None = None) -> None:
        """Green for good, red for bad. Color alone says nothing to some readers: the number format brings the arrow."""
        fill, text = GOOD if good else BAD
        self.rule(area, criteria, bg_color=fill, font_color=text, bold=True, **({"num_format": num_format} if num_format else {}))

    def mark_ranks(self, area: tuple[int, int, int, int], swap: str = "FALSE", when: str = "TRUE") -> None:
        """Green for the first 5 of the 30 teams and red for the last 5, once all have played; the other way round where
        `swap` is true, and only where `when` is true."""
        cell = xl_rowcol_to_cell(area[0], area[1])
        first, last = f"{cell}<=5", f"{cell}>=26"
        for good, shown, swapped in ((True, first, last), (False, last, first)):
            self.mark(area, f"=AND(TeamsPlayed>=30,ISNUMBER({cell}),{when},IF({swap},{swapped},{shown}))", good)
