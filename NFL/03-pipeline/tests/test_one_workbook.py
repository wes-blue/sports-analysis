"""The one workbook (roadmap 4.0, stage 4): the Python copy of its queries against published results, and its file.

The first part uses the published files in ``04-data/``. ``player_games.csv.gz`` was scored by the pipeline (``published_points``)
and ``matchup/`` was calculated by ``nflpipe.matchup``, so both are independent of ``one_tables``. With changed rules there is
nothing published to compare with: then ``scoring.score_row`` and ``matchup.build_tables`` calculate the expected values.
"""

from __future__ import annotations

import base64
import csv
import dataclasses
import io
import itertools
import json
import random
import re
import shutil
import struct
import subprocess
import zipfile
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree

import pytest

from nflpipe import tab_names
from nflpipe import matchup, one_tables as tables, one_workbook as book, scoring
from nflpipe.config import load_config, normalize_csv
from nflpipe.export_xlsx import ExportError, col_letter

NFL = Path(__file__).resolve().parents[2]
DATA, CONFIG = NFL / "04-data", NFL / "02-config"
QUERIES = Path(book.__file__).parent / "pq" / "one"
CHANGES = {                                                      # label on My Scoring: new points
    "Catch (reception)": 0.5, "Passing touchdown": 6, "Rushing yard": 0.15, "Field goal missed (any distance)": -1.5, "Tackle": 0,
    "7 to 13 points allowed": 0, "99 or fewer yards allowed": 7.25, "200 or more receiving yards": 3,
    "D/ST: each point allowed (final score)": -0.35, "D/ST: each net yard allowed": 0.013,
}


# ---------------------------------------------------------------- 1. the numbers
def rows_of(path: Path) -> list[dict[str, str]]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def as_dicts(name: str, built: dict[str, list[list]]) -> list[dict]:
    return [dict(zip(tables.COLUMNS[name], row, strict=True)) for row in built[name]]


@pytest.fixture(scope="module")
def config():
    return load_config(CONFIG)


@pytest.fixture(scope="module")
def files():
    if not (DATA / "workbook" / "player_games.csv.gz").exists():
        pytest.skip("04-data/workbook/ is not published yet")
    return tables.read_files(DATA / "workbook")


@pytest.fixture(scope="module")
def lines(config):
    return book.rule_lines(config)


@pytest.fixture(scope="module")
def default(files, lines):
    """All tables with the league rules. Skipped after a change of the rules that is not published yet."""
    for name in ("scoring_weights.csv", "bonus_rules.csv"):
        if normalize_csv((CONFIG / name).read_bytes()) != normalize_csv((DATA / "config" / name).read_bytes()):
            pytest.skip(f"{name} differs from the rules of the published points")
    return tables.build(files, book.rules_in_use(lines))


@pytest.fixture(scope="module")
def changed(files, lines):
    return tables.build(files, book.rules_in_use(lines, CHANGES))


def changed_config(config, lines):
    """The same changes in the pipeline's own terms."""
    by_label = {x.label: x for x in lines}
    weights = {by_label[k].statistic: v for k, v in CHANGES.items() if by_label[k].low is None and by_label[k].high is None}
    steps = {(by_label[k].statistic, by_label[k].low, by_label[k].high): v for k, v in CHANGES.items()
             if by_label[k].low is not None or by_label[k].high is not None}
    assert len(weights) + len(steps) == len(CHANGES) and steps
    new = dataclasses.replace(
        config,
        weights=[dataclasses.replace(w, weights={**w.weights, matchup.LEAGUE_NAME: weights.get(w.metric, w.weights[matchup.LEAGUE_NAME])}) for w in config.weights],
        bands=[dataclasses.replace(b, points=steps.get((b.metric, b.lower, b.upper), b.points)) if b.league == matchup.LEAGUE_NAME else b for b in config.bands])
    return next(r for r in scoring.build_rules(new) if r.name == matchup.LEAGUE_NAME)


@pytest.fixture(scope="module")
def oracle(files, config, lines):
    """Points and matchup tables with the changed rules, calculated by the pipeline's own scoring and matchup code."""
    league = changed_config(config, lines)
    points, games = {}, []
    for values in files.games:
        r = dict(zip(files.names, values))
        group = "RB" if r["position"] == "FB" else "SPEC" if r["position"] == "K" else r["position"]
        p = scoring.score_row({**r, "position_group": group}, league, 2)
        points[r["season"], r["week"], r["player_id"]] = p
        games.append(matchup.PlayerGame(r["season"], r["week"], r["season_type"], r["player_id"], r["player"], r["position"], group,
                                        r["team"], r["opponent"], Decimal(repr(p))))
    built = matchup.build_tables(games, schedule_rows(files), sorted({g["season"] for g in files.schedule}), 2)
    return points, {n: [dict(zip(matchup.HEADERS[n], row)) for row in getattr(built, n)] for n in matchup.HEADERS}


def schedule_rows(files) -> list[dict[str, str]]:
    """The schedule in the form of the source, for ``nflpipe.matchup``."""
    text = lambda v: "" if v is None else str(v)
    return [{"season": text(g["season"]), "week": text(g["week"]), "game_type": g["game_type"], "game_id": f"{g['season']}_{g['week']:02}_{g['away']}_{g['home']}",
             "gameday": text(g["gameday"]), "gametime": text(g["gametime"]), "away_team": g["away"], "home_team": g["home"],
             "away_score": text(g["away_score"]), "home_score": text(g["home_score"]), "location": "Neutral" if g["neutral"] else "Home"}
            for g in files.schedule]


def number(v) -> float | None:
    return None if v in ("", None) else float(v)


def check_team_games(built, expected: list[dict]) -> None:
    ours = {(r["season"], r["week"], r["team"]): r for r in as_dicts("TeamGames", built)}
    with_points = {k for k, r in ours.items() if r["fp_dst"] is not None}
    assert with_points == {(int(e["season"]), int(e["week"]), e["team"]) for e in expected}
    last = {}
    for e in expected:
        last[e["team"]] = max(last.get(e["team"], 0), int(e["team_game_no"]))
    wrong = []
    for e in expected:
        r = ours[int(e["season"]), int(e["week"]), e["team"]]
        pairs = [(r["opponent"], e["opponent"]), (r["venue"], e["venue"]), (r["season_type"], e["season_type"]), (r["game_type"], e["game_type"]),
                 (r["fp_games_ago"], last[e["team"]] - int(e["team_game_no"]) + 1)]
        if e["result"]:                                                       # the schedule can know more scores by now
            pairs += [(r["points_for"], number(e["points_for"])), (r["points_against"], number(e["points_against"])), (r["result"], e["result"])]
        pairs += [(r[a + b], number(e[c + b])) for a, c in (("fp_", "ff_"), ("fpa_", "ffa_")) for b in tables.BUCKETS]
        wrong += [(e["season"], e["week"], e["team"], p) for p in pairs if p[0] != p[1]]
    assert not wrong[:5]
    assert len(expected) > 5000


def check_defense(files, rules, expected: list[dict]) -> None:
    """Every season in turn as the latest one: averages, league average and rank of every position."""
    scored = tables.games_scored(files, rules)
    seasons = sorted({int(e["season"]) for e in expected})
    compared = 0
    for season in seasons:
        built = {"DefenseRanks": tables.defense_ranks([{**r, "data_season": season} for r in scored if r["season"] <= season])}
        rows = [r for r in as_dicts("DefenseRanks", built) if r["season"] == season and r["setting"] == "all"]
        for p in ("QB", "RB", "WR", "TE", "K", "OFF", "DST", "ALL"):
            column = "ffa_" + ("total" if p == "ALL" else p.lower())
            theirs = {e["team"]: e for e in expected if int(e["season"]) == season}
            mine = {r["defense"]: r for r in rows if r["position"] == p}
            assert mine.keys() == theirs.keys() - {"LEAGUE"}
            for team, r in mine.items():
                e = theirs[team]
                assert r["games"] == int(e["games"])
                assert abs(r["fantasy_points"] - float(e[column + "_avg"])) < 0.00506, (season, team, p)      # 4 decimals against 2
                assert abs(r["fantasy_points_league"] - float(theirs["LEAGUE"][column + "_avg"])) < 0.00506
                # The published rank compares averages of 2 decimals, so teams that tie there can be apart here.
                ties = sum(float(o[column + "_avg"]) == float(e[column + "_avg"]) for t, o in theirs.items() if t != "LEAGUE")
                assert int(e[column + "_rank"]) <= r["fantasy_points_rank"] <= int(e[column + "_rank"]) + ties - 1
                compared += 1
    assert compared == (len(expected) - len(seasons)) * 8


def check_top_players(built, expected: list[dict]) -> None:
    """The best players of the meetings follow from PlayerGames."""
    sums: dict[tuple, list] = defaultdict(lambda: [Decimal(0), 0])
    counted = {(r["season"], r["week"], r["team"]) for r in as_dicts("TeamGames", built) if r["fp_dst"] is not None}
    for r in as_dicts("PlayerGames", built):
        if r["position"] != "DST" and (r["season"], r["week"], r["team"]) in counted:
            s = sums[r["team"], r["opponent"], r["position"], r["player_id"]]
            s[0] += Decimal(repr(r["fantasy_points"]))
            s[1] += 1
    groups: dict[tuple, list] = defaultdict(list)
    for (team, opponent, position, player), (total, games) in sums.items():
        groups[team, opponent, position].append((-total, player, games))
    ours = {(*g, rank): (player, games, float(-total)) for g, found in groups.items() for rank, (total, player, games) in enumerate(sorted(found)[:5], 1)}
    theirs = {(e["team"], e["opponent"], e["position_group"], int(e["rank"])): (e["player_id"], int(e["games"]), float(e["ff_sum"])) for e in expected}
    assert ours == theirs and len(theirs) > 20000


def test_league_rules_give_the_published_points_in_every_row(default):
    rows = as_dicts("PlayerGames", default)
    assert len(rows) > 70000 and not [r for r in rows if r["fantasy_points"] != r["published_points"]][:3]


def test_team_games_equal_the_published_matchup_table(default):
    check_team_games(default, rows_of(DATA / "matchup" / "team_games.csv"))


def test_defense_ranks_equal_the_published_season_table(default, files, lines):
    check_defense(files, book.rules_in_use(lines), rows_of(DATA / "matchup" / "team_season.csv"))


def test_player_games_give_the_published_top_players(default):
    check_top_players(default, rows_of(DATA / "matchup" / "top_players_vs_opp.csv"))


def test_changed_rules_give_what_the_pipeline_would_calculate(changed, oracle, files, lines):
    points, expected = oracle
    rows = as_dicts("PlayerGames", changed)
    assert not [r for r in rows if r["fantasy_points"] != points[r["season"], r["week"], r["player_id"]]][:3]
    assert sum(r["fantasy_points"] != r["published_points"] for r in rows) > 30000, "the changes must matter"
    check_team_games(changed, expected["team_games"])
    check_defense(files, book.rules_in_use(lines, CHANGES), expected["team_season"])
    check_top_players(changed, expected["top_players_vs_opp"])


@pytest.mark.parametrize("which", ["default", "changed"])
def test_player_seasons_add_up(which, request):
    built = request.getfixturevalue(which)
    games: dict[tuple, list[dict]] = defaultdict(list)
    for r in as_dicts("PlayerGames", built):
        if r["season_type"] == "REG":
            games[r["season"], r["player_id"]].append(r)
    seasons = as_dicts("PlayerSeasons", built)
    assert {(r["season"], r["player_id"]) for r in seasons} == games.keys() and len(seasons) == len(games)
    totals = defaultdict(list)
    for r in seasons:
        mine = games[r["season"], r["player_id"]]
        total = sum(Decimal(repr(g["fantasy_points"])) for g in mine)
        assert Decimal(repr(r["fantasy_points"])) == total
        assert r["fantasy_points_avg"] == scoring.round_half_away(float(total) / len(mine), 4)
        assert (r["games"], r["best_game"], r["team"]) == (len(mine), max(g["fantasy_points"] for g in mine), mine[0]["team"])
        assert all(r[t] == sum(g[t] for g in mine) for t in tables.TOTALS)
        totals[r["season"], r["position"]].append(r["fantasy_points"])
    for r in seasons:
        others = totals[r["season"], r["position"]]
        assert (r["rank_at_position"], r["players_at_position"]) == (1 + sum(x > r["fantasy_points"] for x in others), len(others))


def test_defense_settings_and_statistics_against_a_plain_count(default, files):
    """home, away, last 5, last 3 and the prop statistics, from the typed rows of the file."""
    season = files.about["data_season"]
    games = [dict(zip(files.names, v)) for v in files.games]
    games = [g for g in games if g["season"] == season and g["season_type"] == "REG"]
    pick = {"all": lambda v, n: True, "home": lambda v, n: v == "Away", "away": lambda v, n: v == "Home", "last 5": lambda v, n: n <= 5, "last 3": lambda v, n: n <= 3}
    rows = {r["key"]: r for r in as_dicts("DefenseRanks", default) if r["season"] == season}
    seen = 0
    for defense in {g["opponent"] for g in games}:
        weeks = sorted({(g["week"], g["venue"]) for g in games if g["opponent"] == defense}, reverse=True)
        for setting, good in pick.items():
            chosen = {w for n, (w, v) in enumerate(weeks, 1) if good(v, n)}
            for position, members in (("QB", ("QB",)), ("RB", ("RB", "FB")), ("WR", ("WR",)), ("K", ("K",)), ("OFF", ("QB", "RB", "FB", "WR", "TE", "K"))):
                mine = [g for g in games if g["opponent"] == defense and g["week"] in chosen and g["position"] in members]
                if chosen:
                    r = rows[f"{season}|{setting}|{defense}|{position}"]
                    assert r["games"] == len(chosen)
                    for m in tables.MEASURES[1:]:
                        assert r[m] == scoring.round_half_away(sum(g[m] for g in mine) / len(chosen), 4), (r["key"], m)
                        seen += 1
    assert seen > 1000


def test_betting_columns(default):
    for r in as_dicts("TeamGames", default):
        if r["points_for"] is None:
            assert r["result"] is r["beat_spread"] is r["over_under"] is None
            continue
        gap = r["points_for"] - r["points_against"]
        assert r["margin"] == gap and r["result"] == ("W" if gap > 0 else "L" if gap < 0 else "T")
        assert r["total_points"] == r["points_for"] + r["points_against"]
        if r["spread"] is not None:
            assert r["beat_spread"] == ("yes" if gap > -r["spread"] else "no" if gap < -r["spread"] else "push")
        if r["total_line"] is not None:
            assert r["over_under"] == ("over" if r["total_points"] > r["total_line"] else "under" if r["total_points"] < r["total_line"] else "push")


def test_upcoming_covers_what_the_pipeline_lists(default, files):
    ours = as_dicts("Upcoming", default)
    listed = {(r["season"], r["week"], r["away"], r["home"], r["neutral"]) for r in ours}
    theirs = matchup.build_tables(None, schedule_rows(files), sorted({g["season"] for g in files.schedule}), 2).upcoming
    head = matchup.UPCOMING_HEADER.index
    expected = {(e[head("season")], e[head("week")], e[head("away")], e[head("home")], e[head("neutral")]) for e in theirs
                if e[head("game_date")] is None or e[head("game_date")] > files.about["last_gameday"].isoformat()}
    assert expected <= listed
    assert all(r["away_score"] is None or r["home_score"] is None for r in files.schedule if (r["season"], r["week"], r["away"], r["home"], r["neutral"]) in listed)
    if ours:
        assert [r["week_no"] for r in ours] == sorted(r["week_no"] for r in ours) and ours[0]["week_no"] == 1


def test_a_game_that_is_ahead_of_the_statistics_has_a_score_but_no_fantasy_points(files, lines):
    """games.csv can be newer than the player file. Here one team's last game loses its statistics."""
    at = {n: i for i, n in enumerate(files.names)}
    season, week = files.about["data_season"], files.about["data_week"]
    game = next(g for g in files.schedule if (g["season"], g["week"]) == (season, week) and g["away_score"] is not None)
    for gone in ({game["away"], game["home"]}, {game["home"]}):                # no statistics at all, or of one team only
        fewer = files._replace(games=[v for v in files.games if not (v[at["season"]] == season and v[at["week"]] == week and v[at["team"]] in gone)])
        built = tables.build(fewer, book.rules_in_use(lines))
        for team in (game["away"], game["home"]):
            mine = [r for r in as_dicts("TeamGames", built) if r["team"] == team]
            newest = next(r for r in mine if (r["season"], r["week"]) == (season, week))
            assert newest["points_for"] is not None and newest["result"] and newest["rules_id"]
            assert all(newest[a + b] is None for a in ("fp_", "fpa_") for b in tables.BUCKETS) and newest["fp_games_ago"] is None
            counted = [r["fp_games_ago"] for r in mine if r["fp_games_ago"] is not None]
            assert counted == list(range(1, len(counted) + 1)) and len(counted) < len(mine)
            assert [r["games_ago"] for r in mine] == list(range(1, len(mine) + 1))
            ranks = {r["setting"]: r for r in as_dicts("DefenseRanks", built) if r["season"] == season and r["defense"] == team and r["position"] == "ALL"}
            regular = [r for r in mine if r["season"] == season and r["season_type"] == "REG" and r["fp_dst"] is not None]
            for setting, n in (("all", 99), ("last 5", 5), ("last 3", 3)):
                used = regular[:n]
                assert ranks[setting]["games"] == len(used)
                assert ranks[setting]["fantasy_points"] == scoring.round_half_away(sum(r["fpa_off"] + r["fpa_dst"] for r in used) / len(used), 4)


def test_every_game_of_the_schedule_is_in_team_games_or_upcoming(default, files, lines):
    """A past game without a score and with statistics of one team only is in TeamGames, blank, so that Checks can name it."""
    assert len(default["TeamGames"]) / 2 + len(default["Upcoming"]) == len(files.schedule)
    at = {n: i for i, n in enumerate(files.names)}
    season, week = files.about["data_season"], files.about["data_week"]
    game = next(g for g in files.schedule if (g["season"], g["week"]) == (season, week) and g["gameday"] == files.about["last_gameday"])
    without = files._replace(
        games=[v for v in files.games if (v[at["season"]], v[at["week"]], v[at["team"]]) != (season, week, game["home"])],
        schedule=[{**g, "away_score": None, "home_score": None} if g is game else g for g in files.schedule])
    built = tables.build(without, book.rules_in_use(lines))
    assert len(built["TeamGames"]) / 2 + len(built["Upcoming"]) == len(files.schedule)
    blank = [r for r in as_dicts("TeamGames", built) if r["points_for"] is None and r["season"] == season and r["week"] == week and r["team"] in (game["away"], game["home"])]
    assert len(blank) == 2 and all(r["fp_dst"] is r["result"] is r["fpa_off"] is r["fp_games_ago"] is None for r in blank)


def test_every_table_carries_the_time_of_its_data(default, files, lines):
    """The time is in the rows of the two big files. The test gives every file a time of its own."""
    at = files.names.index("built_no")
    mixed = files._replace(games=[[*v[:at], "20270101000000", *v[at + 1:]] for v in files.games if v[0] >= files.about["data_season"] - 1],
                           schedule=[{**g, "built_no": "20270202000000"} for g in files.schedule])
    built = tables.build(mixed, book.rules_in_use(lines))
    newest = {"player_built_no": "20270101000000", "games_built_no": "20270202000000"}
    assert book.STAMPS.keys() == {t for t in book.LOADED if t != "About"}
    for name, stamps in book.STAMPS.items():
        for column, about in stamps:
            assert {r[column] for r in as_dicts(name, default)} == {files.about[about]}, name
            assert {r[column] for r in as_dicts(name, built)} == {newest[about]}, name


def test_only_about_reads_the_small_file_and_no_query_reads_a_file_it_does_not_need():
    """Every loaded query downloads its files itself, so this is the number of requests of one Refresh All."""
    def files_of(name: str) -> set[str]:
        text = re.sub(r'"(?:[^"]|"")*"', '""', code(name))
        mine = set(re.findall(r'RelativePath = "@FOLDER@([^"]+)"', code(name)))
        return mine.union(*(files_of(n) for n in book.STAGING if n != name and re.search(rf"\b{n}\b", text)))

    asked = {n: files_of(n) for n in book.LOADED}
    players, games = "player_games.csv.gz", "games.csv"
    assert asked == {"About": {"about.csv"}, "PlayerGames": {players}, "PlayerSeasons": {players}, "TeamGames": {players, games},
                     "DefenseRanks": {players}, "Upcoming": {games}}


def test_no_rule_counts_points_or_yards_allowed_that_are_not_known(files, lines):
    at = {n: i for i, n in enumerate(files.names)}
    allowed = [i for n, i in at.items() if "_allowed" in n]
    row = list(next(v for v in files.games if v[at["position"]] == "DST"))
    assert len(allowed) == 5
    rules = [r._replace(points=r.points or 0.5) for r in book.rules_in_use(lines)]     # every rule counts, per point allowed too
    other = [r for r in rules if "_allowed" not in r.statistic]
    for i in allowed:
        row[i] = -1.0
    row[at["dst_pr_yards"]] = -1.0                                                     # a real -1 elsewhere still counts
    one = files._replace(games=[row])
    a, b = tables.games_scored(one, rules)[0], tables.games_scored(one, other)[0]
    assert a["fantasy_points"] == b["fantasy_points"] and a["dst_points_allowed"] is a["dst_yards_allowed"] is None and a["dst_pr_yards"] == -1


# ---------------------------------------------------------------- 2. the rules on My Scoring
def test_my_scoring_has_every_rule_of_the_league_once(config, lines):
    weights = {w.metric: w.weights[matchup.LEAGUE_NAME] for w in config.weights if w.applies_to.upper() in ("", "K", "DST")}
    assert {x.statistic: x.league for x in lines if x.low is None and x.high is None} == weights
    bands = [(b.metric, b.lower, b.upper, b.points) for b in config.bands if b.league == matchup.LEAGUE_NAME]
    assert sorted(map(str, bands)) == sorted(str((x.statistic, x.low, x.high, x.league)) for x in lines if x.low is not None or x.high is not None)
    assert set(weights) <= set(book.LABELS), "a new statistic needs a name in LABELS"
    assert all((x.group == book.NOT_USED) == (x.league == 0) for x in lines if x.low is None and x.high is None)


def test_check_numbers_are_different_and_the_sum_stays_exact(lines):
    numbers = [x.check_no for x in lines]
    assert len(set(numbers)) == len(numbers) and 0 not in numbers
    assert all(sum(abs(weight(n)) for n in numbers) * book.MAX_POINTS * 1_000_000 < 10**15 for weight in tables.CHECK_WEIGHTS), "Excel keeps 15 digits"
    ids = {tables.rules_id(book.rules_in_use(lines, {x.label: x.league + d})) for x in lines for d in (0.01, 0.5, 1, -1)}
    assert len(ids) == 4 * len(lines) and tables.rules_id(book.rules_in_use(lines)) not in ids


def test_two_sets_of_rules_never_share_their_check_numbers(lines):
    league = book.rules_in_use(lines)
    seen = {tables.rules_id(league): ()}
    review = {"Passing touchdown": 5, "Interception thrown": -3, "Receiving touchdown": 5.5, "Receiving first down": 1.5}
    assert tables.rules_id(book.rules_in_use(lines, review)) not in seen     # these two shared one number in the first version
    # The proof for one to four changed rules: every determinant of four weights is a product of differences, and none is 0.
    numbers = [x.check_no for x in lines]
    for four in itertools.islice(itertools.combinations(numbers, 4), 0, None, 397):
        product = 1
        for a, b in itertools.combinations(four, 2):
            product *= b - a
        rows = [[n ** p for n in four] for p in range(4)]
        minor = lambda m: m[0][0] if len(m) == 1 else sum((-1) ** i * m[0][i] * minor([r[:i] + r[i + 1:] for r in m[1:]]) for i in range(len(m)))
        assert minor(rows) == product != 0
    # A search as well: rules changed at random in steps of 0.01, and the usual changes of the usual rules in all combinations.
    rng = random.Random(40)
    cents = [round(r.points * 100) for r in league]
    weights = [[weight(n) for weight in tables.CHECK_WEIGHTS] for n in numbers]
    sums = lambda changes: tuple(sum(d * weights[i][k] for i, d in changes) for k in range(5))
    found = {(0,) * 5: ()}
    for _ in range(300_000):
        changes = tuple((i, d) for i in sorted(rng.sample(range(len(cents)), rng.randint(1, 4))) if (d := rng.randint(-10_000, 10_000) - cents[i]))
        assert found.setdefault(sums(changes), changes) == changes
    usual = [i for i, x in enumerate(lines) if x.league and x.low is None and x.high is None][:23]
    for size in (1, 2, 3, 4):
        for who in itertools.combinations(usual[:12], size):
            for how in itertools.product((-100, -50, 50, 100), repeat=size):
                changes = tuple(zip(who, how))
                assert found.setdefault(sums(changes), changes) == changes
    some = tuple(zip(usual[:4], (50, -100, 25, 1)))                           # the short sums are what rules_id calculates
    changed = tables.rules_id([r._replace(points=(cents[i] + dict(some).get(i, 0)) / 100) for i, r in enumerate(league)])
    assert [int(b) - int(a) for a, b in zip(tables.rules_id(league).split("|"), changed.split("|"))] == [10_000 * s for s in sums(some)]


def test_the_control_number_sees_every_change_of_the_table(lines):
    rows = []
    for group in book.GROUPS:
        mine = [x for x in lines if x.group == group]
        rows += [group, *mine] if mine else []
    good, seen = book.control_number(rows), set()
    for i, x in enumerate(rows):
        seen.add(book.control_number(rows[:i] + rows[i + 1:]))               # a deleted row
        seen.add(book.control_number(rows[:i] + ["new"] + rows[i:]))         # a new row
        if not isinstance(x, str):
            for change in ({"league": x.league + 0.5}, {"league": 0.0 if x.league else 1.0}, {"league": None}, {"low": (x.low or 0) + 1},
                           {"high": (x.high or 0) + 1}, {"low": None if x.low == 0 else 0.0}, {"statistic": "carries_"}, {"counts_for": "QB"}, {"check_no": 77}):
                seen.add(book.control_number(rows[:i] + [x._replace(**change)] + rows[i + 1:]))
    assert good not in seen and len(seen) > 1000


def test_a_league_rule_outside_the_limits_or_for_another_group_is_refused(config):
    def with_weight(**change):
        return dataclasses.replace(config, weights=[dataclasses.replace(config.weights[0], **change), *config.weights[1:]])
    with pytest.raises(ExportError, match="-100 to 100"):
        book.rule_lines(with_weight(weights={matchup.LEAGUE_NAME: 101.0}))
    with pytest.raises(ExportError, match="only all, K or DST"):
        book.rule_lines(with_weight(applies_to="QB"))
    new = book.rule_lines(with_weight(metric="new_statistic", description="Something new"))
    assert ("Other rules", "Something new") in {(x.group, x.label) for x in new}


# ---------------------------------------------------------------- 3. the text of the queries
def code(name: str) -> str:
    return re.sub(r"(?m)^\s*//.*$", "", (QUERIES / f"{name}.m").read_text(encoding="utf-8"))


def test_a_query_reads_a_source_or_uses_other_queries_never_both():
    names = book.STAGING + book.LOADED
    assert {p.stem for p in QUERIES.glob("*.m")} == set(names)
    for n in names:
        text = re.sub(r'"(?:[^"]|"")*"', '""', code(n))
        reads = bool(re.search(r"Web\.Contents|Excel\.CurrentWorkbook", text))
        uses = [m for m in names if m != n and re.search(rf"(?<![\w.\[]){m}(?![\w\]])", text)]
        assert reads != bool(uses), n                                        # Formula.Firewall refuses a query that does both
        assert not (n in book.LOADED and reads)


def test_no_download_can_come_from_an_old_copy_that_excel_kept():
    # TEST5 in the owner's Excel: Power Query answered games.csv from the copy of an earlier test, without the new columns.
    stamp = 'Asked = Text.Start(DateTimeZone.ToText(DateTimeZone.UtcNow(), "yyyyMMddHHmm", "en-US"), 11),'
    for n in ("Games_Raw", "Schedule_Raw", "About_Raw"):
        assert code(n).count("Web.Contents(") == code(n).count("Query = [at = Asked]") == code(n).count(stamp) == 1, n


def test_all_files_have_one_web_address():
    asked = re.findall(r"Web\.Contents\(([^,]+), \[RelativePath = \"@FOLDER@([^\"]+)\"", "".join(code(n) for n in book.STAGING))
    assert sorted(asked) == [("Base", "about.csv"), ("Base", "games.csv"), ("Base", "player_games.csv.gz")]
    texts = [book.query_text(n, book.MAIN_BASE) for n in ("Games_Raw", "Schedule_Raw", "About_Raw")]
    # Excel asks for access to the base: it must be the same for the three files and an address that answers, so the host alone.
    assert all(t.count('Base = "https://raw.githubusercontent.com/"') == 1 and t.count("https://") == 1 and "@" not in t for t in texts)
    folder = "wes-blue/sports-analysis/main/NFL/04-data/workbook/"
    assert [re.findall(r'RelativePath = "([^"]+)"', t) for t in texts] == [[folder + f] for f in ("player_games.csv.gz", "games.csv", "about.csv")]
    assert book.MAIN_BASE == "https://raw.githubusercontent.com/wes-blue/sports-analysis/main/NFL/04-data/workbook/"
    for bad in ('https://x.example/"&', "http://x.example/a/", "https://x.example/a", 'https://x.example/a"/'):
        with pytest.raises(ExportError):
            book.query_text("About_Raw", bad)


@pytest.mark.parametrize("name", ["PlayerGames", "PlayerSeasons", "TeamGames", "Upcoming"])
def test_the_query_names_its_columns_in_the_order_of_the_table(name):
    lists = re.findall(r"\{((?:\s*\"[a-z_0-9]+\",?)+\s*)\}", code(name))
    names = [n for part in lists for n in re.findall(r'"([^"]+)"', part)]
    wanted, found = tables.COLUMNS[name], iter(names if name != "PlayerSeasons" else names[names.index("season"):] + tables.TOTALS + ["rules_id", "built_utc"])
    if name == "PlayerSeasons":
        assert re.search(r'"best_game"\s*\}\s*& Totals\s*& \{"rules_id", "built_utc"\}', code(name))
        wanted = wanted[:11]
    assert all(any(w == f for f in found) for w in wanted)


def test_queries_are_plain_ascii_and_have_balanced_brackets():
    for n in book.STAGING + book.LOADED:
        text = (QUERIES / f"{n}.m").read_text(encoding="utf-8")
        assert text.isascii()
        bare = re.sub(r'"(?:[^"]|"")*"', '""', code(n))
        assert all(bare.count(a) == bare.count(b) for a, b in ("()", "[]", "{}")), n


# ---------------------------------------------------------------- 4. the file
@pytest.fixture(scope="module")
def small(files):
    """The last two seasons of four teams: enough for every formula, and quick."""
    at = {n: i for i, n in enumerate(files.names)}
    season, teams = files.about["data_season"], {"KC", "BUF", "HOU", "PHI"}
    games = [v for v in files.games if v[at["season"]] >= season - 1 and {v[at["team"]], v[at["opponent"]]} & teams]
    schedule = [g for g in files.schedule if g["season"] >= season - 1]
    return files._replace(games=games, schedule=schedule, about={**files.about, "player_rows": len(games), "game_rows": len(schedule)})


@pytest.fixture(scope="module")
def package(small, config, tmp_path_factory):
    path = tmp_path_factory.mktemp("one") / "book.xlsx"
    book.rw.write_package(path, book.build_parts(config, small, with_screens=False))
    return path


def parts_of(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as z:
        return {n: z.read(n) for n in z.namelist()}


def mashup_of(parts: dict[str, bytes]) -> tuple[str, str]:
    """The section text and the metadata of the queries."""
    raw = base64.b64decode(re.search(r">([A-Za-z0-9+/=]+)</DataMashup>", parts["customXml/item1.xml"].decode("utf-16"))[1])
    blocks, at = [], 4
    while at < len(raw):
        size = struct.unpack("<I", raw[at:at + 4])[0]
        blocks.append(raw[at + 4:at + 4 + size])
        at += 4 + size
    size = struct.unpack("<I", blocks[2][4:8])[0]
    return zipfile.ZipFile(io.BytesIO(blocks[0])).read("Formulas/Section1.m").decode("utf-8"), blocks[2][8:8 + size].decode("utf-8-sig")


def test_the_same_input_gives_the_same_bytes(package, small, config, tmp_path):
    book.rw.write_package(tmp_path / "again.xlsx", book.build_parts(config, small, with_screens=False))
    assert (tmp_path / "again.xlsx").read_bytes() == package.read_bytes()


def test_every_part_is_well_formed_listed_and_free_of_personal_data(package):
    parts = parts_of(package)
    listed = {o.get("PartName")[1:] for o in ElementTree.fromstring(parts["[Content_Types].xml"]) if o.get("PartName")}
    for name, data in parts.items():
        ElementTree.fromstring(data)
        text = data.decode("utf-16" if data[:2] == b"\xff\xfe" else "utf-8")
        assert not re.search(r"/home/|/Users/|[A-Z]:\\|[\w.]+@[\w-]+\.\w", text), name
        assert name in listed or name.endswith(".rels") or name in ("[Content_Types].xml", "customXml/item1.xml"), name
    core = parts["docProps/core.xml"].decode()
    assert core.count("NFL-Analysis pipeline") == 2
    section, _ = mashup_of(parts)
    assert not re.search(r"/home/|@BASE@|@FOLDER@", section)


def test_the_queries_and_their_connections(package, small):
    parts = parts_of(package)
    section, metadata = mashup_of(parts)
    assert re.findall(r"(?m)^shared (\w+) = ", section) == book.STAGING + book.LOADED
    entries = {i.findtext(".//ItemPath"): {e.get("Type"): e.get("Value") for e in i.iter("Entry")} for i in ElementTree.fromstring(metadata).iter("Item")}
    entries = {(k or "").removeprefix("Section1/"): v for k, v in entries.items()}
    connections = {c.get("id"): c for c in ElementTree.fromstring(parts["xl/connections.xml"])}
    assert [c.get("name") for c in connections.values()] == ["Query - " + q for q in book.LOADED + book.STAGING]
    assert book.LOADED[0] == "About"
    for c in connections.values():                                           # About first and alone, then the others together
        assert (c.get("background") == "1") == (c.get("name") != "Query - About")
    built = tables.build(small, book.rules_in_use(book.rule_lines(load_config(CONFIG))))
    for q in book.STAGING:
        assert entries[q]["FillObjectType"] == "sConnectionOnly" and entries[q]["FillEnabled"] == "l0"
    for q in book.LOADED:
        assert entries[q]["FillCount"] == f"l{len(built[q])}" and entries[q]["FillTarget"] == "s" + q
        assert entries[q]["FillColumnNames"] == "s" + json.dumps(tables.COLUMNS[q], separators=(",", ":"))


def test_tables_names_and_sheets_fit_together(package):
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.load_workbook(package)
    assert wb.sheetnames == ["My Scoring", "Checks", *book.DATA_TABS]
    for q in book.LOADED:
        ws = wb[q]
        assert not ws.protection.sheet and list(ws.tables) == [q]
        assert ws.tables[q].ref == f"A1:{col_letter(len(tables.COLUMNS[q]))}{max(2, ws.max_row)}"
        assert [c.value for c in ws[1]] == tables.COLUMNS[q]
    ws = wb[tab_names.SCORING]
    first, last = re.fullmatch(r"B(\d+):P(\d+)", ws.tables["tblRules"].ref).groups()
    assert [c.value for c in ws[f"B{first}:P{first}"][0]] == book.RULE_COLUMNS
    assert not [m for m in ws.merged_cells.ranges if m.min_row <= int(last) and m.max_row >= int(first) and m.min_col <= 16], "no merged cell in the table"
    assert all(ws.column_dimensions["J"].hidden for _ in "J")
    for name in ("Rules_Choice", "Rules_Id", "Rules_LeagueId", "Rules_State", "Rules_Line1", "Rules_Line2", "Rules_Applied", "Rules_Intact", "Tables_Old", "Tables_OldNames"):
        assert name in wb.defined_names
    for a in (tab_names.SCORING, tab_names.CHECKS):
        assert all(h.location.split("!")[0].strip("'") in wb.sheetnames for h in wb[a]._hyperlinks), "no link to a tab that is not there"


def test_an_empty_workbook_claims_nothing(config):
    parts = book.build_parts(config, None, with_screens=False)
    assert "up to date\n" not in parts["xl/worksheets/sheet1.xml"] and "<f>" in parts["xl/worksheets/sheet1.xml"]
    for i in (1, 2):
        assert not re.search(r"</f><v>", parts[f"xl/worksheets/sheet{i}.xml"])


# ---------------------------------------------------------------- 5. the formulas, calculated by LibreOffice
def variant(package: Path, out: Path, cells: dict[str, object]) -> Path:
    """The workbook without the stored values of its formulas and with other entries on My Scoring."""
    def put(m, value):
        start = f'<c r="{m[1]}" s="{m[2]}"'
        if value is None:
            return start + "/>"
        return start + (f"><v>{value}</v></c>" if isinstance(value, (int, float)) else f' t="inlineStr"><is><t>{value}</t></is></c>')
    parts = parts_of(package)
    for i in (1, 2):
        name = f"xl/worksheets/sheet{i}.xml"
        text = re.sub(r"(<f>.*?</f>)<v>.*?</v>", r"\1", parts[name].decode(), flags=re.S)
        for ref, value in cells.items() if i == 1 else ():
            text, n = re.subn(rf'<c r="({ref})" s="(\d+)"[^>]*?(?:/>|>.*?</c>)', lambda m: put(m, value), text)
            assert n == 1
        parts[name] = text.encode()
    book.rw.write_package(out, parts)
    return out


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice (soffice) is not installed")
def test_libreoffice_gives_the_stored_values_and_every_message_of_the_bar(package, lines, tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    row = {c.value: c.row for c in openpyxl.load_workbook(package)[tab_names.SCORING]["B"] if c.value}
    own, catch = "My own rules", f"D{row['Catch (reception)']}"
    cases = {"stored": ({}, 4, "The league rules are in use"), "own": ({"B4": own}, 4, "Your own rules are in use"),
             "not chosen": ({catch: 0.5}, 5, "The league rules are in use. Your own numbers are saved but not used: choose My own rules to use them."), "not applied": ({"B4": own, catch: 0.5}, 3, "Scoring changed, not applied yet"),
             "empty": ({catch: None}, 1, "Wrong or empty box: Catch (reception)"), "text": ({"B4": own, catch: "one"}, 1, "Wrong or empty box: Catch (reception)"),
             "too big": ({"B4": own, catch: 100.5}, 1, "Wrong or empty box: Catch (reception)"), "no choice": ({"B4": None}, 1, "Choose League rules"),
             "other capitals": ({"B4": own.lower()}, 4, "Your own rules are in use"),
             "league number": ({"B4": own, catch.replace("D", "E"): 2}, 1, "The league rules on My Scoring were overwritten"),
             "hidden number": ({catch.replace("D", "N"): 5}, 1, "The league rules on My Scoring were overwritten"),
             "formula": ({"B4": own, catch: 0.5, catch.replace("D", "O"): 1}, 1, "The league rules on My Scoring were overwritten")}
    sources = [variant(package, tmp_path / "in" / f"{i}.xlsx", cells) for i, (cells, _, _) in enumerate(cases.values())]
    subprocess.run([shutil.which("soffice"), f"-env:UserInstallation={(tmp_path / 'profile').as_uri()}", "--headless", "--convert-to", "xlsx",
                    "--outdir", str(tmp_path), *map(str, sources)], check=True, capture_output=True, timeout=600)

    def values(path: Path, sheet: str) -> dict[str, object]:
        wb = openpyxl.load_workbook(path, data_only=True)
        return {c.coordinate: c.value for r in wb[sheet].iter_rows() for c in r if c.value not in (None, "")}

    for i, (name, (cells, state, bar)) in enumerate(cases.items()):
        got = values(tmp_path / f"{i}.xlsx", tab_names.SCORING)
        assert (got["K8"], got["B2"][:len(bar)]) == (state, bar), name
        rules = book.rules_in_use(lines, {"Catch (reception)": 0.5} if name == "not applied" else {})
        assert got["K11"] is (name not in ("league number", "hidden number", "formula")), name
        if state != 1:
            assert got["K5"] == tables.rules_id(rules), "the formula and the query give the same check number"
    assert values(tmp_path / "0.xlsx", tab_names.SCORING) == values(package, tab_names.SCORING)
    stored, got = values(package, tab_names.CHECKS), values(tmp_path / "0.xlsx", tab_names.CHECKS)
    old = next(int(k[1:]) for k, v in stored.items() if v == "Latest game in the data")       # depends on today's date
    assert {k: v for k, v in stored.items() if k not in ("B2", f"B{old}")} == {k: v for k, v in got.items() if k not in ("B2", f"B{old}")}


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice (soffice) is not installed")
def test_checks_names_old_tables_and_missing_games(small, config, tmp_path, monkeypatch):
    """The state after a refresh in which only some queries worked, and a past game that has no score and one team's statistics."""
    openpyxl = pytest.importorskip("openpyxl")
    at = {n: i for i, n in enumerate(small.names)}
    season = small.about["data_season"]
    week = max(v[at["week"]] for v in small.games if v[at["season"]] == season)     # the last one that one of the four teams has played
    with_rows = {v[at["team"]] for v in small.games if (v[at["season"]], v[at["week"]]) == (season, week)}
    game = next(g for g in small.schedule if (g["season"], g["week"]) == (season, week) and g["home"] in with_rows and g["home_score"] not in (None, ""))     # played already
    open_game = small._replace(
        games=[v for v in small.games if (v[at["season"]], v[at["week"]], v[at["team"]]) != (season, week, game["home"])],
        schedule=[{**g, "away_score": None, "home_score": None} if g is game else g for g in small.schedule])
    real = tables.build

    def partly_old(files, rules):
        built = real(files, rules)
        week_at = tables.COLUMNS["TeamGames"].index("week")
        built["TeamGames"] = [r for r in built["TeamGames"] if (r[0], r[week_at]) != (season, week)]
        built["PlayerSeasons"] = [[*r[:-1], "20260101000000"] for r in built["PlayerSeasons"]]
        return built

    (tmp_path / "in").mkdir()
    for name, files, build in (("old", small, partly_old), ("open", open_game, real)):
        monkeypatch.setattr(tables, "build", build)
        book.rw.write_package(tmp_path / f"{name}.xlsx", book.build_parts(config, files, with_screens=False))
        variant(tmp_path / f"{name}.xlsx", tmp_path / "in" / f"{name}.xlsx", {})
    subprocess.run([shutil.which("soffice"), f"-env:UserInstallation={(tmp_path / 'profile').as_uri()}", "--headless", "--convert-to", "xlsx", "--outdir", str(tmp_path / "out"),
                    *(str(tmp_path / "in" / f"{n}.xlsx") for n in ("old", "open"))], check=True, capture_output=True, timeout=600)
    look = {}
    for name in ("old", "open"):
        for folder in (tmp_path, tmp_path / "out"):                          # the stored values and the calculated ones
            ws = openpyxl.load_workbook(folder / f"{name}.xlsx", data_only=True)[tab_names.CHECKS]
            rows = {r[2].value: (r[1].value, r[5].value, r[7].value) for r in ws.iter_rows(min_row=5, max_row=17)}
            look[name, folder.name == "out"] = rows
    for calculated in (False, True):
        old, missing = look["old", calculated], look["open", calculated]
        assert old["Tables left over from an earlier refresh"] == ("LOOK", 1, "Old: PlayerSeasons - click Data > Refresh All again.")
        assert old["Games of the schedule found in TeamGames or Upcoming"][0] == "LOOK"
        assert missing["Tables left over from an earlier refresh"][0] == missing["Games of the schedule found in TeamGames or Upcoming"][0] == "OK"
        where = "{} v {}, ".format(*sorted((game['away'], game['home']))) + f"{season} week {week}: "
        assert missing["Past games without a score"][0] == "LOOK" and missing["Past games without a score"][2] == where + "the schedule has no score yet. Refresh again in a day or two."


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice (soffice) is not installed")
def test_the_bar_says_when_a_table_was_not_refreshed(package, small, lines, tmp_path):
    """Every table in turn keeps its old rows: after new data (older time stamp) and after a changed rule (older check numbers)."""
    openpyxl = pytest.importorskip("openpyxl")
    row = {c.value: c.row for c in openpyxl.load_workbook(package)[tab_names.SCORING]["B"] if c.value}
    changed = tables.rules_id(book.rules_in_use(lines, {"Catch (reception)": 0.5}))
    own = {"B4": "My own rules", f"D{row['Catch (reception)']}": 0.5}
    scored = [t for t in book.LOADED if "rules_id" in tables.COLUMNS[t]]
    tabs = ["My Scoring", "Checks", *book.DATA_TABS]

    def first_row(parts, table, column, value):
        name = f"xl/worksheets/sheet{tabs.index(table) + 1}.xml"
        cell = col_letter(tables.COLUMNS[table].index(column) + 1) + "2"
        text, n = re.subn(rf'<c r="{cell}"[^>]*?(?:/>|>.*?</c>)', "" if value is None else f'<c r="{cell}" t="inlineStr"><is><t>{value}</t></is></c>', parts[name].decode(), count=1)
        assert n == 1
        parts[name] = text.encode()

    again, waiting = "Not all tables were refreshed: click Data > Refresh All again", "Scoring changed, not applied yet"
    old = "20260101000000"
    cases = {f"data {t}": ({}, [(t, "built_utc", old)], again, t) for t in book.LOADED if t != "About"}
    cases["data About"] = ({}, [("About", "player_built_no", old), ("About", "games_built_no", old)], again, "About")
    cases["schedule TeamGames"] = ({}, [("TeamGames", "games_built_no", old)], again, "TeamGames")
    cases |= {f"rules {t}": (own, [(x, "rules_id", changed) for x in scored if x != t], again, t) for t in scored}
    cases |= {f"empty {t}": ({}, [(t, "season", None)], again, t) for t in ("PlayerSeasons", "TeamGames", "DefenseRanks")}
    cases["all applied"] = (own, [(x, "rules_id", changed) for x in scored], "Your own rules are in use", "")
    cases["none applied"] = (own, [], waiting, "")
    cases["all others old"] = ({}, [(t, "built_utc", old) for t in book.LOADED if t != "About"], again, " ".join(t for t in book.LOADED if t != "About"))
    cases["one applied, league chosen"] = ({f"D{row['Catch (reception)']}": 0.5}, [("PlayerGames", "rules_id", changed)], again, "PlayerGames")
    (tmp_path / "in").mkdir()
    for i, (cells, edits, _, _) in enumerate(cases.values()):
        parts = parts_of(variant(package, tmp_path / "in" / f"{i}.xlsx", cells))
        for edit in edits:
            first_row(parts, *edit)
        book.rw.write_package(tmp_path / "in" / f"{i}.xlsx", parts)
    subprocess.run([shutil.which("soffice"), f"-env:UserInstallation={(tmp_path / 'profile').as_uri()}", "--headless", "--convert-to", "xlsx", "--outdir", str(tmp_path),
                    *(str(tmp_path / "in" / f"{i}.xlsx") for i in range(len(cases)))], check=True, capture_output=True, timeout=600)
    for i, (name, (_, _, bar, tables_old)) in enumerate(cases.items()):
        wb = openpyxl.load_workbook(tmp_path / f"{i}.xlsx", data_only=True, read_only=True)
        got = {c.coordinate: c.value for r in wb[tab_names.SCORING].iter_rows(max_row=11) for c in r if c.value is not None}
        assert got["B2"].startswith(bar), name
        assert (got["M4"], (got.get("M5") or "").split()) == (len(tables_old.split()), tables_old.split()), name
        assert got["K8"] == (4 if name == "all applied" else 3), name


def test_the_player_file_has_the_newest_season_first(files):
    """DefenseRanks stops reading after two seasons (CONTRACTS.md, player_games.csv.gz: newest first)."""
    seasons = [v[files.names.index("season")] for v in files.games]
    assert seasons == sorted(seasons, reverse=True)
    assert "Table.FirstN(Games_Scored, each [season] >= [data_season] - 1)" in code("DefenseRanks")


def test_the_check_of_the_cells_covers_every_column_that_is_shown():
    named = lambda text, start: re.findall(r'"([^"]+)"', re.search(start + r" = \{(.*?)\}", text, re.S)[1])
    raw, scored = code("Games_Raw"), code("Games_Scored")
    shown = named(scored, "Shown")
    assert shown == named(raw, "WholeColumns") + named(raw, "TextColumns") + named(raw, "NamedColumns")
    used = {c for t in ("PlayerGames", "PlayerSeasons", "DefenseRanks") for c in tables.COLUMNS[t]} & set(shown)
    assert set(tables.TOTALS) | set(tables.MEASURES[1:]) <= used <= set(shown)
