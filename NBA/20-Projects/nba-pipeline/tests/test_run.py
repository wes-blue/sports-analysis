"""Whole updates, from source files to the published folder."""

import csv
import http.client
import http.server
import threading
from collections import Counter
from datetime import date
from pathlib import Path

import pytest
from world import World

from nbapipe import __main__ as cli
from nbapipe import checks, publish, settings, source
from nbapipe.run import HELD, NOTHING_NEW, PUBLISHED, Options, run

TODAY = date(2026, 10, 28)


@pytest.fixture(autouse=True)
def two_seasons(monkeypatch):
    monkeypatch.setattr(settings, "SEASONS_KEPT", 2)


@pytest.fixture
def raw(tmp_path):
    folder = tmp_path / "raw"
    for w in (World(2026), World(2027, scheduled_days=2)):
        w.write(folder)
    return folder


@pytest.fixture
def options(tmp_path, raw, config_dir):
    return Options(tmp_path / "data", config_dir, TODAY, raw, offline=True)


def table(options, name) -> list[dict]:
    with (options.data_dir / f"{name}.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def snapshot(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_publish_then_nothing_new(options):
    result = run(options)
    assert (result.code, result.checks.lines()) == (PUBLISHED, [f"PASS  {n}" for n in result.checks.failures])
    by_season = {"player_months", "player_games"}
    expected = {f"{t}.csv" for t in settings.table_columns(["x"]) if t not in by_season}
    assert set(snapshot(options.data_dir)) == expected | {f"{t}/{t}_{s}.csv" for t in by_season for s in (2026, 2027)}
    status = table(options, "status")[0]
    assert (status["data_through"], status["current_season"], status["checks_passed"]) == ("2026-10-26", "2027", "8")
    assert [r["is_current"] for r in table(options, "seasons")] == ["1", "0"]
    assert len(table(options, "upcoming_games")) == 30
    assert [r["final"] for r in table(options, "schedule")] == ["1"] * 60 + ["0"] * 30
    days = [r["game_date"] for r in table(options, "team_games")]          # both seasons, the oldest first
    assert len(days) == 240 and days == sorted(days)
    assert len(table(options, "fantasy_players")) == 330
    history = table(options, "player_history")
    assert len({r["player_id"] for r in history}) == 240                   # without the 90 who never played
    assert {(r["now_games"], r["past9_games"]) for r in history if r["split"] == "ALL"} == {("4", "4")}
    assert [(r["season"], r["kind"]) for r in table(options, "sources")][:4] == [
        ("2027", "nba_schedule"), ("2027", "player_box"), ("2027", "rosters"), ("2027", "team_box")]
    before = snapshot(options.data_dir)
    assert run(options).code == NOTHING_NEW
    assert snapshot(options.data_dir) == before


def test_a_new_program_or_source_file_is_recorded_without_new_data(options, raw, monkeypatch):
    run(options)
    before = snapshot(options.data_dir)
    path = raw / "team_box_2026.csv"
    path.write_text("".join(f"{line},new column\n" for line in path.read_text().splitlines()))
    assert run(options).changed == ["sources.csv"]
    monkeypatch.setattr("nbapipe.run.VERSION", "9.0.0")
    assert run(options).changed == ["status.csv"]
    assert run(options).code == NOTHING_NEW
    after = snapshot(options.data_dir)
    assert {n for n in after if after[n] != before[n]} == {"sources.csv", "status.csv"}


def test_a_new_table_and_new_columns_are_published_without_new_data(options, monkeypatch):
    """The first update with a new program finds the files of the old one."""
    run(options)
    good = snapshot(options.data_dir)
    (options.data_dir / "team_games.csv").unlink()
    path = options.data_dir / "defense_by_position.csv"
    path.write_text("".join(line.rsplit(",", 10)[0] + "\n" for line in path.read_text().splitlines()))
    assert path.read_text().split("\n", 1)[0].endswith(",fp_ESPN_Points_pg")
    monkeypatch.setattr("nbapipe.run.VERSION", "9.0.0")
    result = run(options)
    assert (result.code, result.checks.ok) == (PUBLISHED, True), result.checks.lines()
    assert set(result.changed) == {"team_games.csv", "defense_by_position.csv", "status.csv"}
    now = snapshot(options.data_dir)
    assert now.pop("status.csv") != good.pop("status.csv") and now == good


def test_the_files_of_version_1_4_get_their_new_columns(options):
    """team_games.csv then had no statistics, and player_history.csv only those up to turnovers."""
    run(options)
    good = snapshot(options.data_dir)
    for name, keep in (("team_games", lambda i: i < 11), ("player_history", lambda i: i < 4 or (i - 4) % 18 < 9)):
        path = options.data_dir / f"{name}.csv"
        with path.open(encoding="utf-8", newline="") as f:
            rows = [[v for i, v in enumerate(r) if keep(i)] for r in csv.reader(f)]
        path.write_text("".join(",".join(r) + "\n" for r in rows))
    assert rows[0][-1] == "past9_tov" and len(rows[0]) == 40
    result = run(options)
    assert (result.code, sorted(result.changed)) == (PUBLISHED, ["player_history.csv", "team_games.csv"])
    now = snapshot(options.data_dir)
    assert all(now[n] == good[n] for n in good if n not in ("status.csv", "sources.csv"))


def test_dry_run_publishes_nothing(options):
    options.dry_run = True
    result = run(options)
    assert result.code == PUBLISHED and result.changed and not options.data_dir.exists()


def test_new_source_errors_in_three_games_hold_the_update(options, raw):
    run(options)
    before = snapshot(options.data_dir)
    w = World(2027, days=5)
    gone = w.game(-1)["game_id"]
    w.players = [p for p in w.players if p["game_id"] not in {g["game_id"] for g in w.games[-3:]}]
    w.write(raw)
    result = run(options)
    assert result.code == HELD
    assert gone in result.checks.failures["No missing games"][2]
    assert snapshot(options.data_dir) == before


def test_a_listed_source_error_is_published_as_a_known_gap(options, raw, config_dir):
    w = World(2027)
    gone = w.game(-1)["game_id"]
    w.players = [p for p in w.players if p["game_id"] != gone]
    w.write(raw)
    with (config_dir / "known_source_errors.csv").open("a") as f:
        f.write(f"2027,{gone},2026-10-26,T{w.game(-1)['away_id']} at T{w.game(-1)['home_id']},"
                "no player statistics,Missing\n2026,1,2026-01-01,T1,points mismatch,Fixed since\n")
    result = run(options)
    assert result.code == PUBLISHED, result.checks.lines()
    assert [(g["game_id"], g["problem"]) for g in table(options, "known_gaps")] == [(gone, "no player statistics")]
    assert any("Fixed at the source" in n for n in result.checks.notes)
    missed = {r["player_id"]: r["missed"] for r in table(options, "fantasy_players") if r["team_id"] == w.game(-1)["home_id"]}
    assert sorted(missed.values()) == ["0"] * 8 + ["3"] * 3                 # the bench: 3 of the team's 4 games


def test_a_season_that_shrinks_holds_the_update(options, raw):
    run(options)
    World(2026, days=3).write(raw)
    result = run(options)
    assert result.code == HELD and "2026" in result.checks.failures["No shrinking"][0]


def test_a_broken_file_holds_the_update(options, raw):
    path = raw / "team_box_2027.csv"
    path.write_text(path.read_text().replace("turnover_points", "renamed", 1))
    result = run(options)
    assert result.code == HELD and "turnover_points" in result.checks.failures["Sources"][0]
    path.write_text(path.read_text()[:-40])
    assert run(options).code == HELD


def test_before_opening_night(options, raw):
    """The old season stays current; the new one only supplies the upcoming games."""
    World(2027, days=0, scheduled_days=3).write(raw)
    World(2025).write(raw)
    options.today = date(2026, 10, 19)
    assert run(options).code == PUBLISHED
    assert [r["season"] for r in table(options, "seasons")] == ["2026", "2025"]
    upcoming = table(options, "upcoming_games")
    assert len(upcoming) == 45
    assert {(r["home_wins"], r["home_last10_games"]) for r in upcoming} == {("0", "")}
    schedule = table(options, "schedule")
    assert [r["game_id"] for r in schedule] == [r["game_id"] for r in upcoming]
    assert {(r["season"], r["final"], r["home_score"], r["away_score"]) for r in schedule} == {("2027", "0", "", "")}
    assert {(r["season"], r["now_games"], r["past3_games"]) for r in table(options, "player_history")
            if r["split"] == "ALL"} == {("2026", "4", "4")}


def test_a_new_season_moves_the_window(options, raw):
    World(2025).write(raw)
    for kind in settings.SOURCES:
        (raw / settings.source_name(kind, 2027)).unlink()
    options.today = date(2026, 6, 30)
    assert run(options).code == PUBLISHED
    World(2027, scheduled_days=2).write(raw)
    options.today = TODAY
    assert run(options).code == PUBLISHED
    assert [r["season"] for r in table(options, "seasons")] == ["2027", "2026"]
    for name in ("player_months", "player_games"):
        assert {p.name for p in (options.data_dir / name).iterdir()} == {f"{name}_2026.csv", f"{name}_2027.csv"}


def test_one_name_per_player(options, raw):
    w = World(2027)
    for p in w.players:
        if p["athlete_id"] == "100":
            p["athlete_display_name"] = "New Spelling"
    w.write(raw)
    run(options)
    for name in ("player_seasons", "player_months/player_months_2026", "player_form",
                 "player_games/player_games_2026", "fantasy_players", "player_history"):
        assert {r["player"] for r in table(options, name) if r["player_id"] == "100"} == {"New Spelling"}


# -- rosters -------------------------------------------------------------------------------------

NO_ROSTER = ("No roster file can be used: {}. Until it is back, fantasy_players.csv has only players with a game "
             "this season, on the team of their latest game.")


def team_of(options, pid="100") -> str:
    return next(r["team"] for r in table(options, "fantasy_players") if r["player_id"] == pid)


def traded(season: int, team: str, **days) -> World:
    """A season whose roster file has player 100 on another team."""
    w = World(season, **days)
    w.rosters[0]["team_id"] = team
    return w


def rotate(rows: list[dict]) -> None:
    for r in rows:
        r["team_id"] = str(int(r["team_id"]) % 30 + 1)


def break_file(path: Path) -> None:
    path.write_text(path.read_text().replace("athlete_id", "renamed", 1))


def test_the_roster_decides_the_team(options, raw):
    traded(2027, "7", scheduled_days=2).write(raw)
    result = run(options)
    assert (result.code, result.checks.alerts) == (PUBLISHED, []), result.checks.lines()
    assert team_of(options) == "T7"


def test_history_has_the_players_of_fantasy_players(options, raw):
    """Someone who left the league counts only while listed on a roster."""
    old, now = World(2026), World(2027, scheduled_days=2)
    for p in old.players:
        if p["athlete_id"] == "100":
            p["athlete_id"] = "9999"
    old.write(raw)
    now.write(raw)
    of = lambda pid: [r["past3_games"] for r in table(options, "player_history")          # noqa: E731
                      if (r["player_id"], r["split"]) == (pid, "ALL")]
    run(options)
    assert (of("9999"), of("100")) == ([], ["0"])
    now.rosters.append(World.roster_row("3", "9999", "G"))
    now.write(raw)
    run(options)
    assert of("9999") == ["4"]
    (raw / "rosters_2027.csv").unlink()
    run(options)
    assert (of("9999"), of("100")) == ([], ["0"])


def test_ids_with_decimals_and_rows_without_a_team_in_the_roster(options, raw):
    w = traded(2027, "7", scheduled_days=2)
    w.write(raw)
    run(options)
    good = snapshot(options.data_dir)["fantasy_players.csv"]
    for r in w.rosters:
        r.update(athlete_id=r["athlete_id"] + ".0", team_id=r["team_id"] + ".0")
    w.rosters += [w.roster_row("", "5001", "G"), w.roster_row("NA", "5002", "G"), w.roster_row("1", "", "G"),
                  w.roster_row("31", "5003", "G"), w.roster_row("x", "5004", "G"), w.roster_row("1", "12.5", "G"),
                  w.roster_row("9", "100", "C")]                            # a second row of player 100
    w.write(raw)
    result = run(options)
    assert (result.code, result.checks.alerts) == (PUBLISHED, []), result.checks.lines()
    assert result.changed == ["sources.csv"]
    assert snapshot(options.data_dir)["fantasy_players.csv"] == good


@pytest.mark.parametrize("damage, reason", [
    (Path.unlink, "is not in the raw folder"),
    (break_file, "lacks the columns athlete_id"),
    (lambda path: path.write_text(path.read_text().splitlines()[0]), "is empty"),
])
def test_a_missing_or_broken_roster_file_does_not_hold_the_update(options, raw, damage, reason):
    traded(2027, "7", scheduled_days=2).write(raw)
    damage(raw / "rosters_2027.csv")
    result = run(options)
    assert result.code == PUBLISHED, result.checks.lines()
    assert result.checks.alerts == [NO_ROSTER.format(f"rosters_2027.csv {reason}")]
    assert team_of(options) == "T1"
    assert "rosters" not in {r["kind"] for r in table(options, "sources")}


@pytest.mark.parametrize("change, reason", [
    (lambda w: [r.update(team_id="") for r in w.rosters], "lists 0 players for T1, not 10 to 25 (and 29 more teams are wrong)"),
    (lambda w: w.rosters.__delitem__(slice(None, None, 2)), "lists 5 players for T1, not 10 to 25 (and 29 more teams are wrong)"),
    (lambda w: w.rosters.extend(w.roster_row("5", str(6000 + i), "G") for i in range(49)), "lists 60 players for T5, not 10 to 25"),
    (lambda w: rotate(w.rosters), "has fewer than half of its players on the team of their latest game"),
])
def test_a_roster_file_that_cannot_be_right_does_not_count(options, raw, change, reason):
    w = traded(2027, "7", scheduled_days=2)
    change(w)
    w.write(raw)
    result = run(options)
    assert result.code == PUBLISHED, result.checks.lines()
    assert result.checks.alerts == [NO_ROSTER.format(f"rosters_2027.csv {reason}")]
    players = table(options, "fantasy_players")
    assert len(players) == 240 and team_of(options) == "T1"                 # only those with a game
    assert "rosters" not in {r["kind"] for r in table(options, "sources")}
    assert (raw / "rosters_2027.csv").exists()


def test_rosters_before_opening_night(options, raw):
    """The coming season's file as soon as there is one. Until then this season's, without an alert."""
    traded(2026, "6").write(raw)
    coming = traded(2027, "7", days=0, scheduled_days=3)
    coming.write(raw)
    World(2025).write(raw)
    options.today = date(2026, 10, 19)
    result = run(options)
    assert (result.code, result.checks.alerts, team_of(options)) == (PUBLISHED, [], "T7"), result.checks.lines()
    players = table(options, "fantasy_players")
    assert {(r["season"], r["games"], r["last_season_games"], r["missed"]) for r in players} == {
        ("2026", "4", "4", ""), ("2026", "0", "0", "")}
    assert [r["season"] for r in table(options, "sources") if r["kind"] == "rosters"] == ["2027"]

    rotate(coming.rosters)
    coming.write(raw)
    result = run(options)
    assert (result.code, team_of(options)) == (PUBLISHED, "T6"), result.checks.lines()
    assert result.checks.alerts == ["The rosters of 2026-27 cannot be used yet: rosters_2027.csv has fewer than half "
                                    "of its players on the team of their latest game"]
    assert {r["missed"] for r in table(options, "fantasy_players")} == {""}
    assert [r["season"] for r in table(options, "sources") if r["kind"] == "rosters"] == ["2026"]

    (raw / "rosters_2027.csv").unlink()
    result = run(options)
    assert (result.checks.alerts, team_of(options)) == ([], "T6")

    (raw / "rosters_2026.csv").unlink()
    result = run(options)
    assert (result.code, len(result.checks.alerts), team_of(options)) == (PUBLISHED, 1, "T1")


def test_rosters_before_the_new_schedule_exists(options, raw):
    World(2025).write(raw)
    traded(2026, "6").write(raw)
    (raw / "nba_schedule_2027.csv").unlink()
    options.today = date(2026, 8, 1)
    result = run(options)
    assert (result.code, result.checks.alerts, team_of(options)) == (PUBLISHED, [], "T6"), result.checks.lines()


# -- checks of the finished tables ---------------------------------------------------------------


@pytest.fixture
def finished(options, config):
    """The published tables, as the checks see them. The list of player games holds both seasons."""
    run(options)
    columns = settings.table_columns(list(config.scoring))
    tables = {t: [] for t in columns}
    for t in columns:
        for path in sorted(options.data_dir.glob(publish.file_for(t, "*"))):
            with path.open(encoding="utf-8", newline="") as f:
                tables[t] += list(csv.reader(f))[1:]
    return columns, tables


@pytest.mark.parametrize("table, change, check, message", [
    ("player_games", lambda rows: rows.pop(), "Values in range", "player_games do not add up to player_seasons"),
    ("player_games", lambda rows: rows.append(rows[0]), "No duplicates", "player_games: 2026 202600001 100 appears"),
    ("player_games", lambda rows: rows[0].__setitem__(16, "31"), "Values in range", "do not add up"),
    ("player_games", lambda rows: rows[0].__setitem__(10, "?") or rows[0].__setitem__(16, "900"),
     "Values in range", "player_games: min is 900"),
    ("team_games", lambda rows: rows.append(rows[-1]), "No duplicates", "team_games: 202700060"),
    ("team_games", lambda rows: rows.pop(), "Values in range", "the rows of game 202700060 are not two that mirror"),
    ("team_games", lambda rows: rows.__delitem__(slice(0, 2)), "Values in range", "add up to team_seasons for 2026 REG 1"),
    ("team_games", lambda rows: rows[0].__setitem__(9, "99"), "Values in range", "game 202600001 are not two"),
    ("team_games", lambda rows: rows[0].__setitem__(6, "NEUTRAL"), "Values in range", "game 202600001 are not two"),
    ("team_games", lambda rows: rows[0].__setitem__(1, "POST"), "Values in range", "game 202600001 are not two"),
    ("team_games", lambda rows: rows[0].__setitem__(8, "T9"), "Values in range", "game 202600001 are not two"),
    ("team_games", lambda rows: [r.__setitem__(slice(9, 11), r[10:8:-1]) for r in rows[:2]],
     "Values in range", "add up to team_seasons for 2026 REG 1"),                      # the wrong team won
    ("team_games", lambda rows: rows.insert(0, rows.pop()), "Values in range", "not in order"),
    ("team_games", lambda rows: rows.extend([rows.pop(0) for _ in range(120)]), "Values in range", "not in order"),
    ("team_games", lambda rows: rows[0].__setitem__(11, "50"), "Values in range", "impossible totals for T1 in game 202600001"),
    ("team_games", lambda rows: rows[0].__setitem__(11, "43"), "Values in range", "impossible totals for T1 in game 202600001"),
    ("team_games", lambda rows: rows[0].__setitem__(11, "53"), "Values in range", "game 202600001 are not two"),
    ("team_games", lambda rows: [r.__setitem__(11, "53") for r in rows[:2]], "Values in range", "for 2026 REG 1: pace"),
    ("team_games", lambda rows: rows[0].__setitem__(13, ""), "Values in range", "impossible totals for T1 in game 202600001"),
    ("team_games", lambda rows: rows[0].__setitem__(slice(11, 25), [""] * 14), "Values in range", "impossible totals for T1"),
    ("team_games", lambda rows: rows[0].__setitem__(slice(11, 28), [""] * 17), "Values in range", "game 202600001 are not two"),
    ("team_games", lambda rows: [r.__setitem__(slice(11, 28), [""] * 17) for r in rows[:2]],
     "Values in range", "for 2026 REG 1: box_games"),
    ("team_games", lambda rows: rows[0].__setitem__(25, rows[0][9] + "0"), "Values in range", "paint_pts is 1"),
    ("team_games", lambda rows: rows[0].__setitem__(25, str(int(rows[0][9]) + 1)), "Values in range", "impossible totals for T1"),
    ("team_games", lambda rows: rows[0].__setitem__(26, "-1"), "Values in range", "impossible totals for T1"),
    ("team_games", lambda rows: rows[0].__setitem__(27, "0"), "Values in range", "for 2026 REG 1: pts_off_tov_pg"),
    ("defense_by_position", lambda rows: rows[0].__setitem__(-3, "-1"), "Values in range", "fta_pg is -1"),
    ("defense_by_position", lambda rows: rows[0].__setitem__(-1, "-1"), "Values in range", "td is -1"),
    ("schedule", lambda rows: rows.pop(0), "Values in range", "same number of final games"),
    ("schedule", lambda rows: rows.append(rows[-1]), "No duplicates", "schedule"),
    ("fantasy_players", lambda rows: rows.append(rows[0]), "No duplicates", "fantasy_players: 100 appears"),
    ("fantasy_players", lambda rows: rows[0].__setitem__(11, "999"), "Values in range", "mix_pts is 999"),
    ("player_history", lambda rows: rows.append(rows[0]), "No duplicates", "player_history: 100 ALL appears"),
    ("player_history", lambda rows: rows[0].__setitem__(5, "200000"), "Values in range", "now_min is 200000"),
    ("player_history", lambda rows: rows[0].__setitem__(24, "1"), "Values in range", "for 100 ALL"),
    ("player_history", lambda rows: rows.pop(1), "Values in range", "agree with player_games for 100 HOME"),
    ("player_history", lambda rows: rows.append(["2027", "101", "X", "T1", *["0"] * 72]), "Values in range", "for 101 T1"),
])
def test_a_wrong_table_fails_a_check(finished, table, change, check, message):
    columns, tables = finished
    good, bad = checks.Checks(), checks.Checks()
    checks.check_tables(good, columns, tables)
    assert good.ok, good.lines()
    change(tables[table])
    checks.check_tables(bad, columns, tables)
    assert any(message in m for m in bad.failures[check]), bad.lines()


def test_one_more_or_less_in_any_total_is_found(finished):
    """Without the second method: every total of a team's game counts in team_seasons, and every one of a player's
    history in player_games."""
    columns, tables = finished

    def messages(check, row, i, more):
        found, good = checks.Checks(), row[i]
        row[i] = str(int(good) + more)
        check(found, columns, tables)
        row[i] = good
        return found.failures["Values in range"]
    row = tables["team_games"][-1]
    for i, column in enumerate(columns["team_games"][11:], start=11):
        for more in (1, -1):
            found = messages(checks._check_team_games, row, i, more)
            text = "impossible totals" if column in ("minutes", "reb", "oreb", "dreb") else "to team_seasons for 2027 REG 0: "
            assert any(text in m for m in found), (column, more, found)
    row = tables["player_history"][0]
    assert len(row) == 76
    for i in range(4, 76):
        assert messages(checks._check_history, row, i, 1) == ["player_history does not agree with player_games for 100 ALL"]
    assert messages(checks._check_team_games, tables["team_games"][-1], 11, 0) == messages(checks._check_history, row, 4, 0) == []


@pytest.mark.parametrize("tens, dd, td", [(1, 0, 0), (2, 1, 0), (3, 1, 1), (4, 1, 1), (5, 1, 1)])
def test_double_doubles_and_triple_doubles_in_the_history(finished, tens, dd, td):
    """A game with ten or more in so many of the five statistics, against the history that belongs to it."""
    columns, tables = finished
    game = dict(zip(columns["player_games"], tables["player_games"][-1]))
    player, five, more = game["player_id"], ("pts", "reb", "ast", "stl", "blk"), Counter()
    for i, stat in enumerate(five):
        more[stat] = (10 if i < tens else 9) - int(game[stat])
    before = sum(int(game[stat]) >= 10 for stat in five)
    more["dd"], more["td"] = dd - (before > 1), td - (before > 2)
    tables["player_games"][-1] = [str(int(v) + more[c]) if c in five else v for c, v in game.items()]
    where = {"ALL", game["home_away"], next(t[1] for t in tables["teams"] if t[0] == game["opponent_id"])}
    rows = [r for r in tables["player_history"] if r[1] == player and r[3] in where]
    assert len(rows) == 3
    for row in rows:
        for stat, n in more.items():
            i = columns["player_history"].index(f"now_{stat}")
            row[i] = str(int(row[i]) + n)
    found = checks.Checks()
    checks._check_history(found, columns, tables)
    assert found.ok, found.lines()


def test_a_changed_scoring_file_applies_to_every_season(options, config_dir):
    run(options)
    old = table(options, "player_seasons")
    path = config_dir / "fantasy_scoring.csv"
    path.write_text(path.read_text().replace("ast,,2", "ast,,3"))
    assert run(options).code == PUBLISHED
    new = table(options, "player_seasons")
    assert {r["season"] for r in new} == {"2026", "2027"}
    for a, b in zip(old, new, strict=True):
        assert float(b["fp_ESPN_Points_pg"]) == pytest.approx(float(a["fp_ESPN_Points_pg"]) + float(a["ast_pg"]), abs=0.02)


# -- faults that a review found ------------------------------------------------------------------


def test_the_scoring_file_as_excel_saves_it(options, config_dir):
    run(options)
    path = config_dir / "fantasy_scoring.csv"
    text = "".join(line + ",\n" for line in path.read_text().splitlines()) + ",,,\n"
    path.write_bytes(b"\xef\xbb\xbf" + text.replace("pts,", "PTS ,").replace("\n", "\r\n").encode())
    result = run(options)
    assert result.code == NOTHING_NEW, result.checks.lines()


def test_a_vanished_season_is_not_mistaken_for_the_off_season(options, raw):
    World(2025).write(raw)
    run(options)
    before = snapshot(options.data_dir)
    (raw / "nba_schedule_2027.csv").unlink()
    result = run(options)
    assert result.code == HELD
    assert "went back from 2027 to 2026" in result.checks.failures["Sources"][0]
    assert snapshot(options.data_dir) == before


def test_new_games_do_not_hide_lost_ones(options, raw):
    run(options)
    w = World(2027, days=6)
    lost = w.games.pop(0)["game_id"]
    w.write(raw)
    options.today = date(2026, 11, 1)
    result = run(options)
    assert result.code == HELD, lost
    assert result.checks.failures["No shrinking"] == [
        "2027: games are missing since the last update: T1 3 instead of 4, T16 3 instead of 4"]
    options.allow_fewer = True
    assert run(options).code == PUBLISHED


def test_a_corrected_date_does_not_hold_the_update(options, raw):
    w = World(2027, start=date(2026, 10, 27))
    options.today = date(2026, 11, 5)
    w.write(raw)
    assert run(options).code == PUBLISHED
    w.game(20).update(game_date="2026-11-01", date="2026-11-02T00:30Z", game_date_time="2026-11-01T19:30:00.000-0500")
    w.write(raw)
    result = run(options)
    assert result.code == PUBLISHED, result.checks.lines()


def test_a_game_without_a_result_is_an_alert(options, raw):
    options.today = date(2026, 10, 29)                      # yesterday's games may still be on their way
    assert run(options).checks.alerts == []
    options.today = date(2026, 10, 30)
    late = "Games since 2026-10-28 still have no result. The source may be late."
    assert run(options).checks.alerts == [late]
    options.today = date(2026, 10, 31)                      # the same words every day: one alert, not many
    assert run(options).checks.alerts == [late]


def test_one_game_that_never_gets_a_result_can_be_accepted(options, raw, config_dir):
    w = World(2027)
    w.game().update(status_type_name="STATUS_SCHEDULED", status_type_state="pre", status_type_completed="false")
    gid = w.game()["game_id"]
    w.players = [p for p in w.players if p["game_id"] != gid]
    w.teams = [t for t in w.teams if t["game_id"] != gid]
    w.write(raw)
    result = run(options)
    assert result.code == PUBLISHED and len(result.checks.alerts) == 1
    assert table(options, "known_gaps")[0]["problem"] == "no result"
    with (config_dir / "known_source_errors.csv").open("a") as f:
        f.write(result.checks.new_errors[0] + "\n")
    result = run(options)
    assert (result.code, result.checks.alerts) == (PUBLISHED, [])


def test_a_season_that_does_not_start_or_stops_is_an_alert(options, raw):
    World(2025).write(raw)
    (raw / "nba_schedule_2027.csv").unlink()
    options.today = date(2026, 10, 25)
    assert run(options).checks.alerts == []
    options.today = date(2026, 11, 1)
    assert "no new game since 2025-10-26" in run(options).checks.alerts[0]
    options.today = date(2026, 6, 10)
    assert "no new game since 2025-10-26" in run(options).checks.alerts[0]
    options.today = date(2026, 6, 11)
    assert run(options).checks.alerts == []


def test_a_schedule_without_games_left_is_an_alert(options, raw):
    w = World(2027, start=date(2027, 3, 26))
    w.write(raw)
    message = "The schedule has no games left to play, although the season is not over."
    options.today = date(2027, 4, 5)
    assert run(options).checks.alerts == [message]
    options.today = date(2027, 4, 6)
    assert run(options).checks.alerts == []


def test_a_second_id_of_a_player_is_an_alert(options, raw, config_dir):
    w = World(2027, scheduled_days=2)
    for p in w.players:
        if p["athlete_id"] == "100":
            p["athlete_id"] = "9001"                        # his name in 2026 belongs to ID 100
    w.write(raw)
    result = run(options)
    assert result.code == PUBLISHED and len(result.checks.alerts) == 1
    assert "config/player_id_fixes.csv: 9001,100,Player 100 (another" in result.checks.alerts[0]
    path = config_dir / "player_id_fixes.csv"
    header = path.read_text()
    path.write_text(header + "9001,9001,Player 100\n")       # another player of that name
    result = run(options)
    assert (result.code, result.checks.alerts) == (NOTHING_NEW, [])
    assert {r["player_id"] for r in table(options, "player_seasons") if r["player"] == "Player 100"} == {"100", "9001"}
    path.write_text(header + "9001,100,Player 100\n")
    assert run(options).checks.alerts == []
    assert {r["player_id"] for r in table(options, "player_seasons") if r["player"] == "Player 100"} == {"100"}


def test_listed_corrections_reach_both_methods(options, raw, config_dir):
    w = World(2027, days=6, scheduled_days=2)
    options.today = date(2026, 11, 2)
    gid, other = w.game()["game_id"], w.game(60)["game_id"]
    w.players += [w.line(gid, "1", "9901", "G", 4), {**w.line(gid, "1", "9902", "G", 4), "did_not_play": "true"}]
    w.write(raw)
    with (config_dir / "player_line_fixes.csv").open("a") as f:
        f.write(f"{gid},9901,0\n{gid},9902,1\n")
    with (config_dir / "game_date_fixes.csv").open("a") as f:
        f.write(f"{other},{w.game(60)['game_date']},2026-10-27\n")
    result = run(options)
    assert (result.code, result.checks.alerts) == (PUBLISHED, []), result.checks.lines()
    assert {r["player_id"] for r in table(options, "player_seasons") if r["player_id"].startswith("99")} == {"9902"}


def test_too_many_new_errors_in_total_hold_the_update(options, raw):
    w = World(2027, days=12)
    options.today = date(2026, 11, 12)
    for day in range(11):                                   # one game on each of 11 dates
        w.players.remove(w.player_rows(w.game(15 * day)["game_id"])[7])
    w.write(raw)
    result = run(options)
    assert result.code == HELD
    assert len(result.checks.failures["Points add up"]) == len(result.checks.new_errors) == 11


def test_new_position_labels_hold_the_update(options, raw):
    w = World(2027)
    for p in w.players:
        if p["athlete_position_abbreviation"] == "C":
            p["athlete_position_abbreviation"] = "BIG"
    w.write(raw)
    result = run(options)
    assert result.code == HELD and "position labels" in result.checks.failures["Values in range"][0]


def test_damaged_files_are_repaired_and_other_files_kept(options):
    run(options)
    good = snapshot(options.data_dir)
    for name in ("player_seasons.csv", "defense_by_position.csv"):
        path = options.data_dir / name
        path.write_text("".join(line for line in path.read_text().splitlines(True) if not line.startswith("2026")))
    (options.data_dir / "player_months" / "player_months_2026.csv").unlink()
    games = options.data_dir / "player_games"
    (games / "player_games_2026.csv").write_bytes((games / "player_games_2026.csv").read_bytes()[:5000])
    (games / "player_games_2027.csv").unlink()
    (games / "mine.csv").write_text("keep\n")
    (options.data_dir / "team_form.csv").write_text("nonsense\n")
    (options.data_dir / "mine.csv").write_text("keep\n")
    assert run(options).code == PUBLISHED
    now = snapshot(options.data_dir)
    assert now.pop("mine.csv") == now.pop("player_games/mine.csv") == b"keep\n"
    del now["status.csv"], good["status.csv"]
    assert now == good


def test_a_few_new_errors_are_published_with_an_alert(options, raw, config_dir):
    w = World(2027)
    for index in (0, 1, 15):                                # two games on one date, one on another
        w.players.remove(w.player_rows(w.game(index)["game_id"])[7])
    w.write(raw)
    result = run(options)
    assert result.code == PUBLISHED, result.checks.lines()
    assert [g["effect"] for g in table(options, "known_gaps")] == ["New, not reviewed yet"] * 3
    assert len(result.checks.alerts) == 3

    w.players.remove(w.player_rows(w.game(2)["game_id"])[7])  # a third game on the first date
    w.write(raw)
    result = run(options)
    assert result.code == HELD
    assert len(result.checks.failures["Points add up"]) == 3

    lines = result.checks.lines()                           # the lines offered for the list do clear it
    offered = lines[lines.index("To accept the source errors, add to config/known_source_errors.csv:") + 1:]
    with (config_dir / "known_source_errors.csv").open("a") as f:
        f.write("\n".join(offered) + "\n")
    result = run(options)
    assert (result.code, result.checks.alerts, result.checks.new_errors) == (PUBLISHED, [], [])
    assert {g["effect"] for g in table(options, "known_gaps")} == {"Player statistics kept as the source gives them"}


def test_source_text_cannot_start_a_line_of_the_log(options, raw):
    w = World(2027)
    gid = w.game()["game_id"]
    w.player_rows(gid)[0].update(athlete_display_name="A\n::add-mask::x", minutes="abc")
    w.write(raw)
    assert not [line for line in run(options).checks.lines() if "\n" in line or line.startswith("::")]


def test_both_methods_agree_on_every_kind_of_fault(options, raw, monkeypatch):
    """One fault in each of many games: published, listed as known gaps, and calculated the same twice."""
    monkeypatch.setattr(settings, "MAX_NEW_ERRORS_PER_DATE", 99)
    monkeypatch.setattr(settings, "MAX_NEW_ERRORS", 99)
    w = World(2027, days=6, scheduled_days=2)
    options.today = date(2026, 11, 2)
    games = iter(list(w.games))

    def next_game():
        g = next(games)
        return g, g["game_id"], g["home_id"], g["away_id"]

    for column, value in (("athlete_id", ""), ("team_id", "99"), ("minutes", "12.5"), ("points", "nan"),
                          ("assists", "inf"), ("steals", "abc"), ("fouls", ""), ("points", "1"),
                          ("athlete_position_abbreviation", "BIG")):
        _, gid, home, _ = next_game()
        w.player_rows(gid, home)[2][column] = value
    _, gid, home, _ = next_game()                                          # the same player twice
    w.players.append({**w.player_rows(gid, home)[3], "points": "50"})
    for column, value in (("team_id", "99"), ("assists", "1.5"), ("assists", ""), ("field_goals_made", ""),
                          ("field_goals_made", "3"), ("points_in_paint", "12.5"), ("points_in_paint", "-1"),
                          ("fast_break_points", "400"), ("turnover_points", "")):
        _, gid, _, away = next_game()
        w.team_row(gid, away)[column] = value
    _, gid, home, _ = next_game()
    w.teams.append({**w.team_row(gid, home), "assists": "99"})             # the same team twice
    for sides in ((0,), (0, 1)):                                           # team rows gone
        g, gid, *ids = next_game()
        w.teams = [t for t in w.teams if (t["game_id"], t["team_id"]) not in [(gid, ids[i]) for i in sides]]
    for sides in ((1,), (0, 1)):                                           # players gone
        g, gid, *ids = next_game()
        w.players = [p for p in w.players if (p["game_id"], p["team_id"]) not in [(gid, ids[i]) for i in sides]]
    g, gid, home, away = next_game()                                       # players gone, team row off or blank
    w.players = [p for p in w.players if p["game_id"] != gid]
    w.team_row(gid, home)["field_goals_made"] = "3"
    g, gid, home, away = next_game()
    w.players = [p for p in w.players if p["game_id"] != gid]
    w.team_row(gid, home)["assists"] = ""
    g, gid, *_ = next_game()                                               # nothing but the score
    w.players = [p for p in w.players if p["game_id"] != gid]
    w.teams = [t for t in w.teams if t["game_id"] != gid]
    g, *_ = next_game()                                                    # statistics, but not in the schedule
    w.games.remove(g)
    for change in ({"home_score": "0", "away_score": "0"}, {"home_score": "100", "away_score": "100"},
                   {"home_score": "nan"}, {"home_score": ""}, {"status_period": "5"}, {"status_period": "6"},
                   {"status_period": ""}, {"status_type_name": "STATUS_NEW"},
                   {"status_type_name": "STATUS_SUSPENDED"}, {"status_type_name": "STATUS_POSTPONED"}):
        next_game()[0].update(change)
    for team_minutes in ("55", "80"):                                      # overtime missing in the schedule
        _, gid, home, away = next_game()
        for team in (home, away):
            w.player_rows(gid, team)[0]["minutes"] = team_minutes
    _, gid, home, _ = next_game()                                          # only one team's minutes say overtime
    w.player_rows(gid, home)[0]["minutes"] = "55"
    w.games[-1]["status_type_name"], w.games[-1]["status_type_state"] = "STATUS_SUSPENDED", "in"
    w.games[-20]["status_type_name"], w.games[-20]["status_type_state"] = "STATUS_IN_PROGRESS", "in"
    w.write(raw)

    result = run(options)
    assert result.checks.failures["Second method"] == []
    assert result.code == PUBLISHED, result.checks.lines()
    found = {g["problem"] for g in table(options, "known_gaps")}
    assert found == set(settings.PROBLEMS) - {"player listed twice", "two games on one date", "no result"}


# -- downloads -----------------------------------------------------------------------------------


@pytest.fixture
def server(raw, monkeypatch):
    """Serves the raw folder."""
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args):
            super().__init__(*args, directory=str(raw))

        def log_message(self, *args):
            pass

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setattr(source, "source_url", lambda kind, season:
                        f"http://127.0.0.1:{httpd.server_port}/{settings.source_name(kind, season)}")
    monkeypatch.setattr(source.time, "sleep", lambda s: None)
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    yield httpd
    httpd.shutdown()


def test_download_and_publish(options, raw, server, tmp_path):
    options.offline = False
    options.raw_dir = tmp_path / "downloads"
    result = run(options)
    assert result.code == PUBLISHED, result.checks.lines()
    rows = table(options, "sources")
    assert len(rows) == 7 and all(r["last_modified"].endswith("GMT") for r in rows)
    assert run(options).code == NOTHING_NEW


@pytest.mark.parametrize("error", [http.client.IncompleteRead(b""), ConnectionResetError(), TimeoutError()])
def test_a_dropped_download_is_tried_again(raw, server, tmp_path, monkeypatch, error):
    real, calls = source.urllib.request.urlopen, []

    def flaky(*args, **kwargs):
        calls.append(1)
        if len(calls) < 3:
            raise error
        return real(*args, **kwargs)

    monkeypatch.setattr(source.urllib.request, "urlopen", flaky)
    assert source.fetch("team_box", 2026, tmp_path).bytes == (raw / "team_box_2026.csv").stat().st_size
    assert len(calls) == 3


def test_an_empty_schedule_of_the_next_season_is_an_alert(options, raw, server, tmp_path):
    World(2025).write(raw)
    path = raw / "nba_schedule_2027.csv"
    path.write_text(path.read_text().splitlines()[0] + "\n")
    options.today, options.offline, options.raw_dir = date(2026, 8, 1), False, tmp_path / "downloads"
    result = run(options)
    assert result.code == PUBLISHED, result.checks.lines()
    assert result.checks.alerts == ["The schedule of 2026-27 cannot be used yet: nba_schedule_2027.csv is empty"]
    assert table(options, "status")[0]["current_season"] == "2026"


def test_downloaded_rosters(options, raw, server, tmp_path):
    """This season's file is downloaded only when the coming season's does not count, and a file of an
    earlier run does not stand in for one that is gone."""
    World(2025).write(raw)
    coming = traded(2027, "7", days=0, scheduled_days=3)
    coming.write(raw)
    options.today, options.offline, options.raw_dir = date(2026, 10, 19), False, tmp_path / "downloads"

    def rosters() -> list[str]:
        return sorted(p.name for p in options.raw_dir.glob("rosters_*"))

    result = run(options)
    assert (result.code, result.checks.alerts, team_of(options)) == (PUBLISHED, [], "T7"), result.checks.lines()
    assert rosters() == ["rosters_2027.csv"]
    (raw / "rosters_2027.csv").unlink()
    result = run(options)
    assert (result.code, result.checks.alerts, team_of(options)) == (PUBLISHED, [], "T1"), result.checks.lines()
    assert rosters() == ["rosters_2026.csv"]
    rotate(coming.rosters)
    coming.write(raw)
    result = run(options)
    assert (result.code, len(result.checks.alerts)) == (NOTHING_NEW, 1), result.checks.lines()
    assert rosters() == ["rosters_2026.csv", "rosters_2027.csv"]


def test_an_empty_schedule_of_this_season_holds_the_update(options, raw, server, tmp_path):
    options.offline, options.raw_dir = False, tmp_path / "downloads"
    run(options)
    path = raw / "nba_schedule_2027.csv"
    path.write_text(path.read_text().splitlines()[0] + "\n")
    result = run(options)
    assert result.code == HELD and "is empty" in result.checks.failures["Sources"][0]


def test_a_missing_file_holds_the_update(options, raw, server, tmp_path):
    (raw / "team_box_2026.csv").unlink()
    options.offline, options.raw_dir = False, tmp_path / "other"
    result = run(options)
    assert result.code == HELD and "team_box_2026.csv does not exist" in result.checks.failures["Sources"][0]


# -- command line --------------------------------------------------------------------------------


def test_command_line(options, capsys, config_dir):
    arguments = ["run", "--offline", "--raw", str(options.raw_dir), "--data", str(options.data_dir),
                 "--config", str(config_dir), "--today", TODAY.isoformat()]
    assert cli.main(arguments) == PUBLISHED
    assert "PASS  Second method" in capsys.readouterr().out
    (config_dir / "fantasy_scoring.csv").write_text("stat,meaning,X\npts,,a\n")
    assert cli.main(arguments) == HELD
    assert "not a number" in capsys.readouterr().out
