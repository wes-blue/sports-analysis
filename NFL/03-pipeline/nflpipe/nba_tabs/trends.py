"""``Trend Charts``: up to three players or teams season by season, then the first of them game by game and month by month.

The games of each pick are copied to the hidden sheet, one per row and newest first. Every number above comes from there, so a
filter needs nothing special. Only what a team's players did (passing yards, for example) is added up per season in PlayerGames:
single games of that kind would take thousands of searches through 70,000 rows.
"""

from __future__ import annotations

from typing import NamedTuple

from .. import palette, tab_names
from ..one_screens import GAME_CELLS, NUMBER, POSITIONS, lit
from .charts import Chart, Series
from .player import ORDER, PLURALS
from .shared import BLUE, FEW, GREY, LINE, NOTE, PANEL, TEAMS, TYPE_A_NAME, WARNING, Page, Tab, area, band, cell, number, span

INPUTS, INPUT_ROWS = 2, 4                                # the block with the yellow cells: a header and four rows, then a message
MESSAGE = INPUTS + INPUT_ROWS + 1
CHART, CHART_ROWS = MESSAGE + 1, 14                      # the last of these rows names the seasons below the chart
TABLE = CHART + CHART_ROWS + 2                           # header of the seasons; the row above it is hidden and has them as numbers
SEASONS, FIRST = 10, 3
LAST = FIRST + SEASONS - 1
LINES = (("●", palette.AWAY, "circle"), ("■", palette.HOME, "square"), ("▲", palette.THIRD, "triangle"))
SECOND, REFERENCE = len(LINES) + 1, len(LINES) + 2       # rows of the table, counted from its header
PLAYED = REFERENCE + 1                                   # the first of the rows with the number of games
END = REFERENCE + len(LINES)
GAMES = TABLE + END + 4
GAME_CHART, GAME_CHART_ROWS = GAMES + 2, 14
MONTH_TABLE = GAME_CHART + GAME_CHART_ROWS + 3
MONTHS = ((9, "September"), (10, "October"), (11, "November"), (12, "December"), (1, "January"), (2, "February"))
WIDTHS, SEASON_WIDTH, MARGIN = (3.5, 25), 12.4, 11       # the margin leaves room for the right-hand axis
GREY_LINE, NUMBER_LINE = palette.QUIET, palette.HOME
ROOM = 250                                               # games of one player, D/ST or team; the most so far are 185
SHOWN = 50                                               # games in the second chart: about three seasons
ROLLING = (3, 5, 10)
REGULARS = 32                                            # the best of a position in fantasy points: one for each team
FAR = 10 ** 9


class Stat(NamedTuple):
    """``kind``: where a game has it. G: in the player's row. For teams, T: TeamGames, U: the row of its own D/ST, O: that of the
    other D/ST, P and Q: added up over its players or those against it, only for whole seasons. N games, W wins, L losses."""
    label: str
    kind: str
    a: str = ""
    b: str = ""
    weight: int = 1
    d1: str = ""
    d2: str = ""
    factor: int = 1


POINTS = Stat("Fantasy points", "G", "fantasy_points")
PASS = [Stat("Passing yards", "G", "passing_yards"), Stat("Passing touchdowns", "G", "passing_tds"), Stat("Interceptions thrown", "G", "passing_interceptions"), Stat("Completions", "G", "completions"),
        Stat("Pass attempts", "G", "attempts"), Stat("Completed passes %", "G", "completions", d1="attempts", factor=100), Stat("Yards per pass", "G", "passing_yards", d1="attempts")]
RUN = [Stat("Rushing yards", "G", "rushing_yards"), Stat("Rushing touchdowns", "G", "rushing_tds"), Stat("Carries", "G", "carries"), Stat("Yards per carry", "G", "rushing_yards", d1="carries")]
CATCH = [Stat("Receiving yards", "G", "receiving_yards"), Stat("Receiving touchdowns", "G", "receiving_tds"), Stat("Catches", "G", "receptions"), Stat("Targets", "G", "targets"),
         Stat("Catch %", "G", "receptions", d1="targets", factor=100), Stat("Yards per catch", "G", "receiving_yards", d1="receptions"), Stat("Yards per target", "G", "receiving_yards", d1="targets")]
PASS_RUN = [Stat("Passing + rushing yards", "G", "passing_yards", "rushing_yards"), Stat("Passing + rushing TDs", "G", "passing_tds", "rushing_tds")]
RUN_CATCH = [Stat("Rushing + receiving yards", "G", "rushing_yards", "receiving_yards"), Stat("Rushing + receiving TDs", "G", "rushing_tds", "receiving_tds"), Stat("Touches", "G", "carries", "receptions")]
KICK = [Stat("Field goals made", "G", "fg_made"), Stat("Field goals missed", "G", "fg_missed"), Stat("Field goal %", "G", "fg_made", d1="fg_made", d2="fg_missed", factor=100),
        Stat("Extra points made", "G", "pat_made"), Stat("Extra points missed", "G", "pat_missed"), Stat("Points kicked", "G", "fg_made", "pat_made", 3)]
UNIT = [("Sacks", "dst_sacks", ""), ("Interceptions", "dst_interceptions", ""), ("Fumbles recovered", "dst_fumble_recoveries", ""), ("Takeaways", "dst_interceptions", "dst_fumble_recoveries"),
        ("Yards allowed", "dst_yards_allowed", "")]
DEFENSE = [*(Stat(label, "G", a, b) for label, a, b in UNIT), Stat("Points allowed", "G", "dst_points_allowed")]
LOST, PLAYED_GAMES = Stat("Fumbles lost", "G", "fumbles_lost_total"), Stat("Games played", "N")
OF_POSITION = {"QB": [POINTS, *PASS, *RUN, *PASS_RUN, LOST], "RB": [POINTS, *RUN, *CATCH, *RUN_CATCH, LOST], "WR": [POINTS, *CATCH, *RUN, *RUN_CATCH, LOST], "K": [POINTS, *KICK], "DST": [POINTS, *DEFENSE]}
OF_POSITION["TE"] = OF_POSITION["WR"]
PLAYER_STATS = [POINTS, *PASS, *RUN, *CATCH, *PASS_RUN, *RUN_CATCH, LOST, *KICK, *DEFENSE, PLAYED_GAMES]
# The names both lists share are the same, so switching between players and teams keeps the statistic
TEAM_STATS = [
    Stat("Points", "T", "points_for"), Stat("Points allowed", "T", "points_against"), Stat("Margin", "T", "margin"), Stat("Total points of both", "T", "total_points"), Stat("Wins", "W"), Stat("Losses", "L"),
    Stat("Fantasy points", "T", "fp_off"), *(Stat(f"Fantasy points, {p}", "T", f"fp_{p.lower()}") for p in ("QB", "RB", "WR", "TE", "K")), Stat("Fantasy points, D/ST", "T", "fp_dst"),
    Stat("Total yards", "O", "dst_yards_allowed"), Stat("Turnovers", "O", "dst_interceptions", "dst_fumble_recoveries"), Stat("Sacks taken", "O", "dst_sacks"), *(Stat(label, "U", a, b) for label, a, b in UNIT),
    *(s._replace(kind="P") for s in (*PASS, *RUN)),
    *(s._replace(kind="Q", label=s.label + " allowed") for s in (PASS[0], PASS[1], PASS[6], RUN[0], RUN[1], RUN[3])), PLAYED_GAMES]
LISTS = [*([*OF_POSITION[p], PLAYED_GAMES] for p in ORDER), PLAYER_STATS, TEAM_STATS]
STRIPE = palette.LIGHT[palette.CARD]                     # every second row; the marks of the lines stay readable on it
WHOLE = ("N", "W", "L")                                  # counts of a season, never an average
CHOICES = {"where": ("Home", "Away"), "result": ("Won", "Lost")}



def write(page: Page) -> None:
    page.title(LAST + 1)
    page.active = "D5"
    page.set_column(0, 0, hidden=True)
    for c, width in enumerate((*WIDTHS, *[SEASON_WIDTH] * SEASONS, MARGIN), start=1):
        page.set_column(c, c, width)
    page.freeze_panes(MESSAGE + 1, 0)
    _inputs(page)
    _choice(page)
    games = _games_of(page)
    _seasons(page, games)
    _season_chart(page)
    shown = _shown_games(page, games)
    _game_by_game(page, games, shown)
    _months(page, games)
    page.message(MESSAGE, 1, _message())
    page.rule((MESSAGE, 1, MESSAGE, 1), f'=AND({cell(MESSAGE, 1, True, True)}<>"",nbt_wrong=0)', font_color=NOTE, bold=False)


# ---------------------------------------------------------------- the yellow cells
def _inputs(page: Page) -> None:
    """What to show, for whom, and from which seasons and games."""
    kind = cell(INPUTS + 1, FIRST, True, True)
    who, clear = f'=CHOOSE(IF({kind}="Teams",1,2),t_label,nba_players)', "Pick a name from the list, or clear the cell."
    season = "Pick a season from the list, or clear the cell."
    blocks = [
        ("What", 1, FIRST, FIRST + 1, [
            ("Compare", "kind", "Players", ["Players", "Teams"], "Pick one of the two."),
            ("Statistic", "stat", "Fantasy points", "=nbt_stats", "Pick a statistic from the list."),
            ("Second statistic (dashed)", "stat2", None, "=nbt_stats", "Pick a statistic from the list, or clear the cell."),
            ("Per", "per", "Game", ["Game", "Season"], "Game: an average. Season: the total.")]),
        ("Who", 5, 6, 7, [
            ("First", "pick1", "Josh Allen", who, TYPE_A_NAME),
            ("Second", "pick2", "Patrick Mahomes", who, clear),
            ("Third", "pick3", "Lamar Jackson", who, clear),
            ("Reference", "reference", "None", ["None", "NFL average", "Position average"], "Pick one from the list.")]),
        ("Which seasons", 8, 9, 10, [
            ("Games", "games", "Regular season", ["Regular season", "Playoffs"], "Pick one of the two."),
            ("From season", "from", None, "=nbt_years", season),
            ("To season", "to", None, "=nbt_years", season)]),
        ("Which games", 11, 12, 13, [
            ("Where", "where", "All", ["All", *CHOICES["where"]], "Pick from the list."),
            ("Against", "against", "All", "=nbt_opponents", "Pick from the list."),
            ("Result", "result", "All", ["All", *CHOICES["result"]], "Pick from the list.")]),
    ]
    starts = {first: head for head, first, *_ in blocks}
    for r in range(INPUTS, INPUTS + INPUT_ROWS + 1):
        for c in range(1, LAST + 2):
            look = {"bg_color": BLUE, "font_color": "white"} if r == INPUTS else {"bg_color": PANEL}
            page.write(r, c, starts.get(c) if r == INPUTS else None, page.fmt(bold=True, **look, **({"indent": 1} if c in starts and c > 1 else {})))
    for _, first, box, last, lines in blocks:
        for r, (label, name, value, source, message) in enumerate(lines, start=INPUTS + 1):
            page.write(r, first, label, page.fmt(bold=True, bg_color=PANEL, **({"indent": 1} if first > 1 else {})))
            page.pick("nbt_" + name, r, box, value, source, message, last=last)
        page.two_yellows(INPUTS + 1, INPUTS + len(lines), box, last)
    page.write(INPUTS + 4, 9, "Blank: all seasons", page.fmt(italic=True, font_color=NOTE, bg_color=PANEL))


def _choice(page: Page) -> None:
    value, column = page.value, page.column
    value("nbt_teams", '=nbt_kind="Teams"', "Teams instead of players")
    for k in (1, 2, 3):
        page.typed(f"nbt_t{k}", f"nbt_pick{k}")
        value(f"nbt_n{k}", f"=IF(has_data,IF(nbt_teams,IFERROR(MATCH(nbt_t{k},t_label,0),0),IFERROR(MATCH(nbt_t{k},nba_players,0),0)),0)", f"Pick {k}: place in the list of teams or players (0 = not there)")
        value(f"nbt_first{k}", f"=IF(nbt_n{k}=0,0,IF(nbt_teams,INDEX(t_first,nbt_n{k}),INDEX(nba_first,nbt_n{k})))", "First row: of a team in TeamGames, of a player in PlayerGames")
        value(f"nbt_count{k}", f"=IF(nbt_n{k}=0,0,IF(nbt_teams,INDEX(t_games,nbt_n{k}),INDEX(nba_last,nbt_n{k})-nbt_first{k}+1))", "All games since 2017")
        value(f"nbt_unit{k}", f'=IF(OR(nbt_n{k}=0,NOT(nbt_teams)),0,IFERROR(INDEX(nba_first,MATCH(INDEX(t_code,nbt_n{k})&" D/ST",nba_players,0)),0))', "The D/ST of a team: first row in PlayerGames")
    order = column("Positions", ORDER)
    value("nbt_g", f'=IF(OR(nbt_teams,nbt_n1=0),0,MATCH(INDEX(nba_position,MAX(1,nbt_n1)),{order.area},0))', "Position of the first player: its number (0 = none)")
    value("nbt_position", f'=IF(nbt_g=0,"",{order.pick("MAX(1,nbt_g)")})', "The position")

    # The statistics: what can be picked now, and what each one is
    size = max(map(len, LISTS))
    listed = column("Statistics by position, of all players and of teams", [x for s in LISTS for x in [*(y.label for y in s), *[None] * (size - len(s))]])
    value("nbt_set", f"=IF(nbt_teams,{len(LISTS)},IF(nbt_g=0,{len(LISTS) - 1},nbt_g))", "Which of these lists")
    now = column("Statistics to pick", [f'={listed.pick(f"(nbt_set-1)*{size}+{i + 1}")}&""' for i in range(size)])
    counts = column("Length of each list", [len(s) for s in LISTS])
    page.shop.name("nbt_stats", f"{now.at(3)}:INDEX({now.area},{counts.pick('nbt_set')})", "nbt")
    every = [*PLAYER_STATS, *TEAM_STATS]
    parts = {f: column(f"All statistics: {f}", [x if x != "" else None for x in (getattr(s, f) for s in every)]) for f in Stat._fields}
    names = parts["label"]
    halves = [f"{names.at(3)}:{names.at(2 + len(PLAYER_STATS))}", f"{names.at(3 + len(PLAYER_STATS))}:{names.at(2 + len(every))}"]
    for s in ("", "2"):
        page.typed(f"nbt_ts{s}", f"nbt_stat{s}")
        value(f"nbt_row{s}", f"=IF(nbt_teams,IFERROR(MATCH(nbt_ts{s},{halves[1]},0)+{len(PLAYER_STATS)},0),IFERROR(MATCH(nbt_ts{s},{halves[0]},0),0))", "The statistic: its row in the list of all (0 = none)")
        of = lambda f: parts[f].pick(f"nbt_row{s}")
        value(f"nbt_k{s}", f'=IF(nbt_row{s}=0,"",{of("kind")})', "Where a game has it, see trends.py")
        for f in ("a", "b", "d1", "d2"):
            heads = lambda t: f"MATCH({of(f)},{t}[[#Headers],[season]:[built_utc]],0)"
            value(f"nbt_{f}{s}", f'=IF(nbt_row{s}=0,0,IF({of(f)}="",0,IF(nbt_k{s}="T",{heads("TeamGames")},{heads("PlayerGames")})))', {"a": "Its column", "b": "One to add to it", "d1": "One to divide by", "d2": "One to add to that"}[f])
            value(f"nbt_r{f}{s}", f'=IF(nbt_row{s}=0,0,IF({of(f)}="",0,IFERROR({heads("PlayerSeasons")},-1)))', "The same in PlayerSeasons (-1 = not there)")
        value(f"nbt_w{s}", f"=IF(nbt_row{s}=0,1,{of('weight')})", "How often the first column counts")
        value(f"nbt_factor{s}", f"=IF(nbt_row{s}=0,1,{of('factor')})", "100 for a percentage")
        value(f"nbt_whole{s}", f"=OR({','.join(f'nbt_k{s}={chr(34)}{k}{chr(34)}' for k in WHOLE)})", "A count of the season, never an average")
        value(f"nbt_total{s}", f'=OR(nbt_whole{s},AND(nbt_per="Season",nbt_d1{s}=0))', "Show the total of the season")
        value(f"nbt_single{s}", f'=AND(nbt_row{s}>0,nbt_k{s}<>"P",nbt_k{s}<>"Q")', "Single games have it")

    # Seasons and games that count
    value("nbt_type", '=IF(nbt_games="Playoffs","POST","REG")', "Games")
    years = column("Seasons to pick", [f'=IF(AND(has_data,g_cur-{i}>=g_first),g_cur-{i},"")' for i in range(25)])
    page.shop.name("nbt_years", f"{years.at(3)}:INDEX({years.area},MAX(1,COUNT({years.area})))", "nbt")
    for name in ("from", "to"):
        value(f"nbt_{name}0", f'=IF(nbt_{name}="",0,IF(ISNUMBER(nbt_{name}),IF(AND(nbt_{name}>=g_first,nbt_{name}<=g_cur),nbt_{name},0),0))', f"{name.capitalize()} season (0 = none)")
    value("nbt_last", "=IF(nbt_from0=0,IF(nbt_to0=0,g_cur,nbt_to0),IF(nbt_to0=0,g_cur,MAX(nbt_from0,nbt_to0)))", "Last season shown")
    value("nbt_begin", f"=MAX(nbt_last-{SEASONS - 1},g_first,IF(nbt_to0=0,nbt_from0,IF(nbt_from0=0,0,MIN(nbt_from0,nbt_to0))))", "First season shown")
    opponents = column("Opponents to pick", ["All", *(f"=INDEX(t_label,{i})" for i in range(1, TEAMS + 1))])
    page.shop.name("nbt_opponents", opponents.area, "nbt")
    page.typed("nbt_ta", "nbt_against")
    unset = lambda name: f'OR(nbt_{name}="",nbt_{name}="All")'
    for name, codes in (("where", ("Home", "Away")), ("result", ("W", "L"))):
        one, two = CHOICES[name]
        value(f"nbt_f{name}", f'=IF({unset(name)},"",IF(nbt_{name}="{one}","{codes[0]}",IF(nbt_{name}="{two}","{codes[1]}","-")))', f"Filter {name}: empty = all, - = not in the list")
    value("nbt_fagainst", f'=IF({unset("against")},"",IFERROR(INDEX(t_code,MATCH(nbt_ta,t_label,0)),"-"))', "Filter against")
    value("nbt_filtered", '=nbt_fwhere&nbt_fagainst&nbt_fresult<>""', "A filter is set")

    # Words
    value("nbt_filter", ('=IF(nbt_filtered,": "&MID(IF(OR(nbt_fwhere="",nbt_fwhere="-"),"",", "&LOWER(nbt_where))&IF(OR(nbt_fagainst="",nbt_fagainst="-"),"",", against "&nbt_fagainst)'
                         '&IF(OR(nbt_fresult="",nbt_fresult="-"),"",", "&LOWER(nbt_result)),3,99),"")'), "The filters in words")
    unit = lambda s: f'IF(OR(nbt_whole{s},nbt_d1{s}>0),"",IF(nbt_total{s},", total of the season"," per game"))'
    value("nbt_title", f'=IF(nbt_row=0,"Pick a statistic",nbt_stat&{unit("")}&", "&LOWER(nbt_games)&nbt_filter)', "Title")
    value("nbt_title2", f'=IF(nbt_row2=0,"",nbt_stat2&{unit("2")})', "Second statistic in words")
    value("nbt_none", '=OR(nbt_reference="",nbt_reference="None")', "No reference line")
    value("nbt_route", ('=IF(OR(nbt_none,nbt_row=0,nbt_k="W",nbt_k="L"),0,IF(nbt_teams,1,IF(AND(nbt_reference="Position average",nbt_g=0),0,IF(AND(nbt_type="REG",nbt_ra>-1),2,IF(nbt_total,0,3)))))'),
          "Reference from: 0 nowhere, 1 all teams, 2 the best players in PlayerSeasons, 3 all their games in PlayerGames")
    plural = "CHOOSE(MAX(1,nbt_g)," + ",".join(f'"{p}"' for p in PLURALS) + ")"
    value("nbt_line", f'=IF(nbt_route=0,"",IF(OR(nbt_teams,nbt_reference<>"Position average"),"NFL average","Average of "&{plural}))', "Name of the reference line")
    value("nbt_chart", '=nbt_title&IF(nbt_line="","","    ·    Dotted: "&nbt_line)&IF(OR(nbt_title2="",nbt_n1=0),"","    ·    Dashed: "&nbt_title2)', "Title of the first chart")
    value("nbt_limit", '=IF(ISNUMBER(nbt_number),IF(AND(nbt_factor=100,ABS(nbt_number)<=1),100,1)*nbt_number,"")', "Your number; a percentage may be typed as 65, 65% or 0.65")
    value("nbt_roll", f'=IF(ISNUMBER(nbt_rolling),IF(OR({",".join(f"nbt_rolling={n}" for n in ROLLING)}),nbt_rolling,0),0)', "Games of the rolling average (0 = none)")
    value("nbt_text", f"={_wrong()}", "What is wrong with the yellow cells")
    value("nbt_wrong", '=IF(nbt_text="",0,1)', "Something is wrong")


def _wrong() -> str:
    """What is wrong with the yellow cells."""
    def listed(parts, before: str, after: str) -> str:
        names = "&".join(f'IF({wrong},{name}&", ","")' for wrong, name in parts)
        return f'IF({names}="","",{before}&LEFT({names},LEN({names})-2)&"{after} ")'
    return "&".join((
        'IF(OR(nbt_kind="Players",nbt_teams),"","Compare players or teams: pick one of the two. ")',
        'IF(nbt_row=0,"Pick a statistic for "&LOWER(nbt_kind)&". ","")',
        'IF(AND(nbt_stat2<>"",nbt_row2=0),"Pick a second statistic for "&LOWER(nbt_kind)&". ","")',
        'IF(AND(nbt_pick1="",nbt_pick2="",nbt_pick3=""),"Pick a name. ","")',
        listed([(f'AND(nbt_pick{k}<>"",nbt_n{k}=0)', f"nbt_pick{k}") for k in (1, 2, 3)], '"Not in the list of "&LOWER(nbt_kind)&": "', ". Pick again."),
        *(f'IF(AND(nbt_{end}<>"",nbt_{end}0=0),"The season "&nbt_{end}&" is not in the list. ","")' for end in ("from", "to")),
        listed([(f'nbt_f{name}="-"', f'"{name.capitalize()}"') for name in ("where", "against", "result")], '"Pick from the list: "', "."),
        listed([(f"AND(nbt_filtered,nbt_row{s}>0,NOT(nbt_single{s}))", f"nbt_stat{s}") for s in ("", "2")], '"The filters do not work for "', " of teams.")))


def _message() -> str:
    few = f'IF(MAX({area(TABLE + PLAYED, FIRST, TABLE + PLAYED, LAST)})=0,"No game fits.","")'
    return f'IF(nbt_wrong=1,nbt_text,IF(nbt_n1=0,"",{few}))'


# ---------------------------------------------------------------- the games of the picks
def _games_of(page: Page) -> dict[str, object]:
    """The games of each pick, newest first: what each is, whether it counts, and what to add up above and below the line."""
    n = range(1, ROOM + 1)
    out: dict[str, object] = {}
    place = page.column("Game", list(n))
    i = f"${place.letter}{{r}}"
    for k in (1, 2, 3):
        add = lambda key, head, text: out.setdefault(f"{key}{k}", page.column(f"Pick {k}: {head}", [text] * ROOM))
        own = lambda key: f"${out[f'{key}{k}'].letter}{{r}}"
        there = lambda text, other='""': f"=IF({i}>nbt_count{k},{other},{text})"
        code = f"IF(nbt_teams,INDEX(t_code,nbt_n{k}),INDEX(PlayerGames[team],nbt_first{k}+{i}-1))"
        add("team", "team, its place in the list", there(f"IF(nbt_teams,nbt_n{k},MATCH({code},t_code,0))"))

        def rows(team: str):
            return lambda c: f"INDEX(TeamGames[{c}],INDEX(t_first,{team})):INDEX(TeamGames[{c}],INDEX(t_first,{team})+INDEX(t_games,{team})-1)"

        def same_game(team: str, season: str, week: str) -> str:
            """The row of a game in TeamGames: a team's games stand newest first, so the later ones say where it is."""
            of = rows(team)
            return f'INDEX(t_first,{team})+COUNTIF({of("season")},">"&{season})+COUNTIFS({of("season")},{season},{of("week")},">"&{week})'
        mine = lambda c: f"INDEX(PlayerGames[{c}],nbt_first{k}+{i}-1)"
        add("game", "row in TeamGames", there(f"IF(nbt_teams,nbt_first{k}+{i}-1,{same_game(own('team'), mine('season'), mine('week'))})"))
        tg = lambda c: f"INDEX(TeamGames[{c}],{own('game')})"
        add("season", "season", there(tg("season")))
        add("result", "result", there(f'{tg("result")}&""'))
        add("fits", "it counts", there(f'IF(AND({tg("season_type")}=nbt_type,OR(NOT(nbt_teams),{own("result")}<>""),OR(nbt_fwhere="",{tg("venue")}=nbt_fwhere),OR(nbt_fagainst="",{tg("opponent")}=nbt_fagainst),'
                                       f'OR(nbt_fresult="",{own("result")}=nbt_fresult)),1,0)', "0"))
        # The row of PlayerGames: the player's own, or that of the D/ST of the team
        add("own", "row in PlayerGames", there(f'IF(nbt_teams,IF(OR(nbt_unit{k}=0,{tg("fp_games_ago")}=""),"",nbt_unit{k}+{tg("fp_games_ago")}-1),nbt_first{k}+{i}-1)'))
        foe, theirs = f"MATCH({tg('opponent')},t_code,0)", 'INDEX(nba_first,MATCH({}&" D/ST",nba_players,0))'.format(tg("opponent"))
        ago = f"INDEX(TeamGames[fp_games_ago],{same_game(foe, own('season'), tg('week'))})"
        add("other", "row of the other D/ST", there(f'IF(AND(nbt_teams,OR(nbt_k="O",nbt_k2="O")),IFERROR(IF({ago}="","",{theirs}+{ago}-1),""),"")'))
        for s in ("", "2") if k == 1 else ("",):
            src = f'IF(nbt_k{s}="O",{own("other")},{own("own")})'
            of_team = lambda f: f"INDEX(TeamGames[[season]:[built_utc]],{own('game')},MAX(1,nbt_{f}{s}))"
            of_game = lambda f: f"INDEX({GAME_CELLS},{src},MAX(1,nbt_{f}{s}))"
            count = "".join(f'IF(nbt_k{s}="{a}",IF({own("result")}="{a}",1,0),' for a in "WL")
            add("top" + s + "_", "to add up" + (", second statistic" if s else ""), there(
                f'IF(NOT(nbt_single{s}),"",IF(nbt_k{s}="N",1,{count}IF(nbt_k{s}="T",IF({of_team("a")}="","",{of_team("a")}),'
                f'IF({src}="","",nbt_w{s}*{of_game("a")}+IF(nbt_b{s}=0,0,{of_game("b")})))))))'))
            add("bottom" + s + "_", "divide by" + (", second statistic" if s else ""), f'=IF({own("top" + s + "_")}="","",IF(nbt_d1{s}=0,1,{of_game("d1")}+IF(nbt_d2{s}=0,0,{of_game("d2")})))')
    return out


# ---------------------------------------------------------------- the seasons
def _season_value(k: int, s: str, season: str, games: dict, played: str, total: str | None = None) -> str:
    """The average (or the total) of a pick in a season. ``played``: its games there. ``total``: another test for the total."""
    total = total or f"nbt_total{s}"
    fits = f"{games[f'season{k}'].area},{season},{games[f'fits{k}'].area},1"
    top, bottom = (games[f"{part}{s}_{k}"].area for part in ("top", "bottom"))
    single = f'IF(COUNTIFS({fits},{top},{NUMBER})=0,"",IF({total},SUMIFS({top},{fits}),IF(SUMIFS({bottom},{fits})=0,"",ROUND(nbt_factor{s}*SUMIFS({top},{fits})/SUMIFS({bottom},{fits}),9))))'
    if total == "FALSE":
        return single
    whole = lambda f: f"INDEX({GAME_CELLS},1,MAX(1,nbt_{f}{s})):INDEX({GAME_CELLS},g_rows,MAX(1,nbt_{f}{s}))"
    side = f"INDEX({GAME_CELLS},1,nbt_side{s}):INDEX({GAME_CELLS},g_rows,nbt_side{s})"
    add = lambda f: f"SUMIFS({whole(f)},{side},INDEX(t_code,nbt_n{k}),{span('season', '1', 'g_rows')},{season},{span('season_type', '1', 'g_rows')},nbt_type)"
    with_numbers = f"COUNTIFS({fits},{games[f'own{k}'].area},{NUMBER})"
    players = f'IF(OR(nbt_filtered,{with_numbers}=0),"",IF(nbt_d1{s}>0,IF({add("d1")}=0,"",ROUND(nbt_factor{s}*{add("a")}/{add("d1")},9)),IF({total},{add("a")},ROUND({add("a")}/{with_numbers},9))))'
    return f'IF(N({played})=0,"",IF(nbt_row{s}=0,"",IF(nbt_single{s},{single},{players})))'


def _reference(page: Page, season: str, i: int, teams: list) -> str:
    """All teams together, or the players of the reference together."""
    # 1. teams
    t = f"TeamGames[season],{season},TeamGames[season_type],nbt_type"
    whole = lambda f, table="PlayerGames", col="nbt_": f"INDEX({table}[[season]:[built_utc]],1,MAX(1,{col}{f})):INDEX({table}[[season]:[built_utc]],{'g_rows' if table == 'PlayerGames' else 'ROWS(' + table + '[season])'},MAX(1,{col}{f}))"
    dst = lambda c: span(c, "nbt_dst1", "nbt_dst2")
    unit = f"{dst('season')},{season},{dst('season_type')},nbt_type"
    in_unit = lambda f: f"SUMIFS(INDEX({GAME_CELLS},nbt_dst1,MAX(1,nbt_{f})):INDEX({GAME_CELLS},nbt_dst2,MAX(1,nbt_{f})),{unit})"
    everyone = f"{span('season', '1', 'g_rows')},{season},{span('season_type', '1', 'g_rows')},nbt_type"
    total = lambda f: f"SUMIFS({whole(f)},{everyone})"
    many = teams[i]
    count_t = f"COUNTIFS({t},{whole('a', 'TeamGames')},{NUMBER})"
    per = lambda games: f"IF(nbt_total,{many},{games})"
    of_teams = (f'IF({many}=0,"",IF(nbt_k="N",COUNTIFS({t})/{many},IF(nbt_k="T",SUMIFS({whole("a", "TeamGames")},{t})/{per(count_t)},'
                f'IF(OR(nbt_k="U",nbt_k="O"),({in_unit("a")}+IF(nbt_b=0,0,{in_unit("b")}))/{per(f"COUNTIFS({unit})")},'
                f'nbt_factor*{total("a")}/IF(nbt_d1>0,{total("d1")},{per(f"COUNTIFS({unit})")})))))')
    # 2. players in the regular season: the 32 best of a position in fantasy points
    best = f'PlayerSeasons[season],{season},PlayerSeasons[rank_at_position],"<={REGULARS}",PlayerSeasons[position],nbt_who'
    add = lambda f: f"IF(nbt_r{f}=0,0,SUMIFS({whole(f, 'PlayerSeasons', 'nbt_r')},{best}))"
    games = f"SUMIFS(PlayerSeasons[games],{best})"
    of_best = (f'IF(nbt_k="N",{games}/COUNTIFS({best}),nbt_factor*(nbt_w*{add("a")}+{add("b")})/IF(nbt_d1>0,{add("d1")}+{add("d2")},IF(nbt_total,COUNTIFS({best}),{games})))')
    # 3. players in the playoffs, or what PlayerSeasons does not have: every game of the position
    some = f"{everyone},{span('position', '1', 'g_rows')},nbt_who"
    game = lambda f: f"IF(nbt_{f}=0,0,SUMIFS({whole(f)},{some}))"
    of_all = f'nbt_factor*(nbt_w*{game("a")}+{game("b")})/IF(nbt_d1>0,{game("d1")}+{game("d2")},COUNTIFS({some}))'
    return f'=IF(OR({season}="",nbt_route=0),"",IFERROR(ROUND(IF(nbt_route=1,{of_teams},IF(nbt_route=2,{of_best},{of_all})),9),""))'


def _seasons(page: Page, games: dict) -> None:
    """The numbers in the chart: one row per line, in the columns of the seasons. Then the number of games behind them."""
    head = page.fmt(bg_color=BLUE, font_color="white", bold=True)
    page.set_row(TABLE - 1, hidden=True)
    page.write(TABLE, 1, "Season by season", head, last=2)
    page.write(TABLE, LAST + 1, None, head)
    for s in ("", "2"):
        page.value(f"nbt_side{s}", f'=IF(nbt_k{s}="Q",MATCH("opponent",PlayerGames[[#Headers],[season]:[built_utc]],0),MATCH("team",PlayerGames[[#Headers],[season]:[built_utc]],0))', "For P and Q: column of PlayerGames with the team")
    page.value("nbt_who", '=IF(nbt_reference="Position average",nbt_position,"<>-")', "Positions of the reference line")
    page.value("nbt_dst1", '=IF(has_data,MATCH("DST",PlayerGames[position],0),1)', "First row of the D/STs in PlayerGames: they stand together")
    page.value("nbt_dst2", '=nbt_dst1+MAX(1,COUNTIF(PlayerGames[position],"DST"))-1', "Their last row")
    looks = [band(r, "table" if r + 1 == END else "", STRIPE) for r in range(END)]
    rows = [*((symbol, color, f"nbt_n{k}>0", f"nbt_pick{k}", "") for k, (symbol, color, _) in enumerate(LINES, start=1)),
            ("– –", LINES[0][1], 'nbt_title2<>""', "nbt_stat2", "no second statistic"), ("· · ·", GREY_LINE, 'nbt_line<>""', "nbt_line", "no reference line"),
            *((symbol, color, f"nbt_n{k}>0", '"Games"', "") for k, (symbol, color, _) in enumerate(LINES, start=1))]
    for r, ((symbol, color, known, name, without), look) in enumerate(zip(rows, looks), start=TABLE + 1):
        page.write(r, 1, f'=IF({known},"{symbol}","")', page.fmt(font_color=color, bold=True, align="center", **look))
        page.write(r, 2, f'=IF({known},{name},"{without}")', page.fmt(font_color=NOTE, **look))
        page.write(r, LAST + 1, None, page.fmt(**look))
    page.rule((TABLE + 1, 2, TABLE + REFERENCE, 2), f'={cell(TABLE + 1, 1, col_abs=True)}<>""', bold=True, font_color=palette.TEXT)

    # Teams with a game: for the average total of a season. It does not depend on the yellow cells above
    teams = []
    for i in range(SEASONS):
        c, season = FIRST + i, cell(TABLE - 1, FIRST + i, row_abs=True)
        page.write(TABLE - 1, c, f'=IF(nbt_begin+{i}>nbt_last,"",IF(nbt_last=0,"",nbt_begin+{i}))')
        there = page.column(f"Teams with a game in season {i + 1}", [f"=IF(nbt_route<>1,0,IF(COUNTIFS(TeamGames[team],INDEX(t_code,{t}),TeamGames[season],'{page.tab.name}'!{cell(TABLE - 1, c, True, True)},TeamGames[season_type],nbt_type)>0,1,0))" for t in range(1, TEAMS + 1)])
        teams.append(f"SUM({there.area})")
        page.write(TABLE, c, f"={season}", page.fmt(bg_color=BLUE, font_color="white", bold=True, align="center"))
        played = lambda k: cell(TABLE + REFERENCE + k, c, row_abs=True)
        found = [*(_season_value(k, "", season, games, played(k)) for k in (1, 2, 3)), _season_value(1, "2", season, games, played(1)), _reference(page, season, i, teams)[1:],
                 *(f'IF(OR(nbt_n{k}=0,{season}=""),"",COUNTIFS({games[f"season{k}"].area},{season},{games[f"fits{k}"].area},1))' for k in (1, 2, 3))]
        for r, (formula, look) in enumerate(zip(found, looks), start=TABLE + 1):
            page.write(r, c, "=" + formula, page.fmt(num_format="0" if r > TABLE + REFERENCE else "0.0", align="center", **look))
    # Few games: the value and the number of games step back
    for r, last, count in ((TABLE + 1, TABLE + len(LINES), TABLE + PLAYED), (TABLE + SECOND, TABLE + SECOND, TABLE + PLAYED), (TABLE + PLAYED, TABLE + END, TABLE + PLAYED)):
        at, s = cell(count, FIRST), "2" if r == TABLE + SECOND else ""
        if r != TABLE + PLAYED:                          # in one rule: some programs use only the first that fits
            page.rule((r, FIRST, last, LAST), f"=AND(ISNUMBER({at}),{at}<{FEW},nbt_total{s},nbt_factor{s}=1)", font_color=GREY, italic=True, num_format="0")
        page.few((r, FIRST, last, LAST), f"=AND(ISNUMBER({at}),{at}<{FEW})")
        if r != TABLE + PLAYED:
            page.rule((r, FIRST, last, LAST), f"=nbt_whole{s}", num_format="0")
    page.write(TABLE + END + 1, 1, (
        f'="Grey and slanted: fewer than {FEW} games.  "&IF(nbt_last<g_cur,"","The newest season counts the games played so far.  ")'
        '&IF(OR(nbt_title2="",nbt_n1=0),"","Dashed line, right-hand axis: "&nbt_title2&", "&nbt_pick1&".")'), page.note)
    who = 'IF(nbt_reference="Position average",MID(nbt_line,12,20),"players at each position")'
    page.write(TABLE + END + 2, 1, (
        '=IF(OR(nbt_none,nbt_row=0),"",IF(OR(nbt_k="W",nbt_k="L"),"There is no NFL average of wins and losses.",'
        'IF(nbt_teams,"Dotted line: all teams together, from all their games."&IF(nbt_reference="Position average"," Teams have no position.",""),'
        'IF(nbt_route=0,IF(nbt_total,"There is no average of a total for these games.","The position of the first player is not known."),'
        f'IF(nbt_route=2,"Dotted line: the {REGULARS} "&{who}&" with the most fantasy points that season, together, from all their games.",'
        f'"Dotted line: every game of all "&IF(nbt_reference="Position average",MID(nbt_line,12,20),"players")&", with the same weight.")))))'), page.note)


def _pixels() -> list[int]:
    return [int(w * 7 + 5) for w in (*WIDTHS, *[SEASON_WIDTH] * SEASONS, MARGIN)]


def _plot(top: float, height: float) -> tuple[float, float, float, float]:
    """The drawing area stands exactly above the columns of the seasons."""
    pixels = _pixels()
    return sum(pixels[:2]) / sum(pixels), top, SEASONS * pixels[2] / sum(pixels), height


def _season_chart(page: Page) -> None:
    tab = lambda r, i: f"'{page.tab.name}'!{cell(r, FIRST + i, True, True)}"
    # Points and not a "line" chart: LibreOffice lets the lines of that one drop to zero where a season is missing
    place = page.column("Chart: place of the season", [i + 0.5 for i in range(SEASONS)])
    for i in range(SEASONS):
        page.write(CHART + CHART_ROWS - 1, FIRST + i, f"={cell(TABLE - 1, FIRST + i)}", page.fmt(font_color=NOTE, align="center"))
    # A missing season must be #N/A, or the line would drop to zero
    line = lambda r, first="NA()": page.column(f"Chart: row {r}", [f'=IF({tab(TABLE + r, i)}="",{first if i == 0 else "NA()"},{tab(TABLE + r, i)})' for i in range(SEASONS)]).area
    name = lambda r: f"='{page.tab.name}'!{cell(TABLE + r, 2, True, True)}"
    series = [Series("points", name(k), place.area, line(k), color, edge=palette.CARD, width=2.5, marker=marker, size=8) for k, (_, color, marker) in enumerate(LINES, start=1)]
    series.append(Series("points", name(REFERENCE), place.area, line(REFERENCE), GREY_LINE, width=2, dash="sysDot"))
    # Without a second statistic Excel would still draw the right-hand axis from 0 to 1. One point far away draws no line, and the
    # number format of the axis hides such large numbers
    second = f"'{page.tab.name}'!{cell(TABLE + SECOND, FIRST, True, True)}:{cell(TABLE + SECOND, LAST, True, True)}"
    series.append(Series("points", name(SECOND), place.area, line(SECOND, f"IF(COUNT({second})=0,{FAR},NA())"), LINES[0][1], width=2, dash="dash", second=True))
    page.chart(CHART, 1, Chart(_cell_of(page, "nbt_chart"), series, (sum(_pixels()), 20 * (CHART_ROWS - 1)), "Up to three players or teams season by season. The table below has the same numbers.", legend=False,
                               plot=_plot(0.13, 0.82), end=(CHART + CHART_ROWS - 1, LAST + 2), x_range=(0, SEASONS), x_step=1, x_labels=False, second_format=f'[=0]"";[>={FAR // 1000}]"";General', second_color=LINES[0][1]))


def _cell_of(page: Page, name: str) -> str:
    return "=" + page.shop.names[name]


# ---------------------------------------------------------------- the games
def _shown_games(page: Page, games: dict) -> dict[str, object]:
    """The latest games of the first pick that fit, ready for the chart."""
    out: dict[str, object] = {}
    letter = lambda key: f"${games[key].letter}{{r}}"
    flag = out["flag"] = page.column("Game for the second chart", [
        f'=IF(AND({letter("fits1")}=1,{letter("top_1")}<>"",NOT(nbt_whole)),IF(AND({letter("season1")}>=nbt_begin,{letter("season1")}<=nbt_last),1,0),0)'] * ROOM)
    run = out["run"] = page.column("Its number, newest first", [f"=SUM(${flag.letter}$3:${flag.letter}{{r}})"] * ROOM)
    page.value("nbt_fits", f"={run.at(run.last)}", "Games of the first pick that fit")
    page.value("nbt_shown", f"=MIN({SHOWN},nbt_fits)", "Of these, in the chart")
    n = range(1, SHOWN + 1)
    row = out["row"] = page.column("Game in the chart: row", [f'=IF({k}>nbt_shown,"",MATCH({k},{run.area},0))' for k in n])
    out["season"] = page.column("Its season", [f'=IF({row.letter}{{r}}="","",{games["season1"].pick(row.letter + "{r}")})' for _ in n])
    out["place"] = page.column("Its place from 0 to 1", [f'=IF({row.letter}{{r}}="",1,1-({k}-0.5)/nbt_shown)' for k in n])
    top, bottom = games["top_1"], games["bottom_1"]
    x = f"{row.letter}{{r}}"
    out["value"] = page.column("One game", [f'=IF({x}="",NA(),IF({bottom.pick(x)}=0,NA(),ROUND(nbt_factor*{top.pick(x)}/{bottom.pick(x)},9)))' for _ in n])
    old = page.column("Oldest game of the rolling average: row", [f'=IF(OR({x}="",nbt_roll=0,{k - 1}+nbt_roll>nbt_fits),"",MATCH({k - 1}+nbt_roll,{run.area},0))' for k in n])
    y = f"{old.letter}{{r}}"
    part = lambda c: f"SUMIFS({c.pick(x)}:{c.pick(y)},{flag.pick(x)}:{flag.pick(y)},1)"
    out["rolling"] = page.column("Rolling average", [f'=IF({y}="",NA(),IF({part(bottom)}=0,NA(),ROUND(nbt_factor*{part(top)}/{part(bottom)},9)))' for _ in n])
    # The averages of the seasons as a line with steps: a point where the games of a season begin and one where they end
    season = lambda i: f"'{page.tab.name}'!{cell(TABLE - 1, FIRST + i, True, True)}"
    count = lambda i, sign: f'COUNTIF({out["season"].area},"{sign}"&{season(i)})/nbt_shown'
    places = out["step"] = page.column("Season average: place", [f'=IF(OR({season(i)}="",nbt_shown=0),1,1-{count(i, sign)})' for i in range(SEASONS) for sign in (">=", ">")])
    out["height"] = page.column("Season average", [f'=IF(OR({season(i)}="",{places.letter}{3 + 2 * i}={places.letter}{4 + 2 * i}),NA(),IFERROR(1*{_season_value(1, "", season(i), games, "", "FALSE")},NA()))'
                                                   for i in range(SEASONS) for _ in (0, 1)])
    out["edge"] = page.column("Your number: place", [0, 1])
    out["limit"] = page.column("Your number", ['=IF(OR(nbt_limit="",nbt_shown=0),NA(),nbt_limit)'] * 2)
    # The first game that stands over a tenth of the chart, counted from the newest
    tenth = page.column("Game over each tenth", [f'=IF(nbt_shown=0,"",IF((-INT(-({c}*nbt_shown/10+0.5))-0.5)*10<{c + 1}*nbt_shown,nbt_shown+1+INT(-({c}*nbt_shown/10+0.5)),""))' for c in range(SEASONS)])
    out["date"] = page.column("Its row", [f'=IF({tenth.letter}{{r}}="","",{row.pick(tenth.letter + "{r}")})' for _ in range(SEASONS)])
    return out


def _game_by_game(page: Page, games: dict, shown: dict) -> None:
    """The latest games of the first pick: a dot for each, a rolling average, the average of the season and a typed number."""
    head, panel = page.fmt(bg_color=BLUE, font_color="white", bold=True), {"bg_color": PANEL, "bold": True}
    page.write(GAMES, 1, (
        '=IF(NOT(has_data),"Game by game",IF(nbt_n1=0,"Game by game: pick a first name.",nbt_pick1&", game by game: "&IF(nbt_row=0,"pick a statistic.",'
        'IF(nbt_whole,nbt_stat&" has no value for a single game. Pick another statistic.",IF(NOT(nbt_single),"single games of a team do not have "&LOWER(nbt_stat)&". Pick another statistic.",IF(nbt_shown=0,"no game fits.",'
        'LOWER(nbt_stat)&", latest "&IF(nbt_shown=1,"",nbt_shown)&IF(nbt_type="POST"," playoff"," regular-season")&" game"&IF(nbt_shown=1,"","s")&nbt_filter))))))'), head, last=LAST + 1)
    row = GAMES + 1
    for c in range(1, LAST + 2):
        page.write(row, c, None, page.fmt(**panel))
    page.write(row, 1, "Rolling average (games)", page.fmt(**panel))
    page.pick("nbt_rolling", row, 3, 5, list(ROLLING), "Pick " + ", ".join(map(str, ROLLING[:-1])) + f" or {ROLLING[-1]}.")
    page.write(row, 4, "Your number", page.fmt(**panel, align="right"))
    page.pick("nbt_number", row, 5, None, message="Type a number, such as 24.5, or clear the cell.", least=-1000)
    values, wrong = shown["value"].area, " or ".join((", ".join(map(str, ROLLING[:-1])), str(ROLLING[-1])))
    for c, last, color, text in (                        # the marks of the lines, and what is wrong with the two cells
        (6, 6, LINES[0][1], 'IF(nbt_shown=0,"","●  One game")'),
        (7, 8, LINES[0][1], f'IF(nbt_rolling="","",IF(nbt_roll=0,"Pick {wrong} games.",IF(nbt_shown=0,"",IF(nbt_roll>nbt_fits,"Fewer than "&nbt_roll&" games fit.","▬  Average of "&nbt_roll&" games"))))'),
        (9, 10, GREY_LINE, 'IF(nbt_shown=0,"","· · ·  Average of the season")'),
        (11, 13, NUMBER_LINE, ('IF(nbt_number="",IF(nbt_shown=0,"","– –  Type a number to compare"),IF(nbt_limit="","Type your number as a number.",'
                               f'IF(COUNT({values})=0,"","– –  "&nbt_limit&" reached in "&COUNTIF({values},">="&nbt_limit)&" of "&COUNT({values})&" games")))'))):
        page.write(row, c, f"={text}", page.fmt(bg_color=PANEL, bold=True, font_color=color, **({} if c == 11 else {"indent": 1})), last=last if last > c else None)
    x = shown["place"].area
    page.chart(GAME_CHART, 1, Chart("", [
        Series("points", "One game", x, values, palette.SOFT, edge=palette.AWAY, width=0, marker="circle", size=7),
        Series("points", "Average of the season", shown["step"].area, shown["height"].area, GREY_LINE, width=2, dash="sysDot"),
        Series("points", "Your number", shown["edge"].area, shown["limit"].area, NUMBER_LINE, width=2, dash="dash"),
        Series("points", "Rolling average", x, shown["rolling"].area, palette.AWAY, width=3)],
        (sum(_pixels()), 20 * GAME_CHART_ROWS), "The latest games of the first pick: a dot for each, the rolling average, the average of each season and your number.", legend=False,
        plot=_plot(0.05, 0.9), end=(GAME_CHART + GAME_CHART_ROWS, LAST + 2), x_range=(0, 1), x_step=0.1, x_labels=False))
    dates = GAME_CHART + GAME_CHART_ROWS
    for i in range(SEASONS):
        at = shown["date"].at(3 + i)
        page.write(dates, FIRST + i, f'=IF({at}="","",INDEX(TeamGames[gameday],{games["game1"].pick(at)}))', page.fmt(num_format="mmm d, yyyy", align="left", font_color=NOTE))
    page.rule((dates, FIRST, dates, LAST), "=nbt_shown>0", left=1, left_color=LINE)
    page.write(dates + 1, 1, (
        '=IF(nbt_shown=0,"","The newest game is on the right. A date is that of the first game after its line.  "&IF(OR(nbt_roll=0,nbt_roll>nbt_fits),"","The rolling average is that of a game and the "&nbt_roll-1&" before it that fit.  ")'
        '&IF(nbt_d1>0,"A game without an attempt has no dot.",""))'), page.note)


def _months(page: Page, games: dict) -> None:
    """The first pick, month by month. A darker cell is a higher number, which is neither good nor bad."""
    page.write(MONTH_TABLE, 1, '=IF(nbt_n1=0,"Month by month",nbt_pick1&" by month")', page.fmt(bg_color=BLUE, font_color="white", bold=True), last=2)
    page.write(MONTH_TABLE, LAST + 1, None, page.fmt(bg_color=BLUE, font_color="white", bold=True))
    g = f"${games['game1'].letter}{{r}}"
    month = page.column("Pick 1: season and month", [f'=IF({g}="","",IF({games["fits1"].letter}{{r}}=1,100*{games["season1"].letter}{{r}}+MONTH(INDEX(TeamGames[gameday],{g})),""))'] * ROOM)
    top, bottom = games["top_1"].area, games["bottom_1"].area
    for i in range(SEASONS):
        c, season = FIRST + i, cell(TABLE - 1, FIRST + i, row_abs=True)
        page.write(MONTH_TABLE, c, f"={cell(TABLE, c)}", page.fmt(bg_color=BLUE, font_color="white", bold=True, align="center"))
        for m, (n, label) in enumerate(MONTHS, start=1):
            r, look = MONTH_TABLE + m, band(m - 1, "table" if m == len(MONTHS) else "", STRIPE)
            if i == 0:
                page.write(r, 1, label, page.fmt(**look), last=2)
                page.write(r, LAST + 1, None, page.fmt(**look))
            there = f"{month.area},100*{season}+{n}"
            count = f"COUNTIFS({there},{top},{NUMBER})"
            page.write(r, c, f'=IF({season}="","",IF({count}=0,"",IF(nbt_total,SUMIFS({top},{there}),IF(SUMIFS({bottom},{there})=0,"",ROUND(nbt_factor*SUMIFS({top},{there})/SUMIFS({bottom},{there}),9)))))',
                       page.fmt(num_format="0.0", align="center", **look))
    where = (MONTH_TABLE + 1, FIRST, MONTH_TABLE + len(MONTHS), LAST)
    page.rule(where, "=nbt_whole", num_format="0")
    page.scale(where)
    page.write(MONTH_TABLE + len(MONTHS) + 1, 1, (
        '=IF(AND(nbt_row>0,NOT(nbt_single)),"Single games of a team do not have this statistic, so there are no months.","Darker is higher.  A month has only 3 to 5 games, so one big game moves it a lot.  Totals count that month only.")'), page.note)


TAB = Tab(tab_names.TRENDS, "nbt", write)
