from datetime import date
from pathlib import Path

import pytest

from nbapipe import settings
from nbapipe.checks import CHECK_OF_PROBLEM

PROJECT = Path(__file__).resolve().parents[1]


def test_the_files_in_config_are_valid():
    config = settings.load_config(PROJECT / "config")
    assert config.scoring["ESPN_Points"] == {
        "pts": 1, "fgm": 2, "fga": -1, "ftm": 1, "fta": -1, "fg3m": 1, "fg3a": 0, "reb": 1, "oreb": 0, "dreb": 0,
        "ast": 2, "stl": 4, "blk": 4, "tov": -2, "pf": 0, "dd": 0, "td": 0}
    assert len(config.known_errors) == 21
    assert {k["problem"] for k in config.known_errors} <= set(CHECK_OF_PROBLEM)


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
])
def test_a_mistake_in_the_scoring_file_is_explained(config_dir, old, new, message):
    path = config_dir / "fantasy_scoring.csv"
    path.write_text(path.read_text().replace(old, new, 1))
    with pytest.raises(settings.ConfigError, match=message):
        settings.load_config(config_dir)


def test_the_scoring_file_survives_excel(config_dir, config):
    """Excel saves a byte order mark, CRLF line ends and trailing empty rows."""
    path = config_dir / "fantasy_scoring.csv"
    text = path.read_text() + ",,\n"
    path.write_bytes(b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode())
    again = settings.load_config(config_dir)
    assert again.scoring == config.scoring
    assert again.fingerprint == config.fingerprint


def test_a_second_scoring_set_adds_a_column(config_dir):
    path = config_dir / "fantasy_scoring.csv"
    lines = path.read_text().splitlines()
    path.write_text("\n".join([lines[0] + ",Mine"] + [line + ",3" for line in lines[1:]]) + "\n")
    config = settings.load_config(config_dir)
    columns = settings.table_columns(list(config.scoring))
    assert columns["player_seasons"][-2:] == ["fp_ESPN_Points_pg", "fp_Mine_pg"]
