"""Calculations checked against numbers worked out by hand."""

from datetime import date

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
