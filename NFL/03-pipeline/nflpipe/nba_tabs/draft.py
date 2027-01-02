"""``Draft Day`` and ``Draft Board``: whom to take next in a fantasy draft.

Both tabs read the hidden sheet ``Draft Day calc``. The reader may delete either tab, so every formula reaches a yellow cell through
``safe``: a cell that is gone counts as empty.

- **Lead**: points a game above the last starter at the position. The last starter is the player that fills the last lineup slot of
  the league: with 10 teams and one quarterback each, number 10.
- **Lead to expect**: the lead of the season, with the season before at half weight and ``STEADY`` average games on top, so a short hot
  streak counts little; not for a player below the last starter, who would look better with fewer games. For QB, RB, WR and TE about all of that came back a year later, for a D/ST and a kicker only a part: ``KEEPS``.
- **Draft value**: the lead to expect times the games to expect: ``GAMES``.
- **Worth to my team**: the draft value for an open slot; ``BENCH`` of it on the bench. A second D/ST covers the bye week: worth 0, so it
  comes before every player who would weaken the team.
- **Starters first**: as long as a slot for a QB, RB, WR, TE or FLEX is open, a D/ST, a kicker and the bench come after everybody who fills one.
- **Balance**: of RB and WR, the position with more players beyond its own slots counts for less on the bench: ``CROWDED`` of the value,
  and ``BEHIND`` points less if the value is not above 0.
- **Picks that are not typed**: my own players show how far the draft is at least. What is missing then are picks of the others; as many of
  the best players left count as gone. At a position without FLEX, and at TE, the others first take one player for each of their slots, and
  the rest only after all other players: ``LATER`` keeps them apart.

The constants were measured with the league rules over the seasons 2017 to 2026, and whole drafts were replayed with them (D-080).
"""

from __future__ import annotations

from .. import palette, tab_names
from .fantasy import FLEXIBLE, POSITIONS, Sheet, _allow, _bar, _header, _type
from .shared import BLUE, NAVY, PANEL, SHARED, WARNING, Page, Tab, cell, span

MINE, ACROSS, DOWN, POOL, OWN = 18, 6, 36, 1000, 12      # my players; columns and rows of the others; players of two seasons; own entries
TAKEN = ACROSS * DOWN                                    # enough for 14 teams with 16 players
SPOTS, PICKS, BEST = 12, 30, 10                          # rows of My lineup, rounds at most, players under Take now
OLD, STEADY, BENCH = 0.5, 3, 0.3
CROWDED, BEHIND = 0.15, 10
LATER = 5000                                             # more than any draft value
KEEPS = {"DST": 0.27, "K": 0.55}
GAMES = {"DST": 17}
EACH = 14                                                # games of any other player
NP = len(POSITIONS)
DST, K, RB, WR = (next(n for n, (code, *_) in enumerate(POSITIONS, 1) if code == x) for x in ("DST", "K", "RB", "WR"))
SLOTS = (("QB", 1), ("RB", 2), ("WR", 2), ("TE", 1), ("DST", 1), ("K", 1), ("FLEX", 1), ("BENCH", 7))       # the positions in their order, then the others
LABEL = {"DST": "D/ST", "BENCH": "Bench", "FLEX": "FLEX: RB, WR, TE"}
STEP = 1000000                                           # keeps the positions apart in one list of numbers

# Draft Day: columns and rows, counted from 0
NUM, NAME, POS, POINTS, GAP, N2, WHO, P2, TEAM, FILLS, AVG, WORTH, WAIT, GAP2, GONE = range(1, 16)
LAST = GONE + ACROSS - 1
MARKS = LAST + 1                                         # hidden: 1 = not understood or typed twice
TILE, TOP, FIRST = 2, 5, 7
LINEUP = FIRST + MINE + 1
NEEDS = FIRST + BEST + 3
SET = NEEDS + 2 + NP + 3
# Draft Board: where the own entries are
OWN_NAME, OWN_ROW = 15, 27


def day(row: int, col: int) -> str:
    return f"{tab_names.at(tab_names.DRAFT)}{cell(row, col, True, True)}"


def board(row: int, col: int) -> str:
    return f"{tab_names.at(tab_names.DRAFT_BOARD)}{cell(row, col, True, True)}"


def safe(box: str) -> str:
    """A yellow cell that may be gone with its tab."""
    return f'IFERROR({box},"")'


def _clean(box: str) -> str:
    text = f'TRIM(SUBSTITUTE({safe(box)},CHAR(160)," "))'
    for sign in "~*?":
        text = f'SUBSTITUTE({text},"{sign}","~{sign}")'
    return text


def _choose(n: str, texts) -> str:
    return "CHOOSE(" + ",".join([n, *(f'"{t}"' for t in texts)]) + ")"


POSITION = [label for _, label, *_ in POSITIONS]
NOT_TYPED = '"◄ "&nbd_lost&" picks of the other teams are not typed: the "&nbd_lost&" best players left count as gone. "'


def calculate(page: Page) -> Sheet:
    s = Sheet(page)
    _settings(page, s)
    _players(page, s)
    _values(page, s)
    _mine(page, s)
    _board(page, s)
    _picks(page, s)
    _worth(page, s)
    return s


def _settings(page: Page, s: Sheet) -> None:
    """Without Draft Day the usual league counts, so that Draft Board alone still ranks the players."""
    def whole(row: int, col: int, usual: int, none: int, low: int, high: int) -> str:
        box = day(row, col)
        return f'IF(IFERROR({box},"gone")="gone",{usual},IF(ISNUMBER({box}),MAX({low},MIN({high},INT({box}))),{none}))'
    page.value("nbd_teams", "=" + whole(SET + 1, P2, 10, 10, 2, 20), "Teams in the league")
    page.value("nbd_place", f"=MIN(nbd_teams,{whole(SET + 2, P2, 1, 1, 1, 20)})", "My place in round 1")
    page.value("nbd_snake", f'=IF({safe(day(SET + 3, P2))}="Same every round",0,1)', "The order turns around every round")
    slot = lambda i: "=" + whole(SET + 1 + i, WORTH, SLOTS[i][1], 0, 0, 9)
    s.add("slots", "Slots by position", NP, lambda i, r: slot(i))
    page.value("nbd_flex", slot(NP), "FLEX slots")
    page.value("nbd_bench", slot(NP + 1), "Bench")
    page.value("nbd_rounds", f"=MIN({MINE},SUM({s['slots'].area})+nbd_flex+nbd_bench)", "Players per team")
    # FLEX goes to running backs and receivers in equal parts
    s.add("starters", "Starters in the league by position", NP, lambda i, r: f"=MAX(1,nbd_teams*{s('slots', r)}" + ("+ROUND(nbd_teams*nbd_flex/2,0)" if i in (1, 2) else "") + ")")


def _players(page: Page, s: Sheet) -> None:
    """Everybody with a game in the season of the tab or the one before, from A to Z; then the own entries that are new names."""
    size = len(page.shop.calcs[SHARED].grid.cells) - 2
    s.add("recent", "Player of these two seasons: place in nba_players", size, lambda i, r: f'=IF({i + 1}>nba_count,"",IF(INDEX(nba_season,{i + 1})>=g_base-1,{i + 1},""))')
    page.value("nbd_pool", f"=COUNT({s['recent'].area})", f"Players of these two seasons (room for {POOL})")
    own = lambda i, c: board(OWN_ROW + i, OWN_NAME + c)
    s.add("otext", "Own entry: name", OWN, lambda i, r: "=" + _clean(own(i, 0)))
    found = lambda r: f'MATCH({s("otext", r)},nba_players,0)'
    s.add("oid", "Place in nba_players, if he played in these two seasons", OWN, lambda i, r: f'=IF({s("otext", r)}="",0,IFERROR(IF(INDEX(nba_season,{found(r)})>=g_base-1,{found(r)},0),0))')
    s.add("opos", "Position", OWN, lambda i, r: "=" + "".join(f'IF({safe(own(i, 1))}="{label}",{n},' for n, label in enumerate(POSITION, 1)) + "0" + ")" * NP)
    s.add("opts", "Points a game", OWN, lambda i, r: f'=IF(ISNUMBER({safe(own(i, 2))}),{own(i, 2)},"")')
    s.add("oout", "Leave out", OWN, lambda i, r: f'=IF(TRIM({safe(own(i, 3))})="",0,1)')
    s.add("onew", "A new name with position and points", OWN, lambda i, r: (
        f'=IF(AND({s("otext", r)}<>"",{s("oid", r)}=0,{s("opos", r)}>0,{s("opts", r)}<>"",{s("oout", r)}=0,COUNTIF({s("otext", "$2")}:{s("otext", r - 1)},{s("otext", r)})=0),1,0)'))
    rows = POOL + OWN
    new = lambda i: i - POOL + 3                          # the row of the own entry
    add = lambda key, head, known, other: s.add(key, head, rows, lambda i, r: (
        f'=IF({s("id", r)}="","",{known(r)})' if i < POOL else f'=IF({s("onew", new(i))}=0,"",{other(new(i))})'))
    s.add("id", "Player: place in nba_players", rows, lambda i, r: f'=IF({i + 1}>nbd_pool,"",SMALL({s["recent"].area},{i + 1}))' if i < POOL else '=""')
    add("name", "Name", lambda r: f'INDEX(nba_players,{s("id", r)})', lambda o: s("otext", o))
    codes = "".join(f'IF(INDEX(nba_position,{{0}})="{code}",{n},' for n, (code, *_) in enumerate(POSITIONS, 1)) + "0" + ")" * NP
    add("p", "Position", lambda r: codes.replace("{0}", s("id", r)), lambda o: s("opos", o))
    add("team", "Team of the latest game", lambda r: f'INDEX(nba_team,{s("id", r)})', lambda o: '"new"')
    games = lambda c, r: span(c, f'INDEX(nba_first,{s("id", r)})', f'INDEX(nba_last,{s("id", r)})')
    this = lambda r, season: f'{games("season", r)},{season},{games("season_type", r)},"REG"'
    for key, season, what in (("1", "g_base", "season of the tab"), ("0", "g_base-1", "season before")):
        add("n" + key, f"Games, {what}", lambda r, season=season: f"COUNTIFS({this(r, season)})", lambda o: "0")
        add("a" + key, f"Points a game, {what}", lambda r, key=key, season=season: (
            f'IF({s("n" + key, r)}=0,0,ROUND(ROUND(SUMIFS({games("fantasy_points", r)},{this(r, season)}),2)/{s("n" + key, r)},4))'), lambda o: "0")
    add("own", "Row of the own entry", lambda r: f'IFERROR(MATCH({s("id", r)},{s["oid"].area},0),0)', lambda o: str(o - 2))


def _values(page: Page, s: Sheet) -> None:
    rows = POOL + OWN
    far = lambda i, r: f"{STEP}*({NP + 1}-{s('p', r)})"
    for key in "10":
        page.value(f"nbd_least{key}", f"=MIN(8,INT(MAX({s['n' + key].area})/2))", "Games needed to count for the last starter, " + ("season of the tab" if key == "1" else "season before"))
        s.add("q" + key, "Points a game, by position", rows, lambda i, r, key=key: f'=IF({s("name", r)}="","",IF(OR({s("p", r)}=0,{s("n" + key, r)}<MAX(1,nbd_least{key})),"",{far(i, r)}+{s("a" + key, r)}))')
        s.add("c" + key, "Players by position", NP, lambda i, r, key=key: f'=COUNTIFS({s["p"].area},{i + 1},{s["q" + key].area},">0")')
        s.add("line" + key, "The last starter", NP, lambda i, r, key=key: (
            f'=IF({s("c" + key, r)}=0,0,ROUND(LARGE({s["q" + key].area},SUM({s("c" + key, "$2")}:{s("c" + key, r)})-{s("c" + key, r)}+MIN({s("c" + key, r)},{s("starters", r)}))-{STEP}*{NP - i},4))'))
    at = lambda key, r: f'INDEX({s[key].area},{s("p", r)})'
    mine = lambda key, r: f'INDEX({s[key].area},{s("own", r)})'
    s.add("pts", "Points a game that count: the season, or my number", rows, lambda i, r: (
        f'=IF({s("name", r)}="","",IF({s("p", r)}=0,"",IF({s("own", r)}=0,IF({s("n1", r)}=0,"",{s("a1", r)}),IF({mine("oout", r)}=1,"",IF({mine("opts", r)}<>"",{mine("opts", r)},IF({s("n1", r)}=0,"",{s("a1", r)}))))))'))
    keeps = "CHOOSE({0}," + ",".join(f"{KEEPS.get(code, 1):g}" for code, *_ in POSITIONS) + ")"
    times = "CHOOSE({0}," + ",".join(str(GAMES.get(code, EACH)) for code, *_ in POSITIONS) + ")"
    s.add("sum", "Points above the last starter, all games", rows, lambda i, r: (
        f'=IF({s("n1", r)}=0,0,({s("a1", r)}-{at("line1", r)})*{s("n1", r)}+{OLD}*({s("a0", r)}-{at("line0", r)})*{s("n0", r)})'))
    s.add("lead", "Lead to expect: points a game above the last starter", rows, lambda i, r: (
        f'=IF({s("pts", r)}="","",IF({s("own", r)}>0,IF({mine("opts", r)}<>"",ROUND({s("pts", r)}-{at("line1", r)},4),{{0}}),{{0}}))'.replace("{0}", (
            f'ROUND({s("sum", r)}/({s("n1", r)}+{OLD}*{s("n0", r)}+IF(AND({s("sum", r)}<0,{s("p", r)}<>{DST},{s("p", r)}<>{K}),0,{STEADY}))*{keeps.replace("{0}", s("p", r))},4)'))))
    s.add("val", "Draft value: points in a season", rows, lambda i, r: f'=IF({s("lead", r)}="","",ROUND({s("lead", r)}*{times.replace("{0}", s("p", r))},2))')
    s.add("place", "Place at the position", rows, lambda i, r: f'=IF({s("val", r)}="","",1+COUNTIFS({s["p"].area},{s("p", r)},{s["val"].area},">"&{s("val", r)}))')
    # The list to pick from: the new names first, then A to Z
    page.value("nbd_new", f"=SUM({s['onew'].area})", "New names")
    s.add("new", "Own entries that are new names", OWN, lambda i, r: f'=IF({s("onew", r)}=1,{i + 1},"")')
    listed = s.add("list", "Names to pick from", rows, lambda i, r: (
        f'=IF({i + 1}<=nbd_new,INDEX({s["otext"].area},SMALL({s["new"].area},{i + 1})),IF({i + 1}<=nbd_new+nbd_pool,INDEX({s["name"].area},{i + 1}-nbd_new),""))'))
    page.shop.name("nbd_names", f"{listed.at(3)}:INDEX({listed.area},MAX(1,nbd_new+nbd_pool))", "nbd")


def _mine(page: Page, s: Sheet) -> None:
    """What is typed, and my lineup."""
    where = lambda box: f'=IF({_clean(box)}="",0,IFERROR(MATCH({_clean(box)},{s["name"].area},0),-1))'
    s.add("mine", "My players: row in the list of players (-1 = not found)", MINE, lambda i, r: where(day(FIRST + i, NAME)))
    s.add("others", "Taken by others: row in the list of players (-1 = not found)", TAKEN, lambda i, r: where(day(FIRST + i % DOWN, GONE + i // DOWN)))
    page.value("nbd_m", f'=COUNTIF({s["mine"].area},"<>0")', "Players on my team, as typed")
    page.value("nbd_o", f'=COUNTIF({s["others"].area},"<>0")', "Players of the others, as typed")
    s.add("once", "Counts", MINE, lambda i, r: f'=IF({s("mine", r)}<=0,0,IF(COUNTIF({s("mine", "$2")}:{s("mine", r - 1)},{s("mine", r)})=0,1,0))')
    s.add("mp", "Position", MINE, lambda i, r: f'=IF({s("once", r)}=0,0,INDEX({s["p"].area},{s("mine", r)}))')
    s.add("mv", "Points above the last starter, to sort by", MINE, lambda i, r: f'=IF({s("mp", r)}=0,"",ROUND(N(INDEX({s["lead"].area},{s("mine", r)}))-{i + 1}/{STEP},7))')
    s.add("k", "Best first: row among my players", MINE, lambda i, r: f'=IFERROR(MATCH(LARGE({s["mv"].area},{i + 1}),{s["mv"].area},0),0)')
    s.add("kp", "Position", MINE, lambda i, r: f'=IF({s("k", r)}=0,0,INDEX({s["mp"].area},{s("k", r)}))')
    above = lambda key, r: f'{s(key, "$2")}:{s(key, r - 1)}'
    s.add("in", "Lineup: 1 own slot, 2 FLEX, 0 bench", MINE, lambda i, r: (
        f'=IF({s("kp", r)}=0,0,IF(COUNTIFS({above("kp", r)},{s("kp", r)},${{column}}$2:${{column}}{r - 1},1)<INDEX({s["slots"].area},{s("kp", r)}),1,'
        f'IF(AND({s("kp", r)}>={FLEXIBLE[0]},{s("kp", r)}<={FLEXIBLE[-1]},COUNTIF(${{column}}$2:${{column}}{r - 1},2)<nbd_flex),2,0)))'))
    s.add("spot", "Which slot: 100 x position (7 = FLEX) + number", MINE, lambda i, r: (
        f'=IF({s("in", r)}=0,0,IF({s("in", r)}=2,700+COUNTIF({above("in", r)},2),100*{s("kp", r)}+COUNTIFS({above("kp", r)},{s("kp", r)},{above("in", r)},1))+1)'))
    s.add("filled", "Filled by position", NP, lambda i, r: f'=COUNTIFS({s["kp"].area},{i + 1},{s["in"].area},1)')
    s.add("have", "My players by position", NP, lambda i, r: f'=COUNTIF({s["mp"].area},{i + 1})')
    page.value("nbd_fopen", f'=nbd_flex-COUNTIF({s["in"].area},2)', "FLEX slots still open")
    page.value("nbd_open", f'=SUM({s["slots"].area})-SUM({s["filled"].area})+nbd_fopen', "Slots still open")
    page.value("nbd_core", "=nbd_open-" + "-".join(f'({s["slots"].at(p + 2)}-{s["filled"].at(p + 2)})' for p in (DST, K)), "The same without D/ST and K")
    # 1 an own slot, 2 FLEX, 3 bench, 4 a second D/ST for the bye week, 5 bench but there are more of them than of the other of RB and WR,
    # 0 no more of this position
    extra = lambda p: f'{s["have"].at(p + 2)}-{s["slots"].at(p + 2)}'
    bench = lambda p, other: f'IF(AND({s["slots"].at(other + 2)}>0,{extra(p)}>{extra(other)}),5,3)'
    s.add("need", "What the next one fills", NP, lambda i, r: (
        f'=IF({s("filled", r)}<{s("slots", r)},1,' + (f"IF(nbd_fopen>0,2,{{0}}))" if i + 1 in FLEXIBLE else "{0})").replace("{0}", (
            bench(i + 1, RB + WR - i - 1) if i + 1 in (RB, WR) else "0" if i + 1 == K else f'IF(AND({s("slots", r)}>0,{s("have", r)}<={s("slots", r)}),{4 if i + 1 == DST else 3},0)'))))
    # The slots one below the other: QB, RB ... TE, FLEX, D/ST, K
    order = (1, 2, 3, 4, 7, DST, K)
    size = lambda p: "nbd_flex" if p == 7 else s["slots"].at(p + 2)
    s.add("sp", "My lineup: position of the slot", SPOTS, lambda i, r: "=" + "".join(f"IF({i + 1}<={'+'.join(size(q) for q in order[:n + 1])},{p}," for n, p in enumerate(order)) + "0" + ")" * len(order))
    s.add("sm", "My lineup: row among my players", SPOTS, lambda i, r: (
        f'=IF({s("sp", r)}=0,0,IFERROR(INDEX({s["k"].area},MATCH(100*{s("sp", r)}+COUNTIF({s("sp", "$3")}:{s("sp", r)},{s("sp", r)}),{s["spot"].area},0)),0))'))


def _board(page: Page, s: Sheet) -> None:
    """Who is left, in one order for the whole league."""
    s.add("left", "Order of those who are left: draft value, then A to Z", POOL + OWN, lambda i, r: (
        f'=IF({s("val", r)}="","",IF(COUNTIF({s["mine"].area},{i + 1})+COUNTIF({s["others"].area},{i + 1})>0,"",ROUND({s("val", r)}-{i + 1}/{STEP},6)))'))
    s.add("rank", "Place among them", POOL + OWN, lambda i, r: f'=IF({s("left", r)}="","",1+COUNTIF({s["left"].area},">"&{s("left", r)}))')
    s.add("goes", "Order in which the others are expected to take them", POOL + OWN, lambda i, r: (
        f'=IF({s("left", r)}="","",IF(AND({s("p", r)}<>{RB},{s("p", r)}<>{WR},{s("place", r)}>(nbd_teams-1)*INDEX({s["slots"].area},{s("p", r)})),{s("left", r)}-{LATER},{s("left", r)}))'))
    s.add("turn", "Place in that order", POOL + OWN, lambda i, r: f'=IF({s("goes", r)}="","",1+COUNTIF({s["goes"].area},">"&{s("goes", r)}))')
    s.add("allq", "The order, by position", POOL + OWN, lambda i, r: f'=IF({s("left", r)}="","",{STEP}*({NP + 1}-{s("p", r)})+{s("left", r)})')


def _picks(page: Page, s: Sheet) -> None:
    page.value("nbd_typed", "=nbd_m+nbd_o", "Picks that are typed")
    s.add("my", "My picks by round", PICKS, lambda i, r: f"=IF({i + 1}>nbd_rounds,\"\",{i}*nbd_teams+" + ("IF(nbd_snake=1,nbd_teams+1-nbd_place,nbd_place))" if i % 2 else "nbd_place)"))
    after = lambda x: f'COUNTIF({s["my"].area},"<"&{x})+1'
    page.value("nbd_now", f'=MAX(nbd_typed,IF(nbd_m=0,0,N(INDEX({s["my"].area},MIN(nbd_m,nbd_rounds)))))+1', "Number of the pick being made: at least the one after my last player")
    page.value("nbd_round", "=INT((nbd_now-1)/nbd_teams)+1", "Its round")
    page.value("nbd_lost", "=nbd_now-1-nbd_typed", "Picks of the others that are not typed")
    page.value("nbd_turn", f'=IF(nbd_m>=nbd_rounds,0,IFERROR(SMALL({s["my"].area},{after("nbd_now")}),0))', "My next pick, or the one being made (0 = none)")
    page.value("nbd_later", f'=IF(nbd_turn=0,0,IFERROR(SMALL({s["my"].area},{after("nbd_turn+1")}),0))', "My pick after that (0 = none)")
    page.value("nbd_due", f'=COUNTIF({s["my"].area},"<"&nbd_now)', "Players I should have by now")
    page.value("nbd_before", "=IF(nbd_turn=0,0,nbd_turn-nbd_now)", "Picks of the others before my turn")
    page.value("nbd_away", "=nbd_lost+nbd_before", "Players who are gone at my turn and not typed: the best ones")
    page.value("nbd_until", "=IF(nbd_later=0,nbd_away,nbd_lost+nbd_later-nbd_now)", "The same at my turn after that, mine included")
    page.value("nbd_must", "=IF(nbd_rounds-nbd_m<=nbd_open,1,0)", "Every pick that is left must fill a slot")
    page.value("nbd_ok", f'=AND(has_data,COUNT({s["left"].area})>0)', "There is something to show")


def _worth(page: Page, s: Sheet) -> None:
    rows = POOL + OWN
    s.add("fill", "What he fills on my team", rows, lambda i, r: f'=IF({s("left", r)}="",0,IF(nbd_m>=nbd_rounds,0,INDEX({s["need"].area},{s("p", r)})))')
    s.add("worth", "Worth to my team", rows, lambda i, r: (
        f'=IF({s("fill", r)}=0,"",IF({s("fill", r)}<=2,{s("val", r)},IF({s("fill", r)}=4,0,'
        f'IF({s("val", r)}>0,ROUND(IF({s("fill", r)}=5,{CROWDED},{BENCH})*{s("val", r)},2),{s("val", r)}-IF({s("fill", r)}=5,{BEHIND},0)))))'))
    s.add("me", "Order for my team", rows, lambda i, r: f'=IF({s("fill", r)}=0,"",IF(AND(nbd_must=1,{s("fill", r)}>2),"",ROUND({s("worth", r)}-IF(AND(nbd_core>0,OR({s("fill", r)}>2,{s("p", r)}={DST},{s("p", r)}={K})),{LATER},0)-IF({s("fill", r)}=4,{s("place", r)}/100,0)-{i + 1}/{STEP},6)))')
    s.add("now", "The same without those who will be gone before my turn", rows, lambda i, r: f'=IF({s("me", r)}="","",IF({s("turn", r)}<=nbd_away,"",{s("me", r)}))')
    s.add("take", "Take now: row", BEST, lambda i, r: f'=IFERROR(MATCH(LARGE({s["now"].area},{i + 1}),{s["now"].area},0),0)')
    for key, head, limit in (("b", "Left at my turn", "nbd_away"), ("l", "Left at my turn after that", "nbd_until")):
        s.add(key + "q", f"{head}, by position", rows, lambda i, r, limit=limit: f'=IF({s("left", r)}="","",IF({s("turn", r)}<={limit},"",{STEP}*({NP + 1}-{s("p", r)})+{s("left", r)}))')
        s.add(key + "c", "Players", NP, lambda i, r, key=key: f'=COUNTIFS({s["p"].area},{i + 1},{s[key + "q"].area},">0")')
        for n in (1, 2, 3) if key == "b" else (1,):
            s.add(f"{key}{n}", f"Number {n}: row", NP, lambda i, r, key=key, n=n: (
                f'=IF({s(key + "c", r)}<{n},0,MATCH(LARGE({s[key + "q"].area},SUM({s(key + "c", "$2")}:{s(key + "c", r)})-{s(key + "c", r)}+{n}),{s[key + "q"].area},0))'))
    s.add("cost", "Lost by waiting", NP, lambda i, r: f'=IF(OR({s("b1", r)}=0,{s("l1", r)}=0),"",ROUND(INDEX({s["val"].area},{s("b1", r)})-INDEX({s["val"].area},{s("l1", r)}),2))')
    s.add("costly", "The same, for an open slot", NP, lambda i, r: f'=IF(AND({s("need", r)}>=1,{s("need", r)}<=2,N({s("cost", r)})>0),{s("cost", r)},0)')


def fills(p: str, need: str) -> str:
    """"QB starter", "FLEX", "bench", "for the bye week", "bench, later" or "enough"."""
    return f'IF({need}=0,"enough",IF({need}=1,{_choose(p, POSITION)}&" starter",CHOOSE({need},"","FLEX","bench","for the bye week","bench, later")))'


# ---------------------------------------------------------------- the tab Draft Day
LOOK = {"bg_color": palette.CARD}


def write(page: Page) -> None:
    page.title(LAST, links_at=NAME)
    for first, last, width in ((0, 0, 1), (NUM, NUM, 6), (NAME, NAME, 25), (POS, POS, 7), (POINTS, POINTS, 9), (GAP, GAP, 1.5), (N2, N2, 6), (WHO, WHO, 25), (P2, TEAM, 7), (FILLS, FILLS, 16),
                               (AVG, WORTH, 10), (WAIT, WAIT, 25), (GAP2, GAP2, 1.5), (GONE, LAST, 19)):
        page.set_column(first, last, width)
    page.set_column(MARKS, MARKS + ACROSS, hidden=True)
    s = calculate(page)
    page.shop.draft = s.x                                # Draft Board reads the same columns
    _tiles(page, s)
    _my_team(page, s)
    _take(page, s)
    _by_position(page, s)
    _set_once(page, s)
    _others(page, s)
    page.freeze_panes(TOP, 0)
    page.active = cell(FIRST, NAME)


def _tile(page: Page, first: int, last: int, label: str, value: str) -> None:
    _bar(page, TILE, first, last, label, BLUE)
    _bar(page, TILE + 1, first, last, f'=IF(nbd_ok,{value},"")', PANEL, font_color=NAVY, font_size=13)


def _tiles(page: Page, s: Sheet) -> None:
    page.set_row(TILE + 1, 24)
    open_ = lambda p, label: f'IF({"nbd_fopen" if p == 7 else s["slots"].at(p + 2) + "-" + s["filled"].at(p + 2)}>0,"{label}  ","")'
    _tile(page, NUM, POINTS, "Pick being made", 'IF(nbd_turn=0,"your team is complete",nbd_now&" (round "&nbd_round&")")')
    _tile(page, N2, P2, "Your turn", 'IF(nbd_turn=0,"-",IF(nbd_before=0,"YOUR PICK NOW","pick "&nbd_turn&", after "&nbd_before&" more"))')
    page.mark((TILE + 1, N2, TILE + 1, P2), "=AND(nbd_ok,nbd_turn>0,nbd_before=0)", True)
    _tile(page, TEAM, WORTH, "Your pick after that", 'IF(nbd_later=0,"none","pick "&nbd_later&" ("&(nbd_later-nbd_turn-1)&" by others between)")')
    _tile(page, WAIT, WAIT, "Your team", 'nbd_m&" of "&nbd_rounds&" players"')
    _tile(page, GONE, LAST, "Lineup still open", 'IF(nbd_open<=0,"nothing: all slots are filled",' + "&".join(open_(p, label) for p, label in ((1, "QB"), (2, "RB"), (3, "WR"), (4, "TE"), (7, "FLEX"), (DST, "D/ST"), (K, "K"))) + ")")
    page.message(TILE + 2, NUM, ('IF(NOT(nbd_ok),"No players with games.",IF(nbd_m+nbd_o=0,"Before the draft: fill in Set once. Then type every player as soon as he is taken. Points: season "&g_base&", with your rules.",'
                                 'IF(nbd_m<nbd_due,"◄ By this pick you should have "&nbd_due&" players, and My team has "&nbd_m&". Is one missing?",IF(nbd_lost>0,' + NOT_TYPED + '&"In a real draft, type them.",""))))'))


def _names(page: Page, first: int, last: int, left: int, right: int) -> None:
    """A list to pick from that lets any name through: nobody should wait for the workbook during a draft."""
    _allow(page, f"{cell(first, left)}:{cell(last, right)}", 'type="list"', "<formula1>nbd_names</formula1>", "", "", False)


def _my_team(page: Page, s: Sheet) -> None:
    _bar(page, TOP, NUM, POINTS, "My team: type my players here")
    _header(page, TOP + 1, ["#", "Player", "Pos.", "Points"], NUM, 1)
    for i in range(MINE):
        row, at = FIRST + i, s["mine"].at(i + 3)
        page.write(row, NUM, i + 1, page.fmt(**LOOK, align="center"))
        _type(page, f"nbd_my{i + 1}", row, NAME, None, False)
        of = lambda key: f'INDEX({s[key].area},{at})'
        page.write(row, POS, f'=IF({at}=0,"",IF({at}<0,"◄ ?",IF({s["once"].at(i + 3)}=0,"◄ twice",IF({of("p")}=0,"-",{_choose(of("p"), POSITION)}))))', page.fmt(**LOOK, align="center"))
        page.write(row, POINTS, f'=IF({at}<=0,"",{of("pts")})', page.fmt(**LOOK, align="center", num_format="0.0"))
    page.rule((FIRST, POS, FIRST + MINE - 1, POS), f'=LEFT({cell(FIRST, POS)},1)="◄"', font_color=WARNING, bold=True)
    _names(page, FIRST, FIRST + MINE - 1, NAME, NAME)
    page.table(TOP + 1, FIRST, FIRST + MINE - 1, NUM, POINTS, (POS,), closed=True)
    _bar(page, LINEUP, NUM, POINTS, "My lineup")
    _header(page, LINEUP + 1, ["Slot", "Player", None, None], NUM, 1)
    for i in range(SPOTS):
        row, slot, man = LINEUP + 2 + i, s["sp"].at(i + 3), s["sm"].at(i + 3)
        page.write(row, NUM, f'=IF({slot}=0,"",{_choose(slot, [*POSITION, "FLX"])})', page.fmt(**LOOK, bold=True, align="center"))
        page.write(row, NAME, f'=IF({slot}=0,"",IF({man}=0,"OPEN",INDEX({s["name"].area},INDEX({s["mine"].area},{man}))))', page.fmt(**LOOK), POINTS)
    page.table(LINEUP + 1, LINEUP + 2, LINEUP + 1 + SPOTS, NUM, POINTS, (NAME,), closed=True)
    where = LINEUP + 2, NAME, LINEUP + 1 + SPOTS, POINTS
    page.mark(where, f'={cell(LINEUP + 2, NAME, col_abs=True)}="OPEN"', False)
    page.write(LINEUP + 2 + SPOTS, NUM, f'=IF(nbd_ok,"Bench: "&COUNTIFS({s["kp"].area},">0",{s["in"].area},0)&" of "&nbd_bench,"")', page.note)


def _take(page: Page, s: Sheet) -> None:
    _bar(page, TOP, N2, WAIT, '="1   "&IF(nbd_turn=0,"Your team is complete",IF(nbd_before=0,"Take now: best for my team","Best for my team at your turn: pick "&nbd_turn))')
    _header(page, TOP + 1, ["", "Player", "Pos.", "Team", "Fills", "Points", "Worth", "If you wait"], N2, 1, (WHO, FILLS, WAIT))
    for i in range(BEST):
        row, at = FIRST + i, s["take"].at(i + 3)
        of = lambda key: f"INDEX({s[key].area},{at})"
        shown = lambda x: f'=IF(OR(NOT(nbd_ok),{at}=0),"",{x})'
        middle = page.fmt(**LOOK, align="center")
        page.write(row, N2, i + 1, middle)
        page.write(row, WHO, shown(of("name")), page.fmt(**LOOK, bold=True))
        page.write(row, P2, shown(_choose(of("p"), POSITION)), middle)
        page.write(row, TEAM, shown(of("team")), middle)
        page.write(row, FILLS, shown(fills(of("p"), of("fill"))), page.fmt(**LOOK))
        page.write(row, AVG, shown(of("pts")), page.fmt(**LOOK, align="center", num_format="0.0"))
        page.write(row, WORTH, shown(of("worth")), page.fmt(**LOOK, bold=True, align="center", num_format="+0;-0;0"))
        page.write(row, WAIT, shown(f'IF(nbd_later=0,"your last pick",IF({of("turn")}<=nbd_until,"likely gone next time","may still be there"))'), page.fmt(**LOOK))
    page.table(TOP + 1, FIRST, FIRST + BEST - 1, N2, WAIT, (AVG, WAIT), closed=True)
    page.mark((FIRST, WHO, FIRST, WHO), f'=AND({cell(FIRST, WHO)}<>"",nbd_before=0)', True)
    page.write(FIRST + BEST, N2, "Points: a game, last season. Worth: points in a season above the last starter at his position, as far as such a lead usually lasts.", page.note)
    page.write(FIRST + BEST + 1, N2, "First the open QB, RB, WR, TE and FLEX; then D/ST, K and bench. Bench: 30% of the value, or 15% (\"bench, later\") to balance RB and WR.", page.note)


def _by_position(page: Page, s: Sheet) -> None:
    _bar(page, NEEDS, N2, WAIT, "2   Best left at every position, and what waiting costs")
    row = NEEDS + 1
    left = page.fmt(bg_color=BLUE, bold=True)
    for c, text, last in ((N2, "Pos.", None), (WHO, "Best left", None), (P2, "He would be", TEAM), (FILLS, "2nd best", AVG), (WORTH, "Costs", None), (WAIT, "Likely best next time", None)):
        page.write(row, c, text, page.fmt(bg_color=BLUE, bold=True, align="center") if c == WORTH else left, last)
    for i in range(NP):
        line, r = NEEDS + 2 + i, i + 3
        who = lambda key: f'IF({s[key].at(r)}=0,"-",INDEX({s["name"].area},{s[key].at(r)}))'
        shown = lambda x: f'=IF(OR(NOT(nbd_ok),nbd_turn=0),"",{x})'
        page.write(line, N2, POSITION[i], page.fmt(**LOOK, bold=True, align="center"))
        page.write(line, WHO, shown(who("b1")), page.fmt(**LOOK, bold=True))
        page.write(line, P2, shown(f'CHOOSE({s["need"].at(r)}+1,"enough","a starter","FLEX","bench","bye week","bench, later")'), page.fmt(**LOOK), TEAM)
        page.write(line, FILLS, shown(who("b2")), page.fmt(**LOOK), AVG)
        page.write(line, WORTH, shown(f'IF(nbd_later=0,"",{s["cost"].at(r)})'), page.fmt(**LOOK, align="center", num_format="0"))
        page.write(line, WAIT, shown(f'IF(nbd_later=0,"",{who("l1")})'), page.fmt(**LOOK))
    page.table(row, NEEDS + 2, NEEDS + 1 + NP, N2, WAIT, (WHO, WORTH, WAIT), closed=True)
    costly = s["costly"].area
    most = _choose(f"MATCH(MAX({costly}),{costly},0)", POSITION)
    page.value("nbd_cost", f'=IF(OR(nbd_later=0,MAX({costly})=0),"-",{most})', "The open slot that loses most by waiting")
    page.mark((NEEDS + 2, WORTH, NEEDS + 1 + NP, WORTH), f"=AND(nbd_ok,{cell(NEEDS + 2, N2, col_abs=True)}=nbd_cost)", True)
    page.write(NEEDS + 2 + NP, N2, "Costs: draft value lost if you wait and the others take the best players first. Green: the open slot that loses most.", page.note)


def _set_once(page: Page, s: Sheet) -> None:
    _bar(page, SET, N2, WAIT, "Set once, before the draft")
    bold = page.fmt(bold=True)
    for i, (key, text, value) in enumerate((("teams", "Teams in the league", 10), ("place", "My place in round 1", 1), ("order", "Order", "Snake")), start=1):
        page.write(SET + i, N2, text, bold, WHO)
        page.pick(f"nbd_{key}_box", SET + i, P2, value, ["Snake", "Same every round"] if key == "order" else None, "Pick one from the list." if key == "order" else "Type a whole number.", last=TEAM, least=1)
    page.write(SET + 4, N2, "Snake: the order turns around every round.", page.note)
    page.write(SET + 5, N2, "Players per team", bold, WHO)
    page.write(SET + 5, P2, "=nbd_rounds", page.fmt(bold=True, align="center"), TEAM)
    page.write(SET + 6, N2, "This tab has its own lineup slots.", page.note)
    page.write(SET + 7, N2, f"Rookies and changes: on {tab_names.DRAFT_BOARD}.", page.note)
    for i, (code, value) in enumerate(SLOTS, start=1):
        page.write(SET + i, FILLS, LABEL.get(code, code), bold, AVG)
        page.pick(f"nbd_slot_{code}", SET + i, WORTH, value, None, "Type a whole number from 0 to 9.")
    page.two_yellows(SET + 1, SET + 3, P2, TEAM)
    page.two_yellows(SET + 1, SET + len(SLOTS), WORTH)


def _others(page: Page, s: Sheet) -> None:
    _bar(page, TOP, GONE, LAST, "Taken by other teams: type every player here, in any order")
    _header(page, TOP + 1, [f"{c * DOWN + 1} to {(c + 1) * DOWN}" for c in range(ACROSS)], GONE, 1)
    for i in range(TAKEN):
        row, col = FIRST + i % DOWN, GONE + i // DOWN
        _type(page, f"nbd_gone{i + 1}", row, col, None, False)
        at = s["others"].at(i + 3)
        page.write(row, MARKS + i // DOWN, f'=IF({at}=0,0,IF({at}<0,1,IF(COUNTIF({s["others"].area},{at})+COUNTIF({s["mine"].area},{at})>1,1,0)))')
    _names(page, FIRST, FIRST + DOWN - 1, GONE, LAST)
    page.table(TOP + 1, FIRST, FIRST + DOWN - 1, GONE, LAST)
    page.mark((FIRST, GONE, FIRST + DOWN - 1, LAST), f"={cell(FIRST, MARKS)}=1", False)
    page.write(FIRST + DOWN, GONE, "Red: the name is not in the list, or it is typed twice. It still counts as a pick.", page.note)


def _trim(engine, x) -> str:
    return " ".join(engine._text(x).split())


TAB = Tab(tab_names.DRAFT, "nbd", write, {"TRIM": _trim})
