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
    result""".split())
DATES = {"first_game_date", "last_game_date", "game_date", "data_through"}
WHOLE = set("""season month is_total is_current games starts minutes wins losses box_games dd td neutral_site
    home_wins home_losses away_wins away_losses home_last10_wins home_last10_games away_last10_wins
    away_last10_games home_rest_days away_rest_days current_season checks_passed known_gaps bytes game_order
    team_score opponent_score starter min pts reb ast fg3m stl blk tov oreb dreb pf plus_minus fgm fga fg3a
    ftm fta pra pr pa ra sb""".split())

# Query, sheet and table name -> published file
TABLES = {
    "PlayerSeasons": "player_seasons.csv", "PlayerForm": "player_form.csv",
    "TeamSeasons": "team_seasons.csv", "TeamMonths": "team_months.csv", "TeamForm": "team_form.csv",
    "DefenseByPosition": "defense_by_position.csv", "UpcomingGames": "upcoming_games.csv",
    "Teams": "teams.csv", "Seasons": "seasons.csv", "Status": "status.csv", "Sources": "sources.csv",
    "KnownGaps": "known_gaps.csv",
}
ORDER = ["PlayerSeasons", "PlayerMonths", "PlayerForm", "GameLog", "TeamSeasons", "TeamMonths", "TeamForm",
         "DefenseByPosition", "UpcomingGames", "Players", "Teams", "Seasons", "Status", "Sources", "KnownGaps"]

GAME_LOG = """season season_type game_date game_id player_id player position team_id team home_away opponent_id
    opponent result team_score opponent_score starter min pts reb ast fg3m stl blk tov pra pr pa ra sb oreb dreb pf
    plus_minus fgm fga fg3a ftm fta fg_pct fg3_pct ft_pct efg_pct ts_pct dd td game_order""".split()

_READ = """    Read = (file as text) as table =>
        Table.PromoteHeaders(
            Csv.Document(
                Web.Contents("https://raw.githubusercontent.com", [RelativePath = "@FOLDER@data/" & file, Timeout = #duration(0, 0, 5, 0)]),
                [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
            ),
            [PromoteAllScalars = true]
        ),
"""
# Every column gets its type by name, never by looking at the values. An unlisted column is a number.
_TYPE = """    Columns = Table.ColumnNames(Source),
    Texts = List.Intersect({Columns, {@TEXT@}}),
    Dates = List.Intersect({Columns, {@DATES@}}),
    Whole = List.Intersect({Columns, {@WHOLE@}}),
    Numbers = List.Difference(Columns, Texts & Dates & Whole),
    BlankToNull = Table.ReplaceValue(Source, "", null, Replacer.ReplaceValue, Columns),
    Typed = Table.TransformColumnTypes(
        BlankToNull,
        List.Transform(Texts, each {_, type text}) & List.Transform(Dates, each {_, type date})
            & List.Transform(Whole, each {_, Int64.Type}) & List.Transform(Numbers, each {_, type number}),
        "en-US"
    )"""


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


def _table(source: str, columns: list[str], end: str = "Typed", more: str = "") -> str:
    types = _TYPE
    for mark, names in (("@TEXT@", TEXT), ("@DATES@", DATES), ("@WHOLE@", WHOLE)):
        types = types.replace(mark, _listed(c for c in columns if c in names))
    return f"let\n{_READ}    Source = {source},\n{types}{more}\nin\n    {end}"


def queries(branch: str = "main", pipeline: Path = PIPELINE) -> list[Query]:
    data = pipeline / "data"
    found: dict[str, Query] = {}
    for name, file in TABLES.items():
        columns = header(data / file)
        if name == "UpcomingGames":
            label = (',\n    // The label for the list on the Matchup sheet, and the order of the games\n    Labelled = Table.AddColumn(Typed, "game", '
                     'each Date.ToText([game_date], "yyyy-MM-dd") & (if [tipoff_et] = null then "" else " " & [tipoff_et]) '
                     '& " " & [away_team] & " at " & [home_team], type text),\n'
                     '    Ordered = Table.TransformColumnTypes(Table.AddIndexColumn(Labelled, "game_order", 1, 1), '
                     '{{"game_order", Int64.Type}}, "en-US")')
            found[name] = Query(name, [*columns, "game", "game_order"], _table(f'Read("{file}")', columns, "Ordered", label))
        else:
            found[name] = Query(name, columns, _table(f'Read("{file}")', columns))
    months = header(next(iter(sorted((data / "player_months").glob("*.csv"), reverse=True))))
    found["PlayerMonths"] = Query("PlayerMonths", months, _table(
        'Table.Combine(List.Transform(Read("seasons.csv")[player_months_file], Read))', months))
    found["Players"] = Query("Players", ["player", "player_id"], (
        "// The list of names for the Player and Trends sheets\nlet\n"
        '    Names = Table.Distinct(Table.SelectColumns(PlayerSeasons, {"player", "player_id"})),\n'
        '    Sorted = Table.Sort(Names, {{"player", Order.Ascending}})\nin\n    Sorted'))
    sets = [c for c in header(pipeline / "config" / "fantasy_scoring.csv") if c.strip().lower() not in ("stat", "meaning", "")]
    log = (HERE / "GameLog.m").read_text(encoding="utf-8").strip().replace("@HEADER@", _listed(GAME_LOG))
    found["GameLog"] = Query("GameLog", [*GAME_LOG, *(f"fp_{s.strip()}" for s in sets)], log)
    folder = FOLDER.format(branch=branch)
    return [Query(q.name, q.columns, q.text.replace("@FOLDER@", folder)) for q in map(found.get, ORDER)]
