"""The Fantasy sheet for a points league with daily lineups: which nights leave slots empty, whom to drop, whom to add.

All calculations are on the hidden sheet FantasyCalc. How the best lineup of a day is found:

- A set of players fits the slots when, for each of the 8 groups of positions A (none, G, F, C, G+F, ... G+F+C), no more
  of them can play only positions of A than there are slots for A and UTIL together (Hall's marriage theorem).
- Taking the players from the best to the worst, each one who still fits, gives the best lineup. This is exact, also with
  players of several positions, because the sets that fit form a matroid.
- One more player pushes out the weakest starter in the way: for a group A whose slots are all taken, the last who got one.
- When a starter leaves, the best player on the bench who may take the place moves up.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass

from xlsxwriter.utility import xl_cell_to_rowcol, xl_col_to_name, xl_range_abs, xl_rowcol_to_cell

from ..queries import OWN, PIPELINE
from . import names
from .style import BAD, BAND, BLUE, GOOD, GROUP, INPUT, INPUT_EDGE, LINE, LONG, NAVY, NO_DATA, NOTE, PANEL, RED_TAB, WARNING, Page, Sheet, Typed, Value, band

MINE, TAKEN, POOL, ADDS = 16, 150, names.ACTIVE, 15     # my players, not available, players of the league, suggestions
SHOWN, DAYS, TEAMS = 14, 28, 30                 # days on the sheet at most, days of the four weeks, teams of the NBA
REGULAR = 20                                    # minutes per game of the players in the averages to compare with
POSITIONS = (("G", "guard"), ("F", "forward"), ("C", "center"))
# Label and key of the statistics that can score, in the order of the sheet
SCORING = [
    ("PTS  points", "pts"), ("REB  all rebounds", "reb"), ("OREB  offensive rebounds", "oreb"), ("DREB  defensive rebounds", "dreb"),
    ("AST  assists", "ast"), ("STL  steals", "stl"), ("BLK  blocks", "blk"), ("TOV  turnovers", "tov"), ("3PM  threes made", "fg3m"),
    ("3PA  threes attempted", "fg3a"), ("FGM  field goals made", "fgm"), ("FGA  field goals attempted", "fga"),
    ("FTM  free throws made", "ftm"), ("FTA  free throws attempted", "fta"), ("PF  personal fouls", "pf"),
    ("DD  double-double", "dd"), ("TD  triple-double", "td"),
]
SLOTS = [("Guards: PG + SG + G", 3), ("Forwards: SF + PF + F", 3), ("Centers: C", 1), ("Any position: UTIL", 3), ("Bench", 3)]


@dataclass(frozen=True)
class Block:
    """A rectangle of cells. Rows and columns count from 0."""
    row: int
    col: int
    rows: int
    cols: int = 1
    sheet: str = "FantasyCalc"

    def at(self, r: int, c: int = 0, r2: int | None = None, c2: int | None = None) -> str:
        """The address of a cell, or of the cells up to row r2 and column c2."""
        return f"{self.sheet}!" + xl_range_abs(self.row + r, self.col + c, self.row + (r if r2 is None else r2), self.col + (c if c2 is None else c2))

    def down(self, c: int = 0, first: int = 0) -> str:
        return self.at(first, c, self.rows - 1, c)

    def across(self, r: int = 0) -> str:
        return self.at(r, 0, r, self.cols - 1)


# The Fantasy sheet: yellow cells in columns B to D, what was understood in E, results from G on
NAME, POS, OUT, CHECK, GAP, WHO, WHERE, M1, EFF, D1 = 1, 2, 3, 4, 5, 6, 7, 8, 14, 15
LAST = D1 + SHOWN - 1
FIRST_DAY, DAY_COUNT = Block(7, POS, 1, sheet="Fantasy"), Block(8, POS, 1, sheet="Fantasy")     # the one below the other
PLAYERS, SLOT, POINTS, GONE = (Block(row, NAME, rows, 3, "Fantasy") for row, rows in ((10, MINE), (28, len(SLOTS)), (35, len(SCORING)), (56, TAKEN)))
WEEK, DROPS, SUGGESTED = 6, 30, 51               # the first row of the three results
# The yellow cells outside COPY: row and column, and the first and last column of the range they are read out of, see IN_DAYS.
# ScoringPick says which scoring counts, next to the points
PICKS = {"ScoringPick": (POINTS.row - 1, CHECK, 0, GAP), "DropPick": (SUGGESTED + 1, WHERE, GAP, M1 + 2), "AddPosition": (SUGGESTED + 2, WHERE, GAP, M1 + 2),
         "AddMost": (SUGGESTED + 1, M1 + 5, M1 + 4, EFF), "AddLong": (SUGGESTED + 2, M1 + 5, M1 + 4, EFF)}
COPY = f"B{FIRST_DAY.row + 1}:D{GONE.row + TAKEN}"
COUNTS_AT = xl_rowcol_to_cell(*PICKS["ScoringPick"][:2])

# The FantasyCalc sheet
D = 32                                          # the column of the first day
SETTINGS = Block(2, 1, 19)
VALUES = Block(2, 3, len(SCORING), 6)           # key in the mix, key in the averages, points that count, 1 = a number of games, points typed, key in Scoring
GROUPS = Block(2, 9, 8, 8)                      # G, F, C in the group; slots; for a player of G, F, C or no position: 1 = in the group
AVERAGE = Block(12, 9, 4)                       # guards, forwards, centers, all
ROSTER = Block(24, 0, MINE, 14)                 # as typed
BEST = Block(44, 0, MINE, 24)                   # the players that count, best first
ORDER = Block(64, 0, MINE, 24)                  # the same, cheapest to drop first
ADD = Block(84, 0, ADDS, 12)
FITS = Block(102, 0, 8, MINE + 1)               # group by player, best first; the first column stands for "nobody yet"
P_ID, P_TEAM, P_POS, P_SCORE, P_MIN, P_ADDED, P_KEY = range(7)
LEAGUE = Block(2, D + DAYS + 1, POOL, 7)
DAY = Block(2, D, 3, DAYS)                      # date; 1 = one of the days looked at; teams that play
PLAYS_ON = Block(6, D, TEAMS + 1, DAYS)         # team by day. The last row is for players without a team.
HAS, PLAYS, FILLED, LOSS = Block(40, D, MINE, DAYS), Block(58, D, MINE + 1, DAYS), Block(77, D, 8, DAYS), Block(87, D, MINE, DAYS)
# The same without the player to drop, and for one more player of G, F, C or no position: 1 = an open slot; the score to beat
PLAYS2, FILLED2, WEAKEST = Block(105, D, MINE + 1, DAYS), Block(124, D, 8, DAYS), Block(134, D, 8, DAYS)
OPEN, BEAT = Block(144, D, 4, DAYS), Block(150, D, 4, DAYS)
# The yellow cells as typed. All formulas read them here, because a name that is moved with the mouse, or cut and pasted, turns
# every formula that names the cell it lands on into #REF!. So the formulas of these blocks take each yellow cell out of a wider
# range: from the row above the block to the row below it, and from the hidden column A on. Excel changes such a range only when
# the moved cells cover one of its sides completely. Excel looks for every name again that is read out of the same range. So the
# range for the names of my players holds nothing else to type, and the many names of Not available are read in groups, each
# higher than the block of my players
AS_TYPED = LEAGUE.col + LEAGUE.cols + 1
IN_DAYS, IN_SLOT, IN_POINTS = Block(2, AS_TYPED, 2), Block(6, AS_TYPED, len(SLOTS)), Block(13, AS_TYPED, len(SCORING))
TOGETHER = 15                                   # names of Not available read out of the same range
IN_PICKS, IN_PLAYERS, IN_GONE = Block(32, AS_TYPED, len(PICKS)), Block(2, AS_TYPED + 1, MINE, 3), Block(2, AS_TYPED + 4, TAKEN)
NEVER = "1E9"


_published = "INDEX(Scoring[#Data],0,MATCH(ScoringName,Scoring[#Headers],0))"
# 0: a published scoring counts. 1: the points typed do. 2 more when the points typed are not the ones in the data: those
# of the published scoring, or those that were there at the last refresh.
STATE = Value("ScoringState", (
    f'=IF(ScoringName="{OWN}",1,0)+IF(COUNT(Scoring[{OWN}])=0,0,IFERROR(IF(SUMPRODUCT(--(ROUND({VALUES.down(4)}'
    f"-SUMIF(Scoring[stat],{VALUES.down(5)},{_published}),9)<>0))>0,2,0),0))"), 0)
# For the sheets that show fantasy points
WHOSE = Value("ScoringNote", '=CHOOSE(1+ScoringState,"","FPTS: your own points.","","FPTS: your points at the last refresh. Click Refresh All.")', "")


def _of(column: str, row: str) -> str:
    return f"INDEX(FantasyPlayers[{column}],{row})"


def _position_and_team(position: str, row: str) -> str:
    return f'IF({position}="","",{position}&", ")&{_of("team", row)}'


def _points(table: str, keys: int, row: str) -> str:
    """Formula: the values of one row of a table, times the points that count. Finds the columns by their header."""
    return f"SUMPRODUCT(SUMIF({table}[#Headers],{VALUES.down(keys)},INDEX({table}[#Data],{row},0)),{VALUES.down(2)})"


def _average(table: str, row: str) -> str:
    """The same for a row of averages, where double-doubles and triple-doubles are numbers of games."""
    return (f'=IF({row}=0,"",SUMPRODUCT(SUMIF({table}[#Headers],{VALUES.down(1)},INDEX({table}[#Data],{row},0))*{VALUES.down(2)}'
            f"/(1+{VALUES.down(3)}*(INDEX({table}[games],{row})-1))))")


def _text(name: str, i: int) -> str:
    """The key of a typed name, see names.py."""
    return f"INDEX({name}Text,{i + 1})"


def _at(name: str, i: int) -> str:
    """Formula: the row of a typed name in FantasyPlayers. Below 1 or above POOL: none."""
    return f"INDEX({name}At,{i + 1})"


def _efficiency(row: str) -> str:
    """Formula: the efficiency per game this season, of all games as in the column Season."""
    return f'IFERROR(AVERAGEIFS(PlayerForm[eff_pg],PlayerForm[player_id],{_of("player_id", row)},PlayerForm[split],"SEASON",PlayerForm[season],FanSeason),"")'


def calculate(page: Page) -> None:
    """The hidden sheet."""
    bold = page.fmt(bold=True)
    page.write(0, 0, "Calculations for the Fantasy sheet. Nothing to change here.", bold)

    def put(block: Block, r: int, c: int, formula, shown=0) -> None:
        """A constant, or a formula. The cells of this sheet need no sheet name, which keeps the file small."""
        if isinstance(formula, str) and formula.startswith("="):
            formula = formula.replace("FantasyCalc!", ""), shown
        page.write(block.row + r, block.col + c, formula)

    def head(block: Block, title: str, *columns: str) -> None:
        for c, text in enumerate(columns or (title,)):
            page.write(block.row - 1, block.col + c, text, bold)

    points = _standard(page)
    _as_typed(page, put, head, points)
    _settings(page)
    head(VALUES, "", "mix column", "average column", "points", "games", "typed", "stat")
    for r, (_, key) in enumerate(SCORING):
        count, typed = key in ("dd", "td"), IN_POINTS.at(r)
        for c, content in enumerate((f"mix_{key}", key if count else f"{key}_pg", f'=IF(ScoringName="{OWN}",{VALUES.at(r, 4)},IFERROR(SUMIF(Scoring[stat],{VALUES.at(r, 5)},{_published}),0))', int(count),
                                      f"=IF(ISNUMBER({typed}),{typed},0)", key)):
            put(VALUES, r, c, content, points[key] if c == 4 else 0)
    head(GROUPS, "", "G", "F", "C", "slots", "takes G", "takes F", "takes C", "takes none")
    for a in range(8):
        inside = [a >> p & 1 for p in range(3)]
        slot = [f"IF(ISNUMBER({x}),MAX(0,INT({x})),0)" for x in (IN_SLOT.at(s) for s in range(4))]
        for c, content in enumerate([*inside, "=" + "+".join([slot[3], *(slot[p] for p in range(3) if inside[p])]), *inside, 1]):
            put(GROUPS, a, c, content)
    head(AVERAGE, f"average score, {REGULAR} minutes or more: G, F, C, all")
    for p in range(4):
        where = f'{LEAGUE.down(P_MIN)},">={REGULAR}"' + (f",{LEAGUE.down(P_POS)},{p + 1}" if p < 3 else "")
        put(AVERAGE, p, 0, f'=IFERROR(AVERAGEIFS({LEAGUE.down(P_SCORE)},{where}),"")', "")

    _days(put, head)
    _roster(put, head)
    _lineups(put, head)
    _league(put, head)
    _drop_order(put, head)
    _best_adds(put, head)
    page.ws.set_column(0, IN_GONE.col, 9)
    page.ws.hide()


def _standard(page: Page) -> dict[str, float]:
    """The points in the yellow cells of a new file: those of the first published scoring."""
    with (PIPELINE / "config" / "fantasy_scoring.csv").open(encoding="utf-8-sig", newline="") as file:
        return {row["stat"].strip().lower(): float(row[page.book.scoring[0]]) for row in csv.DictReader(file) if row["stat"]}


def _as_typed(page: Page, put, head, points: dict[str, float]) -> None:
    """Every yellow cell of the Fantasy sheet, as an empty text when it is blank. See IN_DAYS."""
    def read(block: Block, r: int, c: int, wide: tuple[int, int, int, int], row: int, col: int, shown: object = "") -> None:
        cell = f"INDEX(Fantasy!{xl_range_abs(*wide)},{row - wide[0] + 1},{col - wide[1] + 1})"
        put(block, r, c, f'=IF({cell}="","",{cell})', shown)

    def column(block: Block, c: int, row: int, col: int, last: int = OUT, group: int = 0, shown: list | None = None) -> None:
        rows = group or block.rows
        for i in range(block.rows):
            first = row + i // rows * rows
            read(block, i, c, (first - 1, 0, first + rows, last), row + i, col, shown[i] if shown else "")

    for block, title in ((IN_DAYS, "days"), (IN_SLOT, "slots"), (IN_POINTS, "points"), (IN_PICKS, "settings"), (IN_GONE, "not available")):
        head(block, title)
    head(IN_PLAYERS, "", "my players", "position", "injured")
    column(IN_DAYS, 0, FIRST_DAY.row, POS, shown=["", 7])
    column(IN_SLOT, 0, SLOT.row, POS, shown=[number for _, number in SLOTS])
    column(IN_POINTS, 0, POINTS.row, POS, shown=[points[key] for _, key in SCORING])
    column(IN_PLAYERS, 0, PLAYERS.row, NAME, last=NAME)
    column(IN_PLAYERS, 1, PLAYERS.row, POS)
    column(IN_PLAYERS, 2, PLAYERS.row, OUT)
    column(IN_GONE, 0, GONE.row, NAME, group=TOGETHER)
    for i, (name, (row, col, first, last)) in enumerate(PICKS.items()):
        read(IN_PICKS, i, 0, (row, first, row, last), row, col, {"ScoringPick": page.book.scoring[0], "AddPosition": "All", "AddLong": "No"}.get(name, ""))
        page.name(name, IN_PICKS.row + i, IN_PICKS.col)
    page.book.wb.define_name("MyPlayers", "=" + IN_PLAYERS.down())
    page.book.wb.define_name("MyPoints", "=" + VALUES.down(4))              # the queries read them


def _settings(page: Page) -> None:
    start, days = IN_DAYS.at(0), IN_DAYS.at(1)
    regular = '(Schedule[season_type]="REG")'
    for r, (name, formula, shown) in enumerate((
        ("FanSeason", "=MAX(FantasyPlayers[season])", 0),
        ("FanStart", f"=IF({_is_date(start)},INT({start}),TODAY())", 0),
        ("FanDays", f"=IF(ISNUMBER({days}),MAX(1,MIN({SHOWN},INT({days}))),7)", 0),
        ("FanSeasonStart", f'=IF(COUNTIFS(Schedule[season_type],"REG")=0,0,SUMPRODUCT(MIN(Schedule[game_date]+1E6*(1-{regular}))))', 0),
        ("FanSeasonEnd", f"=SUMPRODUCT(MAX({regular}*Schedule[game_date]))", 0),
        ("FanReady", "=AND(FanSeason>0,FanSeasonEnd>0)", False),
        ("FanGames", f"=SUMPRODUCT({DAY.across(1)}*{DAY.across(2)})", 0),
        ("FanShow", "=AND(FanReady,FanGames>0)", False),                             # the days looked at have games
        ("FanWeeks", f"=AND(FanReady,SUM({DAY.across(2)})>0)", False),               # the four weeks have games
        ("FanCount", f"=SUM({ROSTER.down(11)})", 0),
        ("FanSlots", f"={GROUPS.at(7, 3)}", 0),
        ("FanPlaces", f"=FanSlots+IF(ISNUMBER({IN_SLOT.at(4)}),MAX(0,INT({IN_SLOT.at(4)})),0)", 0),
        ("FanUsed", f"=SUMPRODUCT({ROSTER.down(2)}*(1-{ROSTER.down(3)}))", 0),      # places in use
        ("FanDrop", f"=IF(DroppedAt<1,0,IFERROR(MATCH(DroppedAt,{ROSTER.down(1)},0),0))", 0),
        ("FanDropNobody", '=AND(DroppedText<>"",FanDrop=0)', False),     # typed, but not on the team
        ("FanDropLoss", f"=IF(FanDrop=0,0,IFERROR(INDEX({BEST.down(18)},MATCH(FanDrop,{BEST.down(1)},0)),0))", 0),
        ("FanPosition", '=IFERROR(MATCH(AddPosition,{"G","F","C"},0),0)', 0),
        ("FanMost", f"=IF(ISNUMBER(AddMost),AddMost,{NEVER})", 0),
        ("FanLong", '=IF(AddLong="Yes",1,0)', 0),
    )):
        page.write(SETTINGS.row + r, 0, name)
        page.write(SETTINGS.row + r, 1, (formula, shown))
        page.name(name, SETTINGS.row + r, 1)


def _is_date(cell: str) -> str:
    return f"IF(ISNUMBER({cell}),AND({cell}>=1,{cell}<2900000),FALSE)"


def _days(put, head) -> None:
    head(DAY, "date, looked at, teams that play")
    for d in range(DAYS):
        put(DAY, 0, d, f"=FanStart+{d}")
        put(DAY, 1, d, f"=IF({d}<FanDays,1,0)")
        put(DAY, 2, d, f"=SUM({PLAYS_ON.down(d)})")
    head(PLAYS_ON, "team by day")
    team = Block(PLAYS_ON.row, D - 1, TEAMS + 1)
    for t in range(TEAMS):
        ref = f"INDEX(Teams[team_id],{t + 1})"
        put(team, t, 0, f'=IFERROR(IF({ref}="","-",{ref}),"-")', "-")
        for d in range(DAYS):
            games = (f'COUNTIFS(Schedule[game_date],{DAY.at(0, d)},Schedule[{side}_team_id],{team.at(t)},Schedule[season_type],"REG")' for side in ("home", "away"))
            put(PLAYS_ON, t, d, f"=IF({'+'.join(games)}>0,1,0)")
    for d in range(DAYS):
        put(PLAYS_ON, TEAMS, d, 0)


def _team_row(player_row: str) -> str:
    return f"IFERROR(MATCH({_of('team_id', player_row)},{Block(PLAYS_ON.row, D - 1, TEAMS).down()},0),{TEAMS + 1})"


def _roster(put, head) -> None:
    head(ROSTER, "", "number", "row", "first", "injured", "position", "G", "F", "C", "shown", "team", "score", "counts", "value", "rank")
    for i in range(MINE):
        typed, out = (IN_PLAYERS.at(i, c) for c in (1, 2))
        number, row, first, injured, position, *flags, _, _, score, counts, value, _ = (ROSTER.at(i, c) for c in range(ROSTER.cols))
        put(ROSTER, i, 0, i + 1)
        put(ROSTER, i, 1, f"=IF(OR({_at('Mine', i)}<1,{_at('Mine', i)}>{POOL}),0,{_at('Mine', i)})")
        put(ROSTER, i, 2, f"=IF({row}=0,0,IF(MATCH({row},{ROSTER.down(1)},0)={number},1,0))")
        put(ROSTER, i, 3, f'=IF(TRIM({out})="",0,1)')
        put(ROSTER, i, 4, f'=IF({row}=0,"",IF(SUMPRODUCT(--ISNUMBER(SEARCH({{"G","F","C"}},{typed})))>0,{typed},{_of("position", row)}&""))', "")
        for p, (letter, _) in enumerate(POSITIONS):
            put(ROSTER, i, 5 + p, f'=IF(ISNUMBER(SEARCH("{letter}",{position})),1,0)')
        put(ROSTER, i, 8, "=MID(" + "&".join(f'IF({flags[p]}=1,"/{letter}","")' for p, (letter, _) in enumerate(POSITIONS)) + ",2,9)", "")
        put(ROSTER, i, 9, f"=IF({row}=0,{TEAMS + 1},{_team_row(row)})", TEAMS + 1)
        put(ROSTER, i, 10, f'=IF({row}=0,"",INDEX({LEAGUE.down(P_SCORE)},{row}))', "")
        put(ROSTER, i, 11, f"=IF(AND({first}=1,{injured}=0,ISNUMBER({score})),1,0)")
        put(ROSTER, i, 12, f"=IF({counts}=1,{score},0)")
        better = f"({ROSTER.down(12)}>{value})+({ROSTER.down(12)}={value})*({ROSTER.down(0)}<{number})"
        put(ROSTER, i, 13, f"=IF({counts}=1,1+SUMPRODUCT({ROSTER.down(11)}*({better})),0)")

    head(BEST, "", "best first", "typed", "row", "value", "team", "G", "F", "C", *(f"group {a}" for a in range(8)), "games", "plays",
         "loss", "drop rank", "games now", "plays now")
    for k in range(MINE):
        typed, row, value, _, *flags = (BEST.at(k, c) for c in range(1, 8))
        put(BEST, k, 0, k + 1)
        put(BEST, k, 1, f"=IFERROR(MATCH({k + 1},{ROSTER.down(13)},0),0)")
        for c, (source, none) in enumerate(((1, 0), (12, 0), (9, TEAMS + 1), (5, 0), (6, 0), (7, 0)), start=2):
            put(BEST, k, c, f"=IF({typed}=0,{none},INDEX({ROSTER.down(source)},{typed}))", none)
        for a in range(8):
            put(BEST, k, 8 + a, f"=IF({typed}=0,0,IF(AND({','.join(f'{flag}<={GROUPS.at(a, p)}' for p, flag in enumerate(flags))}),1,0))")
        put(BEST, k, 16, f"=SUM({HAS.across(k)})")
        put(BEST, k, 17, f"=SUM({PLAYS.across(k + 1)})")
        put(BEST, k, 18, f"=ROUND(SUM({LOSS.across(k)}),6)")
        loss = f"({BEST.down(18)}<{BEST.at(k, 18)})+({BEST.down(18)}={BEST.at(k, 18)})*({BEST.down(0)}>{k + 1})"
        put(BEST, k, 19, f"=IF({typed}=0,0,1+SUMPRODUCT(({BEST.down(1)}>0)*({loss})))")
        put(BEST, k, 20, f"=SUMPRODUCT({HAS.across(k)}*{DAY.across(1)})")
        put(BEST, k, 21, f"=SUMPRODUCT({PLAYS.across(k + 1)}*{DAY.across(1)})")


def _lineups(put, head) -> None:
    """The best lineup of each day: 1 = plays. Then what it loses without each player, and what it takes to get in."""
    head(FITS, "group by player")
    for a in range(8):
        put(FITS, a, 0, 0)
        for k in range(MINE):
            put(FITS, a, k + 1, f"={BEST.at(k, 8 + a)}")
    head(HAS, "has a game"), head(PLAYS, "plays"), head(FILLED, "players per group"), head(LOSS, "points lost without the player")
    head(PLAYS2, "plays, after the drop"), head(FILLED2, "players per group, after the drop"), head(WEAKEST, "the last one in per group")
    head(OPEN, "open slot for G, F, C, no position"), head(BEAT, "score to beat for G, F, C, no position")
    slots, value = GROUPS.down(3), BEST.down(3)
    for d in range(DAYS):
        put(PLAYS, 0, d, 0), put(PLAYS2, 0, d, 0)
        for k in range(MINE):
            mine = BEST.at(k, 3)
            put(HAS, k, d, f"=INDEX({PLAYS_ON.down(d)},{BEST.at(k, 4)})")
            for lineup, sits in ((PLAYS, ""), (PLAYS2, f",{BEST.at(k, 1)}=FanDrop")):
                full = f"SUMPRODUCT((MMULT({FITS.at(0, 0, 7, k)},{lineup.at(0, d, k, d)})>={slots})*{FITS.down(k + 1)})"
                put(lineup, k + 1, d, f"=IF(OR({HAS.at(k, d)}=0,{mine}<0{sits}),0,IF({full}=0,1,0))")
            blocked = f"MMULT({BEST.at(0, 8, MINE - 1, 15)},({FILLED.down(d)}>={slots})*(1-{FITS.down(k + 1)}))"
            moves_up = f"SUMPRODUCT(MAX(({blocked}=0)*({HAS.down(d)}-{PLAYS.down(d, 1)})*{value}))"
            put(LOSS, k, d, f"=IF({PLAYS.at(k + 1, d)}=0,0,{mine}-{moves_up})")
        for a in range(8):
            put(FILLED, a, d, f"=SUMPRODUCT({PLAYS.down(d, 1)}*{BEST.down(8 + a)})")
            put(FILLED2, a, d, f"=SUMPRODUCT({PLAYS2.down(d, 1)}*{BEST.down(8 + a)})")
            last = f"SUMPRODUCT(LARGE({PLAYS2.down(d, 1)}*{BEST.down(8 + a)}*{value},{GROUPS.at(a, 3)}))"
            put(WEAKEST, a, d, f"=IF({GROUPS.at(a, 3)}=0,{NEVER},IF({FILLED2.at(a, d)}<{GROUPS.at(a, 3)},0,{last}))")
        for p in range(4):
            put(OPEN, p, d, f"=IF(SUMPRODUCT(({FILLED2.down(d)}>={slots})*{GROUPS.down(4 + p)})=0,1,0)")
            put(BEAT, p, d, f"=SUMPRODUCT(MAX({WEAKEST.down(d)}*{GROUPS.down(4 + p)}))")


def _added(team: str, position: str, score: str, when: str = "") -> str:
    """Formula: the points a player adds to the best lineups, over the days looked at or over all four weeks."""
    beat = f"INDEX({BEAT.at(0, 0, 3, DAYS - 1)},{position},0)"
    return f"SUMPRODUCT(INDEX({PLAYS_ON.at(0, 0, TEAMS, DAYS - 1)},{team},0)*({score}>{beat})*({score}-{beat}){when})"


NOW = f"*{DAY.across(1)}"


def _league(put, head) -> None:
    """Every player of FantasyPlayers, in the order of that table."""
    head(LEAGUE, "", "ID", "team", "position", "score", "minutes", "points added", "sort by")
    for i in range(POOL):
        row, (_, team, position, score, _, added, _) = str(i + 1), (LEAGUE.at(i, c) for c in range(LEAGUE.cols))
        put(LEAGUE, i, P_ID, f'=IFERROR(IF({_of("player_id", row)}="",{NEVER},VALUE({_of("player_id", row)})),{NEVER})', 1e9)
        put(LEAGUE, i, P_TEAM, f"={_team_row(row)}", TEAMS + 1)
        put(LEAGUE, i, P_POS, f'=IFERROR(MATCH({_of("position", row)},{{"G","F","C"}},0),4)', 4)
        put(LEAGUE, i, P_SCORE, f'=IF(ISNUMBER({_of("mix_min", row)}),ROUND({_points("FantasyPlayers", 0, row)},6),"")', "")  # equal scores must be equal
        put(LEAGUE, i, P_MIN, f'=IF({score}="","",{_of("mix_min", row)})', "")
        put(LEAGUE, i, P_ADDED, (
            f'=IF({score}="",0,IF(OR({score}<=0,{score}>FanMost,COUNTIF({ROSTER.down(1)},{row})+COUNTIF(GoneAt,{row})>0,'
            f'AND(FanPosition>0,FanPosition<>{position}),AND(FanLong=0,{_of("missed", row)}>={LONG})),0,ROUND({_added(team, position, score, NOW)},3)))'))
        put(LEAGUE, i, P_KEY, f'=IF({added}>0,{added}+ROUND({score},3)/1E6,"")', "")


def _drop_order(put, head) -> None:
    """The players that count, cheapest to drop first, with their averages and the reasons."""
    head(ORDER, "", "place", "best first", "row", "form", "last 10 row", "last season row", "season", "last 10", "last season", "position",
         "against position", "against league", "missed", "games", "sits", "no team", "missed", "sits", "form", "position", "else", "first", "reason")
    for i in range(MINE):
        place, row, now, ten, before, season, last10, _, position, against, _, missed, games, sits = (ORDER.at(i, c) for c in range(1, 15))
        score = f"INDEX({BEST.down(3)},{place})"
        put(ORDER, i, 0, i + 1)
        put(ORDER, i, 1, f"=IFERROR(MATCH({i + 1},{BEST.down(19)},0),0)")
        put(ORDER, i, 2, f"=IF({place}=0,0,INDEX({BEST.down(2)},{place}))")
        for c, split in ((3, "SEASON"), (4, "LAST10")):
            put(ORDER, i, c, f'=IF({row}=0,0,IFERROR(MATCH(1,INDEX((PlayerForm[player_id]={_of("player_id", row)})*(PlayerForm[split]="{split}")*(PlayerForm[season]=FanSeason),0),0),0))')
        put(ORDER, i, 5, f'=IF({row}=0,0,IFERROR(MATCH(1,INDEX((PlayerSeasons[player_id]={_of("player_id", row)})*(PlayerSeasons[season]=FanSeason-1)'
                         '*(PlayerSeasons[season_type]="REG")*(PlayerSeasons[is_total]=1),0),0),0))')
        for c, table, at in ((6, "PlayerForm", now), (7, "PlayerForm", ten), (8, "PlayerSeasons", before)):
            put(ORDER, i, c, _average(table, at), "")
        put(ORDER, i, 9, f"=IF({place}=0,4,IFERROR(MATCH(1,INDEX({BEST.at(0, 5, MINE - 1, 7)},{place},0),0),4))", 4)
        put(ORDER, i, 10, f'=IF({place}=0,"",IFERROR({score}-INDEX({AVERAGE.at(0, 0, 2)},{position}),""))', "")
        put(ORDER, i, 11, f'=IF({place}=0,"",IFERROR({score}-{AVERAGE.at(3)},""))', "")
        put(ORDER, i, 12, f'=IF({row}=0,"",IF({_of("missed", row)}="","",{_of("missed", row)}))', "")
        put(ORDER, i, 13, f"=IF({place}=0,0,INDEX({BEST.down(16)},{place}))")
        put(ORDER, i, 14, f"=IF({place}=0,0,{games}-INDEX({BEST.down(17)},{place}))")
        down, below = (f"ROUND(ROUND({x},6),0)" for x in (f"{season}-{last10}", f"-{against}"))     # first the noise, then the half
        kind = ",".join(f'"{name}"' for _, name in POSITIONS)
        for c, reason in enumerate((
            f'IF({row}=0,"",IF(INDEX({BEST.down(4)},{place})>{TEAMS},"On no NBA team",""))',
            f'IF(COUNT({missed})=0,"",IF({missed}>=3,"Missed "&{missed}&" in a row",""))',
            f'IF(AND({sits}>=2,{sits}>=0.2*{games}),"Sits "&{sits}&" of "&{games}&" games","")',
            f'IF(COUNT({season},{last10})<2,"",IF({down}>=3,"Last 10 down "&{down},""))',
            f'IF(COUNT({against})=0,"",IF({below}>=3,{below}&" below the average "&INDEX({{{kind}}},{position}),""))',
            f'IF({place}=0,"",IF({games}=0,"No games in the 4 weeks","Plays "&{games}-{sits}&" of "&{games}&" games"))',
        ), start=15):
            put(ORDER, i, c, f"={reason}", "")
        reasons, first = ORDER.at(i, 15, i, 20), ORDER.at(i, 21)
        rest = f"INDEX({reasons},{first}+1):{ORDER.at(i, 20)}"
        put(ORDER, i, 21, f'=IFERROR(MATCH("?*",{ORDER.at(i, 15, i, 19)},0),0)')
        # Two reasons at most. The last one only stands alone, so a second one from it is not taken.
        put(ORDER, i, 22, f'=IF({first}=0,{ORDER.at(i, 20)},INDEX({reasons},{first})&IF({first}+MATCH("?*",{rest},0)>5,"",". "&INDEX({rest},MATCH("?*",{rest},0))))', "")


def _best_adds(put, head) -> None:
    head(ADD, "", "sort by", "ID", "row", "score", "team", "position", "points added", "net gain", "games", "open slot", "missed", "shown")
    sort_by, ids = LEAGUE.down(P_KEY), LEAGUE.down(P_ID)
    for i in range(ADDS):
        key, player, row, score, team, position = (ADD.at(i, c) for c in range(6))
        put(ADD, i, 0, f'=IF(FanShow,IFERROR(LARGE({sort_by},{i + 1}),""),"")', "")
        # Equal players in the order of their ID, whatever the order of the table
        put(ADD, i, 1, f'=IF({key}="","",SUMPRODUCT(SMALL({ids}+({sort_by}<>{key})*{NEVER},1+SUMPRODUCT(--({ADD.at(-1, 0, i - 1, 0)}={key})))))', "")
        put(ADD, i, 2, f"=IF({key}=\"\",0,MATCH({player},{ids},0))")
        for c, source, none in ((3, P_SCORE, 0), (4, P_TEAM, TEAMS + 1), (5, P_POS, 4)):
            put(ADD, i, c, f"=IF({row}=0,{none},INDEX({LEAGUE.down(source)},{row}))", none)
        has = f"INDEX({PLAYS_ON.at(0, 0, TEAMS, DAYS - 1)},{team},0)"
        put(ADD, i, 6, f"=IF({row}=0,0,{_added(team, position, score, NOW)})")
        put(ADD, i, 7, f"=IF({row}=0,0,{_added(team, position, score)}-FanDropLoss)")
        put(ADD, i, 8, f"=SUMPRODUCT({has}{NOW})")
        put(ADD, i, 9, f"=SUMPRODUCT({has}*INDEX({OPEN.at(0, 0, 3, DAYS - 1)},{position},0){NOW})")
        put(ADD, i, 10, f'=IF({row}=0,"",IF({_of("missed", row)}="","",{_of("missed", row)}))', "")
        put(ADD, i, 11, f'=IF({row}=0,"",{_position_and_team(_of("position", row), row)})', "")


def write(page: Page) -> None:
    ws = page.ws
    page.title("Fantasy", LAST, through=True)
    ws.set_column(0, 0, None, None, {"hidden": True})
    for first, last, width in ((NAME, NAME, 27), (POS, OUT, 9), (CHECK, CHECK, 21), (GAP, GAP, 1.5), (WHO, WHO, 25), (WHERE, WHERE, 11), (M1, D1 - 1, 8), (D1, LAST, 4.9)):
        ws.set_column(first, last, width)
    _inputs(page)
    _summary(page)
    _week(page)
    _drops(page)
    _adds(page)
    _notes(page)


def _bar(page: Page, row: int, first: int, last: int, content, color: str = NAVY, below: int = 0, **more) -> None:
    page.write(row, first, content, page.fmt(**{"bg_color": color, "font_color": "white", "bold": True, "valign": "vcenter", **more}), last if last > first else None, below)


def _header(page: Page, row: int, cells: list, first: int = WHO, rows: int = 2, left=(NAME, CHECK, WHO)) -> None:
    """Column heads in two rows, or in one. A text with "|" is split, any other goes in the last row."""
    for c, content in enumerate(cells, start=first):
        parts = ["", *content.split("|")][-2:] if isinstance(content, str) else [None, content]
        for i in range(rows):
            page.write(row + i, c, parts[i - rows], page.fmt(bg_color=BLUE, font_color="white", bold=True, align="left" if c in left else "center"))


def _type(page: Page, address: str, value="", rule: dict | None = None, name: str = "", **look) -> None:
    """A yellow cell for one of many, or for a number that may be blank."""
    cell = address.replace("$", "")
    row, col = xl_cell_to_rowcol(cell.split("!")[1])
    page.write(row, col, page.book.picks.get(name or cell, value), page.fmt(bg_color=INPUT, border=1, border_color=INPUT_EDGE, bold=True, **look))
    if rule:
        page.ws.data_validation(row, col, row, col, rule)


def _inputs(page: Page) -> None:
    """Everything the reader types, in one block of plain cells that can be copied to the next version. What was
    understood is next to it, outside the block."""
    bold, note, check = page.fmt(bold=True), page.note, page.fmt(font_color=NOTE, indent=1)
    page.write(2, NAME, "Type your team in the yellow cells below.", page.fmt(bold=True, font_size=12, font_color=NAVY))
    page.write(3, NAME, "Everything else follows by itself. Column E says what was understood.", note)
    page.write(4, NAME, (
        f'=IF(NOT(FanReady),"{NO_DATA}",IF(FanGames=0,IF(FanStart>FanSeasonEnd,"The regular season ended on "&TEXT(FanSeasonEnd,"mmm d")&".",'
        'IF(FanStart+FanDays<=FanSeasonStart,"The season starts on "&TEXT(FanSeasonStart,"mmm d")&". Type a later first day.","No games on these days.")),'
        f'IF(COUNTIF({xl_range_abs(FIRST_DAY.row, CHECK, GONE.row + TAKEN - 1, CHECK)},"◄*")>0,"Please look at the cells marked ◄ in column E.","")))', NO_DATA),
        page.fmt(bold=True, font_color=WARNING))

    problems = (FIRST_DAY.row, CHECK, GONE.row + TAKEN - 1, CHECK)
    page.rule(problems, f'=LEFT({xl_rowcol_to_cell(FIRST_DAY.row, CHECK)},1)="◄"', font_color=WARNING, bold=True)

    def understood(row: int, formula: str) -> None:
        page.write(row, CHECK, (f"={formula}", ""), check)

    def not_a_number(cell: str) -> str:
        return f'IF(ISNUMBER({cell}),"",IF(TRIM({cell})="","◄ blank counts as 0","◄ no number: 0"))'

    _bar(page, FIRST_DAY.row - 1, NAME, OUT, "Which days", BLUE)
    _bar(page, FIRST_DAY.row - 1, CHECK, CHECK, None, BLUE)
    start, days = IN_DAYS.at(0), IN_DAYS.at(1)
    page.write(FIRST_DAY.row, NAME, "First day (blank: today)", bold)
    _type(page, FIRST_DAY.at(0), "", {"validate": "date", "criteria": ">=", "value": 36526, "error_title": "Not a date", "error_message": "Type a date, or clear the cell for today."},
          num_format="mmm d", align="center")
    understood(FIRST_DAY.row, f'IF(NOT(FanReady),"",IF(OR(TRIM({start})="",{_is_date(start)}),TEXT(FanStart,"ddd, mmm d, yyyy"),"◄ no date: today"))')
    page.write(DAY_COUNT.row, NAME, f"Days to look at (1 to {SHOWN})", bold)
    _type(page, DAY_COUNT.at(0), 7, {"validate": "integer", "criteria": "between", "minimum": 1, "maximum": SHOWN, "error_title": "Too few or too many", "error_message": f"Type a number from 1 to {SHOWN}."},
          align="center")
    understood(DAY_COUNT.row, f'IF(NOT(FanReady),"",IF(ISNUMBER({days}),IF(FanDays={days},"until "&TEXT(FanStart+FanDays-1,"ddd, mmm d"),"◄ 1 to {SHOWN}: takes "&FanDays),"◄ no number: takes 7"))')

    page.book.wb.define_name("FantasyNames", "=FantasyPlayers[player]")
    listed = {"validate": "list", "source": "=FantasyNames", "ignore_blank": True, "show_error": False}
    _header(page, PLAYERS.row - 1, ["My players", "Position", "Injured", "Understood as"], NAME, 1)
    for i in range(MINE):
        typed, out = (IN_PLAYERS.at(i, c) for c in (1, 2))
        name, place = _text("Mine", i), _at("Mine", i)
        _type(page, PLAYERS.at(i), "", listed)
        _type(page, PLAYERS.at(i, 1), "", {"validate": "list", "source": ["G", "F", "C", "G/F", "F/C", "G/F/C"], "show_error": False,
                                "input_title": "Only if it differs", "input_message": "Blank takes the listed position. For two, type G/F or F/C."}, align="center")
        _type(page, PLAYERS.at(i, 2), "", {"validate": "list", "source": ["x"], "show_error": False,
                              "input_title": "In the injured slot", "input_message": "x: does not play and takes no place."}, align="center")
        row, first, injured, position, _, _, _, shown, team, score = (ROSTER.at(i, c) for c in range(1, 11))
        understood(PLAYERS.row + i, (
            f'IF(NOT(FanReady),"",IF({name}="",IF(TRIM({typed}&{out})="","","◄ name missing"),IF({row}=0,{_nobody(place)},IF({first}=0,"◄ typed twice",'
            f'IF({injured}=1,"injured: left out",IF({score}="","◄ no score: left out",IF({team}>{TEAMS},"◄ on no NBA team",'
            f'IF(AND(TRIM({typed})<>"",{typed}<>{position}),"◄ type G, F, C or G/F",IF(N({_of("missed", row)})>={LONG},"◄ missed "&{_of("missed", row)}&": injured?",IF({names.differs(name, place)},{_of("player", row)},{_position_and_team(shown, row)}))))))))))'))

    _header(page, SLOT.row - 1, ["Lineup slots", "Number", None, ('=IF(FanPlaces=0,"",FanPlaces&" places")', f"{sum(n for _, n in SLOTS)} places")], NAME, 1)
    for i, (label, number) in enumerate(SLOTS):
        cell = IN_SLOT.at(i)
        page.write(SLOT.row + i, NAME, label, bold)
        _type(page, SLOT.at(i, 1), number, {"validate": "integer", "criteria": "between", "minimum": 0, "maximum": MINE, "error_title": "Not a number of slots",
                                   "error_message": f"Type a whole number from 0 to {MINE}."}, align="center")
        understood(SLOT.row + i, f'IF(ISNUMBER({cell}),IF({cell}<0,"◄ takes 0",IF({cell}=INT({cell}),"","◄ takes "&INT({cell}))),{not_a_number(cell)})')

    standard = _standard(page)
    # The label of the choice: on the right, so that it runs to the left over the empty cells of the block to copy
    row, col, *_ = PICKS["ScoringPick"]
    page.write(row - 1, col, ('=CHOOSE(1+ScoringState,"Points that count:","Points that count:","These points do not count now. To use them, pick My own points:",'
                              '"New points: click Refresh All for the other sheets.  Points that count:")', "Points that count:"), page.fmt(bold=True, align="right"))
    page.rule((row - 1, col, row - 1, col), "=ScoringState>=2", font_color=WARNING)
    _header(page, row, ["Scoring", "Points", None], NAME, 1)
    page.pick("ScoringPick", row, col, page.book.scoring[0], "=ScoringList", f"Pick a scoring from the list. {OWN}: the points typed below.", named=False)
    for i, (label, key) in enumerate(SCORING):
        cell = IN_POINTS.at(i)
        page.write(POINTS.row + i, NAME, label, bold)
        _type(page, POINTS.at(i, 1), standard[key], {"validate": "decimal", "criteria": "between", "minimum": -1000, "maximum": 1000, "error_title": "Not a number",
                                          "error_message": "Type a number, such as 2, 0 or -0.5."}, align="center")
        understood(POINTS.row + i, f'IF(ScoringName="{OWN}",{not_a_number(cell)},"")')

    _header(page, GONE.row - 1, ["Not available", "taken by other teams", None, None], NAME, 1, (NAME, POS))
    for i in range(TAKEN):
        name, place = _text("Gone", i), _at("Gone", i)
        _type(page, GONE.at(i), "", listed)
        understood(GONE.row + i, f'IF(OR(NOT(FanReady),{name}=""),"",IF(OR({place}<1,{place}>{POOL}),{_nobody(place)},IF(COUNTIF({ROSTER.down(1)},{place})>0,"◄ also on your team",'
                                 f'IF({names.differs(name, place)},{_of("player", place)},""))))')


def _nobody(place: str) -> str:
    """Formula: why a typed name means nobody."""
    return f'IF({place}<0,"◄ more than one name","◄ name not found")'


def _tile(page: Page, first: int, last: int, label, value, detail) -> None:
    middle = {"align": "center"}
    _bar(page, 2, first, last, label, **middle)
    _bar(page, 3, first, last, value, PANEL, font_color=NAVY, font_size=16, **middle)
    _bar(page, 4, first, last, detail, PANEL, font_color="black", **{**middle, "bold": False})


def _summary(page: Page) -> None:
    """The three answers in one line each."""
    page.ws.set_row(3, 25)
    empty = xl_range_abs(WEEK + 3, D1, WEEK + 3, LAST)
    page.ws.set_row(5, 8)
    team = "AND(FanShow,FanCount>0)"
    _tile(page, WHO, WHERE, "Empty lineup slots", (f'=IF({team},SUM({empty})&" of "&FanSlots*COUNT({empty}),"")', ""),
          (f'=IF({team},IF(SUM({empty})=0,"none on these days","most: "&MAX({empty})&" on "&TEXT(INDEX({DAY.across(0)},MATCH(MAX({empty}),{empty},0)),"ddd, mmm d")),IF(AND(FanReady,FanCount>0),"no games on these days","type your team"))', "type your team"))
    drop, lost = xl_rowcol_to_cell(DROPS + 3, WHO), xl_rowcol_to_cell(DROPS + 3, WHERE)
    _tile(page, M1, D1 - 1, "Cheapest to drop", (f'={drop}&""', ""),
          (f'=IF({drop}="","",IF({lost}=0,"costs nothing in 4 weeks","costs "&TEXT({lost},"0.0")&" points in 4 weeks"))', ""))
    add, more, now = (xl_rowcol_to_cell(SUGGESTED + 5, c) for c in (WHO, M1, M1 + 4))
    _tile(page, D1, LAST, ('="Best player to add"&IF(FanDrop=0,""," after the drop")', "Best player to add"), (f'={add}&""', ""),
          (f'=IF({add}="","","adds "&TEXT({more},"0.0")&" points, fills "&{now}&IF({now}=1," empty slot"," empty slots"))', ""))


def _day_heads(page: Page, row: int) -> None:
    """The days looked at: the weekday, and the day of the month below. Unused columns stay white."""
    for d in range(SHOWN):
        for i, form in enumerate(("ddd", "d")):
            page.write(row + i, D1 + d, (f'=IF(AND(FanShow,{d}<FanDays),TEXT({DAY.at(0, d)},"{form}"),"")', ""), page.fmt(bold=True, align="center"))
    page.rule((row, D1, row + 1, LAST), f'={xl_rowcol_to_cell(row, D1, row_abs=True)}<>""', bg_color=BLUE, font_color="#FFFFFF")


def _bands(page: Page, top: int, rows: int, head: int) -> None:
    """The bands of the day columns, as far as they are used. The hidden column A says which rows get one."""
    used = f'{xl_col_to_name(D1)}${head + 1}<>""'
    for i in range(rows):
        page.write(top + i, 0, i % 2)
    page.rule((top, D1, top + rows - 1, LAST), f"=AND({used},$A{top + 1}=1)", bg_color=BAND, bottom=1, bottom_color=LINE)
    page.rule((top, D1, top + rows - 1, LAST), f"={used}", bottom=1, bottom_color=LINE)


def _week(page: Page) -> None:
    """Day by day: empty slots, then who plays (P) and who sits (S), the best players first."""
    row = WEEK
    _bar(page, row, WHO, LAST, "1   Which nights leave slots empty")
    _header(page, row + 1, ["Best players first", "Position,|team", "Score", "Games", "Plays", "Sits", "Points", "Missed|in a row", "EFF"])
    _day_heads(page, row + 1)
    top, team = row + 3, "AND(FanShow,FanCount>0)"
    lines = (("Empty slots", "FanSlots-SUM({plays})", M1 + 2), ("My players with a game", "SUM({has})", M1 + 1), ("Left on the bench", "SUM({has})-SUM({plays})", M1 + 3))
    for i, (label, formula, total) in enumerate(lines):
        look = {"bg_color": GROUP, "bold": True, "bottom": 1, "bottom_color": NAVY if i == 2 else LINE}
        for c in range(WHO, D1):
            page.write(top + i, c, label if c == WHO else None, page.fmt(**look))
        days = xl_range_abs(top + i, D1, top + i, LAST)
        page.write(top + i, WHERE, (f'=IF({team},SUM({days}),"")', ""), page.fmt(**look, align="center", num_format='0" in all"'))
        for d in range(SHOWN):
            count = formula.format(has=HAS.down(d), plays=PLAYS.down(d, 1))
            none = f'IF({DAY.at(2, d)}=0,"-",{count})'
            page.write(top + i, D1 + d, (f'=IF(AND({team},{d}<FanDays),{none},"")', ""), page.fmt(align="center", bold=True))
    first = top + len(lines)
    for k in range(MINE):
        place, look = first + k, {**band(k, "table" if k == MINE - 1 else ""), "align": "center"}
        player, value = BEST.at(k, 2), BEST.at(k, 3)
        known = f"AND(FanShow,{BEST.at(k, 1)}>0)"
        page.write(place, WHO, (f'=IF({known},{_of("player", player)},"")', ""), page.fmt(**{**look, "align": "left"}, bold=True))
        page.write(place, WHERE, (f'=IF({known},{_position_and_team(f"INDEX({ROSTER.down(8)},{BEST.at(k, 1)})", player)},"")', ""), page.fmt(**look))
        for c, (formula, form) in enumerate((
            (value, "0.0"), (BEST.at(k, 20), "0"), (BEST.at(k, 21), "0"), (f"{BEST.at(k, 20)}-{BEST.at(k, 21)}", "0"), (f"{BEST.at(k, 21)}*{value}", "0.0"),
            (f'IF({_of("missed", player)}="","",{_of("missed", player)})', "0"), (_efficiency(player), "0.0")), start=M1):
            page.write(place, c, (f'=IF({known},{formula},"")', ""), page.fmt(**look, num_format=form))
        for d in range(SHOWN):
            page.write(place, D1 + d, (f'=IF(AND({known},{d}<FanDays),IF({HAS.at(k, d)}=0,"",IF({PLAYS.at(k + 1, d)}=1,"P","S")),"")', ""), page.fmt(align="center"))
    area, cell = (first, D1, first + MINE - 1, LAST), xl_rowcol_to_cell(first, D1)
    page.mark(area, f'={cell}="S"', False)
    page.mark(area, f'={cell}="P"', True)
    number = xl_rowcol_to_cell(top, D1)
    page.mark((top, D1, top, LAST), f"=AND(ISNUMBER({number}),{number}>0)", False)
    page.rule((top, D1, top + 2, LAST), f'={xl_col_to_name(D1)}${row + 2}<>""', bg_color=GROUP)
    _bands(page, first, MINE, row + 1)
    page.write(first + MINE, WHO, "P: plays.  S: sits, because better players fill the slots.  Missed: games missed in a row.  -: no NBA games.", page.note)


def _drops(page: Page) -> None:
    """Who to drop, cheapest first."""
    row = DROPS
    _bar(page, row, WHO, LAST, "2   Who to drop: the cheapest first, over the next 4 weeks")
    wide = (D1, D1 + 1)
    _header(page, row + 1, ["Player", "Points|lost", "Score", "Season", "Last 10", "Last|season", "Against|position", "Against|league", "Missed|in a row", "", "", "Why", *[""] * (LAST - D1 - 2)], left=(WHO, D1 + 2))
    for i, text in enumerate(("", "EFF")):
        page.write(row + 1 + i, wide[0], text, page.fmt(bg_color=BLUE, font_color="white", bold=True, align="center"), wide[1])
    for i in range(MINE):
        r, look = row + 3 + i, {**band(i, "table" if i == MINE - 1 else ""), "align": "center"}
        place = ORDER.at(i, 1)
        known = f"AND(FanWeeks,{place}>0)"
        page.write(r, WHO, (f'=IF({known},{_of("player", ORDER.at(i, 2))},"")', ""), page.fmt(**{**look, "align": "left"}, bold=True))
        shown = f'IF(${xl_col_to_name(WHO)}{r + 1}="","",{{}})'
        plus = "+0.0;-0.0;0.0"
        for c, (formula, form) in enumerate((
            (f"INDEX({BEST.down(18)},{place})", "0.0"), (f"INDEX({BEST.down(3)},{place})", "0.0"), (ORDER.at(i, 6), "0.0"), (ORDER.at(i, 7), "0.0"), (ORDER.at(i, 8), "0.0"),
            (ORDER.at(i, 10), plus), (ORDER.at(i, 11), plus), (ORDER.at(i, 12), "0")), start=WHERE):
            page.write(r, c, ("=" + shown.format(formula), ""), page.fmt(**look, num_format=form, bold=c == WHERE))
        page.write(r, wide[0], ("=" + shown.format(_efficiency(ORDER.at(i, 2))), ""), page.fmt(**look, num_format="0.0"), wide[1])
        page.write(r, wide[1] + 1, ("=" + shown.format(ORDER.at(i, 22)), ""), page.fmt(**{**look, "align": "left"}), LAST)
    ten, season = (xl_rowcol_to_cell(row + 3, c) for c in (M1 + 2, M1 + 1))
    for sign, factor, arrow, good in ((">", 1.1, "▲", True), ("<", 0.9, "▼", False)):
        page.mark((row + 3, M1 + 2, row + 2 + MINE, M1 + 2), f"=AND(ISNUMBER({ten}),ISNUMBER({season}),{ten}{sign}=IF({season}<0,{2 - factor:.1f},{factor})*{season},{ten}{sign}{season})", good, f'"{arrow}" 0.0')
    page.write(row + 3 + MINE, WHO, f"Points lost: after your other players have moved up.  ▲ ▼ 10% above or below the season.  Against: the average of players with {REGULAR} or more minutes, at the first position shown or in the league.", page.note)


def _adds(page: Page) -> None:
    """Whom to add: the points a player brings on days when a slot is open or a weaker player would play."""
    row, bold, side = SUGGESTED, page.fmt(bold=True), page.fmt(bold=True, align="right", indent=1)
    at = {name: place[:2] for name, place in PICKS.items()}
    _bar(page, row, WHO, LAST, "3   Whom to add: the most points in your lineups on these days")
    page.write(row + 1, WHO, "After dropping", bold)
    page.pick("DropPick", *at["DropPick"], "", "=MyPlayers", "Pick one of your players, or clear the cell.", last=M1 + 1, refuse=False, named=False)
    page.write(row + 2, WHO, "Position", bold)
    page.pick("AddPosition", *at["AddPosition"], "All", ["All", "G", "F", "C"], "Pick All, G, F or C.", named=False)
    page.write(row + 1, M1 + 2, "Score at most", side, M1 + 4)
    page.write(row + 2, M1 + 2, f"Include {LONG}+ missed", side, M1 + 4)
    _type(page, "Fantasy!" + xl_rowcol_to_cell(*at["AddMost"]), "", {"validate": "decimal", "criteria": ">=", "value": 0, "error_title": "Not a number", "error_message": "Type a number, or clear the cell.",
          "input_title": "Hides the stars", "input_message": "They are on other teams anyway. Try 30. Blank: no limit."}, "AddMost", align="center")
    page.pick("AddLong", *at["AddLong"], "No", ["No", "Yes"], "Pick No or Yes.", named=False)
    page.write(row + 1, D1, (
        '=IF(NOT(FanShow),"",IF(FanDropNobody,"That player is not on your team. Nobody is dropped.",'
        f'IF(FanDrop>0,"Without "&{_of("player", "DroppedAt")}&" you lose "&TEXT(FanDropLoss,"0.0")&" points in 4 weeks.",'
        'IF(FanUsed<FanPlaces,FanPlaces-FanUsed&" of "&FanPlaces&" places are free.",'
        f'"Your "&FanPlaces&" places are full. Pick whom to drop."))))', ""), page.fmt(font_color=NOTE, indent=1))
    page.rule((row + 1, D1, row + 1, D1), '=OR(FanDropNobody,AND(FanDrop=0,FanUsed>=FanPlaces))', font_color=WARNING)
    page.write(row + 2, D1, ('=IF(AND(TRIM(AddMost)<>"",NOT(ISNUMBER(AddMost))),"Score at most: not a number. No limit.",'
                             f'IF(AND(FanShow,{xl_rowcol_to_cell(row + 5, WHO)}=""),"Nobody adds points on these days.",'
                             'IF(AND(FanShow,TRIM(AddMost)=""),"Only stars? Type 30 at Score at most to hide them.","")))', ""), page.fmt(font_color=NOTE, indent=1))

    _header(page, row + 3, ["Player", "Position,|team", "Points|added", "Net gain|4 weeks", "Score", "Games", "Fills|empty", "Missed|in a row", "EFF"])
    _day_heads(page, row + 3)
    top = row + 5
    for i in range(ADDS):
        r, look = top + i, {**band(i, "table" if i == ADDS - 1 else ""), "align": "center"}
        player = ADD.at(i, 2)
        known = f"{player}>0"
        page.write(r, WHO, (f'=IF({known},{_of("player", player)},"")', ""), page.fmt(**{**look, "align": "left"}, bold=True))
        page.write(r, WHERE, (f"={ADD.at(i, 11)}", ""), page.fmt(**look))
        for c, (source, form) in enumerate(((6, "0.0"), (7, "+0.0;-0.0;0.0"), (3, "0.0"), (8, "0"), (9, "0"), (10, "0")), start=M1):
            page.write(r, c, (f'=IF({known},{ADD.at(i, source)},"")', ""), page.fmt(**look, num_format=form, bold=c == M1))
        page.write(r, EFF, (f'=IF({known},{_efficiency(player)},"")', ""), page.fmt(**look, num_format="0.0"))
        for d in range(SHOWN):
            has, slot, beat = (f"INDEX({b.down(d)},{ADD.at(i, c)})" for b, c in ((PLAYS_ON, 4), (OPEN, 5), (BEAT, 5)))
            page.write(r, D1 + d, (f'=IF(AND({known},{d}<FanDays),IF({has}=0,"",IF({slot}=1,"+",IF({ADD.at(i, 3)}>{beat},"P","S"))),"")', ""), page.fmt(align="center"))
    area, cell = (top, D1, top + ADDS - 1, LAST), xl_rowcol_to_cell(top, D1)
    page.mark(area, f'={cell}="+"', True)
    _bands(page, top, ADDS, row + 3)
    page.write(top + ADDS, WHO, "+: fills an empty slot.  P: plays instead of a weaker player.  S: would sit.  Is a player taken? Type the name under Not available: the list fills up again.", page.note)


def _notes(page: Page) -> None:
    row = SUGGESTED + 7 + ADDS
    _bar(page, row, WHO, LAST, "What the numbers mean")
    for i, (word, meaning) in enumerate((
        ("Score", "What to expect per game with the scoring that counts: 70% season average and 30% last 10 games. Last season counts as 10 more games of the season average."),
        ("Plays and sits", "Every day the best players that fit your slots play. A player with two positions takes the slot that helps most."),
        ("Points lost", "How much less your lineups score in 28 days without this player, when the others fill the gap as well as they can."),
        ("Points added", "On every day the score of the new player, minus the player pushed out of the lineup. In an empty slot the score counts in full."),
        ("Net gain, 4 weeks", "Points added in 28 days, minus the points lost by the drop you picked."),
        ("EFF", "Efficiency per game this season: points, rebounds, assists, steals and blocks, minus missed shots, missed free throws and turnovers."),
        ("Injuries", f"The data has no injury reports. From {LONG} games missed in a row, column E asks: put an x under Injured if the player takes no place, or the sheet counts on them."),
        ("Games", "Lineups count regular-season games, today's even after they started: then type tomorrow as the first day. Season, Last 10 and EFF count every game."),
        ("Moving a name", "Copy it, paste it, then press Delete in the old cell. Dragging or cutting works as well, but Excel then takes the color and the list of the old cell along."),
        ("A new version", f"Copy {COPY} here, and paste it at the same place in the new workbook with Paste Special > Values. Then pick the points that count ({COUNTS_AT}) and the settings on its Start sheet again."),
    ), start=1):
        page.write(row + i, WHO, word, page.fmt(bold=True))
        page.write(row + i, WHERE, meaning)
    page.ws.print_area(0, 0, row + 11, LAST)


SHEET = Sheet("Fantasy", "Your fantasy team in a points league: which nights leave slots empty, whom to drop and whom to add. Slots and points can be changed.", write, (STATE, WHOSE))
CALCULATIONS = Sheet("FantasyCalc", "", calculate, tab=RED_TAB, typed=(
    Typed("Dropped", ["DropPick"]), Typed("Mine", [IN_PLAYERS.at(i) for i in range(MINE)]), Typed("Gone", [IN_GONE.at(i) for i in range(TAKEN)])))
