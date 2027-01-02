"""``Draft Board``: everybody who is left, in the order that the reader asks for; which position first; own entries. See ``draft.py``."""

from __future__ import annotations

from .. import palette, tab_names
from .draft import LOOK, NP, OWN, OWN_NAME, OWN_ROW, POOL, POSITION, STEP, _choose, fills
from .fantasy import Sheet, _allow, _bar, _header, _type
from .shared import BLUE, NAVY, NOTE, PANEL, WARNING, Column, Page, Tab, cell

ROWS, PAIRS, SHOWN = 40, 9, 5                            # players on the tab; pairs of seasons that count, and that are shown
VIEWS = ("Best left overall", "Best for my team", "Most points a game", *POSITION)
NUM, WHO, POS, TEAM, PLACE, GAMES, AVG, LEAD, VALUE, BAR, FILLS, WORTH, GAP, KEY = range(1, 15)
LAST = 22
TILE, TOP, FIRST = 2, 5, 8
WHICH, PAST = TOP, TOP + 12
STRIPES = 20                                             # signs of the longest bar


def write(page: Page) -> None:
    page.title(LAST, links_at=WHO)
    for first, last, width in ((0, 0, 1), (NUM, NUM, 5), (WHO, WHO, 25), (POS, TEAM, 7), (PLACE, PLACE, 9), (GAMES, LEAD, 9), (VALUE, VALUE, 9), (BAR, BAR, 21), (FILLS, FILLS, 16), (WORTH, WORTH, 9),
                               (GAP, GAP, 1.5), (KEY, KEY, 13), (OWN_NAME, OWN_NAME, 25), (OWN_NAME + 1, LAST, 10)):
        page.set_column(first, last, width)
    page.pick("nbo_view", TOP + 1, WHO, VIEWS[0], list(VIEWS), "Pick one from the list.", last=TEAM)
    s = Sheet(page)
    d = _Shared(page)
    _status(page)
    _list(page, s, d)
    _which(page, s, d)
    _past(page, s)
    _own(page, d)
    page.freeze_panes(TOP, 0)
    page.active = cell(TOP + 1, WHO)


class _Shared:
    """The columns of the hidden sheet of Draft Day, found by their heads."""

    def __init__(self, page: Page) -> None:
        self.x = page.shop.draft

    def __getitem__(self, key: str) -> Column:
        return self.x[key]


def _status(page: Page) -> None:
    page.set_row(TILE + 1, 24)
    for first, last, label, value in ((NUM, POS, "Pick being made", 'IF(nbd_turn=0,"your team is complete",nbd_now&" (round "&nbd_round&")")'),
                                      (TEAM, LEAD, "Your turn", 'IF(nbd_turn=0,"-",IF(nbd_before=0,"YOUR PICK NOW","pick "&nbd_turn&", after "&nbd_before&" more"))'),
                                      (VALUE, WORTH, "Your pick after that", 'IF(nbd_later=0,"none","pick "&nbd_later&" ("&(nbd_later-nbd_turn-1)&" by others between)")'),
                                      (KEY, OWN_NAME, "Your team", 'nbd_m&" of "&nbd_rounds&" players"'),
                                      (OWN_NAME + 1, LAST, "Points", '"season "&g_base&", with the rules on ' + tab_names.SCORING + '"')):
        _bar(page, TILE, first, last, label, BLUE)
        _bar(page, TILE + 1, first, last, f'=IF(nbd_ok,{value},"")', PANEL, font_color=NAVY, font_size=13)
    page.mark((TILE + 1, TEAM, TILE + 1, LEAD), "=AND(nbd_ok,nbd_turn>0,nbd_before=0)", True)
    page.message(TILE + 2, NUM, 'IF(NOT(nbd_ok),"No players with games.","")')


def _list(page: Page, s: Sheet, d: _Shared) -> None:
    rows = POOL + OWN
    page.value("nbo_v", f'=IFERROR(MATCH(nbo_view,{page.column("Views", VIEWS).area},0),1)', "The order asked for")
    at = lambda key, r: d[key].at(r)
    s.add("sort", "Order asked for", rows, lambda i, r: (
        f'=IF({at("left", r)}="","",IF(nbo_v=1,{at("left", r)},IF(nbo_v=2,{at("me", r)},IF(nbo_v=3,ROUND({at("pts", r)}-{i + 1}/{STEP},6),IF({at("p", r)}=nbo_v-3,{at("left", r)},"")))))'))
    s.add("row", "Row in the list of players", ROWS, lambda i, r: f'=IFERROR(MATCH(LARGE({s["sort"].area},{i + 1}),{s["sort"].area},0),0)')
    s.add("v", "Draft value", ROWS, lambda i, r: f'=IF({s("row", r)}=0,"",INDEX({d["val"].area},{s("row", r)}))')
    page.value("nbo_top", f'=MAX(1,{s["v"].area})', "The highest draft value shown")
    _bar(page, TOP, NUM, WORTH, "Best players left")
    page.write(TOP + 1, NUM, "Show", page.fmt(bold=True))
    page.write(TOP + 1, PLACE, "◄ overall, for my team, most points a game, or one position", page.note)
    _header(page, TOP + 2, ["", "Player", "Pos.", "Team", "At pos.", "Games", "Points", "Lead", "Value", "", "Fills", "Worth"], NUM, 1, (WHO, FILLS))
    middle = page.fmt(**LOOK, align="center")
    form = lambda f, **more: page.fmt(**LOOK, align="center", num_format=f, **more)
    for i in range(ROWS):
        line, n = FIRST + i, s["row"].at(i + 3)
        of = lambda key: f"INDEX({d[key].area},{n})"
        shown = lambda x: f'=IF(OR(NOT(nbd_ok),{n}=0),"",{x})'
        page.write(line, NUM, i + 1, middle)
        page.write(line, WHO, shown(of("name")), page.fmt(**LOOK, bold=True))
        page.write(line, POS, shown(_choose(of("p"), POSITION)), middle)
        page.write(line, TEAM, shown(of("team")), middle)
        page.write(line, PLACE, shown(f'{_choose(of("p"), POSITION)}&" "&{of("place")}'), page.fmt(**LOOK, align="center", font_color=NOTE))
        page.write(line, GAMES, shown(of("n1")), form("0"))
        page.write(line, AVG, shown(of("pts")), form("0.0"))
        page.write(line, LEAD, shown(f'ROUND({of("pts")}-INDEX({d["line1"].area},{of("p")}),1)'), form("+0.0;-0.0;0.0"))
        page.write(line, VALUE, shown(of("val")), form("+0;-0;0", bold=True))
        page.write(line, BAR, shown(f'REPT("█",ROUND({STRIPES}*MAX(0,{of("val")})/nbo_top,0))'), page.fmt(**LOOK, font_color=palette.AWAY, font_size=8))
        page.write(line, FILLS, shown(fills(of("p"), of("fill"))), page.fmt(**LOOK))
        page.write(line, WORTH, shown(of("worth")), form("+0;-0;0", bold=True))
    page.table(TOP + 2, FIRST, FIRST + ROWS - 1, NUM, WORTH, (GAMES, VALUE, FILLS), closed=True)
    end = FIRST + ROWS
    for i, text in enumerate((
        "Points: a game. Lead: points a game above the last starter at the position. With 10 teams and one QB each, that is QB number 10.",
        "Value: points in a season above the last starter, as far as such a lead usually lasts: the season before counts half, and few games count little.",
        "Worth: the value for an open slot of my team, 30% of it on the bench, 15% at RB or WR if I have more extra players there. The data has no injuries, trades or retirements: use Own entries.")):
        page.write(end + i, NUM, text, page.note)


def _which(page: Page, s: Sheet, d: _Shared) -> None:
    """The positions, the best one left first."""
    _bar(page, WHICH, KEY, LAST, "Which position first?")
    s.add("bestrank", "Best left by position: place among all", NP, lambda i, r: f'=IF(COUNTIFS({d["p"].area},{i + 1},{d["rank"].area},">0")=0,{10 * STEP + i},{_least(d, i + 1)})')
    s.add("pos", "Position in this row", NP, lambda i, r: f'=MATCH(SMALL({s["bestrank"].area},{i + 1}),{s["bestrank"].area},0)')
    s.add("man", "Its best player: row", NP, lambda i, r: f'=IFERROR(MATCH(SMALL({s["bestrank"].area},{i + 1}),{d["rank"].area},0),0)')
    _header(page, WHICH + 1, ["Position", "Best left", "Points|a game", "Last|starter", "Lead", "Lead to|expect", "Value", "Left with|50 or more", "Place|overall"], KEY, 2, (KEY, OWN_NAME))
    for i in range(NP):
        line, r = WHICH + 3 + i, i + 3
        p, n = s["pos"].at(r), s["man"].at(r)
        of = lambda key: f"INDEX({d[key].area},{n})"
        shown = lambda x: f'=IF(OR(NOT(nbd_ok),{n}=0),"",{x})'
        page.write(line, KEY, f'=IF(nbd_ok,{_choose(p, POSITION)},"")', page.fmt(**LOOK, bold=True))
        page.write(line, OWN_NAME, shown(of("name")), page.fmt(**LOOK))
        last = f'INDEX({d["line1"].area},{p})'
        for c, (x, f) in enumerate(((of("pts"), "0.0"), (last, "0.0"), (f'ROUND({of("pts")}-{last},1)', "+0.0;-0.0;0.0"), (of("lead"), "+0.0;-0.0;0.0"), (of("val"), "+0;-0;0"),
                                    (f'COUNTIFS({d["p"].area},{p},{d["left"].area},">=50")', "0"), (of("rank"), "0")), start=OWN_NAME + 1):
            page.write(line, c, shown(x), page.fmt(**LOOK, align="center", num_format=f, bold=c == OWN_NAME + 5))
    page.table(WHICH + 1, WHICH + 3, WHICH + 2 + NP, KEY, LAST, (OWN_NAME + 1, OWN_NAME + 5), closed=True)
    page.write(WHICH + 3 + NP, KEY, "A D/ST scores the most, but every team has one, and its lead rarely lasts. Drafts of 2018 to 2026 were replayed:", page.note)
    page.write(WHICH + 4 + NP, KEY, "a D/ST as the first pick cost about 175 points a season, in every one of the nine seasons (league rules, 10 teams).", page.note)


def _least(d: _Shared, p: int) -> str:
    """The place of the best player of a position who is left. Without MINIFS: from the list that keeps the positions apart."""
    return f'INDEX({d["rank"].area},MATCH(LARGE({d["allq"].area},COUNTIF({d["allq"].area},">"&{STEP * (NP + 1 - p) + STEP // 2})+1),{d["allq"].area},0))'


def _past(page: Page, s: Sheet) -> None:
    """How the best D/STs did a year later, from the table PlayerSeasons."""
    col = lambda c: f"PlayerSeasons[{c}]"
    start = lambda i: f"g_base-{i + 1}"
    for n in (1, 2, 3):
        s.add(f"id{n}", f"D/ST number {n} of a season: row in PlayerSeasons", PAIRS, lambda i, r, n=n: (
            f'=IFERROR(IF(COUNTIFS({col("season")},{start(i)},{col("position")},"DST")<{n},0,MATCH({start(i)},{col("season")},0)+MATCH("DST",INDEX({col("position")},MATCH({start(i)},{col("season")},0)):INDEX({col("position")},ROWS({col("position")})),0)+{n - 2}),0)'))
        s.add(f"next{n}", "Its place a year later", PAIRS, lambda i, r, n=n: (
            f'=IF({s(f"id{n}", r)}=0,"",IF(COUNTIFS({col("season")},{start(i)}+1,{col("player_id")},INDEX({col("player_id")},{s(f"id{n}", r)}))=0,"",'
            f'SUMIFS({col("rank_at_position")},{col("season")},{start(i)}+1,{col("player_id")},INDEX({col("player_id")},{s(f"id{n}", r)}))))'))
    _bar(page, PAST, KEY, LAST, "The three best D/STs of a season: their place one year later")
    for c, text, last in ((KEY, "Seasons", None), (OWN_NAME, "Best", None), (OWN_NAME + 1, "2nd best", OWN_NAME + 3), (OWN_NAME + 4, "3rd best", LAST)):
        page.write(PAST + 1, c, text, page.fmt(bg_color=BLUE, bold=True), last)
    for i in range(SHOWN):
        line, r = PAST + 2 + i, i + 3
        page.write(line, KEY, f'=IF(AND(nbd_ok,{s["id1"].at(r)}>0),(g_base-{i + 1})&" → "&(g_base-{i}),"")', page.fmt(**LOOK, bold=True))
        for n, (c, last) in enumerate(((OWN_NAME, None), (OWN_NAME + 1, OWN_NAME + 3), (OWN_NAME + 4, LAST)), start=1):
            a, b = s[f"id{n}"].at(r), s[f"next{n}"].at(r)
            page.write(line, c, f'=IF(OR(NOT(nbd_ok),{a}=0,{b}=""),"",INDEX({col("team")},{a})&" → number "&{b})', page.fmt(**LOOK), last)
    page.table(PAST + 1, PAST + 2, PAST + 1 + SHOWN, KEY, LAST, (OWN_NAME,), closed=True)
    every = ",".join(s[f"next{n}"].area for n in (1, 2, 3))
    page.write(PAST + 2 + SHOWN, KEY, f'=IF(OR(NOT(nbd_ok),COUNT({every})=0),"","On average they were number "&ROUND(AVERAGE({every}),0)&" of 32 a year later ("&COUNT({every})&" cases since "&(g_base-COUNT({s["next1"].area}))&").")', page.note)


def _own(page: Page, d: _Shared) -> None:
    """Rookies, and players that the reader sees differently."""
    _bar(page, OWN_ROW - 2, KEY, LAST, "Own entries: rookies, and players you see differently")
    _header(page, OWN_ROW - 1, ["", "Player", "Position", "My points", "Leave out", "Understood as", None, None, None], KEY, 1, (OWN_NAME, OWN_NAME + 4))
    first, last = OWN_ROW, OWN_ROW + OWN - 1
    for i in range(OWN):
        row, r = OWN_ROW + i, i + 3
        page.write(row, KEY, i + 1, page.fmt(**LOOK, align="center"))
        for c, key in enumerate(("name", "pos", "pts", "out")):
            _type(page, f"nbo_{key}{i + 1}", row, OWN_NAME + c, None, c > 0)
        at = lambda key: d[key].at(r)
        page.write(row, OWN_NAME + 4, (
            f'=IF({at("otext")}="","",IF({at("oout")}=1,IF({at("oid")}=0,"◄ name not found","left out"),IF(COUNTIF({d["otext"].area},{at("otext")})>1,"◄ typed twice",IF({at("oid")}>0,IF({at("opts")}="","◄ my points missing",'
            f'"instead of last season"),IF({at("opos")}=0,"◄ new: position missing",IF({at("opts")}="","◄ new: points missing","new player"))))))'), page.fmt(**LOOK), LAST)
    names = lambda c: f"{cell(first, OWN_NAME + c)}:{cell(last, OWN_NAME + c)}"
    _allow(page, names(0), 'type="list"', "<formula1>nba_players</formula1>", "", "", False)
    _allow(page, names(1), 'type="list"', f'<formula1>"{",".join(POSITION)}"</formula1>', "Not a position", "Pick a position from the list.")
    _allow(page, names(2), 'type="decimal" operator="between"', "<formula1>-50</formula1><formula2>500</formula2>", "Not a number", "Type the points a game that you expect.")
    _allow(page, names(3), 'type="list"', '<formula1>"x"</formula1>', "Leave out", "Type x, or clear the cell.")
    page.table(OWN_ROW - 1, first, last, KEY, LAST, (OWN_NAME + 4,), closed=True)
    page.rule((first, OWN_NAME + 4, last, LAST), f'=LEFT({cell(first, OWN_NAME + 4, col_abs=True)},1)="◄"', font_color=WARNING, bold=True)
    page.write(last + 1, KEY, "Rookies need position and points. My points: a game; also for a player who missed the season. Leave out: x if he is hurt or has retired.", page.note)


TAB = Tab(tab_names.DRAFT_BOARD, "nbo", write)
