"""``python -m nflpipe.one_workbook``: the one NFL workbook (roadmap 4.0), as far as stage 4 builds it.

Tabs: the ones people read (``one_screens.py``), ``My Scoring`` (the rules, editable), ``Glossary``, ``Checks``, then one tab per
loaded query and the hidden helper tab ``Lists``.

The Power Query text is in ``pq/one/``. The file ships **filled** with the tables that ``one_tables.py`` calculates, a copy
of those queries, so it can be read before the first refresh and in Protected View. The rules on ``My Scoring`` come from
``02-config/`` and therefore cannot disagree with the pipeline.

Standard library only and deterministic: the same input gives the same bytes. The package parts that are not special to
this workbook come from ``refresh_workbook.py``.
"""

from __future__ import annotations

import argparse
import base64
import re
import struct
import sys
from datetime import date
from pathlib import Path
from typing import NamedTuple
from xml.sax.saxutils import escape, quoteattr

from . import one_tables as tables
from . import refresh_workbook as rw
from . import palette, tab_names
from . import rows as ruled
from .config import Config, load_config
from .export_xlsx import NS_MAIN, NS_REL, PROJECT, XML_DECL, ExportError, col_letter
from .matchup import LEAGUE_NAME

HOST = "https://raw.githubusercontent.com/"                                  # the address that Excel names when it asks how to connect
REPOSITORY = HOST + "wes-blue/sports-analysis/"
FOLDER = "/NFL/04-data/workbook/"
MAIN_BASE = REPOSITORY + "main" + FOLDER                                     # for the release
TEST_BASE = REPOSITORY + "agents/pensive-noether-dxfoz6" + FOLDER            # until the release

# Refresh All waits for these queries before it goes on; the others then run in the background, all at once. About is tiny and
# asks for access alone, so that the others do not fail while Excel still shows the question. In test workbook 1 every query ran in
# the foreground, and Refresh All failed for some tables when a data tab was in front (owner's test, 2026-12-26).
FOREGROUND = {"About"}

STAGING = ["Games_Raw", "Schedule_Raw", "About_Raw", "My_Rules", "Games_Scored"]                       # connection only
LOADED = ["About", "PlayerGames", "PlayerSeasons", "TeamGames", "DefenseRanks", "Upcoming"]            # refresh order
# Which copy of the two big files a table was made from: (its column, the column of About with the time of the newest copy). Each
# table reads its time in the rows of the file itself, so it needs no second download, and the time cannot belong to another file.
STAMPS = {**{t: [("built_utc", "player_built_no")] for t in ("PlayerGames", "PlayerSeasons", "DefenseRanks")},
          "TeamGames": [("built_utc", "player_built_no"), ("games_built_no", "games_built_no")], "Upcoming": [("built_utc", "games_built_no")]}
DATA_TABS = ["PlayerGames", "PlayerSeasons", "TeamGames", "DefenseRanks", "Upcoming", "About"]         # tab order
FRONT_TABS = [tab_names.HOME, tab_names.MATCHUP, tab_names.BETS, tab_names.PROPS_ONE, tab_names.HISTORY]                  # those of one_screens.py before My Scoring
# The owner's naming rule (D-074): <Project-Title>-<Major>.<Minor>.<Bugfix>.<Date>. Change both on every file that is handed over:
# new content raises Minor (Bugfix back to 00), a correction raises Bugfix, a materially different workbook raises Major.
VERSION, RELEASED = "4.002.00", "20261229"
TITLE = f"NFL-Analysis-{VERSION}.{RELEASED}"             # the file name without .xlsx, the title in the file properties, and a line on Home
COLUMN_TYPE = {tables.WHOLE: 3, tables.NUMBER: 5, tables.TEXT: 6, tables.DATE: 9}                     # Excel's codes

LEAGUE_CHOICE, OWN_CHOICE = "League rules", "My own rules"

# ---------------------------------------------------------------- the rules
BIG, POINTS_ALLOWED, YARDS_ALLOWED, NOT_USED, OTHER = (
    "Extra points for a big game", "D/ST: points allowed in a game", "D/ST: yards allowed in a game",
    "Not used in this league (0 points)", "Other rules")
PASSING, RUSHING, RECEIVING, FUMBLES, LONG, KICKING, DST = (
    "Passing", "Rushing", "Receiving", "Fumbles, returns and defensive plays", "Extra points for long touchdowns", "Kicking",
    "Team defense and special teams (D/ST)")
GROUPS = [PASSING, RUSHING, RECEIVING, FUMBLES, LONG, KICKING, DST, BIG, POINTS_ALLOWED, YARDS_ALLOWED, OTHER, NOT_USED]
JUMPS = [("Passing", PASSING), ("Rushing", RUSHING), ("Receiving", RECEIVING), ("Kicking", KICKING), ("D/ST", DST),
         ("Big games", BIG), ("Not used", NOT_USED)]

_FUMBLE, _ANY = 'already counted in "Fumble lost (any kind)"', 'already counted in "any distance"'
_STEPS_POINTS, _STEPS_YARDS, _ON_TOP = "the steps above count points allowed", "the steps above count yards allowed", "on top of the 40+ yards bonus"
# statistic: (group, label, words). Words: a text, or (number, unit) for an example that follows the rule.
LABELS: dict[str, tuple[str, str, object]] = {
    "passing_yards": (PASSING, "Passing yard", (250, "passing yards")),
    "passing_tds": (PASSING, "Passing touchdown", ""),
    "passing_interceptions": (PASSING, "Interception thrown", ""),
    "passing_2pt_conversions": (PASSING, "Passing two-point conversion", ""),
    "completions": (PASSING, "Pass completion", ""),
    "attempts": (PASSING, "Pass attempt", ""),
    "passing_first_downs": (PASSING, "Passing first down", ""),
    "rushing_yards": (RUSHING, "Rushing yard", (80, "rushing yards")),
    "rushing_tds": (RUSHING, "Rushing touchdown", ""),
    "rushing_2pt_conversions": (RUSHING, "Rushing two-point conversion", ""),
    "carries": (RUSHING, "Rushing attempt", ""),
    "rushing_first_downs": (RUSHING, "Rushing first down", ""),
    "receptions": (RECEIVING, "Catch (reception)", '1 = "full PPR", 0.5 = "half PPR", 0 = "standard"'),
    "receiving_yards": (RECEIVING, "Receiving yard", (80, "receiving yards")),
    "receiving_tds": (RECEIVING, "Receiving touchdown", ""),
    "receiving_2pt_conversions": (RECEIVING, "Receiving two-point conversion", ""),
    "targets": (RECEIVING, "Target", ""),
    "receiving_first_downs": (RECEIVING, "Receiving first down", ""),
    "sack_fumbles_lost": (FUMBLES, "Fumble lost on a sack", _FUMBLE),
    "rushing_fumbles_lost": (FUMBLES, "Fumble lost while rushing", _FUMBLE),
    "receiving_fumbles_lost": (FUMBLES, "Fumble lost while receiving", _FUMBLE),
    "fumbles_lost_total": (FUMBLES, "Fumble lost (any kind)", ""),
    "special_teams_tds": (FUMBLES, "Kick or punt return touchdown", ""),
    "fumble_recovery_tds": (FUMBLES, "Fumble-recovery touchdown", ""),
    "def_tds": (FUMBLES, "Defensive touchdown by a listed player", "rare: an offensive player who scores on defense"),
    "def_2pt_made": (FUMBLES, "Defensive two-point return by a listed player", "rare"),
    "pass_td_40": (LONG, "Passing touchdown of 40+ yards", ""),
    "pass_td_50": (LONG, "Passing touchdown of 50+ yards", _ON_TOP),
    "rush_td_40": (LONG, "Rushing touchdown of 40+ yards", ""),
    "rush_td_50": (LONG, "Rushing touchdown of 50+ yards", _ON_TOP),
    "rec_td_40": (LONG, "Receiving touchdown of 40+ yards", ""),
    "rec_td_50": (LONG, "Receiving touchdown of 50+ yards", _ON_TOP),
    "fg_made": (KICKING, "Field goal made (any distance)", "already counted by distance"),
    "fg_made_0_19": (KICKING, "Field goal made, 0 to 19 yards", ""),
    "fg_made_20_29": (KICKING, "Field goal made, 20 to 29 yards", ""),
    "fg_made_30_39": (KICKING, "Field goal made, 30 to 39 yards", ""),
    "fg_made_40_49": (KICKING, "Field goal made, 40 to 49 yards", ""),
    "fg_made_50_59": (KICKING, "Field goal made, 50 to 59 yards", ""),
    "fg_made_60_": (KICKING, "Field goal made, 60 or more yards", ""),
    "fg_missed": (KICKING, "Field goal missed (any distance)", ""),
    "fg_missed_0_19": (KICKING, "Field goal missed, 0 to 19 yards", _ANY),
    "fg_missed_20_29": (KICKING, "Field goal missed, 20 to 29 yards", _ANY),
    "fg_missed_30_39": (KICKING, "Field goal missed, 30 to 39 yards", _ANY),
    "fg_missed_40_49": (KICKING, "Field goal missed, 40 to 49 yards", _ANY),
    "fg_missed_50_59": (KICKING, "Field goal missed, 50 to 59 yards", _ANY),
    "fg_missed_60_": (KICKING, "Field goal missed, 60 or more yards", _ANY),
    "fg_blocked": (KICKING, "Field goal blocked (kicker's attempt)", ""),
    "pat_made": (KICKING, "Extra point made", ""),
    "pat_missed": (KICKING, "Extra point missed", ""),
    "dst_sacks": (DST, "Sack", ""),
    "dst_tackles": (DST, "Tackle", (60, "tackles")),
    "dst_blocked_kicks": (DST, "Blocked kick", ""),
    "dst_interceptions": (DST, "Interception", ""),
    "dst_fumble_recoveries": (DST, "Fumble recovery", ""),
    "dst_fumbles_forced": (DST, "Forced fumble", ""),
    "dst_safeties": (DST, "Safety", ""),
    "dst_kr_yards": (DST, "Kickoff return yard", (100, "return yards")),
    "dst_pr_yards": (DST, "Punt return yard", ""),
    "dst_int_tds": (DST, "Interception return touchdown", ""),
    "dst_fumble_tds": (DST, "Fumble return touchdown", ""),
    "dst_st_tds": (DST, "Special-teams touchdown", ""),
    "dst_2pt_returns": (DST, "Two-point return", ""),
    "dst_points_allowed": (DST, "D/ST: each point allowed (final score)", _STEPS_POINTS),
    "dst_points_allowed_excl_def": (DST, "D/ST: each point allowed, as ESPN counts", _STEPS_POINTS),
    "dst_points_allowed_excl_def_st": (DST, "D/ST: each point allowed, without returns", _STEPS_POINTS),
    "dst_yards_allowed": (DST, "D/ST: each net yard allowed", _STEPS_YARDS),
    "dst_yards_allowed_gross": (DST, "D/ST: each gross yard allowed", _STEPS_YARDS),
}
MAX_POINTS = 100
NO_LIMIT = -1_000_000_000                                    # "from" of a step without any limit; a rule without from and to counts per unit


class Line(NamedTuple):
    """One rule on My Scoring."""

    group: str
    label: str
    words: object
    statistic: str
    low: float | None
    high: float | None
    counts_for: str
    check_no: int
    league: float


def _check_numbers(count: int) -> list[int]:
    """A different whole number for each rule, as close to 0 as possible without 0 itself, for ``one_tables.rules_id``.

    Every sum must stay below 10**15, because Excel compares and shows 15 digits.
    """
    numbers = [n for n in range(-(count // 2), count - count // 2 + 1) if n]
    if max(sum(abs(weight(n)) for n in numbers) for weight in tables.CHECK_WEIGHTS) * MAX_POINTS * 1_000_000 >= 10**15:
        raise ExportError(f"too many rules for exact check numbers: {count}")
    return numbers


def _band_words(low: float | None, high: float | None, unit: str) -> str:
    number = lambda x: f"{x:g}"
    if low is None and high is None:
        return f"any number of {unit}"
    if low is None:
        return f"{number(high)} or fewer {unit}"
    if high is None:
        return f"{number(low)} or more {unit}"
    return f"{number(low)} {unit}" if low == high else f"{number(low)} to {number(high)} {unit}"


def rule_lines(config: Config) -> list[Line]:
    """The rules of the league in the order of the tab, from ``02-config/``. Rules for individual defenders are left out."""
    def group_code(applies_to: str) -> str | None:
        codes = {c for c in applies_to.upper().replace(" ", "").split(",") if c}
        if not codes:
            return "ALL"
        if codes in ({"K"}, {"DST"}):
            return codes.pop()
        if codes <= {"DL", "LB", "DB"}:
            return None
        raise ExportError(f"{tab_names.SCORING} cannot show a rule for {applies_to!r}: only all, K or DST")

    found = []
    for w in config.weights:
        code = group_code(w.applies_to)
        if code:
            group, label, words = LABELS.get(w.metric, (OTHER, w.description or w.metric, ""))
            value = w.weights.get(LEAGUE_NAME, 0.0)
            found.append((group if value else NOT_USED, label, words, w.metric, None, None, code, value))
    first = set()
    for b in config.bands:
        code = group_code(b.applies_to)
        if b.league != LEAGUE_NAME or not code:
            continue
        group, unit = ((POINTS_ALLOWED, "points allowed") if "points_allowed" in b.metric else
                       (YARDS_ALLOWED, "yards allowed") if "yards_allowed" in b.metric else (BIG, b.metric.replace("_", " ")))
        low = NO_LIMIT if b.lower is None and b.upper is None else b.lower
        found.append((group, _band_words(b.lower, b.upper, unit), "" if group in first else "once per game, one step only",
                      b.metric, low, b.upper, code, b.points))
        first.add(group)
    for row in found:
        if not -MAX_POINTS <= row[-1] <= MAX_POINTS:
            raise ExportError(f"{tab_names.SCORING} allows -100 to 100 points, but {row[3]} has {row[-1]:g}")
    found.sort(key=lambda row: GROUPS.index(row[0]))                          # stable: the order of the files inside a group
    labels = [row[1] for row in found]
    if len(set(labels)) != len(labels):
        raise ExportError(f"two rules on {tab_names.SCORING} have the same name")
    return [Line(*row[:-1], number, row[-1]) for row, number in zip(found, _check_numbers(len(found)))]


def rules_in_use(lines: list[Line], own: dict[str, float] | None = None) -> list[tables.Rule]:
    """What ``My_Rules`` gives. ``own``: label and points of the rules that differ from the league (for tests)."""
    own = own or {}
    return [tables.Rule(x.statistic, x.low, x.high, x.counts_for, x.check_no, own.get(x.label, x.league)) for x in lines]


# ---------------------------------------------------------------- cells and styles
class F(NamedTuple):
    """A formula and its value, which the file stores for Protected View and for programs that do not calculate."""

    text: str
    value: object


INK = "FF1B1B1B"                                         # on the tabs with the tables; the others take their colors from palette.py
PAGE, CARD, ALT, SECTION, SECTION_TEXT, HEAD, TEXT, QUIET, GRID, INPUT, LINK = map(palette.argb, (
    palette.PAGE, palette.CARD, palette.ALT, palette.SECTION, palette.SECTION_TEXT, palette.HEAD, palette.TEXT, palette.QUIET, palette.GRID, palette.INPUT, palette.LINK))
LAST_COLUMN = 16384
_LINE = ruled.ROW_LINE
_BOX = {s: ("thin", palette.argb(palette.INPUT_EDGE)) for s in ("left", "right", "top", "bottom")}
_NOTE_BOX = {s: ("thin", GRID) for s in ("left", "right", "top", "bottom")}


class Styles:
    """Collects the cell styles that the sheets ask for and writes ``styles.xml``."""

    def __init__(self) -> None:
        self.fonts = [self._font(11, INK)]
        self.fills = ['<fill><patternFill patternType="none"/></fill>', '<fill><patternFill patternType="gray125"/></fill>']
        self.borders = ["<border><left/><right/><top/><bottom/><diagonal/></border>"]
        self.formats: dict[str, int] = {}
        self.xfs = ['<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>']
        self._changed: dict[tuple, int] = {}
        self.extra_dxfs: list[str] = []                                      # conditional formats of one_screens.py, after DXFS

    @staticmethod
    def _font(size, color, bold=False, italic=False, underline=False) -> str:
        return ("<font>" + "<b/>" * bold + "<i/>" * italic + "<u/>" * underline
                + f'<sz val="{size:g}"/><color rgb="{color}"/><name val="Calibri"/><family val="2"/></font>')

    @staticmethod
    def _index(items: list[str], item: str) -> int:
        if item not in items:
            items.append(item)
        return items.index(item)

    def _fill(self, fill: str | None) -> int:
        return 0 if fill is None else self._index(
            self.fills, f'<fill><patternFill patternType="solid"><fgColor rgb="{fill}"/><bgColor indexed="64"/></patternFill></fill>')

    def _border(self, sides: dict[str, tuple[str, str]]) -> int:
        return self._index(self.borders, "<border>" + "".join(
            f'<{s} style="{sides[s][0]}"><color rgb="{sides[s][1]}"/></{s}>' if s in sides else f"<{s}/>"
            for s in ("left", "right", "top", "bottom")) + "<diagonal/></border>")

    def __call__(self, size=11, color=INK, bold=False, italic=False, underline=False, fill=None, border=None, h=None, v="center",
                 wrap=False, indent=0, fmt=None) -> int:
        font = self._index(self.fonts, self._font(size, color, bold, italic, underline))
        fill_id, border_id = self._fill(fill), self._border(border or {})
        fmt_id = 0 if fmt is None else 3 if fmt == "#,##0" else self.formats.setdefault(fmt, 164 + len(self.formats))
        align = (f' horizontal="{h}"' if h else "") + f' vertical="{v}"' + ' wrapText="1"' * wrap + (f' indent="{indent}"' if indent else "")
        return self._index(self.xfs, f'<xf numFmtId="{fmt_id}" fontId="{font}" fillId="{fill_id}" borderId="{border_id}" xfId="0" applyNumberFormat="1" '
                                     f'applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment{align}/></xf>')

    def _part(self, index: int, what: str) -> int:
        return int(re.search(rf'{what}Id="(\d+)"', self.xfs[index])[1])

    def fill_of(self, index: int) -> str | None:
        """The color behind a style."""
        found = re.search(r'<fgColor rgb="(\w+)"', self.fills[self._part(index, "fill")])
        return found and found[1]

    def sides_of(self, index: int) -> dict[str, tuple[str, str]]:
        """Its lines, as ``border`` takes them."""
        return {s: (style, color) for s, style, color in re.findall(r'<(\w+) style="(\w+)"><color rgb="(\w+)"/>', self.borders[self._part(index, "border")])}

    def changed(self, index: int, fill: str | None, border: dict[str, tuple[str, str]]) -> int:
        """The same style with another fill and other lines."""
        key = index, fill, tuple(sorted(border.items()))
        if key not in self._changed:
            self._changed[key] = self._index(self.xfs, re.sub(r'fillId="\d+" borderId="\d+"', f'fillId="{self._fill(fill)}" borderId="{self._border(border)}"', self.xfs[index]))
        return self._changed[key]

    def xml(self) -> str:
        formats = "".join(f"<numFmt numFmtId=\"{i}\" formatCode={quoteattr(f)}/>" for f, i in self.formats.items())
        dxfs = "".join(f'<dxf><font><b/><color rgb="{c}"/></font>' + (f'<fill><patternFill><bgColor rgb="{b}"/></patternFill></fill>' if b else "") + "</dxf>"
                       for c, b in DXFS) + "".join(self.extra_dxfs)
        return (f'{XML_DECL}<styleSheet xmlns="{NS_MAIN}">' + (f'<numFmts count="{len(self.formats)}">{formats}</numFmts>' if formats else "")
                + f'<fonts count="{len(self.fonts)}">{"".join(self.fonts)}</fonts><fills count="{len(self.fills)}">{"".join(self.fills)}</fills>'
                f'<borders count="{len(self.borders)}">{"".join(self.borders)}</borders>'
                '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                f'<cellXfs count="{len(self.xfs)}">{"".join(self.xfs)}</cellXfs>'
                '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
                f'<dxfs count="{len(DXFS) + len(self.extra_dxfs)}">{dxfs}</dxfs></styleSheet>')


DXFS = [(palette.argb(palette.BAD_TEXT), palette.argb(palette.BAD)), (palette.argb(palette.ASKS), None), (palette.argb(palette.BAD_TEXT), None),
        (palette.argb(palette.BAD_TEXT), palette.argb(palette.BAD_2))]                                # not OK; bar that asks for something; changed; not OK on every second row
BAD, BAR_ASKS, CHANGED, BAD_2 = 0, 1, 2, 3


class Title(str):
    """The name of a tab and, smaller, what it answers. As text: both together."""

    def __new__(cls, name: str, more: str, look: tuple[str, float]) -> Title:
        self = super().__new__(cls, name + more)
        self.name, self.more, self.look = name, more, look
        return self

    def xml(self) -> str:
        """The name keeps the font of the cell; ``look`` is the color and the size of the rest."""
        color, size = self.look
        name, more = (self.name + "\n", self.more[1:]) if self.more.startswith("\n") else (self.name, self.more)   # the way Excel writes it
        return (f'<is><r><t xml:space="preserve">{escape(name)}</t></r><r><rPr><sz val="{size:g}"/><color rgb="{color}"/><rFont val="Calibri"/><family val="2"/></rPr>'
                f'<t xml:space="preserve">{escape(more)}</t></r></is>')


class Sheet:
    """One designed sheet: cells, heights, merges, links and conditional formats."""

    def __init__(self, strings: rw.Strings, widths: list[float], hidden: range = range(0), tab: str = "FF1F3864") -> None:
        self.strings, self.widths, self.hidden, self.tab = strings, widths, hidden, tab
        self.cells: dict[int, dict[int, tuple[object, int]]] = {}
        self.heights: dict[int, float] = {}
        self.merges: list[str] = []
        self.links: list[tuple[str, str, str]] = []
        self.conditions: list[tuple[str, str, int]] = []
        self.validations: list[str] = []
        self.table_part = False
        self.page: int | None = None                                         # look of every cell without its own: the page color

    def put(self, ref: str, value, style: int) -> None:
        letters, row = re.fullmatch(r"([A-Z]+)(\d+)", ref).groups()
        self.cells.setdefault(int(row), {})[_col(letters)] = (value, style)

    def span(self, first: str, last: str, row: int, value, style: int, merge: bool = True) -> None:
        """A value over several cells that all have the style."""
        for c in range(_col(first), _col(last) + 1):
            self.put(f"{col_letter(c)}{row}", value if c == _col(first) else None, style)
        if merge and first != last:
            self.merges.append(f"{first}{row}:{last}{row}")

    def link(self, ref: str, sheet: str, target: str, text: str) -> None:
        self.links.append((ref, f"'{sheet}'!{target}", text))

    def _cell(self, ref: str, value, style: int) -> str:
        if value is None:
            return f'<c r="{ref}" s="{style}"/>'
        if isinstance(value, Title):
            return f'<c r="{ref}" s="{style}" t="inlineStr">{value.xml()}</c>'
        formula = ""
        if isinstance(value, F):
            formula, value = f"<f>{escape(value.text)}</f>", value.value
        if isinstance(value, bool):
            return f'<c r="{ref}" s="{style}" t="b">{formula}<v>{int(value)}</v></c>'
        if isinstance(value, (int, float, date)):
            return f'<c r="{ref}" s="{style}">{formula}<v>{number_text(value)}</v></c>'
        if formula:
            return f'<c r="{ref}" s="{style}" t="str">{formula}<v>{escape(value)}</v></c>'
        return f'<c r="{ref}" s="{style}" t="s"><v>{self.strings.add(value)}</v></c>'

    def xml(self, selected: bool, active: str) -> str:
        rows = "".join(
            f'<row r="{r}"' + (f' ht="{self.heights[r]:g}" customHeight="1"' if r in self.heights else "") + ">"
            + "".join(self._cell(f"{col_letter(c)}{r}", *self.cells[r][c]) for c in sorted(self.cells[r])) + "</row>"
            for r in sorted(self.cells))
        look = "" if self.page is None else f' style="{self.page}"'
        cols = "".join(f'<col min="{i}" max="{i}" width="{w:g}"{look}' + ' hidden="1"' * (i in self.hidden) + ' customWidth="1"/>'
                       for i, w in enumerate(self.widths, 1)) + f'<col min="{len(self.widths) + 1}" max="{LAST_COLUMN}" width="9.140625"{look}/>' * bool(look)
        conditions = "".join(f'<conditionalFormatting sqref="{ref}"><cfRule type="expression" dxfId="{dxf}" priority="{n}"><formula>{escape(f)}</formula></cfRule></conditionalFormatting>'
                             for n, (ref, f, dxf) in enumerate(self.conditions, 1))
        links = "".join(f'<hyperlink ref="{ref}" location={quoteattr(target)} display={quoteattr(text)}/>' for ref, target, text in self.links)
        return (f'{XML_DECL}<worksheet xmlns="{NS_MAIN}" xmlns:r="{NS_REL}"><sheetPr><tabColor rgb="{self.tab}"/><pageSetUpPr fitToPage="1"/></sheetPr>'
                f'<sheetViews><sheetView showGridLines="0" showRowColHeaders="0"{" tabSelected=" + chr(34) + "1" + chr(34) if selected else ""} workbookViewId="0">'
                f'<pane ySplit="2" topLeftCell="A3" activePane="bottomLeft" state="frozen"/><selection pane="bottomLeft" activeCell="{active}" sqref="{active}"/></sheetView></sheetViews>'
                f'<sheetFormatPr defaultRowHeight="15"/><cols>{cols}</cols><sheetData>{rows}</sheetData>'
                + (f'<mergeCells count="{len(self.merges)}">' + "".join(f'<mergeCell ref="{m}"/>' for m in self.merges) + "</mergeCells>" if self.merges else "")
                + conditions + (f'<dataValidations count="{len(self.validations)}">{"".join(self.validations)}</dataValidations>' if self.validations else "")
                + (f"<hyperlinks>{links}</hyperlinks>" if links else "")
                + '<pageMargins left="0.4" right="0.4" top="0.4" bottom="0.4" header="0.2" footer="0.2"/><pageSetup orientation="portrait" fitToHeight="0"/>'
                + ('<tableParts count="1"><tablePart r:id="rId1"/></tableParts>' if self.table_part else "") + "</worksheet>")


def _col(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n


def number_text(value) -> str:
    if isinstance(value, date):
        return str((value - date(1899, 12, 30)).days)
    if isinstance(value, float) and value == int(value):
        return str(int(value))
    return repr(value)


# ---------------------------------------------------------------- the frame that all designed tabs share
class Looks:
    """The styles that all designed tabs share, in the colors of palette.py."""

    def __init__(self, st: Styles) -> None:
        self.st = st
        bottom = {"bottom": _LINE}
        self.page = st(11, TEXT, fill=PAGE)
        self.title = st(16, SECTION_TEXT, bold=True, fill=SECTION, h="left", indent=1, wrap=True)
        self.nav = st(9, LINK, underline=True, fill=PAGE, h="center", wrap=True)
        self.nav_here = st(9, SECTION_TEXT, bold=True, fill=SECTION, h="center", wrap=True)
        self.nav_none = st(9, QUIET, fill=PAGE, h="center")
        self.bar = st(11, SECTION_TEXT, bold=True, fill=SECTION, h="left", wrap=True, indent=1)
        self.box_label = st(10, TEXT, bold=True, fill=PAGE, h="left", indent=1)
        self.box = st(11, TEXT, bold=True, fill=INPUT, border=_BOX, h="left", indent=1)
        self.hint = st(10, QUIET, italic=True, fill=PAGE, h="left")
        self.hint_wrap = st(10, QUIET, italic=True, fill=PAGE, h="left", wrap=True)
        self.jump_label = st(10, QUIET, fill=PAGE, h="left", indent=1)
        self.jump = st(10, LINK, underline=True, fill=PAGE, h="center")
        self.section = st(12.5, SECTION_TEXT, bold=True, fill=SECTION, h="left", indent=1)
        self.section_note = st(10, SECTION_TEXT, italic=True, fill=SECTION, h="right", indent=1)
        self.step = st(11, TEXT, bold=True, fill=ALT, border=bottom, h="left", indent=1)
        self.text = st(11, TEXT, fill=CARD, border=bottom, h="left", indent=1)
        self.text_wrap = st(11, TEXT, fill=CARD, border=bottom, h="left", indent=1, wrap=True)
        self.note = st(10, TEXT, fill=ALT, border=_NOTE_BOX, h="left", v="top", wrap=True, indent=1)
        self.head = st(10.5, TEXT, bold=True, fill=HEAD, h="center")
        self.head_left = st(10.5, TEXT, bold=True, fill=HEAD, h="left", indent=1)
        self.head_silent = st(10.5, TEXT, bold=True, fill=HEAD, h="left", fmt=";;;")
        self.own = st(11, TEXT, bold=True, fill=INPUT, border=_BOX, h="center")
        self.league = st(11, TEXT, fill=CARD, border=bottom, h="center")
        self.count = st(11, TEXT, fill=CARD, border=bottom, h="center", wrap=True, fmt="#,##0")
        self.day = st(11, TEXT, fill=CARD, border=bottom, h="center", fmt="mmm d, yyyy")
        self.limit = st(11, TEXT, fill=CARD, border=bottom, h="center", fmt='"< "0" days"')
        self.back = st(10, LINK, underline=True, fill=PAGE, h="left", indent=1)
        self.ok = st(10, palette.argb(palette.GOOD_TEXT), bold=True, fill=palette.argb(palette.GOOD), border=bottom, h="center")
        self.help = st(10, QUIET, fill=CARD, border=bottom, h="left", wrap=True, indent=1)
        self.number = st(11, TEXT, bold=True, fill=CARD, border=bottom, h="center")
        self.date = st(11, INK, fmt="yyyy-mm-dd")


def frame(sheet: Sheet, looks: Looks, name: str, tabs: list[str], last: str, title: str = "B") -> None:
    """Row 1: the tab's name with what it answers, up to column ``title``, and links to the tabs that exist, one in each cell up to
    column ``last``. Links without a cell get columns of their own beside the bar, at most two. Row 2: the dark bar."""
    sheet.page = looks.page
    sheet.span("B", title, 1, Title(name, "\n" + tab_names.QUESTIONS[name][1], (SECTION_TEXT, 9)), looks.title)
    right, links = _col(last), tab_names.NAVIGATION
    cells = [c for c in range(_col(title) + 1, right + 1) if c not in sheet.hidden and sheet.widths[c - 1] > 5]
    for c in range(right + 1, right + 1 + min(2, len(links) - len(cells))):
        cells.append(c)
        sheet.widths[c - 1:c] = [12]
        sheet.put(f"{col_letter(c)}2", None, looks.bar)
    if len(links) > len(cells):
        raise ValueError(f"{len(links)} links do not fit in row 1 of {name}")
    for c, tab in zip(cells, [*links, *[None] * (len(cells) - len(links))]):
        ref = f"{col_letter(c)}1"
        if tab == name:
            sheet.put(ref, tab, looks.nav_here)
        elif tab in tabs:
            sheet.put(ref, tab, looks.nav)
            sheet.link(ref, tab, "B3", tab)
        else:
            sheet.put(ref, None, looks.nav_none)
    sheet.heights.update({1: 34.5, 2: 32})


# ---------------------------------------------------------------- My Scoring
RULE_COLUMNS = ["Points for each ...", "(blank 1)", "My rule", "League rule", "Changed?", "In plain words", "(blank 2)", "(blank 3)",
                "statistic", "from", "to", "counts_for", "check_no", "used", "wrong"]                 # columns B to P; J to P are hidden
HEAD_ROW = 12


# The control number of the table: every character of statistic, from, to, counts_for, check_no and league points, times a weight
# that depends on its row and place. A formula compares it with the number that is written into the workbook, so a paste, a deleted
# or a new row shows. SUBSTITUTE: some languages write 0,04 for 0.04. COUNT: a text such as "5" is not a number.
CONTROL_COLUMNS, CONTROL_WIDTH = ("statistic", "from", "to", "counts_for", "check_no", "League rule"), 80
_row_text = "&\"|\"&".join(f"tblRules[{c}]" for c in CONTROL_COLUMNS)
CONTROL = (f'SUMPRODUCT(CODE(MID(SUBSTITUTE({_row_text},",",".")&REPT(" ",{CONTROL_WIDTH}),COLUMN($A$1:${col_letter(CONTROL_WIDTH)}$1),1))'
           f"*MOD(((ROW(tblRules[statistic])-ROW(tblRules[[#Headers],[statistic]]))*131+COLUMN($A$1:${col_letter(CONTROL_WIDTH)}$1))^3,999983))"
           "+COUNT(tblRules[from],tblRules[to],tblRules[check_no],tblRules[League rule])")


def control_number(rows: list[Line | str]) -> int:
    """The value of the formula ``CONTROL`` for the table as delivered."""
    total = 0
    for r, x in enumerate(rows, 1):
        values = [None] * 6 if isinstance(x, str) else [x.statistic, x.low, x.high, x.counts_for, x.check_no, x.league]
        text = "|".join("" if v is None else f"{v:.15g}" if isinstance(v, (int, float)) else v for v in values)
        if len(text) > CONTROL_WIDTH or not text.isascii():
            raise ExportError(f"the control number cannot cover the rule {text!r}")
        total += sum(ord(ch) * pow(r * 131 + c, 3, 999_983) for c, ch in enumerate(text.ljust(CONTROL_WIDTH), 1))
        total += sum(isinstance(v, (int, float)) for v in values)
    return total


class ScoringTab(NamedTuple):
    xml: str
    table: str
    names: dict[str, str]                                                    # defined name: its cell


def my_scoring(strings: rw.Strings, looks: Looks, lines: list[Line], tabs: list[str], number: str) -> ScoringTab:
    """The tab, its table ``tblRules`` and the names that other tabs use:

    ``Rules_State``: 0 no data, 1 wrong box or overwritten league rules, 3 not applied yet or not all tables refreshed, 4 up to
    date, 5 up to date with the league rules, while own numbers are saved that differ. The other tabs warn below 4.
    ``Tables_Old`` and ``Tables_OldNames``: the tables that a failed refresh left behind.
    ``Rules_Line1`` and ``Rules_Line2``: the two lines of the bar. ``Rules_Choice``: the yellow box.
    ``Rules_Id`` and ``Rules_LeagueId``: check numbers of the rules in use and of the league rules.
    ``Rules_Intact``: the league numbers, the hidden columns and the formulas of the table are as delivered.
    """
    n = tab_names.SCORING
    s = Sheet(strings, [1.14, 30.86, 13.14, 13.14, 13.14, 16.86, 13.14, 13.14, 16.86, 26, 10, 10, 11, 10, 10, 10, 1.71, 12, 12, 12, 12], range(10, 17), tab_names.color(n))
    frame(s, looks, n, tabs, "U")
    rows: list[Line | str] = []
    for group in GROUPS:
        mine = [x for x in lines if x.group == group]
        rows += [group, *mine] if mine else []
    first, last = HEAD_ROW + 1, HEAD_ROW + len(rows)
    start = {x: r for r, x in enumerate(rows, first) if isinstance(x, str)}

    s.put("B3", "1  Which rules should count?", looks.box_label)
    s.put("R3", "Got this file from a friend? You can skip this tab: everything is already counted.", looks.hint_wrap)
    s.merges.append("R3:U4")
    s.put("B4", LEAGUE_CHOICE, looks.box)
    s.put("C4", '"League rules" always brings back the start. Your own numbers stay saved.', looks.hint)
    s.put("B5", "Jump to", looks.jump_label)
    for c, (text, group) in enumerate(JUMPS, 3):
        ref = f"{col_letter(c)}5"
        if group in start:
            s.put(ref, text, looks.jump)
            s.link(ref, n, f"B{start[group]}", text)
        else:
            s.put(ref, None, looks.jump)
    s.span("B", "F", 6, "How to change the scoring", looks.section)
    s.span("G", "I", 6, "only in Excel on a computer, with internet", looks.section_note)
    for r, step, text in ((7, "Step 1", 'Choose "My own rules" in the yellow box above.'),
                          (8, "Step 2", 'Change numbers in the yellow column "My rule". Only numbers from -100 to 100.'),
                          (9, "Step 3", "Click Data > Refresh All and wait until the dark bar says that all tabs are up to date."),
                          (10, "Go back", 'Choose "League rules" in the yellow box above, then click Data > Refresh All.')):
        s.put(f"B{r}", step, looks.step)
        s.span("C", "I", r, text, looks.text)
    for r in range(7, 11):
        s.span("R", "U", r, None, looks.note, merge=False)
    s.put("R7", 'What the dark bar can say, on every tab\n"Scoring changed, not applied yet: click Data > Refresh All."\n'
                '"Wrong or empty box: type a number, or 0."\nOnly here: "Your own numbers are saved but not used."', looks.note)
    s.merges.append("R7:U10")
    s.heights.update({3: 15, 4: 18.75, 5: 15.75, 6: 22.5, 7: 18, 8: 18, 9: 18, 10: 18, 11: 9, HEAD_ROW: 18})

    # The table. Merged cells are not allowed inside one, so long texts run over the empty cells beside them.
    letters = [col_letter(c) for c in range(2, 2 + len(RULE_COLUMNS))]
    for a, name in zip(letters, RULE_COLUMNS):
        s.put(f"{a}{HEAD_ROW}", name, looks.head_silent if name.startswith("(") else looks.head_left if a in "BG" else looks.head)
    for r, x in enumerate(rows, first):
        s.heights[r] = 15.75
        if isinstance(x, str):
            s.heights[r] = 21
            for a in letters[:8]:
                s.put(f"{a}{r}", x if a == "B" else None, looks.section)
            s.put(f"R{r}", "↑ Back to the top", looks.back)
            s.link(f"R{r}", n, "B3", "↑ Back to the top")
            continue
        s.put(f"B{r}", x.label, looks.text)
        s.put(f"C{r}", None, looks.text)
        s.put(f"D{r}", x.league, looks.own)
        s.put(f"E{r}", x.league, looks.league)
        s.put(f"F{r}", F(f'IF(P{r}=1,"type a number",IF(D{r}<>E{r},"changed",""))', ""), looks.league)
        if isinstance(x.words, tuple):
            amount, unit = x.words
            value = number_text(tables.round_half_away(amount * x.league, 2))
            words = F(f'"{amount} {unit} = "&ROUND({amount}*O{r},2)&" fantasy points"', f"{amount} {unit} = {value} fantasy points")
        elif not x.words and x.low is None and x.high is None and x.league < 0:
            words = F(f'IF(O{r}<0,"takes points away","")', "takes points away")
        else:
            words = x.words or None
        s.put(f"G{r}", words, looks.text)
        s.put(f"H{r}", None, looks.text)
        s.put(f"I{r}", None, looks.text)
        for a, v in zip("JKLMN", (x.statistic, x.low, x.high, x.counts_for, x.check_no)):
            s.put(f"{a}{r}", v, looks.page)
        s.put(f"O{r}", F(f'IF(Rules_Choice="{OWN_CHOICE}",IF(P{r}=1,0,D{r}),E{r})', x.league), looks.page)
        s.put(f"P{r}", F(f"IF(ISNUMBER(D{r}),IF(AND(D{r}>=-{MAX_POINTS},D{r}<={MAX_POINTS}),0,1),1)", 0), looks.page)
    boxes = []                                                               # runs of rules between the headings
    for r, x in enumerate(rows, first):
        if isinstance(x, str):
            boxes.append([r + 1, r])
        else:
            boxes[-1][1] = r
    sections = [ruled.Table(a, a, b, "B:I", "EG", ruled.every_second(a, b)) for a, b in boxes]
    ruled.draw(s, looks.st, ruled.Table(7, 7, 10, "B:I", "C", ruled.every_second(7, 10)), ruled.Table(HEAD_ROW, HEAD_ROW + 1, HEAD_ROW, "B:I", "EG"), *sections)
    s.put(f"B{last + 2}", "League rules = the ESPN league this workbook was made for. They are not ESPN's default: here, for example, a rushing or receiving first down is worth 1 point.", looks.hint)
    s.put(f"B{last + 3}", "Data: nflverse (github.com/nflverse), CC BY 4.0, modified: scored with the rules on this tab.", looks.hint)

    # Hidden helper cells beside the steps.
    span = lambda a: f"{a}{first}:{a}{last}"
    league_line = ("The league rules are in use, and all tabs are up to date", "Fantasy points on every tab are counted with the rules below.")
    scored = ("PlayerGames", "PlayerSeasons", "TeamGames", "DefenseRanks")
    # Every table shows when the file it was made from last changed, and About shows the same for the newest files (STAMPS).
    # A table is old if its time is older than About's, and About is old if a table's time is newer. A table is also old if it is
    # empty, or if only some of the four scored
    # tables have the rules in use. If none of the four has them, the change is not applied yet, and no table is old for that reason.
    filled = lambda t: f'ISNUMBER(INDEX({t}[{"data_season" if t == "About" else "season"}],1))'
    stamp = lambda t, c: f"INDEX({t}[{c}],1)"
    others = [t for t in LOADED if t != "About"]
    new = "(" + "+".join(f"IFERROR(--(INDEX({t}[rules_id],1)=K5),0)" for t in scored) + ")"
    behind = {"About": "+".join(f"IFERROR(--({stamp(t, a)}>{stamp('About', b)}),0)" for t in others for a, b in STAMPS[t]) + ">0"}
    for t in others:
        why = [] if t == "Upcoming" else [f"NOT({filled(t)})"]
        why += [f"{stamp(t, a)}<{stamp('About', b)}" for a, b in STAMPS[t]]
        if t in scored:
            why.append(f"AND(M3>0,M3<{len(scored)},INDEX({t}[rules_id],1)<>K5)")
        both = f"OR({','.join(why)})" if len(why) > 1 else why[0]
        behind[t] = f"AND({filled(t)},{both})" if t == "Upcoming" else both
    applied = "AND(" + ",".join(f"INDEX({t}[rules_id],1)=K5" for t in scored) + ")"
    sums = lambda a: '&"|"&'.join(f'TEXT(SUMPRODUCT(ROUND({span(a)}*1000000,0){power}),"0")' for power in (*(f"*{span('N')}" * k for k in range(4)), f"*MOD(({span('N')}+64)^5,99991)"))
    formulas = "+".join(f"SUMPRODUCT(--_xlfn.ISFORMULA({span(a)}))" for a in "FOP")
    intact = f"AND({CONTROL}={control_number(rows)},{formulas}={3 * len(lines)},COUNT({span('P')})={len(lines)})"
    helpers = [
        ("Number of wrong boxes", f'IF(K11,SUM({span("P")})+IF(OR(Rules_Choice="{LEAGUE_CHOICE}",Rules_Choice="{OWN_CHOICE}"),0,1),1)', 0, None),
        ("First wrong box", f'IF(IFERROR(SUM({span("P")}),0)=0,"",INDEX({span("B")},MATCH(1,{span("P")},0)))', "", None),
        ("Check number: rules in use", sums("O"), number, "Rules_Id"),
        ("Check number: league rules", sums("E"), number, "Rules_LeagueId"),
        ("Rules applied to all tables", f"IFERROR({applied},FALSE)", True, "Rules_Applied"),
        ("State", f'IF(NOT({filled("PlayerGames")}),0,IF(K3>0,1,IF(OR(M4>0,NOT(K7)),3,IF(AND(Rules_Choice="{LEAGUE_CHOICE}",COUNTIF({span("F")},"changed")>0),5,4))))', 4, "Rules_State"),
        ("Bar, line 1", 'IF(K8=0,"There are no numbers in this workbook yet",IF(K8=1,IF(NOT(K11),"The league rules on ' + tab_names.SCORING + ' were overwritten",IF(K4="","Choose League rules or My own rules in the yellow box","Wrong or empty box: "&K4)),'
                        'IF(K8=5,"The league rules are in use. Your own numbers are saved but not used: choose My own rules to use them.",IF(K8=3,IF(M4>0,"Not all tables were refreshed: click Data > Refresh All again (if Excel is still loading, wait)","Scoring changed, not applied yet: click Data > Refresh All"),'
                        f'IF(Rules_Choice="{LEAGUE_CHOICE}","The league rules","Your own rules")&" are in use, and all tabs are up to date"))))', league_line[0], "Rules_Line1"),
        ("Bar, line 2", 'IF(K8=0,"Click Data > Refresh All. It takes a minute or two.",IF(K8=1,IF(NOT(K11),"Press Ctrl+Z, or get a new copy of this workbook. The tab ' + tab_names.CHECKS + ' says more.",IF(K4="","Then click Data > Refresh All.","On ' + tab_names.SCORING + ', type a number from -100 to 100, or 0 if the rule should not count.")),'
                        'IF(K8=5,"Fantasy points on every tab are counted with the rules in the column League rule.",'
                        'IF(K8=3,IF(M4>0,"Still old: "&M5&"- the numbers on the tabs do not fit together until then.","Until then, all tabs show fantasy points counted with the old rules."),"Fantasy points on every tab are counted with the rules "&IF(Rules_Choice="'
                        f'{LEAGUE_CHOICE}","below.","in the column My rule.")))))', league_line[1], "Rules_Line2"),
        ("League rules unchanged", f"IFERROR({intact},FALSE)", True, "Rules_Intact"),
    ]
    names = {"Rules_Choice": f"'{n}'!$B$4"}
    more = [
        ("Scored tables with the rules in use", new, len(scored), None),
        ("Tables of an older refresh", "+".join(f"IFERROR(--({x}),0)" for x in behind.values()), 0, "Tables_Old"),
        ("Their names", "&".join(f'IF(IFERROR({x},FALSE),"{t} ","")' for t, x in behind.items()), "", "Tables_OldNames"),
    ]
    for a, b, items in (("J", "K", helpers), ("L", "M", more)):
        for r, (label, formula, value, name) in enumerate(items, 3):
            s.put(f"{a}{r}", label, looks.page)
            s.put(f"{b}{r}", F(formula, value), looks.page)
            if name:
                names[name] = f"'{n}'!${b}${r}"
    s.span("B", "U", 2, F("Rules_Line1&CHAR(10)&Rules_Line2", "\n".join(league_line)), looks.bar)

    s.conditions = [(f"B2:U2", "Rules_State<4", BAR_ASKS), (f"D{first}:D{last}", f"$P{first}=1", BAD), (f"F{first}:F{last}", f'$F{first}<>""', CHANGED)]
    s.validations = [
        f'<dataValidation type="list" allowBlank="0" showErrorMessage="1" errorTitle="Not in the list" error="Choose a value from the list." sqref="B4"><formula1>"{LEAGUE_CHOICE},{OWN_CHOICE}"</formula1></dataValidation>',
        '<dataValidation type="decimal" operator="between" allowBlank="0" showErrorMessage="1" errorTitle="My rule" error="Type a number from -100 to 100, for example 0.5. Type 0 if the rule should not count." '
        f'sqref="{" ".join(f"D{a}:D{b}" for a, b in boxes)}"><formula1>-{MAX_POINTS}</formula1><formula2>{MAX_POINTS}</formula2></dataValidation>']
    s.table_part = True
    columns = "".join(f'<tableColumn id="{i}" name={quoteattr(c)}/>' for i, c in enumerate(RULE_COLUMNS, 1))
    table = (f'{XML_DECL}<table xmlns="{NS_MAIN}" id="1" name="tblRules" displayName="tblRules" ref="B{HEAD_ROW}:P{last}" totalsRowShown="0">'
             f'<tableColumns count="{len(RULE_COLUMNS)}">{columns}</tableColumns></table>')
    return ScoringTab(s.xml(selected=tabs[0] == n, active="B4"), table, names)


# ---------------------------------------------------------------- Checks
MAX_AGE_DAYS, BEFORE_SUPER_BOWL = 10, 16                 # two weeks lie between the conference finals and the Super Bowl


def checks(strings: rw.Strings, looks: Looks, data: dict[str, list[list]], tabs: list[str]) -> str:
    s = Sheet(strings, [1.14, 30.86, 13.14, 13.14, 13.14, 16.86, 13.14, 13.14, 16.86, 1.71, 12, 12, 12, 12], tab=tab_names.color(tab_names.CHECKS))
    frame(s, looks, tab_names.CHECKS, tabs, "N")
    s.span("B", "I", 3, "Is the data complete and correct?", looks.section)

    about = dict(zip(tables.COLUMNS["About"], data["About"][0])) if data["About"] else {}
    column = lambda table, name: [row[tables.COLUMNS[table].index(name)] for row in data[table]]
    season = "INDEX(About[data_season],1)"
    no_score = [r for r in zip(*(column("TeamGames", c) for c in ("points_for", "team", "opponent", "season", "week"))) if r[0] is None]
    no_points = [r for r in zip(*(column("TeamGames", c) for c in ("fp_dst", "team", "opponent", "season", "week"))) if r[0] is None]
    no_line = sum(a is None or b is None for a, b in zip(column("TeamGames", "spread"), column("TeamGames", "total_line")))
    teams = sum(a == 1 and b == about.get("data_season") for a, b in zip(column("TeamGames", "games_ago"), column("TeamGames", "season")))
    differ = sum(abs(a - b) > 0.004 for a, b in zip(column("PlayerGames", "fantasy_points"), column("PlayerGames", "published_points")))
    in_both = len(data["TeamGames"]) / 2 + len(data["Upcoming"])
    others = [t for t in LOADED if t != "About"]
    old = [t for t in others if data[t] and any(column(t, a)[0] != about.get(b) for a, b in STAMPS[t])]
    finals = "COUNTIFS(TeamGames[gameday],INDEX(About[last_gameday],1),TeamGames[game_type],\"CON\")>0"
    pause = any(a == about.get("last_gameday") and b == "CON" for a, b in zip(column("TeamGames", "gameday"), column("TeamGames", "game_type")))
    loaded = sum(1 for t in LOADED if t != "Upcoming" and data[t])
    def game_name(table_column: str) -> str:
        """A formula: the first game without a value in the column, as "HOU v PHI, 2026 week 16"."""
        at = f'MATCH(TRUE,INDEX(TeamGames[{table_column}]="",0),0)'
        return f'INDEX(TeamGames[team],{at})&" v "&INDEX(TeamGames[opponent],{at})&", "&INDEX(TeamGames[season],{at})&" week "&INDEX(TeamGames[week],{at})'

    def named(table_column: str, games: list, text: str, fine: str) -> F:
        return F(f'IFERROR(IF(F{{r}}=0,"{fine}",{game_name(table_column)}&": {text}"),"{fine}")',
                 "{1} v {2}, {3} week {4}: ".format(*games[0]) + text if games else fine)

    again = "Click Data > Refresh All again. If it stays, wait an hour."
    rows = [  # (check, found, its value, expected, its value, is it OK, what to do)
        ("Player games and D/ST games loaded", "COUNT(PlayerGames[fantasy_points])", len(data["PlayerGames"]),
         "INDEX(About[player_rows],1)", about.get("player_rows", 0), "F{r}=G{r}", again),
        ("Tables with data", "+".join(f"ISNUMBER(INDEX({t}[{'data_season' if t == 'About' else 'season'}],1))" for t in LOADED if t != "Upcoming"), loaded,
         None, len(LOADED) - 1, "F{r}=G{r}", again),
        ("Tables left over from an earlier refresh", "Tables_Old", len(old), None, 0, "F{r}=G{r}",
         F(f'IF(F{{r}}=0,"{again}","Old: "&Tables_OldNames&"- click Data > Refresh All again.")',
           "Old: " + "".join(t + " " for t in old) + "- click Data > Refresh All again." if old else again)),
        ("Games of the schedule found in TeamGames or Upcoming", "COUNT(TeamGames[season])/2+COUNT(Upcoming[season])", in_both,
         "INDEX(About[game_rows],1)", about.get("game_rows", 0), "F{r}=G{r}", again),
        ("Games whose fantasy points differ from the published points", 'IF(IFERROR(INDEX(PlayerGames[rules_id],1),0)=Rules_LeagueId,'
         'SUMPRODUCT(--(ABS(PlayerGames[fantasy_points]-PlayerGames[published_points])>0.004)),"own rules")', differ,
         None, 0, 'OR(F{r}=G{r},F{r}="own rules")', "Checked with the league rules only. Click Data > Refresh All again."),
        (f"Rules on {tab_names.SCORING} applied to all tables", 'IF(Rules_Applied,"yes","no")', "yes", None, "yes", "F{r}=G{r}", "Click Data > Refresh All."),
        (f"League rules on {tab_names.SCORING} unchanged", 'IF(Rules_Intact,"yes","no")', "yes", None, "yes", "F{r}=G{r}",
         "Something was pasted over them, or a row was deleted. Press Ctrl+Z, or write down your own numbers from the column My rule and get a new copy of this workbook."),
        ("Latest game in the data", "INDEX(About[last_gameday],1)", about.get("last_gameday"),
         f"IF({finals},{BEFORE_SUPER_BOWL},{MAX_AGE_DAYS})", BEFORE_SUPER_BOWL if pause else MAX_AGE_DAYS, "TODAY()-F{r}<G{r}", "Click Data > Refresh All. From February to August there are no games, so then this is normal."),
        ("Teams with a game this season", f"COUNTIFS(TeamGames[games_ago],1,TeamGames[season],{season})", teams, None, 32, "F{r}=G{r}",
         "Normal in the first week of a season. Otherwise, refresh again."),
        ("Past games without a score", "(ROWS(TeamGames[season])-COUNT(TeamGames[points_for]))/2", len(no_score) // 2, None, 0, "F{r}=G{r}",
         named("points_for", no_score, "the schedule has no score yet. Refresh again in a day or two.", "Refresh again in a day or two.")),
        ("Past games without player statistics", "(ROWS(TeamGames[season])-COUNT(TeamGames[fp_dst]))/2", len(no_points) // 2, None, 0, "F{r}=G{r}",
         named("fp_dst", no_points, "player statistics are missing or incomplete. Fantasy points come later.", "Refresh again in a day or two.")),
        ("Past games without a spread or an over/under", 'SUMPRODUCT(--((TeamGames[spread]="")+(TeamGames[total_line]="")>0))/2', no_line // 2, None, 0, "F{r}=G{r}",
         "Those games do not count in the betting records."),
    ]
    s.put("B4", "Result", looks.head)
    s.span("C", "E", 4, "Check", looks.head)
    s.put("F4", "Found", looks.head)
    s.put("G4", "Expected", looks.head)
    s.span("H", "I", 4, "If it is not OK", looks.head)
    first, results = 5, []
    for r, (text, found, value, expected, expected_value, good, todo) in enumerate(rows, first):
        fine = {"F{r}=G{r}": value == expected_value}.get(good, True)
        results.append(fine)
        s.put(f"B{r}", F(f'IF(IFERROR({good.format(r=r)},FALSE),"OK","LOOK")', "OK" if fine else "LOOK"), looks.ok)
        s.span("C", "E", r, text, looks.text_wrap)
        s.put(f"F{r}", F(found, value if value is not None else ""), looks.day if "gameday" in found else looks.count)
        s.put(f"G{r}", F(expected, expected_value) if expected else expected_value, looks.limit if "gameday" in found else looks.count)
        help_text = todo.value if isinstance(todo, F) else todo
        s.span("H", "I", r, F(todo.text.format(r=r), todo.value) if isinstance(todo, F) else todo, looks.help)
        s.heights[r] = 76 if len(help_text) > 130 else 46 if isinstance(todo, F) or len(help_text) > 70 else 31
    last = first + len(rows) - 1
    s.conditions = [("B2:N2", f'COUNTIF($B${first}:$B${last},"OK")<{len(rows)}', BAR_ASKS),
                    (f"B{first}:B{last}", f'AND($B{first}<>"OK",MOD(ROW(),2)={(first + 1) % 2})', BAD_2), (f"B{first}:B{last}", f'$B{first}<>"OK"', BAD)]
    ruled.draw(s, looks.st, ruled.Table(4, first, last, "B:I", "CFH", ruled.every_second(first, last)))
    bar = lambda ok: ("All checks are OK" if ok else 'Look at the rows marked "LOOK"') + "\nFor the person who refreshes this workbook"
    s.span("B", "N", 2, F(f'IF(COUNTIF(B{first}:B{last},"OK")={len(rows)},"All checks are OK","Look at the rows marked ""LOOK""")&CHAR(10)&"For the person who refreshes this workbook"',
                          bar(all(results))), looks.bar)
    s.heights.update({3: 22.5, 4: 15.75})

    r = last + 2
    for title, items in (
        ("The first refresh on a computer", (
            "Yellow bar at the top? Click Enable Editing, then Enable Content.",
            "Click Data > Refresh All. Wait until the line at the bottom of Excel no longer shows a refresh.",
            f"Asked how to connect to {HOST}? Choose Anonymous, then Connect. No password needed.",
            "Asked about privacy? Choose Public in every line, then Save.")),
        ("If a refresh fails", (
            f"Read the message. If it names a rule, correct that rule on {tab_names.SCORING}.",
            "Otherwise wait until Excel has finished, then click Data > Refresh All once more.",
            "To read the error again: Data > Queries & Connections, then point at the query with the triangle.",
            "A triangle that goes away by itself needs no action. If it stays, note the text and the name of the query.",
            "Still an error? Close without saving and open the file again: the old numbers are still there.")),
    ):
        s.span("B", "I", r, title, looks.section)
        s.heights[r] = 22.5
        for k, text in enumerate(items, 1):
            s.put(f"B{r + k}", k, looks.number)
            s.span("C", "I", r + k, text, looks.text)
            s.heights[r + k] = 15.75
        ruled.draw(s, looks.st, ruled.Table(r + 1, r + 1, r + len(items), "B:I", "C", ruled.every_second(r + 1, r + len(items))))
        r += len(items) + 2
    return s.xml(selected=False, active="B3")


# ---------------------------------------------------------------- data tabs and queries
def data_sheet(strings: rw.Strings, looks: Looks, columns: list[str], rows: list[list]) -> str:
    """A loaded table's own sheet. An empty table keeps one empty row, as Excel does."""
    kinds = [tables.kind(c) for c in columns]
    letters = [col_letter(i) for i in range(1, len(columns) + 1)]
    wide = {"player": 24, "game": 24, "kickoff": 21, "key": 20, "built_utc": 22, "player_id": 12, "gameday": 11, "last_gameday": 14}
    cols = "".join(f'<col min="{i}" max="{i}" width="{wide.get(c, max(9, len(c) + 4))}" customWidth="1"/>' for i, c in enumerate(columns, 1))
    out = ["<row r=\"1\">" + "".join(f'<c r="{a}1" t="s"><v>{strings.add(c)}</v></c>' for a, c in zip(letters, columns)) + "</row>"]
    for r, row in enumerate(rows, 2):
        cells = []
        for a, k, v in zip(letters, kinds, row, strict=True):
            if v is None:
                continue
            if k == tables.TEXT:
                cells.append(f'<c r="{a}{r}" t="s"><v>{strings.add(v)}</v></c>')
            elif k == tables.DATE:
                cells.append(f'<c r="{a}{r}" s="{looks.date}"><v>{number_text(v)}</v></c>')
            else:
                cells.append(f'<c r="{a}{r}"><v>{number_text(v)}</v></c>')
        out.append(f'<row r="{r}">{"".join(cells)}</row>')
    if not rows:
        out.append('<row r="2"/>')
    return (f'{XML_DECL}<worksheet xmlns="{NS_MAIN}" xmlns:r="{NS_REL}"><sheetPr><tabColor rgb="' + tab_names.DATA_COLOR + '"/></sheetPr><sheetViews><sheetView workbookViewId="0">'
            '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="15"/>'
            f'<cols>{cols}</cols><sheetData>{"".join(out)}</sheetData><tableParts count="1"><tablePart r:id="rId1"/></tableParts></worksheet>')


def query_text(name: str, base: str) -> str:
    """The text of a query with its web address: the host alone as the base that all files share, the folder with the file name.

    Excel asks for access to the base and may test it. The host answers there, but the address of the folder gives "404".
    """
    found = re.fullmatch(r"(https://[A-Za-z0-9.-]+/)((?:[A-Za-z0-9._-]+/)*)", base)
    if not found:
        raise ExportError(f"not a web address of a folder: {base!r}")
    return rw.read_m(f"one/{name}.m").replace("@BASE@", found[1]).replace("@FOLDER@", found[2]).replace("My Scoring", tab_names.SCORING)


def mashup(base: str, counts: dict[str, int]) -> bytes:
    """``refresh_workbook.mashup`` with the entries that Excel writes for a connection-only query, and the row counts."""
    spec = [(q, query_text(q, base), tables.COLUMNS.get(q, ["x"]), [COLUMN_TYPE[tables.kind(c)] for c in tables.COLUMNS.get(q, ["x"])])
            for q in STAGING + LOADED]
    head, coded, tail = re.fullmatch(r"(.*?<DataMashup[^>]*>)(.*?)(</DataMashup>)", rw.mashup(spec).decode("utf-16"), re.S).groups()
    raw, at, parts = base64.b64decode(coded), 4, []
    while at < len(raw):
        size = struct.unpack("<I", raw[at:at + 4])[0]
        parts.append(raw[at + 4:at + 4 + size])
        at += 4 + size
    size = struct.unpack("<I", parts[2][4:8])[0]
    xml, rest = parts[2][8:8 + size].decode("utf-8"), parts[2][8 + size:]
    for q in STAGING:
        entries = [("IsPrivate", "l0"), ("QueryID", "s" + rw.gid("query/" + q)), ("FillEnabled", "l0"), ("FillObjectType", "sConnectionOnly"),
                   ("FillToDataModelEnabled", "l0"), ("BufferNextRefresh", "l1"), ("ResultType", "sTable"), ("NameUpdatedAfterFill", "l0"),
                   ("NavigationStepName", "sNavigation"), ("FilledCompleteResultToWorksheet", "l0"), ("FillErrorCode", "sUnknown"), ("AddedToDataModel", "l0")]
        new = "<StableEntries>" + "".join(f'<Entry Type="{k}" Value="{v}" />' for k, v in entries) + "</StableEntries>"
        xml, n = re.subn(rf"(<ItemPath>Section1/{q}</ItemPath></ItemLocation>)<StableEntries>.*?</StableEntries>", lambda m: m[1] + new, xml)
        if n != 1:
            raise ExportError(f"the query {q} is not in the metadata")
    for q, count in counts.items():
        xml, n = re.subn(rf'(<ItemPath>Section1/{q}</ItemPath></ItemLocation><StableEntries>.*?<Entry Type="FillCount" Value=")l0"',
                         lambda m: f'{m[1]}l{count}"', xml, count=1)
        if n != 1:
            raise ExportError(f"the query {q} is not in the metadata")
    data = xml.encode("utf-8")
    parts[2] = parts[2][:4] + struct.pack("<I", len(data)) + data + rest
    body = raw[:4] + b"".join(struct.pack("<I", len(p)) + p for p in parts)
    return b"\xff\xfe" + (head + base64.b64encode(body).decode() + tail).encode("utf-16-le")


# ---------------------------------------------------------------- the package
def build_parts(config: Config, files: tables.Files | None, base: str = TEST_BASE, with_screens: bool = True, with_nba: bool = True) -> dict[str, bytes | str]:
    """Every part of the file. ``files=None`` gives a workbook without data, whose bar asks for a refresh.

    ``with_screens=False`` leaves out the tabs of ``one_screens.py``: a small file to test the refresh with. ``with_nba=False``: without
    the tabs of ``nba_tabs/``; everything else is the same, apart from the links to them.
    """
    lines = rule_lines(config)
    rules = rules_in_use(lines)
    data = tables.build(files, rules) if files else {t: [] for t in LOADED}
    strings, st = rw.Strings(), Styles()
    looks = Looks(st)
    from . import nba_tabs, one_screens                                      # here, because they use this module

    added = [t.name for t in nba_tabs.registered()] if with_screens and with_nba else []
    old = [tab_names.SCORING, tab_names.CHECKS, *(([*FRONT_TABS, tab_names.GLOSSARY]) if with_screens else [])]
    tabs = [*sorted(old + added, key=lambda t: tab_names.ORDER.index(t) if t in tab_names.ORDER else len(tab_names.ORDER)), *DATA_TABS, *[tab_names.LISTS] * with_screens]
    number = tables.rules_id(rules)
    scoring = my_scoring(strings, looks, lines, tabs, number)
    part_order = [tab_names.SCORING, tab_names.CHECKS, *DATA_TABS]
    sheet_of = {t: i for i, t in enumerate(part_order + [t for t in tabs if t not in part_order + added] + added, 1)}       # part number, sheetId and rId
    main = "application/vnd.openxmlformats-officedocument.spreadsheetml."
    parts: dict[str, bytes | str] = {}
    types = [("/xl/workbook.xml", main + "sheet.main+xml"), ("/xl/styles.xml", main + "styles+xml"), ("/xl/sharedStrings.xml", main + "sharedStrings+xml"),
             ("/xl/connections.xml", main + "connections+xml"), ("/customXml/itemProps1.xml", "application/vnd.openxmlformats-officedocument.customXmlProperties+xml"),
             ("/docProps/core.xml", "application/vnd.openxmlformats-package.core-properties+xml"),
             ("/docProps/app.xml", "application/vnd.openxmlformats-officedocument.extended-properties+xml")]

    def add_sheet(tab: str, xml: str) -> str:
        path = f"xl/worksheets/sheet{sheet_of[tab]}.xml"
        parts[path] = xml
        types.append(("/" + path, main + "worksheet+xml"))
        return f"xl/worksheets/_rels/sheet{sheet_of[tab]}.xml.rels"

    def add_table(rels_path: str, number_: int, xml: str) -> None:
        parts[rels_path] = rw.rels([("rId1", NS_REL + "/table", f"../tables/table{number_}.xml")])
        parts[f"xl/tables/table{number_}.xml"] = xml
        types.append((f"/xl/tables/table{number_}.xml", main + "table+xml"))

    add_table(add_sheet(tab_names.SCORING, scoring.xml), 1, scoring.table)
    add_sheet(tab_names.CHECKS, checks(strings, looks, data, tabs))
    screens = one_screens.build(strings, st, looks, tabs, data) if with_screens else one_screens.Built({}, {}, {}, {})
    for tab, xml in screens.sheets.items():
        rels_path = add_sheet(tab, xml)
        if tab in screens.drawings:
            n = sum("/drawings/drawing" in p for p, _ in types) + 1
            parts[rels_path] = rw.rels([("rId1", NS_REL + "/drawing", f"../drawings/drawing{n}.xml")])
            parts[f"xl/drawings/_rels/drawing{n}.xml.rels"] = rw.rels([("rId1", NS_REL + "/chart", f"../charts/chart{n}.xml")])
            parts[f"xl/drawings/drawing{n}.xml"], parts[f"xl/charts/chart{n}.xml"] = screens.drawings[tab]
            types += [(f"/xl/drawings/drawing{n}.xml", "application/vnd.openxmlformats-officedocument.drawing+xml"),
                      (f"/xl/charts/chart{n}.xml", "application/vnd.openxmlformats-officedocument.drawingml.chart+xml")]
    defined = {n: f'<definedName name="{n}">{escape(ref)}</definedName>' for n, ref in {**scoring.names, **screens.names}.items()}
    connections = []
    for cid, q in enumerate(LOADED + STAGING, 1):
        loaded = q in LOADED
        how = ('refreshedVersion="8"' + ' background="1"' * (q not in FOREGROUND) + ' saveData="1"') if loaded else 'refreshedVersion="0" background="1"'
        connections.append(f'<connection id="{cid}" keepAlive="1" name="Query - {q}" description="Connection to the \'{q}\' query in the workbook." type="5" {how}>'
                           f'<dbPr connection="Provider=Microsoft.Mashup.OleDb.1;Data Source=$Workbook$;Location={q};Extended Properties=&quot;&quot;" command="SELECT * FROM [{q}]"/></connection>')
        if not loaded:
            continue
        columns, tid = tables.COLUMNS[q], cid + 1
        last_row = 1 + max(1, len(data[q]))
        add_table(add_sheet(q, data_sheet(strings, looks, columns, data[q])), tid, rw.table_xml(tid, q, columns, last_row))
        parts[f"xl/tables/_rels/table{tid}.xml.rels"] = rw.rels([("rId1", NS_REL + "/queryTable", f"../queryTables/queryTable{cid}.xml")])
        parts[f"xl/queryTables/queryTable{cid}.xml"] = rw.query_table_xml(cid, columns, f"ExternalData_{cid}")
        types.append((f"/xl/queryTables/queryTable{cid}.xml", main + "queryTable+xml"))
        defined[f"ExternalData_{cid}"] = (f'<definedName name="ExternalData_{cid}" localSheetId="{tabs.index(q)}" hidden="1">'
                                        f"{q}!$A$1:${col_letter(len(columns))}${last_row}</definedName>")
    hidden = [tab_names.LISTS]
    if with_screens and with_nba:                                            # last, so that every part above is the same without them
        new = nba_tabs.build(strings, st, screens.made.calc)
        tabs += new.hidden
        hidden += new.hidden
        for tab, xml in new.sheets.items():
            sheet_of.setdefault(tab, len(sheet_of) + 1)
            rels_path = add_sheet(tab, xml)
            if tab in new.drawings:
                drawing, charts = new.drawings[tab]
                d, c = (sum(f"/{kind}/{kind[:-1]}" in p for p, _ in types) + 1 for kind in ("drawings", "charts"))
                parts[rels_path] = rw.rels([("rId1", NS_REL + "/drawing", f"../drawings/drawing{d}.xml")])
                parts[f"xl/drawings/drawing{d}.xml"] = drawing
                parts[f"xl/drawings/_rels/drawing{d}.xml.rels"] = rw.rels([(f"rId{i + 1}", NS_REL + "/chart", f"../charts/chart{c + i}.xml") for i in range(len(charts))])
                types.append((f"/xl/drawings/drawing{d}.xml", "application/vnd.openxmlformats-officedocument.drawing+xml"))
                for i, chart in enumerate(charts):
                    parts[f"xl/charts/chart{c + i}.xml"] = chart
                    types.append((f"/xl/charts/chart{c + i}.xml", "application/vnd.openxmlformats-officedocument.drawingml.chart+xml"))
        defined |= {n: f'<definedName name="{n}">{escape(ref)}</definedName>' for n, ref in new.names.items()}
        defined |= {n: re.sub(r'localSheetId="\d+"', f'localSheetId="{tabs.index(LOADED[int(n.rsplit("_", 1)[1]) - 1])}"', xml) for n, xml in defined.items() if n.startswith("ExternalData_")}
    if not files:                                                            # the stored values of the formulas would say "up to date"
        for t in (tab_names.SCORING, tab_names.CHECKS):
            path = f"xl/worksheets/sheet{sheet_of[t]}.xml"
            parts[path] = re.sub(r'(<c r="[A-Z]+\d+" s="\d+")(?: t="(?:str|b)")?>(<f>.*?</f>)<v>.*?</v></c>', r"\1>\2</c>", parts[path], flags=re.S)
    parts["xl/connections.xml"] = f'{XML_DECL}<connections xmlns="{NS_MAIN}">{"".join(connections)}</connections>'
    parts["xl/styles.xml"], parts["xl/sharedStrings.xml"] = st.xml(), strings.xml()
    parts["xl/workbook.xml"] = (f'{XML_DECL}<workbook xmlns="{NS_MAIN}" xmlns:r="{NS_REL}"><workbookPr/><bookViews><workbookView xWindow="0" yWindow="0" windowWidth="28800" windowHeight="15000" activeTab="0"/></bookViews><sheets>'
                                + "".join(f'<sheet name="{t}" sheetId="{sheet_of[t]}"{" state=" + chr(34) + "hidden" + chr(34) if t in hidden else ""} r:id="rId{sheet_of[t]}"/>' for t in tabs) + "</sheets><definedNames>"
                                + "".join(defined[n] for n in sorted(defined, key=str.lower)) + '</definedNames><calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>')
    parts["xl/_rels/workbook.xml.rels"] = rw.rels([(f"rId{i}", NS_REL + "/worksheet", f"worksheets/sheet{i}.xml") for i in sheet_of.values()]
        + [("rId101", NS_REL + "/styles", "styles.xml"), ("rId102", NS_REL + "/sharedStrings", "sharedStrings.xml"),
           ("rId103", NS_REL + "/connections", "connections.xml"), ("rId104", NS_REL + "/customXml", "../customXml/item1.xml")])
    parts["customXml/item1.xml"] = mashup(base, {t: len(rows) for t, rows in data.items()})
    common = rw.build_parts()
    for path in ("customXml/itemProps1.xml", "customXml/_rels/item1.xml.rels", "docProps/app.xml", "_rels/.rels"):
        parts[path] = common[path]
    parts["docProps/core.xml"] = common["docProps/core.xml"].replace("NFL-Analysis Refresh", TITLE)
    parts["[Content_Types].xml"] = (f'{XML_DECL}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>' + "".join(f'<Override PartName="{p}" ContentType="{c}"/>' for p, c in types) + "</Types>")
    return parts


def build(out: Path, data_dir: Path | None, config_dir: Path, base: str = TEST_BASE, with_screens: bool = True, with_nba: bool = True) -> int:
    files = tables.read_files(data_dir) if data_dir else None
    return rw.write_package(out, build_parts(load_config(config_dir), files, base, with_screens, with_nba))


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m nflpipe.one_workbook", description="Write the one NFL workbook.")
    parser.add_argument("--out", type=Path, default=PROJECT / ".work" / f"{TITLE}.xlsx", help="default: .work/ and the name of this version")
    parser.add_argument("--data", type=Path, default=PROJECT / "04-data" / "workbook", help="folder with player_games.csv.gz, games.csv and about.csv")
    parser.add_argument("--config", type=Path, default=PROJECT / "02-config")
    parser.add_argument("--base", default=TEST_BASE, help="web address of the folder that Excel reads")
    parser.add_argument("--empty", action="store_true", help="without data: the first refresh fills the file")
    parser.add_argument("--without-screens", action="store_true", help="only the scoring, the checks and the data tabs, to test the refresh")
    parser.add_argument("--without-nba-tabs", action="store_true", help="leave out the tabs of nba_tabs/")
    args = parser.parse_args(argv)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    try:
        size = build(args.out, None if args.empty else args.data, args.config, args.base, not args.without_screens, not args.without_nba_tabs)
    except (ExportError, tables.DataError, OSError) as exc:
        print(f"nflpipe one_workbook: error: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {args.out} ({size:,} bytes), {'empty' if args.empty else 'filled'}; Excel reads {args.base}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
