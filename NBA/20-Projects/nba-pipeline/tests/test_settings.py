from datetime import date
from pathlib import Path

import pytest

from nbapipe import settings

PROJECT = Path(__file__).resolve().parents[1]


def test_the_files_in_config_are_valid():
    config = settings.load_config(PROJECT / "config")
    assert config.scoring["ESPN_Points"] == {
        "pts": 1, "fgm": 2, "fga": -1, "ftm": 1, "fta": -1, "fg3m": 1, "fg3a": 0, "reb": 1, "oreb": 0, "dreb": 0,
        "ast": 2, "stl": 4, "blk": 4, "tov": -2, "pf": 0, "dd": 0, "td": 0}
    assert len(config.known_errors) == 41
    assert (len(config.played), len(config.dates)) == (11, 4)


def test_season_names():
    assert settings.season_label(2027) == "2026-27"
    assert settings.season_label(2000) == "1999-00"
    assert settings.newest_possible_season(date(2026, 12, 25)) == 2027
    assert settings.newest_possible_season(date(2027, 6, 20)) == 2027
    assert settings.newest_possible_season(date(2027, 7, 1)) == 2028


@pytest.mark.parametrize("old, new, message", [
    ("pts,,1", "pts,,one", "not a number"),
    ("pts,,1", "points,,1", "unknown statistic"),
    ("fgm,,2", "pts,,2", "listed twice"),
    ("ESPN_Points", "My League!", "letters, digits"),
    ("pts,,1", "pts,,nan", "not a number"),
    ("ESPN_Points", "ESPN_Points,espn_points", "apart from the capitals"),
])
def test_a_mistake_in_the_scoring_file_is_explained(config_dir, old, new, message):
    path = config_dir / "fantasy_scoring.csv"
    path.write_text(path.read_text().replace(old, new, 1))
    with pytest.raises(settings.ConfigError, match=message):
        settings.load_config(config_dir)


def test_the_scoring_file_survives_excel(config_dir, config):
    """A byte order mark, CRLF line ends, an empty column and row, capitals and spaces."""
    path = config_dir / "fantasy_scoring.csv"
    text = "".join(line + ",\n" for line in path.read_text().splitlines()) + ",,,\n"
    text = text.replace("pts,", "PTS ,").replace("stat,meaning", "Stat,Meaning").replace("ESPN_Points", " ESPN_Points ")
    path.write_bytes(b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode())
    assert settings.load_config(config_dir) == config


def test_a_file_in_another_encoding_is_explained(config_dir):
    path = config_dir / "fantasy_scoring.csv"
    path.write_bytes(path.read_text().encode("utf-16"))
    with pytest.raises(settings.ConfigError, match="CSV UTF-8"):
        settings.load_config(config_dir)


@pytest.mark.parametrize("line, message", [
    ("2027,1,2026-11-01,T1,point mismatch,x", "unknown problem"),
    ("2027,4.0E+08,2026-11-01,T1,points mismatch,x", "not a number"),
])
def test_a_mistake_in_the_known_errors_is_explained(config_dir, line, message):
    with (config_dir / "known_source_errors.csv").open("a") as f:
        f.write(line + "\n")
    with pytest.raises(settings.ConfigError, match=message):
        settings.load_config(config_dir)


@pytest.mark.parametrize("name, line, message", [
    ("player_line_fixes", "1,2,yes", "played 0 or 1"),
    ("player_line_fixes", "1,,1", "must be numbers"),
    ("game_date_fixes", "1,3/1/2020,2020-02-29", "needs dates such as"),
    ("game_date_fixes", "1,2020-03-01,2020-01-31", "moves by 30 days"),
])
def test_a_mistake_in_the_fixes_is_explained(config_dir, name, line, message):
    with (config_dir / f"{name}.csv").open("a") as f:
        f.write(line + "\n")
    with pytest.raises(settings.ConfigError, match=message):
        settings.load_config(config_dir)


def test_a_second_scoring_set_adds_a_column(config_dir):
    path = config_dir / "fantasy_scoring.csv"
    lines = path.read_text().splitlines()
    path.write_text("\n".join([lines[0] + ",Mine"] + [line + ",3" for line in lines[1:]]) + "\n")
    config = settings.load_config(config_dir)
    columns = settings.table_columns(list(config.scoring))
    assert columns["player_seasons"][-2:] == ["fp_ESPN_Points_pg", "fp_Mine_pg"]
