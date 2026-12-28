"""``Team Strengths``: who has the edge in each statistic, then every number of both teams and what each defense allows by position."""

from __future__ import annotations

from .. import palette, tab_names
from ..one_screens import NUMBER, ordinal
from .shared import (BLUE, EARLY, FEW, GREY, LEAGUE, NAVY, NOTE, PANEL, TEAMS, Column, Page, Tab, area, band, cell, number, span)

# Totals of one team, added up from the games of its players or of the players against it: (key, column of PlayerGames)
OWN = [("yards_p", "passing_yards"), ("att", "attempts"), ("cmp", "completions"), ("td_p", "passing_tds"), ("int", "passing_interceptions"),
       ("yards_r", "rushing_yards"), ("car", "carries"), ("td_r", "rushing_tds")]
AGAINST = [("a_yards_p", "passing_yards"), ("a_att", "attempts"), ("a_td_p", "passing_tds"), ("a_yards_r", "rushing_yards"), ("a_car", "carries"), ("a_td_r", "rushing_tds")]
# From the rows of the D/STs: (key, column, whose row: the team's own D/ST or the one it played against)
UNITS = [("sacks", "dst_sacks", "own"), ("picks", "dst_interceptions", "own"), ("loose", "dst_fumble_recoveries", "own"), ("a_total", "dst_yards_allowed", "own"),
         ("sacked", "dst_sacks", "other"), ("lost_int", "dst_interceptions", "other"), ("lost_fum", "dst_fumble_recoveries", "other"), ("total", "dst_yards_allowed", "other")]
SCORES = [("points", "points_for"), ("a_points", "points_against"), ("margin", "margin"), ("fp_off", "fp_off"), ("fp_dst", "fp_dst")]
# key: (label, above and below the line of the division, 1 = more is better, -1 = less is better, 0 = style, a share)
STATS = {
    "margin": ("Margin", ["margin"], "games", 1, False),
    "fp_off": ("Fantasy points, offense", ["fp_off"], "fp_games", 1, False),
    "fp_dst": ("Fantasy points, D/ST", ["fp_dst"], "fp_games", 1, False),
    "points": ("Points", ["points"], "games", 1, False),
    "total": ("Total yards", ["total"], "played", 1, False),
    "yards_p": ("Passing yards", ["yards_p"], "played", 1, False),
    "per_pass": ("Yards per pass", ["yards_p"], "att", 1, False),
    "cmp": ("Completed passes %", ["cmp"], "att", 1, True),
    "td_p": ("Passing touchdowns", ["td_p"], "played", 1, False),
    "int": ("Interceptions thrown", ["int"], "played", -1, False),
    "yards_r": ("Rushing yards", ["yards_r"], "played", 1, False),
    "per_run": ("Yards per carry", ["yards_r"], "car", 1, False),
    "td_r": ("Rushing touchdowns", ["td_r"], "played", 1, False),
    "turnovers": ("Turnovers", ["lost_int", "lost_fum"], "played", -1, False),
    "sacked": ("Sacks taken", ["sacked"], "played", -1, False),
    "a_points": ("Points allowed", ["a_points"], "games", -1, False),
    "a_total": ("Total yards allowed", ["a_total"], "played", -1, False),
    "a_yards_p": ("Passing yards allowed", ["a_yards_p"], "played", -1, False),
    "a_per_pass": ("Yards per pass allowed", ["a_yards_p"], "a_att", -1, False),
    "a_td_p": ("Passing touchdowns allowed", ["a_td_p"], "played", -1, False),
    "a_yards_r": ("Rushing yards allowed", ["a_yards_r"], "played", -1, False),
    "a_per_run": ("Yards per carry allowed", ["a_yards_r"], "a_car", -1, False),
    "a_td_r": ("Rushing touchdowns allowed", ["a_td_r"], "played", -1, False),
    "picks": ("Interceptions", ["picks"], "played", 1, False),
    "takeaways": ("Takeaways", ["picks", "loose"], "played", 1, False),
    "sacks": ("Sacks", ["sacks"], "played", 1, False),
    "att": ("Passes", ["att"], "played", 0, False),
    "car": ("Runs", ["car"], "played", 0, False),
    "share": ("Share of passes", ["att"], "plays", 0, True),
}
# The lines of the first view, from most to least important, and all lines of the detail
EDGES = [
    ("Overall", ["margin"]),
    ("Offense", ["points", "yards_p", "per_pass", "yards_r", "per_run", "turnovers", "sacked"]),
    ("Defense", ["a_points", "a_yards_p", "a_yards_r", "takeaways", "sacks"]),
    ("Style", ["att", "car"]),
]
DETAIL = [
    ("Overall", ["margin", "fp_off", "fp_dst"]),
    ("Offense", ["points", "total", "yards_p", "per_pass", "cmp", "td_p", "int", "yards_r", "per_run", "td_r", "turnovers", "sacked"]),
    ("Defense", ["a_points", "a_total", "a_yards_p", "a_per_pass", "a_td_p", "a_yards_r", "a_per_run", "a_td_r", "picks", "takeaways", "sacks"]),
    ("Style", ["att", "car", "share"]),
]
FANTASY = ("Fantasy points", "fantasy_points")
_CATCH = [("Catches", "receptions"), ("Targets", "targets"), ("Receiving yards", "receiving_yards"), ("Receiving touchdowns", "receiving_tds")]
ALLOWED = [                                              # what a defense allows: position, its name, the measures of DefenseRanks
    ("QB", "Quarterbacks", [FANTASY, ("Passing yards", "passing_yards"), ("Passing touchdowns", "passing_tds"), ("Interceptions thrown", "passing_interceptions"), ("Rushing yards", "rushing_yards")]),
    ("RB", "Running backs", [FANTASY, ("Rushing yards", "rushing_yards"), ("Carries", "carries"), ("Rushing touchdowns", "rushing_tds"), ("Catches", "receptions"), ("Receiving yards", "receiving_yards")]),
    ("WR", "Wide receivers", [FANTASY, *_CATCH]), ("TE", "Tight ends", [FANTASY, *_CATCH]),
    ("K", "Kickers", [FANTASY, ("Field goals made", "fg_made"), ("Extra points made", "pat_made")])]
GOOD_FOR_DEFENSE = "passing_interceptions"               # allowed often is bad for the quarterback

EVEN = 3                                                 # fewer places than this between the teams: even
STEPS = (EVEN, 8, 15, 22)                                # places at which the bar gets its 1st, 2nd, 3rd and 4th cell
AWAY, AWAY_PALE = palette.AWAY, palette.AWAY_TINT
HOME, HOME_PALE = palette.HOME, palette.HOME_TINT
# Away team, statistic, home team: the statistic is in the middle, and the columns mirror each other
MID, GAP, LAST = 7, 17, 16                               # GAP is hidden: how many places better the away team is
TOP = 11                                                 # first row of the first view
LEFT, RIGHT = {"value": 6, "rank": 5, "last5": 4, "place": 3}, {"value": 8, "rank": 9, "last5": 10, "place": 11}
PER_GAME = '="Regular season "&g_cur&", per game"'
SIDES = (("a", LEFT, "Away", '"Away"'), ("h", RIGHT, "Home", '"Home"'))


def write(page: Page) -> None:
    page.title(LAST)
    page.active = "D3"
    page.set_column(0, 0, hidden=True)
    for first, last, width in ((1, 6, 8.4), (MID, MID, 31), (8, 13, 8.4), (14, LAST, 9)):
        page.set_column(first, last, width)
    page.set_column(GAP, GAP, hidden=True)
    page.freeze_panes(4, 0)

    detail = TOP + sum(1 + len(keys) for _, keys in EDGES) + 4 + 2
    rows = _detail_rows(detail + 3)
    _picks(page)
    _choice(page)
    values, ranks = _league(page)
    totals = _totals(page)
    _names(page, 5, TOP, detail - 3)
    _edges(page, TOP, rows)
    positions = _detail(page, detail, rows, values, ranks, totals)
    _positions(page, positions)


# ---------------------------------------------------------------- the choice and the hidden sheet
def _picks(page: Page) -> None:
    bold, note = page.fmt(bold=True), page.fmt(font_color=NOTE, italic=True, indent=1)
    page.write(2, 1, "Upcoming game", bold)
    page.pick("nbm_game", 2, 3, None, "=nba_games", "Pick a game from the list, or clear the cell.", last=MID)
    page.write(2, MID + 1, "Empty shows the next game.", note)
    page.write(3, 1, "Or two teams", bold)
    page.pick("nbm_away", 3, 3, None, "=t_label", "Pick a team from the list, or clear the cell.", last=6)
    page.pick("nbm_home", 3, MID, None, "=t_label", "Pick a team from the list, or clear the cell.")
    page.two_yellows(2, 3, 3, MID)
    page.write(3, MID + 1, "Away, then home. Both filled in: they replace the game.", note)
    few = f"MIN(nbm_na,nbm_nh)<{FEW}"
    page.message(4, 1, (
        'IF(AND(nbm_an>0,nbm_an=nbm_hn),"Pick two different teams.",IF(OR(AND(nbm_away<>"",nbm_an=0),AND(nbm_home<>"",nbm_hn=0)),"Pick both teams from the list.",'
        'IF(AND(NOT(nbm_own),nbm_an+nbm_hn>0),"Pick the other team too. Until then you see the game.",IF(NOT(nbm_ok),"No coming games in this copy. Pick two teams.",'
        'IF(AND(NOT(nbm_own),nbm_game<>"",nbm_listed=0),"The game you picked is no longer listed. This is the next one.",'
        'IF(IF(nbm_own,FALSE,IF(INDEX(Upcoming[gameday],nbm_row)="",FALSE,INDEX(Upcoming[gameday],nbm_row)<TODAY())),"The date of this game has passed. The result is not in this copy. ","")'
        f'&IF({few},"Few games: "&nbm_a&" "&nbm_na&", "&nbm_h&" "&nbm_nh&". Numbers and ranks say little yet.",""))))))'))


def _choice(page: Page) -> None:
    value = page.value
    for name, what in (("game", "game"), ("away", "away team"), ("home", "home team")):
        page.typed(f"nbm_t{name}", f"nbm_{name}")
    value("nbm_an", "=IFERROR(MATCH(nbm_taway,t_label,0),0)", "Away team in the yellow cell: number in the list of teams")
    value("nbm_hn", "=IFERROR(MATCH(nbm_thome,t_label,0),0)", "Home team in the yellow cell")
    value("nbm_own", "=AND(nbm_an>0,nbm_hn>0,nbm_an<>nbm_hn)", "Two teams are picked: they replace the game")
    value("nbm_listed", "=IFERROR(MATCH(nbm_tgame,nba_games,0),0)", "The picked game: row in Upcoming")
    value("nbm_row", "=IF(nbm_own,0,IF(nbm_listed>0,nbm_listed,IF(nba_coming>0,1,0)))", "The game: row in Upcoming, or the next one (0 = none)")
    for side, column, n in (("a", "away", "nbm_an"), ("h", "home", "nbm_hn")):
        value(f"nbm_{side}t", f"=IF(nbm_own,{n},IF(nbm_row=0,0,IFERROR(MATCH(INDEX(Upcoming[{column}],nbm_row),t_code,0),0)))", f"The {column} team: number in the list of teams")
    value("nbm_ok", "=AND(has_data,nbm_at>0,nbm_ht>0)", "There are two teams to show")
    for side, column, n in (("a", "Away", "nbm_at"), ("h", "Home", "nbm_ht")):
        value(f"nbm_{side}", f'=IF(nbm_ok,INDEX(t_code,{n}),"{column}")', f"{column} team")
        value(f"nbm_{side}name", f'=IF(nbm_ok,INDEX(t_label,{n}),"{column} team")', "Its name")
        value(f"nbm_{side}f", f"=IF(nbm_ok,INDEX(t_first,{n}),1)", "Its first row in TeamGames")
        value(f"nbm_{side}l", f"=IF(nbm_ok,nbm_{side}f+INDEX(t_games,{n})-1,1)", "Its last row in TeamGames")
    value("nbm_neutral", "=IF(nbm_row=0,FALSE,INDEX(Upcoming[neutral],nbm_row)=1)", "Neutral site")
    value("nbm_d1", '=IF(has_data,MATCH("DST",PlayerGames[position],0),1)', "First row of the D/STs in PlayerGames: they stand together")
    value("nbm_d2", '=nbm_d1+MAX(1,COUNTIF(PlayerGames[position],"DST"))-1', "Their last row")


def _league(page: Page) -> tuple[dict[str, Column], dict[str, Column]]:
    """All 32 teams in the regular season: totals, then each statistic and its rank. It does not depend on the yellow cells."""
    teams = range(1, TEAMS + 1)
    code = page.column("Team", [f"=INDEX(t_code,{i})" for i in teams])
    me = f"${code.letter}{{r}}"
    raw: dict[str, Column] = {}
    where = f'TeamGames[team],{me},TeamGames[season],g_cur,TeamGames[season_type],"REG"'
    raw["games"] = page.column("Games", [f"=COUNTIFS({where},TeamGames[points_for],{NUMBER})" for _ in teams])
    raw["fp_games"] = page.column("Games with fantasy points", [f"=COUNTIFS({where},TeamGames[fp_off],{NUMBER})" for _ in teams])
    for key, column in SCORES:
        raw[key] = page.column(column, [f"=SUMIFS(TeamGames[{column}],{where})" for _ in teams])
    dst = lambda c: span(c, "nbm_d1", "nbm_d2")
    who = {"own": f'{dst("team")},{me},{dst("season")},g_cur,{dst("season_type")},"REG"', "other": f'{dst("opponent")},{me},{dst("season")},g_cur,{dst("season_type")},"REG"'}
    raw["played"] = page.column("Games with player statistics", [f'=COUNTIFS({who["own"]})' for _ in teams])
    for key, column, side in UNITS:
        raw[key] = page.column(f"{column}, {side} D/ST", [f"=SUMIFS({dst(column)},{who[side]})" for _ in teams])
    where = f'PlayerGames[team],{me},PlayerGames[season],g_cur,PlayerGames[season_type],"REG"'
    for key, column in OWN:
        raw[key] = page.column(column, [f"=SUMIFS(PlayerGames[{column}],{where})" for _ in teams])
    rank = page.column("Row in DefenseRanks", [f'=IFERROR(MATCH(g_cur&"|all|"&{me}&"|ALL",DefenseRanks[key],0),0)' for _ in teams])
    for key, column in AGAINST:                          # per game there; here the total, like the others
        raw[key] = page.column(f"{column} allowed", [f"=IF({rank.letter}{{r}}=0,0,ROUND(INDEX(DefenseRanks[{column}],{rank.letter}{{r}})*INDEX(DefenseRanks[games],{rank.letter}{{r}}),0))" for _ in teams])
    raw["plays"] = page.column("Passes and runs", [f'={raw["att"].letter}{{r}}+{raw["car"].letter}{{r}}' for _ in teams])
    values, ranks = {}, {}
    for key, (label, above, below, better, _) in STATS.items():
        total, n = "+".join(f"{raw[x].letter}{{r}}" for x in above), f"{raw[below].letter}{{r}}"
        league = f'=IF(SUM({raw[below].area})=0,"",ROUND(({"+".join(f"SUM({raw[x].area})" for x in above)})/SUM({raw[below].area}),9))'
        v = values[key] = page.column(label, [*(f'=IF({n}=0,"",ROUND(({total})/{n},9))' for _ in teams), league])
        inside = f"${v.letter}$3:${v.letter}${2 + TEAMS}"
        ranks[key] = page.column("Rank", [f'=IF({v.letter}{{r}}="","",COUNTIF({inside},"{"<" if better < 0 else ">"}"&{v.letter}{{r}})+1)' for _ in teams])
    for side, n in (("a", "nbm_at"), ("h", "nbm_ht")):
        page.value(f"nbm_n{side}", f'=IF(nbm_ok,{raw["games"].pick(n)},0)', f"Games of nbm_{side} in the regular season")
    return values, ranks


def _totals(page: Page) -> dict[tuple[str, str], dict[str, str]]:
    """The two teams in their last 5 games and away or at home: (side, split): total: its cell."""
    totals: dict[tuple[str, str], dict[str, str]] = {}
    keys = [k for group in ([("games", ""), ("fp_games", "")], SCORES, [("played", "")], UNITS, OWN, AGAINST) for k, *_ in group] + ["plays"]
    page.column("The two teams", keys)
    dst = lambda c: span(c, "nbm_d1", "nbm_d2")
    for side, _, name, venue in SIDES:
        me = f"nbm_{side}"
        # The last 5 games with statistics: a season and a week from which they count, in the season before too if need be
        fifth = f'IFERROR(MATCH(MIN(5,MAX({span("fp_games_ago", me + "f", me + "l", "TeamGames")})),{span("fp_games_ago", me + "f", me + "l", "TeamGames")},0)+{me}f-1,0)'
        page.value(f"{me}5", f"=IF(nbm_ok,{fifth},0)", f"{name} team: row in TeamGames of the 5th latest game with statistics")
        page.value(f"{me}5s", f"=IF({me}5=0,9999,INDEX(TeamGames[season],{me}5))", "Its season")
        page.value(f"{me}5w", f"=IF({me}5=0,99,INDEX(TeamGames[week],{me}5))", "Its week")
        other = {'"Away"': '"Home"', '"Home"': '"Away"'}[venue]
        game = lambda c: span(c, me + "f", me + "l", "TeamGames")
        for split in ("last5", "place"):
            def total(table_span, column: str, who: str, there: str) -> str:
                base = f"SUMIFS({table_span(column)},{table_span(who)},{me}"
                if split == "place":
                    return f"{base},{table_span('season')},g_cur,{table_span('venue')},{there})"
                return f"{base},{table_span('season')},{me}5s,{table_span('week')},\">=\"&{me}5w)+IF({me}5s<g_cur,{base},{table_span('season')},\">\"&{me}5s),0)"
            crit = {"last5": lambda ago: f'{game(ago)},"<=5"', "place": lambda ago: f'{game("season")},g_cur,{game("venue")},{venue}'}[split]
            count = lambda column, ago: f"COUNTIFS({crit(ago)},{game(column)},{NUMBER})"
            add = lambda column, ago: f"SUMIFS({game(column)},{crit(ago)})"
            cells = {"games": count("points_for", "games_ago"), "fp_games": count("fp_off", "fp_games_ago"),
                     **{k: add(c, "fp_games_ago" if k.startswith("fp") else "games_ago") for k, c in SCORES}, "played": count("fp_off", "fp_games_ago"),
                     **{k: total(dst, c, "team" if s == "own" else "opponent", venue if s == "own" else other) for k, c, s in UNITS}}
            everyone = lambda c: f"PlayerGames[{c}]"
            cells |= {k: total(everyone, c, "team", venue) for k, c in OWN} | {k: total(everyone, c, "opponent", other) for k, c in AGAINST}
            at = {k: r for r, k in enumerate(keys, 3)}
            cells["plays"] = f"{{column}}{at['att']}+{{column}}{at['car']}"
            made = page.column(f"{name} team, {'last 5' if split == 'last5' else name.lower()}", [f"=IF(nbm_ok,{cells[k]},0)" for k in keys])
            totals[side, split] = {k: made.at(r) for k, r in at.items()}
            if split == "place":
                page.value(f"nbm_p{side}", f"={made.at(at['games'])}", f"Games of nbm_{side} {'away' if side == 'a' else 'at home'} this season")
    return totals


# ---------------------------------------------------------------- the teams
def _bar(page: Page, row: int, first: int, last: int, content, color: str = NAVY, below: int = 0, **more) -> None:
    look = page.fmt(**{"bg_color": color, "font_color": "white", "bold": True, "align": "center", "valign": "vcenter", **more})
    page.write(row, first, content, look, last if last > first else None, below)


def _names(page: Page, row: int, top: int, end: int) -> None:
    """Both teams, how many edges each has in the rows from ``top`` to ``end``, and its biggest one."""
    gaps = area(top, GAP, end, GAP)
    for i, height in enumerate((27, 18, 18, 20, 8)):
        page.set_row(row + i, height)
    away = (f'COUNTIF({gaps},">={EVEN}")', f"MAX({gaps})", 5, 9)
    home = (f'COUNTIF({gaps},"<=-{EVEN}")', f"MIN({gaps})", 9, 5)
    for first, side, dark, pale, (count, biggest, own, other) in ((1, "a", AWAY, AWAY_PALE, away), (MID + 1, "h", HOME, HOME_PALE, home)):
        _bar(page, row, first, first + 5, f"=nbm_{side}name", dark, font_size=16)
        _bar(page, row + 1, first, first + 5, f'=IF(COUNT({gaps})=0,"",{count})', pale, below=1, font_size=24, font_color=dark)
        at = f"MATCH({biggest},{gaps},0)"
        label, ranks, others = (f"INDEX({area(top, c, end, c)},{at})" for c in (MID, own, other))
        _bar(page, row + 3, first, first + 5, f'=IF(COUNT({gaps})=0,"",IF({count}=0,"none",{label}&", "&{ordinal(ranks)}&" against "&{ordinal(others)}))', pale, bold=False, font_color="black")
    _bar(page, row, MID, MID, '=IF(nbm_neutral,"at (neutral site)","at")')
    middle = {"color": PANEL, "font_color": "black"}
    _bar(page, row + 1, MID, MID, f'=IF(COUNT({gaps})=0,"","edges out of "&COUNT({gaps})&"  ("&COUNT({gaps})-{away[0]}-{home[0]}&" even)")', **middle)
    _bar(page, row + 2, MID, MID, '=IF(nbm_own,"Your own pick",IF(nbm_row=0,"",INDEX(Upcoming[kickoff],nbm_row)&IF(INDEX(Upcoming[gametime],nbm_row)="",""," ET")))', **middle)
    _bar(page, row + 3, MID, MID, "◄  biggest edge  ►", **middle)


def _side(c: int) -> dict:
    """The tint of the team that column c belongs to."""
    return {"bg_color": AWAY_PALE} if c < MID else {"bg_color": HOME_PALE} if c < 14 and c > MID else {}


def _lines(page: Page, head: int, groups: list[tuple[int, int]], left: int, right: int, cuts: tuple[int, ...]) -> None:
    """Rows and lines of a table with groups. ``groups``: the row with the name of each and its last row. Every second row below a name is darker."""
    page.table(head, groups[0][0], groups[-1][1], left, right, cuts, [r for name, last in groups for r in range(name + 2, last + 1, 2)])


def _group(page: Page, row: int, text: str, first: int, last: int) -> None:
    look = page.fmt(bg_color=BLUE, bold=True, align="center")
    for c in range(first, last + 1):
        page.write(row, c, text if c == MID else None, look)


def _record(side: str, where: str) -> str:
    """"10–4", or "10–4–1" with a tie. ``where``: which games of the team count."""
    n = lambda result: f'COUNTIFS({where},{span("result", f"nbm_{side}f", f"nbm_{side}l", "TeamGames")},"{result}")'
    return f'=IF(NOT(nbm_ok),"",IF({n("W")}+{n("L")}+{n("T")}=0,"",{n("W")}&"–"&{n("L")}&IF({n("T")}>0,"–"&{n("T")},"")))'


def _records() -> list[tuple[str, str, str]]:
    game = lambda side, c: span(c, f"nbm_{side}f", f"nbm_{side}l", "TeamGames")
    both = lambda text, where: (text, *(_record(side, where(side, venue)) for side, _, _, venue in SIDES))
    return [both("Wins and losses", lambda s, v: f'{game(s, "season")},g_cur,{game(s, "season_type")},"REG"'),
            both("Last 5 games", lambda s, v: f'{game(s, "games_ago")},"<=5"'),
            both("Away record  |  home record", lambda s, v: f'{game(s, "season")},g_cur,{game(s, "venue")},{v}'),
            ("Days since the last game", *(f'=IF(nbm_row=0,"",INDEX(Upcoming[{side}_rest],nbm_row)&"")' for side in ("away", "home")))]


def _edges(page: Page, top: int, detail: dict[str, int]) -> None:
    """One line per statistic. The numbers and ranks come from the detail below."""
    row, groups = top, []
    _bar(page, row - 1, 1, 4, '="◄ "&nbm_a&" better"', align="right")
    for c, text in enumerate(("Rank", "Season", PER_GAME, "Season", "Rank"), start=5):
        _bar(page, row - 1, c, c, text)
    _bar(page, row - 1, 10, 13, '=nbm_h&" better ►"', align="left")

    def line(cells: dict[int, tuple]) -> None:
        nonlocal row
        for c in range(1, 14):
            content, look = cells.get(c, (None, {}))
            page.write(row, c, content, page.fmt(**{"align": "center", **band(0), **_side(c), **look}))
        row += 1

    for group, keys in EDGES:
        _group(page, row, group, 1, 13)
        groups.append(row)
        row += 1
        if group == "Overall":
            for label, away, home in _records():
                line({6: (away, {"bold": True}), MID: (label, {}), 8: (home, {"bold": True})})
        for key in keys:
            label, _, _, better, share = STATS[key]
            value, rank = {"num_format": number(1, share, room=""), "bold": True}, {"num_format": '0"th"'}
            found = {c: f'=IF({at}="","",{at})' for c, at in ((c, cell(detail[key], c)) for c in (6, 5, 8, 9))}
            gap, style = f"$R{row + 1}", {"font_color": NOTE, "italic": True}
            if better:
                page.write(row, GAP, f'=IF(OR(F{row + 1}="",J{row + 1}=""),"",J{row + 1}-F{row + 1})')
                left = f'=IF({gap}="","",IF(ABS({gap})<{EVEN},"even",IF({gap}>0,"◄ "&{gap},"")))', {}
                right = f'=IF({gap}="","",IF(ABS({gap})<{EVEN},"even",IF({gap}<0,-{gap}&" ►","")))', {}
            else:
                left = right = "style", style
            line({4: left, 5: (found[5], rank), 6: (found[6], value), MID: (label, {}), 8: (found[8], value), 9: (found[9], rank), 10: right})
    page.write(row, 1, f"Number in the bar: how many places better the team ranks among the {TEAMS}.  Under {EVEN}: even.  Passes and runs are style, not better or worse.", page.note)
    page.write(row + 1, 1, "=" + EARLY, page.note)

    end = row - 1
    _lines(page, top - 1, list(zip(groups, [r - 1 for r in groups[1:]] + [end])), 1, 13, (MID, MID + 1))
    for step, places in enumerate(STEPS):
        for c, test, color in ((4 - step, f">={places}", AWAY), (10 + step, f"<=-{places}", HOME)):
            page.rule((top, c, end, c), f"=AND(ISNUMBER($R{top + 1}),$R{top + 1}{test})", bg_color=color, font_color=palette.on(color), bold=True)
    for c in (4, 10):
        page.rule((top, c, end, c), f'={cell(top, c)}="even"', font_color=NOTE, italic=True)
    for c, n in ((5, "nbm_na"), (9, "nbm_nh")):
        at = cell(top, c)
        for only, grey in ((f",{n}<{FEW}", {"font_color": GREY, "italic": True}), ("", {})):       # in one rule: some programs use only the first that fits
            for digit, ending in ((1, "st"), (2, "nd"), (3, "rd")):
                page.rule((top, c, end, c), f"=AND(ISNUMBER({at}),MOD({at},10)={digit},{at}<>{10 + digit}{only})", num_format=f'0"{ending}"', **grey)
        both = (top, min(c, 6 if c == 5 else 8), end, max(c, 6 if c == 5 else 8))
        page.few(both, f"=AND(ISNUMBER({cell(top, both[1])}),{n}<{FEW})")


def _detail_rows(first: int) -> dict[str, int]:
    """The row of each statistic in the detail."""
    rows, row = {}, first
    for _, keys in DETAIL:
        rows |= {key: row + 1 + i for i, key in enumerate(keys)}
        row += 1 + len(keys)
    return rows


def _heads(page: Page, row: int, text: str, left: str, right: str, middle: str) -> None:
    _bar(page, row, 1, LAST, text, align="left")
    _bar(page, row + 1, 3, 6, left, AWAY)
    _bar(page, row + 1, MID, MID, None)
    _bar(page, row + 1, 8, 11, right, HOME)
    _bar(page, row + 1, 12, 12, "League", LEAGUE)
    for c, head in enumerate(("Away", "Last 5", "Rank", "Season", middle, "Season", "Rank", "Last 5", "Home", "average"), start=3):
        _bar(page, row + 2, c, c, head)


def _detail(page: Page, row: int, rows: dict[str, int], values: dict[str, Column], ranks: dict[str, Column], totals) -> int:
    """Every team number: season, rank, last 5 games, and away or home games."""
    _heads(page, row, "Detail: every team number", "=nbm_aname", "=nbm_hname", PER_GAME)
    top, end = min(rows.values()), max(rows.values()) + 1
    _few(page, top, end - 1)
    for group, keys in DETAIL:
        _group(page, rows[keys[0]] - 1, group, 3, 12)
        for key in keys:
            (label, above, below, better, share), r = STATS[key], rows[key]
            look = {"align": "center", "num_format": number(1, share, room=""), **band(0)}
            page.write(r, MID, label, page.fmt(align="center", **band(0)))
            for side, columns, _, _ in SIDES:
                n = f"nbm_{side}t"
                page.write(r, columns["value"], f'=IF(nbm_ok,{values[key].pick(n)},"")', page.fmt(**{**look, **_side(columns["value"])}, bold=True))
                page.write(r, columns["rank"], f'=IF(nbm_ok,{ranks[key].pick(n)},"")', page.fmt(**{**look, **_side(columns["rank"]), "num_format": "0"}))
                for split in ("last5", "place"):
                    of = totals[side, split]
                    page.write(r, columns[split], f'=IF({of[below]}=0,"",ROUND(({"+".join(of[x] for x in above)})/{of[below]},9))', page.fmt(**{**look, **_side(columns[split])}))
            page.write(r, 12, f'=IF(nbm_ok,{values[key].at(3 + TEAMS)},"")', page.fmt(**look))
    _lines(page, row + 1, [(rows[keys[0]] - 1, rows[keys[-1]]) for _, keys in DETAIL], 3, 12, (MID, MID + 1, 12))
    for group, keys in DETAIL:                           # the style has no colors
        if group != "Style":
            for c in (5, 9):
                page.mark_ranks((rows[keys[0]], c, rows[keys[-1]], c))
    page.write(end, 3, f"Rank 1 is the best of {TEAMS} (passes, runs and their share: the highest).  Green: top 5.  Red: bottom 5.  Season: the regular season.  Away and home: all games this season.", page.note)
    page.write(end + 1, 3, "Last 5: the latest five games, early in a season also from the one before.  Total yards are after sacks.  Grey and slanted: fewer than 5 games.", page.note)
    return end + 3


def _few(page: Page, top: int, end: int) -> None:
    for side, columns, _, _ in SIDES:
        for a, b, n in ((min(columns["value"], columns["rank"]), max(columns["value"], columns["rank"]), f"nbm_n{side}"), (columns["place"], columns["place"], f"nbm_p{side}")):
            page.few((top, a, end, b), f"=AND(ISNUMBER({cell(top, a)}),{n}<{FEW})")


def _positions(page: Page, row: int) -> None:
    """What each defense allows to quarterbacks, running backs, wide receivers, tight ends and kickers."""
    _heads(page, row, "Detail: what each defense allows, by position (per game, rank 1 = allows most)", '=nbm_aname&" allow"', '=nbm_hname&" allow"', "All opponents at the position")
    first = row + 3
    end = first + sum(1 + len(stats) for _, _, stats in ALLOWED) - 1
    _few(page, first, end)
    places = {}
    for side, columns, name, _ in SIDES:
        for split, setting in (("value", "all"), ("last5", "last 5"), ("place", name.lower())):
            places[side, split] = page.column(f"{name} defense, {setting}: row in DefenseRanks", [
                f'=IF(nbm_ok,IFERROR(MATCH(g_cur&"|{setting}|"&nbm_{side}&"|{p}",DefenseRanks[key],0),0),0)' for p, _, _ in ALLOWED])
    r, groups = first, []
    for n, (position, plural, stats) in enumerate(ALLOWED):
        _group(page, r, plural, 3, 12)
        r += 1
        for label, measure in stats:
            look = {"align": "center", "num_format": number(room=""), **band(0)}
            page.write(r, MID, label, page.fmt(align="center", **band(0)))
            get = lambda column, at: f'=IF({at}=0,"",INDEX(DefenseRanks[{column}],{at}))'
            for side, columns, _, _ in SIDES:
                all_games = places[side, "value"].at(3 + n)
                page.write(r, columns["value"], get(measure, all_games), page.fmt(**{**look, **_side(columns["value"])}, bold=True))
                page.write(r, columns["rank"], get(measure + "_rank", all_games), page.fmt(**{**look, **_side(columns["rank"]), "num_format": "0"}))
                for split in ("last5", "place"):
                    page.write(r, columns[split], get(measure, places[side, split].at(3 + n)), page.fmt(**{**look, **_side(columns[split])}))
            either = f'MAX({places["a", "value"].at(3 + n)},{places["h", "value"].at(3 + n)})'
            page.write(r, 12, get(measure + "_league", either), page.fmt(**look))
            for c in (LEFT["rank"], RIGHT["rank"]):
                page.mark_ranks((r, c, r, c), swap="TRUE" if measure == GOOD_FOR_DEFENSE else "FALSE")
            r += 1
        groups.append((r - 1 - len(stats), r - 1))
    _lines(page, row + 1, groups, 3, 12, (MID, MID + 1, 12))
    page.write(r, 3, "Rank 1 allows the most.  Green: among the 5 that allow the most.  Red: the 5 that allow the least.  Interceptions thrown: the other way round.", page.note)
    page.write(r + 1, 3, f"All numbers here: the regular season.  Fantasy points follow {tab_names.SCORING}.", page.note)


TAB = Tab(tab_names.STRENGTHS, "nbm", write)
