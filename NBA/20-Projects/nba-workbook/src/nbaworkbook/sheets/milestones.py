"""The Milestones sheet: the main players of a game, and for every statistic ten steps such as 20+ with how often each
player reached them. The step that the average reaches is green, a safer one has a dashed border. On the right a summary.

The Lists sheet goes from the game to the numbers: the players of both teams in order, the 16 players of the tables with the
place of their games in PlayerGames, then one cell per question for each of the 208 rows of the tables. The games of a
player stand together in PlayerGames, the newest first, so all counting is done from the player's first row to the last.
Only the search for these two rows reads a whole column.
"""

from __future__ import annotations

from xlsxwriter.utility import xl_range_abs, xl_rowcol_to_cell

from . import names
from .matchup import AWAY, AWAY_PALE, HOME, HOME_PALE, game_problem, game_time, game_values
from .matchup_props import AWAY_TINT, HOME_TINT
from .stats import PLAYER_STATS
from .style import BLUE, GOOD, LINE, LONG, NAVY, NO_DATA, NOTE, PANEL, TYPE_A_NAME, WARNING, Column, Page, Sheet, Typed, Value, band

MAIN, ROSTER = 8, 30                        # main players of a team, players in the list of a team
SLOTS = 2 * MAIN                            # the players of a table: the away team first
FEW = 5                                     # under 5 games: grey
CHOICES = ("This season", "Last 5 games", "Last 10 games", "Last 20 games", "Against opponent")
LAST_GAMES, USUAL, VERSUS = (5, 10, 20), 3, 5
SEASONS = (("This season", 1), ("Last 2 seasons", 2), ("Last 3 seasons", 3), ("Last 5 seasons", 5), ("All loaded seasons", 0))
USUAL_SEASONS = 3
AUTOMATIC, UNITS = "Automatic", (1, 2, 5)   # points in steps of
BIG, SMALL, LIMIT = 5, 2, 15                # automatic: steps of 5 for a player with an average of 15 or more
FAINT = "#6F7886"                           # the steps never reached: quiet, but still easy to read
OFTEN = 6                                   # of 10 games: how often a safer step was reached at least
SORTED = "The PlayerGames sheet was sorted. There, click Data > Clear (next to Sort), then Data > Refresh All."
SIZES = f"Steps of {BIG}, or of {SMALL} for a player whose averages are all under {LIMIT}"
FEWER = "Fewer is better. Green and dashed only say how often."
# Name, column of PlayerGames ("": the chosen fantasy scoring), steps shown
GROUPS = (
    ("Points", "pts", 10), ("Rebounds", "reb", 10), ("Assists", "ast", 10), ("Threes made", "fg3m", 10), ("Points + rebounds + assists", "pra", 10),
    ("Points + rebounds", "pr", 10), ("Points + assists", "pa", 10), ("Rebounds + assists", "ra", 10), ("Steals", "stl", 5), ("Blocks", "blk", 5),
    ("Steals + blocks", "sb", 5), ("Turnovers", "tov", 5), ("Fantasy points", "", 10))
POINTS = ("pts", "pra", "pr", "pa", "")     # the statistics with larger steps
SHORT = [next(label for label, k in PLAYER_STATS if k == (f"{key}_pg" if key else "")) for _, key, _ in GROUPS]
LINES = len(GROUPS) * SLOTS                 # the rows of all tables: 16 for each statistic

# The columns, from 0. Column 0 is hidden: the number of the row, from 1 to 208
PLAYER, TEAM, MEANS, OWN, STEPS, SUMMARY = 1, 2, range(3, 8), 8, range(9, 19), range(20, 27)
RIGHT, LAST, LISTED = STEPS[-1], SUMMARY[-1], SUMMARY[-1] + 1       # LISTED, hidden: the row of the tables that a line of the summary shows
WIDTHS = (33, 6.5, *[8] * 5, 16.5, *[11.3] * 10, 2.5, 33, 6.5, 27, 11, 10, 9, 10)
# The rows
LABELS, PICKS, MESSAGE, LEGEND, JUMP, HEAD = range(1, 7)
MEN = range(HEAD + 2, HEAD + 2 + MAIN)
BARS = [MEN[-1] + 2 + (SLOTS + 2) * g for g in range(len(GROUPS))]
NOTES = BARS[-1] + SLOTS + 3
# First and last column of the name, the position, the minutes, the swap and whether it counts
SIDES = (("Away", 0, ((1, 1), (2, 2), (3, 3), (4, 6), (7, 7))), ("Home", MAIN, ((9, 10), (11, 11), (12, 12), (13, 15), (16, 16))))


def _row(line: int) -> int:
    """The row on the sheet of a line of the tables, from 1 to 208."""
    g, slot = divmod(line - 1, SLOTS)
    return BARS[g] + 2 + slot


def _at(name: str, n: object) -> str:
    return f"INDEX({name},{n})"


# ---------------------------------------------------------------- the players
def _roster(side: str, k: int) -> dict[str, str]:
    """The players of one team: their rows in FantasyPlayers, a number that sorts them, and the sorted rows and names. The first
    8 are the main players, the others are the list to swap from. The number: first who is ready (has played this season and
    has not missed 5 games in a row), then most expected minutes, whoever has none last, then the player ID in the last 8 digits."""
    team, row = f"Ms{side}ID", _at(f"Ms{side}Rows", k)
    column = "FantasyPlayers[team_id]"
    find = f"MATCH({team},{column},0)" if k == 1 else f"{{above}}+MATCH({team},INDEX({column},{{above}}+1):INDEX({column},ROWS({column})),0)"
    minutes, player = _at("FantasyPlayers[mix_min]", row), _at("FantasyPlayers[player_id]", row)
    return {
        f"Ms{side}Rows": f'IF({team}="","",IFERROR({find},""))',
        f"Ms{side}Keys": f'IF({row}="","",IF(AND(COUNTIF(PlayerForm[player_id],{player})>0,N({_at("FantasyPlayers[missed]", row)})<{LONG}),0,1E+13)'
                         f'+1E+8*IF({minutes}="",99999,90000-ROUND(1000*{minutes},0))+MOD(0+{player},1E+8))',
        f"Ms{side}Listed": f'IF({k}>Ms{side}Count,"",INDEX(Ms{side}Rows,MATCH(SMALL(Ms{side}Keys,{k}),Ms{side}Keys,0)))',
        f"Ms{side}Names": f'IF({k}>Ms{side}Count,"",{_at("FantasyPlayers[player]", _at(f"Ms{side}Listed", k))})',
    }


def games(column: str, first: str, last: str, place: str = "MsScoring") -> str:
    """Formula: a column of PlayerGames from one row to another. "": the column with the number `place`, here the fantasy points."""
    return ":".join(f"INDEX(PlayerGames[{column}],{r})" if column else f"INDEX(PlayerGames[#Data],{r},{place})" for r in (first, last))


def _met(slot: int) -> tuple[str, str]:
    """The rows of the player's games in the seasons that count against the opponent, and the opponent's short name."""
    first = _at("MsFirst", slot)
    return (first, f'{first}+{_at("MsRecentGames", slot)}-1'), _rival(slot)


def _rival(slot: int) -> str:
    return "MsHomeCode" if slot <= MAIN else "MsAwayCode"


def _man(n: int) -> dict[str, str]:
    """The 16 players of the tables: 1 to 8 away, 9 to 16 home."""
    side, k = ("Away", n) if n <= MAIN else ("Home", n - MAIN)
    first_of_team = n - k + 1
    wish, man, missed = _at("MsWishes", n), _at("MsMen", n), f'N({_at("FantasyPlayers[missed]", _at("MsMen", n))})'
    first, count, last = _at("MsFirst", n), _at("MsPlayed", n), _at("MsLast", n)
    typed = names.of_player("player", _at("MsSwapAt", n))
    above = f'+COUNTIF({_at("MsWishes", first_of_team)}:{_at("MsWishes", n - 1)},{wish})' if k > 1 else ""
    whole, end = "PlayerGames[player_id]", f"{first}+{count}-1"
    order = "PlayerGames[game_order]"
    those, orders = games("player_id", first, end), games("game_order", first, end)
    return {
        # Rows of FantasyPlayers: the main player, and the one in the yellow cell. 0: not on this team
        "MsMains": f'IF({k}>Ms{side}Count,"",INDEX(Ms{side}Listed,{k}))',
        "MsWishes": f'IF(OR(Ms{side}ID="",{_at("MsSwapText", n)}=""),"",IF(N({_at("MsSwapAt", n)})<1,0,IFERROR(INDEX(Ms{side}Listed,MATCH({typed},Ms{side}Names,0)),0)))',
        # Why a swap does not count. 0: it does, or there is none, 1: not on this team, 2: a main player, or chosen above
        "MsFaults": f'IF({wish}="",0,IF({wish}=0,1,IF(COUNTIF({_at("MsMains", first_of_team)}:{_at("MsMains", first_of_team + MAIN - 1)},{wish}){above}>0,2,0)))',
        "MsMen": f'IF(AND({wish}<>"",{_at("MsFaults", n)}=0),{wish},{_at("MsMains", n)})',
        "MsNames": f'IF({man}="","",{_name(man)})',
        # The player's games in PlayerGames: the first row, how many, whether they stand together with the newest first, and the last
        # row. When one of the 16 does not stand so, somebody sorted the sheet: then nobody gets numbers, as they could be wrong
        "MsFirst": f'IF({man}="",0,IFERROR(MATCH({_at("FantasyPlayers[player_id]", man)},{whole},0),0))',
        "MsPlayed": f"IF({first}=0,0,COUNTIF({whole},INDEX({whole},{first})))",
        "MsTogether": f"IF({count}<2,1,IF({end}>ROWS({whole}),0,IF(COUNTIF({those},INDEX({whole},{first}))<{count},0,"
                      f"IFERROR(IF(AND(INDEX({order},{first})=MAX({orders}),INDEX({order},{end})=MIN({orders})),1,0),1))))",
        "MsLast": f'IF(OR({first}=0,COUNTIF(MsTogether,0)>0),0,{end})',
        # This season, and in the seasons that count against the opponent
        **{name: f'IF({last}=0,0,COUNTIF({games("season", first, last)},">="&{since}))' for name, since in (("MsSeasonGames", "CurrentSeason"), ("MsRecentGames", "MsSince"))},
    }


def _name(row: str) -> str:
    """Formula: the name of a player, with the games missed. `row`: in FantasyPlayers."""
    missed = f'INDEX(FantasyPlayers[missed],{row})'
    return f'INDEX(FantasyPlayers[player],{row})&IF(N({missed})>={LONG}," (missed "&{missed}&")","")'


def _count(i: int) -> str:
    """The number of games behind each of the five averages of each player."""
    n, k = divmod(i - 1, len(CHOICES))
    season, (rows, rival) = _at("MsSeasonGames", n + 1), _met(n + 1)
    if k == VERSUS - 1:
        return f'IF({_at("MsRecentGames", n + 1)}=0,0,COUNTIF({games("opponent", *rows)},{rival}))'
    return season if k == 0 else f"MIN({LAST_GAMES[k - 1]},{season})"


# ---------------------------------------------------------------- the rows of the tables
# The rules of the steps. Tonight Milestones has the same, so they get the cells and names to read. Steps are counted from 1: with steps of 5, the third one is 15+
def reached(values: str, number: str, opponents: str, rival: str) -> str:
    """Formula: in how many games the player had this number or more. `rival`: "*" counts the games against any team."""
    return f'COUNTIFS({values},">="&{number},{opponents},{rival})'


def step_text(number: str, n: str, times: str) -> str:
    """Formula: 20+  7/10, or only 20+ without a game."""
    return f'{number}&"+"&IF({n}=0,"","  "&{times}&"/"&{n})'


def usual_unit(means: str) -> str:
    """Formula: the size of the steps for points, which follows from the five averages of the player."""
    return f"IF(ROUND(MAX({means}),9)>={LIMIT},{BIG},{SMALL})"


def middle(means: str, unit: str) -> str:
    """Formula: the first of ten steps around the five averages."""
    return f"MAX(1,INT(ROUND((MIN({means})+MAX({means}))/2/{unit},9))-{len(STEPS) // 2 - 1})"


def green_step(means: str, which: str, n: str, unit: str) -> str:
    """Formula: the highest step at or below the average that counts, 0 for none. `n`: its games."""
    return f"IF({n}=0,0,MAX(0,INT(ROUND(INDEX({means},{which})/{unit},9))))"


def safer_step(which: str, n: str, unit: str, green: str, hits: str, values: str, opponents: str, rival: str) -> str:
    """Formula: the next step to the left that was reached more often than green (`hits`), and often enough. Without a green step it can only be the first one."""
    enough = f"MAX({hits}+1,INT(({OFTEN}*{n}+9)/10))"                                       # games: more than green, and at least 60%
    # LARGE takes one column only: the games against others become 0 here, far below all games against the opponent
    large = f"IF({which}={VERSUS},SUMPRODUCT(LARGE(({opponents}={rival})*({values}+1000),{enough}))-1000,LARGE({values},{enough}))"
    return f"IF({n}=0,0,IF({enough}>{n},0,MAX(0,MIN(MAX(1,{green}),INT(ROUND({large}/{unit},9))))))"


def first_step(green: str, safe: str, around: str, back: str) -> str:
    """Formula: the first step shown. `around`: the one around the averages, but with green and one step above it, and with the safer one if both fit. `back`: 2 minus the steps shown."""
    return f"IF({green}=0,IF({safe}=0,{around},1),MAX(1,MIN(MAX({around},{green}+{back}),IF(AND({safe}>0,{safe}>={green}+{back}),{safe},{green}))))"


def _reached(i: int, number: str) -> str:
    g, slot = divmod(i - 1, SLOTS)
    rows = _at("MsFirst", slot + 1), _at("MsTo", i)
    return reached(games(GROUPS[g][1], *rows), number, games("opponent", *rows), _at("MsRivals", i))


def _line(i: int) -> dict[str, str]:
    """What the steps of row i need."""
    g, slot = divmod(i - 1, SLOTS)
    slot += 1
    _, key, shown = GROUPS[g]
    r = _row(i)
    means = f"Milestones!{xl_range_abs(r, MEANS[0], r, MEANS[-1])}"
    which, n, unit, green, hits, safe = (_at(name, i) for name in ("MsWhich", "MsGames", "MsUnits", "MsGreen", "MsGreenHits", "MsSafe"))
    first, to = _at("MsFirst", slot), _at("MsTo", i)
    return {
        "MsWhich": f'IF(MsOwn{i}="",MsBy,IFERROR(MATCH(MsOwn{i},MsChoices,0),MsBy))',
        "MsGames": _at("MsCounts", f"{(slot - 1) * len(CHOICES)}+{which}"),
        # The games that count: down to which row of PlayerGames, and against whom. "*": any team
        "MsTo": f"{first}+IF({which}={VERSUS},{_at('MsRecentGames', slot)},{n})-1",
        "MsRivals": f'IF({which}={VERSUS},{_rival(slot)},"*")',
        "MsUnits": f"IF(MsUnit>0,MsUnit,{usual_unit(means)})" if key in POINTS else "1",
        "MsGreen": green_step(means, which, n, unit),
        "MsGreenHits": f"IF({green}=0,0,{_reached(i, f'{green}*{unit}')})",
        "MsSafe": safer_step(which, n, unit, green, hits, games(key, first, to), games("opponent", first, to), _rival(slot)),
        "MsSafeHits": f"IF({safe}=0,0,{_reached(i, f'{safe}*{unit}')})",
        "MsStart": first_step(green, safe, middle(means, unit) if shown == len(STEPS) else "1", str(2 - shown)),
    }


def _columns(cells, count: int, shown: dict[str, object] | None = None) -> list[Column]:
    """Columns side by side: `cells` gives the formulas of one row, `shown` the results that are not empty before the first refresh."""
    rows = [cells(n) for n in range(1, count + 1)]
    return [Column(name, ["=" + row[name] for row in rows], name, (shown or {}).get(name, "")) for name in rows[0]]


def _unit_shown(i: int) -> int:
    return SMALL if GROUPS[(i - 1) // SLOTS][1] in POINTS else 1


def _problems() -> str:
    """Formula: what is wrong with the yellow cells or the data, one text after the other, with two spaces before each."""
    def unknown(pick: str, listed: str, text: str) -> str:
        return f'IF({pick}="","",IF(ISNA(MATCH({pick},{listed},0)),"  {text}",""))'
    bad = 'COUNTIF(MsFaults,">0")'
    return "&".join((
        'IF(MsProblem<>"","  "&MsProblem,IF(AND(NOT(MsOwnPick),MsAwayPick&MsHomePick<>""),"  Pick both teams from the list. Until then, the upcoming game is shown.",""))',
        unknown("MsByPick", "MsChoices", f"Highlight by: not in the list. {CHOICES[USUAL - 1]} is used."),
        unknown("MsVsPick", "MsSeasonsList", f"Against opponent: not in the list. {SEASONS[USUAL_SEASONS - 1][0]} is used."),
        f'IF(OR(MsUnit>0,MsStepPick="",MsStepPick="{AUTOMATIC}"),"","  Points in steps of: pick {AUTOMATIC}, 1, 2 or 5. {AUTOMATIC} is used.")',
        f'IF(COUNTIF(MsTogether,0)=0,"","  {SORTED}")',
        f'IF(MsFault=0,"","  Swap for: """&CHOOSE(MsFault,{",".join(f"MsSwap{n}" for n in range(1, SLOTS + 1))})&""" is "&IF(INDEX(MsFaults,MsFault)=1,"not on this team",'
        f'"already a main player or chosen above")&" and does not count."&IF({bad}=1,"",IF({bad}=2,"  One more does not count.","  "&{bad}-1&" more do not count.")))'))


COLUMNS = (
    Column("MsChoices", list(CHOICES), "MsChoices"),
    Column("MsStatistics", [name for name, *_ in GROUPS], "MsStatistics"),
    Column("MsSeasonsList", [text for text, _ in SEASONS], "MsSeasonsList"),
    *(column for side in ("Away", "Home") for column in _columns(lambda k, side=side: _roster(side, k), ROSTER)),
    *_columns(_man, SLOTS, {"MsTogether": 1}),
    Column("MsCounts", ["=" + _count(i) for i in range(1, SLOTS * len(CHOICES) + 1)], "MsCounts", 0),
    *_columns(_line, LINES, {"MsWhich": USUAL, "MsTo": -1, "MsRivals": "*", "MsUnits": [_unit_shown(i) for i in range(1, LINES + 1)], "MsStart": 1}),
)
_units = "{" + ",".join(map(str, UNITS)) + "}"
_mine = xl_range_abs(BARS[0], OWN, BARS[-1] + SLOTS + 1, OWN)
VALUES = (
    *game_values("Ms"),
    Value("MsProblem", "=" + game_problem("Ms"), NO_DATA),
    *(Value(f"Ms{side}Count", f"=COUNT(Ms{side}Rows)", 0) for side in ("Away", "Home")),
    Value("MsBy", f'=IF(MsByPick="",{USUAL},IFERROR(MATCH(MsByPick,MsChoices,0),{USUAL}))', USUAL),
    # The first season that counts against the opponent. 0: all
    Value("MsBack", f'=INDEX({{{",".join(str(n) for _, n in SEASONS)}}},IF(MsVsPick="",{USUAL_SEASONS},IFERROR(MATCH(MsVsPick,MsSeasonsList,0),{USUAL_SEASONS})))', 3),
    Value("MsSince", "=IF(OR(MsBack=0,N(CurrentSeason)=0),0,CurrentSeason-MsBack+1)", 0),
    # The steps picked for points. 0: automatic
    Value("MsUnit", f"=IFERROR(INDEX({_units},MATCH(VALUE(MsStepPick),{_units},0)),0)", 0),
    # The place of the fantasy points in PlayerGames. Empty without a game: nobody needs it, and it depends on the files
    Value("MsScoring", '=IF(MsAwayID="","",IFERROR(MATCH("fp_"&ScoringName,PlayerGames[#Headers],0),""))'),
    Value("MsOwnChoices", f"=SUMPRODUCT(COUNTIF(Milestones!{_mine},MsChoices))", 0),
    Value("MsFault", '=IF(SUM(MsFaults)=0,0,MIN(IFERROR(MATCH(1,MsFaults,0),99),IFERROR(MATCH(2,MsFaults,0),99)))', 0),
    Value("MsProblems", "=" + _problems(), f"  {NO_DATA}"),
    # The games of each team this season
    *(Value(f"Ms{side}Games", f'=IF(Ms{side}ID="","",SUMIFS(TeamForm[games],TeamForm[team_id],Ms{side}ID,TeamForm[season],CurrentSeason,TeamForm[split],"SEASON"))') for side in ("Away", "Home")),
    # Players in each table
    Value("MsAwayMen", f"=MIN({MAIN},MsAwayCount)", 0),
    Value("MsTableMen", f"=MsAwayMen+MIN({MAIN},MsHomeCount)", 0),
)


# ---------------------------------------------------------------- the sheet
def write(page: Page) -> None:
    ws = page.ws
    page.title("Milestones", LAST, through=True)
    ws.set_column(0, 0, None, None, {"hidden": True})
    for c, width in enumerate(WIDTHS, start=1):
        ws.set_column(c, c, width)
    ws.set_column(LISTED, LISTED, None, None, {"hidden": True})
    ws.freeze_panes(HEAD, 0)
    ws.set_zoom(85)                         # so that a laptop shows all steps
    for side in ("Away", "Home"):           # whom to swap in: the names after the main players, without the empty cells below them
        first, col, last, _ = page.book.areas[f"Ms{side}Names"]
        page.book.wb.define_name(f"Ms{side}List", f"=Lists!{xl_rowcol_to_cell(first + MAIN, col, True, True)}:INDEX(Lists!{xl_range_abs(first, col, last, col)},MAX({MAIN + 1},Ms{side}Count))")
    _picks(page)
    _legend(page)
    _men(page)
    for g in range(len(GROUPS)):
        _table(page, g)
    _marks(page)
    _summary(page)
    for r, text in enumerate(NOTE_TEXTS, start=NOTES):
        page.write(r, PLAYER, text, page.note)
    ws.print_area(0, PLAYER, r, RIGHT)      # without the summary
    ws.repeat_rows(BARS[0] + 1)             # the heads, which are the same for all tables


def _cell(page: Page, row: int, c: int, text, last: int | None = None, color: str = BLUE, **more) -> None:
    page.write(row, c, text, page.fmt(**{"bg_color": color, "font_color": "white", "bold": True, "align": "center", "valign": "vcenter", **more}), last if last and last > c else None)


def _picks(page: Page) -> None:
    """The yellow cells on top, what is wrong with them, and links to the tables. These rows stay in view."""
    ws, bold = page.ws, page.fmt(bold=True)
    page.write(0, STEPS[0], ('=IF(MsAwayID="","",MsAwayCode&" at "&MsHomeCode)', ""), page.fmt(bg_color=NAVY, font_color="white", bold=True, font_size=14, valign="vcenter"))
    for c, text in ((PLAYER, "Upcoming game (empty: the next one)"), (3, "Or two teams: away"), (6, "home"), (9, "Highlight by"), (11, "Against opponent"), (13, "Points in steps of")):
        page.write(LABELS, c, text, bold)
    ws.set_row(PICKS, 20)
    team = "Pick a team from the list, or clear the cell."
    page.pick("MsGamePick", PICKS, PLAYER, "", "=GameList", "Pick a game from the list, or clear the cell.")
    page.pick("MsAwayPick", PICKS, 3, "", "=TeamList", team, last=5)
    page.pick("MsHomePick", PICKS, 6, "", "=TeamList", team, last=8)
    page.pick("MsByPick", PICKS, 9, CHOICES[USUAL - 1], "=MsChoices", "Pick one of the five averages from the list.", last=10)
    page.pick("MsVsPick", PICKS, 11, SEASONS[USUAL_SEASONS - 1][0], "=MsSeasonsList", "Pick from the list how far back the games against the opponent go.", last=12)
    page.pick("MsStepPick", PICKS, 13, AUTOMATIC, [AUTOMATIC, *UNITS], "Pick Automatic, 1, 2 or 5.", last=14)
    page.write(LABELS, 15, ('=IF(MsOwnChoices=0,"",MsOwnChoices&IF(MsOwnChoices=1," row has its"," rows have their")&" own choice")', ""), page.fmt(bold=True, indent=1))
    page.write(PICKS, 15, ('=IF(OR(MsSince=0,HistoryFrom="",N(HistoryFirst)<=MsSince),"","Single games are loaded from "&HistoryFrom&" on (see Start).")', ""),
               page.fmt(font_color=NOTE, italic=True, indent=1, valign="vcenter"))

    early = '" this season yet. Highlight by: Against opponent shows earlier games."'
    page.write(MESSAGE, PLAYER, ('=IF(COUNT(Status[data_through])=0,MsProblem,IF(MsProblems<>"",MID(MsProblems,3,2000),IF(AND(MsAwayGames=0,MsHomeGames=0),"No games"&'
                                 f'{early},IF(MsAwayGames=0,MsAwayCode&" has no games"&{early},IF(MsHomeGames=0,MsHomeCode&" has no games"&{early},"")))))', NO_DATA),
               page.fmt(bold=True, font_color=WARNING))

    ws.set_row(JUMP, 20)
    page.write(JUMP, PLAYER, "Jump to", page.fmt(bold=True, align="right", valign="vcenter", indent=1))
    look = page.fmt(font_color=BLUE, underline=1, bg_color=PANEL, align="center", valign="vcenter", border=1, border_color="#FFFFFF")
    for g, (short, (name, *_)) in enumerate(zip(SHORT, GROUPS)):
        page.link(JUMP, TEAM + g, (BARS[g], PLAYER, BARS[g] + 1 + SLOTS, PLAYER), look, short, name)
    page.link(JUMP, TEAM + len(GROUPS), (HEAD, SUMMARY[0], HEAD, LAST), look, "Summary  →", "The green and the safer step of every row", last=TEAM + len(GROUPS) + 1)
    page.link(JUMP, RIGHT - 1, (HEAD, PLAYER, HEAD, OWN - 1), look, "Main players  ↑", "The main players, and whom to swap", last=RIGHT)


GREEN_LOOK = {"bg_color": GOOD[0], "font_color": GOOD[1], "bold": True, "border": 1, "border_color": GOOD[1]}
SAFE_LOOK = {"bold": True, "font_color": BLUE, "border": 3, "border_color": BLUE}         # 3: dashed


def _legend(page: Page) -> None:
    """What the colors and lines mean, in words."""
    page.ws.set_row(LEGEND, 21)
    text, center = page.fmt(valign="vcenter", indent=1), {"align": "center", "valign": "vcenter"}
    for c, content, look in (
            (PLAYER, "20+  7/10:  20 or more in 7 of 10 games", page.fmt(valign="vcenter")), (4, "24.6", page.fmt(**center, bold=True, underline=1)), (5, "the average that counts", text),
            (8, "20+  7/10", page.fmt(**center, **GREEN_LOOK)), (9, "the step that the average reaches", text), (12, "15+  9/10", page.fmt(**center, **SAFE_LOOK)),
            (13, "safer: reached more often than green, in at least 60% of the games", text)):
        page.write(LEGEND, c, content, look)


# ---------------------------------------------------------------- the 16 players
def _side(slot: int, k: int, c: int) -> dict:
    """The colors of a row: the pale color of the team, strong on the name and the team. `slot`: 1 to 16, `k`: its place in the team."""
    home = slot > MAIN
    strong, tint = (HOME_PALE, HOME_TINT) if home else (AWAY_PALE, AWAY_TINT)
    return {"valign": "vcenter", "bg_color": strong if c in (PLAYER, TEAM) else tint if k % 2 == 0 else "#FFFFFF"}


def _edge(k: int) -> dict:
    """The lines above and below a row: a dark one between the teams and at the end. Both cells beside it have it, because the
    yellow ones bring lines of their own."""
    return {"bottom": 2 if k == MAIN else 1, "bottom_color": NAVY if k == MAIN else LINE}


def _men(page: Page) -> None:
    for r in range(HEAD, NOTES):
        page.ws.set_row(r, HEIGHT)
    for (side, before, places), color in zip(SIDES, (AWAY, HOME)):
        name = f"Ms{side}Name"
        _cell(page, HEAD, places[0][0], (f'={name}&IF(Ms{side}ID="","","  ({side.lower()})")', f"{side} team"), places[-1][1], color, font_size=13)
        for (c, end), text in zip(places, ("Main player", "Pos", "MIN", "Swap for", "Counts")):
            _cell(page, HEAD + 1, c, text, end, **({"align": "left", "indent": 1} if text in ("Main player", "Swap for") else {}))
        for k, r in enumerate(MEN, start=1):
            n = before + k
            row = _at("MsMains", n)
            cells = (_name(row), f'{_at("FantasyPlayers[position]", row)}&""', f'IF({_at("FantasyPlayers[mix_min]", row)}="","",{_at("FantasyPlayers[mix_min]", row)})', None,
                     f'IF({_at("MsWishes", n)}="","",IF({_at("MsFaults", n)}=0,"✓ yes","✗ no"))')
            for (c, end), formula in zip(places, cells):
                if formula is None:
                    page.pick(f"MsSwap{n}", r, c, "", f"=Ms{side}List", TYPE_A_NAME, last=end, refuse=False, valign="vcenter", **(_edge(k) if k == MAIN else {}))
                    continue
                look = {**_side(n, k, PLAYER if c == places[0][0] else c), **_edge(k), **({"bold": True, "indent": 1, "shrink": True} if c == places[0][0] else {"align": "center"})}
                page.write(r, c, (f'=IF({row}="","",{formula})', ""), page.fmt(**look, num_format="0.0"), end if end > c else None)
        c = places[-1][0]
        for sign, good in (("✓", True), ("✗", False)):
            page.mark((MEN[0], c, MEN[-1], c), f'=LEFT({xl_rowcol_to_cell(MEN[0], c)},1)="{sign}"', good)
    _cell(page, HEAD, OWN, ('=IF(MsGameRow="","at",IF(INDEX(UpcomingGames[neutral_site],MsGameRow)=1,"at (neutral)","at"))', "at"), color=NAVY)
    _cell(page, HEAD, RIGHT - 1, ("=" + game_time("Ms"), ""), RIGHT, NAVY, font_size=10)


# ---------------------------------------------------------------- the tables
def _table(page: Page, g: int) -> None:
    name, key, shown = GROUPS[g]
    bar = BARS[g]
    dark = {"bg_color": NAVY, "font_color": "white", "valign": "vcenter"}
    for c in range(PLAYER, OWN):            # not merged: a link to the first column would select all of them
        page.write(bar, c, name if c == PLAYER else None, page.fmt(**dark, bold=True, font_size=14, indent=1))
    page.write(bar, OWN, _remark(page, key), page.fmt(**dark, italic=True, font_size=10), RIGHT)
    edge = {"left": 1, "left_color": "#FFFFFF"}
    for c, text in enumerate(("Player", "Team", "Season", "Last 5", "Last 10", "Last 20", "vs opp.", "Highlight by"), start=PLAYER):
        _cell(page, bar + 1, c, text, **({"align": "left", "indent": 1} if c == PLAYER else edge if c in (MEANS[0], OWN) else {}))
    _cell(page, bar + 1, STEPS[0], "Steps, and in how many games each was reached", STEPS[shown - 1], **edge)
    if shown < len(STEPS):
        _cell(page, bar + 1, STEPS[shown], None, RIGHT)
    for slot in range(1, SLOTS + 1):
        i, k = g * SLOTS + slot, (slot - 1) % MAIN + 1
        r, man = _row(i), _at("MsMen", slot)
        dark = {"top": 2, "top_color": NAVY} if slot == MAIN + 1 else _edge(k) if k == MAIN else {}

        def look(c: int, **more):
            return page.fmt(**{**_side(slot, k, c), **_edge(k), **dark, "align": "center", **({"left": 1, "left_color": NAVY} if c in (MEANS[0], STEPS[0]) else {}), **more})
        page.write(r, 0, i)
        page.write(r, PLAYER, ("=" + _at("MsNames", slot), ""), look(PLAYER, bold=True, align="left", indent=1))
        page.write(r, TEAM, (f'=IF({man}="","",{"MsAwayCode" if slot <= MAIN else "MsHomeCode"})', ""), look(TEAM))
        for w, c in enumerate(MEANS, start=1):
            n, first = _at("MsCounts", (slot - 1) * len(CHOICES) + w), _at("MsFirst", slot)
            if w == VERSUS:
                rows, rival = _met(slot)
                blank, total = f'IF({man}="","","–")', f"SUMIFS({games(key, *rows)},{games('opponent', *rows)},{rival})"
            else:
                blank, total = '""', f"SUM({games(key, first, f'{first}+{n}-1')})"
            page.write(r, c, (f"=IF({n}=0,{blank},{total}/{n})", ""), look(c, num_format="0.0"))
        page.pick(f"MsOwn{i}", r, OWN, "", "=MsChoices", "Pick one of the five averages, or clear the cell: then the one at the top counts.", valign="vcenter", **dark)
        for j, c in enumerate(STEPS):
            number = f"({_at('MsStart', i)}+{j})*{_at('MsUnits', i)}"
            page.write(r, c, (f'=IF({man}="","",{step_text(number, _at("MsGames", i), _reached(i, number))})', "") if j < shown else None, look(c))


def _remark(page: Page, key: str):
    """What a reader of the table should know, in its bar."""
    steps = f'IF(MsUnit>0,"Steps of "&MsUnit,"{SIZES}")'
    if key == "":
        return f'={steps}&".  Scoring: "&SUBSTITUTE(ScoringName,"_"," ")&", picked on the Fantasy sheet"', f"{SIZES}.  Scoring: {page.book.scoring[0].replace('_', ' ')}, picked on the Fantasy sheet"
    return (f"={steps}", SIZES) if key in POINTS else FEWER if key == "tov" else None


def _marks(page: Page) -> None:
    """One set of rules for all tables. Each case has a rule of its own: LibreOffice uses only the first one that fits."""
    first, last = _row(1), _row(LINES)
    line = f"$A{first + 1}"

    def here(name: str) -> str:
        return _at(name, line)
    for w, c in enumerate(MEANS, start=1):
        counts, few = f"{here('MsWhich')}={w}", f"INDEX(MsCounts,{len(CHOICES)}*MOD({line}-1,{SLOTS})+{w})<{FEW}"
        area = (first, c, last, c)
        page.rule(area, f"=AND(N({line})>0,{counts},{few})", bold=True, underline=1, italic=True, font_color=NOTE)
        page.rule(area, f"=AND(N({line})>0,{counts})", bold=True, underline=1)
        page.rule(area, f"=AND(N({line})>0,{few})", italic=True, font_color=NOTE)
    for j, c in enumerate(STEPS):
        for name, look in (("MsGreen", GREEN_LOOK), ("MsSafe", SAFE_LOOK)):
            page.rule((first, c, last, c), f"=AND(N({line})>0,{here(name)}>0,{here(name)}={here('MsStart')}+{j})", **look)
    # The steps never reached step back
    page.rule((first, STEPS[0], last, RIGHT), f'=ISNUMBER(FIND("  0/",{xl_rowcol_to_cell(first, STEPS[0])}))', font_color=FAINT)


# ---------------------------------------------------------------- the summary
def _summary(page: Page) -> None:
    """One line for each row of the tables with a player, without gaps."""
    first, last = MEN[0], MEN[0] + LINES - 1
    _cell(page, HEAD, SUMMARY[0], "Summary: how often was the step of the average reached, and a safer one?", LAST, NAVY, align="left", indent=1, font_size=13)
    edge = {"left": 1, "left_color": "#FFFFFF"}
    dividers = {SUMMARY[2], SUMMARY[3], SUMMARY[5]}
    for c, text in zip(SUMMARY, ("Player", "Team", "Statistic", "By average", "Reached", "Safer", "Reached")):
        _cell(page, HEAD + 1, c, text, **({"align": "left", "indent": 1} if c in (SUMMARY[0], SUMMARY[2]) else {}), **(edge if c in dividers else {}))
    for k in range(1, LINES + 1):
        r = first + k - 1
        at = f"${xl_rowcol_to_cell(r, LISTED)}"
        place = f"MOD({k - 1},MsTableMen)"
        page.write(r, LISTED, (f'=IF({k}>{len(GROUPS)}*MsTableMen,"",{SLOTS}*INT({k - 1}/MsTableMen)+{place}+1+IF({place}<MsAwayMen,0,{MAIN}-MsAwayMen))', ""))
        n, green, hits, safe, often, unit = (_at(name, at) for name in ("MsGames", "MsGreen", "MsGreenHits", "MsSafe", "MsSafeHits", "MsUnits"))
        same = f"AND({green}>0,10*{hits}>={OFTEN}*{n})"
        cells = (_at("FantasyPlayers[player]", _at("MsMen", f"MOD({at}-1,{SLOTS})+1")), f"IF(MOD({at}-1,{SLOTS})<{MAIN},MsAwayCode,MsHomeCode)", _at("MsStatistics", f"INT(({at}-1)/{SLOTS})+1"),
                 f'IF({n}=0,"–",IF({green}=0,"none",{green}*{unit}&"+"))', f'IF({green}=0,"–",{hits}&" of "&{n})',
                 f'IF({n}=0,"–",IF({safe}>0,{safe}*{unit}&"+",IF({same},"same","none")))', f'IF({safe}>0,{often}&" of "&{n},IF({same},{hits}&" of "&{n},"–"))')
        looks = ({"bold": True, "indent": 1}, {"align": "center"}, {"indent": 1}, {"align": "center", "bold": True, "font_color": GOOD[1]}, {"align": "center"},
                 {"align": "center", "bold": True, "font_color": BLUE}, {"align": "center"})
        for c, formula, look in zip(SUMMARY, cells, looks):
            page.write(r, c, (f'=IF({at}="","",{formula})', ""), page.fmt(**band(k - 1), valign="vcenter", **look, **({"left": 1, "left_color": LINE} if c in dividers else {})))
    # Below the last line nothing, then the tints of the teams and a dark line below each statistic
    at, below = (f"${xl_rowcol_to_cell(first + i, LISTED)}" for i in (0, 1))
    page.rule((first, SUMMARY[0], last, LAST), f'={at}=""', bg_color="#FFFFFF", border=1, border_color="#FFFFFF")
    end, dark = f"INT((N({at})-1)/{SLOTS})<>INT((N({below})-1)/{SLOTS})", {"bottom": 1, "bottom_color": NAVY}
    for away, strong in ((True, AWAY_PALE), (False, HOME_PALE)):
        side = f"(MOD(N({at})-1,{SLOTS})<{MAIN})={str(away).upper()}"
        page.rule((first, SUMMARY[0], last, SUMMARY[1]), f"=AND({side},{end})", bg_color=strong, **dark)
        page.rule((first, SUMMARY[0], last, SUMMARY[1]), f"={side}", bg_color=strong)
    page.rule((first, SUMMARY[2], last, LAST), f"={end}", **dark)


HEIGHT = 19.5                               # points: one for all rows from the players on, because the summary stands beside the tables
NOTE_TEXTS = (
    "Green is the step that the player's average reaches, not what usually happens. One very good game lifts an average, so the green step is often missed: look at how often it was reached.",
    f"Safer: the next step to the left that was reached more often than the green one, in at least 60% of the games.  In the summary, \"same\": no lower step was reached more often than green.  \"none\": no step fits.",
    "A safer step that is too far to the left for the steps shown is only in the summary.",
    f"A few games are a small sample: 3 of 5 says little about the next game.  Grey and slanted: under {FEW} games.  Light grey steps: not reached in any of these games.",
    f"Main players: the {MAIN} players of each team with the most expected minutes (MIN) who have played this season and have not missed {LONG} games in a row.  This workbook knows nothing about injuries: use Swap for.",
    "Swap for: one name at a time.  The list holds the other players of the team, but a name can also be typed.",
    "Season, Last 5, Last 10 and Last 20: only this season.  All games count: regular season, Cup final, play-in and playoffs.",
    "vs opp.: all games of the player against that team in the seasons picked at the top, also with an earlier team.  This season is one of them.  –: no such game.",
    f"Points, points + rebounds and the like, and fantasy points go in steps of {BIG}, or of {SMALL} when none of the player's five averages is {LIMIT} or more.  You can pick other steps at the top.  All other statistics go in steps of 1.",
    "History, not a forecast.",
)

SHEET = Sheet("Milestones", "The main players of a game, and how often each of them reached steps such as 20+ points: the step of the average, and a safer one.", write, VALUES, COLUMNS,
              typed=(Typed("MsSwap", [f"MsSwap{n}" for n in range(1, SLOTS + 1)]),))
