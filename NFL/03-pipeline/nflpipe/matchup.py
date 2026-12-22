"""Matchup tables: team games, team seasons, top scorers per opponent, upcoming games.

A pure builder: it reads no file, no clock and no network. The run step hands it the scored
player rows of every published season and the schedule rows, and writes what it returns to
``04-data/matchup/``. The definitions are in CONTRACTS.md section 5.6.

Points are added as ``Decimal`` and every list is sorted before it is returned, so the order of
the inputs never changes the result.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from typing import Iterable, NamedTuple

from .derive import SCHEDULE_TEAM_CODES
from .ingest import to_number
from .scoring import round_half_away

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


TeamWeek = tuple[int, int, str]                  # (season, week, team)

_PLAYER_BUCKETS = tuple(p.lower() for p in PLAYER_POSITIONS)
_DATE_FORM = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class _Game(NamedTuple):
    """One schedule row, cleaned. Both scores are None unless both are known."""

    season: int
    week: int
    game_type: str
    game_id: str
    date: str                                    # valid YYYY-MM-DD, or ""
    time: str
    away: str
    home: str
    away_score: int | None
    home_score: int | None
    location: str

    @property
    def season_type(self) -> str:
        return "REG" if self.game_type == "REG" else "POST"

    @property
    def final(self) -> bool:
        return self.home_score is not None

    @property
    def neutral(self) -> bool:
        return self.location == "Neutral"

    @property
    def when(self) -> tuple[int, int]:
        return self.season, self.week

    @property
    def sides(self) -> tuple[TeamWeek, TeamWeek]:
        return (self.season, self.week, self.away), (self.season, self.week, self.home)


def bucket(position: str, position_group: str) -> str | None:
    """The points bucket a row counts in (qb, rb, wr, te, k, dst), or None when it does not count.

    Kickers are found by position: nflverse files them, with punters, under the group SPEC.
    """
    if position_group == "DST":
        return "dst"
    if position == "K":
        return "k"
    if position_group in ("QB", "RB", "WR", "TE"):
        return position_group.lower()
    return None


def build_tables(player_games: Iterable[PlayerGame] | None, games: list[dict[str, str]],
                 seasons: list[int], decimals: int) -> Tables:
    """Build the four tables. ``player_games=None`` means the league is not active.

    Raises MatchupError when so much of the input is unusable that the tables would be wrong.
    """
    schedule = _read_schedule(games)
    if games and not schedule:                   # first of the input guards, see below
        raise MatchupError("no schedule row has a known game type")
    window = set(seasons)
    window_games = [g for g in schedule if g.season in window]
    _guard_schedule(window_games)
    upcoming = _upcoming(schedule)
    if player_games is None:
        return Tables([], [], [], upcoming)

    rows = [(b, r) for r in player_games
            if r.season in window and (b := bucket(r.position, r.position_group)) is not None]
    points: dict[TeamWeek, dict[str, Decimal]] = defaultdict(dict)      # only buckets that have a row
    for b, r in rows:
        team_points = points[(r.season, r.week, r.team)]
        team_points[b] = team_points.get(b, Decimal(0)) + r.points

    published = _published_games(window_games, points)
    opponents = {side: other[2] for g in published for side, other in (g.sides, g.sides[::-1])}
    _guard_published(published, points, opponents)

    totals = {side: _all_buckets(points[side]) for side in opponents}
    return Tables(_team_games(published, totals, decimals), _team_season(published, totals, decimals),
                  _top_players(rows, opponents, decimals), upcoming)


# --- schedule ---------------------------------------------------------------------------------

def _valid_date(text: str, season: int) -> str:
    """The date text when it is a real YYYY-MM-DD in the season's year or the next one, else ''."""
    if not _DATE_FORM.fullmatch(text):
        return ""
    try:
        year = date.fromisoformat(text).year
    except ValueError:
        return ""
    return text if year in (season, season + 1) else ""


def _read_schedule(games: list[dict[str, str]]) -> list[_Game]:
    """The usable schedule rows, with current team codes."""
    schedule = []
    for row in games:
        def text(name: str) -> str:
            return (row.get(name) or "").strip()

        season, week, game_type = to_number(text("season")), to_number(text("week")), text("game_type")
        if season is None or week is None or game_type not in GAME_TYPES:
            continue
        away_score, home_score = to_number(text("away_score")), to_number(text("home_score"))
        final = away_score is not None and home_score is not None
        away, home = text("away_team"), text("home_team")
        schedule.append(_Game(
            season=int(season), week=int(week), game_type=game_type, game_id=text("game_id"),
            date=_valid_date(text("gameday"), int(season)), time=text("gametime"),
            away=SCHEDULE_TEAM_CODES.get(away, away), home=SCHEDULE_TEAM_CODES.get(home, home),
            away_score=int(away_score) if final else None, home_score=int(home_score) if final else None,
            location=text("location"),
        ))
    return schedule


# --- input guard ------------------------------------------------------------------------------
# A renamed upstream column reads as blank without an error. The messages are published, so they
# hold only the count and the rule. The first guard, a schedule without one usable row, is in build_tables.

def _guard(count: int, limit: int, problem: str) -> None:
    if count > limit:
        raise MatchupError(f"{count} {problem} (limit {limit})")


def _guard_schedule(window_games: list[_Game]) -> None:
    final = [g for g in window_games if g.final]
    _guard(sum(not g.date for g in final), MAX_BAD_GAMES, "final games have no valid date")
    _guard(sum(g.location not in ("Home", "Neutral") for g in final), MAX_BAD_GAMES,
           "final games have a location other than Home or Neutral")


def _guard_published(published: list[_Game], points: dict[TeamWeek, dict[str, Decimal]],
                     opponents: dict[TeamWeek, str]) -> None:
    _guard(sum(not g.final for g in published), MAX_BAD_GAMES, "published games have no final score")
    _guard(sum("dst" in found and side not in opponents for side, found in points.items()), 2 * MAX_BAD_GAMES,
           "D/ST team-games are not in a published game")


# --- games and points -------------------------------------------------------------------------

def _published_games(window_games: list[_Game], points: dict[TeamWeek, dict[str, Decimal]]) -> list[_Game]:
    """Games with statistics for both teams, in playing order.

    A team with two games in one week makes the join ambiguous, so all of those games are left out.
    """
    uses = Counter(side for g in window_games for side in g.sides)

    def loaded(side: TeamWeek) -> bool:
        found = points.get(side, {})
        return "dst" in found and any(b in found for b in _PLAYER_BUCKETS)

    return sorted((g for g in window_games if all(uses[side] == 1 and loaded(side) for side in g.sides)),
                  key=lambda g: (g.season, g.date, g.week, g.game_id, g.away, g.home))


def _all_buckets(found: dict[str, Decimal]) -> dict[str, Decimal]:
    """Points for every bucket, offense and total included; a bucket nobody scored in is 0."""
    result = {b: found.get(b, Decimal(0)) for b in _PLAYER_BUCKETS + ("dst",)}
    result["off"] = sum((result[b] for b in _PLAYER_BUCKETS), Decimal(0))
    result["total"] = result["off"] + result["dst"]
    return result


def _team_games(published: list[_Game], totals: dict[TeamWeek, dict[str, Decimal]], decimals: int) -> list[list]:
    team_count: Counter[str] = Counter()
    season_count: Counter[tuple[int, str]] = Counter()
    rows = []
    for g in published:                          # playing order, which the counters depend on
        away, home = g.sides
        for own, other, venue, scored, allowed in (
            (away, home, "Away", g.away_score, g.home_score),
            (home, away, "Home", g.home_score, g.away_score),
        ):
            team = own[2]
            team_count[team] += 1
            season_count[(g.season, team)] += 1
            result = None
            if g.final:
                result = "W" if scored > allowed else "L" if scored < allowed else "T"
            rows.append(
                [g.game_id, g.season, g.season_type, g.game_type, g.week, g.date or None, team, other[2],
                 "Neutral" if g.neutral else venue, team_count[team], season_count[(g.season, team)],
                 scored, allowed, result]
                + [round_half_away(float(totals[side][b]), decimals) for side in (own, other) for b in BUCKETS]
            )
    season, week, game_id, team = (TEAM_GAMES_HEADER.index(c) for c in ("season", "week", "game_id", "team"))
    return sorted(rows, key=lambda r: (r[season], r[week], r[game_id], r[team]))


def _team_season(published: list[_Game], totals: dict[TeamWeek, dict[str, Decimal]], decimals: int) -> list[list]:
    """Regular-season averages and ranks per team, and one LEAGUE row per season."""
    counts: dict[int, Counter[str]] = defaultdict(Counter)              # season -> team -> games
    sums: dict[tuple[int, str, str, str], Decimal] = defaultdict(Decimal)   # (season, team, side, bucket)
    for g in published:
        if g.season_type != "REG":
            continue
        for own, other in (g.sides, g.sides[::-1]):
            for name in (own[2], "LEAGUE"):
                counts[g.season][name] += 1
                for b in BUCKETS:
                    sums[(g.season, name, "ff", b)] += totals[own][b]
                    sums[(g.season, name, "ffa", b)] += totals[other][b]

    rows = []
    for season in sorted(counts):
        teams = sorted(t for t in counts[season] if t != "LEAGUE")
        season_rows = {name: [season, name, counts[season][name]] for name in teams + ["LEAGUE"]}
        for b in BUCKETS:
            for side in ("ff", "ffa"):
                average = {name: round_half_away(float(sums[(season, name, side, b)]) / counts[season][name], decimals)
                           for name in season_rows}
                for name, row in season_rows.items():
                    rank = None if name == "LEAGUE" else 1 + sum(average[t] > average[name] for t in teams)
                    row += [average[name], rank]
        rows += season_rows.values()
    return rows


def _top_players(rows: list[tuple[str, PlayerGame]], opponents: dict[TeamWeek, str], decimals: int) -> list[list]:
    """The first TOP_N scorers of every team, opponent and position."""
    groups: dict[tuple[str, str, str], dict[str, list[PlayerGame]]] = defaultdict(lambda: defaultdict(list))
    for b, r in rows:
        opponent = opponents.get((r.season, r.week, r.team))
        if b != "dst" and opponent is not None:
            groups[(r.team, opponent, b.upper())][r.player_id].append(r)

    table = []
    for (team, opponent, position), players in sorted(groups.items()):
        ranked = sorted((-sum((r.points for r in played), Decimal(0)), player_id)
                        for player_id, played in players.items())
        for rank, (minus_total, player_id) in enumerate(ranked[:TOP_N], start=1):
            played = players[player_id]
            name = max((r.season, r.week, r.player_display_name) for r in played)[2]
            games = len({(r.season, r.week) for r in played})
            total = float(-minus_total)
            table.append([team, opponent, position, rank, player_id, name, games, round_half_away(total, decimals),
                          round_half_away(total / games, decimals), f"{team}|{opponent}|{position}|{rank}"])
    return table


# --- upcoming games ---------------------------------------------------------------------------

def _upcoming(schedule: list[_Game]) -> list[list]:
    """Games without a final score in the open week and in the next week that has such games.

    An unscored game of an earlier week than the last scored one is dropped once its date has passed
    too (cancelled or postponed), so it cannot hide the coming week. No clock is read.
    """
    final = [g for g in schedule if g.final]
    anchor_week = max((g.when for g in final), default=None)
    anchor_date = max((g.date for g in final if g.when == anchor_week), default="")

    def stale(g: _Game) -> bool:
        return anchor_week is not None and g.when < anchor_week and (not g.date or g.date < anchor_date)

    candidates = [g for g in schedule if not g.final and g.away in FRANCHISES and g.home in FRANCHISES
                  and g.away != g.home and not stale(g)]
    weeks = sorted({g.when for g in candidates})[:2]
    listed = sorted((g for g in candidates if g.when in weeks),
                    key=lambda g: (not g.date, g.date, not g.time, g.time, g.game_id, g))
    labels = [f"{g.away} v {g.home} (neutral)" if g.neutral else f"{g.away} at {g.home}" for g in listed]
    uses = Counter(labels)
    return [[g.season, g.week, g.season_type, g.game_type, g.game_id, g.date or None, g.time or None, g.away, g.home,
             int(g.neutral), f"{label} (week {g.week})" if uses[label] > 1 else label]
            for g, label in zip(listed, labels)]
