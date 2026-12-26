"""The matchup tables end to end: what ``run`` publishes, when it publishes, and what a failure leaves behind.

Expected values are worked out by hand from the rules in CONTRACTS.md section 5.6 and the data of ``matchup_world``;
see the comment above ``TEAM_POINTS``. Season P may be kept (copied from 04-data) or rebuilt, season C is rebuilt.
"""

from __future__ import annotations

import copy
import csv
import io
import re
import shutil
import sys
from decimal import Decimal

import matchup_world as mw
import pytest
from matchup_world import C, LEAGUE, MATCHUP_FILES, NEW_FILES, OPEN_GAME, P, RB1, TIE, WEEK_3, WEEK_4, MatchupWorld
from miniverse import Project, read_table, rewrite, snapshot

from nflpipe import export_xlsx, gates, matchup, matchup_gates
from nflpipe import run as run_module
from nflpipe.publish import VOLATILE_FILES, Stage

CHECKS = "checks/matchup_gates.csv"
TEAM_GAMES, TEAM_SEASON, TOP_PLAYERS, UPCOMING = MATCHUP_FILES
POINTS_FILES = [TEAM_GAMES, TEAM_SEASON, TOP_PLAYERS]
GATE_IDS = ["TG-SUM", "TG-MIRROR", "TG-KEY", "TG-JOIN", "TG-ROWS", "TS-AVG", "PV-TOP", "UP-KEY"]
CURRENT = ("--seasons", "current")

TEAM_GAMES_HEADER = (
    "game_id,season,season_type,game_type,week,game_date,team,opponent,venue,team_game_no,season_game_no,points_for,"
    "points_against,result,ff_qb,ff_rb,ff_wr,ff_te,ff_k,ff_dst,ff_off,ff_total,ffa_qb,ffa_rb,ffa_wr,ffa_te,ffa_k,"
    "ffa_dst,ffa_off,ffa_total")
TEAM_SEASON_HEADER = (
    "season,team,games,ff_qb_avg,ff_qb_rank,ffa_qb_avg,ffa_qb_rank,ff_rb_avg,ff_rb_rank,ffa_rb_avg,ffa_rb_rank,"
    "ff_wr_avg,ff_wr_rank,ffa_wr_avg,ffa_wr_rank,ff_te_avg,ff_te_rank,ffa_te_avg,ffa_te_rank,ff_k_avg,ff_k_rank,"
    "ffa_k_avg,ffa_k_rank,ff_dst_avg,ff_dst_rank,ffa_dst_avg,ffa_dst_rank,ff_off_avg,ff_off_rank,ffa_off_avg,"
    "ffa_off_rank,ff_total_avg,ff_total_rank,ffa_total_avg,ffa_total_rank")
TOP_PLAYERS_HEADER = "team,opponent,position_group,rank,player_id,player_display_name,games,ff_sum,ff_avg,key"
UPCOMING_HEADER = "season,week,season_type,game_type,game_id,game_date,game_time,away,home,neutral,label"
HEADERS = dict(zip(MATCHUP_FILES, (TEAM_GAMES_HEADER, TEAM_SEASON_HEADER, TOP_PLAYERS_HEADER, UPCOMING_HEADER)))

# Points per team and game: qb, rb, wr, te, k, dst, off, total. The league copies "Custom" (miniverse.WEIGHTS, BONUS).
# P week 1, KC: QB1 and WR1 as in miniverse.GOLDEN; D/ST 3 sacks + 25 tackles - 1 (17 allowed). LV: also from GOLDEN.
# P Super Bowl, KC: 200 x 0.04 + 4; D/ST 1 sack + 3 (3 allowed). LV: 30 x 0.1; D/ST -1 (30 allowed).
# C week 1, KC: 10 + 4; 4 x 0.5 + 6 + 6; D/ST 1 + 25 + 3 (10 allowed). LV: 80 x 0.1; D/ST -1 (24 allowed).
# C week 2, KC at LV without a final score: 100 x 0.04; 45 x 0.1; no points-allowed band yet.
# C week 2, BUF: 212 x 0.04 + 4; 2.5 + 8.8 + 6; 2 field goals x 3; D/ST 2 + 21 - 1 (20 allowed).
# C week 2, MIA: 187 x 0.04; fullback 1.7 + 6 (an RB); 1.5 + 3.1; D/ST 1 + 18 - 1. The cornerback does not count.
TEAM_POINTS = {
    (mw.P_WEEK_1, "KC"): "24.4,0,24,0,0,27,48.4,75.4", (mw.P_WEEK_1, "LV"): "0,15.2,0,0,3,42,18.2,60.2",
    (mw.P_SUPER_BOWL, "KC"): "12,0,0,0,0,4,12,16", (mw.P_SUPER_BOWL, "LV"): "0,3,0,0,0,-1,3,2",
    (mw.WEEK_1, "KC"): "14,0,14,0,0,29,28,57", (mw.WEEK_1, "LV"): "0,8,0,0,0,-1,8,7",
    (TIE, "BUF"): "12.48,0,17.3,0,6,22,35.78,57.78", (TIE, "MIA"): "7.48,7.7,0,4.6,0,18,19.78,37.78",
    (OPEN_GAME, "KC"): "4,0,0,0,0,0,4,4", (OPEN_GAME, "LV"): "0,4.5,0,0,0,0,4.5,4.5",
}


# ---- helpers -------------------------------------------------------------------------------

@pytest.fixture
def world(project, upstream):
    return MatchupWorld(project, upstream).apply()


@pytest.fixture
def fresh(project, tmp_path):
    """Call it for a second project with the same config and an empty data folder."""
    def make(name: str = "fresh") -> Project:
        other = Project(tmp_path / name)
        for path in project.config.iterdir():
            (other.config / path.name).write_bytes(path.read_bytes())
        return other
    return make


def contents(project, files=None) -> dict[str, bytes]:
    """Bytes of the published files (all, or those named; a missing file is left out)."""
    found = {name: data for name, (data, _) in snapshot(project.data).items()}
    return found if files is None else {name: found[name] for name in files if name in found}


def new_files(project) -> dict[str, bytes]:
    found = contents(project, NEW_FILES)
    assert sorted(found) == sorted(NEW_FILES)
    return found


def lines(project, relative: str) -> list[str]:
    return (project.data / relative).read_text(encoding="utf-8").splitlines()


def header_line(relative: str) -> bytes:
    return HEADERS[relative].encode() + b"\n"


def matchup_results(project) -> dict[str, dict[str, str]]:
    rows = read_table(project.data / CHECKS)
    assert [r["gate_id"] for r in rows] == GATE_IDS and {r["severity"] for r in rows} == {"advisory"}
    return {r["gate_id"]: r for r in rows}


def findings(project) -> dict[str, str]:
    return {gate: r["result"] for gate, r in matchup_results(project).items() if r["result"] != "PASS"}


def last_log(project) -> dict[str, str]:
    return read_table(project.data / "run_log.csv")[-1]


def cell(project, relative: str, column: str, **key) -> str:
    (row,) = [r for r in read_table(project.data / relative) if all(r[k] == str(v) for k, v in key.items())]
    return row[column]


def changed(before: dict[str, bytes], after: dict[str, bytes]) -> set[str]:
    return {name for name in before.keys() | after.keys() if before.get(name) != after.get(name)}


def set_setting(project, name: str, value: str) -> None:
    rewrite(project.config / "pipeline_config.csv",
            lambda header, rows: [[r[0], value, *r[2:]] if r[0] == name else r for r in rows])


def stat(world, season: int, pid: str, week: int) -> dict:
    (row,) = [r for r in world.players[season] if (r["pid"], r["week"]) == (pid, week)]
    return row


def assert_settled(project) -> None:
    """``check`` accepts the folder, and the same run again finds nothing to publish."""
    assert project.check() == 0
    before = snapshot(project.data)
    assert project.run(*CURRENT) == 3
    assert snapshot(project.data) == before


def assert_all_failed(project, reason: str, tail: str) -> None:
    """Eight FAIL rows with the published text for tables that could not be built, and the note in the log."""
    expected = f"not checked: the matchup tables could not be built ({reason}); {tail}"
    assert [r["detail"] for r in matchup_results(project).values()] == [expected] * 8
    assert findings(project) == dict.fromkeys(GATE_IDS, "FAIL")
    assert f"matchup tables: {', '.join(f'{g} FAIL' for g in GATE_IDS)}" in last_log(project)["notes"]


KEPT = "the last published copy is kept"
EMPTIED = "the scoring rules changed, so the points tables were emptied"
NONE = "no matchup tables are published yet"
SECRET = "/srv/private/file.csv"


def break_builder(patch, error: type[Exception]) -> None:
    def build_tables(*args, **kwargs):
        raise error(SECRET)
    patch.setattr(matchup, "build_tables", build_tables)


# ---- 1. end to end -------------------------------------------------------------------------

def test_a_publish_adds_the_five_files(project, world):
    assert project.run() == 0
    assert findings(project) == {}
    assert "matchup tables" not in last_log(project)["notes"]
    manifest = {r["file"]: r for r in read_table(project.data / "manifest.csv")}
    assert [r["file"] for r in manifest.values() if r["kind"] == "matchup"] == MATCHUP_FILES
    assert manifest[CHECKS]["kind"] == "checks" and manifest[CHECKS]["rows"] == "8"
    assert all(manifest[f]["season"] == "" for f in NEW_FILES)
    assert [(manifest[f]["rows"], manifest[f]["columns"]) for f in MATCHUP_FILES] == [
        ("10", "30"), ("8", "35"), ("10", "10"), ("3", "11")]
    # The checks of the main data and their counts do not include the new ones.
    assert len(read_table(project.data / "checks" / "gates.csv")) == 13
    status = {r["key"]: r["value"] for r in read_table(project.data / "status.csv")}
    assert (status["gates_pass"], status["gates_warn"], status["gates_fail"]) == ("13", "0", "0")
    assert status["pipeline_version"] == "1.4.0" and status["data_contract_version"] == "1"

    assert project.check() == 0
    before = snapshot(project.data)
    assert project.run() == 3
    assert snapshot(project.data) == before


def test_team_games_by_hand(project, world):
    assert project.run() == 0
    identity = [   # the first 14 columns in file order; the other 16 are the team's points and the opponent's
        f"{mw.P_WEEK_1},{P},REG,REG,1,{P}-09-07,KC,LV,Away,1,1,20,17,W",
        f"{mw.P_WEEK_1},{P},REG,REG,1,{P}-09-07,LV,KC,Home,1,1,17,20,L",
        f"{mw.P_SUPER_BOWL},{P},POST,SB,2,{C}-02-08,KC,LV,Neutral,2,2,30,3,W",
        f"{mw.P_SUPER_BOWL},{P},POST,SB,2,{C}-02-08,LV,KC,Neutral,2,2,3,30,L",
        f"{mw.WEEK_1},{C},REG,REG,1,{C}-09-10,KC,LV,Home,3,1,24,10,W",
        f"{mw.WEEK_1},{C},REG,REG,1,{C}-09-10,LV,KC,Away,3,1,10,24,L",
        f"{TIE},{C},REG,REG,2,{C}-09-17,BUF,MIA,Neutral,1,1,20,20,T",
        f"{TIE},{C},REG,REG,2,{C}-09-17,MIA,BUF,Neutral,1,1,20,20,T",
        f"{OPEN_GAME},{C},REG,REG,2,{C}-09-18,KC,LV,Away,4,2,,,",
        f"{OPEN_GAME},{C},REG,REG,2,{C}-09-18,LV,KC,Home,4,2,,,",
    ]
    expected = []
    for text in identity:
        values = text.split(",")
        game_id, team, opponent = values[0], values[6], values[7]
        expected.append(f"{text},{TEAM_POINTS[game_id, team]},{TEAM_POINTS[game_id, opponent]}")
    assert lines(project, TEAM_GAMES) == [TEAM_GAMES_HEADER, *expected]


def test_team_season_by_hand(project, world):
    assert project.run() == 0
    rows = lines(project, TEAM_SEASON)
    assert rows[0] == TEAM_SEASON_HEADER
    assert [r.split(",")[:3] for r in rows[1:]] == [
        [str(P), "KC", "1"], [str(P), "LV", "1"], [str(P), "LEAGUE", "2"],       # the Super Bowl does not count
        [str(C), "BUF", "1"], [str(C), "KC", "2"], [str(C), "LV", "2"], [str(C), "MIA", "1"], [str(C), "LEAGUE", "6"]]
    # P week 1 only: 24.4 / 15.2 / 24 / 3 / 27 + 42 / 48.4 + 18.2 / 75.4 + 60.2, over two team-games.
    assert rows[3] == (f"{P},LEAGUE,2,12.2,,12.2,,7.6,,7.6,,12,,12,,0,,0,,1.5,,1.5,,34.5,,34.5,,33.3,,33.3,,"
                       "67.8,,67.8,")
    # Sums of KC's two games: 18, 0, 14, 0, 0, 29, 32, 61. Allowed: 0, 12.5, 0, 0, 0, -1, 12.5, 11.5.
    assert rows[5] == (f"{C},KC,2,9,2,0,4,0,3,6.25,2,7,2,0,3,0,2,0,2,0,2,0,2,14.5,3,-0.5,4,16,3,6.25,4,"
                       "30.5,3,5.75,4")
    # Sums of six team-games: 37.96, 20.2, 31.3, 4.6, 6, 68, 100.06, 168.06.
    assert rows[8] == (f"{C},LEAGUE,6,6.33,,6.33,,3.37,,3.37,,5.22,,5.22,,0.77,,0.77,,1,,1,,11.33,,11.33,,"
                       "16.68,,16.68,,28.01,,28.01,")


def test_top_players_by_hand(project, world):
    assert project.run() == 0
    assert lines(project, TOP_PLAYERS) == [
        TOP_PLAYERS_HEADER,
        f"BUF,MIA,K,1,{mw.K2},K. Ick,1,6,6,BUF|MIA|K|1",
        f"BUF,MIA,QB,1,{mw.QB2},B. Uffalo,1,12.48,12.48,BUF|MIA|QB|1",
        f"BUF,MIA,WR,1,{mw.WR2},W. Ing,1,17.3,17.3,BUF|MIA|WR|1",
        f"KC,LV,QB,1,{mw.QB1},Q. Back,4,54.4,13.6,KC|LV|QB|1",                  # 24.4 + 12 + 14 + 4
        f"KC,LV,WR,1,{mw.WR1},W. Ide,2,38,19,KC|LV|WR|1",                       # 24 + 14
        f"LV,KC,K,1,{mw.K1},K. Icker,1,3,3,LV|KC|K|1",
        f"LV,KC,RB,1,{RB1},R. Unner,4,30.7,7.68,LV|KC|RB|1",                    # 15.2 + 3 + 8 + 4.5; 7.675
        f"MIA,BUF,QB,1,{mw.QB3},M. Iami,1,7.48,7.48,MIA|BUF|QB|1",
        f"MIA,BUF,RB,1,{mw.FB3},F. Ullback,1,7.7,7.7,MIA|BUF|RB|1",
        f"MIA,BUF,TE,1,{mw.TE3},T. End,1,4.6,4.6,MIA|BUF|TE|1"]


def test_upcoming_by_hand(project, world):
    assert project.run() == 0
    assert lines(project, UPCOMING) == [
        UPCOMING_HEADER,
        f"{C},2,REG,REG,{OPEN_GAME},{C}-09-18,20:15,KC,LV,0,KC at LV",
        f"{C},3,REG,REG,{WEEK_3[1]},{C}-09-24,13:00,MIA,LV,0,MIA at LV",
        f"{C},3,REG,REG,{WEEK_3[0]},{C}-09-24,16:25,BUF,KC,0,BUF at KC"]


def test_the_check_texts_count_what_they_checked(project, world):
    assert project.run() == 0
    assert {gate: r["detail"] for gate, r in matchup_results(project).items()} == {
        "TG-SUM": "2 season(s): team points equal the sum of the counted player rows",
        "TG-MIRROR": "5 games: points allowed equal the opponent's points",
        "TG-KEY": "5 games with two rows each, as in the schedule; games of 4 teams numbered in order; "
                  "1 without a final score yet",
        # 6 player and 4 D/ST rows in season P, 11 and 6 in season C. The cornerback is not in scope.
        "TG-JOIN": "27 in-scope player rows, each in one scheduled game with the same opponent",
        "TG-ROWS": "10 team-games, one per team defense row; no half-loaded game",
        "TS-AVG": "6 team-seasons and 2 league rows recomputed from the games",
        "PV-TOP": "10 rows recomputed from the player rows",
        "UP-KEY": "3 games"}


def test_the_first_week_of_a_season_has_two_teams(project, world):
    world.players[C] = [r for r in world.players[C] if r["week"] == 1]
    world.teams[C] = [r for r in world.teams[C] if int(r["week"]) == 1]
    world.game(TIE).update(away_score="", home_score="")
    world.plays[C] = []
    world.apply()
    assert project.run() == 0
    assert findings(project) == {}
    rows = [r for r in read_table(project.data / TEAM_SEASON) if r["season"] == str(C)]
    assert [r["team"] for r in rows] == ["KC", "LV", "LEAGUE"]
    ranks = {(r["team"], c): r[c] for r in rows for c in r if c.endswith("_rank")}
    assert {v for (team, _), v in ranks.items() if team != "LEAGUE"} == {"1", "2"}
    assert {v for (team, _), v in ranks.items() if team == "LEAGUE"} == {""}
    # Week 2 has not started: its two games and the two of week 3 are open.
    assert [r["game_id"] for r in read_table(project.data / UPCOMING)] == [TIE, OPEN_GAME, WEEK_3[1], WEEK_3[0]]


# ---- the reader ----------------------------------------------------------------------------

@pytest.fixture
def staged(project, world, tmp_path):
    """A stage that holds a copy of a publish, for tests that damage a season file before it is read."""
    assert project.run() == 0
    root = tmp_path / "copy"
    shutil.copytree(project.data, root)
    return Stage(root)


def test_the_reader_joins_rows_to_exact_points_in_season_order(staged):
    rows = list(run_module.read_player_games(staged, [P, C]))
    counts = [len(read_table(staged.path(f"player_week/player_week_{season}.csv"))) for season in (P, C)]
    assert [r.season for r in rows] == [P] * counts[0] + [C] * counts[1]
    (row,) = [r for r in rows if (r.season, r.week, r.player_id) == (P, 1, mw.QB1)]
    assert row == matchup.PlayerGame(P, 1, "REG", mw.QB1, "Q. Back", "QB", "QB", "KC", "LV", Decimal("24.4"))
    assert all(isinstance(r.points, Decimal) and type(r.season) is int and type(r.week) is int for r in rows)


def swap_first_rows(header, rows):
    return [rows[1], rows[0], *rows[2:]]


def last_points(text):
    return lambda header, rows: [*rows[:-1], [text if c == f"FF_{LEAGUE}" else v for c, v in zip(header, rows[-1])]]


READER_DAMAGE = {
    "scored short": ("scored", lambda h, rows: rows[:-1]),
    "player_week short": ("player_week", lambda h, rows: rows[:-1]),
    "scored empty": ("scored", lambda h, rows: []),
    "other order": ("scored", swap_first_rows),
    "other season type": ("scored", lambda h, rows: [
        [("POST" if v == "REG" else "REG") if c == "season_type" else v for c, v in zip(h, rows[0])], *rows[1:]]),
    "blank points": ("scored", last_points("")),
    "text points": ("scored", last_points("n/a")),
    "NaN points": ("scored", last_points("NaN")),
}


for _kind in ("player_week", "scored"):
    READER_DAMAGE[f"{_kind} row too short"] = (_kind, lambda h, rows: [*rows[:-1], rows[-1][:-1]])
    READER_DAMAGE[f"{_kind} row too long"] = (_kind, lambda h, rows: [*rows[:-1], [*rows[-1], "9"]])


@pytest.mark.parametrize("season", [P, C])
@pytest.mark.parametrize("damage", READER_DAMAGE)
def test_the_reader_refuses_season_files_that_do_not_match(staged, damage, season):
    kind, change = READER_DAMAGE[damage]
    rewrite(staged.path(f"{kind}/{kind}_{season}.csv"), change)
    with pytest.raises(matchup.MatchupError) as caught:
        list(run_module.read_player_games(staged, [P, C]))
    assert "/" not in str(caught.value) and "\n" not in str(caught.value)       # the message is published


def test_the_reader_refuses_a_scored_file_without_the_points_column(staged):
    path = staged.path(f"scored/scored_{C}.csv")
    path.write_bytes(path.read_bytes().replace(f"FF_{LEAGUE}".encode(), b"FF_Other", 1))
    with pytest.raises(matchup.MatchupError, match=f"^a column is missing from the season files of {C}$"):
        list(run_module.read_player_games(staged, [P, C]))


# ---- 2. a current run equals a full run ----------------------------------------------------

def assert_equals_fresh(project, fresh_project) -> None:
    assert fresh_project.run("--seasons", "all") == 0
    assert new_files(project) == new_files(fresh_project)
    assert findings(project) == {}


def test_current_equals_all_after_a_change_in_the_current_season(project, world, fresh):
    assert project.run() == 0
    before = new_files(project)
    stat(world, C, RB1, 2)["rushing_yards"] = 95                                 # 9.5 points, was 4.5
    world.apply()
    assert project.run(*CURRENT) == 0
    assert last_log(project)["seasons_refreshed"] == str(C)                      # season P was only copied
    assert changed(before, new_files(project)) == set(POINTS_FILES)
    assert cell(project, TEAM_GAMES, "ff_rb", game_id=OPEN_GAME, team="LV") == "9.5"
    assert cell(project, TOP_PLAYERS, "ff_sum", key="LV|KC|RB|1") == "35.7"
    assert_equals_fresh(project, fresh())


def test_current_equals_all_after_a_restated_old_season(project, world, fresh):
    """The new values of a kept season must come from the staged files, not from the published folder."""
    assert project.run() == 0
    stat(world, P, RB1, 2)["rushing_yards"] = 70                                 # 7 points, was 3
    stat(world, P, mw.QB1, 2)["passing_yards"] = 225                             # 1 point more (week 1 is pinned)
    world.apply()
    assert project.run(*CURRENT) == 0
    assert last_log(project)["seasons_refreshed"] == f"{P},{C}"
    assert cell(project, TEAM_GAMES, "ff_rb", game_id=mw.P_SUPER_BOWL, team="LV") == "7"
    assert cell(project, TEAM_GAMES, "ffa_qb", game_id=mw.P_SUPER_BOWL, team="LV") == "13"
    assert cell(project, TOP_PLAYERS, "ff_sum", key="KC|LV|QB|1") == "55.4"
    assert cell(project, TOP_PLAYERS, "ff_sum", key="LV|KC|RB|1") == "34.7"
    assert_equals_fresh(project, fresh())


def test_current_equals_all_after_the_window_moved(project, world, fresh):
    assert project.run() == 0
    upcoming = contents(project, [UPCOMING])
    set_setting(project, "StartSeason", "Latest")
    assert project.run(*CURRENT) == 0
    assert {r["season"] for r in read_table(project.data / TEAM_GAMES)} == {str(C)}
    assert {r["season"] for r in read_table(project.data / TEAM_SEASON)} == {str(C)}
    assert cell(project, TEAM_GAMES, "team_game_no", game_id=OPEN_GAME, team="KC") == "2"     # restarts in season C
    assert cell(project, TOP_PLAYERS, "ff_sum", key="KC|LV|QB|1") == "18"                     # 14 + 4
    assert contents(project, [UPCOMING]) == upcoming
    assert_equals_fresh(project, fresh())
    assert_settled(project)


def test_the_known_exception_a_corrected_score_in_a_kept_season(project, world, fresh):
    """Only games.csv changed, so ``current`` keeps season P: new score, D/ST points from the old one.

    LV scored 13 instead of 17: KC's D/ST moves from the band 14+ (-1) to 0-13 (+3), 27 to 31 points.
    """
    assert project.run() == 0
    world.game(mw.P_WEEK_1)["home_score"] = 13
    world.apply()
    assert project.run(*CURRENT) == 0
    assert last_log(project)["seasons_refreshed"] == str(C)
    full = fresh()
    assert full.run("--seasons", "all") == 0
    game = dict(game_id=mw.P_WEEK_1, team="KC")
    for one, dst, total in ((project, "27", "75.4"), (full, "31", "79.4")):
        assert cell(one, TEAM_GAMES, "points_against", **game) == "13"
        assert cell(one, TEAM_GAMES, "points_for", game_id=mw.P_WEEK_1, team="LV") == "13"
        assert (cell(one, TEAM_GAMES, "ff_dst", **game), cell(one, TEAM_GAMES, "ff_total", **game)) == (dst, total)
        assert findings(one) == {}                                               # no check can or may see it

    # Nothing else differs: the D/ST and total columns of the two season-P files' rows, and no other file.
    assert changed(new_files(project), new_files(full)) == {TEAM_GAMES, TEAM_SEASON}
    for relative in (TEAM_GAMES, TEAM_SEASON):
        kept, rebuilt = (read_table(one.data / relative) for one in (project, full))
        assert len(kept) == len(rebuilt)
        different = {(a["season"], column) for a, b in zip(kept, rebuilt) for column in a if a[column] != b[column]}
        assert {season for season, _ in different} == {str(P)}
        assert all("_dst" in column or "_total" in column for _, column in different), different

    # It heals when the season is rebuilt.
    assert project.run("--seasons", "all") == 0
    assert new_files(project) == new_files(full)


# ---- 3. determinism ------------------------------------------------------------------------

def freeze(monkeypatch, now: str, run_id: str) -> None:
    monkeypatch.setattr(run_module, "utc_now", lambda: now)
    monkeypatch.setattr(run_module, "new_run_id", lambda: run_id)


def test_two_publishes_with_frozen_clocks_are_identical(project, world, fresh, monkeypatch):
    freeze(monkeypatch, f"{C}-09-20T10:00:00Z", "frozen")
    other = fresh()
    assert project.run() == 0 and other.run() == 0
    assert contents(project) == contents(other)


def test_the_new_files_do_not_depend_on_the_clock(project, world, fresh, monkeypatch):
    freeze(monkeypatch, f"{C}-09-20T10:00:00Z", "first")
    assert project.run() == 0
    freeze(monkeypatch, f"{C + 1}-03-01T23:59:59Z", "second")
    other = fresh()
    assert other.run() == 0
    assert contents(project, ["status.csv"]) != contents(other, ["status.csv"])
    assert new_files(project) == new_files(other)


# ---- 4 and 5. existing files and the workbook ----------------------------------------------

@pytest.fixture
def with_and_without(project, world, fresh, monkeypatch):
    """The same publish with the matchup step and with that step doing nothing."""
    freeze(monkeypatch, f"{C}-09-20T10:00:00Z", "frozen")
    assert project.run() == 0
    without = fresh("without")
    with monkeypatch.context() as patch:
        patch.setattr(run_module, "stage_matchup", lambda state: None)
        assert without.run() == 0
    return project, without


def test_existing_files_keep_their_bytes(with_and_without):
    project, without = with_and_without
    ours, theirs = contents(project), contents(without)
    assert ours.keys() - theirs.keys() == set(NEW_FILES)
    assert changed(ours, theirs) == {*NEW_FILES, "manifest.csv"}
    manifest = [r for r in read_table(project.data / "manifest.csv") if r["file"] not in NEW_FILES]
    assert manifest == read_table(without.data / "manifest.csv")


def test_the_release_files_do_not_change(with_and_without, tmp_path):
    project, without = with_and_without
    removed = tmp_path / "removed"                         # the same folder, status.csv included, less the five files
    shutil.copytree(project.data, removed)
    for relative in NEW_FILES:
        (removed / relative).unlink()

    exports = []
    for number, data in enumerate((project.data, removed, without.data)):
        out = tmp_path / f"export{number}"
        assert export_xlsx.main(["--data-dir", str(data), "--out", str(out / "w.xlsx"), "--tables-dir", str(out)]) == 0
        exports.append({name: content for name, (content, _) in snapshot(out).items()})
    assert len(exports[0]) == 3 and "w.xlsx" in exports[0]                       # the workbook and its two tables
    assert exports[0] == exports[1] == exports[2]


# ---- 6. off-season -------------------------------------------------------------------------

def test_the_off_season_publishes_an_empty_list(project, world):
    world.off_season().apply()
    assert project.run() == 0
    assert (project.data / UPCOMING).read_bytes() == header_line(UPCOMING)
    assert findings(project) == {}
    assert matchup_results(project)["UP-KEY"]["detail"] == "0 games"
    assert cell(project, "manifest.csv", "rows", file=UPCOMING) == "0"
    assert_settled(project)


# ---- 7. half-loaded first, whole later -----------------------------------------------------

@pytest.mark.parametrize("form, loaded", [("one_team", 1), ("no_players", 0), ("no_defense", 0)])
def test_a_half_loaded_game_appears_once_it_is_whole(project, world, fresh, form, loaded):
    whole = copy.deepcopy((world.players, world.teams))
    world.half_load(form).apply()
    assert project.run() == 0
    assert findings(project) == {"TG-ROWS": "WARN"}
    assert f"{TIE} ({loaded} of 2 teams loaded)" in matchup_results(project)["TG-ROWS"]["detail"]
    assert "matchup tables: TG-ROWS WARN" in last_log(project)["notes"].split("; ")
    assert {r["game_id"] for r in read_table(project.data / TEAM_GAMES)} == {
        mw.P_WEEK_1, mw.P_SUPER_BOWL, mw.WEEK_1, OPEN_GAME}
    assert {r["team"] for r in read_table(project.data / TEAM_SEASON)} == {"KC", "LV", "LEAGUE"}
    assert {r["team"] for r in read_table(project.data / TOP_PLAYERS)} == {"KC", "LV"}
    # Not check(): with one team missing its G-DST asks for the opponent's D/ST row, matchup tables or not.
    assert project.run(*CURRENT) == 3

    world.players, world.teams = whole
    world.apply()
    assert project.run(*CURRENT) == 0
    assert len(read_table(project.data / TEAM_GAMES)) == 10
    assert_equals_fresh(project, fresh())


# ---- 8. schedule-only changes --------------------------------------------------------------

def test_a_moved_kickoff_publishes_once(project, world):
    assert project.run() == 0
    before = contents(project)
    world.game(OPEN_GAME).update(gametime="19:00", gameday=f"{C}-09-19")
    world.apply()
    assert project.run(*CURRENT) == 0
    assert changed(before, contents(project)) - VOLATILE_FILES == {UPCOMING, TEAM_GAMES}   # the game has statistics
    assert cell(project, UPCOMING, "game_time", game_id=OPEN_GAME) == "19:00"
    assert_settled(project)

    before = contents(project)
    world.game(WEEK_3[1])["gametime"] = "16:05"                                  # no statistics: only the list changes
    world.apply()
    assert project.run(*CURRENT) == 0
    assert changed(before, contents(project)) - VOLATILE_FILES == {UPCOMING}
    assert findings(project) == {}
    assert_settled(project)


def test_an_unpublished_schedule_column_does_not_publish(project, world):
    assert project.run() == 0
    before = snapshot(project.data)
    world.schedule_columns.append("away_moneyline")
    for value in ("150", "-170"):                        # the column appears, then its values move
        for game in world.games:
            game["away_moneyline"] = value
        world.apply()
        assert project.run(*CURRENT) == 3
        assert snapshot(project.data) == before


def test_a_score_that_only_moves_the_anchor_does_not_publish(project, world):
    """A week-4 game played early is not listed. Its score makes week 4 the last scored week, dated 18 September;
    the listed games are not earlier than that, so the list stays and nothing published may hold the anchor."""
    world.game(WEEK_4[1])["gameday"] = f"{C}-09-18"
    world.apply()
    assert project.run() == 0
    before = snapshot(project.data)
    world.game(WEEK_4[1]).update(away_score=9, home_score=6)
    world.apply()
    assert project.run(*CURRENT) == 3
    assert snapshot(project.data) == before


def test_a_final_score_after_the_statistics(project, world, fresh):
    """KC at LV ends 21-14: result, D/ST points (-1 each) and the list follow."""
    assert project.run() == 0
    world.finish(OPEN_GAME, 21, 14).apply()
    assert project.run(*CURRENT) == 0
    row = next(r for r in read_table(project.data / TEAM_GAMES) if (r["game_id"], r["team"]) == (OPEN_GAME, "KC"))
    assert [row[c] for c in ("points_for", "points_against", "result", "ff_dst", "ff_total", "ffa_dst")] == [
        "21", "14", "W", "-1", "3", "-1"]
    # Weeks 3 and 4 in order of date, time and id. KC at MIA is at a neutral site.
    assert [(r["game_id"], r["label"]) for r in read_table(project.data / UPCOMING)] == [
        (WEEK_3[1], "MIA at LV"), (WEEK_3[0], "BUF at KC"), (WEEK_4[0], "KC v MIA (neutral)"),
        (WEEK_4[1], "LV at BUF")]
    assert_equals_fresh(project, fresh())
    assert_settled(project)


# ---- 9. a failure in the builder -----------------------------------------------------------

ERRORS = [KeyError, TypeError, ZeroDivisionError]


@pytest.mark.parametrize("error", ERRORS)
def test_a_failure_keeps_the_last_tables_and_publishes_the_rest(project, world, fresh, monkeypatch, error):
    assert project.run() == 0
    before = contents(project)
    stat(world, C, RB1, 2)["rushing_yards"] = 95
    world.apply()
    with monkeypatch.context() as patch:
        break_builder(patch, error)
        assert project.run(*CURRENT) == 0
        after = contents(project)
        assert changed(before, after) & set(MATCHUP_FILES) == set()
        assert after[f"scored/scored_{C}.csv"] != before[f"scored/scored_{C}.csv"]   # the main data moved on
        assert_all_failed(project, error.__name__, KEPT)
        assert not [name for name, data in after.items() if SECRET.encode() in data]
        assert {r["file"] for r in read_table(project.data / "manifest.csv")} >= set(NEW_FILES)
        assert {g["result"] for g in read_table(project.data / "checks" / "gates.csv")} == {"PASS"}
        assert_settled(project)

    assert project.run(*CURRENT) == 0                                            # healthy again
    assert_equals_fresh(project, fresh())


def test_the_message_of_our_own_error_is_published(project, world, monkeypatch):
    def build_tables(*args):
        raise matchup.MatchupError("21 games are odd")
    assert project.run() == 0
    monkeypatch.setattr(matchup, "build_tables", build_tables)
    assert project.run(*CURRENT) == 0
    assert_all_failed(project, "MatchupError: 21 games are odd", KEPT)


@pytest.mark.parametrize("error", ERRORS)
def test_a_failure_on_the_first_publish(project, world, monkeypatch, error):
    break_builder(monkeypatch, error)
    assert project.run() == 0
    assert not (project.data / "matchup").exists()
    assert_all_failed(project, error.__name__, NONE)
    assert_settled(project)


def test_a_table_that_cannot_be_written_leaves_no_mixture(project, world, monkeypatch):
    """The last table fails while it is turned into bytes: the other three must not be published either."""
    assert project.run() == 0
    before = contents(project, MATCHUP_FILES)
    stat(world, C, RB1, 2)["rushing_yards"] = 95
    world.apply()
    build = matchup.build_tables
    monkeypatch.setattr(matchup, "build_tables", lambda *a, **k: build(*a, **k)._replace(upcoming=5))
    assert project.run(*CURRENT) == 0
    assert contents(project, MATCHUP_FILES) == before
    assert_all_failed(project, "TypeError", KEPT)
    assert project.check() == 0


def change_weight(project):
    mw.set_weight(project, "passing_tds", 6)


def change_season_types(project):
    set_setting(project, "SeasonTypes", "REG")


def switch_league_off(project):
    rewrite(project.config / "leagues.csv", lambda h, rows: [
        ["No" if (r[0], c) == (LEAGUE, "Active") else v for c, v in zip(h, r)] for r in rows])


@pytest.mark.parametrize("error", ERRORS)
@pytest.mark.parametrize("change", [change_weight, change_season_types, switch_league_off])
def test_a_failure_after_new_scoring_rules_empties_the_points_tables(project, world, fresh, monkeypatch, change,
                                                                     error):
    assert project.run() == 0
    upcoming = contents(project, [UPCOMING])
    change(project)
    with monkeypatch.context() as patch:
        break_builder(patch, error)
        assert project.run(*CURRENT) == 0
        assert contents(project, MATCHUP_FILES) == {**{f: header_line(f) for f in POINTS_FILES}, **upcoming}
        assert_all_failed(project, error.__name__, EMPTIED)
        assert project.check() == 0

    assert project.run(*CURRENT) == 0
    healthy = fresh()
    assert healthy.run() == 0
    assert new_files(project) == new_files(healthy)
    if change is change_weight:                            # two points more for each of QB1's passing touchdowns
        assert findings(project) == {}
        assert cell(project, TOP_PLAYERS, "ff_sum", key="KC|LV|QB|1") == "62.4"  # 54.4 + 2 x (2 + 1 + 1)


@pytest.mark.parametrize("setting, value", [("StartSeason", "Latest"), ("RoundDecimals", "3")])
def test_a_failure_after_another_setting_keeps_the_tables(project, world, monkeypatch, setting, value):
    assert project.run() == 0
    before = contents(project, MATCHUP_FILES)
    set_setting(project, setting, value)
    break_builder(monkeypatch, KeyError)
    assert project.run(*CURRENT) == 0
    assert contents(project, MATCHUP_FILES) == before
    assert_all_failed(project, "KeyError", KEPT)
    assert_settled(project)


@pytest.mark.parametrize("module, name", [(matchup, "build_tables"), (matchup_gates, "evaluate")])
def test_the_traceback_of_a_contained_failure_is_in_the_log(project, world, monkeypatch, capsys, module, name):
    """The published text gives only the class of the error, so the log must hold the rest."""
    def fail(*args, **kwargs):
        raise KeyError(SECRET)
    monkeypatch.setattr(module, name, fail)
    assert project.run() == 0
    log = capsys.readouterr().err
    assert "Traceback" in log and SECRET in log


def test_the_log_has_one_line_per_check(project, world, capsys):
    assert project.run() == 0
    printed = [line.split()[:2] for line in capsys.readouterr().out.splitlines()]
    assert [words for words in printed if words and words[0] in GATE_IDS] == [[g, "PASS"] for g in GATE_IDS]


def test_the_note_stays_on_the_summary_page_when_old_seasons_were_uploaded_again(project, world, monkeypatch):
    """The workflows cut each line of the run summary at 400 characters, and nine drift notes are longer than that."""
    drift = [f"{season} drift: stats_player+stats_team+pbp" for season in range(C - 9, C)]
    choose_seasons = run_module.choose_seasons

    def choose(state, requested):
        state.notes += drift
        return choose_seasons(state, requested)
    monkeypatch.setattr(run_module, "choose_seasons", choose)
    break_builder(monkeypatch, ValueError)
    assert project.run() == 0
    (notes,) = [r["value"] for r in read_table(project.report / "run_summary.csv") if r["key"] == "notes"]
    assert f"matchup tables: {', '.join(f'{g} FAIL' for g in GATE_IDS)}; " in f"notes: {notes}"[:400]
    assert set(drift) < set(notes.split("; ")) and last_log(project)["notes"] == notes     # nothing is lost


def test_very_long_ids_in_a_finding_do_not_stop_the_run(project, world):
    """Three ids of 400,000 characters would make one check text longer than the csv module reads."""
    world.games.append(mw.schedule_row(f"{C}_03_NYJ_NE", C, "REG", 3, "NYJ", "NE", ""))
    for game in world.games[-1], *map(world.game, WEEK_3):
        game.update(game_id=game["game_id"] + "x" * 400_000, gameday="bad")
    world.apply()
    assert project.run() == 0
    assert findings(project) == {"UP-KEY": "WARN"}
    detail = matchup_results(project)["UP-KEY"]["detail"]
    assert detail.startswith("3 problem(s): ") and len(detail) < 700
    assert_settled(project)


def test_an_output_that_cannot_encode_a_text_does_not_stop_the_run(project, world, monkeypatch):
    world.game(WEEK_3[0]).update(game_id="\u0141\u00f3d\u017a", gameday="bad")
    world.apply()
    raw = io.BytesIO()
    with monkeypatch.context() as patch:
        patch.setattr(sys, "stdout", io.TextIOWrapper(raw, encoding="cp1252"))
        assert project.run() == 0
        sys.stdout.flush()
        assert b"\\u0141\xf3d\\u017a (date bad is not valid)" in raw.getvalue()
    assert "\u0141\u00f3d\u017a (date bad" in matchup_results(project)["UP-KEY"]["detail"]     # published as it is


def test_an_upstream_text_in_the_log_cannot_be_a_runner_command(project, world, capsys):
    """GitHub runs ``##[command]`` anywhere in a log line. The published text stays as it is."""
    world.game(WEEK_3[0])["gameday"] = "##[error]##[group]"
    world.apply()
    assert project.run() == 0
    assert "(date ##[error]##[group] is not valid)" in matchup_results(project)["UP-KEY"]["detail"]
    log = capsys.readouterr()
    assert "(date ## [error]## [group] is not valid)" in log.out
    assert "##[" not in log.out + log.err


# The manifest kind and season of every sort of published file.
@pytest.mark.parametrize("relative, expected", [
    ("player_week/player_week_2024.csv", ("player_week", "2024")), ("scored/scored_2024.csv", ("scored", "2024")),
    ("long_td/long_td_2024.csv", ("long_td", "2024")), ("config/leagues.csv", ("config", "")),
    (CHECKS, ("checks", "")), (UPCOMING, ("matchup", "")), ("status.csv", ("status", "")),
])
def test_manifest_kind(relative, expected):
    assert run_module.manifest_kind(relative) == expected


# ---- 10. a misaligned scored file ----------------------------------------------------------

@pytest.mark.parametrize("season", [P, C])
@pytest.mark.parametrize("damage", ["scored short", "other order"])
def test_a_misaligned_scored_file_holds_the_run(project, world, monkeypatch, capsys, damage, season):
    """The main checks must still get to judge the data: a HOLD (4), not an error (1)."""
    assert project.run() == 0
    before = snapshot(project.data)
    kind, change = READER_DAMAGE[damage]
    write_index_files = run_module.write_index_files

    def damaged(state):                                    # the last step before the matchup tables
        rewrite(state.stage.path(f"{kind}/{kind}_{season}.csv"), change)
        write_index_files(state)
    monkeypatch.setattr(run_module, "write_index_files", damaged)
    capsys.readouterr()
    assert project.run(*CURRENT) == 4
    assert snapshot(project.data) == before
    results = {r["gate_id"]: r["result"] for r in read_table(project.report / "checks" / "gates.csv")}
    assert results["G-INDEX"] == "FAIL"
    details = [r["detail"] for r in read_table(project.report / CHECKS)]
    assert len(details) == 8 and all("(MatchupError: " in d and d.endswith(KEPT) for d in details)
    assert "ERROR" not in capsys.readouterr().err


# ---- 11. no league -------------------------------------------------------------------------

NOT_APPLICABLE = ("not applicable: no active league is named ESPN_League, so the points tables hold only their header")


def assert_not_applicable(project) -> None:
    results = matchup_results(project)
    assert findings(project) == dict.fromkeys(GATE_IDS[:-1], "WARN")
    assert {results[g]["detail"] for g in GATE_IDS[:-1]} == {NOT_APPLICABLE}
    assert contents(project, POINTS_FILES) == {f: header_line(f) for f in POINTS_FILES}


def test_without_the_league_only_upcoming_has_rows(project):
    """The unmodified miniature data. Its schedule has no date, time or location."""
    assert project.run() == 0
    assert_not_applicable(project)
    assert lines(project, UPCOMING) == [UPCOMING_HEADER, f"{C},2,REG,REG,{OPEN_GAME},,,KC,LV,0,KC at LV"]
    assert matchup_results(project)["UP-KEY"]["detail"] == "1 games"
    assert_settled(project)


def test_switching_the_league_off_empties_the_points_tables(project, world):
    assert project.run() == 0
    upcoming = contents(project, [UPCOMING])
    switch_league_off(project)
    assert project.run(*CURRENT) == 0
    assert_not_applicable(project)
    assert contents(project, [UPCOMING]) == upcoming
    assert_settled(project)


# ---- 12. dropped schedule columns ----------------------------------------------------------

@pytest.mark.parametrize("column, rule", [
    ("location", r"MatchupError: .*\b4\b.*location"),                            # four games are final
    ("gameday", r"MatchupError: .*\b4\b.*date"),
    ("game_type", r"\(MatchupError: no schedule row has a known game type\)"),
])
def test_a_dropped_schedule_column_keeps_the_last_tables(project, world, monkeypatch, column, rule):
    assert project.run() == 0
    before = contents(project, MATCHUP_FILES)
    monkeypatch.setattr(matchup, "MAX_BAD_GAMES", 0)
    world.schedule_columns.remove(column)
    world.apply()
    assert project.run(*CURRENT) == 0
    assert contents(project, MATCHUP_FILES) == before
    assert findings(project) == dict.fromkeys(GATE_IDS, "FAIL")
    for result in matchup_results(project).values():
        assert re.search(rule, result["detail"]), result["detail"]
        assert result["detail"].endswith(KEPT)
    assert_settled(project)


@pytest.mark.parametrize("league", [True, False])
def test_a_dropped_game_type_never_empties_upcoming(project, upstream, league):
    """At the real limit, and also without the league, when only the schedule itself can show the damage."""
    world = MatchupWorld(project, upstream, league=league).apply()
    assert project.run() == 0
    before = contents(project, MATCHUP_FILES)
    assert len(lines(project, UPCOMING)) == 4                                    # the header and three games
    world.schedule_columns.remove("game_type")
    world.apply()
    assert project.run(*CURRENT) == 0
    assert contents(project, MATCHUP_FILES) == before
    assert_all_failed(project, "MatchupError: no schedule row has a known game type", KEPT)
    assert_settled(project)


@pytest.mark.parametrize("column", ["location", "gameday"])
def test_below_the_limit_a_check_warns(project, world, column):
    """Four bad games are fewer than 21: the tables are built, and TG-KEY names the damage."""
    world.schedule_columns.remove(column)
    world.apply()
    assert project.run() == 0
    assert len(read_table(project.data / TEAM_GAMES)) == 10
    assert findings(project)["TG-KEY"] == "WARN"
    assert_settled(project)


def test_the_specified_limit():
    assert matchup.MAX_BAD_GAMES == 20
    assert matchup_gates.MATCHUP_GATES_FILE == CHECKS and len(gates.GATE_TABLE) == 13


def test_every_new_file_is_plain_csv(project, world):
    """UTF-8 without BOM, LF, a final line end, and only the documented blanks in the points tables."""
    assert project.run() == 0
    for relative, data in new_files(project).items():
        assert not data.startswith(b"\xef\xbb\xbf") and b"\r" not in data and data.endswith(b"\n"), relative
        rows = list(csv.reader(data.decode("utf-8").splitlines()))
        assert {len(r) for r in rows} == {len(rows[0])}, relative
        assert b"-0," not in data
