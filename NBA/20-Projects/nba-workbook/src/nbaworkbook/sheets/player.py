"""The Player sheet: recent form, the next opponent, past seasons and the latest games of one player."""

from __future__ import annotations

from itertools import groupby

from xlsxwriter.utility import xl_col_to_name, xl_range_abs, xl_rowcol_to_cell

from . import names
from .stats import DEFENSE_STATS, LESS_IS_BETTER, PLAYER_STATS, SEASONS, SPLITS, is_share, latest_position
from .style import GROUP, LINE, NO_DATA, NOTE, TYPE_A_NAME, Page, Sheet, Typed, Value, band, clock, number

GAMES_SHOWN = 20
FEW = 5                                                     # with fewer games a row is grey and has no marks
KEY_ROW = 2                                                 # hidden: the column of the tables that each statistic is in
FIRST = 3                                                   # the first statistic's column
LAST = FIRST + len(PLAYER_STATS) - 1
TOTAL = LAST + 1                                            # fantasy points of a whole season
LABELS = [label for label, _ in PLAYER_STATS]
PLAYER = "LeBron James"                                     # in the file as it is published
KEYS = {c: key for c, (_, key) in enumerate(PLAYER_STATS, start=FIRST)}
DIVIDERS = {FIRST + LABELS.index(s) for s in ("MIN", "PTS", "P+R+A", "STL", "FG%", "EFF")} | {TOTAL}
# The lowest game_order of the team, so that sorting the sheet changes nothing
FIRST_GAME = ('1000-SUMPRODUCT(LARGE(((UpcomingGames[home_team_id]=PlayerTeamID)+(UpcomingGames[away_team_id]=PlayerTeamID))'
              '*(1000-UpcomingGames[game_order]),1))')
VALUES = (
    Value("PlayerID", f'=IFERROR(INDEX(Players[player_id],MATCH({names.of_player("player_id", "PlayerAt")},Players[player_id],0)),"")'),
    Value("PlayerRow", '=IFERROR(MATCH(PlayerID,PlayerForm[player_id],0),"")'),
    # Where the player is now, which can differ from the team of the latest game
    Value("PlayerTeamID", '=IFERROR(INDEX(FantasyPlayers[team_id],MATCH(PlayerID,FantasyPlayers[player_id],0))&"","")'),
    Value("PlayerPosition", f'=IFERROR(INDEX(PlayerForm[position],PlayerRow)&"",{latest_position("PlayerID")})'),
    Value("GamesPlayed", '=IF(PlayerID="",0,COUNTIFS(GameLog[player_id],PlayerID))', 0),
    Value("NextGameRow", f'=IF(PlayerTeamID="","",IFERROR(MATCH({FIRST_GAME},UpcomingGames[game_order],0),""))'),
    Value("NextOpponentID", '=IFERROR(IF(INDEX(UpcomingGames[home_team_id],NextGameRow)=PlayerTeamID,INDEX(UpcomingGames[away_team_id],NextGameRow),INDEX(UpcomingGames[home_team_id],NextGameRow)),"")'),
    Value("NextOpponent", '=IFERROR(INDEX(Teams[team],MATCH(NextOpponentID,Teams[team_id],0)),"")'),
)


def write(page: Page) -> None:
    ws = page.ws
    page.title("Player", TOTAL, through=True)
    ws.set_column(0, 0, None, None, {"hidden": True})
    ws.set_column(1, 1, 27)
    for c in range(2, LAST + 1):
        ws.set_column(c, c, 9.6 if c in KEYS and is_share(KEYS[c]) else 8.2)      # room for "▲ 100.0%"
    ws.set_column(TOTAL, TOTAL, 11)
    ws.set_row(KEY_ROW, None, None, {"hidden": True})
    for c, key in KEYS.items():
        page.key(KEY_ROW, c, key)

    page.write(3, 1, "Player", page.fmt(bold=True))
    page.pick("PlayerPick", 3, 2, PLAYER, "=PlayerList", TYPE_A_NAME, last=6, refuse=False)
    page.write(4, 1, ("=ScoringNote", ""), page.note)
    page.write(3, 8, (
        f'=IF(COUNT(Status[data_through])=0,"{NO_DATA}",IF(PlayerID="",IF(PlayerAt<0,"More than one name. Leave only one.","This name is not in the list."),'
        f'IF({names.differs("PlayerText", "PlayerAt")},{names.of_player("player", "PlayerAt")}&": ","")&'
        'IFERROR(INDEX({"Guard","Forward","Center"},MATCH(PlayerPosition,{"G","F","C"},0)),"Position unknown")'
        '&IFERROR(", "&INDEX(Teams[team_name],MATCH(PlayerTeamID,Teams[team_id],0)),", on no team now")'
        '&IF(PlayerRow="",". No games this season.",". Latest game "&TEXT(INDEX(PlayerForm[last_game_date],PlayerRow),"mmm d")&".")))', NO_DATA), page.fmt(bold=True))
    tipoff = "INDEX(UpcomingGames[tipoff_et],NextGameRow)"
    page.write(4, 8, (
        '=IF(NextGameRow="",IF(PlayerTeamID="","","No game in the next 7 days."),"Next game: "&TEXT(INDEX(UpcomingGames[game_date],NextGameRow),"ddd, mmm d")'
        '&IF(INDEX(UpcomingGames[neutral_site],NextGameRow)=1," on a neutral court against ",IF(INDEX(UpcomingGames[home_team_id],NextGameRow)=PlayerTeamID," against "," at "))&NextOpponent&'
        f'IFERROR(IF({tipoff}="","",", "&{clock(tipoff)}&" ET"),"")&".")', ""))
    ws.freeze_panes(5, 2)

    _form(page, 6)
    _opponent(page, 18)
    _seasons(page, 25)
    _reach(page, 38, games=42)
    _games(page, 41)


def _heading(page: Page, row: int, first, second: str = "Games", more: tuple[str, ...] = ()) -> None:
    page.heading(row, [first, second, *LABELS, *more], align="right", dividers=DIVIDERS, centered=(2,) if second == "Result" else ())


def _look(page: Page, i: int, c: int, end: str = "", **more):
    edge = {"left": 1, "left_color": LINE} if c in DIVIDERS else {}
    return page.fmt(**{**band(i, end), **edge, "align": "left" if c == 1 else "right", **more})


def _average(page: Page, row: int, c: int, table: str, where: str, look: dict, end: str = "", i: int = 0) -> None:
    """The one matching row's value: the average over one row, whatever the order of the table."""
    if c == 2:
        page.write(row, c, (f'=IFERROR(AVERAGEIFS({table}[{"box_games" if table == "DefenseByPosition" else "games"}],{where}),"")', ""),
                   _look(page, i, c, end, num_format="0_)", **look))
        return
    head = f"{xl_col_to_name(c)}${KEY_ROW + 1}"
    page.write(row, c, (f'=IFERROR(AVERAGEIFS(INDEX({table}[#Data],0,MATCH({head},{table}[#Headers],0)),{where}),"")', ""),
               _look(page, i, c, end, num_format=number(KEYS[c]), **look))


def _form(page: Page, row: int) -> None:
    """This season: all games, then the latest ones, home and away, and by days of rest."""
    _heading(page, row, ('=SeasonLabel&", per game"', "This season, per game"))
    ends = {"SEASON": "group", "LAST5": "group", "AWAY": "group", SPLITS[-1][0]: "table"}
    for i, (split, label) in enumerate(SPLITS):
        r, end, look = row + 1 + i, ends.get(split, ""), {"bg_color": GROUP, "bold": True} if i == 0 else {}
        page.write(r, 0, split)
        page.write(r, 1, label, _look(page, i, 1, end, **look))
        for c in range(2, LAST + 1):
            _average(page, r, c, "PlayerForm", f"PlayerForm[player_id],PlayerID,PlayerForm[split],$A{r + 1}", look, end, i)
    base, last = row + 1, row + len(SPLITS)
    # Neighbours with the same number format and the same meaning of a rise share their marks
    for (_, less), group in groupby(range(FIRST, LAST + 1), lambda c: (is_share(KEYS[c]), KEYS[c] == LESS_IS_BETTER)):
        c, *_ = columns = list(group)
        now, all_games = xl_rowcol_to_cell(base + 1, c), xl_rowcol_to_cell(base, c, row_abs=True)
        for sign, factor, arrow, good in ((">", 1.1, "▲", not less), ("<", 0.9, "▼", less)):
            # Of a number below zero, 10% more is 0.9 times that number
            page.mark((base + 1, c, last, columns[-1]), f"=AND(ISNUMBER({now}),ISNUMBER({all_games}),$C{base + 2}>={FEW},"
                      f"{now}{sign}=IF({all_games}<0,{2 - factor:.1f},{factor})*{all_games},{now}{sign}{all_games})", good, number(KEYS[c], arrow))
    for first, end, color in ((base, base, NOTE), (base + 1, last, "#7F8896")):         # darker on the darker first row
        page.rule((first, 1, end, LAST), f"=AND(ISNUMBER($C{first + 1}),$C{first + 1}<{FEW})", font_color=color, italic=True)
    page.write(last + 1, 1, f"▲ at least 10% above the season average.  ▼ at least 10% below.  Green is good, red is bad: fewer turnovers (TOV) are good.  Grey: fewer than {FEW} games, too few to compare.", page.note)


def _opponent(page: Page, row: int) -> None:
    """What the next opponent allows to the player's position."""
    _heading(page, row, ('=IF(NextOpponent="","Next opponent","What "&NextOpponent&" allows"&IFERROR(INDEX({" to guards"," to forwards"," to centers"},MATCH(PlayerPosition,{"G","F","C"},0)),""))',
                         "Next opponent"))
    where = 'DefenseByPosition[season],CurrentSeason,DefenseByPosition[season_type],"REG",DefenseByPosition[position],PlayerPosition'
    known = {key for _, key in DEFENSE_STATS} | {"eff_pg"}
    for i, label in enumerate(("Allows per game", "League average", "Rank (1 = allows most)")):
        r, end = row + 1 + i, ("", "group", "table")[i]
        who = ("DefenseByPosition[team_id],NextOpponentID", 'DefenseByPosition[team],IF(NextOpponentID="","-","LEAGUE")', "")[i]
        page.write(r, 1, label, _look(page, i, 1, end))
        for c in range(2, LAST + 1):
            if (c == 2 and i > 0) or (c > 2 and KEYS[c] not in known):
                page.write(r, c, None, _look(page, i, c, end))
            elif i < 2:
                _average(page, r, c, "DefenseByPosition", f"{where},{who}", {}, end, i)
            else:
                letter = xl_col_to_name(c)
                page.write(r, c, (
                    f'=IF({letter}{row + 2}="","",COUNTIFS({where},DefenseByPosition[team],"<>LEAGUE",'
                    f'INDEX(DefenseByPosition[#Data],0,MATCH({letter}${KEY_ROW + 1},DefenseByPosition[#Headers],0)),">"&{letter}{row + 2})+1)', ""),
                    _look(page, i, c, end, num_format="0_)"))
    page.mark_ranks((row + 3, FIRST, row + 3, LAST), swap=f'{xl_rowcol_to_cell(KEY_ROW, FIRST, row_abs=True)}="{LESS_IS_BETTER}"')
    page.write(row + 4, 1, "Regular season, all opposing players at the position together.  Green: among the 5 that allow the most.  Red: the 5 that allow the least.  Turnovers (TOV): the other way round.", page.note)


def _seasons(page: Page, row: int) -> None:
    page.write(row - 1, 1, "Games counted below", page.fmt(bold=True))
    page.pick("PlayerGamesPick", row - 1, 2, "Regular season", ["Regular season", "Playoffs"], "Pick one of the two.", last=4)
    page.write(row - 1, 0, ('=IF(PlayerGamesPick="Playoffs","POST","REG")', "REG"))
    _heading(page, row, "Season by season, per game", more=("FPTS total",))
    for i in range(SEASONS):
        r, end = row + 1 + i, "group" if i == 0 else "table" if i == SEASONS - 1 else ""
        page.write(r, 0, (f'=IFERROR(LARGE(Seasons[season],{i + 1}),"")', ""))
        where = f"PlayerSeasons[player_id],PlayerID,PlayerSeasons[season],$A{r + 1},PlayerSeasons[season_type],$A${row},PlayerSeasons[is_total],1"
        team = (f"INDEX(PlayerSeasons[team],MATCH(1,INDEX((PlayerSeasons[player_id]=PlayerID)*(PlayerSeasons[season]=$A{r + 1})"
                f"*(PlayerSeasons[season_type]=$A${row})*(PlayerSeasons[is_total]=1),0),0))")
        page.write(r, 1, (f'=IF($A{r + 1}="","",INDEX(Seasons[season_label],MATCH($A{r + 1},Seasons[season],0))&IF(C{r + 1}="","","  "&SUBSTITUTE({team},"TOT","2+ teams")))', ""),
                   _look(page, i, 1, end))
        for c in range(2, LAST + 1):
            _average(page, r, c, "PlayerSeasons", where, {}, end, i)
        games, points = f"$C{r + 1}", xl_rowcol_to_cell(r, LAST)
        page.write(r, TOTAL, (f'=IF(COUNT({games},{points})<2,"",ROUND(ROUND({games}*{points},3),0))', ""), _look(page, i, TOTAL, end, num_format="#,##0_)"))
    page.write(row + SEASONS + 1, 1, "EFF: efficiency = points + rebounds + assists + steals + blocks - missed shots - missed free throws - turnovers.  FPTS total: fantasy points of the whole season.", page.note)


def _reach(page: Page, row: int, games: int) -> None:
    """How often the player reached a number: the last 5, 10 and 20 from the list that starts at row `games`, and all."""
    page.heading(row, ["How often did the player reach", *[""] * 6, "Last 5", "", "Last 10", "", "Last 20", "", "Season", "", *[""] * (LAST - 15)])
    line = band(0, "table")
    for c in range(1, LAST + 1):
        page.write(row + 1, c, {1: "Pick a statistic and a number:", 5: " or more"}.get(c), page.fmt(bold=c == 1, **line))
    page.pick("ReachStat", row + 1, 2, "PTS", "=GameStatList", "Pick a statistic from the list.")
    page.pick("ReachNumber", row + 1, 4, 20, message="Type a number, such as 20 or 7.5.")
    share, count_look = page.fmt(align="center", num_format="0%", **line), page.fmt(align="center", bold=True, **line)
    heads = xl_range_abs(games - 1, FIRST, games - 1, LAST)
    for c, n in ((8, 5), (10, 10), (12, 20)):
        count = f'COUNTIF(INDEX({xl_range_abs(games, FIRST, games + n - 1, LAST)},0,MATCH(ReachStat,{heads},0)),">="&ReachNumber)'
        page.write(row + 1, c, (f'=IF(GamesPlayed=0,"",{count}&" of "&MIN({n},GamesPlayed))', ""), count_look)
        page.write(row + 1, c + 1, (f'=IF(GamesPlayed=0,"",{count}/MIN({n},GamesPlayed))', ""), share)
    key = f'SUBSTITUTE(INDEX({xl_range_abs(KEY_ROW, FIRST, KEY_ROW, LAST)},MATCH(ReachStat,{heads},0)),"_pg","")'
    count = f'COUNTIFS(GameLog[player_id],PlayerID,INDEX(GameLog[#Data],0,MATCH({key},GameLog[#Headers],0)),">="&ReachNumber)'
    page.write(row + 1, 14, (f'=IF(GamesPlayed=0,"",{count}&" of "&GamesPlayed)', ""), count_look)
    page.write(row + 1, 15, (f'=IF(GamesPlayed=0,"",{count}/GamesPlayed)', ""), share)


def _games(page: Page, row: int) -> None:
    """The latest games of the season loaded in GameLog."""
    _heading(page, row, ('=IFERROR("Latest games, "&INDEX(Seasons[season_label],MATCH(MAX(GameLog[season]),Seasons[season],0)),"Latest games")', "Latest games"), "Result")
    first = row + 1
    for i in range(GAMES_SHOWN):
        r, end = first + i, "table" if i == GAMES_SHOWN - 1 else "group" if i % 5 == 4 else ""
        page.write(r, 0, (f'=IF({i + 1}>GamesPlayed,"",SUMPRODUCT(LARGE((GameLog[player_id]=PlayerID)*GameLog[game_order],{i + 1})))', ""))
        at = f"MATCH($A{r + 1},GameLog[game_order],0)"
        page.write(r, 1, (f'=IF($A{r + 1}="","",TEXT(INDEX(GameLog[game_date],{at}),"ddd, mmm d")&IFERROR(INDEX({{"  vs ","  at "}},MATCH(INDEX(GameLog[home_away],{at}),{{"HOME","AWAY"}},0)),"  neutral, ")&INDEX(GameLog[opponent],{at}))', ""),
                   _look(page, i, 1, end))
        page.write(r, 2, (f'=IF($A{r + 1}="","",INDEX(GameLog[result],{at})&"")', ""), _look(page, i, 2, end, align="center"))
        for c, key in KEYS.items():
            head = f'SUBSTITUTE({xl_col_to_name(c)}${KEY_ROW + 1},"_pg","")'
            page.write(r, c, (f'=IFERROR(AVERAGEIFS(INDEX(GameLog[#Data],0,MATCH({head},GameLog[#Headers],0)),GameLog[game_order],$A{r + 1}),"")', ""),
                       _look(page, i, c, end, num_format=number(key) if is_share(key) or not key else "0_)"))
    result = (first, 2, first + GAMES_SHOWN - 1, 2)
    page.mark(result, f'={xl_rowcol_to_cell(first, 2)}="W"', True)
    page.mark(result, f'={xl_rowcol_to_cell(first, 2)}="L"', False)
    page.write(first + GAMES_SHOWN, 1, (
        '=IF(COUNT(GameLog[season])=0,"",IF(AND(GameLogSeason<>"Current season",GameLogSeason<>INDEX(Seasons[season_label],MATCH(MAX(GameLog[season]),Seasons[season],0))),'
        '"You picked another season on the Start sheet. Click Data > Refresh All to load it.",IF(GamesPlayed=0,"No games in the loaded season.","The season is picked on the Start sheet.")))', ""), page.note)


SHEET = Sheet("Player", "One player: recent form, next opponent, past seasons and the latest games.", write, VALUES,
              typed=(Typed("Player", ["PlayerPick"], (PLAYER,)),))
