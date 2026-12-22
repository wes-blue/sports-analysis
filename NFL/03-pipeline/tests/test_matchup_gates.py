"""The eight advisory checks of the matchup tables (``checks/matchup_gates.csv``), one damage case per clause.

Every case is a real run on the miniature world. The damage is done between the building of the tables and the
checks, by wrapping ``matchup_gates.evaluate``: a staged file is edited, or the checks' own copy of the schedule.
Files that belong to the main data are put back right after the checks, because damage there would rightly stop the
run at the main gates; damaged matchup tables stay damaged. The run must end with exit 0 either way.

Expected values are worked out by hand from the rules and the data in ``matchup_world``. The world has five published
games (ten team-games):

    P week 1       KC at LV    20-17        C week 2  BUF v MIA  20-20, neutral
    P Super Bowl   LV v KC      3-30        C week 2  KC at LV   statistics, no final score yet
    C week 1       LV at KC    10-24

and three upcoming games: KC at LV (the open week), BUF at KC and MIA at LV (the next week).
"""

from __future__ import annotations

import ast
import re
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import pytest

from matchup_world import (C, MATCHUP_FILES, OPEN_GAME, P, P_SUPER_BOWL, P_WEEK_1, PLACEHOLDER_GAME, QB1, QB2, QB3,
                           STALE_GAME, TIE, WEEK_1, WEEK_3, WEEK_4, MatchupWorld, player, schedule_row)
from miniverse import read_table, rewrite
from nflpipe import derive, gates, matchup_gates
from nflpipe.publish import Stage, season_file

TEAM_GAMES, TEAM_SEASON, TOP, UPCOMING = MATCHUP_FILES
SEASONS = "seasons.csv"
IDS = ["TG-SUM", "TG-MIRROR", "TG-KEY", "TG-JOIN", "TG-ROWS", "TS-AVG", "PV-TOP", "UP-KEY"]
NAMES = ["Team points add up", "Points allowed equal the opponent's points",
         "Two rows per game, as in the schedule, numbered in order", "Every player row belongs to one scheduled game",
         "Every played game has its team games", "Season averages and ranks agree with the games",
         "Top scorers agree with the player rows", "Upcoming games are open games"]
BUCKETS = ["qb", "rb", "wr", "te", "k", "dst", "off", "total"]
NO_LEAGUE = ("not applicable: no active league is named ESPN_League, so the points tables hold only their header")
ERRORS = [KeyError, TypeError, ZeroDivisionError, AttributeError]
SECRET = "/home/someone/04-data/matchup/team_games.csv"      # an exception message that must not be published


# ---- running with damage ---------------------------------------------------------------------

def anchor_date(games) -> str:
    """The latest date among the finished games of the latest week that has one (valid dates only)."""
    final = [g for g in games if str(g["away_score"]) and str(g["home_score"])]
    last = max((int(g["season"]), int(g["week"])) for g in final)
    return max(g["gameday"] for g in final if (int(g["season"]), int(g["week"])) == last)


def assert_publishable(detail: str, project, anchor: str) -> None:
    """9.4 item 8: one line, no path, no anchor date."""
    assert detail and len(detail.splitlines()) == 1 and "\t" not in detail
    assert str(project.root) not in detail and "\\" not in detail
    assert not re.search(r"(^|[\s('\"])/\w|\w+/\w+[/.]|(matchup|checks|scored|player_week|04-data)/", detail), detail
    assert not anchor or anchor not in detail                  # there may be no anchor date at all


def run_damaged(project, monkeypatch, damage: Callable | None = None) -> dict[str, dict[str, str]]:
    """One run with ``damage(context)`` applied just before the checks. Returns the published check rows by id."""
    original, seen = matchup_gates.evaluate, []

    def evaluate(context):
        before = {f: context.stage.path(f).read_bytes() for f in context.stage.files()}
        seen.append(anchor_date(context.games))
        if damage:
            damage(context)
        try:
            return original(context)
        finally:
            for relative, data in before.items():
                if not relative.startswith("matchup/"):
                    context.stage.write(relative, data)

    with monkeypatch.context() as patch:
        patch.setattr(matchup_gates, "evaluate", evaluate)
        assert project.run() == 0, "a finding of an advisory check must never stop the run"
    assert len(seen) == 1, "the run did not reach the checks"
    rows = read_table(project.data / "checks" / "matchup_gates.csv")
    assert [r["gate_id"] for r in rows] == IDS
    assert {r["severity"] for r in rows} == {"advisory"}
    for r in rows:
        assert_publishable(r["detail"], project, seen[0])
    return {r["gate_id"]: r for r in rows}


def outcome(rows, *not_pass) -> dict[str, str]:
    return {gate_id: r["result"] for gate_id, r in rows.items() if r["result"] != "PASS" or gate_id in not_pass}


def problem_items(detail: str) -> list[str]:
    """The items of '<n> problem(s): <first 3, sorted as text> (+<m> more)', after checking that form."""
    match = re.fullmatch(r"([1-9]\d*) problem\(s\): (.+?)(?: \(\+(\d+) more\))?", detail)
    assert match, detail
    items = match[2].split("; ")
    assert items == sorted(items) and len(items) <= 3, detail
    assert int(match[1]) == len(items) + int(match[3] or 0), detail
    assert match[3] is None or (len(items) == 3 and int(match[3]) > 0), detail
    return items


def assert_names(row: dict[str, str], *named: str) -> None:
    """The row is a WARN and one of its items holds every text in ``named``."""
    assert row["result"] == "WARN", row
    items = problem_items(row["detail"])
    assert any(all(text in item for text in named) for item in items), (named, row["detail"])


# ---- kinds of damage -------------------------------------------------------------------------

def both(*steps: Callable) -> Callable:
    def damage(context):
        for step in steps:
            step(context)
    return damage


def change(relative: str, where: dict, values) -> Callable:
    """Change cells of the rows that match ``where``; ``values`` is a dict, or a function of the row that gives one."""
    def damage(context):
        hits = 0

        def edit(header, rows):
            nonlocal hits
            out = []
            for record in rows:
                r = dict(zip(header, record))
                if all(r[c] == str(v) for c, v in where.items()):
                    hits += 1
                    new = {c: str(v) for c, v in (values(r) if callable(values) else values).items()}
                    assert set(new) <= set(header) and any(r[c] != v for c, v in new.items()), "no change"
                    r.update(new)
                out.append([r[c] for c in header])
            return out
        rewrite(context.stage.path(relative), edit)
        assert hits, f"no row of {relative} matches {where}"
    return damage


def rows_of(relative: str, edit: Callable) -> Callable:
    """Replace the row list: ``edit(rows as dicts) -> rows as dicts``."""
    def damage(context):
        def rebuild(header, rows):
            new = edit([dict(zip(header, r)) for r in rows])
            assert new != [dict(zip(header, r)) for r in rows], "the case changes nothing"
            return [[r[c] for c in header] for r in new]
        rewrite(context.stage.path(relative), rebuild)
    return damage


def drop(relative: str, **where) -> Callable:
    return rows_of(relative, lambda rows: [r for r in rows if any(r[c] != str(v) for c, v in where.items())])


def swap_first_two(rows: list) -> list:
    return [rows[1], rows[0], *rows[2:]]


def schedule(game_id: str, **values) -> Callable:
    """Change the checks' copy of one schedule row."""
    def damage(context):
        [game] = [g for g in context.games if g["game_id"] == game_id]
        game.update({k: str(v) for k, v in values.items()})
    return damage


def add_game(*args, **kwargs) -> Callable:
    row = {k: str(v) for k, v in schedule_row(*args, **kwargs).items()}
    return lambda context: context.games.append(row)


def remove_file(relative: str) -> Callable:
    return lambda context: context.stage.path(relative).unlink()


def tg(game_id: str, team: str | None, values) -> Callable:
    """Change a game's row in team_games, or both its rows when ``team`` is None."""
    return change(TEAM_GAMES, {"game_id": game_id} | ({"team": team} if team else {}), values)


def plus(*columns: str, by: float = 1) -> Callable:
    """Values for ``change``: the columns raised by ``by`` (in thousandths, so no binary noise)."""
    return lambda r: {c: f"{round(float(r[c]) * 1000 + by * 1000) / 1000:g}" for c in columns}


def exchanged(b: str) -> Callable:
    """Values for both rows of a game: bucket ``b`` of the two teams exchanged, with every sum and mirror kept."""
    def values(r):
        gain = float(r[f"ffa_{b}"]) - float(r[f"ff_{b}"])
        sums = ("total",) if b == "dst" else ("off", "total")
        return ({f"ff_{b}": r[f"ffa_{b}"], f"ffa_{b}": r[f"ff_{b}"]}
                | plus(*(f"ff_{s}" for s in sums), by=gain)(r) | plus(*(f"ffa_{s}" for s in sums), by=-gain)(r))
    return values


def swapped(r: dict) -> dict:
    """The scores exchanged and the result made to agree."""
    return {"points_for": r["points_against"], "points_against": r["points_for"],
            "result": {"W": "L", "L": "W"}[r["result"]]}


def player_row(season: int, week: int, player_id: str, team: str, kind: str = "player_week") -> dict:
    where = {"season": season, "week": week, "player_id": player_id}
    return where | ({"team": team} if kind == "player_week" else {})


def extra_player_row(context) -> None:
    """QB1 also has a row in week 9 of season C, in which KC has no game."""
    for kind in ("player_week", "scored"):
        rows_of(season_file(kind, C), lambda rows: rows + [
            r | {"week": "9"} for r in rows if r["player_id"] == QB1 and r["week"] == "1"])(context)


def post_player_row(context) -> None:
    for kind in ("player_week", "scored"):
        change(season_file(kind, C), {"player_id": QB1, "week": 1}, {"season_type": "POST"})(context)


# ---- item 1: everything passes ---------------------------------------------------------------

# Counted by hand. In-scope player rows: P has 6 player and 4 D/ST rows, C has 11 and 6 (the cornerback is in no
# bucket). Regular-season teams: 2 in P, 4 in C. Top scorers: KC 2, LV 2, BUF 3, MIA 3, each against one opponent.
PASS_TEXTS = {
    "TG-SUM": "2 season(s): team points equal the sum of the counted player rows",
    "TG-MIRROR": "5 games: points allowed equal the opponent's points",
    "TG-KEY": "5 games with two rows each, as in the schedule; games of 4 teams numbered in order; "
              "1 without a final score yet",
    "TG-JOIN": "27 in-scope player rows, each in one scheduled game with the same opponent",
    "TG-ROWS": "10 team-games, one per team defense row; no half-loaded game",
    "TS-AVG": "6 team-seasons and 2 league rows recomputed from the games",
    "PV-TOP": "10 rows recomputed from the player rows",
    "UP-KEY": "3 games",
}


@pytest.fixture
def world(project, upstream):
    return MatchupWorld(project, upstream).apply()


def test_all_eight_pass_on_the_world(project, world, monkeypatch):
    rows = run_damaged(project, monkeypatch)
    assert outcome(rows) == {}
    assert {gate_id: r["detail"] for gate_id, r in rows.items()} == PASS_TEXTS


def test_pass_texts_without_an_unscored_game_and_with_an_empty_list(project, world, monkeypatch):
    world.off_season().apply()
    rows = run_damaged(project, monkeypatch)
    assert outcome(rows) == {}
    assert rows["TG-KEY"]["detail"] == ("5 games with two rows each, as in the schedule; games of 4 teams numbered "
                                        "in order")
    assert rows["UP-KEY"]["detail"] == "0 games"


# ---- item 2: one damage case per clause ------------------------------------------------------

class Case(NamedTuple):
    name: str
    gate: str
    damage: Callable
    named: tuple[str, ...]            # texts that one problem item must hold together
    others: set[str] | None = set()   # the other checks that must warn too; None where the rules leave it open


ALL_POINTS = [f"{side}_{b}" for side in ("ff", "ffa") for b in BUCKETS]

TG_SUM = [
    # BUF's points change everywhere they are stated, so only the player rows and the averages disagree.
    *(Case(f"season total too {name}", "TG-SUM", both(
        tg(TIE, "BUF", plus("ff_qb", "ff_off", "ff_total", by=by)),
        tg(TIE, "MIA", plus("ffa_qb", "ffa_off", "ffa_total", by=by))), (f"{C} total",), {"TS-AVG"})
      for name, by in (("high", 1), ("low", -1))),
    # Every sum, mirror and season total stays right in these: only the player rows show whose points they are.
    *(Case(f"ff_{b} of the opponent", "TG-SUM", tg(TIE, None, exchanged(b)),
           (f"{TIE} BUF ff_{b} {found}, expected {own}",), {"TS-AVG"})
      for b, found, own in (("qb", "7.48", "12.48"), ("rb", "7.7", "0.00"), ("wr", "0", "17.30"),
                            ("te", "4.6", "0.00"), ("k", "0", "6.00"), ("dst", "18", "22.00"))),
    Case("points in the wrong bucket", "TG-SUM", both(
        tg(TIE, "BUF", lambda r: {"ff_te": r["ff_k"], "ff_k": r["ff_te"]}),
        tg(TIE, "MIA", lambda r: {"ffa_te": r["ffa_k"], "ffa_k": r["ffa_te"]})),
         (f"{TIE} BUF ff_te 6, expected 0.00",), {"TS-AVG"}),
    Case("a thousandth in one bucket", "TG-SUM", both(
        tg(TIE, "BUF", plus("ff_qb", "ff_off", "ff_total", by=0.001)),
        tg(TIE, "MIA", plus("ffa_qb", "ffa_off", "ffa_total", by=0.001))),
         (f"{TIE} BUF ff_qb 12.481, expected 12.48",)),
    *(Case(f"{side}_off, {part}", "TG-SUM", tg(TIE, "BUF", plus(f"{side}_{part}")), (TIE, "BUF", f"{side}_off"),
           {"TG-MIRROR", "TS-AVG"}) for side in ("ff", "ffa") for part in BUCKETS[:5]),
    *(Case(f"{side}_total", "TG-SUM", tg(TIE, "BUF", plus(f"{side}_dst")), (TIE, "BUF", f"{side}_total"),
           {"TG-MIRROR", "TS-AVG"}) for side in ("ff", "ffa")),
    Case("a part is blank", "TG-SUM", tg(TIE, "BUF", {"ff_qb": ""}), (TIE, "BUF", "ff_"),
         {"TG-MIRROR", "TG-KEY", "TS-AVG"}),
    Case("row just over the tolerance", "TG-SUM", tg(TIE, "BUF", plus("ffa_off", "ffa_total", by=0.006)),
         (TIE, "BUF", "ffa_off"), {"TG-MIRROR", "TS-AVG"}),
]
TG_MIRROR = [
    Case("teams not crossed", "TG-MIRROR", tg(TIE, "BUF", {"opponent": "KC"}), (TIE,), {"TG-KEY", "PV-TOP"}),
    Case("points_for", "TG-MIRROR", tg(WEEK_1, "KC", {"points_for": 25}), (WEEK_1, "points_for", "25"), {"TG-KEY"}),
    Case("points_against", "TG-MIRROR", tg(WEEK_1, "KC", {"points_against": 11}), (WEEK_1, "points_against", "11"),
         {"TG-KEY"}),
    Case("W does not face L", "TG-MIRROR", tg(WEEK_1, "LV", {"result": "W"}), (WEEK_1, "result"), {"TG-KEY"}),
    Case("T does not face T", "TG-MIRROR", tg(TIE, "MIA", {"result": "L"}), (TIE, "result"), {"TG-KEY"}),
    Case("blank does not face blank", "TG-MIRROR", tg(OPEN_GAME, "KC", {"result": "W"}), (OPEN_GAME, "result"),
         {"TG-KEY"}),
    *(Case(f"ffa_{b}", "TG-MIRROR", tg(TIE, "MIA", plus(f"ffa_{b}")), (TIE, "MIA", f"ffa_{b}"), {"TG-SUM", "TS-AVG"})
      for b in BUCKETS),
    # BUF has no tight end. The comparison is by text, so 0.0 is not 0; as a number nothing is wrong.
    Case("text, not number", "TG-MIRROR", tg(TIE, "MIA", {"ffa_te": "0.0"}), (TIE, "ffa_te")),
]
TG_KEY = [
    # (a) alone: two rows, both BUF's
    Case("a: same team twice", "TG-KEY", rows_of(TEAM_GAMES, lambda rows: [
        next(q for q in rows if q["game_id"] == TIE and q["team"] == "BUF") if (r["game_id"], r["team"]) == (TIE, "MIA")
        else r for r in rows]), (TIE, "BUF", "more than one"), None),
    Case("b: one row", "TG-KEY", drop(TEAM_GAMES, game_id=TIE, team="MIA"), (TIE, "1 row"),
         {"TG-ROWS", "TS-AVG", "PV-TOP"}),
    Case("b: three rows", "TG-KEY", rows_of(TEAM_GAMES, lambda rows: rows + [
        r | {"team": "NYJ"} for r in rows if r["game_id"] == TIE and r["team"] == "MIA"]), (TIE, "3 row"), None),
    Case("c: season", "TG-KEY", tg(TIE, None, {"season": P}), (TIE, "season", str(P), str(C)), None),
    Case("c: week", "TG-KEY", tg(TIE, None, {"week": 3}), (TIE, "week", "3"), {"TG-SUM", "PV-TOP"}),
    Case("c: game_type", "TG-KEY", tg(P_SUPER_BOWL, None, {"game_type": "CON"}), (P_SUPER_BOWL, "game_type", "CON")),
    Case("c: season_type", "TG-KEY", tg(P_SUPER_BOWL, None, {"season_type": "REG"}), (P_SUPER_BOWL, "season_type"),
         {"TS-AVG"}),
    Case("c: game_date", "TG-KEY", tg(P_WEEK_1, None, {"game_date": f"{P}-09-08"}), (P_WEEK_1, "game_date")),
    Case("c: game_date blank", "TG-KEY", tg(P_WEEK_1, None, {"game_date": ""}), (P_WEEK_1, "game_date")),
    Case("c: opponent", "TG-KEY", tg(TIE, "BUF", {"opponent": "NYJ"}), (TIE, "BUF", "opponent", "NYJ"),
         {"TG-MIRROR", "PV-TOP"}),
    Case("c: team", "TG-KEY", tg(TIE, "MIA", {"team": "NYJ"}), (TIE, "NYJ"),
         {"TG-SUM", "TG-MIRROR", "TS-AVG", "PV-TOP"}),
    Case("c: team, in both rows", "TG-KEY",
         tg(TIE, None, lambda r: {c: "NYJ" for c in ("team", "opponent") if r[c] == "MIA"}), (TIE, "NYJ"),
         {"TG-SUM", "TS-AVG", "PV-TOP"}),
    Case("c: venue, home and away swapped", "TG-KEY",
         tg(WEEK_1, None, lambda r: {"venue": {"Home": "Away", "Away": "Home"}[r["venue"]]}), (WEEK_1, "KC", "venue")),
    Case("c: venue, neutral lost", "TG-KEY",
         tg(TIE, None, lambda r: {"venue": "Home" if r["team"] == "MIA" else "Away"}),
         (TIE, "venue", "Neutral")),
    Case("c: points_for", "TG-KEY", tg(WEEK_1, "KC", {"points_for": 25}), (WEEK_1, "KC", "points_for", "25", "24"),
         {"TG-MIRROR"}),
    Case("c: points_against", "TG-KEY", tg(WEEK_1, "KC", {"points_against": 11}),
         (WEEK_1, "KC", "points_against", "11", "10"), {"TG-MIRROR"}),
    Case("c: scores swapped in both rows", "TG-KEY", tg(WEEK_1, None, swapped), (WEEK_1, "KC", "points_")),
    Case("c: game not in the schedule", "TG-KEY", tg(TIE, None, {"game_id": f"{C}_02_XXX_YYY"}),
         (f"{C}_02_XXX_YYY", "schedule"), {"TG-ROWS"}),
    Case("d: result", "TG-KEY", tg(WEEK_1, None, lambda r: {"result": {"W": "L", "L": "W"}[r["result"]]}),
         (WEEK_1, "KC", "result")),
    Case("d: result without scores", "TG-KEY", tg(OPEN_GAME, None, {"result": "T"}), (OPEN_GAME, "KC", "result")),
    Case("d: result missing", "TG-KEY", tg(TIE, None, {"result": ""}), (TIE, "BUF", "result")),
    Case("d: one score blank", "TG-KEY", both(tg(P_WEEK_1, "KC", {"points_for": "", "result": ""}),
                                              tg(P_WEEK_1, "LV", {"points_against": "", "result": ""})),
         (P_WEEK_1, "KC", "score")),
    *(Case(f"e: {c} blank", "TG-KEY", tg(TIE, "BUF", {c: ""}), (TIE, "BUF", c, "blank"), None) for c in ALL_POINTS),
    *(Case(f"f: location {name}", "TG-KEY", schedule(WEEK_1, location=value), (WEEK_1, "location", named))
      for name, value, named in (("odd", "Dome", "Dome"), ("in small letters", "home", "home"), ("blank", "", ""),
                                 ("on two lines", "Ho\nme", "Ho me"))),
    # The table is blank, as the rules ask for an invalid date, so only the schedule is at fault.
    *(Case(f"f: date {name}", "TG-KEY", both(schedule(WEEK_1, gameday=value), tg(WEEK_1, None, {"game_date": ""})),
           (f"{WEEK_1} (date {value or 'blank'} is not valid)",))
      for name, value in (("blank", ""), ("not a date", "TBD"), ("not in the calendar", f"{C}-02-30"),
                          ("other form", f"{C}0910"), ("year before", f"{C - 1}-09-10"),
                          ("two years on", f"{C + 2}-09-10"))),
    Case("g: team_game_no", "TG-KEY", tg(WEEK_1, "KC", {"team_game_no": 4}), (WEEK_1, "KC", "team_game_no", "4", "3")),
    Case("g: team_game_no shifted", "TG-KEY", change(TEAM_GAMES, {"team": "LV"}, plus("team_game_no")),
         (P_WEEK_1, "LV", "team_game_no", "2", "1")),
    Case("h: season_game_no", "TG-KEY", tg(P_SUPER_BOWL, "LV", {"season_game_no": 1}),
         (P_SUPER_BOWL, "LV", "season_game_no", "1", "2")),
]
TG_JOIN = [
    Case("no game that week", "TG-JOIN", extra_player_row, (str(C), "9", "KC", QB1)),
    # KC would play twice in week 1. The second game has statistics for KC, so TG-ROWS misses it too.
    Case("two games that week", "TG-JOIN",
         add_game(f"{C}_01_KC_DEN", C, "REG", 1, "KC", "DEN", f"{C}-09-11", away_score=7, home_score=3),
         (str(C), "1", "KC", QB1), {"TG-ROWS"}),
    Case("opponent", "TG-JOIN", change(season_file("player_week", C), {"player_id": QB1, "week": 1},
                                       {"opponent_team": "DEN"}), (str(C), "1", "KC", QB1, "opponent", "DEN", "LV")),
    Case("team defense row", "TG-JOIN", change(season_file("player_week", C), {"player_id": "DST_KC", "week": 1},
                                               {"opponent_team": "DEN"}), (str(C), "DST_KC", "DEN")),
    Case("season type", "TG-JOIN", post_player_row, (str(C), "1", "KC", QB1, "POST", "REG")),
]
TG_ROWS = [
    Case("a: season count", "TG-ROWS", change(SEASONS, {"season": C}, plus("dst_rows")), (str(C), "6", "7")),
    # Both rows are gone and the season count is made to agree, so only clause b can see it.
    Case("b: played game left out", "TG-ROWS", both(drop(TEAM_GAMES, game_id=TIE),
                                                    change(SEASONS, {"season": C}, plus("dst_rows", by=-2))),
         (f"{TIE} (2 of 2 teams loaded)",), {"TS-AVG", "PV-TOP"}),
    # The game is published although MIA has only its team defense row; the season count agrees.
    Case("c: published game that is half loaded", "TG-ROWS", rows_of(season_file("player_week", C), lambda rows: [
        r for r in rows if r["team"] != "MIA" or r["position"] == "DST"]), (f"{TIE} (1 of 2 teams loaded)",),
         {"TG-SUM", "PV-TOP"}),
]


def ts(season: int, team: str, values) -> Callable:
    return change(TEAM_SEASON, {"season": season, "team": team}, values)


TS_AVG = [
    Case("team row missing", "TS-AVG", drop(TEAM_SEASON, season=C, team="MIA"), (str(C), "MIA")),
    Case("league row missing", "TS-AVG", drop(TEAM_SEASON, season=P, team="LEAGUE"), (str(P), "LEAGUE")),
    Case("row too many", "TS-AVG", rows_of(TEAM_SEASON, lambda rows: [
        *rows, next(r for r in rows if r["team"] == "BUF") | {"season": str(P)}]), (str(P), "BUF")),
    Case("row twice", "TS-AVG", rows_of(TEAM_SEASON, lambda rows: [rows[0], *rows]), (str(P), "KC", "more than one")),
    Case("games", "TS-AVG", ts(C, "KC", {"games": 3}), (str(C), "KC", "games", "3", "2")),
    Case("league games", "TS-AVG", ts(C, "LEAGUE", {"games": 4}), (str(C), "LEAGUE", "games", "4", "6")),
    *(Case(f"{side}_{b}_avg", "TS-AVG", ts(C, "KC", plus(f"{side}_{b}_avg", by=0.01)),
           (str(C), b.upper(), "KC", "average"))
      for b in BUCKETS for side in ("ff", "ffa")),
    *(Case(f"{side}_{b}_rank", "TS-AVG", ts(C, "KC", {f"{side}_{b}_rank": 9}), (str(C), b.upper(), "KC", "rank 9"))
      for b in BUCKETS for side in ("ff", "ffa")),
    Case("league average", "TS-AVG", ts(C, "LEAGUE", plus("ff_qb_avg", by=0.01)), (str(C), "QB", "LEAGUE")),
    Case("league ranked", "TS-AVG", ts(C, "LEAGUE", {"ffa_dst_rank": 1}), (str(C), "DST", "LEAGUE", "rank 1")),
    Case("team not ranked", "TS-AVG", ts(C, "BUF", {"ff_wr_rank": ""}), (str(C), "WR", "BUF", "rank")),
    # Only BUF has a kicker in season C: the other three share rank 2.
    Case("tie not shared", "TS-AVG", ts(C, "LV", {"ff_k_rank": 3}), (f"{C} K LV rank 3, expected 2",)),
]


def top(team: str, position: str, values) -> Callable:
    return change(TOP, {"team": team, "position_group": position}, values)


PV_TOP = [
    Case("row missing", "PV-TOP", drop(TOP, key="KC|LV|WR|1"), ("KC LV WR 1",)),
    Case("row too many", "PV-TOP", rows_of(TOP, lambda rows: rows + [
        rows[-1] | {"rank": "2", "key": rows[-1]["key"][:-1] + "2"}]), ("MIA BUF TE 2",)),
    Case("row twice", "PV-TOP", rows_of(TOP, lambda rows: [rows[0], *rows]), ("BUF MIA K 1", "more than one")),
    Case("order", "PV-TOP", rows_of(TOP, swap_first_two), ("BUF MIA", "order")),
    Case("rank", "PV-TOP", top("BUF", "QB", {"rank": 2, "key": "BUF|MIA|QB|2"}), ("BUF MIA QB 2",)),
    Case("player_id", "PV-TOP", top("BUF", "QB", {"player_id": QB3}), ("BUF MIA QB 1", "player_id", QB3, QB2)),
    Case("player_display_name", "PV-TOP", top("BUF", "WR", {"player_display_name": "N. Obody"}),
         ("BUF MIA WR 1", "player_display_name", "N. Obody", "W. Ing")),
    # QB1 played LV four times for KC; WR1 in two of the four games.
    Case("games", "PV-TOP", top("KC", "WR", {"games": 3}), ("KC LV WR 1", "games", "3", "2")),
    Case("games above the meetings", "PV-TOP", top("KC", "QB", {"games": 5}), ("KC LV QB 1", "games 5", "met 4")),
    Case("ff_sum", "PV-TOP", top("MIA", "TE", plus("ff_sum", by=0.01)), ("MIA BUF TE 1", "ff_sum")),
    Case("ff_avg", "PV-TOP", top("MIA", "TE", plus("ff_avg", by=0.01)), ("MIA BUF TE 1", "ff_avg")),
    Case("key", "PV-TOP", top("KC", "QB", {"key": "KC | LV | QB | 1"}), ("KC LV QB 1", "key", "KC|LV|QB|1")),
]


def up(game_id: str, values) -> Callable:
    return change(UPCOMING, {"game_id": game_id}, values)


BUF_KC, MIA_LV = WEEK_3               # 16:25 and 13:00 on the same day, so the list ends with BUF at KC
WEEK_4_ROW = {"week": "4", "game_id": WEEK_4[1], "game_date": f"{C}-10-01", "game_time": "13:00", "away": "LV",
              "home": "BUF", "label": "LV at BUF"}

UP_KEY = [
    Case("a: listed twice", "UP-KEY", rows_of(UPCOMING, lambda rows: rows + [rows[-1]]), (BUF_KC, "more than once")),
    Case("b: label used twice", "UP-KEY", up(BUF_KC, {"label": "MIA at LV"}), ("label MIA at LV", "more than once")),
    Case("c: three weeks", "UP-KEY", rows_of(UPCOMING, lambda rows: rows + [rows[-1] | WEEK_4_ROW]), ("3", "weeks")),
    Case("d: not in the schedule", "UP-KEY", up(BUF_KC, {"game_id": f"{C}_03_XXX_YYY"}),
         (f"{C}_03_XXX_YYY", "schedule")),
    Case("d: has a final score", "UP-KEY", schedule(OPEN_GAME, away_score=21, home_score=14),
         (OPEN_GAME, "final score"), {"TG-KEY"}),
    Case("e: away is no franchise", "UP-KEY", up(BUF_KC, {"away": "WSH"}), (BUF_KC, "unknown team WSH")),
    Case("e: home is no franchise", "UP-KEY", up(BUF_KC, {"home": "OAK"}), (BUF_KC, "unknown team OAK")),
    Case("e: a team against itself", "UP-KEY", up(BUF_KC, {"away": "KC"}), (BUF_KC, "itself")),
    *(Case(f"f: {column}", "UP-KEY", up(BUF_KC, {column: value}), (BUF_KC, column, str(value)))
      for column, value in (("season", C + 1), ("week", 2), ("season_type", "POST"), ("game_type", "WC"),
                            ("game_date", f"{C}-09-25"), ("game_time", "20:15"), ("away", "MIA"), ("home", "LV"),
                            ("neutral", 1), ("label", "BUF v KC (neutral)"))),
    Case("f: date lost", "UP-KEY", up(BUF_KC, {"game_date": ""}), (BUF_KC, "game_date")),
    Case("f: label with a week it does not need", "UP-KEY", up(BUF_KC, {"label": "BUF at KC (week 3)"}),
         (BUF_KC, "label", "week 3")),
    Case("g: date not valid", "UP-KEY", both(schedule(BUF_KC, gameday="TBD"), up(BUF_KC, {"game_date": ""})),
         (f"{BUF_KC} (date TBD is not valid)",)),
    Case("h: order", "UP-KEY", rows_of(UPCOMING, swap_first_two), (OPEN_GAME, "order")),
    # Without a date the game belongs at the end, not first.
    Case("h: blank date first", "UP-KEY", both(schedule(BUF_KC, gameday=""), up(BUF_KC, {"game_date": ""}),
                                               rows_of(UPCOMING, lambda rows: [rows[-1], *rows[:-1]])),
         (OPEN_GAME, "order")),
    Case("i: game missing", "UP-KEY", drop(UPCOMING, game_id=MIA_LV), (MIA_LV,)),
    Case("i: open game not in the open weeks", "UP-KEY",
         rows_of(UPCOMING, lambda rows: rows[1:] + [rows[-1] | WEEK_4_ROW]), (WEEK_4[1],)),
    Case("i: empty list", "UP-KEY", rows_of(UPCOMING, lambda rows: []), (OPEN_GAME,)),
    Case("j: unknown regular-season team", "UP-KEY",
         add_game(f"{C}_03_WSH_MIN", C, "REG", 3, "WSH", "MIN", f"{C}-09-24"),
         (f"{C}_03_WSH_MIN (unknown team WSH)",)),
]
CASES = TG_SUM + TG_MIRROR + TG_KEY + TG_JOIN + TG_ROWS + TS_AVG + PV_TOP + UP_KEY


@pytest.mark.parametrize("case", CASES, ids=[f"{c.gate} {c.name}" for c in CASES])
def test_damage_gives_a_warning_that_names_it(project, world, monkeypatch, case):
    rows = run_damaged(project, monkeypatch, case.damage)
    assert_names(rows[case.gate], *case.named)
    assert "FAIL" not in outcome(rows).values()
    if case.others is not None:
        assert set(outcome(rows)) == {case.gate} | case.others


def test_problem_text_counts_all_and_shows_the_first_three(project, world, monkeypatch):
    rows = run_damaged(project, monkeypatch, change(TEAM_GAMES, {"season": C}, {"season_game_no": 7}))
    detail = rows["TG-KEY"]["detail"]                         # six rows of season C
    assert detail.startswith("6 problem(s): ") and detail.endswith(" (+3 more)")
    assert [item.split()[0] for item in problem_items(detail)] == [WEEK_1, WEEK_1, TIE]


def test_a_problem_item_is_cut_at_200_characters(project, world, monkeypatch):
    """Ids come from upstream unchecked. The cut comes after counting, so items that then look alike still count."""
    ids = [f"{'x' * 300}{n}" for n in range(4)]
    rows = run_damaged(project, monkeypatch, rows_of(UPCOMING, lambda rows: rows + [
        rows[-1] | {"game_id": i, "label": i, "week": "3"} for i in ids]))
    assert rows["UP-KEY"]["detail"] == f"8 problem(s): {'; '.join(['x' * 200 + '...'] * 3)} (+5 more)"


def test_a_blank_cell_is_one_item_and_hides_no_other(project, world, monkeypatch):
    """TG-KEY reports a blank cell as such; in TG-SUM it is only not a number, never also a wrong value."""
    rows = run_damaged(project, monkeypatch, tg(TIE, "BUF", {"ff_qb": ""}))
    assert rows["TG-KEY"]["detail"] == f"1 problem(s): {TIE} BUF (ff_qb is blank)"
    assert rows["TG-SUM"]["detail"] == f"1 problem(s): {TIE} BUF (ff_qb is not a number)"

    rows = run_damaged(project, monkeypatch, tg(TIE, "BUF", {"ff_qb": "", "ff_dst": "23"}))
    assert problem_items(rows["TG-SUM"]["detail"]) == [f"{TIE} BUF (ff_qb is not a number)",
                                                       f"{TIE} BUF ff_dst 23, expected 22.00"]


# ---- what must not warn ----------------------------------------------------------------------

def test_points_within_the_tolerance_pass_the_sum(project, world, monkeypatch):
    rows = run_damaged(project, monkeypatch, tg(TIE, "BUF", plus("ff_total", "ffa_total", by=0.004)))
    assert rows["TG-SUM"]["result"] == "PASS" and rows["TG-MIRROR"]["result"] == "WARN"


def test_tied_averages_share_the_lower_rank_and_pass(project, world, monkeypatch):
    """BUF and MIA kick two field goals each, KC and LV none: ranks 1, 1, 3, 3."""
    world.players[C].append(player("00-0000025", 2, "MIA", "BUF", fg_made=2, name="T. Oe", position="K",
                                   position_group="SPEC"))
    world.apply()
    rows = run_damaged(project, monkeypatch)
    ranks = {r["team"]: r["ff_k_rank"] for r in read_table(project.data / TEAM_SEASON) if r["season"] == str(C)}
    assert ranks == {"BUF": "1", "MIA": "1", "KC": "3", "LV": "3", "LEAGUE": ""}
    assert outcome(rows) == {}
    rows = run_damaged(project, monkeypatch, ts(C, "KC", {"ff_k_rank": 2}))      # 1, 1, 2 is not the rule
    assert_names(rows["TS-AVG"], f"{C} K KC rank 2, expected 3")


def test_top_scorers_beyond_five_and_equal_totals_pass(project, world, monkeypatch):
    """Seven BUF backs with equal points: the first five ids are kept, in text order."""
    ids = [f"00-000003{n}" for n in range(7)]
    world.players[C] += [player(pid, 2, "BUF", "MIA", rushing_yards=50, name=f"B. Ack{pid[-1]}", position="RB",
                                position_group="RB") for pid in reversed(ids)]
    world.apply()
    rows = run_damaged(project, monkeypatch)
    assert outcome(rows) == {}
    listed = [r["player_id"] for r in read_table(project.data / TOP) if r["key"].startswith("BUF|MIA|RB|")]
    assert listed == ids[:5]


def test_ranking_goes_by_points_and_the_name_is_the_latest(project, world, monkeypatch):
    """A second BUF quarterback has the lower id and fewer points. KC's quarterback has a new name in his last game."""
    world.players[C].append(player("00-0000000", 2, "BUF", "MIA", passing_yards=25, name="B. Ackup", position="QB",
                                   position_group="QB"))
    next(r for r in world.players[C] if (r["pid"], r["week"]) == (QB1, 2))["name"] = "New Name"
    world.apply()
    rows = run_damaged(project, monkeypatch)
    listed = [(r["player_id"], r["player_display_name"]) for r in read_table(project.data / TOP)
              if r["position_group"] == "QB" and r["team"] in ("BUF", "KC")]
    assert listed == [(QB2, "B. Uffalo"), ("00-0000000", "B. Ackup"), (QB1, "New Name")]
    assert outcome(rows) == {}


def test_a_moved_game_is_numbered_by_date_and_passes(project, world, monkeypatch):
    """Week 1 is played after week 2. The last scored week is still week 2, dated 17 September, so an unscored week-1
    game of that day is not stale, although another week-1 game has a score of the 25th."""
    world.add_stale_game()
    world.game(STALE_GAME)["gameday"] = f"{C}-09-17"
    world.game(WEEK_1)["gameday"] = f"{C}-09-25"
    world.apply()
    rows = run_damaged(project, monkeypatch)
    numbers = {r["game_id"]: r["season_game_no"] for r in read_table(project.data / TEAM_GAMES)
               if r["season"] == str(C) and r["team"] == "KC"}
    assert numbers == {OPEN_GAME: "1", WEEK_1: "2"}
    assert STALE_GAME in {r["game_id"] for r in read_table(project.data / UPCOMING)}
    assert outcome(rows) == {}


def test_odd_location_of_a_game_that_is_not_published_passes(project, world, monkeypatch):
    rows = run_damaged(project, monkeypatch, schedule(BUF_KC, location="Dome"))
    assert outcome(rows) == {}                                # neutral stays 0 and the label stays "at"


def test_upcoming_game_without_a_date_passes(project, world, monkeypatch):
    world.game(MIA_LV)["gameday"] = ""
    world.apply()
    rows = run_damaged(project, monkeypatch)
    assert [r["game_id"] for r in read_table(project.data / UPCOMING)] == [OPEN_GAME, BUF_KC, MIA_LV]
    assert outcome(rows) == {}


def test_upcoming_game_with_an_invalid_date_is_reported_on_a_normal_run(project, world, monkeypatch):
    world.game(MIA_LV)["gameday"] = "TBD"
    world.apply()
    rows = run_damaged(project, monkeypatch)
    assert outcome(rows) == {"UP-KEY": "WARN"}
    assert_names(rows["UP-KEY"], MIA_LV, "date", "TBD")


def test_same_pairing_in_two_listed_weeks_gets_the_week_in_its_label(project, world, monkeypatch):
    world.game(BUF_KC).update(away_team="KC", home_team="OAK")
    world.game(MIA_LV).update(away_team="MIA", home_team="BUF")
    world.apply()
    rows = run_damaged(project, monkeypatch)
    assert {r["label"] for r in read_table(project.data / UPCOMING)} == {
        "KC at LV (week 2)", "KC at LV (week 3)", "MIA at BUF"}
    assert outcome(rows) == {}


@pytest.mark.parametrize("game_type, expected", [("WC", {}), ("REG", {"UP-KEY": "WARN"})])
def test_placeholder_team_is_normal_only_in_the_playoffs(project, world, monkeypatch, game_type, expected):
    world.add_placeholder(game_type).apply()
    rows = run_damaged(project, monkeypatch)
    assert outcome(rows) == expected
    if expected:
        assert rows["UP-KEY"]["detail"] == f"1 problem(s): {PLACEHOLDER_GAME} (unknown team TBD)"


def test_stale_games_are_neither_expected_nor_reported(project, world, monkeypatch):
    world.add_stale_game()
    world.games.append(schedule_row(f"{C}_01_WSH_DEN", C, "REG", 1, "WSH", "DEN", f"{C}-09-10"))
    world.apply()
    rows = run_damaged(project, monkeypatch)
    assert outcome(rows) == {}


def test_the_anchor_date_is_the_latest_of_its_week(project, world, monkeypatch):
    """Week 2 has final scores on the 17th and the 18th, so a week-1 game of the 17th is stale."""
    world.finish(OPEN_GAME, 21, 14).add_stale_game()
    world.game(STALE_GAME)["gameday"] = f"{C}-09-17"
    world.apply()
    rows = run_damaged(project, monkeypatch)
    assert STALE_GAME not in {r["game_id"] for r in read_table(project.data / UPCOMING)}
    assert outcome(rows) == {}


def test_without_an_anchor_date_an_undated_earlier_game_is_stale(project, world, monkeypatch):
    """The tie is the only final game of the last scored week. Its blank date is TG-KEY's to report."""
    world.add_stale_game()
    world.game(STALE_GAME)["gameday"] = world.game(TIE)["gameday"] = ""
    world.apply()
    rows = run_damaged(project, monkeypatch)
    assert STALE_GAME not in {r["game_id"] for r in read_table(project.data / UPCOMING)}
    assert outcome(rows) == {"TG-KEY": "WARN"}


def test_an_unscored_game_of_the_last_scored_week_is_never_stale(project, world, monkeypatch):
    world.game(OPEN_GAME)["gameday"] = f"{C}-09-16"           # a day before the tie
    world.apply()
    rows = run_damaged(project, monkeypatch)
    assert OPEN_GAME in {r["game_id"] for r in read_table(project.data / UPCOMING)}
    assert outcome(rows) == {}


def test_an_unknown_game_type_is_ignored(project, world, monkeypatch):
    world.games.append(schedule_row(f"{C}_03_NYJ_NE", C, "PRE", 3, "NYJ", "NE", f"{C}-09-24"))
    world.apply()
    assert outcome(run_damaged(project, monkeypatch)) == {}


@pytest.mark.parametrize("side", ["away_score", "home_score"])
def test_one_score_of_two_is_no_final_score(project, world, monkeypatch, side):
    assert outcome(run_damaged(project, monkeypatch, schedule(BUF_KC, **{side: 3}))) == {}


@pytest.mark.parametrize("day", ["17", "20"], ids=["on the anchor date", "after it"])
def test_postponed_game_that_is_not_stale_is_expected_in_the_list(project, world, monkeypatch, day):
    """A week-1 game moved to the last scored date (17) or later: it is the open week, and week 2 is the next."""
    world.add_stale_game()
    world.game(STALE_GAME)["gameday"] = f"{C}-09-{day}"
    world.apply()
    rows = run_damaged(project, monkeypatch)
    assert {r["game_id"] for r in read_table(project.data / UPCOMING)} == {STALE_GAME, OPEN_GAME}
    assert outcome(rows) == {}
    rows = run_damaged(project, monkeypatch, drop(UPCOMING, game_id=STALE_GAME))
    assert_names(rows["UP-KEY"], STALE_GAME)


def test_a_stale_game_in_the_list_is_reported(project, world, monkeypatch):
    world.add_stale_game().apply()
    row = dict(season=str(C), week="1", season_type="REG", game_type="REG", game_id=STALE_GAME,
               game_date=f"{C}-09-10", game_time="13:00", away="BUF", home="MIA", neutral="0", label="BUF at MIA")
    rows = run_damaged(project, monkeypatch, rows_of(UPCOMING, lambda rows: [row] + rows))
    assert outcome(rows) == {"UP-KEY": "WARN"}
    assert_names(rows["UP-KEY"], STALE_GAME)


# ---- item 3: half-loaded games ---------------------------------------------------------------

@pytest.mark.parametrize("form, loaded, counts_agree", [("one_team", 1, False), ("no_players", 0, False),
                                                        ("no_defense", 0, True)])
def test_half_loaded_game_warns_once_on_tg_rows_only(project, world, monkeypatch, form, loaded, counts_agree):
    world.half_load(form).apply()
    rows = run_damaged(project, monkeypatch)
    assert outcome(rows) == {"TG-ROWS": "WARN"}
    items = problem_items(rows["TG-ROWS"]["detail"])
    assert f"{TIE} ({loaded} of 2 teams loaded)" in items
    # Season C keeps 4 team-games. D/ST rows: 5 when one team is missing, 6 when both are there, 4 when both are gone.
    others = [item for item in items if TIE not in item]
    if counts_agree:
        assert others == []
    else:
        [season] = others
        assert str(C) in season and "4" in season and {"one_team": "5", "no_players": "6"}[form] in season
    assert TIE not in {r["game_id"] for r in read_table(project.data / TEAM_GAMES)}


# ---- item 4: the league is not active --------------------------------------------------------

def test_without_the_league_seven_checks_do_not_apply(project, upstream, monkeypatch):
    MatchupWorld(project, upstream, league=False).apply()
    rows = run_damaged(project, monkeypatch)
    assert outcome(rows) == dict.fromkeys(IDS[:7], "WARN")
    assert {rows[gate_id]["detail"] for gate_id in IDS[:7]} == {NO_LEAGUE}
    assert rows["UP-KEY"]["detail"] == "3 games"


def test_without_the_league_upcoming_is_really_checked(project, upstream, monkeypatch):
    MatchupWorld(project, upstream, league=False).apply()
    rows = run_damaged(project, monkeypatch, drop(UPCOMING, game_id=MIA_LV))
    assert_names(rows["UP-KEY"], MIA_LV)
    assert {rows[gate_id]["detail"] for gate_id in IDS[:7]} == {NO_LEAGUE}


# ---- item 5: errors --------------------------------------------------------------------------

def raising(error: type[Exception]) -> Callable:
    def fail(*args, **kwargs):
        raise error(SECRET)
    return fail


def assert_only_these_failed(rows, failed: list[str], error: str) -> None:
    assert outcome(rows) == dict.fromkeys(failed, "FAIL")
    assert {rows[gate_id]["detail"] for gate_id in failed} == {f"could not run this check: {error}"}


@pytest.mark.parametrize("error", ERRORS)
@pytest.mark.parametrize("gate_id", IDS)
def test_an_error_in_one_check_fails_that_check_only(project, world, monkeypatch, gate_id, error):
    monkeypatch.setitem(matchup_gates.CHECKS, gate_id, raising(error))
    assert_only_these_failed(run_damaged(project, monkeypatch), [gate_id], error.__name__)


def test_an_error_from_a_damaged_file_fails_the_check_that_reads_it(project, world, monkeypatch):
    def rename(context):
        path = context.stage.path(SEASONS)
        path.write_bytes(path.read_bytes().replace(b"dst_rows", b"other", 1))
    assert_only_these_failed(run_damaged(project, monkeypatch, rename), ["TG-ROWS"], "KeyError")


def no_schedule(context) -> None:
    context.games = None


@pytest.mark.parametrize("damage, failed, error", [
    (no_schedule, ["TG-KEY", "TG-JOIN", "TG-ROWS", "UP-KEY"], "TypeError"),
    (remove_file(season_file("scored", P)), ["TG-SUM", "TG-JOIN", "TG-ROWS", "PV-TOP"], "FileNotFoundError"),
    (remove_file(TEAM_GAMES), [g for g in IDS if g not in ("TG-JOIN", "UP-KEY")], "FileNotFoundError"),
], ids=["schedule", "season files", "team_games"])
def test_a_shared_input_that_cannot_be_loaded_fails_the_checks_that_need_it(project, world, monkeypatch, damage,
                                                                            failed, error):
    assert_only_these_failed(run_damaged(project, monkeypatch, damage), failed, error)


@pytest.mark.parametrize("error", ERRORS)
def test_an_error_in_evaluate_keeps_the_new_tables_and_the_main_data(project, world, monkeypatch, error):
    monkeypatch.setattr(matchup_gates, "evaluate", raising(error))
    assert project.run() == 0
    rows = {r["gate_id"]: r for r in read_table(project.data / "checks" / "matchup_gates.csv")}
    assert list(rows) == IDS
    assert_only_these_failed(rows, IDS, error.__name__)
    assert [len(read_table(project.data / f)) for f in MATCHUP_FILES] == [10, 8, 10, 3]
    for season in (P, C):
        assert read_table(project.data / season_file("scored", season))
    note = read_table(project.data / "run_log.csv")[-1]
    assert any("matchup tables: " + ", ".join(f"{g} FAIL" for g in IDS) in v for v in note.values())
    assert project.check() == 0


# ---- items 6 and 7: the table of checks ------------------------------------------------------

def test_ids_names_order_and_severity():
    assert matchup_gates.MATCHUP_GATE_TABLE == [(i, n, "advisory") for i, n in zip(IDS, NAMES, strict=True)]


def test_file_form(project, world):
    assert project.run() == 0
    text = (project.data / "checks" / "matchup_gates.csv").read_text(encoding="utf-8")
    assert text.splitlines()[0] == "gate_id,gate,severity,result,detail"
    rows = read_table(project.data / "checks" / "matchup_gates.csv")
    assert [(r["gate_id"], r["gate"], r["severity"]) for r in rows] == [(i, n, "advisory") for i, n in zip(IDS, NAMES)]
    assert not {r["gate_id"] for r in read_table(project.data / "checks" / "gates.csv")} & set(IDS)


def test_severity_comes_from_the_table_and_turns_a_finding_into_a_failure(project, world, monkeypatch):
    results = []
    original = matchup_gates.evaluate

    def evaluate(context):
        tg(WEEK_1, "KC", {"team_game_no": 9})(context)
        with monkeypatch.context() as patch:
            patch.setattr(matchup_gates, "MATCHUP_GATE_TABLE", [
                (i, n, "blocking" if i == "TG-KEY" else s) for i, n, s in matchup_gates.MATCHUP_GATE_TABLE])
            results.extend(original(context))
        return original(context)
    monkeypatch.setattr(matchup_gates, "evaluate", evaluate)
    assert project.run() == 0
    assert {r.gate_id: (r.severity, r.result) for r in results} == {
        i: ("blocking", "FAIL") if i == "TG-KEY" else ("advisory", "PASS") for i in IDS}


def test_the_two_team_code_copies_are_equal():
    assert gates.SCHEDULE_TEAM_CODES == derive.SCHEDULE_TEAM_CODES == {"OAK": "LV", "SD": "LAC", "STL": "LA"}


def test_the_checks_take_only_constants_from_the_builder():
    """7.2: every expected value is derived with the checks' own code."""
    tree = ast.parse(Path(matchup_gates.__file__).read_text(encoding="utf-8"))
    imported = Counter()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                imported[node.module, alias.name] += 1
        elif isinstance(node, ast.Import):
            assert not any("nflpipe" in alias.name for alias in node.names)
    from_builder = {name for module, name in imported if module in ("matchup", "nflpipe.matchup")}
    assert from_builder and all(name.isupper() for name in from_builder), from_builder
    assert not {"matchup", "derive"} & {name for _, name in imported}
    assert not any(module in ("derive", "scoring") for module, _ in imported)


# ---- item 8: the published texts -------------------------------------------------------------
# run_damaged checks every text of every case above. These are the texts that no damaged run gives.

def test_a_wrong_date_of_the_anchor_game_quotes_only_that_games_own_date(project, world):
    """The one text that can hold the same characters as the anchor date: the scheduled date of the tie, the last
    scored game. It is a cell of team_games (3.1), not the anchor, so it stays when a later score moves the anchor."""
    assert project.run() == 0
    context = matchup_gates.MatchupContext(Stage(project.data), [P, C], world.schedule_rows(), 2, True)
    assert anchor_date(context.games) == f"{C}-09-17"
    tg(TIE, None, {"game_date": f"{C}-09-16"})(context)
    details = {r.gate_id: r.detail for r in matchup_gates.evaluate(context) if r.result != "PASS"}
    assert details == {"TG-KEY": "2 problem(s): " + "; ".join(
        f"{TIE} {team} game_date {C}-09-16, expected {C}-09-17" for team in ("BUF", "MIA"))}

    schedule(WEEK_4[1], away_score=9, home_score=6)(context)
    assert anchor_date(context.games) == f"{C}-10-01"
    after = {r.gate_id: r.detail for r in matchup_gates.evaluate(context)}
    assert after["TG-KEY"] == details["TG-KEY"]
    assert not [detail for detail in after.values() if f"{C}-10-01" in detail]


@pytest.mark.parametrize("state, ending", [
    ("kept", "the last published copy is kept"),
    ("emptied", "the scoring rules changed, so the points tables were emptied"),
    ("none", "no matchup tables are published yet"),
])
@pytest.mark.parametrize("reason", ["KeyError", "MatchupError: no schedule row has a known game type"])
def test_not_built_texts(project, reason, state, ending):
    results = matchup_gates.not_built(reason, state)
    assert [(r.gate_id, r.gate, r.severity, r.result) for r in results] == [
        (i, n, "advisory", "FAIL") for i, n in zip(IDS, NAMES)]
    [detail] = {r.detail for r in results}
    assert detail == f"not checked: the matchup tables could not be built ({reason}); {ending}"
    assert_publishable(detail, project, f"{C}-09-17")
