"""The Trends sheet: up to three players or teams season by season, and the first of them game by game and by month.

From top to bottom: the yellow cells, the seasons as a chart and a table, the games as a chart, the months. Each section
finds its rows from the constants here, so a longer one moves those after it.

A filter such as "Home" needs single games. Then the averages come from PlayerGames, which has about 100,000 rows, or for
teams from TeamGames:
- the games of the first pick are looked up once, one after the other, into the hidden Lists sheet. The months and the
  second chart read them there.
- the seasons ask PlayerGames or TeamGames itself, but only while a filter is set.
"""

from __future__ import annotations

from xlsxwriter.utility import xl_range_abs, xl_rowcol_to_cell

from ..queries import PLAYER_GAMES
from . import names
from .stats import MONTHS, SEASONS, TEAM_TRENDS, latest_position
from .style import BLUE, LINE, NO_DATA, NOTE, PANEL, TYPE_A_NAME, WARNING, Column, Page, Sheet, Typed, Value, band

INPUTS = 2                                  # the block with the yellow cells: a header and INPUT_ROWS rows, then a message
INPUT_ROWS = 4
MESSAGE = INPUTS + INPUT_ROWS + 1
CHART, CHART_ROWS = MESSAGE + 1, 14
TABLE = CHART + CHART_ROWS + 2              # the header of the seasons; the row above it is hidden and holds the seasons as numbers
FIRST = 3                                   # the column of the first season
LAST = FIRST + SEASONS - 1
LINES = (("●", BLUE, "circle"), ("■", "#C2570C", "square"), ("▲", "#1B8A5A", "triangle"))
SECOND, REFERENCE = len(LINES) + 1, len(LINES) + 2      # rows of the table, counted from its header
PLAYED = REFERENCE + 1                                  # the first of the rows with the number of games
END = REFERENCE + len(LINES)
GAMES = TABLE + END + 4                     # the header of the games, then the row with their yellow cells and the chart
GAME_CHART, GAME_CHART_ROWS = GAMES + 2, 14
MONTH_TABLE = GAME_CHART + GAME_CHART_ROWS + 3
REFERENCE_MINUTES = 20
PICKS = ("LeBron James", "Stephen Curry", "Kevin Durant")   # in the file as it is published
MINUTES = '"min_pg"'
WIDTHS, SEASON_WIDTH, MARGIN = (0, 3.5, 25), 12.4, 11       # the margin leaves room for the right-hand axis
GREY_LINE, NUMBER_LINE = "#5B6675", "#C2570C"
FEW = 5                                     # with fewer games a number is grey and slanted

SHOWN = 82                                  # games in the second chart: a whole season
ROWS = 1100                                 # room for the games of one team in ten seasons; the most so far are 883
NEAR = 1500                                 # rows of the table in which the next game usually is: about two weeks
SHORT = 10                                  # with fewer minutes a game has no dot per 36 minutes: 3 points in 1 minute would be 108

# label, yellow cell, column of PlayerGames and TeamGames, choices, what they are in that column. "Started" is for players only
FILTERS = (("Where", "TrendWhere", "home_away", ("Home", "Away"), '"HOME","AWAY"'), ("Against", "TrendAgainst", "opponent", (), ""),
           ("Started", "TrendStarted", "starter", ("Yes", "No"), "1,0"), ("Result", "TrendResult", "result", ("Won", "Lost"), '"W","L"'))
PLAYERS_ONLY = "TrendStarted"
# A statistic of a team in single games: the columns of TeamGames to add up above and below the line, and a factor. A part
# can have a second column with a weight. Nothing below the line: divided by the number of games that have the figure.
TEAM_GAMES = {
    "margin_pg": ("team_score", (-1, "opponent_score"), "", None, 1),
    "pts_pg": ("team_score", None, "", None, 1), "opp_pts_pg": ("opponent_score", None, "", None, 1),
    "fg_pct": ("fgm", None, "fga", None, 100), "fg3_pct": ("fg3m", None, "fg3a", None, 100), "ft_pct": ("ftm", None, "fta", None, 100),
    "efg_pct": ("fgm", (0.5, "fg3m"), "fga", None, 100), "opp_efg_pct": ("opp_fgm", (0.5, "opp_fg3m"), "opp_fga", None, 100),
    "ts_pct": ("team_score", None, "fga", (0.44, "fta"), 50),
    "pace": ("poss", None, "minutes", None, 48), "off_rtg": ("team_score", None, "poss", None, 100),
    "def_rtg": ("opponent_score", None, "poss", None, 100), "net_rtg": ("team_score", (-1, "opponent_score"), "poss", None, 100),
    "oreb_rate": ("oreb", None, "oreb", (1, "opp_dreb"), 100),
    "tov_rate": ("tov", None, "poss", None, 100), "opp_tov_rate": ("opp_tov", None, "poss", None, 100),
    "wins": ("", None, "", None, 1), "losses": ("", None, "", None, 1),        # counted by the result
}
WON = 'IF(TrendKey{}="wins","W","L")'
SHARES = '{"fg_pct","fg3_pct","ft_pct","efg_pct","ts_pct"}'     # each is a sum over another sum, never an average of games


def _key(stat: str) -> str:
    return (f'=IFERROR(IF(TrendTeams,INDEX(TeamStatKeys,MATCH({stat},TeamStatList,0)),'
            f'INDEX(PlayerStatKeys,MATCH({stat},PlayerStatList,0))),"")')


def _scale(key: str) -> str:
    return f'=IF(OR(RIGHT({key},4)="_pct",RIGHT({key},5)="_rate"),100,1)'


def _per_36(key: str) -> str:
    return f'=AND(TrendPer="36 minutes",NOT(TrendTeams),RIGHT({key},3)="_pg",{key}<>"min_pg")'


def _unit(key: str, per_36: str) -> str:
    return f'IF({per_36}," per 36 minutes",IF(RIGHT({key},3)="_pg"," per game",""))'


def _season(pick: str) -> str:
    return f'=IFERROR(INDEX(Seasons[season],MATCH({pick},Seasons[season_label],0)),"")'


def _who(i: int, typed: str) -> tuple[Value, ...]:
    """The team or player of a pick, and the name to show: as the data spells it."""
    pick, at = f"TrendPick{i}", f"INDEX(TrendAt,{i})"
    return (Value(f"TrendID{i}", f'=IF(TrendTeams,IFERROR(INDEX(Teams[team_id],MATCH({pick},Teams[team_name],0)),""),'
                                 f'IFERROR(INDEX(Players[player_id],MATCH({names.of_player("player_id", at)},Players[player_id],0)),""))'),
            Value(f"TrendName{i}", f'=IF(OR(TrendTeams,TrendID{i}=""),{pick}&"",{names.of_player("player", at)})', typed))


def _team_game(key: str) -> tuple:
    return TEAM_GAMES.get(key, (key.removesuffix("_pg"), None, "", None, 1))


def _from_games(s: str) -> tuple[Value, ...]:
    """How to calculate a statistic from single games: the column to add up, the one to divide by, and a factor. Each can
    have a second column ("More") that counts a number of times ("Times"). For players two of the percentages need one:
    0.5 times the threes made above, or 0.44 times the free throws tried below. For teams the columns are in TEAM_GAMES."""
    key, column = f"TrendKey{s}", "MATCH({},PlayerGames[#Headers],0)".format

    def either(name: str, player: str) -> str:
        return f'=IFERROR(IF(TrendTeams,MATCH(INDEX({name},TrendPlace{s}),TeamGames[#Headers],0),{player}),"")'

    def times(name: str, player: str) -> str:
        return f"=IF(TrendTeams,IFERROR(INDEX({name},TrendPlace{s}),0),{player})"
    top = column(f'IFERROR(INDEX({{"fgm","fg3m","ftm","fgm","pts"}},MATCH({key},{SHARES},0)),SUBSTITUTE({key},"_pg",""))')
    bottom = column(f'IF(TrendPer36{s},"min",INDEX({{"fga","fg3a","fta","fga","fga"}},MATCH({key},{SHARES},0)))')
    return (Value(f"TrendPlace{s}", f'=IFERROR(MATCH({key},TeamStatKeys,0),"")', "" if s else 1),
            Value(f"TrendWhole{s}", f'=OR({key}={{"games","dd","td","wins","losses"}})', False),
            Value(f"TrendTop{s}", either("TeamGameTop", top), "" if s else PLAYER_GAMES.index("pts") + 1),
            Value(f"TrendSingle{s}", f'=OR({key}="games",ISNUMBER(TrendTop{s}),AND(TrendTeams,TrendWhole{s}))', not s),      # PlayerGames has no double-doubles
            Value(f"TrendBottom{s}", either("TeamGameBottom", bottom)),
            Value(f"TrendTopMore{s}", either("TeamGameTopMore", column('"fg3m"')), PLAYER_GAMES.index("fg3m") + 1),
            Value(f"TrendTopTimes{s}", times("TeamGameTopTimes", f'IF({key}="efg_pct",0.5,0)'), 0),
            Value(f"TrendBottomMore{s}", either("TeamGameBottomMore", column('"fta"')), PLAYER_GAMES.index("fta") + 1),
            Value(f"TrendBottomTimes{s}", times("TeamGameBottomTimes", f'IF({key}="ts_pct",0.44,0)'), 0),
            Value(f"TrendFactor{s}", times("TeamGameFactor", f'IF(TrendPer36{s},36,IF({key}="ts_pct",50,TrendScale{s}))'), 1))


def _filter(name: str, column: str, choices: tuple[str, ...], codes: str) -> tuple[Value, Value]:
    """A filter as a column of the single games and the value to find there. One that is not set asks for the season type once
    more: to look for one value is much faster than to let all values in. An unknown choice becomes "", which fits no game."""
    off, of_team = _not_set(name), {"opponent": "opponent_id", "starter": "season_type"}.get(column, column)
    team = f"MATCH({name},Teams[team_name],0)"
    known = (f'INDEX({{{codes}}},MATCH({name},{{"{choices[0]}","{choices[1]}"}},0))' if choices else
             f"IF(TrendTeams,INDEX(Teams[team_id],{team}),INDEX(Teams[team],{team}))")
    return (Value(f"{name}At", f'=IF(TrendTeams,MATCH(IF({off},"season_type","{of_team}"),TeamGames[#Headers],0),'
                               f'MATCH(IF({off},"season_type","{column}"),PlayerGames[#Headers],0))', PLAYER_GAMES.index("season_type") + 1),
            Value(f"{name}Key", f'=IF({off},TrendType,IFERROR({known},""))', "REG"))


def _empty(name: str) -> str:
    return f'OR({name}="",{name}="All")'


def _not_set(name: str) -> str:
    return f'OR(TrendTeams,{name}="",{name}="All")' if name == PLAYERS_ONLY else _empty(name)


def _loaded(i: int) -> Value:
    return Value(f"TrendLoaded{i}", f'=IF(AND(TrendFiltered,NOT(TrendTeams),TrendID{i}<>""),ISNUMBER(MATCH(TrendID{i},PlayerGames[player_id],0)),TRUE)', True)


def _message() -> str:
    """What is wrong with the yellow cells above the first chart."""
    def listed(parts, before: str, after: str) -> str:
        names = "&".join(f'IF({wrong},{name}&", ","")' for wrong, name in parts)
        return f'IF({names}="","",{before}&LEFT({names},LEN({names})-2)&"{after} ")'
    found = "&".join((
        'IF(TrendKey="","Pick a statistic for "&LOWER(TrendKind)&". ","")',
        'IF(AND(TrendStat2<>"",TrendKey2=""),"Pick a second statistic for "&LOWER(TrendKind)&". ","")',
        listed([(f'AND(TrendPick{i}<>"",TrendID{i}="")', f"TrendPick{i}") for i in (1, 2, 3)], '"Not in the list of "&LOWER(TrendKind)&": "', ". Pick again."),
        *(f'IF(AND(Trend{end}Pick<>"",Trend{end}=""),"The season "&Trend{end}Pick&" is not in the list. ","")' for end in ("From", "To")),
        listed([(f'{name}Key=""', f'"{label}"') for label, name, *_ in FILTERS], '"Pick from the list: "', "."),
        'IF(AND(TrendPer="36 minutes",NOT(TrendPer36),TrendKey<>""),"Per 36 minutes works only for players and statistics per game. It is ignored for "&TrendStat&". ","")',
        f'IF(AND(TrendTeams,NOT({_empty(PLAYERS_ONLY)})),"Started works only for players. It is ignored here. ","")',
        listed([(f'AND(TrendFiltered,TrendKey{s}<>"",NOT(TrendSingle{s}))', f"TrendStat{s}") for s in ("", "2")], '"No filter works for "', "."),
        listed([(f"NOT(TrendLoaded{i})", f"TrendName{i}") for i in (1, 2, 3)], '"No single games are loaded for "', ". A filter needs them."),
        'IF(AND(TrendFiltered,TrendSeasons=0),"With a filter only the seasons loaded count: "&TrendLoadedSeasons&". Pick other seasons.","")'))
    return f'=IF(COUNT(Status[data_through])=0,"",{found})'


VALUES = (
    Value("TrendTeams", '=TrendKind="Teams"', False),
    Value("TrendKey", _key("TrendStat"), "pts_pg"),
    Value("TrendKey2", _key("TrendStat2")),
    Value("TrendScale", _scale("TrendKey"), 1),
    Value("TrendScale2", _scale("TrendKey2"), 1),
    Value("TrendPer36", _per_36("TrendKey"), False),
    Value("TrendPer362", _per_36("TrendKey2"), False),
    *_from_games(""), *_from_games("2"),
    Value("TrendType", '=IF(TrendGames="Playoffs","POST","REG")', "REG"),
    *(value for i, typed in enumerate(PICKS, start=1) for value in _who(i, typed)),
    *(value for _, name, column, choices, codes in FILTERS for value in _filter(name, column, choices, codes)),
    Value("TrendFiltered", f'=NOT(AND({",".join(_not_set(name) for _, name, *_ in FILTERS)}))', False),
    Value("TrendFilterText", (
        '=IF(TrendFiltered,": "&MID(IF(TrendWhereKey="HOME",", home",IF(TrendWhereKey="AWAY",", away",""))'
        f'&IF(OR(TrendAgainstKey="",{_not_set("TrendAgainst")}),"",", against "&TrendAgainst)&IF(TrendStartedKey=1,", as a starter",IF(TrendStartedKey=0,", off the bench",""))'
        '&IF(TrendResultKey="W",", won",IF(TrendResultKey="L",", lost","")),3,99),"")')),
    # The seasons chosen: blank means no limit, and the two may be the wrong way round. A filter needs seasons in PlayerGames;
    # TeamGames always has all of them.
    Value("TrendFrom", _season("TrendFromPick")),
    Value("TrendTo", _season("TrendToPick")),
    Value("TrendLoaded", "=IF(TrendFiltered,IF(TrendTeams,0,MIN(PlayerGames[season])),0)", 0),
    *map(_loaded, (1, 2, 3)),
    Value("TrendFirst", '=MAX(TrendLoaded,IF(TrendTo="",IF(TrendFrom="",0,TrendFrom),IF(TrendFrom="",0,MIN(TrendFrom,TrendTo))))', 0),
    Value("TrendLast", '=IF(TrendFrom="",IF(TrendTo="",9999,TrendTo),IF(TrendTo="",9999,MAX(TrendFrom,TrendTo)))', 9999),
    Value("TrendSeasons", '=COUNTIFS(Seasons[season],">="&TrendFirst,Seasons[season],"<="&TrendLast)', 0),
    Value("TrendLoadedSeasons", ('=IF(TrendFiltered,IFERROR(INDEX(Seasons[season_label],MATCH(TrendLoaded,Seasons[season],0))&" to "'
                                 '&INDEX(Seasons[season_label],MATCH(MAX(PlayerGames[season]),Seasons[season],0)),"none"),"")')),
    Value("TrendMessage", _message()),
    # The reference line: "<>-" lets every position in, also a blank one
    Value("TrendPosition", f'=IF(OR(TrendTeams,TrendReference<>"Position average"),"",{latest_position("TrendID1")})'),
    Value("TrendReferencePosition", '=IF(TrendReference="Position average",TrendPosition,"<>-")', "<>-"),
    Value("TrendReferenceName", (
        '=IF(OR(TrendReference="",TrendReference="None",TrendKey="",TrendKey="wins",TrendKey="losses"),"",IF(OR(TrendTeams,TrendReference="NBA average"),"NBA average",'
        'IFERROR(INDEX({"Average of guards","Average of forwards","Average of centers"},MATCH(TrendPosition,{"G","F","C"},0)),"")))')),
    Value("TrendTitle", f'=TrendStat&{_unit("TrendKey", "TrendPer36")}&", "&LOWER(TrendGames)&TrendFilterText', "Points per game, regular season"),
    Value("TrendTitle2", f'=IF(TrendKey2="","",TrendStat2&{_unit("TrendKey2", "TrendPer362")})'),
    Value("TrendChartTitle", ('=TrendTitle&IF(TrendReferenceName="","","    ·    Dotted: "&TrendReferenceName)'
                              '&IF(OR(TrendTitle2="",TrendID1=""),"","    ·    Dashed: "&TrendTitle2)'), "Points per game, regular season"),
    # The second chart
    Value("TrendRows", "=IF(TrendTeams,ROWS(TeamGames[team_id]),ROWS(PlayerGames[player_id]))", 1),
    Value("TrendCounted", "=AND(TrendTeams,TrendWhole)", False),            # wins or losses: the second chart counts them, and has no dots
    Value("TrendLater", '=COUNTIF(TrendGameMonths,">"&100*TrendLast+99)', 0),        # games of the first pick after the seasons chosen
    Value("TrendFits", '=COUNTIFS(TrendGameMonths,">"&100*TrendFirst,TrendGameMonths,"<="&100*TrendLast+99)', 0),
    Value("TrendShown", f"=MIN({SHOWN},TrendFits)", 0),
    Value("TrendRollingKey", "=IF(ISNUMBER(MATCH(TrendRolling,{5,10,20},0)),TrendRolling,0)", 10),
    Value("TrendLimit", '=IF(ISNUMBER(TrendNumber),IF(AND(TrendScale=100,ABS(TrendNumber)<=1),100,1)*TrendNumber,"")'),
)


def _team_columns() -> list[Column]:
    """TEAM_GAMES, one line per statistic in the list of teams."""
    parts = [_team_game(key) for _, key in TEAM_TRENDS]
    texts = {"TeamGameTop": [top for top, *_ in parts], "TeamGameTopMore": [more[1] if more else "" for _, more, *_ in parts],
             "TeamGameBottom": [bottom for _, _, bottom, *_ in parts], "TeamGameBottomMore": [more[1] if more else "" for *_, more, _ in parts]}
    numbers = {"TeamGameTopTimes": [more[0] if more else 0 for _, more, *_ in parts], "TeamGameBottomTimes": [more[0] if more else 0 for *_, more, _ in parts],
               "TeamGameFactor": [factor for *_, factor in parts]}
    return [*(Column(name, cells, name) for name, cells in texts.items()), *(Column(name, [f"={n}" for n in cells], name, cells) for name, cells in numbers.items())]


def _chart_column(row: int, missing: str = "NA()") -> list[str]:
    """A row of the table for the chart. A missing season must be #N/A, or the line would drop to zero."""
    at = [f"Trends!{xl_rowcol_to_cell(row, FIRST + i)}" for i in range(SEASONS)]
    return [f'=IF({cell}="",{missing if i == 0 else "NA()"},{cell})' for i, cell in enumerate(at)]


def _axis_seasons() -> list[str]:
    """2017-18 as the number 201718. Unused places repeat the last season, see _by_days."""
    at = [f"Trends!{xl_rowcol_to_cell(TABLE - 1, FIRST + i)}" for i in range(SEASONS)]
    return [f'=IF({cell}="",{"{above}" if i else 0},100*({cell}-1)+MOD({cell},100))' for i, cell in enumerate(at)]


def _game_rows() -> list[str]:
    """Where the games of the first pick are in PlayerGames or TeamGames: each cell searches on from the row before, so that all
    of them together read the table once. First in the rows close by: a newer Excel may prepare a list of all rows it searches."""
    def either(formula: str) -> str:
        return f'IF(TrendTeams,{formula.replace("@", "TeamGames[team_id]")},{formula.replace("@", "PlayerGames[player_id]")})'
    search = "MATCH(TrendID1,INDEX(@,TrendBeforeHere+1):INDEX(@,{}),0)".format
    following = either(f'IFERROR({search(f"MIN(TrendRows,TrendBeforeHere+{NEAR})")},{search("TrendRows")})')
    return [f'=IF(TrendID1="","",IFERROR({either("MATCH(TrendID1,@,0)")},""))', *[f'=IFERROR(TrendBeforeHere+{following},"")'] * (ROWS - 1)]


def _of_game() -> tuple[str, str, str, str]:
    """For one of these games: season and month as one number if the game fits, its place in time if it fits, and what to
    add up above and below the line. A team's game without statistics has nothing to add up, only a winner."""
    row = "TrendRowHere"

    def at(table: str, column: str) -> str:
        return f"INDEX({table}[{column}],{row})"

    def month(table: str) -> str:
        fits = ",".join(f"INDEX({table}[#Data],{row},{name}At)={name}Key" for _, name, *_ in FILTERS)
        return f'IF(AND({at(table, "season_type")}=TrendType,{fits}),100*{at(table, "season")}+MONTH({at(table, "game_date")}),"")'

    def part(table: str, end: str) -> str:
        return f"INDEX({table}[#Data],{row},Trend{end})+IF(Trend{end}Times=0,0,Trend{end}Times*INDEX({table}[#Data],{row},Trend{end}More))"
    known = f'OR({at("TeamGames", "minutes")}="",INDEX(TeamGames[#Data],{row},TrendTop)="")'
    return (f'=IFERROR(IF(TrendTeams,{month("TeamGames")},{month("PlayerGames")}),"")',
            f'=IF(TrendMonthHere="","",IF(TrendTeams,{at("TeamGames", "game_order")},{at("PlayerGames", "game_order")}))',
            f'=IFERROR(IF(TrendCounted,IF({at("TeamGames", "result")}={WON.format("")},1,0),IF(TrendTeams,IF({known},"",{part("TeamGames", "Top")}),'
            f'IF(TrendKey="games",1,{part("PlayerGames", "Top")}))),"")',
            f'=IF(OR({row}="",AND(TrendTeams,TrendTopHere="")),"",IF(TrendBottom="",1,IFERROR(IF(TrendTeams,{part("TeamGames", "Bottom")},{part("PlayerGames", "Bottom")}),"")))')


def _shown_game(k: int) -> tuple[str, str, str, str]:
    """The k-th newest game: its place in time, its place in the chart from 0 to 1, and the heights of dot and rolling average.
    Of wins or losses the line is their number. One game without the statistic does not break the line, two or more do: whole
    seasons lack some."""
    order = f"INDEX(TrendGameShown,{k})"

    def together(first: str) -> tuple[str, str, str]:
        where = f'TrendGameOrder,">="&{first},TrendGameOrder,"<="&{order}'
        return f"SUMIFS(TrendGameTops,{where})", f"SUMIFS(TrendGameBottoms,{where})", f'COUNTIFS({where},TrendGameTops,">-1E9")'
    (one, below, _), (some, all_below, known) = together(order), together(f"LARGE(TrendGameOrder,TrendLater+{k - 1}+TrendRollingKey)")
    return (f'=IF({k}>TrendShown,"",LARGE(TrendGameOrder,TrendLater+{k}))',
            f'=IF({order}="",1,1-({k}-0.5)/TrendShown)',
            f'=IF(OR({order}="",TrendWhole,TrendKey=""),NA(),IFERROR(IF(AND(TrendPer36,{below}<{SHORT}),NA(),{one}/{below}*TrendFactor),NA()))',
            f'=IF(OR({order}="",AND(TrendWhole,NOT(TrendTeams)),TrendKey="",TrendRollingKey=0,{k - 1}+TrendRollingKey>TrendFits),NA(),'
            f'IFERROR(IF({known}<TrendRollingKey-1,NA(),{some}/IF(TrendCounted,1,{all_below})*TrendFactor),NA()))')


def _steps() -> tuple[list[str], list[str]]:
    """The averages of the seasons as a line with steps: a point where the games of a season begin and one where they end."""
    places, heights = [], []
    for i in range(SEASONS):
        season, value = (f"Trends!{xl_rowcol_to_cell(row, FIRST + i)}" for row in (TABLE - 1, TABLE + 1))
        for after in (0, 99):                       # the games from this season on, then those of later seasons
            games = f'COUNTIFS(TrendGameMonths,">"&100*{season}+{after},TrendGameMonths,"<="&100*TrendLast+99,TrendGameOrder,">="&MIN(TrendGameShown))'
            places.append(f'=IF(OR({season}="",TrendShown=0),1,1-{games}/TrendShown)')
        first, last = (f"INDEX(TrendStepPlaces,{2 * i + k})" for k in (1, 2))
        heights += [f'=IF(OR({season}="",{value}="",TrendWhole,{first}={last}),NA(),{value})'] * 2
    return places, heights


def _date_place(c: int) -> str:
    """The first game that stands over a tenth of the second chart, counted from the newest."""
    game = f"ROUNDUP({c}*TrendShown/10+0.5,0)"
    return f'=IF(TrendShown=0,"",IF(({game}-0.5)*10<{c + 1}*TrendShown,TrendShown+1-{game},""))'


# Without a second statistic, Excel would still draw the right-hand axis from 0 to 1. A single point far away draws no
# line, and the number format of the axis hides such large numbers.
FAR = 10 ** 9
_second = f"Trends!{xl_range_abs(TABLE + SECOND, FIRST, TABLE + SECOND, LAST)}"
_games = [[formula] * ROWS for formula in _of_game()]
# Names for the cell of a column that stands in the same row. So all rows have the same formula, which keeps the file small
HERE = {"TrendBeforeHere": "Game before", "TrendRowHere": "Game row", "TrendMonthHere": "Game month", "TrendTopHere": "Game sum"}
_shown = list(zip(*map(_shown_game, range(1, SHOWN + 1))))
COLUMNS = (
    Column("Chart seasons", _axis_seasons(), shown=0),
    *(Column(f"Chart line {k}", _chart_column(TABLE + k), shown="#N/A") for k in range(1, len(LINES) + 1)),
    Column("Chart second statistic", _chart_column(TABLE + SECOND, f"IF(COUNT({_second})=0,{FAR},NA())"), shown=[FAR] + ["#N/A"] * (SEASONS - 1)),
    Column("Chart reference", _chart_column(TABLE + REFERENCE), shown="#N/A"),
    Column("Opponents to pick", ["All", *(f'=IFERROR(INDEX(Teams[team_name],{i}),"")' for i in range(1, 31))], "TrendAgainstList"),
    *_team_columns(),
    Column("Game before", ["", *["={above:Game row}"] * (ROWS - 1)]),
    Column("Game row", _game_rows(), "TrendGameRows"),
    Column("Game month", _games[0], "TrendGameMonths"),
    Column("Game order", _games[1], "TrendGameOrder"),
    Column("Game sum", _games[2], "TrendGameTops"),
    Column("Game divisor", _games[3], "TrendGameBottoms"),
    Column("Shown game", _shown[0], "TrendGameShown"),
    Column("Shown place", _shown[1], shown=1),
    Column("Shown value", _shown[2], "TrendGameValues", "#N/A"),
    Column("Shown rolling average", _shown[3], shown="#N/A"),
    Column("Season average place", _steps()[0], "TrendStepPlaces", 1),
    Column("Season average height", _steps()[1], shown="#N/A"),
    Column("Number place", ["=0", "=1"], shown=[0, 1]),
    Column("Number height", ['=IF(OR(TrendLimit="",TrendWhole,TrendShown=0),NA(),TrendLimit)'] * 2, shown="#N/A"),
    Column("Shown date", [_date_place(c) for c in range(SEASONS)], "TrendGameDates"),
)


def write(page: Page) -> None:
    ws = page.ws
    for name, head in HERE.items():             # Excel counts the row of such a name from cell A1
        page.book.wb.define_name(name, f"=Lists!{xl_rowcol_to_cell(0, page.book.areas[head][1], col_abs=True)}")
    page.title("Trends", LAST + 1, through=True)
    ws.set_column(0, 0, None, None, {"hidden": True})
    for c, width in enumerate((*WIDTHS[1:], *[SEASON_WIDTH] * SEASONS, MARGIN), start=1):
        ws.set_column(c, c, width)
    ws.freeze_panes(MESSAGE + 1, 0)
    _inputs(page)
    _chart(page)
    _seasons(page)
    _game_by_game(page)
    _months(page)


def _inputs(page: Page) -> None:
    """What to show, for whom, and from which seasons and games. The cells for the second chart are next to it."""
    names = f'=IF({xl_rowcol_to_cell(INPUTS + 1, FIRST, True, True)}="Teams",{{}},{{}})'
    stats, who, clear = names.format("TeamStatList", "PlayerStatList"), names.format("TeamList", "PlayerList"), "Pick a name from the list, or clear the cell."
    season = "Pick a season from the list, or clear the cell."
    filters = [(label, name, "All", ["All", *choices] if choices else "=TrendAgainstList", "Pick from the list.") for label, name, _, choices, _ in FILTERS]
    blocks = [
        ("What", 1, FIRST, FIRST + 1, [
            ("Compare", "TrendKind", "Players", ["Players", "Teams"], "Pick one of the two."),
            ("Statistic", "TrendStat", "Points", stats, "Pick a statistic from the list."),
            ("Second statistic (dashed)", "TrendStat2", "", stats, "Pick a statistic from the list, or clear the cell."),
            ("Per", "TrendPer", "Game", ["Game", "36 minutes"], "Pick one of the two."),
        ]),
        ("Who", 5, 6, 7, [
            ("First", "TrendPick1", PICKS[0], who, TYPE_A_NAME),
            ("Second", "TrendPick2", PICKS[1], who, clear),
            ("Third", "TrendPick3", PICKS[2], who, clear),
            ("Reference", "TrendReference", "None", ["None", "NBA average", "Position average"], "Pick one from the list."),
        ]),
        ("Which seasons", 8, 9, 10, [
            ("Games", "TrendGames", "Regular season", ["Regular season", "Playoffs"], "Pick one of the two."),
            ("From season", "TrendFromPick", "", "=SeasonLabelList", season),
            ("To season", "TrendToPick", "", "=SeasonLabelList", season),
        ]),
        ("Which games", 11, 12, 13, filters),
    ]
    starts = {first: head for head, first, *_ in blocks}

    def gap(c: int) -> dict:
        return {"left": 5, "left_color": "#FFFFFF", "indent": 1} if c in starts and c > 1 else {}
    for r in range(INPUTS, INPUTS + INPUT_ROWS + 1):
        for c in range(1, LAST + 2):
            look = {"bg_color": BLUE, "font_color": "white"} if r == INPUTS else {"bg_color": PANEL}
            page.write(r, c, starts.get(c) if r == INPUTS else None, page.fmt(bold=True, **look, **gap(c)))
    for _, first, cell, last, lines in blocks:
        for r, (label, name, value, source, message) in enumerate(lines, start=INPUTS + 1):
            page.write(r, first, label, page.fmt(bold=True, bg_color=PANEL, **gap(first)))
            page.pick(name, r, cell, value, source, message, last=last, refuse=not name.startswith("TrendPick"))
    page.write(INPUTS + 4, 9, "Blank: all seasons", page.fmt(italic=True, font_color=NOTE, bg_color=PANEL))

    page.write(MESSAGE, 1, (
        f'=IF(COUNT(Status[data_through])=0,"{NO_DATA}",IF(TrendMessage<>"",TrendMessage,IF(AND(TrendFiltered,NOT(TrendTeams)),'
        '"With a filter only the single games loaded count: "&TrendLoadedSeasons&". The Start sheet can load more.","")))', NO_DATA),
        page.fmt(bold=True, font_color=WARNING))
    page.rule((MESSAGE, 1, MESSAGE, 1), '=TrendMessage=""', font_color=NOTE)


def _value(table: str, where: str, key: str) -> str:
    """The value of the one row of a table that fits, or the average of several: percentages times 100, or per 36 minutes."""
    def average(column: str) -> str:
        return f"AVERAGEIFS(INDEX({table}[#Data],0,MATCH({column},{table}[#Headers],0)),{table}[season_type],TrendType,{where})"

    if not key.startswith("TrendKey"):
        return average(key)
    second = key.removeprefix("TrendKey")
    plain = f"{average(key)}*TrendScale{second}"
    return plain if table.startswith("Team") else f'IF(TrendPer36{second},{average(key)}/{average(MINUTES)}*36,{plain})'


def _of_pick(number: int, tables: str, when: str, filtered: tuple[str, str], key: str = "TrendKey") -> tuple[str, str]:
    """The value of a pick in a season or month, from the team or the player table, or with a filter from single games:
    `filtered`, for a team and for a player. `when` has {t} for the name of the table."""
    team, player = f"Team{tables}", f"Player{tables}"
    team = _value(team, f"{team}[team_id],TrendID{number},{when.format(t=team)}", key)
    player = _value(player, f"{player}[player_id],TrendID{number},{player}[is_total],1,{when.format(t=player)}", key)
    return f'=IFERROR(IF(TrendTeams,IF(TrendFiltered,{filtered[0]},{team}),IF(TrendFiltered,{filtered[1]},{player})),"")', ""


def _by_days(chart) -> None:
    """Treat the seasons as days, even though they are plain numbers. Excel then draws from the first season to the last
    one there is, whatever their number, and the ones repeated behind it take no room. 201718 and 201819 are 101 days apart."""
    chart._write_auto = lambda _: chart._xml_empty_tag("c:auto", [("val", 0)])
    chart._write_label_offset = lambda n: (chart._xml_empty_tag("c:lblOffset", [("val", n)]), chart._xml_empty_tag("c:baseTimeUnit", [("val", "days")]))


def _place(page: Page, chart, row: int, rows: int, left: float, seasons: float, y: float, height: float) -> None:
    """A chart as wide as the table, its drawing area from `left` of a column behind the first season, `seasons` columns wide."""
    pixels = [int(w * 7 + 0.5) + 5 for w in (*WIDTHS[1:], *[SEASON_WIDTH] * SEASONS, MARGIN)]
    width = sum(pixels)
    chart.set_plotarea({"layout": {"x": (sum(pixels[:2]) + left * pixels[2]) / width, "y": y, "width": seasons * pixels[2] / width, "height": height}})
    chart.set_chartarea({"border": {"color": LINE}})
    chart.set_legend({"none": True})
    chart.set_size({"width": width, "height": 20 * rows})
    chart.show_na_as_empty_cell()           # package.py adds that empty means a gap
    page.ws.insert_chart(row, 1, chart)


GRID = {"visible": True, "line": {"color": "#E5E7EB"}}


def _chart(page: Page) -> None:
    book, labels = page.book, page.book.area("Chart seasons")
    chart = book.wb.add_chart({"type": "line"})
    for k, (_, color, marker) in enumerate(LINES, start=1):
        chart.add_series({
            "name": ["Trends", TABLE + k, 2], "categories": labels, "values": book.area(f"Chart line {k}"), "line": {"color": color, "width": 2.5},
            "marker": {"type": marker, "size": 7, "fill": {"color": color}, "border": {"color": "#FFFFFF"}}})
    chart.add_series({"name": ["Trends", TABLE + REFERENCE, 2], "categories": labels, "values": book.area("Chart reference"),
                      "line": {"color": GREY_LINE, "width": 2, "dash_type": "round_dot"}, "marker": {"type": "none"}})
    chart.add_series({"name": ["Trends", TABLE + SECOND, 2], "categories": labels, "values": book.area("Chart second statistic"), "y2_axis": True,
                      "line": {"color": LINES[0][1], "width": 2, "dash_type": "dash"}, "marker": {"type": "none"}})
    chart.set_title({"name": f"=Lists!{xl_rowcol_to_cell(*book.areas['TrendChartTitle'][:2], True, True)}", "name_font": {"size": 12}})
    # The table below the chart names the lines, next to their marks
    chart.set_x_axis({"date_axis": True, "major_unit": 101, "major_unit_type": "days", "num_format": '[<9999]"";0000-00', "num_font": {"size": 10},
                      "line": {"color": "#9AA5B4"}, "label_position": "low"})
    chart.set_y_axis({"major_gridlines": GRID, "num_format": "General", "line": {"none": True}, "num_font": {"size": 10}})
    chart.set_y2_axis({"num_format": f'[=0]"";[>={FAR // 1000}]"";General', "line": {"none": True}, "major_tick_mark": "none", "num_font": {"size": 10, "color": LINES[0][1]}})
    _by_days(chart)
    # With all ten seasons, each one stands above its column in the table
    _place(page, chart, CHART, CHART_ROWS, 0.5, SEASONS - 1, 0.13, 0.73)


def _seasons(page: Page) -> None:
    """The numbers in the chart: one row per line, in the columns of the seasons. Then the number of games behind them."""
    ws, head = page.ws, page.fmt(bg_color=BLUE, font_color="white", bold=True)
    ws.set_row(TABLE - 1, None, None, {"hidden": True})
    page.write(TABLE, 1, "Season by season", head, last=2)
    looks = [band(k, {SECOND: "", REFERENCE: "group", END: "table"}.get(k + 1, "group" if k + 1 == len(LINES) else "")) for k in range(END)]
    rows = [*((symbol, color, f"TrendID{k}", f"TrendName{k}", "") for k, (symbol, color, _) in enumerate(LINES, start=1)),
            ("– –", LINES[0][1], "TrendTitle2", "TrendStat2", "no second statistic"),
            ("· · ·", GREY_LINE, "TrendReferenceName", "TrendReferenceName", "no reference line"),
            *((symbol, color, f"TrendID{k}", '"Games"', "") for k, (symbol, color, _) in enumerate(LINES, start=1))]
    for r, ((symbol, color, known, name, without), look) in enumerate(zip(rows, looks), start=TABLE + 1):
        page.write(r, 1, (f'=IF({known}="","","{symbol}")', ""), page.fmt(font_color=color, bold=True, align="center", **look))
        page.write(r, 2, (f'=IF({known}="","{without}",{name})', without), page.fmt(font_color=NOTE, **look))
        page.write(r, LAST + 1, None, page.fmt(**look))
    page.rule((TABLE + 1, 2, TABLE + REFERENCE, 2), f'={xl_rowcol_to_cell(TABLE + 1, 1, col_abs=True)}<>""', bold=True, font_color="#000000")
    page.write(TABLE, LAST + 1, None, head)
    for i in range(SEASONS):
        c = FIRST + i
        season = xl_rowcol_to_cell(TABLE - 1, c, row_abs=True)
        when = f"{{t}}[season],{season}"
        page.write(TABLE - 1, c, (f'=IF({i + 1}>TrendSeasons,"",SMALL(Seasons[season],COUNTIF(Seasons[season],"<"&TrendFirst)+{i + 1}))', ""))
        page.write(TABLE, c, (f'=IF({season}="","",INDEX(Seasons[season_label],MATCH({season},Seasons[season],0)))', ""),
                   page.fmt(bg_color=BLUE, font_color="white", bold=True, align="center"))
        league = _value("TeamSeasons", f'TeamSeasons[team],"LEAGUE",{when.format(t="TeamSeasons")}', "TrendKey")
        group = _value("PlayerSeasons", (f'{when.format(t="PlayerSeasons")},PlayerSeasons[is_total],1,PlayerSeasons[min_pg],">={REFERENCE_MINUTES}",'
                                         "PlayerSeasons[position],TrendReferencePosition"), "TrendKey")

        def single_games(k: int, s: str, table: str) -> tuple[str, str, str]:
            """With a filter, for the k-th pick: how many games fit, and the sums above and below the line."""
            if k == 1 and not s:                # already found
                where = f'TrendGameMonths,">"&100*{season},TrendGameMonths,"<"&100*{season}+13'
                return f"COUNTIFS({where})", f"SUMIFS(TrendGameTops,{where})", f"SUMIFS(TrendGameBottoms,{where})"
            where = (f"{table}[{'team_id' if table == 'TeamGames' else 'player_id'}],TrendID{k},{table}[season],{season},{table}[season_type],TrendType,"
                     + ",".join(f"INDEX({table}[#Data],0,{name}At),{name}Key" for _, name, *_ in FILTERS))
            known = where + (',TeamGames[minutes],">0"' if table == "TeamGames" else "")

            def total(end: str) -> str:
                one, more = (f"SUMIFS(INDEX({table}[#Data],0,Trend{end}{which}{s}),{known})" for which in ("", "More"))
                return f"{one}+IF(Trend{end}Times{s}=0,0,Trend{end}Times{s}*{more})"
            if table == "PlayerGames":
                return f"COUNTIFS({where})", total("Top"), f'IF(TrendBottom{s}="",{played(k)},{total("Bottom")})'
            return (f"COUNTIFS({where})", f"IF(TrendWhole{s},COUNTIFS({where},TeamGames[result],{WON.format(s)}),{total('Top')})",
                    f'IF(TrendBottom{s}="",COUNTIFS({known},INDEX(TeamGames[#Data],0,TrendTop{s}),"<>"),{total("Bottom")})')

        def played(k: int) -> str:
            return xl_rowcol_to_cell(TABLE + REFERENCE + k, c, row_abs=True)

        def average(k: int, s: str = "") -> tuple[str, str]:
            """The number of games is in the rows below. Without any, there is nothing to add up."""
            def found(table: str) -> str:
                _, top, bottom = single_games(k, s, table)
                return f'IF(OR(N({played(k)})=0,NOT(TrendSingle{s})),"",IF(TrendKey{s}="games",{played(k)},({top})/IF(TrendWhole{s},1,{bottom})*TrendFactor{s}))'
            return _of_pick(k, "Seasons", when, (found("TeamGames"), found("PlayerGames")), f"TrendKey{s}")

        def number_of(k: int) -> tuple[str, str]:
            return tuple(f'IF(OR(TrendID{k}="",NOT(TrendLoaded{k}),{season}=""),"",{single_games(k, "", table)[0]})' for table in ("TeamGames", "PlayerGames"))

        found = [*(average(k) for k in (1, 2, 3)), average(1, "2"),
                 (f'=IF(TrendReferenceName="","",IFERROR(IF(TrendTeams,{league},{group}),""))', ""),
                 *(_of_pick(k, "Seasons", when, number_of(k), '"games"') for k in (1, 2, 3))]
        for r, (formula, look) in enumerate(zip(found, looks), start=TABLE + 1):
            page.write(r, c, formula, page.fmt(num_format="0" if r > TABLE + REFERENCE else "0.0", align="center", **look))
    # Few games: the value and the number of games step back
    for r, last, games in ((TABLE + 1, TABLE + len(LINES), TABLE + PLAYED), (TABLE + SECOND, TABLE + SECOND, TABLE + PLAYED), (TABLE + PLAYED, TABLE + END, TABLE + PLAYED)):
        at = xl_rowcol_to_cell(games, FIRST)
        page.rule((r, FIRST, last, LAST), f"=AND(ISNUMBER({at}),{at}<{FEW})", font_color="#7C8796", italic=True)
    for r, last, whole in ((TABLE + 1, TABLE + len(LINES), "TrendWhole"), (TABLE + SECOND, TABLE + SECOND, "TrendWhole2")):
        page.rule((r, FIRST, last, LAST), f"={whole}", num_format="0")
    newest = "The newest season counts the games played so far.  "
    page.write(TABLE + END + 1, 1, (
        f'=IF(MAX({xl_range_abs(TABLE - 1, FIRST, TABLE - 1, LAST)})<MAX(Seasons[season]),"","{newest}")&"Grey and slanted: fewer than {FEW} games.  "'
        '&IF(OR(TrendTitle2="",TrendID1=""),"","Dashed line, right-hand axis: "&TrendTitle2&", "&TrendName1&".")'
        '&IF(AND(ScoringNote<>"",OR(TrendStat="Fantasy points",TrendStat2="Fantasy points")),"  "&SUBSTITUTE(ScoringNote,"FPTS","Fantasy points"),"")', f"{newest}Grey and slanted: fewer than {FEW} games.  "), page.note)
    page.write(TABLE + END + 2, 1, (
        '=IF(OR(TrendReference="",TrendReference="None",TrendKey=""),"",IF(OR(TrendKey="wins",TrendKey="losses"),"There is no NBA average of wins and losses.",'
        'IF(TrendTeams,"Dotted line: all teams together"&IF(TrendFiltered,", from all their games.",".")&IF(TrendReference="Position average"," Teams have no position.",""),'
        'IF(TrendReferenceName="","The position of the first player is not known.",'
        f'"Dotted line: the plain average of all "&IF(TrendReference="NBA average","players",MID(TrendReferenceName,12,20))&" with {REFERENCE_MINUTES} or more minutes per game that season"'
        '&IF(TrendPer36,", divided by their average minutes and times 36","")&IF(TrendFiltered,", from all their games.",".")))))', ""), page.note)


def _game_by_game(page: Page) -> None:
    """The latest games of the first pick: a dot for each, a rolling average, the average of the season and a typed number."""
    book, head, panel = page.book, page.fmt(bg_color=BLUE, font_color="white", bold=True), {"bg_color": PANEL, "bold": True}
    page.write(GAMES, 1, (
        '=IF(COUNT(Status[data_through])=0,"Game by game",IF(TrendID1="","Game by game: pick a first "&IF(TrendTeams,"team.","player."),'
        'TrendName1&", game by game: "&IF(COUNT(TrendGameRows)=0,"no single games are loaded for this "&IF(TrendTeams,"team.","player."),'
        'IF(AND(TrendWhole,NOT(TrendTeams)),TrendStat&" has no value for a single game. Pick another statistic.",IF(TrendShown=0,"no loaded game fits.",'
        'LOWER(TrendStat)&IF(TrendPer36," per 36 minutes","")&IF(AND(TrendCounted,TrendRollingKey>0)," in "&TrendRollingKey&" games at a time","")&", latest "&IF(TrendShown=1,"",TrendShown)&IF(TrendType="POST"," playoff"," regular-season")&" game"&IF(TrendShown=1,"","s")&TrendFilterText)))))',
        "Game by game"), head, last=LAST + 1)
    row = GAMES + 1
    for c in range(1, LAST + 2):
        page.write(row, c, None, page.fmt(**panel))
    page.write(row, 1, "Rolling average (games)", page.fmt(**panel))
    page.pick("TrendRolling", row, 3, 10, [5, 10, 20], "Pick 5, 10 or 20.")
    page.write(row, 4, "Your number", page.fmt(**panel, align="right", indent=1))
    page.pick("TrendNumber", row, 5, None, message="Type a number, such as 24.5, or clear the cell.", least=-1000)
    for c, last, color, text in (                   # the marks of the lines, and what is wrong with the two cells
        (6, 6, LINES[0][1], 'IF(OR(TrendShown=0,TrendCounted),"","●  One game")'),
        (7, 8, LINES[0][1], '''IF(AND(TrendRolling="",NOT(TrendCounted)),"",IF(TrendRollingKey=0,"Pick 5, 10 or 20 games.",IF(TrendShown=0,"",IF(TrendRollingKey>TrendFits,"Fewer than "&TrendRollingKey&" games fit.","▬  "&IF(TrendCounted,TrendStat&" in ","Average of ")&TrendRollingKey&" games"))))'''),
        (9, 10, GREY_LINE, 'IF(OR(TrendShown=0,TrendCounted),"","· · ·  Average of the season")'),
        (11, 13, NUMBER_LINE, (
            'IF(TrendNumber="",IF(OR(TrendShown=0,TrendCounted),"","– –  Type a number to compare"),IF(TrendLimit="","Type your number as a number.",'
            'IF(COUNT(TrendGameValues)=0,"","– –  "&TrendLimit&" reached in "&COUNTIF(TrendGameValues,">="&TrendLimit-0.000001)&" of "&COUNT(TrendGameValues)&" games")))'))):
        page.write(row, c, (f"={text}", ""), page.fmt(bg_color=PANEL, bold=True, font_color=color, indent=0 if c == 11 else 1), last=last if last > c else None)

    chart = book.wb.add_chart({"type": "scatter", "subtype": "straight"})
    x = book.area("Shown place")
    flat = {"marker": {"type": "none"}}
    chart.add_series({"name": "One game", "categories": x, "values": book.area("Shown value"), "line": {"none": True},
                      "marker": {"type": "circle", "size": 6, "fill": {"color": "#8DB4E2"}, "border": {"color": BLUE}}})
    chart.add_series({"name": "Average of the season", "categories": book.area("Season average place"), "values": book.area("Season average height"), "line": {"color": GREY_LINE, "width": 2, "dash_type": "round_dot"}, **flat})
    chart.add_series({"name": "Your number", "categories": book.area("Number place"), "values": book.area("Number height"), "line": {"color": NUMBER_LINE, "width": 2, "dash_type": "dash"}, **flat})
    chart.add_series({"name": "Rolling average", "categories": x, "values": book.area("Shown rolling average"), "line": {"color": BLUE, "width": 3}, **flat})
    chart.set_x_axis({"min": 0, "max": 1, "major_unit": 0.1, "major_gridlines": GRID, "label_position": "none", "major_tick_mark": "none", "line": {"color": "#9AA5B4"}})
    chart.set_y_axis({"major_gridlines": GRID, "num_format": "General", "line": {"none": True}, "num_font": {"size": 10}})
    # The chart is as wide as the ten columns, and the dates below it start at its vertical lines
    _place(page, chart, GAME_CHART, GAME_CHART_ROWS, 0, SEASONS, 0.05, 0.9)
    dates = GAME_CHART + GAME_CHART_ROWS
    for i in range(SEASONS):
        place = f"INDEX(TrendGameDates,{i + 1})"
        at = f"INDEX(TrendGameRows,MATCH(INDEX(TrendGameShown,{place}),TrendGameOrder,0))"
        page.write(dates, FIRST + i, (f'=IF({place}="","",IF(TrendTeams,INDEX(TeamGames[game_date],{at}),INDEX(PlayerGames[game_date],{at})))', ""),
                   page.fmt(num_format="mmm d, yyyy", align="left", font_color=NOTE))
    page.rule((dates, FIRST, dates, LAST), "=TrendShown>0", left=1, left_color=LINE)
    page.write(dates + 1, 1, (
        '=IF(TrendShown=0,"","The newest game is on the right. A date is that of the first game after its line.  "&IF(OR(TrendRollingKey=0,TrendRollingKey>TrendFits),"",IF(TrendCounted,"The line counts a game and the ","The rolling average is that of a game and the ")&TrendRollingKey-1&" before it that fit.")'
        f'&IF(TrendPer36,"  Games of less than {SHORT} minutes have no dot.",""))', ""), page.note)


def _months(page: Page) -> None:
    """The first pick, month by month. A darker cell is a higher number, which is neither good nor bad."""
    head = page.fmt(bg_color=BLUE, font_color="white", bold=True, shrink=True)
    page.write(MONTH_TABLE, 1, ('=IF(TrendID1="","Month by month",TrendName1&" by month")', "Month by month"), head, last=2)
    page.write(MONTH_TABLE, LAST + 1, None, head)
    for c in range(FIRST, LAST + 1):
        page.write(MONTH_TABLE, c, (f"={xl_rowcol_to_cell(TABLE, c)}", ""), page.fmt(bg_color=BLUE, font_color="white", bold=True, align="center"))
    for m, (number, label) in enumerate(MONTHS, start=1):
        r, look = MONTH_TABLE + m, {**band(0, "table" if m == len(MONTHS) else "")}
        page.write(r, 0, number)
        for c, content in ((1, label), (2, None), (LAST + 1, None)):
            page.write(r, c, content, page.fmt(**look))
        for c in range(FIRST, LAST + 1):
            season = xl_rowcol_to_cell(TABLE - 1, c, row_abs=True)
            month = f"100*{season}+$A{r + 1}"
            total = f"SUMIFS({{}},TrendGameMonths,{month})".format
            found = f'IF(OR(COUNTIF(TrendGameMonths,{month})=0,NOT(TrendSingle)),"",{total("TrendGameTops")}/IF(TrendWhole,1,{total("TrendGameBottoms")})*TrendFactor)'
            page.write(r, c, _of_pick(1, "Months", f"{{t}}[season],{season},{{t}}[month],$A{r + 1}", (found, found)), page.fmt(num_format="0.0", align="center", **look))
    area = (MONTH_TABLE + 1, FIRST, MONTH_TABLE + len(MONTHS), LAST)
    page.rule(area, "=TrendWhole", num_format="0")
    page.rule(area, f"=IF(TrendFiltered,COUNTIF(TrendGameMonths,100*{xl_rowcol_to_cell(TABLE - 1, FIRST, row_abs=True)}+$A{MONTH_TABLE + 2})<{FEW},FALSE)", font_color=NOTE, italic=True)
    page.ws.conditional_format(*area, {"type": "2_color_scale", "min_color": "#FFFFFF", "max_color": "#8DB4E2"})
    page.write(MONTH_TABLE + len(MONTHS) + 1, 1, (
        f'="Darker is higher.  "&IF(TrendFiltered,"Grey and slanted: fewer than {FEW} games.  ","")&"July to September were played only in 2019-20 and 2020-21.  Totals such as games played count that month only."',
        "Darker is higher.  July to September were played only in 2019-20 and 2020-21.  Totals such as games played count that month only."), page.note)


SHEET = Sheet("Trends", "Up to three players or teams season by season, and one of them game by game. Filters: home or away, opponent, started, result.",
              write, VALUES, COLUMNS, typed=(Typed("Trend", ["TrendPick1", "TrendPick2", "TrendPick3"], PICKS),))
