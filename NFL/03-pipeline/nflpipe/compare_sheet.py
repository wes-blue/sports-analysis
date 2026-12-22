"""The sheets ``Compare`` and ``Lists`` of ``NFL-Analysis-Refresh.xlsx`` (CONTRACTS.md section 13.6).

``Compare`` puts Team A beside Team B: an upcoming game picked from a list, or any two teams. ``Lists`` holds the
lists behind the drop-downs and the lookups. Both read only the four matchup tables ``Upcoming``, ``TeamGames``,
``TeamSeason`` and ``TopPlayersVsOpp``; ``refresh_workbook.py`` writes those tables and the package around them.

Rules the formulas keep, so that the file opens in every desktop Excel since 2010 without a repair message:

* Classic functions and structured references only: no array formulas, no ``_xlfn`` names, nothing volatile.
* Every ``Table[column]`` is in that table's header from the start, before any refresh.
* Every formula cell stores the value it has before the first refresh. ``fullCalcOnLoad`` makes Excel calculate anyway.
* Every result depends on ``pickOK``: while the tables or the picks are not usable, cells are blank, not errors.

Standard library only.
"""

from __future__ import annotations

from typing import Callable, NamedTuple
from xml.sax.saxutils import escape

from .export_xlsx import NS_MAIN, NS_REL, XML_DECL, col_letter
from .matchup import FRANCHISES, PLAYER_POSITIONS

SEASON_ROWS = 12                # rows of the season table and points of the chart
MEETING_ROWS = 24               # rows of the list of meetings
PLAYERS_SHOWN = 3               # per position and team; the table holds five
ALL = 9999                      # "no limit" in the groups of games
NA = "#N/A"                     # a point the chart does not draw
NO_SCORE = "no score yet"
# What a meeting is called, by the column game_type. Regular-season games show their week.
ROUNDS = (("WC", "Wild card"), ("DIV", "Divisional round"), ("CON", "Conference championship"), ("SB", "Super Bowl"))

# Cell styles: indexes into cellXfs of styles_xml(). GENERAL and START_TITLE are those of tables version 1.
(GENERAL, START_TITLE, TITLE, NOTE, PICKER, AVERAGE, COUNT, BOLD, CENTER, LIST_HEAD, TEAM, SEASON, HEAD) = range(13)
# Differential styles of the conditional formats: indexes into dxfs.
GREEN, ORANGE, RED, BOX = range(4)


class Picks(NamedTuple):
    """What the four yellow cells hold. The published file has them all empty."""

    game: str = ""              # a label of the table Upcoming
    team_a: str = ""
    team_b: str = ""
    home: str = ""              # one of HOME_CHOICES


HOME_CHOICES = ("Team A", "Team B", "Neutral site")       # an empty box means: not known
TEAMS = tuple(sorted(FRANCHISES))

# Groups of games in block A: (label, venue, last N games, from season, to season). A pair is a formula and the value it
# has before the first refresh.
GROUPS = (
    ("All games", "*", ALL, 0, ALL),
    ("Home", "Home", ALL, 0, ALL),
    ("Away", "Away", ALL, 0, ALL),
    ("Neutral", "Neutral", ALL, 0, ALL),
    ("Last 3 games played, incl. playoffs, across seasons", "*", 3, 0, ALL),
    ("Last 5 games played, incl. playoffs, across seasons", "*", 5, 0, ALL),
    (('IF(dataReady,"Season "&curSeason&" (latest)","Latest season")', "Latest season"), "*", ALL, ("curSeason", 0), ALL),
    (('IF(dataReady,"Seasons before "&curSeason,"Seasons before the latest")', "Seasons before the latest"), "*", ALL, 0, ("curSeason-1", -1)),
)

# Block C: (label, bucket of the team_season columns)
POSITION_ROWS = tuple((p, p.lower()) for p in PLAYER_POSITIONS) + (
    ("Offense (QB+RB+WR+TE+K)", "off"), ("D/ST (allowed = points the opposing D/ST scored)", "dst"))

# Rows of Compare
R_GAME, R_TEAMS, R_HOME, R_NAMES, R_VENUE, R_STATUS = 6, 7, 8, 9, 10, 11
R_A = 13                                        # block A
R_GROUPS = R_A + 4                              # 17: first group of games
R_SEASON_HEAD = R_GROUPS + len(GROUPS) + 1      # 26
R_SEASONS = R_SEASON_HEAD + 3                   # 29: first season
R_KICKOFF = R_SEASONS + SEASON_ROWS             # 41: the note on D/ST points
R_CHART = R_KICKOFF + 2                         # 43: the chart covers 17 rows
CHART_ROWS = 17
R_B = R_CHART + CHART_ROWS + 2                  # 62: block B
R_SUMMARY = R_B + 2                             # 64: all, home, away, neutral
R_MEETING_NOTE = R_SUMMARY + 4                  # 68, and 69 for meetings without a score
R_MEETING_HEAD = R_MEETING_NOTE + 2             # 70
R_MEETINGS = R_MEETING_HEAD + 1                 # 71
R_MORE = R_MEETINGS + MEETING_ROWS              # 95: "older meetings are not shown"
R_C = R_MORE + 2                                # 97: block C
R_POSITIONS = R_C + 4                           # 101
R_D = R_POSITIONS + len(POSITION_ROWS) + 2      # 110: block D
R_PLAYERS = R_D + 3                             # 113

# Rows of Lists
L_FIRST = 3                                     # row 1: a note, row 2: headers

# The single-cell helpers in column J of Lists, in this order from row L_FIRST: name, label, formula, value before the
# first refresh. Each is a defined name, which the formulas use.
HELPERS: tuple[tuple[str, str, str, object], ...] = (
    ("manualOn", "Both team boxes are filled", 'AND(Compare!$C$7<>"",Compare!$G$7<>"")', False),
    ("gameRow", "Row of the picked game in Upcoming (0 = none)",
     'IF(Compare!$C$6="",0,IFERROR(MATCH(Compare!$C$6,Upcoming[label],0),0))', 0),
    ("pickA", "Team A (home team of the game, or manual A)",
     'IF(manualOn,Compare!$C$7,IF(gameRow>0,INDEX(Upcoming[home],gameRow),""))', ""),
    ("pickB", "Team B (away team of the game, or manual B)",
     'IF(manualOn,Compare!$G$7,IF(gameRow>0,INDEX(Upcoming[away],gameRow),""))', ""),
    ("venueA", "Venue of team A in this matchup (Unknown = two teams picked, home box empty)",
     'IF(manualOn,IF(Compare!$C$8="Team A","Home",IF(Compare!$C$8="Team B","Away",IF(Compare!$C$8="Neutral site","Neutral","Unknown"))),'
     'IF(gameRow=0,"",IF(INDEX(Upcoming[neutral],gameRow)=1,"Neutral","Home")))', ""),
    ("gamesListed", "Upcoming games are loaded", "COUNT(Upcoming[season])>0", False),
    ("pointsLoaded", "Points tables loaded (of 3)",
     "(COUNT(TeamGames[season])>0)+(COUNT(TeamSeason[season])>0)+(COUNT(TopPlayersVsOpp[rank])>0)", 0),
    ("dataReady", "All points tables are loaded", "pointsLoaded=3", False),
    ("pickOK", "Data loaded and two different teams chosen", 'AND(dataReady,pickA<>"",pickB<>"",pickA<>pickB)', False),
    ("curSeason", "Latest season", "IF(dataReady,MAX(TeamGames[season]),0)", 0),
    ("curWeek", "Latest week of the latest season",
     "IF(dataReady,SUMPRODUCT(MAX((TeamGames[season]=curSeason)*TeamGames[week])),0)", 0),
    ("firstSeason", "First season", "IF(dataReady,MIN(TeamGames[season]),0)", 0),
    ("meetings", "Meetings on file", "IF(pickOK,COUNTIFS(TeamGames[team],pickA,TeamGames[opponent],pickB),0)", 0),
    ("noScore", "Meetings without a final score",
     'IF(pickOK,meetings-COUNTIFS(TeamGames[team],pickA,TeamGames[opponent],pickB,TeamGames[points_for],">=0"),0)', 0),
    ("bothSeason", "Latest season with a TeamSeason row for both teams and the league",
     f"MAX($O${L_FIRST}:$O${L_FIRST + SEASON_ROWS - 1})", 0),
    ("rowA", "TeamSeason row of team A in that season (0 = none)",
     "IF(bothSeason=0,0,IFERROR(MATCH(1,INDEX((TeamSeason[season]=bothSeason)*(TeamSeason[team]=pickA),0),0),0))", 0),
    ("rowB", "TeamSeason row of team B in that season",
     "IF(bothSeason=0,0,IFERROR(MATCH(1,INDEX((TeamSeason[season]=bothSeason)*(TeamSeason[team]=pickB),0),0),0))", 0),
    ("rowL", "TeamSeason row of the league in that season",
     'IF(bothSeason=0,0,IFERROR(MATCH(1,INDEX((TeamSeason[season]=bothSeason)*(TeamSeason[team]="LEAGUE"),0),0),0))', 0),
)

NO_DATA = "No data yet: click Data > Refresh All and wait (about 2 minutes the first time), then pick a game."
STATUS = (
    'IF(NOT(dataReady),IF(pointsLoaded>0,"Some tables are not loaded: click Data > Refresh All and wait until it has finished.",'
    'IF(gamesListed,"The points tables are not loaded. If a refresh is running, wait. If Excel showed an error, click Data > Refresh All '
    'again. If nothing changes, the tables are empty at the source.",'
    f'"{NO_DATA}")),'
    'IF(AND(Compare!$C$7<>"",Compare!$G$7=""),"Team A is filled but Team B is empty: pick Team B, or clear Team A to use the game.",'
    'IF(AND(Compare!$C$7="",Compare!$G$7<>""),"Team B is filled but Team A is empty: pick Team A, or clear Team B to use the game.",'
    'IF(AND(NOT(manualOn),Compare!$C$6<>"",gameRow=0),"The picked game is no longer in the list of upcoming games: pick a game '
    'again, or pick two teams.",'
    'IF(OR(pickA="",pickB=""),IF(gamesListed,"Pick an upcoming game, or two teams.","No upcoming games on file: pick two teams."),'
    'IF(pickA=pickB,"Pick two different teams.",'
    '"Data through "&curSeason&" week "&curWeek&". Orange = fewer than 5 games (2 for players, 3 for head-to-head rows). '
    'Green = better team in the row."))))))'
)


class Grid:
    """The cells of one sheet, written in any order."""

    def __init__(self, add_string: Callable[[str], int]) -> None:
        self._add = add_string
        self._cells: dict[tuple[int, int], str] = {}
        self._heights: dict[int, float] = {}
        self.formulas = 0

    def _put(self, col: int, row: int, style: int, rest: str) -> None:
        if (row, col) in self._cells:
            raise ValueError(f"cell {col_letter(col)}{row} is written twice")
        self._cells[row, col] = f'<c r="{col_letter(col)}{row}"' + (f' s="{style}"' if style else "") + rest

    def height(self, row: int, points: float) -> None:
        self._heights[row] = points

    def blank(self, col: int, row: int, style: int) -> None:
        self._put(col, row, style, "/>")

    def text(self, col: int, row: int, style: int, text: str) -> None:
        if text:
            self._put(col, row, style, f' t="s"><v>{self._add(text)}</v></c>')
        else:
            self.blank(col, row, style)

    def number(self, col: int, row: int, style: int, value: int) -> None:
        self._put(col, row, style, f"><v>{value}</v></c>")

    def formula(self, col: int, row: int, style: int, formula: str, before: object = "") -> None:
        """``before``: the value the formula has before the first refresh, stored as Excel stores a result."""
        if isinstance(before, bool):
            kind, value = ' t="b"', str(int(before))
        elif isinstance(before, int):
            kind, value = "", str(before)
        elif before == NA:
            kind, value = ' t="e"', NA
        else:
            kind, value = ' t="str"', escape(str(before))
        self.formulas += 1
        self._put(col, row, style, f"{kind}><f>{escape(formula)}</f><v>{value}</v></c>")

    def xml(self) -> str:
        rows: dict[int, list[str]] = {}
        for row, col in sorted(self._cells):
            rows.setdefault(row, []).append(self._cells[row, col])
        for row in self._heights:
            rows.setdefault(row, [])
        out = []
        for row in sorted(rows):
            ht = f' ht="{self._heights[row]:g}" customHeight="1"' if row in self._heights else ""
            out.append(f'<row r="{row}"{ht}>{"".join(rows[row])}</row>')
        return f'<sheetData>{"".join(out)}</sheetData>'


B, C, D, E, F, G, H, I, J = range(2, 11)        # the columns of Compare
SIDES = ((C, "pickA"), (G, "pickB"))            # first column of each team's half


def _if_ok(formula: str, otherwise: str = '""') -> str:
    return f"IF(pickOK,{formula},{otherwise})"


def _record(criteria: str) -> str:
    """W-L-T of the TeamGames rows that match. A game without a final score has no result and does not count."""
    return '&"-"&'.join(f'COUNTIFS({criteria},TeamGames[result],"{r}")' for r in "WLT")


def _columns(widths) -> str:
    return "<cols>" + "".join(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>' for i, w in widths) + "</cols>"


class Built(NamedTuple):
    """The parts of the package this module writes; the package writer adds names, content types and relationships."""

    compare: str                                # worksheet XML; needs relationship rId1 to the drawing
    lists: str                                  # worksheet XML
    drawing: str                                # needs relationship rId1 to the chart
    chart: str
    names: dict[str, str]                       # defined names and what they refer to
    formulas: int


def build(add_string: Callable[[str], int], picks: Picks = Picks()) -> Built:
    """Both sheets. ``add_string`` gives the shared-string index of a text. The published file has no ``picks``."""
    compare, formulas = _compare(add_string, picks)
    lists, more, names = _lists(add_string)
    return Built(compare, lists, DRAWING, chart_xml(), names, formulas + more)


# ---------------------------------------------------------------- Compare
def _compare(add_string, picks: Picks) -> tuple[str, int]:
    g = Grid(add_string)
    merged: list[str] = []
    rules: list[tuple[str, list[tuple[int, str]]]] = []         # (range, [(dxf, formula)])

    def merge(first: int, last: int, row: int, style: int) -> None:
        """Merge the cells first..last of a row; the first one is written by the caller."""
        merged.append(f"{col_letter(first)}{row}:{col_letter(last)}{row}")
        for col in range(first + 1, last + 1):
            g.blank(col, row, style)

    def across(row: int, style: int, formulas: tuple[tuple[str, str], tuple[str, str]]) -> None:
        """One formula over each team's four columns."""
        for (col, _), (formula, before) in zip(SIDES, formulas):
            g.formula(col, row, style, formula, before)
            merge(col, col + 3, row, style)

    def rule(cols: int | str, first: int, last: int, *tests: tuple[int, str]) -> None:
        a, b = (col_letter(cols),) * 2 if isinstance(cols, int) else cols.split(":")
        rules.append((f"{a}{first}:{b}{last}", list(tests)))

    def better(pairs, first: int, last: int, sign: str) -> None:
        """Green for the better of two cells in a row."""
        for one, two in pairs:
            for x, y in ((one, two), (two, one)):
                a, b = f"{col_letter(x)}{first}", f"{col_letter(y)}{first}"
                rule(x, first, last, (GREEN, f"AND(ISNUMBER({a}),ISNUMBER({b}),{a}{sign}{b})"))

    def few(cols, first: int, last: int, limit: int) -> None:
        for col in cols:
            a = f"{col_letter(col)}{first}"
            rule(col, first, last, (ORANGE, f"AND(ISNUMBER({a}),{a}<{limit})"))

    def heads(row: int, texts, first_col: int = C) -> None:
        g.height(row, 32)
        for col, text in enumerate(texts, start=first_col):
            if isinstance(text, tuple):
                g.formula(col, row, HEAD, *text)
            else:
                g.text(col, row, HEAD, text)

    # Title and pickers
    g.height(1, 6)
    g.height(2, 24)
    g.text(B, 2, TITLE, "NFL matchup: Team A v Team B")
    g.text(B, 3, NOTE, "Average fantasy points per game in FF_ESPN_League: one league's own scoring, not ESPN's standard scoring. "
                       "Yellow cells are the pickers.")
    g.text(B, 4, NOTE, "Offense = QB + RB + WR + TE + K. D/ST = the team's defense and special teams. "
                       "Allowed = what the opponent's offense, or its D/ST, scored against the team.")
    g.text(B, 5, NOTE, "Data: nflverse (https://github.com/nflverse), CC BY 4.0, modified (scored for fantasy leagues).")
    g.text(B, R_GAME, BOLD, "Upcoming game (drop-down)")
    g.text(B, R_TEAMS, BOLD, "Or pick any two teams (both filled = overrides the game)")
    g.text(B, R_HOME, BOLD, "Who is at home in a manual pick (optional)")
    for col, row, value in ((C, R_GAME, picks.game), (C, R_TEAMS, picks.team_a), (G, R_TEAMS, picks.team_b), (C, R_HOME, picks.home)):
        g.text(col, row, PICKER, value)
        merge(col, col + 3, row, PICKER)
    # The schedule's dates and times can still change, and those of week 18 are placeholders until the league sets them.
    g.formula(G, R_GAME, NOTE,
              'IF(gameRow>0,"Week "&INDEX(Upcoming[week],gameRow)&IF(INDEX(Upcoming[game_date],gameRow)="",", no date listed yet",'
              '", listed for "&INDEX(Upcoming[game_date],gameRow)&IF(INDEX(Upcoming[game_time],gameRow)="","",'
              '" "&INDEX(Upcoming[game_time],gameRow)&" ET")&"; may change"),"")')
    g.text(G, R_HOME, NOTE, "Clear both team boxes to go back to the game.")
    names = (("pickA", ""), ("pickB", ""))
    across(R_NAMES, TEAM, names)
    across(R_VENUE, CENTER, tuple(
        (f'IF(venueA="Home","{x}",IF(venueA="Away","{y}",IF(venueA="Neutral","NEUTRAL SITE",IF(venueA="Unknown","HOME TEAM NOT SET",""))))', "")
        for x, y in (("HOME", "AWAY"), ("AWAY", "HOME"))))
    g.formula(B, R_STATUS, NOTE, STATUS, NO_DATA)

    # Block A: groups of games, then seasons
    scored = ("Games", "Offense scored", "Offense allowed", "D/ST scored")
    metrics = ("ff_off", "ffa_off", "ff_dst")
    g.text(B, R_A, BOLD, "A. Team totals: fantasy points per game")
    across(R_A + 1, TEAM, names)
    heads(R_A + 2, scored * 2)
    g.text(B, R_A + 3, BOLD, "Record W-L-T (all games on file, incl. playoffs)")
    across(R_A + 3, CENTER, tuple((_if_ok(_record(f"TeamGames[team],{team}")), "") for _, team in SIDES))
    for i, group in enumerate(GROUPS):
        row, lrow = R_GROUPS + i, L_FIRST + i
        g.formula(B, row, BOLD, f"Lists!$C${lrow}", group[0] if isinstance(group[0], str) else group[0][1])
        for (col, team), cut in zip(SIDES, ("AA", "AB")):
            criteria = (f'TeamGames[team],{team},TeamGames[venue],Lists!$D${lrow},TeamGames[team_game_no],">"&Lists!${cut}${lrow},'
                        f'TeamGames[season],">="&Lists!$F${lrow},TeamGames[season],"<="&Lists!$G${lrow}')
            g.formula(col, row, COUNT, _if_ok(f"COUNTIFS({criteria})"))
            for k, metric in enumerate(metrics, start=1):
                g.formula(col + k, row, AVERAGE,
                          _if_ok(f'IF({col_letter(col)}{row}=0,"-",AVERAGEIFS(TeamGames[{metric}],{criteria}))'))
    g.text(B, R_GROUPS + len(GROUPS), NOTE, "Boxed Home/Away row = the venue of this game. 'Last N' = the last N games played, "
                                            "incl. playoffs, across seasons. D/ST averages here can mix seasons before and since 2025.")
    g.text(B, R_SEASON_HEAD, BOLD, "Season by season (all games in the season, incl. playoffs)")
    across(R_SEASON_HEAD + 1, TEAM, names)
    heads(R_SEASON_HEAD + 2, scored * 2)
    for i in range(SEASON_ROWS):
        row = R_SEASONS + i
        first = f"MAX(firstSeason,curSeason-{SEASON_ROWS - 1})"             # a longer window shows its latest seasons
        g.formula(B, row, SEASON, _if_ok(first if i == 0 else f'IF($B{row - 1}="","",IF($B{row - 1}+1>curSeason,"",$B{row - 1}+1))'))
        for col, team in SIDES:
            criteria = f"TeamGames[team],{team},TeamGames[season],$B{row}"
            games = f"{col_letter(col)}{row}"
            g.formula(col, row, COUNT, f'IF($B{row}="","",COUNTIFS({criteria}))')
            for k, metric in enumerate(metrics, start=1):
                g.formula(col + k, row, AVERAGE,
                          f'IF({games}="","",IF({games}=0,"-",AVERAGEIFS(TeamGames[{metric}],{criteria})))')
    g.text(B, R_KICKOFF, NOTE, "The 2025 kickoff rule raised D/ST points by about half: do not compare D/ST points from before 2025 "
                               "with those since 2025.")
    last = R_GROUPS + len(GROUPS) - 1
    for first, end in ((R_GROUPS, last), (R_SEASONS, R_SEASONS + SEASON_ROWS - 1)):
        better(((D, H), (F, J)), first, end, ">")
        better(((E, I),), first, end, "<")
        few((C, G), first, end, 5)
    for row, a_at in ((R_GROUPS + 1, "Home"), (R_GROUPS + 2, "Away")):
        rule("B:F", row, row, (BOX, f'venueA="{a_at}"'))
        rule("G:J", row, row, (BOX, 'venueA="%s"' % {"Home": "Away", "Away": "Home"}[a_at]))

    # Block B: head to head
    g.formula(B, R_B, BOLD, 'IF(dataReady,"B. Head to head since "&firstSeason,"B. Head to head")', "B. Head to head")
    g.blank(B, R_B + 1, HEAD)
    heads(R_B + 1, ["Meetings"] + [(_if_ok(f'{pick}&" {what}"', f'"{side} {what}"'), f"{side} {what}") for side, pick, what in (
        ("A", "pickA", "W-L-T"), ("A", "pickA", "real points"), ("B", "pickB", "real points"), ("A", "pickA", "offense"),
        ("B", "pickB", "offense"), ("A", "pickA", "D/ST"), ("B", "pickB", "D/ST"))])
    pair = "TeamGames[team],pickA,TeamGames[opponent],pickB"
    for i, (label, venue) in enumerate((("", "*"), (" at home", "Home"), (" away", "Away"), (" at a neutral site", "Neutral"))):
        row = R_SUMMARY + i
        if label:
            g.formula(B, row, BOLD, _if_ok(f'pickA&"{label}"', f'"A{label}"'), f"A{label}")
        else:
            g.text(B, row, BOLD, "All meetings")
        criteria = f'{pair},TeamGames[venue],"{venue}"'
        final = f'{criteria},TeamGames[points_for],">=0"'                   # only meetings with a final score
        g.formula(C, row, COUNT, _if_ok(f"COUNTIFS({criteria})"))
        g.formula(D, row, CENTER, _if_ok(_record(criteria)))
        for col, metric in ((E, "points_for"), (F, "points_against")):
            g.formula(col, row, AVERAGE, _if_ok(f'IF(COUNTIFS({final})=0,"-",AVERAGEIFS(TeamGames[{metric}],{final}))'))
        for col, metric in ((G, "ff_off"), (H, "ffa_off"), (I, "ff_dst"), (J, "ffa_dst")):
            g.formula(col, row, AVERAGE, _if_ok(f'IF($C{row}=0,"-",AVERAGEIFS(TeamGames[{metric}],{criteria}))'))
    g.formula(B, R_MEETING_NOTE, NOTE, _if_ok(
        'IF(meetings=0,"No meetings on file ("&firstSeason&" to now).",IF(meetings<3,"Only "&meetings&" meeting(s) on file: '
        'a very small sample.",meetings&" meetings on file, newest first below."))'))
    g.formula(B, R_MEETING_NOTE + 1, NOTE, _if_ok(
        'IF(noScore=0,"",noScore&" meeting(s) without a final score yet: not counted in W-L-T and average real points. '
        'The D/ST points of such a game are not complete.")'))
    end = R_SUMMARY + 3
    few((C,), R_SUMMARY, end, 3)
    better(((E, F), (G, H), (I, J)), R_SUMMARY, end, ">")

    g.text(B, R_MEETING_HEAD, HEAD, "Date and round")
    heads(R_MEETING_HEAD, [(_if_ok(f, f'"{before}"'), before) for f, before in (
        ('pickA&" at"', "A at"), ('pickA&" result"', "A result"), ('"Score "&pickA&"-"&pickB', "Score A-B"),
        ('"Margin for "&pickA', "Margin (A)"), ('pickA&" offense"', "A offense"), ('pickA&" D/ST"', "A D/ST"),
        ('pickB&" offense"', "B offense"), ('pickB&" D/ST"', "B D/ST"))])
    for i in range(MEETING_ROWS):
        row, at = R_MEETINGS + i, f"Lists!$R{L_FIRST + i}"

        def cell(col: int, style: int, formula: str) -> None:
            g.formula(col, row, style, f'IF({at}="","",{formula})')

        def value(name: str) -> str:
            return f"INDEX(TeamGames[{name}],{at})"

        def final(formula: str, otherwise: str) -> str:
            return f'IF({value("points_for")}="","{otherwise}",{formula})'

        kind = value("game_type")
        played = f'IF({kind}="REG","Week "&{value("week")},' + "".join(f'IF({kind}="{code}","{name}",' for code, name in ROUNDS) + kind + ")" * (len(ROUNDS) + 1)
        cell(B, BOLD, f'{value("game_date")}&"   "&{played}')
        cell(C, CENTER, value("venue"))
        cell(D, CENTER, final(value("result"), NO_SCORE))
        cell(E, CENTER, final(f'{value("points_for")}&"-"&{value("points_against")}', NO_SCORE))
        cell(F, COUNT, final(f'{value("points_for")}-{value("points_against")}', "-"))
        for col, name in ((G, "ff_off"), (H, "ff_dst"), (I, "ffa_off"), (J, "ffa_dst")):
            cell(col, AVERAGE, value(name))
    rule(D, R_MEETINGS, R_MORE - 1, (GREEN, f'D{R_MEETINGS}="W"'))
    g.formula(B, R_MORE, NOTE, f'IF(meetings>{MEETING_ROWS},(meetings-{MEETING_ROWS})&" older meeting(s) not shown: the list has '
                               f'room for the latest {MEETING_ROWS}. The averages above count them all.","")')

    # Block C: offense against defense by position
    c_head = "offense v defense by position (regular season, per game)"
    g.formula(B, R_C, BOLD, _if_ok(
        f'IF(bothSeason=0,"C. No season on file in which both teams have a regular-season game",IF(bothSeason<curSeason,'
        f'"C. Season "&bothSeason&", the latest one with games of both teams: {c_head}","C. Season "&bothSeason&": {c_head}"))',
        f'"C. Latest season: {c_head}"'), f"C. Latest season: {c_head}")
    across(R_C + 1, TEAM, tuple((_if_ok(f'{x}&" offense v "&{y}&" defense"', f'"{a} offense v {b} defense"'), f"{a} offense v {b} defense")
                                for x, y, a, b in (("pickA", "pickB", "A", "B"), ("pickB", "pickA", "B", "A"))))
    halves = []
    for own, other, a, b in (("pickA", "pickB", "A", "B"), ("pickB", "pickA", "B", "A")):
        halves += [(_if_ok(f'{own}&" scores"', f'"{a} scores"'), f"{a} scores"), (_if_ok(f'{other}&" allows"', f'"{b} allows"'), f"{b} allows"),
                   "League avg", (_if_ok(f'{other}&" rank (1 = allows the most)"', f'"{b} rank (1 = allows the most)"'),
                                  f"{b} rank (1 = allows the most)")]
    heads(R_C + 2, halves)
    g.height(R_C + 2, 47)                                                   # three lines
    g.formula(B, R_C + 3, BOLD, 'IF(bothSeason=0,"Games played","Games played in "&bothSeason)', "Games played")

    def season_value(col: int, row: int, style: int, name: str, line: str) -> None:
        g.formula(col, row, style, _if_ok(f'IF({line}=0,"",INDEX(TeamSeason[{name}],{line}))'))

    season_value(C, R_C + 3, COUNT, "games", "rowA")
    season_value(G, R_C + 3, COUNT, "games", "rowB")

    def team_average(col: int, row: int, metric: str, team: str) -> None:
        """From the games, as in block A: TeamSeason holds averages rounded to 0.01, and rounding those again can show another tenth."""
        criteria = f'TeamGames[team],{team},TeamGames[season],bothSeason,TeamGames[season_type],"REG"'
        g.formula(col, row, AVERAGE, _if_ok(
            f'IF(bothSeason=0,"",IF(COUNTIFS({criteria})=0,"-",AVERAGEIFS(TeamGames[{metric}],{criteria})))'))

    for i, (label, bucket) in enumerate(POSITION_ROWS):
        row = R_POSITIONS + i
        g.text(B, row, BOLD, label)
        for col, own, own_row, other, other_row in ((C, "pickA", "rowA", "pickB", "rowB"), (G, "pickB", "rowB", "pickA", "rowA")):
            if bucket in ("off", "dst"):                                    # the two rows that block A shows too
                team_average(col, row, f"ff_{bucket}", own)
                team_average(col + 1, row, f"ffa_{bucket}", other)
            else:
                season_value(col, row, AVERAGE, f"ff_{bucket}_avg", own_row)
                season_value(col + 1, row, AVERAGE, f"ffa_{bucket}_avg", other_row)
            season_value(col + 2, row, AVERAGE, f"ff_{bucket}_avg", "rowL")
            season_value(col + 3, row, COUNT, f"ffa_{bucket}_rank", other_row)
    end = R_POSITIONS + len(POSITION_ROWS) - 1
    g.text(B, end + 1, NOTE, "Green 'allows' = the defense gives up more than the league average (good for the other side). "
                             "Rank 1 = allows the most of 32 teams: 1 to 8 green, 25 to 32 red (the stingiest).")
    for allows, league, rank in ((D, E, F), (H, I, J)):
        a, b, r = (f"{col_letter(x)}{R_POSITIONS}" for x in (allows, league, rank))
        rule(allows, R_POSITIONS, end, (GREEN, f"AND(ISNUMBER({a}),ISNUMBER({b}),{a}>{b})"))
        rule(rank, R_POSITIONS, end, (GREEN, f"AND(ISNUMBER({r}),{r}<=8)"), (RED, f"AND(ISNUMBER({r}),{r}>=25)"))

    # Block D: players
    d_head = "D. Players in these meetings (optional): top 3 per position by total FF_ESPN_League points"
    g.formula(B, R_D, BOLD, f'IF(dataReady,"{d_head}, "&firstSeason&" to now","{d_head}")', d_head)
    across(R_D + 1, TEAM, tuple((_if_ok(f'{x}&" players (on "&{x}&", v "&{y}&")"', f'"Team {a} players"'), f"Team {a} players")
                                for x, y, a in (("pickA", "pickB", "A"), ("pickB", "pickA", "B"))))
    g.height(R_D + 2, 32)
    g.blank(B, R_D + 2, HEAD)
    rows = [(p, n) for p in PLAYER_POSITIONS for n in range(1, PLAYERS_SHOWN + 1)]
    for col, line in ((C, "U"), (G, "W")):
        g.text(col, R_D + 2, HEAD, "Player")
        merge(col, col + 1, R_D + 2, HEAD)
        g.text(col + 2, R_D + 2, HEAD, "Games")
        g.text(col + 3, R_D + 2, HEAD, "Avg per game")
        for i in range(len(rows)):
            row, at = R_PLAYERS + i, f"Lists!${line}{L_FIRST + i}"
            for c, style, name in ((col, BOLD, "player_display_name"), (col + 2, COUNT, "games"), (col + 3, AVERAGE, "ff_avg")):
                g.formula(c, row, style, f'IF({at}="","",INDEX(TopPlayersVsOpp[{name}],{at}))')
            merge(col, col + 1, row, BOLD)
    for i, (position, n) in enumerate(rows):
        g.text(B, R_PLAYERS + i, BOLD, f"{position} #{n}")
    end = R_PLAYERS + len(rows) - 1
    few((E, I), R_PLAYERS, end, 2)
    g.text(B, end + 1, NOTE, "Ranked by total points over all their games between these two teams. "
                             "A player appears under the team he played for in those games.")

    formats, priority = [], 0
    for sqref, tests in rules:
        body = ""
        for dxf, formula in tests:
            priority += 1
            body += f'<cfRule type="expression" dxfId="{dxf}" priority="{priority}"><formula>{escape(formula)}</formula></cfRule>'
        formats.append(f'<conditionalFormatting sqref="{sqref}">{body}</conditionalFormatting>')
    validations = [_list_validation(*v) for v in (
        (f"C{R_GAME}", "UpcomingLabels", "Upcoming game", "Pick a game. This sets both teams and who is at home."),
        (f"C{R_TEAMS}", "TeamList", "Team A", "Pick a team (optional)"),
        (f"G{R_TEAMS}", "TeamList", "Team B", "Pick a team (optional)"),
        (f"C{R_HOME}", "HomeChoices", "Home team", "Optional"))]
    widths = zip(range(1, 11), (2, 50, 12.7, 12.7, 11, 11, 12.7, 12.7, 11, 11))
    xml = (f'{XML_DECL}<worksheet xmlns="{NS_MAIN}" xmlns:r="{NS_REL}"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
           f'<sheetViews><sheetView showGridLines="0" tabSelected="1" workbookViewId="0"><pane ySplit="{R_STATUS}" '
           f'topLeftCell="A{R_STATUS + 1}" activePane="bottomLeft" state="frozen"/><selection pane="bottomLeft" activeCell="C{R_GAME}" '
           f'sqref="C{R_GAME}"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="15"/>{_columns(widths)}{g.xml()}'
           f'<mergeCells count="{len(merged)}">{"".join(f"""<mergeCell ref="{m}"/>""" for m in merged)}</mergeCells>'
           f'{"".join(formats)}<dataValidations count="{len(validations)}">{"".join(validations)}</dataValidations>'
           f'{MARGINS}<pageSetup orientation="landscape" fitToHeight="0"/><drawing r:id="rId1"/></worksheet>')
    return xml, g.formulas


MARGINS = '<pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75" header="0.3" footer="0.3"/>'


def _list_validation(cell: str, source: str, title: str, prompt: str) -> str:
    # allowBlank="0": with "1", Excel accepts any entry while the list holds an empty cell (before the first refresh).
    return (f'<dataValidation type="list" allowBlank="0" showInputMessage="1" showErrorMessage="1" errorTitle="Not on the list" '
            f'error="Please pick a value from the drop-down list." promptTitle="{title}" prompt="{prompt}" sqref="{cell}">'
            f"<formula1>{source}</formula1></dataValidation>")


# ---------------------------------------------------------------- Lists
def _lists(add_string) -> tuple[str, int, dict[str, str]]:
    g = Grid(add_string)
    col = {name: i for i, name in ((i, col_letter(i)) for i in range(1, 29))}
    g.text(1, 1, NOTE, "Helper sheet for Compare: the lists behind the drop-downs, and lookups. There is nothing to fill in or change here.")
    for letter, text in (("A", "Teams"), ("C", "Group of games"), ("D", "Venue"), ("E", f"Last N games ({ALL} = all)"), ("F", "From season"),
                         ("G", "To season"), ("I", "Lookup"), ("J", "Value"), ("L", "Season"), ("O", "Block C data"), ("P", "Meeting #"),
                         ("Q", "game no (A)"), ("R", "row in TeamGames"), ("T", "key A"), ("U", "match A"), ("V", "key B"), ("W", "match B"),
                         ("Z", "Who is at home"), ("AA", "after game no (A)"), ("AB", "after game no (B)")):
        g.text(col[letter], 2, LIST_HEAD, text)
    for letter, team, name in (("M", "pickA", "Team A"), ("N", "pickB", "Team B")):        # the names of the chart's two lines
        g.formula(col[letter], 2, LIST_HEAD, f'IF({team}="","{name}",{team})', name)

    for i, team in enumerate(TEAMS):
        g.text(1, L_FIRST + i, GENERAL, team)
    for i, choice in enumerate(HOME_CHOICES):
        g.text(col["Z"], L_FIRST + i, GENERAL, choice)
    for i, (label, venue, *limits) in enumerate(GROUPS):
        row = L_FIRST + i
        if isinstance(label, tuple):
            g.formula(col["C"], row, GENERAL, *label)
        else:
            g.text(col["C"], row, GENERAL, label)
        g.text(col["D"], row, GENERAL, venue)
        for letter, limit in zip("EFG", limits):
            if isinstance(limit, tuple):
                g.formula(col[letter], row, GENERAL, *limit)
            else:
                g.number(col[letter], row, GENERAL, limit)
        # The last N games are those after the (N+1)th latest game number. A team with fewer games has no such number.
        for letter, team in (("AA", "pickA"), ("AB", "pickB")):
            g.formula(col[letter], row, GENERAL, _if_ok(
                f"IF($E{row}>={ALL},0,IFERROR(SUMPRODUCT(LARGE((TeamGames[team]={team})*TeamGames[team_game_no],$E{row}+1)),0))", "0"), 0)
    names = {}
    for i, (name, label, formula, before) in enumerate(HELPERS):
        row = L_FIRST + i
        g.text(col["I"], row, GENERAL, label)
        g.formula(col["J"], row, GENERAL, formula, before)
        names[name] = f"Lists!$J${row}"
    for i in range(SEASON_ROWS):
        row, src = L_FIRST + i, R_SEASONS + i
        g.formula(col["L"], row, GENERAL, f'IF(Compare!$B{src}="","",Compare!$B{src}&"")')
        for letter, metric in (("M", "D"), ("N", "H")):                     # offense scored
            g.formula(col[letter], row, GENERAL, f"IF(ISNUMBER(Compare!${metric}{src}),Compare!${metric}{src},NA())", NA)
        there = ",".join(f"COUNTIFS(TeamSeason[season],Compare!$B{src},TeamSeason[team],{t})>0" for t in ("pickA", "pickB", '"LEAGUE"'))
        g.formula(col["O"], row, GENERAL, f'IF(Compare!$B{src}="",0,IF(AND({there}),Compare!$B{src},0))', 0)
    for i in range(MEETING_ROWS):
        row = L_FIRST + i
        g.number(col["P"], row, GENERAL, i + 1)
        g.formula(col["Q"], row, GENERAL, f'IF($P{row}>meetings,"",SUMPRODUCT(LARGE((TeamGames[team]=pickA)*(TeamGames[opponent]=pickB)*'
                                          f"TeamGames[team_game_no],$P{row})))")
        g.formula(col["R"], row, GENERAL, f'IF($Q{row}="","",MATCH(1,INDEX((TeamGames[team]=pickA)*(TeamGames[team_game_no]=$Q{row}),0),0))')
    ranks = [(p, n) for p in PLAYER_POSITIONS for n in range(1, PLAYERS_SHOWN + 1)]
    for i, (position, n) in enumerate(ranks):
        row = L_FIRST + i
        for key, match, own, other in (("T", "U", "pickA", "pickB"), ("V", "W", "pickB", "pickA")):
            g.formula(col[key], row, GENERAL, _if_ok(f'{own}&"|"&{other}&"|{position}|{n}"'))
            g.formula(col[match], row, GENERAL, f'IF(${key}{row}="","",IFERROR(MATCH(${key}{row},TopPlayersVsOpp[key],0),""))')

    names |= {"TeamList": f"Lists!$A${L_FIRST}:$A${L_FIRST + len(TEAMS) - 1}",
              "HomeChoices": f"Lists!$Z${L_FIRST}:$Z${L_FIRST + len(HOME_CHOICES) - 1}",
              "UpcomingLabels": "Upcoming[label]"}
    widths = {"A": 8, "C": 50, "D": 10, "E": 24, "F": 12, "G": 10, "I": 62, "J": 14, "L": 10, "M": 14, "N": 14, "O": 14, "P": 11, "Q": 14,
              "R": 18, "T": 18, "U": 10, "V": 18, "W": 10, "Z": 18, "AA": 18, "AB": 18}
    xml = (f'{XML_DECL}<worksheet xmlns="{NS_MAIN}"><sheetViews><sheetView workbookViewId="0"/></sheetViews><sheetFormatPr defaultRowHeight="15"/>'
           f"{_columns((col[k], w) for k, w in widths.items())}{g.xml()}{MARGINS}</worksheet>")
    return xml, g.formulas, names


# ---------------------------------------------------------------- the chart
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_C = "http://schemas.openxmlformats.org/drawingml/2006/chart"
NS_XDR = "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"

DRAWING = (
    f'{XML_DECL}<xdr:wsDr xmlns:xdr="{NS_XDR}" xmlns:a="{NS_A}"><xdr:twoCellAnchor>'
    f'<xdr:from><xdr:col>1</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>{R_CHART - 1}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>'
    f'<xdr:to><xdr:col>10</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>{R_CHART - 1 + CHART_ROWS}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>'
    '<xdr:graphicFrame macro=""><xdr:nvGraphicFramePr><xdr:cNvPr id="2" name="Chart 1"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr>'
    '<xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>'
    f'<a:graphic><a:graphicData uri="{NS_C}"><c:chart xmlns:c="{NS_C}" xmlns:r="{NS_REL}" r:id="rId1"/></a:graphicData></a:graphic>'
    '</xdr:graphicFrame><xdr:clientData/></xdr:twoCellAnchor></xdr:wsDr>')


def chart_xml() -> str:
    # dispBlanksAs "span": with "gap", LibreOffice draws an #N/A as zero. Excel leaves the point out either way.
    first, last = L_FIRST, L_FIRST + SEASON_ROWS - 1
    series = ""
    for k, (letter, color) in enumerate((("M", "1F4E79"), ("N", "C55A11"))):
        fill = f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
        series += (
            f'<c:ser><c:idx val="{k}"/><c:order val="{k}"/><c:tx><c:strRef><c:f>Lists!${letter}${L_FIRST - 1}</c:f></c:strRef></c:tx>'
            f'<c:spPr><a:ln w="28575" cap="rnd">{fill}<a:round/></a:ln></c:spPr>'
            f'<c:marker><c:symbol val="circle"/><c:size val="6"/><c:spPr>{fill}</c:spPr></c:marker>'
            f'<c:cat><c:strRef><c:f>Lists!$L${first}:$L${last}</c:f></c:strRef></c:cat>'
            f'<c:val><c:numRef><c:f>Lists!${letter}${first}:${letter}${last}</c:f></c:numRef></c:val><c:smooth val="0"/></c:ser>')

    def axis(kind: str, own: str, other: str, side: str, grid: str, number: str, tail: str) -> str:
        return (f'<c:{kind}><c:axId val="{own}"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="0"/><c:axPos val="{side}"/>'
                f'{grid}<c:numFmt formatCode="{number}" sourceLinked="0"/><c:majorTickMark val="out"/><c:minorTickMark val="none"/>'
                f'<c:tickLblPos val="nextTo"/><c:crossAx val="{other}"/><c:crosses val="autoZero"/>{tail}</c:{kind}>')

    x, y = "50010001", "50010002"
    return (
        f'{XML_DECL}<c:chartSpace xmlns:c="{NS_C}" xmlns:a="{NS_A}" xmlns:r="{NS_REL}"><c:date1904 val="0"/><c:roundedCorners val="0"/><c:chart>'
        '<c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr/></a:pPr><a:r><a:rPr lang="en-US"/>'
        '<a:t>Offense points scored per game, by season</a:t></a:r></a:p></c:rich></c:tx><c:overlay val="0"/></c:title>'
        '<c:autoTitleDeleted val="0"/><c:plotArea><c:layout/><c:lineChart><c:grouping val="standard"/><c:varyColors val="0"/>'
        f'{series}<c:marker val="1"/><c:axId val="{x}"/><c:axId val="{y}"/></c:lineChart>'
        + axis("catAx", x, y, "b", "", "General", '<c:auto val="1"/><c:lblAlgn val="ctr"/><c:lblOffset val="100"/><c:noMultiLvlLbl val="0"/>')
        + axis("valAx", y, x, "l", "<c:majorGridlines/>", "0", '<c:crossBetween val="between"/>')
        + '</c:plotArea><c:legend><c:legendPos val="b"/><c:overlay val="0"/></c:legend><c:plotVisOnly val="1"/><c:dispBlanksAs val="span"/>'
        "</c:chart></c:chartSpace>")


# ---------------------------------------------------------------- styles of the whole workbook
def styles_xml() -> str:
    """``xl/styles.xml``. The cell styles 0 and 1 are those of tables version 1; the rest belong to Compare and Lists."""
    def font(size: int, bold: bool = False, italic: bool = False, color: str = "") -> str:
        return (f'<font>{"<b/>" if bold else ""}{"<i/>" if italic else ""}<sz val="{size}"/>'
                f'{f"""<color rgb="{color}"/>""" if color else ""}<name val="Calibri"/><family val="2"/></font>')

    fonts = [font(11), font(14, bold=True), font(11, bold=True), font(18, bold=True, color="FF1F4E79"), font(10, italic=True, color="FF595959")]
    plain, start, bold, title, note = range(5)
    fills = ['<fill><patternFill patternType="none"/></fill>', '<fill><patternFill patternType="gray125"/></fill>'] + [
        f'<fill><patternFill patternType="solid"><fgColor rgb="{c}"/><bgColor indexed="64"/></patternFill></fill>'
        for c in ("FFFFF2CC", "FFD9E1F2", "FFF2F2F2")]
    yellow, blue, grey = 2, 3, 4
    edges = ("left", "right", "top", "bottom")

    def border(color: str) -> str:
        return "".join(f'<{e} style="thin"><color rgb="{color}"/></{e}>' for e in edges)

    borders = ["<border><left/><right/><top/><bottom/><diagonal/></border>", f'<border>{border("FF7F7F7F")}<diagonal/></border>']

    def xf(fmt: int = 0, fnt: int = plain, fill: int = 0, line: int = 0, align: str = "") -> str:
        applied = "".join(f' apply{name}="1"' for name, on in (
            ("NumberFormat", fmt), ("Font", fnt), ("Fill", fill), ("Border", line), ("Alignment", align)) if on)
        head = f'<xf numFmtId="{fmt}" fontId="{fnt}" fillId="{fill}" borderId="{line}" xfId="0"{applied}'
        return f"{head}><alignment {align}/></xf>" if align else f"{head}/>"

    center, whole, one_decimal = 'horizontal="center"', 1, 164
    xfs = {
        GENERAL: xf(), START_TITLE: xf(fnt=start), TITLE: xf(fnt=title), NOTE: xf(fnt=note),
        PICKER: xf(fnt=bold, fill=yellow, line=1, align=center), AVERAGE: xf(fmt=one_decimal, align=center),
        COUNT: xf(fmt=whole, align=center), BOLD: xf(fnt=bold), CENTER: xf(align=center), LIST_HEAD: xf(fnt=bold, fill=grey),
        TEAM: xf(fnt=bold, fill=blue, align=center), SEASON: xf(fmt=whole, fnt=bold, align='horizontal="left"'),
        HEAD: xf(fnt=bold, fill=grey, align='horizontal="center" vertical="center" wrapText="1"'),
    }

    def dxf(color: str, fill: str, bold_too: bool = False) -> str:
        return (f'<dxf><font>{"<b/>" if bold_too else ""}<color rgb="{color}"/></font><fill><patternFill><bgColor rgb="{fill}"/>'
                "</patternFill></fill></dxf>")

    dxfs = {
        GREEN: dxf("FF006100", "FFC6EFCE", bold_too=True), ORANGE: dxf("FF9C5700", "FFFFD966"), RED: dxf("FF9C0006", "FFFFC7CE"),
        # A conditional format in Excel offers thin lines only, so the box is thin.
        BOX: f'<dxf><font><b/></font><border>{border("FF1F4E79")}</border></dxf>',
    }

    def group(tag: str, items) -> str:
        items = list(items)
        return f'<{tag} count="{len(items)}">{"".join(items)}</{tag}>'

    return (
        f'{XML_DECL}<styleSheet xmlns="{NS_MAIN}"><numFmts count="1"><numFmt numFmtId="{one_decimal}" formatCode="0.0"/></numFmts>'
        + group("fonts", fonts) + group("fills", fills) + group("borders", borders)
        + '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        + group("cellXfs", (xfs[i] for i in range(len(xfs))))
        + '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
        + group("dxfs", (dxfs[i] for i in range(len(dxfs))))
        + '<tableStyles count="0" defaultTableStyle="TableStyleMedium2" defaultPivotStyle="PivotStyleLight16"/></styleSheet>')
