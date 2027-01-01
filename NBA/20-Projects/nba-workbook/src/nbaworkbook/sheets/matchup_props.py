"""The Matchup Props sheet: every player of both teams of a game, with 12 props, fantasy points, efficiency and true
shooting %, and 8 averages, in three views below each other.

The players, in the order of the views, stand on the Lists sheet, each with the rows of PlayerHistory that hold the
player's games. The views only pick numbers from those rows. No formula here reads PlayerGames.
"""

from __future__ import annotations

from xlsxwriter.utility import xl_range_abs, xl_rowcol_to_cell

from ..queries import HISTORY_ADDED, PARTS as SEASON_PARTS, PLAYER_HISTORY
from . import names
from .matchup import AWAY, AWAY_TEXT, HOME, HOME_TEXT, game_problem, game_time, game_values
from .props import MINUTES, nba_average
from .stats import LESS_IS_BETTER, PLAYER_STATS, is_share
from .style import BLUE, LINE, LONG, NAVY, NO_DATA, NOTE, TYPE_A_NAME, WARNING, Column, Page, Sheet, Typed, Value, band, number

ROWS, MOST, ROSTER = 40, 60, 30             # players shown, players counted (both teams), players in the list of one team
FEW = 5                                     # under 5 games: grey, no mark
PROPS = [(label, key) for label, key in PLAYER_STATS if key not in ("", "min_pg", "eff_pg") and not is_share(key)]
# After the props. TS% is the only share: it is a number of percent here, and stands last, where no chart has to show it beside points
STATS = PROPS + [next((label, k) for label, k in PLAYER_STATS if k == key) for key in ("", "eff_pg", "ts_pct")]
SHARE = len(STATS)                          # the place of TS%
# The totals that everything is made of. fp: fantasy points in the scoring picked. tsa: shots that count for true shooting
BASE = [key.removesuffix("_pg") for _, key in PROPS if key not in ("pra_pg", "pr_pg", "pa_pg", "ra_pg", "sb_pg")] + ["fp", "eff", "tsa"]
PARTS = {"pra_pg": ("pts", "reb", "ast"), "pr_pg": ("pts", "reb"), "pa_pg": ("pts", "ast"), "ra_pg": ("reb", "ast"), "sb_pg": ("stl", "blk")}
AVERAGES = ["This season", "Team, same position, everyone", "NBA, same position, 20+ MIN", "Past seasons", "Past seasons, home", "Past seasons, away",
            "Against the opponent, this season", "Against the opponent, past seasons"]
SEASON, TEAM, LEAGUE, PAST, PAST_HOME, PAST_AWAY, MET, MET_PAST = range(1, 9)
GROUPS = ("Team,\nposition,\nany MIN", f"NBA,\nposition,\n{MINUTES}+ MIN")
POSITIONS = ("G", "F", "C")
TOP = (3, 3, 2)                             # most-used players per position in the chart of view 2
AWAY_TINT, HOME_TINT, ALERT = "#E9EFF8", "#FBEDE1", "#FFE08A"      # the last one on dark cells

# The columns: position, player, then a grid that all views share, then the charts
B, C, D, E, F, G = range(1, 7)
WIDTHS, GRID = {B: 4.5, C: 34}, 7.5
P1 = G + len(STATS)                         # view 1: the chart's two numbers, right of the statistics
CHART, LAST = P1 + 2, P1 + 6                # a screen of 1536 pixels shows all of it at 85%
FACES = D + 18                              # view 3: its chart
FROZEN = 4
HEIGHT = 21                                 # pixels of the rows next to a chart. Fixed, so that its bars stay level with them
VIEW1 = FROZEN + 1                          # the bar of each view
GAP = 8                                     # rows between a view and the next: a message, four notes, and space
VIEW2 = VIEW1 + 2 + ROWS + GAP
VIEW3 = VIEW2 + 3 + ROWS + GAP
FIRST1, FIRST2, FIRST3 = VIEW1 + 2, VIEW2 + 3, VIEW3 + 3


def _parts(key: str) -> list[int]:
    return [BASE.index(part) for part in PARTS.get(key, ({"": "fp", "ts_pct": "pts"}.get(key, key.removesuffix("_pg")),))]


def _average(key: str, total, games: str) -> str:
    """Formula: an average from totals. `total`: a function that gives the formula of a total from its place in BASE.
    TS% is points divided by twice the shots, whatever the number of games; without a shot there is none."""
    if key == "ts_pct":
        shots = total(BASE.index("tsa"))
        return f'IF({shots}=0,"",50*{total(BASE.index("pts"))}/{shots})'
    return f'({"+".join(total(i) for i in _parts(key))})/{games}'


def _at(name: str, n="{n}") -> str:
    return f"INDEX({name},{n})"


def _order(teams: str, position: str) -> str:
    """Formula: a number per player that sorts them: other teams last, then `position`, expected minutes, player ID.
    The ID stands in the last 8 digits. Without a minute expected: after all others.
    Only for an array formula: elsewhere Excel gives ROUND and MOD the player of the same row, not all players."""
    minutes = '1E+8*(90000-ROUND(1000*FantasyPlayers[mix_min],0)+9999*(FantasyPlayers[mix_min]=""))'
    return f"SMALL(1E+15*{teams}{position}+{minutes}+MOD(0+FantasyPlayers[player_id],1E+8),{{n}})"


def _formula(name: str, formula: str, n: int) -> str:
    text = "=" + formula.format(n=n)
    return f"{{{text}}}" if name in ("MpKeys", "MpAwayOrder", "MpHomeOrder") else text


def _id(key: str) -> str:
    return f'MOD({key},1E+8)&""'


_both = _order("(FantasyPlayers[team_id]<>MpAwayID)*(FantasyPlayers[team_id]<>MpHomeID)",
               '+1E+13*(7-6*(FantasyPlayers[position]="G")-4*(FantasyPlayers[position]="F")-2*(FantasyPlayers[position]="C")+(FantasyPlayers[team_id]=MpHomeID))')


def _history(split: str) -> str:
    return f'IFERROR(MATCH({_at("MpIDs")}&"|{split}",PlayerHistory[key],0),"")'


def _games(rows: str, part: str) -> str:
    column = f"PlayerHistory[{part}_games]" if part == "now" else 'INDEX(PlayerHistory[#Data],0,MATCH("past"&MpPast&"_games",PlayerHistory[#Headers],0))'
    return f'IF({_at("MpIDs")}="","",IFERROR(INDEX({column},{_at(rows)}),0))'


# One formula per player of both teams: guards, forwards, centers, others; the away team first; most minutes first
PER_PLAYER = {
    "MpKeys": f'IF({{n}}>MpCount,"",{_both})',
    "MpBlocks": f'IF({_at("MpKeys")}="","",INT({_at("MpKeys")}/1E+13))',               # 1 and 2: guards of the away and the home team, and so on
    "MpIDs": f'IF({_at("MpKeys")}="","",{_id(_at("MpKeys"))})',
    "MpRosterRows": f'IF({_at("MpIDs")}="","",MATCH({_at("MpIDs")},FantasyPlayers[player_id],0))',
    "MpAllRows": _history("ALL"), "MpHomeRows": _history("HOME"), "MpAwayRows": _history("AWAY"),
    "MpMetRows": f'IFERROR(MATCH({_at("MpIDs")}&"|"&IF(MOD({_at("MpBlocks")},2)=0,MpAwaySplit,MpHomeSplit),PlayerHistory[key],0),"")',
    "MpNowGames": _games("MpAllRows", "now"), "MpPastGames": _games("MpAllRows", "past"),
    "MpHomeGames": _games("MpHomeRows", "past"), "MpAwayGames": _games("MpAwayRows", "past"),
    "MpMetNow": _games("MpMetRows", "now"), "MpMetPast": _games("MpMetRows", "past"),
    "MpShownRows": f'CHOOSE(MpShown,{_at("MpAllRows")},"","",{_at("MpAllRows")},{_at("MpHomeRows")},{_at("MpAwayRows")},{_at("MpMetRows")},{_at("MpMetRows")})',
    "MpShownGames": f'IF({_at("MpIDs")}="","",CHOOSE(MpShown,{_at("MpNowGames")},"","",{_at("MpPastGames")},{_at("MpHomeGames")},'
                    f'{_at("MpAwayGames")},{_at("MpMetNow")},{_at("MpMetPast")}))',
    "MpMinutes": f'IF(N({_at("MpNowGames")})=0,"",INDEX(PlayerHistory[now_min],{_at("MpAllRows")})/{_at("MpNowGames")})',
    # Played this season, and has not missed the latest games
    "MpReady": f'IF({_at("MpIDs")}="","",IF(AND({_at("MpNowGames")}>0,N(INDEX(FantasyPlayers[missed],{_at("MpRosterRows")}))<{LONG}),1,0))',
    # Block and place among those of the block who are ready: 101 is the most-used guard of the away team
    "MpUsed": f'IF(N({_at("MpReady")})=0,"",100*{_at("MpBlocks")}+COUNTIFS(INDEX(MpBlocks,1):{_at("MpBlocks")},{_at("MpBlocks")},INDEX(MpReady,1):{_at("MpReady")},1))',
    **{f"MpNow{part}": f'IF(N({_at("MpNowGames")})=0,0,INDEX(PlayerHistory[#Data],{_at("MpAllRows")},INDEX(MpNowColumns,{i})))' for i, part in enumerate(BASE, 1)},
}


def _side(side: str) -> dict[str, str]:
    """The players of one team, most minutes first, for the list to pick from in view 3."""
    team = f"Mp{side}ID"
    return {
        f"Mp{side}Order": f'IF({{n}}>Mp{side}Count,"",{_order(f"(FantasyPlayers[team_id]<>{team})", "")})',
        f"Mp{side}IDs": f'IF({_at(f"Mp{side}Order")}="","",{_id(_at(f"Mp{side}Order"))})',
        f"Mp{side}Names": f'IF({_at(f"Mp{side}IDs")}="","",INDEX(FantasyPlayers[player],MATCH({_at(f"Mp{side}IDs")},FantasyPlayers[player_id],0)))',
        f"Mp{side}Ready": f'IF({_at(f"Mp{side}IDs")}="","",INDEX(MpReady,MATCH({_at(f"Mp{side}IDs")},MpIDs,0)))',
    }


def _index(name: str, block: str, stat) -> str:
    """Formula: from a column that holds the statistics of each block, player or position below each other."""
    return f"INDEX({name},({block}-1)*{len(STATS)}+{stat})"


def _team(block: int, key: str) -> str:
    games = _at("MpTeamGames", block)
    return f'IF({games}=0,"",{_average(key, lambda i: f"SUMIFS(MpNow{BASE[i]},MpBlocks,{block})", games)})'


def _own(n: int, key: str) -> str:
    games = _at("MpNowGames", n)
    return f'IF(N({games})=0,"",{_average(key, lambda i: _at(f"MpNow{BASE[i]}", n), games)})'


def _league(key: str, position: str) -> str:
    """Formula: the average of the players at a position with enough minutes: as on Props. TS% is that of all their shots together,
    from the totals, which are whole numbers again when an average is multiplied by the games."""
    if key != "ts_pct":
        return nba_average(f'"{key}"' if key else "ScoringKey", f'"{position}"')
    those = (f'(PlayerSeasons[season]=CurrentSeason)*(PlayerSeasons[season_type]="REG")*(PlayerSeasons[is_total]=1)*(PlayerSeasons[min_pg]>={MINUTES})'
             f'*(PlayerSeasons[position]="{position}")')
    points, shots, free = (f"SUMPRODUCT({those}*ROUND(PlayerSeasons[{c}_pg]*PlayerSeasons[games],0))" for c in ("pts", "fga", "fta"))
    return f'IFERROR(50*{points}/({shots}+0.44*{free}),"")'


def _heads(part: str) -> list[str]:
    """Formulas: the columns of PlayerHistory that hold the totals of BASE. `part`: "now" or "past"."""
    start = '"now_' if part == "now" else '"past"&MpPast&"_'
    return [f'=IFERROR(MATCH({start}{"fp_" + chr(34) + "&ScoringName" if c == "fp" else c + chr(34)},PlayerHistory[#Headers],0),"")' for c in BASE]


def _places(part: str) -> list[int]:
    """The same as numbers, before the first refresh: the first scoring, whose columns follow those of HISTORY_ADDED."""
    known = PLAYER_HISTORY + HISTORY_ADDED + [f"{p}_fp" for p in SEASON_PARTS]
    return [known.index(f"{part}_{c}") + 1 for c in BASE]


def _bar(n: int, side: int) -> str:
    own = _index("MpSeason", str(n), "MpBar")
    return f'IF(ISNUMBER({own}),IF(MOD({_at("MpBlocks", n)},2)={side},{own},0),0)'


# The chart of view 2: a row for each player, away and home in turn, and an empty one between the positions
_top = [row for p, count in enumerate(TOP) for row in [*([(p, i, side) for i in range(count) for side in (0, 1)]), None]][:-1]
ZERO = "0.001"                              # a real zero, so that its label can be told from that of a missing bar


def _shown_zero(value: str) -> str:
    return f"IF(ISNUMBER({value}),IF({value}=0,{ZERO},{value}),0)"


COLUMNS = (
    Column("MpStatList", [label for label, _ in STATS], "MpStatList"),
    Column("MpAverageList", AVERAGES, "MpAverageList"),
    Column("MpNowColumns", _heads("now"), "MpNowColumns", _places("now")),
    Column("MpPastColumns", _heads("past"), "MpPastColumns", _places("past5")),
    # The columns of PlayerHistory that make up each prop, for view 2. 0: no other
    *(Column(name, [f"={n}" for n in parts], name, parts) for name, parts in
      ((name, [[*_parts(key), -1, -1][i] + 1 for _, key in STATS]) for i, name in enumerate(("MpPartOne", "MpPartTwo", "MpPartThree")))),
    *(Column(name, [_formula(name, formula, n) for n in range(1, MOST + 1)], name, 0 if name in [f"MpNow{part}" for part in BASE] else "") for name, formula in PER_PLAYER.items()),
    *(Column(name, [_formula(name, formula, n) for n in range(1, ROSTER + 1)], name) for side in ("Away", "Home") for name, formula in _side(side).items()),
    Column("MpTeamGames", [f"=SUMIFS(MpNowGames,MpBlocks,{b})" for b in range(1, 9)], "MpTeamGames", 0),
    Column("MpTeam", ["=" + _team(b, key) for b in range(1, 9) for _, key in STATS], "MpTeam"),
    Column("MpNba", [f"={_league(key, p)}" for p in POSITIONS for _, key in STATS] + [""] * len(STATS), "MpNba"),
    Column("MpSeason", ["=" + _own(n, key) for n in range(1, MOST + 1) for _, key in STATS], "MpSeason"),
    *(Column(name, ["=" + _bar(n, side) for n in range(1, ROWS + 1)], name, 0) for name, side in (("MpBarsAway", 1), ("MpBarsHome", 0))),
    # No value: an outline of nothing would still be a thin line
    Column("MpBarsShown", [f"=IF(ISNUMBER('Matchup Props'!{at}),'Matchup Props'!{at},NA())" for at in (xl_rowcol_to_cell(FIRST1 + i, P1 + 1, True, True) for i in range(ROWS))], "MpBarsShown", "#N/A"),
    Column("MpTopRows", [f'=IFERROR(MATCH({100 * (2 * row[0] + row[2] + 1) + row[1] + 1},MpUsed,0),"")' if row else "" for row in _top], "MpTopRows"),
    Column("MpTopNames", [f'=IF({_at("MpTopRows", j)}="","",INDEX(FantasyPlayers[player],{_at("MpRosterRows", _at("MpTopRows", j))}))' if row else "" for j, row in enumerate(_top, 1)], "MpTopNames"),
    Column("MpTopPositions", [("Guards", "Forwards", "Centers")[row[0]] if row and row[1:] == (0, 0) else "" for row in _top], "MpTopPositions"),
    *(Column(name, [f'=IF({_at("MpTopRows", j)}="",0,MAX(0,{_shown_zero(_index("MpSeason", _at("MpTopRows", j), "MpProp"))}))' if row and row[2] == side else "=0"
                    for j, row in enumerate(_top, 1)], name, 0) for name, side in (("MpTopAway", 0), ("MpTopHome", 1))),
)


def _pick_or(pick: str, listed: str, other: int) -> str:
    return f"=IFERROR(MATCH({pick},{listed},0),{other})"


def _count(side: str) -> Value:
    return Value(f"Mp{side}Count", f'=IF(Mp{side}ID="",0,MIN({ROSTER},COUNTIFS(FantasyPlayers[team_id],Mp{side}ID)))', 0)


def _picked(side: str) -> tuple[Value, ...]:
    """The player in view 3, as a place in the list of the team and among all players. Not on the team: the most-used one who is ready."""
    typed = f"Mp{side}Typed"
    return (Value(f"{typed}Place", f'=IF({typed}At<1,"",IFERROR(MATCH({names.of_player("player_id", f"{typed}At")},Mp{side}IDs,0),""))'),
            Value(f"Mp{side}Place", f'=IF({typed}Place<>"",{typed}Place,IFERROR(MATCH(1,Mp{side}Ready,0),1))', 1),
            Value(f"Mp{side}At", f'=IF({_at(f"Mp{side}IDs", f"Mp{side}Place")}="","",MATCH({_at(f"Mp{side}IDs", f"Mp{side}Place")},MpIDs,0))'),
            Value(f"Mp{side}Shown", f"={_at(f'Mp{side}Names', f'Mp{side}Place')}"))


_label = 'INDEX(Seasons[season_label],MATCH(CurrentSeason-{},Seasons[season],0))'
VALUES = (
    *game_values("Mp"), _count("Away"), _count("Home"),
    *(Value(f"Mp{side}Split", f'=IFERROR(INDEX(Teams[team],MATCH(Mp{side}ID,Teams[team_id],0)),"-")', "-") for side in ("Away", "Home")),
    Value("MpEveryone", '=IF(MpAwayID="",0,COUNTIFS(FantasyPlayers[team_id],MpAwayID)+COUNTIFS(FantasyPlayers[team_id],MpHomeID))', 0),
    Value("MpCount", f"=MIN({MOST},MpEveryone)", 0),
    Value("MpPast", "=IFERROR(INDEX({3,5,9},MATCH(VALUE(MpPastPick),{3,5,9},0)),5)", 5),
    Value("MpPastText", f'=IFERROR({_label.format("MpPast")}&" to "&{_label.format("1")},"the last "&MpPast&" seasons")', "the last 5 seasons"),
    Value("MpShown", _pick_or("MpAveragePick", "MpAverageList", MET_PAST), MET_PAST),
    Value("MpBar", _pick_or("MpBarPick", "MpStatList", 1), 1),
    Value("MpProp", _pick_or("MpPropPick", "MpStatList", 1), 1),
    *(Value(f"Mp{part}{which}", f'=IF(INDEX(MpPart{which},MpProp)=0,0,INDEX(Mp{part}Columns,INDEX(MpPart{which},MpProp)))', shown)
      for part, column in (("Now", _places("now")[0]), ("Past", _places("past5")[0])) for which, shown in (("One", column), ("Two", 0), ("Three", 0))),
    *(Value(f"Mp{part}Shots", f'=INDEX(Mp{part}Columns,{BASE.index("tsa") + 1})', _places(column)[BASE.index("tsa")]) for part, column in (("Now", "now"), ("Past", "past5"))),
    *_picked("Away"), *_picked("Home"),
    Value("MpTopTitle", '=INDEX(MpStatList,MpProp)&" this season: the players expected to play most"', "PTS this season: the players expected to play most"),
)


def write(page: Page) -> None:
    ws = page.ws
    page.title("Matchup Props", LAST, through=True)
    ws.set_column(0, 0, None, None, {"hidden": True})
    for c in range(1, LAST + 1):
        ws.set_column(c, c, WIDTHS.get(c, GRID))
    page.book.wb.define_name("MpAwayList", _filled(page, "Away"))
    page.book.wb.define_name("MpHomeList", _filled(page, "Home"))
    ws.freeze_panes(FROZEN, C + 1)
    ws.set_zoom(85)                         # so that a laptop shows the charts, too
    _picks(page)
    _view1(page)
    _view2(page)
    _view3(page)


def _filled(page: Page, side: str) -> str:
    """The names of a team without the empty cells below them."""
    first, col, last, _ = page.book.areas[f"Mp{side}Names"]
    return f"=Lists!{xl_rowcol_to_cell(first, col, True, True)}:INDEX(Lists!{xl_range_abs(first, col, last, col)},MAX(1,Mp{side}Count))"


def _head(page: Page, row: int, c: int, text, last: int | None = None, color: str = BLUE, **more) -> None:
    page.write(row, c, text, page.fmt(**{"bg_color": color, "font_color": "white", "bold": True, "align": "center", "valign": "vcenter", **more}),
               last if last and last > c else None)


def _number_head(page: Page, row: int, c: int, text, color: str = BLUE, **more) -> None:
    _head(page, row, c, text, color=color, align="right", text_wrap=True, num_format="@_)", **more)


def _picks(page: Page) -> None:
    """The game, the past seasons, and links to the views. These rows stay in view."""
    ws, bold, note = page.ws, page.fmt(bold=True), page.fmt(font_color=NOTE, italic=True)
    link = page.fmt(bg_color=NAVY, font_color="white", underline=1, valign="vcenter")
    for c, view, last, text in ((G, VIEW1, FIRST1 + ROWS, "View 1: every prop"), (G + 4, VIEW2, FIRST2 + ROWS, "View 2: every average"), (G + 8, VIEW3, FIRST3 + len(STATS) + 1, "View 3: head to head")):
        ws.write_url(0, c, f"internal:'Matchup Props'!{xl_rowcol_to_cell(view, B)}:{xl_rowcol_to_cell(last, LAST)}", link, text)
    for c, text in ((B, "Upcoming game"), (D, "Or two teams: away"), (D + 4, "home"), (D + 8, "Past seasons")):
        page.write(1, c, text, bold)
    team = "Pick a team from the list, or clear the cell."
    page.pick("MpGamePick", 2, B, "", "=GameList", "Pick a game from the list, or clear the cell.", last=C)
    page.pick("MpAwayPick", 2, D, "", "=TeamList", team, last=D + 3)
    page.pick("MpHomePick", 2, D + 4, "", "=TeamList", team, last=D + 7)
    page.pick("MpPastPick", 2, D + 8, 5, [3, 5, 9], "Pick 3, 5 or 9.", last=D + 9)
    page.write(1, D + 10, "Empty shows the next game. Two teams replace the game.", note)
    page.write(2, D + 10, (f'=IF({game_problem("Mp")}<>"",{game_problem("Mp")},IF(AND(NOT(MpOwnPick),MpAwayPick&MpHomePick<>""),"Pick both teams from the list. Until then, the upcoming game is shown.",IF(IFERROR(VALUE(MpPastPick),0)=MpPast,"","Past seasons: pick 3, 5 or 9. Shown: 5.")))', NO_DATA),
               page.fmt(bold=True, font_color=WARNING))
    ws.set_row(3, 22)
    _head(page, 3, B, ("=" + game_time("Mp"), ""), C, NAVY)
    _head(page, 3, D, ("=MpAwayName", "Away team"), D + 7, AWAY, font_size=13)
    _head(page, 3, D + 8, ('=IF(MpGameRow="","at",IF(INDEX(UpcomingGames[neutral_site],MpGameRow)=1,"at (neutral)","at"))', "at"), D + 9, NAVY)
    _head(page, 3, D + 10, ("=MpHomeName", "Home team"), D + 16, HOME, font_size=13)
    ws.set_row(4, 8)


def _view_bar(page: Page, row: int, text: str) -> None:
    for c in range(B, LAST + 1):
        _head(page, row, c, text if c == B else None, color=NAVY, align="left", font_size=12)


def _choice(page: Page, row: int, label: str, first: int, name: str, value, source: str, message: str, last: int) -> None:
    """A yellow cell in the bar of a view, with its label to the left."""
    _head(page, row, first - 1, label, color=NAVY, align="right", indent=1)
    page.pick(name, row, first, value, source, message, last=last if last > first else None)


def _players(page: Page, first: int, end: int) -> None:
    """The columns that views 1 and 2 share: position, player and team, and the lines between the positions."""
    for i in range(ROWS + 1):               # the last one only for the line below 40 players
        page.write(first + i, 0, i + 1)
        page.ws.set_row_pixels(first + i, HEIGHT)
    for i in range(ROWS):
        r, row = first + i, first + i + 1
        n, block = f"$A{row}", _at("MpBlocks", f"$A{row}")
        missed = f"INDEX(FantasyPlayers[missed],{_at('MpRosterRows', n)})"
        start = f"IFERROR(MATCH(2*INT(({block}+1)/2)-1,MpBlocks,0),MATCH(2*INT(({block}+1)/2),MpBlocks,0))"
        count = f"COUNTIF(MpBlocks,2*INT(({block}+1)/2)-1)+COUNTIF(MpBlocks,2*INT(({block}+1)/2))"
        # Once, in the middle of its block
        page.write(r, B, (f'=IF({block}="","",IF({n}=INT(({start}+MIN({ROWS},{start}+{count}-1))/2),INDEX({{"G","F","C","?"}},INT(({block}+1)/2)),""))', ""),
                   page.fmt(bold=True, font_color="white", align="center", valign="vcenter", font_size=12))
        page.write(r, C, (f'=IF({n}>MpCount,"",INDEX(FantasyPlayers[player],{_at("MpRosterRows", n)})&IF(N({missed})>={LONG}," (missed "&{missed}&")",""))', ""),
                   page.fmt(bold=True, indent=1))
        page.write(r, D, (f'=IF({block}="","",IF(MOD({block},2)=0,MpHomeCode,MpAwayCode))', ""), page.fmt(bold=True, align="center"))
        page.write(r, E, (f'=IF({n}>MpCount,"",{_at("MpMinutes", n)})', ""), page.fmt(num_format=number("min_pg")))
    top, last = first + 1, first + ROWS - 1
    block = _at("MpBlocks", f"$A{top}")
    # A dark line above each position and below the last player, up to column `end`. The chart of view 1 lets it through
    before = _at("MpBlocks", f"MAX(1,$A{top}-1)")
    page.rule((first, B, last + 1, end), f'=IF($A{top}<=MpCount,INT(({block}+1)/2)<>INT(({before}+1)/2),$A{top}=MpCount+1)', top=1, top_color=NAVY)
    page.rule((first, B, last, B), f"=$A{top}<=MpCount", bg_color=NAVY)
    for side, ink in ((1, AWAY_TEXT), (0, HOME_TEXT)):
        page.rule((first, D, last, D), f"=AND($A{top}<=MpCount,MOD(N({block}),2)={side})", font_color=ink)


def _tints(page: Page, first: int, end: int, groups: tuple[int, ...]) -> None:
    """A line before each group of columns, and the pale tint of the teams, after the marks, which win."""
    top, last = first + 1, first + ROWS - 1
    for c in groups:
        page.rule((first, c, last, c), f"=$A{top}<=MpCount", left=1, left_color=NAVY)
    for side, tint in ((1, AWAY_TINT), (0, HOME_TINT)):
        page.rule((first, C, last, end), f'=AND($A{top}<=MpCount,MOD(N({_at("MpBlocks", f"$A{top}")}),2)={side})', bg_color=tint, top=1, top_color=LINE)


def _marks(page: Page, area: tuple[int, int, int, int], own: str, games: str, own_games: str, swapped: bool = False, when: str = "TRUE") -> None:
    """An arrow and a color from 10% and half a unit on, grey under 5 games. `own`, `games`, `own_games`: for the first cell."""
    cell = xl_rowcol_to_cell(area[0], area[1])
    ready = f"{when},ISNUMBER({cell}),ISNUMBER({own}),N({games})>={FEW},N({own_games})>={FEW}"
    page.mark(area, f"=AND({ready},ROUND({cell}-{own},6)>=0.5,ROUND({cell}-{own}-0.1*ABS({own}),6)>=0)", not swapped, number("pts_pg", "▲"))
    page.mark(area, f"=AND({ready},ROUND({own}-{cell},6)>=0.5,ROUND({own}-{cell}-0.1*ABS({own}),6)>=0)", swapped, number("pts_pg", "▼"))


def _grey(page: Page, area: tuple[int, int, int, int], games: str) -> None:
    page.rule(area, f"=AND(ISNUMBER({games}),{games}<{FEW})", font_color=NOTE, italic=True)


def _left_out(page: Page, row: int) -> None:
    page.write(row, C, (f'=IF(MpEveryone>{ROWS},MpEveryone-{ROWS}&" more players are not shown.","")', ""), page.fmt(bold=True, font_color=WARNING, indent=1))


def _notes(page: Page, row: int) -> None:
    for r, text in enumerate((NOTE_MARKS, NOTE_GROUPS, (NOTE_PAST, NOTE_PAST_TEXT), (NOTE_STATS, NOTE_STATS_TEXT)), start=row):
        page.write(r, B, text, page.note)


def _view1(page: Page) -> None:
    ws, row = page.ws, VIEW1
    _view_bar(page, row, "View 1:  every prop, one average at a time")
    _choice(page, row, "Average shown", G, "MpAveragePick", AVERAGES[-1], "=MpAverageList", "Pick an average from the list.", G + 4)
    _choice(page, row, "Prop in the chart", G + 8, "MpBarPick", STATS[0][0], "=MpStatList", "Pick a prop from the list.", G + 8)
    page.write(row, G + 9, (f'=IF(ISNA(MATCH(MpAveragePick,MpAverageList,0)),"Average not in the list: the last one is shown.",IF(ISNA(MATCH(MpBarPick,MpStatList,0)),"Prop not in the list: {STATS[0][0]} is shown.",""))', ""),
               page.fmt(bg_color=NAVY, font_color=ALERT, bold=True, valign="vcenter", indent=1))
    _head(page, row, P1, "▲ ▼ against the player's own season.  Grey: under 5 games.", LAST, NAVY)
    ws.set_row(row + 1, 34)
    for c, text in enumerate((None, "Player", "Team", "MIN", "Games", *(label for label, _ in STATS)), start=B):
        if c > D:
            _number_head(page, row + 1, c, text, **({"left": 1, "left_color": "#FFFFFF"} if c == G + len(PROPS) else {}))
        else:
            _head(page, row + 1, c, text, **({"align": "left", "indent": 1} if c == C else {}))
    for c, text in ((P1, ('=INDEX(MpStatList,MpBar)&" season"', "PTS season")), (P1 + 1, ('=INDEX(MpStatList,MpBar)&" shown"', "PTS shown"))):
        _number_head(page, row + 1, c, text, NAVY)
    _legend(page, row + 1)

    first = FIRST1
    _players(page, first, LAST)
    for i in range(ROWS):
        r, n = first + i, f"$A{first + i + 1}"
        games, block = f"$F{r + 1}", _at("MpBlocks", n)
        page.write(r, F, (f'=IF({n}>MpCount,"",{_at("MpShownGames", n)})', ""), page.fmt(num_format="0_)"))
        for j, (_, key) in enumerate(STATS, start=1):
            c, parts = G + j - 1, _parts(key)
            if len(parts) == 1:
                def total(i: int) -> str:
                    return f'INDEX(PlayerHistory[#Data],{_at("MpShownRows", n)},IF(OR(MpShown={SEASON},MpShown={MET}),INDEX(MpNowColumns,{i + 1}),INDEX(MpPastColumns,{i + 1})))'
                own = f'IF(N({games})=0,"",{_average(key, total, games)})'
                team = f"IF(MpShown={TEAM},{_index('MpTeam', block, j)},{own})"
            else:                           # a sum of the columns to the left
                cells = [xl_rowcol_to_cell(r, G + next(k for k, (_, other) in enumerate(STATS) if other == f"{BASE[p]}_pg"), col_abs=True) for p in parts]
                team = f'IF({cells[0]}="","",{"+".join(cells)})'
            league = _index("MpNba", f"INT(({block}+1)/2)", j)
            page.write(r, c, (f'=IF({n}>MpCount,"",IF(MpShown={LEAGUE},IF({league}="","",{league}),{team}))', ""), page.fmt(num_format=LOOK))
        shown = f"INDEX({xl_rowcol_to_cell(r, G, col_abs=True)}:{xl_rowcol_to_cell(r, P1 - 1, col_abs=True)},MpBar)"
        for c, formula in ((P1, _index("MpSeason", n, "MpBar")), (P1 + 1, shown)):
            page.write(r, c, (f'=IF({n}>MpCount,"",{formula})', ""), page.fmt(num_format=LOOK, bold=c == P1))

    top, last = first + 1, first + ROWS - 1
    less = G + next(i for i, (_, key) in enumerate(STATS) if key == LESS_IS_BETTER)
    for c, end, swapped in ((G, less - 1, False), (less, less, True), (less + 1, P1 - 1, False)):
        own = _index("MpSeason", f"$A{top}", f"COLUMNS($G{top}:{xl_rowcol_to_cell(first, c)})")
        _marks(page, (first, c, last, end), own, f"$F{top}", _at("MpNowGames", f"$A{top}"), swapped, f"MpShown>={PAST}")
    _grey(page, (first, F, last, P1 - 1), f"$F{top}")
    _grey(page, (first, P1 + 1, last, P1 + 1), f"$F{top}")
    _grey(page, (first, P1, last, P1), _at("MpNowGames", f"$A{top}"))
    _tints(page, first, P1 + 1, (G + len(PROPS), P1))
    _left_out(page, last + 1)
    _notes(page, last + 2)
    _bars(page, first)


def _legend(page: Page, row: int) -> None:
    """What the bars mean, in the cells above them."""
    for c, text, ink in ((CHART, ('="■ "&MpAwayCode&" season"', "■ Away season"), AWAY), (CHART + 2, ('="■ "&MpHomeCode&" season"', "■ Home season"), HOME), (CHART + 4, "□ shown", "#111111")):
        page.write(row, c, text, page.fmt(bold=True, font_color=ink, valign="vcenter", indent=0 if c == LAST else 1))


def _bar_chart(page: Page, series: list[dict], area: tuple[int, int, int, int], layout: dict, **category) -> None:
    """Bars that lie level with the rows of `area`: the plot fills the chart from top to bottom."""
    chart = page.book.wb.add_chart({"type": "bar"})
    for one in series:
        chart.add_series({"overlap": 100, "gap": 40, **one})
    chart.set_legend({"none": True})
    chart.set_title({"none": True})
    chart.set_x_axis({"visible": False, "major_gridlines": {"visible": False}, **({"min": 0} if category.pop("from_zero", True) else {})})
    chart.set_y_axis({"reverse": True, "major_tick_mark": "none", "line": {"none": True}, **category})
    chart.set_plotarea({"layout": layout, "fill": {"none": True}})
    chart.set_chartarea({"border": {"none": True}, "fill": {"none": True}})
    chart.show_blanks_as("gap")
    first, left, last, right = area
    pixels = int(GRID * 7 + 0.5) + 5
    chart.set_size({"width": pixels * (right - left + 1), "height": HEIGHT * (last - first + 1)})
    page.ws.insert_chart(first, left, chart, {"object_position": 1})


def _bars(page: Page, first: int) -> None:
    ws, last = page.ws.get_name(), first + ROWS - 1
    names = [ws, first, C, last, C]
    _bar_chart(page, [
        *({"name": name, "categories": names, "values": page.book.area(values), "fill": {"color": color}, "border": {"none": True}}
          for name, values, color in (("Away team, this season", "MpBarsAway", AWAY), ("Home team, this season", "MpBarsHome", HOME))),
        {"name": "Average shown", "categories": names, "values": page.book.area("MpBarsShown"), "fill": {"none": True}, "border": {"color": "#111111", "width": 1}},
    ], (first, CHART, last, LAST), {"x": 0.02, "y": 0.0001, "width": 0.95, "height": 0.9998}, label_position="none")


def _view2(page: Page) -> None:
    ws, row = page.ws, VIEW2
    _view_bar(page, row, "View 2:  one prop, every average")
    _choice(page, row, "Prop", G, "MpPropPick", STATS[0][0], "=MpStatList", "Pick a prop from the list.", G)
    page.write(row, G + 1, (f'=IF(ISNA(MATCH(MpPropPick,MpStatList,0)),"Not in the list: {STATS[0][0]} is shown.","")', ""), page.fmt(bg_color=NAVY, font_color=ALERT, bold=True, valign="vcenter", indent=1))
    edge = {"left": 1, "left_color": "#FFFFFF"}
    for c, text, last in ((B, None, F), (G, "This season", G + 2), (G + 3, ('="Past seasons: "&MpPast', "Past seasons: 5"), G + 5), (G + 6, "Against the opponent", G + 9)):
        _head(page, row + 1, c, text, last, **edge)
    ws.set_row(row + 2, 50)
    heads = (None, "Player", "Team", "MIN", "Games", "Player", *GROUPS, "All", "Home", "Away", "This season", "Games", "Past seasons", "Games")
    for c, text in enumerate(heads, start=B):
        if c > D:
            _number_head(page, row + 2, c, text, font_size=10, **(edge if c in (G, G + 3, G + 6) else {}))
        else:
            _head(page, row + 2, c, text, **({"align": "left", "indent": 1} if c == C else {}))

    first = FIRST2
    _players(page, first, G + 9)

    def average(games: str, rows: str, part: str, n: str) -> str:
        def cell(which: str) -> str:
            return f"INDEX(PlayerHistory[#Data],{_at(rows, n)},Mp{part}{which})"
        total = "+".join(cell(which) if which == "One" else f"IF(Mp{part}{which}=0,0,{cell(which)})" for which in ("One", "Two", "Three"))
        share = f'IF({cell("Shots")}=0,"",50*{cell("One")}/{cell("Shots")})'
        return f'IF(N({_at(games, n)})=0,"",IF(MpProp={SHARE},{share},({total})/{_at(games, n)}))'
    for i in range(ROWS):
        r, n = first + i, f"$A{first + i + 1}"
        block = _at("MpBlocks", n)
        league = _index("MpNba", f"INT(({block}+1)/2)", "MpProp")
        cells = [_at("MpNowGames", n), _index("MpSeason", n, "MpProp"), _index("MpTeam", block, "MpProp"), f'IF({league}="","",{league})',
                 average("MpPastGames", "MpAllRows", "Past", n), average("MpHomeGames", "MpHomeRows", "Past", n), average("MpAwayGames", "MpAwayRows", "Past", n),
                 average("MpMetNow", "MpMetRows", "Now", n), _at("MpMetNow", n), average("MpMetPast", "MpMetRows", "Past", n), _at("MpMetPast", n)]
        for c, formula in enumerate(cells, start=F):
            look = {"num_format": "0_)" if c in (F, G + 7, G + 9) else LOOK, "bold": c == G}
            page.write(r, c, (f'=IF({n}>MpCount,"",{formula})', ""), page.fmt(**look))

    top, last = first + 1, first + ROWS - 1
    own, own_games = f"$G{top}", f"$F{top}"
    for c, games in ((G + 3, _at("MpPastGames", f"$A{top}")), (G + 4, _at("MpHomeGames", f"$A{top}")), (G + 5, _at("MpAwayGames", f"$A{top}")), (G + 6, f"$N{top}"), (G + 8, f"$P{top}")):
        area = (first, c, last, c)
        for less in (False, True):
            _marks(page, area, own, games, own_games, less, f"(INDEX(MpStatList,MpProp)=\"{LESS}\")={str(less).upper()}")
        _grey(page, area if c < G + 6 else (first, c, last, c + 1), games)
    _grey(page, (first, F, last, G), own_games)
    _tints(page, first, G + 9, (G, G + 3, G + 6))
    _left_out(page, last + 1)
    _notes(page, last + 2)
    _top_chart(page, row + 1)


def _top_chart(page: Page, row: int) -> None:
    """The most-used players of both teams, position by position."""
    book, left = page.book, G + 11
    _head(page, row, left, ("=MpTopTitle", "PTS this season: the players expected to play most"), LAST)
    label = {"value": True, "position": "outside_end", "num_format": '[=0]"";0.0', "font": {"size": 10, "bold": True}}
    area = book.areas["MpTopPositions"]
    names = ["Lists", area[0], book.areas["MpTopNames"][1], area[2], book.areas["MpTopNames"][1]]
    _bar_chart(page, [{"name": name, "categories": names, "values": book.area(values), "fill": {"color": color}, "border": {"none": True}, "data_labels": label, "gap": 25}
                      for name, values, color in (("Away team", "MpTopAway", AWAY), ("Home team", "MpTopHome", HOME))],
               (row + 2, left, row + 2 + len(_top), LAST), {"x": 0.34, "y": 0.0001, "width": 0.56, "height": 0.9998}, num_font={"size": 10})


def _view3(page: Page) -> None:
    ws, row = page.ws, VIEW3
    _view_bar(page, row, "View 3:  two players head to head")
    middle = D + 8
    for side, first, color in (("Away", D, AWAY), ("Home", middle + 1, HOME)):
        _head(page, row + 1, first, (f'=Mp{side}Shown&IF(Mp{side}Shown="",""," ("&Mp{side}Code&")")', ""), first + 7, color, font_size=12)
    _head(page, row + 1, middle, None, color=NAVY)
    _head(page, row + 2, middle, "Prop", color=NAVY)
    ws.set_row(row + 2, 50)
    heads = ("This season", *GROUPS, "Past, all", "Past, home", "Past, away", "vs opp. now", "vs opp. past")
    first = FIRST3                          # the games, then the props
    for i, label in enumerate(("Games", *(label for label, _ in STATS))):
        _head(page, first + i, middle, label, color=NAVY)
        ws.set_row_pixels(first + i, HEIGHT)
    sources = {SEASON: ("MpAllRows", "Now", "MpNowGames"), PAST: ("MpAllRows", "Past", "MpPastGames"), PAST_HOME: ("MpHomeRows", "Past", "MpHomeGames"),
               PAST_AWAY: ("MpAwayRows", "Past", "MpAwayGames"), MET: ("MpMetRows", "Now", "MpMetNow"), MET_PAST: ("MpMetRows", "Past", "MpMetPast")}
    end = first + len(STATS)
    for side, step, color in (("Away", -1, AWAY), ("Home", 1, HOME)):
        at = f"Mp{side}At"
        season = middle + step
        for a, head in enumerate(heads, start=1):
            c = middle + step * a
            _number_head(page, row + 2, c, head, color, font_size=10)
            games = xl_rowcol_to_cell(first, c, row_abs=True)
            game_cell = f'=IF({at}="","",{_at(sources[a][2], at)})' if a in sources else ""
            page.write(first, c, (game_cell, "") if game_cell else None, page.fmt(num_format="0_)", font_color=NOTE, **band(0)))
            for j, (_, key) in enumerate(STATS, start=1):
                r, parts = first + j, _parts(key)
                if a in sources and len(parts) == 1:
                    rows, part, _ = sources[a]
                    formula = f'IF(N({games})=0,"",{_average(key, lambda i: f"INDEX(PlayerHistory[#Data],{_at(rows, at)},INDEX(Mp{part}Columns,{i + 1}))", games)})'
                elif a in sources:
                    cells = [xl_rowcol_to_cell(first + 1 + next(k for k, (_, other) in enumerate(STATS) if other == f"{BASE[p]}_pg"), c) for p in parts]
                    formula = f'IF({cells[0]}="","",{"+".join(cells)})'
                elif a == TEAM:
                    formula = f'IF({at}="","",{_index("MpTeam", _at("MpBlocks", at), j)})'
                else:
                    league = _index("MpNba", f"INT(({_at('MpBlocks', at)}+1)/2)", j)
                    formula = f'IF({at}="","",IF({league}="","",{league}))'
                page.write(r, c, ("=" + formula, ""), page.fmt(num_format=LOOK, bold=a == SEASON, **band(j, {len(STATS): "table", len(PROPS): "group"}.get(j, ""))))
        others = sorted((middle + step * PAST, middle + step * MET_PAST))
        own, cell = (xl_rowcol_to_cell(first + 1, c, col_abs=c == season) for c in (season, others[0]))
        games, own_games = (xl_rowcol_to_cell(first, c, row_abs=True, col_abs=c == season) for c in (others[0], season))
        less = first + 1 + next(i for i, (_, key) in enumerate(STATS) if key == LESS_IS_BETTER)
        for top, last, swapped in ((first + 1, less - 1, False), (less, less, True), (less + 1, end, False)):
            own = xl_rowcol_to_cell(top, season, col_abs=True)
            _marks(page, (top, others[0], last, others[1]), own, games, own_games, swapped)
        _grey(page, (first + 1, others[0], end, others[1]), games)
        _grey(page, (first + 1, season, end, season), own_games)
    page.write(end + 1, B, NOTE_FACES, page.note)
    _who(page, row + 1)
    _faces(page, first + 1, middle)


def _who(page: Page, row: int) -> None:
    """The two yellow cells, and a few facts about each player."""
    _head(page, row, B, "Pick a player of each team", C, NAVY, align="left", indent=1)
    note = page.fmt(font_color=NOTE, italic=True, indent=1)
    for r, side, color in ((row + 1, "Away", AWAY), (row + 8, "Home", HOME)):
        at, pick = f"Mp{side}At", f"Mp{side}Typed"
        games, minutes, missed = _at("MpNowGames", at), _at("MpMinutes", at), f'INDEX(FantasyPlayers[missed],{_at("MpRosterRows", at)})'
        _head(page, r, B, (f"=Mp{side}Name", f"{side} team"), C, color, align="left", indent=1)
        page.pick(f"Mp{side}Player", r + 1, B, "", f"=Mp{side}List", TYPE_A_NAME, last=C, refuse=False)
        # Excel shows the arrow of a list only once the cell is clicked
        page.write(r + 2, B, (f'=IF({at}="","",IF({pick}Text="","{HINT}",IF({pick}Place="","Not on this team. Another one is shown.","{HINT}")))', ""),
                   page.fmt(bold=True, font_color=color, indent=1), last=C)
        page.rule((r + 2, B, r + 2, C), f'=LEFT($B${r + 3},3)="Not"', font_color=WARNING)
        page.write(r + 5, B, (f'=IF({at}="","",IF({pick}Text="","Empty: the one expected to play most.",""))', ""), note, last=C)
        page.write(r + 3, B, (f'=IF({at}="","",INDEX({{"Guard","Forward","Center","Position unknown"}},INT(({_at("MpBlocks", at)}+1)/2))&IF({minutes}="","",",  "&TEXT({minutes},"0.0")&" minutes per game"))', ""),
                   page.fmt(indent=1), last=C)
        page.write(r + 4, B, (f'=IF({at}="","",IF({games}=0,"No games",{games}&IF({games}=1," game"," games"))&" this season"&IF(N({missed})=0,"",",  missed the last "&{missed}))', ""), page.fmt(indent=1), last=C)


def _faces(page: Page, first: int, middle: int) -> None:
    """This season's averages of both players, back to back, level with their rows. Without TS%, which would dwarf the others."""
    _head(page, first - 3, FACES, "This season", LAST)
    label = {"value": True, "position": "outside_end", "font": {"size": 10, "bold": True}, "num_format": '0.0;0.0;""'}
    ws, last = page.ws.get_name(), first + SHARE - 2
    _bar_chart(page, [{"name": name, "categories": [ws, first, middle, last, middle], "values": page.book.area(values), "fill": {"color": color}, "border": {"none": True}, "data_labels": label}
                      for name, values, color in (("Away player", "MpFaceAway", AWAY), ("Home player", "MpFaceHome", HOME))],
               (first, FACES, last, LAST), {"x": 0.17, "y": 0.0001, "width": 0.8, "height": 0.9998}, from_zero=False, label_position="low", num_font={"size": 10, "bold": True})


def _face(side: str, sign: str, j: int) -> str:
    """The season average of the player in view 3 as a bar, to the left when negative. One below zero has no bar."""
    c = D + 8 + (1 if side == "Home" else -1)
    value = f"'Matchup Props'!{xl_rowcol_to_cell(FIRST3 + 1 + j, c, True, True)}"
    return f"={sign}MAX(0,{_shown_zero(value)})"


COLUMNS += tuple(Column(f"MpFace{side}", [_face(side, sign, j) for j in range(SHARE - 1)], f"MpFace{side}", 0) for side, sign in (("Away", "-"), ("Home", "")))
HINT = "↑ Click here, then the arrow ▼"
LOOK = number("pts_pg")                     # TS%, too, so that 58.3 stands beside points in views 1 to 3
LESS = next(label for label, key in STATS if key == LESS_IS_BETTER)
NOTE_MARKS = f"▲ ▼  at least 10% and 0.5 above or below the player's own season average ({LESS}: colors swapped).  Often the minutes have changed, not the player.  Grey: under {FEW} games, no mark.  Under {FEW} games this season: no marks at all."
NOTE_GROUPS = f"Team: this season's games of everyone now on the roster at the position.  NBA: regular season, only players with {MINUTES}+ MIN, so it is usually higher than the team's."
NOTE_FACES = "vs opp.: games against the other player's team of today, this season (now) and in the past seasons.  Marks, grey, team and NBA: as under view 2."
NOTE_PAST = '="Past seasons: "&MpPastText&", for any team the player was on.  All games count, playoffs too.  Order: position, team, expected minutes."'
NOTE_PAST_TEXT = "Past seasons: the last 5 seasons, for any team the player was on.  All games count, playoffs too.  Order: position, team, expected minutes."

_stats = "EFF: points + rebounds + assists + steals + blocks - missed shots - missed free throws - turnovers.  TS%: true shooting, which counts threes and free throws."
_scoring = "FPTS: fantasy points, with the scoring picked on Fantasy."
NOTE_STATS = f'=IF(ScoringNote="","{_scoring}",ScoringNote)&"  {_stats}"'
NOTE_STATS_TEXT = f"{_scoring}  {_stats}"

SHEET = Sheet("Matchup Props", "Every player of both teams of a game: 12 props, FPTS, EFF and TS%, this season, in past seasons and against the opponent.", write, VALUES, COLUMNS,
              typed=(Typed("MpAwayTyped", ["MpAwayPlayer"]), Typed("MpHomeTyped", ["MpHomePlayer"])))
