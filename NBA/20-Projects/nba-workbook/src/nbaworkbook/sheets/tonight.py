"""The Tonight sheet: every player of all games of one day, best first, with filters. In one list, or game by game.

Everything that needs a search is on the Lists sheet: once per game, team or player of FantasyPlayers. The rows of the
list only pick numbers from there. The search for a player in PlayerForm depends on the data alone, so a click in a
yellow cell does not repeat it.

Both layouts use the same cells. What stands in a row is decided once, by a key in TonightPlan on Lists:
    7       One list: the player in place 7
    3002    Game by game: the player in place 2 of the team on side 3 (sides: see _side)
    3000    the heading of that team
    -3      the heading of the third game of the day

The sheet Tonight Milestones (tonight_milestones.py) has the same list, with yellow cells of its own and more columns. Everything is
written here once, with the names of Tonight. For the other sheet, `named` puts Tm in the place of Tonight in every name.
"""

from __future__ import annotations

import re
from dataclasses import replace

from xlsxwriter.utility import quote_sheetname, xl_range_abs, xl_rowcol_to_cell

from .fantasy import LEAGUE, P_ID, POOL
from .props import SUMS
from .stats import LESS_IS_BETTER, PLAYER_STATS, is_share
from .style import BLUE, LINE, LONG, NAVY, NO_DATA, WARNING, Column, Page, Sheet, Value, band, clock, number

ROWS = 400                                  # in ten seasons, at most 391 players had 15 minutes per game
GAMES, TEAMS, DAYS = 15, 30, 8              # games on one day, teams of the NBA, days with games in UpcomingGames
FAINT = "#7F8896"
TEAM_ROW = "#4A74AC"                        # the heading of a team: between the navy of a game and the tint of the rows
FEW = 5                                     # under 5 games: grey, no mark
LEAST = 15                                  # minutes per game, unless another number is typed
PER_TEAM, MOST = 8, 20                      # players per team, game by game, unless another number up to MOST is typed
UNIT = 1000                                 # of the keys in TonightPlan
NEXT, ALL, DEFAULT = "Next game day", "All", "FPTS"
NO_TIME = "not set"                         # the start of a game, as long as the source does not have it
ONE_LIST, BY_GAME = LAYOUTS = ("One list", "Game by game")
POSITIONS = ("G", "F", "C")
LABELS, KEYS = ([stat[i] for stat in PLAYER_STATS] for i in range(2))
AVERAGES = [(label, key) for label, key in PLAYER_STATS if key in ("min_pg", "pts_pg", "reb_pg", "ast_pg", "fg3m_pg", "stl_pg", "blk_pg", "tov_pg")] + [("P+R+A", "pra_pg")]

# The columns. Hidden on the left: the key of the row. Hidden on the right: the player's row in FantasyPlayers and those in
# PlayerForm, the place of the team among those that play, the place of what the opponent allows, and the games played
KEY, PLACE, PLAYER, POSITION, TEAM, OPPONENT, TIME, MISSED, FIRST_AVERAGE = range(9)
SEASON = FIRST_AVERAGE + len(AVERAGES)
LAST10, VERSUS, RANK, ROSTER, SEASON_ROW, LAST10_ROW, SIDE, DEFENSE, PLAYED = range(SEASON + 1, SEASON + 10)
WIDTHS = (7, 26, 6, 7, 13, 10, 9, *[8] * len(AVERAGES), 10, 10, 13, 9)
HEAD = 7                                    # the two rows of headings
FIRST = HEAD + 2
LAST = FIRST + ROWS - 1
# What depends on the data alone. Both sheets with the list use it
SHARED = {"TonightStatList", "TonightStatKeys", "TonightSumOne", "TonightSumTwo", "TonightDays", "TonightDayNames", "TonightDayList", "TonightRows", "TonightIDs"}


def named(text: str, prefix: str) -> str:
    """A formula, or a name, for the sheet whose names begin with `prefix` instead of Tonight."""
    return re.sub(r"\bTonight[A-Z]\w*", lambda m: m[0] if m[0] in SHARED else prefix + m[0].removeprefix("Tonight"), text)


class ListPage(Page):
    """A page with the list. All that is written on it gets the names of its sheet. `more`: columns between Rank and the hidden ones."""

    def __init__(self, page: Page, prefix: str = "Tonight", more: int = 0) -> None:
        super().__init__(page.book, page.ws)
        self.prefix, self.more, self.right = prefix, more, RANK + more

    def named(self, text: str) -> str:
        return named(text, self.prefix)

    def at(self, c: int) -> int:
        """Where a column of Tonight stands on this sheet."""
        return c if c <= RANK else c + self.more

    def define(self, name: str, formula: str) -> None:
        """A name for more than one cell. The other sheet shares some of them: they are there already."""
        if self.prefix == "Tonight" or name not in SHARED:
            self.book.wb.define_name(self.named(name), self.named(formula))

    def name(self, name: str, row: int, col: int) -> None:
        super().name(self.named(name), row, col)

    def write(self, row: int, col: int, content, *args, **options) -> None:
        super().write(row, col, (self.named(content[0]), content[1]) if isinstance(content, tuple) else content, *args, **options)

    def pick(self, name: str, row: int, col: int, value, source=None, *args, **options) -> None:
        super().pick(self.named(name), row, col, value, self.named(source) if isinstance(source, str) else source, *args, **options)

    def rule(self, area: tuple[int, int, int, int], criteria: str, **look) -> None:
        super().rule(area, self.named(criteria), **look)


_EMPTY = '""'


def _at(name: str, n: object) -> str:
    return f"INDEX({name},{n})"


def _if(cell: str, formula: str) -> str:
    """Nothing where `cell` is blank."""
    return f'IF({cell}="","",{formula})'


def _position_of(pick: str, listed: str, other: int) -> str:
    """An emptied cell counts as the default: LibreOffice would find it among the empty places at the end of the list."""
    return f'IF({pick}="",{other},IFERROR(MATCH({pick},{listed},0),{other}))'


def _game(n: int) -> dict[str, str]:
    """The games of the day in the order of their game_order, however the sheet is sorted."""
    time = _at("UpcomingGames[tipoff_et]", _at("TonightGameRows", n))
    return {
        "TonightGameRows": f'IF({n}>TonightGameCount,"",MATCH(SUMPRODUCT(SMALL(UpcomingGames[game_order]+1E6*(UpcomingGames[game_date]<>TonightDay),{n})),'
                           "UpcomingGames[game_order],0))",
        "TonightGameTitles": _if(_at("TonightGameRows", n), f'{_at("TonightGameNames", n + 1)}&", "&IF({_at("TonightTimes", n)}="{NO_TIME}","time {NO_TIME}",{_at("TonightTimes", n)}&" ET")'),
        "TonightTimes": _if(_at("TonightGameRows", n), f'IF({time}="","{NO_TIME}",{clock(time)})'),
    }


def _side(n: int) -> dict[str, str]:
    """The teams that play: the away team of each game, then the home teams. The row of a team in Teams is there as that of its opponent's opponent."""
    own, other, at = ("away", "home", "@ ") if n <= GAMES else ("home", "away", "vs ")
    row, own_row = _at("TonightGameRows", 1 + (n - 1) % GAMES), _at("TonightOpponentRows", 1 + (n - 1 + GAMES) % (2 * GAMES))
    return {
        "TonightTeamIDs": f'IF({row}="","-",{_at(f"UpcomingGames[{own}_team_id]", row)})',      # "-": not the same as no team
        "TonightOpponents": _if(row, f'IF({_at("UpcomingGames[neutral_site]", row)}=1,"neutral, ","{at}")&{_at(f"UpcomingGames[{other}_team]", row)}'),
        "TonightOpponentRows": _if(row, f'IFERROR(MATCH({_at(f"UpcomingGames[{other}_team_id]", row)},Teams[team_id],0),"")'),
        "TonightTeamPlayers": _if(row, f'COUNTIFS(TonightSides,{n},TonightValues,">-9999999999")'),
        # The full name, or the short one where a remark follows: both do not fit in the column of the players
        "TonightTeamTitles": _if(row, f'IF({_at("TonightTeamPlayers", n)}=0,{_at("Teams[team]", own_row)}&": no player fits",{_at("Teams[team_name]", own_row)})'),
    }


def _block(n: int) -> dict[str, str]:
    """Game by game: the teams in the order of the sheet, how many players each one shows, and the row of its heading.
    A row for the game stands above each away team."""
    game, home = (n + 1) // 2, n % 2 == 0
    side, above = _at("TonightBlockSides", n), n - 1
    first = f'IF(TonightGame=0,IF({game}>TonightGameCount,"",{game}),{"TonightGame" if game == 1 else _EMPTY})'
    return {
        "TonightBlockSides": _if("{above}", f"{{above}}+{GAMES}") if home else f'IF(TonightByGame,{first},"")',
        "TonightBlockPlayers": _if(side, f'MIN(TonightPerTeam,{_at("TonightTeamPlayers", side)})'),
        "TonightBlockRows": _if(side, f'{{above}}+{_at("TonightBlockPlayers", above)}+{1 if home else 2}' if above else "2"),
    }


def _plan(n: int) -> dict[str, str]:
    """What stands in row n: see the keys at the top of this file."""
    block = _at("TonightPlanBlocks", n)
    below = f'{n}-{_at("TonightBlockRows", block)}'                                         # rows below the heading of the team
    return {
        "TonightPlanBlocks": f'IF(AND(TonightByGame,{n}<=TonightLength),COUNTIF(TonightBlockRows,"<="&{n}),"")',
        "TonightPlan": f'IF({n}>TonightLength,"",IF(NOT(TonightByGame),{n},IF(IF({block}=0,TRUE,{below}>{_at("TonightBlockPlayers", block)}),'
                       f'-1-MOD({_at("TonightBlockSides", block + "+1")}-1,{GAMES}),{UNIT}*{_at("TonightBlockSides", block)}+{below})))',
    }


def _player(n: int) -> dict[str, str]:
    """The players of FantasyPlayers, in the order of that table."""
    first = f'MATCH({_at("FantasyPlayers[player_id]", n)},PlayerForm[player_id],0)'
    row, side, value = (_at(name, n) for name in ("TonightRows", "TonightSides", "TonightValues"))
    stat = f"INDEX(PlayerForm[#Data],{row},TonightColumn)"
    fits = ",".join((f"OR(TonightGame=0,TonightGame=1+MOD({side}-1,{GAMES}))", f'OR(TonightPosition="",TonightPosition={_at("FantasyPlayers[position]", n)})',
                     f'{_at("PlayerForm[min_pg]", row)}>=TonightLeast', f'OR(TonightLong,N({_at("FantasyPlayers[missed]", n)})<{LONG})'))
    before = f'"<"&{_at("TonightIDs", n)}'
    return {
        # The player's season in PlayerForm: as published, the first row of the player
        "TonightRows": f'IFERROR(IF({_at("PlayerForm[split]", first)}="SEASON",{first},{_search(_at("FantasyPlayers[player_id]", n), "SEASON")}),"")',
        "TonightSides": _if(row, f'IFERROR(MATCH({_at("FantasyPlayers[team_id]", n)},TonightTeamIDs,0),"")'),
        # Whoever does not have the statistic, such as a percentage without an attempt, comes last
        "TonightValues": _if(side, f'IF(AND({fits}),IF({stat}="",-1E9,ROUND({stat},6)),"")'),
        # Equal players in the order of their ID, whatever the order of the table
        "TonightRanks": _if(value, f'IF(TonightByGame,{UNIT}*{side}+1+COUNTIFS(TonightSides,{side},TonightValues,">"&{value})+COUNTIFS(TonightSides,{side},TonightValues,{value},TonightIDs,{before}),'
                                   f'1+COUNTIF(TonightValues,">"&{value})+COUNTIFS(TonightValues,{value},TonightIDs,{before}))'),
    }


def _search(player: str, split: str) -> str:
    """Formula: a row of PlayerForm, wherever it is. It reads the whole table, so it is only for one that a person has sorted."""
    return f'MATCH(1,INDEX((PlayerForm[player_id]={player})*(PlayerForm[split]="{split}"),0),0)'


def _allowed(position: str, who: str) -> str:
    where = f'DefenseByPosition[season],CurrentSeason,DefenseByPosition[season_type],"REG",DefenseByPosition[position],"{position}",{who}'
    one, two = (f"AVERAGEIFS(INDEX(DefenseByPosition[#Data],0,{column}),{where})" for column in ("TonightAllowed1", "TonightAllowed2"))
    return f'IFERROR({one}+IF(TonightAllowed1=TonightAllowed2,0,{two}),"")'


def _defense(n: int) -> dict[str, str]:
    """What each team allows to guards, then to forwards, then to centers."""
    p, team = divmod(n - 1, TEAMS)
    own, everyone = _at("TonightRounded", n), f'{_at("TonightRounded", p * TEAMS + 1)}:{_at("TonightRounded", (p + 1) * TEAMS)}'
    return {
        "TonightAllowed": _allowed(POSITIONS[p], f'DefenseByPosition[team_id],{_at("Teams[team_id]", team + 1)}'),
        "TonightVersus": f'IFERROR(ROUND({_at("TonightAllowed", n)}/{_at("TonightLeague", p + 1)}-1,2),"")',         # whole percents: 0%, not -0%
        "TonightRounded": _if(_at("TonightAllowed", n), f'ROUND({_at("TonightAllowed", n)},TonightDigits)'),
        "TonightAllowedRanks": _if(own, f'1+COUNTIF({everyone},">"&{own})'),
    }


def _columns(cells, count: int) -> list[Column]:
    """Columns side by side: `cells` gives the formulas of one row."""
    rows = [cells(n) for n in range(1, count + 1)]
    return [Column(name, ["=" + row[name] for row in rows], name, "-" if name == "TonightTeamIDs" else "") for name in rows[0]]


def _day_name(n: int) -> str:
    day = _at("TonightDays", n)
    return "=" + _if(day, f'TEXT({day},"ddd, mmm d")')


def _game_name(n: int) -> str:
    row = _at("TonightGameRows", n)
    return "=" + _if(row, f'{_at("UpcomingGames[away_team]", row)}&" at "&{_at("UpcomingGames[home_team]", row)}')


_dates = "UpcomingGames[game_date]"
_next_day = _if("{above}", f'IF(COUNTIF({_dates},">"&{{above}})=0,"",SMALL({_dates},COUNTIF({_dates},"<="&{{above}})+1))')
COLUMNS = (
    Column("TonightStatList", LABELS, "TonightStatList"),
    Column("TonightStatKeys", KEYS, "TonightStatKeys"),         # blank: the chosen fantasy scoring
    *(Column(name, [SUMS.get(key, ("", ""))[i] for key in KEYS], name) for i, name in enumerate(("TonightSumOne", "TonightSumTwo"))),
    Column("TonightDays", [f'=IF(COUNT({_dates})=0,"",MIN({_dates}))', *["=" + _next_day] * (DAYS - 1)], "TonightDays"),
    Column("TonightDayNames", [NEXT, *(_day_name(n) for n in range(1, DAYS + 1))], "TonightDayNames"),
    *_columns(_game, GAMES),
    Column("TonightGameNames", [ALL, *(_game_name(n) for n in range(1, GAMES + 1))], "TonightGameNames"),
    *_columns(_side, 2 * GAMES),
    *_columns(_player, POOL),
    Column("TonightLeague", ["=" + _allowed(p, 'DefenseByPosition[team],"LEAGUE"') for p in POSITIONS], "TonightLeague"),
    *_columns(_defense, len(POSITIONS) * TEAMS),
    *_columns(_block, 2 * GAMES),
    *_columns(_plan, ROWS),
)
_key = 'IF(TonightKey="",ScoringKey,TonightKey)'
_first, _second = (f'IF(INDEX({part},TonightStatRow)="",{_key},INDEX({part},TonightStatRow))' for part in ("TonightSumOne", "TonightSumTwo"))
VALUES = (
    Value("TonightByGame", f'=TonightShowPick="{BY_GAME}"', False),
    Value("TonightPerTeam", f"=IF(ISNUMBER(TonightTeamPick),IF(AND(TonightTeamPick>=1,TonightTeamPick<={MOST}),INT(TonightTeamPick),{PER_TEAM}),{PER_TEAM})", PER_TEAM),
    # The list of days starts with "Next game day", the list of games with "All"
    Value("TonightDay", f'=INDEX(TonightDays,MAX(1,{_position_of("TonightDayPick", "TonightDayNames", 1)}-1))'),
    Value("TonightGameCount", f'=IF(TonightDay="",0,MIN({GAMES},COUNTIFS({_dates},TonightDay)))', 0),
    Value("TonightGame", f'={_position_of("TonightGamePick", "TonightGameNames", 1)}-1', 0),
    Value("TonightPosition", '=IFERROR(INDEX({"G","F","C"},MATCH(TonightPositionPick,{"G","F","C"},0)),"")'),
    Value("TonightStatRow", f'={_position_of("TonightSortPick", "TonightStatList", LABELS.index(DEFAULT) + 1)}', LABELS.index(DEFAULT) + 1),
    Value("TonightStat", "=INDEX(TonightStatList,TonightStatRow)", DEFAULT),
    Value("TonightLeast", f'=IF(ISNUMBER(TonightMinPick),TonightMinPick,IF(TRIM(TonightMinPick)="",0,{LEAST}))', LEAST),
    Value("TonightLong", '=TonightLongPick="Yes"', False),
    Value("TonightKey", '=INDEX(TonightStatKeys,TonightStatRow)&""'),           # empty: the chosen fantasy scoring
    Value("TonightDigits", '=IF(RIGHT(TonightKey,4)="_pct",4,2)', 2),
    # The columns of the statistic. Empty without games: nobody needs them, and their numbers depend on the files
    Value("TonightColumn", f'=IF(TonightGameCount=0,"",IFERROR(MATCH({_key},PlayerForm[#Headers],0),""))'),
    # Two columns together where the data has no column of its own
    Value("TonightAllowed1", f'=IF(TonightGameCount=0,"",IFERROR(MATCH({_first},DefenseByPosition[#Headers],0),""))'),
    Value("TonightAllowed2", f'=IF(TonightGameCount=0,"",IFERROR(MATCH({_second},DefenseByPosition[#Headers],0),""))'),
    # The players that fit the filters, those in the list, and its rows: more than there is room for, on a full day
    Value("TonightCount", "=COUNT(TonightRanks)", 0),
    Value("TonightShown", "=IF(TonightByGame,SUM(TonightBlockPlayers),TonightCount)", 0),
    Value("TonightLength", "=IF(TonightShown=0,0,TonightShown+IF(TonightByGame,1.5*COUNT(TonightBlockSides),0))", 0),
    # The players of the games picked, whatever the other yellow cells say
    Value("TonightEveryone", f"=IF(TonightGame=0,COUNT(TonightSides),COUNTIF(TonightSides,TonightGame)+COUNTIF(TonightSides,TonightGame+{GAMES}))", 0),
)


def helpers(prefix: str) -> tuple[tuple[Value, ...], tuple[Column, ...]]:
    """VALUES and COLUMNS for the other sheet with the list, without what both share."""
    return (tuple(replace(v, name=named(v.name, prefix), formula=named(v.formula, prefix)) for v in VALUES),
            tuple(replace(c, head=named(c.head, prefix), name=named(c.name, prefix), cells=[named(x, prefix) if isinstance(x, str) else x for x in c.cells]) for c in COLUMNS if c.name not in SHARED))


def write(page: Page) -> None:
    draw(ListPage(page))


def draw(page: ListPage, problems: tuple[str, ...] = ()) -> None:
    """The list with all that stands above it. `problems`: more texts for the red line on top, as in _notes."""
    ws, sheet = page.ws, quote_sheetname(page.ws.get_name())
    page.title(ws.get_name(), page.right, through=True)
    ws.set_column(KEY, KEY, None, None, {"hidden": True})
    for c, width in enumerate(WIDTHS, start=PLACE):
        ws.set_column(c, c, width)
    ws.set_column(page.at(ROSTER), page.at(PLAYED), None, None, {"hidden": True})
    ws.freeze_panes(FIRST, POSITION)
    ws.set_zoom(85)                         # so that a laptop shows every column
    ws.repeat_rows(HEAD, HEAD + 1)
    # Only the rows of the list are printed
    page.define(f"{sheet}!_xlnm.Print_Area", f"={sheet}!{xl_rowcol_to_cell(0, PLACE, True, True)}:"
                f"INDEX({sheet}!{xl_range_abs(0, page.right, LAST, page.right)},{FIRST}+MAX(1,MIN({ROWS},TonightLength)))")
    _picks(page)
    _notes(page, problems)
    _heads(page)
    _list(page)
    _marks(page)


def _filled(page: ListPage, name: str, count: str) -> str:
    """The first cells of a list, without the empty ones below them."""
    first, col, last, _ = page.book.areas[page.named(name)]
    return f"=Lists!{xl_rowcol_to_cell(first, col, True, True)}:INDEX(Lists!{xl_range_abs(first, col, last, col)},1+{count})"


def _picks(page: ListPage) -> None:
    page.define("TonightIDs", "=" + LEAGUE.down(P_ID))                      # as numbers, in the order of FantasyPlayers
    page.define("TonightDayList", _filled(page, "TonightDayNames", "COUNT(TonightDays)"))
    page.define("TonightGameList", _filled(page, "TonightGameNames", "TonightGameCount"))
    for label, name, first, last, value, source, message in (
            ("Show", "TonightShowPick", PLAYER, PLAYER, ONE_LIST, [*LAYOUTS], f"Pick {ONE_LIST} or {BY_GAME}."),
            ("Day", "TonightDayPick", TEAM, OPPONENT, NEXT, "=TonightDayList", "Pick a day from the list."),
            ("Game", "TonightGamePick", MISSED, FIRST_AVERAGE, ALL, "=TonightGameList", "Pick a game from the list. It has the games of the day on the left."),
            ("Position", "TonightPositionPick", 10, 10, ALL, [ALL, *POSITIONS], "Pick All, G, F or C."),
            ("Sort by", "TonightSortPick", 12, 12, DEFAULT, "=TonightStatList", "Pick a statistic from the list."),
            ("Smallest MIN", "TonightMinPick", 14, 14, LEAST, None, "Type a number of minutes per game, such as 15 or 0."),
            ("Include 5+ missed", "TonightLongPick", 16, 16, "No", ["No", "Yes"], "Pick Yes or No."),
            (('=IF(TonightByGame,"Players per team","Players per team (not used)")', "Players per team (not used)"), "TonightTeamPick", LAST10, LAST10, PER_TEAM, None,
             f"Type a number from 1 to {MOST}. It counts where Show says {BY_GAME}.")):
        page.write(2, first, label, page.fmt(bold=True))
        page.pick(name, 3, first, value, source, message, last=last if last > first else None, least=1 if name == "TonightTeamPick" else 0)
    page.rule((2, LAST10, 3, LAST10), "=NOT(TonightByGame)", bg_color="#FFFFFF", font_color=FAINT)


def unknown(pick: str, listed: str, empty: str, text: str) -> str:
    """Formula: a text, with two spaces behind it, when a yellow cell holds what is not in its list."""
    return f'IF(AND({pick}<>"",{pick}<>"{empty}",ISNA(MATCH({pick},{listed},0))),"{text}  ","")'


def _notes(page: ListPage, more: tuple[str, ...] = ()) -> None:
    """What does not fit in the yellow cells, what the list holds, and how to read it: above the list, which is long."""
    problems = "&".join((                   # each one with two spaces behind it
        unknown("TonightShowPick", f'{{"{ONE_LIST}","{BY_GAME}"}}', ONE_LIST, f"Show: pick {ONE_LIST} or {BY_GAME}. {ONE_LIST} is used."),
        unknown("TonightDayPick", "TonightDayNames", NEXT, "The day you picked is over or not in the list. This is the next one."),
        unknown("TonightGamePick", "TonightGameNames", ALL, "The game you picked is not on this day. All games are shown."),
        unknown("TonightPositionPick", '{"G","F","C"}', ALL, "Position not in the list. All are shown."),
        unknown("TonightSortPick", "TonightStatList", DEFAULT, f"Statistic not in the list. {DEFAULT} is shown."),
        f'IF(AND(TRIM(TonightMinPick)<>"",NOT(ISNUMBER(TonightMinPick))),"Smallest MIN is not a number. {LEAST} is used.  ","")',
        'IF(OR(TonightLong,TonightLongPick="",TonightLongPick="No"),"","Include 5+ missed: pick Yes or No. No is used.  ")',
        f'IF(AND(TonightByGame,TRIM(TonightTeamPick)<>"",IF(ISNUMBER(TonightTeamPick),OR(TonightTeamPick<1,TonightTeamPick>{MOST}),TRUE)),"Players per team: type a number from 1 to {MOST}. {PER_TEAM} is used.  ","")', *more,
        # In the data a day is US Eastern, and TODAY() is the reader's own: after midnight in Europe the games are still on
        'IF(TonightDay<TODAY(),"If these games are over, click Data > Refresh All.","")'))
    page.write(1, PLACE, (f'=IF(COUNT(Status[data_through])=0,"{NO_DATA}",IF(TonightDay="","No games in the next 7 days.",{problems}))', NO_DATA),
               page.fmt(bold=True, font_color=WARNING))

    page.write(4, PLAYER, (
        '=IF(TonightDay="","",TEXT(TonightDay,"ddd, mmm d")&":  "&IF(TonightGame=0,TonightGameCount&IF(TonightGameCount=1," game"," games"),INDEX(TonightGameTitles,TonightGame))&".  "'
        '&IF(TonightShown=0,"No player fits the yellow cells.",TonightShown&IF(TonightShown=1," player"," players")&IF(TonightByGame,", up to "&TonightPerTeam&" per team","")&", the highest "&TonightStat&" first.")'
        f'&IF(TonightLength>{ROWS},"  Only the first {ROWS} "&IF(TonightByGame,"rows are shown: pick a game, a position or fewer players per team.","are shown: pick a game, a position or more minutes."),"")'
        '&IF(TonightEveryone>TonightShown,"  "&TonightEveryone-TonightShown&" more are left out by the yellow cells.",""))', ""), page.fmt(bold=True))
    fewer = f'TonightKey="{LESS_IS_BETTER}"'
    page.write(5, PLAYER, (
        f'="▲ ▼ last 10 games at least 10% above or below the season.  All games count, playoffs too.  "&IF({fewer},"Green: fewer turnovers.  Red: more.  ","")&"Grey: under {FEW} games.  Missed in a row: games of the team without the player."&IF(TonightStat="FPTS","  "&ScoringNote,"")',
        f"▲ ▼ last 10 games at least 10% above or below the season.  All games count, playoffs too.  Grey: under {FEW} games.  Missed in a row: games of the team without the player.  "), page.note)
    page.write(6, PLAYER, (
        '=IF(AND(TonightColumn<>"",TonightAllowed1=""),"The data does not have what opponents allow in "&TonightStat&".","Opponent allows: regular season, per game to the position, against the NBA average.  Rank 1 allows the most.  "'
        f'&IF({fewer},"Red: the first 5, who force the most turnovers.  Green: the last 5.","Green: the first 5.  Red: the last 5."))',
        "Opponent allows: regular season, per game to the position, against the NBA average.  Rank 1 allows the most.  Green: the first 5.  Red: the last 5."), page.note)


GROUPS = {FIRST_AVERAGE, SEASON, VERSUS}    # the first column of each group but the first


def _heads(page: Page) -> None:
    look = {"font_color": "white", "bold": True, "align": "center", "valign": "vcenter"}
    page.ws.set_row(HEAD + 1, 31)
    for first, last, text in ((PLACE, MISSED, "Who plays"), (FIRST_AVERAGE, SEASON - 1, ('="Averages, "&SeasonLabel', "Averages, This season")),
                              (SEASON, LAST10, ('=TonightStat&" average"', "FPTS average")), (VERSUS, RANK, ('="Opponent allows, "&TonightStat', "Opponent allows, FPTS"))):
        page.write(HEAD, first, text, page.fmt(**look, bg_color=NAVY, **({"left": 1, "left_color": "#FFFFFF"} if first in GROUPS else {})), last)
    for c, text in enumerate(("Place", "Player", "Pos", "Team", "Opponent", "Time ET", "Missed\nin a row", *(label for label, _ in AVERAGES), "Season", "Last 10", "vs average", "Rank"), start=PLACE):
        edge = {"left": 1, "left_color": "#FFFFFF"} if c in GROUPS else {}
        page.write(HEAD + 1, c, text, page.fmt(**{**look, "bg_color": BLUE, "text_wrap": True, **edge, **({"align": "left"} if c == PLAYER else {})}))


def _last10(season: str) -> str:
    """Formula: the row with the player's last 10 games. As published, it is the second one after the season."""
    player, there = _at("PlayerForm[player_id]", season), f"{season}+2"
    return (f'IF(IFERROR(AND({_at("PlayerForm[player_id]", there)}={player},{_at("PlayerForm[split]", there)}="LAST10"),FALSE),{there},'
            f'IFERROR({_search(player, "LAST10")},""))')


def _list(page: ListPage) -> None:
    for i in range(ROWS):
        r, n = FIRST + i, i + 1
        key, roster, season, last10, side, defense = (f"${xl_rowcol_to_cell(r, page.at(c))}" for c in (KEY, ROSTER, SEASON_ROW, LAST10_ROW, SIDE, DEFENSE))

        def of(column: str) -> str:
            return _at(f"FantasyPlayers[{column}]", roster)

        def stat(row: str) -> str:          # blank where the player has none, not 0
            found = f"INDEX(PlayerForm[#Data],{row},TonightColumn)"
            return f'IF({found}="","",{found})'
        cells = {
            PLACE: f"MOD({key},{UNIT})", POSITION: f'{of("position")}&""', TEAM: of("team"),
            OPPONENT: _at("TonightOpponents", side), TIME: _at("TonightTimes", f"1+MOD({side}-1,{GAMES})"), MISSED: f'{of("missed")}',
            **{FIRST_AVERAGE + k: _at(f"PlayerForm[{key}]", season) for k, (_, key) in enumerate(AVERAGES)},
            SEASON: stat(season), LAST10: stat(last10), VERSUS: _at("TonightVersus", defense), RANK: _at("TonightAllowedRanks", defense),
            SEASON_ROW: _at("TonightRows", roster), LAST10_ROW: _last10(season), SIDE: _at("TonightSides", roster),
            DEFENSE: f'IFERROR({TEAMS}*(MATCH({of("position")},{{"G","F","C"}},0)-1)+{_at("TonightOpponentRows", side)},"")',
            PLAYED: _at("PlayerForm[games]", season),
        }
        page.write(r, KEY, ("=" + _at("TonightPlan", n), ""))
        page.write(r, page.at(ROSTER), (f'=IF(AND(N({key})>0,MOD(N({key}),{UNIT})>0),MATCH({key},TonightRanks,0),"")', ""))
        # The headings stand in the widest column: Excel cuts a text off where the next cell holds a formula
        heading = f'IF({key}="","",IF({key}<0,{_at("TonightGameTitles", f"-{key}")},{_at("TonightTeamTitles", f"{key}/{UNIT}")}))'
        page.write(r, PLAYER, (f'=IF({roster}="",{heading},{of("player")})', ""), _look(page, i, PLAYER))
        for c, formula in cells.items():
            blank = defense if c in (VERSUS, RANK) else roster
            page.write(r, page.at(c), (f'=IF({blank}="","",{formula})', ""), _look(page, i, c) if c <= RANK else None)


def _look(page: Page, i: int, c: int):
    form = "0.0" if FIRST_AVERAGE <= c <= LAST10 else "+0%;-0%;0%" if c == VERSUS else "0" if c in (PLACE, MISSED, RANK) else "General"
    edge = {"left": 1, "left_color": LINE} if c in GROUPS else {}
    return page.fmt(**band(i), **edge, align="left" if c == PLAYER else "center", bold=c in (PLAYER, SEASON), num_format=form)


def _marks(page: ListPage) -> None:
    """An arrow and a color where the last 10 games are 10% off the season, as on the Player sheet. Grey for few games.
    LibreOffice shows only the first rule that is true, so a rule for each number format comes before the plain ones."""
    # First the rows without a player: the headings of the games and the teams, and nothing at all below the list
    key = f"${xl_rowcol_to_cell(FIRST, KEY)}"
    for which, color, look in ((f"N({key})<0", NAVY, {"font_color": "#FFFFFF"}), (f"AND(N({key})>={UNIT},MOD(N({key}),{UNIT})=0)", TEAM_ROW, {"font_color": "#FFFFFF"}), (f'{key}=""', "#FFFFFF", {})):
        plain = {**look, "bg_color": color, "bottom": 1, "bottom_color": color}
        for c in sorted(GROUPS | ({RANK + 1} if page.more else set())):
            page.rule((FIRST, c, LAST, c), f"={which}", **plain, left=1, left_color=color)
        page.rule((FIRST, PLACE, LAST, page.right), f"={which}", **plain)
    area, share = (FIRST, LAST10, LAST, LAST10), "TonightDigits=4"
    now, season, games = (f"${xl_rowcol_to_cell(FIRST, page.at(c))}" for c in (LAST10, SEASON, PLAYED))
    for sign, usual, below_zero, arrow, up in ((">", "1.1", "0.9", "▲", True), ("<", "0.9", "1.1", "▼", False)):
        ready = f"ISNUMBER({now}),ISNUMBER({season}),N({games})>={FEW},{now}{sign}=IF({season}<0,{below_zero},{usual})*{season},{now}{sign}{season}"
        page.mark(area, f"=AND({ready},{share})", up, number("fg_pct", arrow, ""))
        page.mark(area, f'=AND({ready},TonightKey<>"{LESS_IS_BETTER}")', up, number("pts_pg", arrow, ""))
        page.mark(area, f'=AND({ready},TonightKey="{LESS_IS_BETTER}")', not up, number("pts_pg", arrow, ""))
    few, grey = f"AND(ISNUMBER({games}),{games}<{FEW})", {"font_color": FAINT, "italic": True}
    page.rule((FIRST, SEASON, LAST, LAST10), f"=AND({few},{share})", **grey, num_format=number("fg_pct", room=""))
    page.rule((FIRST, FIRST_AVERAGE, LAST, LAST10), f"={few}", **grey)
    page.rule((FIRST, SEASON, LAST, LAST10), f'=AND({games}<>"",{share})', num_format=number("fg_pct", room=""))
    page.mark_ranks((FIRST, RANK, LAST, RANK), swap=f'TonightKey="{LESS_IS_BETTER}"')
    missed = xl_rowcol_to_cell(FIRST, MISSED)
    page.rule((FIRST, MISSED, LAST, MISSED), f"=AND(ISNUMBER({missed}),{missed}>={LONG})", bold=True, font_color=WARNING)


SHEET = Sheet("Tonight", "Every player of all games of one day, best first, in one list or game by game: averages, form, and what the opponent allows to the position.",
              write, VALUES, COLUMNS)
