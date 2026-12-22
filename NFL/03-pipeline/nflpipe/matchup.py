"""Matchup tables: team games, team seasons, top scorers per opponent, upcoming games.

A pure builder: it reads no file, no clock and no network. The run step hands it the scored
player rows of every published season and the schedule rows, and writes what it returns to
``04-data/matchup/``. The definitions are in CONTRACTS.md section 5.6.

SKELETON: the interface (names, constants, headers) is fixed; the two functions are not built yet.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Iterable, NamedTuple

LEAGUE_NAME = "ESPN_League"                      # league whose points the tables hold
POINTS_COLUMN = "FF_" + LEAGUE_NAME
BUCKETS = ("qb", "rb", "wr", "te", "k", "dst", "off", "total")   # column order
PLAYER_POSITIONS = ("QB", "RB", "WR", "TE", "K")
TOP_N = 5
MAX_BAD_GAMES = 20                               # input guard
GAME_TYPES = ("REG", "WC", "DIV", "CON", "SB")
FRANCHISES: frozenset[str] = frozenset(
    "ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GB HOU IND JAX KC LA LAC LV MIA MIN NE NO NYG NYJ PHI PIT SEA SF "
    "TB TEN WAS".split()
)

TEAM_GAMES_HEADER: list[str] = (
    ["game_id", "season", "season_type", "game_type", "week", "game_date", "team", "opponent", "venue",
     "team_game_no", "season_game_no", "points_for", "points_against", "result"]
    + ["ff_" + b for b in BUCKETS]
    + ["ffa_" + b for b in BUCKETS]
)
TEAM_SEASON_HEADER: list[str] = ["season", "team", "games"] + [
    name for b in BUCKETS for name in (f"ff_{b}_avg", f"ff_{b}_rank", f"ffa_{b}_avg", f"ffa_{b}_rank")
]
TOP_PLAYERS_VS_OPP_HEADER: list[str] = [
    "team", "opponent", "position_group", "rank", "player_id", "player_display_name", "games", "ff_sum", "ff_avg",
    "key",
]
UPCOMING_HEADER: list[str] = [
    "season", "week", "season_type", "game_type", "game_id", "game_date", "game_time", "away", "home", "neutral",
    "label",
]

FILES = {
    "team_games": "matchup/team_games.csv",
    "team_season": "matchup/team_season.csv",
    "top_players_vs_opp": "matchup/top_players_vs_opp.csv",
    "upcoming": "matchup/upcoming.csv",
}
HEADERS = {
    "team_games": TEAM_GAMES_HEADER,
    "team_season": TEAM_SEASON_HEADER,
    "top_players_vs_opp": TOP_PLAYERS_VS_OPP_HEADER,
    "upcoming": UPCOMING_HEADER,
}


class MatchupError(Exception):
    """The inputs cannot give correct tables."""


class PlayerGame(NamedTuple):
    """One player_week row joined to its score."""

    season: int
    week: int
    season_type: str                             # "REG" or "POST"
    player_id: str
    player_display_name: str
    position: str
    position_group: str
    team: str                                    # current franchise code, as published
    opponent_team: str
    points: Decimal                              # Decimal(text of the league's points column)


class Tables(NamedTuple):
    """The four tables, each a list of rows in header order."""

    team_games: list[list]
    team_season: list[list]
    top_players_vs_opp: list[list]
    upcoming: list[list]


def bucket(position: str, position_group: str) -> str | None:
    """The points bucket a row counts in (qb, rb, wr, te, k, dst), or None when it does not count."""
    raise NotImplementedError("matchup.bucket is not built yet")


def build_tables(player_games: Iterable[PlayerGame] | None, games: list[dict[str, str]],
                 seasons: list[int], decimals: int) -> Tables:
    """Build the four tables. ``player_games=None`` means the league is not active."""
    raise NotImplementedError("matchup.build_tables is not built yet")
