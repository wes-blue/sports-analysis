"""What the tabs that copy the way of working of the NBA workbook share (D-070, D-071). HOW TO ADD A TAB:

1. Write ``props.py``, ``trends.py``, ``player.py`` or ``fantasy.py`` in this folder, with one line at the end:
   ``TAB = Tab(tab_names.PROPS_LIST, "nbp", write)``. ``__init__.py`` finds the module by its file name and does the rest: hidden sheet,
   stored values. ``tab_names.py`` has its name, group, color, order and question: so the links here and on Home. Prefixes: nbp, nbt, nby, nbf.
2. ``write(page)`` has the calls of the NBA workbook, so its code can be carried over: rows and columns count from 0;
   ``page.title``, ``heading``, ``write(row, col, content, look, last=, below=)``, ``fmt(bg_color=..., bold=...)``, ``pick`` (yellow
   cell), ``rule`` and ``mark`` (conditional formats), ``mark_ranks``, ``set_column``, ``set_row``, ``freeze_panes``. A text that starts
   with "=" is a formula; its stored value is worked out here, so give none.
3. Calculations go to the hidden sheet ``<tab> calc``, made on first use: ``page.value("nbp_row", "=...", "what it is")`` is one
   cell with a name, ``page.column("Head", [...], "nbp_list")`` a column; ``{r}`` in it is its own row, ``{column}`` its letter, ``{above}`` the cell above.
   Every name starts with the prefix of the tab. Never write to ``Lists`` or ``Player Lists``, but read their names freely:
   ``g_cur`` (season), ``g_next``, ``g_live``, ``has_data``; ``t_label``, ``t_code``, ``t_first``, ``t_games`` (32 teams, rows of TeamGames);
   ``nba_players`` (all players, A to Z, also D/ST: the source of a yellow cell), ``nba_first`` and ``nba_last`` (rows of each in
   PlayerGames, newest game first), ``nba_position``, ``nba_team``, ``nba_season`` (latest), ``nba_games`` (coming games), ``nba_may``
   (players who may be listed for their team; ``props_team.ranked`` puts those of one team in order).
   A player: ``page.value("nbp_n", "=IFERROR(MATCH(nbp_typed,nba_players,0),0)", ...)``, his games: ``span("receptions", "INDEX(nba_first,nbp_n)",
   "INDEX(nba_last,nbp_n)")``. ``page.typed`` first makes the entry safe: ``*`` and ``?`` would find any name.
4. Speed: use such spans. A SUMIFS over all of PlayerGames costs about 1 ms, so at most some dozens may follow a yellow cell. Nothing
   heavy may depend on ``TODAY()``: Excel works that out again after every entry.
5. Classic formulas only, no ``{...}``, no SUMPRODUCT, no TEXT. A conditional format may read cells of its own tab and names of single
   cells. ``ROUND(x,9)`` before ranks and before one decimal. A function that ``Engine`` does not know: ``Tab(..., functions={...})``.
6. Charts: ``page.chart(row, col, Chart(...))``, as many as you like; a missing value must be ``NA()``.
7. ``page.message(row, col, "...")`` for the red line: it first says if data are missing or My Scoring is not applied. No meaning by
   color alone, and fewer than ``FEW`` games are grey and slanted (``page.few``).
8. Tests: copy ``tests/test_nba_matchup.py``. ``nba_tabs.Tabs(...).values({"nbp_player": ...})`` gives every cell for any choice; compare it
   with an oracle that does not use the formulas. ``python -m nflpipe.one_workbook --out x.xlsx`` writes the file.
"""

from __future__ import annotations

import re
from bisect import bisect_left
from dataclasses import dataclass, field
from typing import Callable
from xml.sax.saxutils import escape, quoteattr

from .. import one_screens as screens
from .. import one_workbook as book
from .. import palette, tab_names
from .. import rows as ruled
from ..export_xlsx import NS_MAIN, NS_REL, XML_DECL, col_letter
from .charts import Chart

# The names are from the first look of these tabs; the colors are in ``palette.py``. BLUE: headings of columns (dark text on a light fill;
# ``fmt`` turns font_color="white" into the text color of the fill). A chart takes its colors from ``palette`` itself.
NAVY, BLUE, BAND, LINE, GROUP, PANEL = palette.SECTION, palette.HEAD, palette.CLEAR, palette.GRID, palette.NEUTRAL, palette.CARD
INPUT, INPUT_2, INPUT_EDGE = palette.INPUT, palette.INPUT_2, palette.INPUT_EDGE
ROW_LINE = palette.ROW_LINE
GOOD, BAD = (palette.GOOD, palette.GOOD_TEXT), (palette.BAD, palette.BAD_TEXT)          # fill, text
LINK, LINK_FILL = palette.LINK, palette.CARD
NOTE, LEAGUE, WARNING, GREY = palette.QUIET, palette.SECTION, palette.BAD_TEXT, palette.QUIET
NO_DATA = "No data yet. Click Data > Refresh All."
# Formula of a note: early in a season the tabs in the other style still use the season before (g_base), these tabs do not
EARLY = f'IF(g_base<>g_cur,"Until week 5 is in the data, {tab_names.MATCHUP}, {tab_names.PROPS_ONE} and {tab_names.BETS} use the "&g_base&" season. This tab uses "&g_cur&" from week 1 on.","")'
TYPE_A_NAME = "Pick a name from the list, or type the full name. Microsoft 365 shortens the list while you type."
FEW = 5                                                                 # fewer games than this: grey and slanted
TEAMS = len(screens.TEAMS)
SHARED = tab_names.PLAYER_LISTS
CHOSEN = ("QB", "RB", "WR", "TE", "K")                                  # the positions that the tabs with chosen players know
WEEKS, LATELY = 4, 3                                                    # chances count in the last 4 weeks a team played; a player must have played in its last 3
KEYS = 10 ** 4                                                          # more than the players in Player Lists
PLAYERS = screens.PLAYERS                                               # as many as Lists keeps ready
NUMBER = screens.NUMBER                                                 # a criterion that every number meets and an empty cell does not


# ---------------------------------------------------------------- addresses and pieces of formulas
def cell(row: int, col: int, row_abs: bool = False, col_abs: bool = False) -> str:
    """``B3`` for row 2, column 1."""
    return f"{'$' * col_abs}{col_letter(col + 1)}{'$' * row_abs}{row + 1}"


def area(r1: int, c1: int, r2: int, c2: int) -> str:
    return f"{cell(r1, c1, True, True)}:{cell(r2, c2, True, True)}"


def span(column: str, first: str, last: str, table: str = "PlayerGames") -> str:
    """The rows ``first`` to ``last`` of a column of a table."""
    return f"INDEX({table}[{column}],{first}):INDEX({table}[{column}],{last})"


ordinal = screens.ordinal


def band(i: int, end: str = "", stripe: str = BAND) -> dict:
    """The look of row i of a wide table: every second row darker, a thin light line below, a thick one at the end of the "table".
    Other tables get their rows and lines from ``Page.table``."""
    style, color = {"": (1, ROW_LINE), "table": (2, NAVY)}[end]
    return {"bottom": style, "bottom_color": color, "bg_color": stripe if i % 2 else palette.CARD}


def number(decimals: int = 1, percent: bool = False, mark: str = "", room: str = "_)") -> str:
    """A number format, with an arrow in front for a marked cell. ``room`` keeps the number off the right edge."""
    return (f'"{mark}" ' if mark else "") + "0" + ("." + "0" * decimals if decimals else "") + "%" * percent + room


@dataclass(frozen=True)
class Tab:
    name: str
    prefix: str                                          # of its defined names
    write: Callable[[Page], None]
    functions: dict[str, Callable] = field(default_factory=dict)            # name in Excel: f(engine, *arguments), see one_screens.Calculator


@dataclass(frozen=True)
class Column:
    """A column on a hidden sheet, from row ``first`` to ``last`` (as Excel counts)."""
    sheet: str
    letter: str
    first: int
    last: int

    def at(self, r: int | str) -> str:
        return f"'{self.sheet}'!${self.letter}${r}"

    @property
    def area(self) -> str:
        return f"{self.at(self.first)}:${self.letter}${self.last}"

    def pick(self, n: str) -> str:
        return f"INDEX({self.area},{n})"


class Calc:
    """A hidden sheet: single values with a name in columns A to C, then columns side by side."""

    def __init__(self, shop: Shop, name: str, prefix: str) -> None:
        self.shop, self.name, self.prefix = shop, name, prefix
        self.grid = screens.Grid(shop.strings, [20, 58, 24], tab="FFD00000")
        self.plain, self.head = shop.look(), shop.look(bold=True)
        self.grid.put("A1", "Helper sheet with the calculations of other tabs. Nothing to change here.", self.head)
        for ref, text in (("A2", "Name"), ("B2", "What it is"), ("C2", "Value")):
            self.grid.put(ref, text, self.head)
        self.row, self.next = 3, 5

    def _put(self, ref: str, content) -> None:
        self.grid.put(ref, self.shop.formula(content), self.plain)

    def value(self, name: str, formula, what: str) -> str:
        r, self.row = self.row, self.row + 1
        self.grid.put(f"A{r}", name, self.plain)
        self.grid.put(f"B{r}", what, self.plain)
        self._put(f"C{r}", formula)
        self.shop.name(name, f"'{self.name}'!$C${r}", self.prefix)
        return name

    def column(self, head: str, cells, name: str | None = None) -> Column:
        letter, self.next = col_letter(self.next), self.next + 1
        self.grid.widths += [13] * (self.next - 1 - len(self.grid.widths))
        self.grid.put(f"{letter}2", self.shop.formula(head), self.head)
        cells = list(cells)
        for r, content in enumerate(cells, 3):
            if isinstance(content, str) and content.startswith("="):
                content = content.replace("{r}", str(r)).replace("{above}", f"{letter}{r - 1}").replace("{column}", letter)
            self._put(f"{letter}{r}", content)
        out = Column(self.name, letter, 3, 2 + len(cells))
        if name:
            self.shop.name(name, out.area, self.prefix)
        return out

    def xml(self) -> str:
        return screens.lists_xml(self.grid)


class Shop:
    """What the tabs share while they are written: styles, names, hidden sheets."""

    def __init__(self, strings, st: book.Styles, picks: dict[str, object]) -> None:
        self.strings, self.st, self.picks = strings, st, picks
        self.names: dict[str, str] = {}
        self.boxes: dict[str, tuple[str, str]] = {}       # name of a yellow cell: tab, cell
        self.calcs: dict[str, Calc] = {}
        self.draft: dict[str, Column] = {}                # columns of Draft Day calc, for Draft Board

    @staticmethod
    def formula(content):
        if isinstance(content, tuple):                    # ("=...", what the NBA workbook shows before the first refresh)
            content = content[0]
        return book.F(content[1:], None) if isinstance(content, str) and content.startswith("=") else content

    def name(self, name: str, ref: str, prefix: str) -> None:
        if not name.startswith(prefix + "_"):
            raise ValueError(f"the name {name} must start with {prefix}_")
        if name in self.names:
            raise ValueError(f"the name {name} is used twice")
        self.names[name] = ref

    def calc(self, name: str, prefix: str) -> Calc:
        if name not in self.calcs:
            self.calcs[name] = Calc(self, name, prefix)
        return self.calcs[name]

    def look(self, locked: bool = True, **o) -> int:
        """A cell style with the option names of the NBA workbook."""
        known = {"font_size", "font_color", "bold", "italic", "underline", "bg_color", "align", "valign", "text_wrap", "indent", "num_format", "border", "border_color",
                 *(s + e for s in ("left", "right", "top", "bottom") for e in ("", "_color"))}
        if set(o) - known:
            raise ValueError(f"unknown options: {sorted(set(o) - known)}")
        sides = {}
        for side in ("left", "right", "top", "bottom"):
            style, color = o.get(side, o.get("border")), o.get(side + "_color", o.get("border_color", "#000000"))
            if style:
                sides[side] = ({1: "thin", 2: "medium"}[style], argb(color))
        index = self.st(o.get("font_size", 11), argb(o.get("font_color", "black")), o.get("bold", False), o.get("italic", False), o.get("underline", False),
                        argb(o["bg_color"]) if "bg_color" in o else None, sides, o.get("align", "left" if o.get("indent") else None), {"vcenter": "center"}.get(o.get("valign"), o.get("valign", "bottom")),
                        o.get("text_wrap", False), o.get("indent", 0), None if o.get("num_format") in (None, "General") else o["num_format"])
        if locked:
            return index
        xml = self.st.xfs[index].replace('applyAlignment="1">', 'applyAlignment="1" applyProtection="1">').replace("</xf>", '<protection locked="0"/></xf>')
        return self.st._index(self.st.xfs, xml)

    def dxf(self, **o) -> int:
        """A conditional look: the options that differ from the cell. A line is thin, or with 3 dashed: Excel offers no thick ones here."""
        font = "<b/>" * bool(o.get("bold")) + ('<b val="0"/>' if o.get("bold") is False else "") + "<i/>" * bool(o.get("italic")) + "<u/>" * bool(o.get("underline")) + (f'<color rgb="{argb(o["font_color"])}"/>' if "font_color" in o else "")
        xml = "<dxf>" + (f"<font>{font}</font>" if font else "")
        if "num_format" in o:
            known = self.st.formats.setdefault(o["num_format"], 164 + len(self.st.formats))
            xml += f'<numFmt numFmtId="{known}" formatCode={quoteattr(o["num_format"])}/>'
        if "bg_color" in o:
            xml += f'<fill><patternFill patternType="solid"><fgColor rgb="{argb(o["bg_color"])}"/><bgColor rgb="{argb(o["bg_color"])}"/></patternFill></fill>'
        sides = "".join(f'<{s} style="{"dashed" if o[s] == 3 else "thin"}"><color rgb="{argb(o.get(s + "_color", "black"))}"/></{s}>' for s in ("left", "right", "top", "bottom") if o.get(s))
        xml += (f"<border>{sides}</border>" if sides else "") + "</dxf>"
        return len(book.DXFS) + self.st._index(self.st.extra_dxfs, xml)


def argb(color: str) -> str:
    return "FF" + {"white": palette.SECTION_TEXT[1:], "black": palette.TEXT[1:]}.get(color, color.lstrip("#")).upper()


class Page:
    """One tab, with the calls of the NBA workbook. Rows and columns count from 0."""

    def __init__(self, shop: Shop, tab: Tab) -> None:
        self.shop, self.tab = shop, tab
        self.grid = screens.Grid(shop.strings, [])
        self.columns: dict[int, tuple[float, bool]] = {}
        self.rows: dict[int, tuple[float | None, bool]] = {}
        self.freeze, self.active = (0, 0), "A1"
        self.rules: list[tuple[str, str, int]] = []
        self.scales: list[tuple[str, str, str]] = []
        self.charts: list[tuple[int, int, Chart]] = []

    # -- cells
    def fmt(self, **options) -> int:
        """A look on the page color, with its text color, unless ``options`` say otherwise. White text only stands on the dark fills,
        and a white line has the color of the page."""
        o = {"bg_color": palette.PAGE, "font_color": "black", **options}
        if o["font_color"] in ("white", "black"):
            o["font_color"] = palette.on(o["bg_color"])
        return self.shop.look(**{k: palette.PAGE if k.endswith("_color") and k not in ("font_color", "bg_color") and v == "white" else v for k, v in o.items()})

    @property
    def note(self) -> int:
        return self.fmt(font_color=NOTE, italic=True)

    def write(self, row: int, col: int, content, look: int | None = None, last: int | None = None, below: int = 0) -> None:
        """A text, a number or a formula. ``last`` and ``below`` merge the cell with those up to that column and that many rows below."""
        end, look = col if last is None else last, self.fmt() if look is None else look
        for r in range(row, row + below + 1):
            for c in range(col, end + 1):
                self.grid.put(cell(r, c), self.shop.formula(content) if (r, c) == (row, col) and content != "" else None, look)
        if last is not None and last > col or below:
            self.grid.merges.append(f"{cell(row, col)}:{cell(row + below, end)}")

    def set_column(self, first: int, last: int, width: float = 8.43, hidden: bool = False) -> None:
        self.columns |= {c: (width, hidden) for c in range(first, last + 1)}

    def set_row(self, row: int, height: float | None = None, hidden: bool = False) -> None:
        self.rows[row] = height, hidden

    def freeze_panes(self, row: int, col: int) -> None:
        self.freeze = row, col

    def title(self, wide: int, links_at: int = 1) -> None:
        """Row 1: the name of the tab and what it answers. ``links_at``: the column where the links in row 2 begin."""
        self.set_row(0, 30)
        self.links_at = links_at
        about = tab_names.QUESTIONS.get(self.tab.name, ("",))[0]
        for c in range(1, wide + 1):
            self.write(0, c, book.Title(self.tab.name, f"    {about}", (palette.argb(palette.SECTION_TEXT), 11)) if c == 1 else None, self.fmt(bg_color=NAVY, font_color="white", bold=True, font_size=18, valign="vcenter"))

    def navigation(self) -> None:
        """The way back to Home and to the other tabs of the group, in row 2. Each link gets as many cells as its text needs."""
        c, look = self.links_at, self.fmt(font_color=LINK, underline=True, bg_color=LINK_FILL, align="center", border=1, border_color="white")
        for name in (tab_names.HOME, *tab_names.mates(self.tab.name)):
            first, room = c, 0.0
            while room < len(name) + 1:
                room += 0 if self.columns.get(c, (8.43, False))[1] else self.columns.get(c, (8.43, False))[0]
                c += 1
            self.write(1, first, name, look, last=c - 1)
            self.grid.link(cell(1, first), name, "B3", name)

    def heading(self, row: int, cells: list, first: int = 1, color: str = BLUE, align: str = "center", dividers=(), centered=(), **more) -> None:
        """The header row of a table. The first cell is on the left; ``dividers`` are columns with a white line before them,
        ``centered`` those that differ from ``align``."""
        for c, content in enumerate(cells, start=first):
            edge = {"left": 1, "left_color": "white"} if c in dividers else {}
            side = "left" if c == first else "center" if c in centered else align
            room = {"num_format": "@_)"} if side == "right" else {}
            self.write(row, c, content, self.fmt(bg_color=color, font_color="white", bold=True, align=side, **edge, **room, **more))

    def message(self, row: int, col: int, formula: str) -> None:
        """The red line under the yellow cells. ``formula`` (without "=") is what it says when the tables are loaded and up to date."""
        self.write(row, col, f'=IF(NOT(has_data),"{NO_DATA}",IF(Rules_State<4,Rules_Line1&". "&Rules_Line2,{formula}))', self.fmt(bold=True, font_color=WARNING))

    def table(self, head: int, first: int, last: int, left: int, right: int, cuts=(), high=None, strong: bool = False, closed: bool = False) -> None:
        """The highlighted rows (without ``high``: every second one) and the lines of a table whose cells are written; see ``rows.py``."""
        name = lambda c: col_letter(c + 1)
        ruled.draw(self.grid, self.shop.st, ruled.Table(
            head + 1, first + 1, last + 1, f"{name(left)}:{name(right)}", tuple(map(name, cuts)), ruled.every_second(first + 1, last + 1) if high is None else {r + 1 for r in high}, strong, closed))

    def two_yellows(self, first: int, last: int, left: int, right: int | None = None) -> None:
        """Yellow cells below each other, outside a table: every second one darker, so it is clear to which row each belongs."""
        ruled.two_yellows(self.grid, self.shop.st, (first + 1, last + 1, f"{col_letter(left + 1)}:{col_letter((left if right is None else right) + 1)}"))

    # -- yellow cells
    def pick(self, name: str, row: int, col: int, value, source=None, message: str = "", last: int | None = None, least: float = 0, color: str = INPUT) -> None:
        """A yellow cell, known to the formulas by its name, with a list to pick from: "=a_name" or a list of texts. Without a source: a
        number from ``least`` up. ``color``: ``INPUT_2`` on a highlighted row."""
        where = f"'{self.tab.name}'!{cell(row, col, True, True)}"
        self.shop.name(name, where, self.tab.prefix)
        self.shop.boxes[name] = self.tab.name, cell(row, col)
        value = self.shop.picks.get(name, value)
        numeric = not source or isinstance(value, (int, float))
        look = self.fmt(locked=False, bg_color=color, border=1, border_color=INPUT_EDGE, bold=True, align="left" if source else "center", num_format="General" if numeric else "@")
        self.write(row, col, value, look, last)
        if source:
            listed = source[1:] if isinstance(source, str) else '"' + ",".join(str(x) for x in source) + '"'
            if len(listed) > 255:
                raise ValueError(f"{name}: a list of texts has at most 255 characters; put it in a column")
            kind, title, rule = 'type="list"', "Not in the list", f"<formula1>{escape(listed)}</formula1>"
        else:
            kind, title, rule = 'type="decimal" operator="greaterThanOrEqual"', "Not a number", f"<formula1>{least:g}</formula1>"
        self.grid.validations.append(f'<dataValidation {kind} allowBlank="1" showInputMessage="1" showErrorMessage="1" errorTitle="{title}" error={quoteattr(message[:225])} '
                                     f'sqref="{cell(row, col)}">{rule}</dataValidation>')

    def typed(self, name: str, box: str) -> str:
        """The entry of a yellow cell for a search with MATCH: ``*``, ``?`` and ``~`` lose their meaning, and an empty cell finds nothing."""
        text = box
        for sign in "~*?":
            text = f'SUBSTITUTE({text},"{sign}","~{sign}")'
        return self.value(name, f'=IF({box}="","-",IF(ISNUMBER({box}),{box},{text}))', f"What to look for: the yellow cell {box}")

    # -- the hidden sheet of this tab
    @property
    def calc(self) -> Calc:
        return self.shop.calc(f"{self.tab.name} calc", self.tab.prefix)

    def value(self, name: str, formula, what: str) -> str:
        return self.calc.value(name, formula, what)

    def column(self, head: str, cells, name: str | None = None) -> Column:
        return self.calc.column(head, cells, name)

    # -- conditional formats
    def rule(self, where: tuple[int, int, int, int], criteria: str, **look) -> None:
        """A conditional format: ``criteria`` is written for the first cell of the area (rows and columns from 0, last ones included)."""
        if re.search(r"[!\[]|INDEX\(|INDIRECT|OFFSET", criteria):
            raise ValueError(f"a conditional format reads only cells of its own tab and names of single cells: {criteria}")
        r1, c1, r2, c2 = where
        self.rules.append((cell(r1, c1) + (f":{cell(r2, c2)}" if (r1, c1) != (r2, c2) else ""), criteria.lstrip("="), self.shop.dxf(**look)))

    def mark(self, where, criteria: str, good: bool, num_format: str | None = None) -> None:
        """Green for good, red for bad. Color alone says nothing to some readers: the number format brings the arrow."""
        fill, text = GOOD if good else BAD
        self.rule(where, criteria, bg_color=fill, font_color=text, bold=True, **({"num_format": num_format} if num_format else {}))

    def mark_ranks(self, where, swap: str = "FALSE", when: str = "TRUE") -> None:
        """Green for the first 5 of the 32 teams and red for the last 5, once all have played (``nba_ranked``); the other way round where
        ``swap`` is true, and only where ``when`` is true. The rank itself is in the cell, so the color is not alone."""
        at = cell(where[0], where[1])
        first, last = f"{at}<=5", f"{at}>={TEAMS - 4}"
        for good, shown, swapped in ((True, first, last), (False, last, first)):
            self.mark(where, f"=AND(nba_ranked>={TEAMS},ISNUMBER({at}),{when},IF({swap},{swapped},{shown}))", good)

    def few(self, where, criteria: str) -> None:
        """Grey and slanted: too few games. Call it before other marks, which it goes before."""
        self.rule(where, criteria, font_color=GREY, italic=True, bold=False)

    def scale(self, where: tuple[int, int, int, int], low: str = palette.CARD, high: str = palette.SOFT) -> None:
        """The higher the number, the darker the cell. It counts after all rules."""
        self.scales.append((f"{cell(where[0], where[1])}:{cell(where[2], where[3])}", argb(low), argb(high)))

    # -- charts
    def chart(self, row: int, col: int, chart: Chart) -> None:
        self.charts.append((row, col, chart))

    # -- the part of the file
    def xml(self) -> str:
        g, (down, across) = self.grid, self.freeze
        rows = ""
        for r in sorted(set(g.cells) | {r + 1 for r in self.rows}):
            height, hidden = self.rows.get(r - 1, (None, False))
            rows += (f'<row r="{r}"' + (f' ht="{height:g}" customHeight="1"' if height else "") + ' hidden="1"' * hidden + ">"
                     + "".join(g._cell(f"{col_letter(c)}{r}", *g.cells[r][c]) for c in sorted(g.cells.get(r, {}))) + "</row>")
        page, cols, c = self.fmt(), "", 0                 # the page color also right of and below the content
        for at, (w, hidden) in sorted(self.columns.items()):
            cols += f'<col min="{c + 1}" max="{at}" width="9.140625" style="{page}"/>' if at > c else ""
            cols += f'<col min="{at + 1}" max="{at + 1}" width="{int(w * 7 + 5) / 7:.5g}" style="{page}"' + ' hidden="1"' * hidden + ' customWidth="1"/>'
            c = at + 1
        cols += f'<col min="{c + 1}" max="{book.LAST_COLUMN}" width="9.140625" style="{page}"/>'
        view = f'<selection activeCell="{self.active}" sqref="{self.active}"/>'
        if down or across:
            pane = "bottomRight" if down and across else "bottomLeft" if down else "topRight"
            view = (f"<pane{f' xSplit={chr(34)}{across}{chr(34)}' if across else ''}{f' ySplit={chr(34)}{down}{chr(34)}' if down else ''} topLeftCell=\"{cell(down, across)}\" activePane=\"{pane}\" state=\"frozen\"/>"
                    f'<selection pane="{pane}" activeCell="{self.active}" sqref="{self.active}"/>')
        conditions = "".join(f'<conditionalFormatting sqref="{ref}"><cfRule type="expression" dxfId="{dxf}" priority="{n}"><formula>{escape(f)}</formula></cfRule></conditionalFormatting>'
                             for n, (ref, f, dxf) in enumerate(self.rules, 1))
        conditions += "".join(f'<conditionalFormatting sqref="{ref}"><cfRule type="colorScale" priority="{n}"><colorScale><cfvo type="min"/><cfvo type="max"/><color rgb="{low}"/><color rgb="{high}"/></colorScale></cfRule></conditionalFormatting>'
                              for n, (ref, low, high) in enumerate(self.scales, len(self.rules) + 1))
        links = "".join(f'<hyperlink ref="{ref}" location={quoteattr(target)} display={quoteattr(text)}/>' for ref, target, text in g.links)
        return (f'{XML_DECL}<worksheet xmlns="{NS_MAIN}" xmlns:r="{NS_REL}"><sheetPr><tabColor rgb="{tab_names.color(self.tab.name)}"/><pageSetUpPr fitToPage="1"/></sheetPr>'
                f'<sheetViews><sheetView showGridLines="0" workbookViewId="0">{view}</sheetView></sheetViews><sheetFormatPr defaultRowHeight="15"/>'
                + f'<cols>{cols}</cols><sheetData>{rows}</sheetData><sheetProtection sheet="1" objects="1" scenarios="1" formatColumns="0" formatRows="0"/>'
                + (f'<mergeCells count="{len(g.merges)}">' + "".join(f'<mergeCell ref="{m}"/>' for m in g.merges) + "</mergeCells>" if g.merges else "")
                + conditions + (f'<dataValidations count="{len(g.validations)}">{"".join(g.validations)}</dataValidations>' if g.validations else "")
                + (f"<hyperlinks>{links}</hyperlinks>" if links else "")
                + '<pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75" header="0.3" footer="0.3"/><pageSetup orientation="landscape" fitToHeight="0"/>'
                + ('<drawing r:id="rId1"/>' if self.charts else "") + "</worksheet>")


# ---------------------------------------------------------------- the hidden sheet that all tabs may read
def lists(shop: Shop) -> None:
    """All players from A to Z. Excel 2019 cannot sort with a formula, so each name becomes numbers: 8 signs, then 6 more, then its place."""
    calc = shop.calc(SHARED, "nba")
    value, column = calc.value, calc.column
    value("nba_count", "=COUNT(x_first)", "Players and D/STs with a game since 2017")
    value("nba_ranked", '=COUNTIFS(DefenseRanks[season],g_cur,DefenseRanks[setting],"all",DefenseRanks[position],"ALL")', "Teams with a game in the regular season that the tabs show")
    value("nba_coming", "=COUNT(Upcoming[season])", "Coming games")
    shop.name("nba_games", "Upcoming[game]", "nba")
    n = range(1, PLAYERS + 1)
    row = column("Player: first row in PlayerGames", [f"=INDEX(x_first,{i})" for i in n])
    name = column("Name", [f'=IF({row.letter}{{r}}="","",INDEX(PlayerGames[player],{row.letter}{{r}}))' for _ in n])

    here = lambda c: c.area.split("!")[1]          # without the name of the sheet: it is this one

    def signs(first: int, last: int) -> str:
        code = lambda i: f'CODE(MID(UPPER({name.letter}{{r}})&"{" " * 14}",{i},1))-32'
        out = code(first)
        for i in range(first + 1, last + 1):
            out = f"({out})*64+{code(i)}"
        return out
    one = column("Signs 1 to 8 as a number", [f'=IF({row.letter}{{r}}="","",{signs(1, 8)})' for _ in n])
    two = column("Place by these, then signs 9 to 14", [f'=IF({row.letter}{{r}}="","",COUNTIF({here(one)},"<"&{one.letter}{{r}})*68719476736+{signs(9, 14)})' for _ in n])
    three = column("Place by all 14, then the row", [f'=IF({row.letter}{{r}}="","",COUNTIF({here(two)},"<"&{two.letter}{{r}})*10000+{{r}})' for _ in n])
    at = column("A to Z: row on this sheet", [f'=IF({i}>nba_count,"",MOD(SMALL({here(three)},{i}),10000))' for i in n])
    get = lambda source, a=at: f"INDEX(${source.letter}$1:${source.letter}${source.last},{a.letter}{{r}})"
    if_there = lambda x: f'=IF({at.letter}{{r}}="","",{x})'
    plain = column("Name", [if_there(get(name)) for _ in n])
    first = column("First row in PlayerGames", [if_there(get(row)) for _ in n])
    last = column("Last row", [if_there(f"IF({at.letter}{{r}}-2=nba_count,g_rows,INDEX(${row.letter}$1:${row.letter}${row.last},{at.letter}{{r}}+1)-1)") for _ in n])
    more = [column(head, [if_there(f"INDEX(PlayerGames[{c}],{first.letter}{{r}})") for _ in n]) for head, c in (("Position", "position"), ("Latest team", "team"), ("Latest season", "season"))]
    p, q = plain.letter, more[0].letter                  # two players with one name: the position tells them apart
    label = column("Player", [if_there(f'{p}{{r}}&IF(OR({p}{{r}}={p}{r - 1},{p}{{r}}={p}{r + 1})," ("&{q}{{r}}&")","")') for r in range(3, 3 + PLAYERS)])
    for name_, c in (("nba_players", label), ("nba_first", first), ("nba_last", last), ("nba_position", more[0]), ("nba_team", more[1]), ("nba_season", more[2])):
        shop.name(name_, f"{c.at(3)}:INDEX({c.area},MAX(1,nba_count))", "nba")
    # Every team: its latest weeks with statistics, in the season of the tabs
    codes = column("Position", CHOSEN, "nba_codes").area
    fp = span("fp_games_ago", "INDEX(t_first,{t})", "INDEX(t_first,{t})+INDEX(t_games,{t})-1", "TeamGames")
    since = {}
    for count, name_ in ((WEEKS, "nba_since"), (LATELY, "nba_lately")):
        there = f"INDEX(t_first,{{t}})+MATCH({count},{fp},0)-1"
        since[count] = column(f"Week from which its last {count} games count", [
            f'=IF(has_data,IFERROR(IF(INDEX(TeamGames[season],{there})=g_cur,INDEX(TeamGames[week],{there}),0),0),0)'.replace("{t}", str(t)) for t in range(1, TEAMS + 1)], name_)
    # Players whose latest game was for the team in one of its last 3 games, in one number: the team, and the place of the player from A to Z
    column("Players who may be listed", [
        f"=IF({i}>nba_count,\"\",IF(INDEX(nba_season,{i})<>g_cur,\"\",IFERROR(IF(INDEX(PlayerGames[week],INDEX(nba_first,{i}))<{since[LATELY].pick(f'MATCH(INDEX(nba_team,{i}),t_code,0)')},\"\","
        f"MATCH(INDEX(nba_team,{i}),t_code,0)*{KEYS}+0*MATCH(INDEX(nba_position,{i}),{codes},0)+{i}),\"\")))" for i in n], "nba_may")


# ---------------------------------------------------------------- the values of the formulas
class Engine(screens.Calculator):
    """The calculator of ``one_screens.py`` with more functions, and faster over long columns."""

    def __init__(self, sheets, names, functions: dict[str, Callable]) -> None:
        super().__init__(sheets, names)
        self.hits: dict[tuple, list[int]] = {}
        self.sorted: dict[tuple, list[float]] = {}
        for name, f in functions.items():
            setattr(self, "f_" + name, lambda *args, f=f: f(self, *args))

    def load(self, data, given, today) -> None:
        super().load(data, given, today)
        self.hits.clear()

    @staticmethod
    def _criterion(c) -> Callable:
        if isinstance(c, str) and (m := re.fullmatch(r"<>([^*?~]*)", c)) and not re.fullmatch(r"-?\d+(\.\d+)?", m[1]):
            return lambda v: not (("" if v is None else v) == m[1] or isinstance(v, str) and v.lower() == m[1].lower())
        return screens.Calculator._criterion(c)

    def _rows(self, args) -> list[int]:
        """The same rows, but each search in a table is kept."""
        parts = []
        for a, b in zip(args[::2], args[1::2], strict=True):
            ref, want = a(), self.scalar(b())
            test = self._criterion(want)
            if any(ref.column is r.column for r in self.refs.values()):
                key = (ref.column, ref[1:], type(want), want)
                if key not in self.hits:
                    self.hits[key] = [i for i, v in enumerate(ref.list()) if test(v)]
                parts.append((self.hits[key], ref, test))
            else:
                parts.append(([i for i, v in enumerate(ref.list()) if test(v)], ref, test))
        if len({(p.r2 - p.r1 + 1) * (p.c2 - p.c1 + 1) for _, p, _ in parts}) != 1:
            raise ValueError("ranges of different size")
        parts.sort(key=lambda x: len(x[0]))
        found = parts[0][0]
        for hits, ref, test in parts[1:]:
            if ref.c1 != ref.c2:
                have = set(hits)
                found = [i for i in found if i in have]
            else:
                values, start = ref.column(ref.c1), ref.r1 - ref.base
                values = values if isinstance(values, list) else ref.list()
                start = start if isinstance(ref.column(ref.c1), list) else 0
                found = [i for i in found if test(values[start + i])]
        return found

    def _picked(self, ref, args) -> list[float]:
        rows, ref = self._rows(args), ref()
        if ref.c1 != ref.c2 or not isinstance(ref.column(ref.c1), list):
            values, start = ref.list(), 0
        else:
            values, start = ref.column(ref.c1), ref.r1 - ref.base
        out = (values[start + i] for i in rows)
        return [v for v in out if isinstance(v, (int, float)) and not isinstance(v, bool)]

    def _in_order(self, ref) -> list[float]:
        key = ref.column, ref[1:]
        if key not in self.sorted:
            self.sorted[key] = sorted(v for v in ref.list() if isinstance(v, (int, float)) and not isinstance(v, bool))
        return self.sorted[key]

    def f_COUNTIF(self, ref, want):
        c = self.scalar(want())
        if isinstance(c, str) and (m := re.fullmatch(r"<(-?\d+(?:\.\d+)?)", c)):
            return bisect_left(self._in_order(ref()), float(m[1]))
        return len(self._rows((ref, lambda: c)))

    def f_SMALL(self, ref, n):
        values, n = self._in_order(ref()), int(self.number(n()))
        if not 1 <= n <= len(values):
            raise screens.ExcelError("#NUM!")
        return values[n - 1]

    def f_ROWS(self, ref):
        return ref().r2 - ref().r1 + 1

    def f_CODE(self, x):
        text = self._text(x)
        if not text or ord(text[0]) > 126:
            raise NotImplementedError(f"CODE of {text[:1]!r}")
        return ord(text[0])

    def f_LEN(self, x):
        return len(self._text(x))

    def f_LOWER(self, x):
        return self._text(x).lower()

    def f_TRIM(self, x):
        return " ".join(p for p in self._text(x).split(" ") if p)

    def f_RIGHT(self, x, n):
        n = int(self.number(n()))
        return self._text(x)[-n:] if n else ""

    def f_REPT(self, x, n):
        return self._text(x) * int(self.number(n()))

    def f_WEEKDAY(self, x):
        return self._day(x).isoweekday() % 7 + 1
