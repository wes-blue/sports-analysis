"""Second method: hand-calculated results on a small invented season."""

import csv
import datetime as dt

import pytest
from world import World

from nbapipe import publish as pub, run as update, second_method as sm

TODAY = dt.date(2025, 1, 20)
SETS = ["Simple"]
BLANK_BOX = dict.fromkeys(sm.BOX.values(), 0)


def write(path, rows, columns=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, columns or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def game(gid, date, home, away, score=None, kind=2, note="", neutral="false", periods=4,
         state=None, status=None, hour="00"):
    """A schedule row. `date` is Eastern; the source gives UTC, so 7 pm falls on the next day."""
    start = dt.datetime.fromisoformat(f"{date}T{hour}:00+00:00") + dt.timedelta(days=hour == "00")
    return {
        "game_id": gid, "date": start.strftime("%Y-%m-%dT%H:%MZ"), "game_date": date,
        "time_valid": "true", "neutral_site": neutral, "season_type": kind,
        "notes_headline": note, "status_period": periods if score else 0,
        "status_type_name": status or ("STATUS_FINAL" if score else "STATUS_SCHEDULED"),
        "status_type_state": state or ("post" if score else "pre"),
        "home_id": home, "away_id": away, "home_abbreviation": f"T{home}",
        "away_abbreviation": f"T{away}",
        "home_score": score[0] if score else 0, "away_score": score[1] if score else 0,
    }


def player(gid, pid, name, team, minutes="30.0", position="PG", dnp="false",
           reason="COACH'S DECISION", starter="true", fg2=0, **stats):
    """A player row; `fg2` two-pointers made (and attempted) set the points."""
    row = {"game_id": gid, "athlete_id": pid, "athlete_display_name": name, "team_id": team,
           "athlete_position_abbreviation": position, "starter": starter, "did_not_play": dnp,
           "reason": reason, "minutes": minutes, **BLANK_BOX, "rebounds": 0, "fouls": 0,
           "plus_minus": "+3", "field_goals_made": fg2, "field_goals_attempted": fg2,
           "points": 2 * fg2}
    return {**row, **stats}


def team(gid, tid, points, fga=80, paint=40, offtov=10, **stats):
    return {"game_id": gid, "team_id": tid, **BLANK_BOX, "field_goals_made": points // 2,
            "field_goals_attempted": fga, "offensive_rebounds": 10, "defensive_rebounds": 30,
            "turnovers": 12, "free_throws_attempted": 25, "points_in_paint": paint,
            "fast_break_points": 8, "turnover_points": offtov, **stats}


SCHEDULE = [
    game("1", "2024-11-29", 1, 2, (100, 90)),
    game("2", "2024-11-30", 1, 3, (110, 120), periods=5),
    game("3", "2024-12-02", 2, 1, (80, 100)),
    game("4", "2024-12-17", 1, 2, (96, 90), note="NBA Cup Championship", neutral="true"),
    game("5", "2024-12-20", 2, 3, state="post", status="STATUS_POSTPONED"),
    game("6", "2025-01-19", 3, 2, (100, 98), periods=5),  # the minutes say no overtime
    game("7", "2025-01-20", 1, 3, hour="20"),
    game("8", "2025-01-21", 3, 1),
    game("9", "2025-02-20", 2, 1),
    game("10", "2025-02-16", 31, 1, (200, 190)),  # All-Star
]
PLAYERS = [
    # Player 10: traded from team 1 to team 2, a triple-double in the first game.
    player("1", 10, "Al Old", 1, fg2=10, rebounds=10, assists=10, position="PG", turnovers=1),
    player("2", 10, "Al Old", 1, fg2=5, position="SG", minutes="35.0"),
    player("3", 10, "Al New", 2, fg2=6, position="SF"),
    player("6", 10, "Al New", 2, fg2=4, position="PF", starter="false", rebounds=11, points=8),
    # Without statistics; the minutes give game 2 its overtime on both sides.
    player("2", 70, "Gu", 1, minutes="230.0", position=""),
    player("2", 71, "Hy", 3, minutes="265.0", position=""),
    player("3", 72, "Io", 1),
    # Second ID 99 of player 20: dropped in game 1, kept as player 20 in game 3.
    player("1", 20, "Bo", 2, fg2=1, position="C"),
    player("1", 99, "Bo B", 2, fg2=1, position="C"),
    player("3", 99, "Bo", 2, fg2=3, position="C"),
    # Not played: marked, and no minutes. The third row counts, except in season 2024.
    player("2", 30, "Cy", 3, dnp="true", minutes="0.0"),
    player("3", 30, "Cy", 1, minutes=""),
    player("4", 30, "Cy", 1, minutes="0.0", reason="", plus_minus="0"),
    # Played briefly.
    player("2", 40, "Di", 3, minutes="0.0", plus_minus="0", position="", starter="false"),
    player("4", 40, "Di", 1, position="G", fg2=2),
    player("4", 50, "Ed", 2, position="C"),
    player("6", 60, "Fi", 3, position="C", fg2=50, minutes="48.0"),
    player("10", 10, "Al New", 1, fg2=20),
]
TEAMS = [
    team("1", 1, 100), team("1", 2, 90, fga=90),
    team("2", 1, 110, offtov=150), team("2", 3, 120, paint=""),
    team("3", 2, 80), team("3", 1, 100),
    team("6", 3, 100), team("6", 2, 60),  # incomplete: 60 of 98 points
]
# Last season: 11 games of player 10, 9 of player 40 and 10 of player 80, and a playoff game.
LAST_SCHEDULE = [game(f"9{n:02}", f"2024-01-{n + 10}", 1, 2, (100, 90), kind=2 if n < 11 else 3)
                 for n in range(12)]
LAST_PLAYERS = [
    player("900", 10, "Al Older", 2, fg2=21),
    *(player(f"9{n:02}", 10, "Al Older", 2, fg2=10) for n in range(1, 11)),
    *(player(f"9{n:02}", 40, "Di", 1, fg2=9) for n in range(9)),
    *(player(f"9{n:02}", 80, "Jo", 1, fg2=2, minutes="20.0") for n in range(1, 11)),
    player("911", 10, "Al Older", 2, fg2=40), player("911", 80, "Jo", 1, fg2=40),
]
ROSTER = [dict(zip(("team_id", "athlete_id", "display_name", "position_abbreviation"), r))
          for r in [(3, 101, "Ro", "SF"), (3, 80, "Jo Roster", "C"), (2, 10, "Al Roster", "C"),
                    (1, 40, "Di", "C"), (1, 30, "Cy", "F"), (1, 70, "Gu", "C")]]
SEATS = {r["athlete_id"]: (r["team_id"], r["display_name"], sm.POSITIONS[
    r["position_abbreviation"]]) for r in ROSTER}
# With ten more players on each of the 30 teams, so that the file counts.
FULL_ROSTER = ROSTER + [
    {"team_id": t, "athlete_id": 1000 * t + n, "display_name": f"P{t}-{n}",
     "position_abbreviation": "G"} for t in range(1, 31) for n in range(10)]
LATEST = {10: 2, 20: 2, 30: 1, 40: 1, 50: 2, 60: 3, 70: 1, 71: 3, 72: 1}
SCORING = [("pts", 1), ("reb", 0.5), ("tov", -1), ("dd", 5), ("td", 7)]


@pytest.fixture
def folders(tmp_path):
    raw, data, config = (tmp_path / n for n in ("raw", "data", "config"))
    write(raw / "nba_schedule_2025.csv", SCHEDULE)
    write(raw / "player_box_2025.csv", PLAYERS)
    write(raw / "team_box_2025.csv", TEAMS)
    write(raw / "rosters_2025.csv", FULL_ROSTER)
    write(raw / "nba_schedule_2024.csv", LAST_SCHEDULE)
    write(raw / "player_box_2024.csv", LAST_PLAYERS)
    write(config / "fantasy_scoring.csv",
          [{"stat": s, "meaning": "", "Simple": v} for s, v in SCORING])
    write(config / "player_id_fixes.csv", [{"second_id": 99, "player_id": 20, "player": "Bo"}])
    write(data / "seasons.csv", [{"season": 2024}, {"season": 2025}])
    return raw, data, config


@pytest.fixture
def book(folders):
    season = sm.Season(2025, folders[0], folders[2])
    yield season
    season.close()


@pytest.fixture
def last(folders):
    season = sm.Season(2024, folders[0], folders[2], without_teams=True)
    yield season
    season.close()


@pytest.fixture
def fixed(folders):
    """Recalculate, as any season, after writing rows to a file of corrections."""
    raw, _, config = folders
    columns = {"player_line_fixes": ["game_id", "player_id", "played"],
               "game_date_fixes": ["game_id", "game_date"],
               "player_id_fixes": ["second_id", "player_id"]}

    def build(name, *rows, season=2025):
        write(config / f"{name}.csv", [dict(zip(columns[name], r)) for r in rows], columns[name])
        for path in list(raw.glob("*_2025.csv")):
            path.rename(raw / path.name.replace("2025", str(season)))
        return sm.Season(season, raw, config)
    return build


@pytest.fixture
def changed(folders):
    """Recalculate after changing rows of a raw file, picked by their columns."""
    raw, _, config = folders

    def build(kind, change, extra=(), **wanted):
        path = raw / f"{kind}_2025.csv"
        rows = sm.read_csv(path)
        chosen = [r for r in rows if all(r[c] == str(v) for c, v in wanted.items())]
        assert chosen or not wanted
        for row in chosen:
            if change is None:
                rows.remove(row)
            else:
                row.update(change)
        write(path, [*rows, *extra])
        return sm.Season(2025, raw, config)
    return build


def pick(rows, **wanted):
    found = [r for r in rows if all(r[k] == v for k, v in wanted.items())]
    assert len(found) == 1, found
    return found[0]


def test_traded_player_has_team_rows_and_one_total(book):
    rows = [r for r in book.players(False) if r["player_id"] == 10]
    assert [(r["team"], r["is_total"], r["games"]) for r in rows] == [
        ("T1", 0, 2), ("T2", 0, 2), ("TOT", 1, 4)]
    total = rows[-1]
    assert total["minutes"] == 125 and total["starts"] == 3
    assert total["pts_pg"] == 50 / 4
    assert (total["dd"], total["td"]) == (1, 1)
    # 50 points, 21 rebounds, 1 turnover, one double-double that is a triple-double.
    assert total["fp_Simple_pg"] == (50 + 10.5 - 1 + 5 + 7) / 4
    assert total["ft_pct"] is None and total["fg_pct"] == 1
    # G, G, F, F: a tie, which the latest game decides.
    assert total["position"] == "F"
    assert book.names()[10] == "Al New"


def test_months_split_by_eastern_date(book):
    rows = [r for r in book.players(True) if r["player_id"] == 10]
    assert [(r["year_month"], r["month"], r["team"], r["is_total"]) for r in rows] == [
        ("2024-11", 11, "T1", 1), ("2024-12", 12, "T2", 1), ("2025-01", 1, "T2", 1)]


def test_who_played(book):
    rows = book.players(False)
    assert not [r for r in rows if r["player_id"] == 99]
    assert pick(rows, player_id=30)["season_type"] == "CUP"  # game 4 only
    assert pick(rows, player_id=20)["pts_pg"] == 4  # 2 and 6, the second-ID double dropped
    brief = pick(rows, player_id=40, season_type="REG")
    assert (brief["games"], brief["minutes"], brief["position"]) == (1, 0, None)
    assert brief["fg_pct"] is None
    assert pick(rows, player_id=40, season_type="CUP")["is_total"] == 1


@pytest.mark.parametrize("season, expected", [(2023, {30, 40}), (2024, {40}), (2025, {30, 40})])
def test_zero_minutes_without_a_reason_is_no_game_in_2024_only(fixed, season, expected):
    rows = fixed("player_line_fixes", season=season).players(False)
    assert {r["player_id"] for r in rows if r["minutes"] == 0} == expected


@pytest.mark.parametrize("gid, listed, played, pid, before, after", [
    (1, 10, 0, 10, 4, 3),
    (3, 20, 0, 20, 2, 1), (3, 99, 0, 20, 2, 1),  # a second ID, listed by either ID
    (1, 99, 0, 20, 2, 2), (1, 99, 1, 20, 2, 2),  # dropped anyway
    (4, 30, 1, 30, 0, 1),  # against the rule for season 2024
    (2, 30, 1, 30, 0, 1),  # against the did-not-play mark
    (3, 30, 1, 30, 0, 0),  # no minutes
])
def test_line_fixes(fixed, gid, listed, played, pid, before, after):
    def games(book):
        return sum(r["games"] for r in book.players(False)
                   if r["player_id"] == pid and r["team"] != "TOT")
    assert games(fixed("player_line_fixes", season=2024)) == before
    assert games(fixed("player_line_fixes", (gid, listed, played), season=2024)) == after


def test_an_id_listed_as_its_own_changes_nothing(fixed):
    """In game 2 the row of 10, here a second ID, stands before the one of 70."""
    ids = [(99, 20), (10, 70)]
    without = fixed("player_id_fixes", *ids).players(False)
    assert fixed("player_id_fixes", *ids, (20, 20), (70, 70)).players(False) == without


def test_date_fixes(fixed):
    """Game 3 becomes the first of the season, game 6 a day earlier and game 8 a day later."""
    book = fixed("game_date_fixes", (3, "2024-11-28"), (6, "2025-01-18"), (8, "2025-01-22"))
    months = [r for r in book.players(True) if r["player_id"] == 10]
    assert [(r["year_month"], r["team"], r["games"]) for r in months] == [
        ("2024-11", "T1", 2), ("2024-11", "T2", 1), ("2025-01", "T2", 1), ("2024-11", "TOT", 3)]
    rest = {r["split"]: r["games"] for r in book.team_form() if r["team"] == "T1"}
    assert (rest["REST0"], rest.get("REST1"), rest["REST2PLUS"]) == (2, None, 1)
    assert pick(book.player_form(), player_id=10, split="SEASON")["last_game_date"] == "2025-01-18"
    today, later = book.upcoming(TODAY)
    assert (today["away_rest_days"], later["home_rest_days"]) == (1, 1)
    assert (later["game_date"], later["tipoff_et"]) == ("2025-01-22", "19:00")


def test_team_season(book):
    rows = book.team_table(False)
    one = pick(rows, team="T1", season_type="REG")
    assert (one["games"], one["wins"], one["losses"], one["box_games"]) == (3, 2, 1, 3)
    assert one["margin_pg"] == pytest.approx((310 - 290) / 3)
    # Each side: FGA - 10 + 12 + 0.44 x 25 = FGA + 13.
    possessions = (93 + 103) / 2 + 93 + 93
    assert one["pace"] == pytest.approx(48 * possessions / (48 + 53 + 48))
    assert one["off_rtg"] == pytest.approx(100 * 310 / possessions)
    assert one["tov_rate"] == pytest.approx(36 / possessions)
    assert one["oreb_rate"] == 0.25 and one["reb_pg"] == 40
    assert one["pts_off_tov_pg"] == 10  # the impossible 150 is left out
    assert one["opp_paint_pts_pg"] == 40  # averaged over the two games that have it
    league = pick(rows, team="LEAGUE", season_type="REG")
    assert (league["games"], league["wins"], league["losses"]) == (8, 4, 4)
    assert league["margin_pg"] == 0 and league["team_id"] == 0


def test_game_without_statistics_counts_in_wins_only(changed):
    book = changed("player_box", {"minutes": ""}, game_id=4)
    cup = pick(book.team_table(False), team="T1", season_type="CUP")
    assert (cup["games"], cup["wins"], cup["box_games"]) == (1, 1, 0)
    assert cup["pts_pg"] is None and cup["pace"] is None and cup["opp_fg_pct"] is None


def test_missing_team_rows_are_added_up_from_the_players(book):
    cup = pick(book.team_table(False), team="T1", season_type="CUP")
    assert (cup["box_games"], cup["pts_pg"], cup["efg_pct"], cup["pace"]) == (1, 96, 1, 1)
    assert cup["paint_pts_pg"] is None and cup["opp_fg_pct"] is None


@pytest.mark.parametrize("change, wanted", [
    (None, {"team_id": 1}), (None, {}),
    ({"field_goals_made": 49}, {"team_id": 1}),
    ({"steals": ""}, {"team_id": 2}),
    ({"points_in_paint": "12.5"}, {"team_id": 2}),  # an unusable row is a missing row
    ({"assists": "nan"}, {"team_id": 1}), ({"assists": "inf"}, {"team_id": 1}),
    ({"assists": "abc"}, {"team_id": 1}), ({"team_id": ""}, {"team_id": 1}),
    ({"team_id": 3}, {"team_id": 1}),
])
def test_faulty_team_rows(changed, change, wanted):
    """Game 1, the only one of team 2 in November: 10 and 1 attempts, 1 turnover."""
    row = pick(changed("team_box", change, game_id=1, **wanted).team_table(True),
               team="T2", year_month="2024-11")
    assert (row["box_games"], row["pts_pg"], row["pace"]) == (1, 90, 6)
    assert row["paint_pts_pg"] is None and row["opp_paint_pts_pg"] is None


def test_repeated_team_row_keeps_the_first(changed):
    row = pick(changed("team_box", {}, [team("1", 1, 100, fga=500)]).team_table(True),
               team="T2", year_month="2024-11")
    assert row["pace"] == 98 and row["paint_pts_pg"] == 40


@pytest.mark.parametrize("value, expected", [
    (-1, None), (0, 0), (100, 100), (101, None), ("", None)])
def test_impossible_extras_are_blank(changed, value, expected):
    book = changed("team_box", {"fast_break_points": value}, game_id=1, team_id=1)
    row = pick(book.team_table(True), team="T2", year_month="2024-11")
    assert row["opp_fastbreak_pts_pg"] == expected and row["fastbreak_pts_pg"] == 8


@pytest.mark.parametrize("home, away, periods, minutes", [
    (265, 265, 4, 53), (240, 240, 6, 48), (290, 290, 5, 58), (252, 253, 5, 53),
    (265, 240, 6, 58), (30, 30, "abc", 48)])
def test_overtime_follows_the_minutes_when_both_teams_agree(changed, home, away, periods, minutes):
    changed("nba_schedule", {"status_period": periods}, game_id=1)
    changed("player_box", {"minutes": home}, game_id=1, team_id=1)
    book = changed("player_box", {"minutes": away}, game_id=1, athlete_id=20)
    row = pick(book.team_table(True), team="T2", year_month="2024-11")
    assert row["pace"] == pytest.approx(48 * 98 / minutes)


@pytest.mark.parametrize("team_rows, box_games", [(2, 1), (1, 0)])
def test_players_on_one_side_only(changed, team_rows, box_games):
    if team_rows == 1:
        changed("team_box", None, game_id=1, team_id=1)
    book = changed("player_box", {"did_not_play": "true"}, game_id=1, team_id=2)
    assert pick(book.players(False), player_id=10, team="T1")["games"] == 1
    row = pick(book.team_table(True), team="T2", year_month="2024-11")
    assert (row["games"], row["box_games"]) == (1, box_games)
    assert row["opp_paint_pts_pg"] == (40 if box_games else None)


@pytest.mark.parametrize("change", [
    {"home_score": 90}, {"home_score": 0}, {"away_score": "0"}, {"home_score": ""},
    {"home_score": "99.5"}, {"away_score": "abc"}, {"away_score": "nan"}, {"home_score": "inf"},
    *({"status_type_name": f"STATUS_{s}"} for s in (
        "POSTPONED", "CANCELED", "SUSPENDED", "FORFEIT", "MYSTERY", "SCHEDULED")),
])
def test_game_without_a_usable_result_is_left_out_of_everything(changed, change):
    book = changed("nba_schedule", change, game_id=1)
    row = pick(book.team_table(False), team="T1", season_type="REG")
    assert (row["games"], row["wins"], row["box_games"]) == (2, 1, 2)
    assert pick(book.players(False), player_id=10, team="T1")["games"] == 1
    assert "REST0" not in {r["split"] for r in book.team_form() if r["team"] == "T1"}
    assert book.upcoming(dt.date(2024, 11, 29)) == []


def test_postponed_game_is_not_upcoming(changed):
    book = changed("nba_schedule", {"status_type_name": "STATUS_POSTPONED"}, game_id=7)
    (row,) = book.upcoming(TODAY)
    assert row["game_id"] == "8" and (row["home_rest_days"], row["away_rest_days"]) == (1, 34)


@pytest.mark.parametrize("change", [
    {"athlete_id": ""}, {"athlete_id": "abc"}, {"team_id": 2}, {"team_id": ""},
    {"points": "12.5"}, {"points": "nan"}, {"assists": "inf"}, {"plus_minus": "abc"},
    {"minutes": "12.5"}, {"minutes": "--"}, {"athlete_id": 10},
])
def test_unusable_player_rows_are_left_out(changed, change):
    """Player 70 in game 2; made player 10, the row repeats one that stands before it."""
    rows = changed("player_box", change, game_id=2, athlete_id=70).players(False)
    assert not [r for r in rows if r["player_id"] == 70]
    kept = pick(rows, player_id=10, team="T1")
    assert (kept["games"], kept["minutes"], kept["pts_pg"]) == (2, 65, 15)


@pytest.mark.parametrize("label, group", [
    ("G", "G"), ("PG", "G"), (" sg ", "G"), ("F", "F"), ("SF", "F"), ("pf", "F"), ("C", "C"),
    ("BIG", None), ("GF", None), ("FC", None), ("", None)])
def test_position_labels(changed, label, group):
    """Player 60 scores all 100 points against team 2 in January."""
    book = changed("player_box", {"athlete_position_abbreviation": label}, athlete_id=60)
    assert pick(book.players(False), player_id=60)["position"] == group
    allowed = {r["position"]: r["pts_pg"] * r["box_games"] for r in book.defense()
               if r["team"] == "T2" and r["season_type"] == "REG"}
    assert allowed == {p: (20 if p == "G" else 0) + (100 if p == group else 0) for p in "GFC"}


def test_rows_that_do_not_count_change_nothing(changed, book):
    odd = {"game_id": "1", "team_id": 1, "points": "abc", "plus_minus": "--"}
    extra = [player("1", 10, "Al", 1) | odd | {"minutes": ""},
             player("1", 10, "Al", 1, dnp="true") | odd | {"minutes": "x"},
             player("1", "", "", 1) | odd | {"minutes": ""}]
    assert changed("player_box", {}, extra).players(False) == book.players(False)


def test_settings_as_excel_saves_them(folders):
    raw, _, config = folders
    normal = sm.read_scoring(config)
    (config / "fantasy_scoring.csv").write_text(
        "\ufeff Stat ,MEANING, Simple ,,\r\n PTS,,1,,\r\nReb ,,0.5,,\r\nTov,, -1,,\r\n"
        "dd,,5,,\r\ntd,,7,,\r\nast,,,,\r\n,,,,\r\n\r\n", encoding="utf-8")
    assert sm.read_scoring(config) == {"Simple": {**normal["Simple"], "ast": 0}}
    (config / "player_id_fixes.csv").write_text(
        "second_id,player_id,player\r\n 99 , 20 ,Bo\r\n,,\r\n", encoding="utf-8")
    book = sm.Season(2025, raw, config)
    assert pick(book.players(False), player_id=20)["games"] == 2
    (config / "game_date_fixes.csv").write_text(
        "\ufeffSeason,Game_ID , GAME_DATE,,\r\n2025, 1 , 2024-10-29 ,,\r\n,,,,\r\n\r\n",
        encoding="utf-8")
    (config / "player_line_fixes.csv").write_text(
        "\ufeffGame_ID, Player_ID ,Played,,\r\n 3 , 20 , 0 ,,\r\n,,,,\r\n", encoding="utf-8")
    book = sm.Season(2025, raw, config)
    assert pick(book.players(True), player_id=20)["year_month"] == "2024-10"


@pytest.mark.parametrize("name", ["game_date_fixes", "player_line_fixes"])
def test_a_header_alone_changes_nothing(fixed, book, name):
    assert fixed(name).players(True) == book.players(True)


@pytest.mark.parametrize("name, row", [
    ("game_date_fixes", (1, "11/28/2024")), ("game_date_fixes", (1, "")),
    ("player_line_fixes", (1, 10, "")), ("player_line_fixes", (1, 10, "yes"))])
def test_unclear_corrections_are_refused(fixed, name, row):
    with pytest.raises(sm.READ_ERRORS):
        fixed(name, row)


@pytest.mark.parametrize("rows, message", [
    ("xyz,,1", "xyz"), ("pts,,1\nPTS,,2", "pts"), ("pts,,1,5", "outside its columns")])
def test_wrong_settings_are_refused(folders, rows, message):
    (folders[2] / "fantasy_scoring.csv").write_text(f"stat,meaning,Simple\n{rows}\n",
                                                    encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        sm.read_scoring(folders[2])


def test_incomplete_team_statistics_come_from_the_players(book):
    three = pick(book.team_table(True), team="T3", year_month="2025-01")
    assert three["pts_pg"] == 100 and three["efg_pct"] == 1
    assert three["paint_pts_pg"] is None and three["opp_paint_pts_pg"] is None
    # Shots only: 50 and 4 attempts, in a game treated as a normal 48 minutes.
    assert three["pace"] == 27


def test_player_form(book):
    form = [r for r in book.player_form() if r["player_id"] == 10]
    assert {r["split"]: r["games"] for r in form} == {
        "SEASON": 4, "LAST5": 4, "LAST10": 4, "LAST20": 4,
        "HOME": 3, "AWAY": 1, "REST0": 1, "REST2PLUS": 2}
    assert {(r["team"], r["last_game_date"]) for r in form} == {("T2", "2025-01-19")}


def test_team_form_and_neutral_site(book):
    form = {r["split"]: r for r in book.team_form() if r["team"] == "T1"}
    assert {s: r["games"] for s, r in form.items()} == {
        "SEASON": 4, "LAST5": 4, "LAST10": 4, "LAST20": 4,
        "HOME": 2, "AWAY": 1, "REST0": 1, "REST1": 1, "REST2PLUS": 1}


def test_last_n_takes_the_latest_games(book, monkeypatch):
    monkeypatch.setitem(sm.LAST_N, "LAST5", 2)
    row = pick(book.player_form(), player_id=10, split="LAST5")
    assert row["pts_pg"] == 10 and row["position"] == "F"


def test_defense_by_position(book):
    rows = book.defense()
    centers = pick(rows, team="T1", season_type="REG", position="C")
    assert centers["box_games"] == 3 and centers["pts_pg"] == pytest.approx(8 / 3)
    guards = pick(rows, team="T2", season_type="REG", position="G")
    assert guards["box_games"] == 3 and guards["pts_pg"] == pytest.approx(20 / 3)
    nobody = pick(rows, team="T3", season_type="REG", position="C")
    assert (nobody["box_games"], nobody["pts_pg"], nobody["fg_pct"]) == (2, 0, None)
    assert pick(rows, team="LEAGUE", season_type="REG", position="C")["box_games"] == 8


def test_defense_by_position_has_every_statistic_of_the_scoring(changed):
    """Team 2 at guard: player 10 with a triple-double in game 1, and nobody in games 3 and 6."""
    values = {"offensive_rebounds": 1, "defensive_rebounds": 2, "fouls": 3, "field_goals_made": 4,
              "field_goals_attempted": 5, "three_point_field_goals_attempted": 6,
              "free_throws_made": 7, "free_throws_attempted": 8}
    rows = changed("player_box", values, game_id=1, athlete_id=10).defense()
    for name, position in (("T2", "G"), ("LEAGUE", "G"), ("T2", "F")):
        row = pick(rows, team=name, season_type="REG", position=position)
        assert set(sm.DEFENSE_EXTRA) <= row.keys()
    guards = pick(rows, team="T2", season_type="REG", position="G")
    assert [guards[c] for c in sm.DEFENSE_EXTRA[:-2]] == pytest.approx([n / 3 for n in range(1, 9)])
    assert (guards["dd"], guards["td"]) == (1, 1)
    assert pick(rows, team="LEAGUE", season_type="REG", position="G")["td"] == 1
    assert pick(rows, team="T2", season_type="REG", position="C")["dd"] == 0


def test_team_games(book):
    rows = book.team_games()
    assert [(r["game_id"], r["team_id"]) for r in rows] == [
        ("1", 1), ("1", 2), ("2", 1), ("2", 3), ("3", 1), ("3", 2), ("4", 1), ("4", 2),
        ("6", 2), ("6", 3)]
    assert rows[5] == {
        "season": 2025, "season_type": "REG", "game_id": "3", "game_date": "2024-12-02",
        "team_id": 2, "team": "T2", "home_away": "HOME", "opponent_id": 1, "opponent": "T1",
        "team_score": 80, "opponent_score": 100, "minutes": 48, "reb": 40, "ast": 0, "fg3m": 0,
        "stl": 0, "blk": 0, "tov": 12, "oreb": 10, "dreb": 30, "fgm": 40, "fga": 80, "fg3a": 0,
        "ftm": 0, "fta": 25, "paint_pts": 40, "fastbreak_pts": 8, "pts_off_tov": 10}
    assert [(r["season_type"], r["home_away"]) for r in rows[6:8]] == [("CUP", "NEUTRAL")] * 2


def test_team_games_statistics(changed):
    """Overtime and missing team rows as in every table; blank without the statistics of both."""
    for gid in ("90", "91"):  # one team only
        changed("team_box", {}, [team(gid, 1, 90)])
    changed("nba_schedule", {}, [game("90", "2025-01-10", 1, 2, (90, 80)),
                                 game("91", "2025-01-11", 3, 1, (80, 90), periods=6)])
    totals = {"offensive_rebounds": 3, "defensive_rebounds": 5, "assists": 7, "turnovers": 2}
    rows = changed("player_box", totals, game_id=4, athlete_id=40).team_games()

    def shown(gid, tid, *columns):
        return tuple(pick(rows, game_id=gid, team_id=tid)[c] for c in columns)
    assert [shown(gid, 1, "minutes")[0] for gid in ("1", "2", "3", "4")] == [48, 53, 48, 48]
    assert shown("6", 2, "minutes", "fgm", "fga", "paint_pts") == (48, 4, 4, None)  # its players'
    extras = ("paint_pts", "fastbreak_pts", "pts_off_tov")
    assert shown("2", 1, *extras) == (40, 8, None) and shown("2", 3, *extras) == (None, 8, 10)
    assert shown("4", 1, "fgm", "reb", "oreb", "dreb", "ast", "tov", *extras) == (
        2, 8, 3, 5, 7, 2, None, None, None)
    assert shown("4", 2, "fgm", "reb") == (0, 0)
    for gid, tid in (("90", 1), ("90", 2), ("91", 1), ("91", 3)):
        assert set(shown(gid, tid, *sm.TEAM_GAME_COLS[11:])) == {None}
    assert shown("91", 1, "team_score", "opponent_score") == (90, 80)


def test_team_games_order_and_games_without_statistics(changed):
    """Game IDs are numbers: 90 comes before 100 on the same day."""
    changed("nba_schedule", {}, [game("90", "2025-01-10", 1, 2, (90, 80)),
                                 game("100", "2025-01-10", 3, 4, (90, 80))])
    book = changed("player_box", {"minutes": ""}, game_id=3)
    assert [r["game_id"] for r in book.team_games()][4:] == [
        "3", "3", "4", "4", "90", "90", "100", "100", "6", "6"]


def test_upcoming(book):
    rows = book.upcoming(TODAY)
    assert [r["game_id"] for r in rows] == ["7", "8"]
    today, tomorrow = rows
    assert (today["game_date"], today["tipoff_et"]) == ("2025-01-20", "15:00")
    assert (tomorrow["game_date"], tomorrow["tipoff_et"]) == ("2025-01-21", "19:00")
    assert (today["home_wins"], today["home_losses"]) == (2, 1)  # the Cup final is left out
    assert (today["home_last10_wins"], today["home_last10_games"]) == (3, 4)
    assert (today["home_rest_days"], today["away_rest_days"]) == (33, 0)
    assert (tomorrow["home_rest_days"], tomorrow["away_rest_days"]) == (0, 0)


def test_player_games(book):
    rows = book.player_games()
    assert len(rows) == sum(r["games"] for r in book.players(False) if r["is_total"])
    order = [(r["game_date"], r["game_id"], r["team_id"], r["player_id"]) for r in rows]
    assert order == sorted(order) and order[:2] == [
        ("2024-11-29", "1", 1, 10), ("2024-11-29", "1", 2, 20)]
    cup = pick(rows, game_id="4", player_id=40)
    assert (cup["season_type"], cup["game_no"], cup["home_away"]) == ("CUP", 2, "NEUTRAL")
    assert (cup["team"], cup["opponent_id"], cup["opponent"]) == ("T1", 2, "T2")
    assert (cup["team_score"], cup["opponent_score"], cup["position"]) == (96, 90, "G")
    traded = pick(rows, game_id="6", player_id=10)
    assert (traded["game_no"], traded["team"], traded["home_away"]) == (4, "T2", "AWAY")
    assert (traded["starter"], traded["min"], traded["reb"], traded["plus_minus"]) == (0, 30, 11, 3)
    assert traded["fp_Simple"] == 8 + 5.5
    assert pick(rows, game_id="3", player_id=20)["home_away"] == "HOME"  # by the second ID


def test_schedule(book):
    rows = book.schedule()
    assert [r["game_id"] for r in rows] == ["1", "2", "3", "4", "6", "7", "8", "9"]
    cup, later = pick(rows, game_id="4"), pick(rows, game_id="7")
    assert (cup["season_type"], cup["neutral_site"], cup["final"]) == ("CUP", 1, 1)
    assert (cup["home_team"], cup["home_score"], cup["away_team"], cup["away_score"]) == (
        "T1", 96, "T2", 90)
    assert (later["tipoff_et"], later["final"], later["home_score"]) == ("15:00", 0, None)


def test_schedule_order(changed):
    """By date, tip-off and game; a game without a time comes first on its date."""
    book = changed("nba_schedule", {}, [
        game("0", "2025-01-22", 1, 2), game("00", "2025-01-22", 3, 4, hour="20"),
        game("99", "2025-01-22", 5, 6, hour="20"),
        game("98", "2025-01-22", 7, 8) | {"time_valid": "false"}])
    rows = book.schedule()[-5:]
    assert [(r["game_id"], r["tipoff_et"]) for r in rows] == [
        ("98", None), ("00", "15:00"), ("99", "15:00"), ("0", "19:00"), ("9", "19:00")]


def test_fantasy_players(book, last):
    rows = book.fantasy(last, SEATS)
    assert [r["player_id"] for r in rows] == [10, 20, 30, 40, 50, 60, 70, 71, 72, 80, 101]

    def facts(pid):
        r = pick(rows, player_id=pid)
        return tuple(r[c] for c in ("position", "team", "games", "last_game_date", "missed",
                                    "last_season_games", "mix_pts"))
    # Player 10: 50 points in 4 games, and last season 42 + 10 x 20 in 11, which is 22 a game.
    assert facts(10) == ("F", "T2", 4, "2025-01-19", 0, 11,
                         pytest.approx(0.7 * (50 + 10 * 22) / 14 + 0.3 * 50 / 4))
    assert facts(20) == ("C", None, 2, "2024-12-02", None, 0, pytest.approx(4))
    # Only the Cup final; its team played three regular-season games.
    assert facts(30) == ("G", "T1", 0, None, 3, 0, None)
    # One regular-season game, for another team. Nine games last season are too few.
    assert facts(40) == ("G", "T1", 1, "2024-11-30", 1, 9, 0)
    assert facts(70)[0] is None  # played, without a known position
    assert facts(80) == ("C", "T3", 0, None, 2, 10, 4)
    assert facts(101) == ("F", "T3", 0, None, 2, 0, None)
    ten = pick(rows, player_id=10)
    assert ten["mix_td"] == pytest.approx(0.7 / 14 + 0.3 / 4) and ten["mix_min"] == (
        pytest.approx(0.7 * (125 + 10 * 30) / 14 + 0.3 * 125 / 4))


def test_mix_takes_the_last_ten_games(book, last):
    (row, *_) = last.fantasy(None, None)
    assert row["mix_pts"] == pytest.approx(0.7 * 22 + 0.3 * 20)
    assert book.regular_totals(2)[10]["pts"] == 12 + 8


def test_without_a_roster_the_latest_game_gives_the_team(book, last):
    rows = book.fantasy(last, None)
    assert {r["player_id"]: r["team"] for r in rows if r["player_id"] in (10, 40, 80)} == {
        10: "T2", 40: "T1"}


def test_missed_leaves_out_games_without_player_statistics(changed):
    """The latest regular-season game of teams 2 and 3."""
    book = changed("player_box", {"minutes": ""}, game_id=6)
    missed = {r["player_id"]: r["missed"] for r in book.fantasy(None, SEATS)}
    assert (missed[10], missed[80], missed[40]) == (0, 1, 1)
    assert {r["missed"] for r in book.fantasy(None, SEATS, coming=True)} == {None}


@pytest.fixture
def roster(folders, book):
    """Write the rows as the first season's roster file, and read the rosters."""
    raw, _, config = folders
    assert book.latest_teams() == LATEST

    def read(rows, seasons=(2025,)):
        write(raw / f"rosters_{seasons[0]}.csv", rows, list(ROSTER[0]))
        return sm.read_roster(raw, list(seasons), config, LATEST)
    return read


def test_roster_rows(roster):
    """IDs are numbers, by either ID, and the first of repeated rows counts."""
    assert {p: s for p, s in roster(FULL_ROSTER).items() if p < 1000} == SEATS
    seat = {"team_id": "3.0", "display_name": "Bo Roster", "position_abbreviation": "PF"}
    rows = [seat | {"athlete_id": 20, "team_id": t} for t in (31, 0, "", "abc", "2.5")]
    rows += [seat | {"athlete_id": p} for p in ("", "abc", "nan", "inf", "1e999", "0", "20.5")]
    rows += [seat | {"athlete_id": "99.0"}, seat | {"athlete_id": 20, "team_id": 2}, *FULL_ROSTER]
    assert roster(rows) == roster(FULL_ROSTER) | {20: (3, "Bo Roster", "F")}


@pytest.mark.parametrize("size, counts", [(9, False), (10, True), (25, True), (26, False)])
def test_roster_size(roster, size, counts):
    others = [r for r in FULL_ROSTER if r["team_id"] != 30]
    seat = {"team_id": 30, "display_name": "Al", "position_abbreviation": "G"}
    rows = others + [seat | {"athlete_id": 90000 + n} for n in range(size)]
    assert bool(roster([*rows, rows[-1], seat | {"athlete_id": ""}])) == counts
    assert roster(others) is None


@pytest.mark.parametrize("moved, counts", [
    ((10,), True), ((10, 30), True), ((10, 30, 20), False), ((80, 101, 10, 30), True)])
def test_half_of_the_roster_must_be_on_the_latest_team(roster, moved, counts):
    """Players 10, 30, 40 and 70 have played this season; 20, when moved, makes it five."""
    rows = [r | {"team_id": 9} if r["athlete_id"] in moved else r for r in FULL_ROSTER]
    rows += [ROSTER[0] | {"athlete_id": 20, "team_id": 9}] * (20 in moved)
    assert bool(roster(rows)) == counts


def test_roster_of_the_next_file(roster):
    assert roster(ROSTER, (2026, 2025))[10] == SEATS[10]
    assert roster([], (2026, 2025))[10] == SEATS[10]
    moved = [r | {"team_id": 3} if r["athlete_id"] == 10 else r for r in FULL_ROSTER]
    assert roster(moved, (2026, 2025))[10][0] == 3


def text(column, value):
    if value is None:
        return ""
    if isinstance(value, float):
        places = 3 if column.startswith("mix_") else 4 if column.endswith(("_pct", "_rate")) else 2
        return repr(round(value, places))
    return str(value)


def publish(data, tables, names):
    for name, rows in tables.items():
        columns = sm.table_columns(name.split("/")[0], SETS)
        rows = [{**r, "player": names.get(r["player_id"], r.get("player"))}
                if "player_id" in r else r for r in rows]
        write(data / f"{name}.csv", [{c: text(c, r[c]) for c in columns} for r in rows], columns)


@pytest.fixture
def published(folders, book, last):
    """The recalculated tables written out as the pipeline would publish them."""
    raw, data, config = folders
    names = {**last.names(), **book.names()}
    publish(data, {
        "player_seasons": book.players(False) + last.players(False),
        "player_form": book.player_form(),
        "player_months/player_months_2025": book.players(True),
        "team_seasons": book.team_table(False), "team_months": book.team_table(True),
        "team_form": book.team_form(), "defense_by_position": book.defense(),
        "team_games": book.team_games(),
        "upcoming_games": book.upcoming(TODAY),
        "player_games/player_games_2025": book.player_games(), "schedule": book.schedule(),
        "fantasy_players": book.fantasy(last, sm.read_roster(raw, [2025], config, LATEST)),
    }, names)
    return folders


def check(folders, **options):
    return sm.verify(*folders, [2025], TODAY, **options)


def edit(path, change):
    rows = sm.read_csv(path)
    columns = list(rows[0])
    rows = change(rows) or rows
    write(path, rows, columns)


def test_agreement_gives_no_messages(published):
    assert check(published) == []
    assert check(published, sample=3, seed=5) == []


@pytest.mark.parametrize("table, column, value", [
    ("player_seasons", "pts_pg", "99.99"), ("player_seasons", "player", "Somebody"),
    ("player_seasons", "is_total", "2"), ("player_months/player_months_2025", "fp_Simple_pg", ""),
    ("team_seasons", "pace", "nan"), ("team_months", "month", "13"),
    ("player_form", "last_game_date", "2020-01-01"), ("team_form", "opp_ts_pct", "0.9"),
    ("defense_by_position", "fg_pct", "0.12345"),
    *(("defense_by_position", c, "99") for c in sm.DEFENSE_EXTRA),
    *(("team_games", c, v) for c, v in [
        ("season_type", "POST"), ("game_date", "2024-11-30"), ("team", "T9"), ("team_score", "101"),
        ("home_away", "AWAY"), ("opponent_id", "3"), ("opponent", ""), ("opponent_score", ""),
        *((c, v) for c in sm.TEAM_GAME_COLS[11:] for v in ("99", ""))]),
    ("upcoming_games", "tipoff_et", "25:00"),
    *(("player_games/player_games_2025", c, v) for c, v in [
        ("season", "2024"), ("season_type", "CUP"), ("game_date", "2024-11-30"), ("game_no", "2"),
        ("player", "Al Old"), ("position", "F"), ("team", "T2"), ("home_away", "NEUTRAL"),
        ("opponent", "T3"), ("opponent_score", "91"), ("starter", "0"), ("pts", "21"),
        ("pts", ""), ("plus_minus", "-3"), ("fp_Simple", "41.01")]),
    *(("schedule", c, v) for c, v in [
        ("tipoff_et", ""), ("final", "0"), ("home_score", ""), ("away_team", "T3")]),
    *(("fantasy_players", c, v) for c, v in [
        ("player", "Al Roster"), ("team_id", "1"), ("team", ""), ("missed", "1"), ("games", "5"),
        ("last_game_date", "2024-12-02"), ("last_season_games", "12"), ("mix_pts", "17.251"),
        ("mix_pts", ""), ("mix_td", "0.12501"), ("mix_dd", "0.12")]),
])
def test_one_wrong_cell_is_found(published, table, column, value):
    def change(rows):
        rows[0][column] = value
    edit(published[1] / f"{table}.csv", change)
    messages = check(published)
    assert len(messages) == 1 and column in messages[0]


def test_wrong_row_keys_are_found(published):
    edit(published[1] / "team_seasons.csv", lambda rows: rows[1:] + rows[-1:])
    messages = check(published)
    assert len(messages) == 2
    assert "1 rows repeated" in messages[0] and "1 rows missing" in messages[1]
    edit(published[1] / "team_seasons.csv",
         lambda rows: [*rows, {**rows[0], "team_id": "77"}])
    assert any("1 rows not expected" in m for m in check(published))


@pytest.mark.parametrize("table", [
    "team_games", "player_games/player_games_2025", "schedule", "fantasy_players"])
def test_rows_missing_added_or_out_of_order_are_found(published, table):
    path = published[1] / f"{table}.csv"
    rows, key = sm.read_csv(path), sm.KEYS[table.split("/")[0]][-1]
    edit(path, lambda rows: [rows[0], rows[2], rows[1], *rows[3:]])
    messages = check(published)
    assert len(messages) == 1 and "order, first at" in messages[0]
    write(path, [*rows[:1], *rows[2:]])
    messages = check(published)
    assert len(messages) == 1 and "1 rows missing" in messages[0]
    write(path, [*rows, rows[-1] | {key: "999"}])
    messages = check(published)
    assert len(messages) == 1 and "1 rows not expected" in messages[0]


def test_a_missing_game_is_found(published):
    edit(published[1] / "player_games" / "player_games_2025.csv",
         lambda rows: [r for r in rows if r["game_id"] != "3"])
    (message,) = check(published)
    assert "rows missing" in message and "'3 10'" in message


def test_names_in_an_older_season_checked_alone(published, last):
    """Player 80 last played in that season; player 10 went on and has a new spelling."""
    raw, data, config = published
    write(raw / "team_box_2024.csv", [], list(TEAMS[0]))
    old = sm.Season(2024, raw, config)
    tables = {"player_months/player_months_2024": old.players(True),
              "player_games/player_games_2024": old.player_games(),
              "team_seasons": old.team_table(False), "team_months": old.team_table(True),
              "team_games": old.team_games(), "defense_by_position": old.defense()}
    names = {10: "Al New", 40: "Di", 80: "Jo"}

    def messages():
        publish(data, tables, names)
        return sm.verify(*published, [2024], TODAY)
    assert messages() == []
    names[80] = "Jo Roster"
    assert len(messages()) == 11 + 2  # in each game, and in the months file per season type
    names |= {10: "Al Older", 80: "Jo"}
    assert len(messages()) == 12 + 2


def test_unreadable_last_season_is_reported(published):
    (published[0] / "player_box_2024.csv").unlink()
    (message,) = check(published)
    assert message.startswith("2024: the raw files could not be read")


def test_first_season_has_no_last_season(published, book):
    raw, data, config = published
    write(data / "seasons.csv", [{"season": 2025}])
    roster = sm.read_roster(raw, [2025], config, LATEST)
    publish(data, {"fantasy_players": book.fantasy(None, roster)}, {**book.names(), 80: "Jo"})
    assert check(published) == []
    edit(data / "fantasy_players.csv", lambda rows: rows[1:])
    assert "1 rows missing" in check(published)[0]


def test_missing_and_unknown_columns_are_found(published):
    path = published[1] / "team_form.csv"
    path.write_text(path.read_text(encoding="utf-8").replace("ts_pct", "true_pct", 1),
                    encoding="utf-8")
    messages = check(published)
    assert "missing: ts_pct" in messages[0] and "true_pct" in messages[1]


def test_missing_files_are_reported(published):
    raw, data, _ = published
    (data / "team_form.csv").unlink()
    assert check(published) == ["team_form.csv: the file is missing"]
    (raw / "team_box_2025.csv").unlink()
    assert "could not be read" in check(published)[0]


def test_messages_are_capped(published):
    def change(rows):
        for row in rows:
            row.update(dict.fromkeys(sm.SIDE_STATS, "-5"))
    edit(published[1] / "team_seasons.csv", change)
    messages = check(published)
    assert len(messages) == sm.MAX_MESSAGES + 1 and messages[-1].startswith("... and ")


def test_sample_always_holds_combined_rows():
    keys = [("2025", "REG", str(p), t) for p in range(500) for t in ("0", "1", "2")]
    for seed in range(5):
        chosen = sm.choose(keys, "player_seasons", 20, sm.random.Random(seed))
        assert len(set(chosen)) == 20
        assert sum(k[3] == "0" for k in chosen) >= 5


def test_next_season_opener(published, book, last):
    """Before a new season starts its first games are listed without form."""
    raw, data, config = published
    write(raw / "nba_schedule_2026.csv", [game("20", "2025-10-21", 1, 2),
                                          game("21", "2025-10-23", 1, 3)])
    write(data / "upcoming_games.csv", [], sm.UPCOMING_COLS)
    season = sm.Season(2026, raw, config, schedule_only=True)
    messages = sm.verify(*published, [2025], dt.date(2025, 10, 20))
    assert [m[:40] for m in messages[:3]] == [
        "upcoming_games.csv: 2 rows missing, such", "schedule.csv: 2 rows missing, such as '2",
        "schedule.csv: 8 rows not expected, such "]
    roster = sm.read_roster(raw, [2025], config, LATEST)
    publish(data, {"schedule": season.schedule(),
                   "fantasy_players": book.fantasy(last, roster, coming=True)},
            {**last.names(), **book.names()})
    assert len(sm.verify(*published, [2025], dt.date(2025, 10, 20))) == 1
    first, second = season.upcoming(dt.date(2025, 10, 20))
    assert (first["home_wins"], first["home_losses"], first["home_last10_games"]) == (0, 0, None)
    assert (first["home_rest_days"], second["home_rest_days"]) == (None, 1)


def test_next_season_rosters(published, book, last):
    """They count while the schedule holds that season; the figures stay this season's."""
    raw, data, config = published
    moved = [r | {"team_id": 3} if r["athlete_id"] == 10 else r for r in FULL_ROSTER]
    write(raw / "rosters_2026.csv", moved)
    assert check(published) == []
    path = raw / "nba_schedule_2026.csv"
    write(path, [game("22", "2025-10-21", 1, 2, kind=1)])
    assert check(published) == []  # no game of the new season yet
    write(path, [game("20", "2025-10-21", 1, 2)])
    names = {**last.names(), **book.names()}

    def messages(seasons):
        roster = sm.read_roster(raw, seasons, config, LATEST)
        publish(data, {
            "schedule": sm.Season(2026, raw, config, schedule_only=True).schedule(),
            "fantasy_players": book.fantasy(last, roster, coming=True)}, names)
        return check(published)
    assert messages([2026]) == []
    ten = pick(sm.read_csv(data / "fantasy_players.csv"), player_id="10")
    assert (ten["season"], ten["team"], ten["missed"]) == ("2025", "T3", "")
    assert len(messages([2025])) == 2  # team_id and team of player 10
    write(raw / "rosters_2026.csv", ROSTER)  # does not count, so the one of 2025 does
    assert check(published) == []
    edit(data / "fantasy_players.csv", lambda rows: rows[0].update(missed="0"))
    assert ["missed is '0'" in m for m in check(published)] == [True]


@pytest.mark.parametrize("content", [
    None, "folder", b"", b"\n\n", b"\xff\xfe\x00\x01", b"team_id,athlete_id\n1,10\n",
    b"\x00" * 50, b'"', b"<html>Not Found</html>", b"\xef\xbb\xbf",
    b"team_id,athlete_id,display_name,position_abbreviation\n1,10,Al,C\n1\n,,,\n1e999,nan,,\n"])
def test_an_unusable_roster_file_never_stops_the_check(published, book, last, content):
    """Then the table has the players of this season, on the team of their latest game."""
    raw, data, _ = published
    (raw / "rosters_2025.csv").unlink()
    if content == "folder":
        (raw / "rosters_2025.csv").mkdir()
    elif content is not None:
        (raw / "rosters_2025.csv").write_bytes(content)
    assert check(published)
    publish(data, {"fantasy_players": book.fantasy(last, None)}, book.names())
    assert check(published) == []
    rows = sm.read_csv(data / "fantasy_players.csv")
    assert {int(r["player_id"]): int(r["team_id"]) for r in rows} == LATEST


# ---------------------------------------------------------------- player_history.csv

SEASONS = list(range(2016, 2026))
HISTORY_LINES = [  # season, player, home or away, opponent, points; 30 minutes and 2 blocks each
    (2025, 9, "HOME", 2, 20), (2025, 9, "NEUTRAL", 2, 5), (2025, 9, "AWAY", 1, 7),
    (2024, 9, "AWAY", 2, 100), (2022, 9, "AWAY", 2, 200), (2021, 9, "AWAY", 2, 1000),
    (2020, 9, "AWAY", 2, 2000), (2019, 9, "AWAY", 2, 10000), (2016, 9, "HOME", 3, 20000),
    (2016, 10, "NEUTRAL", 3, 4),  # once, nine seasons ago
    (2025, 11, "HOME", 2, 50),  # not in fantasy_players.csv
]


@pytest.fixture
def past(tmp_path):
    """Ten seasons of player games and the right player_history.csv."""
    for season in SEASONS:
        write(tmp_path / "player_games" / f"player_games_{season}.csv",
              [{"player_id": pid, "home_away": site, "opponent_id": opponent, "min": 30, "pts": pts,
                "reb": 10, "ast": 11 if site == "HOME" else 9, "fg3m": 0, "stl": 0, "blk": 2,
                "tov": 0, "oreb": 4, "pf": 5, "fgm": 6, "fga": 7, "fg3a": 8, "ftm": 0, "fta": 9}
               for year, pid, site, opponent, pts in HISTORY_LINES if year == season],
              ["player_id", "home_away", "opponent_id", *sm.HISTORY_STATS[1:-2]])
    write(tmp_path / "teams.csv", [{"team_id": t, "team": n} for t, n in
                                   [(1, "NY"), (2, "BOS"), (3, "ATL")]])
    write(tmp_path / "fantasy_players.csv", [{"player_id": p, "player": n} for p, n in
                                             [(9, "Al"), (10, "Bo"), (12, "Never Played")]])
    write(tmp_path / "player_history.csv", sm.history(tmp_path, SEASONS), sm.HISTORY_COLS)
    return tmp_path


def test_history(past):
    rows = sm.history(past, SEASONS)
    assert [(r["player_id"], r["player"], r["split"]) for r in rows] == [
        *((9, "Al", s) for s in ("ALL", "HOME", "AWAY", "ATL", "BOS", "NY")),
        (10, "Bo", "ALL"), (10, "Bo", "ATL")]
    assert {r["season"] for r in rows} == {2025}

    def parts(split, stat):
        return [pick(rows, player_id=9, split=split)[f"{p}_{stat}"] for p in sm.HISTORY_PARTS]
    assert parts("ALL", "games") == [3, 2, 4, 6]
    assert parts("ALL", "pts") == [32, 300, 3300, 33300]
    assert parts("HOME", "pts") == [20, 0, 0, 20000]
    assert parts("AWAY", "pts") == [7, 300, 3300, 13300]
    assert parts("BOS", "pts") == [25, 300, 3300, 13300]  # wherever played
    assert parts("NY", "games") == [1, 0, 0, 0]
    assert parts("BOS", "min") == [60, 60, 120, 150] and parts("BOS", "blk") == [4, 4, 8, 10]
    assert [parts("NY", c)[0] for c in "oreb pf fgm fga fg3a ftm fta".split()] == [4, 5, 6, 7, 8, 0, 9]
    assert parts("BOS", "fga") == [14, 14, 28, 35]
    # 10 rebounds in every game, 11 assists at home, and 5 and 7 points in the games of this
    # season that are not at home.
    assert parts("ALL", "dd") == [1, 2, 4, 6] and parts("ALL", "td") == [1, 0, 0, 1]
    assert parts("AWAY", "dd") == [0, 2, 4, 5] and parts("HOME", "td") == [1, 0, 0, 1]


def test_a_game_ten_seasons_ago_does_not_count(past):
    assert {r["player_id"] for r in sm.history(past, SEASONS)} == {9, 10}
    path = past / "player_games" / "player_games_2016.csv"
    path.rename(path.with_name("player_games_2015.csv"))
    rows = sm.history(past, [2015, *SEASONS[1:]])
    assert {r["player_id"] for r in rows} == {9}
    assert pick(rows, split="ALL")["past9_games"] == 5


def test_right_history_gives_no_messages(past):
    assert sm.verify_history(past, SEASONS) == []


@pytest.mark.parametrize("column", sm.HISTORY_COLS)
@pytest.mark.parametrize("value", ["", "3"])
def test_every_wrong_or_blank_history_cell_is_found(past, column, value):
    edit(past / "player_history.csv", lambda rows: rows[4].update({column: value}))
    messages = sm.verify_history(past, SEASONS)
    if column in sm.KEYS["player_history"]:
        assert len(messages) == 2
        assert "1 rows missing" in messages[0] and "1 rows not expected" in messages[1]
    else:
        assert len(messages) == 1 and f"9 BOS: {column} is {value!r}" in messages[0]


@pytest.mark.parametrize("change, message", [
    (lambda rows: rows[1:], "1 rows missing"),
    (lambda rows: rows[:-1], "1 rows missing"),
    (lambda rows: [*rows, rows[-1] | {"player_id": "12"}], "1 rows not expected"),
    (lambda rows: [*rows, rows[-1]], "1 rows repeated"),
    (lambda rows: [rows[0], rows[2], rows[1], *rows[3:]], "9 AWAY, expected 9 HOME"),
    (lambda rows: rows[6:] + rows[:6], "10 ALL, expected 9 ALL"),
])
def test_wrong_history_rows_are_found(past, change, message):
    edit(past / "player_history.csv", change)
    (found,) = sm.verify_history(past, SEASONS)
    assert message in found


@pytest.mark.parametrize("old, new, message", [
    ("past5_reb", "past5_rebounds", "columns missing: past5_reb"),
    ("past9_tov", "past9_tov,past9_dreb", "does not know: ['past9_dreb']"),
    ("past3_pts", "now_pts", "a column name appears twice"),
    ("ALL,3,", "ALL,,3,", "more cells than the header"),
])
def test_wrong_history_columns_are_found(past, old, new, message):
    path = past / "player_history.csv"
    path.write_text(path.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")
    found = sm.verify_history(past, SEASONS)
    assert any(message in m for m in found)


@pytest.mark.parametrize("name", [
    "player_history", "fantasy_players", "teams", "player_games/player_games_2019"])
def test_a_missing_file_behind_the_history_is_found(past, name):
    (past / f"{name}.csv").unlink()
    (message,) = sm.verify_history(past, SEASONS)
    assert "player_history.csv" in message


@pytest.fixture
def ten_seasons(tmp_path, config_dir):
    """An update of ten small seasons, with a trade, a neutral game and a playoff game."""
    for season in range(2018, 2028):
        w = World(season, days=2 + season % 3)
        w.game(1)["neutral_site"] = "true"
        w.game(2)["season_type"] = "3"
        if season < 2023:  # player 100, now of team 1, was on team 9
            for row in w.players:
                row["athlete_id"] = {"100": "900", "900": "100"}.get(row["athlete_id"],
                                                                      row["athlete_id"])
        w.write(tmp_path / "raw")
    return update.Options(tmp_path / "new", config_dir, dt.date(2026, 10, 28), tmp_path / "raw",
                          offline=True)


def test_an_update_calculates_the_history_the_same_twice(ten_seasons):
    result = update.run(ten_seasons)
    assert result.checks.failures["Second method"] == []
    assert result.code == update.PUBLISHED
    rows = sm.read_csv(ten_seasons.data_dir / "player_history.csv")
    ever = pick(rows, player_id="100", split="ALL")
    assert [int(ever[f"{p}_games"]) for p in sm.HISTORY_PARTS] == [
        sum(2 + s % 3 for s in seasons)
        for seasons in ([2027], range(2024, 2027), range(2022, 2027), range(2018, 2027))]


def test_an_update_checks_the_history_once(ten_seasons, monkeypatch):
    """One wrong total holds the update, with one message."""
    write_tables = pub.write_tables

    def spoiled(folder, columns, tables):
        names = write_tables(folder, columns, tables)
        edit(folder / "player_history.csv", lambda rows: rows[0].update(past5_ast="-1"))
        return names
    monkeypatch.setattr(pub, "write_tables", spoiled)
    result = update.run(ten_seasons)
    (message,) = result.checks.failures["Second method"]
    assert "player_history.csv: 100 ALL: past5_ast is '-1'" in message
    assert result.code == update.HELD and not ten_seasons.data_dir.exists()


@pytest.mark.parametrize("kind, note, expected", [
    ("2", "", "REG"), ("2", "NBA Cup - Semifinals", "REG"), ("2", "NBA Cup Championship", "CUP"),
    ("2", "NBA In-Season Tournament Championship", "CUP"), ("5", "", "PLAYIN"),
    ("3", "NBA Finals - Game 1", "POST"), ("1", "", None),
])
def test_season_types(kind, note, expected):
    assert sm.season_type(kind, note) == expected


def test_rounding_tolerance():
    assert sm.difference("pts_pg", "7.12", 7.125) is None
    assert sm.difference("pts_pg", "7.13", 7.125) is None
    assert sm.difference("pts_pg", "7.14", 7.125)
    assert sm.difference("fg_pct", "0.475", 0.47504) is None
    assert sm.difference("fg_pct", "0.475", 0.4751)
    assert sm.difference("pts_pg", "0", None)
    assert sm.difference("mix_pts", "7.125", 7.1254) is None
    assert sm.difference("mix_pts", "7.125", 7.1256)
    assert sm.difference("mix_pts", "7.1254", 7.1254)
    assert sm.difference("missed", "2", 3)
