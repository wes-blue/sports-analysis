"""Four views of the draft, each on a sheet of its own: NBA teams, positions, past seasons, and the game nights of my players.

They read the names that the hidden sheet DraftCalc offers (see draft.py), such as DraftLeft. Those are lists of the ranked
players, the best first, so a player is known here by the place in that ranking. What only one view needs is calculated in
hidden columns behind its table. Nothing outside a view refers to it: each one can be deleted.
"""

from __future__ import annotations

from xlsxwriter.utility import xl_range_abs, xl_rowcol_to_cell

from .draft import MY, SELDOM
from .fantasy import MINE, TEAMS
from .names import ACTIVE
from .style import AMBER, BLUE, INPUT, INPUT_EDGE, NAVY, NO_DATA, NOTE, RED_TAB, WARNING, Page, Sheet, band

BAR, HEAD, FIRST = 5, 6, 7                  # the rows of the two headings, and the first one of the table
NONE = "–"
BEST = 20                                   # green on Draft Teams: one of so many best players left
PER_POSITION, STEP = 20, 0.05               # players per position, and the share of the FPTS from which a step is red
LISTED, SEASONS, ENOUGH = 40, 4, 0.2        # players and seasons on Draft History. Green only from this share of the games on
DAYS = 14
POSITIONS = ("GUARDS", "FORWARDS", "CENTERS")
OWN_POINTS = 'IF(ScoringNote="","","  "&ScoringNote)'
RANKED_BY = 'IF(DraftKind>3,"  FPTS: missed games count as 0.","")&' + OWN_POINTS


def _cell(row: int, col: int) -> str:
    return xl_rowcol_to_cell(row, col, True, True)


def _down(col: int, rows: int, first: int = FIRST) -> str:
    return xl_range_abs(first, col, first + rows - 1, col)


def _player(column: str, place: str) -> str:
    """Formula: a column of FantasyPlayers for a place in the ranking."""
    return f"INDEX(FantasyPlayers[{column}],INDEX(DraftRow,{place}))"


def _next(place: str, **wanted: int) -> str:
    """Formula: the next place in the ranking below this one where these lists hold these numbers, or nothing."""
    where = "*".join(f"(INDEX({name},{place}+1):INDEX({name},{ACTIVE})={number})" for name, number in wanted.items())
    return f'=IF({place}="","",IFERROR({place}+MATCH(1,INDEX(1*{where},0),0),""))'


def _begin(page: Page, widths: list[float], rows: int, hidden: int, first: int = FIRST) -> int:
    """The title, the columns and what is printed. Gives the first of the hidden columns."""
    ws, last = page.ws, len(widths) - 1
    page.title(ws.get_name(), last, through=True)
    for c, width in enumerate(widths):
        ws.set_column(c, c, width)
    ws.set_column(last + 2, last + 1 + hidden, None, None, {"hidden": True})
    ws.freeze_panes(first, 0)
    ws.repeat_rows(BAR, first - 1)
    ws.print_area(0, 0, first + rows - 1, last)
    return last + 2


def _lines(page: Page, first, second, problems: str = "DraftNote") -> None:
    """What is wrong or missing, what the sheet shows, and what its colors mean."""
    page.write(1, 1, (f'=IF(NOT(DraftReady),"{NO_DATA}",{problems})', NO_DATA), page.fmt(bold=True, font_color=WARNING))
    page.write(2, 1, first, page.fmt(bold=True))
    page.write(3, 1, second, page.note)


def _bar(page: Page, first: int, last: int, content) -> None:
    page.write(BAR, first, content, page.fmt(bg_color=NAVY, font_color="white", bold=True, align="center"), last if last > first else None)


def _heads(page: Page, first: int, texts: list[str], left=(), below: int = 0) -> None:
    page.ws.set_row(HEAD, 15 if below else 31)
    for c, text in enumerate(texts, start=first):
        page.write(HEAD, c, text, page.fmt(bg_color=BLUE, font_color="white", bold=True, text_wrap=True, valign="vcenter", align="left" if c in left else "center"), below=below)


def _orange(page: Page, col: int, rows: int, place_at: int) -> None:
    """The team of a player, when one of mine is on it."""
    place = f"${xl_rowcol_to_cell(FIRST, place_at)}"
    page.rule((FIRST, col, FIRST + rows - 1, col), f'=IF({place}="",FALSE,INDEX(DraftMates,{place})>0)', bg_color=AMBER[0], font_color=AMBER[1])


def teams(page: Page) -> None:
    team, name, have, gone, best = range(1, 6)
    hidden = _begin(page, [1.5, 6, 23, 26, 9, 24, 7.5, 24, 7.5, 24, 7.5], TEAMS, 11)
    # For each team, in the order of Teams: its three best players left, and the number to sort by. For each row of the
    # sheet: the team, its three players, and 2 for a team that is full, 1 for one I have a player from. For each of my
    # players: the names from here on of the same team. And the place of the last player marked green.
    three, key, shown, places, state, mine, green = hidden, *(hidden + c for c in (3, 4, 5, 8, 9, 10))
    for i in range(TEAMS):
        r, n = FIRST + i, i + 1
        for k in range(3):
            page.write(r, three + k, (_next(_cell(r, three + k - 1) if k else "0", DraftTeamNo=n, DraftLeft=1), ""))
        first = _cell(r, three)
        page.write(r, key, (f'=IF(DraftReady,IF({first}="",{ACTIVE + n},{first})+IF(INDEX(DraftTeamMine,{n})>=DraftMost,{2 * ACTIVE},0),"")', ""))
        page.write(r, shown, (f'=IF(DraftReady,MATCH(SMALL({_down(key, TEAMS)},{n}),{_down(key, TEAMS)},0),"")', ""))
        at = _cell(r, shown)
        for k in range(3):
            page.write(r, places + k, (f'=IF({at}="","",INDEX({_down(three + k, TEAMS)},{at}))', ""))
        page.write(r, state, (f'=IF({at}="","",IF(INDEX(DraftTeamMine,{at})>=DraftMost,2,IF(INDEX(DraftTeamMine,{at})>0,1,0)))', ""))

        def put(col: int, formula: str, **look) -> None:
            page.write(r, col, (f'=IF({at}="","",{formula})', ""), page.fmt(**band(i), **{"align": "center", **look}))
        put(team, f"INDEX(Teams[team],{at})", bold=True)
        put(name, f"INDEX(Teams[team_name],{at})", align="left")
        put(have, f'IFERROR(INDEX({_down(mine, MINE)},MATCH({at},{MY.down(1)},0)),"")', align="left", bold=True, shrink=True)
        put(gone, f'IF(INDEX(DraftTeamGone,{at})=0,"{NONE}",INDEX(DraftTeamGone,{at}))')
        for k in range(3):
            place = _cell(r, places + k)
            put(best + 2 * k, f'IF({place}="","{NONE}",{_player("player", place)}&"  "&{_player("position", place)})', align="left", bold=k == 0)
            put(best + 2 * k + 1, f'IF({place}="","{NONE}",INDEX(DraftScore,{place}))', num_format="0.0")
    for i in range(MINE):
        r, row = FIRST + i, f"INDEX(DraftMineRow,{i + 1})"
        more = f'&IFERROR(", "&INDEX({_down(mine, MINE - i - 1, r + 1)},MATCH({MY.at(i, 1)},{MY.down(1, i + 1)},0)),"")' if i < MINE - 1 else ""
        page.write(r, mine, (f'=IF({row}=0,"",INDEX(FantasyPlayers[player],{row}){more})', ""))
    page.write(FIRST, green, (f"=SUMPRODUCT(SMALL(ROW(DraftLeft)-MIN(ROW(DraftLeft))+1+{ACTIVE}*(DraftLeft<>1),{BEST}))", ACTIVE + BEST))

    _lines(page, (f'=IF(DraftEntered=0,"All 30 NBA teams, the best player left first. Type names on the sheet Draft, and this list follows.",'
                  f'"All 30 NBA teams. On top the "&COUNTIF({_down(state, TEAMS)},"<2")&" teams you "&IF(DraftMost=1,"don\'t have yet","may still take from")&", the best player left first.")',
                  "All 30 NBA teams, the best player left first. Type names on the sheet Draft, and this list follows."),
           (f'="Green: one of the {BEST} best players left.  Orange, at the end: "&IF(DraftMost=1,"the teams you already have.","the teams with "&DraftMost&" of your players.  Orange letters: you have a player there and may take more.")&{OWN_POINTS}',
            f"Green: one of the {BEST} best players left.  Orange, at the end: the teams you already have."))
    _bar(page, team, gone, "NBA TEAM")
    _bar(page, best, best + 5, (f'="THE THREE BEST PLAYERS LEFT, WITH "&IF(DraftKind>3,"FPTS, MISSED GAMES = 0","FPTS PER GAME")', "THE THREE BEST PLAYERS LEFT, WITH FPTS PER GAME"))
    _heads(page, team, ["Team", "Name", "You have", "Taken by others", "Best left", "FPTS", "Second", "FPTS", "Third", "FPTS"], (name, have, best, best + 2, best + 4))
    for k in range(3):
        c, place = best + 2 * k + 1, f"${xl_rowcol_to_cell(FIRST, places + k)}"
        page.mark((FIRST, c, FIRST + TEAMS - 1, c), f"=AND(ISNUMBER({place}),{place}<={_cell(FIRST, green)})", True)
    area, now, after = (FIRST, team, FIRST + TEAMS - 1, best + 5), *(f"${xl_rowcol_to_cell(FIRST + i, state)}" for i in range(2))
    page.rule(area, f"={now}=2", bg_color=AMBER[0], font_color=AMBER[1])
    page.rule(area, f"=AND({now}=1,{after}=2)", font_color=AMBER[1], bottom=1, bottom_color=NAVY)
    page.rule(area, f"={now}=1", font_color=AMBER[1])
    page.rule(area, f"=AND({now}=0,{after}=2)", bottom=1, bottom_color=NAVY)


def positions(page: Page) -> None:
    wide = 6                                                        # columns of one position, with the gap behind it
    hidden = _begin(page, [1.5, *[5.5, 22, 6.5, 7.5, 8, 2] * 3][:-1], PER_POSITION + 1, 6)
    _lines(page, (f'="The best players left at each position. "&IF(DraftEntered=0,"Type names on the sheet Draft, and these lists follow.","Orange: you already have a player from that team.")',
                  "The best players left at each position. Type names on the sheet Draft, and these lists follow."),
           (f'="""To the next"": how much weaker the next player "&IF(DraftMost=1,"from a new team","whose team you may still take")&" is.  Red, from {STEP:.0%} on: the position gets thin."&{RANKED_BY}',
            f'"To the next": how much weaker the next player from a new team is.  Red, from {STEP:.0%} on: the position gets thin.'))
    for p, title in enumerate(POSITIONS):
        rank, player, team, points, step = range(1 + wide * p, wide * p + wide)
        place_at, next_at = hidden + 2 * p, hidden + 2 * p + 1      # the place in the ranking, and that of the next one
        _bar(page, rank, step, (f'="{title}: you have "&INDEX(DraftHave,{p + 1})&" of "&INDEX(DraftPlaces,{p + 1})', f"{title}: you have 0 of {(3, 3, 1)[p]}"))
        _heads(page, rank, ["Rank", "Player", "Team", "FPTS", "To the next"], (player,))
        for i in range(PER_POSITION):
            r = FIRST + i
            place, after = _cell(r, place_at), _cell(r, next_at)
            page.write(r, place_at, (_next(_cell(r - 1, place_at) if i else "0", DraftPos=p + 1, DraftLeft=1), ""))
            page.write(r, next_at, (f'=IF({place}="","",IF(INDEX(DraftFree,{place})<>1,"",{_next(place, DraftPos=p + 1, DraftFree=1)[1:]}))', ""))
            for c, formula, look in ((rank, place, {"font_color": NOTE}), (player, _player("player", place), {"align": "left", "bold": True}), (team, _player("team", place), {}),
                                     (points, f"INDEX(DraftScore,{place})", {"num_format": "0.0", "bold": True}),
                                     (step, f'IF({after}="","",ROUND(INDEX(DraftScore,{place})-INDEX(DraftScore,{after}),6))', {"num_format": "0.0"})):
                page.write(r, c, (f'=IF({place}="","",{formula})', ""), page.fmt(**band(i), **{"align": "center", **look}))
        _orange(page, team, PER_POSITION, place_at)
        big, own = xl_rowcol_to_cell(FIRST, step), xl_rowcol_to_cell(FIRST, points)
        page.mark((FIRST, step, FIRST + PER_POSITION - 1, step), f"=AND(ISNUMBER({big}),{big}>=ROUND({STEP}*{own},6))", False)
    page.write(FIRST + PER_POSITION, 1, "One position per player, from the NBA data. ESPN may list more: check there.", page.note)


def history(page: Page) -> None:
    rank, player, position, team, first, total = 1, 2, 3, 4, 6, 15
    hidden = _begin(page, [1.5, 5.5, 23, 5, 6.5, 2, *[9] * (2 * SEASONS), 2, 14], LISTED, 23 + ACTIVE)
    # Of each row of the sheet: the place in the ranking, the team's games this season, and of the four seasons the rows in
    # PlayerSeasons, the games, and the FPTS that can be green. Then the seasons, the games of each team this season, and the
    # search for all players.
    place_at, full_at, row_at, games_at, best_at, about, team_games, found = (hidden + c for c in (0, 1, 2, 6, 10, 15, 20, 22))
    season, most, start, end, tidy = (FIRST + i for i in range(5))
    points, over = _cell(FIRST + 5, about), _cell(FIRST + 6, about)
    regular = '(PlayerSeasons[season_type]="REG")'

    def of(column: str, k: int) -> str:
        """The rows of PlayerSeasons with the regular season k."""
        return f"INDEX(PlayerSeasons[{column}],{_cell(start, about + k)}):INDEX(PlayerSeasons[{column}],{_cell(end, about + k)})"
    columns = next(q.columns for q in page.book.queries if q.name == "PlayerSeasons")
    page.write(FIRST + 5, about, ("=MATCH(ScoringKey,PlayerSeasons[#Headers],0)", columns.index(f"fp_{page.book.scoring[0]}_pg") + 1))
    for k in range(SEASONS):
        c, year = about + k, _cell(season, about + k)
        page.write(season, c, (f"={_cell(season, about)}-{k}" if k else f"=SUMPRODUCT(MAX({regular}*PlayerSeasons[season]))", -k))
        page.write(most, c, (f'=_xlfn.MAXIFS(TeamSeasons[games],TeamSeasons[season],{year},TeamSeasons[season_type],"REG",TeamSeasons[team],"<>LEAGUE")', 0))
        page.write(start, c, (f"=IFERROR(MATCH(1,INDEX((PlayerSeasons[season]={year})*{regular},0),0),1)", 1))
        page.write(end, c, (f'={_cell(start, c)}-1+MAX(1,COUNTIFS(PlayerSeasons[season],{year},PlayerSeasons[season_type],"REG"))', 1))
        # As published, the regular season of a year stands together, and of each player the row for all teams comes first.
        # Then a look at the numbers of the players is enough. When a person has sorted the table, every row counts.
        whole, ids, above = (f"INDEX(PlayerSeasons[{column}],{_cell(start, c)}+{1 - up}):INDEX(PlayerSeasons[{column}],{_cell(end, c)}-{up})"
                             for column, up in (("is_total", 0), ("player_id", 0), ("player_id", 1)))
        page.write(tidy, c, (f'=IFERROR(AND(COUNTIFS({of("season", k)},{year},{of("season_type", k)},"REG")={_cell(end, c)}-{_cell(start, c)}+1,INDEX(PlayerSeasons[is_total],{_cell(start, c)})=1,'
                             f"SUMPRODUCT(({whole}<>1)*({ids}<>{above}))=0),FALSE)", False))
    page.write(FIRST + 6, about, (f'=IF(COUNTIFS(Schedule[season],{_cell(season, about)},Schedule[season_type],"REG",Schedule[final],0)=0,1,0)', 1))
    for t in range(TEAMS):
        page.write(FIRST + t, team_games, (f'=IF({over}=1,{_cell(most, about)},SUMIFS(TeamSeasons[games],TeamSeasons[season],{_cell(season, about)},TeamSeasons[season_type],"REG",TeamSeasons[team_id],INDEX(Teams[team_id],{t + 1})))', 0))
    # Side by side for every player of FantasyPlayers: the rows in PlayerSeasons. 0: no game in that season, and -1 in the
    # oldest one: no game in it, but in one before. These are most of the cells of the sheet, so there is no cell for the
    # number of the player and the formulas name it as seldom as they can: the file gets smaller
    for k in range(SEASONS):
        at = about + k
        for i in range(ACTIVE):
            number = f'INDEX(FantasyPlayers[player_id],{i + 1})&""'
            row = (f'IF({_cell(tidy, at)},{_cell(start, at)}-1+MATCH({number},{of("player_id", k)},0),'
                   f'MATCH(1,INDEX((PlayerSeasons[player_id]={number})*(PlayerSeasons[season]={_cell(season, at)})*{regular}*(PlayerSeasons[is_total]=1),0),0))')
            if k == SEASONS - 1:
                row = f'IFERROR({row},-MIN(1,COUNTIFS(PlayerSeasons[player_id],{number},PlayerSeasons[season],"<"&{_cell(season, at)},PlayerSeasons[season_type],"REG")))'
            page.write(FIRST + k, found + i, (f"=IFERROR({row},0)", 0))

    def ever(k: int) -> str:
        return xl_range_abs(FIRST + k, found, FIRST + k, found + ACTIVE - 1)
    _lines(page, (f'="The best players left: how good and how often on the court in four seasons, the newest first."&IF(DraftEntered=0,"  Type names on the sheet Draft, and this list follows.","")',
                  "The best players left: how good and how often on the court in four seasons, the newest first.  Type names on the sheet Draft, and this list follows."),
           (f'="Red: played in under {SELDOM:.0%} of the games.  Green: the best season with at least {ENOUGH:.0%} of the games.  Orange: you already have a player from that team.  Regular season only."&{OWN_POINTS}',
            f"Red: played in under {SELDOM:.0%} of the games.  Green: the best season with at least {ENOUGH:.0%} of the games.  Orange: you already have a player from that team.  Regular season only."))
    _bar(page, rank, team, "PLAYER")
    _heads(page, rank, ["Rank", "Player", "Pos", "Team"], (player,))
    for k in range(SEASONS):
        year = _cell(season, about + k)
        _bar(page, first + 2 * k, first + 2 * k + 1, (f'=IF(DraftReady,{year}-1&"-"&RIGHT({year},2),"")', ""))
        _heads(page, first + 2 * k, ["FPTS per game", "Games played"])
    _bar(page, total, total, "ALL FOUR")
    _heads(page, total, ["Games played"])
    for i in range(LISTED):
        r = FIRST + i
        place, full = _cell(r, place_at), _cell(r, full_at)
        row = f"INDEX(DraftRow,{place})"
        page.write(r, place_at, (_next(_cell(r - 1, place_at) if i else "0", DraftLeft=1), ""))
        page.write(r, full_at, (f'=IF({place}="",0,IF(INDEX(DraftTeamNo,{place})=0,0,INDEX({_down(team_games, TEAMS)},INDEX(DraftTeamNo,{place}))))', 0))

        def put(col: int, formula: str, **look) -> None:
            page.write(r, col, (f'=IF({place}="","",{formula})', ""), page.fmt(**band(i), **{"align": "center", **look}))
        put(rank, place, font_color=NOTE)
        put(player, _player("player", place), align="left", bold=True)
        put(position, f'{_player("position", place)}&""')
        put(team, _player("team", place))
        for k in range(SEASONS):
            at, games = _cell(r, row_at + k), _cell(r, games_at + k)
            page.write(r, row_at + k, (f'=IF({place}="",0,INDEX({ever(k)},{row}))', 0))
            # No game: 0 after the first season of the player in the data, nothing before it
            older = xl_range_abs(r, row_at + k, r, row_at + SEASONS - 1)
            page.write(r, games_at + k, (f'=IF({place}="","",IF({at}>0,INDEX(PlayerSeasons[games],{at}),IF(COUNTIF({older},"<>0")>0,0,"")))', ""))
            score, played = f"INDEX(PlayerSeasons[#Data],{at},{points})", full if k == 0 else _cell(most, about + k)
            put(first + 2 * k, f'IF({at}<=0,"{NONE}",IF({score}="","{NONE}",{score}))', num_format="0.0", bold=True)
            put(first + 2 * k + 1, f'IF({games}="","{NONE}",IF({played}=0,1,MIN(1,{games}/{played})))', num_format="0%")
            shown, share = _cell(r, first + 2 * k), _cell(r, first + 2 * k + 1)
            page.write(r, best_at + k, (f'=IF(AND(ISNUMBER({shown}),ISNUMBER({share})),IF({share}>={ENOUGH},{shown},""),"")', ""))
        games = xl_range_abs(r, games_at, r, games_at + SEASONS - 1)
        possible = f"IF({_cell(r, games_at)}=\"\",0,{full})+SUMPRODUCT(ISNUMBER({xl_range_abs(r, games_at + 1, r, games_at + SEASONS - 1)})*{xl_range_abs(most, about + 1, most, about + SEASONS - 1)})"
        put(total, f'IFERROR(MIN(1,SUM({games})/({possible})),"{NONE}")', num_format="0%", bold=True)
    last = FIRST + LISTED - 1
    _orange(page, team, LISTED, place_at)
    seasons = ":".join(f"${xl_rowcol_to_cell(FIRST, best_at + k)}" for k in (0, SEASONS - 1))
    for k in range(SEASONS):
        score, share = f"${xl_rowcol_to_cell(FIRST, best_at + k)}", xl_rowcol_to_cell(FIRST, first + 2 * k + 1)
        page.mark((FIRST, first + 2 * k, last, first + 2 * k), f"=AND(ISNUMBER({score}),COUNT({seasons})>1,{score}=MAX({seasons}))", True)
        page.mark((FIRST, first + 2 * k + 1, last, first + 2 * k + 1), f"=AND(ISNUMBER({share}),{share}<{SELDOM})", False)


def nights(page: Page) -> None:
    number, player, position, team, points, total = 1, 2, 3, 4, 5, 23
    top, bottom = FIRST + 1, FIRST + 1 + MINE                       # the heads take two rows here
    hidden = _begin(page, [1.5, 4, 22, 5, 6.5, 7.5, 2, *[5.2] * 7, 1.2, *[5.2] * 7, 2, 8], MINE + 1, 2 + DAYS, top)
    # The cell of Draft that a row stands for, and its row in FantasyPlayers. Beside the headings: the places that count,
    # all but the bench, and the days. The colors need the places in a cell: Excel takes no INDEX(...):INDEX(...) there
    cell_at, row_at, day_at = hidden, hidden + 1, hidden + 2
    places = _cell(HEAD, cell_at)
    page.write(HEAD, cell_at, ("=SUM(INDEX(DraftPlaces,1):INDEX(DraftPlaces,4))", 10))

    def day(d: int) -> str:
        return _cell(HEAD, day_at + d)

    def at(d: int) -> int:
        return 7 + d + d // 7
    ready, pick = "AND(DraftReady,FanReady)", "DraftDayPick"
    valid = f"IF(ISNUMBER({pick}),AND({pick}>=1,{pick}<2900000),FALSE)"
    page.write(BAR, day_at, (f'=IF({ready},IF({valid},INT({pick}),IF(TODAY()>FanSeasonEnd,FanSeasonEnd-7,MAX(TODAY(),FanSeasonStart))),"")', ""))
    any_day = _cell(BAR, day_at)
    for d in range(DAYS):
        page.write(HEAD, day_at + d, (f'=IF({any_day}="","",{any_day}-MOD({any_day}-2,7)+{d})', ""))      # day 2 of Excel was a Monday
        for i, form in enumerate(("ddd", "d")):
            page.write(HEAD + i, at(d), (f'=IF({day(d)}="","",TEXT({day(d)},"{form}"))', ""), page.fmt(bg_color=BLUE, font_color="white", bold=True, align="center"))
    page.write(2, at(7), "First week: any day of it", page.fmt(bold=True), at(13))
    page.name(pick, 3, at(7))
    page.write(3, at(7), page.book.picks.get(pick, ""), page.fmt(bg_color=INPUT, border=1, border_color=INPUT_EDGE, bold=True, align="center", num_format="ddd, mmm d, yyyy"), at(10))
    page.ws.data_validation(3, at(7), 3, at(7), {"validate": "date", "criteria": ">=", "value": 36526, "error_title": "Not a date", "error_message": "Type a date, or clear the cell for the week of today."})
    _lines(page, ('=IF(COUNTIF(DraftMineRow,">0")=0,"Type your picks on the sheet Draft. They appear here with their game nights.","Do my players play on different nights, so that nobody sits on the bench?")',
                  "Type your picks on the sheet Draft. They appear here with their game nights."),
           (f'="Green: "&ROUNDUP(7*{places}/10,0)&" or more play.  Red: more than "&{places}&" play, but only "&{places}&IF({places}=1," counts."," count.")&{RANKED_BY}',
            "Green: 7 or more play.  Red: more than 10 play, but only 10 count."),
           f'IF(NOT(FanReady),"No games in the schedule yet.",DraftNote&IF(DraftNote="","","  ")&IF(AND(TRIM({pick})<>"",NOT({valid})),"First week: not a date. The week of today counts.  ","")&IF({valid},IF(OR({day(DAYS - 1)}<FanSeasonStart,{day(0)}>FanSeasonEnd),'
           '"No games in these two weeks. The season runs from "&TEXT(FanSeasonStart,"mmm d")&" to "&TEXT(FanSeasonEnd,"mmm d")&".",""),'
           'IF(TODAY()>FanSeasonEnd,"The season is over: these are its last two weeks.",IF(TODAY()<FanSeasonStart,"The season starts on "&TEXT(FanSeasonStart,"mmm d")&": these are its first two weeks.",""))))')
    _bar(page, number, points, "MY TEAM")
    _heads(page, number, ["No.", "Player", "Pos", "Team", "FPTS"], (player,), below=1)
    for week in range(2):
        _bar(page, at(7 * week), at(7 * week + 6), (f'=IF({day(7 * week)}="","","WEEK OF "&UPPER(TEXT({day(7 * week)},"mmm d")))', ""))
    _bar(page, total, total, "GAMES")
    _heads(page, total, ["2 weeks"], below=1)
    for i in range(MINE):
        r, end = top + i, "table" if i == MINE - 1 else ""
        before, cell, row = _cell(r - 1, cell_at) if i else "0", _cell(r, cell_at), _cell(r, row_at)
        page.write(r, cell_at, (f'=IF({before}="","",IFERROR({before}+MATCH(1,INDEX(1*(INDEX(DraftMineRow,{before}+1):INDEX(DraftMineRow,{MINE})>0),0),0),""))', ""))
        page.write(r, row_at, (f'=IF({cell}="","",INDEX(DraftMineRow,{cell}))', ""))

        def put(col: int, formula: str, **look) -> None:
            page.write(r, col, (f'=IF({row}="","",{formula})', ""), page.fmt(**band(i, end), **{"align": "center", **look}))
        put(number, str(i + 1), font_color=NOTE)
        put(player, f"INDEX(FantasyPlayers[player],{row})", align="left", bold=True)
        for c, column in ((position, "position"), (team, "team")):
            put(c, f'IF(INDEX(FantasyPlayers[{column}],{row})="","{NONE}",INDEX(FantasyPlayers[{column}],{row}))')
        put(points, f'IF(INDEX({MY.down(3)},{cell})="","{NONE}",INDEX({MY.down(3)},{cell}))', num_format="0.0")
        club = f"INDEX(FantasyPlayers[team_id],{row})"
        for d in range(DAYS):
            games = "+".join(f'COUNTIFS(Schedule[game_date],{day(d)},Schedule[{side}_team_id],{club},Schedule[season_type],"REG")' for side in ("home", "away"))
            put(at(d), f'IF({club}="","",IF({games}>0,"●",""))', font_color=BLUE)
        put(total, f'COUNTIF({xl_range_abs(r, at(0), r, at(DAYS - 1))},"●")', bold=True)
    look, someone = {"bold": True}, f'{_cell(top, row_at)}=""'
    page.write(bottom, number, (f'="Players with a game ("&{places}&IF({places}=1," place)"," places)")', "Players with a game (10 places)"), page.fmt(**look), points)
    for d in range(DAYS):
        page.write(bottom, at(d), (f'=IF({someone},"",COUNTIF({_down(at(d), MINE, top)},"●"))', ""), page.fmt(**look, align="center"))
    page.write(bottom, total, (f'=IF({someone},"",SUM({_down(total, MINE, top)}))', ""), page.fmt(**look, align="center"))
    for first in (at(0), at(7)):
        area, count = (bottom, first, bottom, first + 6), xl_rowcol_to_cell(bottom, first)
        page.mark(area, f"=AND(ISNUMBER({count}),{count}>{places})", False)
        page.mark(area, f"=AND(ISNUMBER({count}),{count}>0,10*{count}>=7*{places})", True)


SHEETS = (
    Sheet("Draft Teams", "For the draft: all 30 NBA teams with their three best players left. The teams you don't have yet come first.", teams, tab=RED_TAB),
    Sheet("Draft Positions", "For the draft: the best guards, forwards and centers left, and how much weaker the next one is.", positions, tab=RED_TAB),
    Sheet("Draft History", "For the draft: the best players left with their fantasy points and games in four seasons.", history, tab=RED_TAB),
    Sheet("Draft Nights", "For the draft: on which nights your players have a game, over two weeks.", nights),
)
