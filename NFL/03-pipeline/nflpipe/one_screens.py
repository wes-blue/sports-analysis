"""The tabs people use in the one workbook (roadmap 4.0, stage 5): Home, Team Matchup, Game Bets, Props 1 Player, Player History, Glossary.

``build`` returns the sheets, their charts and the defined names; ``one_workbook.build_parts`` puts them into the package.
The hidden tab ``Lists`` holds everything between the tables and the screens: drop-down lists, the state of every tab, and
the rows of the tables that belong to a pick.

Rules the formulas keep:

* Classic functions only (Excel 2010 and later, phones): no array formulas, no FILTER, XLOOKUP or LET, no macros. ``TODAY``
  is the only volatile function, and only the dark bars and the notes on Home depend on it.
* ``TEXT`` is not used: its codes depend on the language of Excel. ``FIXED`` and ``CHOOSE`` give the same in every language.
* ``PlayerGames`` is never searched per cell. It is sorted by player, newest game first, so a player's games are one block
  ``INDEX(column,first):INDEX(column,last)``. The same holds for a team in ``TeamGames``.
* A block formula that has nothing to show gives "". A chart gets #N/A, which draws nothing, instead of a false 0.

Every formula stores its value, because Protected View and some phones do not calculate. ``Calculator`` (last section) works
the values out from the formulas themselves; ``tests/test_one_screens.py`` compares them with an independent calculation and
with LibreOffice.

Standard library only; no clock: "today" is the day on which the data was built.
"""

from __future__ import annotations

import operator
import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Callable, NamedTuple
from xml.sax.saxutils import escape, quoteattr

from . import one_tables as tables
from . import one_workbook as book
from . import palette, tab_names
from . import rows as ruled
from .export_xlsx import NS_MAIN, NS_REL, XML_DECL, col_letter
from .matchup import FRANCHISES

F = book.F
TEAM_NAMES = {
    "ARI": "Cardinals", "ATL": "Falcons", "BAL": "Ravens", "BUF": "Bills", "CAR": "Panthers", "CHI": "Bears", "CIN": "Bengals",
    "CLE": "Browns", "DAL": "Cowboys", "DEN": "Broncos", "DET": "Lions", "GB": "Packers", "HOU": "Texans", "IND": "Colts",
    "JAX": "Jaguars", "KC": "Chiefs", "LA": "Rams", "LAC": "Chargers", "LV": "Raiders", "MIA": "Dolphins", "MIN": "Vikings",
    "NE": "Patriots", "NO": "Saints", "NYG": "Giants", "NYJ": "Jets", "PHI": "Eagles", "PIT": "Steelers", "SEA": "Seahawks",
    "SF": "49ers", "TB": "Buccaneers", "TEN": "Titans", "WAS": "Commanders"}
assert set(TEAM_NAMES) == FRANCHISES
TEAMS = [f"{code} {name}" for code, name in sorted(TEAM_NAMES.items())]

ANY_TWO, SAME_GAME, NEXT_OPPONENT = "Any two teams", f"Same game as on {tab_names.MATCHUP}", "Next opponent"
WHERE = ("Home team's stadium", "Neutral site")
SHOW = (("This season - all games", "all"), ("Home games", "home"), ("Away games", "away"), ("Last 5 games", "last 5"), ("Last 3 games", "last 3"))
POSITIONS = (("QB", "Quarterbacks", "quarterback"), ("RB", "Running backs", "running back"), ("WR", "Wide receivers", "wide receiver"),
             ("TE", "Tight ends", "tight end"), ("K", "Kickers", "kicker"))
CODES = [p for p, _, _ in POSITIONS]
ROUNDS = (("WC", "Wild card"), ("DIV", "Divisional"), ("CON", "Conf. final"), ("SB", "Super Bowl"))
# What Props 1 Player can count: (label, column, in a sentence)
STATS = (("Passing yards", "passing_yards", "passing yards"), ("Passing touchdowns", "passing_tds", "passing touchdowns"),
         ("Completions", "completions", "completions"), ("Pass attempts", "attempts", "pass attempts"),
         ("Interceptions", "passing_interceptions", "interceptions"), ("Rushing yards", "rushing_yards", "rushing yards"),
         ("Carries", "carries", "carries"), ("Rushing touchdowns", "rushing_tds", "rushing touchdowns"),
         ("Receiving yards", "receiving_yards", "receiving yards"), ("Catches", "receptions", "catches"), ("Targets", "targets", "targets"),
         ("Receiving touchdowns", "receiving_tds", "receiving touchdowns"), ("Field goals made", "fg_made", "field goals"),
         ("Extra points made", "pat_made", "extra points"), ("Fantasy points", "fantasy_points", "fantasy points"))
_CATCHER = ("Receiving yards", "Catches", "Targets", "Receiving touchdowns", "Rushing yards", "Fantasy points")
STATS_OF = {
    "QB": ("Passing yards", "Passing touchdowns", "Completions", "Pass attempts", "Interceptions", "Rushing yards", "Rushing touchdowns", "Fantasy points"),
    "RB": ("Rushing yards", "Carries", "Rushing touchdowns", "Catches", "Targets", "Receiving yards", "Receiving touchdowns", "Fantasy points"),
    "WR": _CATCHER, "TE": _CATCHER, "K": ("Field goals made", "Extra points made", "Fantasy points")}
# The three columns beside the statistic in the lists of games: (heading, column, column to add)
BESIDE = {"QB": (("Pass attempts", "attempts", ""), ("Completions", "completions", ""), ("Touchdowns", "passing_tds", "rushing_tds")),
          "RB": (("Carries", "carries", ""), ("Catches", "receptions", ""), ("Touchdowns", "rushing_tds", "receiving_tds")),
          "WR": (("Targets", "targets", ""), ("Catches", "receptions", ""), ("Touchdowns", "receiving_tds", "rushing_tds")),
          "TE": (("Targets", "targets", ""), ("Catches", "receptions", ""), ("Touchdowns", "receiving_tds", "rushing_tds")),
          "K": (("Field goals made", "fg_made", ""), ("Field goals missed", "fg_missed", ""), ("Extra points made", "pat_made", ""))}
# The columns of Player History: six of the season table (G H I, K L M), then column E and N of the week table
_LOST = ("Fumbles lost", "fumbles_lost_total")
COLUMNS_OF = {
    "QB": (("Passing yards", "passing_yards"), ("Passing touchdowns", "passing_tds"), ("Interceptions", "passing_interceptions"),
           ("Rushing yards", "rushing_yards"), ("Rushing TDs", "rushing_tds"), _LOST),
    "RB": (("Rushing yards", "rushing_yards"), ("Carries", "carries"), ("Rushing touchdowns", "rushing_tds"),
           ("Receiving yards", "receiving_yards"), ("Receiving TDs", "receiving_tds"), _LOST),
    "WR": (("Receiving yards", "receiving_yards"), ("Catches", "receptions"), ("Receiving touchdowns", "receiving_tds"),
           ("Rushing yards", "rushing_yards"), ("Rushing TDs", "rushing_tds"), _LOST),
    "K": (("Field goals made", "fg_made"), ("Field goals missed", "fg_missed"), ("Extra points made", "pat_made"),
          ("Extra points missed", "pat_missed"), ("", ""), ("", ""))}
COLUMNS_OF["TE"] = COLUMNS_OF["WR"]
PAIR_OF = {"QB": ("Completed / thrown", "completions", "attempts"), "RB": ("Catches / targets", "receptions", "targets"),
           "WR": ("Catches / targets", "receptions", "targets"), "TE": ("Catches / targets", "receptions", "targets"), "K": ("", "", "")}
LAST_OF = {"QB": ("Carries", "carries"), "RB": ("", ""), "WR": ("Carries", "carries"), "TE": ("Carries", "carries"), "K": ("", "")}

# How many rows are kept ready. The tests fail long before the data outgrows one of them.
GAMES_LISTED, HOME_GAMES, MEETINGS, SEASONS, PLAYERS, CAREER = 40, 16, 26, 11, 2700, 250
TEAM_ROWS, PROP_PLAYERS, TEAM_PLAYERS, WEEKS, LAST_GAMES, AGAINST, RECENT = 340, 60, 110, 22, 20, 26, 45
FEW, FEW_MEETINGS = 5, 3
ABSENT = 3                                                   # games of his team without him, from which a tab warns
KICKOFF_YEAR = 2025
KICKOFF = "New kickoff rule in 2025: D/ST fantasy points are about half higher since then. "
SOURCE = "nflverse (github.com/nflverse), CC BY 4.0, modified"
UP = "↑ Back to the top"


class Picks(NamedTuple):
    """The yellow boxes. ``None`` for a game: the first coming game; for a season: the latest."""

    game: str | None = None
    away: object = "KC Chiefs"
    home: object = "BUF Bills"
    where: object = WHERE[0]
    show: object = SHOW[0][0]
    prop_team: object = "SEA Seahawks"
    prop_player: object = "Jaxon Smith-Njigba (WR)"
    prop_stat: object = "Receiving yards"
    prop_line: object = 99.5
    prop_opponent: object = NEXT_OPPONENT
    bet_game: object = SAME_GAME
    team: object = "BUF Bills"
    position: object = "QB"
    player: object = "Josh Allen"
    season: object = None


class Built(NamedTuple):
    sheets: dict[str, str]                               # tab: worksheet XML; a tab with a chart has the relationship rId1 to its drawing
    drawings: dict[str, tuple[str, str]]                 # tab: drawing XML (with rId1 to the chart) and chart XML
    names: dict[str, str]                                # defined name: what it refers to
    values: dict[str, dict[str, object]]                 # tab: cell: value, for the tests
    made: Screens | None = None                          # for the tabs that build on these (nba_tabs)


# ---------------------------------------------------------------- pieces of formulas
def lit(text: str) -> str:
    """A text in a formula. Excel allows 255 characters in one piece."""
    return "&".join('"' + text[i:i + 200].replace('"', '""') + '"' for i in range(0, len(text), 200)) or '""'


def para(text: str) -> str:
    """The same for a text with several lines."""
    return lit(text).replace("\n", '"&CHAR(10)&"')


def one(x: str) -> str:
    """One decimal as text. The inner ROUND: 110.1/6 is stored as 18.3499999999999979, which not every program shows as 18.4."""
    return f"FIXED(ROUND({x},9),1,TRUE)"


def signed(x: str) -> str:
    return f'IF({x}>0,"+","")&{x}'


def day_text(d: str) -> str:
    """"Nov 3, 2022"."""
    return f'MID("JanFebMarAprMayJunJulAugSepOctNovDec",MONTH({d})*3-2,3)&" "&DAY({d})&", "&YEAR({d})'


def ordinal(n: str) -> str:
    return f'{n}&IF(AND(MOD({n},100)>10,MOD({n},100)<14),"th",CHOOSE(MIN(MOD({n},10),4)+1,"th","st","nd","rd","th"))'


def few(n: str, limit: int = FEW) -> str:
    return f'IF(AND({n}>0,{n}<{limit})," (few)","")'


def games_word(n: str) -> str:
    return f'{n}&IF({n}=1," game"," games")'


def game_in(table: str, row: str) -> str:
    """"Week 9" or the name of the playoff round, for a row of a table with ``game_type``."""
    kind = f"INDEX({table}[game_type],{row})"
    return "".join(f'IF({kind}="{code}","{name}",' for code, name in ROUNDS) + f'"Week "&INDEX({table}[week],{row})' + ")" * len(ROUNDS)


def block(column: str, side: str, table: str = "TeamGames") -> str:
    """The rows of one team or player: from the row in the name ``<side>f`` to the row in ``<side>l``."""
    return f"INDEX({table}[{column}],{side}f):INDEX({table}[{column}],{side}l)"


def _criteria(side: str, crit) -> str:
    return ",".join(f"{block(c, side)},{x}" for c, x in crit)


def n_games(side: str, crit, value: str) -> str:
    """How many games of a team fit and have a number in ``value``."""
    return f'COUNTIFS({_criteria(side, (*crit, (value, NUMBER)))})'


NUMBER = '">=-99999"'                                    # a criterion that every number meets and an empty cell does not


def average(side: str, crit, value: str) -> str:
    return f"AVERAGEIFS({block(value, side)},{_criteria(side, (*crit, (value, NUMBER)))})"


def table_cell(column: str, row: str, table: str = "TeamGames") -> str:
    return f"INDEX({table}[{column}],{row})"


# ---------------------------------------------------------------- the sheets
class Grid(book.Sheet):
    """A sheet whose formulas may have an error as their value."""

    def _cell(self, ref: str, value, style: int) -> str:
        if isinstance(value, F) and isinstance(value.value, ExcelError):
            return f'<c r="{ref}" s="{style}" t="e"><f>{escape(value.text)}</f><v>{value.value.args[0]}</v></c>'
        return super()._cell(ref, value, style)


class Screen(Grid):
    """A designed tab: protected without a password, only its yellow boxes can be changed."""

    chart: Chart | None = None

    def f(self, ref: str, formula: str, style: int) -> None:
        self.put(ref, F(formula, None), style)

    def wide(self, first: str, last: str, row: int, formula: str, style: int) -> None:
        self.span(first, last, row, F(formula, None), style)

    def area(self, ref: str, value, style: int) -> None:
        """A merged area over several rows."""
        a, b = ref.split(":")
        (c1, r1), (c2, r2) = ((book._col(m[1]), int(m[2])) for m in (re.fullmatch(r"([A-Z]+)(\d+)", x) for x in (a, b)))
        for r in range(r1, r2 + 1):
            for c in range(c1, c2 + 1):
                self.put(f"{col_letter(c)}{r}", value if (r, c) == (r1, c1) else None, style)
        self.merges.append(ref)

    def choice(self, ref: str, source: str, title: str, prompt: str) -> None:
        self.validations.append(
            '<dataValidation type="list" allowBlank="0" showInputMessage="1" showErrorMessage="1" errorTitle="Not in the list" error="Choose a value from the list." '
            f"promptTitle={quoteattr(title)} prompt={quoteattr(prompt)} sqref=\"{ref}\"><formula1>{escape(source)}</formula1></dataValidation>")

    def xml(self, selected: bool, active: str) -> str:
        text = super().xml(selected, active)
        text = text.replace("</sheetData>", '</sheetData><sheetProtection sheet="1" objects="1" scenarios="1"/>', 1)
        if self.chart:
            text = text.replace("</worksheet>", '<drawing r:id="rId1"/></worksheet>')
        return text


class Skin:
    """The styles of the mock-up that ``Looks`` does not have, and the conditional formats."""

    def __init__(self, st: book.Styles) -> None:
        ink, page, card, alt, head, grid, quiet, link = book.TEXT, book.PAGE, book.CARD, book.ALT, book.HEAD, book.GRID, book.QUIET, book.LINK
        away, home, away_tint, home_tint, white, brown, good, good_text, bad, bad_text, neutral, neutral_text = map(palette.argb, (
            palette.AWAY, palette.HOME, palette.AWAY_TINT, palette.HOME_TINT, palette.SECTION_TEXT, palette.FEW, palette.GOOD, palette.GOOD_TEXT,
            palette.BAD, palette.BAD_TEXT, palette.NEUTRAL, palette.NEUTRAL_TEXT))
        line, soft = {"bottom": ruled.ROW_LINE}, {s: ("thin", grid) for s in ("left", "right", "top", "bottom")}
        self.ask = st(11, ink, bold=True, fill=alt, border=line, h="left", indent=1, wrap=True)
        self.answer = st(11, ink, bold=True, fill=card, border=line, h="left", indent=1, wrap=True)
        self.detail = st(11, ink, fill=card, border=line, h="left", indent=1, wrap=True)
        self.basis = st(10, quiet, fill=card, border=line, h="right", indent=1, wrap=True)
        self.head = st(10.5, ink, bold=True, fill=head, h="center", wrap=True)
        self.team = st(11, ink, bold=True, fill=head, h="center", wrap=True)
        self.away_head = st(11, white, bold=True, fill=away, h="center", wrap=True)
        self.home_head = st(11, white, bold=True, fill=home, h="center", wrap=True)
        self.row = st(11, ink, fill=card, border=line, h="left", indent=1)
        self.row_bold = st(11, ink, bold=True, fill=card, border=line, h="left", indent=1)
        self.row_this = st(11, ink, bold=True, fill=alt, border=line, h="left", indent=1)
        self.cell = st(11, ink, fill=card, border=line, h="center")
        self.cell_small = st(10, ink, fill=card, border=line, h="center")
        self.real = st(11, ink, fill=card, border=line, h="center", fmt="0.0")
        # A number of the away team stands on blue, one of the home team on brown.
        for side, tint in (("away", away_tint), ("home", home_tint)):
            for name, fmt in (("cell", None), ("real", "0.0"), ("gap", "+0.0;-0.0;0.0")):
                setattr(self, f"{name}_{side}", st(11, ink, fill=tint, border=line, h="center", fmt=fmt))
            setattr(self, f"small_{side}", st(10, ink, fill=tint, border=line, h="center"))
            setattr(self, f"name_{side}", st(11, ink, fill=tint, border=line, h="left", indent=1))
            setattr(self, f"big_{side}", st(12, ink, bold=True, fill=tint, border=line, h="center", wrap=True))
            setattr(self, f"says_{side}", st(11, ink, fill=tint, border=line, h="center", wrap=True))
        self.away_name = st(17, white, bold=True, fill=away, h="center")
        self.home_name = st(17, white, bold=True, fill=home, h="center")
        self.middle = st(11, ink, bold=True, fill=head, border=line, h="center", wrap=True)
        self.what = st(11, ink, fill=card, border=line, h="center", wrap=True)
        self.chip = st(11, neutral_text, fill=neutral, border=line, h="center")
        # Lists of changing length: a conditional format covers the unused rows, so they stay clean.
        self.item = st(11, ink, fill=page, h="left", indent=1)
        self.item_cell = st(11, ink, fill=page, h="center")
        self.item_bold = st(11, ink, bold=True, fill=page, h="center", fmt="#,##0.0")
        self.item_stat = st(11, ink, bold=True, fill=page, h="center")
        self.item_real = st(11, ink, fill=page, h="center", fmt="#,##0.0")
        self.item_count = st(11, ink, fill=page, h="center", fmt="#,##0")
        self.item_away, self.item_home = (st(11, ink, fill=tint, h="center", fmt="#,##0.0") for tint in (away_tint, home_tint))
        self.note = st(10.5, brown, bold=True, fill=page, h="left", indent=1)
        self.foot = st(10, quiet, italic=True, fill=page, h="left", wrap=True)
        self.off_label = st(10, ink, bold=True, fill=page, h="left", indent=1)
        self.button = st(11.5, link, bold=True, underline=True, fill=card, border=soft, h="center")
        self.groups = {g.name: st(11, ink, bold=True, fill=head, border={"left": ("thick", g.color)}, h="left", indent=1) for g in tab_names.GROUPS}
        self.sample_tick = st(11, good_text, bold=True, fill=good, border=line, h="center")
        self.sample_easy = st(10, good_text, bold=True, fill=good, border=line, h="center")
        self.sample_hard = st(10, bad_text, bold=True, fill=bad, border=line, h="center")
        self.sample_few = st(11, brown, italic=True, fill=card, border=line, h="center")
        self.go = st(10, link, underline=True, fill=page, h="left", indent=1)
        box = {s: ("thin", palette.argb(palette.INPUT_EDGE)) for s in ("left", "right", "top", "bottom")}
        self.box = self._open(st, st(11, ink, bold=True, fill=book.INPUT, border=box, h="left", indent=1))
        self.box_number = self._open(st, st(11, ink, bold=True, fill=book.INPUT, border=box, h="center"))
        self.plain = st(11, book.INK)

        def dxf(xml: str) -> int:
            st.extra_dxfs.append(f"<dxf>{xml}</dxf>")
            return len(book.DXFS) + len(st.extra_dxfs) - 1

        fill = lambda c: f'<fill><patternFill patternType="solid"><fgColor rgb="{c}"/><bgColor rgb="{c}"/></patternFill></fill>'
        font = lambda c: f'<font><b/><i val="0"/><color rgb="{c}"/></font>'
        self.TICK = dxf(font(good_text) + '<numFmt numFmtId="200" formatCode="&quot;✓ &quot;0.0"/>' + fill(good))
        self.FEW = dxf(f'<font><b val="0"/><i/><color rgb="{brown}"/></font>')
        self.EASY = dxf(font(good_text) + fill(good))
        self.HARD = dxf(font(bad_text) + fill(bad))
        off = "&quot;not used&quot;"
        self.OFF = dxf(f'<font><b val="0"/><i val="0"/><color rgb="{neutral_text}"/></font><numFmt numFmtId="201" formatCode="{off};{off};{off};{off}"/>' + fill(neutral))
        # Every second row of a list has the darker shades; which rows, says the condition
        self.AWAY, self.HOME, self.AWAY_2, self.HOME_2 = (dxf(fill(palette.argb(x))) for x in (palette.AWAY_TINT, palette.HOME_TINT, ruled.shade(palette.AWAY_TINT), ruled.shade(palette.HOME_TINT)))
        self.NOTE = dxf(fill(alt))
        self.TOTAL, self.BOLD = (dxf(bold + fill(palette.argb(ruled.shade(palette.CARD, True)))) for bold in ("", '<font><b/><i val="0"/></font>'))
        # An unused row of a list has the color of the page and no lines. Only a thin line can replace the bold one of the cell
        self.UNUSED = dxf(fill(page) + '<border>' + "".join(f'<{s} style="thin"><color rgb="{page}"/></{s}>' for s in ("left", "bottom")) + "</border>")
        # A record of 10 games or more: the sign comes from the number format, because the cell keeps its text
        self.BEATS = dxf(font(good_text) + '<numFmt numFmtId="202" formatCode="General;General;General;&quot;✓ &quot;@"/>' + fill(good))
        self.LOSES = dxf(font(bad_text) + '<numFmt numFmtId="203" formatCode="General;General;General;&quot;✗ &quot;@"/>' + fill(bad))

    @staticmethod
    def _open(st: book.Styles, index: int) -> int:
        """The same style for a cell that can be changed on a protected sheet."""
        xml = st.xfs[index].replace('applyAlignment="1">', 'applyAlignment="1" applyProtection="1">').replace("</xf>", '<protection locked="0"/></xf>')
        return st._index(st.xfs, xml)


WIDTHS = [1.14, 30.86, 13.14, 13.14, 13.14, 16.86, 13.14, 13.14, 16.86, 1.71, 12, 12, 12, 12]


class Workshop:
    """Everything the builders of the tabs share."""

    def __init__(self, strings, st: book.Styles, looks: book.Looks, tabs: list[str], data: dict[str, list[list]], picks: Picks) -> None:
        self.strings, self.looks, self.skin, self.tabs, self.data = strings, looks, Skin(st), tabs, data
        about = dict(zip(tables.COLUMNS["About"], data["About"][0])) if data["About"] else {}
        games = [r[tables.COLUMNS["Upcoming"].index("game")] for r in data["Upcoming"]]
        self.picks = picks._replace(game=picks.game if picks.game is not None else games[0] if games else ANY_TWO,
                                    season=picks.season if picks.season is not None else about.get("data_season"))
        self.names: dict[str, str] = {}
        self.sheets: dict[str, Screen] = {}
        self.lists = Grid(strings, [20, 62, 24], tab="FF7F7F7F")
        self.lists.put("A1", "Helper tab: lists behind the yellow boxes, and lookups. There is nothing to fill in or change here.", self.skin.plain)
        for ref, text in (("A2", "Name"), ("B2", "What it is"), ("C2", "Value")):
            self.lists.put(ref, text, looks.head)
        self._helper_row, self._next_column = 3, 5

    # -- the tab Lists
    def let(self, name: str, what: str, formula: str) -> str:
        """A single lookup with a defined name."""
        r = self._helper_row
        self._helper_row += 1
        self.lists.put(f"A{r}", name, self.skin.plain)
        self.lists.put(f"B{r}", what, self.skin.plain)
        self.lists.put(f"C{r}", F(formula, None), self.skin.plain)
        self.name(name, f"Lists!$C${r}")
        return name

    def name(self, name: str, ref: str) -> None:
        if name in self.names:
            raise ValueError(f"the name {name} is used twice")
        self.names[name] = ref

    def zone(self, *heads: str) -> list[str]:
        """New columns on Lists, one empty column before them. Returns their letters."""
        first = self._next_column
        self._next_column += len(heads) + 1
        letters = [col_letter(first + i) for i in range(len(heads))]
        for a, head in zip(letters, heads):
            self.lists.put(f"{a}2", F(head[1:], None) if head.startswith("=") else head, self.looks.head)
        self.lists.widths += [3] + [13] * len(heads)
        return letters

    def cell(self, ref: str, value) -> None:
        """A cell on Lists; a text that starts with "=" is a formula."""
        self.lists.put(ref, F(value[1:], None) if isinstance(value, str) and value.startswith("=") else value, self.skin.plain)

    def typed(self, name: str, box: str) -> str:
        """The entry of a yellow box for a search. ``*`` and ``?`` stand for any text in MATCH, so they are marked with ``~``."""
        text = box
        for sign in "~*?":
            text = f'SUBSTITUTE({text},"{sign}","~{sign}")'
        return self.let(name, f"What to look for: the box {box.replace('$', '')}", f'IF({box}="","-",IF(ISNUMBER({box}),{box},{text}))')

    # -- the designed tabs
    def screen(self, name: str, line1: str, line2: str, asks: str, widths: list[float] = WIDTHS, last: str = "N", title: str = "B") -> Screen:
        """A tab with its first two rows. A message about the rules comes before the second line."""
        s = self.sheets[name] = Screen(self.strings, list(widths), tab=tab_names.color(name))
        book.frame(s, self.looks, name, self.tabs, last, title)
        s.wide("B", last, 2, f"IF(Rules_State=0,Rules_Line1,{line1})&CHAR(10)&IF(Rules_State=0,Rules_Line2,IF(Rules_State<4,Rules_Line1,{line2}))", self.looks.bar)
        s.conditions.append((f"B2:{last}2", f"OR(Rules_State<4,{asks})" if asks else "Rules_State<4", book.BAR_ASKS))
        return s

    def title(self, s: Screen, row: int, text: str, note: str = "", top: bool = True) -> None:
        """The heading of a section. Texts are formulas."""
        s.wide("B", "F", row, text, self.looks.section)
        s.wide("G", "I", row, note or '""', self.looks.section_note)
        s.heights[row] = 22.5
        if top and row > 6:
            s.put(f"K{row}", UP, self.skin.go)
            s.link(f"K{row}", next(n for n, x in self.sheets.items() if x is s), "B3", UP)

    def short(self, s: Screen, row: int, height: float, question: str, answer: str, detail: str, basis: str) -> None:
        k = self.skin
        s.f(f"B{row}", question, k.ask)
        s.wide("C", "D", row, answer, k.answer)
        s.wide("E", "G", row, detail, k.detail)
        s.wide("H", "I", row, basis, k.basis)
        s.heights[row] = height

    def jumps(self, s: Screen, targets) -> None:
        name = next(n for n, x in self.sheets.items() if x is s)
        s.put("B5", "Jump to", self.looks.jump_label)
        for c in range(3, 10):
            s.put(f"{col_letter(c)}5", None, self.looks.jump)
        for c, (text, row) in enumerate(targets, 3):
            ref, value = f"{col_letter(c)}5", F(text[1:], None) if text.startswith("=") else text
            s.put(ref, value, self.looks.jump)
            s.link(ref, name, f"B{row}", "Go to the section" if text.startswith("=") else text)
        s.heights[5] = 15.75

    def pair_heads(self, s: Screen, row: int, first: str, heads, last: str, left: str, right: str) -> None:
        """Two heading rows: groups of two columns, below them the two teams."""
        k = self.skin
        s.area(f"B{row}:B{row + 1}", first, k.head)
        for a, text in zip("CEG", heads):
            b = col_letter(book._col(a) + 1)
            if text is None:
                continue
            s.span(a, b, row, text, k.head)
            s.f(f"{a}{row + 1}", left, k.away_head)
            s.f(f"{b}{row + 1}", right, k.home_head)
        s.area(f"I{row}:I{row + 1}", last, k.head)

    def ruled(self, s: Screen, first: int, last: int, cuts: str = "", high=None, strong: bool = False, columns: str = "B:I", head: int | None = None, used: bool = False) -> None:
        """The highlighted rows (without ``high``: every second one) and the lines of a table whose cells are written. ``used``: a list of
        changing length, so its rows without a text in column B stay clean."""
        ruled.draw(s, self.looks.st, ruled.Table(head or first, first, last, columns, cuts, ruled.every_second(first, last) if high is None else high, strong))
        if used:                                         # after the bar, before all other conditions: some programs use only the first match
            a, b = columns.split(":")
            s.conditions.insert(1, (f"{a}{first}:{b}{last}", f'$B{first}=""', self.skin.UNUSED))


# ---------------------------------------------------------------- Lists: what several tabs use
def common(w: Workshop) -> None:
    w.let("has_data", "All tables are loaded", "AND(" + ",".join(f"COUNT({t}[{c}])>0" for t, c in (
        ("About", "data_season"), ("PlayerGames", "season"), ("PlayerSeasons", "season"), ("TeamGames", "season"), ("DefenseRanks", "season"))) + ")")
    w.let("g_cur", "Latest season with player statistics", "IF(has_data,INDEX(About[data_season],1),0)")
    w.let("g_week", "Its latest week", "IF(has_data,INDEX(About[data_week],1),0)")
    w.let("g_base", "Season of the short versions: until week 4 the one before", "IF(AND(g_week<=4,COUNTIF(TeamGames[season],g_cur-1)>0),g_cur-1,g_cur)")
    w.let("g_next", "Season of the next game (0 = none known)", "IF(COUNT(Upcoming[season])>0,INDEX(Upcoming[season],1),0)")
    w.let("g_live", "The season is still going on", "AND(g_next=g_cur,g_cur>0)")
    w.let("g_first", "First season", "IF(has_data,MIN(TeamGames[season]),0)")
    w.let("g_rows", "Rows of PlayerGames", "COUNT(PlayerGames[season])")
    w.let("g_when", "Name of the season of the short versions", 'IF(g_base<>g_cur,"last season ("&g_base&")",IF(g_live,"this season","season "&g_cur))')
    w.let("g_ask", "The same in a question", 'IF(g_base<>g_cur,"last season",IF(g_live,"this season","in "&g_cur))')
    w.let("g_tag", "Year before a number of games, if it is not this season", 'IF(AND(g_base=g_cur,g_live),"",g_base&": ")')
    w.let("g_upto", "How new the data is", 'IF(has_data,"Data up to week "&g_week&" of "&g_cur,"")')
    w.let("g_empty", "What an empty workbook says", lit("Some tables are empty: click Data > Refresh All"))

    code, label, first, games, won, lost, tied, coming, record, bye = w.zone(
        "Team", "Name", "First row in TeamGames", "Games", "Won", "Lost", "Tied", "Next game: row in Upcoming", "Won-lost, regular season", "Week off")
    for r, text in enumerate(TEAMS, 3):
        team = text.split()[0]
        w.cell(f"{code}{r}", team)
        w.cell(f"{label}{r}", text)
        w.cell(f"{first}{r}", f"=IFERROR(MATCH({code}{r},TeamGames[team],0),0)")
        w.cell(f"{games}{r}", f"=COUNTIF(TeamGames[team],{code}{r})")
        for a, x in ((won, "W"), (lost, "L"), (tied, "T")):
            w.cell(f"{a}{r}", f'=COUNTIFS(TeamGames[team],{code}{r},TeamGames[season],MAX(g_cur,g_next),TeamGames[season_type],"REG",TeamGames[result],"{x}")')
        w.cell(f"{coming}{r}", f"=IF(COUNTIF(Upcoming[away],{code}{r})+COUNTIF(Upcoming[home],{code}{r})=0,0,"
                               f"MIN(IFERROR(MATCH({code}{r},Upcoming[away],0),9999),IFERROR(MATCH({code}{r},Upcoming[home],0),9999)))")
        w.cell(f"{record}{r}", f'={won}{r}&"–"&{lost}{r}&IF({tied}{r}>0,"–"&{tied}{r},"")')
        # The next week has games, this team has none in it, and has not played in it yet.
        w.cell(f"{bye}{r}", f"=IF({coming}{r}=0,0,IF(OR(INDEX(Upcoming[week_no],{coming}{r})=1,INDEX(Upcoming[season_type],1)<>\"REG\",COUNTIFS(TeamGames[team],{code}{r},"
                            "TeamGames[season],g_next,TeamGames[week],INDEX(Upcoming[week],1))>0),0,INDEX(Upcoming[week],1)))")
    last = 2 + len(TEAMS)
    for name, a in (("t_code", code), ("t_label", label), ("t_first", first), ("t_games", games), ("t_next", coming), ("t_record", record), ("t_bye", bye)):
        w.name(name, f"Lists!${a}$3:${a}${last}")

    listed, bets = w.zone(f"Games on {tab_names.MATCHUP}", f"Games on {tab_names.BETS}")
    w.let("g_listed", "Games of the next two weeks", f'MIN(COUNTIF(Upcoming[week_no],"<=2"),{GAMES_LISTED - 1})')
    for r in range(3, 3 + GAMES_LISTED):
        w.cell(f"{listed}{r}", ANY_TWO if r == 3 else f'=IF({r - 3}<=g_listed,INDEX(Upcoming[game],{r - 3}),"")')
        w.cell(f"{bets}{r}", SAME_GAME if r == 3 else f'={listed}{r}')
    for name, a in (("l_games", listed), ("l_bets", bets)):
        w.name(name, f"Lists!${a}$3:INDEX(Lists!${a}$3:${a}${2 + GAMES_LISTED},1+g_listed)")
    where, show, setting, most, fewest = w.zone("Where", "Show", "Setting", "Places from the top", "Places from the bottom")
    for r, x in enumerate(WHERE, 3):
        w.cell(f"{where}{r}", x)
    for r, (x, y) in enumerate(SHOW, 3):
        w.cell(f"{show}{r}", x)
        w.cell(f"{setting}{r}", y)
    for n in range(1, 41):
        place = "" if n == 1 else f"{n}{'th' if n in (11, 12, 13) else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')} "
        w.cell(f"{most}{n + 2}", place + "most")
        w.cell(f"{fewest}{n + 2}", place + "fewest")
    for name, a, n in (("l_where", where, len(WHERE)), ("l_show", show, len(SHOW)), ("l_setting", setting, len(SHOW)), ("l_most", most, 40), ("l_fewest", fewest, 40)):
        w.name(name, f"Lists!${a}$3:${a}${2 + n}")


def rank_row(season: str, setting: str, team: str, position: str) -> str:
    """The row of a defense in DefenseRanks, 0 if there is none."""
    return f'IFERROR(MATCH({season}&"|"&{setting}&"|"&{team}&"|"&{position},DefenseRanks[key],0),0)'


def verdict(value: str, league: str, rank: str, teams: str) -> str:
    """EASY, HARD or average with the place (U4). All arguments are cells or names."""
    return (f'IF(AND({rank}<=8,{league}>0,ROUND({value}-1.1*{league},9)>=0),"EASY ("&INDEX(l_most,{rank})&")",'
            f'IF(AND({rank}>{teams}-8,{league}>0,ROUND({value}-0.9*{league},9)<=0),"HARD ("&INDEX(l_fewest,{teams}+1-{rank})&")",'
            f'"average ("&INDEX(l_most,{rank})&")"))')


def teams_ranked(setting: str) -> str:
    return f'COUNTIFS(DefenseRanks[season],g_base,DefenseRanks[setting],{setting},DefenseRanks[position],"QB")'


def picked_game(w: Workshop, p: str, box: str) -> None:
    """The two teams in the text of a game: ``<p>_t1`` and ``<p>_t2``, also for a game that has left the list."""
    w.let(f"{p}_at", "Where the second team starts in the text", f'IFERROR(FIND(" at ",{box})+4,IFERROR(FIND(" v ",{box})+3,0))')
    w.let(f"{p}_t1", "First team in the text", f'IFERROR(LEFT({box},FIND(" ",{box})-1),"")')
    w.let(f"{p}_t2", "Second team in the text", f'IF({p}_at=0,"",MID({box},{p}_at,FIND(" ",{box}&" ",{p}_at)-{p}_at))')


def team_block(w: Workshop, side: str, number: str, good: str, who: str) -> None:
    """Names for a chosen team: its code and its rows in TeamGames."""
    w.let(side, who, f'IF({good},INDEX(t_code,{number}),"")')
    w.let(f"{side}f", f"{who}: first row in TeamGames", f"IF({good},INDEX(t_first,{number}),1)")
    w.let(f"{side}l", f"{who}: last row in TeamGames", f"IF({good},{side}f+INDEX(t_games,{number})-1,1)")


def kickoff(row: str) -> str:
    """"Thu Dec 24, 2026, 8:15 pm ET" for a row of Upcoming."""
    text = f"INDEX(Upcoming[kickoff],{row})"
    return f'IF(ISNUMBER(FIND(",",{text})),LEFT({text},FIND(",",{text}))&" "&YEAR(INDEX(Upcoming[gameday],{row}))&MID({text},FIND(",",{text}),20)&" ET",{text})'


def passed(row: str) -> str:
    return f"IF({row}=0,FALSE,IF(INDEX(Upcoming[gameday],{row})=\"\",FALSE,INDEX(Upcoming[gameday],{row})<TODAY()))"


PASSED = "This game's date has passed. The result is not in this copy."


# ---------------------------------------------------------------- Home
NEXT = 8 + sum(1 + len(g.tabs) for g in tab_names.GROUPS) + 1             # the row "Next games"


def home(w: Workshop) -> None:
    k, looks = w.skin, w.looks
    s = w.screen(tab_names.HOME, '"Look up NFL teams and players, 2017 to now"',
                 f'IF(has_data,g_upto&" ("&{day_text("INDEX(About[last_gameday],1)")}&"). More than 10 days old? Ask for a new copy.",g_empty)', "NOT(has_data)")
    s.span("B", "I", 3, "Start here", looks.section)
    s.span("K", "N", 3, "What the signs mean", looks.section)
    s.heights[3] = 22.5
    for r, step, text in ((4, "1  Unlock the boxes", 'Yellow bar "Protected View" at the top? Click Enable Editing. On a phone: open it in the Excel app, tap Edit.'),
                          (5, "2  Open a tab", "Click a name below, or in the top row."),
                          (6, "3  Choose in the yellow boxes", "Click a yellow box, then the small arrow. Change only the yellow boxes.")):
        s.put(f"B{r}", step, k.row_this)
        s.span("C", "I", r, text, k.row)
        s.heights[r] = 15.75
    for r, sample, style, text in ((4, "✓ 24.1", k.sample_tick, "better of the two"), (5, "31.0 (few)", k.sample_few, "fewer than 5 games"),
                                   (6, "EASY (2nd most)", k.sample_easy, "gives up a lot"), (7, "HARD (4th fewest)", k.sample_hard, "gives up little")):
        s.span("K", "L", r, sample, style)
        s.span("M", "N", r, text, looks.hint_wrap)
    w.ruled(s, 4, 6, "C", ())
    s.span("B", "I", 7, "What do you want to know?", looks.section)
    s.heights[7] = 22.5
    r = 8
    for group in tab_names.GROUPS:                       # a tab that this file does not have leaves its row empty
        s.span("B", "I", r, group.name, k.groups[group.name])
        s.heights[r] = 16.5
        for r, tab in enumerate(group.tabs, r + 1):
            s.heights[r] = 18.75
            if tab in w.tabs:
                s.put(f"B{r}", f"{tab}  →", k.button)
                s.link(f"B{r}", tab, "B4", f"{tab}  →")
                s.span("C", "I", r, tab_names.QUESTIONS[tab][0], k.row)
        w.ruled(s, r + 1 - len(group.tabs), r, "C", ())
        r += 1
    week = "INDEX(Upcoming[week],1)"
    kind = "INDEX(Upcoming[game_type],1)"
    names = "".join(f'IF({kind}="{code}","{name}",' for code, name in ROUNDS) + f'"week "&{week}' + ")" * len(ROUNDS)
    s.wide("B", "D", NEXT, f'IF(g_next=0,"No coming games in this copy","Next games: "&{names})', looks.section)
    s.span("E", "I", NEXT, "games already played are not listed; lines of the last data update; times in ET", looks.section_note)
    s.span("K", "N", 9, "Good to know", looks.section)
    s.heights[NEXT] = 22.5
    for a, text in zip("BCEFGHI", ("When", "Game", "Away team\nwon–lost", "Home team\nwon–lost", "Favorite", "Over/under", "Note")):
        s.put(f"{a}{NEXT + 1}", text, k.head)
    s.put(f"D{NEXT + 1}", None, k.head)
    s.merges.append(f"C{NEXT + 1}:D{NEXT + 1}")
    s.heights[NEXT + 1] = 28.5
    first, last = NEXT + 2, NEXT + 1 + HOME_GAMES
    for n, r in enumerate(range(first, last + 1), 1):
        s.heights[r] = 15.75
        there = f'COUNTIF(Upcoming[week_no],1)>={n}'
        cell = lambda column: f"INDEX(Upcoming[{column}],{n})"
        s.f(f"B{r}", f'IF({there},{cell("kickoff")},"")', k.item)
        s.wide("C", "D", r, f'IF($B{r}="","",{cell("away")}&IF({cell("neutral")}=1," v "," at ")&{cell("home")}&IF({cell("neutral")}=1," (neutral)",""))', k.item_stat)
        for a, side in (("E", "away"), ("F", "home")):
            s.f(f"{a}{r}", f'IF($B{r}="","",IFERROR(INDEX(t_record,MATCH({cell(side)},t_code,0)),"–"))', k.item_cell)
        spread = cell("away_spread")
        s.f(f"G{r}", f'IF($B{r}="","",IF({spread}="","not posted",IF({spread}=0,"even",IF({spread}<0,{cell("away")}&" "&{spread},{cell("home")}&" "&{cell("home_spread")}))))', k.item_cell)
        s.f(f"H{r}", f'IF($B{r}="","",IF({cell("total_line")}="","not posted",{cell("total_line")}))', k.item_cell)
        s.f(f"I{r}", f'IF($B{r}="","",IF({passed(str(n))},"date has passed",""))', k.item_cell)
    w.ruled(s, first, last, "EGI", head=NEXT + 1, used=True)
    s.conditions += [(f"I{first}:I{last}", "TRUE", k.FEW)]
    s.area("K10:N17", f"Fantasy points here follow the rules of one ESPN league, so they can differ from your own app. See {tab_names.SCORING}.\n\n"
           "This workbook shows history. It is not advice, and past results do not predict future ones. It knows nothing about injuries.\n\n"
           f"A word you do not know? Open {tab_names.GLOSSARY}.\n\nData: {SOURCE}.\nVersion: {book.TITLE}", looks.note)
    s.span("B", "I", last + 1, f"Choose one of these games in the yellow box on {tab_names.MATCHUP}. For any other game, choose Any two teams there.", k.foot)
    s.heights[last + 1] = 15.75


# ---------------------------------------------------------------- Team Matchup
class Group(NamedTuple):
    """One row of a table with groups of games: what it is called and which games count, left team and right team."""

    label: str                                           # a formula
    left: tuple
    right: tuple
    look: str = "row"                                    # style of the label
    mark: bool = True                                    # "(few)" and "✓" can appear


def groups(p: str, ago: str, bets: bool = False) -> list[Group]:
    """The rows of the tables on Team Matchup (``p`` = "m") and Game Bets ("b"). ``ago``: the column that counts back."""
    cur, at = ("season", "g_cur"), lambda v: ("venue", f'"{v}"')
    lines = [("as the favorite", ("spread", '"<0"')), ("as the underdog", ("spread", '">0"'))] if bets else []
    same = lambda label, crit, look="row", mark=True: Group(label, tuple(crit), tuple(crit), look, mark)
    places = [("at home", at("Home")), ("away", at("Away")), ("at a neutral site", at("Neutral"))]
    since = [(ago, NUMBER)]
    return [
        Group(f'"This game: "&IF({p}_neutral,"neutral site",{p}_a&" away, "&{p}_h&" home")&IF(g_base=g_cur,""," ("&g_base&")")',
              (("season", "g_base"), ("venue", f'IF({p}_neutral,"Neutral","Away")')), (("season", "g_base"), ("venue", f'IF({p}_neutral,"Neutral","Home")')), "row_this"),
        same('IF(OR(g_live,g_next=0),"This season","Season")&" ("&g_cur&")"', [cur], "row_bold"),
        *(same(f'"   {t}"', [cur, c]) for t, c in places + lines),
        same('"Last 5 games"', [(ago, '"<=5"')], "row_bold"),
        same('"Last 3 games"', [(ago, '"<=3"')], "row_bold", False),
        same('"Since "&g_first', since, "row_bold"),
        *(same(f'"   {t}"', [c]) for t, c in places + lines),
        same('"   before "&g_cur', [("season", '"<"&g_cur')]),
    ]


def counted(a: str, b: str, mark: bool = True) -> str:
    """"6 / 8", "2 (few) / 9", "1 / 1 (few)" or "none"."""
    if not mark:
        return f'IF({a}+{b}=0,"none",{a}&" / "&{b})'
    return (f'IF({a}+{b}=0,"none",IF(AND({a}<{FEW},{b}<{FEW}),{a}&" / "&{b}&" (few)",{a}&IF({a}<{FEW}," (few)","")&" / "&{b}&IF({b}<{FEW}," (few)","")))')


def record(side: str, crit) -> str:
    n = {x: f'COUNTIFS({_criteria(side, (*crit, ("result", chr(34) + x + chr(34))))})' for x in "WLT"}
    return f'{n["W"]}&"–"&{n["L"]}&IF({n["T"]}>0,"–"&{n["T"]},"")'


def comparison(w: Workshop, s: Screen, first: int, rows: list[Group], ok: str, counts: tuple[str, str], value: str, columns) -> None:
    """The rows of a table with two teams side by side.

    ``columns``: (letter of the left cell, style, function of side, criteria and the cell with the number of games). ``counts``:
    the columns of Lists that keep the number of games in the same row; the conditional formats read them.
    """
    k, (na, nb) = w.skin, counts
    p = ok[0]
    for r, g in enumerate(rows, first):
        s.heights[r] = 15.75
        s.f(f"B{r}", f'IF({ok},{g.label},"")', getattr(k, g.look))
        for a, side, crit in ((na, f"{p}_a", g.left), (nb, f"{p}_h", g.right)):
            w.cell(f"{a}{r}", f"=IF({ok},{n_games(side, crit, value)},0)")
        for letter, style, make in columns:
            for a, side, crit, n, look in ((letter, f"{p}_a", g.left, na, style + "_away"), (col_letter(book._col(letter) + 1), f"{p}_h", g.right, nb, style + "_home")):
                s.f(f"{a}{r}", f'IF({ok},IF(Lists!${n}{r}=0,"–",{make(side, crit, f"Lists!${n}{r}")}),"")', getattr(k, look))
        s.f(f"I{r}", f'IF({ok},{counted(f"Lists!${na}{r}", f"Lists!${nb}{r}", g.mark)},"")', k.cell)


def marks(w: Workshop, s: Screen, areas, counts: tuple[str, str], unmarked=()) -> None:
    """"(few)" in brown and "✓" in green. ``areas``: (first row, last row, gap for a tick, better), where ``better`` has one entry
    for each pair of columns C and D, E and F, G and H: 1 if the higher number is better, -1 if the lower, 0 for no tick."""
    k = w.skin
    skip = "".join(f",ROW()<>{r}" for r in unmarked)
    for first, last, gap, better in areas:
        games_beside(w, s, first, last, counts)
        for (a, b), sign in zip(("CD", "EF", "GH"), better):
            for x, y in ((a, b), (b, a)) if sign else ():
                s.conditions.append((f"{x}{first}:{x}{last}", tick(x, y, sign, first, gap, FEW), k.TICK))
            for x, n in zip((a, b), BESIDE_COLUMNS):
                s.conditions.append((f"{x}{first}:{x}{last}", f"AND(${n}{first}>0,${n}{first}<{FEW}{skip})", k.FEW))
        s.conditions.append((f"I{first}:I{last}", f'ISNUMBER(SEARCH("(few)",$I{first}))', k.FEW))


BESIDE_COLUMNS = ("Q", "R")                              # beside the links in row 1


def games_beside(w: Workshop, s: Screen, first: int, last: int, counts: tuple[str, str]) -> None:
    """The numbers of games from Lists in two hidden columns of the tab: its conditional formats then read cells of their own sheet."""
    for r in range(first, last + 1):
        for a, x in zip(BESIDE_COLUMNS, counts):
            s.f(f"{a}{r}", f"Lists!${x}{r}", w.looks.page)
    s.widths, s.hidden = [*s.widths[:14], *(s.widths[14:16] + [1.71] * 2)[:2], 9, 9], range(17, 19)


def tick(x: str, y: str, sign: int, row: int, gap: float, limit: int, count: str = BESIDE_COLUMNS[0]) -> str:
    """Condition for "✓" in column ``x``: two numbers, enough games, and ``x`` better than ``y`` by at least ``gap``."""
    high, low = (x, y) if sign > 0 else (y, x)
    return f"IF(AND(ISNUMBER(${x}{row}),ISNUMBER(${y}{row}),${count}{row}>={limit},${BESIDE_COLUMNS[1]}{row}>={limit}),ROUND(${high}{row}-${low}{row},9)>={gap},FALSE)"


def won_by(k: Skin, column: str, first: int, last: int, away: str, home: str, until: str = "") -> list[tuple[str, str, int]]:
    """Conditions: "KC by 3" stands on the color of KC, darker on every second row. ``away`` and ``home``: names of single cells with the two teams."""
    return _tinted(k, f"{column}{first}:{until or column}{last}", first, f'${column}{first}<>"",LEFT(${column}{first},FIND(" ",${column}{first}&" ")-1)', away, home)


def _tinted(k: Skin, area: str, first: int, test: str, away: str, home: str) -> list[tuple[str, str, int]]:
    darker = f"MOD(ROW(),2)={(first + 1) % 2}"
    return [x for t, plain, dark in ((away, k.AWAY, k.AWAY_2), (home, k.HOME, k.HOME_2)) for x in ((area, f"AND({test}={t},{darker})", dark), (area, f"AND({test}={t})", plain))]


def is_team(k: Skin, column: str, first: int, last: int, away: str, home: str, until: str = "") -> list[tuple[str, str, int]]:
    """The same for a cell with a team alone."""
    return _tinted(k, f"{column}{first}:{until or column}{last}", first, f'${column}{first}<>"",${column}{first}', away, home)


def winner(p: str, suffix: str) -> tuple[str, str]:
    """Answer and detail for "Who scores more": the averages are in the names <p>_pa<suffix> and <p>_ph<suffix>."""
    a, h, na, nh = (f"{p}_{x}{suffix}" for x in ("pa", "ph", "ca", "ch"))
    none = f"OR({na}=0,{nh}=0)"
    even = f"{one(a)}={one(h)}"
    return (f'IF({none},"–",IF({even},"Even",IF({a}>{h},{p}_a,{p}_h)))',
            f'IF({none},IF({na}=0,{p}_a,{p}_h)&" has no such game yet.",IF({even},"Both score "&{one(a)}&" points a game.",'
            f'{one(f"MAX({a},{h})")}&" points a game. "&IF({a}>{h},{p}_h,{p}_a)&" scores "&{one(f"MIN({a},{h})")}&"."))')


def matchup(w: Workshop) -> None:
    k, looks = w.skin, w.looks
    here = tab_names.at(tab_names.MATCHUP)
    box, away, where = here + "$B$4", here + "$C$4", here + "$G$4"
    w.let("m_own", f"{tab_names.MATCHUP}: any two teams", f'{box}="{ANY_TWO}"')
    for name, a in (("m_tgame", box), ("m_taway", away), ("m_thome", here + "$E$4"), ("m_twhere", where), ("m_tshow", here + "$H$29")):
        w.typed(name, a)
    w.let("m_row", "The game: row in Upcoming (0 = not in the list)", "IFERROR(MATCH(m_tgame,Upcoming[game],0),0)")
    picked_game(w, "m", "m_tgame")
    for x, cell, side, column in (("m_an", "m_taway", "m_t1", "away"), ("m_hn", "m_thome", "m_t2", "home")):
        w.let(x, f"Number of the {column} team in the list of teams",
              f"IFERROR(IF(m_own,MATCH({cell},t_label,0),MATCH(IF(m_row>0,INDEX(Upcoming[{column}],m_row),{side}),t_code,0)),0)")
    w.let("m_neutral", "Neutral site", f'IF(m_own,{where}="{WHERE[1]}",IF(m_row>0,INDEX(Upcoming[neutral],m_row)=1,ISNUMBER(FIND(" v ",{box}))))')
    w.let("m_state", "0 no data, 1 to 5 a box is empty or wrong, 6 coming game, 7 own pairing, 8 game that has left the list",
          "IF(NOT(has_data),0,IF(m_own,IF(m_an=0,2,IF(m_hn=0,3,IF(m_an=m_hn,4,IF(ISNUMBER(MATCH(m_twhere,l_where,0)),7,5)))),IF(OR(m_an=0,m_hn=0),1,IF(m_an=m_hn,4,IF(m_row>0,6,8)))))")
    w.let("m_ok", "Two different teams are chosen", "m_state>=6")
    team_block(w, "m_a", "m_an", "m_ok", "Away team")
    team_block(w, "m_h", "m_hn", "m_ok", "Home team")
    w.let("m_set", "Setting of the box Show", "IFERROR(INDEX(l_setting,MATCH(m_tshow,l_show,0)),\"\")")

    records = lambda season: f'" · Records: "&m_a&" "&INDEX(t_record,m_an)&", "&m_h&" "&INDEX(t_record,m_hn)&"{season}"'
    pairing = 'm_a&IF(m_neutral," v "," at ")&m_h'
    line1 = ('IF(m_state=0,g_empty,CHOOSE(m_state,"Choose a game in the yellow box","Choose the away team in box 2","Choose the home team in box 3","Choose two different teams",'
             f'"Choose in box 4 where they play",{pairing}&IF(m_neutral," (neutral)","")&" · "&{kickoff("MAX(m_row,1)")}&{records("")},'
             f'{pairing}&" · your own pairing"&{records(" this season")},{pairing}&" · no longer in the list of coming games"))')
    line2 = (f'IF(m_state=0,"It takes a minute or two.",IF(m_state<6,"Click the yellow box, then the small arrow.",IF(m_state=8,"It has been played, or it was moved. Choose another game in the yellow box.",'
             f'IF(AND(m_state=6,{passed("m_row")}),"{PASSED}",g_upto))))')
    s = w.screen(tab_names.MATCHUP, line1, line2, "m_state<6,m_state=8")

    s.put("B3", "1  Choose a game", looks.box_label)
    for a, b, number, text, value, source, prompt in (("C", "D", 2, "Away team", w.picks.away, "t_label", "The team that travels."),
                                                      ("E", "F", 3, "Home team", w.picks.home, "t_label", "The team that plays at home."),
                                                      ("G", "I", 4, "Where", w.picks.where, "l_where", "Home team's stadium, or a neutral site.")):
        s.wide(a, b, 3, f'IF(m_own,"{number}  ","")&"{text}"', k.off_label)
        s.span(a, b, 4, value, k.box)
        s.choice(f"{a}4", source, text, prompt)
        s.conditions.append((f"{a}4:{b}4", f"$B$4<>\"{ANY_TWO}\"", k.OFF))
    s.put("B4", w.picks.game, k.box)
    s.choice("B4", "l_games", "Choose a game", f'A game of the next two weeks, or "{ANY_TWO}".')
    s.area("K3:N4", F(f'"Yellow = your choice: click it, then the small arrow."&IF(m_own,"",{lit(f""" The grey boxes turn yellow after "{ANY_TWO}".""")})', None), looks.hint_wrap)
    s.heights.update({3: 15, 4: 18.75})

    R1, R2, R3, R4 = 14, 29, 40, 48                      # headings of the sections
    R5 = R4 + 17
    R6 = R5 + 16
    R7 = R6 + SEASONS + 4
    LAST = R7 + 3 + MEETINGS
    w.jumps(s, (("Points", R1), ("Positions", R2), ("Meetings", R3), ("Best players", R4), ("Fantasy", R5), ("Seasons", R6), ("All meetings", R7)))

    # ---- lookups for the short version
    neutral = 'IF(m_neutral,"Neutral",{})'
    kinds = (("s", "season of the short version", [("season", "g_base")], [("season", "g_base")]),
             ("v", "in this game's setting", [("season", "g_base"), ("venue", neutral.format('"Away"'))], [("season", "g_base"), ("venue", neutral.format('"Home"'))]),
             ("l", "last 5 games", [("games_ago", '"<=5"')], [("games_ago", '"<=5"')]))
    for suffix, what, left, right in kinds:
        for side, crit in (("a", left), ("h", right)):
            w.let(f"m_c{side}{suffix}", f"Games with a score, {what}", f'IF(m_ok,{n_games(f"m_{side}", crit, "points_for")},0)')
            w.let(f"m_p{side}{suffix}", f"Points per game, {what}", f'IF(m_c{side}{suffix}=0,0,{average(f"m_{side}", crit, "points_for")})')
    met = lambda *more: (("opponent", "m_h"), *more)
    w.let("m_met", "Meetings with a score", f'IF(m_ok,{n_games("m_a", met(), "points_for")},0)')
    w.let("m_metf", "Meetings with fantasy points", f'IF(m_ok,{n_games("m_a", met(), "fp_off")},0)')
    for x, res in (("m_wa", "W"), ("m_wh", "L")):
        w.let(x, f"Meetings that the {'away' if res == 'W' else 'home'} team won", f'IF(m_ok,COUNTIFS({_criteria("m_a", met(("result", chr(34) + res + chr(34))))}),0)')

    # ---- 1 and 5: points and fantasy points
    na, nb = w.zone(f"Games, away team (same rows as {tab_names.MATCHUP})", "Games, home team")
    points = groups("m", "games_ago")
    fantasy = groups("m", "fp_games_ago")
    mean = lambda column: lambda side, crit, n: average(side, crit, column)
    ok = "m_ok"
    w.title(s, R1, '"1  Who scores more?"', '"real points per game"')
    w.pair_heads(s, R1 + 1, "Which games", ("Won–lost", "Points scored", "Points allowed"), "Games\n(left / right team)", "m_a", "m_h")
    comparison(w, s, R1 + 3, points, ok, (na, nb), "points_for",
               (("C", "cell", lambda side, crit, n: record(side, crit)), ("E", "real", mean("points_for")), ("G", "real", mean("points_against"))))
    w.title(s, R5, '"5  Fantasy points of the whole team"', '"per game"')
    w.pair_heads(s, R5 + 1, "Which games", ("Offense scored", "Offense allowed", "D/ST scored"), "Games\n(left / right team)", "m_a", "m_h")
    comparison(w, s, R5 + 3, fantasy, ok, (na, nb), "fp_off", (("C", "real", mean("fp_off")), ("E", "real", mean("fpa_off")), ("G", "real", mean("fp_dst"))))
    mixed = f"AND(m_ok,g_first<{KICKOFF_YEAR},g_cur>={KICKOFF_YEAR})"
    mix_note = lit(KICKOFF + "Rows that mix seasons are not comparable with this season.")

    def orange(row: int, formula: str) -> None:
        s.wide("B", "I", row, formula, k.note)
        s.conditions.append((f"B{row}:I{row}", f'$B{row}<>""', k.NOTE))
        s.heights[row] = 16.5
    orange(R5 + 15, f'IF({mixed},{mix_note},"")')

    # ---- 6: seasons
    w.title(s, R6, '"6  Season by season"', '"fantasy points per game"')
    w.pair_heads(s, R6 + 1, "Season", ("Offense scored", "Offense allowed", "D/ST scored"), "Games\n(left / right team)", "m_a", "m_h")
    for n in range(SEASONS):
        r = R6 + 3 + n
        s.heights[r] = 15.75
        s.f(f"B{r}", f'IF(AND(m_ok,g_cur-{n}>=g_first),g_cur-{n},"")', k.row)
        for a, side in ((na, "m_a"), (nb, "m_h")):
            w.cell(f"{a}{r}", f'=IF({here}$B{r}="",0,{n_games(side, (("season", f"{here}$B{r}"),), "fp_off")})')
        for letter, column in (("C", "fp_off"), ("E", "fpa_off"), ("G", "fp_dst")):
            for a, side, x, tint in ((letter, "m_a", na, "_away"), (col_letter(book._col(letter) + 1), "m_h", nb, "_home")):
                s.f(f"{a}{r}", f'IF($B{r}="","",IF(Lists!${x}{r}=0,"–",{average(side, (("season", f"$B{r}"),), column)}))', getattr(k, "real" + tint))
        s.f(f"I{r}", f'IF($B{r}="","",{counted(f"Lists!${na}{r}", f"Lists!${nb}{r}")})', k.cell)
    w.ruled(s, R6 + 3, R6 + 2 + SEASONS, "CEGI", head=R6 + 1, used=True)
    orange(R6 + 3 + SEASONS, f'IF({mixed},{lit(KICKOFF + f"Do not compare {KICKOFF_YEAR} and later with earlier seasons.")},"")')

    # ---- 2: positions
    w.title(s, R2, 'IF(AND(m_ok,m_set=""),"2  Choose what to show in the box →","2  Which positions have it easy?")')
    s.merges.remove(f"G{R2}:I{R2}")
    s.put(f"G{R2}", "Show", looks.section_note)
    s.span("H", "I", R2, w.picks.show, k.box)
    s.choice(f"H{R2}", "l_show", "Show", "Which games of this season the block below counts.")
    head = R2 + 1
    s.area(f"B{head}:B{head + 1}", "Fantasy points per game", k.head)
    s.area(f"C{head}:C{head + 1}", "Average team gives up", k.head)
    s.wide("D", "F", head, 'IF(m_ok,"When "&m_a&" has the ball","")', k.away_head)
    s.wide("G", "I", head, 'IF(m_ok,"When "&m_h&" has the ball","")', k.home_head)
    for a, side, other, mine, theirs in (("D", "m_a", "m_h", k.away_head, k.home_head), ("G", "m_h", "m_a", k.home_head, k.away_head)):
        s.f(f"{a}{head + 1}", f'IF(m_ok,{side}&" scores","")', mine)
        s.f(f"{col_letter(book._col(a) + 1)}{head + 1}", f'IF(m_ok,{other}&" gives up","")', theirs)
        s.f(f"{col_letter(book._col(a) + 2)}{head + 1}", f'IF(m_ok,{other}&" defense is","")', theirs)
    s.heights[head + 1] = 18
    w.let("m_teams", "Teams in the ranking of that setting", f'IF(OR(NOT(m_ok),m_set=""),0,{teams_ranked("m_set")})')
    w.let("m_teams5", "Teams in the ranking of the last 5 games", f'IF(m_ok,{teams_ranked(chr(34) + "last 5" + chr(34))},0)')
    w.let("m_teamsall", "Teams in the ranking of all games", f'IF(m_ok,{teams_ranked(chr(34) + "all" + chr(34))},0)')
    for side in ("a", "h"):                              # playoff games are newer and do not count here
        w.let(f"m_new{side}", "Games after that regular season, with fantasy points",
              f'IF(m_ok,COUNTIFS({_criteria(f"m_{side}", (("season", chr(34) + ">" + chr(34) + "&g_base"), ("fp_games_ago", NUMBER)))})+'
              f'COUNTIFS({_criteria(f"m_{side}", (("season", "g_base"), ("season_type", chr(34) + "POST" + chr(34)), ("fp_games_ago", NUMBER)))}),0)')
        w.let(f"m_lim{side}", "Count back to this game", f'm_new{side}+IF(m_set="last 5",5,IF(m_set="last 3",3,99))')
        w.let(f"m_ven{side}", "Venue in that setting", 'IF(m_set="home","Home",IF(m_set="away","Away","*"))')
    ra, rh = w.zone(f"Row of the home team's defense in DefenseRanks (same rows as {tab_names.MATCHUP})", "Row of the away team's defense")
    places = [*((f"{name} ({p})", p, f"fp_{p.lower()}", "row") for p, name, _ in POSITIONS), ("All offense", "OFF", "fp_off", "row_bold"),
              ("Defense/special teams (D/ST)", "DST", "fp_dst", "row"), ("Offense + D/ST", "ALL", "fp_off+fp_dst", "row_bold")]
    for r, (text, position, columns, look) in enumerate(places, head + 2):
        s.heights[r] = 15.75
        s.put(f"B{r}", text, getattr(k, look))
        w.cell(f"{ra}{r}", f'=IF(m_teams=0,0,{rank_row("g_base", "m_set", "m_h", chr(34) + position + chr(34))})')
        w.cell(f"{rh}{r}", f'=IF(m_teams=0,0,{rank_row("g_base", "m_set", "m_a", chr(34) + position + chr(34))})')
        any_row = f"MAX(Lists!${ra}{r},Lists!${rh}{r})"
        s.f(f"C{r}", f'IF(m_ok,IF({any_row}=0,"–",{table_cell("fantasy_points_league", any_row, "DefenseRanks")}),"")', k.real)
        for a, side, x, mine, theirs in (("D", "a", ra, "away", "home"), ("G", "h", rh, "home", "away")):
            crit = (("season", "g_base"), ("season_type", '"REG"'), ("venue", f"m_ven{side}"), ("fp_games_ago", f'"<="&m_lim{side}'))
            total = "+".join(f"IFERROR({average(f'm_{side}', crit, c)},0)" for c in columns.split("+"))
            s.f(f"{a}{r}", f'IF(m_ok,IF(OR(m_set="",{n_games(f"m_{side}", crit, "fp_off")}=0),"–",{total}),"")', getattr(k, f"real_{mine}"))
            b, c = (col_letter(book._col(a) + i) for i in (1, 2))
            row = f"Lists!${x}{r}"
            s.f(f"{b}{r}", f'IF(m_ok,IF({row}=0,"–",{table_cell("fantasy_points", row, "DefenseRanks")}),"")', getattr(k, f"real_{theirs}"))
            s.f(f"{c}{r}", f'IF(m_ok,IF({row}=0,"–",{verdict(f"{b}{r}", f"$C{r}", table_cell("fantasy_points_rank", row, "DefenseRanks"), "m_teams")}),"")', getattr(k, f"small_{theirs}"))
    for a in "FI":
        ref = f"{a}{head + 2}:{a}{head + 9}"
        s.conditions += [(ref, f'LEFT(${a}{head + 2},4)="EASY"', k.EASY), (ref, f'LEFT(${a}{head + 2},4)="HARD"', k.HARD)]

    # ---- 3: averages of the meetings
    w.title(s, R3, 'IF(m_ok,"3  When "&m_a&" and "&m_h&" met","3  When they met")', '"averages since "&g_first&", playoffs included"')
    score_head = 'IF(m_ok,"Score"&CHAR(10)&m_a&"–"&m_h,"Score")'
    def meeting_heads(row: int, first: str, last: str) -> None:
        s.area(f"B{row}:B{row + 1}", first, k.head)
        s.area(f"C{row}:C{row + 1}", "Winner", k.head)
        s.area(f"D{row}:D{row + 1}", F(score_head, None), k.head)
        for a, b, text in (("E", "F", "Offense, fantasy points"), ("G", "H", "D/ST, fantasy points")):
            s.span(a, b, row, text, k.head)
            s.f(f"{a}{row + 1}", "m_a", k.away_head)
            s.f(f"{b}{row + 1}", "m_h", k.home_head)
        s.area(f"I{row}:I{row + 1}", last, k.head)
    meeting_heads(R3 + 1, "Which meetings", "Games")
    for r, (text, more, look) in enumerate((('"All meetings"', (), "row_bold"), ('"   at "&m_h', (("venue", '"Away"'),), "row"),
                                            ('"   at "&m_a', (("venue", '"Home"'),), "row"), ('"   at a neutral site"', (("venue", '"Neutral"'),), "row")), R3 + 3):
        s.heights[r] = 15.75
        crit = met(*more)
        w.cell(f"{na}{r}", f'=IF(m_ok,{n_games("m_a", crit, "points_for")},0)')
        w.cell(f"{nb}{r}", f'=IF(m_ok,{n_games("m_a", crit, "fp_off")},0)')
        n, nf = f"Lists!${na}{r}", f"Lists!${nb}{r}"
        res = lambda x: f'COUNTIFS({_criteria("m_a", (*crit, ("result", chr(34) + x + chr(34))))})'
        s.f(f"B{r}", f'IF(m_ok,{text},"")', getattr(k, look))
        s.f(f"C{r}", f'IF(m_ok,IF({n}=0,"–",m_a&" "&{res("W")}&", "&m_h&" "&{res("L")}&IF({res("T")}>0,", tie "&{res("T")},"")),"")', k.cell)
        s.f(f"D{r}", f'IF(m_ok,IF({n}=0,"–",{one(average("m_a", crit, "points_for"))}&"–"&{one(average("m_a", crit, "points_against"))}),"")', k.cell)
        for a, column, style in (("E", "fp_off", k.real_away), ("F", "fpa_off", k.real_home), ("G", "fp_dst", k.real_away), ("H", "fpa_dst", k.real_home)):
            s.f(f"{a}{r}", f'IF(m_ok,IF({nf}=0,"–",{average("m_a", crit, column)}),"")', style)
        s.f(f"I{r}", f'IF(m_ok,IF({n}=0,"none",{n}&{few(n, FEW_MEETINGS)}),"")', k.cell)
    both_eras = (f'AND(COUNTIFS({_criteria("m_a", met(("season", f"""{chr(34)}<{KICKOFF_YEAR}{chr(34)}"""), ("fp_dst", NUMBER)))})>0,'
                 f'COUNTIFS({_criteria("m_a", met(("season", f"""{chr(34)}>={KICKOFF_YEAR}{chr(34)}"""), ("fp_dst", NUMBER)))})>0)')
    w.let("m_mixed", "The meetings are from before and after the new kickoff rule", f"IF(m_ok,{both_eras},FALSE)")
    orange(R3 + 7, f'IF(m_mixed,{mix_note},"")')

    # ---- 4: best players of the meetings. One row per player on Lists: his block in PlayerGames, then his points in the meetings.
    pf, pl, pp, ga, ta, gh, th = w.zone("Player: first row in PlayerGames", "Last row", "Position number", "Meetings for the away team", "Rank value", "Meetings for the home team", "Rank value")
    for r in range(3, 3 + PLAYERS):
        prev = f"{pf}{r - 1}"
        w.cell(f"{pf}{r}", "=IF(has_data,1,\"\")" if r == 3 else
               f'=IF({prev}="","",IF({prev}>=g_rows,"",IFERROR(MATCH(1,INDEX(PlayerGames[games_ago],{prev}+1):INDEX(PlayerGames[games_ago],g_rows),0)+{prev},"")))')
        w.cell(f"{pl}{r}", f'=IF({pf}{r}="","",IF({pf}{r + 1}="",g_rows,{pf}{r + 1}-1))')
        w.cell(f"{pp}{r}", f'=IF({pf}{r}="","",IFERROR(MATCH(INDEX(PlayerGames[position],{pf}{r}),l_codes,0),0))')
        span = lambda c: f"INDEX(PlayerGames[{c}],${pf}{r}):INDEX(PlayerGames[{c}],${pl}{r})"
        for g, t, own, other in ((ga, ta, "m_a", "m_h"), (gh, th, "m_h", "m_a")):
            w.cell(f"{g}{r}", f'=IF(m_met=0,0,IF(N({pp}{r})=0,0,COUNTIFS({span("team")},{own},{span("opponent")},{other})))')
            # Position first, then the points, then the order of the table. 11 digits before and 6 after the point stay exact.
            w.cell(f"{t}{r}", f'=IF({g}{r}=0,"",{pp}{r}*10000000+1000000+ROUND(SUMIFS({span("fantasy_points")},{span("team")},{own},{span("opponent")},{other}),2)-{r}/1000000)')
    end = 2 + PLAYERS
    for name, a in (("x_first", pf), ("x_ga", ga), ("x_ta", ta), ("x_gh", gh), ("x_th", th)):
        w.name(name, f"Lists!${a}$3:${a}${end}")
    w.let("x_free", "Rows left in the list of players", f'{PLAYERS}-COUNT(x_first)')
    # The list of positions that l_codes names; Props 1 Player and Player History use it too.
    codes, = w.zone("Positions")
    for r, p in enumerate(CODES, 3):
        w.cell(f"{codes}{r}", p)
    w.name("l_codes", f"Lists!${codes}$3:${codes}${2 + len(CODES)}")

    w.title(s, R4, '"4  Best players in those meetings"', '"fantasy points per game (games played)"')
    r = R4 + 1
    s.put(f"B{r}", "Position", k.head)
    s.wide("C", "D", r, 'IF(m_ok,m_a&" players","")', k.away_head)
    s.put(f"E{r}", "Average", k.away_head)
    s.wide("F", "G", r, 'IF(m_ok,m_h&" players","")', k.home_head)
    s.put(f"H{r}", "Average", k.home_head)
    top_a, top_h, sum_a, sum_h = w.zone("Best players: row in the list, away team", "Home team", "Points in all meetings, away team", "Home team")
    first = R4 + 2
    for i, (position, name, _) in enumerate(POSITIONS, 1):
        for n in range(1, 4):
            r = first + (i - 1) * 3 + n - 1
            s.heights[r] = 15.75
            s.put(f"B{r}", f"{name} ({position})" if n == 1 else None, k.row_bold)
            for top, total, t, g, name_cell, mean_cell, side in ((top_a, sum_a, "x_ta", "x_ga", "C", "E", "away"), (top_h, sum_h, "x_th", "x_gh", "F", "H", "home")):
                low, high = i * 10_000_000, (i + 1) * 10_000_000
                w.cell(f"{top}{r}", f'=IF(m_met=0,0,IF(COUNTIFS({t},">={low}",{t},"<{high}")<{n},0,MATCH(LARGE({t},COUNTIF({t},">={high}")+{n}),{t},0)))')
                w.cell(f"{total}{r}", f'=IF({top}{r}=0,"",ROUND(INDEX({t},{top}{r})-{low + 1_000_000},2))')
                row = f"Lists!${top}{r}"
                s.wide(name_cell, "D" if name_cell == "C" else "G", r, f'IF(m_ok,IF({row}=0,"–",INDEX(PlayerGames[player],INDEX(x_first,{row}))),"")', getattr(k, f"name_{side}"))
                s.f(f"{mean_cell}{r}", f'IF(N({row})=0,"",{one(f"Lists!${total}{r}/INDEX({g},{row})")}&" ("&INDEX({g},{row})&IF(INDEX({g},{row})<{FEW_MEETINGS},", few","")&")")', getattr(k, f"cell_{side}"))
    end4 = first + 14
    for a in "EH":
        s.conditions.append((f"{a}{first}:{a}{end4}", f'ISNUMBER(SEARCH("few",${a}{first}))', k.FEW))
    w.let("m_best", "Most fantasy points of a player in the meetings", f"IF(COUNT(Lists!${sum_a}${first}:${sum_h}${end4})=0,0,MAX(Lists!${sum_a}${first}:${sum_h}${end4}))")
    w.let("m_besta", "He played for the away team", f"IF(COUNT(Lists!${sum_a}${first}:${sum_a}${end4})=0,FALSE,MAX(Lists!${sum_a}${first}:${sum_a}${end4})=m_best)")
    w.let("m_bestr", "His row in the list of players",
          f"IF(COUNT(Lists!${sum_a}${first}:${sum_h}${end4})=0,0,IF(m_besta,INDEX(Lists!${top_a}${first}:${top_a}${end4},MATCH(m_best,Lists!${sum_a}${first}:${sum_a}${end4},0)),"
          f"INDEX(Lists!${top_h}${first}:${top_h}${end4},MATCH(m_best,Lists!${sum_h}${first}:${sum_h}${end4},0))))")

    # ---- 7: every meeting
    w.title(s, R7, 'IF(g_first>0,"7  Every meeting since "&g_first,"7  Every meeting")', '"newest first"')
    orange(R7 + 1, f'IF(m_mixed,{mix_note},IF(AND(m_ok,m_met=0),"These two teams have not met since "&g_first&".",""))')
    meeting_heads(R7 + 2, "Date", "Played at")
    mr, = w.zone("Meetings: row in TeamGames")
    first = R7 + 4
    for n in range(MEETINGS):
        r, x = first + n, f"{mr}{3 + n}"
        s.heights[r] = 15.75
        prev = "m_af-1" if n == 0 else f"{mr}{2 + n}"
        w.cell(x, f'=IF(m_ok,IFERROR(MATCH(m_h,INDEX(TeamGames[opponent],{prev}+1):INDEX(TeamGames[opponent],m_al),0)+{prev},""),"")' if n == 0 else
               f'=IF({prev}="","",IF({prev}>=m_al,"",IFERROR(MATCH(m_h,INDEX(TeamGames[opponent],{prev}+1):INDEX(TeamGames[opponent],m_al),0)+{prev},"")))')
        row = f"Lists!${x}"
        g = lambda c: table_cell(c, row)
        show = lambda text: f'IF({row}="","",{text})'
        s.f(f"B{r}", show(f'{day_text(g("gameday"))}&" · "&{game_in("TeamGames", row)}'), k.item)
        s.f(f"C{r}", show(f'IF({g("margin")}="","no score yet",IF({g("margin")}=0,"Tie",IF({g("margin")}>0,m_a,m_h)&" by "&ABS({g("margin")})))'), k.item_cell)
        s.f(f"D{r}", show(f'IF({g("margin")}="","–",{g("points_for")}&"–"&{g("points_against")})'), k.item_cell)
        for a, column in (("E", "fp_off"), ("F", "fpa_off"), ("G", "fp_dst"), ("H", "fpa_dst")):
            s.f(f"{a}{r}", show(f'IF({g(column)}="","–",{g(column)})'), k.item_away if a in "EG" else k.item_home)
        s.f(f"I{r}", show(f'IF({g("venue")}="Neutral","neutral site",IF({g("venue")}="Home",m_a,m_h))'), k.item_cell)
    last = first + MEETINGS - 1
    s.conditions += won_by(k, "C", first, last, "m_a", "m_h")
    w.ruled(s, first, last, "CEGI", head=R7 + 2, used=True)
    s.span("B", "I", last + 1, f"Data: {SOURCE}: scored with the rules on {tab_names.SCORING}.", k.foot)
    s.heights[last + 1] = 15.75
    assert last + 1 == LAST + 1

    marks(w, s, [(R1 + 3, R1 + 14, 1, (0, 1, -1)), (R5 + 3, R5 + 14, 5, (1, -1, 1)), (R6 + 3, R6 + 2 + SEASONS, 5, (1, -1, 1))], (na, nb), (R1 + 9, R5 + 9))
    f3, l3 = R3 + 3, R3 + 6
    games_beside(w, s, f3, l3, (na, nb))
    for a, b in ("EF", "GH"):
        s.conditions += [(f"{x}{f3}:{x}{l3}", tick(x, y, 1, f3, 5, FEW_MEETINGS, BESIDE_COLUMNS[1]), k.TICK) for x, y in ((a, b), (b, a))]
    s.conditions += [(f"D{f3}:D{l3}", "AND(${0}{1}>0,${0}{1}<{2})".format(BESIDE_COLUMNS[0], f3, FEW_MEETINGS), k.FEW),
                     (f"E{f3}:H{l3}", "AND(${0}{1}>0,${0}{1}<{2})".format(BESIDE_COLUMNS[1], f3, FEW_MEETINGS), k.FEW),
                     (f"I{f3}:I{l3}", f'ISNUMBER(SEARCH("(few)",$I{f3}))', k.FEW)]

    # ---- the short version
    w.title(s, 6, '"The short version"', 'IF(has_data,g_when&", unless it says otherwise","")')
    game_counts = lambda a, b: f'g_tag&{a}&" and "&{b}&" games"&IF(AND({a}>0,{b}>0,MIN({a},{b})<{FEW})," (few)","")'
    show = lambda text: f'IF(m_ok,{text},"")'
    answer, detail = winner("m", "s")
    w.short(s, 7, 17.25, 'IF(has_data,"Who scores more "&g_ask&"?","Who scores more?")', show(answer), show(detail), show(game_counts("m_cas", "m_chs")))
    answer, detail = winner("m", "v")
    w.short(s, 8, 17.25, show('IF(m_neutral,"And at a neutral site?","And with "&m_h&" at home?")'), show(answer), show(detail),
            show(f'IF(m_neutral,{game_counts("m_cav", "m_chv")},g_tag&m_cav&" away, "&m_chv&" home games"&IF(AND(m_cav>0,m_chv>0,MIN(m_cav,m_chv)<{FEW})," (few)",""))'))
    answer, detail = winner("m", "l")
    w.short(s, 9, 17.25, '"Lately?"', show(answer), show(detail), show(f'IF(MIN(m_cal,m_chl)>={FEW},"last 5 games each",{game_counts("m_cal", "m_chl").replace("g_tag&", "")})'))
    avg = lambda c: one(average("m_a", met(), c))
    w.short(s, 10, 17.25, '"When these two met?"',
            show('IF(m_met=0,"They did not meet",IF(m_wa=m_wh,"Even: "&m_wa&IF(m_wa=1," win"," wins")&" each",IF(m_wa>m_wh,m_a&" won "&m_wa,m_h&" won "&m_wh)&" of "&m_met))'),
            show(f'IF(m_met=0,"No meeting since "&g_first&".","Average score: "&m_a&" "&{avg("points_for")}&", "&m_h&" "&{avg("points_against")}&".")'),
            show(f'IF(m_met=0,"",{games_word("m_met")}&" since "&g_first&{few("m_met", FEW_MEETINGS)})'))
    er, ev, ew, e5 = w.zone("Easiest spot: rank if EASY, else 99 (away team, then home team)", "Fantasy points given up", "Row in DefenseRanks, all games", "Row in DefenseRanks, last 5 games")
    for i, (own, other, r) in enumerate((("m_a", "m_h", 11), ("m_h", "m_a", 12))):
        at = 3 + 5 * i
        for j, (p, _, _) in enumerate(POSITIONS[:4]):
            c, q = at + j, chr(34) + p + chr(34)
            w.cell(f"{ew}{c}", f'=IF(m_ok,{rank_row("g_base", chr(34) + "all" + chr(34), other, q)},0)')
            w.cell(f"{e5}{c}", f'=IF(m_ok,{rank_row("g_base", chr(34) + "last 5" + chr(34), other, q)},0)')
            v, lg, rk = (table_cell(x, f"{ew}{c}", "DefenseRanks") for x in ("fantasy_points", "fantasy_points_league", "fantasy_points_rank"))
            w.cell(f"{er}{c}", f'=IF({ew}{c}=0,99,IF(LEFT({verdict(v, lg, rk, "m_teamsall")},4)="EASY",{rk},99))')
            w.cell(f"{ev}{c}", f'=IF({ew}{c}=0,"",{v})')
        zone = lambda a: f"Lists!${a}${at}:${a}${at + 3}"
        best = w.let(f"m_e{own[-1]}", f"Easiest spot for the {'away' if i == 0 else 'home'} team: number of the position, 0 = none",
                     f'IF(MIN({zone(er)})>=99,0,MATCH(MIN({zone(er)}),{zone(er)},0))')
        words = "CHOOSE(" + best + "," + ",".join(f'"{name[0].lower() + name[1:]}"' for _, name, _ in POSITIONS[:4]) + ")"
        row5 = f"INDEX({zone(e5)},{best})"
        v, lg, rk = (table_cell(x, row5, "DefenseRanks") for x in ("fantasy_points", "fantasy_points_league", "fantasy_points_rank"))
        lately = w.let(f"m_e{own[-1]}5", "What the last 5 games say about it", f'IF({best}=0,"",IF({row5}=0,"",{verdict(v, lg, rk, "m_teams5")}))')
        n = f'COUNTIFS({_criteria(other, (("season", "g_base"), ("season_type", chr(34) + "REG" + chr(34)), ("fp_off", NUMBER)))})'
        w.short(s, r, 31.5, show(f'"Easiest spot for "&{own}&"?"'), show(f'IF({best}=0,"None",{own}&" "&{words})'),
                show(f'IF({best}=0,{other}&" is average or hard against QB, RB, WR and TE.",{other}&" gives up "&{one(f"INDEX({zone(ev)},{best})")}&" fantasy points a game to them, "'
                     f'&INDEX(l_most,MIN({zone(er)}))&" of "&m_teamsall&"."&IF(OR({lately}="",LEFT({lately},4)="EASY"),""," Last 5 games: "&{lately}&"."))'),
                show(f'g_when&", "&{games_word(n)}&{few(n)}'))
    games = "IF(m_besta,INDEX(x_ga,m_bestr),INDEX(x_gh,m_bestr))"
    w.short(s, 13, 17.25, '"Best player when they met?"',
            show('IF(m_bestr=0,"–",INDEX(PlayerGames[player],INDEX(x_first,m_bestr))&" ("&IF(m_besta,m_a,m_h)&")")'),
            show(f'IF(m_bestr=0,"",{one("m_best")}&" fantasy points in all.")'),
            show(f'IF(m_bestr=0,"",{games_word(games)}&" since "&g_first&{few(games, FEW_MEETINGS)})'))

    # ---- highlighted rows and lines: the rows that a reader looks for, never the ones below them ("at home")
    w.ruled(s, 7, 13, "C")
    for top in (R1 + 3, R5 + 3):                         # this game, the last 5 games, since the first season
        w.ruled(s, top, top + 11, "CEGI", (top, top + 5, top + 7), True, head=top - 2)
    w.ruled(s, R2 + 3, R2 + 10, "CDG", (R2 + 8, R2 + 10), True, head=R2 + 1)                          # all offense; offense + D/ST
    w.ruled(s, R3 + 3, R3 + 6, "CEGI", (R3 + 3,), True, head=R3 + 1)                                  # all meetings
    first = R4 + 2
    w.ruled(s, first, first + 14, "CF", [r for r in range(first, first + 15) if (r - first) // 3 % 2], columns="B:H", head=R4 + 1)     # every second position

    # ---- notes on the right
    note = lambda ref, text: s.area(ref, F(text, None) if text.startswith(("IF", '"')) else text, looks.note)
    s.area("K7:N13", f'✓  the better of the two numbers.\n(few)  fewer than {FEW} games, or fewer than {FEW_MEETINGS} meetings: do not rely on it.\n'
           '"Points" are real points. "Fantasy points" are always called that.\nThis is what happened, not what will happen.', looks.note)
    note(f"K{R1 + 1}:N{R1 + 11}", 'IF(m_ok,"How to read this"&CHAR(10)&"The two teams are always next to each other: "&m_a&" left, "&m_h&" right."&CHAR(10),"")&'
         + para('"Allowed": the lower number is better.\n✓ appears from a difference of 1 point, and only with 5 games or more.\n') + "&"
         + para('"Last 5" and "Last 3" can reach back into last season.\nPlayoff games count. A neutral-site game is not a home or an away game.'))
    note(f"K{R2 + 1}:N{R2 + 10}", para(
        "How to read this\nEASY (2nd most): only one team gives up more to this position.\nHARD (4th fewest): only three teams give up less.\n"
        "EASY and HARD need a place among the first or last 8 of 32 teams and a difference of at least 10% from the average team.\n"
        'D/ST: what the other team\'s defense and special teams score against this offense.\n"Home games": the home games of each team.\n')
        + '&IF(has_data,g_base&" regular season.","")')
    s.area(f"K{R3 + 1}:N{R3 + 6}", F(para('Every single meeting is listed at the bottom of this tab ("All meetings").\n✓ appears from a difference of 5 fantasy points, and only with 3 meetings or more.')
           + '&IF(m_met>m_metf,CHAR(10)&(m_met-m_metf)&IF(m_met-m_metf=1," meeting has"," meetings have")&" a score but no player statistics yet.","")', None), looks.note)
    s.area(f"K{R4 + 1}:N{R4 + 8}", "The three players with the most fantasy points in all these meetings together, best first.\nThey are listed with the team they played for then. "
           "Some have moved or retired.\n(few) = fewer than 3 of the meetings.", looks.note)
    s.area(f"K{R5 + 1}:N{R5 + 12}", "How to read this\nOffense = QB + RB + WR + TE + K together.\nD/ST = team defense and special teams. Its numbers are high because every tackle and every "
           'return yard is 1 point in this league.\n"Allowed" = what the other team\'s offense scored against them. Lower is better.\n✓ appears from a difference of 5 fantasy points.\n'
           "A game whose player statistics are not published yet does not count here.", looks.note)

    # ---- the chart
    ys, ya, yh = w.zone("Chart: season", '=IF(m_ok,m_a,"Away team")', '=IF(m_ok,m_h,"Home team")')
    for i in range(10):
        r, back = 3 + i, 9 - i
        w.cell(f"{ys}{r}", f'=IF(m_ok,(g_cur-{back})&"","")')
        for a, c in ((ya, "C"), (yh, "D")):
            w.cell(f"{a}{r}", f"=IF(ISNUMBER({here}${c}${R6 + 3 + back}),{here}${c}${R6 + 3 + back},NA())")
    s.chart = Chart("Offense: fantasy points per game", f"Lists!${ys}$3:${ys}$12",
                                      [Series("line", ya, palette.AWAY), Series("line", yh, palette.HOME, dash=True, square=True)], (10, R6), (3200400, 2400300))



# ---------------------------------------------------------------- players of a team, for Props 1 Player and Player History
SEASON_CELLS, GAME_CELLS = "PlayerSeasons[[season]:[built_utc]]", "PlayerGames[[season]:[built_utc]]"


def roster(w: Workshop, p: str, team: str, key: str, label: str, size: int) -> None:
    """The players whose latest team is the chosen one, in the order of ``key``, as the names <p>_list (labels) and <p>_rows."""
    row, value, srow, text = w.zone("Rows of the team in PlayerSeasons", "Order", "Players: row in PlayerSeasons", "Players")
    for r in range(3, 3 + TEAM_ROWS):
        prev = f"{row}{r - 1}"
        w.cell(f"{row}{r}", f'=IF({team}=0,"",IFERROR(MATCH(INDEX(t_code,{team}),PlayerSeasons[team],0),""))' if r == 3 else
               f'=IF({prev}="","",IF({prev}>=g_srows,"",IFERROR(MATCH(INDEX(t_code,{team}),INDEX(PlayerSeasons[team],{prev}+1):INDEX(PlayerSeasons[team],g_srows),0)+{prev},"")))')
        c = lambda column: table_cell(column, f"{row}{r}", "PlayerSeasons")
        # The table starts with the latest season, so his first row there is his latest season.
        w.cell(f"{value}{r}", f'=IF({row}{r}="","",IF(MATCH({c("player_id")},PlayerSeasons[player_id],0)<{row}{r},"",{key.format(season=c("season"), position=c("position"), rank=c("rank_at_position") + f"+{row}{r}/100000")}))')
    values = f"Lists!${value}$3:${value}${2 + TEAM_ROWS}"
    for n in range(1, size + 1):
        r = 2 + n
        w.cell(f"{srow}{r}", f'=IF({n}>COUNT({values}),"",INDEX(Lists!${row}$3:${row}${2 + TEAM_ROWS},MATCH(SMALL({values},{n}),{values},0)))')
        name = label.format(name=table_cell("player", f"{srow}{r}", "PlayerSeasons"), position=table_cell("position", f"{srow}{r}", "PlayerSeasons"))
        again = "0" if n == 1 else f"COUNTIF({text}$2:{text}{r - 1},{name})"        # two players with one name
        w.cell(f"{text}{r}", f'=IF({srow}{r}="","",{name}&IF({again}>0," "&({again}+1),""))')
    w.name(f"{p}_rows", f"Lists!${srow}$3:${srow}${2 + size}")
    w.name(f"{p}_all", f"Lists!${text}$3:${text}${2 + size}")
    w.let(f"{p}_count", "Players in that list", f"COUNT({p}_rows)")
    w.name(f"{p}_list", f"Lists!${text}$3:INDEX(Lists!${text}$3:${text}${2 + size},MAX(1,{p}_count))")


def player_block(w: Workshop, p: str, good: str) -> None:
    """The player's rows in PlayerGames: <p>_xf to <p>_xl. The first row is found once; the next player starts where games_ago is 1 again."""
    w.let(f"{p}_xf", "His first row in PlayerGames", f'IF({good},IFERROR(MATCH({p}_id,PlayerGames[player_id],0),1),1)')
    w.let(f"{p}_xl", "His last row", f'IF({good},IF({p}_xf>=g_rows,g_rows,IFERROR(MATCH(1,INDEX(PlayerGames[games_ago],{p}_xf+1):INDEX(PlayerGames[games_ago],g_rows),0)+{p}_xf-1,g_rows)),1)')


def absent(w: Workshop, p: str, number: str, good: str, now: str) -> None:
    """<p>_out: his team has played ``ABSENT`` games or more since his last one. <p>_wait: week of the team's newest game, if its player statistics are missing."""
    last = {c: table_cell(c, f"{p}_xf", "PlayerGames") for c in ("season", "week")}
    side = f"{p}_g"
    w.let(f"{side}f", "His team: first row in TeamGames", f"IF({good},INDEX(t_first,{number}),1)")
    w.let(f"{side}l", "His team: last row in TeamGames", f"IF({good},{side}f+INDEX(t_games,{number})-1,1)")
    since = (f'COUNTIFS({_criteria(side, (("season", last["season"]), ("week", f"""{chr(34)}>{chr(34)}&{last["week"]}"""), ("fp_off", NUMBER)))})+'
             f'COUNTIFS({_criteria(side, (("season", f"""{chr(34)}>{chr(34)}&{last["season"]}"""), ("fp_off", NUMBER)))})')
    w.let(f"{p}_out", f"His team has played {ABSENT} games or more without him since his last one", f"IF(AND({good},{now}),{since}>={ABSENT},FALSE)")
    new = lambda c: table_cell(c, f"{side}f")
    w.let(f"{p}_wait", "Newest game of his team, if only the score is known: week (0 = no such game)",
          f'IF({good},IF(AND({last["season"]}=g_cur,{new("points_for")}<>"",{new("fp_off")}="",OR({new("season")}<>g_cur,{new("week")}<>{last["week"]})),{new("week")},0),0)')


def waiting(p: str) -> str:
    return f'IF({p}_wait>0," (week "&{p}_wait&" statistics not in yet)","")'


def words(texts, number: str) -> str:
    return f"CHOOSE({number}," + ",".join(f'"{t}"' for t in texts) + ")"


def played(p: str) -> str:
    """"Last played: week 15 of 2026"; the first row of a player is his latest game."""
    return f'"Last played: week "&{table_cell("week", f"{p}_xf", "PlayerGames")}&" of "&{table_cell("season", f"{p}_xf", "PlayerGames")}&{waiting(p)}'


# ---------------------------------------------------------------- Props 1 Player
def props(w: Workshop) -> None:
    k, looks = w.skin, w.looks
    tab = tab_names.at(tab_names.PROPS_ONE)
    team_box, player_box, stat_box, line_box, other_box = (f"{tab}${a}$4" for a in "BCEGH")
    labels, columns, nouns = w.zone("Statistic", "Column", "In a sentence")
    for r, x in enumerate(STATS, 3):
        for a, v in zip((labels, columns, nouns), x):
            w.cell(f"{a}{r}", v)
    for name, a in (("s_label", labels), ("s_column", columns), ("s_noun", nouns)):
        w.name(name, f"Lists!${a}$3:${a}${2 + len(STATS)}")
    fits = w.zone(*(f"Statistics for {p}" for p in CODES))
    deep = max(map(len, STATS_OF.values()))
    for a, p in zip(fits, CODES):
        for r, x in enumerate(STATS_OF[p], 3):
            w.cell(f"{a}{r}", x)
    grid = f"Lists!${fits[0]}$3:${fits[-1]}${2 + deep}"
    head_a, col_a, add_a = w.zone("Beside the statistic: heading", "Column", "Column to add")
    for i, p in enumerate(CODES):
        for j, x in enumerate(BESIDE[p]):
            for a, v in zip((head_a, col_a, add_a), x):
                w.cell(f"{a}{3 + 3 * i + j}", v or None)

    for name, a in (("p_tteam", team_box), ("p_tplayer", player_box), ("p_tstat", stat_box), ("p_tother", other_box)):
        w.typed(name, a)
    w.let("p_tn", f"{tab_names.PROPS_ONE}: number of the team", "IF(has_data,IFERROR(MATCH(p_tteam,t_label,0),0),0)")
    roster(w, "p", "p_tn", 'IF({season}<g_base,"",IFERROR(MATCH({position},l_codes,0)*100000+(g_cur-{season})*10000+{rank},""))', '{name}&" ("&{position}&")"', PROP_PLAYERS)
    w.let("p_row", "The player: row in PlayerSeasons (0 = not in the list)", f'IF(OR(p_count=0,{player_box}=""),0,IFERROR(INDEX(p_rows,MATCH(p_tplayer,p_all,0)),0))')
    c = lambda column: table_cell(column, "p_row", "PlayerSeasons")
    w.let("p_id", "His number in the data", f'IF(p_row=0,"",{c("player_id")})')
    w.let("p_name", "His name", f'IF(p_row=0,"",{c("player")})')
    w.let("p_pn", "Number of his position", f'IF(p_row=0,0,MATCH({c("position")},l_codes,0))')
    w.let("p_team", "Code of his team", 'IF(p_tn=0,"",INDEX(t_code,p_tn))')
    fitting = f"INDEX({grid},1,MAX(1,p_pn)):INDEX({grid},{deep},MAX(1,p_pn))"
    w.let("p_sn", "Number of the statistic", f"IF(p_pn=0,0,IF(ISNUMBER(MATCH(p_tstat,{fitting},0)),MATCH(p_tstat,s_label,0),0))")
    w.name("p_stats", f"INDEX({grid},1,MAX(1,p_pn)):INDEX({grid},COUNTIF({fitting},\"?*\"),MAX(1,p_pn))")
    w.let("p_state", "0 no data, 1 team, 2 player, 3 statistic is missing or wrong, 4 ready", "IF(NOT(has_data),0,IF(p_tn=0,1,IF(p_row=0,2,IF(p_sn=0,3,4))))")
    w.let("p_ok", "A player and a fitting statistic are chosen", "p_state=4")
    player_block(w, "p", "p_ok")
    w.let("p_col", "Column of the statistic in PlayerGames", f"IF(p_ok,MATCH(INDEX(s_column,p_sn),PlayerGames[[#Headers],[season]:[built_utc]],0),1)")
    w.let("p_noun", "The statistic in a sentence", 'IF(p_ok,INDEX(s_noun,p_sn),"")')
    stat = f"INDEX({GAME_CELLS},p_xf,p_col):INDEX({GAME_CELLS},p_xl,p_col)"

    w.let("p_next", "Next game of his team: row in Upcoming", "IF(p_ok,INDEX(t_next,p_tn),0)")
    w.let("p_nextno", "Next opponent: number of the team", "IF(p_next=0,0,IFERROR(MATCH(IF(INDEX(Upcoming[home],p_next)=p_team,INDEX(Upcoming[away],p_next),INDEX(Upcoming[home],p_next)),t_code,0),0))")
    w.let("p_on", "Opponent: number of the team (0 = none)", f'IF(p_ok,IF({other_box}="{NEXT_OPPONENT}",p_nextno,IFERROR(IF(MATCH(p_tother,t_label,0)=p_tn,0,MATCH(p_tother,t_label,0)),0)),0)')
    w.let("p_opp", "Opponent", 'IF(p_on=0,"",INDEX(t_code,p_on))')
    meets = ",".join(f'IFERROR(MATCH({a}&" {sign} "&{b}&" *",Upcoming[game],0),9999)' for a, b in (("p_team", "p_opp"), ("p_opp", "p_team")) for sign in ("at", "v"))
    w.let("p_meet", "First coming game against this opponent: row in Upcoming (0 = none)", f"IF(p_on=0,0,MOD(MIN({meets}),9999))")
    w.let("p_game", "The same if it is his next game", "IF(p_meet=p_next,p_meet,0)")
    w.let("p_ven", "Where he plays then (empty = no such game known)",
          'IF(p_meet=0,"",IF(INDEX(Upcoming[neutral],p_meet)=1,"Neutral",IF(INDEX(Upcoming[home],p_meet)=p_team,"Home","Away")))')
    w.let("p_where", "The same in words", 'IF(p_ven="Home","at home",IF(p_ven="Away","away",IF(p_ven="Neutral","at a neutral site","")))')

    crit_of = lambda *crit: _player("p", crit)
    count = lambda *crit: f"COUNTIFS({_player('p', (('season', NUMBER), *crit))})"
    mean = lambda *crit: f"AVERAGEIFS({stat},{_player('p', (('season', NUMBER), *crit))})"
    w.let("p_nbase", "His games in the season of the short version", f'IF(p_ok,{count(("season", "g_base"))},0)')
    w.let("p_avg", "His average there, or of all games", f'IF(p_ok,IF(p_nbase>0,{mean(("season", "g_base"))},{mean()}),0)')
    # U7. A line is also accepted when it is at most 2 away from the average: 0.5 touchdowns is a normal line for a player with 0.2 a game.
    w.let("p_ls", "Your line: 0 empty, 1 not a number, 2 does not fit the statistic, 3 used",
          f'IF({line_box}="",0,IF(NOT(ISNUMBER({line_box})),1,IF({line_box}<0,1,IF(AND(p_ok,OR({line_box}>2*p_avg,{line_box}<p_avg/2),ABS({line_box}-p_avg)>2),2,3))))')
    w.let("p_line", "The line that counts", f"IF(p_ls=3,{line_box},0)")
    w.let("p_say", "The line in a heading", f'IF(p_ls=3,{line_box}&"","your line")')

    line1 = (f'IF(p_state=0,g_empty,CHOOSE(p_state,"Choose his team in box 1",IF({player_box}="","Choose a player in box 2",{player_box}&" is not in the list of "&INDEX(t_label,p_tn)&": choose a player in box 2"),'
             f'"Choose in box 3 what to count for "&p_name,IF(p_ls=0,p_name&", "&p_noun&", no line typed: averages only",IF(p_ls=1,"Box 4 needs a number, for example 99.5",'
             f'IF(p_ls=2,"Is "&{line_box}&" still the right line for "&p_noun&"?",p_name&", "&p_noun&", your line: "&{line_box})))))')
    absent(w, "p", "p_tn", "p_ok", "g_live")
    season_of = table_cell("season", "p_xf", "PlayerGames")
    latest = f'"week "&{table_cell("week", "p_xf", "PlayerGames")}&IF({season_of}=g_cur,""," of "&{season_of})&{waiting("p")}'
    game = ('p_team&IF(p_ven="Away"," at "," v ")&p_opp&IF(p_ven="","",IF(p_ven="Away",""," "&p_where))&'
            f'IF(p_game=0,IF(p_ven="",", no such game planned",", later this season"),", "&{kickoff("MAX(1,p_game)")}&IF({passed("p_game")}," (date has passed)",""))')
    line2 = (f'IF(p_state=0,"It takes a minute or two.",IF(p_state<4,"Click the yellow box, then the small arrow.",IF(p_ls=2,"His average is "&{one("p_avg")}&". Type the line from your betting app into box 4.",'
             f'IF(p_out,"Has not played since "&{latest}&" · ","")&IF(p_on=0,IF({other_box}="{NEXT_OPPONENT}","No coming game of "&p_team&" in this copy","Choose another opponent in box 5"),{game})'
             f'&IF(INDEX(t_bye,p_tn)>0," · Week off: week "&INDEX(t_bye,p_tn),"")&IF(p_out,""," · Last played: "&{latest}))))')
    s = w.screen(tab_names.PROPS_ONE, line1, line2, "p_state<4,p_ls=1,p_ls=2,p_out")
    for a, b, text in (("B", "B", "1  Team"), ("C", "D", "2  Player"), ("E", "F", "3  What to count"), ("G", "G", "4  Your line"), ("H", "I", "5  Opponent")):
        s.span(a, b, 3, text, looks.box_label)
    for a, b, value in (("B", "B", w.picks.prop_team), ("C", "D", w.picks.prop_player), ("E", "F", w.picks.prop_stat), ("H", "I", w.picks.prop_opponent)):
        s.span(a, b, 4, value, k.box)
    s.put("G4", w.picks.prop_line, k.box_number)
    s.choice("B4", "t_label", "Team", "His team now. The list of players follows it.")
    s.choice("C4", "p_list", "Player", "Players of the team in box 1.")
    s.choice("E4", "p_stats", "What to count", "The list depends on his position.")
    s.choice("H4", "l_opponents", "Opponent", "Next opponent, or any team.")
    opponents, = w.zone("Opponents")
    for r, x in enumerate((NEXT_OPPONENT, *TEAMS), 3):
        w.cell(f"{opponents}{r}", x)
    w.name("l_opponents", f"Lists!${opponents}$3:${opponents}${3 + len(TEAMS)}")
    s.validations.append('<dataValidation type="decimal" operator="between" allowBlank="1" showInputMessage="1" showErrorMessage="1" errorTitle="Your line" error="Type a number, for example 99.5, or leave the box empty." '
                         'promptTitle="Your line" prompt="Type the line from your betting app. Empty: averages only." sqref="G4"><formula1>0</formula1><formula2>9999</formula2></dataValidation>')
    s.area("K3:N4", "Type the line from your betting app into box 4. Box 5 can stay as it is.", looks.hint_wrap)
    s.heights.update({3: 15, 4: 18.75})
    R1, R2, R3 = 24, 37, 42
    R4 = R3 + 2 + LAST_GAMES
    w.jumps(s, (("Over/under", R1), ("Opponent", R2), (f"Last {LAST_GAMES} games", R3), ('=IF(p_opp="","Opponent","Against "&p_opp)', R4)))

    # ---- helpers: values of the latest games for the middle game, and every game against the opponent
    show = lambda text: f'IF(p_ok,{text},"")'
    heads = ("Latest games: row in PlayerGames", "Statistic", "short version", "short version, this game's place", "this season", "at home", "away", "neutral site", "opponent", "opponent, this place")
    zr, zv, *zm = w.zone(*heads)
    tests = ('{season}=g_base', 'AND({season}=g_base,{venue}=p_ven)', '{season}=g_cur', 'AND({season}=g_cur,{venue}="Home")', 'AND({season}=g_cur,{venue}="Away")',
             'AND({season}=g_cur,{venue}="Neutral")', 'AND({season}=g_cur,{opponent}=p_opp)', 'AND({season}=g_cur,{opponent}=p_opp,{venue}=p_ven)')
    for r in range(3, 3 + RECENT):
        w.cell(f"{zr}{r}", f'=IF(p_ok,IF(p_xf+{r - 3}<=p_xl,p_xf+{r - 3},""),"")')
        w.cell(f"{zv}{r}", f'=IF({zr}{r}="","",INDEX({GAME_CELLS},{zr}{r},p_col))')
        at = {c: table_cell(c, f"{zr}{r}", "PlayerGames") for c in ("season", "venue", "opponent")}
        for a, test in zip(zm, tests):
            w.cell(f"{a}{r}", f'=IF({zr}{r}="","",IF({test.format(**at)},{zv}{r},""))')
    middle = {a: f"MEDIAN(Lists!${a}$3:${a}${2 + RECENT})" for a in zm}
    m_base, m_place, m_cur, m_home, m_away, m_neutral, m_opp, m_oppplace = (middle[a] for a in zm)
    ar, av = w.zone("Games against the opponent: row in PlayerGames", "Statistic")
    for r in range(3, 3 + AGAINST):
        prev = "p_xf-1" if r == 3 else f"{ar}{r - 1}"
        find = f'IFERROR(MATCH(p_opp,INDEX(PlayerGames[opponent],{prev}+1):INDEX(PlayerGames[opponent],p_xl),0)+{prev},"")'
        w.cell(f"{ar}{r}", f'=IF(p_on=0,"",{find})' if r == 3 else f'=IF({prev}="","",IF({prev}>=p_xl,"",{find}))')
        w.cell(f"{av}{r}", f'=IF({ar}{r}="","",INDEX({GAME_CELLS},{ar}{r},p_col))')
    m_against = f"MEDIAN(Lists!${av}$3:${av}${2 + AGAINST})"
    lastn = lambda n: f"MEDIAN(Lists!${zv}$3:${zv}${2 + n})"

    # ---- the short version
    w.title(s, 6, '"The short version: history, not advice"', 'IF(has_data,g_when&", unless it says otherwise","")')
    line = "p_line"
    over = lambda *crit: f"COUNTIFS({_player('p', (('season', NUMBER), *crit))},{stat},\">\"&{line})"
    under = lambda *crit: f"COUNTIFS({_player('p', (('season', NUMBER), *crit))},{stat},\"<\"&{line})"

    def question(row: int, height: float, ask: str, crit, median: str, basis: str, none: str, last: bool = False, more: str = "") -> None:
        n = count(*crit)
        w.short(s, row, height, ask,
                show(f'IF({n}=0,"–",IF(p_ls=3,"Over in "&{over(*crit)}&" of "&' + (f'"the last "&{n}' if last else games_word(n)) + f',{one(mean(*crit))}&" "&p_noun&" a game"))'),
                show(f'IF({n}=0,{none},IF(p_ls=3,"Average "&{one(mean(*crit))}&". ","")&"Middle game "&{one(median)}&".")' + more),
                show(f'IF({n}=0,"",{basis}&{few(n)})'))
    base, place, against = (("season", "g_base"),), (("season", "g_base"), ("venue", "p_ven")), (("opponent", "p_opp"),)
    question(7, 17.25, 'IF(AND(p_ok,p_ls<3),"His average?","How often over "&p_say&"?")', base, m_base, "g_when", '"He has not played yet in "&g_base&"."')
    wk = lambda r: table_cell("week", r, "PlayerGames")
    ss = lambda r: table_cell("season", r, "PlayerGames")
    five = "MIN(p_xl,p_xf+4)"
    question(8, 17.25, '"Lately?"', (("games_ago", '"<=5"'),), lastn(5),
             f'IF({ss(five)}={ss("p_xf")},IF(p_xl=p_xf,"week "&{wk("p_xf")},"weeks "&{wk(five)}&" to "&{wk("p_xf")})&IF({ss("p_xf")}=g_cur,""," of "&{ss("p_xf")}),'
             f'{ss(five)}&" week "&{wk(five)}&" to "&{ss("p_xf")}&" week "&{wk("p_xf")})', '""', last=True)
    def elsewhere(place: str, words: str) -> str:
        crit = (("season", "g_base"), ("venue", f'"{place}"'))
        n = count(*crit)
        return f'&IF(p_ven="{place}",""," {words}: "&IF({n}=0,"no game",IF(p_ls=3,"over in "&{over(*crit)}&" of "&{n},{one(mean(*crit))}&" a game")&{few(n)})&".")'

    question(9, 30.75, 'IF(p_where="","At home or away?",UPPER(LEFT(p_where,1))&MID(p_where,2,30)&", like this game?")', place, m_place, "g_when",
             'IF(p_ven="","No such game planned.","No game "&p_where&" in "&g_base&".")', more=elsewhere("Home", "At home") + elsewhere("Away", "Away"))
    question(10, 17.25, 'IF(p_opp="","Against the next opponent?","Against "&p_opp&"?")', against, m_against, f'"since "&{ss(f"MAX(Lists!${ar}$3:${ar}${2 + AGAINST})")}&", playoffs included"',
             'IF(p_opp="","No opponent chosen or known.","No game against "&p_opp&" since "&g_first&".")')
    # Defense of the opponent: three settings
    dr, dn, dv, dl, dk = w.zone("Opponent's defense: row in DefenseRanks", "Teams in the ranking", "Gives up", "Average team", "Rank")
    measure = "MATCH(INDEX(s_column,p_sn),DefenseRanks[[#Headers],[key]:[built_utc]],0)"
    w.let("p_dcol", "Column of the statistic in DefenseRanks", f"IF(p_ok,{measure},1)")
    for r, setting in enumerate(('IF(p_ven="Home","away",IF(p_ven="Away","home","none"))', '"all"', '"last 5"'), 3):
        w.cell(f"{dr}{r}", f'=IF(p_on=0,0,{rank_row("g_base", setting, "p_opp", "INDEX(l_codes,p_pn)")})')
        w.cell(f"{dn}{r}", f"=IF({dr}{r}=0,0,{teams_ranked(setting)})")
        for a, plus in ((dv, 0), (dl, 1), (dk, 2)):
            w.cell(f"{a}{r}", f'=IF({dr}{r}=0,"",INDEX(DefenseRanks[[key]:[built_utc]],{dr}{r},p_dcol+{plus}))')
    say = lambda r: f'IF(Lists!${dr}${r}=0,"–",{verdict(f"Lists!${dv}${r}", f"Lists!${dl}${r}", f"Lists!${dk}${r}", f"Lists!${dn}${r}")})'
    plural = words((name[0].lower() + name[1:] for _, name, _ in POSITIONS), "MAX(1,p_pn)")
    short_noun = 'IF(AND(INDEX(s_column,p_sn)="receiving_yards",p_pn>2),"yards",p_noun)'
    ask_easy = f'IF(OR(NOT(p_ok),p_opp=""),"Is the opponent easy?","Is "&p_opp&" easy for "&{plural}&"?")'
    dgames = f"INDEX(DefenseRanks[games],Lists!${dr}$4)"
    w.short(s, 11, 44.25, ask_easy, show(say(4)),
            show(f'IF(Lists!${dr}$4=0,"No opponent chosen or known.",p_opp&" gives up "&{one(f"Lists!${dv}$4")}&" "&{short_noun}&" a game to all "&INDEX(l_codes,p_pn)&"s together. The average team: "&{one(f"Lists!${dl}$4")}'
                 f'&". Last 5 games: "&{say(5)}&".")'), show(f'IF(Lists!${dr}$4=0,"",g_when&", "&{games_word(dgames)}&{few(dgames)})'))
    s.span("B", "I", 12, "A game he played without any recorded statistic is missing, so a real 0 may not show.", k.foot)
    s.heights[12] = 15.75

    w.ruled(s, 7, 11, "C")

    # ---- 1: over or under
    w.title(s, R1, '"1  Over or under, by group of games"', show('p_noun&IF(p_ls=3,", your line "&p_line,"")'))
    row = R1 + 1
    s.area(f"B{row}:B{row + 1}", "Which games", k.head)
    for a, b, text in (("C", "D", '"Over "&p_say'), ("E", "F", '"Under "&p_say'), ("G", "H", '"Average"')):
        s.wide(a, b, row, text, k.head)
        s.f(f"{a}{row + 1}", 'IF(g_cur>0,g_cur,"")', k.team)
        s.f(f"{b}{row + 1}", 'IF(g_first>0,"since "&g_first,"")', k.team)
    s.area(f"I{row}:I{row + 1}", F('IF(OR(g_live,g_cur=0),"Middle game this season","Middle game in "&g_cur)', None), k.head)
    cur, home_, away_, neutral_ = ("season", "g_cur"), ("venue", '"Home"'), ("venue", '"Away"'), ("venue", '"Neutral"')
    opp, there = ("opponent", "p_opp"), ("venue", "p_ven")
    back = lambda n: (("games_ago", f'"<={n}"'),)
    lines = (('"This game: "&IF(p_where="","place not known",p_where)&IF(g_base=g_cur,""," ("&g_base&")")', place, (there,), m_place, "row_this"),
             ('"All games"', (cur,), (), m_cur, "row_bold"), ('"   at home"', (cur, home_), (home_,), m_home, "row"), ('"   away"', (cur, away_), (away_,), m_away, "row"),
             ('"   at a neutral site"', (cur, neutral_), (neutral_,), m_neutral, "row"), ('"Against "&IF(p_opp="","the opponent",p_opp)', (cur, opp), (opp,), m_opp, "row_bold"),
             ('"   "&IF(p_where="","place not known",p_where)', (cur, opp, there), (opp, there), m_oppplace, "row"),
             *((f'"Last {n} games"', back(n), None, lastn(n), "row_bold") for n in (3, 5, 10)))
    for r, (text, now, ever, median, look) in enumerate(lines, R1 + 3):
        s.heights[r] = 15.75
        s.f(f"B{r}", show(text), getattr(k, look))
        for a, crit, style in (("C", now, k.cell), ("D", ever, k.cell), ("E", now, k.cell), ("F", ever, k.cell)):
            if crit is None:
                s.f(f"{a}{r}", show('"–"'), style)
                continue
            part, n = (over if a in "CD" else under)(*crit), count(*crit)
            s.f(f"{a}{r}", show(f'IF(OR({n}=0,p_ls<3),"–",{part}&" of "&{n}' + ("" if "Last 3" in text else f"&{few(n)}") + ")"), style)
        s.f(f"G{r}", show(f'IF({count(*now)}=0,"–",{mean(*now)})'), k.real)
        s.f(f"H{r}", show('"–"' if ever is None else f'IF({count(*ever)}=0,"–",{mean(*ever)})'), k.real)
        s.f(f"I{r}", show(f'IF({count(*now)}=0,"–",{median})'), k.real)
    f1, l1 = R1 + 3, R1 + 12
    w.ruled(s, f1, l1, "CEGI", (f1 + 1, f1 + 5, f1 + 8), True, head=R1 + 1)                           # all games, against the opponent, last 5 games
    s.conditions += [(f"{a}{f1}:{a}{l1}", f'ISNUMBER(SEARCH("(few)",${a}{f1}))', k.FEW) for a in "CDEF"]
    s.conditions += [(f"G{f1}:G{l1}", f'ISNUMBER(SEARCH("(few)",$C{f1}))', k.FEW), (f"H{f1}:H{l1}", f'ISNUMBER(SEARCH("(few)",$D{f1}))', k.FEW)]

    # ---- 2: the opponent's defense
    w.title(s, R2, ask_easy.replace('"Is the', '"2  Is the').replace('"Is "&', '"2  Is "&'), show('p_noun&" per game, all "&INDEX(l_codes,p_pn)&"s together"'))
    row = R2 + 1
    who = 'IF(p_opp="","opponent",p_opp)'
    for a, text in (("B", f'"Which "&{who}&" games"'), ("C", '"Games"'), ("D", f'{who}&" gives up"'), ("E", '"Average team"'), ("F", f'{who}&" defense is"')):
        s.f(f"{a}{row}", text, k.head)
    s.heights[row] = 28.5
    here = f'IF(p_ven="Home",{who}&" away",IF(p_ven="Away",{who}&" at home",IF(p_ven="Neutral","neutral site","place not known")))'
    for i, (text, look) in enumerate(((f'"This game: "&{here}', "row_this"), ('IF(g_base<>g_cur,"Season "&g_base,IF(g_live,"This season","Season "&g_cur))', "row_bold"), ('"Last 5 games"', "row_bold"))):
        r, x = row + 1 + i, 3 + i
        s.heights[r] = 15.75
        none = f"Lists!${dr}${x}=0"
        s.f(f"B{r}", show(text), getattr(k, look))
        s.f(f"C{r}", show(f'IF({none},"–",INDEX(DefenseRanks[games],Lists!${dr}${x}))'), k.cell)
        s.f(f"D{r}", show(f'IF({none},"–",Lists!${dv}${x})'), k.real)
        s.f(f"E{r}", show(f'IF({none},"–",Lists!${dl}${x})'), k.real)
        s.f(f"F{r}", show(say(x)), k.cell_small)
    s.conditions += [(f"F{row + 1}:F{row + 3}", f'LEFT($F{row + 1},4)="EASY"', k.EASY), (f"F{row + 1}:F{row + 3}", f'LEFT($F{row + 1},4)="HARD"', k.HARD)]

    w.ruled(s, row + 1, row + 3, "CF", (row + 2,), True, "B:F", row)                                  # this season

    # ---- 3 and 4: lists of games
    c1 = w.zone("Columns beside the statistic", "Column to add")
    for r in range(3, 6):
        for a, src in zip(c1, (col_a, add_a)):
            pick = f"INDEX(Lists!${src}$3:${src}$17,(p_pn-1)*3+{r - 2})"
            w.cell(f"{a}{r}", f'=IF(p_ok,IF({pick}="",0,MATCH({pick},PlayerGames[[#Headers],[season]:[built_utc]],0)),0)')

    def games(title: int, name: str, note: str, size: int, rows: str) -> None:
        w.title(s, title, name, note)
        r = title + 1
        for a, text in zip("BCDEFGHI", ('"Game"', '"Teams"', 'IF(p_ok,INDEX(s_label,p_sn),"Statistic")', '"Against "&p_say', *(f'IF(p_pn=0,"",INDEX(Lists!${head_a}$3:${head_a}$17,(p_pn-1)*3+{i}))' for i in (1, 2, 3)), '"Fantasy points"')):
            s.f(f"{a}{r}", text, k.head)
        s.heights[r] = 28.5
        for i in range(size):
            r, x = title + 2 + i, f"Lists!${rows}{3 + i}"
            s.heights[r] = 15.75
            g = lambda c: table_cell(c, x, "PlayerGames")
            on = lambda text: f'IF({x}="","",{text})'
            s.f(f"B{r}", on(f'{g("season")}&IF({g("season_type")}="REG"," week "&{g("week")}," playoffs (week "&{g("week")}&")")'), k.item)
            s.f(f"C{r}", on(f'{g("team")}&IF({g("venue")}="Away"," at "," v ")&{g("opponent")}'), k.item_cell)
            value = f"INDEX({GAME_CELLS},{x},p_col)"
            s.f(f"D{r}", on(value), k.item_stat)
            s.f(f"E{r}", on(f'IF(p_ls<3,"–",IF($D{r}>p_line,"over by "&ROUND($D{r}-p_line,2),IF($D{r}<p_line,"under by "&ROUND(p_line-$D{r},2),"exactly")))'), k.item_cell)
            for j, a in enumerate("FGH", 3):
                n, more = (f"Lists!${q}${j}" for q in c1)
                s.f(f"{a}{r}", on(f"INDEX({GAME_CELLS},{x},{n})+IF({more}=0,0,INDEX({GAME_CELLS},{x},MAX(1,{more})))"), k.item_cell)
            s.f(f"I{r}", on(g("fantasy_points")), k.item_real)
        w.ruled(s, title + 2, title + 1 + size, "DFI", head=title + 1, used=True)
    games(R3, '"3  Game by game"', f'"last {LAST_GAMES} games, newest first"', LAST_GAMES, zr)
    games(R4, 'IF(p_opp="","4  Every game against the opponent","4  Every game against "&p_opp)', '"since "&g_first&", newest first"', AGAINST, ar)
    end = R4 + 2 + AGAINST
    s.span("B", "I", end, f"This workbook has no prop lines: you type them. Data: {SOURCE}.", k.foot)
    s.heights[end] = 15.75

    # ---- notes and chart
    s.area("K7:N11", f"(few)  fewer than {FEW} games: do not rely on it.\nOver and under are only counts. History, not advice: injuries, weather and line-ups are not in this data.", looks.note)
    s.area(f"K{R1 + 1}:N{R1 + 12}", F(para("How to read this\nLeft of each pair: the latest season. Right: all his seasons in this workbook.\nMiddle game: half of his games were higher, half lower. One huge game cannot push it up, so compare it with the average.\n"
           'A game exactly on the line counts as neither over nor under.\n"Last" rows count back from his latest game and can reach into last season.\n'
           "A new line? Type it into box 4. If it does not fit the statistic (99.5 catches), this tab asks before it counts."), None), looks.note)
    s.area(f"K{R2 + 1}:N{R2 + 4}", "HARD (4th fewest): only three of the 32 teams give up less.\nHARD and EASY also need a difference of at least 10% from the average team.", looks.note)
    s.area(f"K{R3 + 1}:N{R3 + 5}", 'Weeks he missed are not listed.\n"Teams" starts with the team he played for, so that games before a trade can be recognized.\n"v" = at home or at a neutral site, "at" = away.', looks.note)
    cg, cv, cl, ct = w.zone("Chart: game", '=IF(p_ok,INDEX(s_label,p_sn),"Statistic")', '=IF(p_ls=3,"Your line "&p_line,"No line")', "Title")
    for i in range(10):
        r = 3 + i                                        # oldest game first; with fewer than 10 games the places on the right stay empty
        x = f"p_xf+MIN(10,p_xl-p_xf+1)-{i + 1}"
        g = lambda c: table_cell(c, x, "PlayerGames")
        w.cell(f"{cg}{r}", f'=IF(p_ok,IF(p_xl-p_xf>={i},"Wk "&{g("week")}&" "&{g("opponent")}&IF({g("season")}=g_cur,"",", "&{g("season")}),""),"")')
        w.cell(f"{cv}{r}", f"=IF(p_ok,IF(p_xl-p_xf>={i},INDEX({GAME_CELLS},{x},p_col),NA()),NA())")
        w.cell(f"{cl}{r}", f"=IF(AND(p_ok,p_ls=3),IF(p_xl-p_xf>={i},p_line,NA()),NA())")
    w.cell(f"{ct}3", '=IF(p_ok,"His last "&MIN(10,p_xl-p_xf+1)&" games: "&p_noun&IF(p_ls=3," and your line",""),"His last games")')
    s.chart = Chart(f"Lists!${ct}$3", f"Lists!${cg}$3:${cg}$12", [Series("bar", cv, palette.SOFT), Series("line", cl, palette.HOME, dash=True)], (1, 12), (11982449, 2070100))


def _player(p: str, crit) -> str:
    return ",".join(f"INDEX(PlayerGames[{c}],{p}_xf):INDEX(PlayerGames[{c}],{p}_xl),{x}" for c, x in crit)


# ---------------------------------------------------------------- Game Bets
BET_WIDTHS = [1.14, *[13.6] * 5, *[12.3] * 4, *[13.6] * 5, 1.71, *[9] * 4]      # B to F away, G to J between them, K to O home; Q to T hidden
GOOD_FROM = 10                                               # games without a push, from which a record can be green or red


def bets(w: Workshop) -> None:
    """The four answers people look for, the away team left and the home team right; below them the full tables."""
    k, looks = w.skin, w.looks
    box = tab_names.at(tab_names.BETS) + "$B$4"
    w.let("b_same", f"{tab_names.BETS}: same game as on {tab_names.MATCHUP}", f'{box}="{SAME_GAME}"')
    w.typed("b_tgame", box)
    w.let("b_row", "The game: row in Upcoming (0 = none)", "IF(b_same,IF(m_own,0,m_row),IFERROR(MATCH(b_tgame,Upcoming[game],0),0))")
    picked_game(w, "b", "b_tgame")
    for x, m, t, column in (("b_an", "m_an", "b_t1", "away"), ("b_hn", "m_hn", "b_t2", "home")):
        w.let(x, f"Number of the {column} team", f"IF(b_same,IF(m_ok,{m},0),IFERROR(MATCH(IF(b_row>0,INDEX(Upcoming[{column}],b_row),{t}),t_code,0),0))")
    w.let("b_neutral", "Neutral site", f'IF(b_same,m_neutral,IF(b_row>0,INDEX(Upcoming[neutral],b_row)=1,ISNUMBER(FIND(" v ",{box}))))')
    w.let("b_state", "0 no data, 1 choose a game here, 2 choose on the other tab, 3 coming game, 4 own pairing, 5 game that has left the list",
          "IF(NOT(has_data),0,IF(OR(b_an=0,b_hn=0,b_an=b_hn),IF(b_same,2,1),IF(b_row>0,3,IF(AND(b_same,m_own),4,5))))")
    w.let("b_ok", "Two teams are chosen", "b_state>=3")
    team_block(w, "b_a", "b_an", "b_ok", "Away team")
    team_block(w, "b_h", "b_hn", "b_ok", "Home team")
    get = lambda c: f"INDEX(Upcoming[{c}],b_row)"
    w.let("b_sp", "Spread of the away team, empty if there is none", f'IF(b_row=0,"",IF({get("away_spread")}="","",{get("away_spread")}))')
    w.let("b_tot", "Over/under, empty if there is none", f'IF(b_row=0,"",IF({get("total_line")}="","",{get("total_line")}))')
    w.let("b_abs", "Size of the spread", 'IF(b_sp="",0,ABS(b_sp))')
    w.let("b_fav", "Favorite", 'IF(b_sp="","",IF(b_sp=0,"",IF(b_sp<0,b_a,b_h)))')
    w.let("b_dog", "Underdog", 'IF(b_fav="","",IF(b_fav=b_a,b_h,b_a))')
    w.let("b_by", "The favorite must win by this many points", "INT(b_abs)+1")
    spreads = f'b_a&" "&{signed("b_sp")}&", "&b_h&" "&{signed("(0-b_sp)")}'
    line_text = f'IF(b_sp="","no spread posted yet",IF(b_sp=0,"no favorite (spread 0)","spread "&{spreads}))&" · "&IF(b_tot="","no over/under posted yet","over/under "&b_tot)'
    pairing = 'b_a&IF(b_neutral," v "," at ")&b_h'
    short_time = f'{get("kickoff")}&IF(ISNUMBER(FIND(",",{get("kickoff")}))," ET","")'
    line1 = (f'IF(b_state=0,g_empty,CHOOSE(b_state,"Choose a game in the yellow box","Choose a game on {tab_names.MATCHUP}, or one here",{pairing}&" · "&{line_text}&" · "&{short_time},'
             f'{pairing}&" · your own pairing on {tab_names.MATCHUP}, so there is no line",{pairing}&" · no longer in the list of coming games"))')
    line2 = (f'IF(b_state=0,"It takes a minute or two.",IF(b_state<3,"Click the yellow box, then the small arrow.",IF(b_state=5,"It has been played, or it was moved. Choose another game.",'
             f'IF(AND(b_state=3,{passed("b_row")}),"{PASSED}",g_upto))))')
    s = w.screen(tab_names.BETS, line1, line2, "b_state<3,b_state=5", BET_WIDTHS, "O", "C")
    s.hidden = range(17, 21)
    show = lambda text: f'IF(b_ok,{text},"")'

    def bar(row: int, text: str, note: str = '""', top: bool = True) -> None:
        s.wide("B", "H", row, text, looks.section)
        s.wide("I", "O", row, note, looks.section_note)
        s.heights[row] = 21

    def up(row: int) -> None:
        """Between two sections."""
        s.span("N", "O", row, UP, k.go)
        s.link(f"N{row}", tab_names.BETS, "B3", UP)
        s.heights[row] = 15.75

    def three(row: int, away: str, what: str, home: str, look: str = "big", height: float = 19.5, middle: int = k.what) -> None:
        """The away team, what the row shows, the home team."""
        s.wide("B", "F", row, show(away), getattr(k, look + "_away"))
        s.wide("G", "J", row, what, middle)
        s.wide("K", "O", row, show(home), getattr(k, look + "_home"))
        s.heights[row] = height

    s.span("B", "E", 3, "Choose a game", looks.box_label)
    s.span("B", "E", 4, w.picks.bet_game, k.box)
    s.choice("B4", "l_bets", "Choose a game", f"The game chosen on {tab_names.MATCHUP}, or another one.")
    s.wide("F", "O", 4, f'IF(b_same,"It starts with the game you chose on {tab_names.MATCHUP}.","To follow {tab_names.MATCHUP} again, choose ""{SAME_GAME}"".")', looks.hint)
    s.span("F", "O", 3, "Only this tab changes when you choose another game here.", looks.hint)
    s.heights.update({3: 15, 4: 18.75, 5: 15.75})
    SPREAD, OVER, LAST, MET = 9, 13, 17, 23
    MORE = MET + 10
    R1 = MORE + 6
    R2 = R1 + 21
    R3 = R2 + 15
    s.put("B5", "Jump to", looks.jump_label)
    for a, text, row in (("C", "Spread", SPREAD), ("D", "Over/under", OVER), ("E", "Last 10", LAST), ("F", "When they met", MET), ("K", "Line, rest, roof", MORE), ("L", "All records", R1), ("M", "Scores", R2), ("N", "All meetings", R3)):
        s.put(f"{a}5", text, looks.jump)
        s.link(f"{a}5", tab_names.BETS, f"B{row}", text)

    # ---- the two teams and the line
    s.wide("B", "F", 6, 'IF(b_ok,UPPER(INDEX(t_label,b_an)),"Away team")', k.away_name)
    s.wide("G", "J", 6, 'IF(b_ok,IF(b_neutral,"v (neutral site)","at")&CHAR(10)&CHOOSE(b_state-2,' + short_time + ',"your own pairing","not in the list of coming games"),"at")', k.middle)
    s.wide("K", "O", 6, 'IF(b_ok,UPPER(INDEX(t_label,b_hn)),"Home team")', k.home_name)
    s.heights[6] = 33
    of = lambda t: "b_sp" if t == "b_a" else "(0-b_sp)"
    whole = lambda x: f"{x}=INT({x})"
    own_spread = lambda t: f'IF(b_sp="","–",{signed(of(t))})'
    three(7, own_spread("b_a"), '"Spread"', own_spread("b_h"), middle=k.middle)
    # +3.5: losing by 3 or less; +3: by 2 or less, and by 3 the bet is returned; +1: a tie; +0.5: a tie, too
    tie = f'IF({whole("b_abs")}," (exactly "&b_abs&": bet returned)","")'
    beats = lambda t: (f'IF(b_sp="",IF(b_row=0,"only coming games have a line","no spread posted yet"),IF(b_sp=0,"beats it by winning",IF({of(t)}<0,"beats it by winning by "&b_by&" or more",'
                       f'IF(b_abs<=1,"beats it with a win or a tie","beats it by losing by "&IF({whole("b_abs")},b_abs-1,INT(b_abs))&" or less, or winning"))&{tie}))')
    over = 'IF(b_tot="",IF(b_row=0,"No over/under","No over/under posted yet"),"Over/under "&b_tot&": over is "&(INT(b_tot)+1)&" or more points"&IF(' + whole("b_tot") + '," (exactly "&b_tot&": bet returned)",""))'
    three(8, beats("b_a"), show(over), beats("b_h"), "says", 31.5, k.middle)

    # ---- records. Hidden beside them, S and T: 1 green, -1 red, 2 few games
    base, recent, ten = (("season", "g_base"),), (("games_ago", '"<=5"'),), (("games_ago", '"<=10"'),)
    place = {"b_a": ("venue", 'IF(b_neutral,"Neutral","Away")'), "b_h": ("venue", 'IF(b_neutral,"Neutral","Home")')}
    against = {"b_a": (("opponent", "b_h"),), "b_h": (("opponent", "b_a"),)}
    n_sp = lambda t, crit: n_games(t, crit, "margin_v_spread")
    said = lambda t, crit, column, word: f'COUNTIFS({_criteria(t, (*crit, (column, chr(34) + word + chr(34))))})'
    totals = (("total_points", NUMBER), ("total_line", NUMBER))
    n_ou = lambda t, crit: f'COUNTIFS({_criteria(t, (*crit, *totals))})'
    state = lambda n, yes, no, limit=FEW: (f'IF(b_ok,IF({n}=0,0,IF({n}<{limit},2,IF({yes}+{no}<{GOOD_FROM},0,IF({yes}*10>({yes}+{no})*6,1,IF({yes}*10<({yes}+{no})*4,-1,0))))),0)')

    def beaten(row: int, what: str, left: tuple, right: tuple, words: str = "", limit: int = FEW) -> None:
        cells = []
        for t, crit, a in (("b_a", left, "S"), ("b_h", right, "T")):
            n, yes = n_sp(t, crit), said(t, crit, "beat_spread", "yes")
            s.f(f"{a}{row}", state(n, yes, said(t, crit, "beat_spread", "no"), limit), looks.page)
            cells.append(f'IF({n}=0,"–",IF({a}{row}=1,"✓ ",IF({a}{row}=-1,"✗ ",""))&{yes}&" of "&{n}&"{words}"&IF({a}{row}=2," (few)",""))')
        three(row, cells[0], what, cells[1])
    season = 'IF(g_base<>g_cur,"Last season ("&g_base&")",IF(OR(g_live,g_next=0),"This season","Season "&g_cur))'
    bar(SPREAD, '"1  Beat the spread"', '"each game against its own spread"')
    beaten(SPREAD + 1, season, base, base)
    beaten(SPREAD + 2, 'IF(b_ok,IF(b_neutral,"Both at a neutral site",b_a&" away, "&b_h&" at home"),"In this game\'s setting")', (*base, place["b_a"]), (*base, place["b_h"]))
    beaten(SPREAD + 3, '"Last 5 games"', recent, recent)

    bar(OVER, '"2  Over or under"', '"both teams\' points together"')
    scored = lambda t: n_games(t, base, "margin")
    enough = lambda n: f'IF({n}<{FEW}," (few)","")'
    day = {t: f'IF({n_ou(t, base)}=0,"–",{said(t, base, "over_under", "over")}&" of "&{n_ou(t, base)}&{enough(n_ou(t, base))})' for t in ("b_a", "b_h")}
    this = {t: f'IF(OR(b_tot="",{scored(t)}=0),"–",COUNTIFS({_criteria(t, (*base, ("total_points", chr(34) + ">" + chr(34) + "&b_tot")))})&" of "&{scored(t)}&{enough(scored(t))})' for t in ("b_a", "b_h")}
    mean_total = lambda t: f'IF({scored(t)}=0,"–",{one(average(t, base, "total_points"))})'
    three(OVER + 1, day["b_a"], '"Went over that day\'s line"', day["b_h"])
    three(OVER + 2, this["b_a"], 'IF(b_tot="","Went over this game\'s line","Went over "&b_tot&", this game\'s line")', this["b_h"])
    three(OVER + 3, mean_total("b_a"), '"Average total points"', mean_total("b_h"))

    # ---- the last 10 games as strips
    bar(LAST, '"3  Last 10 games"', '"newest first, left to right"')
    beaten(LAST + 1, '"Of the last 10"', ten, ten, " beat the spread")
    for i in range(10):
        for t, letters in (("b_a", "BCDEF"), ("b_h", "KLMNO")):
            x = f"({t}f+{i})"
            g = lambda c: table_cell(c, x)
            sign = lambda c, up, down: f'IF({g(c)}="{up[0]}","{up[1]} ",IF({g(c)}="{down[0]}","{down[1]} ",IF({g(c)}="push","= ","– ")))'
            on = lambda text: show(f'IF({x}>{t}l,"",{text})')
            s.f(f"{letters[i % 5]}{LAST + 2 + i // 5}", on(f'{sign("beat_spread", ("yes", "✓"), ("no", "✗"))}&{g("opponent")}'), k.chip)
            s.f(f"{letters[i % 5]}{LAST + 4 + i // 5}", on(f'IF({g("total_line")}="","no line",{sign("over_under", ("over", "▲"), ("under", "▼"))}&{g("total_line")})'), k.chip)
    for r, text in enumerate(("Beat the spread: games 1 to 5", "Beat the spread: games 6 to 10", "Over ▲ under ▼: games 1 to 5", "Over ▲ under ▼: games 6 to 10"), LAST + 2):
        s.span("G", "J", r, text, k.what)
        s.heights[r] = 18.75

    # ---- the meetings
    bar(MET, '"4  When they met"', '"since "&g_first&", newest first"')
    w.let("b_met", "Meetings", f'IF(b_ok,COUNTIF({block("opponent", "b_a")},b_h),0)')
    won = lambda x: said("b_a", against["b_a"], "result", x)
    beaten(MET + 1, show(f'IF(b_met=0,"They have not met since "&g_first,b_a&" won "&{won("W")}&", "&b_h&" "&{won("L")}&IF({won("T")}>0,", tie "&{won("T")},"")&". Over: "&{said("b_a", against["b_a"], "over_under", "over")}&" of "&{n_ou("b_a", against["b_a"])})'),
           against["b_a"], against["b_h"], " beat the spread", FEW_MEETINGS)
    mr, = w.zone(f"Meetings on {tab_names.BETS}: row in TeamGames")
    for n in range(MEETINGS):
        prev = "b_af-1" if n == 0 else f"{mr}{2 + n}"
        find = f'IFERROR(MATCH(b_h,INDEX(TeamGames[opponent],{prev}+1):INDEX(TeamGames[opponent],b_al),0)+{prev},"")'
        w.cell(f"{mr}{3 + n}", f'=IF(b_ok,{find},"")' if n == 0 else f'=IF({prev}="","",IF({prev}>=b_al,"",{find}))')

    def listed(row: int, cells) -> None:
        """One row of a table: (first column, last column, formula or text, look)."""
        for a, b, content, look in cells:
            s.span(a, b, row, content if content is None or not content.startswith("=") else F(content[1:], None), look)
    score_head = 'IF(b_ok,"Score"&CHAR(10)&b_a&"–"&b_h,"Score")'
    listed(MET + 2, [(a, b, x, k.head) for a, b, x in (("B", "C", "Date"), ("D", "E", "Winner"), ("F", "F", "=" + score_head), ("G", "H", "Favorite"), ("I", "J", "Favorite covered?"), ("K", "L", "Beat the spread"), ("M", "M", "Line"), ("N", "N", "Points"), ("O", "O", "Result"))])
    s.heights[MET + 2] = 28.5

    def meeting(n: int):
        row = f"Lists!${mr}${3 + n}"
        g = lambda c: table_cell(c, row)
        return g, lambda text: f'=IF({row}="","",{text})'
    first = lambda g: f'IF({g("margin")}="","no score yet",IF({g("margin")}=0,"Tie",IF({g("margin")}>0,b_a,b_h)&" by "&ABS({g("margin")})))'
    points = lambda g: f'IF({g("margin")}="","–",{g("points_for")}&"–"&{g("points_against")})'
    beat = lambda g: f'IF({g("beat_spread")}="","–",IF({g("beat_spread")}="push","push",IF({g("beat_spread")}="yes",b_a,b_h)))'
    for n in range(5):
        r = MET + 3 + n
        g, on = meeting(n)
        s.heights[r] = 16.5
        sp = g("spread")
        listed(r, [("B", "C", on(day_text(g("gameday"))), k.cell), ("D", "E", on(first(g)), k.cell), ("F", "F", on(points(g)), k.cell),
                   ("G", "H", on(f'IF({sp}="","no line",IF({sp}=0,"none",IF({sp}<0,b_a,b_h)&" by "&ABS({sp})))'), k.cell),
                   ("I", "J", on(f'IF(OR({sp}="",{g("beat_spread")}=""),"–",IF({sp}=0,"no favorite",IF({g("beat_spread")}="push","= push",IF(({sp}<0)=({g("beat_spread")}="yes"),"✓ yes","✗ no"))))'), k.cell),
                   ("K", "L", on(beat(g)), k.cell), ("M", "M", on(f'IF({g("total_line")}="","no line",{g("total_line")})'), k.cell), ("N", "N", on(f'IF({g("total_points")}="","–",{g("total_points")})'), k.cell),
                   ("O", "O", on(f'IF({g("over_under")}="","–",IF({g("over_under")}="over","▲ over",IF({g("over_under")}="under","▼ under","= push")))'), k.chip)])
    s.span("B", "O", MORE - 2, "✓ green: beat the spread.  ✗ red: did not.  A record turns green above 60% or red below 40%, from 10 games on.  ▲ ▼ show direction, not good or bad.  History, not advice.", k.foot)
    s.heights[MORE - 2] = 15.75
    up(MORE - 1)
    f, e = MET + 3, MET + 7
    signs = lambda ref, a, yes=k.EASY, no=k.HARD: [(ref, f'LEFT({a},1)="✓"', yes), (ref, f'LEFT({a},1)="✗"', no)]
    for ref in (f"B{LAST + 2}:F{LAST + 3}", f"K{LAST + 2}:O{LAST + 3}", f"I{f}:J{e}"):
        s.conditions += signs(ref, ("$" if ref[0] == "I" else "") + ref.split(":")[0])
    s.conditions += won_by(k, "D", f, e, "b_a", "b_h", "E") + is_team(k, "K", f, e, "b_a", "b_h", "L")
    for r in (*range(SPREAD + 1, SPREAD + 4), LAST + 1, MET + 1):
        for ref, a in ((f"B{r}:F{r}", "S"), (f"K{r}:O{r}", "T")):
            s.conditions += [(ref, f"${a}${r}=1", k.EASY), (ref, f"${a}${r}=-1", k.HARD), (ref, f"${a}${r}=2", k.FEW)]
    for r in (OVER + 1, OVER + 2):
        s.conditions += [(f"{a}{r}:{b}{r}", f'ISNUMBER(FIND("(few)",${a}${r}))', k.FEW) for a, b in ("BF", "KO")]

    for a, b in ((SPREAD + 1, SPREAD + 3), (OVER + 1, OVER + 3), (LAST + 1, LAST + 5)):
        w.ruled(s, a, b, "GK", columns="B:O")
    w.ruled(s, f, e, "DGM", columns="B:O", head=MET + 2, used=True)

    # ---- 5: the line in words, rest and roof, win or lose by the spread
    bar(MORE, '"5  More about this game"', f'IF(has_data,g_when&", unless it says otherwise","")')

    def short(row: int, height: float, question: str, answer: str, detail: str, basis: str) -> None:
        for a, b, text, look in (("B", "D", question, k.ask), ("E", "G", answer, k.answer), ("H", "L", detail, k.detail), ("M", "O", basis, k.basis)):
            s.wide(a, b, row, text, look)
        s.heights[row] = height
    posted = '"line at the last data update"'
    short(MORE + 1, 31.5, '"What does the spread mean?"', show(f'IF(b_sp="","No spread",IF(b_sp=0,"No favorite",{spreads}))'),
          show('IF(b_sp="",IF(b_row=0,"This workbook only has lines for coming games.","No spread was posted yet."),IF(b_sp=0,"The spread is 0: whoever wins, beats it.",b_fav&" is the favorite and beats the spread by winning by "&b_by&" or more."'
               '&IF(b_abs=INT(b_abs)," By exactly "&b_abs&", the bet is returned.","")))'), show(f'IF(b_sp="","",{posted})'))
    short(MORE + 2, 31.5, '"And the over/under?"', show('IF(b_tot="","No over/under",b_tot&"")'),
          show('IF(b_tot="",IF(b_row=0,"This workbook only has lines for coming games.","No over/under was posted yet."),"Over: both teams together score "&(INT(b_tot)+1)&" or more. Under: "&IF(b_tot=INT(b_tot),b_tot-1,INT(b_tot))&" or fewer."'
               '&IF(b_tot=INT(b_tot)," By exactly "&b_tot&", the bet is returned.",""))'), show(f'IF(b_tot="","",{posted})'))
    rest = {side: f'IF({get(side + "_rest")}="","?",{get(side + "_rest")}-1)' for side in ("away", "home")}
    opener = lambda t: f'COUNTIFS({_criteria(t, (("season", get("season")),))})=0'
    first_game = f'OR({opener("b_a")},{opener("b_h")})'
    roof = get("roof")
    roof_text = f'IF({roof}="outdoors","The game is outdoors.",IF({roof}="dome","The game is indoors.",IF({roof}="closed","The roof is closed.",IF({roof}="open","The roof is open.","Roof open or closed: not known yet."))))'
    short(MORE + 3, 18.75, '"Rest and roof?"', show(f'IF(b_row=0,"–",IF({first_game},"First game of the season",{rest["away"]}&" and "&{rest["home"]}&" full days off"))'),
          show(f'IF(b_row=0,"Only known for coming games.",IF({first_game},"",b_a&" "&{rest["away"]}&", "&b_h&" "&{rest["home"]}&". ")&{roof_text})'), show('IF(b_row=0,"","this game")'))
    big = lambda t, sign: f'COUNTIFS({_criteria(t, (*base, ("margin", sign)))})'
    pick = lambda a, h: f"IF(b_fav=b_a,{a},{h})"
    wins, losses = pick(big("b_a", '">="&b_by'), big("b_h", '">="&b_by')), pick(big("b_h", '"<="&(0-b_by)'), big("b_a", '"<="&(0-b_by)'))
    short(MORE + 4, 18.75, 'IF(b_fav="","How often did they win?","Do they win or lose by "&b_by&" or more?")',
          show(f'IF(b_fav="",b_a&" won "&{big("b_a", chr(34) + ">0" + chr(34))}&" of "&{scored("b_a")},b_fav&" won by "&b_by&"+ in "&{wins}&" of "&{pick(scored("b_a"), scored("b_h"))})'),
          show(f'IF(b_fav="",b_h&" won "&{big("b_h", chr(34) + ">0" + chr(34))}&" of "&{scored("b_h")}&".",b_dog&" lost by "&b_by&" or more in "&{losses}&" of "&{pick(scored("b_h"), scored("b_a"))}&".")'),
          show(f'g_when&", any opponent"&IF(MIN({scored("b_a")},{scored("b_h")})<{FEW}," (few)","")'))
    w.ruled(s, MORE + 1, MORE + 4, "E", columns="B:O")
    up(MORE + 5)

    # ---- 6: records. Q and R: games, S and T: green or red
    na, nb = w.zone(f"Games with a spread, away team (same rows as {tab_names.BETS})", "Home team")
    bar(R1, '"6  All records"')
    s.area(f"B{R1 + 1}:D{R1 + 2}", "Which games", k.head)
    s.area(f"M{R1 + 1}:O{R1 + 2}", "Games\n(left / right team)", k.head)
    PAIRS = (("E", "E", "F", "F", "Beat the spread"), ("G", "H", "I", "J", "Went over"), ("K", "K", "L", "L", "Result v spread"))
    for a, b, c, d, text in PAIRS:
        s.span(a, d, R1 + 1, text, k.head)
        s.wide(a, b, R1 + 2, "b_a", k.away_head)
        s.wide(c, d, R1 + 2, "b_h", k.home_head)
    rows = groups("b", "games_ago", bets=True)
    top, end = R1 + 3, R1 + 2 + len(rows)
    for r, x in enumerate(rows, top):
        s.heights[r] = 15.75
        s.wide("B", "D", r, show(x.label), getattr(k, x.look))
        for t, crit, n, hidden, mark, cells in (("b_a", x.left, na, "Q", "S", [(p[0], p[1]) for p in PAIRS]), ("b_h", x.right, nb, "R", "T", [(p[2], p[3]) for p in PAIRS])):
            side = "away" if t == "b_a" else "home"
            count = f"Lists!${n}{r}"
            w.cell(f"{n}{r}", f"=IF(b_ok,{n_sp(t, crit)},0)")
            s.f(f"{hidden}{r}", count, looks.page)
            yes = said(t, crit, "beat_spread", "yes")
            s.f(f"{mark}{r}", state(f"{hidden}{r}", yes, said(t, crit, "beat_spread", "no")).replace(",2,", ",2," if x.mark else ",0,"), looks.page)
            values = (f'{yes}&" of "&{count}', f'IF({n_ou(t, crit)}=0,"–",{said(t, crit, "over_under", "over")}&" of "&{n_ou(t, crit)})', f"ROUND(ROUND({average(t, crit, 'margin_v_spread')},9),1)")
            for (a, b), value, look in zip(cells, values, ("cell", "cell", "gap")):
                s.wide(a, b, r, show(f'IF({count}=0,"–",{value})'), getattr(k, f"{look}_{side}"))
        s.wide("M", "O", r, show(counted(f"Lists!${na}{r}", f"Lists!${nb}{r}", x.mark)), k.cell)
    for a, mark, few_in in (("E", "S", ("E", "G:H", "K")), ("F", "T", ("F", "I:J", "L"))):
        s.conditions += [(f"{a}{top}:{a}{end}", f"${mark}{top}=1", k.BEATS), (f"{a}{top}:{a}{end}", f"${mark}{top}=-1", k.LOSES)]
        for c in few_in:
            c, d = c[0], c[-1]
            s.conditions.append((f"{c}{top}:{d}{end}", f"${mark}{top}=2", k.FEW))
    s.conditions.append((f"M{top}:O{end}", f'ISNUMBER(FIND("(few)",$M{top}))', k.FEW))
    w.ruled(s, top, end, "EGKM", columns="B:O", head=R1 + 1)
    s.span("B", "O", end + 1, '"4 of 14": in 4 of 14 games the team did better than its spread. A game exactly on the line counts in the 14, but not in the 4.  "Went over": both teams\' points together were higher than that day\'s over/under.  '
           '"Result v spread": +1.8 means 1.8 points better per game than the spread asked for, -6.3 means 6.3 worse.  '
           f"Each game is judged by the last line before kickoff.  (few) = fewer than {FEW} games.", looks.note)
    s.heights[end + 1] = 32.25
    up(end + 2)
    assert end + 3 == R2

    # ---- 7: last 10 games
    bar(R2, '"7  Last 10 games of each team, with scores"', '"newest first"')
    s.wide("B", "F", R2 + 1, show("INDEX(t_label,b_an)"), k.away_head)
    s.area(f"G{R2 + 1}:J{R2 + 2}", "Game", k.head)
    s.wide("K", "O", R2 + 1, show("INDEX(t_label,b_hn)"), k.home_head)
    COLUMNS = {"b_a": (("B", "C"), ("D", "E"), ("F", "F")), "b_h": (("K", "L"), ("M", "N"), ("O", "O"))}
    for t, columns in COLUMNS.items():
        for (a, b), text in zip(columns, ("Opponent and score", "Spread, beaten?", "Over/under")):
            s.span(a, b, R2 + 2, text, k.head)
    for n in range(10):
        r = R2 + 3 + n
        s.heights[r] = 15.75
        s.span("G", "J", r, f"{n + 1} games back" if n else "Latest game", k.what)
        for t, columns in COLUMNS.items():
            x, look = f"({t}f+{n})", k.cell_away if t == "b_a" else k.cell_home
            g = lambda c: table_cell(c, x)
            for (a, b), text in zip(columns, (
                    f'IF({g("venue")}="Away","at ","v ")&{g("opponent")}&IF({g("margin")}="",""," "&{g("points_for")}&"–"&{g("points_against")})',
                    f'IF({g("spread")}="","no line",{signed(g("spread"))}&IF({g("beat_spread")}="","",", "&{g("beat_spread")}))',
                    f'IF({g("total_line")}="","no line",IF({g("over_under")}="","line",{g("over_under")})&" "&{g("total_line")})')):
                s.wide(a, b, r, show(f'IF({x}>{t}l,"–",{text})'), look)
    w.ruled(s, R2 + 3, R2 + 12, "GK", columns="B:O", head=R2 + 1)
    s.span("B", "O", R2 + 13, '"-3.5, no": the team was the favorite by 3.5 points and did not beat the spread.  "+11.5, yes": it was the underdog by 11.5 and did better.  "over 40.5": more than 40.5 points were scored.', looks.note)
    s.heights[R2 + 13] = 18
    up(R2 + 14)

    # ---- 8: every meeting
    bar(R3, 'IF(b_ok,"8  Every time "&b_a&" and "&b_h&" met","8  Every meeting")', '"since "&g_first&", newest first"')
    s.wide("B", "O", R3 + 1, f'IF(b_ok,IF(b_met=0,"These two teams have not met since "&g_first&".",IF(b_met<{FEW_MEETINGS},"Only "&b_met&IF(b_met=1," meeting"," meetings")&" since "&g_first&" (few): too few to say anything.","")),"")', k.note)
    s.conditions.append((f"B{R3 + 1}:O{R3 + 1}", f'$B{R3 + 1}<>""', k.NOTE))
    s.heights.update({R3 + 1: 16.5, R3 + 2: 28.5})
    spans = (("B", "D"), ("E", "E"), ("F", "F"), ("G", "H"), ("I", "J"), ("K", "L"), ("M", "N"), ("O", "O"))
    listed(R3 + 2, [(a, b, x, k.head) for (a, b), x in zip(spans, ("Date", "Winner", "=" + score_head, '=IF(b_ok,b_a&" spread","Spread")', "Beat the spread", "Over/under line", "Total points", "Over or under"))])
    top = R3 + 3
    for n in range(MEETINGS):
        r = top + n
        g, on = meeting(n)
        s.heights[r] = 15.75
        row = f"Lists!${mr}${3 + n}"
        texts = (f'{day_text(g("gameday"))}&" · "&{game_in("TeamGames", row)}', first(g), points(g), f'IF({g("spread")}="","no line",{signed(g("spread"))})', beat(g),
                 f'IF({g("total_line")}="","no line",{g("total_line")})', f'IF({g("total_points")}="","–",{g("total_points")})', f'IF({g("over_under")}="","–",{g("over_under")})')
        listed(r, [(a, b, on(text), k.item if a == "B" else k.item_cell) for (a, b), text in zip(spans, texts)])
    end = top + MEETINGS - 1
    s.conditions += won_by(k, "E", top, end, "b_a", "b_h") + is_team(k, "I", top, end, "b_a", "b_h", "J")
    w.ruled(s, top, end, "EGK", columns="B:O", head=R3 + 2, used=True)
    s.span("B", "O", end + 1, "History, not advice. Past results do not predict future ones, and the lines already reflect injuries and starters that these records do not show. Your betting app may show other lines today. Playoff games count.\n"
           f"Spread = the points the favorite must win by.  Over/under = the line for both teams' points added together.  Data and lines: {SOURCE}.", looks.note)
    s.heights[end + 1] = 44.25


# ---------------------------------------------------------------- Player History
def players(w: Workshop) -> None:
    k, looks = w.skin, w.looks
    team_box, position_box, player_box, season_box = (f"{tab_names.at(tab_names.HISTORY)}${a}$4" for a in "BCEG")
    w.let("g_srows", "Rows of PlayerSeasons", "COUNT(PlayerSeasons[season])")
    for name, a in (("y_tteam", team_box), ("y_tposition", position_box), ("y_tplayer", player_box), ("y_tseason", season_box)):
        w.typed(name, a)
    w.let("y_tn", f"{tab_names.HISTORY}: number of the team", "IF(has_data,IFERROR(MATCH(y_tteam,t_label,0),0),0)")
    w.let("y_pn", "Number of the position", "IFERROR(MATCH(y_tposition,l_codes,0),0)")
    roster(w, "y", "y_tn", f'IF(OR(y_pn=0,{{position}}<>{position_box}),"",(g_cur-{{season}})*10000+{{rank}})', "{name}", TEAM_PLAYERS)
    w.let("y_row", "The player: row in PlayerSeasons (0 = not in the list)", f'IF(OR(y_count=0,{player_box}=""),0,IFERROR(INDEX(y_rows,MATCH(y_tplayer,y_all,0)),0))')
    w.let("y_id", "His number in the data", f'IF(y_row=0,"",{table_cell("player_id", "y_row", "PlayerSeasons")})')
    w.let("y_name", "His name", f'IF(y_row=0,"",{table_cell("player", "y_row", "PlayerSeasons")})')
    sr, sy = w.zone("His seasons: row in PlayerSeasons", "Season")
    for r in range(3, 3 + SEASONS):
        prev = f"{sr}{r - 1}"
        w.cell(f"{sr}{r}", '=IF(y_row=0,"",y_row)' if r == 3 else
               f'=IF({prev}="","",IF({prev}>=g_srows,"",IFERROR(MATCH(y_id,INDEX(PlayerSeasons[player_id],{prev}+1):INDEX(PlayerSeasons[player_id],g_srows),0)+{prev},"")))')
        w.cell(f"{sy}{r}", f'=IF({sr}{r}="","",{table_cell("season", f"{sr}{r}", "PlayerSeasons")})')
    w.name("y_srow", f"Lists!${sr}$3:${sr}${2 + SEASONS}")
    w.name("y_syear", f"Lists!${sy}$3:${sy}${2 + SEASONS}")
    w.let("y_ns", "His seasons", "COUNT(y_srow)")
    w.name("y_seasons", f"Lists!${sy}$3:INDEX(Lists!${sy}$3:${sy}${2 + SEASONS},MAX(1,y_ns))")
    w.let("y_sn", "The chosen season: place in that list (0 = not there)", "IFERROR(MATCH(y_tseason,y_syear,0),0)")
    w.let("y_state", "0 no data, 1 team, 2 position, 3 player, 4 season is missing or wrong, 5 ready", "IF(NOT(has_data),0,IF(y_tn=0,1,IF(y_pn=0,2,IF(y_row=0,3,IF(y_sn=0,4,5)))))")
    w.let("y_ok", "A player is chosen", "y_state>=4")
    w.let("y_all_ok", "A player and one of his seasons are chosen", "y_state=5")
    player_block(w, "y", "y_ok")
    w.let("y_s", "The season", "IF(y_all_ok,INDEX(y_syear,y_sn),0)")
    w.let("y_r", "Its row in PlayerSeasons", "IF(y_all_ok,INDEX(y_srow,y_sn),1)")
    w.let("y_r0", "Row of the season before (0 = he did not play)", "IF(y_all_ok,IFERROR(INDEX(y_srow,MATCH(y_s-1,y_syear,0)),0),0)")
    w.let("y_wf", "First row of that season in PlayerGames", 'IF(y_all_ok,MATCH(y_s,INDEX(PlayerGames[season],y_xf):INDEX(PlayerGames[season],y_xl),0)+y_xf-1,1)')
    w.let("y_wn", "Games in that season", f'IF(y_all_ok,COUNTIFS({_player("y", (("season", "y_s"),))}),0)')
    w.let("y_rn", "Of these, regular season", f'IF(y_all_ok,COUNTIFS({_player("y", (("season", "y_s"), ("season_type", chr(34) + "REG" + chr(34))))}),0)')
    w.let("y_rf", "First row of the regular season; playoff games stand above it", "y_wf+y_wn-y_rn")
    w.let("y_now", "The chosen season is going on", "AND(y_s=g_cur,g_live)")

    absent(w, "y", "y_tn", "y_ok", "y_now")
    line1 = (f'IF(y_state=0,g_empty,CHOOSE(y_state,"Choose his latest team in box 1","Choose a position in box 2",IF({player_box}="","Choose a player in box 3",{player_box}&" is not in the list of "&INDEX(t_label,y_tn)&", "&{position_box}&": choose a player in box 3"),'
             f'IF({season_box}="","Choose a season in box 4",y_name&" has no regular season "&{season_box}&" in this workbook: choose another one in box 4"),y_name&", "&{position_box}&", "&INDEX(t_label,y_tn)&" · "&{played("y")}))')
    line2 = f'IF(y_state=0,"It takes a minute or two.",IF(y_state<5,"Click the yellow box, then the small arrow.",IF(y_out,"Has not played since week "&{table_cell("week", "y_xf", "PlayerGames")}&" · ","")&"Fantasy points use the rules on {tab_names.SCORING}"))'
    s = w.screen(tab_names.HISTORY, line1, line2, "y_state<5,y_out")
    for a, b, text, value, source, prompt in (("B", "B", "1  Team (his latest)", w.picks.team, "t_label", "The last team he played for."), ("C", "D", "2  Position", w.picks.position, "l_codes", "QB, RB, WR, TE or K."),
                                              ("E", "F", "3  Player", w.picks.player, "y_list", "Players of this team and position, past players last."),
                                              ("G", "G", "4  Season", w.picks.season, "y_seasons", "One of his seasons.")):
        s.span(a, b, 3, text, looks.box_label)
        s.span(a, b, 4, value, k.box_number if a == "G" else k.box)
        s.choice(f"{a}4", source, text[3:], prompt)
    s.area("K3:N4", "For a player who has retired, choose his last team. Past players come last in the list.", looks.hint_wrap)
    s.heights.update({3: 15, 4: 18.75})
    R1 = 22
    R2 = R1 + 2 + SEASONS + 2
    w.jumps(s, (("By season", R1), ("By week", R2)))
    listed = "INDEX(y_syear,1)>=g_base"
    since = 'IF(g_base<>g_cur,"since "&g_base,IF(g_live,"this season","in "&g_cur))'
    s.wide("K", "N", 6, f'IF(y_ok,IF({listed},"Go to {tab_names.PROPS_ONE} →",""),"")', k.go)
    s.link("K6", tab_names.PROPS_ONE, "B4", f"Go to {tab_names.PROPS_ONE} →")

    # ---- the short version
    w.title(s, 6, '"The short version"', '"regular season"')
    show = lambda text: f'IF(y_all_ok,{text},"")'
    q = lambda c, r="y_r": table_cell(c, r, "PlayerSeasons")
    plural = words((f"{n}s" for _, _, n in POSITIONS), "MAX(1,y_pn)")
    w.short(s, 7, 17.25, 'IF(y_all_ok,IF(y_now,"How is he doing in ","How did he do in ")&y_s&"?","How is he doing?")', show(f'{one(q("fantasy_points_avg"))}&" fantasy points a game"'),
            show(f'{one(q("fantasy_points"))}&" in all: number "&{q("rank_at_position")}&" of "&{q("players_at_position")}&" "&{plural}&"."'), show(f'{games_word(q("games"))}&{few(q("games"))}'))
    gap = f'({q("fantasy_points_avg")}-{q("fantasy_points_avg", "y_r0")})'
    w.short(s, 8, 30.75, 'IF(y_all_ok,IF(y_now,"Better than last season?","Better than in "&(y_s-1)&"?"),"Better than last season?")',
            show(f'IF(y_r0=0,"–",IF({one(f"ABS{gap}")}={one("0")},"About the same",IF({gap}>0,"Up ","Down ")&{one(f"ABS{gap}")}&" fantasy points a game"))'),
            show(f'IF(y_r0=0,"No regular-season games in "&(y_s-1)&".",{one(q("fantasy_points_avg", "y_r0"))}&" a game in "&(y_s-1)&".")'),
            show(f'IF(y_r0=0,"",{games_word(q("games", "y_r0"))}&" in "&(y_s-1)&{few(q("games", "y_r0"))})'))
    pts = lambda r: table_cell("fantasy_points", r, "PlayerGames")
    five = f"{pts('y_rf')}:{pts('(y_rf+MIN(5,y_rn)-1)')}"
    parts = "&".join(f'IF(y_rn>{i},"{", " if i else ""}"&{one(pts(f"(y_rf+{i})"))},"")' for i in range(5))
    w.short(s, 9, 17.25, 'IF(OR(NOT(y_all_ok),y_now),"Lately?","At the end of "&y_s&"?")', show(f'{one(f"AVERAGE({five})")}&" fantasy points a game"'), show(f'{parts}&" (newest first)."'),
            show(f'IF(y_rn>=5,"last 5 games",{games_word("y_rn")}&" (few)")'))
    season = f"{pts('y_rf')}:{pts('(y_rf+y_rn-1)')}"
    for x, fn in (("y_hi", "MAX"), ("y_lo", "MIN")):
        w.let(x, f"{'Best' if fn == 'MAX' else 'Worst'} week: row in PlayerGames", f"IF(y_rn=0,1,MATCH({fn}({season}),{season},0)+y_rf-1)")
    when = lambda r: f'{table_cell("week", r, "PlayerGames")}&IF({table_cell("venue", r, "PlayerGames")}="Away"," at "," v ")&{table_cell("opponent", r, "PlayerGames")}'
    w.short(s, 10, 17.25, '"Best and worst week?"', show(f'{one(pts("y_hi"))}&" and "&{one(pts("y_lo"))}'), show(f'"Week "&{when("y_hi")}&", week "&{when("y_lo")}&"."'),
            show(f'IF(y_now,"this season","season "&y_s)&{few("y_rn")}'))
    s.area("K7:N10", F(f'IF(y_ok,IF({listed},"How often did he go over a line? Open {tab_names.PROPS_ONE} and choose him there.","He is not on {tab_names.PROPS_ONE}. It lists only players with a game "&{since}&"."),'
           f'"How often did a player go over a line? Open {tab_names.PROPS_ONE}. It lists players with a game "&{since}&".")', None), looks.note)

    w.ruled(s, 7, 10, "C")

    # ---- columns that follow the position
    heads, cols = w.zone("Columns by position: heading", "Column")
    for i, p in enumerate(CODES):
        for j, (text, column) in enumerate((*COLUMNS_OF[p], (PAIR_OF[p][0], PAIR_OF[p][1]), ("", PAIR_OF[p][2]), LAST_OF[p])):
            w.cell(f"{heads}{3 + 9 * i + j}", text or None)
            w.cell(f"{cols}{3 + 9 * i + j}", column or None)
    hd, cs, cw = w.zone("Columns for this position: heading", "Place in PlayerSeasons", "Place in PlayerGames")
    for j in range(9):
        r = 3 + j
        name = f"INDEX(Lists!${cols}$3:${cols}$47,(MAX(1,y_pn)-1)*9+{j + 1})"
        w.cell(f"{hd}{r}", f'=INDEX(Lists!${heads}$3:${heads}$47,(MAX(1,y_pn)-1)*9+{j + 1})&""')
        w.cell(f"{cs}{r}", f'=IF({name}="",0,IFERROR(MATCH({name},PlayerSeasons[[#Headers],[season]:[built_utc]],0),0))')
        w.cell(f"{cw}{r}", f'=IF({name}="",0,MATCH({name},PlayerGames[[#Headers],[season]:[built_utc]],0))')

    def heading(row: int, texts) -> None:
        for a, text in zip("BCDEFGHIKLMN", texts):
            s.f(f"{a}{row}", text, k.head)
        s.heights[row] = 28.5
    stat_heads = [f"Lists!${hd}${3 + j}" for j in range(6)]

    # ---- 1: seasons
    w.title(s, R1, '"1  Season by season"', '"regular season only"')
    heading(R1 + 1, ('"Season"', '"Games"', '"Fantasy points a game"', '"Fantasy points in all"', f'"Rank at "&IF(y_pn=0,"position",{position_box})', *stat_heads, '"Best week"'))
    top = R1 + 2
    for n in range(SEASONS + 1):
        r = top + n
        s.heights[r] = 15.75
        x = f"Lists!${sr}{3 + n}"
        here = f"y_ns>={n + 1}" if n < SEASONS else "FALSE"
        total = f"y_ns={n}" if n else "FALSE"
        g = lambda c: table_cell(c, x, "PlayerSeasons")
        def cell(a: str, value: str, last: str, style: int) -> None:
            s.f(f"{a}{r}", f'IF(AND(y_ok,{here}),{value},IF(AND(y_ok,{total}),{last},""))', style)
        above = lambda a, fn="SUM": f"{fn}(${a}${top}:${a}{r - 1})" if n else '""'
        cell("B", f'{g("season")}&" · "&{g("team")}', '"All seasons"', k.item)
        cell("C", g("games"), above("C"), k.item_count)
        cell("D", g("fantasy_points_avg"), f'{above("E")}/{above("C")}' if n else '""', k.item_bold)
        cell("E", g("fantasy_points"), above("E"), k.item_real)
        place = g("rank_at_position")
        cell("F", f'{ordinal(place)}&" of "&{g("players_at_position")}', '"–"', k.item_cell)
        for j, a in enumerate("GHIKLM"):
            c = f"Lists!${cs}${3 + j}"
            cell(a, f'IF({c}=0,"",INDEX({SEASON_CELLS},{x},MAX(1,{c})))', f'IF({c}=0,"",{above(a)})', k.item_count)
        cell("N", g("best_game"), above("N", "MAX"), k.item_real)
    total = f'$B{top}="All seasons"'
    s.conditions += [(f"{a}{top}:{b}{top + SEASONS}", total, look) for a, b, look in (("B", "B", k.BOLD), ("C", "I", k.TOTAL), ("K", "N", k.TOTAL))]
    for columns, cuts in (("B:I", "DG"), ("K:N", "")):
        w.ruled(s, top, top + SEASONS, cuts, columns=columns, head=R1 + 1, used=True)
    s.span("B", "I", top + SEASONS + 1, "Totals and ranks count the regular season. The columns change with the position.", k.foot)
    s.heights[top + SEASONS + 1] = 15.75

    # ---- 2: weeks
    w.title(s, R2, 'IF(y_all_ok,"2  Week by week, "&y_s,"2  Week by week")', '"newest first"')
    pair = f"Lists!${hd}$9"
    heading(R2 + 1, ('"Week"', '"Opponent"', '"Fantasy points"', pair, '"Team result"', *stat_heads, f"Lists!${hd}$11"))
    top = R2 + 2
    for n in range(WEEKS):
        r = top + n
        s.heights[r] = 15.75
        x = f"(y_wf+{n})"
        g = lambda c: table_cell(c, x, "PlayerGames")
        on = lambda text: f'IF({n + 1}<=y_wn,{text},"")'
        s.f(f"B{r}", on(f'IF({g("season_type")}="REG","Week ","Playoffs, week ")&{g("week")}'), k.item)
        s.f(f"C{r}", on(f'IF({g("team")}={q("team")},"",{g("team")}&" ")&IF({g("venue")}="Away","at ","v ")&{g("opponent")}'), k.item_cell)
        s.f(f"D{r}", on(g("fantasy_points")), k.item_bold)
        a, b = f"Lists!${cw}$9", f"Lists!${cw}$10"
        s.f(f"E{r}", on(f'IF({a}=0,"",INDEX({GAME_CELLS},{x},MAX(1,{a}))&" / "&INDEX({GAME_CELLS},{x},MAX(1,{b})))'), k.item_cell)
        which = f'TeamGames[team],{g("team")},TeamGames[season],y_s,TeamGames[week],{g("week")}'
        score = lambda c: f"SUMIFS(TeamGames[{c}],{which})"
        s.f(f"F{r}", on(f'IF(COUNTIFS({which},TeamGames[margin],{NUMBER})=0,"no score yet",IF({score("margin")}>0,"Won ",IF({score("margin")}<0,"Lost ","Tied "))&{score("points_for")}&"–"&{score("points_against")})'), k.item_cell)
        for a, j in zip("GHIKLMN", (0, 1, 2, 3, 4, 5, 8)):
            c = f"Lists!${cw}${3 + j}"
            s.f(f"{a}{r}", on(f'IF({c}=0,"",INDEX({GAME_CELLS},{x},MAX(1,{c})))'), k.item_count)
    for columns, cuts in (("B:I", "DEG"), ("K:N", "")):
        w.ruled(s, top, top + WEEKS - 1, cuts, columns=columns, head=R2 + 1, used=True)
    s.span("B", "I", top + WEEKS, f'Weeks he missed are not listed. Playoff games appear in this list, marked "Playoffs", but do not count in the totals. Data: {SOURCE}.', k.foot)
    s.heights[top + WEEKS] = 28.5

    # ---- the chart: weeks of the regular season, first week first
    cg, cv, ct = w.zone("Chart: week", "Fantasy points", "Title")
    for i in range(18):
        r, x = 3 + i, f"(y_rf+y_rn-{i + 1})"
        w.cell(f"{cg}{r}", f'=IF(y_rn>{i},"Wk "&{table_cell("week", x, "PlayerGames")}&" "&{table_cell("opponent", x, "PlayerGames")},"")')
        w.cell(f"{cv}{r}", f"=IF(y_rn>{i},{pts(x)},NA())")
    w.cell(f"{ct}3", '=IF(y_all_ok,"Fantasy points per week, "&y_s&IF(y_wn>y_rn," (regular season)",""),"Fantasy points per week")')
    s.chart = Chart(f"Lists!${ct}$3", f"Lists!${cg}$3:${cg}$20", [Series("bar", cv, palette.SOFT, label="outEnd", number="0.0")], (1, 10), (11982449, 2070100), legend=False)


# ---------------------------------------------------------------- Glossary
WORDS = (
    ("Allowed, gives up", "What the other teams scored against this team. For the team itself, lower is better.", 18),
    ("Average team", "All games of all 32 teams together, per game.", 18),
    ("Beat the spread", "Do better than the spread asked for. A favorite at -7 beats it by winning by 8 or more. The underdog at +7 beats it by winning, or by losing by 6 or fewer.", 30.75),
    ("D/ST", "Team defense and special teams: sacks, tackles, interceptions, returns, points and yards allowed.", 18),
    ("EASY, HARD", "How much a defense gives up to a position. EASY: among the 8 teams that give up the most, and at least 10% above the average team. HARD: among the 8 that give up the least, and at least 10% below. "
                   "Everything else is average.", 44.25),
    ("Fantasy points", f"Points for a player's statistics, counted with the rules on {tab_names.SCORING}. Never the points on the scoreboard.", 18),
    ("Favorite, underdog", "The team expected to win, and the other one. The favorite has the negative spread, for example HOU -7.", 18),
    ("(few)", "Fewer than 5 games, or fewer than 3 when two teams met. One game can change such a number a lot.", 18),
    ("Line", "The number a betting app offers, for example 99.5 receiving yards. You bet on over or under.", 18),
    ("Middle game", "Sort his games from low to high: this is the one in the middle (the median). One huge game cannot push it up.", 18),
    ("Milestone", f"A round number that a player reaches or not, such as 80+ rushing yards: 80 or more. {tab_names.MILESTONES} shows five or ten of them for each player and statistic, and how often he reached each one.", 30.75),
    ("Neutral site", "A stadium that is home to neither team, for example the games in Europe and the Super Bowl.", 18),
    ("Offense", "QB, RB, WR, TE and K of a team added together.", 18),
    ("Over/under", "The line for the points of both teams added together. Also called the total.", 18),
    ("Points", 'The real points on the scoreboard, unless "fantasy" is written in front.', 18),
    ("PPR", '"Points per reception": fantasy points for every catch. Full PPR is 1, half PPR is 0.5.', 18),
    ("Push", "The result lands exactly on the line. The bet is returned.", 18),
    ("Result v spread", "The real winning margin compared with the spread, per game. +2.0 is 2 points better than the spread asked for.", 18),
    ("Safer step", f"On {tab_names.MILESTONES}: the highest milestone, not above the one his average reaches (or the first one, if it reaches none), that he reached in at least 60% of the games that count. History, not a promise.", 30.75),
    ("Spread", "The points by which the favorite must win. HOU -7 and PHI +7 are the two sides of the same spread.", 18),
    ("Target", "A pass thrown to this player, caught or not.", 18),
)


def glossary(w: Workshop) -> None:
    s = w.screen(tab_names.GLOSSARY, '"What the words mean"', '"In alphabetical order"', "")
    s.span("B", "I", 3, "Words", w.looks.section)
    s.heights[3] = 22.5
    for r, (word, text, height) in enumerate(WORDS, 4):
        s.put(f"B{r}", word, w.skin.row_this)
        s.span("C", "I", r, text, w.skin.detail)
        s.heights[r] = height
    w.ruled(s, 4, 3 + len(WORDS), "C")


# ---------------------------------------------------------------- charts
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_C = "http://schemas.openxmlformats.org/drawingml/2006/chart"
NS_XDR = "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"
# "Show #N/A as an empty cell" (Excel 365): without it, a column without a value would carry the label "#N/A".
NA_IS_EMPTY = ('<c:extLst><c:ext uri="{56B9EC1D-385E-4148-901F-78D8002777C0}" xmlns:c16r3="http://schemas.microsoft.com/office/drawing/2017/03/chart">'
               '<c16r3:dataDisplayOptions16><c16r3:dispNaAsBlank val="1"/></c16r3:dataDisplayOptions16></c:ext></c:extLst>')


class Series(NamedTuple):
    kind: str                                            # "bar" or "line"
    column: str                                          # its column on Lists; the name is in row 2
    color: str
    dash: bool = False
    square: bool = False
    label: str = "inBase"                                # where the numbers of a bar stand
    number: str = "General"


class Chart(NamedTuple):
    title: str                                           # a text, or a cell on Lists
    categories: str
    series: list[Series]
    at: tuple[int, int]                                  # column and row before the top left corner
    size: tuple[int, int]                                # in EMU
    legend: bool = True


def drawing_xml(chart: Chart, name: str) -> str:
    (col, row), (cx, cy) = chart.at, chart.size
    return (f'{XML_DECL}<xdr:wsDr xmlns:xdr="{NS_XDR}" xmlns:a="{NS_A}"><xdr:oneCellAnchor><xdr:from><xdr:col>{col}</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>{row}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>'
            f'<xdr:ext cx="{cx}" cy="{cy}"/><xdr:graphicFrame macro=""><xdr:nvGraphicFramePr><xdr:cNvPr id="2" name="Chart 1" descr={quoteattr(name)}/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr>'
            '<xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>'
            f'<a:graphic><a:graphicData uri="{NS_C}"><c:chart xmlns:c="{NS_C}" xmlns:r="{NS_REL}" r:id="rId1"/></a:graphicData></a:graphic>'
            "</xdr:graphicFrame><xdr:clientData/></xdr:oneCellAnchor></xdr:wsDr>")


def chart_xml(chart: Chart, lists: dict[str, object]) -> str:
    """The chart with the values of its cells, which Protected View and phones may show without calculating."""
    first, last = (int(x) for x in re.findall(r"\$(\d+)", chart.categories))
    text_size = lambda size, bold=0, color=palette.TEXT: f'<a:defRPr sz="{size}" b="{bold}"><a:solidFill><a:srgbClr val="{color.lstrip("#")}"/></a:solidFill><a:latin typeface="Calibri"/></a:defRPr>'

    def cells(column: str) -> list[object]:
        return [lists.get(f"{column}{r}") for r in range(first, last + 1)]

    def text_cache(values) -> str:
        return f'<c:strCache><c:ptCount val="{len(values)}"/>' + "".join(f'<c:pt idx="{i}"><c:v>{escape(shown(v))}</c:v></c:pt>' for i, v in enumerate(values) if v not in (None, "")) + "</c:strCache>"

    if chart.title.startswith("Lists!"):
        ref = chart.title.replace("Lists!", "").replace("$", "")
        title = (f'<c:tx><c:strRef><c:f>{chart.title}</c:f>{text_cache([lists[ref]])}</c:strRef></c:tx><c:overlay val="0"/>'
                 f'<c:txPr><a:bodyPr/><a:lstStyle/><a:p><a:pPr>{text_size(1200, 1)}</a:pPr><a:endParaRPr lang="en-US"/></a:p></c:txPr>')
    else:
        run = text_size(1200, 1).replace("defRPr", "rPr").replace("<a:rPr ", '<a:rPr lang="en-US" ')
        title = f'<c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:pPr>{text_size(1200, 1)}</a:pPr><a:r>{run}<a:t>{escape(chart.title)}</a:t></a:r></a:p></c:rich></c:tx><c:overlay val="0"/>'
    category_column = re.search(r"\$([A-Z]+)\$", chart.categories)[1]
    drawn = {"bar": "", "line": ""}
    for i, s in enumerate(chart.series):
        fill = f'<a:solidFill><a:srgbClr val="{s.color.lstrip("#")}"/></a:solidFill>'
        values = cells(s.column)
        numbers = "".join(f'<c:pt idx="{n}"><c:v>{book.number_text(v)}</c:v></c:pt>' for n, v in enumerate(values) if isinstance(v, (int, float)))
        head = f'<c:ser><c:idx val="{i}"/><c:order val="{i}"/><c:tx><c:strRef><c:f>Lists!${s.column}$2</c:f>{text_cache([lists[f"{s.column}2"]])}</c:strRef></c:tx>'
        data = (f'<c:cat><c:strRef><c:f>{chart.categories}</c:f>{text_cache(cells(category_column))}</c:strRef></c:cat>'
                f'<c:val><c:numRef><c:f>Lists!${s.column}${first}:${s.column}${last}</c:f><c:numCache><c:formatCode>General</c:formatCode><c:ptCount val="{len(values)}"/>{numbers}</c:numCache></c:numRef></c:val>')
        if s.kind == "bar":
            drawn["bar"] += (f'{head}<c:spPr>{fill}</c:spPr><c:invertIfNegative val="0"/><c:dLbls><c:numFmt formatCode="{s.number}" sourceLinked="0"/><c:spPr><a:noFill/><a:ln><a:noFill/></a:ln></c:spPr>'
                             f'<c:txPr><a:bodyPr/><a:lstStyle/><a:p><a:pPr>{text_size(900)}</a:pPr><a:endParaRPr lang="en-US"/></a:p></c:txPr><c:dLblPos val="{s.label}"/><c:showLegendKey val="0"/><c:showVal val="1"/>'
                             f'<c:showCatName val="0"/><c:showSerName val="0"/><c:showPercent val="0"/><c:showBubbleSize val="0"/></c:dLbls>{data}</c:ser>')
        else:
            mark = (f'<c:marker><c:symbol val="{"square" if s.square else "circle"}"/><c:size val="6"/><c:spPr>{fill}</c:spPr></c:marker>' if len(chart.series) == 2 and chart.series[0].kind == "line"
                    else '<c:marker><c:symbol val="none"/></c:marker>')
            drawn["line"] += (f'{head}<c:spPr><a:ln w="25400" cap="rnd">{fill}<a:prstDash val="{"dash" if s.dash else "solid"}"/><a:round/></a:ln></c:spPr>{mark}{data}<c:smooth val="0"/></c:ser>')
    axes = '<c:axId val="50010001"/><c:axId val="50010002"/>'
    plots = ""
    if drawn["bar"]:
        plots += f'<c:barChart><c:barDir val="col"/><c:grouping val="clustered"/><c:varyColors val="0"/>{drawn["bar"]}<c:gapWidth val="60"/>{axes}</c:barChart>'
    if drawn["line"]:
        plots += f'<c:lineChart><c:grouping val="standard"/><c:varyColors val="0"/>{drawn["line"]}<c:marker val="1"/>{axes}</c:lineChart>'
    small = f'<c:txPr><a:bodyPr/><a:lstStyle/><a:p><a:pPr>{text_size(900)}</a:pPr><a:endParaRPr lang="en-US"/></a:p></c:txPr>'

    def axis(kind: str, own: str, other: str, side: str, grid: str, tail: str) -> str:
        return (f'<c:{kind}><c:axId val="{own}"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="0"/><c:axPos val="{side}"/>{grid}<c:numFmt formatCode="General" sourceLinked="0"/>'
                f'<c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="low"/>{small}<c:crossAx val="{other}"/><c:crosses val="autoZero"/>{tail}</c:{kind}>')
    line, card = palette.GRID.lstrip("#"), palette.CARD.lstrip("#")
    grid = f'<c:majorGridlines><c:spPr><a:ln w="9525"><a:solidFill><a:srgbClr val="{line}"/></a:solidFill></a:ln></c:spPr></c:majorGridlines>'
    return (f'{XML_DECL}<c:chartSpace xmlns:c="{NS_C}" xmlns:a="{NS_A}" xmlns:r="{NS_REL}"><c:date1904 val="0"/><c:roundedCorners val="0"/><c:chart><c:title>{title}</c:title><c:autoTitleDeleted val="0"/>'
            f'<c:plotArea><c:layout/>{plots}'
            + axis("catAx", "50010001", "50010002", "b", "", '<c:auto val="0"/><c:lblAlgn val="ctr"/><c:lblOffset val="100"/><c:noMultiLvlLbl val="0"/>')
            + axis("valAx", "50010002", "50010001", "l", grid, '<c:crossBetween val="between"/>')
            + "</c:plotArea>" + (f'<c:legend><c:legendPos val="b"/><c:overlay val="0"/>{small}</c:legend>' if chart.legend else "")
            + f'<c:plotVisOnly val="0"/><c:dispBlanksAs val="gap"/>{NA_IS_EMPTY}</c:chart>'
            f'<c:spPr><a:solidFill><a:srgbClr val="{card}"/></a:solidFill><a:ln w="9525"><a:solidFill><a:srgbClr val="{line}"/></a:solidFill></a:ln></c:spPr></c:chartSpace>')


# ---------------------------------------------------------------- the values of the formulas
class ExcelError(Exception):
    """An error value; ``args[0]`` is its text."""


NOT_AVAILABLE = "#N/A"


def shown(v) -> str:
    """A value as text, as ``&`` gives it."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, str):
        return v
    text = f"{v:.15g}"
    return text if "e" not in text else format(Decimal(text), "f")


def rounded(x: float, digits: int) -> float:
    """Half away from zero, on the 15 digits that Excel sees."""
    return float(Decimal(f"{x:.15g}").quantize(Decimal(1).scaleb(-digits), ROUND_HALF_UP))


class Ref(NamedTuple):
    """A rectangle of cells. ``column(c)`` gives a list whose first entry is row ``base``."""

    column: Callable[[int], list]
    base: int
    r1: int
    c1: int
    r2: int
    c2: int

    def list(self) -> list:
        if self.c1 == self.c2:
            return self.column(self.c1)[self.r1 - self.base:self.r2 - self.base + 1]
        columns = [self.column(c)[self.r1 - self.base:self.r2 - self.base + 1] for c in range(self.c1, self.c2 + 1)]
        return [v for row in zip(*columns) for v in row]


TOKEN = re.compile(r"""\s*(?:(?P<text>"(?:[^"]|"")*")|(?P<number>\d+(?:\.\d+)?)|(?P<table>[A-Za-z]+\[(?:[^\[\]]|\[[^\[\]]*\])*\])
    |(?P<cell>(?:(?:'[^']+'|[A-Za-z]+)!)?\$?[A-Z]{1,3}\$?\d+)(?![A-Za-z0-9_(])|(?P<name>[A-Za-z_][A-Za-z_.0-9]*)|(?P<op><>|<=|>=|[-+*/^&=<>(),:]))""", re.X)


def _order(v) -> tuple:
    return (0, v) if not isinstance(v, (str, bool)) else (1, v.lower()) if isinstance(v, str) else (2, v)


def _pair(a, b):
    """Both sides of a comparison: an empty cell is 0 beside a number and "" beside a text."""
    if a is None:
        a = "" if isinstance(b, str) else 0
    if b is None:
        b = "" if isinstance(a, str) else 0
    return _order(a), _order(b)


_TESTS = {"=": operator.eq, "<>": operator.ne, "<": operator.lt, ">": operator.gt, "<=": operator.le, ">=": operator.ge}
_STRENGTH = {**dict.fromkeys(_TESTS, 1), "&": 2, "+": 3, "-": 3, "*": 4, "/": 4}


def _wildcards(text: str) -> Callable:
    """A search text of MATCH: ``*`` any text, ``?`` any character, ``~`` before a sign that is meant literally."""
    parts = re.findall(r"~[~*?]|.", text, re.S)
    pattern = "".join(re.escape(x[1]) if len(x) == 2 else {"*": ".*", "?": "."}.get(x, re.escape(x)) for x in parts)
    return re.compile(pattern, re.S | re.I).fullmatch


class Calculator:
    """Works out the formulas of this module with Excel's rules: an empty cell equals "" and 0, text compares without case,
    COUNTIFS and AVERAGEIFS skip empty cells. It knows only the functions used here and stops with ``NotImplementedError`` at others."""

    def __init__(self, sheets: dict[str, dict[tuple[int, int], object]], names: dict[str, str]) -> None:
        self.names = names
        self.cells = sheets                                                 # tab: (row, column): value or F
        self.values: dict[tuple[str, int, int], object] = {}
        self.compiled: dict[tuple[str, str], Callable] = {}
        self.busy: set[tuple[str, int, int]] = set()

    def load(self, data: dict[str, list[list]], given: dict[str, object], today: date) -> None:
        """Other tables, values for the names of My Scoring, and the value of TODAY."""
        self.given, self.today = given, self._number(today)
        self.tables: dict[str, tuple[list[str], list[list], int]] = {}
        self.refs: dict[str, Ref] = {}
        for name, rows in data.items():
            header = tables.COLUMNS[name]
            columns = [[self._number(v) for v in column] for column in zip(*rows)] if rows else [[None] for _ in header]
            self.tables[name] = (header, columns, max(1, len(rows)))
        self.values.clear()

    @staticmethod
    def _number(v):
        return (v - date(1899, 12, 30)).days if isinstance(v, date) else v

    # -- cells
    def cell(self, sheet: str, r: int, c: int):
        key = (sheet, r, c)
        if key in self.values:
            v = self.values[key]
        else:
            v = self.cells[sheet].get((r, c))
            if isinstance(v, F):
                if key in self.busy:
                    raise ValueError(f"circular reference in {sheet}!{col_letter(c)}{r}")
                self.busy.add(key)
                try:
                    v = self.scalar(self.compile(v.text, sheet)())
                    v = 0 if v is None else v
                except ExcelError as exc:
                    v = exc
                except (NotImplementedError, TypeError, ValueError, IndexError, AttributeError) as exc:
                    raise type(exc)(f"{sheet}!{col_letter(c)}{r}: {exc}: {self.cells[sheet][r, c].text[:300]}") from exc
                self.busy.discard(key)
            elif isinstance(v, date):
                v = self._number(v)
            self.values[key] = v
        return v

    def scalar(self, v):
        if isinstance(v, Ref):
            if (v.r1, v.c1) != (v.r2, v.c2):
                raise ValueError("a range where one value is needed (an array formula)")
            v = v.list()[0]
        if isinstance(v, ExcelError):
            raise v
        return v

    def number(self, v) -> float:
        v = self.scalar(v)
        if v is None:
            return 0
        if isinstance(v, str):
            raise ExcelError("#VALUE!")
        return v

    # -- formulas
    def compile(self, text: str, sheet: str = "") -> Callable:
        """``sheet``: where a cell without the name of a tab is."""
        if (sheet, text) not in self.compiled:
            tokens, at = [], 0
            while at < len(text):
                m = TOKEN.match(text, at)
                if not m:
                    raise NotImplementedError(f"cannot read {text[at:at + 40]!r}")
                tokens.append((m.lastgroup, m[m.lastgroup]))
                at = m.end()
            tokens.append(("end", ""))
            self.tokens, self.at, self.sheet = tokens, 0, sheet
            node = self._compare()
            if self.tokens[self.at][0] != "end":
                raise NotImplementedError(f"cannot read {self.tokens[self.at:self.at + 4]}")
            self.compiled[sheet, text] = node
        return self.compiled[sheet, text]

    def _next(self, *ops: str) -> str | None:
        kind, value = self.tokens[self.at]
        if kind == "op" and value in ops:
            self.at += 1
            return value
        return None

    def _compare(self, least: int = 1) -> Callable:
        """An expression whose operators bind at least as strongly as ``least`` (``_STRENGTH``)."""
        left = self._sign()
        while True:
            kind, op = self.tokens[self.at]
            strength = _STRENGTH.get(op, 0) if kind == "op" else 0
            if strength < least:
                return left
            self.at += 1
            left = self._operation(op, left, self._compare(strength + 1))

    def _operation(self, op: str, a: Callable, b: Callable) -> Callable:
        if op in _TESTS:
            test = _TESTS[op]
            return lambda: test(*_pair(self.scalar(a()), self.scalar(b())))
        if op == "&":
            return lambda: shown(self.scalar(a())) + shown(self.scalar(b()))
        if op == "/":
            def divide():
                x, y = self.number(a()), self.number(b())
                if y == 0:
                    raise ExcelError("#DIV/0!")
                return x / y
            return divide
        f = {"+": operator.add, "-": operator.sub, "*": operator.mul}[op]
        return lambda: f(self.number(a()), self.number(b()))

    def _sign(self) -> Callable:
        if self._next("-"):
            x = self._sign()
            return lambda: -self.number(x())
        return self._range()

    def _range(self) -> Callable:
        left = self._atom()
        while self._next(":"):
            a, b = left, self._atom()

            def both(a=a, b=b):
                x, y = a(), b()
                if x.column != y.column:
                    raise ValueError("a range over two sheets")
                return Ref(x.column, x.base, min(x.r1, y.r1), min(x.c1, y.c1), max(x.r2, y.r2), max(x.c2, y.c2))
            left = both
        return left

    def _sheet_columns(self, sheet: str) -> Callable:
        """A function of the column number, the same object for the same sheet, whose lists start at row 1."""
        store = self.__dict__.setdefault("_columns", {})
        if sheet not in store:
            store[sheet] = lambda c, sheet=sheet: _Lazy(self, sheet, c)
        return store[sheet]

    def _atom(self) -> Callable:
        kind, value = self.tokens[self.at]
        self.at += 1
        if kind == "text":
            text = value[1:-1].replace('""', '"')
            return lambda: text
        if kind == "number":
            n = float(value) if "." in value else int(value)
            return lambda: n
        if kind == "op" and value == "(":
            inner = self._compare()
            if not self._next(")"):
                raise NotImplementedError("a bracket is not closed")
            return inner
        if kind == "cell":
            sheet, _, ref = value.rpartition("!")
            sheet = self.beside = sheet.strip("'") or (self.beside if self.tokens[self.at - 2][1] == ":" else self.sheet)
            letters, row = re.fullmatch(r"\$?([A-Z]+)\$?(\d+)", ref).groups()
            r, c, columns = int(row), book._col(letters), self._sheet_columns(sheet)
            return lambda: Ref(columns, 1, r, c, r, c)
        if kind == "table":
            return self._table(value)
        if kind == "name":
            if self._next("("):
                args = []
                if not self._next(")"):
                    args.append(self._compare())
                    while self._next(","):
                        args.append(self._compare())
                    if not self._next(")"):
                        raise NotImplementedError("a bracket is not closed")
                if not hasattr(self, "f_" + value):
                    raise NotImplementedError(f"the function {value}")
                f = getattr(self, "f_" + value)
                return lambda: f(*args)
            if value in ("TRUE", "FALSE"):
                return lambda: value == "TRUE"
            if value in UP_TO_DATE:
                return lambda: self.given[value]
            if value not in self.names:
                raise NotImplementedError(f"the name {value}")

            return lambda: self.compile(self.names[value])()
        raise NotImplementedError(f"cannot read {value!r}")

    def _table(self, text: str) -> Callable:
        return lambda: self.refs.get(text) or self._look_up(text)

    def _look_up(self, text: str) -> Ref:
        name, inside = text.split("[", 1)
        header, columns, rows = self.tables[name]
        parts = re.findall(r"\[([^\[\]]*)\]", inside if "[" in inside else "[" + inside)
        heads = parts[0] == "#Headers"
        parts = parts[1:] if heads else parts
        first, last = header.index(parts[0]) + 1, header.index(parts[-1]) + 1
        # A range between two references needs the same function for the same table.
        column = next((ref.column for t, ref in self.refs.items() if t.startswith(name + "[") and ("#Headers" in t) == heads), None)
        column = column or ((lambda c: [header[c - 1]]) if heads else (lambda c: columns[c - 1]))
        self.refs[text] = Ref(column, 1, 1, first, 1 if heads else rows, last)
        return self.refs[text]

    # -- functions. Arguments are functions, so that IF works out only the branch it needs.
    def f_IF(self, test, yes, no):
        return yes() if self.scalar(test()) else no()

    def f_IFERROR(self, value, other):
        try:
            v = value()
            if isinstance(v, Ref) and (v.r1, v.c1) == (v.r2, v.c2):
                self.scalar(v)
            return v
        except ExcelError:
            return other()

    def f_AND(self, *args):
        return all([bool(self.scalar(a())) for a in args])

    def f_OR(self, *args):
        return any([bool(self.scalar(a())) for a in args])

    def f_NOT(self, x):
        return not self.scalar(x())

    def f_CHOOSE(self, n, *args):
        return args[int(self.number(n())) - 1]()

    def f_ISNUMBER(self, x):
        try:
            v = self.scalar(x())
        except ExcelError:
            return False
        return isinstance(v, (int, float)) and not isinstance(v, bool)

    def f_NA(self):
        raise ExcelError(NOT_AVAILABLE)

    def f_N(self, x):
        v = self.scalar(x())
        return 0 if v is None or isinstance(v, str) else v

    def f_TODAY(self):
        return self.today

    def f_INDEX(self, ref, row, col=None):
        ref, r, c = ref(), int(self.number(row())), 1 if col is None else int(self.number(col()))
        if ref.r1 == ref.r2 and ref.c1 != ref.c2 and col is None:
            r, c = 1, r
        if r < 1 or c < 1 or ref.r1 + r - 1 > ref.r2 or ref.c1 + c - 1 > ref.c2:
            raise ExcelError("#REF!") if r > 0 and c > 0 else NotImplementedError("INDEX with 0 or less")
        return Ref(ref.column, ref.base, ref.r1 + r - 1, ref.c1 + c - 1, ref.r1 + r - 1, ref.c1 + c - 1)

    def f_MATCH(self, what, ref, exact):
        if self.number(exact()) != 0:
            raise NotImplementedError("MATCH that is not exact")
        want, ref = self.scalar(what()), ref()
        if want is None:
            raise ExcelError(NOT_AVAILABLE)
        if ref.c1 == ref.c2 and type(ref.column(ref.c1)) is list and not (isinstance(want, str) and re.search(r"[*?~]", want)):  # a table: search without copying
            values = ref.column(ref.c1)
            try:
                return values.index(want, ref.r1 - 1, ref.r2) - ref.r1 + 2
            except ValueError:
                raise ExcelError(NOT_AVAILABLE) from None
        if isinstance(want, str) and re.search(r"[*?~]", want):
            fits = _wildcards(want)
            return next((i for i, v in enumerate(ref.list(), 1) if isinstance(v, str) and fits(v)), None) or self.f_NA()
        want = _order(want)
        for i, v in enumerate(ref.list(), 1):
            if v is not None and not isinstance(v, ExcelError) and _order(v) == want:
                return i
        raise ExcelError(NOT_AVAILABLE)

    @staticmethod
    def _criterion(c) -> Callable:
        if isinstance(c, str):
            op, rest = re.fullmatch(r"(<>|<=|>=|<|>|=)?(.*)", c, re.S).groups()
            if re.fullmatch(r"-?\d+(\.\d+)?", rest):
                n, test = float(rest), _TESTS[op or "="]
                return lambda v: isinstance(v, (int, float)) and test(v, n)
            if op:
                raise NotImplementedError(f"the criterion {c!r}")
            if rest == "?*":
                return lambda v: isinstance(v, str) and v != ""
            if rest == "*":
                return lambda v: isinstance(v, str)
            if rest == "":
                return lambda v: v is None or v == ""
            if "*" in rest or "?" in rest or "~" in rest:
                raise NotImplementedError(f"the criterion {c!r}")
            return lambda v: v == rest or isinstance(v, str) and v.lower() == rest.lower()
        return lambda v: v == c and isinstance(v, (int, float)) if c is not None else v == 0 and v is not None

    def _rows(self, args) -> list[int]:
        """The places that meet every criterion."""
        found = None
        for a, b in zip(args[::2], args[1::2], strict=True):
            values, test = a().list(), self._criterion(self.scalar(b()))
            if found is None:
                size, found = len(values), [i for i, v in enumerate(values) if test(v)]
            elif len(values) != size:
                raise ValueError("ranges of different size")
            else:
                found = [i for i in found if test(values[i])]
        return found

    def f_COUNTIFS(self, *args):
        return len(self._rows(args))

    f_COUNTIF = f_COUNTIFS

    def _picked(self, ref, args) -> list[float]:
        values = ref().list()
        return [values[i] for i in self._rows(args) if isinstance(values[i], (int, float)) and not isinstance(values[i], bool)]

    def f_SUMIFS(self, ref, *args):
        return sum(self._picked(ref, args))

    def f_AVERAGEIFS(self, ref, *args):
        values = self._picked(ref, args)
        if not values:
            raise ExcelError("#DIV/0!")
        return sum(values) / len(values)

    def _numbers(self, args) -> list[float]:
        out = []
        for a in args:
            v = a()
            if isinstance(v, Ref):
                for x in v.list():
                    if isinstance(x, ExcelError):
                        raise x
                    if isinstance(x, (int, float)) and not isinstance(x, bool):
                        out.append(x)
            else:
                out.append(self.number(v))
        return out

    def f_COUNT(self, *args):
        return sum(isinstance(x, (int, float)) and not isinstance(x, bool) for a in args for x in a().list())

    def f_SUM(self, *args):
        return sum(self._numbers(args))

    def f_AVERAGE(self, *args):
        values = self._numbers(args)
        return sum(values) / len(values)

    def f_MAX(self, *args):
        return max(self._numbers(args), default=0)

    def f_MIN(self, *args):
        return min(self._numbers(args), default=0)

    def f_MEDIAN(self, ref):
        values = sorted(self._numbers([ref]))
        if not values:
            raise ExcelError("#NUM!")
        n = len(values) // 2
        return values[n] if len(values) % 2 else (values[n - 1] + values[n]) / 2

    def _kth(self, ref, n, reverse: bool):
        values, n = sorted(self._numbers([ref]), reverse=reverse), int(self.number(n()))
        if not 1 <= n <= len(values):
            raise ExcelError("#NUM!")
        return values[n - 1]

    def f_LARGE(self, ref, n):
        return self._kth(ref, n, True)

    def f_SMALL(self, ref, n):
        return self._kth(ref, n, False)

    def f_ROUND(self, x, n):
        return rounded(self.number(x()), int(self.number(n())))

    def f_FIXED(self, x, n, no_commas):
        if not self.scalar(no_commas()):
            raise NotImplementedError("FIXED with commas")
        n, value = int(self.number(n())), self.number(x())
        return f"{rounded(value, n) + 0.0:.{n}f}"

    def f_ABS(self, x):
        return abs(self.number(x()))

    def f_INT(self, x):
        return int(self.number(x()) // 1)

    def f_MOD(self, x, y):
        return self.number(x()) % self.number(y())

    def _day(self, x) -> date:
        return date.fromordinal(date(1899, 12, 30).toordinal() + int(self.number(x())))

    def f_YEAR(self, x):
        return self._day(x).year

    def f_MONTH(self, x):
        return self._day(x).month

    def f_DAY(self, x):
        return self._day(x).day

    def _text(self, x) -> str:
        return shown(self.scalar(x()))

    def f_LEFT(self, x, n):
        n = int(self.number(n()))
        if n < 0:
            raise ExcelError("#VALUE!")
        return self._text(x)[:n]

    def f_MID(self, x, start, n):
        start, n = int(self.number(start())), int(self.number(n()))
        if start < 1 or n < 0:
            raise ExcelError("#VALUE!")
        return self._text(x)[start - 1:start - 1 + n]

    def f_UPPER(self, x):
        return self._text(x).upper()

    def f_SUBSTITUTE(self, x, old, new):
        return self._text(x).replace(self._text(old), self._text(new))

    def f_CHAR(self, n):
        return chr(int(self.number(n())))

    def f_FIND(self, what, text, start=None):
        at = self._text(text).find(self._text(what), 0 if start is None else int(self.number(start())) - 1)
        if at < 0:
            raise ExcelError("#VALUE!")
        return at + 1


class _Lazy:
    """A column of a designed sheet; its cells are worked out when they are read."""

    def __init__(self, calc: Calculator, sheet: str, c: int) -> None:
        self.calc, self.sheet, self.c = calc, sheet, c

    def __getitem__(self, rows: slice) -> list:
        return [self.calc.cell(self.sheet, r + 1, self.c) for r in range(rows.start, rows.stop)]


# ---------------------------------------------------------------- everything together
VIEWS = (tab_names.HOME, tab_names.MATCHUP, tab_names.BETS, tab_names.PROPS_ONE, tab_names.HISTORY, tab_names.GLOSSARY)
ACTIVE = {tab_names.HOME: "B9"}                          # elsewhere B4
UP_TO_DATE = {"Rules_State": 4, "Rules_Line1": "The league rules are in use, and all tabs are up to date", "Rules_Line2": ""}
NO_NUMBERS = {"Rules_State": 0, "Rules_Line1": "There are no numbers in this workbook yet", "Rules_Line2": "Click Data > Refresh All. It takes a minute or two."}


class Screens:
    """The designed tabs with their formulas; ``values`` works them out for any choice in the yellow boxes."""

    def __init__(self, strings, st: book.Styles, looks: book.Looks, tabs: list[str], data: dict[str, list[list]], picks: Picks = Picks()) -> None:
        w = self.shop = Workshop(strings, st, looks, tabs, data, picks)
        common(w)
        for make in (home, matchup, bets, players, props, glossary):
            make(w)
        self.sheets: dict[str, book.Sheet] = {**w.sheets, "Lists": w.lists}
        cells = {n: {(r, c): v for r, row in s.cells.items() for c, (v, _) in row.items() if v is not None} for n, s in self.sheets.items()}
        for n, sheet in cells.items():
            for (r, c), v in sheet.items():
                if isinstance(v, F) and len(v.text) > 8000:
                    raise ValueError(f"the formula in {n}!{col_letter(c)}{r} is too long for Excel: {len(v.text)}")
        self.calc = Calculator(cells, w.names)
        self.load(data)

    def load(self, data: dict[str, list[list]], rules: dict[str, object] | None = None, today: date | None = None) -> None:
        """Other tables. ``rules``: the names of My Scoring that the bars read; ``today``: normally the day on which the data was built."""
        built = data["About"][0][tables.COLUMNS["About"].index("built_utc")] if data["About"] else "2017-01-01"
        self.calc.load(data, rules or (UP_TO_DATE if data["PlayerGames"] else NO_NUMBERS), today or date.fromisoformat(built[:10]))

    def values(self, boxes: dict[tuple[str, str], object] | None = None) -> dict[str, dict[str, object]]:
        """Tab: cell: value. ``boxes``: other entries for yellow boxes, for example {("Team Matchup", "B4"): "Any two teams"}."""
        calc, changed = self.calc, {}
        for (n, ref), v in (boxes or {}).items():
            letters, r = re.fullmatch(r"([A-Z]+)(\d+)", ref).groups()
            key = int(r), book._col(letters)
            changed[n, key] = calc.cells[n].get(key)
            calc.cells[n][key] = v
        calc.values.clear()
        calc.busy.clear()
        try:
            return {n: {f"{col_letter(c)}{r}": calc.cell(n, r, c) for c, r in sorted((c, r) for r, c in calc.cells[n])} for n in ("Lists", *self.shop.sheets)}
        finally:
            for (n, key), v in changed.items():
                calc.cells[n][key] = v


def build(strings, st: book.Styles, looks: book.Looks, tabs: list[str], data: dict[str, list[list]], picks: Picks = Picks()) -> Built:
    """All tabs of this module with the value of every formula."""
    screens = Screens(strings, st, looks, tabs, data, picks)
    w, sheets, values = screens.shop, screens.sheets, screens.values()
    for n, s in sheets.items():
        for r, row in s.cells.items():
            for c, (v, style) in row.items():
                if isinstance(v, F):
                    row[c] = (F(v.text, values[n][f"{col_letter(c)}{r}"]), style)
    values = {n: {ref: v.args[0] if isinstance(v, ExcelError) else v for ref, v in sheet.items()} for n, sheet in values.items()}
    out = {n: s.xml(selected=n == tabs[0], active=ACTIVE.get(n, "B4")) for n, s in w.sheets.items()}
    out["Lists"] = lists_xml(w.lists)
    drawings = {n: (drawing_xml(s.chart, f"Chart: {n}"), chart_xml(s.chart, values["Lists"])) for n, s in w.sheets.items() if s.chart}
    return Built(out, drawings, w.names, values, screens)


def lists_xml(s: book.Sheet) -> str:
    rows = "".join(f'<row r="{r}">' + "".join(s._cell(f"{col_letter(c)}{r}", *s.cells[r][c]) for c in sorted(s.cells[r])) + "</row>" for r in sorted(s.cells))
    cols = "".join(f'<col min="{i}" max="{i}" width="{x:g}" customWidth="1"/>' for i, x in enumerate(s.widths, 1))
    return (f'{XML_DECL}<worksheet xmlns="{NS_MAIN}" xmlns:r="{NS_REL}"><sheetPr><tabColor rgb="{s.tab}"/></sheetPr><sheetViews><sheetView workbookViewId="0"><pane ySplit="2" topLeftCell="A3" activePane="bottomLeft" state="frozen"/>'
            f'</sheetView></sheetViews><sheetFormatPr defaultRowHeight="15"/><cols>{cols}</cols><sheetData>{rows}</sheetData></worksheet>')
