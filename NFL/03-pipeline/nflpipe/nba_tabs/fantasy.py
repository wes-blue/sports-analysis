"""``My Fantasy Team``: which weeks leave lineup slots empty, whom to drop, whom to add.

How the best lineup of a week is found: from the best player to the worst, each takes a slot of his own position while one is free,
otherwise a FLEX slot (RB, WR or TE) while one is free, otherwise he sits. This is truly the best lineup, because every player has one
position: the slots of a position go to its best players, and FLEX to the best ones left. ``tests/nba_fantasy_oracle.py`` tries out
every lineup and must agree.

- When a starter leaves, the best player on the bench of his position moves up, or the best RB, WR or TE if a FLEX slot can be freed.
- A new player pushes out the weakest starter in his way: at his position, and with FLEX also at the positions that fill it.
- A team that has already played this week: its players stay where the best lineup had them. They cost nothing and add nothing.
"""

from __future__ import annotations

from .. import palette, tab_names
from .shared import (BLUE, FEW, INPUT, INPUT_EDGE, NAVY, NOTE, NUMBER, PANEL, SHARED, TEAMS, TYPE_A_NAME, WARNING, Column, Page, Tab, area,
                     cell, number, span)

MINE, TAKEN, POOL, ADDS = 18, 200, 1000, 15              # my players, taken players, players of the last two seasons, suggestions
SHOWN, WEEKS, COMING = 10, 20, 300                       # weeks on the tab at most, weeks of a season at most, rows of Upcoming
MOST = 3                                                 # D/STs, and kickers, among the suggestions for all positions
LONG = 3                                                 # games missed in a row from which a player may be injured
PLAYED = "Already played"
NEVER = "1000000000"                                            # no score beats this
# Score: the season average, with last season's average as so many more games; and the weight of the last 5 games. Chosen with the
# games of 2023 to 2026, where it is close to the best of 28 such rules, as it is in 2019 to 2022. tests/test_nba_fantasy.py measures it
# against the plain season average.
OLD_GAMES, NEWEST, WEIGHT = 4, 5, 0.2
POSITIONS = (("QB", "QB", "quarterback", 12), ("RB", "RB", "running back", 30), ("WR", "WR", "wide receiver", 30), ("TE", "TE", "tight end", 12),
             ("DST", "D/ST", "D/ST", 12), ("K", "K", "kicker", 12))      # code, on the tab, in a sentence, usual starters in a league of 12
FLEXIBLE = (2, 3, 4)                                     # RB, WR and TE in the list above, counted from 1
SLOTS = (("QB", "Quarterbacks: QB", 1), ("RB", "Running backs: RB", 2), ("WR", "Wide receivers: WR", 2), ("TE", "Tight ends: TE", 1), ("FLEX", "FLEX: RB, WR or TE", 1),
         ("DST", "Defenses: D/ST", 1), ("K", "Kickers: K", 1), ("BENCH", "Bench", 7))

# The tab: yellow cells in columns B to D, what was understood in E, results from G on
NAME, POS, OUT, CHECK, GAP, WHO, WHERE, M1, D1 = 1, 2, 3, 4, 5, 6, 7, 8, 14
LAST = D1 + SHOWN - 1
COUNTED = LAST + 1                                       # hidden: games of the player in this row, for the grey numbers
FIRST_WEEK, WEEK_COUNT, PLAYERS = 7, 8, 10               # rows, counted from 0
SLOT = PLAYERS + MINE + 2
SCORING = SLOT + len(SLOTS) + 2
GONE = SCORING + 5
WEEK = 6                                                 # the first row of the three results
DROPS = WEEK + 5 + MINE + 3
SUGGESTED = DROPS + 3 + MINE + 3


def here(row: int, col: int) -> str:
    return f"{tab_names.at(tab_names.FANTASY)}{cell(row, col, True, True)}"


class Sheet:
    """The columns of the hidden sheet. ``self.x[...]`` holds them by a short name; a list of columns is one for each week shown."""

    def __init__(self, page: Page) -> None:
        self.page, self.x = page, {}

    def add(self, key: str, head: str, rows: int, formula) -> Column:
        """``formula(i, r)`` for row i (from 0), r as Excel counts. Cells of this sheet need no sheet name, which keeps the file small."""
        own = f"'{self.page.tab.name} calc'!"
        cells = [formula(i, i + 3) for i in range(rows)]
        self.x[key] = self.page.column(head, [c.replace(own, "") if isinstance(c, str) else c for c in cells])
        return self.x[key]

    def weekly(self, key: str, head: str, rows: int, formula) -> None:
        """``formula(j, i, r)`` for week j of those shown."""
        self.x[key] = [self.add(key, f"{head}: week {j + 1} of those shown", rows, lambda i, r, j=j: formula(j, i, r)) for j in range(SHOWN)]

    def __getitem__(self, key: str):
        return self.x[key]

    def __call__(self, key: str, r: int | str) -> str:
        """The cell of a column in row r of this sheet."""
        return f"${self.x[key].letter}{r}"

    def across(self, key: str, r: int) -> str:
        """The weeks shown, in row r."""
        return f"${self.x[key][0].letter}{r}:${self.x[key][-1].letter}{r}"


def _clean(box: str) -> str:
    """A typed name for a search: names copied from web pages can hold hard spaces, and ``*``, ``?`` and ``~`` would find any name."""
    text = f'TRIM(SUBSTITUTE({box},CHAR(160)," "))'
    for sign in "~*?":
        text = f'SUBSTITUTE({text},"{sign}","~{sign}")'
    return f'=IF({box}="","",{text})'


def _is_whole(box: str, low: str, high: str) -> str:
    return f"IF(ISNUMBER({box}),AND({box}>={low},INT({box})<={high}),FALSE)"


def calculate(page: Page) -> Sheet:
    s = Sheet(page)
    _calendar(page, s)
    _league(page, s)
    _roster(page, s)
    _lineups(page, s)
    _adding(page, s)
    return s


def _calendar(page: Page, s: Sheet) -> None:
    """The rest of the regular season, by team and week. Nothing here follows the roster."""
    col = lambda name, i: f"INDEX(Upcoming[{name}],{i})"
    s.add("uw", "Coming games: week, if in the regular season", COMING,
          lambda i, r: f'=IF({i + 1}>nba_coming,"",IF(AND({col("season", i + 1)}=g_next,{col("season_type", i + 1)}="REG"),{col("week", i + 1)},""))')
    for key, side in (("ua", "away"), ("uh", "home")):
        s.add(key, f"Week and {side} team", COMING, lambda i, r, side=side: f'=IF({s("uw", r)}="","",{s("uw", r)}&"|"&{col(side, i + 1)})')
    first, count = here(FIRST_WEEK, POS), here(WEEK_COUNT, POS)
    page.value("nbf_next", f"=IF(COUNT({s['uw'].area})=0,0,MIN({s['uw'].area}))", "Next week of the regular season (0 = none)")
    page.value("nbf_last", f"=MIN({WEEKS},MAX({s['uw'].area}))", "Last week of the regular season")
    page.value("nbf_ready", "=AND(has_data,nbf_next>0)", "There is something to show")
    page.value("nbf_from", f"=IF({_is_whole(first, 'nbf_next', 'nbf_last')},INT({first}),nbf_next)", "First week shown")
    page.value("nbf_want", f"=IF(ISNUMBER({count}),MAX(1,MIN({SHOWN},INT({count}))),4)", "Weeks to look at, as typed")
    page.value("nbf_n", "=IF(nbf_ready,MIN(nbf_want,nbf_last-nbf_from+1),0)", "Weeks to look at, as far as the season goes")
    s.add("code", "Team", TEAMS + 1, lambda i, r: f"=INDEX(t_code,{i + 1})" if i < TEAMS else "-")

    def game(w: int, r: int) -> str:
        """"@KC", "KC" at home or in a neutral stadium, "" for a week off, with * if it has been played."""
        code, first_row = s("code", r), f"INDEX(t_first,{r - 2})"
        rows = lambda c: span(c, first_row, f"{first_row}+INDEX(t_games,{r - 2})-1", "TeamGames")
        found = {side: f'MATCH("{w}|"&{code},{s[key].area},0)' for side, key in (("away", "ua"), ("home", "uh"))}
        at = f'{first_row}+COUNTIFS({rows("season")},">"&g_next)+COUNTIFS({rows("season")},g_next,{rows("week")},">{w}")'
        past = (f'IF(COUNTIFS({rows("season")},g_next,{rows("week")},{w},{rows("season_type")},"REG")=0,"",'
                f'IF(INDEX(TeamGames[venue],{at})="Away","@","")&INDEX(TeamGames[opponent],{at})&"*")')
        return (f'=IF(OR(NOT(nbf_ready),{w}<nbf_next,{w}>nbf_last),"",IFERROR(IF(INDEX(Upcoming[neutral],{found["away"]})=1,"","@")&INDEX(Upcoming[home],{found["away"]}),'
                f'IFERROR(INDEX(Upcoming[away],{found["home"]}),{past})))')
    for w in range(1, WEEKS + 1):
        s.add(f"g{w}", f"Week {w}", TEAMS + 1, lambda i, r, w=w: game(w, r) if i < TEAMS else '=""')
    for j in range(SHOWN):
        page.value(f"nbf_w{j + 1}", f"=IF({j}<nbf_n,nbf_from+{j},0)", f"Week {j + 1} of those shown (0 = none)")
    s.weekly("game", "Game", TEAMS + 1, lambda j, i, r: f'=IF(nbf_w{j + 1}=0,"",INDEX({s("g1", r)}:{s(f"g{WEEKS}", r)},nbf_w{j + 1}))')
    s.weekly("has", "0 no game, 1 coming, 2 played", TEAMS + 1, lambda j, i, r: f'=IF(${s["game"][j].letter}{r}="",0,IF(RIGHT(${s["game"][j].letter}{r},1)="*",2,1))')
    s.weekly("teams", "Teams with a game", 1, lambda j, i, r: f'=COUNTIF({s["has"][j].area},">0")')


def _league(page: Page, s: Sheet) -> None:
    """Every player of this season and the last one, from A to Z, with his score. Nothing here follows the yellow cells either."""
    size = len(page.shop.calcs[SHARED].grid.cells) - 2       # as many as Player Lists has room for
    s.add("recent", "Player of the last two seasons: place in nba_players", size, lambda i, r: f'=IF({i + 1}>nba_count,"",IF(INDEX(nba_season,{i + 1})>=g_cur-1,{i + 1},""))')
    page.value("nbf_pool", f"=COUNT({s['recent'].area})", f"Players of the last two seasons (room for {POOL} here, for {size} in all)")
    add = lambda key, head, formula: s.add(key, head, POOL, lambda i, r: f'=IF({s("id", r)}="","",{formula(r)})')
    s.add("id", "Player: place in nba_players", POOL, lambda i, r: f'=IF({i + 1}>nbf_pool,"",SMALL({s["recent"].area},{i + 1}))')
    codes = "".join(f'IF(INDEX(nba_position,{{0}})="{code}",{n},' for n, (code, *_) in enumerate(POSITIONS, 1)) + "0" + ")" * len(POSITIONS)
    add("p", "Position", lambda r: codes.replace("{0}", s("id", r)))
    add("t", "Team", lambda r: f'IFERROR(MATCH(INDEX(nba_team,{s("id", r)}),t_code,0),{TEAMS + 1})')
    add("f", "First row in PlayerGames", lambda r: f'INDEX(nba_first,{s("id", r)})')
    add("l", "Last row", lambda r: f'INDEX(nba_last,{s("id", r)})')
    rows = lambda c, r: span(c, s("f", r), s("l", r))
    this = lambda r, season, kind: f'{rows("season", r)},{season},{rows("season_type", r)},"{kind}"'
    add("n", "Games this season", lambda r: f'COUNTIFS({this(r, "g_cur", "REG")})')
    add("sum", "Points this season", lambda r: f'ROUND(SUMIFS({rows("fantasy_points", r)},{this(r, "g_cur", "REG")}),2)')
    add("late", "Playoff games this season", lambda r: f'COUNTIFS({this(r, "g_cur", "POST")})')
    add("season", "Season average", lambda r: f'IF({s("n", r)}=0,"",ROUND({s("sum", r)}/{s("n", r)},4))')
    add("last5", f"Last {NEWEST} games", lambda r: f'IF({s("n", r)}=0,"",ROUND(AVERAGE({span("fantasy_points", s("f", r) + "+" + s("late", r), s("f", r) + "+" + s("late", r) + f"+MIN({NEWEST}," + s("n", r) + ")-1")}),9))')
    add("n0", "Games last season", lambda r: f'COUNTIFS({this(r, "g_cur-1", "REG")})')
    add("before", "Last season average", lambda r: f'IF({s("n0", r)}=0,"",ROUND(ROUND(SUMIFS({rows("fantasy_points", r)},{this(r, "g_cur-1", "REG")}),2)/{s("n0", r)},4))')
    add("score", "Score", lambda r: (
        f'IF({s("n", r)}=0,{s("before", r)},ROUND({1 - WEIGHT:g}*IF({s("n0", r)}=0,{s("season", r)},({s("sum", r)}+{OLD_GAMES}*{s("before", r)})/({s("n", r)}+{OLD_GAMES}))+{WEIGHT:g}*{s("last5", r)},4))'))

    def missed(r: int) -> str:
        """Games of his latest team with player statistics since his latest game, as on ``Props 1 Player``."""
        first = f'INDEX(t_first,{s("t", r)})'
        of = lambda c: span(c, first, f'{first}+INDEX(t_games,{s("t", r)})-1', "TeamGames")
        latest = lambda c: f'INDEX(PlayerGames[{c}],{s("f", r)})'
        return (f'IF({s("t", r)}>{TEAMS},0,COUNTIFS({of("season")},{latest("season")},{of("week")},">"&{latest("week")},{of("fp_off")},{NUMBER})'
                f'+COUNTIFS({of("season")},">"&{latest("season")},{of("fp_off")},{NUMBER}))')
    add("missed", "Games missed in a row", missed)
    add("place", f"Place at the position, without those who missed {LONG} or more", lambda r: (
        f'IF({s("score", r)}="","",IF({s("missed", r)}>={LONG},"",1+COUNTIFS({s["p"].area},{s("p", r)},{s["missed"].area},"<{LONG}",{s["score"].area},">"&{s("score", r)})))'))
    s.add("average", "Average of the usual starters by position", len(POSITIONS), lambda i, r: f'=IFERROR(AVERAGEIFS({s["score"].area},{s["p"].area},{i + 1},{s["place"].area},"<={POSITIONS[i][3]}"),"")')


def _roster(page: Page, s: Sheet) -> None:
    """The typed players, and then those who count, best first."""
    box = lambda row, i, col: here(row + i, col)
    s.add("text", "My players: as typed", MINE, lambda i, r: _clean(box(PLAYERS, i, NAME)))
    s.add("mine", "Place in nba_players", MINE, lambda i, r: f'=IF({s("text", r)}="",0,IFERROR(MATCH({s("text", r)},nba_players,0),0))')
    s.add("once", "Not typed before", MINE, lambda i, r: f'=IF({s("mine", r)}=0,0,IF(COUNTIF({s("mine", "$3")}:{s("mine", r)},{s("mine", r)})=1,1,0))')
    s.add("hurt", "Marked as injured", MINE, lambda i, r: f'=IF(TRIM({box(PLAYERS, i, OUT)})="",0,1)')
    s.add("row", "Row in the list of scores", MINE, lambda i, r: f'=IF({s("mine", r)}=0,0,IFERROR(MATCH({s("mine", r)},{s["id"].area},0),0))')
    s.add("worth", "Score", MINE, lambda i, r: f'=IF({s("row", r)}=0,"",INDEX({s["score"].area},{s("row", r)}))')
    s.add("on", "Counts", MINE, lambda i, r: f'=IF(AND({s("once", r)}=1,{s("hurt", r)}=0,ISNUMBER({s("worth", r)})),1,0)')
    above = lambda key, r: f'{s(key, "$2")}:{s(key, r - 1)}'
    s.add("rank", "Place by score", MINE, lambda i, r: f'=IF({s("on", r)}=0,0,1+COUNTIFS({s["on"].area},1,{s["worth"].area},">"&{s("worth", r)})+COUNTIFS({above("on", r)},1,{above("worth", r)},{s("worth", r)}))')
    s.add("away", "Taken by other teams: place in nba_players", TAKEN, lambda i, r: f'=IF({box(GONE, i, NAME)}="",0,IFERROR(MATCH({_clean(box(GONE, i, NAME))[1:]},nba_players,0),0))')

    number_in = lambda i: f"IF(ISNUMBER({box(SLOT, i, POS)}),MAX(0,INT({box(SLOT, i, POS)})),0)"
    where = {code: i for i, (code, *_) in enumerate(SLOTS)}
    s.add("slots", "Slots by position", len(POSITIONS), lambda i, r: "=" + number_in(where[POSITIONS[i][0]]))
    page.value("nbf_flex", "=" + number_in(where["FLEX"]), "FLEX slots")
    page.value("nbf_slots", f"=SUM({s['slots'].area})+nbf_flex", "Slots in the lineup")
    page.value("nbf_places", f"=nbf_slots+{number_in(where['BENCH'])}", "Places on the team")
    page.value("nbf_used", f"=COUNTIFS({s['once'].area},1,{s['hurt'].area},0)", "Places in use")
    page.value("nbf_count", f"=SUM({s['on'].area})", "My players that count")
    page.value("nbf_show", "=AND(nbf_ready,nbf_count>0)", "There is a team to show")
    page.value("nbf_dropped", _clean("nbf_drop"), "Whom to drop, as typed")
    page.value("nbf_d", f'=IF(nbf_dropped="",0,IFERROR(MATCH(MATCH(nbf_dropped,nba_players,0),{s["mine"].area},0),0))', "Row of the player to drop among my players (0 = nobody)")

    s.add("k", "My players, best first: row among my players", MINE, lambda i, r: f'=IFERROR(MATCH({i + 1},{s["rank"].area},0),0)')
    s.add("krow", "Row in the list of scores", MINE, lambda i, r: f'=IF({s("k", r)}=0,0,INDEX({s["row"].area},{s("k", r)}))')
    for key, head, source, none in (("kv", "Score", "score", "0"), ("kp", "Position", "p", "0"), ("kt", "Team", "t", str(TEAMS + 1))):
        s.add(key, head, MINE, lambda i, r, source=source, none=none: f'=IF({s("krow", r)}=0,{none},INDEX({s[source].area},{s("krow", r)}))')


def _flexible(p: str) -> str:
    return f"AND({p}>={FLEXIBLE[0]},{p}<={FLEXIBLE[-1]})"


def _lineups(page: Page, s: Sheet) -> None:
    """The best lineup of each week, what it loses without each player, and the lineup after the drop."""
    letter = lambda key, j: s[key][j].letter
    above = lambda c, r: f"${c}$2:${c}{r - 1}"
    s.weekly("kg", "My players: 0 no game, 1 coming, 2 played", MINE, lambda j, i, r: f'=INDEX({s["has"][j].area},{s("kt", r)})')

    def lineup(sits) -> object:
        """1 = in a slot of his position, 2 = in a FLEX slot, 0 = not in the lineup. ``sits``: when he is not looked at."""
        return lambda j, i, r: (f'=IF({sits(j, r)},0,IF(COUNTIFS({above(s["kp"].letter, r)},{s("kp", r)},${{column}}$2:${{column}}{r - 1},1)<INDEX({s["slots"].area},{s("kp", r)}),1,'
                                f'IF(AND({_flexible(s("kp", r))},COUNTIF(${{column}}$2:${{column}}{r - 1},2)<nbf_flex),2,0)))')
    s.weekly("in", "Lineup: 1 own slot, 2 FLEX", MINE, lineup(lambda j, r: f'OR(${letter("kg", j)}{r}=0,{s("kv", r)}<=0)'))
    s.weekly("bench", "Could move up: position", MINE, lambda j, i, r: f'=IF(AND(${letter("kg", j)}{r}=1,{s("kv", r)}>0,${letter("in", j)}{r}=0),{s("kp", r)},0)')
    s.weekly("next", "Best on the bench by position; then of RB, WR and TE", 7, lambda j, i, r: (
        f'=IFERROR(INDEX({s["kv"].area},MATCH({i + 1},{s["bench"][j].area},0)),0)' if i < 6 else f"=MAX(${{column}}{2 + FLEXIBLE[0]}:${{column}}{2 + FLEXIBLE[-1]})"))
    s.weekly("loss", "Points lost without the player", MINE, lambda j, i, r: (
        f'=IF(OR(${letter("in", j)}{r}=0,${letter("kg", j)}{r}=2),0,{s("kv", r)}-INDEX({s["next"][j].area},IF(COUNTIFS({s["kp"].area},{s("kp", r)},{s["in"][j].area},2)>0,7,{s("kp", r)})))'))
    s.add("lost", "Points lost, all weeks", MINE, lambda i, r: f'=ROUND(SUM({s.across("loss", r)}),4)')
    # A game that has been played costs nothing any more. That is no reason to drop the player, so he comes after all others
    s.add("done", "Has already played", MINE, lambda i, r: f'=IF(COUNTIF({s.across("kg", r)},2)>0,1,0)')
    s.add("order", "Points lost, to sort by", MINE, lambda i, r: f'={s("lost", r)}+1000000*{s("done", r)}')
    s.add("cheap", "Place, cheapest to drop first", MINE, lambda i, r: (
        f'=IF({s("k", r)}=0,0,1+COUNTIFS({s["k"].area},">0",{s["order"].area},"<"&{s("order", r)})+COUNTIFS({s("k", r + 1)}:{s("k", f"${MINE + 3}")},">0",{s("order", r + 1)}:{s("order", f"${MINE + 3}")},{s("order", r)}))'))
    s.add("games", "Games in these weeks", MINE, lambda i, r: f'=COUNTIF({s.across("kg", r)},">0")')
    s.add("starts", "In the lineup", MINE, lambda i, r: f'=COUNTIF({s.across("in", r)},">0")')
    page.value("nbf_dloss", f"=IF(nbf_d=0,0,IFERROR(INDEX({s['lost'].area},MATCH(nbf_d,{s['k'].area},0)),0))", "Points lost by the drop")
    # After the drop. Where the game has been played, the lineup of that team cannot change any more.
    s.weekly("in2", "Lineup after the drop", MINE, lineup(lambda j, r: (
        f'OR(${letter("kg", j)}{r}=0,{s("kv", r)}<=0,AND(${letter("kg", j)}{r}=1,{s("k", r)}=nbf_d),AND(${letter("kg", j)}{r}=2,${letter("in", j)}{r}=0))')))
    s.weekly("mark", "Starters who can still be replaced: 100 x position + number", MINE, lambda j, i, r: (
        f'=IF(AND(${letter("in2", j)}{r}>0,${letter("kg", j)}{r}=1),100*{s("kp", r)}+1+COUNTIFS({above(s["kp"].letter, r)},{s("kp", r)},${{column}}$2:${{column}}{r - 1},">0"),0)'))
    s.weekly("weak", "The weakest of them by position", 6, lambda j, i, r: (
        f'=IFERROR(INDEX({s["kv"].area},MATCH({100 * (i + 1)}+COUNTIFS({s["kp"].area},{i + 1},{s["mark"][j].area},">0"),{s["mark"][j].area},0)),{NEVER})'))

    def beat(j: int, i: int, r: int) -> str:
        """The score that a new player of position i + 1 must beat: 0 = a slot is empty."""
        own, all_in, weak = f'INDEX({s["slots"].area},{i + 1})', s["in2"][j].area, letter("weak", j)
        full = f'COUNTIFS({s["kp"].area},{i + 1},{all_in},1)>={own}'
        if i + 1 not in FLEXIBLE:
            return f"=IF({own}=0,{NEVER},IF({full},${weak}{r},0))"
        others = ",".join(f'IF(COUNTIFS({s["kp"].area},{q},{all_in},2)>0,${weak}{q + 2},{NEVER})' for q in FLEXIBLE)
        return f"=IF({own}+nbf_flex=0,{NEVER},IF(AND({full},COUNTIF({all_in},2)>=nbf_flex),MIN(${weak}{r},{others}),0))"
    s.weekly("beat", "Score to beat by position", 6, beat)
    s.weekly("need", "The same by team and position, if the game is still to come", 6 * (TEAMS + 1), lambda j, i, r: (
        f'=IF(INDEX({s["has"][j].area},{i // 6 + 1})=1,INDEX({s["beat"][j].area},{i % 6 + 1}),{NEVER})'))


def _adding(page: Page, s: Sheet) -> None:
    page.value("nbf_p", "=" + "".join(f'IF(nbf_pos="{label}",{n},' for n, (_, label, *_) in enumerate(POSITIONS, 1)) + "0" + ")" * len(POSITIONS), "Position asked for (0 = all)")
    page.value("nbf_limit", f"=IF(ISNUMBER(nbf_most),nbf_most,{NEVER})", "Highest score asked for")
    page.value("nbf_out", '=IF(nbf_long="Yes",9999,' + f"{LONG})", "From how many games missed in a row a player is left out")
    line = lambda r: f'6*({s("t", r)}-1)+{s("p", r)}'
    needs = lambda at: f'INDEX({s["need"][0].area},{at}):INDEX({s["need"][-1].area},{at})'
    # In each week where the score is higher than the one to beat, the difference counts
    s.add("added", "Points added", POOL, lambda i, r: (
        f'=IF({s("id", r)}="",0,IF({s("score", r)}="",0,IF(OR({s("p", r)}=0,{s("score", r)}<=0,{s("score", r)}>nbf_limit,AND(nbf_p>0,nbf_p<>{s("p", r)}),{s("missed", r)}>=nbf_out,'
        f'COUNTIF({s["mine"].area},{s("id", r)})+COUNTIF({s["away"].area},{s("id", r)})>0),0,'
        f'ROUND({s("score", r)}*COUNTIF({needs(line(r))},"<"&{s("score", r)})-SUMIFS({needs(line(r))},{needs(line(r))},"<"&{s("score", r)}),4))))'))
    s.add("value", "Points added, then score", POOL, lambda i, r: f'=IF({s("added", r)}>0,ROUND({s("added", r)}+ROUND({s("score", r)},2)/1000000,9),"")')
    few = [n for n, (code, *_) in enumerate(POSITIONS, 1) if code in ("DST", "K")]
    before = lambda r: f'COUNTIFS({s["p"].area},{s("p", r)},{s["value"].area},">"&{s("value", r)})+COUNTIFS({s("p", "$2")}:{s("p", r - 1)},{s("p", r)},{s("value", "$2")}:{s("value", r - 1)},{s("value", r)})'
    s.add("sort", f"Sort by: for all positions only the best {MOST} D/STs and kickers", POOL, lambda i, r: (
        f'=IF({s("value", r)}="","",IF(OR(nbf_p>0,{s("p", r)}<{min(few)}),{s("value", r)},IF({before(r)}<{MOST},{s("value", r)},"")))'))
    s.add("top", "Suggestions: sort by", ADDS, lambda i, r: f'=IF(nbf_ready,IFERROR(LARGE({s["sort"].area},{i + 1}),""),"")')
    # Equal ones from A to Z: the next one after the row above
    s.add("arow", "Row in the list of scores", ADDS, lambda i, r: (
        f'=IF({s("top", r)}="",0,IF({s("top", r)}={s("top", r - 1)},N(${{column}}{r - 1})+MATCH({s("top", r)},INDEX({s["sort"].area},N(${{column}}{r - 1})+1):{s["sort"].at(POOL + 3)},0),MATCH({s("top", r)},{s["sort"].area},0)))'))
    for key, head, source, none in (("av", "Score", "score", "0"), ("ap", "Position", "p", "1"), ("at", "Team", "t", str(TEAMS + 1))):
        s.add(key, head, ADDS, lambda i, r, source=source, none=none: f'=IF({s("arow", r)}=0,{none},INDEX({s[source].area},{s("arow", r)}))')
    s.add("agames", "Games to come", ADDS, lambda i, r: f'=COUNTIF({_across(s, "has", s("at", r))},1)')
    s.add("fills", "Fills an empty slot", ADDS, lambda i, r: "=COUNTIF(" + needs("6*(" + s("at", r) + "-1)+" + s("ap", r)) + ",0)")


def _across(s: Sheet, key: str, n: str) -> str:
    return f"INDEX({s[key][0].area},{n}):INDEX({s[key][-1].area},{n})"


# ---------------------------------------------------------------- the tab
def write(page: Page) -> None:
    page.title(LAST)
    page.set_column(0, 0, hidden=True)
    page.set_column(COUNTED, COUNTED, hidden=True)
    for first, last, width in ((NAME, NAME, 27), (POS, OUT, 9), (CHECK, CHECK, 23), (GAP, GAP, 1.5), (WHO, WHO, 25), (WHERE, WHERE, 11), (M1, D1 - 1, 8), (D1, LAST, 8)):
        page.set_column(first, last, width)
    _picks(page)
    s = calculate(page)
    _inputs(page, s)
    _summary(page, s)
    _week(page, s)
    _drops(page, s)
    _adds(page, s)
    _notes(page)


def _bar(page: Page, row: int, first: int, last: int, content, color: str = NAVY, **more) -> None:
    page.write(row, first, content, page.fmt(**{"bg_color": color, "font_color": "white", "bold": True, "valign": "vcenter", **more}), last if last > first else None)


def _header(page: Page, row: int, cells: list, first: int = WHO, rows: int = 2, left=(NAME, CHECK, WHO)) -> None:
    """Column heads in two rows, or in one. A text with "|" is split, any other goes in the last row."""
    for c, content in enumerate(cells, start=first):
        parts = ["", *content.split("|")][-2:] if isinstance(content, str) else [None, content]
        for i in range(rows):
            page.write(row + i, c, parts[i - rows], page.fmt(bg_color=BLUE, font_color="white", bold=True, align="left" if c in left else "center"))


def _type(page: Page, name: str, row: int, col: int, value=None, centered: bool = True) -> None:
    """A yellow cell for one of many. It gets no name in Excel, or the list of names would have hundreds."""
    page.shop.boxes[name] = page.tab.name, cell(row, col)
    page.write(row, col, page.shop.picks.get(name, value), page.fmt(locked=False, bg_color=INPUT, border=1, border_color=INPUT_EDGE, bold=True, align="center" if centered else "left"))


def _allow(page: Page, where: str, kind: str, rule: str, title: str, message: str, stop: bool = True, tip: tuple[str, str] | None = None) -> None:
    prompt = f' promptTitle="{tip[0]}" prompt="{tip[1]}"' if tip else ""
    page.grid.validations.append(f'<dataValidation {kind} allowBlank="1" showInputMessage="1"' + ' showErrorMessage="1"' * stop + f' errorTitle="{title}" error="{message}"{prompt} sqref="{where}">{rule}</dataValidation>')


def _whole(page: Page, where: str, low: int, high: int, message: str) -> None:
    _allow(page, where, 'type="whole"', f"<formula1>{low}</formula1><formula2>{high}</formula2>", "Not a number that fits", message)


def _picks(page: Page) -> None:
    """The yellow cells beside the suggestions. They have names, so they come before the calculations."""
    row = SUGGESTED
    page.pick("nbf_drop", row + 1, WHERE, None, f"={area(PLAYERS, NAME, PLAYERS + MINE - 1, NAME)}", "Pick one of your players, or clear the cell.", last=M1 + 1)
    page.pick("nbf_pos", row + 2, WHERE, "All", ["All", *(label for _, label, *_ in POSITIONS)], "Pick a position from the list.")
    page.pick("nbf_most", row + 1, M1 + 5, None, None, "Type a number, or clear the cell.")
    page.pick("nbf_long", row + 2, M1 + 5, "No", ["No", "Yes"], "Pick No or Yes.")


def _inputs(page: Page, s: Sheet) -> None:
    """Everything the reader types. What was understood is next to it."""
    bold, check = page.fmt(bold=True), page.fmt(font_color=NOTE, indent=1)
    first, count = (cell(r, POS, True, True) for r in (FIRST_WEEK, WEEK_COUNT))
    start = cell(PLAYERS, NAME)
    page.write(2, NAME, "Type your team in the yellow cells below.", page.fmt(bold=True, font_size=12, font_color=NAVY))
    page.write(3, NAME, "Everything else follows by itself. Column E says what was understood.", page.note)
    end = GONE + TAKEN - 1
    flags = s.add("flags", "Column E has a mark", end - FIRST_WEEK + 1, lambda i, r: f'=IF(LEFT({here(FIRST_WEEK + i, CHECK)},1)="◄",1,0)')
    page.value("nbf_flags", f"=SUM({flags.area})", "Cells marked in column E")
    page.value("nbf_typed", "=" + f'IF(COUNTIF({s["text"].area},"?*")>0,1,0)', "A name is typed")
    page.message(4, NAME, (
        'IF(nbf_next=0,"The regular season of "&g_cur&" is over. This tab works again when the next schedule is out.",'
        f'IF(nbf_typed=0,"Start here: pick your first player in cell {start}.",IF(nbf_flags>0,"Please look at the cells marked ◄ in column E.",'
        'IF(g_next>g_cur,"Season "&g_next&" has not begun. The scores are from "&g_cur&".",'
        'IF(nbf_n<nbf_want,"The regular season ends after week "&nbf_last&": "&nbf_n&IF(nbf_n=1," week is"," weeks are")&" left.","")))))'))
    page.rule((FIRST_WEEK, CHECK, end, CHECK), f'=LEFT({cell(FIRST_WEEK, CHECK)},1)="◄"', font_color=WARNING, bold=True)
    understood = lambda row, formula: page.write(row, CHECK, f'=IF(NOT(nbf_ready),"",{formula})', check)

    _bar(page, FIRST_WEEK - 1, NAME, OUT, "Which weeks", BLUE)
    _bar(page, FIRST_WEEK - 1, CHECK, CHECK, None, BLUE)
    page.write(FIRST_WEEK, NAME, "First week (blank: next week)", bold)
    _type(page, "nbf_first", FIRST_WEEK, POS)
    _whole(page, cell(FIRST_WEEK, POS), 1, WEEKS, "Type the number of a week, or clear the cell for the next week.")
    understood(FIRST_WEEK, f'IF({first}="","week "&nbf_from,IF({_is_whole(first, "nbf_next", "nbf_last")},"week "&nbf_from,IF(ISNUMBER({first}),"◄ only "&nbf_next&" to "&nbf_last&": takes "&nbf_from,"◄ no number: takes "&nbf_from)))')
    page.write(WEEK_COUNT, NAME, f"Weeks to look at (1 to {SHOWN})", bold)
    _type(page, "nbf_weeks", WEEK_COUNT, POS, 4)
    _whole(page, cell(WEEK_COUNT, POS), 1, SHOWN, f"Type a number from 1 to {SHOWN}.")
    until = 'IF(nbf_n<nbf_want,"only "&nbf_n&" left: ","")&"until week "&(nbf_from+nbf_n-1)'
    understood(WEEK_COUNT, f'IF(ISNUMBER({count}),IF(nbf_want={count},{until},"◄ 1 to {SHOWN}: takes "&nbf_want),"◄ no number: takes 4")')

    _header(page, PLAYERS - 1, ["My players", "Position", "Injured", "Understood as"], NAME, 1)
    names = "<formula1>nba_players</formula1>"
    _allow(page, f"{start}:{cell(PLAYERS + MINE - 1, NAME)} {cell(GONE, NAME)}:{cell(end, NAME)}", 'type="list"', names, "Not in the list", TYPE_A_NAME)
    _allow(page, f"{cell(PLAYERS, OUT)}:{cell(PLAYERS + MINE - 1, OUT)}", 'type="list"', '<formula1>"x"</formula1>', "Injured", "Type x, or clear the cell.", False,
           ("In the injured slot", "x: does not play and takes no place."))
    labels = lambda p: "".join(f'IF({p}={n},"{label}",' for n, (_, label, *_) in enumerate(POSITIONS, 1)) + '""' + ")" * len(POSITIONS)
    s.add("label", "Position and team", POOL, lambda i, r: f'=IF({s("id", r)}="","",{labels(s("p", r))}&IF({s("t", r)}>{TEAMS},"",", "&INDEX(t_code,{s("t", r)})))')
    for i in range(MINE):
        row, r = PLAYERS + i, i + 3
        name, out = cell(row, NAME, True, True), cell(row, OUT, True, True)
        at = lambda key: s[key].at(r)
        of = lambda key: f'INDEX({s[key].area},{at("row")})'
        _type(page, f"nbf_my{i + 1}", row, NAME, None, False)
        _type(page, f"nbf_out{i + 1}", row, OUT)
        plain = {"font_color": NOTE, "align": "center"}
        page.write(row, POS, f'=IF({at("mine")}=0,"",IF(INDEX(nba_position,{at("mine")})="DST","D/ST",INDEX(nba_position,{at("mine")})))', page.fmt(**plain))
        understood(row, (
            f'IF({at("text")}="",IF(TRIM({out})="","","◄ name missing"),IF({at("mine")}=0,"◄ name not found",IF({at("once")}=0,"◄ typed twice",IF({at("hurt")}=1,"injured: left out",'
            f'IF({at("worth")}="",IF({at("row")}=0,"◄ last game "&INDEX(nba_season,{at("mine")}),"◄ no score")&": left out",IF({of("t")}>{TEAMS},"◄ on no NFL team",'
            f'IF({of("missed")}>={LONG},"◄ missed "&{of("missed")}&": injured?",INDEX(t_label,{of("t")}))))))))'))

    _header(page, SLOT - 1, ["Lineup slots", "Number", None, '=IF(nbf_places=0,"",nbf_places&" places")'], NAME, 1)
    for i, (code, label, count_) in enumerate(SLOTS):
        box = cell(SLOT + i, POS, True, True)
        page.write(SLOT + i, NAME, label, bold)
        _type(page, f"nbf_slot_{code}", SLOT + i, POS, count_)
        understood(SLOT + i, f'IF(ISNUMBER({box}),IF({box}<0,"◄ takes 0",IF({box}=INT({box}),"","◄ takes "&INT({box}))),IF(TRIM({box})="","◄ blank counts as 0","◄ no number: 0"))')
    _whole(page, f"{cell(SLOT, POS)}:{cell(SLOT + len(SLOTS) - 1, POS)}", 0, MINE, f"Type a whole number from 0 to {MINE}.")

    _bar(page, SCORING - 1, NAME, CHECK, "Scoring", BLUE)
    page.write(SCORING, NAME, f"All points follow {tab_names.SCORING}.", bold)
    text = f"Change the points in {tab_names.SCORING}  →"
    page.write(SCORING + 1, NAME, text, page.fmt(font_color=palette.LINK, underline=True, bold=True))
    page.grid.link(cell(SCORING + 1, NAME), tab_names.SCORING, "B4", text)

    _header(page, GONE - 1, ["Not available", "taken by other teams", None, None], NAME, 1, (NAME, POS))
    for i in range(TAKEN):
        row, at = GONE + i, s["away"].at(i + 3)
        box = cell(row, NAME, True, True)
        _type(page, f"nbf_gone{i + 1}", row, NAME, None, False)
        understood(row, f'IF({box}="","",IF({at}=0,"◄ name not found",IF(COUNTIF({s["mine"].area},{at})>0,"◄ also on your team","")))')
    for first, rows, last in ((FIRST_WEEK, 2, POS), (PLAYERS, MINE, OUT), (SLOT, len(SLOTS), POS), (GONE, TAKEN, NAME)):
        page.two_yellows(first, first + rows - 1, NAME, last)


def _tile(page: Page, first: int, last: int, label, value, detail) -> None:
    _bar(page, 2, first, last, label, align="center")
    _bar(page, 3, first, last, value, PANEL, font_color=NAVY, font_size=16, align="center")
    _bar(page, 4, first, last, detail, PANEL, font_color="black", align="center", bold=False)


def _summary(page: Page, s: Sheet) -> None:
    """The three answers in one line each."""
    page.set_row(3, 25)
    page.set_row(5, 8)
    empty, weeks = (area(WEEK + n, D1, WEEK + n, LAST) for n in (3, 2))
    _tile(page, WHO, WHERE, "Empty lineup slots", f'=IF(nbf_show,SUM({empty})&" of "&nbf_slots*COUNT({empty}),"")',
          f'=IF(nbf_show,IF(SUM({empty})=0,"none in these weeks","most: "&MAX({empty})&" in week "&INDEX({weeks},MATCH(MAX({empty}),{empty},0))),IF(nbf_ready,"type your team",""))')
    drop, lost = cell(DROPS + 3, WHO), cell(DROPS + 3, WHERE)
    played = f'LEFT({cell(DROPS + 3, D1)},{len(PLAYED)})="{PLAYED}"'      # these come last: all have played
    span_ = '&nbf_n&IF(nbf_n=1," week"," weeks")'
    _tile(page, M1, D1 - 1, "Cheapest to drop", f'=IF({played},"",{drop}&"")', f'=IF({drop}="","",IF({played},"all have already played",IF({lost}=0,"costs nothing in ","costs "&FIXED({lost},1,TRUE)&" points in "){span_}))')
    add, more, now = (cell(SUGGESTED + 5, c) for c in (WHO, M1, M1 + 4))
    _tile(page, D1, LAST, '="Best player to add"&IF(nbf_d=0,""," after the drop")', f'=IF(nbf_typed=0,"",{add}&"")',
          f'=IF(OR(nbf_typed=0,{add}=""),"","adds "&FIXED({more},1,TRUE)&" points, fills "&{now}&IF({now}=1," empty slot"," empty slots"))')


def _week_heads(page: Page, row: int) -> None:
    """The weeks looked at. Unused columns keep the color of the page."""
    for j in range(SHOWN):
        for i, content in enumerate(('"Week"', f"nbf_w{j + 1}")):
            page.write(row + i, D1 + j, f'=IF(nbf_w{j + 1}>0,{content},"")', page.fmt(bold=True, align="center"))
    page.rule((row, D1, row + 1, LAST), f'={cell(row, D1, row_abs=True)}<>""', bg_color=BLUE, font_color=palette.on(BLUE))


def _bands(page: Page, top: int, rows: int, head: int) -> None:
    """The rows of the week columns, as far as they are used, like those of the table on their left. The hidden column A says which are highlighted."""
    used = f'{cell(head, D1, row_abs=True)}<>""'
    for i in range(rows):
        page.write(top + i, 0, i % 2)
    where = (top, D1, top + rows - 1, LAST)
    page.rule(where, f"=AND({used},{cell(top, 0, col_abs=True)}=1)", bg_color=palette.LIGHT[palette.CARD], bottom=1, bottom_color=palette.ROW_LINE)
    page.rule(where, f"={used}", bg_color=palette.CARD, bottom=1, bottom_color=palette.ROW_LINE)


def _grey(page: Page, top: int, rows: int, first: int, last: int, games) -> None:
    """Grey and slanted: averages of few games. The number of games is in a hidden column, because a conditional format reads only its own tab."""
    for i in range(rows):
        page.write(top + i, COUNTED, games(i + 3))
    page.few((top, first, top + rows - 1, last), f"=AND(ISNUMBER({cell(top, first)}),{cell(top, COUNTED, col_abs=True)}<{FEW})")


def _table(page: Page, head: int, top: int, rows: int, last: int, first_cut: int) -> None:
    """A result: bold lines before ``first_cut`` and before the weeks or the reasons."""
    page.table(head, top, top + rows - 1, WHO, last, (first_cut,) if last < D1 else (first_cut, D1), closed=last < D1)


LOOK = {"bg_color": palette.CARD, "align": "center"}


def _week(page: Page, s: Sheet) -> None:
    """Week by week: empty slots, then who plays (P) and who sits (S), the best players first."""
    row, top, first = WEEK, WEEK + 3, WEEK + 6
    _bar(page, row, WHO, LAST, "1   Which weeks leave slots empty")
    _header(page, row + 1, ["Best players first", "Position,|team", "Score", "Games", "Plays", "Sits", "Points", "Missed|in a row"])
    _week_heads(page, row + 1)
    lines = (("Empty slots", lambda j: f'nbf_slots-COUNTIF({s["in"][j].area},">0")', "0"), ("My players with a game", lambda j: f'COUNTIF({s["kg"][j].area},">0")', "0"),
             ("Points left on the bench", lambda j: f'ROUND(SUMIFS({s["kv"].area},{s["kg"][j].area},">0",{s["in"][j].area},0,{s["kv"].area},">0"),9)', "0.0"))
    for i, (label, formula, form) in enumerate(lines):
        look = {"bg_color": palette.CARD, "bold": True}
        for c in range(WHO, D1):
            page.write(top + i, c, label if c == WHO else None, page.fmt(**look))
        page.write(top + i, WHERE, f'=IF(nbf_show,SUM({area(top + i, D1, top + i, LAST)}),"")', page.fmt(**look, align="center", num_format=f'{form}" in all"'))
        for j in range(SHOWN):
            page.write(top + i, D1 + j, f'=IF(AND(nbf_show,nbf_w{j + 1}>0),IF({s["teams"][j].at(3)}=0,"-",{formula(j)}),"")', page.fmt(align="center", bold=True, num_format=form))
    for k in range(MINE):
        r, place, look = k + 3, first + k, LOOK
        known = f'AND(nbf_ready,{s["k"].at(r)}>0)'
        of = lambda key: f'INDEX({s[key].area},{s["krow"].at(r)})'
        page.write(place, WHO, f'=IF({known},INDEX(nba_players,{of("id")}),"")', page.fmt(**{**look, "align": "left"}, bold=True))
        page.write(place, WHERE, f'=IF({known},{of("label")},"")', page.fmt(**look))
        games, starts, value = s["games"].at(r), s["starts"].at(r), s["kv"].at(r)
        for c, (formula, form) in enumerate(((value, "0.0"), (games, "0"), (starts, "0"), (f"{games}-{starts}", "0"), (f"ROUND({starts}*{value},9)", "0.0"), (of("missed"), "0")), start=M1):
            page.write(place, c, f'=IF({known},{formula},"")', page.fmt(**look, num_format=form))
        for j in range(SHOWN):
            text = f'INDEX({s["game"][j].area},{s["kt"].at(r)})'
            page.write(place, D1 + j, f'=IF(AND({known},nbf_w{j + 1}>0),IF({text}="","BYE",IF({s["in"][j].at(r)}>0,"P ","S ")&{text}),"")', page.fmt(align="center"))
    where, at = (first, D1, first + MINE - 1, LAST), cell(first, D1)
    _grey(page, first, MINE, M1, M1, lambda r: f'=IF({s["krow"].at(r)}=0,"",INDEX({s["n"].area},{s["krow"].at(r)}))')
    page.mark(where, f'=LEFT({at},2)="S "', False)
    page.mark(where, f'=LEFT({at},2)="P "', True)
    page.rule(where, f'={at}="BYE"', font_color=WARNING, bold=True)
    here_ = cell(top, D1)
    page.mark((top, D1, top, LAST), f"=AND(ISNUMBER({here_}),{here_}>0)", False)
    page.rule((top, D1, top + 2, LAST), f'={cell(row + 1, D1, row_abs=True)}<>""', bg_color=palette.STRONG[palette.CARD], bottom=1, bottom_color=palette.ROW_LINE)
    _bands(page, first, MINE, row + 1)
    page.table(top, top, top + 2, WHO, D1 - 1, (M1,), range(top, top + 3), strong=True, closed=True)
    _table(page, row + 1, first, MINE, D1 - 1, M1)
    page.write(first + MINE, WHO, "P: plays.  S: sits, because better players fill the slots.  @: away.  *: already played.  BYE: no game.  Missed: games of the team without the player since the last one.", page.note)


def _drops(page: Page, s: Sheet) -> None:
    """Whom to drop, cheapest first."""
    row, top = DROPS, DROPS + 3
    _bar(page, row, WHO, LAST, '="2   Whom to drop: the cheapest first"&IF(nbf_n=0,"",IF(nbf_n=1,", in week "&nbf_from,", over weeks "&nbf_from&" to "&(nbf_from+nbf_n-1)))')
    _header(page, row + 1, ["Player", "Points|lost", "Score", "Season", "Last 5", "Last|season", "Against|position", "Missed|in a row", "Why", *[""] * (LAST - D1)], left=(WHO, D1))
    s.add("dk", "Cheapest first: row among the best", MINE, lambda i, r: f'=IFERROR(MATCH({i + 1},{s["cheap"].area},0),0)')
    s.add("drow", "Row in the list of scores", MINE, lambda i, r: f'=IF({s("dk", r)}=0,0,INDEX({s["krow"].area},{s("dk", r)}))')
    of = lambda key, r: f'INDEX({s[key].area},{s("drow", r)})'
    there = lambda head, key, formula: s.add(key, head, MINE, lambda i, r: f'=IF({s("dk", r)}=0,"",{formula(r)})')
    there("Against the usual starters", "dagainst", lambda r: f'IF(INDEX({s["average"].area},{of("p", r)})="","",ROUND({of("score", r)}-INDEX({s["average"].area},{of("p", r)}),9))')
    there("Games", "dgames", lambda r: f'INDEX({s["games"].area},{s("dk", r)})')
    there("Starts", "dstarts", lambda r: f'INDEX({s["starts"].area},{s("dk", r)})')
    fall = lambda r: f'ROUND({of("season", r)}-{of("last5", r)},0)'
    short = lambda r: f'ROUND(-{s("dagainst", r)},0)'
    there("Why: played", "y0", lambda r: f'IF(INDEX({s["done"].area},{s("dk", r)})=1,"{PLAYED}","")')
    there("Why: team", "y1", lambda r: f'IF({of("t", r)}>{TEAMS},"On no NFL team",IF({of("missed", r)}>=2,"Missed "&{of("missed", r)}&" in a row",""))')
    there("Why: sits", "y2", lambda r: f'IF(AND({s("dgames", r)}-{s("dstarts", r)}>=2,{s("dgames", r)}>=1,2*{s("dstarts", r)}<={s("dgames", r)}),"Sits "&({s("dgames", r)}-{s("dstarts", r)})&" of "&{s("dgames", r)}&" games","")')
    # 3 points say little for a D/ST with 200 a game: 10% must be missing as well
    there("Why: form", "y3", lambda r: f'IF({of("n", r)}<={NEWEST},"",IF(AND({fall(r)}>=3,{of("last5", r)}<=0.9*{of("season", r)}),"Last 5 down "&{fall(r)},""))')
    there("Why: position", "y4", lambda r: f'IF({s("dagainst", r)}="","",IF(AND({short(r)}>=3,-{s("dagainst", r)}>=0.1*INDEX({s["average"].area},{of("p", r)})),{short(r)}&" below the usual starter",""))')
    there("Why: else", "y5", lambda r: f'IF({s("dgames", r)}=0,"No games in these weeks","Plays "&{s("dstarts", r)}&" of "&{s("dgames", r)}&IF({s("dgames", r)}=1," game"," games"))')
    reasons = [f"y{n}" for n in range(5)]
    # Two reasons at most, the first ones
    there("Reasons before", "z", lambda r: "&".join(f'IF({s(y, r)}="","",{s(y, r)}&". ")' for y in reasons))
    there("Number of them", "zn", lambda r: "+".join(f'IF({s(y, r)}="",0,1)' for y in reasons))

    def why(r: int) -> str:
        first = s(reasons[-1], r)
        for y in reasons[-2::-1]:
            first = f'IF({s(y, r)}<>"",{s(y, r)},{first})'
        second = '""'
        for n in range(len(reasons) - 1, 0, -1):            # the second reason is y(n+1) when exactly one before it counts
            before = "+".join(f'IF({s(y, r)}="",0,1)' for y in reasons[:n])
            second = f'IF(AND({before}=1,{s(reasons[n], r)}<>""),". "&{s(reasons[n], r)},{second})'
        return f'IF({s("zn", r)}=0,{s("y5", r)},{first}&{second})'
    there("Why", "why", why)
    for i in range(MINE):
        r, line, look = i + 3, top + i, LOOK
        known = f'AND(nbf_ready,{s["dk"].at(r)}>0)'
        far = lambda key: f'INDEX({s[key].area},{s["drow"].at(r)})'
        page.write(line, WHO, f'=IF({known},INDEX(nba_players,{far("id")}),"")', page.fmt(**{**look, "align": "left"}, bold=True))
        shown = lambda x: f'=IF({cell(line, WHO, col_abs=True)}="","",{x})'
        for c, (formula, form) in enumerate((
            (f'INDEX({s["lost"].area},{s["dk"].at(r)})', "0.0"), (far("score"), "0.0"), (far("season"), "0.0"), (far("last5"), "0.0"), (far("before"), "0.0"),
            (s["dagainst"].at(r), "+0.0;-0.0;0.0"), (far("missed"), "0")), start=WHERE):
            page.write(line, c, shown(formula), page.fmt(**look, num_format=form, bold=c == WHERE))
        page.write(line, D1, shown(s["why"].at(r)), page.fmt(**{**look, "align": "left"}), LAST)
    five, season = cell(top, M1 + 2), cell(top, M1 + 1)
    _grey(page, top, MINE, M1, M1 + 2, lambda r: f'=IF({s["drow"].at(r)}=0,"",INDEX({s["n"].area},{s["drow"].at(r)}))')
    for sign, factor, arrow, good in ((">", 1.1, "▲", True), ("<", 0.9, "▼", False)):
        page.mark((top, M1 + 2, top + MINE - 1, M1 + 2), f"=AND(ISNUMBER({five}),ISNUMBER({season}),{five}{sign}={factor}*{season},{five}{sign}{season})", good, number(mark=arrow, room=""))
    _table(page, row + 1, top, MINE, LAST, WHERE)
    page.write(top + MINE, WHO, "Points lost: after your other players have moved up.  ▲ ▼ 10% above or below the season.  Against: the usual starters in a league of 12, that is the best 30 RB and WR and the best 12 of the others.", page.note)


def _adds(page: Page, s: Sheet) -> None:
    """Whom to add: the points a player brings in weeks when a slot is open or a weaker player would play."""
    row, top, bold, side = SUGGESTED, SUGGESTED + 5, page.fmt(bold=True), page.fmt(bold=True, align="right", indent=1)
    _bar(page, row, WHO, LAST, "3   Whom to add: the most points in your lineups in these weeks")
    page.write(row + 1, WHO, "After dropping", bold)
    page.write(row + 2, WHO, "Position", bold)
    page.write(row + 1, M1 + 2, "Score at most", side, M1 + 4)
    page.write(row + 2, M1 + 2, f"Include {LONG}+ missed", side, M1 + 4)
    note = page.fmt(font_color=NOTE, indent=1)
    page.write(row + 1, D1, (
        '=IF(NOT(nbf_ready),"",IF(AND(nbf_dropped<>"",nbf_d=0),"That player is not on your team. Nobody is dropped.",'
        'IF(nbf_d>0,"The drop costs "&FIXED(nbf_dloss,1,TRUE)&" points in these weeks.",IF(nbf_used<nbf_places,(nbf_places-nbf_used)&" of "&nbf_places&" places are free.",'
        '"Your "&nbf_places&" places are full. Pick whom to drop."))))'), note)
    page.rule((row + 1, D1, row + 1, D1), '=OR(AND(nbf_dropped<>"",nbf_d=0),AND(nbf_d=0,nbf_used>=nbf_places))', font_color=WARNING)
    page.write(row + 2, D1, ('=IF(NOT(nbf_ready),"",IF(AND(nbf_most<>"",NOT(ISNUMBER(nbf_most))),"Score at most: not a number. No limit.",'
                             f'IF({cell(top, WHO)}="","Nobody adds points in these weeks.",IF(nbf_p=0,"At most {MOST} D/STs and {MOST} kickers: pick a position to see all. Only stars? Set Score at most.",""))))'), note)
    _header(page, row + 3, ["Player", "Position,|team", "Points|added", "Net|gain", "Score", "Games", "Fills|empty", "Missed|in a row"])
    _week_heads(page, row + 3)
    for i in range(ADDS):
        r, line, look = i + 3, top + i, LOOK
        player = s["arow"].at(r)
        of = lambda key: f"INDEX({s[key].area},{player})"
        page.write(line, WHO, f'=IF({player}>0,INDEX(nba_players,{of("id")}),"")', page.fmt(**{**look, "align": "left"}, bold=True))
        page.write(line, WHERE, f'=IF({player}>0,{of("label")},"")', page.fmt(**look))
        for c, (source, form) in enumerate(((of("added"), "0.0"), (f'ROUND({of("added")}-nbf_dloss,9)', "+0.0;-0.0;0.0"), (s["av"].at(r), "0.0"), (s["agames"].at(r), "0"), (s["fills"].at(r), "0"), (of("missed"), "0")), start=M1):
            page.write(line, c, f'=IF({player}>0,{source},"")', page.fmt(**look, num_format=form, bold=c == M1))
        for j in range(SHOWN):
            text, beat = f'INDEX({s["game"][j].area},{s["at"].at(r)})', f'INDEX({s["beat"][j].area},{s["ap"].at(r)})'
            page.write(line, D1 + j, f'=IF(AND({player}>0,nbf_w{j + 1}>0),IF({text}="","BYE",IF(INDEX({s["has"][j].area},{s["at"].at(r)})=2,{text},IF({beat}=0,"+ ",IF({s["av"].at(r)}>{beat},"P ","S "))&{text})),"")',
                       page.fmt(align="center"))
    where, at = (top, D1, top + ADDS - 1, LAST), cell(top, D1)
    _grey(page, top, ADDS, M1 + 2, M1 + 2, lambda r: f'=IF({s["arow"].at(r)}=0,"",INDEX({s["n"].area},{s["arow"].at(r)}))')
    page.mark(where, f'=LEFT({at},2)="+ "', True)
    page.rule(where, f'={at}="BYE"', font_color=WARNING, bold=True)
    _bands(page, top, ADDS, row + 3)
    _table(page, row + 3, top, ADDS, D1 - 1, M1)
    page.two_yellows(row + 1, row + 2, WHERE, M1 + 5)
    page.write(top + ADDS, WHO, "+: fills an empty slot.  P: plays instead of a weaker player.  S: would sit.  *: already played.  Is a player taken? Type the name under Not available: the list fills up again.", page.note)


def _notes(page: Page) -> None:
    row = SUGGESTED + 7 + ADDS
    _bar(page, row, WHO, LAST, "What the numbers mean")
    for i, (word, meaning) in enumerate((
        ("Score", f"What to expect per game: {1 - WEIGHT:.0%} season average and {WEIGHT:.0%} last {NEWEST} games. Last season's average counts as {OLD_GAMES} more games of the season average."),
        ("How good is it?", "With the league rules a single game differed from it by 7 points on average for a QB, RB or WR, 6 for a TE, 4 for a K and 39 for a D/ST (2023 to 2026)."),
        ("", "That is only 1% to 4% closer than the plain season average, and most of the gain comes before week 7. So use it to compare players, not to predict a game."),
        ("Plays and sits", "Every week the best players that fit your slots play. Only players with a score above 0 do. The opponent does not change the score."),
        ("Points lost", "How much less your lineups score in these weeks without this player, when the others fill the gap as well as they can."),
        ("", "Who has already played this week comes last under Whom to drop: that game costs nothing any more, but this is no reason to drop anybody."),
        ("Points added", "In every week the score of the new player, minus the player pushed out of the lineup. In an empty slot, as in a bye week, the score counts in full."),
        ("Net gain", "Points added, minus the points lost by the drop you picked."),
        ("Injuries", f"The data has no injury reports. From {LONG} games missed in a row, column E asks: put an x under Injured if the player takes no place, or the tab counts on them."),
        ("Teams and games", "The team is the one of the latest game. A player who has changed teams since then has the old one. Averages: the regular season. Grey and slanted: fewer than 5 games this season."),
        ("Playoffs", "Only the regular season counts here. Does your league end in week 17? Then choose fewer weeks."),
        ("A new version", "Copy your names, block by block, and paste them in the yellow cells of the new workbook with Paste Special > Values."),
    ), start=1):
        page.write(row + i, WHO, word, page.fmt(bold=True))
        page.write(row + i, WHERE, meaning)


def _trim(engine, x) -> str:
    return " ".join(engine._text(x).split())


TAB = Tab(tab_names.FANTASY, "nbf", write, {"TRIM": _trim})
