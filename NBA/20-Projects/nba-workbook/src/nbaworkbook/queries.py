"""The workbook's Power Query texts and the columns of its tables."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPELINE = HERE.parents[2] / "nba-pipeline"
FOLDER = "wes-blue/sports-analysis/{branch}/NBA/20-Projects/nba-pipeline/"

TEXT = set("""season_label season_type year_month player_id player position team_id team team_name split game_id
    tipoff_et home_team_id home_team away_team_id away_team player_months_file player_box_url updated_utc
    pipeline_version kind url last_modified sha256 teams problem effect game home_away opponent_id opponent
    result key""".split())
DATES = {"first_game_date", "last_game_date", "game_date", "data_through"}
WHOLE = set("""season month is_total is_current games starts minutes wins losses box_games dd td neutral_site
    home_wins home_losses away_wins away_losses home_last10_wins home_last10_games away_last10_wins
    away_last10_games home_rest_days away_rest_days current_season checks_passed known_gaps bytes game_order
    team_score opponent_score starter min pts reb ast fg3m stl blk tov oreb dreb pf plus_minus fgm fga fg3a
    ftm fta pra pr pa ra sb game_no final home_score away_score missed last_season_games""".split()) | {
    f"{part}_{total}" for part in ("now", "past3", "past5", "past9") for total in "games min pts reb ast fg3m stl blk tov".split()}

# Query, sheet and table name -> published file
TABLES = {
    "PlayerSeasons": "player_seasons.csv", "PlayerForm": "player_form.csv", "FantasyPlayers": "fantasy_players.csv",
    "PlayerHistory": "player_history.csv",
    "TeamSeasons": "team_seasons.csv", "TeamMonths": "team_months.csv", "TeamForm": "team_form.csv",
    "DefenseByPosition": "defense_by_position.csv", "UpcomingGames": "upcoming_games.csv", "Schedule": "schedule.csv",
    "Teams": "teams.csv", "Seasons": "seasons.csv", "Status": "status.csv", "Sources": "sources.csv",
    "KnownGaps": "known_gaps.csv",
}
ORDER = ["PlayerSeasons", "PlayerMonths", "PlayerForm", "FantasyPlayers", "PlayerHistory", "GameLog", "PlayerGames",
         "TeamSeasons", "TeamMonths", "TeamForm", "DefenseByPosition", "UpcomingGames", "Schedule", "Players", "Teams", "Seasons",
         "Status", "Sources", "KnownGaps"]

# The columns of the two game tables. The fantasy columns of the published files take the place of "fp_".
GAME_LOG = """season season_type game_date game_id player_id player position team_id team home_away opponent_id
    opponent result team_score opponent_score starter min pts reb ast fg3m stl blk tov pra pr pa ra sb oreb dreb pf
    plus_minus fgm fga fg3a ftm fta fg_pct fg3_pct ft_pct efg_pct ts_pct dd td game_order fp_""".split()
PLAYER_GAMES = """season season_type game_date game_no player_id player team home_away opponent result starter min pts
    reb ast fg3m stl blk tov pra pr pa ra sb plus_minus fgm fga fg3a ftm fta fp_ game_order""".split()

_READ = """    Read = (file as text) as table =>
        Table.PromoteHeaders(
            Csv.Document(
                Web.Contents("https://raw.githubusercontent.com", [RelativePath = "@FOLDER@data/" & file, Timeout = #duration(0, 0, 5, 0)]),
                [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
            ),
            [PromoteAllScalars = true]
        ),
"""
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
_GAMES = """,
    // The rows are in order of date here, so game_order counts up from the oldest. The newest is shown first.
    Ordered = @ORDER@,
    Calculated = List.Accumulate(
        {
@NEW@
        },
        Ordered,
        (rows, new) => Table.AddColumn(rows, new{0}, new{1}, new{2})
    ),
    Fantasy = List.Select(Columns, each Text.StartsWith(_, "fp_")),
    Result = Table.ReverseRows(Table.SelectColumns(Calculated, @RESULT@))"""
_TENS = "List.Count(List.Select({[pts], [reb], [ast], [stl], [blk]}, each _ <> null and _ >= 10))"
_NEW = {
    "result": 'if [team_score] = null or [opponent_score] = null then null else if [team_score] > [opponent_score] then "W" else "L"',
    "pra": "[pts] + [reb] + [ast]", "pr": "[pts] + [reb]", "pa": "[pts] + [ast]", "ra": "[reb] + [ast]", "sb": "[stl] + [blk]",
    "fg_pct": "if [fga] = 0 then null else [fgm] / [fga]",
    "fg3_pct": "if [fg3a] = 0 then null else [fg3m] / [fg3a]",
    "ft_pct": "if [fta] = 0 then null else [ftm] / [fta]",
    "efg_pct": "if [fga] = 0 then null else ([fgm] + 0.5 * [fg3m]) / [fga]",
    "ts_pct": "if [fga] + [fta] = 0 then null else [pts] / (2 * ([fga] + 0.44 * [fta]))",
    "dd": f"if {_TENS} >= 2 then 1 else 0", "td": f"if {_TENS} >= 3 then 1 else 0",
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


def _games(name: str, columns: list[str], published: list[str], before: str, source: str) -> Query:
    at = columns.index("fp_")
    first, last = columns[:at], columns[at + 1:]
    new = [f'            {{"{c}", each {how}, {"type text" if c in TEXT else "Int64.Type" if c in WHOLE else "type number"}}}'
           for c, how in _NEW.items() if c in columns]
    more = (_GAMES.replace("@ORDER@", _ORDER.replace("@TABLE@", "Typed")).replace("@NEW@", ",\n".join(new))
            .replace("@RESULT@", f"{{{_listed(first)}}} & Fantasy" + (f" & {{{_listed(last)}}}" if last else "")))
    fantasy = [c for c in published if c.startswith("fp_")]
    return Query(name, first + fantasy + last, _table(source, published, "Result", more, before))


def queries(branch: str = "main", pipeline: Path = PIPELINE) -> list[Query]:
    data = pipeline / "data"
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
            key = (',\n    // One text for the player and the part of the games, so that one MATCH finds a row\n'
                   '    Keyed = Table.AddColumn(Typed, "key", each [player_id] & "|" & [split], type text)')
            found[name] = Query(name, [*columns, "key"], _table(f'Read("{file}")', columns, "Keyed", key))
        else:
            # By name, for the lists to pick from on the Fantasy sheet
            source = f'Table.Sort(Read("{file}"), {{{{"player", Order.Ascending}}}})' if name == "FantasyPlayers" else f'Read("{file}")'
            found[name] = Query(name, columns, _table(source, columns))
    months = header(max((data / "player_months").glob("*.csv")))
    found["PlayerMonths"] = Query("PlayerMonths", months, _table(
        'Table.Combine(List.Transform(Read("seasons.csv")[player_months_file], Read))', months))
    found["Players"] = Query("Players", ["player", "player_id"], (
        "// The list of names for the Player and Trends sheets\nlet\n"
        '    Names = Table.Distinct(Table.SelectColumns(PlayerSeasons, {"player", "player_id"})),\n'
        '    Sorted = Table.Sort(Names, {{"player", Order.Ascending}})\nin\n    Sorted'))
    games = header(max((data / "player_games").glob("*.csv")))
    found["GameLog"] = _games("GameLog", GAME_LOG, games, _ONE_SEASON, _ONE_SEASON_ROWS)
    found["PlayerGames"] = _games("PlayerGames", PLAYER_GAMES, games, _FANTASY, _FANTASY_ROWS)
    folder = FOLDER.format(branch=branch)
    return [Query(q.name, q.columns, q.text.replace("@FOLDER@", folder)) for q in map(found.get, ORDER)]
