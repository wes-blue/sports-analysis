"""``Props 12 Players``: up to 12 players, each with a statistic and a number, compared with their games; then one row in detail.

The hidden sheet has one line for each row of the list (``ROW``) and one column for each row with the statistic in every game of the
player (``values``). All counts and averages read these few cells and the player's own rows of PlayerGames, never the whole table, so
a new entry works out one row and the detail.
"""

from __future__ import annotations

from .. import palette, tab_names
from ..one_screens import BESIDE, CAREER, CODES, NUMBER, POSITIONS, STATS, STATS_OF, TEAMS as TEAM_LABELS
from .charts import Chart, Series
from .shared import (BLUE, EARLY, FEW, GREY, GROUP, LINE, NAVY, NOTE, TEAMS, TYPE_A_NAME, WARNING, Column, Page, Tab, area, band, cell, number, span)

ROWS, FIRST = 12, 5                                      # of the list
LAST = FIRST + ROWS - 1
CARD = LAST + 6                                          # the bar of the detail
GAMES, MEETINGS = 10, 10                                 # in the chart, and in the list of games against the opponent
ENOUGH = 8                                               # about half a season: from here on a percentage, an arrow and a color. Under FEW: grey
OFTEN, SELDOM = 0.6, 0.4
LONG = 3                                                 # games of his team without him, from which the tab says so; as on Props 1 Player
TOP = {"QB": 32, "RB": 64, "WR": 64, "TE": 32, "K": 32, "DST": 32}      # players in the NFL average: the best by fantasy points
PLURAL = {**{code: name.lower() for code, name, _ in POSITIONS}, "DST": "D/STs"}
SINGLE = {**{code: name for code, _, name in POSITIONS}, "DST": "D/ST"}
CODES6 = [*CODES, "DST"]
# What the sum of two columns gives, like P+R+A in the model: (label, column, column, positions)
SUMS = [("Pass + rush yards", "passing_yards", "rushing_yards", ("QB",)), ("Rush + rec yards", "rushing_yards", "receiving_yards", ("RB", "WR", "TE")),
        ("Rush + rec touchdowns", "rushing_tds", "receiving_tds", ("QB", "RB", "WR", "TE"))]
COUNTED = [*((label, column, "") for label, column, _ in STATS), *((label, one, two) for label, one, two, _ in SUMS)]
FITS = {**STATS_OF, "DST": ("Fantasy points",)}
# In place of the minutes of the model: how often the ball came to him
CHANCES = {"QB": ("attempts", "carries"), "RB": ("carries", "targets"), "WR": ("targets", "carries"), "TE": ("targets", "carries"), "K": ("fg_made", "fg_missed"), "DST": ("", "")}
EXAMPLES = [("Josh Allen", "Passing yards", 224.5), ("Bijan Robinson", "Rushing yards", 79.5), ("Ja'Marr Chase", "Catches", 6.5)]

# Columns of the list. Those from FLAG on are hidden: conditional formats may read only cells of their own tab
NEXT, SEASON, DIFFERENCE, LAST5, PLACE, CHANCE, REACHED, REACHED5 = 7, 9, 10, 11, 12, 13, 14, 15
MET_GAMES, MET_AVERAGE, MET_REACHED, ALLOWS, RANK = 16, 17, 18, 19, 20
FLAG, N_SEASON, N_LAST, N_PLACE, WHERE, MINE, HITS = 21, 22, 23, 24, 25, 26, 27
WIDTHS = (4.5, 23, 21, 9.5, 15, 11.5, 13, 16, 8.5, 9.5, 8.5, 12, 9.5, 16, 12, 8, 8.5, 16, 9.5, 8.5)
STARTS = {NEXT, SEASON, REACHED, MET_GAMES, ALLOWS}      # the first column of each group of the list
PG, PS, DR = "PlayerGames[[season]:[built_utc]]", "PlayerSeasons[[season]:[built_utc]]", "DefenseRanks[[key]:[built_utc]]"
HEADS = {"PG": "PlayerGames[[#Headers],[season]:[built_utc]]", "PS": "PlayerSeasons[[#Headers],[season]:[built_utc]]", "DR": "DefenseRanks[[#Headers],[key]:[built_utc]]"}


def _safe(box: str) -> str:
    """The entry of a yellow cell for MATCH: no wildcards, and an empty cell finds nothing."""
    text = box
    for sign in "~*?":
        text = f'SUBSTITUTE({text},"{sign}","~{sign}")'
    return f'IF({box}="","-",IF(ISNUMBER({box}),{box},{text}))'


def write(page: Page) -> None:
    page.title(RANK, links_at=9)             # the red line has the cells before
    page.active = "C6"
    page.set_column(0, 0, hidden=True)
    for c, width in enumerate(WIDTHS, start=1):
        page.set_column(c, c, width)
    page.set_column(FLAG, HITS, hidden=True)
    lists = _lists(page)
    _yellow(page)
    row = _rows(page, lists)
    _card(page, row, lists)
    page.message(1, 1, f'IF(COUNTIF({row["day"].area},"<"&TODAY())>0,"The date of a game in the list has passed. The result is not in this copy.","")')
    same = ",".join(f'AND(nbp_player{n}={_text(p)},nbp_stat{n}="{s}",nbp_number{n}={v})' for n, (p, s, v) in enumerate(EXAMPLES, 1))
    page.write(2, 1, f'=IF(OR({same}),"Rows 1 to {len(EXAMPLES)} came with the workbook as examples: type over them or clear them.  ","")&"Type a player, a statistic and your number in a yellow row.  '
                     'Opponent and Home/Away can stay empty: then the next game of his team counts."', page.note)
    _list_heads(page)
    _list_rows(page, row)
    _bar(page, row)
    end = _detail(page, CARD + 1, row)
    _chart(page, CARD + 1, end)
    _meetings(page, CARD + 1)


def _text(x: str) -> str:
    return '"' + x.replace('"', '""') + '"'


# ---------------------------------------------------------------- the hidden sheet
def _lists(page: Page) -> dict[str, Column]:
    """Statistics, positions and what each defense allows. Nothing here depends on a yellow cell."""
    out = {"stats": page.column("Statistic", [label for label, _, _ in COUNTED], "nbp_stats")}
    n = len(COUNTED)
    first, second = (page.column(f"Column {i}", [x[i] or None for x in COUNTED]) for i in (1, 2))
    for key, table, source in (("pg1", "PG", first), ("pg2", "PG", second), ("ps1", "PS", first), ("ps2", "PS", second), ("dr1", "DR", first), ("dr2", "DR", second)):
        out[key] = page.column(f"{source.letter}: column in {HEADS[table].split('[')[0]}", [f'=IF({source.letter}{{r}}="",0,MATCH({source.letter}{{r}},{HEADS[table]},0))' for _ in range(n)])
    # 0: the statistic does not fit the position; 1: it does; from 2 on: a sum, and its column below
    pairs = [(i, p) for i, (_, _, _, positions) in enumerate(SUMS) for p in positions]
    code = {(len(STATS) + i, p): 2 + k for k, (i, p) in enumerate(pairs)}
    fits = [page.column(f"Fits {p}", [code.get((s, p), int(label in FITS[p])) for s, (label, _, _) in enumerate(COUNTED)]) for p in CODES6]
    out["fits"] = Column(fits[0].sheet, fits[0].letter, 3, 2 + n), Column(fits[-1].sheet, fits[-1].letter, 3, 2 + n)
    out["codes"] = page.column("Position", CODES6)
    out["plural"] = page.column("Its players", [PLURAL[p] for p in CODES6])
    out["single"] = page.column("One of them", [f"a {SINGLE[p]}" for p in CODES6])
    out["top"] = page.column("Players in the NFL average", [TOP[p] for p in CODES6])
    for i in (0, 1):
        out[f"ch{i + 1}"] = page.column(f"Chances, column {i + 1}", [f'=MATCH("{CHANCES[p][i]}",{HEADS["PG"]},0)' if CHANCES[p][i] else 0 for p in CODES6])
    teams = range(TEAMS)
    ranks = [page.column(f"Allowed to {p}: row in DefenseRanks", [f'=IFERROR(MATCH(g_cur&"|all|"&INDEX(t_code,{t + 1})&"|{p}",DefenseRanks[key],0),0)' for t in teams]) for p in CODES6]
    out["ranks"] = ranks[0], ranks[-1]
    total = lambda column, at: f"ROUND(INDEX(DefenseRanks[{column}],{at}{{r}})*INDEX(DefenseRanks[games],{at}{{r}}),0)"
    sums = []
    for i, p in pairs:                                   # from the totals: two averages of four digits, added up, would give equal teams different ranks
        _, one, two, _ = SUMS[i]
        at = ranks[CODES6.index(p)].letter
        sums.append(page.column(f"{SUMS[i][0]} allowed to {p}", [f'=IF({at}{{r}}=0,"",ROUND(({total(one, at)}+{total(two, at)})/INDEX(DefenseRanks[games],{at}{{r}}),9))' for _ in teams]))
    out["sums"] = sums[0], sums[-1]
    return out


def _yellow(page: Page) -> None:
    clear = "from the list, or clear the cell."
    for i in range(ROWS):
        r, n = FIRST + i, i + 1
        player, stat, mine = EXAMPLES[i] if i < len(EXAMPLES) else (None, None, None)
        page.pick(f"nbp_player{n}", r, 2, player, "=nba_players", TYPE_A_NAME)
        page.pick(f"nbp_stat{n}", r, 3, stat, "=nbp_stats", "Pick a statistic from the list.")
        page.pick(f"nbp_number{n}", r, 4, mine, message="Type a number, such as 60 or 7.5.")
        page.pick(f"nbp_opponent{n}", r, 5, None, "=t_label", "Pick a team " + clear)
        page.pick(f"nbp_place{n}", r, 6, None, ["Home", "Away"], "Pick Home or Away, or clear the cell.")
    page.pick("nbp_row", CARD, 3, 1, list(range(1, ROWS + 1)), f"Pick a row from 1 to {ROWS}.")


def _grid(corners: tuple[Column, Column], row: str, col: str) -> str:
    a, b = corners
    return f"INDEX({a.at(a.first)}:${b.letter}${b.last},{row},{col})"


def _rows(page: Page, lists: dict) -> dict[str, Column]:
    """One line for each row of the list. ``{x}`` in a formula is the cell of column x on the same line, ``{n}`` the row of the list."""
    row: dict[str, Column] = {}

    def add(key: str, head: str, formula: str) -> None:
        cells = []
        for n in range(1, ROWS + 1):
            at = {k: f"${c.letter}{n + 2}" for k, c in row.items()}
            cells.append("=" + formula.format(n=n, player=f"nbp_player{n}", stat=f"nbp_stat{n}", mine=f"nbp_number{n}", against=f"nbp_opponent{n}", box=f"nbp_place{n}", **at))
        row[key] = page.column(head, cells)

    games = lambda column: span(column, "{f}", "{l}")
    team = lambda column: span(column, "{tf}", "{tl}", "TeamGames")
    # Who, what and against whom
    add("i", "Player: place in the list", f"IF(has_data,IFERROR(MATCH({_safe('{player}')},nba_players,0),0),0)")
    add("f", "First row in PlayerGames", "IF({i}=0,1,INDEX(nba_first,{i}))")
    add("l", "Last row", "IF({i}=0,1,INDEX(nba_last,{i}))")
    add("all", "Games", "IF({i}=0,0,{l}-{f}+1)")
    add("p", "Position: number", f"IF({{i}}=0,0,IFERROR(MATCH(INDEX(nba_position,{{i}}),{lists['codes'].area},0),0))")
    add("t", "Team: number", "IF({i}=0,0,IFERROR(MATCH(INDEX(nba_team,{i}),t_code,0),0))")
    add("team", "Team", 'IF({t}=0,"",INDEX(t_code,{t}))')
    add("latest", "Latest season", "IF({i}=0,0,INDEX(nba_season,{i}))")
    add("active", "Plays now: a game this season (until week 4 also the season before)", "AND({i}>0,{t}>0,{latest}>=g_base)")
    add("s0", "Statistic: number", f"IFERROR(MATCH({_safe('{stat}')},nbp_stats,0),0)")
    add("fit", "Fits the position: 0 no, 1 yes, 2 or more a sum", f"IF(OR({{s0}}=0,{{p}}=0),0,{_grid(lists['fits'], '{s0}', '{p}')})")
    add("s", "Statistic if it fits", "IF({fit}=0,0,{s0})")
    add("c1", "Its column in PlayerGames", f"IF({{s}}=0,0,{lists['pg1'].pick('{s}')})")
    add("c2", "Column to add", f"IF({{s}}=0,0,{lists['pg2'].pick('{s}')})")
    add("num", "Your number", 'IF(ISNUMBER({mine}),IF({mine}<0,"",{mine}),"")')
    add("typed", "Opponent in the yellow cell: number", f"IFERROR(MATCH({_safe('{against}')},t_label,0),0)")
    add("code", "Its code", 'IF({typed}=0,"",INDEX(t_code,{typed}))')
    meets = lambda pairs: ",".join(f'IFERROR(MATCH({{{a}}}&" {sign} "&{{{b}}}&" *",Upcoming[game],0),9999)' for a, sign, b in pairs)
    either = [("team", "at", "code"), ("code", "at", "team"), ("team", "v", "code"), ("code", "v", "team")]
    add("meet", "First coming game against it: row in Upcoming (0 = none)", f'IF(OR(NOT({{active}}),{{typed}}=0,{{typed}}={{t}}),0,MOD(MIN({meets(either)}),9999))')
    there = lambda pair: f"IFERROR(MATCH({{{pair[0]}}}&\" at \"&{{{pair[1]}}}&\" *\",Upcoming[game],0),{{meet}})"
    add("g", "The game: row in Upcoming (0 = none)", f'IF(OR(NOT({{active}}),{{t}}=0),0,IF({{against}}="",INDEX(t_next,{{t}}),IF({{meet}}=0,0,IF({{box}}="Home",{there(("code", "team"))},IF({{box}}="Away",{there(("team", "code"))},{{meet}})))))')
    add("on", "Opponent: number (0 = none)", 'IF({i}=0,0,IF({against}<>"",IF({typed}={t},0,{typed}),IF({g}=0,0,IFERROR(MATCH(IF(INDEX(Upcoming[home],{g})={team},INDEX(Upcoming[away],{g}),INDEX(Upcoming[home],{g})),t_code,0),0))))')
    add("o", "Opponent", 'IF({on}=0,"",INDEX(t_code,{on}))')
    add("plan", "Where, as planned", 'IF({g}=0,"",IF(INDEX(Upcoming[neutral],{g})=1,"Neutral",IF(INDEX(Upcoming[home],{g})={team},"Home","Away")))')
    add("where", "Where", 'IF({i}=0,"",IF({box}="",{plan},IF({box}="Home","Home",IF({box}="Away","Away",""))))')
    add("day", "Day of the game", 'IF({g}=0,"",IF(INDEX(Upcoming[gameday],{g})="","",INDEX(Upcoming[gameday],{g})))')
    add("tf", "Team: first row in TeamGames", "IF({t}=0,1,INDEX(t_first,{t}))")
    add("tl", "Team: last row", "IF({t}=0,1,{tf}+INDEX(t_games,{t})-1)")
    last = {c: f"INDEX(PlayerGames[{c}],{{f}})" for c in ("season", "week")}
    add("out", "Games of his team since his last one", f'IF({{active}},IF(g_live,COUNTIFS({team("season")},{last["season"]},{team("week")},">"&{last["week"]},{team("fp_off")},{NUMBER})'
                                                       f'+COUNTIFS({team("season")},">"&{last["season"]},{team("fp_off")},{NUMBER}),0),0)')
    # The statistic in each of his games, the newest first: one column for each row of the list
    at = {k: [f"${c.letter}${n + 2}" for n in range(1, ROWS + 1)] for k, c in row.items()}
    values = []
    for n in range(ROWS):
        f, every, s, c1, c2 = (at[k][n] for k in ("f", "all", "s", "c1", "c2"))
        values.append(page.column(f"Row {n + 1}: his games", [f'=IF(OR({s}=0,{j}>{every}),"",INDEX({PG},{f}+{j - 1},{c1})+IF({c2}=0,0,INDEX({PG},{f}+{j - 1},MAX(1,{c2}))))' for j in range(1, CAREER + 1)]))
    stat = "INDEX(" + f"{values[0].at(3)}:${values[-1].letter}${2 + CAREER}" + ",1,{n}):INDEX(" + f"{values[0].at(3)}:${values[-1].letter}${2 + CAREER}" + ",{all},{n})"
    five = stat.replace("{all}", "{n5}")
    # Counts and averages
    now, venue, met = f"{games('season')},g_cur", f"{games('venue')},{{where}}", f"{games('opponent')},{{o}}"
    add("nn", "Games this season", f"IF({{i}}=0,0,COUNTIFS({now}))")
    add("n5", "Latest games, at most 5", "IF({active},MIN(5,{all}),0)")
    add("np", "Games this season at this place", f'IF({{where}}="",0,COUNTIFS({now},{venue}))')
    add("nm", "Games against the opponent", f'IF({{on}}=0,"",COUNTIFS({met}))')
    mean = lambda n, crit: f'IF(OR(N({{{n}}})=0,{{s}}=0),"",AVERAGEIFS({stat},{crit}))'
    hits = lambda n, crit: f'IF(OR(N({{{n}}})=0,{{s}}=0,{{num}}=""),"",COUNTIFS({crit},{stat},">="&{{num}}))'
    add("a", "Average this season", mean("nn", now))
    add("a5", "Average of the last 5", f'IF(OR({{n5}}=0,{{s}}=0),"",AVERAGE({five}))')
    add("ap", "Average at this place", mean("np", f"{now},{venue}"))
    add("am", "Average against the opponent", mean("nm", met))
    add("h", "Reached this season", hits("nn", now))
    add("h5", "Reached in the last 5", f'IF(OR({{n5}}=0,{{s}}=0,{{num}}=""),"",COUNTIF({five},">="&{{num}}))')
    add("hm", "Reached against the opponent", hits("nm", met))
    chance = lambda k: f"IF({lists[k].pick('{p}')}=0,0,SUM(INDEX({PG},{{f}},MAX(1,{lists[k].pick('{p}')})):INDEX({PG},{{f}}+{{n5}}-1,MAX(1,{lists[k].pick('{p}')}))))"
    add("chance", "Chances per game in the last 5", f'IF(OR({{n5}}=0,{{p}}=0,{{p}}={len(CODES6)}),"",({chance("ch1")}+{chance("ch2")})/{{n5}})')
    # What the opponent allows to the position
    dc = lists["dr1"].pick("{s}")
    a, b = lists["sums"]
    add("d", "Opponent: row in DefenseRanks", f"IF(OR({{on}}=0,{{s}}=0),0,{_grid(lists['ranks'], '{on}', '{p}')})")
    add("dv", "Allows per game", f'IF({{d}}=0,"",IF({{fit}}=1,INDEX({DR},{{d}},{dc}),{_grid(lists["sums"], "{on}", "MAX(1,{fit}-1)")}))')
    column = f"{a.at(a.first)}:${b.letter}${b.last}"
    add("dr", "Rank", f'IF({{d}}=0,"",IF({{fit}}=1,INDEX({DR},{{d}},{dc}+2),COUNTIF(INDEX({column},1,MAX(1,{{fit}}-1)):INDEX({column},{TEAMS},MAX(1,{{fit}}-1)),">"&{{dv}})+1))')
    add("dl", "The average team", f'IF({{d}}=0,"",INDEX({DR},{{d}},{dc}+1)+IF({{c2}}=0,0,INDEX({DR},{{d}},{lists["dr2"].pick("{s}")}+1)))')
    # What is wrong, and the game in words
    add("wrong", "What is wrong", (
        'IF(NOT(has_data),"",IF({player}="",IF({stat}&{mine}&{against}&{box}="","","Pick a player."),IF({i}=0,"Name not in the list.",IF({s0}=0,"Pick a statistic.",'
        f'IF({{s}}=0,"Not a statistic for "&{lists["single"].pick("MAX(1,{p})")}&".",IF({{mine}}="","Type a number.",IF({{num}}="","Type the number again.",'
        'IF(AND({against}<>"",{typed}=0),"Team not in the list.",IF(AND({against}<>"",{typed}={t}),"Same team as the player.",IF(AND({box}<>"",{where}=""),"Pick Home or Away.",'
        'IF(NOT({active}),"Not played since "&{latest}&".","")))))))))))'))
    add("hide", "No figures: something in the row must be corrected", 'IF({wrong}="",FALSE,LEFT({wrong},16)<>"Not played since")')
    kick = "INDEX(Upcoming[kickoff],{g})"
    add("at", "Against whom and where", 'IF({where}="Home","vs ",IF({where}="Away","at ",IF({where}="Neutral","neutral, ","against ")))&{o}')
    add("game", "The game in words", f'IF({{i}}=0,"",IF({{on}}=0,"No coming game.",IF(AND({{g}}>0,{{where}}={{plan}}),LEFT({kick},FIND(",",{kick}&",")-1)&" "&{{at}},{{at}}&", your pick")&IF({{out}}<{LONG},"",", missed "&{{out}})))')
    row["values"] = values[0], values[-1]
    return row


def _card(page: Page, row: dict, lists: dict) -> None:
    """The row in detail, as names."""
    value = page.value
    rows = page.column("Row", list(range(1, ROWS + 1)))
    value("nbp_card", f"=IFERROR(MATCH(nbp_row,{rows.area},0),0)", "The row in detail (0 = none)")
    for name, key, none, what in (("ci", "i", 0, "Player: place in the list"), ("cf", "f", 1, "His first row in PlayerGames"), ("cl", "l", 1, "His last row"), ("cn", "all", 1, "All his games"),
                                  ("cp", "p", 0, "Position: number"), ("ct", "team", '""', "Team"), ("cs", "s", 0, "Statistic: number"), ("cnum", "num", '""', "Your number"),
                                  ("co", "o", '""', "Opponent"), ("cwhere", "where", '""', "Where"), ("cnow", "active", "FALSE", "Plays now"), ("cd", "d", 0, "Opponent: row in DefenseRanks"),
                                  ("cc1", "c1", 0, "Column in PlayerGames"), ("cc2", "c2", 0, "Column to add")):
        value(f"nbp_{name}", f"=IF(nbp_card=0,{none},{row[key].pick('nbp_card')})", what)
    pick = lambda key, n: lists[key].pick(f"MAX(1,{n})")
    value("nbp_cstat", f'=IF(nbp_cs=0,"",{pick("stats", "nbp_cs")})', "Its name")
    value("nbp_cname", '=IF(nbp_ci=0,"",INDEX(nba_players,nbp_ci))', "Name of the player")
    value("nbp_cplayers", f'=IF(nbp_cp=0,"players",{pick("plural", "nbp_cp")})', "Players at his position")
    value("nbp_cagainst", '=IF(nbp_co="","the opponent",nbp_co)', "The opponent in a heading")
    value("nbp_ctitle", '=IF(nbp_ci=0,"Latest games","Latest games of "&nbp_cname&IF(nbp_cs=0,"",": "&nbp_cstat))', "Title of the chart")
    value("nbp_cbelow", '=IF(nbp_cnum="","Games","Not reached")', "Name of the light bars")
    top = pick("top", "nbp_cp")
    value("nbp_ctop", f"=IF(nbp_cp=0,0,{top})", "Players in the NFL average")
    where = f'PlayerSeasons[season],g_cur,PlayerSeasons[position],{pick("codes", "nbp_cp")},PlayerSeasons[rank_at_position],"<="&nbp_ctop'
    total = lambda key: f"SUMIFS(INDEX({PS},1,MAX(1,{pick(key, 'nbp_cs')})):INDEX({PS},ROWS(PlayerSeasons[season]),MAX(1,{pick(key, 'nbp_cs')})),{where})"
    value("nbp_cleague", f'=IF(OR(nbp_cs=0,nbp_cp=0),"",IFERROR(ROUND(({total("ps1")}+IF({pick("ps2", "nbp_cs")}=0,0,{total("ps2")}))/SUMIFS(PlayerSeasons[games],{where}),9),""))', "Average of these players per game")
    for i in ("1", "2"):
        value(f"nbp_cch{i}", f"=IF(nbp_cp=0,0,{pick('ch' + i, 'nbp_cp')})", f"Chances: column {i} in PlayerGames")


def _of_card(row: dict, key: str) -> str:
    return f'IF(nbp_card=0,"",{row[key].pick("MAX(1,nbp_card)")})'


# ---------------------------------------------------------------- the list
def _head(page: Page, row: int, c: int, text, last: int | None = None, color: str = BLUE, below: int = 0, **more) -> None:
    look = {"bg_color": color, "font_color": "white", "bold": True, "align": "center", "valign": "vcenter", "text_wrap": True, **({"left": 1, "left_color": "white"} if c > 1 else {}), **more}
    page.write(row, c, text, page.fmt(**look), last, below)


def _list_heads(page: Page) -> None:
    for first, last, text in ((1, 6, "My list"), (NEXT, NEXT + 1, "Game"), (SEASON, CHANCE, "Average this season"), (REACHED, REACHED5, "Reached your number"),
                              (MET_GAMES, MET_REACHED, "Against this opponent"), (ALLOWS, RANK, "Opponent allows")):
        _head(page, FIRST - 2, first, text, last, NAVY)
    page.set_row(FIRST - 1, 34)
    for c, text in enumerate(("Row", "Player", "Stat", "Number", "Opponent", "Home/Away", "Next game", None, "Season", "vs your number", "Last 5", "Home or away",
                              "Chances last 5", "Season", "Last 5", "Games", "Average", "Reached", "Per game", "Rank"), start=1):
        if text:
            _head(page, FIRST - 1, c, text, c + 1 if c == NEXT else None, left=1 if c in STARTS else 0)


def _reached(hits: str, games: str, five: bool = False) -> str:
    """Formula: "▲ 9 of 14  64%", less for few games."""
    if five:
        return f'=IF({hits}="","",{hits}&" of "&{games})'
    return (f'=IF({games}="","",IF({games}=0,"no games",IF({hits}="","",IF({games}<{ENOUGH},"",IF({hits}/{games}>={OFTEN},"▲ ",IF({hits}/{games}<={SELDOM},"▼ ","")))'
            f'&{hits}&" of "&{games}&IF({games}<{FEW},"",IF({games}<{ENOUGH},"  few games","  "&ROUND(100*{hits}/{games},0)&"%")))))')


SIGNED = "+0.0;-0.0;0.0"


def _difference(average: str, mine: str) -> str:
    return f'=IF(OR({average}="",{mine}=""),"",ROUND(ROUND({average}-{mine},9),1))'


def _list_rows(page: Page, row: dict) -> None:
    everything = area(FIRST, 2, LAST, 6)
    for i in range(ROWS):
        r, look = FIRST + i, {"align": "center", **band(i, "table" if i == ROWS - 1 else "")}
        page.write(r, 1, i + 1, page.fmt(**look))
        of = {k: c.at(3 + i) for k, c in row.items() if k != "values"}
        start = f'IF(AND(has_data,COUNT({everything})=0,COUNTIF({everything},"?*")=0),"◄ Start with a player","")' if i == 0 else '""'
        games = f'IF({of["i"]}=0,"",{of["nn"]})'
        shown = lambda formula: f'=IF({of["hide"]},"",{formula.removeprefix("=")})'
        cells = {NEXT: f'=IF({of["wrong"]}<>"",{of["wrong"]},IF({of["i"]}=0,{start},{of["game"]}))', SEASON: f'={of["a"]}', DIFFERENCE: _difference(of["a"], of["num"]), LAST5: f'={of["a5"]}', PLACE: f'={of["ap"]}',
                 CHANCE: f'={of["chance"]}', REACHED: _reached(of["h"], games), REACHED5: _reached(of["h5"], of["n5"], five=True), MET_GAMES: f'={of["nm"]}', MET_AVERAGE: f'={of["am"]}',
                 MET_REACHED: _reached(of["hm"], of["nm"]), ALLOWS: f'={of["dv"]}', RANK: f'={of["dr"]}'}
        forms = {DIFFERENCE: SIGNED, MET_GAMES: "0", RANK: "0"}
        for c, formula in cells.items():
            formula = formula if c == NEXT else shown(formula)
            edge = {"left": 1, "left_color": LINE} if c in STARTS else {}
            page.write(r, c, formula, page.fmt(**{**look, **edge, "num_format": forms.get(c, "0.0"), "bold": c in (SEASON, REACHED)}), c + 1 if c == NEXT else None)
        for c, formula in ((FLAG, f'=IF({of["wrong"]}="",0,1)'), (N_SEASON, shown(games)), (N_LAST, shown(of["n5"])), (N_PLACE, shown(of["np"])), (WHERE, f'={of["where"]}'), (MINE, f'={of["num"]}')):
            page.write(r, c, formula)

    here = lambda c: "$" + cell(FIRST, c)
    page.rule((FIRST, 1, LAST, 1), f"=$B{FIRST + 1}=nbp_row", bg_color=NAVY, font_color=palette.on(NAVY), bold=True)        # the row in detail
    page.rule((FIRST, NEXT, LAST, NEXT + 1), f"={here(FLAG)}=1", bold=True, font_color=WARNING)
    for word in ("Home", "Away", "Neutral"):             # first with grey: some programs use only the first rule that fits
        for less, grey in ((f",{here(N_PLACE)}<{FEW}", {"font_color": GREY, "italic": True}), ("", {})):
            page.rule((FIRST, PLACE, LAST, PLACE), f'=AND({here(WHERE)}="{word}"{less})', num_format=f'"{word.lower()}" 0.0', **grey)
    for columns, games in (((SEASON, DIFFERENCE), N_SEASON), ((REACHED, REACHED), N_SEASON), ((LAST5, LAST5), N_LAST), ((CHANCE, CHANCE), N_LAST), ((REACHED5, REACHED5), N_LAST), ((MET_GAMES, MET_REACHED), MET_GAMES)):
        page.few((FIRST, columns[0], LAST, columns[1]), f"=AND(ISNUMBER({here(games)}),{here(games)}<{FEW})")
    _marks(page, (FIRST, DIFFERENCE, LAST, DIFFERENCE), here(SEASON), here(MINE), here(N_SEASON))
    for c in (REACHED, MET_REACHED):
        for arrow, good in (("▲", True), ("▼", False)):
            page.mark((FIRST, c, LAST, c), f'=LEFT({cell(FIRST, c)},1)="{arrow}"', good)
    page.mark_ranks((FIRST, RANK, LAST, RANK))
    for i, text in enumerate((
            f"Reached: your number or more.  Color and arrows start at {ENOUGH} games.  ▲ average at least 10% above your number, or reached in at least {OFTEN:.0%} of the games.  ▼ at least 10% below, or at most {SELDOM:.0%}.  "
            f"Grey and slanted: under {FEW} games.",
            f'="{tab_names.PROPS_ONE} counts only games over your number.  So a result exactly on the number is reached here, but not over there.  "&{EARLY}',
            f"Last 5: his latest five games, early in a season also from the one before.  Missed: games of his team since his last one, from {LONG} on.  "
            "Chances per game: passes and runs (QB), runs and targets (RB, WR, TE), field goals tried (K).",
            f"Opponent allows: per game, all opposing players at the position together, regular season.  Rank 1 of {TEAMS} allows the most.  Green: the first 5.  Red: the last 5.")):
        page.write(LAST + 1 + i, 1, text, page.note)


def _marks(page: Page, where: tuple[int, int, int, int], average: str, mine: str, games: str) -> None:
    """The difference to the number: an arrow and a color from 10% on."""
    ready = f"ISNUMBER({average}),ISNUMBER({mine}),ISNUMBER({games}),{games}>={ENOUGH}"
    page.mark(where, f"=IF(AND({ready}),AND({average}>{mine},ROUND({average}-1.1*{mine},9)>=0),FALSE)", True, '"▲" +0.0')
    page.mark(where, f"=IF(AND({ready}),AND({average}<{mine},ROUND({average}-0.9*{mine},9)<=0),FALSE)", False, '"▼" -0.0;"▼" -0.0')


# ---------------------------------------------------------------- one row in detail
def _bar(page: Page, row: dict) -> None:
    _head(page, CARD, 1, "Show the detail of row", 2, NAVY, align="left", text_wrap=False)
    wrong, out = _of_card(row, "wrong"), _of_card(row, "out")
    typed = f"INDEX({area(FIRST, 2, LAST, 2)},MAX(1,nbp_card))"
    _head(page, CARD, 4, (
        f'=IF(NOT(has_data),"",IF(nbp_card=0,"Pick a row from 1 to {ROWS}.",IF(nbp_ci=0,IF({wrong}="","",{typed}&IF({typed}="","",".  ")&{wrong}),'
        'nbp_cname&" ("&nbp_ct&")"&IF(nbp_cs=0,"",",  "&nbp_cstat&IF(nbp_cnum="",""," "&nbp_cnum&" or more"))'
        '&IF(nbp_co="","",IF(nbp_cwhere="Home",",  at home against ",IF(nbp_cwhere="Away",",  at ",IF(nbp_cwhere="Neutral",",  at a neutral site against ",",  against ")))&nbp_co)'
        f'&IF({wrong}<>"",".  "&{wrong},IF({out}<{LONG},"",".  Missed the last "&{out}&" games of the team.")))))'), RANK, NAVY, align="left", font_size=12, text_wrap=False, indent=1)


def _detail(page: Page, row: int, of: dict) -> int:
    """The games of the player: how many, their average, and how many reached the number. Returns the last row of the block."""
    a, b = of["values"]
    grid = f"{a.at(3)}:${b.letter}${2 + CAREER}"
    stat = f"INDEX({grid},1,MAX(1,nbp_card)):INDEX({grid},nbp_cn,MAX(1,nbp_card))"
    game = lambda c: span(c, "nbp_cf", "nbp_cl")

    def count(where: str, known: str = "nbp_ci=0") -> tuple[str, str, str]:
        return (f'IF({known},"",COUNTIFS({where}))', f'IF(OR(N({{games}})=0,nbp_cs=0),"",AVERAGEIFS({stat},{where}))', f'IF(OR(N({{games}})=0,nbp_cs=0,nbp_cnum=""),"",COUNTIFS({where},{stat},">="&nbp_cnum))')
    page.set_row(row, 34)
    _head(page, row, 1, "Per game", 2, align="left")
    for c, text in enumerate(("Games", "Average", "vs your number", "Reached", "Share"), start=3):
        _head(page, row, c, text, left=0)
    now, met = f"{game('season')},g_cur", f"{game('opponent')},nbp_co"
    lately = lambda n: count(f'{game("games_ago")},"<={n}"', "NOT(nbp_cnow)")
    at = lambda venue: f'{game("venue")},"{venue}"'
    place = lambda venue, text: f'=IF(nbp_cwhere="{venue}","► ","")&"{text}"'
    season = lambda back, text: f'=IF(has_data,g_cur-{back}&", all games","{text}")'
    lines = [                                            # (label, formulas, 2 a total, 1 a part of one, 0 neither, last of its group)
        (season(0, "This season, all games"), count(now), 2, False), ("Last 10", lately(10), 1, False), ("Last 5", lately(5), 1, False), ("Last 3", lately(3), 1, True),
        (place("Home", "At home"), count(f"{now},{at('Home')}"), 1, False), (place("Away", "Away"), count(f"{now},{at('Away')}"), 1, False),
        (place("Neutral", "At a neutral site"), count(f"{now},{at('Neutral')}"), 1, True),
        ('="Against "&nbp_cagainst&", all games"', count(met, 'nbp_co=""'), 2, False), ('=IF(has_data,g_cur&"","This season")', count(f"{met},{now}", 'nbp_co=""'), 1, False),
        ("Earlier seasons", count(f'{met},{game("season")},"<"&g_cur', 'nbp_co=""'), 1, False), (place("Home", "At home"), count(f"{met},{at('Home')}", 'nbp_co=""'), 1, False),
        (place("Away", "Away"), count(f"{met},{at('Away')}", 'nbp_co=""'), 1, True),
        (season(1, "Last season"), count(f'{game("season")},g_cur-1'), 0, False), (season(2, "The season before"), count(f'{game("season")},g_cur-2'), 0, True)]
    first = row + 1
    for i, (label, formulas, kind, end) in enumerate(lines):
        r, total = first + i, kind == 2
        look = {**band(i, "group" if total or end else ""), **({"bg_color": GROUP, "bold": True} if total else {})}
        center = {**look, "align": "center"}
        games, average, hits = (cell(r, c) for c in (3, 4, HITS))
        page.write(r, 1, label, page.fmt(**look, indent=int(kind == 1)), 2)
        for c, formula, form in zip((3, 4, HITS), formulas, ("0", "0.0", "0")):
            page.write(r, c, "=" + formula.format(games=games), page.fmt(**{**center, "num_format": form, "bold": total or c == 4}) if c != HITS else None)
        page.write(r, 5, _difference(average, "nbp_cnum"), page.fmt(**center, num_format=SIGNED))
        page.write(r, 6, f'=IF({hits}="","",{hits}&" of "&{games})', page.fmt(**center))
        page.write(r, 7, f'=IF({hits}="","",IF({games}<{FEW},"",IF({games}<{ENOUGH},"few games",{hits}/{games})))', page.fmt(**center, num_format="0%"))

    r, look = first + len(lines), band(len(lines), "table")
    page.write(r, 1, '="NFL average"&IF(nbp_cp=0,"",", "&nbp_cplayers)', page.fmt(**look), 2)
    page.write(r, 3, None, page.fmt(**look))
    page.write(r, 4, "=nbp_cleague", page.fmt(**look, align="center", bold=True, num_format="0.0"))
    page.write(r, 5, _difference(cell(r, 4), "nbp_cnum"), page.fmt(**look, align="center", num_format=SIGNED))
    page.write(r, 6, '=IF(nbp_cp=0,"","top "&nbp_ctop&" by fantasy points")', page.fmt(**look, align="center", font_color=NOTE, italic=True), 7)

    games, share = f"$D{first + 1}", f"$H{first + 1}"
    page.few((first, 1, r - 1, 7), f"=AND(ISNUMBER({games}),{games}<{FEW})")
    _marks(page, (first, 5, r - 1, 5), f"$E{first + 1}", "nbp_cnum", games)
    page.mark((first, 7, r - 1, 7), f"=IF(ISNUMBER({share}),{share}>={OFTEN},FALSE)", True, '"▲" 0%')
    page.mark((first, 7, r - 1, 7), f"=IF(ISNUMBER({share}),{share}<={SELDOM},FALSE)", False, '"▼" 0%')

    r += 1                                               # what the opponent allows to the position, beside the average team
    _head(page, r, 1, '="What "&nbp_cagainst&" allows to "&nbp_cplayers', 2, align="left", text_wrap=False)
    for c, text in enumerate(("Per game", "NFL", "Difference", "Rank", None), start=3):
        _head(page, r, c, text, left=0)
    r, look = r + 1, band(0, "table")
    center = {**look, "align": "center"}
    own, league = cell(r, 3), cell(r, 4)
    page.write(r, 1, '="All opposing "&nbp_cplayers', page.fmt(**look), 2)
    page.write(r, 3, "=" + _of_card(of, "dv"), page.fmt(**center, bold=True, num_format="0.0"))
    page.write(r, 4, "=" + _of_card(of, "dl"), page.fmt(**center, num_format="0.0"))
    page.write(r, 5, f'=IF({own}="","",IF({league}=0,"",{own}/{league}-1))', page.fmt(**center, num_format="+0%;-0%;0%"))
    page.write(r, 6, "=" + _of_card(of, "dr"), page.fmt(**center, num_format="0"))
    page.write(r, 7, "1 = most", page.fmt(**center, font_color=NOTE, italic=True))
    page.mark_ranks((r, 6, r, 6))
    page.write(r + 1, 1, '="All games count: regular season and playoffs."&IF(has_data,"  Single games are loaded from "&g_first&" to "&g_cur&".","")&"  History, not advice."', page.note)
    page.write(r + 2, 1, "A game he played without any recorded statistic is missing, so a real 0 may not show.", page.note)
    return r


def _chart(page: Page, first: int, last: int) -> None:
    """The latest games as bars, dark when they reached the number, which is the line."""
    zero = "0.001"                                       # a real zero, so that its label can be told from that of a missing game
    numbers = range(1, GAMES + 1)                        # the newest last
    ago = page.column("Chart: games ago", [f"=IF(OR(nbp_ci=0,{GAMES + 1 - j}>nbp_cn),0,{GAMES + 1 - j})" for j in numbers])
    at = lambda c: f"INDEX(PlayerGames[{c}],nbp_cf+{ago.letter}{{r}}-1)"
    label = page.column("Game", [f'=IF({ago.letter}{{r}}=0,"","Wk "&{at("week")}&" "&{at("opponent")}&IF({at("season")}=g_cur,"",", "&{at("season")}))' for _ in numbers])
    of = lambda c: f"INDEX({PG},nbp_cf+{ago.letter}{{r}}-1,MAX(1,{c}))"
    value = page.column("Statistic", [f'=IF(OR({ago.letter}{{r}}=0,nbp_cs=0),"",{of("nbp_cc1")}+IF(nbp_cc2=0,0,{of("nbp_cc2")}))' for _ in numbers])
    v = value.letter + "{r}"
    high = page.column("Reached", [f'=IF(OR({v}="",nbp_cnum=""),0,IF({v}<nbp_cnum,0,IF({v}=0,{zero},{v})))' for _ in numbers])
    low = page.column("Not reached", [f'=IF(OR({v}="",{high.letter}{{r}}<>0),0,IF({v}=0,{zero},{v}))' for _ in numbers])
    mine = page.column("Your number", ['=IF(OR(nbp_ci=0,nbp_cnum=""),NA(),nbp_cnum)' for _ in numbers])
    names = page.shop.names
    shown = f'[=0]"";[={zero}]"0";General'
    pixels = sum(int(w * 7 + 0.5) + 5 for w in WIDTHS[NEXT:REACHED])
    page.chart(first, NEXT + 1, Chart(f'={names["nbp_ctitle"]}', [
        Series("bar", "Reached", label.area, high.area, palette.AWAY, edge=palette.AWAY, numbers=shown, numbers_color=palette.on(palette.AWAY)),
        Series("bar", f'={names["nbp_cbelow"]}', label.area, low.area, palette.AWAY_TINT, edge=palette.AWAY, numbers=shown, numbers_color=palette.on(palette.AWAY_TINT)),
        Series("line", "Your number", label.area, mine.area, palette.HOME)],
        (pixels - 20, 20 * (last - first + 1) + 12), "The latest games of the player as bars, and your number as a line", turned=True, overlap=100, offset=(10, 0)))


def _meetings(page: Page, row: int) -> None:
    """The latest games against the opponent, whatever the season."""
    _head(page, row, REACHED5, '="Latest games against "&nbp_cagainst&IF(nbp_cs=0,"",":  "&nbp_cstat)', RANK, NAVY)
    for c, text in enumerate(("Game", "Where", "Team", "Chances", "Stat", "Reached"), start=REACHED5):
        _head(page, row + 1, c, text, left=0)
    opponent = span("opponent", "{0}+1", "nbp_cl")       # from the row after the one before
    find = lambda before: f"IFERROR(MATCH(nbp_co,{opponent.format(before)},0)+{before},0)"
    at = page.column("Games against the opponent: row in PlayerGames", [
        f'=IF(nbp_co="",0,{find("(nbp_cf-1)")})', *(f"=IF({{above}}=0,0,IF({{above}}>=nbp_cl,0,{find('{above}')}))" for _ in range(1, MEETINGS))])
    for i in range(MEETINGS):
        r, look, x = row + 2 + i, {**band(i, "table" if i == MEETINGS - 1 else ""), "align": "center"}, at.at(3 + i)
        of = lambda c: f"INDEX(PlayerGames[{c}],{x})"
        add = lambda one, two: f"INDEX({PG},{x},MAX(1,{one}))+IF({two}=0,0,INDEX({PG},{x},MAX(1,{two})))"
        value = cell(r, ALLOWS, col_abs=True)
        for c, (formula, form) in enumerate((
                (f'{of("season")}&IF({of("season_type")}="REG"," week "&{of("week")}," playoffs")', "General"), (f'LOWER({of("venue")})', "General"), (of("team"), "General"),
                (f'IF(nbp_cch1=0,"",{add("nbp_cch1", "nbp_cch2")})', "0"), (f'IF(nbp_cs=0,"",{add("nbp_cc1", "nbp_cc2")})', "General"),
                (f'IF(OR({value}="",nbp_cnum=""),"",IF({value}>=nbp_cnum,"yes","no"))', "General")), start=REACHED5):
            page.write(r, c, f'=IF({x}=0,"",{formula})', page.fmt(**look, num_format=form, bold=c == ALLOWS))
    end = row + 1 + MEETINGS
    for word, good in (("yes", True), ("no", False)):
        page.mark((row + 2, RANK, end, RANK), f'={cell(row + 2, RANK)}="{word}"', good)
    met = f'{span("opponent", "nbp_cf", "nbp_cl")},nbp_co'
    page.value("nbp_cother", f'=IF(nbp_co="",0,COUNTIFS({met},{span("team", "nbp_cf", "nbp_cl")},"<>"&nbp_ct))', "Games against the opponent with another team")
    page.write(end + 1, REACHED5, f'=IF(nbp_cother=0,"","With another team than "&nbp_ct&": "&nbp_cother&" of "&COUNTIFS({met})&".")', page.fmt(bold=True), RANK)
    page.write(end + 2, REACHED5, "Games against one opponent say little about the next one.  The season average comes closer.",
               page.fmt(font_color=NOTE, italic=True, text_wrap=True, valign="top"), RANK, 1)


TAB = Tab(tab_names.PROPS_LIST, "nbp", write)
