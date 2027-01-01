"""The Props sheet: a list of 12 players, each with a statistic and a number, compared with their games; then one row in detail.

What the list and the detail share is calculated once, on the Lists sheet: one column per question, one cell per row of
the list. PlayerGames has about 100,000 rows, so a formula reads it only when its row is filled in, and every scan
answers a question of its own. The latest games are found by their game_no: one scan and one MATCH per game, on Lists.
"""

from __future__ import annotations

from xlsxwriter.utility import xl_range_abs, xl_rowcol_to_cell

from . import names
from .stats import PLAYER_STATS, is_share
from .style import (BLUE, GROUP, LINE, LONG, NAVY, NO_DATA, NOTE, TYPE_A_NAME, WARNING, Column, Page, Sheet, Typed, Value, band)

ROWS, FIRST = 12, 5                         # of the list
LAST = FIRST + ROWS - 1
COPY = f"C{FIRST + 1}:G{LAST + 1}"            # everything typed, to take along to a new version
CARD = LAST + 4                             # the bar of the detail
GAMES, MEETINGS = 20, 10
SMALL, ENOUGH = 5, 10                       # under 5 games: grey. From 10 on: a percentage and a mark
OFTEN, SELDOM = 0.6, 0.4
MINUTES = 20                                # of the players in the NBA average
NUMBER, NEXT, SEASON, DIFFERENCE, LAST10, PLACE, MIN5, REACHED, REACHED10 = 4, 7, 9, 10, 11, 12, 13, 14, 15
MET_GAMES, MET_AVERAGE, MET_REACHED, ALLOWS, RANK = 16, 17, 18, 19, 20
ORDER, PLAYED, HITS = 21, 22, 23            # hidden
WIDTHS = (4.5, 23, 8, 9, 10, 11.5, 11, 13, 8.5, 9.5, 8.5, 9.5, 8.5, 15.5, 15, 8, 8.5, 16, 8.5, 8)

KEYS = [key for _, key in PLAYER_STATS if not is_share(key)]                    # in the order of GameStatList
SUMS = {                                    # allowed to a position: not published, but the sum of two columns that are
    "pr_pg": ("pts_pg", "reb_pg"), "pa_pg": ("pts_pg", "ast_pg"), "ra_pg": ("reb_pg", "ast_pg"), "sb_pg": ("stl_pg", "blk_pg")}

# One cell per row {n} of the list. {PropIDs} and the like stand for this row's cell of that column.
_first_game = ('1000-SUMPRODUCT(LARGE(((UpcomingGames[home_team]={PropTeams})*((UpcomingGames[away_team]=PropOpponent{n})+(PropOpponent{n}=""))'
               '+(UpcomingGames[away_team]={PropTeams})*((UpcomingGames[home_team]=PropOpponent{n})+(PropOpponent{n}="")))'
               '*(1000-UpcomingGames[game_order]),1))')         # the lowest game_order, however the sheet is sorted
_stat = "INDEX(PlayerGames[#Data],0,{PropColumns})"
_no_count = '{PropNumbers}="",{PropColumns}=""'
_met = "PlayerGames[player_id],{PropIDs},PlayerGames[opponent],{PropOpponents}"
TEXT, AT = "INDEX(PropText,{n})", "INDEX(PropAt,{n})"
PER_ROW = {
    # Whom the text in the yellow cell means (names.py), and the name to show: as the data spells it, or else the text
    "PropIDs": names.of_player("player_id", AT),
    "PropNames": f'IF({AT}>0,{names.of_player("player", AT)},PropPlayer{{n}}&"")',
    "PropOthers": f'IF({names.differs(TEXT, AT)},"row {{n}} is "&{{PropNames}},"")',
    "PropRosterRows": 'IFERROR(MATCH({PropIDs},FantasyPlayers[player_id],0),"")',
    "PropTeams": 'IFERROR(INDEX(FantasyPlayers[team],{PropRosterRows})&"","")',
    "PropPositions": 'IFERROR(INDEX(FantasyPlayers[position],{PropRosterRows})&"","")',
    "PropStatRows": 'IFERROR(MATCH(PropStat{n},GameStatList,0),"")',
    "PropKeys": 'IFERROR(IF(INDEX(PropStatKeys,{PropStatRows})="",ScoringKey,INDEX(PropStatKeys,{PropStatRows})),"")',
    "PropColumns": 'IFERROR(MATCH(SUBSTITUTE({PropKeys},"_pg",""),PlayerGames[#Headers],0),"")',
    "PropAllowed1": 'IFERROR(MATCH(IF(INDEX(PropAllowedKeys,{PropStatRows})="",{PropKeys},INDEX(PropAllowedKeys,{PropStatRows})),DefenseByPosition[#Headers],0),"")',
    "PropAllowed2": 'IFERROR(MATCH(INDEX(PropAllowedMore,{PropStatRows}),DefenseByPosition[#Headers],0),{PropAllowed1})',
    "PropMissed": f'IFERROR(IF(INDEX(FantasyPlayers[missed],{{PropRosterRows}})>={LONG},INDEX(FantasyPlayers[missed],{{PropRosterRows}})+0,""),"")',
    "PropNumbers": 'IF(ISNUMBER(PropNumber{n}),IF(PropNumber{n}<0,"",PropNumber{n}),"")',
    # The next scheduled game, or the next one against the opponent typed, and what the owner typed over it
    "PropNextRows": f'IF({{PropTeams}}="","",IFERROR(MATCH({_first_game},UpcomingGames[game_order],0),""))',
    "PropNextTeams": 'IFERROR(IF(INDEX(UpcomingGames[home_team],{PropNextRows})={PropTeams},INDEX(UpcomingGames[away_team],{PropNextRows}),'
                     'INDEX(UpcomingGames[home_team],{PropNextRows})),"")',
    "PropNextPlaces": 'IFERROR(IF(INDEX(UpcomingGames[neutral_site],{PropNextRows})=1,"NEUTRAL",'
                      'IF(INDEX(UpcomingGames[home_team],{PropNextRows})={PropTeams},"HOME","AWAY")),"")',
    "PropOpponents": 'IF({PropRosterRows}="","",IF(PropOpponent{n}="",{PropNextTeams},IFERROR(INDEX(Teams[team],MATCH(PropOpponent{n},Teams[team],0)),"")))',
    "PropPlaces": 'IF({PropRosterRows}="","",IF(PropPlace{n}="Home","HOME",IF(PropPlace{n}="Away","AWAY",IF(PropPlace{n}="",{PropNextPlaces},""))))',
    # Games this season, those against the opponent, and in how many of them the player reached the number
    "PropGames": 'IF({PropRosterRows}="","",IFERROR(AVERAGEIFS(PlayerForm[games],PlayerForm[player_id],{PropIDs},PlayerForm[split],"SEASON"),0))',
    "PropHits": f'IF(OR(N({{PropGames}})=0,{_no_count}),"",COUNTIFS(PlayerGames[player_id],{{PropIDs}},PlayerGames[season],CurrentSeason,{_stat},">="&{{PropNumbers}}))',
    "PropHits10": f'IF(OR(N({{PropGames}})=0,{_no_count}),"",COUNTIFS(PlayerGames[player_id],{{PropIDs}},PlayerGames[season],CurrentSeason,'
                  f'PlayerGames[game_no],">"&{{PropGames}}-10,{_stat},">="&{{PropNumbers}}))',
    # The games behind the average at home or away, and those behind what the opponent allows
    "PropPlaceGames": 'IFERROR(AVERAGEIFS(PlayerForm[games],PlayerForm[player_id],{PropIDs},PlayerForm[split],IF({PropPlaces}="","-",{PropPlaces})),"")',
    "PropAllowGames": 'IFERROR(AVERAGEIFS(DefenseByPosition[box_games],DefenseByPosition[season],CurrentSeason,DefenseByPosition[season_type],"REG",'
                      'DefenseByPosition[position],{PropPositions},DefenseByPosition[team],{PropOpponents}),"")',
    "PropMeetings": f'IF({{PropOpponents}}="","",COUNTIFS({_met}))',
    "PropMeetingHits": f'IF(OR(N({{PropMeetings}})=0,{_no_count}),"",COUNTIFS({_met},{_stat},">="&{{PropNumbers}}))',
    "PropProblems": f'IF(COUNT(Status[data_through])=0,"",IF({TEXT}="",'
                    'IF(PropStat{n}&PropNumber{n}&PropOpponent{n}&PropPlace{n}="","","Pick a player."),'
                    f'IF({AT}<0,"More than one name.",'
                    'IF({PropIDs}="","Name not in the list.",IF({PropRosterRows}="","On no team this season.",IF({PropStatRows}="","Pick a statistic.",'
                    'IF(PropNumber{n}="","Type a number.",IF({PropNumbers}="","Type the number again.",'
                    'IF(AND(PropOpponent{n}<>"",{PropOpponents}=""),"Team not in the list.",IF(AND({PropTeams}<>"",{PropOpponents}={PropTeams}),"Same team as the player.",'
                    'IF(AND(PropPlace{n}<>"",{PropPlaces}=""),"Pick Home or Away.","")))))))))))',
}


def _of_row(formula: str, n) -> str:
    return "=" + formula.format(n=n, **{name: f"INDEX({name},{n})" for name in PER_ROW})


def _of_card(name: str) -> str:
    return f'=IFERROR(INDEX({name},PropCard),"")'


_list = xl_range_abs(FIRST, 2, LAST, 6)
_seasons = '=IFERROR(INDEX(Seasons[season_label],MATCH({},Seasons[season],0)),"")'
VALUES = (
    Value("PropCard", f'=IFERROR(MATCH(PropRow,Props!{xl_range_abs(FIRST, 1, LAST, 1)},0),"")', 1),
    Value("CardID", '=IFERROR(IF(INDEX(PropRosterRows,PropCard)="","",INDEX(PropIDs,PropCard)),"")'),
    *(Value(name, _of_card(source)) for name, source in (
        ("CardTeam", "PropTeams"), ("CardPosition", "PropPositions"), ("CardKey", "PropKeys"), ("CardColumn", "PropColumns"),
        ("CardNumber", "PropNumbers"), ("CardOpponent", "PropOpponents"), ("CardPlace", "PropPlaces"), ("CardGames", "PropGames"))),
    Value("CardStat", f'=IF(CardKey="","",INDEX(Props!{xl_range_abs(FIRST, 3, LAST, 3)},PropCard))'),
    Value("CardPlayers", '=IFERROR(INDEX({"guards","forwards","centers"},MATCH(CardPosition,{"G","F","C"},0)),"")'),
    Value("CardAgainst", '=IF(CardOpponent="","the opponent",CardOpponent)', "the opponent"),
    Value("CardChart", '=IF(CardID="","Latest games",INDEX(FantasyPlayers[player],MATCH(CardID,FantasyPlayers[player_id],0))'
                       '&IF(CardGames=0,", no games in "&SeasonLabel,", latest games of "&SeasonLabel&IF(CardStat="","",": "&CardStat)))', "Latest games"),
    Value("CardBelow", '=IF(CardNumber="","Games","Not reached")', "Games"),
    Value("HistoryFirst", '=IF(COUNT(PlayerGames[season])=0,"",MIN(PlayerGames[season]))'),
    Value("HistoryFrom", _seasons.format("HistoryFirst")),
)


def _game(name: str) -> str:
    return f"INDEX({name},{{j}})"


# The latest games of the row in detail, the newest last, as the chart needs them
_no, _row, _value, _high = (_game(name) for name in ("PropGameNumbers", "PropGameRows", "PropGameValues", "PropGamesReached"))
ZERO = "0.001"                              # a real zero, so that its label can be told from that of a missing game
FAR = 10 ** 9                               # without games: one point far away draws nothing, and the axis hides such numbers
PER_GAME = {
    "PropGameNumbers": f'IF(N(CardGames)-{GAMES}+{{j}}>0,CardGames-{GAMES}+{{j}},"")',
    "PropGameRows": f'IF({_no}="","",IFERROR(MATCH(SUMIFS(PlayerGames[game_order],PlayerGames[player_id],CardID,PlayerGames[season],CurrentSeason,'
                    f'PlayerGames[game_no],{_no}),PlayerGames[game_order],0),""))',
    "PropGameLabels": f'IF({_row}="","",TEXT(INDEX(PlayerGames[game_date],{_row}),"mmm d")&" "&INDEX(PlayerGames[opponent],{_row}))',
    "PropGameValues": f'IF(OR({_row}="",CardColumn=""),"",INDEX(PlayerGames[#Data],{_row},CardColumn))',
    "PropGamesReached": f'IF(OR({_value}="",CardNumber=""),0,IF({_value}<CardNumber,0,IF({_value}=0,{ZERO},{_value})))',
    "PropGamesBelow": f'IF(OR({_value}="",{_high}<>0),0,IF({_value}=0,{ZERO},{_value}))',
    "PropGamesNumber": f'IF(N(CardGames)=0,IF({{j}}=1,{FAR},NA()),IF(CardNumber="",NA(),CardNumber))',
}
COLUMNS = (
    Column("PropStatKeys", KEYS, "PropStatKeys"),               # blank: the chosen fantasy scoring
    *(Column(name, [SUMS.get(key, ("", ""))[i] for key in KEYS], name) for i, name in enumerate(("PropAllowedKeys", "PropAllowedMore"))),
    *(Column(name, [_of_row(formula, n) for n in range(1, ROWS + 1)], name) for name, formula in PER_ROW.items()),
    *(Column(name, ["=" + formula.format(j=j) for j in range(1, GAMES + 1)], name, {"PropGamesReached": 0, "PropGamesBelow": 0, "PropGamesNumber": [FAR] + ["#N/A"] * (GAMES - 1)}.get(name, ""))
      for name, formula in PER_GAME.items()),
)


def write(page: Page) -> None:
    ws = page.ws
    page.title("Props", RANK, through=True)
    ws.set_column(0, 0, None, None, {"hidden": True})
    for c, width in enumerate(WIDTHS, start=1):
        ws.set_column(c, c, width)
    ws.set_column(ORDER, HITS, None, None, {"hidden": True})
    page.book.wb.define_name("TeamCodeList", "=Teams[team]")
    page.write(1, 1, (
        f'=IF(COUNT(Status[data_through])=0,"{NO_DATA}",IF(OR(HistoryFirst="",ISNA(MATCH(HistorySeasons,{{3,5,10}},0))),"",IF(HistoryFirst=IFERROR(LARGE(Seasons[season],HistorySeasons),HistoryFirst),"",'
        '"You picked another number of seasons on the Start sheet. Click Data > Refresh All to load them.")))', NO_DATA), page.fmt(bold=True, font_color=WARNING))
    page.write(2, 1, "Type a player, a statistic and your number in a yellow row.  Opponent and Home/Away can stay empty: then the next scheduled game counts.", page.note)
    _list_heads(page)
    _list_rows(page)
    _bar(page)
    _detail(page, CARD + 1)
    _allows(page, CARD + 16)
    _chart(page, CARD + 1, CARD + 17)
    _meetings(page, CARD + 1)


def _head(page: Page, row: int, c: int, text, last: int | None = None, color: str = BLUE, **more) -> None:
    look = {"bg_color": color, "font_color": "white", "bold": True, "align": "center", "valign": "vcenter", "text_wrap": True,
            **({"left": 1, "left_color": "#FFFFFF"} if c > 1 else {}), **more}
    page.write(row, c, text, page.fmt(**look), last)


STARTS = {NEXT, SEASON, REACHED, MET_GAMES, ALLOWS}       # the first column of each group of the list


def _list_heads(page: Page) -> None:
    for first, last, text in ((1, 6, "My list"), (NEXT, NEXT + 1, "Game"), (SEASON, MIN5, "Average this season"), (REACHED, REACHED10, "Reached your number"),
                              (MET_GAMES, MET_REACHED, "Against this opponent"), (ALLOWS, RANK, "Opponent allows")):
        _head(page, FIRST - 2, first, text, last, NAVY)
    page.ws.set_row(FIRST - 1, 34)
    for c, text in enumerate(("Row", "Player", "Stat", "Number", "Opponent", "Home/Away", "Next game", None, "Season", "vs your number", "Last 10", "Home or away",
                              "MIN last 5", "Season", "Last 10", "Games", "Average", "Reached", "Per game", "Rank"), start=1):
        if text:
            _head(page, FIRST - 1, c, text, c + 1 if c == NEXT else None, left=1 if c in STARTS else 0)


def _reached(hits: str, games: str) -> str:
    """Formula: "14 of 23  61%", less for few games, with an arrow when often or seldom."""
    return (f'=IF({games}="","",IF({games}=0,"no games",IF({hits}="","",IF({games}<{ENOUGH},"",IF({hits}/{games}>={OFTEN},"▲ ",IF({hits}/{games}<={SELDOM},"▼ ","")))'
            f'&{hits}&" of "&{games}&IF({games}<{SMALL},"",IF({games}<{ENOUGH},"  few games","  "&TEXT({hits}/{games},"0%"))))))')


def _form(key: str, player: str, split: str) -> str:
    """Formula: an average from PlayerForm. `key` and `split` are formulas or texts in quotes."""
    return f'IFERROR(AVERAGEIFS(INDEX(PlayerForm[#Data],0,MATCH({key},PlayerForm[#Headers],0)),PlayerForm[player_id],{player},PlayerForm[split],{split}),"")'


def nba_average(key: str, position: str) -> str:
    """Formula: the average of the players at a position with enough minutes. Both are formulas or texts in quotes."""
    return (f'IFERROR(AVERAGEIFS(INDEX(PlayerSeasons[#Data],0,MATCH({key},PlayerSeasons[#Headers],0)),PlayerSeasons[season],CurrentSeason,'
            f'PlayerSeasons[season_type],"REG",PlayerSeasons[is_total],1,PlayerSeasons[min_pg],">={MINUTES}",PlayerSeasons[position],{position}),"")')


def _allowed(first: str, second: str, position: str, team: str) -> str:
    """Formula: what a team allows to a position. `first` and `second` are columns of DefenseByPosition, the same one if one is enough."""
    where = f'DefenseByPosition[season],CurrentSeason,DefenseByPosition[season_type],"REG",DefenseByPosition[position],{position},DefenseByPosition[team],{team}'
    one, two = (f"AVERAGEIFS(INDEX(DefenseByPosition[#Data],0,{c}),{where})" for c in (first, second))
    return f'=IFERROR({one}+({first}<>{second})*{two},"")'


def _list_rows(page: Page) -> None:
    text = "Pick one from the list, or clear the cell."
    for i in range(ROWS):
        r, n, look = FIRST + i, i + 1, {"align": "center", **band(i, "table" if i == ROWS - 1 else "")}
        page.write(r, 1, n, page.fmt(**look))
        page.pick(f"PropPlayer{n}", r, 2, "", "=PlayerList", TYPE_A_NAME, refuse=False)
        page.pick(f"PropStat{n}", r, 3, "", "=GameStatList", "Pick a statistic from the list.")
        page.pick(f"PropNumber{n}", r, NUMBER, "", message="Type a number, such as 20 or 7.5.")
        page.pick(f"PropOpponent{n}", r, 5, "", "=TeamCodeList", text)
        page.pick(f"PropPlace{n}", r, 6, "", ["Home", "Away"], text)

        def of(name: str) -> str:
            return f"INDEX({name},$B{r + 1})"
        ids, key, opponent, place, mine = of("PropIDs"), of("PropKeys"), of("PropOpponents"), of("PropPlaces"), xl_rowcol_to_cell(r, SEASON)
        start = f'IF(COUNTA({_list})=0,IF(COUNT(Status[data_through])=0,"","◄ Start with a player"),"")' if i == 0 else '""'
        at = f'IF({place}="HOME","vs ",IF({place}="AWAY","at ",IF({place}="NEUTRAL","neutral, ","against ")))&{opponent}'
        allowed = xl_rowcol_to_cell(r, ALLOWS)
        first, second = of("PropAllowed1"), of("PropAllowed2")
        both = f"INDEX(DefenseByPosition[#Data],0,{first})+({first}<>{second})*INDEX(DefenseByPosition[#Data],0,{second})"
        cells = {
            NEXT: f'=IF({of("PropProblems")}<>"",{of("PropProblems")},IF({ids}="",{start},IF({opponent}="",IF({of("PropTeams")}="","On no roster now.","No game in 7 days."),'
                  f'IF(AND({of("PropNextRows")}<>"",{place}={of("PropNextPlaces")}),TEXT(INDEX(UpcomingGames[game_date],{of("PropNextRows")}),"ddd, mmm d")&" "&{at},{at}&", your pick")&IF({of("PropMissed")}="","",", missed "&{of("PropMissed")}))))',
            SEASON: "=" + _form(key, ids, '"SEASON"'),
            DIFFERENCE: f'=IF(OR({mine}="",{of("PropNumbers")}=""),"",ROUND({mine}-{of("PropNumbers")},1))',
            LAST10: "=" + _form(key, ids, '"LAST10"'),
            PLACE: "=" + _form(key, ids, f'IF({place}="","-",{place})'),
            MIN5: "=" + _form('"min_pg"', ids, '"LAST5"'),
            REACHED: _reached(of("PropHits"), of("PropGames")),
            REACHED10: _reached(of("PropHits10"), f'IF({of("PropGames")}="","",MIN(10,{of("PropGames")}))'),
            MET_GAMES: f'={of("PropMeetings")}',
            MET_AVERAGE: f'=IF(OR(N({of("PropMeetings")})=0,{of("PropColumns")}=""),"",AVERAGEIFS(INDEX(PlayerGames[#Data],0,{of("PropColumns")}),'
                         f"PlayerGames[player_id],{ids},PlayerGames[opponent],{opponent}))",
            MET_REACHED: _reached(of("PropMeetingHits"), of("PropMeetings")),
            ALLOWS: _allowed(first, second, of("PropPositions"), opponent),
            RANK: f'=IF({allowed}="","",SUMPRODUCT((DefenseByPosition[season]=CurrentSeason)*(DefenseByPosition[season_type]="REG")*(DefenseByPosition[position]={of("PropPositions")})'
                  f'*(DefenseByPosition[team]<>"LEAGUE")*(ROUND({both},2)>ROUND({allowed},2)))+1)',
        }
        forms = {DIFFERENCE: "+0.0;-0.0;0.0", MET_GAMES: "0", RANK: "0"}
        for c, formula in cells.items():
            edge = {"left": 1, "left_color": LINE} if c in STARTS else {}
            page.write(r, c, (formula, ""), page.fmt(**look, **edge, num_format=forms.get(c, "0.0"), bold=c in (SEASON, REACHED), **({"shrink": True} if c == NEXT else {})), c + 1 if c == NEXT else None)

    page.rule((FIRST, 1, LAST, 1), f"=$B{FIRST + 1}=PropRow", bg_color=NAVY, font_color="#FFFFFF", bold=True)       # the row in detail
    row = FIRST + 1
    games, met, split, theirs = (f"INDEX({name},$B{row})" for name in ("PropGames", "PropMeetings", "PropPlaceGames", "PropAllowGames"))
    # LibreOffice shows only the first rule that is true: the grey one brings the word as well
    for name, word in (("HOME", "home"), ("AWAY", "away")):
        there, look = f'INDEX(PropPlaces,$B{row})="{name}"', {"num_format": f'"{word}" 0.0'}
        _grey(page, (FIRST, PLACE, LAST, PLACE), split, there, **look)
        page.rule((FIRST, PLACE, LAST, PLACE), f"={there}", **look)
    page.rule((FIRST, NEXT, LAST, NEXT + 1), f'=INDEX(PropProblems,$B{row})<>""', bold=True, font_color=WARNING)
    for first, last, count in ((SEASON, LAST10, games), (PLACE, PLACE, split), (MIN5, REACHED10, games), (MET_GAMES, MET_REACHED, met), (ALLOWS, RANK, theirs)):
        _grey(page, (FIRST, first, LAST, last), count)
    _marks(page, (FIRST, DIFFERENCE, LAST, DIFFERENCE), f"{xl_rowcol_to_cell(FIRST, SEASON)}", f"INDEX(PropNumbers,$B{row})", games)
    for c in (REACHED, REACHED10, MET_REACHED):
        cell = xl_rowcol_to_cell(FIRST, c)
        for arrow, good in (("▲", True), ("▼", False)):
            page.mark((FIRST, c, LAST, c), f'=LEFT({cell},1)="{arrow}"', good)
    page.mark_ranks((FIRST, RANK, LAST, RANK), when=f"N({theirs})>={SMALL}")
    page.write(LAST + 1, 1, (f"Reached: your number or more.  Color and arrows start at {ENOUGH} games.  ▲ average at least 10% above your number, or reached in at least "
                             f"{OFTEN:.0%} of the games.  ▼ at least 10% below, or at most {SELDOM:.0%}.  Grey: under {SMALL} games."), page.note)
    note = "Opponent allows: per game, all opposing players at the position together, regular season.  Rank 1 allows the most.  Green: the first 5.  Red: the last 5.  "
    page.write(LAST + 2, 1, (f'="{note}"&ScoringNote', note), page.note)
    page.write(LAST + 3, 1, ('=IF(COUNTIF(PropOthers,"?*")=0,"","Names understood:  "&_xlfn.TEXTJOIN(",  ",TRUE,PropOthers)&".")', ""), page.fmt(bold=True, font_color=NOTE))


def _grey(page: Page, area: tuple[int, int, int, int], games: str, also: str = "TRUE", **look) -> None:
    """An average of few games."""
    page.rule(area, f"=AND({also},ISNUMBER({games}),{games}<{SMALL})", font_color="#7F8896", italic=True, **look)


def _marks(page: Page, area: tuple[int, int, int, int], average: str, mine: str, games: str) -> None:
    """The difference to the number: an arrow and a color from 10% on."""
    ready = f"ISNUMBER({average}),ISNUMBER({mine}),ISNUMBER({games}),{games}>={ENOUGH}"
    page.mark(area, f"=AND({ready},{average}>{mine},{average}>=1.1*{mine})", True, '"▲" +0.0')
    page.mark(area, f"=AND({ready},{average}<{mine},{average}<=0.9*{mine})", False, '"▼" -0.0;"▼" -0.0')


def _bar(page: Page) -> None:
    """Which row of the list is shown in detail."""
    _head(page, CARD, 1, "Show the detail of row", 2, NAVY, align="left", text_wrap=False)
    page.pick("PropRow", CARD, 3, 1, list(range(1, ROWS + 1)), "Pick a row from 1 to 12.")
    problem, player = "INDEX(PropProblems,PropCard)", "INDEX(PropNames,PropCard)"
    _head(page, CARD, 4, (
        f'=IF(PropCard="","Pick a row from 1 to 12.",IF(INDEX(PropIDs,PropCard)="",IF({problem}="","",{player}&IF({player}="","",".  ")&{problem}),'
        f'{player}&IF(CardTeam="",""," ("&CardTeam&")")&IF(CardStat="","",",  "&CardStat&IF(CardNumber="",""," "&CardNumber&" or more"))'
        '&IF(CardOpponent="","",IF(CardPlace="HOME",",  at home against ",IF(CardPlace="AWAY",",  at ",",  against "))&CardOpponent)'
        f'&IF({problem}="",IF(INDEX(PropMissed,PropCard)="","",".  Missed the last "&INDEX(PropMissed,PropCard)&" games of the team"),".  "&{problem})))', ""), RANK, NAVY, align="left", font_size=12, text_wrap=False, indent=1)


MET = "PlayerGames[player_id],CardID,PlayerGames[opponent],CardOpponent"
NOW = "PlayerGames[player_id],CardID,PlayerGames[season],CurrentSeason"


def _split(split: str, hits: str = "") -> tuple[str, str, str]:
    """Games, average and games that reached the number, for a split of PlayerForm. {games} is the cell with the games."""
    if split in ("LAST20", "LAST5"):        # counted from the games in the chart
        hits = f'IF(OR(N({{games}})=0,CardNumber="",CardColumn=""),"",COUNTIFS(PropGameNumbers,">"&CardGames-{split[4:]},PropGameValues,">="&CardNumber))'
    return _form('"games"', "CardID", f'"{split}"'), _form("CardKey", "CardID", f'"{split}"'), hits


def _count(where: str, known: str = "CardID") -> tuple[str, str, str]:
    """The same for the games in PlayerGames that `where` describes."""
    column = "INDEX(PlayerGames[#Data],0,CardColumn)"
    return (f'IF({known}="","",COUNTIFS({where}))', f'IF(OR(N({{games}})=0,CardColumn=""),"",AVERAGEIFS({column},{where}))',
            f'IF(OR(N({{games}})=0,CardColumn="",CardNumber=""),"",COUNTIFS({where},{column},">="&CardNumber))')


def _of_list(name: str) -> str:
    return f'IFERROR(INDEX({name},PropCard),"")'


def _detail(page: Page, row: int) -> None:
    """The games of the player: how many, their average, and how many reached the number."""
    page.ws.set_row(row, 34)
    _head(page, row, 1, "Per game", 2, align="left")
    for c, text in enumerate(("Games", "Average", "vs your number", "Reached", "Share"), start=3):
        _head(page, row, c, text, left=0)
    first, met = row + 1, row + 7           # the first row, and the one with all games against the opponent
    every, now = ([xl_rowcol_to_cell(r, c) for c in (3, 4, HITS)] for r in (met, met + 1))
    earlier = (f'IF({every[0]}="","",{every[0]}-{now[0]})', f'IF(OR(N({{games}})=0,{every[1]}=""),"",({every[0]}*{every[1]}-{now[0]}*N({now[1]}))/{{games}})',
               f'IF(OR(N({{games}})=0,{every[2]}=""),"",{every[2]}-N({now[2]}))')
    all_met = (_of_list("PropMeetings"), _of_list(f"Props!{xl_range_abs(FIRST, MET_AVERAGE, LAST, MET_AVERAGE)}"), _of_list("PropMeetingHits"))

    def place(name: str, text: str) -> tuple[str, str]:
        return f'=IF(CardPlace="{name}","► ","")&"{text}"', text

    def season(back: int, text: str) -> tuple[str, str]:
        return f'=IFERROR(INDEX(Seasons[season_label],MATCH(CurrentSeason-{back},Seasons[season],0))&", all games","{text}")', text
    lines = [
        (('=SeasonLabel&", all games"', "This season, all games"), _split("SEASON", _of_list("PropHits"))),
        ("Last 20", _split("LAST20")), ("Last 10", _split("LAST10", _of_list("PropHits10"))), ("Last 5", _split("LAST5")),
        (place("HOME", "At home"), (*_split("HOME")[:2], _count(f'{NOW},PlayerGames[home_away],"HOME"')[2])),
        (place("AWAY", "Away"), (*_split("AWAY")[:2], _count(f'{NOW},PlayerGames[home_away],"AWAY"')[2])),
        (('="Against "&CardAgainst&", all games"', "Against the opponent, all games"), all_met),
        ("=SeasonLabel", _count(f"{MET},PlayerGames[season],CurrentSeason", "CardOpponent")), ("Earlier seasons", earlier),
        (place("HOME", "At home"), _count(f'{MET},PlayerGames[home_away],"HOME"', "CardOpponent")),
        (place("AWAY", "Away"), _count(f'{MET},PlayerGames[home_away],"AWAY"', "CardOpponent")),
        *((season(back, text), _count(f"PlayerGames[player_id],CardID,PlayerGames[season],CurrentSeason-{back}")) for back, text in ((1, "Last season"), (2, "The season before"))),
    ]
    for i, (label, formulas) in enumerate(lines):
        r, total = first + i, i in (0, 6)
        look = {**band(i, "group" if i in (0, 3, 5, 6, 10, 12) else ""), **({"bg_color": GROUP, "bold": True} if total else {})}
        center = {**look, "align": "center"}
        games, average, hits = (xl_rowcol_to_cell(r, c) for c in (3, 4, HITS))
        page.write(r, 1, (label, "This season") if label == "=SeasonLabel" else label, page.fmt(**look, indent=int(0 < i < 11 and not total)), 2)
        for c, formula, form in zip((3, 4, HITS), formulas, ("0", "0.0", "0")):
            page.write(r, c, ("=" + formula.format(games=games), ""), page.fmt(**{**center, "num_format": form, "bold": total or c == 4}))
        _difference(page, r, center)
        page.write(r, 6, (f'=IF({hits}="","",{hits}&" of "&{games})', ""), page.fmt(**center))
        page.write(r, 7, (f'=IF({hits}="","",IF({games}<{SMALL},"",IF({games}<{ENOUGH},"few games",{hits}/{games})))', ""), page.fmt(**center, num_format="0%"))

    r, look = first + len(lines), band(len(lines), "table")
    page.write(r, 1, ('="NBA average"&IF(CardPlayers="","",", "&CardPlayers)', "NBA average"), page.fmt(**look), 2)
    page.write(r, 3, None, page.fmt(**look))
    page.write(r, 4, (f'=IF(CardPosition="","",{nba_average("CardKey", "CardPosition")})', ""),
               page.fmt(**look, align="center", bold=True, num_format="0.0"))
    _difference(page, r, {**look, "align": "center"})
    page.write(r, 6, f"players with {MINUTES}+ MIN", page.fmt(**look, align="center", font_color=NOTE, italic=True), 7)

    games, share = f"$D{first + 1}", f"$H{first + 1}"
    _grey(page, (first, 1, r - 1, 7), games)
    _marks(page, (first, 5, r - 1, 5), f"$E{first + 1}", "CardNumber", games)
    page.mark((first, 7, r - 1, 7), f"=AND(ISNUMBER({share}),{share}>={OFTEN})", True, '"▲" 0%')
    page.mark((first, 7, r - 1, 7), f"=AND(ISNUMBER({share}),{share}<={SELDOM})", False, '"▼" 0%')


def _difference(page: Page, r: int, look: dict) -> None:
    average = xl_rowcol_to_cell(r, 4)
    page.write(r, 5, (f'=IF(OR({average}="",CardNumber=""),"",ROUND({average}-CardNumber,1))', ""), page.fmt(**look, num_format="+0.0;-0.0;0.0"))


def _allows(page: Page, row: int) -> None:
    """What the opponent allows to the position of the player, next to the league average."""
    _head(page, row, 1, ('="What "&CardAgainst&" allows"&IF(CardPlayers="",""," to "&CardPlayers)', "What the opponent allows"), 2, align="left", text_wrap=False)
    for c, text in enumerate(("Per game", "NBA", "Difference", "Rank"), start=3):
        _head(page, row, c, text, left=0)
    _head(page, row, 7, None, left=0)
    look = {**band(0, "table"), "align": "center"}
    own, league = (xl_rowcol_to_cell(row + 1, c) for c in (3, 4))
    columns = [f"INDEX({name},PropCard)" for name in ("PropAllowed1", "PropAllowed2")]
    page.write(row + 1, 1, ('="All opposing "&IF(CardPlayers="","players",CardPlayers)', "All opposing players"), page.fmt(**band(0, "table")), 2)
    page.write(row + 1, 3, ("=" + _of_list(f"Props!{xl_range_abs(FIRST, ALLOWS, LAST, ALLOWS)}"), ""), page.fmt(**look, bold=True, num_format="0.0"))
    page.write(row + 1, 4, (f'=IF({own}="","",{_allowed(*columns, "CardPosition", chr(34) + "LEAGUE" + chr(34))[1:]})', ""), page.fmt(**look, num_format="0.0"))
    page.write(row + 1, 5, (f'=IFERROR({own}/{league}-1,"")', ""), page.fmt(**look, num_format="+0%;-0%;0%"))
    page.write(row + 1, 6, ("=" + _of_list(f"Props!{xl_range_abs(FIRST, RANK, LAST, RANK)}"), ""), page.fmt(**look, num_format="0"))
    page.write(row + 1, 7, "1 = most", page.fmt(**look, font_color=NOTE, italic=True))
    _grey(page, (row + 1, 3, row + 1, 6), "INDEX(PropAllowGames,PropCard)")
    page.mark_ranks((row + 1, 6, row + 1, 6), when=f"N(INDEX(PropAllowGames,PropCard))>={SMALL}")
    page.write(row + 2, 1, (
        '="All games count: regular season, Cup final, play-in and playoffs."&IF(OR(HistoryFrom="",SeasonLabel=""),"","  Single games are loaded from "&HistoryFrom&" to "&SeasonLabel&" (see the Start sheet).")',
        "All games count: regular season, Cup final, play-in and playoffs."), page.note)


def _chart(page: Page, first: int, last: int) -> None:
    """The latest games as bars, dark when they reached the number, which is the line."""
    book, labels = page.book, page.book.area("PropGameLabels")
    chart, line = book.wb.add_chart({"type": "column"}), book.wb.add_chart({"type": "line"})
    # The other series has nothing for this game, and a missing game has nothing in both: no label for a plain zero
    label = {"value": True, "position": "inside_base", "num_format": f'[=0]"";[={ZERO}]"0";General'}

    def text(name: str) -> str:
        return f"=Lists!{xl_rowcol_to_cell(*book.areas[name][:2], True, True)}"
    for name, values, fill, ink in (("Reached", "PropGamesReached", BLUE, "#FFFFFF"), (text("CardBelow"), "PropGamesBelow", "#B9CCE6", "#000000")):
        chart.add_series({"name": name, "categories": labels, "values": book.area(values), "fill": {"color": fill}, "border": {"color": BLUE, "width": 0.75},
                          "gap": 35, "overlap": 100, "data_labels": {**label, "font": {"size": 9, "color": ink}}})
    line.add_series({"name": "Your number", "categories": labels, "values": book.area("PropGamesNumber"), "line": {"color": "#C2570C", "width": 2.25}, "marker": {"type": "none"}})
    chart.combine(line)
    chart.set_title({"name": text("CardChart"), "name_font": {"size": 12}, "overlay": False})
    chart.set_legend({"position": "bottom", "font": {"size": 10}})
    chart.set_x_axis({"num_font": {"size": 9, "rotation": -90}, "line": {"color": "#9AA5B4"}, "label_position": "low"})
    chart.set_y_axis({"major_gridlines": {"visible": True, "line": {"color": "#E5E7EB"}}, "num_format": '[>=1000]"";General', "line": {"none": True}, "num_font": {"size": 9}})
    chart.set_chartarea({"border": {"color": LINE}})
    chart.show_na_as_empty_cell()
    pixels = [int(w * 7 + 0.5) + 5 for w in WIDTHS[NEXT:REACHED]]
    chart.set_size({"width": sum(pixels) - 20, "height": 20 * (last - first + 1) + 12})
    page.ws.insert_chart(first, NEXT + 1, chart, {"x_offset": 10, "object_position": 2})


def _meetings(page: Page, row: int) -> None:
    """The latest games against the opponent, whatever the season."""
    _head(page, row, REACHED10, ('="Latest games against "&CardAgainst', "Latest games against the opponent"), RANK, NAVY)
    for c, text in enumerate(("Date", "Where", "Team", "MIN", ("=IF(CardStat=\"\",\"Stat\",CardStat)", "Stat"), "Reached"), start=REACHED10):
        _head(page, row + 1, c, text, left=0)
    games = _of_list("PropMeetings")
    for i in range(MEETINGS):
        r, look = row + 2 + i, {**band(i, "table" if i == MEETINGS - 1 else ""), "align": "center"}
        before = f',PlayerGames[game_order],"<"&{xl_rowcol_to_cell(r - 1, ORDER)}' if i else ""
        order, at, value = (xl_rowcol_to_cell(r, c, col_abs=True) for c in (ORDER, PLAYED, ALLOWS))
        page.write(r, ORDER, (f'=IF({i + 1}>N({games}),"",_xlfn.MAXIFS(PlayerGames[game_order],{MET}{before}))', ""))
        page.write(r, PLAYED, (f'=IF({order}="","",MATCH({order},PlayerGames[game_order],0))', ""))
        for c, (formula, form) in enumerate((
                (f"INDEX(PlayerGames[game_date],{at})", "mmm d, yyyy"), (f'INDEX({{"home","away","neutral"}},MATCH(INDEX(PlayerGames[home_away],{at}),{{"HOME","AWAY","NEUTRAL"}},0))', "General"),
                (f"INDEX(PlayerGames[team],{at})", "General"), (f"INDEX(PlayerGames[min],{at})", "0"), (f'IF(CardColumn="","",INDEX(PlayerGames[#Data],{at},CardColumn))', "General"),
                (f'IF(OR({value}="",CardNumber=""),"",IF({value}>=CardNumber,"yes","no"))', "General")), start=REACHED10):
            page.write(r, c, (f'=IF({at}="","",{formula})', ""), page.fmt(**look, num_format=form, bold=c == ALLOWS))
    end = row + 1 + MEETINGS
    for word, good in (("yes", True), ("no", False)):
        page.mark((row + 2, RANK, end, RANK), f'={xl_rowcol_to_cell(row + 2, RANK)}="{word}"', good)
    other = xl_rowcol_to_cell(end + 1, ORDER)
    page.write(end + 1, ORDER, (f'=IF(OR(N({games})=0,CardTeam=""),"",COUNTIFS({MET},PlayerGames[team],"<>"&CardTeam))', ""))
    page.write(end + 1, REACHED10, (f'=IF({other}="","","With another team than "&CardTeam&": "&{other}&" of "&{games}&".")', ""), page.fmt(bold=True), RANK)
    page.write(end + 2, REACHED10, "Games against one opponent say little about the next one.  The season average comes closer.",
               page.fmt(font_color=NOTE, italic=True, text_wrap=True, valign="top"), RANK, 1)


SHEET = Sheet("Props", "Up to 12 players, each with a statistic and your number, next to this season, the latest games and the next opponent.",
              write, VALUES, COLUMNS, typed=(Typed("Prop", [f"PropPlayer{n}" for n in range(1, ROWS + 1)]),))
