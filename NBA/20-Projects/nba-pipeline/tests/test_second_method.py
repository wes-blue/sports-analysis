"""Second method: hand-calculated results on a small invented season."""

import csv
import datetime as dt

import pytest

from nbapipe import second_method as sm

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
SCORING = [("pts", 1), ("reb", 0.5), ("tov", -1), ("dd", 5), ("td", 7)]


@pytest.fixture
def folders(tmp_path):
    raw, data, config = (tmp_path / n for n in ("raw", "data", "config"))
    write(raw / "nba_schedule_2025.csv", SCHEDULE)
    write(raw / "player_box_2025.csv", PLAYERS)
    write(raw / "team_box_2025.csv", TEAMS)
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


def text(column, value):
    if value is None:
        return ""
    if isinstance(value, float):
        return repr(round(value, 4 if column.endswith(("_pct", "_rate")) else 2))
    return str(value)


@pytest.fixture
def published(folders, book):
    """The recalculated tables written out as the pipeline would publish them."""
    _, data, _ = folders
    tables = {
        "player_seasons": book.players(False), "player_form": book.player_form(),
        "player_months/player_months_2025": book.players(True),
        "team_seasons": book.team_table(False), "team_months": book.team_table(True),
        "team_form": book.team_form(), "defense_by_position": book.defense(),
        "upcoming_games": book.upcoming(TODAY),
    }
    names = book.names()
    for name, rows in tables.items():
        columns = sm.table_columns(name.split("/")[0], SETS)
        rows = [{**r, "player": names[r["player_id"]]} if "player_id" in r else r for r in rows]
        write(data / f"{name}.csv", [{c: text(c, r[c]) for c in columns} for r in rows], columns)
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
    ("defense_by_position", "fg_pct", "0.12345"), ("upcoming_games", "tipoff_et", "25:00"),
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


def test_next_season_opener(published):
    """Before a new season starts its first games are listed without form."""
    raw, data, _ = published
    write(raw / "nba_schedule_2026.csv", [game("20", "2025-10-21", 1, 2),
                                          game("21", "2025-10-23", 1, 3)])
    write(data / "upcoming_games.csv", [], sm.UPCOMING_COLS)
    messages = sm.verify(*published, [2025], dt.date(2025, 10, 20))
    assert len(messages) == 1 and "2 rows missing" in messages[0]
    season = sm.Season(2026, raw, published[2], schedule_only=True)
    first, second = season.upcoming(dt.date(2025, 10, 20))
    assert (first["home_wins"], first["home_losses"], first["home_last10_games"]) == (0, 0, None)
    assert (first["home_rest_days"], second["home_rest_days"]) == (None, 1)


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
