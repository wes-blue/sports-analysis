"""Fixed settings and the columns of every published table (TABLES.md)."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

SEASONS_KEPT = 10
RELEASES = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"
SOURCES = {  # kind -> (release, file name)
    "player_box": ("espn_nba_player_boxscores", "player_box_{season}.csv"),
    "team_box": ("espn_nba_team_boxscores", "team_box_{season}.csv"),
    "nba_schedule": ("espn_nba_schedules", "nba_schedule_{season}.csv"),
}
TEAM_IDS = range(1, 31)          # real NBA teams; every exhibition team is outside this range
NO_EXTRAS_SEASON = 2018          # the source has no paint, fast-break or turnover points for 2017-18
UPCOMING_DAYS = 7

# How many games may have a source error that nobody has listed yet, on one date and in total. Up to
# this many are published with an alert, more stop the update (PLAN.md 2D).
MAX_NEW_ERRORS_PER_DATE = 2
MAX_NEW_ERRORS = 10

# Alert when there has been no game for longer than this between 1 November and 10 June. The longest
# normal break, around the All-Star game, is 7 days.
MAX_DAYS_WITHOUT_GAMES = 8

# Kind of source error -> the check it belongs to, and what the pipeline does about it (TABLES.md 1 and 4).
PROBLEMS = {
    "player listed twice": ("No duplicates", "Counted as two players"),
    "two games on one date": ("One game a day", "Counted on the date the source gives"),
    "no final score": ("No missing games", "Game left out"),
    "no result": ("No missing games", "Not counted until the source has a result"),    # only ever an alert
    "no statistics": ("No missing games", "Counts in wins and losses only"),
    "no player statistics": ("No missing games", "Missing from player tables and defense by position"),
    "no team statistics": ("No missing games", "Team figures added up from the players"),
    "unusable player line": ("No missing games", "Player line left out"),
    "unusable team line": ("No missing games", "Team line left out"),
    "points mismatch": ("Points add up", "Player statistics kept as the source gives them"),
    "incomplete team statistics": ("Points add up", "Team figures added up from the players"),
    "not overtime": ("Values in range", "Treated as a game without overtime"),
    "missing overtime": ("Values in range", "Treated as an overtime game"),
    "impossible value": ("Values in range", "Value left blank"),
    "impossible player line": ("Values in range", "Player statistics kept as the source gives them"),
    "impossible team line": ("Values in range", "Team statistics kept as the source gives them"),
}

SEASON_TYPES = ("REG", "CUP", "PLAYIN", "POST")
SPLITS = ("SEASON", "LAST5", "LAST10", "LAST20", "HOME", "AWAY", "REST0", "REST1", "REST2PLUS")

REQUIRED_COLUMNS = {
    "player_box": (
        "game_id athlete_id athlete_display_name team_id minutes field_goals_made field_goals_attempted "
        "three_point_field_goals_made three_point_field_goals_attempted free_throws_made "
        "free_throws_attempted offensive_rebounds defensive_rebounds rebounds assists steals blocks "
        "turnovers fouls plus_minus points starter did_not_play reason athlete_position_abbreviation"
    ).split(),
    "team_box": (
        "game_id team_id field_goals_made field_goals_attempted three_point_field_goals_made "
        "three_point_field_goals_attempted free_throws_made free_throws_attempted offensive_rebounds "
        "defensive_rebounds assists steals blocks turnovers points_in_paint fast_break_points "
        "turnover_points"
    ).split(),
    "nba_schedule": (
        "game_id season_type type_abbreviation status_type_name status_type_state status_period neutral_site time_valid "
        "game_date game_date_time home_id home_abbreviation home_display_name home_score away_id "
        "away_abbreviation away_display_name away_score"
    ).split(),
}

# ---- columns -----------------------------------------------------------------------------------

_SEASON = ["season", "season_label", "season_type"]
_MONTH = ["year_month", "month"]
_PLAYER = ["player_id", "player", "position", "team_id", "team"]
PLAYER_STATS = (
    "games starts minutes min_pg pts_pg reb_pg ast_pg fg3m_pg stl_pg blk_pg tov_pg pra_pg pr_pg pa_pg "
    "ra_pg sb_pg oreb_pg dreb_pg pf_pg plus_minus_pg fgm_pg fga_pg fg3a_pg ftm_pg fta_pg fg_pct fg3_pct "
    "ft_pct efg_pct ts_pct dd td"
).split()
_TEAM_SIDE = (
    "reb_pg oreb_pg ast_pg stl_pg blk_pg tov_pg fg3m_pg fg3a_pg fta_pg fg_pct fg3_pct ft_pct efg_pct "
    "ts_pct tov_rate oreb_rate ft_rate paint_pts_pg fastbreak_pts_pg pts_off_tov_pg"
).split()
TEAM_STATS = (
    "games wins losses box_games pts_pg opp_pts_pg margin_pg pace off_rtg def_rtg net_rtg".split()
    + _TEAM_SIDE + ["opp_" + c for c in _TEAM_SIDE]
)
DEFENSE_STATS = (
    "box_games pts_pg reb_pg ast_pg fg3m_pg stl_pg blk_pg tov_pg pra_pg fg_pct fg3_pct".split()
)
_FORM = ("last10_wins", "last10_games", "last10_net_rtg")
UPCOMING = (
    "game_id game_date tipoff_et season_type neutral_site home_team_id home_team away_team_id away_team "
    "home_wins home_losses away_wins away_losses".split()
    + ["home_" + c for c in _FORM] + ["away_" + c for c in _FORM] + ["home_rest_days", "away_rest_days"]
)
KNOWN_ERRORS = ["season", "game_id", "game_date", "teams", "problem", "effect"]


def table_columns(scoring_sets: list[str]) -> dict[str, list[str]]:
    """Header of every published table; fantasy columns depend on the scoring file."""
    fantasy = [f"fp_{name}_pg" for name in scoring_sets]
    return {
        "player_seasons": _SEASON + _PLAYER + ["is_total"] + PLAYER_STATS + fantasy,
        "player_months": _SEASON + _MONTH + _PLAYER + ["is_total"] + PLAYER_STATS + fantasy,
        "player_form": _SEASON[:2] + _PLAYER + ["last_game_date", "split"] + PLAYER_STATS + fantasy,
        "team_seasons": _SEASON + ["team_id", "team"] + TEAM_STATS,
        "team_months": _SEASON + _MONTH + ["team_id", "team"] + TEAM_STATS,
        "team_form": _SEASON[:2] + ["team_id", "team", "last_game_date", "split"] + TEAM_STATS,
        "defense_by_position": _SEASON + ["team_id", "team", "position"] + DEFENSE_STATS + fantasy,
        "upcoming_games": UPCOMING,
        "seasons": ("season season_label is_current first_game_date last_game_date games "
                    "player_months_file player_box_url").split(),
        "teams": ["team_id", "team", "team_name"],
        "status": "updated_utc data_through current_season pipeline_version checks_passed known_gaps".split(),
        "sources": ["season", "kind", "url", "last_modified", "bytes", "sha256"],
        "known_gaps": KNOWN_ERRORS,
    }


def season_label(season: int) -> str:
    return f"{season - 1}-{season % 100:02d}"


def newest_possible_season(today: date) -> int:
    """The season that could be running today: from July on, next summer's end year."""
    return today.year + 1 if today.month >= 7 else today.year


def source_url(kind: str, season: int) -> str:
    release, name = SOURCES[kind]
    return f"{RELEASES}/{release}/{name.format(season=season)}"


def source_name(kind: str, season: int) -> str:
    return SOURCES[kind][1].format(season=season)


# ---- editable files in config/ -----------------------------------------------------------------


class ConfigError(Exception):
    """A file in config/ cannot be used; the message says which and why."""


# statistic in fantasy_scoring.csv -> name used in the code
FANTASY_STATS = ("pts fgm fga ftm fta fg3m fg3a reb oreb dreb ast stl blk tov pf dd td").split()


@dataclass(frozen=True)
class Config:
    scoring: dict[str, dict[str, float]]       # scoring set -> statistic -> points
    id_fixes: dict[str, str]                   # second ID -> player ID
    known_errors: list[dict[str, str]]


def _read(path: Path) -> list[dict[str, str]]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as f:
            header, *lines = [[v.strip() for v in line] for line in csv.reader(f)] or [[]]
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise ConfigError(f"{path.name} cannot be read. Save it as 'CSV UTF-8 (Comma delimited)'.") from e
    twice = {c for c in header if c and header.count(c) > 1}
    if twice:
        raise ConfigError(f"{path.name}: the column '{min(twice)}' is there twice")
    return [dict(zip(header, line + [""] * len(header))) for line in lines if any(line)]


def load_config(folder: Path) -> Config:
    scoring_rows = _read(folder / "fantasy_scoring.csv")
    if not scoring_rows or "stat" not in scoring_rows[0]:
        raise ConfigError("fantasy_scoring.csv has no 'stat' column, or no rows")
    sets = [c for c in scoring_rows[0] if c not in ("stat", "meaning", "")]
    if not sets:
        raise ConfigError("fantasy_scoring.csv has no scoring set (a column after 'meaning')")
    for name in sets:
        if not re.fullmatch(r"[A-Za-z0-9_]+", name):
            raise ConfigError(f"fantasy_scoring.csv: name the column '{name}' with letters, digits and _ only")
    scoring: dict[str, dict[str, float]] = {name: {} for name in sets}
    seen = set()
    for r in scoring_rows:
        stat = r["stat"].lower()
        if stat not in FANTASY_STATS:
            raise ConfigError(f"fantasy_scoring.csv: unknown statistic '{r['stat']}'")
        if stat in seen:
            raise ConfigError(f"fantasy_scoring.csv: '{stat}' is listed twice")
        seen.add(stat)
        for name in sets:
            text = r.get(name) or "0"
            if not re.fullmatch(r"[-+]?\d+(\.\d+)?|[-+]?\.\d+", text):
                raise ConfigError(f"fantasy_scoring.csv: '{text}' for {stat} in {name} is not a number")
            scoring[name][stat] = float(text)

    id_rows = _read(folder / "player_id_fixes.csv")
    if any("second_id" not in r or "player_id" not in r for r in id_rows):
        raise ConfigError("player_id_fixes.csv does not have the expected columns")
    id_fixes = {r["second_id"]: r["player_id"] for r in id_rows}
    if not all(i.isdigit() for pair in id_fixes.items() for i in pair):
        raise ConfigError("player_id_fixes.csv: every second_id and player_id must be a number")
    known = _read(folder / "known_source_errors.csv")
    for r in known:
        if set(KNOWN_ERRORS) - set(r):
            raise ConfigError("known_source_errors.csv does not have the expected columns")
        if not (r["season"].isdigit() and r["game_id"].isdigit()):
            raise ConfigError(f"known_source_errors.csv: season '{r['season']}' or game '{r['game_id']}' "
                              "is not a number")
        if r["problem"] not in PROBLEMS:
            raise ConfigError(f"known_source_errors.csv: unknown problem '{r['problem']}'")
    return Config(scoring, id_fixes, known)
