"""The workbook data files (CONTRACTS.md section 5.7): values, when they publish, and what a failure leaves behind.

Expected values are worked out by hand from ``matchup_world`` plus the schedule columns added below.
"""

from __future__ import annotations

import csv
import gzip
import io

import matchup_world as mw
import pytest
from matchup_world import C, OPEN_GAME, P, RB1, TIE, WEEK_3, MatchupWorld
from miniverse import QB1, read_table, rewrite, snapshot

from nflpipe import run as run_module
from nflpipe import workbook_data as wd
from nflpipe.config import load_config
from nflpipe.gates import manifest_problems
from nflpipe.publish import VOLATILE_FILES, Stage

CURRENT = ("--seasons", "current")
EXTRA = ["away_rest", "home_rest", "spread_line", "total_line", "roof"]


def with_lines(world: MatchupWorld) -> MatchupWorld:
    """Add the columns the workbook files need. Home is favored by 3.5 everywhere except in the tie (a pick'em)."""
    world.schedule_columns += EXTRA
    for game in world.games:
        game.update(away_rest=7, home_rest=6, spread_line="3.5", total_line="44.5", roof="outdoors")
    world.game(TIE)["spread_line"] = "0"
    world.game(WEEK_3[0]).update(spread_line="", total_line="", roof="")
    return world.apply()


@pytest.fixture
def world(project, upstream):
    return with_lines(MatchupWorld(project, upstream))


@pytest.fixture
def done(project, world):
    """The same world with every played game scored: nothing for the check to report."""
    world.finish(OPEN_GAME, 21, 14).apply()
    return world


def files(project) -> dict[str, bytes]:
    return {f: (project.data / f).read_bytes() for f in wd.FILES if (project.data / f).is_file()}


def player_games(data: bytes) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(gzip.decompress(data).decode("utf-8"), newline="")))


def about(project) -> dict[str, str]:
    (row,) = read_table(project.data / wd.ABOUT)
    return row


def recorded(project) -> dict[str, str]:
    (row,) = read_table(project.data / wd.CHECK_FILE)
    return row


def changed(before, after) -> set[str]:
    return {f for f in before.keys() | after.keys() if before.get(f, (None,))[0] != after.get(f, (None,))[0]}


def clock(monkeypatch, text: str) -> None:
    monkeypatch.setattr(run_module, "utc_now", lambda: text)


# ---- content -------------------------------------------------------------------------------

def test_the_first_publish_creates_the_folder_and_lists_the_files(project, done):
    assert not project.data.exists()
    assert project.run() == 0
    manifest = {r["file"]: r for r in read_table(project.data / "manifest.csv")}
    assert {(f, manifest[f]["kind"], manifest[f]["season"], manifest[f]["rows"], manifest[f]["columns"])
            for f in wd.FILES} == {(wd.PLAYER_GAMES, "workbook", "", "27", "31"), (wd.GAMES, "workbook", "", "9", "19"),
                                   (wd.ABOUT, "workbook", "", "1", "8")}
    assert recorded(project) == dict(gate_id="WB-DATA", gate=wd.GATE_NAME, severity="advisory", result="PASS",
                                     detail="27 player games and 9 scheduled games")
    assert "workbook files" not in read_table(project.data / "run_log.csv")[-1]["notes"]
    assert project.check() == 0


def test_an_existing_data_folder_gains_the_files_and_nothing_else_changes(project, done):
    assert project.run() == 0
    for f in (*wd.FILES, wd.CHECK_FILE):
        (project.data / f).unlink()
    (project.data / "workbook").rmdir()
    rewrite(project.data / "manifest.csv", lambda h, rows: [r for r in rows if "workbook" not in r[0]])
    before = snapshot(project.data)
    assert project.check() == 0                              # nothing published yet is not an error
    assert project.run(*CURRENT) == 0
    assert changed(before, snapshot(project.data)) - VOLATILE_FILES == {*wd.FILES, wd.CHECK_FILE}
    assert project.check() == 0


def test_player_games_by_hand(project, done):
    assert project.run() == 0
    rows = player_games(files(project)[wd.PLAYER_GAMES])
    metrics = wd.scoring_metrics(load_config(project.config))
    assert list(rows[0]) == wd.PLAYER_ID_HEADER + metrics + ["published_points", "data_season", "built_no"]
    assert {(r["data_season"], r["built_no"]) for r in rows} == {(str(C), about(project)["player_built_no"])}
    assert all(value != "" for r in rows for value in r.values())
    assert mw.CB3 not in {r["player_id"] for r in rows}      # no individual defenders
    assert mw.K2 in {r["player_id"] for r in rows}
    order = [(int(r["season"]), int(r["week"])) for r in rows]
    assert order == sorted(order, reverse=True)
    (qb,) = [r for r in rows if (r["season"], r["week"], r["player_id"]) == (str(P), "1", QB1)]
    assert [qb[c] for c in wd.PLAYER_ID_HEADER] == [str(P), "1", "REG", QB1, "Q. Back", "QB", "KC", "LV", "Away"]
    assert (qb["passing_yards"], qb["dst_points_allowed"], qb["published_points"]) == ("310", "0", "24.4")
    assert {r["venue"] for r in rows if r["season_type"] == "POST"} == {"Neutral"}


def test_games_by_hand(project, world):
    assert project.run() == 0
    lines = files(project)[wd.GAMES].decode().splitlines()
    assert lines[0] == ("season,week,season_type,game_type,gameday,gametime,away,home,neutral,away_score,home_score,"
                        "away_rest,home_rest,away_spread,home_spread,total_line,roof,last_day_no,built_no")
    end = f",{C}0918,{about(project)['games_built_no']}"           # the same in every row
    assert all(x.endswith(end) for x in lines[1:])
    lines = [x.removesuffix(end) for x in lines]
    assert lines[1] == f"{P},1,REG,REG,{P}-09-07,20:20,KC,LV,0,20,17,7,6,3.5,-3.5,44.5,outdoors"      # OAK is LV
    assert lines[2] == f"{P},2,POST,SB,{C}-02-08,18:30,LV,KC,1,3,30,7,6,3.5,-3.5,44.5,outdoors"
    assert f"{C},2,REG,REG,{C}-09-17,09:30,BUF,MIA,1,20,20,7,6,0,0,44.5,outdoors" in lines
    assert f"{C},3,REG,REG,{C}-09-24,16:25,BUF,KC,0,,,7,6,,,," in lines                              # nothing known yet
    assert len(lines) == 1 + len(world.games)


def test_a_season_after_the_newest_statistics_is_listed(project, done):
    done.games.append({**done.game(WEEK_3[1]), "game_id": "next", "season": C + 1, "week": 1})
    done.apply()
    assert project.run() == 0
    assert read_table(project.data / wd.GAMES)[-1]["season"] == str(C + 1)
    assert (about(project)["data_season"], about(project)["data_week"]) == (str(C), "2")


def test_a_played_game_without_a_score_is_named_and_does_not_stop_the_publish(project, world):
    assert project.run() == 0
    r = recorded(project)
    assert r["result"] == "WARN"
    assert r["detail"].endswith(f"1 game(s) with player statistics have no score in the schedule yet: "
                                f"{C} week 2 KC at LV")
    assert "workbook files: WB-DATA WARN" in read_table(project.data / "run_log.csv")[-1]["notes"]
    assert set(files(project)) == set(wd.FILES)
    # Points allowed are not known yet: 0 would earn the shutout bonus when the workbook scores the row.
    (dst,) = [r for r in player_games(files(project)[wd.PLAYER_GAMES])
              if (r["season"], r["week"], r["player_id"]) == (str(C), "2", "DST_KC")]
    assert dst["dst_points_allowed"] == dst["dst_points_allowed_excl_def"] == "-1"
    assert dst["dst_sacks"] == "0"
    assert project.check() == 0


# ---- when they publish ---------------------------------------------------------------------

def test_a_run_with_nothing_new_skips_however_late_it_is(project, done, monkeypatch):
    clock(monkeypatch, "2030-01-01T00:00:00Z")
    assert project.run() == 0
    assert about(project) == dict(data_season=str(C), data_week="2", last_gameday=f"{C}-09-18",
                                  built_utc="2030-01-01T00:00:00Z", player_rows="27", game_rows="9", player_built_no="20300101000000",
                                  games_built_no="20300101000000")
    before = snapshot(project.data)
    for day, seasons in ((2, "current"), (3, "all")):
        clock(monkeypatch, f"2030-01-0{day}T00:00:00Z")
        assert project.run("--seasons", seasons) == 3
        assert snapshot(project.data) == before
    assert project.run("--force") == 0                       # a forced publish does not pretend that data changed
    assert about(project)["built_utc"] == "2030-01-01T00:00:00Z"


def test_built_utc_moves_with_a_new_line(project, done, monkeypatch):
    clock(monkeypatch, "2030-01-01T00:00:00Z")
    assert project.run() == 0
    before = snapshot(project.data)
    done.game(WEEK_3[1])["spread_line"] = "-1"
    done.apply()
    clock(monkeypatch, "2030-01-02T00:00:00Z")
    assert project.run(*CURRENT) == 0
    assert changed(before, snapshot(project.data)) - VOLATILE_FILES == {wd.GAMES, wd.ABOUT}
    assert about(project)["built_utc"] == "2030-01-02T00:00:00Z"
    assert (about(project)["player_built_no"], about(project)["games_built_no"]) == ("20300101000000", "20300102000000")
    assert project.check() == 0
    assert project.run(*CURRENT) == 3


def test_files_without_the_columns_about_themselves_are_renewed_once(project, done, monkeypatch):
    """The files as pipeline 1.4.0 first wrote them."""
    clock(monkeypatch, "2030-01-01T00:00:00Z")
    assert project.run() == 0
    before = snapshot(project.data)
    for f in wd.FILES:
        data = files(project)[f]
        header, *rows = csv.reader(io.StringIO((gzip.decompress(data) if f.endswith(".gz") else data).decode(), newline=""))
        short = wd.csv_bytes(header[:-2], [r[:-2] for r in rows])
        (project.data / f).write_bytes(wd.compress(short) if f.endswith(".gz") else short)
    clock(monkeypatch, "2030-01-02T00:00:00Z")
    assert project.run(*CURRENT) == 0
    assert changed(before, snapshot(project.data)) - VOLATILE_FILES == set(wd.FILES)
    assert (about(project)["player_built_no"], about(project)["games_built_no"]) == ("20300102000000",) * 2
    assert project.check() == 0 and project.run(*CURRENT) == 3


def test_a_config_only_run_renews_the_points(project, done, monkeypatch):
    clock(monkeypatch, "2030-01-01T00:00:00Z")
    assert project.run() == 0
    before = files(project)
    mw.set_weight(project, "rushing_yards", 0.2)
    clock(monkeypatch, "2030-01-02T00:00:00Z")
    assert project.run(*CURRENT) == 0
    after = files(project)
    assert after[wd.GAMES] == before[wd.GAMES]
    assert about(project)["built_utc"] == "2030-01-02T00:00:00Z"
    assert about(project)["games_built_no"] == "20300101000000"
    points = {r["published_points"] for r in player_games(after[wd.PLAYER_GAMES])
              if (r["player_id"], r["season"], r["week"]) == (RB1, str(C), "1")}
    assert points == {"16"}                                  # 80 yards
    assert project.check() == 0

    mw.set_weight(project, "rushing_yards", 0.3, league="Custom")      # another league: a publish, but not of these
    assert project.run(*CURRENT) == 0
    assert files(project) == after


def test_the_same_input_gives_the_same_bytes_and_other_packing_is_not_new(project, done, monkeypatch):
    assert project.run() == 0
    packed = files(project)[wd.PLAYER_GAMES]
    text = gzip.decompress(packed)
    assert wd.compress(text) == packed and packed[3:8] == bytes(5)     # no name flag and no time
    other = gzip.compress(text, 1, mtime=5)
    assert other != packed
    (project.data / wd.PLAYER_GAMES).write_bytes(other)
    before = snapshot(project.data)
    assert project.run() == 3
    assert snapshot(project.data) == before


# ---- failures ------------------------------------------------------------------------------

@pytest.mark.parametrize("damage, reason", [
    (lambda w: w.schedule_columns.remove("spread_line"), "games.csv has only blanks in away_spread, home_spread"),
    (lambda w: w.game(WEEK_3[0]).update(home_rest=""), f"blank numbers in games.csv: 1 ({C} week 3 BUF at KC home_rest)"),
    (lambda w: w.game(WEEK_3[0]).update(away_team="XYZ"), "unknown team codes in games.csv: 1 (XYZ)"),
    (lambda w: w.games.append({**w.game(WEEK_3[0])}), f"the schedule has two games of BUF in {C} week 3"),
])
def test_files_that_fail_keep_the_last_published_copy(project, done, damage, reason):
    assert project.run() == 0
    before = files(project)
    damage(done)
    done.players[C][2]["rushing_yards"] = 81                  # the rest of the data still goes out
    done.apply()
    assert project.run(*CURRENT) == 0
    r = recorded(project)
    assert r["result"] == "FAIL" and reason in r["detail"] and r["detail"].endswith(wd.KEPT)
    assert files(project) == before
    assert "workbook files: WB-DATA FAIL" in read_table(project.data / "run_log.csv")[-1]["notes"]
    assert manifest_problems(project.data)[1] == []
    assert project.check() == 0                              # the kept copy rightly differs from the new season files
    assert project.run(*CURRENT) == 3                        # and is not published again and again


def test_a_failure_before_the_first_publish_creates_no_file(project, done, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("/srv/private/file.csv")
    monkeypatch.setattr(wd, "build", boom)
    assert project.run() == 0
    assert files(project) == {}
    assert recorded(project)["detail"] == ("the files could not be built or checked (RuntimeError); "
                                           "no workbook files are published yet")
    assert project.check() == 0


def test_without_the_league_there_is_nothing_to_build(project, upstream):
    with_lines(MatchupWorld(project, upstream, league=False))
    assert project.run() == 0
    assert files(project) == {}
    assert recorded(project)["result"] == "WARN" and wd.NO_LEAGUE in recorded(project)["detail"]


# ---- the check finds each kind of mistake --------------------------------------------------

def set_cell(row: int, column: str, value: str):
    def change(header, rows):
        rows[row][header.index(column)] = value
        return rows
    return change


DAMAGE = {
    "row count": (wd.PLAYER_GAMES, lambda h, rows: rows[1:], "player_games.csv.gz has 26 rows, the season files 27"),
    "blank number": (wd.PLAYER_GAMES, set_cell(0, "passing_yards", ""), "blank numbers in player_games.csv.gz: 1"),
    "duplicate": (wd.PLAYER_GAMES, lambda h, rows: [rows[1], *rows[1:]], "duplicate player games: 1"),
    "team": (wd.PLAYER_GAMES, set_cell(0, "team", "OAK"), "unknown team codes in player_games.csv.gz: 1 (OAK)"),
    "points": (wd.PLAYER_GAMES, set_cell(0, "published_points", "99"), "points that differ from scored: 1"),
    "statistic": (wd.PLAYER_GAMES, set_cell(0, "passing_yards", "1234"), "statistics that differ from player_week: 1"),
    "venue": (wd.PLAYER_GAMES, set_cell(0, "venue", "Nowhere"), "another opponent or venue than games.csv: 1"),
    "game count": (wd.GAMES, lambda h, rows: rows[:-1], "games.csv has 8 rows, the schedule 9"),
    "game team": (wd.GAMES, set_cell(-1, "home", "SD"), "unknown team codes in games.csv: 1 (SD)"),
    "game duplicate": (wd.GAMES, lambda h, rows: [*rows[:-1], rows[-2]], "duplicate games: 1"),
    "game blank": (wd.GAMES, set_cell(-1, "away_rest", ""), "blank numbers in games.csv: 1"),
    "one score": (wd.GAMES, set_cell(0, "away_score", ""), "has one score"),
    "spread sign": (wd.GAMES, set_cell(0, "away_spread", "-3.5"), "spreads do not mirror"),
    "player stamp": (wd.PLAYER_GAMES, set_cell(0, "built_no", "20200101000000"), "the columns about the files"),
    "season in rows": (wd.PLAYER_GAMES, set_cell(3, "data_season", str(P)), "the columns about the files"),
    "game stamp": (wd.GAMES, set_cell(2, "built_no", "20200101000000"), "the columns about the files"),
    "last day": (wd.GAMES, set_cell(2, "last_day_no", "20200101"), "the columns about the files"),
    "about stamp": (wd.ABOUT, set_cell(0, "built_utc", "2020-01-01T00:00:00Z"), "the columns about the files"),
    "about": (wd.ABOUT, set_cell(0, "player_rows", "1"), "about.csv does not agree"),
}


@pytest.mark.parametrize("case", DAMAGE)
def test_each_mistake_is_found_by_the_gate_and_by_check(project, done, case, capsys):
    assert project.run() == 0
    relative, change, reason = DAMAGE[case]
    path = project.data / relative
    packed = relative.endswith(".gz")
    header, *rows = csv.reader(io.StringIO((gzip.decompress(path.read_bytes()) if packed else path.read_bytes())
                                           .decode(), newline=""))
    data = wd.csv_bytes(header, change(header, rows))
    path.write_bytes(wd.compress(data) if packed else data)
    metrics = wd.scoring_metrics(load_config(project.config))
    problems, _, _ = wd.check_files(files(project), wd.read_players(project.data, [P, C], metrics), metrics,
                                    [{k: str(v) for k, v in g.items()} for g in done.games], P)
    assert reason in "; ".join(problems)
    capsys.readouterr()
    assert project.check() == 4
    out = capsys.readouterr().out
    if case != "game count":                                 # check has no schedule; about.csv gives the count away
        assert reason in out
    assert "WB-DATA   FAIL" in out


def test_check_fails_when_one_of_the_files_is_missing(project, done, capsys):
    assert project.run() == 0
    (project.data / wd.ABOUT).unlink()
    assert project.check() == 4
    assert "missing: workbook/about.csv" in capsys.readouterr().out


def test_an_unlisted_compressed_file_is_a_manifest_problem(project, done):
    assert project.run() == 0
    (project.data / "workbook" / "other.csv.gz").write_bytes(wd.compress(b"a\n"))
    assert manifest_problems(project.data)[1] == ["workbook/other.csv.gz is not in manifest.csv"]


def test_a_compressed_file_is_copied_byte_for_byte(tmp_path):
    source = tmp_path / "x.csv.gz"
    source.write_bytes(b"\x1f\x8b\r\n\r\n")
    stage = Stage(tmp_path / "stage")
    stage.copy_in(source, "workbook/x.csv.gz")
    assert stage.path("workbook/x.csv.gz").read_bytes() == source.read_bytes()
