"""The workbook's Power Query texts and the columns of its tables."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPELINE = HERE.parents[2] / "nba-pipeline"
FOLDER = "wes-blue/sports-analysis/{branch}/NBA/20-Projects/nba-pipeline/"

PARTS = ("now", "past3", "past5", "past9")      # of PlayerHistory: this season, and the 3, 5 and 9 seasons before it
TEXT = set("""season_label season_type year_month player_id player position team_id team team_name split game_id
    tipoff_et home_team_id home_team away_team_id away_team player_months_file player_box_url updated_utc
    pipeline_version kind url last_modified sha256 teams problem effect game home_away opponent_id opponent
    result key stat meaning""".split())
DATES = {"first_game_date", "last_game_date", "game_date", "data_through"}
WHOLE = set("""season month is_total is_current games starts minutes wins losses box_games dd td neutral_site
    home_wins home_losses away_wins away_losses home_last10_wins home_last10_games away_last10_wins
    away_last10_games home_rest_days away_rest_days current_season checks_passed known_gaps bytes game_order
    team_score opponent_score starter min pts reb ast fg3m stl blk tov oreb dreb pf plus_minus fgm fga fg3a
    ftm fta pra pr pa ra sb eff game_no final home_score away_score missed last_season_games
    paint_pts fastbreak_pts pts_off_tov opp_fg3m opp_fgm opp_fga opp_tov opp_dreb""".split()) | {
    f"{part}_{total}" for part in PARTS for total in "games min pts reb ast fg3m stl blk tov oreb pf fgm fga fg3a ftm fta dd td eff".split()}

# Query, sheet and table name -> published file
TABLES = {
    "PlayerSeasons": "player_seasons.csv", "PlayerForm": "player_form.csv", "FantasyPlayers": "fantasy_players.csv",
    "PlayerHistory": "player_history.csv",
    "TeamSeasons": "team_seasons.csv", "TeamMonths": "team_months.csv", "TeamForm": "team_form.csv", "TeamGames": "team_games.csv",
    "DefenseByPosition": "defense_by_position.csv", "UpcomingGames": "upcoming_games.csv", "Schedule": "schedule.csv",
    "Teams": "teams.csv", "Seasons": "seasons.csv", "Status": "status.csv", "Sources": "sources.csv",
    "KnownGaps": "known_gaps.csv",
}
ORDER = ["PlayerSeasons", "PlayerMonths", "PlayerForm", "FantasyPlayers", "PlayerHistory", "GameLog", "PlayerGames",
         "TeamSeasons", "TeamMonths", "TeamForm", "TeamGames", "DefenseByPosition", "UpcomingGames", "Schedule", "Players", "Teams",
         "Seasons", "Scoring", "Status", "Sources", "KnownGaps"]

# The columns of the two game tables. The fantasy columns of the published files take the place of "fp_".
GAME_LOG = """season season_type game_date game_id player_id player position team_id team home_away opponent_id
    opponent result team_score opponent_score starter min pts reb ast fg3m stl blk tov pra pr pa ra sb eff oreb dreb pf
    plus_minus fgm fga fg3a ftm fta fg_pct fg3_pct ft_pct efg_pct ts_pct dd td game_order fp_""".split()
PLAYER_GAMES = """season season_type game_date game_no player_id player team home_away opponent result starter min pts
    reb ast fg3m stl blk tov pra pr pa ra sb eff plus_minus fgm fga fg3a ftm fta fp_ game_order""".split()
# The columns that the file has for PlayerHistory and TeamGames and the workbook keeps. PlayerHistory: before the calculated
# ones of _HISTORY. It leaves out shots, free throws, offensive rebounds, fouls, double-doubles and triple-doubles.
PLAYER_HISTORY = ["season", "player_id", "player", "split"] + [f"{p}_{t}" for p in PARTS for t in "games min pts reb ast fg3m stl blk tov".split()]
HISTORY_ADDED = [f"{p}_{t}" for t in ("eff", "tsa") for p in PARTS]
TEAM_GAMES = """season season_type game_id game_date team_id team home_away opponent_id opponent team_score opponent_score minutes
    reb ast fg3m stl blk tov oreb fgm fga fg3a ftm fta paint_pts fastbreak_pts pts_off_tov""".split()
OPPONENT = "fg3m fgm fga tov dreb".split()      # of the opponent in the same game, as opp_fg3m and so on

# The statistics that can score, in the order of the Fantasy sheet, and what each one counts in a player's efficiency
POINT_STATS = "pts reb oreb dreb ast stl blk tov fg3m fg3a fgm fga ftm fta pf dd td".split()
EFFICIENCY = {"pts": 1, "reb": 1, "ast": 1, "stl": 1, "blk": 1, "tov": -1, "fgm": 1, "fga": -1, "ftm": 1, "fta": -1}
OWN = "My own points"                           # a scoring set beside the published ones, whose names have no spaces

_CSV = """Csv.Document(
                Web.Contents("https://raw.githubusercontent.com", [RelativePath = "@FOLDER@data/" & file, Timeout = #duration(0, 0, 5, 0)]),
                [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
            )"""
_READ = f"""    Read = (file as text) as table =>
        Table.PromoteHeaders(
            {_CSV},
            [PromoteAllScalars = true]
        ),
"""
_TYPED_POINTS = """    // The points typed on the Fantasy sheet. A cell without a number counts 0.
    Stats = {@STATS@},
    TypedCells = Excel.CurrentWorkbook(){[Name = "MyPoints"]}[Content],
    MyPoints = List.Buffer(List.Transform(List.Positions(Stats),
        (i) => try (if TypedCells{i}[Column1] is number then TypedCells{i}[Column1] else 0) otherwise 0)),
"""
# A statistic with 0 points is not looked at. One that counts but is not in the file makes the sum blank, not wrong.
_POINTS = _TYPED_POINTS + """    // The sum of a row's statistics, each times its points. The points are sorted out once, not for every row.
    Total = (points) =>
        let
            Used = List.Buffer(List.Select(List.Zip({{@COLUMNS@}, points@ROUNDED@}), each _{1} <> 0))
        in
            (row) => List.Accumulate(Used, 0, (sum, stat) => sum + stat{1} * @VALUE@),
"""
# With 6 decimals, times the games, they give the points of the season without a rounding error
_MINE = """    Mine = PerGame(MyPoints, 6),
"""
_EFFICIENCY = """    Efficiency = PerGame({@EFFICIENCY@}, 2),
"""
# The files round averages to 2 decimals. Times the games, they give the exact numbers again.
_AVERAGES = _POINTS + """    PerGame = (points, decimals) => let Sum = Total(points) in (row) => Number.Round(Sum(row) / row[games], decimals),
""" + _MINE + _EFFICIENCY
# Not for the whole league, which has too many games: it is the sum of its teams
_ALLOWED = _POINTS + """    Defenses = Table.Buffer(Table.SelectRows(Typed, each [team] <> "LEAGUE")),
    League = (row) => Table.ToRecords(Table.SelectRows(Defenses,
        each [season] = row[season] and [season_type] = row[season_type] and [position] = row[position])),
    PerGame = (points, decimals) =>
        let
            Sum = Total(points)
        in
            (row) => Number.Round((if row[team] = "LEAGUE" then List.Sum(List.Transform(League(row), Sum)) else Sum(row)) / row[box_games], decimals),
""" + _MINE + _EFFICIENCY
_POINTS_TABLES = {"PlayerSeasons": _AVERAGES, "PlayerMonths": _AVERAGES, "PlayerForm": _AVERAGES, "DefenseByPosition": _ALLOWED}
_POINTS_COLUMNS = [f"fp_{OWN}_pg", "eff_pg"]
_WITH_POINTS = f""",
    WithPoints = Table.AddColumn(Table.AddColumn(Typed, "{_POINTS_COLUMNS[0]}", each Mine(_), type number), "{_POINTS_COLUMNS[1]}", each Efficiency(_), type number)"""
_SETS = """    File = (file as text) as table => """ + _CSV.replace("@data/", "@config/") + """,
    // As the update reads it: spaces around a text, capitals in the names of the statistics, and empty rows and columns do not matter
    Rows = List.Transform(Table.ToRows(File("fantasy_scoring.csv")), each List.Transform(_, each if _ = null then "" else Text.Trim(_))),
    Heads = List.Transform(Rows{0}, each if List.Contains({"stat", "meaning"}, Text.Lower(_)) then Text.Lower(_) else _),
    Sets = List.Select(Heads, each not List.Contains({"stat", "meaning", ""}, _)),
    Cell = (row, head) => let At = List.PositionOf(Heads, head) in if At < 0 or row{At} = "" then null else row{At},
    Listed = List.Select(List.Skip(Rows, 1), each Cell(_, "stat") <> null),
    Names = List.Transform(Listed, each Text.Lower(Cell(_, "stat"))),
"""
_SCORING = """let
""" + _TYPED_POINTS + _SETS + """    Typed = (stat) => let At = List.PositionOf(Stats, stat) in if At < 0 then 0 else MyPoints{At},
    Filled = Table.FromRows(
        List.Transform(Listed, (row) => let Stat = Text.Lower(Cell(row, "stat")) in
            {Stat, Cell(row, "meaning")} & List.Transform(Sets, each if Cell(row, _) = null then "0" else Cell(row, _)) & {Typed(Stat)})
            & List.Transform(List.Select(Stats, each not List.Contains(Names, _)), (stat) => {stat, null} & List.Transform(Sets, each "0") & {Typed(stat)}),
        {"stat", "meaning"} & Sets & {"@OWN@"}
    ),
    Result = Table.TransformColumnTypes(Filled,
        {{"stat", type text}, {"meaning", type text}, {"@OWN@", type number}} & List.Transform(Sets, each {_, type number}), "en-US")
in
    Result""".replace("@OWN@", OWN)
# Player totals: efficiency, shots that count for true shooting, and the fantasy points of every scoring. Whole totals times
# points are exact. The file has no dreb, which is reb - oreb: its points go to reb, and off those of oreb.
_TOTALS = _TYPED_POINTS + _SETS + """    Published = (set) => List.Transform(Stats, (stat) =>
        let
            At = List.PositionOf(Names, stat),
            Points = if At < 0 then null else Cell(Listed{At}, set)
        in
            if Points = null then 0 else Number.FromText(Points, "en-US")),
    Moved = (points) => List.Transform(List.Positions(points), (i) =>
        if i = @REB@ then points{@REB@} + points{@DREB@} else if i = @OREB@ then points{@OREB@} - points{@DREB@} else if i = @DREB@ then 0 else points{i}),
    // A statistic with 0 points is not looked at. One that counts but is not in the file makes the sum blank, not wrong.
    Together = (part, points) =>
        let
            Used = List.Buffer(List.Select(List.Zip({List.Transform(Stats, each part & "_" & _), Moved(points)}), each _{1} <> 0))
        in
            (row) => List.Accumulate(Used, 0, (sum, stat) => sum + stat{1} * Record.FieldOrDefault(row, stat{0})),
    Added = {{"eff", {@EFFICIENCY@}, Int64.Type}, {"tsa", {@ATTEMPTS@}, type number}}
        & List.Transform(Sets, each {"fp_" & _, Published(_), type number}) & {{"fp_@OWN@", MyPoints, type number}},
    Parts = {@PARTS@},
"""
_HISTORY = """,
    // One text for the player and the part of the games, so that one MATCH finds a row
    Keyed = Table.AddColumn(Typed, "key", each [player_id] & "|" & [split], type text),
    WithTotals = List.Accumulate(Added, Keyed, (rows, new) =>
        List.Accumulate(Parts, rows, (some, part) => Table.AddColumn(some, part & "_" & new{0}, Together(part, new{1}), new{2}))),
    Result = Table.SelectColumns(WithTotals, {@KEPT@}
        & List.Accumulate(Added, {}, (names, new) => names & List.Transform(Parts, each _ & "_" & new{0})) & {"key"})"""
# A single game of a team, with what the ratings need from the opponent's row, which stands next to the team's own
_TEAM_GAMES = """,
    // The file is in order of date, so game_order counts up from the oldest. The newest is shown first.
    Won = Table.AddColumn(Typed, "result", each @RESULT@, type text),
    Ordered = @ORDER@,
    Rows = List.Buffer(Table.ToRecords(Typed)),
    Many = List.Count(Rows),
    At = (place, game) => if place >= 0 and place < Many then (if Rows{place}[game_id] = game then Rows{place} else null) else null,
    Paired = Table.AddColumn(Ordered, "other", each
        let
            Above = At([game_order] - 2, [game_id])
        in
            if Above = null then At([game_order], [game_id]) else Above, type any),
    Of = (row, stat) => if row = null then null else Record.FieldOrDefault(row, stat),
    Opponent = List.Accumulate({@OPPONENT@}, Paired, (rows, stat) => Table.AddColumn(rows, "opp_" & stat, each Of([other], stat), Int64.Type)),
    // Possessions, estimated from the box score: the average of both teams
    Uses = (row) => Of(row, "fga") - Of(row, "oreb") + Of(row, "tov") + 0.44 * Of(row, "fta"),
    WithPossessions = Table.AddColumn(Opponent, "poss", each Number.Round((Uses(_) + Uses([other])) / 2, 2), type number),
    Result = Table.ReverseRows(Table.SelectColumns(WithPossessions, {@KEPT@}, MissingField.UseNull))"""
# Every column gets its type by name, never by looking at the values. A column this workbook does not know stays text,
# except fantasy points of a new scoring set.
_TYPE = """    Columns = Table.ColumnNames(Source),
    Texts = List.Intersect({Columns, {@TEXT@}}),
    Dates = List.Intersect({Columns, {@DATES@}}),
    Whole = List.Intersect({Columns, {@WHOLE@}}),
    Numbers = List.Intersect({Columns, {@NUMBERS@}}) & List.Select(Columns, each Text.StartsWith(_, "fp_")),
    BlankToNull = Table.ReplaceValue(Source, "", null, Replacer.ReplaceValue, Columns),
    Typed = Table.TransformColumnTypes(
        BlankToNull,
        List.Transform(Texts, each {_, type text}) & List.Transform(Dates, each {_, type date})
            & List.Transform(Whole, each {_, Int64.Type}) & List.Transform(Numbers, each {_, type number}),
        "en-US"
    )"""

_ORDER = """Table.TransformColumnTypes(Table.AddIndexColumn(@TABLE@, "game_order", 1, 1), {{"game_order", Int64.Type}}, "en-US")"""

# GameLog and PlayerGames read the same files and differ in the rows they take from them
_GAMES_FILE = """    GamesFile = (season as text) as text => "player_games/player_games_" & season & ".csv",
"""
_ONE_SEASON = _GAMES_FILE + """    // The season picked on the Start sheet, or else the current one
    SeasonRows = Read("seasons.csv"),
    Season = try SeasonRows{[season_label = Excel.CurrentWorkbook(){[Name = "GameLogSeason"]}[Content]{0}[Column1]]}
        otherwise SeasonRows{[is_current = "1"]},
"""
_ONE_SEASON_ROWS = """Table.Sort(
        Read(GamesFile(Season[season])),
        {{"game_date", Order.Ascending}, {"game_id", Order.Ascending}, {"team", Order.Ascending}, {"player", Order.Ascending}}
    )"""
_FANTASY = _GAMES_FILE + """    // The newest seasons, as many as the Start sheet says, with the oldest of them first
    Picked = try Number.From(Excel.CurrentWorkbook(){[Name = "HistorySeasons"]}[Content]{0}[Column1]) otherwise null,
    Newest = List.LastN(
        Table.Sort(Read("seasons.csv"), {{"season", Order.Ascending}})[season],
        if List.Contains({3, 5, 10}, Picked) then Picked else 5
    ),
    // A record finds a player at once, where a list would be searched for every row
    Ids = List.Buffer(Read("fantasy_players.csv")[player_id]),
    Listed = Record.FromList(Ids, Ids),
"""
_FANTASY_ROWS = "Table.SelectRows(Table.Combine(List.Transform(Newest, each Read(GamesFile(_)))), each Record.FieldOrDefault(Listed, [player_id]) <> null)"
_GAME_POINTS = _POINTS + """    PerGame = (points, decimals) => let Sum = Total(points) in (row) => Number.Round(Sum(row), decimals),
""" + _MINE
_GAMES = """,
    // The rows are in order of date here, so game_order counts up from the oldest. @SORTED@
    Ordered = @ORDER@,
    Calculated = List.Accumulate(
        {
@NEW@
        },
        Ordered,
        (rows, new) => Table.AddColumn(rows, new{0}, new{1}, new{2})
    ),
    Fantasy = List.Select(Columns, each Text.StartsWith(_, "fp_")) & {"fp_@OWN@"},
    Result = @LAST@"""
# GameLog: the newest game first. PlayerGames: the games of a player together, which the Milestones sheet counts on
_NEWEST_FIRST = ("The newest is shown first.", "Table.ReverseRows(Table.SelectColumns(Calculated, @RESULT@))")
_BY_PLAYER = ("The games of a player\n    // stand together, the newest first.", """Table.Sort(
        Table.SelectColumns(Calculated, @RESULT@),
        {{"player_id", Order.Ascending}, {"game_order", Order.Descending}}
    )""")
_TENS = "List.Count(List.Select({[pts], [reb], [ast], [stl], [blk]}, each _ <> null and _ >= 10))"
_NEW = {
    "result": 'if [team_score] = null or [opponent_score] = null then null else if [team_score] > [opponent_score] then "W" else "L"',
    "pra": "[pts] + [reb] + [ast]", "pr": "[pts] + [reb]", "pa": "[pts] + [ast]", "ra": "[reb] + [ast]", "sb": "[stl] + [blk]", "eff": "[pts] + [reb] + [ast] + [stl] + [blk] - ([fga] - [fgm]) - ([fta] - [ftm]) - [tov]",
    "fg_pct": "if [fga] = 0 then null else [fgm] / [fga]",
    "fg3_pct": "if [fg3a] = 0 then null else [fg3m] / [fg3a]",
    "ft_pct": "if [fta] = 0 then null else [ftm] / [fta]",
    "efg_pct": "if [fga] = 0 then null else ([fgm] + 0.5 * [fg3m]) / [fga]",
    "ts_pct": "if [fga] + [fta] = 0 then null else [pts] / (2 * ([fga] + 0.44 * [fta]))",
    "dd": f"if {_TENS} >= 2 then 1 else 0", "td": f"if {_TENS} >= 3 then 1 else 0", f"fp_{OWN}": "Mine(_)",
}


@dataclass(frozen=True)
class Query:
    name: str
    columns: list[str]
    text: str


def header(file: Path) -> list[str]:
    with file.open(encoding="utf-8-sig", newline="") as f:
        return next(csv.reader(f))


def _listed(names) -> str:
    return ", ".join(f'"{n}"' for n in names)


def _table(source: str, columns: list[str], end: str = "Typed", more: str = "", before: str = "") -> str:
    types = _TYPE
    for mark, names in (("@TEXT@", TEXT), ("@DATES@", DATES), ("@WHOLE@", WHOLE)):
        types = types.replace(mark, _listed(c for c in columns if c in names))
    types = types.replace("@NUMBERS@", _listed(c for c in columns if c not in TEXT | DATES | WHOLE and not c.startswith("fp_")))
    return f"let\n{_READ}{before}    Source = {source},\n{types}{more}\nin\n    {end}"


def _games(name: str, columns: list[str], published: list[str], before: str, source: str, order: tuple[str, str]) -> Query:
    at = columns.index("fp_")
    first, last = columns[:at], columns[at + 1:]
    new = [f'            {{"{c}", each {how}, {"type text" if c in TEXT else "Int64.Type" if c in WHOLE else "type number"}}}'
           for c, how in _NEW.items() if c in (*columns, "dd", "td", f"fp_{OWN}")]          # double-doubles can bring points
    more = (_GAMES.replace("@ORDER@", _ORDER.replace("@TABLE@", "Typed")).replace("@NEW@", ",\n".join(new))
            .replace("@SORTED@", order[0]).replace("@LAST@", order[1]).replace("@OWN@", OWN).replace("@RESULT@", f"{{{_listed(first)}}} & Fantasy" + (f" & {{{_listed(last)}}}" if last else "")))
    fantasy = [c for c in published if c.startswith("fp_")] + [f"fp_{OWN}"]
    return Query(name, first + fantasy + last, _table(source, published, "Result", more, before + _points(_GAME_POINTS, "")))


def _points(text: str, end: str) -> str:
    """The M functions for fantasy points and efficiency. `end`: of the columns that hold averages."""
    counts = ("dd", "td")                       # numbers of games, also beside averages
    columns = [s if s in counts else s + end for s in POINT_STATS]
    value = "Record.FieldOrDefault(row, stat{0})"
    if end:
        games = "box_games" if "box_games" in text else "games"
        value = f"(if stat{{2}} then Number.Round({value} * row[{games}], 0) else {value})"
    for mark, listed in (("@STATS@", _listed(POINT_STATS)), ("@COLUMNS@", _listed(columns)), ("@VALUE@", value),
                         ("@ROUNDED@", f", {{{', '.join('false' if s in counts else 'true' for s in POINT_STATS)}}}" if end else ""),
                         ("@EFFICIENCY@", ", ".join(str(EFFICIENCY.get(s, 0)) for s in POINT_STATS))):
        text = text.replace(mark, listed)
    return text


def _totals() -> str:
    """The M functions for the totals of PlayerHistory."""
    at, attempts = POINT_STATS.index, {"fga": 1, "fta": 0.44}
    text = _points(_TOTALS, "")
    for mark, value in (("@REB@", at("reb")), ("@OREB@", at("oreb")), ("@DREB@", at("dreb")), ("@PARTS@", _listed(PARTS)), ("@OWN@", OWN),
                        ("@ATTEMPTS@", ", ".join(str(attempts.get(s, 0)) for s in POINT_STATS))):
        text = text.replace(mark, str(value))
    return text


def _with_points(name: str, columns: list[str], source: str) -> Query:
    """A published file, and where it has the statistics, the two columns calculated from them."""
    if name not in _POINTS_TABLES:
        return Query(name, columns, _table(source, columns))
    return Query(name, columns + _POINTS_COLUMNS, _table(source, columns, "WithPoints", _WITH_POINTS, _points(_POINTS_TABLES[name], "_pg")))


def queries(branch: str = "main", pipeline: Path = PIPELINE) -> list[Query]:
    data = pipeline / "data"
    heads = [c.strip() for c in header(pipeline / "config" / "fantasy_scoring.csv")]
    sets = [c for c in heads if c.lower() not in ("stat", "meaning", "")]
    found: dict[str, Query] = {}
    for name, file in TABLES.items():
        columns = header(data / file)
        if name == "UpcomingGames":
            label = (',\n    // Without the games of earlier days. The day ends at 2 a.m. in New York, or at 1 a.m. in winter\n'
                     '    Today = DateTime.Date(DateTimeZone.SwitchZone(DateTimeZone.UtcNow(), -6)),\n'
                     '    Ahead = Table.SelectRows(Typed, each [game_date] >= Today),\n'
                     '    // The label for the list on the Matchup sheet, and the order of the games\n    Labelled = Table.AddColumn(Ahead, "game", '
                     'each Date.ToText([game_date], "yyyy-MM-dd") & (if [tipoff_et] = null then "" else " " & [tipoff_et]) '
                     '& " " & [away_team] & " at " & [home_team], type text),\n'
                     "    Ordered = " + _ORDER.replace("@TABLE@", "Labelled"))
            found[name] = Query(name, [*columns, "game", "game_order"], _table(f'Read("{file}")', columns, "Ordered", label))
        elif name == "PlayerHistory":
            kept = [*PLAYER_HISTORY, *HISTORY_ADDED, *(f"{part}_fp_{s}" for s in (*sets, OWN) for part in PARTS), "key"]
            found[name] = Query(name, kept, _table(f'Read("{file}")', columns, "Result", _HISTORY.replace("@KEPT@", _listed(PLAYER_HISTORY)), _totals()))
        elif name == "TeamGames":
            kept = [*TEAM_GAMES, *(f"opp_{s}" for s in OPPONENT), "poss", "result", "game_order"]
            more = _TEAM_GAMES
            for mark, text in (("@RESULT@", _NEW["result"]), ("@ORDER@", _ORDER.replace("@TABLE@", "Won")), ("@OPPONENT@", _listed(OPPONENT)), ("@KEPT@", _listed(kept))):
                more = more.replace(mark, text)
            found[name] = Query(name, kept, _table(f'Read("{file}")', columns, "Result", more))
        else:
            # By name, for the lists to pick from on the Fantasy sheet
            source = f'Table.Sort(Read("{file}"), {{{{"player", Order.Ascending}}}})' if name == "FantasyPlayers" else f'Read("{file}")'
            found[name] = _with_points(name, columns, source)
    months = header(max((data / "player_months").glob("*.csv")))
    found["PlayerMonths"] = _with_points("PlayerMonths", months, 'Table.Combine(List.Transform(Read("seasons.csv")[player_months_file], Read))')
    found["Scoring"] = Query("Scoring", ["stat", "meaning", *sets, OWN], _points(_SCORING, ""))
    found["Players"] = Query("Players", ["player", "player_id"], (
        "// The list of names for the Player and Trends sheets\nlet\n"
        '    Names = Table.Distinct(Table.SelectColumns(PlayerSeasons, {"player", "player_id"})),\n'
        '    Sorted = Table.Sort(Names, {{"player", Order.Ascending}})\nin\n    Sorted'))
    games = header(max((data / "player_games").glob("*.csv")))
    found["GameLog"] = _games("GameLog", GAME_LOG, games, _ONE_SEASON, _ONE_SEASON_ROWS, _NEWEST_FIRST)
    found["PlayerGames"] = _games("PlayerGames", PLAYER_GAMES, games, _FANTASY, _FANTASY_ROWS, _BY_PLAYER)
    folder = FOLDER.format(branch=branch)
    return [Query(q.name, q.columns, q.text.replace("@FOLDER@", folder)) for q in map(found.get, ORDER)]
