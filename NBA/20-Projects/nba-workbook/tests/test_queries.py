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
from nbaworkbook.queries import ORDER, OWN, Query, queries

TYPES = {3: "Int64.Type", 6: "text", 9: "date", 5: "number"}
DECIMAL = rf"pace|poss|((now|past\d)_)?(fp|mix)_[\w ]+|(now|past\d)_tsa|{OWN}|ESPN_Points|\w+_(pg|pct|rate|rtg)"      # the columns that may hold a fraction
QUERIES = {q.name: q for q in queries()}
GAMES = [QUERIES["GameLog"], QUERIES["PlayerGames"]]
SEASONS = fill.read(fill.DATA / "seasons.csv")
OLD = SEASONS[3]["season_label"]
MINE = {"MyPoints": [{"error": "#DIV/0!"} if p == "one" else p for p in fill.MINE.values()]}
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
        return games.evaluate(folder / name, queries() if name == "as delivered" else GAMES, CASES[name][0] | MINE)
    with ThreadPoolExecutor(4) as pool:
        return dict(zip(CASES, pool.map(run, CASES)))


@pytest.fixture(scope="session")
def history():
    """PlayerGames over all 10 seasons. Fewer seasons are its newest rows, numbered again."""
    rows = games.player_games(10)

    def newest(seasons):
        kept = [r for r in rows if r["season"] > int(SEASONS[0]["season"]) - seasons]
        return [r | {"game_order": r["game_order"] - len(rows) + len(kept)} for r in kept]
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
    assert len({r["season"] for r in expected}) == CASES[case][2] and min(r["game_order"] for r in expected) == 1
    # The Milestones sheet reads the games of a player from one place, the newest first
    assert all((a["player_id"], -a["game_order"]) < (b["player_id"], -b["game_order"]) for a, b in zip(expected, expected[1:]))
    check(QUERIES["PlayerGames"], results[case]["PlayerGames"], expected)


@pytest.fixture(scope="session")
def odd(tmp_path_factory):
    """The first games of each season, with values the published files may hold but hardly ever do."""
    pipeline = tmp_path_factory.mktemp("odd")
    data = pipeline / "data"
    shutil.copytree(fill.DATA, data, ignore=shutil.ignore_patterns("player_games_*"))
    shutil.copytree(fill.SCORING.parent, pipeline / "config")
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
    result = games.evaluate(tmp_path, found, CASES["as delivered"][0] | MINE, data)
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
    result = games.evaluate(tmp_path / "run", found, CASES["as delivered"][0] | MINE, data)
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
        got = list(pool.map(lambda i: games.evaluate(tmp_path / str(i), found, cases[i][0] | (MINE if cases[i][0] else {}), data), range(len(cases))))
    for (cells, seasons), result in zip(cases, got):
        points = fill.MINE if cells else {}         # without the name of the cells, no statistic counts
        check(found[0], result["GameLog"], games.game_log(None, data, points))
        check(found[1], result["PlayerGames"], games.player_games(seasons, data, points=points))


def test_the_published_points_give_the_published_fantasy_points(tmp_path):
    """With ESPN's points in the yellow cells, every row must equal the column that the pipeline calculated."""
    points = {r["stat"]: float(r["ESPN_Points"]) for r in fill.read(fill.SCORING)}
    names = ("PlayerSeasons", "PlayerMonths", "PlayerForm", "DefenseByPosition", "GameLog", "PlayerGames")
    result = games.evaluate(tmp_path, [QUERIES[n] for n in names], CASES["as delivered"][0] | {"MyPoints": [points[s] for s in fill.STATS]})
    for name in names:
        table = dict(zip(result[name]["columns"], result[name]["data"]))
        end, most = ("", 0) if "Game" in name else ("_pg", 0.0100001)           # an average that ends in half a hundredth
        gaps = [abs(round(own, 2 if end else 6) - published) for own, published in zip(table[f"fp_{OWN}{end}"], table[f"fp_ESPN_Points{end}"])]
        assert len(gaps) > 1000 and max(gaps) <= most and sum(g > 0.001 for g in gaps) < 0.01 * len(gaps), name


def test_averages_are_those_of_the_single_games(history):
    """The averages come from rounded numbers; the single games add up to the exact ones."""
    single, seasons = {}, [r for r in fill.tables()["PlayerSeasons"] if r["is_total"] == 1]
    for r in history(10):
        single.setdefault((r["player_id"], r["season"], r["season_type"]), []).append(r)
    compared = 0
    for r in seasons:
        rows = single.get((r["player_id"], r["season"], r["season_type"]))
        for column, most in (("eff", 0.00501), (f"fp_{OWN}", 1e-6)) if rows else ():
            assert r[f"{column}_pg"] == pytest.approx(sum(x[column] for x in rows) / len(rows), abs=most), (r["player"], r["season"])
            compared += 1
    assert compared > 4000


def test_totals_of_the_past_are_those_of_the_single_games(history):
    """Efficiency, shots and fantasy points in PlayerHistory: every player and part of the games, from up to ten seasons of single games."""
    now, single, compared = int(SEASONS[0]["season"]), {}, 0
    columns = {"games": lambda r: 1, "eff": lambda r: r["eff"], "tsa": lambda r: r["fga"] + 0.44 * r["fta"], "fp_ESPN_Points": lambda r: r["fp_ESPN_Points"], f"fp_{OWN}": lambda r: r[f"fp_{OWN}"]}
    for r in history(10):
        if r["fga"] is not None:
            values = {c: value(r) for c, value in columns.items()}
            parts = ["now"] if r["season"] == now else [p for p, n in (("past3", 3), ("past5", 5), ("past9", 9)) if r["season"] >= now - n]
            for split in {"ALL", r["home_away"], r["opponent"]}:
                for key in ((r["player_id"], split, p) for p in parts):
                    total = single.setdefault(key, dict.fromkeys(columns, 0))
                    for c, value in values.items():
                        total[c] += value
    for r in fill.tables()["PlayerHistory"]:
        for part in ("now", "past3", "past5", "past9"):
            total = single.get((r["player_id"], r["split"], part)) or dict.fromkeys(columns, 0)
            assert {c: r[f"{part}_{c}"] for c in columns} == pytest.approx(total, abs=1e-6), (r["player"], r["split"], part)
            compared += total["games"] > 0
    assert compared > 40000


def test_older_files_of_players_and_team_games_still_load(tmp_path):
    """Those of the pipeline before 1.5.0: what they do not have stays blank, the rest is as published."""
    data, old = tmp_path / "data", {"PlayerHistory": r"season|player|player_id|split|(now|past\d)_(games|min|pts|reb|ast|fg3m|stl|blk|tov)",
                                    "TeamGames": r"season|season_type|game_id|game_date|team_id|team|home_away|opponent_id|opponent|team_score|opponent_score"}
    files, cut = {"PlayerHistory": "player_history.csv", "TeamGames": "team_games.csv"}, {}
    data.mkdir()
    for name, file in files.items():
        cut[name] = [{c: v for c, v in r.items() if re.fullmatch(old[name], c)} for r in fill.read(fill.DATA / file)]
        write(data / file, cut[name])
    result, published = games.evaluate(tmp_path / "run", [QUERIES[n] for n in files], CASES["as delivered"][0] | MINE, data), fill.tables()
    for name in files:
        still = {*cut[name][0], "key", "result", "game_order"}
        assert len(still & set(QUERIES[name].columns)) == {"PlayerHistory": 41, "TeamGames": 13}[name]
        # A column that is not in the file has no type
        result[name]["types"] = [t or TYPES[_column_type(c)] for c, t in zip(QUERIES[name].columns, result[name]["types"])]
        check(QUERIES[name], result[name], [{c: v if c in still else None for c, v in r.items()} for r in published[name]])


def test_a_file_without_the_new_columns_still_loads(tmp_path):
    """Before the first run with the new pipeline, defense_by_position.csv has no attempts: then these points stay blank."""
    data, new = tmp_path / "data", ("oreb_pg", "dreb_pg", "pf_pg", "fgm_pg", "fga_pg", "fg3a_pg", "ftm_pg", "fta_pg", "dd", "td")
    data.mkdir()
    write(data / "defense_by_position.csv", [{c: v for c, v in r.items() if c not in new} for r in fill.read(fill.DATA / "defense_by_position.csv")])
    for i, (points, known) in enumerate(((fill.MINE, False), ({"pts": 1.5, "tov": -1}, True))):
        result = games.evaluate(tmp_path / str(i), [QUERIES["DefenseByPosition"]], {"MyPoints": [points.get(s) for s in fill.STATS]}, data)["DefenseByPosition"]
        table = dict(zip(result["columns"], result["data"]))
        assert set(table["eff_pg"]) == {None} and len(table["team"]) > 1000
        assert table[f"fp_{OWN}_pg"] == ([r[f"fp_{OWN}_pg"] for r in fill.tables(points=points)["DefenseByPosition"]] if known else [None] * len(table["team"]))


def test_the_scoring_file_may_be_untidy(tmp_path):
    """As the pipeline reads it: capitals, spaces and empty rows and columns do not matter, and a statistic may be missing."""
    lines = [r.split(",") for r in fill.SCORING.read_text(encoding="utf-8").splitlines()]
    text = "\n".join(["  STAT , Meaning ,, ESPN_Points ,", ",,,,", *(f" {s.upper()} ,{m},, {p} ," for s, m, p in lines[1:-1] if s != "pf"), "", ",,,,", "Fg3m2,,,,"]) + "\n"
    (tmp_path / "fantasy_scoring.csv").write_text("\ufeff" + text, encoding="utf-8")
    result = games.evaluate(tmp_path / "run", [QUERIES["Scoring"]], MINE, config=tmp_path)["Scoring"]
    got = {row[0]: row[1:] for row in zip(*result["data"])}
    published, mine = {s: (m, float(p)) for s, m, p in lines[1:]}, {s: fill.counted(fill.MINE).get(s, 0) for s in fill.STATS}
    assert result["columns"] == QUERIES["Scoring"].columns and set(got) == {*fill.STATS, "fg3m2"} and got.pop("fg3m2") == (None, 0, 0)
    assert got == {s: (*((None, 0) if s in ("pf", "td") else published[s]), mine[s]) for s in fill.STATS}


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
        assert set(re.findall(r'RelativePath = "([^"]+)"', q.text)) <= {f"wes-blue/sports-analysis/main/NBA/20-Projects/nba-pipeline/{part}/" for part in
                                                                          {"Scoring": ["config"], "PlayerHistory": ["config", "data"]}.get(q.name, ["data"])}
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
        points = ["MyPoints"] if any(OWN in c for c in q.columns) else []
        assert cells == {"GameLog": ["GameLogSeason"], "PlayerGames": ["HistorySeasons"]}.get(q.name, []) + points
