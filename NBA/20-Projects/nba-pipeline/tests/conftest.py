from pathlib import Path

import pytest

from nbapipe import settings

SCORING = """stat,meaning,ESPN_Points
pts,,1
fgm,,2
fga,,-1
ftm,,1
fta,,-1
fg3m,,1
reb,,1
ast,,2
stl,,4
blk,,4
tov,,-2
"""


@pytest.fixture
def config_dir(tmp_path: Path) -> Path:
    folder = tmp_path / "config"
    folder.mkdir()
    (folder / "fantasy_scoring.csv").write_text(SCORING, encoding="utf-8")
    (folder / "player_id_fixes.csv").write_text("second_id,player_id,player\n", encoding="utf-8")
    (folder / "player_line_fixes.csv").write_text("game_id,player_id,played\n", encoding="utf-8")
    (folder / "game_date_fixes.csv").write_text("game_id,source_date,game_date\n", encoding="utf-8")
    (folder / "known_source_errors.csv").write_text(",".join(settings.KNOWN_ERRORS) + "\n", encoding="utf-8")
    return folder


@pytest.fixture
def config(config_dir: Path) -> settings.Config:
    return settings.load_config(config_dir)
