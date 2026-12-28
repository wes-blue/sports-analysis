"""``Props Team``: pick a team, and its main players fill in with their statistics; with a second yellow cell also those of its next opponent.

The hidden sheet finds the players in three steps. ``KEY`` has a number for every player who may be listed (team, then place in Player
Lists) and does not depend on a yellow cell. A choice then reads the players of two teams, about 20 each, adds up their chances and puts
them in order. The 16 rows of a block read only the games of their own player. All counts mean the same as on ``Props 12 Players``.

A typed line belongs to a row, and the player in that row can change. So lines count only while ``My lines are for`` has the text of
now: team, week, and a number made from the listed players.
"""

from __future__ import annotations

from .. import palette, tab_names
from .. import rows as ruled
from ..one_screens import NUMBER
from . import shared
from .props import ENOUGH, OFTEN, SELDOM
from .shared import BLUE, FEW, GREY, PLAYERS, TEAMS, WARNING, Column, Page, Tab, band, cell, span

ONE, BOTH = "One team", "Both teams"
# Position: how many players, and the rows of each: (label, column of the tables)
CATCHER = (("Receiving yards", "receiving_yards"), ("Catches", "receptions"))
MAIN = (("QB", 1, (("Passing yards", "passing_yards"), ("Passing TDs", "passing_tds"), ("Rushing yards", "rushing_yards"))),
        ("RB", 2, (("Rushing yards", "rushing_yards"), ("Catches", "receptions"))), ("WR", 3, CATCHER), ("TE", 1, CATCHER), ("K", 1, (("Field goals", "fg_made"),)))
# How often the ball came to him; extra points count only for the choice of the kicker
CHANCES = {"QB": ("attempts", "carries"), "RB": ("carries", "targets"), "WR": ("carries", "targets"), "TE": ("carries", "targets"), "K": ("fg_made", "fg_missed")}
CHOSEN_BY = {**CHANCES, "K": ("fg_made", "fg_missed", "pat_made")}
WEEKS, LATELY = 4, 3                                     # chances count in the last 4 weeks the team played; he must have played in its last 3
CANDIDATES = 45                                          # of one team in its last 3 weeks; the most since 2017 are checked in the tests
SLOTS = [(p, n + 1) for p, count, _ in MAIN for n in range(count)]                                          # the 8 players of a block
LINES = [(s, j, *stat) for s, (p, _) in enumerate(SLOTS) for j, stat in enumerate(next(x[2] for x in MAIN if x[0] == p))]       # its 16 rows
EACH = len(LINES)

TOP = 6                                                  # the bar of the first block; its rows begin two below
FIRST = (TOP + 2, TOP + 2 + EACH + 9)                    # the first row of each block
NOTES = TOP + 2 + EACH + 1                               # between the blocks: so they are near the table when one team is shown
POSITION, PLAYER, STATISTIC, OWN, MINE, SEASON, LAST5, MEAN, MEAN5, PLACE, CHANCE, MET_MEAN, MET, ALLOWS, RANK = range(1, 16)
N_SEASON, N_LAST, N_PLACE, N_MET, COUNTS = range(16, 21)                  # hidden: conditional formats may read only cells of their own tab
WIDTHS = (6, 33, 17, 9.5, 9.5, 11.5, 9.5, 9.5, 9.5, 9.5, 9.5, 9.5, 11, 9.5, 8)
STARTS = (OWN, SEASON, MEAN, CHANCE, MET_MEAN, ALLOWS)   # the first column of each group
BIG, KEYS = 10 ** 8, 10 ** 4                             # position, then chances, then place from A to Z, in one number


def write(page: Page) -> None:
    page.title(RANK)
    page.active = "D3"
    page.set_column(0, 0, hidden=True)
    for c, width in enumerate(WIDTHS, start=1):
        page.set_column(c, c, width)
    page.set_column(N_SEASON, COUNTS, hidden=True)
    page.freeze_panes(5, 0)
    label = page.fmt(bold=True, align="right", indent=1)
    for r, text in ((2, "Choose a team"), (3, "One team, or both teams of the game"), (4, "My lines are for")):
        page.write(r, POSITION, text, label, PLAYER)
        page.set_row(r, 18)
    page.pick("nbq_team", 2, STATISTIC, "KC Chiefs", "=t_label", "Pick a team from the list.")
    page.pick("nbq_show", 3, STATISTIC, ONE, [ONE, BOTH], f"Pick {ONE} or {BOTH}.")
    page.pick("nbq_for", 4, STATISTIC, None, "=nbq_now", "Pick the one text in the list, or clear the cell.", last=MINE)
    for b, first in enumerate(FIRST):
        for i in range(EACH):
            page.pick(f"nbq_line{b * EACH + i + 1}", first + i, MINE, None, message="Type the line of your app, such as 60.5, or clear the cell.")
    team, slot, row = _calc(page)
    _top(page)
    for b in (0, 1):
        _block(page, b, team, slot, row)
    page.two_yellows(2, 4, STATISTIC, MINE)
    _notes(page)
    # The second block is not there for one team. This rule comes first
    edges = {s + e: v for s in ("left", "right", "top", "bottom") for e, v in (("", 1), ("_color", palette.PAGE))}
    page.rules[:0] = [_rule(page, (FIRST[1] - 2, POSITION, FIRST[1] + EACH - 1, RANK), "nbq_both=0", bg_color=palette.PAGE, font_color=palette.PAGE, num_format=";;;", **edges)]


def _rule(page: Page, *args, **look) -> tuple[str, str, int]:
    page.rule(*args, **look)
    return page.rules.pop()


# ---------------------------------------------------------------- the hidden sheet
def _calc(page: Page) -> tuple[dict[str, Column], dict[str, Column], dict[str, Column]]:
    column, value = page.column, page.value
    codes = column("Position", [p for p, _, _ in MAIN]).area
    # Every team: its latest weeks with statistics, in the season of the tabs. Nothing here depends on a yellow cell
    fp = span("fp_games_ago", "INDEX(t_first,{t})", "INDEX(t_first,{t})+INDEX(t_games,{t})-1", "TeamGames")
    since = {}
    for n in (WEEKS, LATELY):
        at = f"INDEX(t_first,{{t}})+MATCH({n},{fp},0)-1"
        since[n] = column(f"Week from which its last {n} games count", [
            f'=IF(has_data,IFERROR(IF(INDEX(TeamGames[season],{at})=g_cur,INDEX(TeamGames[week],{at}),0),0),0)'.replace("{t}", str(t)) for t in range(1, TEAMS + 1)])
    # In one number: the team, and the place of the player in Player Lists
    key = column("Players who may be listed", [
        f"=IF({i}>nba_count,\"\",IF(INDEX(nba_season,{i})<>g_cur,\"\",IFERROR(IF(INDEX(PlayerGames[week],INDEX(nba_first,{i}))<{since[LATELY].pick(f'MATCH(INDEX(nba_team,{i}),t_code,0)')},\"\","
        f"MATCH(INDEX(nba_team,{i}),t_code,0)*{KEYS}+0*MATCH(INDEX(nba_position,{i}),{codes},0)+{i}),\"\")))" for i in range(1, PLAYERS + 1)]).area

    # The team, its next game and the opponent
    value("nbq_t", f"=IF(has_data,IFERROR(MATCH({page.typed('nbq_look', 'nbq_team')},t_label,0),0),0)", "The team: number (0 = none)")
    value("nbq_g", "=IF(nbq_t=0,0,INDEX(t_next,nbq_t))", "Its next game: row in Upcoming (0 = none)")
    value("nbq_home", "=IF(nbq_g=0,FALSE,INDEX(Upcoming[home],nbq_g)=INDEX(t_code,nbq_t))", "It is the home team")
    value("nbq_neutral", "=IF(nbq_g=0,FALSE,INDEX(Upcoming[neutral],nbq_g)=1)", "The game is at a neutral site")
    value("nbq_o", "=IF(nbq_g=0,0,IFERROR(MATCH(IF(nbq_home,INDEX(Upcoming[away],nbq_g),INDEX(Upcoming[home],nbq_g)),t_code,0),0))", "Its opponent: number (0 = none)")
    value("nbq_both", f'=IF(nbq_show="{BOTH}",1,0)', "Both teams are shown")
    value("nbq_away1", "=IF(OR(nbq_g=0,nbq_home),0,1)", "The first block has the color of the away team")
    value("nbq_away2", "=IF(nbq_home,1,0)", "The second block has it")

    # Two lines: the team, the opponent
    team: dict[str, Column] = {}
    for k, head, formulas in (
            ("t", "Team: number", ("=nbq_t", "=nbq_o")), ("o", "Opponent: number", ("=nbq_o", "=IF(nbq_o=0,0,nbq_t)")),
            ("code", "Team", ('=IF({t}=0,"",INDEX(t_code,{t}))',) * 2), ("rival", "Opponent", ('=IF({o}=0,"",INDEX(t_code,{o}))',) * 2),
            ("place", "Where", ('=IF(nbq_o=0,"",IF(nbq_neutral,"Neutral",IF(nbq_home,"Home","Away")))', '=IF(nbq_o=0,"",IF(nbq_neutral,"Neutral",IF(nbq_home,"Away","Home")))')),
            ("since", f"Week from which its last {WEEKS} games count", (f"=IF({{t}}=0,0,{since[WEEKS].pick('{t}')})",) * 2),
            ("before", "Players of the teams before it", (f'=COUNTIF({key},"<"&{{t}}*{KEYS})',) * 2),
            ("n", "Its players", (f'=IF({{t}}=0,0,MIN({CANDIDATES},COUNTIF({key},"<"&({{t}}+1)*{KEYS})-{{before}}))',) * 2),
            ("tf", "First row in TeamGames", ("=IF({t}=0,1,INDEX(t_first,{t}))",) * 2), ("tl", "Last row", ("=IF({t}=0,1,{tf}+INDEX(t_games,{t})-1)",) * 2)):
        team[k] = column(head, [f.format(**{x: f"${c.letter}{r}" for x, c in team.items()}) for r, f in enumerate(formulas, 3)])

    # The players of both teams, and the main ones among them
    games = lambda c: span(c, "{f}", "{l}")
    orders, places = [], []
    for b in (0, 1):
        t = {k: f"${c.letter}${3 + b}" for k, c in team.items()}
        known: dict[str, Column] = {}

        def add(k: str, head: str, formula: str) -> Column:
            known[k] = column(head, ["=" + formula.format(k=k_, **t, **{x: f"${c.letter}{{r}}" for x, c in known.items()}) for k_ in range(1, CANDIDATES + 1)])
            return known[k]
        # str.format leaves "{r}", which comes from a value, for page.column
        add("i", f"Team {b + 1}, its players: place in the list", f"IF({{k}}>{{n}},0,MOD(SMALL({key},{{before}}+{{k}}),{KEYS}))")
        add("f", "First row in PlayerGames", "IF({i}=0,1,INDEX(nba_first,{i}))")
        add("l", "Last row", "IF({i}=0,1,INDEX(nba_last,{i}))")
        add("p", "Position: number", f"IF({{i}}=0,0,MATCH(INDEX(nba_position,{{i}}),{codes},0))")
        want = f'{games("season")},g_cur,{games("team")},{{code}},{games("week")},">="&{{since}}'
        total = lambda p: "+".join(f"SUMIFS({games(c)},{want})" for c in CHOSEN_BY[p])
        add("sum", f"Chances in the last {WEEKS} games of the team", f'IF({{i}}=0,0,IF({{p}}=1,{total("QB")},IF({{p}}={len(MAIN)},{total("K")},{total("RB")})))')
        order = add("order", "Position, chances, place", f'IF({{i}}=0,"",{{p}}*{BIG}+{{sum}}*{KEYS}+{KEYS}-1-{{k}})')
        orders.append(order)
        places.append(known["i"])

    slot: dict[str, Column] = {}

    def each(k: str, head: str, formula) -> None:
        """A column with the 8 players of the first block, then those of the second. ``formula``: a text, or a function of (block, position, n)."""
        cells = []
        for s in range(2 * len(SLOTS)):
            b, (p, n) = s // len(SLOTS), SLOTS[s % len(SLOTS)]
            text = formula if isinstance(formula, str) else formula(b, p, n)
            cells.append("=" + text.format(**{"t_" + x: f"${c.letter}${3 + b}" for x, c in team.items()}, **{x: f"${c.letter}{s + 3}" for x, c in slot.items()}))
        slot[k] = column(head, cells)

    number = {p: i for i, (p, _, _) in enumerate(MAIN, 1)}
    above = lambda b, p: f'COUNTIF({orders[b].area},">="&{(number[p] + 1) * BIG})'
    each("i", "Main players: place in the list", lambda b, p, n: (
        f'IF(COUNTIF({orders[b].area},">="&{number[p] * BIG})-{above(b, p)}<{n},0,{places[b].pick(f"{KEYS}-1-MOD(LARGE({orders[b].area},{above(b, p)}+{n}),{KEYS})")})'))
    each("f", "First row in PlayerGames", "IF({i}=0,1,INDEX(nba_first,{i}))")
    each("l", "Last row", "IF({i}=0,1,INDEX(nba_last,{i}))")
    each("on", "Shown", lambda b, p, n: "AND({i}>0,nbq_both=1)" if b else "{i}>0")
    each("n5", "Latest games, at most 5", "IF({on},MIN(5,{l}-{f}+1),0)")
    each("nn", "Games this season", f'IF({{on}},COUNTIFS({games("season")},g_cur),0)')
    each("np", "Games this season at this place", f'IF(AND({{on}},{{t_place}}<>""),COUNTIFS({games("season")},g_cur,{games("venue")},{{t_place}}),0)')
    each("nm", "Games against the opponent", f'IF(AND({{on}},{{t_o}}>0),COUNTIFS({games("opponent")},{{t_rival}}),0)')
    each("chance", "Chances per game in the last 5", lambda b, p, n: 'IF({n5}=0,"",(' + "+".join(f'SUM({span(c, "{f}", "{f}+{n5}-1")})' for c in CHANCES[p]) + ")/{n5})")
    theirs = lambda c: span(c, "{t_tf}", "{t_tl}", "TeamGames")
    each("out", "Games of the team since his last one", f'IF(AND({{on}},g_live),COUNTIFS({theirs("season")},g_cur,{theirs("week")},">"&INDEX(PlayerGames[week],{{f}}),{theirs("fp_off")},{NUMBER}),0)')
    each("d", "What the opponent allows to the position: row in DefenseRanks", lambda b, p, n: f'IF(AND({{on}},{{t_o}}>0),IFERROR(MATCH(g_cur&"|all|"&{{t_rival}}&"|{p}",DefenseRanks[key],0),0),0)')

    # Lines typed by the user count only for the team, the week and the players that they were typed for
    marks = column("Place x a weight: any other player in any row changes the sum", [f"=${slot['i'].letter}{{r}}*{w}" for w in _primes(2 * len(SLOTS))])
    value("nbq_list", f"=MOD(SUM({marks.area}),8999)+1000", "A number for the listed players")
    value("nbq_now", '=IF(nbq_t=0,"Choose a team first",INDEX(t_code,nbq_t)&IF(nbq_g=0,", no next game",", week "&INDEX(Upcoming[week],nbq_g))&" (list "&nbq_list&")")', "The only text for the box of the lines")
    value("nbq_ok", "=IF(nbq_t=0,FALSE,nbq_for=nbq_now)", "The lines count")
    row: dict[str, Column] = {}

    def line(k: str, head: str, formula) -> None:
        cells = []
        for r in range(2 * EACH):
            b, (s, _, _, c) = r // EACH, LINES[r % EACH]
            at = {x: f"${col.letter}${s + b * len(SLOTS) + 3}" for x, col in slot.items()} | {"t_" + x: f"${col.letter}${3 + b}" for x, col in team.items()}
            text = formula(c) if callable(formula) else formula
            cells.append("=" + text.format(mine=f"nbq_line{r + 1}", **at, **{x: f"${col.letter}{r + 3}" for x, col in row.items()}))
        row[k] = column(head, cells)
    now, there, met = f'{games("season")},g_cur', f'{games("venue")},{{t_place}}', f'{games("opponent")},{{t_rival}}'
    five = lambda c: span(c, "{f}", "{f}+{n5}-1")
    line("a", "Average this season", lambda c: f'IF({{nn}}=0,"",AVERAGEIFS({games(c)},{now}))')
    line("own", "His average, rounded down, plus .5", 'IF({a}="","",MAX(0,INT(ROUND({a},9)))+0.5)')
    line("state", "Typed line: 1 counts, 0 does not", 'IF({mine}="","",IF(AND(nbq_ok,{a}<>"",ISNUMBER({mine}),N({mine})>=0),1,0))')
    line("wrong", "It is not a number from 0 up", 'IF({mine}="",0,IF(ISNUMBER({mine}),IF({mine}<0,1,0),1))')
    line("num", "The number that counts", 'IF({a}="","",IF({state}=1,{mine},{own}))')
    line("h", "Reached this season", lambda c: f'IF({{nn}}=0,"",COUNTIFS({now},{games(c)},">="&{{num}}))')
    line("a5", "Average of the last 5", lambda c: f'IF({{n5}}=0,"",AVERAGE({five(c)}))')
    line("h5", "Reached in the last 5", lambda c: f'IF({{n5}}=0,"",COUNTIF({five(c)},">="&{{num}}))')
    line("ap", "Average at this place", lambda c: f'IF({{np}}=0,"",AVERAGEIFS({games(c)},{now},{there}))')
    line("am", "Average against the opponent", lambda c: f'IF({{nm}}=0,"",AVERAGEIFS({games(c)},{met}))')
    line("hm", "Reached against the opponent", lambda c: f'IF({{nm}}=0,"",COUNTIFS({met},{games(c)},">="&{{num}}))')
    line("dv", "The opponent allows per game", lambda c: f'IF({{d}}=0,"",INDEX(DefenseRanks[{c}],{{d}}))')
    line("dr", "Rank", lambda c: f'IF({{d}}=0,"",INDEX(DefenseRanks[{c}_rank],{{d}}))')
    for name, k, count, what in (("nbq_typed", "state", "COUNT", "Lines typed in the rows that are shown"), ("nbq_wrong", "wrong", "SUM", "Those that are no numbers")):
        part = lambda b: f"{count}({row[k].at(3 + b * EACH)}:${row[k].letter}${2 + (b + 1) * EACH})"
        value(name, f"={part(0)}+IF(nbq_both=1,{part(1)},0)", what)
    return team, slot, row


def _primes(n: int) -> list[int]:
    out, x = [], 11
    while len(out) < n:
        out += [x] if all(x % p for p in range(2, x)) else []
        x += 1
    return out


# ---------------------------------------------------------------- the tab
def _top(page: Page) -> None:
    up = lambda c: f"INDEX(Upcoming[{c}],nbq_g)"
    text = page.fmt(bold=True, indent=1)
    page.write(2, OWN, f'=IF(NOT(has_data),"",IF(nbq_t=0,"",IF(nbq_g=0,"No coming game in this copy.","Next game: "&{up("away")}&IF(nbq_neutral," v "," at ")&{up("home")}&", "&{up("kickoff")}'
                       f'&IF({up("gametime")}="",""," ET")&IF(nbq_neutral,", neutral site","")&IF(INDEX(t_bye,nbq_t)=0,"",".  No game in week "&INDEX(t_bye,nbq_t))&IF(nbq_both=1,"",".  Pick {BOTH} to see "&INDEX(t_label,MAX(1,nbq_o))&" too."))))', text)
    played = f'COUNTIFS({span("season", "INDEX(t_first,nbq_t)", "INDEX(t_first,nbq_t)+INDEX(t_games,nbq_t)-1", "TeamGames")},g_cur,{span("fp_off", "INDEX(t_first,nbq_t)", "INDEX(t_first,nbq_t)+INDEX(t_games,nbq_t)-1", "TeamGames")},{NUMBER})'
    page.value("nbq_played", f"=IF(nbq_t=0,0,{played})", "Games of the team this season")
    page.message(3, OWN, (
        'IF(nbq_team="","Choose a team.",IF(nbq_t=0,"Team not in the list.",'
        f'IF(IF(nbq_g=0,FALSE,IF({up("gameday")}="",FALSE,{up("gameday")}<TODAY())),"The date of this game has passed. The result is not in this copy.",'
        'IF(g_next>g_cur,"Before week 1 of "&g_next&": players and numbers are those of "&g_cur&".",'
        f'IF(nbq_played<{FEW},"Only "&nbq_played&IF(nbq_played=1," game"," games")&" this season: averages say little yet. Last 5 also counts games of "&(g_cur-1)&".","")))))'))
    page.write(4, SEASON, (
        '=IF(OR(nbq_t=0,nbq_typed=0),"",IF(nbq_for="","Your lines do not count yet: pick """&nbq_now&""" on the left.",IF(NOT(nbq_ok),"Your lines are for another team, week or list of players and do not count. Clear them, type new ones, then pick the new text on the left.",'
        'IF(nbq_wrong>0,"A line is not a number from 0 up: type it again.","Your lines count."))))'), page.fmt(bold=True, font_color=WARNING, indent=1))
    page.rule((4, SEASON, 4, SEASON), '=LEFT($G$5,16)="Your lines count"', bold=False, font_color=shared.NOTE)


def _heads(page: Page, b: int, team: dict[str, Column]) -> None:
    at = {k: c.at(3 + b) for k, c in team.items()}
    r = FIRST[b] - 2
    page.write(r, POSITION, f'=IF({at["t"]}=0,"",INDEX(t_label,{at["t"]}))', page.fmt(bg_color=palette.HOME, font_color="white", bold=True, font_size=13, indent=1), STATISTIC)
    page.rule((r, POSITION, r, STATISTIC), f"=nbq_away{b + 1}=1", bg_color=palette.AWAY)
    page.set_row(r, 19)
    rival = f'IF({at["rival"]}="","opponent",{at["rival"]})'
    for first, last, text in ((OWN, MINE, "Number"), (SEASON, LAST5, "Reached"), (MEAN, PLACE, "Average"), (CHANCE, CHANCE, "Chances"), (MET_MEAN, MET, f'="Against "&{rival}'), (ALLOWS, RANK, f'={rival}&" allows"')):
        page.write(r, first, text, page.fmt(bg_color=BLUE, bold=True, align="center", valign="vcenter"), last)
    place = f'=IF({at["place"]}="Home","At home",IF({at["place"]}="","–",{at["place"]}))'
    for c, text in enumerate((None, "Player", "Statistic", "His avg.", "My line", "Season", "Last 5", "Season", "Last 5", place, "Last 5", "Average", "Reached", "A game", "Rank"), start=1):
        page.write(r + 1, c, text, page.fmt(bg_color=BLUE, bold=True, **({"indent": 1} if c in (PLAYER, STATISTIC) else {"align": "center"})))


def _block(page: Page, b: int, team: dict, slot: dict, row: dict) -> None:
    _heads(page, b, team)
    first, last = FIRST[b], FIRST[b] + EACH - 1
    seen = None
    for i, (s, j, label, _) in enumerate(LINES):
        r, p = first + i, SLOTS[s][0]
        line = band(0)
        look = {**line, "align": "center"}
        of = {k: c.at(3 + i + b * EACH) for k, c in row.items()}
        his = {k: c.at(3 + s + b * len(SLOTS)) for k, c in slot.items()}
        page.write(r, POSITION, p if p != seen else None, page.fmt(**{**look, "bg_color": BLUE}, bold=True))
        seen = p
        name = (f'=IF({his["on"]},INDEX(nba_players,{his["i"]})&IF({his["out"]}=0,"","  (missed "&{his["out"]}&")"),IF(OR({team["t"].at(3 + b)}=0,{"nbq_both=0" if b else "FALSE"}),"","none in the last {LATELY} games"))' if j == 0 else None)
        page.write(r, PLAYER, name, page.fmt(**{**line, "bg_color": palette.HOME_TINT}, bold=True, indent=1))
        page.write(r, STATISTIC, label, page.fmt(**line, indent=1))
        share = f'{of["h"]}/{his["nn"]}'
        sign = f'IF({of["state"]}<>1,"",IF({his["nn"]}<{ENOUGH},"",IF({share}>={OFTEN},"✓ ",IF({share}<={SELDOM},"✗ ",""))))'
        rival = team["o"].at(3 + b)
        none = lambda text: f'IF(AND({his["on"]},{rival}>0),"{text}","")'
        cells = {OWN: (f'={of["own"]}', "0.0"), SEASON: (f'=IF({of["h"]}="","",{sign}&{of["h"]}&" of "&{his["nn"]})', None), LAST5: (f'=IF({of["h5"]}="","",{of["h5"]}&" of "&{his["n5"]})', None),
                 MEAN: (f'={of["a"]}', "0.0"), MEAN5: (f'={of["a5"]}', "0.0"), PLACE: (f'=IF({of["ap"]}="",{none("–")},{of["ap"]})', "0.0"), CHANCE: (f'={his["chance"]}', "0.0"),
                 MET_MEAN: (f'=IF({of["am"]}="",{none("–")},{of["am"]})', "0.0"), MET: (f'=IF({of["hm"]}="",{none("never met")},{of["hm"]}&" of "&{his["nm"]})', None),
                 ALLOWS: (f'={of["dv"]}', "0.0"), RANK: (f'={of["dr"]}', "0")}
        for c, (formula, form) in cells.items():
            quiet = {"italic": True, "font_color": GREY} if c == OWN else {}
            page.write(r, c, formula, page.fmt(**look, **quiet, num_format=form, bold=c == SEASON))
        for c, k in ((N_SEASON, "nn"), (N_LAST, "n5"), (N_PLACE, "np"), (N_MET, "nm")):
            page.write(r, c, f"={his[k]}")
        page.write(r, COUNTS, f'={of["state"]}')
    here = lambda c: "$" + cell(first, c)
    # Every second player is highlighted, over all his rows
    at = {s: [first + i for i, line in enumerate(LINES) if line[0] == s] for s in range(len(SLOTS))}
    page.table(first - 2, first, last, POSITION, RANK, STARTS, [r for s, rows in at.items() if s % 2 for r in rows])
    for s, rows in at.items():
        page.rule((rows[0], PLAYER, rows[-1], PLAYER), f"=nbq_away{b + 1}=1", bg_color=ruled.shade(palette.AWAY_TINT) if s % 2 else palette.AWAY_TINT)
    page.rule((first, MINE, last, MINE), f"=AND(ISNUMBER({here(COUNTS)}),{here(COUNTS)}=0)", font_color=GREY, italic=True, bold=False)
    for columns, n in (((SEASON, SEASON), N_SEASON), ((LAST5, LAST5), N_LAST), ((MEAN, MEAN), N_SEASON), ((MEAN5, MEAN5), N_LAST), ((PLACE, PLACE), N_PLACE), ((CHANCE, CHANCE), N_LAST), ((MET_MEAN, MET), N_MET)):
        page.few((first, columns[0], last, columns[1]), f"=AND(ISNUMBER({here(n)}),{here(n)}<{FEW})")
    for sign, good in (("✓", True), ("✗", False)):
        page.mark((first, SEASON, last, SEASON), f'=LEFT({cell(first, SEASON)},1)="{sign}"', good)
    page.mark_ranks((first, RANK, last, RANK))


def _notes(page: Page) -> None:
    for i, text in enumerate((
            "His avg.: his season average, rounded down, ending in .5. It is not a betting line: near half is normal there. Type the line of your app in the yellow column and it counts instead.",
            f"✓ and ✗, green and red: only for a line you typed, from {ENOUGH} games on: ✓ reached in at least {OFTEN:.0%} of the games, ✗ in at most {SELDOM:.0%}. Reached: the number or more. Slanted: under {FEW} games.",
            f"Main players: the most chances in the last {WEEKS} games of the team. Chances: passes and runs, runs and targets, or field goals tried (to pick the kicker also extra points). Equal: from A to Z.",
            f"Only players with a game in the last {LATELY} games of the team. (missed 1): the team played once since his last game. This workbook knows nothing about injuries.",
            f"Allows: per game to all players at the position, regular season. Rank 1 of {TEAMS} allows the most. Against: all games since the first season here, also with an earlier team. Last 5: early in a season also games of the one before.")):
        page.write(NOTES + i, 1, text, page.note)


TAB = Tab(tab_names.PROPS_TEAM, "nbq", write)
