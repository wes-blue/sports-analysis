"""The Matchup sheet: who has the edge in each statistic, the past meetings, then every number of both teams."""

from __future__ import annotations

from xlsxwriter.utility import xl_col_to_name, xl_range_abs, xl_rowcol_to_cell

from .stats import DEFENSE_STATS, LESS_IS_BETTER, TEAM_STATS
from .style import BLUE, GROUP, LEAGUE, LINE, NAVY, NO_DATA, NOTE, PANEL, WARNING, Page, Sheet, Value, band, clock, number

def game_values(p: str = "") -> tuple[Value, ...]:
    """Which game a sheet shows. `p` stands before the names of its yellow cells and values."""
    return (
        Value(f"{p}AwayPickID", f'=IFERROR(INDEX(Teams[team_id],MATCH({p}AwayPick,Teams[team_name],0)),"")'),
        Value(f"{p}HomePickID", f'=IFERROR(INDEX(Teams[team_id],MATCH({p}HomePick,Teams[team_name],0)),"")'),
        Value(f"{p}OwnPick", f'=AND({p}AwayPickID<>"",{p}HomePickID<>"",{p}AwayPickID<>{p}HomePickID)', False),
        Value(f"{p}GameRow", f'=IF({p}OwnPick,"",IFERROR(MATCH({p}GamePick,UpcomingGames[game],0),IFERROR(MATCH(MIN(UpcomingGames[game_order]),UpcomingGames[game_order],0),"")))'),
        Value(f"{p}AwayID", f'=IF({p}OwnPick,{p}AwayPickID,IFERROR(INDEX(UpcomingGames[away_team_id],{p}GameRow)&"",""))'),
        Value(f"{p}HomeID", f'=IF({p}OwnPick,{p}HomePickID,IFERROR(INDEX(UpcomingGames[home_team_id],{p}GameRow)&"",""))'),
        Value(f"{p}AwayName", f'=IFERROR(INDEX(Teams[team_name],MATCH({p}AwayID,Teams[team_id],0)),"Away team")', "Away team"),
        Value(f"{p}HomeName", f'=IFERROR(INDEX(Teams[team_name],MATCH({p}HomeID,Teams[team_id],0)),"Home team")', "Home team"),
        Value(f"{p}AwayCode", f'=IFERROR(INDEX(Teams[team],MATCH({p}AwayID,Teams[team_id],0)),"Away")', "Away"),
        Value(f"{p}HomeCode", f'=IFERROR(INDEX(Teams[team],MATCH({p}HomeID,Teams[team_id],0)),"Home")', "Home"),
    )


def game_problem(p: str = "") -> str:
    """Formula, without "=": what is wrong with the pick, or empty."""
    return (f'IF(COUNT(Status[data_through])=0,"{NO_DATA}",IF(AND({p}AwayPickID<>"",{p}AwayPickID={p}HomePickID),"Pick two different teams.",'
            f'IF({p}OwnPick,"",IF({p}GameRow="","No games in the next 7 days. Pick two teams.",'
            f'IF(AND({p}GamePick<>"",ISNA(MATCH({p}GamePick,UpcomingGames[game],0))),"The game you picked is no longer listed. This is the next one.","")))))')


def game_time(p: str = "") -> str:
    """Formula, without "=": Fri, Dec 25, 12:00 pm ET."""
    return (f'IF({p}OwnPick,"Your own pick",IF({p}GameRow="","",TEXT(INDEX(UpcomingGames[game_date],{p}GameRow),"ddd, mmm d")'
            f'&IF(INDEX(UpcomingGames[tipoff_et],{p}GameRow)="","",", "&{clock(f"INDEX(UpcomingGames[tipoff_et],{p}GameRow)")}&" ET")))')


VALUES = game_values()
STATS = {key: (label, direction, judged) for label, key, direction, judged in TEAM_STATS}
# The lines of the first view, from most to least important, and all lines of the detail
EDGES = [
    ("Overall", ["net_rtg", "reb_pg"]),
    ("Offense", ["off_rtg", "efg_pct", "tov_rate", "oreb_rate", "paint_pts_pg"]),
    ("Defense", ["def_rtg", "opp_efg_pct", "opp_fg3m_pg", "opp_tov_rate", "opp_paint_pts_pg"]),
    ("Pace and shooting", ["pace", "fastbreak_pts_pg", "fg3m_pg", "fg3a_pg", "ft_rate"]),
]
DETAIL = [
    ("Overall", ["margin_pg", "net_rtg", "reb_pg"]),
    ("Offense", ["pts_pg", "off_rtg", "efg_pct", "ast_pg", "tov_rate", "oreb_rate", "paint_pts_pg", "pts_off_tov_pg"]),
    ("Defense", ["opp_pts_pg", "def_rtg", "opp_efg_pct", "opp_fg3m_pg", "opp_reb_pg", "opp_ast_pg", "opp_tov_rate", "stl_pg",
                 "blk_pg", "opp_paint_pts_pg", "opp_fastbreak_pts_pg"]),
    ("Pace and shooting", ["pace", "fastbreak_pts_pg", "fg3m_pg", "fg3a_pg", "ft_rate"]),
]
EVEN = 3                                    # fewer places than this between the teams: even
STEPS = (EVEN, 8, 15, 22)                   # places at which the bar gets its 1st, 2nd, 3rd and 4th cell
AWAY, AWAY_PALE, AWAY_TEXT = BLUE, "#C9D9EE", "#1D3F6E"
HOME, HOME_PALE, HOME_TEXT = "#B45309", "#F6D9BF", "#7A3706"
# Away team, statistic, home team: the statistic is in the middle, and the columns mirror each other
MID, GAP, LAST = 7, 17, 16                  # GAP is hidden: how many places better the away team is
PER_GAME = ('=SeasonLabel&", per game"', "This season, per game")
NOW = 'TeamSeasons[season],CurrentSeason,TeamSeasons[season_type],"REG"'


def _record(table: str, where: str) -> str:
    return f'=IF(COUNTIFS({where})=0,"",SUMIFS({table}[wins],{where})&"-"&SUMIFS({table}[losses],{where}))'


def _rest(side: str) -> str:
    return f'=IF(GameRow="","",IFERROR(INDEX(UpcomingGames[{side}_rest_days],GameRow)&"",""))'


# Label, away team, home team
RECORDS = [
    ("Wins and losses", *(_record("TeamSeasons", f"TeamSeasons[team_id],{team},{NOW}") for team in ("AwayID", "HomeID"))),
    ("Last 10 games", *(_record("TeamForm", f'TeamForm[team_id],{team},TeamForm[split],"LAST10"') for team in ("AwayID", "HomeID"))),
    ("Away record  |  home record", *(_record("TeamForm", f'TeamForm[team_id],{team},TeamForm[split],"{split}"')
                                      for team, split in (("AwayID", "AWAY"), ("HomeID", "HOME")))),
    ("Days off before the game", _rest("away"), _rest("home")),
]
# The games of one team against the other
AGAINST = {own: f"TeamGames[team_id],{own}ID,TeamGames[opponent_id],{other}ID" for own, other in (("Away", "Home"), ("Home", "Away"))}
MEETINGS = 10


def _wins(more: str = "") -> list[str]:
    return [f'COUNTIFS({AGAINST[side]},TeamGames[result],"W"{more})' for side in ("Away", "Home")]


def _wins_at(own: str, other: str) -> tuple:
    return (f'=IF({own}ID="","Wins at the {own.lower()} team","Wins at "&{own}Code)', f"Wins at the {own.lower()} team"), *(
        f'COUNTIFS({AGAINST[side]},TeamGames[result],"W",TeamGames[home_away],"{where}")' for side, where in sorted(((own, "HOME"), (other, "AWAY"))))


# Label, away team, home team, number format
HISTORY = [
    ("Wins, all games", *_wins(), "0"),
    ("Wins, regular season", *_wins(',TeamGames[season_type],"REG"'), "0"),
    ("Wins, playoffs and play-in", *("+".join(pair) for pair in zip(_wins(',TeamGames[season_type],"POST"'), _wins(',TeamGames[season_type],"PLAYIN"'))), "0"),
    (*_wins_at("Away", "Home"), "0"),
    (*_wins_at("Home", "Away"), "0"),
    ("Points per game", *(f"AVERAGEIFS(TeamGames[team_score],{AGAINST[side]})" for side in ("Away", "Home")), "0.0"),
]


def write(page: Page) -> None:
    ws = page.ws
    page.title("Matchup", LAST, through=True)
    ws.set_column(0, 0, None, None, {"hidden": True})
    for first, last, width in ((1, 6, 8.4), (MID, MID, 31), (8, 13, 8.4), (14, LAST, 9)):
        ws.set_column(first, last, width)
    ws.set_column(GAP, GAP, None, None, {"hidden": True})
    ws.freeze_panes(4, 0)

    top = 11
    meetings = top + sum(1 + len(keys) for _, keys in EDGES) + len(RECORDS) + 2
    detail = meetings + 5 + len(HISTORY) + MEETINGS + 2
    rows = _detail_rows(detail + 3)
    _picks(page)
    _names(page, 5, top, meetings - 3)
    _edges(page, top, rows)
    _meetings(page, meetings)
    positions = _detail(page, detail, rows)
    _positions(page, positions)


def _bar(page: Page, row: int, first: int, last: int, content, color: str = NAVY, below: int = 0, **more) -> None:
    look = page.fmt(**{"bg_color": color, "font_color": "white", "bold": True, "align": "center", "valign": "vcenter", **more})
    page.write(row, first, content, look, last if last > first else None, below)


def _picks(page: Page) -> None:
    bold, note = page.fmt(bold=True), page.fmt(font_color=NOTE, italic=True, indent=1)
    page.write(2, 1, "Upcoming game", bold)
    page.pick("GamePick", 2, 3, "", "=GameList", "Pick a game from the list, or clear the cell.", last=MID)
    page.write(2, MID + 1, "Empty shows the next game.", note)
    page.write(3, 1, "Or two teams", bold)
    page.pick("AwayPick", 3, 3, "", "=TeamList", "Pick a team from the list, or clear the cell.", last=6)
    page.pick("HomePick", 3, MID, "", "=TeamList", "Pick a team from the list, or clear the cell.")
    page.write(3, MID + 1, "Away, then home. Both filled in: they replace the game.", note)
    page.write(4, 1, ("=" + game_problem(), NO_DATA), page.fmt(bold=True, font_color=WARNING))


def _names(page: Page, row: int, top: int, end: int) -> None:
    """Both teams, how many edges each has in the rows from `top` to `end`, and its biggest one."""
    gaps = xl_range_abs(top, GAP, end, GAP)
    for i, height in enumerate((27, 18, 18, 20, 8)):
        page.ws.set_row(row + i, height)
    away = (f'COUNTIF({gaps},">={EVEN}")', f"MAX({gaps})", 5, 9)
    home = (f'COUNTIF({gaps},"<=-{EVEN}")', f"MIN({gaps})", 9, 5)
    for first, name, dark, pale, text, (count, biggest, own, other) in (
            (1, "Away", AWAY, AWAY_PALE, AWAY_TEXT, away), (MID + 1, "Home", HOME, HOME_PALE, HOME_TEXT, home)):
        _bar(page, row, first, first + 5, (f"={name}Name", f"{name} team"), dark, font_size=16)
        _bar(page, row + 1, first, first + 5, (f'=IF(COUNT({gaps})=0,"",{count})', ""), pale, below=1, font_size=24, font_color=text)
        at = f"MATCH({biggest},{gaps},0)"
        label, ranks, others = (f"INDEX({xl_range_abs(top, c, end, c)},{at})" for c in (MID, own, other))
        _bar(page, row + 3, first, first + 5, (
            f'=IF(COUNT({gaps})=0,"",IF({count}=0,"none",{label}&", "&{_ordinal(ranks)}&" against "&{_ordinal(others)}))', ""),
            pale, bold=False, font_color="black")
    _bar(page, row, MID, MID, ('=IF(GameRow="","at",IF(INDEX(UpcomingGames[neutral_site],GameRow)=1,"at (neutral site)","at"))', "at"))
    middle = {"color": PANEL, "font_color": "black"}
    _bar(page, row + 1, MID, MID, (
        f'=IF(COUNT({gaps})=0,"","edges out of "&COUNT({gaps})&"  ("&COUNT({gaps})-{away[0]}-{home[0]}&" even)")', ""), **middle)
    _bar(page, row + 2, MID, MID, ("=" + game_time(), ""), **middle)
    _bar(page, row + 3, MID, MID, "◄  biggest edge  ►", **middle)


def _ordinal(number: str) -> str:
    """Formula: 1st, 2nd, 3rd, 4th ... 30th."""
    return f'{number}&IF(AND({number}>10,{number}<14),"th",MID("thstndrdthththththth",2*RIGHT({number},1)+1,2))'


def _group(page: Page, row: int, text: str, first: int, last: int) -> None:
    look = page.fmt(bg_color=GROUP, bold=True, align="center", top=1, top_color=NAVY, bottom=1, bottom_color=LINE)
    for c in range(first, last + 1):
        page.write(row, c, text if c == MID else None, look)


def _line(page: Page, row: int, i: int, cells: dict[int, tuple]) -> None:
    """Row i of a table: column -> content, look. The columns without content get the band."""
    for c in range(1, 14):
        content, look = cells.get(c, (None, {}))
        page.write(row, c, content, page.fmt(**{"align": "center", **band(i), **look}))


def _edges(page: Page, top: int, detail: dict[str, int]) -> None:
    """One line per statistic. The numbers and ranks come from the detail below."""
    row, i = top, 0
    _bar(page, row - 1, 1, 4, ('="◄ "&AwayCode&" better"', "◄ Away better"), align="right")
    for c, text in enumerate(("Rank", "Season", PER_GAME, "Season", "Rank"), start=5):
        _bar(page, row - 1, c, c, text)
    _bar(page, row - 1, 10, 13, ('=HomeCode&" better ►"', "Home better ►"), align="left")

    def line(cells: dict[int, tuple]) -> None:
        nonlocal row, i
        _line(page, row, i, cells)
        row, i = row + 1, i + 1

    for group, keys in EDGES:
        _group(page, row, group, 1, 13)
        row += 1
        if group == "Overall":
            for label, away, home in RECORDS:
                line({6: ((away, ""), {"bold": True}), MID: (label, {}), 8: ((home, ""), {"bold": True})})
        for key in keys:
            label, _, judged = STATS[key]
            value, rank = {"num_format": number(key, room=""), "bold": True}, {"num_format": '0"th"'}
            found = {c: (f'=IF({at}="","",{at})', "") for c, at in ((c, xl_rowcol_to_cell(detail[key], c)) for c in (6, 5, 8, 9))}
            gap, style = f"$R{row + 1}", {"font_color": NOTE, "italic": True}
            if judged:
                page.write(row, GAP, (f'=IF(OR(F{row + 1}="",J{row + 1}=""),"",J{row + 1}-F{row + 1})', ""))
                left = (f'=IF({gap}="","",IF(ABS({gap})<{EVEN},"even",IF({gap}>0,"◄ "&{gap},"")))', ""), {}
                right = (f'=IF({gap}="","",IF(ABS({gap})<{EVEN},"even",IF({gap}<0,-{gap}&" ►","")))', ""), {}
            else:
                left = right = "style", style
            line({4: left, 5: (found[5], rank), 6: (found[6], value), MID: (label, {}), 8: (found[8], value), 9: (found[9], rank), 10: right})
    page.write(row, 1, "Number in the bar: how many places better the team ranks among the 30.  Under 3: even.  Pace and attempts are style, not better or worse.", page.note)

    end = row - 1
    for step, places in enumerate(STEPS):
        page.rule((top, 4 - step, end, 4 - step), f"=AND(ISNUMBER($R{top + 1}),$R{top + 1}>={places})",
                  bg_color=AWAY, font_color="#FFFFFF", bold=True, bottom=1, bottom_color="#FFFFFF")
        page.rule((top, 10 + step, end, 10 + step), f"=AND(ISNUMBER($R{top + 1}),$R{top + 1}<=-{places})",
                  bg_color=HOME, font_color="#FFFFFF", bold=True, bottom=1, bottom_color="#FFFFFF")
    for c in (4, 10):
        page.rule((top, c, end, c), f'={xl_rowcol_to_cell(top, c)}="even"', font_color=NOTE, italic=True)
    for c in (5, 9):
        cell = xl_rowcol_to_cell(top, c)
        for digit, ending in ((1, "st"), (2, "nd"), (3, "rd")):
            page.rule((top, c, end, c), f"=AND(ISNUMBER({cell}),MOD({cell},10)={digit},{cell}<>{10 + digit})", num_format=f'0"{ending}"')


def _meetings(page: Page, row: int) -> None:
    """The record of the two teams against each other, and their latest games. Teams are matched by their IDs. The hidden
    columns hold the place of each game: its game_order on the right, its row in TeamGames on the left."""
    first = row + 4 + len(HISTORY)
    _bar(page, row, 1, LAST, ('=IFERROR("Past meetings since "&INDEX(Seasons[season_label],MATCH(MIN(TeamGames[season]),Seasons[season],0)),"Past meetings")', "Past meetings"), align="left")
    _bar(page, row + 1, 1, 6, ("=AwayName", "Away team"), AWAY)
    _bar(page, row + 1, MID, MID, None)
    _bar(page, row + 1, 8, 13, ("=HomeName", "Home team"), HOME)
    _group(page, row + 2, "Record", 1, 13)
    for i, (label, away, home, form) in enumerate(HISTORY):
        look = {"bold": True, "num_format": form}
        away, home = ((f'=IF($A${first + 1}="","",{found})', "") for found in (away, home))
        _line(page, row + 3 + i, i, {6: (away, look), MID: (label, {}), 8: (home, look)})
    _group(page, first - 1, f"Last {MEETINGS} meetings, newest first", 1, 13)
    for i in range(MEETINGS):
        r = first + i
        n, before = r + 1, f',TeamGames[game_order],"<"&$R{r}' if i else ""
        page.write(r, GAP, (f'=IF(AwayID="","",_xlfn.MAXIFS(TeamGames[game_order],{AGAINST["Away"]}{before}))', ""))
        page.write(r, 0, (f'=IFERROR(MATCH($R{n},TeamGames[game_order],0),"")', ""))

        def of(column: str) -> str:
            return f"INDEX(TeamGames[{column}],$A{n})"
        none = '""' if i else 'IF(OR(AwayID="",COUNT(TeamGames[season])=0),"","No past meetings")'
        place = f'IF({of("home_away")}="HOME","at "&AwayCode,IF({of("home_away")}="AWAY","at "&HomeCode,"neutral site"))'
        kind = f'IF({of("season_type")}="POST","Playoffs",IF({of("season_type")}="PLAYIN","Play-in",IF({of("season_type")}="CUP","NBA Cup final","")))'
        score = {"bold": True, "num_format": "0"}
        _line(page, r, len(HISTORY) + i, {
            5: ((f'=IF($A{n}="","",IF($G{n}>$I{n},"◄ "&$G{n}-$I{n},""))', ""), {}),
            6: ((f'=IF($A{n}="","",{of("team_score")})', ""), score),
            MID: ((f'=IF($A{n}="",{none},TEXT({of("game_date")},"ddd, mmm d, yyyy")&"   "&{place})', ""), {}),
            8: ((f'=IF($A{n}="","",{of("opponent_score")})', ""), score),
            9: ((f'=IF($A{n}="","",IF($I{n}>$G{n},$I{n}-$G{n}&" ►",""))', ""), {}),
            11: ((f'=IF($A{n}="","",{kind})', ""), {"font_color": NOTE, "italic": True})})
    end = first + MEETINGS
    for c, color in ((5, AWAY), (9, HOME)):
        page.rule((first, c, end - 1, c), f'={xl_rowcol_to_cell(first, c)}<>""', bg_color=color, font_color="#FFFFFF", bold=True, bottom=1, bottom_color="#FFFFFF")
    page.write(end, 1, "Number in the bar: won by how many points.  The Cup final counts only in all games and points per game.  Past meetings say little about the next game.", page.note)
    page.write(end + 1, 1, "Games on a neutral court count at neither team.  Those of summer 2020 were all in Orlando, but count at the team that the schedule names as home.", page.note)


def _detail_rows(first: int) -> dict[str, int]:
    """The row of each statistic in the detail."""
    rows, row = {}, first
    for _, keys in DETAIL:
        rows |= {key: row + 1 + i for i, key in enumerate(keys)}
        row += 1 + len(keys)
    return rows


def _detail(page: Page, row: int, rows: dict[str, int]) -> int:
    """Every team number: season, rank, last 10 games, and away or home games."""
    _bar(page, row, 1, LAST, "Detail: every team number", align="left")
    _bar(page, row + 1, 3, 6, ("=AwayName", "Away team"), AWAY)
    _bar(page, row + 1, MID, MID, None)
    _bar(page, row + 1, 8, 11, ("=HomeName", "Home team"), HOME)
    _bar(page, row + 1, 12, 12, "League", LEAGUE)
    for c, text in enumerate(("Away", "Last 10", "Rank", "Season", PER_GAME, "Season", "Rank", "Last 10", "Home", "average"), start=3):
        _bar(page, row + 2, c, c, text)
    # Column of the season, its rank, the last 10 games and the away or home games; team; split
    sides = ((6, 5, 4, 3, "AwayID", "AWAY"), (8, 9, 10, 11, "HomeID", "HOME"))
    i = 0
    for group, keys in DETAIL:
        _group(page, rows[keys[0]] - 1, group, 3, 12)
        for key in keys:
            (label, direction, _), r = STATS[key], rows[key]
            page.write(r, 0, key)
            look = {"align": "center", "num_format": number(key, room=""), **band(i)}
            page.write(r, MID, label, page.fmt(align="center", **band(i)))
            season, form = (f"INDEX({t}[#Data],0,MATCH($A{r + 1},{t}[#Headers],0))" for t in ("TeamSeasons", "TeamForm"))
            for value, rank, last10, part, team, split in sides:
                own = xl_rowcol_to_cell(r, value)
                page.write(r, value, (f'=IFERROR(AVERAGEIFS({season},TeamSeasons[team_id],{team},{NOW}),"")', ""), page.fmt(**look, bold=True))
                page.write(r, rank, (f'=IF({own}="","",COUNTIFS({NOW},TeamSeasons[team],"<>LEAGUE",{season},"{">" if direction > 0 else "<"}"&{own})+1)', ""),
                           page.fmt(**{**look, "num_format": "0"}))
                for c, s in ((last10, "LAST10"), (part, split)):
                    page.write(r, c, (f'=IFERROR(AVERAGEIFS({form},TeamForm[team_id],{team},TeamForm[split],"{s}"),"")', ""), page.fmt(**look))
            page.write(r, 12, (f'=IFERROR(AVERAGEIFS({season},TeamSeasons[team],"LEAGUE",{NOW}),"")', ""), page.fmt(**look))
            i += 1
    top, end = min(rows.values()), max(rows.values()) + 1
    judged = ",".join(f'$A{top + 1}<>"{key}"' for _, key, _, judged in TEAM_STATS if not judged)
    for c in (5, 9):
        page.mark_ranks((top, c, end - 1, c), when=f"AND({judged})")
    page.write(end, 3, "Rank 1 is the best of 30 (pace and attempts: the highest).  Green: top 5.  Red: bottom 5.  Last 10, away and home count all games this season.", page.note)
    return end + 2


def _positions(page: Page, row: int) -> None:
    """What each team allows to guards, forwards and centers."""
    _bar(page, row, 1, LAST, "Detail: what each team allows, by position (per game)", align="left")
    _bar(page, row + 1, 1, 6, ('=AwayName&" allow"', "Away team allow"), AWAY)
    _bar(page, row + 1, MID, MID, None)
    _bar(page, row + 1, 8, 13, ('=HomeName&" allow"', "Home team allow"), HOME)
    _bar(page, row + 1, 14, LAST, "League average", LEAGUE)
    _bar(page, row + 2, MID, MID, "All opponents at the position")
    first = row + 3
    for p, (position, plural) in enumerate((("G", "Guards"), ("F", "Forwards"), ("C", "Centers"))):
        where = f'DefenseByPosition[season],CurrentSeason,DefenseByPosition[season_type],"REG",DefenseByPosition[position],"{position}"'
        away, home, league = 1 + 2 * p, 8 + 2 * p, 14 + p
        for c, text in ((away, plural), (away + 1, "Rank"), (home, plural), (home + 1, "Rank"), (league, plural)):
            _bar(page, row + 2, c, c, text)
        for i, (label, key) in enumerate(DEFENSE_STATS):
            r = first + i
            column = f"INDEX(DefenseByPosition[#Data],0,MATCH($A{r + 1},DefenseByPosition[#Headers],0))"
            look = {"align": "center", **band(i)}
            edge = {"left": 1, "left_color": LINE, "num_format": number(key, room="")}
            for c, who in ((away, "DefenseByPosition[team_id],AwayID"), (home, "DefenseByPosition[team_id],HomeID"), (league, 'DefenseByPosition[team],"LEAGUE"')):
                page.write(r, c, (f'=IFERROR(AVERAGEIFS({column},{where},{who}),"")', ""), page.fmt(**look, **edge, bold=c != league))
                if c != league:
                    own = f"{xl_col_to_name(c)}{r + 1}"
                    page.write(r, c + 1, (f'=IF({own}="","",COUNTIFS({where},DefenseByPosition[team],"<>LEAGUE",{column},">"&{own})+1)', ""), page.fmt(**look, num_format="0"))
        for c in (away + 1, home + 1):
            page.mark_ranks((first, c, first + len(DEFENSE_STATS) - 1, c), swap=f'$A{first + 1}="{LESS_IS_BETTER}"')
    for i, (label, key) in enumerate(DEFENSE_STATS):
        page.key(first + i, 0, key)
        page.write(first + i, MID, label, page.fmt(align="center", bold=True, **band(i)))
    note = "Rank 1 allows the most.  Green: among the 5 that allow the most.  Red: the 5 that allow the least.  Turnovers (TOV): the other way round.  "
    page.write(first + len(DEFENSE_STATS), 1, (f'="{note}"&ScoringNote', note), page.note)


SHEET = Sheet("Matchup", "Two teams: who has the edge, their past meetings, then every number, also what each allows to guards, forwards and centers.", write, VALUES)
