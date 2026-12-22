"""Matchup tables: the pure builder (CONTRACTS.md section 5.6). Expected values are worked out by hand."""

from __future__ import annotations

import copy
import random
from decimal import Decimal

import pytest

from nflpipe import matchup
from nflpipe.matchup import MatchupError, PlayerGame, Tables, bucket, build_tables
from nflpipe.publish import csv_bytes

BUCKETS = ["qb", "rb", "wr", "te", "k", "dst"]
PARTS = BUCKETS[:5]
POSITIONS = {"qb": ("QB", "QB"), "rb": ("RB", "RB"), "wr": ("WR", "WR"), "te": ("TE", "TE"),
             "k": ("K", "SPEC"), "dst": ("DST", "DST")}


# --- helpers ----------------------------------------------------------------------------------

def game(season, week, away, home, score=None, day="", time="13:00", kind="REG", location="Home", game_id=None):
    """One schedule row as ingest.read_games gives it. ``score`` is (away, home) or None."""
    away_score, home_score = score or ("", "")
    return {"game_id": game_id or f"{season}_{week:02d}_{away}_{home}", "season": str(season), "game_type": kind,
            "week": str(week), "away_team": away, "away_score": str(away_score), "home_team": home,
            "home_score": str(home_score), "gameday": day, "gametime": time, "location": location}


def player(season, week, team, opponent, position, points, player_id=None, name=None, season_type="REG"):
    """One scored row; ``position`` is a bucket name."""
    player_id = player_id or f"{team}-{position}"
    return PlayerGame(season, week, season_type, player_id, name or player_id, *POSITIONS[position], team, opponent,
                      Decimal(str(points)))


def side(season, week, team, opponent, qb=10, dst=5):
    """The smallest loaded team-game: a quarterback and a defense."""
    return [player(season, week, team, opponent, "qb", qb), player(season, week, team, opponent, "dst", dst)]


def both(season, week, away, home, away_qb=10, home_qb=10):
    return side(season, week, away, home, away_qb) + side(season, week, home, away, home_qb)


def dicts(tables: Tables, name: str) -> list[dict]:
    return [dict(zip(matchup.HEADERS[name], row, strict=True)) for row in getattr(tables, name)]


def encoded(tables: Tables) -> dict[str, bytes]:
    return {name: csv_bytes(matchup.HEADERS[name], getattr(tables, name)) for name in matchup.FILES}


def lines(tables: Tables, name: str) -> list[str]:
    return encoded(tables)[name].decode("utf-8").splitlines()[1:]


def team_games(players, games, seasons=(2024,), decimals=2):
    rows = dicts(build_tables(players, games, list(seasons), decimals), "team_games")
    for r in rows:
        for s in ("ff", "ffa"):
            assert dec(r[f"{s}_off"]) == sum(dec(r[f"{s}_{b}"]) for b in PARTS)
            assert dec(r[f"{s}_total"]) == dec(r[f"{s}_off"]) + dec(r[f"{s}_dst"])
    return rows


def upcoming(games):
    return dicts(build_tables(None, games, [2024], 2), "upcoming")


def ids(rows):
    return [r["game_id"] for r in rows]


def dec(value) -> Decimal:
    return Decimal(repr(value))


# --- interface --------------------------------------------------------------------------------

def test_headers_are_the_published_ones():
    assert ",".join(matchup.TEAM_GAMES_HEADER) == (
        "game_id,season,season_type,game_type,week,game_date,team,opponent,venue,team_game_no,season_game_no,"
        "points_for,points_against,result,ff_qb,ff_rb,ff_wr,ff_te,ff_k,ff_dst,ff_off,ff_total,ffa_qb,ffa_rb,ffa_wr,"
        "ffa_te,ffa_k,ffa_dst,ffa_off,ffa_total")
    assert ",".join(matchup.TEAM_SEASON_HEADER) == (
        "season,team,games,ff_qb_avg,ff_qb_rank,ffa_qb_avg,ffa_qb_rank,ff_rb_avg,ff_rb_rank,ffa_rb_avg,ffa_rb_rank,"
        "ff_wr_avg,ff_wr_rank,ffa_wr_avg,ffa_wr_rank,ff_te_avg,ff_te_rank,ffa_te_avg,ffa_te_rank,ff_k_avg,ff_k_rank,"
        "ffa_k_avg,ffa_k_rank,ff_dst_avg,ff_dst_rank,ffa_dst_avg,ffa_dst_rank,ff_off_avg,ff_off_rank,ffa_off_avg,"
        "ffa_off_rank,ff_total_avg,ff_total_rank,ffa_total_avg,ffa_total_rank")
    assert ",".join(matchup.TOP_PLAYERS_VS_OPP_HEADER) == (
        "team,opponent,position_group,rank,player_id,player_display_name,games,ff_sum,ff_avg,key")
    assert ",".join(matchup.UPCOMING_HEADER) == (
        "season,week,season_type,game_type,game_id,game_date,game_time,away,home,neutral,label")


@pytest.mark.parametrize("name, width", [("team_games", 30), ("team_season", 35), ("top_players_vs_opp", 10),
                                         ("upcoming", 11)])
def test_header_widths_and_unique_names(name, width):
    header = matchup.HEADERS[name]
    assert type(header) is list and len(header) == len(set(header)) == width
    assert matchup.FILES[name] == f"matchup/{name}.csv"


def test_tables_franchises_and_game_types():
    assert Tables._fields == tuple(matchup.FILES) == tuple(matchup.HEADERS)
    assert " ".join(sorted(matchup.FRANCHISES)) == (
        "ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GB HOU IND JAX KC LA LAC LV MIA MIN NE NO NYG NYJ PHI PIT SEA SF "
        "TB TEN WAS")
    assert matchup.GAME_TYPES == ("REG", "WC", "DIV", "CON", "SB")


# --- which rows count -------------------------------------------------------------------------

@pytest.mark.parametrize("position, group, expected", [
    ("QB", "QB", "qb"), ("RB", "RB", "rb"), ("FB", "RB", "rb"), ("WR", "WR", "wr"), ("TE", "TE", "te"),
    ("K", "SPEC", "k"), ("K", "KICKERS", "k"), ("P", "SPEC", None), ("LS", "SPEC", None), ("CB", "DB", None),
    ("ILB", "LB", None), ("DT", "DL", None), ("G", "OL", None), ("DST", "DST", "dst"), ("K", "DST", "dst"),
    ("k", "SPEC", None), ("QB", "qb", None), ("", "", None),
])
def test_bucket(position, group, expected):
    assert bucket(position, group) == expected


def test_rows_outside_the_buckets_do_not_count():
    corner = PlayerGame(2024, 1, "REG", "cb", "Corner", "CB", "DB", "KC", "BUF", Decimal("99"))
    rows = team_games(both(2024, 1, "KC", "BUF") + [corner], [game(2024, 1, "KC", "BUF", (1, 2))])
    assert [(r["team"], r["ff_total"]) for r in rows] == [("BUF", 15), ("KC", 15)]


# --- team games -------------------------------------------------------------------------------

def test_one_game_by_hand():
    players = [player(2024, 1, "KC", "BUF", b, p) for b, p in
               zip(BUCKETS, ["20.5", "0.1", "7", "3.25", "9", "50"])]
    players += [player(2024, 1, "KC", "BUF", "rb", "0.2", "KC-rb2")]
    players += [player(2024, 1, "BUF", "KC", "qb", "-1.5"), player(2024, 1, "BUF", "KC", "dst", "40")]
    tables = build_tables(players, [game(2024, 1, "KC", "BUF", (27, 20), "2024-09-08")], [2024], 2)
    assert lines(tables, "team_games") == [
        "2024_01_KC_BUF,2024,REG,REG,1,2024-09-08,BUF,KC,Home,1,1,20,27,L,"
        "-1.5,0,0,0,0,40,-1.5,38.5,20.5,0.3,7,3.25,9,50,40.05,90.05",
        "2024_01_KC_BUF,2024,REG,REG,1,2024-09-08,KC,BUF,Away,1,1,27,20,W,"
        "20.5,0.3,7,3.25,9,50,40.05,90.05,-1.5,0,0,0,0,40,-1.5,38.5",
    ]


def test_relocated_team_and_unknown_game_type():
    games = [game(2024, 1, "KC", "OAK", (1, 2)), game(2024, 1, "BUF", "MIA", (1, 2), kind="PRE")]
    rows = team_games(both(2024, 1, "KC", "LV") + both(2024, 1, "BUF", "MIA"), games)
    assert [(r["game_id"], r["team"], r["opponent"]) for r in rows] == [
        ("2024_01_KC_OAK", "KC", "LV"), ("2024_01_KC_OAK", "LV", "KC")]


@pytest.mark.parametrize("score", [(7, ""), ("", 7), ("NA", 7), ("", "")])
def test_one_score_of_two_means_unscored(score):
    games = [game(2024, 1, "KC", "BUF", score)]
    rows = team_games(both(2024, 1, "KC", "BUF"), games)
    assert [(r["points_for"], r["points_against"], r["result"]) for r in rows] == [(None, None, None)] * 2
    assert ids(upcoming(games)) == ["2024_01_KC_BUF"]


@pytest.mark.parametrize("field", ["season", "week"])
def test_schedule_rows_without_season_or_week_are_skipped(field):
    broken = game(2024, 1, "KC", "BUF") | {field: "NA"}
    usable = game(2024, 2, "MIA", "NE")
    tables = build_tables(both(2024, 1, "KC", "BUF"), [broken, usable], [2024], 2)
    assert tables[:3] == ([], [], []) and ids(dicts(tables, "upcoming")) == ["2024_02_MIA_NE"]


def test_spaces_around_schedule_values_do_not_matter():
    clean = game(2024, 1, "OAK", "BUF", None, "2024-09-08", location="Neutral")
    spaced = {name: f" {value} " for name, value in clean.items()}
    assert upcoming([spaced]) == upcoming([clean])
    assert [r["label"] for r in upcoming([spaced])] == ["LV v BUF (neutral)"]


def test_two_games_of_one_team_in_one_week_are_left_out():
    games = [game(2024, 1, "KC", "BUF", (1, 2)), game(2024, 1, "MIA", "KC", (1, 2)), game(2024, 1, "NYJ", "NE", (1, 2))]
    players = both(2024, 1, "KC", "BUF") + side(2024, 1, "MIA", "KC") + both(2024, 1, "NYJ", "NE")
    tables = build_tables(players, games, [2024], 2)
    assert {r["game_id"] for r in dicts(tables, "team_games")} == {"2024_01_NYJ_NE"}
    assert {r["team"] for r in dicts(tables, "top_players_vs_opp")} == {"NYJ", "NE"}
    assert [r["team"] for r in dicts(tables, "team_season")] == ["NE", "NYJ", "LEAGUE"]


# Which games are published: the first game is always whole, the second one is the case.
KC, BUF = side(2024, 1, "KC", "BUF"), side(2024, 1, "BUF", "KC")


@pytest.mark.parametrize("rows", [
    pytest.param([], id="final score but no statistics"),
    pytest.param(KC, id="one team only"),
    pytest.param(KC + BUF[1:], id="defense without players"),
    pytest.param(KC + BUF[:1], id="players without defense"),
    pytest.param(KC[:1] + BUF[:1], id="no defense on either side"),
])
def test_incomplete_game_is_left_out_until_it_is_whole(rows):
    games = [game(2024, 1, "KC", "BUF", (1, 2)), game(2024, 1, "NYJ", "NE", (3, 3))]
    other = both(2024, 1, "NYJ", "NE")
    tables = build_tables(other + rows, games, [2024], 2)
    assert encoded(tables) == encoded(build_tables(other, games, [2024], 2))
    assert len(tables.team_games) == 2 and {r[0] for r in tables.top_players_vs_opp} == {"NYJ", "NE"}
    missing = [r for r in KC + BUF if r not in rows]
    whole = build_tables(other + KC + BUF, games, [2024], 2)
    assert encoded(build_tables(other + rows + missing, games, [2024], 2)) == encoded(whole)
    assert len(whole.team_games) == 4


def test_defender_rows_do_not_load_a_team():
    corner = PlayerGame(2024, 1, "REG", "cb", "Corner", "CB", "DB", "BUF", "KC", Decimal("9"))
    assert team_games(KC + BUF[1:] + [corner], [game(2024, 1, "KC", "BUF", (1, 2))]) == []


def test_unscored_game_with_statistics_counts():
    games = [game(2024, 1, "KC", "BUF", (30, 20)), game(2024, 2, "BUF", "KC")]
    tables = build_tables(both(2024, 1, "KC", "BUF", 10, 20) + both(2024, 2, "BUF", "KC", 30, 40), games, [2024], 2)
    assert [(r["team"], r["team_game_no"], r["result"]) for r in dicts(tables, "team_games")] == [
        ("BUF", 1, "L"), ("KC", 1, "W"), ("BUF", 2, None), ("KC", 2, None)]
    assert [(r["team"], r["games"], r["ff_qb_avg"]) for r in dicts(tables, "team_season")] == [
        ("BUF", 2, 25), ("KC", 2, 25), ("LEAGUE", 4, 25)]
    assert ids(dicts(tables, "upcoming")) == ["2024_02_BUF_KC"]          # listed in both files


def test_bye_and_postponed_game_have_no_row():
    games = [game(2024, 1, "KC", "BUF", (1, 2)), game(2024, 2, "KC", "NE"), game(2024, 3, "KC", "MIA", (1, 2))]
    rows = team_games(both(2024, 1, "KC", "BUF") + both(2024, 3, "KC", "MIA"), games)
    assert [(r["week"], r["team_game_no"]) for r in rows if r["team"] == "KC"] == [(1, 1), (3, 2)]


def test_neutral_tie():
    rows = team_games(both(2024, 1, "KC", "BUF"), [game(2024, 1, "KC", "BUF", (20, 20), location="Neutral")])
    assert [(r["venue"], r["result"]) for r in rows] == [("Neutral", "T")] * 2


@pytest.mark.parametrize("location", ["Home", "", "neutral", "Away"])
def test_home_win_and_any_other_location(location):
    rows = team_games(both(2024, 1, "KC", "BUF"), [game(2024, 1, "KC", "BUF", (9, 10), location=location)])
    assert [(r["team"], r["result"], r["venue"]) for r in rows] == [("BUF", "W", "Home"), ("KC", "L", "Away")]


@pytest.mark.parametrize("day, published", [
    ("2024-09-08", "2024-09-08"), ("2025-01-05", "2025-01-05"), ("2024-02-30", None), ("2026-01-01", None),
    ("2023-12-31", None), ("20240908", None), ("2024-9-8", None), ("TBD", None), ("", None),
])
def test_game_date_is_blank_unless_valid(day, published):
    rows = team_games(both(2024, 1, "KC", "BUF"), [game(2024, 1, "KC", "BUF", (1, 2), day)])
    assert {r["game_date"] for r in rows} == {published}


def test_missing_schedule_columns_count_as_blank():
    row = game(2024, 1, "KC", "BUF", (1, 2))
    for name in ("gameday", "gametime", "location"):
        del row[name]
    assert [(r["game_date"], r["venue"]) for r in team_games(both(2024, 1, "KC", "BUF"), [row])] == [
        (None, "Home"), (None, "Away")]


def test_game_numbers_follow_the_dates_and_restart_by_season():
    games = [
        game(2023, 1, "KC", "BUF", (1, 2), "2023-09-10"),
        game(2024, 1, "KC", "BUF", (1, 2), "2024-09-08"),
        game(2024, 2, "KC", "MIA", (1, 2), "2024-10-01"),                # moved behind week 3
        game(2024, 3, "KC", "NE", (1, 2), "2024-09-22"),
        game(2024, 19, "KC", "BUF", (1, 2), "2025-01-11", kind="WC"),
    ]
    players = [r for g in games for r in both(int(g["season"]), int(g["week"]), g["away_team"], g["home_team"])]
    rows = team_games(players, games, [2023, 2024])
    assert [(r["season"], r["week"], r["team_game_no"], r["season_game_no"]) for r in rows if r["team"] == "KC"] == [
        (2023, 1, 1, 1), (2024, 1, 2, 1), (2024, 2, 4, 3), (2024, 3, 3, 2), (2024, 19, 5, 4)]


def test_undated_game_is_numbered_first_in_its_season():
    games = [game(2024, 1, "KC", "BUF", (1, 2), "2024-09-08"), game(2024, 2, "KC", "NE", (1, 2), "")]
    rows = team_games(both(2024, 1, "KC", "BUF") + both(2024, 2, "KC", "NE"), games)
    assert [(r["week"], r["team_game_no"]) for r in rows if r["team"] == "KC"] == [(1, 2), (2, 1)]


def test_undated_game_is_numbered_after_the_season_before():
    games = [game(2023, 1, "KC", "BUF", (1, 2), "2023-09-10"), game(2024, 1, "KC", "BUF", (1, 2), "")]
    rows = team_games(both(2023, 1, "KC", "BUF") + both(2024, 1, "KC", "BUF"), games, [2023, 2024])
    assert [(r["season"], r["team_game_no"]) for r in rows if r["team"] == "KC"] == [(2023, 1), (2024, 2)]


def test_playoff_round_comes_from_the_game_type():
    games = [game(2024, 2, "KC", "SF", (25, 22), "2024-09-15", kind="SB", location="Neutral")]
    tables = build_tables(both(2024, 2, "KC", "SF"), games, [2024], 2)
    assert {(r["season_type"], r["game_type"], r["week"]) for r in dicts(tables, "team_games")} == {("POST", "SB", 2)}
    assert tables.team_season == []                                      # regular season only
    assert len(tables.top_players_vs_opp) == 2


def test_moved_window_equals_data_without_the_first_season():
    games = [game(s, w, "KC", "BUF", (s % 7, w)) for s in (2023, 2024) for w in (1, 2)]
    players = [r for s in (2023, 2024) for w in (1, 2) for r in both(s, w, "KC", "BUF", s % 10, w)]
    moved = encoded(build_tables(players, games, [2024], 2))
    assert moved == encoded(build_tables([p for p in players if p.season == 2024],
                                         [g for g in games if g["season"] == "2024"], [2024], 2))
    assert moved != encoded(build_tables(players, games, [2023, 2024], 2))


# --- rounding ---------------------------------------------------------------------------------

def test_sums_carry_no_binary_noise():
    players = both(2024, 1, "KC", "BUF", "0.1") + [player(2024, 1, "KC", "BUF", "qb", "0.2", "KC-qb2")]
    assert lines(build_tables(players, [game(2024, 1, "KC", "BUF", (1, 2))], [2024], 2), "team_games")[1].split(
        ",")[14] == "0.3"


@pytest.mark.parametrize("sign, average", [("", "5.03"), ("-", "-5.03")])
def test_average_on_a_half_rounds_away_from_zero(sign, average):
    games = [game(2024, w, "KC", "BUF", (1, 2)) for w in (1, 2)]
    players = both(2024, 1, "KC", "BUF", sign + "10.05") + both(2024, 2, "KC", "BUF", 0)
    tables = build_tables(players, games, [2024], 2)
    assert lines(tables, "team_season")[1].startswith(f"2024,KC,2,{average},")
    assert lines(tables, "top_players_vs_opp")[1] == f"KC,BUF,QB,1,KC-qb,KC-qb,2,{sign}10.05,{average},KC|BUF|QB|1"


def test_decimals_setting():
    tables = build_tables(both(2024, 1, "KC", "BUF", "1.25"), [game(2024, 1, "KC", "BUF", (1, 2))], [2024], 1)
    assert dicts(tables, "team_games")[1]["ff_qb"] == 1.3


def test_values_are_rounded_once_from_their_unrounded_total():
    """Points with more decimals than the output: nothing is rounded before it is added or averaged."""
    games = [game(2024, w, "KC", "BUF", (1, 2)) for w in (1, 2)]
    players = [r for w, points in ((1, "0.004"), (2, "0.005")) for team, other in (("KC", "BUF"), ("BUF", "KC"))
               for r in side(2024, w, team, other, points, "0.006") + [player(2024, w, team, other, "rb", "0.004")]]
    tables = build_tables(players, games, [2024], 2)
    kc = dicts(tables, "team_games")[1]                                  # week 1: 0.008 and 0.014
    assert (kc["ff_qb"], kc["ff_rb"], kc["ff_dst"], kc["ff_off"], kc["ff_total"]) == (0, 0, 0.01, 0.01, 0.01)
    for row in dicts(tables, "team_season"):
        assert row["ff_qb_avg"] == row["ffa_qb_avg"] == 0                # 0.009 / 2, not 0.01 / 2
    top = dicts(tables, "top_players_vs_opp")[0]
    assert (top["ff_sum"], top["ff_avg"]) == (0.01, 0)


# --- team seasons -----------------------------------------------------------------------------

def test_ties_share_a_rank_and_the_next_is_skipped():
    games = [game(2024, 1, "KC", "BUF", (1, 2)), game(2024, 1, "MIA", "NE", (1, 2))]
    rows = dicts(build_tables(both(2024, 1, "KC", "BUF", 30, 20) + both(2024, 1, "MIA", "NE", 20, 10), games,
                              [2024], 2), "team_season")
    assert [(r["team"], r["ff_qb_avg"], r["ff_qb_rank"], r["ffa_qb_avg"], r["ffa_qb_rank"]) for r in rows] == [
        ("BUF", 20, 2, 30, 1), ("KC", 30, 1, 20, 2), ("MIA", 20, 2, 10, 4), ("NE", 10, 4, 20, 2),
        ("LEAGUE", 20, None, 20, None)]
    assert {r["ff_rb_rank"] for r in rows[:4]} == {1}                    # nobody scored: all tied at 0


def test_rank_uses_the_rounded_average():
    games = [game(2024, w, "KC", "BUF", (1, 2)) for w in (1, 2, 3)]
    players = [r for w, kc, buf in ((1, "10.00", "10.01"), (2, 0, 0), (3, 0, 0))
               for r in both(2024, w, "KC", "BUF", kc, buf)]             # 3.3333 and 3.3367: 3.33 and 3.34
    rows = dicts(build_tables(players, games, [2024], 2), "team_season")
    assert [(r["ff_qb_avg"], r["ff_qb_rank"]) for r in rows[:2]] == [(3.34, 1), (3.33, 2)]
    rows = dicts(build_tables(players, games, [2024], 1), "team_season")
    assert [(r["ff_qb_avg"], r["ff_qb_rank"]) for r in rows[:2]] == [(3.3, 1), (3.3, 1)]


def test_league_row_is_weighted_by_games():
    """KC plays twice, BUF and NE once: 4 team-games, 60 quarterback points."""
    games = [game(2024, 1, "KC", "BUF", (1, 2)), game(2024, 2, "KC", "NE", (1, 2))]
    rows = dicts(build_tables(both(2024, 1, "KC", "BUF", 10, 20) + both(2024, 2, "KC", "NE", 6, 24), games, [2024], 2),
                 "team_season")
    assert [(r["team"], r["games"], r["ff_qb_avg"]) for r in rows] == [
        ("BUF", 1, 20), ("KC", 2, 8), ("NE", 1, 24), ("LEAGUE", 4, 15)]
    league = rows[-1]
    for b in BUCKETS + ["off", "total"]:
        assert league[f"ff_{b}_avg"] == league[f"ffa_{b}_avg"]
        assert league[f"ff_{b}_rank"] is None and league[f"ffa_{b}_rank"] is None
        assert all(r[f"ff_{b}_rank"] in (1, 2, 3) for r in rows[:3])


def test_first_week_of_a_new_season():
    games = [game(2023, 1, "KC", "BUF", (1, 2)), game(2023, 1, "MIA", "NE", (1, 2)), game(2024, 1, "KC", "NE", (1, 2))]
    players = both(2023, 1, "KC", "BUF") + both(2023, 1, "MIA", "NE") + both(2024, 1, "KC", "NE", 9, 8)
    rows = dicts(build_tables(players, games, [2023, 2024], 2), "team_season")
    assert [(r["season"], r["team"], r["ff_qb_rank"]) for r in rows[5:]] == [
        (2024, "KC", 1), (2024, "NE", 2), (2024, "LEAGUE", None)]


# --- top scorers ------------------------------------------------------------------------------

def tops(players, games, position, seasons=(2024,)):
    rows = dicts(build_tables(players, games, list(seasons), 2), "top_players_vs_opp")
    return [r for r in rows if r["position_group"] == position]


def test_sixth_scorer_is_dropped_and_ties_go_by_player_id():
    backs = [("f", 1), ("e", 7), ("d", 7), ("c", 0), ("b", "-0.5"), ("a", 12)]
    players = both(2024, 1, "KC", "BUF") + [player(2024, 1, "KC", "BUF", "rb", p, i) for i, p in backs]
    rows = tops(players, [game(2024, 1, "KC", "BUF", (1, 2))], "RB")
    assert [(r["rank"], r["player_id"], r["ff_sum"]) for r in rows] == [
        (1, "a", 12), (2, "d", 7), (3, "e", 7), (4, "f", 1), (5, "c", 0)]
    assert [r["key"] for r in rows] == [f"KC|BUF|RB|{n}" for n in (1, 2, 3, 4, 5)]


def test_a_negative_total_is_listed():
    rows = tops(both(2024, 1, "KC", "BUF", "-2.5"), [game(2024, 1, "KC", "BUF", (1, 2))], "QB")
    assert [(r["team"], r["ff_sum"], r["ff_avg"]) for r in rows] == [("BUF", 10, 10), ("KC", -2.5, -2.5)]


def test_sort_order_and_no_defense():
    players = both(2024, 1, "KC", "BUF") + [player(2024, 1, "KC", "BUF", b, 1) for b in ("wr", "te", "k", "rb")]
    rows = dicts(build_tables(players, [game(2024, 1, "KC", "BUF", (1, 2))], [2024], 2), "top_players_vs_opp")
    assert [(r["team"], r["position_group"]) for r in rows] == [
        ("BUF", "QB"), ("KC", "K"), ("KC", "QB"), ("KC", "RB"), ("KC", "TE"), ("KC", "WR")]


def test_all_meetings_count_with_the_playoffs_and_the_latest_name():
    games = [game(2023, 5, "KC", "BUF", (1, 2)), game(2024, 1, "BUF", "KC", (1, 2)),
             game(2024, 19, "BUF", "KC", (1, 2), kind="WC")]
    players = both(2023, 5, "KC", "BUF") + both(2024, 1, "BUF", "KC") + both(2024, 19, "BUF", "KC")
    players += [player(2024, 1, "KC", "BUF", "wr", 4, "w", "New Name"),
                player(2023, 5, "KC", "BUF", "wr", 3, "w", "Old Name"),
                player(2024, 19, "KC", "BUF", "wr", 5, "w", "Newest Name", "POST")]
    seasons = (2023, 2024)
    assert [list(r.values()) for r in tops(players, games, "WR", seasons)] == [
        ["KC", "BUF", "WR", 1, "w", "Newest Name", 3, 12, 4, "KC|BUF|WR|1"]]


def test_a_traded_player_is_listed_under_each_team():
    games = [game(2024, 1, "KC", "BUF", (1, 2)), game(2024, 9, "NYJ", "BUF", (1, 2))]
    players = both(2024, 1, "KC", "BUF") + both(2024, 9, "NYJ", "BUF")
    players += [player(2024, 1, "KC", "BUF", "wr", 8, "w"), player(2024, 9, "NYJ", "BUF", "wr", 3, "w")]
    assert [(r["team"], r["games"], r["ff_sum"]) for r in tops(players, games, "WR")] == [("KC", 1, 8), ("NYJ", 1, 3)]


def test_two_positions_of_one_player_are_two_entries():
    games = [game(2024, 1, "KC", "BUF", (1, 2)), game(2024, 2, "KC", "BUF", (1, 2))]
    players = both(2024, 1, "KC", "BUF") + both(2024, 2, "KC", "BUF")
    players += [player(2024, 1, "KC", "BUF", "te", 8, "x", "As TE"),
                player(2024, 2, "KC", "BUF", "rb", 3, "x", "As RB")]
    assert [(r["player_display_name"], r["games"], r["ff_sum"]) for p in ("TE", "RB") for r in tops(players, games, p)
            ] == [("As TE", 1, 8), ("As RB", 1, 3)]


def test_the_opponent_comes_from_the_schedule():
    players = both(2024, 1, "KC", "BUF")
    players[0] = players[0]._replace(opponent_team="SEA", season_type="POST")
    tables = build_tables(players, [game(2024, 1, "KC", "BUF", (1, 2))], [2024], 2)
    assert encoded(tables) == encoded(build_tables(both(2024, 1, "KC", "BUF"), [game(2024, 1, "KC", "BUF", (1, 2))],
                                                   [2024], 2))


# --- upcoming games ---------------------------------------------------------------------------

DONE = (20, 17)


def test_monday_night_and_the_whole_next_week():
    games = [game(2024, 10, "KC", "BUF", DONE, "2024-11-10"),
             game(2024, 10, "MIA", "LA", None, "2024-11-11", "20:15"),
             game(2024, 11, "NE", "NYJ", None, "2024-11-17", "16:25"),
             game(2024, 11, "SEA", "SF", None, "2024-11-17", "13:00"),
             game(2024, 11, "ATL", "TB", None, "2024-11-17", "13:00"),
             game(2024, 11, "DAL", "HOU", None, "2024-11-14", "20:15", location="Neutral"),
             game(2024, 12, "KC", "CAR", None, "2024-11-24")]
    tables = build_tables(None, games[::-1], [2024], 2)
    assert lines(tables, "upcoming") == [
        "2024,10,REG,REG,2024_10_MIA_LA,2024-11-11,20:15,MIA,LA,0,MIA at LA",
        "2024,11,REG,REG,2024_11_DAL_HOU,2024-11-14,20:15,DAL,HOU,1,DAL v HOU (neutral)",
        "2024,11,REG,REG,2024_11_ATL_TB,2024-11-17,13:00,ATL,TB,0,ATL at TB",
        "2024,11,REG,REG,2024_11_SEA_SF,2024-11-17,13:00,SEA,SF,0,SEA at SF",
        "2024,11,REG,REG,2024_11_NE_NYJ,2024-11-17,16:25,NE,NYJ,0,NE at NYJ",
    ]


def cancelled(day, *, week_12_score=None):
    """Week 10 has one unscored game dated ``day``; its week and the next one were played."""
    return [game(2024, 10, "KC", "BUF", DONE, "2024-11-10"),
            game(2024, 10, "ATL", "IND", None, day),
            game(2024, 11, "NE", "NYJ", DONE, "2024-11-17"),
            game(2024, 11, "SEA", "SF", None, "2024-11-18", "20:15"),
            game(2024, 12, "KC", "CAR", week_12_score, "2024-11-21"),
            game(2024, 12, "ATL", "TB", None, "2024-11-24"),
            game(2024, 13, "NE", "MIA", None, "2024-12-01")]


@pytest.mark.parametrize("day", ["2024-11-10", "2024-11-16", "", "TBD"])
def test_cancelled_game_does_not_hide_the_coming_week(day):
    assert ids(upcoming(cancelled(day))) == ["2024_11_SEA_SF", "2024_12_KC_CAR", "2024_12_ATL_TB"]


def test_cancelled_game_is_listed_until_a_later_week_has_a_score():
    games = cancelled("2024-11-10")
    games[2] = game(2024, 11, "NE", "NYJ", None, "2024-11-17")
    assert ids(upcoming(games)) == ["2024_10_ATL_IND", "2024_11_NE_NYJ", "2024_11_SEA_SF"]


@pytest.mark.parametrize("day", ["2024-11-17", "2024-11-26"])
def test_postponed_game_dated_on_or_after_the_anchor_date_is_kept(day):
    """The week of the last scored game is 11 and its latest scored game was on 17 November."""
    listed = upcoming(cancelled(day))
    assert sorted(ids(listed)) == ["2024_10_ATL_IND", "2024_11_SEA_SF"]


def test_the_anchor_date_is_the_latest_of_its_week():
    """Week 11 has final scores on 14 and 17 November, so a week-10 game of the 15th is stale."""
    games = cancelled("2024-11-15") + [game(2024, 11, "PHI", "WAS", DONE, "2024-11-14")]
    assert ids(upcoming(games)) == ["2024_11_SEA_SF", "2024_12_KC_CAR", "2024_12_ATL_TB"]


def test_the_anchor_week_is_in_the_latest_season():
    """Week 22 of the season before is not later than week 11."""
    games = [game(2023, 22, "KC", "SF", DONE, "2024-02-11", kind="SB")] + cancelled("2024-11-10")
    assert ids(upcoming(games)) == ["2024_11_SEA_SF", "2024_12_KC_CAR", "2024_12_ATL_TB"]


@pytest.mark.parametrize("unscored_day", ["2024-11-10", "2024-11-26"])
@pytest.mark.parametrize("wrong_day", ["2025-11-10", "TBD"])
def test_the_anchor_date_ignores_other_weeks(unscored_day, wrong_day):
    """One early scored game dated a year ahead, or not at all, changes nothing."""
    games = cancelled(unscored_day)
    games[0] = game(2024, 10, "KC", "BUF", DONE, wrong_day)
    assert upcoming(games) == upcoming(cancelled(unscored_day))


@pytest.mark.parametrize("day, listed", [("", False), ("2024-11-10", True)])
def test_without_an_anchor_date_only_undated_games_are_stale(day, listed):
    games = [game(2024, 10, "ATL", "IND", None, day), game(2024, 11, "NE", "NYJ", DONE, "")]
    assert ids(upcoming(games)) == ["2024_10_ATL_IND"] * listed


@pytest.mark.parametrize("week", [11, 12])
def test_undated_game_of_the_anchor_week_or_later_is_kept_and_sorted_last(week):
    games = cancelled("2024-11-10") + [game(2024, week, "DAL", "WAS", None, "soon", "")]
    listed = upcoming(games)
    assert ids(listed)[-1] == f"2024_{week}_DAL_WAS" and len(listed) == 4
    assert listed[-1]["game_date"] is None and listed[-1]["game_time"] is None


def test_undated_games_sort_by_time_then_id_with_a_blank_time_last():
    games = [game(2024, 1, "KC", "BUF", time=""), game(2024, 1, "NE", "NYJ", time="16:25"),
             game(2024, 1, "SEA", "SF", time="13:00"), game(2024, 1, "ATL", "TB", time="13:00")]
    assert ids(upcoming(games)) == ["2024_01_ATL_TB", "2024_01_SEA_SF", "2024_01_NE_NYJ", "2024_01_KC_BUF"]


def test_playoff_games_wait_for_both_teams():
    games = [game(2024, 18, "KC", "BUF", DONE, "2025-01-05"),
             game(2024, 19, "DEN", "OAK", None, "2025-01-11", kind="WC"),
             game(2024, 20, "TBD", "KC", None, "2025-01-18", kind="DIV"),
             game(2024, 20, "AFC", "NFC", None, "2025-01-18", kind="DIV"),
             game(2024, 20, "KC", "KC", None, "2025-01-18", kind="DIV")]
    assert [(r["game_id"], r["home"], r["season_type"], r["game_type"]) for r in upcoming(games)] == [
        ("2024_19_DEN_OAK", "LV", "POST", "WC")]
    assert upcoming([games[0]] + games[2:]) == []                        # between two rounds


def test_after_the_super_bowl_only_the_header_is_left():
    tables = build_tables(None, [game(2024, 22, "KC", "PHI", DONE, "2025-02-09", kind="SB")], [2024], 2)
    assert encoded(tables)["upcoming"] == (",".join(matchup.UPCOMING_HEADER) + "\n").encode()


def test_next_season_is_listed_although_it_is_outside_the_window():
    games = [game(2024, 22, "KC", "PHI", DONE, "2025-02-09", kind="SB")]
    games += [game(2025, w, "KC", "BUF", None, f"2025-09-{7 * w:02d}") for w in (3, 2, 1)]
    assert [(r["season"], r["week"]) for r in upcoming(games)] == [(2025, 1), (2025, 2)]


def test_nothing_is_stale_before_the_first_final_score():
    assert len(upcoming([game(2024, 1, "KC", "BUF"), game(2024, 2, "NE", "NYJ", None, "2024-09-15")])) == 2


def test_labels_differ_when_the_same_pairing_is_listed_twice():
    games = [game(2024, 18, "BAL", "CIN", None, "2025-01-05"), game(2024, 18, "KC", "BUF", None, "2025-01-05"),
             game(2024, 19, "BAL", "CIN", None, "2025-01-11", kind="WC"),
             game(2024, 19, "BUF", "KC", None, "2025-01-11", kind="WC")]
    assert {r["label"] for r in upcoming(games)} == {
        "BAL at CIN (week 18)", "BAL at CIN (week 19)", "KC at BUF", "BUF at KC"}


# --- league not active ------------------------------------------------------------------------

def test_no_league_gives_three_empty_tables_and_a_normal_upcoming():
    games = [game(2024, 1, "KC", "BUF", DONE, "2024-09-08"), game(2024, 2, "KC", "NE", None, "2024-09-15")]
    tables = build_tables(None, games, [2024], 2)
    assert tables[:3] == ([], [], [])
    assert tables.upcoming == build_tables(both(2024, 1, "KC", "BUF"), games, [2024], 2).upcoming != []


# --- input guard ------------------------------------------------------------------------------

def weekly(count, *, season=2024, score=DONE, day="2024-09-08", location="Home"):
    return [game(season, w, "KC", "BUF", score, day, location=location) for w in range(1, count + 1)]


def statistics(count, season=2024):
    return [r for w in range(1, count + 1) for r in both(season, w, "KC", "BUF")]


NO_GAME_TYPE = "^no schedule row has a known game type$"


def without_game_type(games):
    return [{name: value for name, value in g.items() if name != "game_type"} for g in games]


@pytest.mark.parametrize("with_league", [True, False])
@pytest.mark.parametrize("unusable", [
    pytest.param(without_game_type(weekly(3)), id="column dropped"),
    pytest.param([g | {"game_type": ""} for g in weekly(3)], id="blank"),
    pytest.param([g | {"game_type": kind} for g, kind in zip(weekly(3), ("PRE", "reg", "NA"))], id="unknown"),
])
def test_guard_on_a_schedule_without_a_known_game_type(unusable, with_league):
    def build(games):
        return build_tables(statistics(4) if with_league else None, games, [2024], 2)

    with pytest.raises(MatchupError, match=NO_GAME_TYPE):
        build(unusable)
    # One usable row is enough, wherever it stands; the others are ignored.
    usable = game(2024, 4, "KC", "BUF", None, "2024-09-29")
    for games in ([usable, *unusable], [*unusable, usable]):
        tables = build(games)
        assert ids(dicts(tables, "upcoming")) == ["2024_04_KC_BUF"]
        assert len(tables.team_games) == (2 if with_league else 0)


def test_the_game_type_guard_comes_first():
    """41 D/ST team-games without a published game break rule 4 as well."""
    with pytest.raises(MatchupError, match=NO_GAME_TYPE):
        build_tables(statistics(41), without_game_type(weekly(41, day="", location="")), [2024], 2)


@pytest.mark.parametrize("players", [None, []])
def test_an_empty_schedule_is_not_a_damaged_one(players):
    assert build_tables(players, [], [2024], 2) == Tables([], [], [], [])


GUARDED = [
    pytest.param({"day": "TBD"}, "final games have no valid date", id="date"),
    pytest.param({"location": "Neutral Site"}, "final games have a location other than Home or Neutral", id="location"),
]


@pytest.mark.parametrize("with_league", [True, False])
@pytest.mark.parametrize("fault, rule", GUARDED)
def test_guard_on_the_schedule(fault, rule, with_league):
    def build(count):
        return build_tables(statistics(count) if with_league else None, weekly(count, **fault), [2024], 2)

    assert len(build(20).team_games) == (40 if with_league else 0)
    with pytest.raises(MatchupError, match=f"^21 {rule}"):
        build(21)


@pytest.mark.parametrize("location", ["Home", "Neutral"])
def test_healthy_games_beyond_the_limit_pass_the_guard(location):
    assert build_tables(None, weekly(21, location=location), [2024], 2) == Tables([], [], [], [])
    assert len(build_tables(statistics(21), weekly(21, location=location), [2024], 2).team_games) == 42


@pytest.mark.parametrize("fault, rule", GUARDED)
def test_guard_looks_only_at_final_games_of_the_window(fault, rule):
    old = weekly(25, season=2023, **({"day": "2023-09-10"} | fault))
    build_tables([], old + weekly(20, **fault) + weekly(5, **(fault | {"score": None})), [2024], 2)


def test_guard_on_published_games_without_a_score():
    assert len(build_tables(statistics(20), weekly(20, score=None), [2024], 2).team_games) == 40
    with pytest.raises(MatchupError, match="^21 published games have no final score"):
        build_tables(statistics(21), weekly(21, score=None), [2024], 2)
    build_tables([], weekly(25, score=None), [2024], 2)                  # not played yet: normal


def test_guard_on_defenses_without_a_published_game():
    loose = [player(2024, w, "KC", "BUF", "dst", 1) for w in range(1, 41)]
    old = [player(2023, w, "KC", "BUF", "dst", 1) for w in range(1, 41)]
    assert build_tables(loose + old, [], [2024], 2).team_games == []
    with pytest.raises(MatchupError, match="^41 D/ST team-games are not in a published game"):
        build_tables(loose + [player(2024, 41, "KC", "BUF", "dst", 1)], [], [2024], 2)


def test_guard_counts_only_defenses():
    assert build_tables([player(2024, w, "KC", "BUF", "qb", 1) for w in range(1, 60)], [], [2024], 2).team_games == []


# --- properties -------------------------------------------------------------------------------

TEAMS = ["KC", "BUF", "LV", "LAC", "NE", "MIA", "SEA"]


def random_world(rng: random.Random):
    """Two seasons in the window and one outside it, with every kind of incomplete game."""
    games, players = [], []
    for season in (2022, 2023, 2024):
        for week in range(1, rng.randint(3, 6)):
            teams = rng.sample(TEAMS, 6)
            for away, home in zip(teams[::2], teams[1::2]):
                kind = rng.choice(["REG", "REG", "REG", "SB"])
                score = rng.choice([None, (rng.randint(0, 3), rng.randint(0, 3)), (rng.randint(0, 40), 7)])
                old_home = {"LV": "OAK", "LAC": "SD"}.get(home, home)
                games.append(game(season, week, away, old_home, score, f"{season}-10-{rng.randint(1, 28):02d}",
                                  kind=kind, location=rng.choice(["Home", "Home", "Neutral"])))
                for team, opponent in ((away, home), (home, away)):
                    if rng.random() < 0.95:
                        players.append(player(season, week, team, opponent, "dst", rng.randint(-5, 60)))
                    for n in rng.sample(range(40), rng.choice([0, 5, 12, 25, 25, 25])):
                        # The id fixes the position, not the team, so players move between teams.
                        position = ["qb", "rb", "wr", "te", "k"][n % 5]
                        points = Decimal(rng.choice([0, 100, rng.randint(-300, 4000)])) / 100
                        players.append(player(season, week, team, opponent, position, points, f"id{n:02d}",
                                              f"Name {n} {season}.{week}"))
                    if rng.random() < 0.5:
                        players.append(PlayerGame(season, week, "REG", "cb", "Corner", "CB", "DB", team, opponent,
                                                  Decimal("1.11")))
    if rng.random() < 0.3:                                               # one team twice in a week
        games.append(game(2024, 1, "KC", "BUF", (1, 2), "2024-10-09", game_id="2024_01_extra"))
    return games, players


CURRENT = {"OAK": "LV", "SD": "LAC"}


@pytest.mark.parametrize("seed", range(50))
def test_properties(seed):
    rng = random.Random(3006 + seed)
    games, players = random_world(rng)
    seasons = [2023, 2024]
    tables = build_tables(iter(players), games, seasons, 2)
    rows = dicts(tables, "team_games")

    # The published games, found the slow way.
    counted, expected_ids = [], set()
    for g in games:
        season, week = int(g["season"]), int(g["week"])
        pair = {CURRENT.get(g[c], g[c]) for c in ("away_team", "home_team")}
        shared = [h for h in games if (h["season"], h["week"]) == (g["season"], g["week"])
                  and pair & {CURRENT.get(h[c], h[c]) for c in ("away_team", "home_team")}]
        mine = [p for p in players if (p.season, p.week) == (season, week) and p.team in pair and p.position != "CB"]
        whole = all(any(p.team == t and (p.position == "DST") is defense for p in mine)
                    for t in pair for defense in (True, False))
        if season in seasons and len(shared) == 1 and whole:
            counted += mine
            expected_ids.add(g["game_id"])
    assert {r["game_id"] for r in rows} == expected_ids
    assert len({(r["game_id"], r["team"]) for r in rows}) == len(rows) == 2 * len(expected_ids)
    assert rows == sorted(rows, key=lambda r: (r["season"], r["week"], r["game_id"], r["team"]))

    # Totals and mirror.
    total = sum((p.points for p in counted), Decimal(0))
    assert sum(dec(r["ff_total"]) for r in rows) == sum(dec(r["ffa_total"]) for r in rows) == total
    for a, b in zip(rows[::2], rows[1::2]):
        assert (a["game_id"], a["team"], a["opponent"]) == (b["game_id"], b["opponent"], b["team"])
        assert (a["points_for"], a["points_against"]) == (b["points_against"], b["points_for"])
        assert {"W": "L", "L": "W", "T": "T", None: None}[a["result"]] == b["result"]
        assert {a["venue"], b["venue"]} in ({"Neutral"}, {"Home", "Away"})
        for x, y in ((a, b), (b, a)):
            assert all(x[f"ffa_{c}"] == y[f"ff_{c}"] for c in matchup.BUCKETS)
            assert dec(x["ff_off"]) == sum(dec(x[f"ff_{c}"]) for c in PARTS)
            assert dec(x["ff_total"]) == dec(x["ff_off"]) + dec(x["ff_dst"])

    # Game numbers.
    for team in TEAMS:
        mine = sorted((r for r in rows if r["team"] == team),
                      key=lambda r: (r["season"], r["game_date"], r["week"], r["game_id"]))
        assert [r["team_game_no"] for r in mine] == list(range(1, len(mine) + 1))
        for season in seasons:
            numbers = [r["season_game_no"] for r in mine if r["season"] == season]
            assert numbers == list(range(1, len(numbers) + 1))

    # Season averages and ranks.
    regular = [r for r in rows if r["game_type"] == "REG"]
    season_rows = dicts(tables, "team_season")
    expected_keys = []
    for season in seasons:
        teams = sorted({r["team"] for r in regular if r["season"] == season})
        expected_keys += [(season, t) for t in teams + ["LEAGUE"] if teams]
    assert [(r["season"], r["team"]) for r in season_rows] == expected_keys
    for r in season_rows:
        mine = [g for g in regular if g["season"] == r["season"] and r["team"] in (g["team"], "LEAGUE")]
        rivals = [o for o in season_rows if o["season"] == r["season"] and o["team"] != "LEAGUE"]
        assert r["games"] == len(mine)
        for column in [f"{s}_{b}" for s in ("ff", "ffa") for b in matchup.BUCKETS]:
            exact = sum(dec(g[column]) for g in mine) / len(mine)
            assert abs(dec(r[column + "_avg"]) - exact) <= Decimal("0.005000001")
            rank = sorted((o[column + "_avg"] for o in rivals), reverse=True).index(r[column + "_avg"]) + 1 \
                if r["team"] != "LEAGUE" else None
            assert r[column + "_rank"] == rank

    # Top scorers.
    opponent = {(r["season"], r["week"], r["team"]): r["opponent"] for r in rows}
    skill = [p for p in counted if p.position != "DST"]
    expected = []
    for group in sorted({(p.team, opponent[p.season, p.week, p.team], p.position) for p in skill}):
        found = []
        for player_id in {p.player_id for p in skill}:
            mine = [p for p in skill if p.player_id == player_id
                    and (p.team, opponent[p.season, p.week, p.team], p.position) == group]
            if mine:
                latest = sorted(mine, key=lambda p: (p.season, p.week))[-1]
                found.append((-sum(p.points for p in mine), player_id, latest.player_display_name, len(mine)))
        expected += [(*group, n, i, name, count, -minus) for n, (minus, i, name, count) in
                     enumerate(sorted(found)[:5], start=1)]
    top = dicts(tables, "top_players_vs_opp")
    assert [(r["team"], r["opponent"], r["position_group"], r["rank"], r["player_id"], r["player_display_name"],
             r["games"], dec(r["ff_sum"])) for r in top] == expected
    for r in top:
        assert abs(dec(r["ff_avg"]) - dec(r["ff_sum"]) / r["games"]) <= Decimal("0.005000001")
        assert r["key"] == f"{r['team']}|{r['opponent']}|{r['position_group']}|{r['rank']}"

    # The order of the inputs does not matter.
    rng.shuffle(games)
    rng.shuffle(players)
    assert encoded(build_tables(players, games, seasons[::-1], 2)) == encoded(tables)


def test_the_random_worlds_cover_the_interesting_cases():
    published = unscored = ties = left_out = 0
    for seed in range(50):
        games, players = random_world(random.Random(3006 + seed))
        rows = dicts(build_tables(players, games, [2023, 2024], 2), "team_games")
        published += len(rows)
        unscored += sum(r["result"] is None for r in rows)
        ties += sum(r["result"] == "T" for r in rows)
        left_out += sum(g["season"] != "2022" for g in games) - len(rows) // 2
    assert min(published, unscored, ties, left_out) > 20


def test_inputs_are_not_changed():
    games, players = random_world(random.Random(1))
    before = copy.deepcopy((games, players))
    build_tables(players, games, [2023, 2024], 2)
    assert (games, players) == before
