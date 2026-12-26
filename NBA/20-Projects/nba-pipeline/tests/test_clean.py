"""Cleaning rules and every kind of source problem."""

from dataclasses import replace
from datetime import date

import pytest
from world import World

from nbapipe import clean
from nbapipe.clean import IX
from nbapipe.source import SourceError


def cleaned(world: World, config):
    return clean.clean_season(world.season, world.games, world.players, world.teams, config)


def kinds(season) -> list[tuple[str, str]]:
    return [(p.kind, p.teams) for p in season.problems]


def test_a_normal_season_has_no_problems(config):
    s = cleaned(World(2027), config)
    assert (len(s.games), len(s.teams), len(s.players), s.problems) == (60, 120, 960, [])
    assert s.teams[0].points == sum(p.stats[IX["pts"]] for p in s.players
                                    if p.game is s.teams[0].game and p.team_id == s.teams[0].team_id)


def test_which_games_count(config):
    w = World(2027, days=1)
    day = date(2026, 12, 1)
    w.add_game(day, "31", "32")                                     # All-Star teams
    postponed = w.add_game(day, "1", "2")
    w.games[-1]["status_type_name"] = "STATUS_POSTPONED"
    cup = w.add_game(day, "3", "4", abbreviation="CC", neutral=True)
    playin = w.add_game(day, "5", "6", code="5")
    playoff = w.add_game(day, "7", "8", code="3", abbreviation="RD16")
    s = cleaned(w, config)
    types = {g.game_id: g.season_type for g in s.games}
    assert len(types) == 18 and postponed not in types
    assert (types[cup], types[playin], types[playoff]) == ("CUP", "PLAYIN", "POST")
    assert s.problems == []


def test_roster(config):
    row = World.roster_row
    config.id_fixes.update({"9001": "100", "9002": "9002"})
    roster = clean.clean_roster([
        row("5", "9001", "PG", "A. Star "), row("6", "100", "C"),            # the same player twice
        row("5.0", "9002.0", "PF", "Player 9002"), row("5", "7", "BIG"), row("5", "", "G"), row("5", "0", "G"), row("31", "8", "G"),
        row("", "11", "G"), row("5", "12.5", "G"), row("5", "nan", "G"), row("inf", "13", "G")], config)
    assert roster == {"100": clean.RosterPlayer("A. Star", "G", "5"), "9002": clean.RosterPlayer("Player 9002", "F", "5"),
                      "7": clean.RosterPlayer("Player 7", "", "5")}


@pytest.mark.parametrize("sizes, moved, problem", [
    ({}, 0, ""), ({3: 10, 4: 25}, 0, ""), ({}, 6, ""),
    ({3: 9}, 0, "lists 9 players for C, not 10 to 25"), ({4: 26}, 0, "lists 26 players for D, not 10 to 25"),
    ({3: 9, 4: 26, 5: 0}, 0, "lists 9 players for C, not 10 to 25 (and 2 more teams are wrong)"),
    ({}, 7, "has fewer than half of its players on the team of their latest game"),
])
def test_which_roster_counts(sizes, moved, problem):
    """Twelve of the players have played this season, and `moved` of them for another team."""
    roster = {str(100 * t + i): clean.RosterPlayer("X", "G", str(t)) for t in range(1, 31) for i in range(sizes.get(t, 15))}
    latest = {str(101 + i): "2" if i < moved else "1" for i in range(12)} | {"9999": "7"}
    assert clean.roster_problem(roster, latest, {"3": "C", "4": "D"}) == problem


def test_a_roster_counts_when_nobody_has_played():
    roster = {str(100 * t + i): clean.RosterPlayer("X", "G", str(t)) for t in range(1, 31) for i in range(15)}
    assert clean.roster_problem(roster, {}, {}) == ""


def test_unknown_season_type_stops(config):
    w = World(2027, days=1)
    w.game()["season_type"] = "9"
    with pytest.raises(SourceError, match="unknown season type"):
        cleaned(w, config)


@pytest.mark.parametrize("season, bench", [(2027, {"9901"}), (2024, set())])
def test_who_played(config, season, bench):
    w = World(season, days=1)
    gid, team = w.game()["game_id"], w.game()["home_id"]
    w.players += [
        w.line(gid, team, "9901", "G", 0, pm=0, reason=""),                 # bench, mark missing
        w.line(gid, team, "9902", "G", 0, pm=0),                            # on court for seconds
        w.line(gid, team, "9903", "G", 0, pm=0, reason="", pf=1),           # seconds, one foul
        w.line(gid, team, "9904", "G", "", pm=0),                           # no minutes
        {**w.line(gid, team, "9905", "G", 0, pm=0), "did_not_play": "true"},
    ]
    ids = {p.player_id for p in cleaned(w, config).players}
    assert ids & {"9901", "9902", "9903", "9904", "9905"} == {"9902", "9903"} | bench


def test_a_listed_player_line(config):
    """Lines that config/player_line_fixes.csv corrects, by the ID in the source or the one it becomes."""
    w = World(2024, days=1)
    gid, team = w.game()["game_id"], w.game()["home_id"]
    w.players += [w.line(gid, team, "9901", "G", 0, pm=0, reason=""), w.line(gid, team, "9902", "G", 5),
                  {**w.line(gid, team, "9903", "G", 0, pm=0), "did_not_play": "true"},
                  w.line(gid, team, "9904", "G", ""), w.line(gid, team, "9905", "G", 5)]
    fixed = replace(config, id_fixes={"9905": "9906"}, played={
        (gid, "9901"): True, (gid, "9902"): False, (gid, "9903"): True, (gid, "9904"): True, (gid, "9906"): False})
    s = cleaned(w, fixed)
    assert {p.player_id for p in s.players if p.player_id.startswith("99")} == {"9901", "9903"}


def test_a_listed_date(config):
    w = World(2027, days=2, scheduled_days=1)
    played, waiting = w.game(15)["game_id"], w.game(30)["game_id"]
    s = cleaned(w, replace(config, dates={played: date(2026, 10, 21), waiting: date(2026, 10, 23)}))
    assert [g.day for g in s.games if g.game_id == played] == [date(2026, 10, 21)]
    assert [g.day for g in s.scheduled if g.game_id == waiting] == [date(2026, 10, 23)]
    assert {s.rest[played, t] for t in ("1", "17")} == {0}


def test_a_game_missing_from_the_schedule_is_noticed(config):
    w = World(2027, days=2)
    w.add_game(date(2026, 12, 1), "31", "32")                       # two exhibition teams: of no interest
    del w.games[0], w.games[-1]
    s = cleaned(w, config)
    assert kinds(s) == [("not in the schedule", "T1 and T16")]
    assert len(s.games) == 29


def test_a_line_without_an_id_or_minutes_is_noticed(config):
    w = World(2027, days=1)
    gid = w.game()["game_id"]
    w.players += [w.line(gid, "1", "", "G", ""), {**w.line(gid, "1", "", "G", ""), "did_not_play": "true"}]
    s = cleaned(w, config)
    assert kinds(s) == [("unusable player line", "T1")] and "no player ID" in s.problems[0].detail


def test_second_ids(config):
    w = World(2027, days=2)
    fixes = {"9001": "100", "9002": "101"}
    fixed = replace(config, id_fixes=fixes | {"102": "102"})          # 102 is another person: no change
    first, second = w.game(0)["game_id"], w.game(15)["game_id"]
    copy = next(p for p in w.player_rows(first) if p["athlete_id"] == "100")
    w.players.append({**copy, "athlete_id": "9001", "plus_minus": "-9"})     # same game: dropped
    later = next(p for p in w.players if p["athlete_id"] == "101" and p["game_id"] != first)
    later["athlete_id"] = "9002"                                             # another game: renamed
    s = cleaned(w, fixed)
    assert s.problems == [] and second
    assert sum(p.player_id == "100" for p in s.players) == 2
    assert sum(p.player_id == "101" for p in s.players) == 2
    assert sum(p.player_id == "102" for p in s.players) == 2


def test_an_unlisted_second_id_is_noticed(config):
    w = World(2027, days=1)
    row = w.player_rows(w.game()["game_id"], w.game()["home_id"])[7]
    w.players.append({**row, "athlete_id": "9001"})
    assert ("player listed twice", "T1") in kinds(cleaned(w, config))


@pytest.mark.parametrize("change, expected", [
    ("no players", ("no player statistics", "T16 at T1")),
    ("nothing", ("no statistics", "T16 at T1")),
    ("no team rows", ("no team statistics", "T16 at T1")),
    ("one player's points", ("points mismatch", "T1")),
    ("team stats cut off", ("incomplete team statistics", "T16 at T1")),
    ("impossible extra", ("impossible value", "T1")),
    ("wrong overtime", ("not overtime", "T16 at T1")),
    ("lost overtime", ("missing overtime", "T16 at T1")),
    ("one team row", ("no team statistics", "T16 at T1")),
    ("players of one team", ("no player statistics", "T16 at T1")),
])
def test_each_problem_is_reported_once(config, change, expected):
    w = World(2027, days=1)
    gid = w.game()["game_id"]
    if change in ("no players", "nothing"):
        w.players = [p for p in w.players if p["game_id"] != gid]
    if change in ("no team rows", "nothing"):
        w.teams = [t for t in w.teams if t["game_id"] != gid]
    if change == "one player's points":
        w.players.remove(w.player_rows(gid, "1")[7])
    if change == "team stats cut off":
        w.team_row(gid, "1")["field_goals_made"] = "20"
    if change == "impossible extra":
        w.team_row(gid, "1")["turnover_points"] = "200"
    if change == "wrong overtime":
        w.game()["status_period"] = "5"
    if change == "lost overtime":
        for p in w.player_rows(gid)[::8]:
            p["minutes"] = "55"
    if change == "one team row":
        w.teams.remove(w.team_row(gid, "16"))
    if change == "players of one team":
        w.players = [p for p in w.players if (p["game_id"], p["team_id"]) != (gid, "16")]
    s = cleaned(w, config)
    assert kinds(s) == [expected]
    known = [dict(season="2027", game_id=gid, game_date="", teams=expected[1], problem=expected[0], effect="")]
    assert clean.new_problems(s.problems, known) == []
    assert clean.gone_errors(s.problems, known, {2027}) == []
    assert clean.gone_errors([], known, {2027}) == known

    line = next(t for t in s.teams if t.game.game_id == gid and t.team_id == "1")
    if change in ("no team rows", "one team row", "team stats cut off"):
        assert line.stats["fgm"] == sum(int(p["field_goals_made"]) for p in w.player_rows(gid, "1"))
        assert line.stats["paint"] is None
    if change == "nothing":
        assert line.stats is None and line.points > 0
    if change == "impossible extra":
        assert line.stats["offtov"] is None and line.stats["paint"] == 40
    if change == "wrong overtime":
        assert line.minutes == 48
    if change == "lost overtime":
        assert line.minutes == 53
    if change == "players of one team":
        assert line.stats["fgm"] > 0 and not [p for p in s.players if p.game.game_id == gid]


def test_real_overtime_counts(config):
    w = World(2027, days=1)
    gid = w.add_game(date(2026, 12, 1), "1", "2", periods=6)
    s = cleaned(w, config)
    assert s.problems == []
    assert next(t for t in s.teams if t.game.game_id == gid).minutes == 58


def test_two_games_on_one_date(config):
    w = World(2027, days=1)
    extra = w.add_game(date(2026, 10, 20), "1", "2")
    s = cleaned(w, config)
    found = [p for p in s.problems if p.kind == "two games on one date"]
    assert len(clean.new_problems(found, [])) == 4            # team 1 and team 2, both games named
    known = [dict(season="2027", game_id=extra, game_date="", teams="T2 at T1", problem="two games on one date",
                  effect="")]
    assert clean.new_problems(found, known) == []


def test_no_extras_in_2017_18(config):
    s = cleaned(World(2018, days=1), config)
    assert all(t.stats["paint"] is None for t in s.teams)


def test_structure_errors_stop(config):
    w = World(2027, days=1)
    w.games.append(dict(w.games[0]))
    with pytest.raises(SourceError, match="twice"):
        cleaned(w, config)


@pytest.mark.parametrize("column, value", [
    ("athlete_id", ""), ("team_id", "9"), ("athlete_id", "101"),
    ("minutes", "12.5"), ("points", "nan"), ("assists", "inf"), ("steals", "abc")])
def test_an_unusable_player_line_is_left_out(config, column, value):
    w = World(2027, days=1)
    w.player_rows(w.game()["game_id"], "1")[0][column] = value
    s = cleaned(w, config)
    found = [p.kind for p in s.problems]
    assert found.count("unusable player line") == 1
    assert found.count("points mismatch") == 1
    assert len(s.players) == 15 * 16 - 1


def test_an_unusable_team_line_is_left_out(config):
    w = World(2027, days=1)
    w.teams.append(dict(w.teams[0]))                                 # repeated: the first one counts
    assert kinds(cleaned(w, config)) == [("unusable team line", "T1")]
    w = World(2027, days=1)
    w.teams[0]["assists"] = "1.5"
    assert [k for k, _ in kinds(cleaned(w, config))] == ["unusable team line", "no team statistics"]


@pytest.mark.parametrize("change", [{"home_score": "0", "away_score": "0"}, {"home_score": "nan"},
                                    {"status_type_name": "STATUS_NEW", "status_type_completed": "false"}])
def test_a_game_without_a_final_score_is_left_out(config, change):
    w = World(2027, days=1)
    w.game().update(change)
    s = cleaned(w, config)
    assert kinds(s) == [("no final score", "T16 at T1")]
    assert len(s.games) == 14 and s.scheduled == []
