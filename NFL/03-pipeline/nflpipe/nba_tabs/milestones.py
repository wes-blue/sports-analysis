"""``Player Milestones``: a coming game, its main players, and for every statistic the round numbers they may reach, with how often they did.

The hidden sheet works from the game to the numbers. The players of both teams are put in order as on ``Props Team`` (``ranked``); the first
ones of each position are the 20 players of the game, unless a swap that fits puts another one in. Each of the 82 rows of the tables then
belongs to one player and one statistic. It reads the statistic in the games that count for the row once, side by side, and everything else
(the ten steps, the two highlighted ones, the pick list) counts in these few cells. So a changed box never searches a whole table.
"""

from __future__ import annotations

from typing import NamedTuple

from .. import palette, tab_names
from ..one_screens import GAMES_LISTED, NUMBER
from . import shared
from .props import _safe
from .props_team import BIG, CANDIDATES, ranked
from .shared import BLUE, CHOSEN, KEYS, LATELY, LINK, LINK_FILL, NAVY, WEEKS, Column, Page, Tab, band, cell, span

CHOICES = ("This season", "Last 3 games", "Last 5 games", "Last 7 games", "Against opponent")
USUAL = 3                                                # Last 5 games, also when the box is empty
SEASONS = (("This season only", 1), ("Last 2 seasons", 2), ("Last 3 seasons", 3), ("Last 5 seasons", 5), ("All seasons", 0))
USUAL_SEASONS = 4
COUNTS = {"QB": 1, "RB": 2, "WR": 4, "TE": 2, "K": 1}    # the main players of a team
SLOTS = [(p, n + 1) for p, count in COUNTS.items() for n in range(count)]
TEN = len(SLOTS)
GAMES = 30                                               # the most games that can count: a whole season, or all against one opponent
FEW = 3                                                  # fewer games: slanted
LARGE_STEP, SMALL_STEP, LIMIT = 10, 5, 40                # yards: steps of 5 for a player whose highest average is under 40


class Group(NamedTuple):
    name: str
    short: str                                           # in the row of links
    sums: tuple[tuple[int, str], ...]                    # weight, column of PlayerGames
    positions: tuple[str, ...]
    steps: str                                           # "tens", "yards" (tens or fives) or "ones"
    shown: int = 10                                      # how many steps
    note: str = ""


def _one(*columns: str) -> tuple[tuple[int, str], ...]:
    return tuple((1, c) for c in columns)


RUSH, CATCH, ALL = ("QB", "RB"), ("RB", "WR", "TE"), ("QB", "RB", "WR", "TE")
GROUPS = (
    Group("Passing yards", "Pass yds", _one("passing_yards"), ("QB",), "tens"), Group("Passing touchdowns", "Pass TD", _one("passing_tds"), ("QB",), "ones", 5),
    Group("Completions", "Completions", _one("completions"), ("QB",), "ones"), Group("Passing attempts", "Pass att.", _one("attempts"), ("QB",), "ones"),
    Group("Interceptions thrown", "Interceptions", _one("passing_interceptions"), ("QB",), "ones", 5),
    Group("Passing + rushing yards", "Pass + rush", _one("passing_yards", "rushing_yards"), ("QB",), "tens"), Group("Rushing yards", "Rush yds", _one("rushing_yards"), RUSH, "yards"),
    Group("Rushing attempts", "Rush att.", _one("carries"), RUSH, "ones"), Group("Rushing + receiving yards", "Rush + rec", _one("rushing_yards", "receiving_yards"), ("RB",), "yards"),
    Group("Receiving yards", "Rec yds", _one("receiving_yards"), CATCH, "yards"), Group("Receptions", "Receptions", _one("receptions"), CATCH, "ones"),
    Group("Touchdowns scored", "Touchdowns", _one("rushing_tds", "receiving_tds"), ALL, "ones", 5, "runs and catches; not passes, and not returns of kicks, punts or turnovers"),
    Group("Field goals made", "Field goals", _one("fg_made"), ("K",), "ones", 5), Group("Kicking points", "Kick points", ((3, "fg_made"), (1, "pat_made")), ("K",), "ones", 10, "3 for a field goal, 1 for an extra point"))


class Line(NamedTuple):
    group: int
    slot: int                                            # 0 to 9 away, 10 to 19 home
    row: int                                             # on the tab, from 0


# Columns
PLAYER, TEAM, MEANS, BY, STEPS, GAP, PICK = 1, 2, 3, 8, 9, 19, 20           # MEANS: five averages; STEPS: ten steps; PICK: the seven columns of the list
RIGHT, LAST = STEPS + 9, PICK + 6
ON, WHICH, GREEN, SAFE, N, SIDE, END = 27, 28, 29, 30, 31, 36, 37          # hidden: conditional formats may read only cells of their own tab. N: five counts of
#                                                        games; SIDE and END belong to the pick list
WIDTHS = (26, 6.5, *(8,) * 5, 16.5, *(11,) * 10, 2.5, 26, 6.5, 25, 10, 9.5, 8.5, 9.5)
# Rows
BOXES, SAYS, LEGEND, JUMP, HEAD = 2, 3, 4, 5, 7          # HEAD: the bar of the players and of the pick list
MEN = HEAD + 2                                           # the first of the ten rows of players
AWAY, HOME = (1, 2, 3, 6, 7), (8, 10, 11, 13, 14)        # first columns: player, position, swap for, its last column, does it count
_top = MEN + TEN + 1
BARS, LINES = [], []                                     # the bar of each group, and all rows
for _g, _group in enumerate(GROUPS):
    BARS.append(_top)
    _own = [s for s in range(2 * TEN) if SLOTS[s % TEN][0] in _group.positions]
    LINES += [Line(_g, s, _top + 2 + i) for i, s in enumerate(_own)]
    _top += 2 + len(_own)
NOTES = _top + 1
ROWS = len(LINES)


def write(page: Page) -> None:
    page.title(LAST)
    page.active = "C3"
    page.set_column(0, 0, hidden=True)
    for c, width in enumerate(WIDTHS, start=1):
        page.set_column(c, c, width)
    page.set_column(ON, END, hidden=True)
    page.freeze_panes(LEGEND, 0)
    calc = _calc(page)
    _head(page, calc)
    _players(page, calc)
    _tables(page, calc)
    _pick_list(page, calc)
    _notes(page)


# ---------------------------------------------------------------- the hidden sheet
class Calc(NamedTuple):
    team: dict[str, Column]
    man: dict[str, Column]
    row: dict[str, Column]
    choices: Column


def _calc(page: Page) -> Calc:
    column, value = page.column, page.value
    choices = column("Highlight by", CHOICES, "nbk_choices")
    seasons = column("Against opponent", [x for x, _ in SEASONS], "nbk_seasons")
    back = column("So many seasons (0 = all)", [n for _, n in SEASONS])
    listed = column("Games of the next two weeks", [f'=IF({n}<=g_listed,INDEX(Upcoming[game],{n}),"")' for n in range(1, GAMES_LISTED)])
    page.shop.name("nbk_games", f"{listed.at(listed.first)}:INDEX({listed.area},MAX(1,g_listed))", page.tab.prefix)

    value("nbk_g", f'=IF(OR(NOT(has_data),g_listed=0),0,IF(nbk_game="",1,IFERROR(MATCH({_safe("nbk_game")},nbk_games,0),0)))', "The game: row in Upcoming (0 = none)")
    value("nbk_by_no", f'=IF(nbk_by="",{USUAL},IFERROR(MATCH({_safe("nbk_by")},nbk_choices,0),{USUAL}))', "The average that counts: 1 season, 2 to 4 last games, 5 against the opponent")
    years = back.pick(f'IF(nbk_vs="",{USUAL_SEASONS},IFERROR(MATCH({_safe("nbk_vs")},nbk_seasons,0),{USUAL_SEASONS}))')
    value("nbk_years", f"={years}", "Seasons that count against the opponent (0 = all)")
    value("nbk_from", "=IF(nbk_years=0,0,g_cur-nbk_years+1)", "The first of them")

    team: dict[str, Column] = {}
    up = lambda c: f"INDEX(Upcoming[{c}],nbk_g)"
    for k, head, formulas in (
            ("t", "Team: number", tuple(f"=IF(nbk_g=0,0,IFERROR(MATCH({up(c)},t_code,0),0))" for c in ("away", "home"))),
            ("code", "Team", ('=IF({t}=0,"",INDEX(t_code,{t}))',) * 2), ("rival", "Opponent", ("={next:code}", "={before:code}")),
            ("since", f"Week from which its last {WEEKS} games count", ("=IF({t}=0,0,INDEX(nba_since,{t}))",) * 2),
            ("before", "Players of the teams before it", (f'=COUNTIF(nba_may,"<"&{{t}}*{KEYS})',) * 2),
            ("n", "Its players", (f'=IF({{t}}=0,0,MIN({CANDIDATES},COUNTIF(nba_may,"<"&({{t}}+1)*{KEYS})-{{before}}))',) * 2),
            ("tf", "First row in TeamGames", ("=IF({t}=0,1,INDEX(t_first,{t}))",) * 2), ("tl", "Last row", ("=IF({t}=0,1,{tf}+INDEX(t_games,{t})-1)",) * 2),
            ("played", "Games this season", (f'=IF({{t}}=0,0,COUNTIFS({span("season", "{tf}", "{tl}", "TeamGames")},g_cur,{span("fp_off", "{tf}", "{tl}", "TeamGames")},{NUMBER}))',) * 2)):
        cells = []
        for r, f in enumerate(formulas, 3):
            for near, step in (("next", 1), ("before", -1)):
                f = f.replace(f"{{{near}:code}}", f"${team['code'].letter}${r + step}" if "code" in team else "")
            cells.append(f.format(**{x: f"${c.letter}{r}" for x, c in team.items()}))
        team[k] = column(head, cells)

    # The players of each team in order: K, TE, WR, RB, QB, and in a position by chances. One empty line more
    order, name, first, last = [], [], [], []
    for b, side in enumerate(("Away", "Home")):
        at = {k: f"${c.letter}${3 + b}" for k, c in team.items()}
        number, place = ranked(page, side, at)
        order.append(column(f"{side}, in order: place in the list", [
            *(f'=IF({k}>{at["n"]},0,{place.pick(f"{KEYS}-1-MOD(LARGE({number.area},{k}),{KEYS})")})' for k in range(1, CANDIDATES + 1)), 0]))
        name.append(column(f"{side}, in order: name", [f'=IF(${order[b].letter}{{r}}=0,"",INDEX(nba_players,${order[b].letter}{{r}}))'] * (CANDIDATES + 1)))
        from_ = lambda p: f'COUNTIF({number.area},">="&{p * BIG})'
        first.append(column(f"{side}: first line of a position", [f"=IF({from_(p)}={from_(p + 1)},{CANDIDATES + 1},{from_(p + 1)}+1)" for p in range(1, len(CHOSEN) + 1)]))
        last.append(column(f"{side}: its last line", [f"=IF({from_(p)}={from_(p + 1)},{CANDIDATES + 1},{from_(p)})" for p in range(1, len(CHOSEN) + 1)]))
        for i, p in enumerate(CHOSEN):                   # the lists of the boxes "Swap for"
            page.shop.name(f"nbk_{side.lower()}_{p.lower()}", f"{name[b].pick(first[b].at(3 + i))}:{name[b].pick(last[b].at(3 + i))}", page.tab.prefix)

    # The 20 players of the game
    man: dict[str, Column] = {}

    def each(k: str, head: str, formula) -> None:
        cells = []
        for s in range(2 * TEN):
            b, (p, n) = s // TEN, SLOTS[s % TEN]
            text = formula if isinstance(formula, str) else formula(b, p, n, s + 3)
            cells.append("=" + text.format(box=f"nbk_swap{s + 1}", list=f"nbk_{('away', 'home')[b]}_{p.lower()}", **{"t_" + x: f"${c.letter}${3 + b}" for x, c in team.items()}, **{x: f"${c.letter}{s + 3}" for x, c in man.items()}))
        man[k] = column(head, cells)
    wanted = _safe("{box}")
    start, end = (lambda b, p: first[b].at(3 + CHOSEN.index(p))), (lambda b, p: last[b].at(3 + CHOSEN.index(p)))
    each("main", "Main player: place in the list", lambda b, p, n, r: f"IF({start(b, p)}+{n - 1}>{end(b, p)},0,{order[b].pick(f'{start(b, p)}+{n - 1}')})")
    each("wish", "Swap for: place in the list", lambda b, p, n, r: f'IF({{box}}="",0,IFERROR({order[b].pick(f"{start(b, p)}-1+MATCH({wanted},{{list}},0)")},0))')

    def swap(b: int, p: str, n: int, r: int) -> str:
        """The swap, if nobody in the table is this player: not a main player, and not one of the swaps above."""
        mains = f"${man['main'].letter}${r - n + 1}:${man['main'].letter}${r - n + COUNTS[p]}"
        above = f"+COUNTIF(${{column}}${r - n + 1}:${{column}}{r - 1},{{wish}})" if n > 1 else ""
        return f"IF({{wish}}=0,0,IF(COUNTIF({mains},{{wish}}){above}>0,0,{{wish}}))".replace("{column}", "{{column}}")
    each("swap", "Swap that counts: place in the list", swap)
    each("why", "Why a swap does not count: 1 not found, 2 a main player, or chosen above", 'IF({box}="",0,IF({swap}>0,0,IF({wish}=0,1,2)))')
    each("i", "Player: place in the list", "IF({swap}>0,{swap},{main})")
    each("name", "His name", 'IF({i}=0,"",INDEX(nba_players,{i}))')
    each("f", "First row in PlayerGames", "IF({i}=0,1,INDEX(nba_first,{i}))")
    each("l", "Last row", "IF({i}=0,1,INDEX(nba_last,{i}))")
    his = lambda c: span(c, "{f}", "{l}")
    each("n1", "Games this season", f'IF({{i}}=0,0,COUNTIFS({his("season")},g_cur))')
    for k, n in ((2, 3), (3, 5), (4, 7)):
        each(f"n{k}", f"Latest games, at most {n}", f"IF({{i}}=0,0,MIN({n},{{l}}-{{f}}+1))")
    each("n5", "Games against the opponent in the seasons that count", f'IF({{i}}=0,0,COUNTIFS({his("opponent")},{{t_rival}},{his("season")},">="&nbk_from))')
    # The rows of these games, the newest first: they do not stand side by side in the table
    met = []
    for j in range(GAMES):
        prev = f"${met[-1].letter}{{r}}" if met else None
        after = "INDEX(PlayerGames[opponent],{0}):INDEX(PlayerGames[opponent],{1})"
        cells = []
        for s in range(2 * TEN):
            at = {k: f"${c.letter}{s + 3}" for k, c in man.items()}
            rival = f"${team['rival'].letter}${3 + s // TEN}"
            from_ = at["f"] if j == 0 else f"{prev}+1"
            cells.append(f"=IF({at['n5']}<{j + 1},0,{from_}-1+MATCH({rival},{after.format(from_, at['l'])},0))")
        met.append(column(f"Against the opponent {j + 1}: row", cells))

    # The rows of the tables
    row: dict[str, Column] = {}

    def line(k: str, head: str, formula) -> None:
        cells = []
        for r, x in enumerate(LINES):
            group = GROUPS[x.group]
            text = formula(group) if callable(formula) else formula
            own = {"p_" + y: f"${c.letter}${x.slot + 3}" for y, c in man.items()} | {f"m{j}": f"${c.letter}${x.slot + 3}" for j, c in enumerate(met, 1)}
            cells.append("=" + text.format(line=r + 1, box=f"nbk_own{r + 1}", rival=f"${team['rival'].letter}${3 + x.slot // TEN}", **own, **{y: f"${c.letter}{r + 3}" for y, c in row.items()}))
        row[k] = column(head, cells)
    add = lambda group, one: "+".join(("" if w == 1 else f"{w}*") + one(c) for w, c in group.sums)
    line("on", "There is a player", "IF({p_i}=0,0,1)")
    line("own", "His own choice (0 = none)", f'IF({{box}}="",0,IFERROR(MATCH({_safe("{box}")},nbk_choices,0),0))')
    line("which", "The average that counts", "IF({own}=0,nbk_by_no,{own})")
    for k, head in enumerate(CHOICES[:4], 1):
        line(f"a{k}", f"Average: {head}", lambda g, k=k: f'IF({{p_n{k}}}=0,"",(' + add(g, lambda c: f'SUM({span(c, "{p_f}", f"{{p_f}}+{{p_n{k}}}-1")})') + f")/{{p_n{k}}})")
    of = lambda c: span(c, "{p_f}", "{p_l}")
    line("a5", f"Average: {CHOICES[4]}", lambda g: 'IF({p_n5}=0,"",(' + add(g, lambda c: f'SUMIFS({of(c)},{of("opponent")},{{rival}},{of("season")},">="&nbk_from)') + ")/{p_n5})")
    line("n", "Games that count", "IF({on}=0,0,CHOOSE({which},{p_n1},{p_n2},{p_n3},{p_n4},{p_n5}))")
    line("a", "Their average", "IF({n}=0,0,CHOOSE({which},{a1},{a2},{a3},{a4},{a5}))")
    line("step", "Step", lambda g: {"ones": "1", "tens": str(LARGE_STEP), "yards": f"IF(MAX({{a1}}:{{a5}})<{LIMIT},{SMALL_STEP},{LARGE_STEP})"}[g.steps])
    for j in range(1, GAMES + 1):
        at = f"IF({{which}}=5,{{m{j}}},{{p_f}}+{j - 1})"
        line(f"v{j}", f"Game {j}", lambda g, at=at, j=j: f'IF({{n}}<{j},"",' + add(g, lambda c: f"INDEX(PlayerGames[{c}],{at})") + ")")
    values = f"{{v1}}:{{v{GAMES}}}"
    line("g", "Green: so many steps (0 = none)", "IF({n}=0,0,MAX(0,INT({a}/{step})))")
    line("hg", "Reached green", f'IF({{g}}=0,0,COUNTIF({values},">="&{{g}}*{{step}}))')
    line("k", "Games a safer step needs", "MAX({hg}+1,INT((6*{n}+9)/10))")               # more often than green, and at least 60% of n
    line("s", "Safer: so many steps (0 = none)", f"IF({{n}}=0,0,IF({{k}}>{{n}},0,MAX(0,MIN(MAX(1,{{g}}),INT(LARGE({values},{{k}})/{{step}})))))")
    line("mid", "First step around the averages", lambda g: "1" if g.shown < 10 else f"MAX(1,INT(ROUND((MIN({{a1}}:{{a5}})+MAX({{a1}}:{{a5}}))/2/{{step}},9))-{g.shown // 2 - 1})")
    line("first", "First step", lambda g: f"IF({{g}}=0,IF({{s}}=0,{{mid}},1),MAX(1,MIN(MAX({{mid}},{{g}}+{2 - g.shown}),IF(AND({{s}}>0,{{s}}>={{g}}+{2 - g.shown}),{{s}},{{g}}))))")
    line("hs", "Reached safer", f'IF({{s}}=0,0,COUNTIF({values},">="&{{s}}*{{step}}))')
    for k, hits, name in (("g", "hg", "green"), ("s", "hs", "safer")):           # the texts of the pick list
        none, dash = ('"none"', '"–"') if k == "g" else ('IF({same},"same","none")', 'IF({same},{hg}&" of "&{n},"–")')          # same: no step to the left was reached more often than green
        same = "AND({g}>0,10*{hg}>=6*{n})"
        line("t" + k, f"Text: {name}", f'IF({{n}}=0,"–",IF({{{k}}}=0,{none.replace("{same}", same)},{{{k}}}*{{step}}&"+"))')
        line("r" + k, f"Text: reached {name}", f'IF({{{k}}}=0,{dash.replace("{same}", same)},{{{hits}}}&" of "&{{n}})')
    line("no", "Its number, if there is a player", 'IF({on}=0,"",{line})')
    return Calc(team, man, row, choices)


# ---------------------------------------------------------------- the top
def _head(page: Page, calc: Calc) -> None:
    label = page.fmt(bold=True, align="right", indent=1, valign="vcenter")
    page.set_row(BOXES, 21)
    for c, text, end in ((PLAYER, "Game", None), (8, "Highlight by", None), (11, "Against opponent", 12)):
        page.write(BOXES, c, text, label, end)
    page.pick("nbk_game", BOXES, 2, None, "=nbk_games", "Pick a game from the list, or clear the cell: then the next game counts.", last=6)
    page.pick("nbk_by", BOXES, 9, CHOICES[USUAL - 1], "=nbk_choices", "Pick one of the five averages from the list.", last=10)
    page.pick("nbk_vs", BOXES, 13, SEASONS[USUAL_SEASONS - 1][0], "=nbk_seasons", "Pick from the list how far back the games against the opponent go.", last=14)
    own = page.value("nbk_owns", f'=COUNTIF({calc.row["own"].area},">0")', "Rows with a choice of their own")
    page.write(BOXES, 15, f'=IF({own}=0,"",{own}&IF({own}=1," row has its"," rows have their")&" own choice")', page.fmt(bold=True, indent=1, valign="vcenter"))
    up = lambda c: f"INDEX(Upcoming[{c}],nbk_g)"
    played, why = calc.team["played"], calc.man["why"]
    page.value("nbk_bad", f'=COUNTIF({why.area},">0")', "Swaps that do not count")
    page.value("nbk_bad_no", f'=IF(nbk_bad=0,0,IFERROR(MATCH(1,{why.area},0),99))', "The first that is not found")
    page.value("nbk_bad_two", f'=IF(nbk_bad=0,0,IFERROR(MATCH(2,{why.area},0),99))', "The first that is a main player or chosen above")
    wanted = page.column("Swap for, as typed", [f'=IF(nbk_swap{s + 1}="","",nbk_swap{s + 1}&"")' for s in range(2 * TEN)])
    position = page.column("Its position", [SLOTS[s % TEN][0] for s in range(2 * TEN)])
    code = calc.team["code"]
    bad = (f'IF(nbk_bad=0,"","Swap for "&{wanted.pick("MIN(nbk_bad_no,nbk_bad_two)")}&" does not count: "&IF(nbk_bad_two<nbk_bad_no,"a main player already, or chosen above","not a "&{position.pick("nbk_bad_no")}&" of "&IF(nbk_bad_no>{TEN},{code.at(4)},{code.at(3)})&" who played lately")'
           '&"."&IF(nbk_bad=1,"",IF(nbk_bad=2,"  One more does not count."," "&" "&(nbk_bad-1)&" more do not count.")))')
    page.message(SAYS, PLAYER, (
        'IF(g_listed=0,"No coming games in this copy.",IF(nbk_g=0,"This game is not in the list any more. Pick another one, or clear the box for the next game.",'
        f'IF(IF({up("gameday")}="",FALSE,{up("gameday")}<TODAY()),"The date of this game has passed. The result is not in this copy.  ","")'
        '&IF(g_next>g_cur,"Before week 1 of "&g_next&": players and numbers are those of "&g_cur&".  ",'
        f'IF(MIN({played.area})<7,"Early in the season: Last 3, 5 and 7 can also count games of "&(g_cur-1)&".  ",""))&{bad}))'))
    page.write(HEAD - 1, PLAYER, f'=IF(OR(g_listed=0,nbk_g=0),"",{up("away")}&IF({up("neutral")}=1," v "," at ")&{up("home")}&", "&{up("kickoff")}&IF({up("gametime")}="",""," ET")&IF({up("neutral")}=1,", neutral site","")&IF(nbk_game="","  (the next game)",""))',
               page.fmt(bold=True, indent=1, valign="vcenter"))
    # What the colors mean
    text = page.fmt(valign="vcenter")
    page.set_row(LEGEND, 21)
    sample = page.fmt(bg_color=palette.CARD, align="center", valign="vcenter")
    page.write(LEGEND, PLAYER, "80+  2/5:  80 or more, reached in 2 of 5 games", text)
    for c, look, words in ((6, _GREEN, "his average reaches it; see how often"), (11, _SAFE, "safer: the next step to the left that he reached more often than green, in at least 60% of these games")):
        page.write(LEGEND, c, "80+  2/5" if c == 6 else "60+  4/5", sample, 7 if c == 6 else None)
        page.rule((LEGEND, c, LEGEND, 7 if c == 6 else c), "=TRUE", **look)
        page.write(LEGEND, 8 if c == 6 else 12, words, page.fmt(indent=1, valign="vcenter"))
    page.write(LEGEND, PICK - 1, None)
    page.write(JUMP, PLAYER, "Jump to", label)
    look = page.fmt(font_color=LINK, underline=True, bg_color=LINK_FILL, align="center", border=1, border_color="white", font_size=10)
    spans = ((2, 3), (4, 4), (5, 6), (7, 7), *((c, c) for c in range(8, 18)))
    for g, (c, end) in enumerate(spans):
        page.write(JUMP, c, GROUPS[g].short, look, end)
        page.grid.link(cell(JUMP, c), page.tab.name, cell(BARS[g], PLAYER), GROUPS[g].name)


_GREEN = {"bg_color": palette.GOOD, "font_color": palette.GOOD_TEXT, "bold": True, **{s + e: v for s in ("left", "right", "top", "bottom") for e, v in (("", 1), ("_color", palette.GOOD_TEXT))}}
_SAFE = {"bold": True, **{s + e: v for s in ("left", "right", "top", "bottom") for e, v in (("", 3), ("_color", palette.AWAY))}}
_CLEAN = {"bg_color": palette.PAGE, "font_color": palette.PAGE, "num_format": ";;;", **{s + e: v for s in ("left", "right", "top", "bottom") for e, v in (("", 1), ("_color", palette.PAGE))}}


# ---------------------------------------------------------------- the players
def _players(page: Page, calc: Calc) -> None:
    dark = lambda color: page.fmt(bg_color=color, font_color="white", bold=True, font_size=12, indent=1, valign="vcenter")
    head = lambda **o: page.fmt(bg_color=BLUE, bold=True, **o)
    for r in range(HEAD, NOTES):                         # one height: the pick list stands beside all tables
        page.set_row(r, 18)
    for b, (name, position, box, end, counts) in enumerate((AWAY, HOME)):
        t = calc.team["t"].at(3 + b)
        page.write(HEAD, name, f'=IF({t}=0,"{("Away team", "Home team")[b]}",INDEX(t_label,{t})&"{("  (away)", "  (home)")[b]}")', dark((palette.AWAY, palette.HOME)[b]), counts)
        for c, text, last in ((name, "Main player", position - 1), (position, "Pos.", None), (box, "Swap for", end), (counts, "Counts", None)):
            page.write(MEN - 1, c, text, head(indent=1) if c in (name, box) else head(align="center"), last if last and last > c else None)
        for i, (p, _) in enumerate(SLOTS):
            r, s = MEN + i, b * TEN + i
            main, why = calc.man["main"].at(3 + s), calc.man["why"].at(3 + s)
            line = band(0)
            page.write(r, name, f'=IF({t}=0,"",IF({main}=0,"none in the last {LATELY} games",INDEX(nba_players,{main})))', page.fmt(**{**line, "bg_color": (palette.AWAY_TINT, palette.HOME_TINT)[b]}, indent=1), position - 1 if position - 1 > name else None)
            page.write(r, position, p, page.fmt(**line, align="center"))
            page.pick(f"nbk_swap{s + 1}", r, box, None, f"=nbk_{('away', 'home')[b]}_{p.lower()}", f"Pick a {p} of this team from the list, or clear the cell.", last=end)
            page.write(r, counts, f'=IF(nbk_swap{s + 1}="","",IF({t}=0,"",IF({why}=0,"✓ yes","✗ no")))', page.fmt(**line, align="center"))
        page.table(HEAD, MEN, MEN + TEN - 1, name, counts, (position, counts) if b == 0 else (name, position, counts))          # a yellow box has its own edge
        for sign, good in (("✓", True), ("✗", False)):
            page.mark((MEN, counts, MEN + TEN - 1, counts), f'=LEFT({cell(MEN, counts)},1)="{sign}"', good)


# ---------------------------------------------------------------- the tables
def _tables(page: Page, calc: Calc) -> None:
    head = page.fmt(bg_color=BLUE, bold=True, align="center")
    center = {**band(0), "align": "center"}
    for g, group in enumerate(GROUPS):
        bar, rows = BARS[g], [(r, x) for r, x in enumerate(LINES) if x.group == g]
        dark = {"bg_color": NAVY, "font_color": "white", "valign": "vcenter"}
        page.write(bar, PLAYER, group.name, page.fmt(**dark, bold=True, font_size=13), 7)
        page.write(bar, 8, group.note or None, page.fmt(**dark, italic=True), RIGHT - 2)
        page.write(bar, RIGHT - 1, "Back to top  ↑", page.fmt(font_color=LINK, bg_color=LINK_FILL, underline=True, align="center", valign="vcenter"), RIGHT)
        page.grid.link(cell(bar, RIGHT - 1), page.tab.name, "B1", "Back to top")
        for c, text in enumerate(("Player", "Team", "Season", "Last 3", "Last 5", "Last 7", "vs opp.", "Highlight by"), start=PLAYER):
            page.write(bar + 1, c, text, page.fmt(bg_color=BLUE, bold=True, indent=1) if c == PLAYER else head)
        page.write(bar + 1, STEPS, "Milestones, and how often he reached them", head, RIGHT)
        for r, x in rows:
            of, his = {k: c.at(3 + r) for k, c in calc.row.items()}, {k: c.at(3 + x.slot) for k, c in calc.man.items()}
            home = x.slot >= TEN
            page.write(x.row, PLAYER, f"={his['name']}", page.fmt(**{**band(0), "bg_color": palette.HOME_TINT if home else palette.AWAY_TINT}, indent=1))
            page.write(x.row, TEAM, f'=IF({of["on"]}=0,"",{calc.team["code"].at(3 + home)})', page.fmt(**center))
            for k in range(1, 6):
                empty = f'IF({of["on"]}=0,"","–")' if k == 5 else '""'
                page.write(x.row, MEANS + k - 1, f'=IF({of[f"a{k}"]}="",{empty},{of[f"a{k}"]})', page.fmt(**center, num_format="0.0"))
                page.write(x.row, N + k - 1, f'={his[f"n{k}"]}')
            page.pick(f"nbk_own{r + 1}", x.row, BY, None, "=nbk_choices", "Pick one of the five averages, or clear the cell: then the box at the top counts.")
            values = f"{of['v1']}:${calc.row[f'v{GAMES}'].letter}${3 + r}"
            for j in range(10):
                number = f"({of['first']}+{j})*{of['step']}"
                page.write(x.row, STEPS + j, f'=IF({of["on"]}=0,"",{number}&"+"&IF({of["n"]}=0,"","  "&COUNTIF({values},">="&{number})&"/"&{of["n"]}))' if j < group.shown else None, page.fmt(**center))
            place = lambda k: f'=IF({of[k]}=0,0,MAX(0,{of[k]}-{of["first"]}+1))'
            for c, formula in ((ON, f'={of["on"]}'), (WHICH, f'={of["which"]}'), (GREEN, place("g")), (SAFE, place("s"))):
                page.write(x.row, c, formula)
        page.table(bar, rows[0][1].row, rows[-1][1].row, PLAYER, RIGHT, (MEANS, STEPS))
    # One set of rules for all tables: the cells that they read are empty in the headings
    first, last = LINES[0].row, LINES[-1].row
    here = lambda c: "$" + cell(first, c)
    page.rule((first, PLAYER, last, RIGHT), f"=AND(ISNUMBER({here(ON)}),{here(ON)}=0)", **_CLEAN)                     # no such player: before all others
    # Each case has a rule of its own: some programs use only the first that fits
    for k in range(1, 6):
        where, counts, few = (first, MEANS + k - 1, last, MEANS + k - 1), f"{here(WHICH)}={k}", f"ISNUMBER({here(N + k - 1)}),{here(N + k - 1)}<{FEW}"
        page.rule(where, f"=AND({counts},{few})", bold=True, underline=True, italic=True, font_color=palette.FEW)
        page.rule(where, f"={counts}", bold=True, underline=True)
        page.rule(where, f"=AND({few})", italic=True, font_color=palette.FEW)
    for j in range(10):
        where, green, safe = (first, STEPS + j, last, STEPS + j), f"{here(GREEN)}={j + 1}", f"{here(SAFE)}={j + 1}"
        page.rule(where, f"=AND({green},{safe})", **{**_GREEN, **_SAFE})
        page.rule(where, f"={green}", **_GREEN)
        page.rule(where, f"={safe}", **_SAFE)


# ---------------------------------------------------------------- the pick list
def _pick_list(page: Page, calc: Calc) -> None:
    page.write(HEAD, PICK, "Pick list", page.fmt(bg_color=NAVY, font_color="white", bold=True, font_size=13, valign="vcenter"), LAST)
    for c, text in enumerate(("Player", "Team", "Statistic", "By average", "Reached", "Safer", "Reached"), start=PICK):
        page.write(MEN - 1, c, text, page.fmt(bg_color=BLUE, bold=True, **({"indent": 1} if c in (PICK, PICK + 2) else {"align": "center"})))
    no = calc.row["no"]
    count = page.value("nbk_rows", f"=COUNT({no.area})", "Rows with a player")
    at = page.column("Pick list: row", [f"=IF({k}>{count},0,SMALL({no.area},{k}))" for k in range(1, ROWS + 1)])
    names = page.column("Statistic", [GROUPS[x.group].name for x in LINES])
    slot = page.column("Its player", [x.slot + 1 for x in LINES])
    center = {**band(0), "align": "center"}
    for k in range(ROWS):
        r, i = MEN + k, at.at(3 + k)
        of = lambda column: column.pick(i)
        his = of(slot)
        for c, (formula, look) in enumerate((
                (calc.man["name"].pick(his), {**band(0), "bg_color": palette.HOME_TINT, "indent": 1}), (f"IF({his}>{TEN},{calc.team['code'].at(4)},{calc.team['code'].at(3)})", center),
                (of(names), {**band(0), "indent": 1}), (of(calc.row["tg"]), {**center, "bold": True, "font_color": palette.GOOD_TEXT}), (of(calc.row["rg"]), center),
                (of(calc.row["ts"]), {**center, "bold": True}), (of(calc.row["rs"]), center)), start=PICK):
            page.write(r, c, f'=IF({i}=0,"",{formula})', page.fmt(**look))
    last = MEN + ROWS - 1
    page.table(HEAD, MEN, last, PICK, LAST, (PICK + 2, PICK + 3, PICK + 5))
    first = "$" + cell(MEN, PICK)
    page.rule((MEN, PICK, last, LAST), f'={first}=""', **_CLEAN)
    # The end of each statistic: a dark line. Excel offers no thick one here, and the place moves when a team has fewer players
    side, end, line = f"${cell(MEN, SIDE)}", f"${cell(MEN, END)}=1", {"bottom": 1, "bottom_color": palette.COLUMN_LINE}
    for k in range(ROWS):
        statistic = "$" + cell(MEN + k, PICK + 2)
        page.write(MEN + k, SIDE, f'=IF({at.at(3 + k)}=0,0,IF({slot.pick(at.at(3 + k))}>{TEN},0,{1 + k % 2}))')          # 1 and 2: the away team, every second row darker
        page.write(MEN + k, END, f'=IF({statistic}="",0,IF({statistic}={"$" + cell(MEN + k + 1, PICK + 2)},0,1))' if k < ROWS - 1 else f'=IF({statistic}="",0,1)')
    for n, tint in ((1, palette.AWAY_TINT), (2, palette.LIGHT[palette.AWAY_TINT])):
        page.rule((MEN, PICK, last, PICK), f"=AND({side}={n},{end})", bg_color=tint, **line)
        page.rule((MEN, PICK, last, PICK), f"={side}={n}", bg_color=tint)
    page.rule((MEN, PICK, last, LAST), f"={end}", **line)


def _notes(page: Page) -> None:
    for i, text in enumerate((
            "Green is his average, not the likely number: one very good game lifts an average, so he often misses a green step. Look at how often he reached it.",
            "3 of 5 is a small sample, not a probability of 60%. A few games say little about the next one. Slanted: fewer than 3 games.",
            "Average below the first step: no green. The safer step can then be the first one, such as 1+ touchdown in 3 of 5 games.",
            "\"same\" in the pick list: no lower step was reached more often than green, for example when he reached green in 5 of 5 games. A safer step too far to the left for the ten steps shown is only in the pick list.",
            f"Main players: the most chances (passes, runs, targets, kicks) in the last {WEEKS} games of the team, among those who played in its last {LATELY} games, as on {tab_names.PROPS_TEAM}. This workbook knows nothing about injuries: use Swap for.",
            "Season and Last 3, 5, 7: games he played, regular season and playoffs. A player without any statistic in a game is not in the data for it.",
            "Against opponent: all games against this team in the seasons that you choose, also with an earlier team. The present season counts as one of them.",
            f"Yards go in steps of {LARGE_STEP}. For runs and catches in steps of {SMALL_STEP}, when none of his five averages reaches {LIMIT}. The longest catch, run or pass is not in the data.",
            "History, not advice.")):
        page.write(NOTES + i, PLAYER, text, page.note)


TAB = Tab(tab_names.MILESTONES, "nbk", write)
