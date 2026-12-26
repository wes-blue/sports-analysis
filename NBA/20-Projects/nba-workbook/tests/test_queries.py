"""The logic of the Power Query texts, run by the small evaluator in tests/m on the published files."""

import csv
import math
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest

import fill
import games
from nbaworkbook.package import _column_type
from nbaworkbook.queries import ORDER, Query, queries

TYPES = {3: "Int64.Type", 6: "text", 9: "date", 5: "number"}
DECIMAL = r"pace|(fp|mix)_\w+|\w+_(pg|pct|rate|rtg)"      # the columns that may hold a fraction
QUERIES = {q.name: q for q in queries()}
GAMES = [QUERIES["GameLog"], QUERIES["PlayerGames"]]
SEASONS = fill.read(fill.DATA / "seasons.csv")
OLD = SEASONS[3]["season_label"]
# The cells on the Start sheet -> the season and the number of seasons that must arrive
CASES = {
    "as delivered": ({"GameLogSeason": "Current season", "HistorySeasons": 5}, None, 5),
    "another season, 3": ({"GameLogSeason": OLD, "HistorySeasons": 3}, OLD, 3),
    "the oldest season, 10": ({"GameLogSeason": SEASONS[-1]["season_label"], "HistorySeasons": 10}, SEASONS[-1]["season_label"], 10),
    "blank": ({"GameLogSeason": None, "HistorySeasons": None}, None, 5),
    "nonsense": ({"GameLogSeason": "2001-02", "HistorySeasons": "all of them"}, None, 5),
}
ODD_CELLS = [(None, 5), ("", 5), ("abc", 5), (4, 5), (-3, 5), (0, 5), (3.5, 5), (True, 5), (1e9, 5), ({"error": "#N/A"}, 5), ("10", 10), (3, 3), (10, 10)]


def check(query, result: dict, expected: list[dict]) -> None:
    assert "error" not in result, f"{query.name}: {result.get('error')}"
    assert result["columns"] == query.columns
    assert result["types"] == [TYPES[_column_type(c)] for c in query.columns]
    assert [c for c, t in zip(query.columns, result["types"]) if (t == "number") != bool(re.fullmatch(DECIMAL, c))] == []
    for column, got in zip(query.columns, result["data"]):
        wanted = [v.isoformat() if isinstance(v, date) else v for v in (r[column] for r in expected)]
        assert len(got) == len(wanted), (query.name, column)
        wrong = [] if got == wanted else [
            (i, g, w) for i, (g, w) in enumerate(zip(got, wanted))
            if g != w and not (isinstance(w, float) and isinstance(g, (int, float)) and math.isclose(g, w, abs_tol=1e-9))]
        assert not wrong, (query.name, column, wrong[:3])


@pytest.fixture(scope="session")
def results(tmp_path_factory):
    folder = tmp_path_factory.mktemp("queries")

    def run(name):
        return games.evaluate(folder / name, queries() if name == "as delivered" else GAMES, CASES[name][0])
    with ThreadPoolExecutor(4) as pool:
        return dict(zip(CASES, pool.map(run, CASES)))


@pytest.fixture(scope="session")
def history():
    """PlayerGames over all 10 seasons. Fewer seasons are its newest rows, numbered again."""
    rows = games.player_games(10)

    def newest(seasons):
        kept = [r for r in rows if r["season"] > int(SEASONS[0]["season"]) - seasons]
        return [r | {"game_order": len(kept) - i} for i, r in enumerate(kept)]
    return newest


def test_every_table_arrives_as_published(results):
    published = fill.tables()
    for name in ORDER:
        if name not in ("GameLog", "PlayerGames"):
            check(QUERIES[name], results["as delivered"][name], published[name])


def test_the_next_games_start_today(tmp_path):
    """The published list can start with games of yesterday. In New York, the day before lasts until 1 a.m. in winter."""
    games_ahead = fill.tables()["UpcomingGames"]
    days = sorted({g["game_date"] for g in games_ahead})
    if len(days) < 2:
        pytest.skip("fewer than two days with games in the published data")
    for hour, first in (("05:59", days[0]), ("06:00", days[1])):
        result = games.evaluate(tmp_path / first.isoformat(), [QUERIES["UpcomingGames"]], CASES["as delivered"][0], now=f"{days[0] + timedelta(days=1)}T{hour}Z")
        kept = [g for g in games_ahead if g["game_date"] >= first]
        check(QUERIES["UpcomingGames"], result["UpcomingGames"], [g | {"game_order": i} for i, g in enumerate(kept, start=1)])


@pytest.mark.parametrize("case", CASES)
def test_game_log_holds_the_picked_season(results, case):
    expected = games.game_log(CASES[case][1])
    assert expected
    check(QUERIES["GameLog"], results[case]["GameLog"], expected)


@pytest.mark.parametrize("case", CASES)
def test_player_games_holds_the_picked_number_of_seasons(results, history, case):
    expected = history(CASES[case][2])
    assert len({r["season"] for r in expected}) == CASES[case][2] and expected[-1]["game_order"] == 1
    check(QUERIES["PlayerGames"], results[case]["PlayerGames"], expected)


@pytest.fixture(scope="session")
def odd(tmp_path_factory):
    """The first games of each season, with values the published files may hold but hardly ever do."""
    pipeline = tmp_path_factory.mktemp("odd")
    data = pipeline / "data"
    shutil.copytree(fill.DATA, data, ignore=shutil.ignore_patterns("player_games_*"))
    write(data / "seasons.csv", SEASONS[::-1])                                   # in another order
    for s in SEASONS:
        rows = [r | {"fp_My_League": f"{i % 7}.25"} for i, r in enumerate(fill.read(fill.DATA / games.games_file(s))[:300])]
        rows[0] |= {"home_away": "NEUTRAL", "season_type": "CUP"}
        rows[1] |= {"home_away": "", "position": "", "plus_minus": ""}
        rows[2] |= {"team_score": "", "opponent_score": ""}
        rows[3] |= {"team_score": ""}
        rows[4] |= {"opponent_score": "", "player": 'Nick "Nickname, Jr." Name'}
        rows[5] |= {"fga": "0", "fta": "3", "fg3a": "0"}
        rows[6] |= {"fga": "0", "fta": "0", "pts": "10", "reb": "10", "ast": "9", "stl": "10", "blk": "0"}
        rows[7] |= {"stl": "", "fga": ""}
        write(data / games.games_file(s), rows)
    return pipeline


def write(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def test_blank_values_stay_blank_and_a_new_scoring_set_is_carried_along(odd, tmp_path):
    data, found = odd / "data", [q for q in queries(pipeline=odd) if q.name in ("GameLog", "PlayerGames")]
    assert all("fp_My_League" in q.columns for q in found)
    result = games.evaluate(tmp_path, found, CASES["as delivered"][0], data)
    log = games.game_log(None, data)
    assert {r["result"] for r in log} == {"W", "L", None} and {r["home_away"] for r in log} == {"HOME", "AWAY", "NEUTRAL", None}
    check(found[0], result["GameLog"], log)
    check(found[1], result["PlayerGames"], games.player_games(5, data))


def test_columns_that_are_added_later_break_nothing(odd, tmp_path):
    """The pipeline may add columns after this workbook was delivered."""
    data = tmp_path / "data"
    shutil.copytree(odd / "data", data)
    for file in ("seasons.csv", "team_form.csv", "fantasy_players.csv"):
        write(data / file, [r | {"comment": "some text", "fp_New_pg": "1.5"} for r in fill.read(data / file)])
    found = queries(pipeline=odd)
    result = games.evaluate(tmp_path / "run", found, CASES["as delivered"][0], data)
    for name in QUERIES:
        assert "error" not in result[name], (name, result[name])
    seasons = result["Seasons"]
    assert dict(zip(seasons["columns"], seasons["types"]))["fp_New_pg"] == "number"
    assert set(seasons["data"][seasons["columns"].index("comment")]) == {"some text"}


def test_any_cell_on_the_start_sheet_gives_a_season(odd, tmp_path):
    """Also before the first refresh, when the lists on the Start sheet are empty, and without the names."""
    data, found = odd / "data", [q for q in queries(pipeline=odd) if q.name in ("GameLog", "PlayerGames")]
    cases = [({"GameLogSeason": cell, "HistorySeasons": cell}, seasons) for cell, seasons in ODD_CELLS] + [({}, 5)]
    with ThreadPoolExecutor(4) as pool:
        got = list(pool.map(lambda i: games.evaluate(tmp_path / str(i), found, cases[i][0], data), range(len(cases))))
    for (cells, seasons), result in zip(cases, got):
        check(found[0], result["GameLog"], games.game_log(None, data))
        check(found[1], result["PlayerGames"], games.player_games(seasons, data))


def test_the_evaluator_refuses_what_excel_2019_or_the_documentation_does_not_know(tmp_path):
    table = 'Table.Combine({Table.PromoteHeaders(Csv.Document(Web.Contents("https://raw.githubusercontent.com", ' \
            '[RelativePath = "wes-blue/sports-analysis/main/NBA/20-Projects/nba-pipeline/data/teams.csv", Timeout = #duration(0, 0, 5, 0)]), ' \
            '[Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]), [PromoteAllScalars = true])})'
    wrong = {
        "supported": (table, None), "Sort": (f"Table.Sort({table})", "arguments"), "Type": (f'Table.AddIndexColumn({table}, "n", 1, 1, Int64.Type)', "arguments"),
        "Unknown": (f"Table.Shuffle({table})", "unknown name"), "Coalesce": (f"{table} ?? null", "not supported"),
        "Null": (f"Table.SelectRows({table}, each null > 1)", "got null"), "Text": (f'Table.SelectRows({table}, each [team_id] > 1)', "compare text with number"),
        "Column": (f'Table.SelectRows({table}, each [city] = "")', "not found"), "Site": (table.replace("wes-blue", "someone"), "not the known site")}
    result = games.evaluate(tmp_path, [Query(name, [], text) for name, (text, _) in wrong.items()], {})
    for name, (_, message) in wrong.items():
        assert (message or "") in result[name].get("error", ""), name
    assert "data" in result["supported"]


def test_queries_read_the_published_files_only_and_no_more_than_they_need(results):
    for q in QUERIES.values():
        assert set(re.findall(r'https?://[^"]+', q.text)) <= {"https://raw.githubusercontent.com"}
        assert set(re.findall(r'RelativePath = "([^"]+)"', q.text)) <= {"wes-blue/sports-analysis/main/NBA/20-Projects/nba-pipeline/data/"}
    for case, (_, label, n) in CASES.items():
        season = next((s for s in SEASONS if s["season_label"] == label), SEASONS[0])
        assert results[case]["GameLog"]["files"] == ["seasons.csv", games.games_file(season)]
        assert sorted(results[case]["PlayerGames"]["files"]) == sorted(
            ["seasons.csv", "fantasy_players.csv", *(games.games_file(s) for s in SEASONS[:n])])


def test_a_query_never_mixes_a_download_or_a_cell_with_another_query():
    """Excel's privacy firewall refuses that."""
    for q in QUERIES.values():
        others = [n for n in ORDER if n != q.name and re.search(rf"\b{n}\b", q.text)]
        assert others == (["PlayerSeasons"] if q.name == "Players" else []), q.name
        assert ("Web.Contents" in q.text) == (not others)
        cells = re.findall(r'CurrentWorkbook\(\)\{\[Name = "(\w+)"\]\}', q.text)
        assert cells == {"GameLog": ["GameLogSeason"], "PlayerGames": ["HistorySeasons"]}.get(q.name, [])
