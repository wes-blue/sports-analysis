"""Calculations checked against numbers worked out by hand."""

from datetime import date, timedelta

import pytest
from world import World

from nbapipe import clean, settings, tables


def build(world, config):
    return clean.clean_season(world.season, world.games, world.players, world.teams, config)


def as_dicts(table, rows, config):
    return [dict(zip(settings.table_columns(list(config.scoring))[table], r, strict=True)) for r in rows]


def empty_world(season=2027):
    return World(season, days=0)


def replace_player(w: World, gid: str, team: str, index: int, **stats):
    """Give one player of a game a chosen line, and keep the score and the team row consistent."""
    rows = w.player_rows(gid, team)
    pid, position = rows[index]["athlete_id"], rows[index]["athlete_position_abbreviation"]
    line = w.line(gid, team, stats.pop("pid", pid), stats.pop("position", position), stats.pop("minutes", 30), **stats)
    w.players[w.players.index(rows[index])] = line
    lines = w.player_rows(gid, team)
    w.teams[w.teams.index(w.team_row(gid, team))] = w.team_line(gid, team, lines)
    game = next(g for g in w.games if g["game_id"] == gid)
    side = "home" if game["home_id"] == team else "away"
    game[side + "_score"] = str(sum(int(p["points"]) for p in lines))


@pytest.fixture
def star(config):
    """Player 7000: two games for team 1, one for team 2."""
    w = empty_world()
    a = w.add_game(date(2026, 10, 30), "1", "3")
    b = w.add_game(date(2026, 11, 1), "4", "1")
    c = w.add_game(date(2026, 11, 5), "2", "5")
    replace_player(w, a, "1", 0, pid="7000", position="SF", minutes=40, fgm=10, fga=20, fg3m=2, fg3a=8, ftm=20, fta=22,
                   oreb=2, dreb=8, ast=10, stl=1, blk=0, tov=4, pf=3, pm=5, starter=True, name="A. Star")
    replace_player(w, b, "1", 0, pid="7000", position="SF", minutes=30, fgm=5, fga=15, fg3m=0, fg3a=0, ftm=22, fta=24,
                   oreb=0, dreb=4, ast=3, stl=0, blk=2, tov=1, pf=2, pm=-8, starter=False, name="A. Star")
    replace_player(w, c, "2", 0, pid="7000", position="SG", minutes=20, fgm=16, fga=20, fg3m=1, fg3a=2, ftm=0, fta=0,
                   oreb=5, dreb=5, ast=0, stl=0, blk=0, tov=0, pf=0, pm=0, starter=True, name="AJ Star")
    return build(w, config)


def test_traded_player(star, config):
    rows = [r for r in as_dicts("player_seasons", tables.player_rows(star, config.scoring, False), config)
            if r["player_id"] == "7000"]
    assert [(r["team"], r["is_total"], r["games"]) for r in rows] == [("TOT", "1", "3"), ("T1", "0", "2"), ("T2", "0", "1")]
    total = rows[0]
    # points 42, 32, 33; rebounds 10, 4, 10; assists 10, 3, 0
    assert (total["pts_pg"], total["reb_pg"], total["ast_pg"], total["pra_pg"]) == ("35.67", "8", "4.33", "48")
    assert (total["min_pg"], total["minutes"], total["starts"]) == ("30", "90", "2")
    assert (total["fg_pct"], total["fg3_pct"], total["ft_pct"]) == ("0.5636", "0.3", "0.913")       # 31/55 3/10 42/46
    assert total["efg_pct"] == "0.5909"                                                              # 32.5/55
    assert total["ts_pct"] == "0.7111"                                                               # 107/(2*75.24)
    assert (total["dd"], total["td"]) == ("2", "1")
    assert total["plus_minus_pg"] == "-1"
    # 42+2*10-20+20-22+2+10+2*10+4+0-8 = 68; 32+10-15+22-24+0+4+6+0+8-2 = 41; 33+32-20+0+1+10 = 56
    assert total["fp_ESPN_Points_pg"] == "55"
    assert total["position"] == "F" and rows[2]["position"] == "G"
    assert total["player"] == "AJ Star"
    assert rows[2]["ft_pct"] == ""                                                                   # no attempts


def test_months(star, config):
    rows = [r for r in as_dicts("player_months", tables.player_rows(star, config.scoring, True), config)
            if r["player_id"] == "7000"]
    assert [(r["year_month"], r["month"], r["team"], r["is_total"], r["games"]) for r in rows] == [
        ("2026-10", "10", "T1", "1", "1"), ("2026-11", "11", "TOT", "1", "2"),
        ("2026-11", "11", "T1", "0", "1"), ("2026-11", "11", "T2", "0", "1")]


def test_position_tie_goes_to_the_recent_one():
    line = lambda p: clean.PlayerLine(None, "1", "", p, "1", [])        # noqa: E731
    assert tables.position_of([line("F"), line("G")]) == "G"
    assert tables.position_of([line("G"), line("F"), line("G"), line("")]) == "G"
    assert tables.position_of([line("")]) == ""


def test_team_figures(config):
    w = empty_world()
    gid = w.add_game(date(2026, 11, 1), "1", "2", periods=5)
    s = build(w, config)
    own, opp = w.team_row(gid, "1"), w.team_row(gid, "2")
    n = lambda r, c: int(r[c])                                          # noqa: E731
    poss = sum(n(r, "field_goals_attempted") - n(r, "offensive_rebounds") + n(r, "turnovers")
               + 0.44 * n(r, "free_throws_attempted") for r in (own, opp)) / 2
    pts, against = int(w.game()["home_score"]), int(w.game()["away_score"])
    rows = as_dicts("team_seasons", tables.team_rows(s, False), config)
    r = next(r for r in rows if r["team"] == "T1")
    near = lambda text, value: float(text) == pytest.approx(value, abs=0.0051)          # noqa: E731
    assert near(r["pace"], poss * 48 / 53)
    assert near(r["off_rtg"], 100 * pts / poss) and near(r["def_rtg"], 100 * against / poss)
    assert near(r["oreb_rate"], n(own, "offensive_rebounds")
                / (n(own, "offensive_rebounds") + n(opp, "defensive_rebounds")))
    assert near(r["opp_oreb_rate"], n(opp, "offensive_rebounds")
                / (n(opp, "offensive_rebounds") + n(own, "defensive_rebounds")))
    assert near(r["reb_pg"], n(own, "offensive_rebounds") + n(own, "defensive_rebounds"))
    assert (r["games"], r["wins"], r["losses"], r["paint_pts_pg"], r["opp_pts_off_tov_pg"]) == ("1", "1", "0", "40", "12")
    league = next(r for r in rows if r["team"] == "LEAGUE")
    assert (league["games"], league["wins"], league["losses"], league["margin_pg"]) == ("2", "1", "1", "0")
    assert near(league["pts_pg"], (pts + against) / 2)


def test_a_missing_extra_is_averaged_over_the_games_that_have_it(config):
    w = empty_world()
    first = w.add_game(date(2026, 11, 1), "1", "2")
    w.add_game(date(2026, 11, 3), "1", "3")
    w.team_row(first, "1")["points_in_paint"] = ""
    r = next(r for r in as_dicts("team_seasons", tables.team_rows(build(w, config), False), config) if r["team"] == "T1")
    assert (r["box_games"], r["paint_pts_pg"], r["opp_paint_pts_pg"]) == ("2", "40", "40")


def test_defense_by_position_counts_the_opponents(config):
    w = empty_world()
    gid = w.add_game(date(2026, 11, 1), "1", "2")
    rows = as_dicts("defense_by_position", tables.defense_rows(build(w, config), config.scoring), config)
    guards = [p for p in w.player_rows(gid, "2") if p["athlete_position_abbreviation"][-1] == "G"]
    r = next(r for r in rows if r["team"] == "T1" and r["position"] == "G")
    assert r["pts_pg"] == str(sum(int(p["points"]) for p in guards))
    assert sum(float(r["pts_pg"]) for r in rows if r["team"] == "T1") == int(w.game()["away_score"])
    league = sum(float(r["pts_pg"]) for r in rows if r["team"] == "LEAGUE")
    assert league == (int(w.game()["away_score"]) + int(w.game()["home_score"])) / 2


def test_what_the_opponents_did_at_a_position(config):
    w = empty_world()
    first = w.add_game(date(2026, 11, 1), "1", "2")
    second = w.add_game(date(2026, 11, 3), "3", "1")
    replace_player(w, first, "2", 0, fgm=10, fga=20, fg3m=2, fg3a=8, ftm=4, fta=6, oreb=3, dreb=9, ast=10, pf=5)
    replace_player(w, second, "3", 1, fgm=6, fga=9, dreb=10, pf=1)
    rows = as_dicts("defense_by_position", tables.defense_rows(build(w, config), config.scoring), config)
    guards = [p for p in w.players if p["team_id"] != "1" and p["athlete_position_abbreviation"][-1] == "G"]
    r = next(r for r in rows if r["team"] == "T1" and r["position"] == "G")
    for name, source in (("oreb", "offensive_rebounds"), ("dreb", "defensive_rebounds"), ("pf", "fouls"),
                         ("fgm", "field_goals_made"), ("fga", "field_goals_attempted"), ("ftm", "free_throws_made"),
                         ("fg3a", "three_point_field_goals_attempted"), ("fta", "free_throws_attempted")):
        assert r[name + "_pg"] == tables.show(sum(int(p[source]) for p in guards) / 2), name
    tens = [sum(int(p[c]) >= 10 for c in ("points", "rebounds", "assists", "steals", "blocks")) for p in guards]
    assert (r["box_games"], r["dd"], r["td"]) == ("2", str(sum(n > 1 for n in tens)), "1")
    league = {p: next(r for r in rows if (r["team"], r["position"]) == ("LEAGUE", p)) for p in "GFC"}
    for p, total in league.items():
        assert int(total["dd"]) == sum(int(r["dd"]) for r in rows if r["position"] == p and r["team"] != "LEAGUE")


def test_team_games(config):
    w = empty_world()
    cup = w.add_game(date(2026, 12, 15), "9", "10", abbreviation="CC", neutral=True)
    late, early = w.add_game(date(2026, 11, 1), "4", "1"), w.add_game(date(2026, 11, 1), "3", "2")
    w.add_game(date(2026, 12, 20), "1", "2", final=False)
    w.game(1)["game_id"], w.game(2)["game_id"] = "1000", "999"             # as numbers, not as text
    w.players = [p for p in w.players if p["game_id"] == cup]              # only a score: counts all the same
    w.teams = [t for t in w.teams if t["game_id"] == cup]
    rows = as_dicts("team_games", tables.team_game_rows(build(w, config)), config)
    home, away = w.game(2)["home_score"], w.game(2)["away_score"]
    assert rows[0] == {
        "season": "2027", "season_type": "REG", "game_id": "999", "game_date": "2026-11-01", "team_id": "2", "team": "T2",
        "home_away": "AWAY", "opponent_id": "3", "opponent": "T3", "team_score": away, "opponent_score": home,
        **dict.fromkeys(settings.TEAM_GAME_STATS, "")}
    assert [(r["game_id"], r["team"], r["home_away"], r["opponent"], r["season_type"]) for r in rows] == [
        ("999", "T2", "AWAY", "T3", "REG"), ("999", "T3", "HOME", "T2", "REG"),
        ("1000", "T1", "AWAY", "T4", "REG"), ("1000", "T4", "HOME", "T1", "REG"),
        (cup, "T9", "NEUTRAL", "T10", "CUP"), (cup, "T10", "NEUTRAL", "T9", "CUP")]
    # 8 players of team 9, with 0 to 4 more field goals, rebounds and assists each, 13 in all
    assert (rows[4]["team_score"], [rows[4][c] for c in settings.TEAM_GAME_STATS]) == ("117", (
        "48 45 29 8 8 4 16 8 37 45 93 24 19 48 40 10 12").split())


def test_statistics_of_team_games(config):
    """Each team's own totals, from the players where the team's row is missing, and blank where the source has nothing."""
    w = empty_world()
    ids = [w.add_game(date(2026, 11, day), "1", "2", periods=6 if day == 1 else 4) for day in range(1, 6)]
    w.team_row(ids[1], "1")["points_in_paint"] = "400"                         # more than the score
    w.team_row(ids[1], "2")["turnover_points"] = ""
    w.teams.remove(w.team_row(ids[2], "2"))                                    # both teams from their players
    w.players = [p for p in w.players if p["game_id"] != ids[3]]               # the teams' rows are enough
    w.players = [p for p in w.players if p["game_id"] != ids[4]]
    w.teams.remove(w.team_row(ids[4], "1"))                                    # one row is not
    rows = as_dicts("team_games", tables.team_game_rows(build(w, config)), config)
    extras = ("paint_pts", "fastbreak_pts", "pts_off_tov")
    assert [r["minutes"] for r in rows] == ["58"] * 2 + ["48"] * 6 + [""] * 2
    assert [tuple(r[c] for c in extras) for r in rows] == [
        ("40", "10", "12")] * 2 + [("", "10", "12"), ("40", "10", "")] + [("", "", "")] * 2 + [("40", "10", "12")] * 2 + [("", "", "")] * 2
    for r in rows[:8]:
        assert int(r["team_score"]) == 2 * int(r["fgm"]) + int(r["fg3m"]) + int(r["ftm"])
        assert int(r["reb"]) == int(r["oreb"]) + int(r["dreb"]) and (r["oreb"], r["stl"], r["blk"], r["tov"]) == ("8", "8", "4", "16")
    assert {r[c] for r in rows[8:] for c in settings.TEAM_GAME_STATS} == {""}

    old = World(settings.NO_EXTRAS_SEASON, days=1)
    rows = as_dicts("team_games", tables.team_game_rows(build(old, config)), config)
    assert {(r["minutes"], *(r[c] for c in extras)) for r in rows} == {("48", "", "", "")}


def test_one_team_game_gives_the_statistics_of_team_seasons(config):
    """The formulas of TABLES.md 2.3 with the two rows of one game, here the only one of its season type."""
    w = World(2027, days=2)
    cup = w.add_game(date(2026, 12, 15), "9", "10", abbreviation="CC", neutral=True, periods=5)
    s = build(w, config)
    own, other = ({c: int(v) for c, v in r.items() if v.isdigit()} for r in as_dicts("team_games", tables.team_game_rows(s), config)
                  if r["game_id"] == cup)
    season = next(r for r in as_dicts("team_seasons", tables.team_rows(s, False), config)
                  if (r["season_type"], r["team"]) == ("CUP", "T9"))
    possessions = sum(t["fga"] - t["oreb"] + t["tov"] + 0.44 * t["fta"] for t in (own, other)) / 2
    points, allowed = own["team_score"], own["opponent_score"]
    assert {c: float(season[c]) for c in ("pace", "off_rtg", "def_rtg", "net_rtg", "reb_pg", "paint_pts_pg")} == {
        "pace": round(48 * possessions / 53, 2), "off_rtg": round(100 * points / possessions, 2),
        "def_rtg": round(100 * allowed / possessions, 2), "net_rtg": round(100 * (points - allowed) / possessions, 2),
        "reb_pg": own["reb"], "paint_pts_pg": own["paint_pts"]}
    assert {c: float(season[c]) for c in ("tov_rate", "opp_tov_rate", "oreb_rate", "opp_efg_pct", "ts_pct")} == {
        "tov_rate": round(own["tov"] / possessions, 4), "opp_tov_rate": round(other["tov"] / possessions, 4),
        "oreb_rate": round(own["oreb"] / (own["oreb"] + other["dreb"]), 4),
        "opp_efg_pct": round((other["fgm"] + 0.5 * other["fg3m"]) / other["fga"], 4),
        "ts_pct": round(points / (2 * (own["fga"] + 0.44 * own["fta"])), 4)}


def test_form_splits(config):
    w = empty_world()
    d = date(2026, 11, 1)
    w.add_game(d, "1", "2")                                    # first game: no rest split
    w.add_game(date(2026, 11, 2), "3", "1")                    # away, back-to-back
    w.add_game(date(2026, 11, 4), "1", "4", neutral=True)      # neutral, one day off
    w.add_game(date(2026, 11, 8), "1", "5")                    # home, three days off
    for i in range(3):
        w.add_game(date(2026, 11, 20 + 2 * i), "1", "6")       # home
    s = build(w, config)
    for table, rows, key in (("team_form", tables.team_form_rows(s), "team_id"),
                             ("player_form", tables.player_form_rows(s, config.scoring), "player_id")):
        mine = {r["split"]: r for r in as_dicts(table, rows, config) if r[key] in ("1", "100")}
        assert {k: r["games"] for k, r in mine.items()} == {
            "SEASON": "7", "LAST5": "5", "LAST10": "7", "LAST20": "7", "HOME": "5", "AWAY": "1",
            "REST0": "1", "REST1": "3", "REST2PLUS": "2"}
        assert {r["last_game_date"] for r in mine.values()} == {"2026-11-24"}


def test_player_games(star, config):
    rows = as_dicts("player_games", tables.player_game_rows(star, config.scoring), config)
    assert len(rows) == 3 * 16
    mine = [r for r in rows if r["player_id"] == "7000"]
    assert mine[0] == {
        "season": "2027", "season_type": "REG", "game_id": "202700001", "game_date": "2026-10-30", "game_no": "1",
        "player_id": "7000", "player": "A. Star", "position": "F", "team_id": "1", "team": "T1", "home_away": "HOME",
        "opponent_id": "3", "opponent": "T3", "team_score": mine[0]["team_score"],
        "opponent_score": mine[0]["opponent_score"], "starter": "1", "min": "40", "pts": "42", "reb": "10",
        "ast": "10", "fg3m": "2", "stl": "1", "blk": "0", "tov": "4", "oreb": "2", "dreb": "8", "pf": "3",
        "plus_minus": "5", "fgm": "10", "fga": "20", "fg3a": "8", "ftm": "20", "fta": "22", "fp_ESPN_Points": "68"}
    assert [(r["game_no"], r["team"], r["home_away"], r["opponent"], r["position"], r["starter"], r["plus_minus"],
             r["fp_ESPN_Points"]) for r in mine[1:]] == [
        ("2", "T1", "AWAY", "T4", "F", "0", "-8", "41"), ("3", "T2", "HOME", "T5", "G", "1", "0", "56")]
    for r in rows:                      # the scores belong to the right team
        assert int(r["team_score"]) == sum(int(x["pts"]) for x in rows
                                           if (x["game_id"], x["team"]) == (r["game_id"], r["team"]))


def test_player_games_of_every_season_type_in_order(config):
    w = empty_world()
    w.add_game(date(2027, 5, 1), "10", "9", code="3")
    w.add_game(date(2026, 12, 15), "9", "10", abbreviation="CC", neutral=True)
    w.add_game(date(2026, 11, 1), "9", "10")
    w.add_game(date(2027, 4, 15), "9", "10", code="5")
    rows = as_dicts("player_games", tables.player_game_rows(build(w, config), config.scoring), config)
    assert [(r["season_type"], r["game_no"], r["home_away"]) for r in rows if r["player_id"] == "900"] == [
        ("REG", "1", "HOME"), ("CUP", "2", "NEUTRAL"), ("PLAYIN", "3", "HOME"), ("POST", "4", "AWAY")]
    assert [int(r["player_id"]) for r in rows[:16]] == [*range(900, 908), *range(1000, 1008)]


def test_fantasy_points_of_a_game_keep_two_decimals(config):
    w = empty_world()
    replace_player(w, w.add_game(date(2026, 11, 1), "1", "2"), "1", 0, dreb=3, ast=1)
    s = build(w, config)
    rows = tables.player_game_rows(s, {"A": {"reb": 1.25, "ast": 1.5}, "B": {"reb": 0.111}, "C": {"reb": 1.0}})
    assert next(r[-3:] for r in rows if r[5] == "100") == ["5.25", "0.33", "3"]


def test_schedule(config):
    w = empty_world()
    w.add_game(date(2026, 11, 5), "4", "1", final=False)
    w.add_game(date(2026, 11, 3), "1", "3", abbreviation="CC", neutral=True)
    w.add_game(date(2026, 11, 3), "5", "6")
    w.add_game(date(2026, 11, 3), "7", "8", final=False)
    w.games[1]["game_date_time"] = "2026-11-03T21:00:00.000-0500"
    w.games[3]["time_valid"] = "false"
    w.add_game(date(2026, 11, 3), "9", "10", final=False)
    w.games[4]["status_type_name"] = "STATUS_POSTPONED"
    s = build(w, config)
    rows = as_dicts("schedule", tables.schedule_rows(2027, s.games + s.scheduled, s.team_names), config)
    assert [(r["game_date"], r["tipoff_et"], r["home_team"], r["season_type"], r["neutral_site"], r["final"])
            for r in rows] == [
        ("2026-11-03", "", "T7", "REG", "0", "0"), ("2026-11-03", "19:30", "T5", "REG", "0", "1"),
        ("2026-11-03", "21:00", "T1", "CUP", "1", "1"), ("2026-11-05", "19:30", "T4", "REG", "0", "0")]
    assert (rows[1]["home_score"], rows[1]["away_score"]) == (w.games[2]["home_score"], w.games[2]["away_score"])
    assert (rows[0]["home_score"], rows[0]["away_score"]) == ("", "")


# -- fantasy players -----------------------------------------------------------------------------


def play(w: World, field_goals: list[int], team="1", start=date(2026, 11, 1), pid="7000", **game):
    """One game every second day in which the player makes these field goals, two points each."""
    for i, fgm in enumerate(field_goals):
        gid = w.add_game(start + timedelta(days=2 * i), team, "30", **game)
        replace_player(w, gid, team, 0, pid=pid, fgm=fgm, fga=20, dreb=10)


def fantasy(config, now: World, before: World | None = None, roster="7000 on T1") -> dict[str, dict]:
    s, old = build(now, config), build(before, config) if before else None
    if roster == "7000 on T1":
        roster = {"7000": clean.RosterPlayer("Roster Name", "C", "1")}
    rows = tables.fantasy_player_rows(
        now.season, tables.player_seasons(s), tables.player_seasons(old) if old else {}, tables.regular_days(s),
        roster, {p.player_id: p.name for x in (old, s) if x for p in x.players}, {str(i): f"T{i}" for i in range(1, 31)})
    assert [int(r[1]) for r in rows] == sorted(int(r[1]) for r in rows)
    return {r["player_id"]: r for r in as_dicts("fantasy_players", rows, config)}


def last_season(games: int) -> World:
    w = empty_world(2026)
    play(w, [10] * games, start=date(2025, 11, 1))
    return w


def test_the_mix(config):
    w = empty_world()
    play(w, [5, 5] + [15] * 10)
    # Season 340 points in 12 games, last 10 games 30 per game, last season 20 per game.
    r = fantasy(config, w, last_season(12))["7000"]
    assert (r["season"], r["games"], r["last_season_games"], r["last_game_date"]) == ("2027", "12", "12", "2026-11-23")
    assert r["mix_pts"] == "25.545"                         # 0.7 x (320 + 10 x 20) / 22 + 0.3 x 30
    assert r["mix_dd"] == "1" and r["mix_td"] == "0" and r["mix_fga"] == "20"
    r = fantasy(config, w, last_season(9))["7000"]          # too few games last season
    assert (r["last_season_games"], r["mix_pts"]) == ("9", "27.667")                # 0.7 x 320 / 12 + 0.3 x 30
    r = fantasy(config, w)["7000"]
    assert (r["last_season_games"], r["mix_pts"]) == ("0", "27.667")


def test_the_mix_of_a_few_games(config):
    w = empty_world()
    play(w, [10, 15])
    assert fantasy(config, w)["7000"]["mix_pts"] == "25"
    assert fantasy(config, w, last_season(10))["7000"]["mix_pts"] == "22.083"       # 0.7 x (50 + 200) / 12 + 0.3 x 25


def test_the_mix_without_a_game_this_season(config):
    w = empty_world()
    w.add_game(date(2026, 11, 1), "1", "2")
    w.add_game(date(2026, 11, 3), "1", "3")
    r = fantasy(config, w, last_season(10))["7000"]
    assert (r["games"], r["last_game_date"], r["missed"], r["last_season_games"]) == ("0", "", "2", "10")
    assert (r["position"], r["player"], r["mix_pts"], r["mix_reb"]) == ("C", "Player 7000", "20", "10")
    r = fantasy(config, w, last_season(9))["7000"]
    assert r["last_season_games"] == "9" and {v for c, v in r.items() if c.startswith("mix_")} == {""}
    r = fantasy(config, w)["7000"]
    assert (r["player"], r["mix_min"]) == ("Roster Name", "")


def test_only_the_regular_season_counts_in_the_mix(config):
    w = empty_world()
    play(w, [5])
    play(w, [20], start=date(2026, 12, 15), abbreviation="CC", neutral=True)
    play(w, [20], start=date(2027, 4, 20), code="3")
    play(w, [20], start=date(2027, 4, 22), code="3", pid="8000")            # playoffs only
    players = fantasy(config, w)
    r = players["7000"]
    assert (r["games"], r["last_game_date"], r["missed"], r["mix_pts"]) == ("1", "2026-11-01", "0", "10")
    r = players["8000"]
    assert (r["games"], r["last_game_date"], r["position"], r["team"], r["mix_pts"]) == ("0", "", "G", "", "")


def test_missed_games_are_those_of_the_team_he_is_on_now(config):
    w = empty_world()
    play(w, [5, 5])                                         # November 1 and 3, for team 1
    w.add_game(date(2026, 11, 5), "1", "9")
    for day in (2, 3, 4, 6):
        w.add_game(date(2026, 11, day), "2", "8")
    w.add_game(date(2026, 11, 8), "2", "8", abbreviation="CC", neutral=True)
    w.add_game(date(2026, 11, 10), "2", "8", final=False)
    on = lambda team: {"7000": clean.RosterPlayer("X", "C", team)}          # noqa: E731
    r = fantasy(config, w, roster=on("2"))["7000"]
    assert (r["team_id"], r["team"], r["missed"], r["position"]) == ("2", "T2", "2", "G")
    assert fantasy(config, w, roster=on("1"))["7000"]["missed"] == "1"
    r = fantasy(config, w, roster={})["7000"]               # on no roster
    assert (r["team_id"], r["team"], r["missed"], r["games"], r["mix_pts"]) == ("", "", "", "2", "10")
    play(w, [5], team="2", start=date(2026, 11, 12))
    r = fantasy(config, w, roster=None)["7000"]             # no roster file: the team of the latest game
    assert (r["team"], r["missed"], r["games"]) == ("T2", "0", "3")


def test_missed_leaves_out_games_without_player_statistics(config):
    w = empty_world()
    play(w, [5])                                            # November 1
    gone = [w.add_game(date(2026, 11, day), "1", "9") for day in (3, 5, 7)][1]
    assert fantasy(config, w)["7000"]["missed"] == "3"
    w.players = [p for p in w.players if (p["game_id"], p["team_id"]) != (gone, "9")]          # one team is enough
    assert fantasy(config, w)["7000"]["missed"] == "2"


# -- player history ------------------------------------------------------------------------------


def history(config, *worlds: World, names=("7000",)) -> dict[str, dict]:
    """The rows of player_history by split. The first world is the current season, the next ones go back in time."""
    seasons = [build(w, config) for w in worlds]
    abbr = {t: n[0] for t, n in seasons[0].team_names.items()}
    rows = tables.history_rows(worlds[0].season, {pid: f"Name {pid}" for pid in names},
                               [tables.history_totals(s) for s in seasons], abbr)
    return {r["split"]: r for r in as_dicts("player_history", rows, config) if r["player_id"] == names[-1]}


def test_history_of_a_traded_player(star, config):
    rows = tables.history_rows(2027, {"7000": "AJ Star"}, [tables.history_totals(star)],
                               {t: n[0] for t, n in star.team_names.items()})
    found = as_dicts("player_history", rows, config)
    # points 42, 32, 33 at home to T3, at T4 and, for the new team, at home to T5
    assert [(r["split"], r["now_games"], r["now_pts"]) for r in found] == [
        ("ALL", "3", "107"), ("HOME", "2", "75"), ("AWAY", "1", "32"), ("T3", "1", "42"), ("T4", "1", "32"), ("T5", "1", "33")]
    assert found[0] == {
        "season": "2027", "player_id": "7000", "player": "AJ Star", "split": "ALL", "now_games": "3", "now_min": "90",
        "now_pts": "107", "now_reb": "24", "now_ast": "13", "now_fg3m": "3", "now_stl": "1", "now_blk": "2", "now_tov": "5",
        "now_oreb": "7", "now_pf": "5", "now_fgm": "31", "now_fga": "55", "now_fg3a": "10", "now_ftm": "42", "now_fta": "46",
        "now_dd": "2", "now_td": "1",                                     # 42-10-10 and 33-10
        **{f"past{n}_{c}": "0" for n in (3, 5, 9)
           for c in "games min pts reb ast fg3m stl blk tov oreb pf fgm fga fg3a ftm fta dd td".split()}}
    assert [(r["split"], r["now_dd"], r["now_td"], r["now_fga"]) for r in found[1:]] == [
        ("HOME", "2", "1", "40"), ("AWAY", "0", "0", "15"), ("T3", "1", "1", "20"), ("T4", "0", "0", "15"), ("T5", "1", "0", "20")]


def test_history_counts_every_season_type_and_neutral_games_in_neither_place(config):
    w = empty_world()
    play(w, [1])
    play(w, [2], start=date(2026, 12, 15), abbreviation="CC", neutral=True)
    play(w, [4], start=date(2027, 4, 15), code="5")
    play(w, [8], start=date(2027, 4, 20), code="3")
    assert {k: (r["now_games"], r["now_pts"]) for k, r in history(config, w).items()} == {
        "ALL": ("4", "30"), "HOME": ("3", "26"), "T30": ("4", "30")}


def test_history_of_the_past_3_5_and_9_seasons(config):
    worlds = []
    for ago in range(10):                                   # 2 points this season, 4 last season, 8 before that, ...
        w = empty_world(2027 - ago)
        play(w, [2 ** ago], start=date(2026 - ago, 11, 1))
        worlds.append(w)
    r = history(config, *worlds)["ALL"]
    assert [(r[f"{p}_games"], r[f"{p}_pts"]) for p in ("now", "past3", "past5", "past9")] == [
        ("1", "2"), ("3", "28"), ("5", "124"), ("9", "2044")]


def test_history_matches_opponents_by_id(config):
    old = empty_world(2026)
    play(old, [3], start=date(2025, 11, 1))
    old.game()["away_abbreviation"] = "OLD"
    now = empty_world()
    now.add_game(date(2026, 11, 1), "1", "30")              # the player has not played this season
    found = history(config, now, old)
    assert list(found) == ["ALL", "HOME", "T30"]
    assert (found["T30"]["now_games"], found["T30"]["past3_games"], found["T30"]["past9_pts"]) == ("0", "1", "6")


def test_history_has_only_the_players_asked_for_in_order(config):
    w = empty_world()
    w.add_game(date(2026, 11, 1), "9", "10")
    rows = tables.history_rows(2027, {"1000": "B", "901": "A", "5": "Never played"},
                               [tables.history_totals(build(w, config))], {"9": "T9", "10": "T10"})
    assert [r[1:4] for r in rows] == [["901", "A", "ALL"], ["901", "A", "HOME"], ["901", "A", "T10"],
                                      ["1000", "B", "ALL"], ["1000", "B", "AWAY"], ["1000", "B", "T9"]]


# -- upcoming games ------------------------------------------------------------------------------


def test_upcoming(config):
    w = empty_world()
    w.add_game(date(2026, 11, 1), "1", "2")
    w.add_game(date(2026, 11, 3), "1", "3", abbreviation="CC", neutral=True)
    w.add_game(date(2026, 11, 5), "4", "1", final=False)
    w.add_game(date(2026, 11, 6), "1", "9", final=False)
    w.games[-1]["time_valid"] = "false"
    w.add_game(date(2026, 11, 12), "1", "2", final=False)       # outside the 7 days
    s = build(w, config)
    rows = as_dicts("upcoming_games", tables.upcoming_rows(s.games, s.scheduled, s.teams, s.team_names,
                                                           date(2026, 11, 5)), config)
    assert [(r["game_date"], r["tipoff_et"], r["home_team"], r["away_team"]) for r in rows] == [
        ("2026-11-05", "19:30", "T4", "T1"), ("2026-11-06", "", "T1", "T9")]
    first, second = rows
    assert (first["away_wins"], first["away_losses"]) == ("1", "0")             # the Cup final does not count
    assert (first["away_last10_wins"], first["away_last10_games"]) == ("2", "2")
    assert (first["home_rest_days"], first["away_rest_days"]) == ("", "1")      # first game; one day off
    assert first["home_last10_net_rtg"] == ""
    assert second["home_rest_days"] == "0"                                      # plays the night before


def test_numbers_as_text():
    assert [tables.show(v) for v in (0, -0.001, 12.5, 10, 3.14159, None)] == ["0", "0", "12.5", "10", "3.14", ""]
    assert tables.ratio(1, 0) == ""
