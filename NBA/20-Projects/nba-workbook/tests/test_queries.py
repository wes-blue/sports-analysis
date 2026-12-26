"""The logic of the Power Query texts, run by the small evaluator in tests/m on the published files and an invented game log."""

import csv
import random
import re
from datetime import date, timedelta

import pytest

import fill
from nbaworkbook.package import _column_type
from nbaworkbook.queries import ORDER, queries

TYPES = {3: "Int64.Type", 6: "text", 9: "date", 5: "number"}
SOURCE = ("game_id season season_type game_date athlete_id athlete_display_name team_id team_abbreviation starter "
          "did_not_play reason athlete_position_abbreviation home_away team_score opponent_team_id "
          "opponent_team_abbreviation opponent_team_score").split() + list(fill.COUNTS.values())


def invented_source(season: int) -> list[dict[str, str]]:
    """A few invented games, with every oddity the source is known to have."""
    rng, rows = random.Random(7), []
    for g in range(30):
        teams = rng.sample([("1", "ATL"), ("2", "BOS"), ("3", "NO"), ("4", "CHI")], 2)
        scores = rng.sample(range(90, 130), 2)
        for side in (0, 1):
            for p in range(9):
                n = {k: str(rng.randrange(0, 13)) for k in fill.COUNTS}
                n |= {"min": f"{rng.randrange(1, 40)}.0", "plus_minus": f"{rng.randrange(-20, 20):+d}", "fga": "14", "fg3a": "0" if p == 1 else "13", "fta": "12"}
                rows.append({
                    "game_id": str(500 + g), "season": str(season), "season_type": "25"[g > 27],
                    "game_date": str(date(season - 1, 11, 1) + timedelta(days=g // 3)),
                    "athlete_id": f"{teams[side][0]}0{p}", "athlete_display_name": f"Player {teams[side][1]} {p}",
                    "team_id": teams[side][0], "team_abbreviation": teams[side][1], "starter": str(p < 5).lower(),
                    "did_not_play": "false", "reason": "", "athlete_position_abbreviation": ["PG", "SF", "C", "G", "F", "", "SG", "PF", "C"][p],
                    "home_away": ["home", "away"][side], "team_score": str(scores[side]), "opponent_team_id": teams[1 - side][0],
                    "opponent_team_abbreviation": teams[1 - side][1], "opponent_team_score": str(scores[1 - side]),
                } | {c: n[k] for k, c in fill.COUNTS.items()})
    zero = {c: "0" for c in fill.COUNTS.values()}
    rows[0]["plus_minus"] = "--"                                             # an old file without the number
    rows[1] |= {"minutes": "", "did_not_play": "true", "points": ""}         # did not play
    rows[2] |= zero                                                          # did not play, but the mark is missing
    rows[3] |= zero | {"reason": "COACH'S DECISION"}                         # on court for some seconds
    rows[4] |= {"team_id": "132374"}                                         # an All-Star team
    rows[5] |= {"season_type": "1"}                                          # preseason
    rows[6] |= {"minutes": "", "plus_minus": "--"}                           # not in the game
    second = {r["player_id"]: r["second_id"] for r in fill.read(fill.PIPELINE / "config" / "player_id_fixes.csv")}
    first = next(iter(second))
    rows[7] |= {"athlete_id": first}
    rows.insert(0, rows[7] | {"athlete_id": second[first], "plus_minus": "+3"})  # listed twice, under two IDs
    rows[20] |= {"athlete_id": second[first]}                                # again, but not in the game under the first ID
    rows.append(rows[20] | {"athlete_id": first, "minutes": "", "did_not_play": "true"})
    rows[40] |= {"athlete_id": second[first]}                                # only the second ID
    rows[50] |= {"team_score": "", "opponent_team_score": ""}
    return rows


@pytest.fixture(scope="session")
def results(tmp_path_factory):
    folder = tmp_path_factory.mktemp("queries")
    seasons = fill.read(fill.DATA / "seasons.csv")
    logs, sources = {}, {}
    for s in seasons[:2]:
        sources[s["season_label"]] = rows = invented_source(int(s["season"]))
        with (folder / f"player_box_{s['season']}.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, SOURCE)
            w.writeheader()
            w.writerows(rows)
    logs["Current season"] = fill.evaluate(folder, folder, "Current season", queries())
    game_log = [q for q in queries() if q.name == "GameLog"]
    for picked in (seasons[1]["season_label"], None):
        logs[picked] = fill.evaluate(folder, folder, picked, game_log)
    current = sources[seasons[0]["season_label"]]
    return logs, {"Current season": current, None: current, seasons[1]["season_label"]: sources[seasons[1]["season_label"]]}


def check(name: str, result: dict, expected: list[dict]) -> None:
    assert "error" not in result, f"{name}: {result.get('error')}"
    query = next(q for q in queries() if q.name == name)
    assert result["columns"] == query.columns
    if name != "Players":                               # its types come from PlayerSeasons
        assert result["types"] == [TYPES[_column_type(c)] for c in query.columns]
    assert len(result["rows"]) == len(expected)
    for got, want in zip(result["rows"], expected):
        for column, value in zip(query.columns, got):
            wanted = want.get(column)
            wanted = wanted.isoformat() if isinstance(wanted, date) else wanted
            assert value == pytest.approx(wanted, abs=1e-9) if isinstance(wanted, float) else value == wanted, (name, column, want)


@pytest.mark.parametrize("name", [n for n in ORDER if n != "GameLog"])
def test_every_table_arrives_as_published(results, name):
    check(name, results[0]["Current season"][name], fill.tables([])[name])


def test_game_log_follows_the_rules_of_the_pipeline(results):
    for picked, source in results[1].items():
        expected = fill.game_log(source)
        assert 500 < len(expected) < len(source)
        check("GameLog", results[0][picked]["GameLog"], expected)


def test_queries_read_only_the_two_known_sites(results):
    for result in results[0]["Current season"].values():
        for address in result["addresses"]:
            assert address.startswith(("https://raw.githubusercontent.com/wes-blue/sports-analysis/main/NBA/",
                                       "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"))


def test_a_query_never_mixes_a_download_with_another_query():
    """Excel's privacy firewall refuses that."""
    for q in queries():
        others = [n for n in ORDER if n != q.name and re.search(rf"\b{n}\b", q.text)]
        assert others == (["PlayerSeasons"] if q.name == "Players" else []), q.name
        assert ("Web.Contents" in q.text) == (not others)
