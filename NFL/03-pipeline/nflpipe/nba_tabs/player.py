"""``NBA Player``: one player's form, what the next opponent allows to his position, his seasons and his latest games."""

from __future__ import annotations

from itertools import product

from ..one_screens import CODES, GAME_CELLS, KICKOFF, POSITIONS, ROUNDS, TEAMS as TEAM_LABELS, lit
from .shared import EARLY, FEW, GREY, GROUP, LINE, TYPE_A_NAME, WARNING, Column, Page, Tab, band, cell, number, span

# What a column shows: label, the column of PlayerGames that it adds up, one to add to it, how often the first counts, then for a
# ratio one or two columns to divide by (else: per game) and a factor, and whether less is better.
_NONE = ("",)


def _sum(label: str, a: str, b: str = "", weight: int = 1, less: bool = False) -> tuple:
    return label, a, b, weight, "", "", 1, less


def _ratio(label: str, a: str, d1: str, d2: str = "", factor: int = 1) -> tuple:
    return label, a, "", 1, d1, d2, factor, False


_FUMBLES, _POINTS = _sum("Fum. lost", "fumbles_lost_total", less=True), _sum("FPTS", "fantasy_points")
_RUN = [_sum("Carries", "carries"), _sum("Rush yds", "rushing_yards"), _sum("Rush TD", "rushing_tds")]
_CATCH = [_sum("Targets", "targets"), _sum("Catches", "receptions"), _sum("Rec yds", "receiving_yards"), _sum("Rec TD", "receiving_tds")]
_BOTH = [_sum("Touches", "carries", "receptions"), _sum("Yards", "rushing_yards", "receiving_yards"), _sum("TD", "rushing_tds", "receiving_tds"), _FUMBLES]
_CATCH_SHARE, _PER_CARRY = _ratio("Catch%", "receptions", "targets", factor=100), _ratio("Yds/carry", "rushing_yards", "carries")
COLUMNS = {
    "QB": [_sum("Comp.", "completions"), _sum("Attempts", "attempts"), _sum("Pass yds", "passing_yards"), _sum("Pass TD", "passing_tds"), _sum("INT", "passing_interceptions", less=True), *_RUN,
           _sum("Yards", "passing_yards", "rushing_yards"), _sum("TD", "passing_tds", "rushing_tds"), _FUMBLES,
           _ratio("Comp%", "completions", "attempts", factor=100), _ratio("Yds/att", "passing_yards", "attempts"), _PER_CARRY, _POINTS],
    "RB": [*_RUN, *_CATCH, *_BOTH, _PER_CARRY, _CATCH_SHARE, _ratio("Yds/catch", "receiving_yards", "receptions"), _POINTS],
    "WR": [*_CATCH, *_RUN, *_BOTH, _CATCH_SHARE, _ratio("Yds/catch", "receiving_yards", "receptions"), _ratio("Yds/target", "receiving_yards", "targets"), _POINTS],
    "K": [_sum("FG made", "fg_made"), _sum("FG tried", "fg_made", "fg_missed"), _sum("FG missed", "fg_missed", less=True), _sum("XP made", "pat_made"), _sum("XP tried", "pat_made", "pat_missed"),
          _sum("XP missed", "pat_missed", less=True), _NONE, _NONE, _sum("Points", "fg_made", "pat_made", weight=3), _NONE, _NONE,
          _ratio("FG%", "fg_made", "fg_made", "fg_missed", 100), _ratio("XP%", "pat_made", "pat_made", "pat_missed", 100), _NONE, _POINTS],
    "DST": [_sum("Sacks", "dst_sacks"), _sum("INT", "dst_interceptions"), _sum("Fum. rec.", "dst_fumble_recoveries"), _sum("Takeaways", "dst_interceptions", "dst_fumble_recoveries"),
            _sum("Pts allow.", "dst_points_allowed", less=True), _sum("Yds allow.", "dst_yards_allowed", less=True), *[_NONE] * 8, _POINTS],
}
COLUMNS["TE"] = COLUMNS["WR"]
ORDER = [*CODES, "DST"]
PLURALS = [plural.lower() for _, plural, _ in POSITIONS] + ["D/STs"]
WORDS = [word[0].upper() + word[1:] for *_, word in POSITIONS] + ["Defense and special teams"]
WIDE = len(COLUMNS["QB"])
SHORT, LONG = 5, 9                                       # days since the last game: at most, at least
SPLITS = [("all", "Season, all games"), ("last5", "Last 5"), ("last3", "Last 3"), ("Home", "Home"), ("Away", "Away"),
          ("short", f"Short week ({SHORT} days or fewer)"), ("long", f"After a bye or {LONG}+ days")]

KEEP = 22                                                # more games than anyone played in a season (21), and more than are shown
SHOWN, SEASONS = 20, 10
LESS_ROW = 2                                             # hidden: TRUE where less is better
FIRST = 3                                                # the first statistic's column
LAST = FIRST + WIDE - 1
STATS = range(WIDE)
DIVIDERS = {FIRST, FIRST + 8, FIRST + 11, FIRST + 14}
FORM = 7
OPPONENT = FORM + len(SPLITS) + 4
SEASON = OPPONENT + 7
REACH = SEASON + SEASONS + 3
GAMES = REACH + 3


def write(page: Page) -> None:
    page.title("Player", LAST)
    page.active = "C4"
    page.set_column(0, 0, hidden=True)
    page.set_column(1, 1, 30)
    page.set_column(2, 2, 8.2)
    page.set_column(FIRST, LAST, 9.8)
    page.set_row(LESS_ROW, hidden=True)
    page.freeze_panes(6, 2)
    bold = page.fmt(bold=True)
    page.write(3, 1, "Player", bold)
    page.pick("nby_player", 3, 2, "Josh Allen", "=nba_players", TYPE_A_NAME, last=5)
    stats = _choice(page)
    games = _games_of(page, stats)
    page.write(3, 7, _who(), bold)
    page.write(4, 7, _next())
    page.message(5, 1, f'IF(nby_n=0,IF(nby_player="","Pick a player.","This name is not in the list."),IF(nby_gs<{FEW},"Few games in "&nby_s&": "&nby_gs&". The averages say little yet.",""))')
    for j in STATS:
        page.write(LESS_ROW, FIRST + j, f"={stats['less'].at(3 + j)}")

    _form(page, stats, games)
    _opponent(page, stats)
    _seasons(page, stats)
    _reach(page, stats, games)
    _games(page, stats, games)


# ---------------------------------------------------------------- the choice and the hidden sheet
def _day(d: str, year: bool = True) -> str:
    """"Dec 20, 2026"."""
    return f'MID("JanFebMarAprMayJunJulAugSepOctNovDec",MONTH({d})*3-2,3)&" "&DAY({d})' + (f'&", "&YEAR({d})' if year else "")


def _choice(page: Page) -> dict[str, Column]:
    """The player, his season and his position with its columns."""
    value, column = page.value, page.column
    page.typed("nby_typed", "nby_player")
    value("nby_n", "=IF(has_data,IFERROR(MATCH(nby_typed,nba_players,0),0),0)", "The player: place in the list of all players (0 = not there)")
    value("nby_ok", "=nby_n>0", "There is a player to show")
    value("nby_f", "=IF(nby_ok,INDEX(nba_first,nby_n),1)", "First row in PlayerGames: the latest game")
    value("nby_l", "=IF(nby_ok,INDEX(nba_last,nby_n),1)", "Last row")
    value("nby_games", "=IF(nby_ok,nby_l-nby_f+1,0)", "All games since 2017")
    value("nby_s", "=IF(nby_ok,INDEX(nba_season,nby_n),0)", "Latest season, which the tab shows")
    value("nby_gs", f"=IF(nby_ok,COUNTIF({_rows('season')},nby_s),0)", "Games in it, with the playoffs")
    value("nby_team", '=IF(nby_ok,INDEX(nba_team,nby_n),"")', "Latest team")
    value("nby_tn", "=IF(nby_ok,MATCH(nby_team,t_code,0),1)", "Its number in the list of teams")
    value("nby_position", '=IF(nby_ok,INDEX(nba_position,nby_n),"")', "Position")
    order = column("Positions", ORDER)
    value("nby_g", f"=IF(nby_ok,MATCH(nby_position,{order.area},0),1)", "Its number")
    value("nby_next", "=IF(AND(nby_ok,nby_s=g_cur,nba_coming>0),INDEX(t_next,nby_tn),0)", "Next game of the team: row in Upcoming (0 = none known)")
    value("nby_opp", '=IF(nby_next=0,"",IF(INDEX(Upcoming[home],nby_next)=nby_team,INDEX(Upcoming[away],nby_next),INDEX(Upcoming[home],nby_next)))', "Next opponent")

    every = [((*c, *[""] * 7) if c == _NONE else c) for p in ORDER for c in COLUMNS[p]]
    parts = ("label", "a", "b", "weight", "d1", "d2", "factor", "less")
    all_of = {part: column(f"All positions: {part}", [None if c[i] == "" else c[i] for c in every]) for i, part in enumerate(parts)}
    now = {part: column(f"This position: {part}", [f'={all_of[part].pick(f"(nby_g-1)*{WIDE}+{j + 1}")}' + ('&""' if part in ("label", "a", "b", "d1", "d2") else "") for j in STATS],
                        "nby_stats" if part == "label" else None) for part in parts}
    for part in ("a", "b", "d1", "d2"):
        name = now[part].letter
        now[part + "_game"] = column(f"{part}: column of PlayerGames", [f'=IF({name}{{r}}="",0,MATCH({name}{{r}},PlayerGames[[#Headers],[season]:[built_utc]],0))' for _ in STATS])
        now[part + "_rank"] = column(f"{part}: column of DefenseRanks", [f'=IF({name}{{r}}="",0,IFERROR(MATCH({name}{{r}},DefenseRanks[[#Headers],[season]:[built_utc]],0),-1))' for _ in STATS])
    return now


def _rows(column: str) -> str:
    return span(column, "nby_f", "nby_l")


def _terms(stats: dict[str, Column], j: int, get) -> tuple[str, str, str]:
    """What to add up for statistic j, what to divide by, and whether it is a ratio. ``get(column)`` reads a column by its number."""
    at = lambda part: stats[part].at(3 + j)
    two = lambda x, y, weight="": f'{weight}{get(f"MAX(1,{at(x)})")}+IF({at(y)}=0,0,{get(f"MAX(1,{at(y)})")})'
    return two("a_game", "b_game", at("weight") + "*"), two("d1_game", "d2_game"), f"{at('d1_game')}>0"


def _games_of(page: Page, stats: dict[str, Column]) -> dict[str, Column]:
    """The latest games, one per row: what each is, which rows of the first table count it, and what to add up for each statistic."""
    column, out = page.column, {}
    n = range(1, KEEP + 1)
    place = column("Latest games", list(n))
    i = f"${place.letter}{{r}}"
    row = out["row"] = column("Row in PlayerGames", [f'=IF({i}>nby_games,"",nby_f+{i}-1)' for _ in n])
    x = f"${row.letter}{{r}}"
    there = lambda text, other='""': f"=IF({x}=\"\",{other},{text})"
    game = lambda c: f"INDEX(PlayerGames[{c}],{x})"
    for key in ("season", "week", "team", "opponent", "venue", "season_type"):
        out[key] = column(key, [there(game(key)) for _ in n])
    own = lambda key: f"${out[key].letter}{{r}}"
    of_team = lambda c: f"INDEX(TeamGames[{c}],INDEX(t_first,MATCH({own('team')},t_code,0))):INDEX(TeamGames[{c}],INDEX(t_first,MATCH({own('team')},t_code,0))+INDEX(t_games,MATCH({own('team')},t_code,0))-1)"
    # The games of a team stand newest first, so the later ones say where this one is
    tg = out["team_row"] = column("Row in TeamGames", [there(f"INDEX(t_first,MATCH({own('team')},t_code,0))+COUNTIF({of_team('season')},\">\"&{own('season')})"
                                                              f"+COUNTIFS({of_team('season')},{own('season')},{of_team('week')},\">\"&{own('week')})") for _ in n])
    y = f"${tg.letter}{{r}}"
    out["result"] = column("Result", [there(f'INDEX(TeamGames[result],{y})&""') for _ in n])
    out["day"] = column("Day", [there(f"INDEX(TeamGames[gameday],{y})") for _ in n])
    out["round"] = column("Round", [there(f"INDEX(TeamGames[game_type],{y})") for _ in n])
    rest = column("Days since the team's last game; 0: its first one", [there(f"IF(COUNTIFS({of_team('season')},{own('season')},{of_team('week')},\"<\"&{own('week')})=0,0,INDEX(TeamGames[rest_days],{y}))") for _ in n])
    d, season = f"${rest.letter}{{r}}", f"{own('season')}=nby_s"
    tests = {"all": season, "last5": f"{i}<=5", "last3": f"{i}<=3", "Home": f'{season},{own("venue")}="Home"', "Away": f'{season},{own("venue")}="Away"',
             "short": f"{season},{d}>0,{d}<={SHORT}", "long": f"{season},{d}>={LONG}"}
    for split, label in SPLITS:
        out["in " + split] = column(f"Counts for: {label}", [there(f"IF(AND({tests[split]}),1,0)", "0") for _ in n])
    for j in STATS:
        top, bottom, ratio = _terms(stats, j, lambda c: f"INDEX({GAME_CELLS},{x},{c})")
        known = f"OR({x}=\"\",{stats['a_game'].at(3 + j)}=0)"
        a = out[f"top{j}"] = column(f"Statistic {j + 1}: to add up", [f'=IF({known},"",{top})' for _ in n])
        b = out[f"bottom{j}"] = column("Divide by", [f'=IF({known},"",IF({ratio},{bottom},1))' for _ in n])
        out[f"value{j}"] = column("Value in one game", [f'=IF({known},"",IF({b.letter}{{r}}=0,"",ROUND({stats["factor"].at(3 + j)}*{a.letter}{{r}}/{b.letter}{{r}},9)))' for _ in n])
    return out


# ---------------------------------------------------------------- what the tab says about the player
def _choose(number: str, words) -> str:
    return f"CHOOSE({number}," + ",".join(f'"{w}"' for w in words) + ")"


def _who() -> str:
    return (f'=IF(NOT(nby_ok),"",{_choose("nby_g", WORDS)}&IF(nby_s=g_cur,", ",", last team ")&INDEX(t_label,nby_tn)&". Latest game: "&nby_when&IF(nby_s=g_cur,".",". No games in "&g_cur&"."))')


def _next() -> str:
    up = lambda c: f"INDEX(Upcoming[{c}],nby_next)"
    return (f'=IF(NOT(nby_ok),"",IF(nby_next=0,IF(nby_s=g_cur,"No coming game in this copy.",""),"Next game: "&{up("kickoff")}&IF({up("gametime")}="",""," ET")'
            f'&IF({up("neutral")}=1," on a neutral field against ",IF({up("home")}=nby_team," against "," at "))&nby_opp&"."&IF({up("gameday")}="","",IF({up("gameday")}<TODAY()," The date has passed; the result is not in this copy.",""))))')


def _look(page: Page, i: int, c: int, end: str = "", **more) -> int:
    edge = {"left": 1, "left_color": LINE} if c in DIVIDERS else {}
    return page.fmt(**{**band(i, end), **edge, "align": "left" if c == 1 else "right", "num_format": "0_)" if c == 2 else number(), **more})


def _heading(page: Page, row: int, first: str, stats: dict[str, Column], second: str = "Games") -> None:
    page.heading(row, [first, second, *(f"={stats['label'].at(3 + j)}" for j in STATS)], align="right", dividers=DIVIDERS, centered=(2,) if second == "Result" else ())


def _marks(page: Page, where: tuple[int, int, int, int], base: int, games: bool = True) -> None:
    """Arrows from 10% above or below the row ``base``. With few games they stay grey: a color would say too much."""
    r1, c1, r2, c2 = where
    now, all_games, n = cell(r1, c1), cell(base, c1, row_abs=True), cell(r1, 2, col_abs=True)
    less = cell(LESS_ROW, c1, row_abs=True)
    up, down = f"{now}>=1.1*{all_games},{now}>{all_games}", f"{now}<=0.9*{all_games},{now}<{all_games}"
    known = f"ISNUMBER({now}),ISNUMBER({all_games})"
    for test, arrow in ((up, "▲"), (down, "▼")):
        page.rule(where, f"=AND({known},{n}<{FEW},{test})", font_color=GREY, italic=True, num_format=number(mark=arrow))
    page.few((r1, 2, r2, c2), f"=AND(ISNUMBER({cell(r1, 2)}),{n}<{FEW})")
    for (test, arrow), swapped in product(((up, "▲"), (down, "▼")), (False, True)):
        good = (arrow == "▲") != swapped
        page.mark(where, f"=AND({known},{less if swapped else f'NOT({less})'},{test})", good, number(mark=arrow))


def _form(page: Page, stats: dict[str, Column], games: dict[str, Column]) -> None:
    """The latest season: all games, then the latest ones, home and away, and by days of rest."""
    _heading(page, FORM, '=IF(nby_ok,nby_s&" season, per game","This season, per game")', stats)
    ends = {"all": "group", "last3": "group", "Away": "group", SPLITS[-1][0]: "table"}
    for i, (split, label) in enumerate(SPLITS):
        r, end, look = FORM + 1 + i, ends.get(split, ""), {"bg_color": GROUP, "bold": True} if i == 0 else {}
        flag, n = games["in " + split].area, cell(r, 2, col_abs=True)
        page.write(r, 1, label, _look(page, i, 1, end, **look))
        page.write(r, 2, f'=IF(nby_ok,SUM({flag}),"")', _look(page, i, 2, end, **look))
        for j in STATS:
            total = lambda part: f"SUMIFS({games[f'{part}{j}'].area},{flag},1)"
            page.write(r, FIRST + j, f'=IF(N({n})=0,"",IF({total("bottom")}=0,"",ROUND({stats["factor"].at(3 + j)}*{total("top")}/{total("bottom")},9)))', _look(page, i, FIRST + j, end, **look))
    base, last = FORM + 1, FORM + len(SPLITS)
    page.few((base, 2, base, LAST), f"=AND(ISNUMBER({cell(base, 2)}),{cell(base, 2, col_abs=True)}<{FEW})")
    _marks(page, (base + 1, FIRST, last, LAST), base)
    page.write(last + 1, 1, "▲ at least 10% above the season average.  ▼ at least 10% below.  Green is good, red is bad: fewer interceptions thrown, misses, lost fumbles and points or yards allowed are good.  "
                            f"Grey and slanted: fewer than {FEW} games.", page.note)
    page.write(last + 2, 1, f"Playoff games count here.  Last 5 and last 3 are the latest games, early in a season also from the one before.  A game after {SHORT + 1} to {LONG - 1} days is in neither of the two last rows.", page.note)
    page.write(last + 3, 1, "=" + EARLY, page.note)


def _opponent(page: Page, stats: dict[str, Column]) -> None:
    """What the next opponent allows to the player's position, next to all 32 teams."""
    row = OPPONENT
    _heading(page, row, f'=IF(nby_opp="","Next opponent","What "&nby_opp&" allows to "&{_choose("nby_g", PLURALS)})', stats)
    teams = range(1, len(TEAM_LABELS) + 1)
    at = page.column("Row in DefenseRanks: this position", [f'=IF(nby_opp="",0,IFERROR(MATCH(g_cur&"|all|"&INDEX(t_code,{i})&"|"&nby_position,DefenseRanks[key],0),0))' for i in teams])
    page.value("nby_on", '=IF(nby_opp="",1,MATCH(nby_opp,t_code,0))', "Next opponent: number in the list of teams")
    page.value("nby_or", f"={at.pick('nby_on')}", "Its row in DefenseRanks (0 = none)")
    page.value("nby_og", "=IF(nby_or=0,0,INDEX(DefenseRanks[games],nby_or))", "Its games in the regular season")
    x, cells = f"${at.letter}{{r}}", "DefenseRanks[[season]:[built_utc]]"
    for c, text in enumerate(("Allows per game", "League average", "Rank (1 = allows most)")):
        page.write(row + 1 + c, 1, text, _look(page, c, 1, ("", "group", "table")[c]))
        page.write(row + 1 + c, 2, '=IF(nby_og=0,"",nby_og)' if c == 0 else None, _look(page, c, 2, ("", "group", "table")[c]))
    for j in STATS:
        part = lambda p: stats[p + "_rank"].at(3 + j)

        def allowed(where: str, more: int) -> str:
            get = lambda p: f"INDEX({cells},{where},MAX(1,{part(p)})+{more})"
            if not more:                                 # the averages have four digits: added up as they are, equal teams would get different ranks
                average, n = get, f"INDEX(DefenseRanks[games],{where})"
                get = lambda p: f"ROUND({average(p)}*{n},0)"
            top = f"{stats['weight'].at(3 + j)}*{get('a')}+IF({part('b')}=0,0,{get('b')})"
            below = f"({get('d1')}+IF({part('d2')}=0,0,{get('d2')}))"
            per_game = f"ROUND({top},9)" if more else f"IF({part('b')}=0,ROUND({stats['weight'].at(3 + j)}*{average('a')},9),ROUND(({top})/{n},9))"
            return (f'IF(OR({where}=0,{part("a")}<1,MIN({part("b")},{part("d1")},{part("d2")})<0),"",IF({part("d1")}=0,{per_game},'
                    f'IF({below}=0,"",ROUND({stats["factor"].at(3 + j)}*({top})/{below},9))))')
        v = page.column(f"Statistic {j + 1}: allowed per game", [f"={allowed(x, 0)}" for _ in teams])
        c = FIRST + j
        page.write(row + 1, c, f"={v.pick('nby_on')}", _look(page, 0, c))
        page.write(row + 2, c, f"={allowed('nby_or', 1)}", _look(page, 1, c, "group"))
        page.write(row + 3, c, f'=IF({cell(row + 1, c)}="","",COUNTIF({v.area},">"&{cell(row + 1, c)})+1)', _look(page, 2, c, "table", num_format="0_)"))
    less = cell(LESS_ROW, FIRST, row_abs=True)
    page.few((row + 1, 2, row + 1, LAST), f"=AND(ISNUMBER({cell(row + 1, 2)}),nby_og<{FEW})")
    page.mark_ranks((row + 3, FIRST, row + 3, LAST), swap=less)
    page.write(row + 4, 1, "Regular season, all opposing players at the position together.  Green: among the 5 of 32 that allow the most.  Red: the 5 that allow the least.  Interceptions thrown: the other way round.", page.note)


def _seasons(page: Page, stats: dict[str, Column]) -> None:
    row = SEASON
    page.write(row - 1, 1, "Games counted below", page.fmt(bold=True))
    page.pick("nby_type", row - 1, 2, "Regular season", ["Regular season", "Playoffs"], "Pick one of the two.", last=4)
    page.value("nby_kind", '=IF(nby_type="Playoffs","POST","REG")', "Games of the season table")
    _heading(page, row, "Season by season, per game", stats)
    n = range(SEASONS)
    year = page.column("Season", [f'=IF(AND(has_data,g_cur-{i}>=g_first),g_cur-{i},"")' for i in n])
    s = f"${year.letter}{{r}}"
    where = f"{_rows('season')},{s},{_rows('season_type')},nby_kind"
    count = page.column("Games", [f'=IF(OR(NOT(nby_ok),{s}=""),0,COUNTIFS({where}))' for _ in n])
    g = f"${count.letter}{{r}}"
    # The rows of a season stand together, playoffs first
    top = page.column("Its first row", [f"=IF({g}=0,1,nby_f+COUNTIF({_rows('season')},\">\"&{s})+IF(nby_kind=\"POST\",0,COUNTIFS({_rows('season')},{s},{_rows('season_type')},\"POST\")))" for _ in n])
    t = f"${top.letter}{{r}}"
    team = page.column("Team", [f'=IF({g}=0,"",INDEX(PlayerGames[team],{t})&IF(COUNTIFS({where},{_rows("team")},INDEX(PlayerGames[team],{t}))<{g}," (2+ teams)",""))' for _ in n])
    for i in n:
        r, end = row + 1 + i, "group" if i == 0 else "table" if i == SEASONS - 1 else ""
        page.write(r, 1, f'={year.at(3 + i)}&IF({count.at(3 + i)}=0,"","  "&{team.at(3 + i)})', _look(page, i, 1, end))
        page.write(r, 2, f'=IF({count.at(3 + i)}=0,"",{count.at(3 + i)})', _look(page, i, 2, end))
    for j in STATS:
        block = lambda c: f"SUM(INDEX({GAME_CELLS},{t},{c}):INDEX({GAME_CELLS},{t}+{g}-1,{c}))"
        above, below, ratio = _terms(stats, j, block)
        a = page.column(f"Statistic {j + 1}: to add up", [f"=IF(OR({g}=0,{stats['a_game'].at(3 + j)}=0),0,{above})" for _ in n])
        b = page.column("Divide by", [f"=IF(OR({g}=0,{stats['a_game'].at(3 + j)}=0),0,IF({ratio},{below},{g}))" for _ in n])
        for i in n:
            end = "group" if i == 0 else "table" if i == SEASONS - 1 else ""
            page.write(row + 1 + i, FIRST + j, f'=IF({b.at(3 + i)}=0,"",ROUND({stats["factor"].at(3 + j)}*{a.at(3 + i)}/{b.at(3 + i)},9))', _look(page, i, FIRST + j, end))
    n_games = cell(row + 1, 2, col_abs=True)
    page.few((row + 1, 2, row + SEASONS, LAST), f"=AND(ISNUMBER({cell(row + 1, 2)}),{n_games}<{FEW})")
    page.write(row + SEASONS + 1, 1, f'="Grey and slanted: fewer than {FEW} games.  A season without a number: no games."&IF(nby_ok,IF(nby_position="DST",{lit("  " + KICKOFF.strip())},""),"")', page.note)


def _reach(page: Page, stats: dict[str, Column], games: dict[str, Column]) -> None:
    """How often the player reached a number: in the latest 5, 10 and 20 games, and in the season."""
    row = REACH
    page.heading(row, ["How often did the player reach", *[""] * 6, "Last 5", "", "Last 10", "", "Last 20", "", '=IF(nby_ok,nby_s&" season","Season")', "", *[""] * (LAST - 15)])
    line = band(0, "table")
    for c in range(1, LAST + 1):
        page.write(row + 1, c, {1: "Pick a statistic and a number:", 5: " or more"}.get(c), page.fmt(bold=c == 1, **line))
    page.pick("nby_stat", row + 1, 2, "Pass yds", "=nby_stats", "Pick a statistic from the list.", last=3)
    page.pick("nby_number", row + 1, 4, 250, message="Type a number, such as 20 or 7.5.")
    page.typed("nby_tstat", "nby_stat")
    page.value("nby_j", "=IFERROR(MATCH(nby_tstat,nby_stats,0),0)", "The statistic: its column")
    page.value("nby_can", "=AND(nby_ok,nby_j>0,ISNUMBER(nby_number))", "There is something to count")
    first, end = games["top0"], games[f"value{WIDE - 1}"]
    block = f"{first.at(3)}:${end.letter}${end.last}"
    # The columns of the block come in threes: to add up, divide by, value
    chosen = page.column("The statistic, game by game", [f'=IF(nby_can,INDEX({block},{i + 1},nby_j*3),"")' for i in range(KEEP)])
    share, count_look = page.fmt(align="center", num_format="0%", **line), page.fmt(align="center", bold=True, **line)
    for c, n in ((8, "MIN(5,nby_games)"), (10, "MIN(10,nby_games)"), (12, f"MIN({SHOWN},nby_games)"), (14, f"MIN({KEEP},nby_gs)")):
        rows = f"{chosen.at(3)}:INDEX({chosen.area},{n})"
        count = f'COUNTIF({rows},">="&nby_number)'
        page.write(row + 1, c, f'=IF(nby_can,{count}&" of "&{n},"")', count_look)
        page.write(row + 1, c + 1, f'=IF(nby_can,{count}/{n},"")', share)
        at = cell(row + 1, c, True, True)
        page.few((row + 1, c, row + 1, c + 1), f'=AND({at}<>"",nby_gs<{FEW})' if c == 14 else f'=AND({at}<>"",nby_games<{FEW})')
    page.write(row + 1, 16, f'=IF(NOT(nby_ok),"",IF(nby_j=0,"Pick a statistic of "&{_choose("nby_g", PLURALS)}&".",IF(nby_can,"","Type a number.")))', page.fmt(bold=True, font_color=WARNING, **line), last=LAST)


def _games(page: Page, stats: dict[str, Column], games: dict[str, Column]) -> None:
    row = GAMES
    _heading(page, row, f'="Latest games"&IF(nby_games>{SHOWN}," (the last {SHOWN})","")', stats, "Result")
    at = lambda key, i: games[key].at(3 + i)

    def when(i: int, short: bool = False) -> str:
        kind = at("round", i)
        text = "".join(f'IF({kind}="{code}","{name}",' for code, name in ROUNDS) + f'"week "&{at("week", i)}' + ")" * len(ROUNDS)
        return f'{at("season", i)}&" "&{text}&", "&{_day(at("day", i), False)}'
    page.value("nby_when", f'=IF(nby_games=0,"",{when(0)})', "The latest game")
    for i in range(SHOWN):
        r, end = row + 1 + i, "table" if i == SHOWN - 1 else "group" if i % 5 == 4 else ""
        there = f'{at("row", i)}=""'
        page.write(r, 1, f'=IF({there},"",{when(i)}&IF({at("venue", i)}="Home","  vs ",IF({at("venue", i)}="Away","  at ","  neutral, "))&{at("opponent", i)})', _look(page, i, 1, end))
        page.write(r, 2, f"={at('result', i)}", _look(page, i, 2, end, align="center", num_format="General"))
        for j in STATS:
            page.write(r, FIRST + j, f"={at(f'value{j}', i)}", _look(page, i, FIRST + j, end, num_format="0_)" if j < 11 else number()))
    where = (row + 1, 2, row + SHOWN, 2)
    for letter, good in (("W", True), ("L", False)):
        page.mark(where, f'={cell(row + 1, 2)}="{letter}"', good)
    page.write(row + SHOWN + 1, 1, "Newest first, across seasons, with the playoffs.  Games without a statistic of the player are not listed.  Fantasy points (FPTS) follow My Scoring.", page.note)


TAB = Tab("NBA Player", "nby", "one player: form, next opponent, seasons, games", write)
