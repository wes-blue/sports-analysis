"""Eight advisory checks of the matchup tables, written to ``checks/matchup_gates.csv`` (CONTRACTS.md section 6).

The checks read the staged CSV files and the schedule rows, and work out every expected value with their own code.
From ``matchup.py`` they use constants only (file paths, bucket names, team codes, the league name), so a mistake
in the builder's logic cannot hide itself; a wrong shared constant is caught by the unit tests. They never hold a
run: a finding is a WARN here and a note in the run log.

Texts are published and decide whether a run has something to publish. They hold no time stamp, no path and no
value that moves on its own, such as the date of the last scored game.
"""

from __future__ import annotations

import csv
import math
import re
import sys
import traceback
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, InvalidOperation
from typing import NamedTuple

from .gates import SCHEDULE_TEAM_CODES, GateResult
from .matchup import BUCKETS, FILES, FRANCHISES, GAME_TYPES, LEAGUE_NAME, PLAYER_POSITIONS, POINTS_COLUMN, TOP_N
from .publish import Stage, season_file

MATCHUP_GATES_FILE = "checks/matchup_gates.csv"
MATCHUP_GATES_HEADER = ["gate_id", "gate", "severity", "result", "detail"]
MATCHUP_GATE_TABLE = [  # (id, name, severity) in file order; the only place that states a severity
    ("TG-SUM", "Team points add up", "advisory"),
    ("TG-MIRROR", "Points allowed equal the opponent's points", "advisory"),
    ("TG-KEY", "Two rows per game, as in the schedule, numbered in order", "advisory"),
    ("TG-JOIN", "Every player row belongs to one scheduled game", "advisory"),
    ("TG-ROWS", "Every played game has its team games", "advisory"),
    ("TS-AVG", "Season averages and ranks agree with the games", "advisory"),
    ("PV-TOP", "Top scorers agree with the player rows", "advisory"),
    ("UP-KEY", "Upcoming games are open games", "advisory"),
]

NOT_APPLICABLE = (f"not applicable: no active league is named {LEAGUE_NAME}, so the points tables hold only their "
                  "header")
NOT_BUILT = {
    "kept": "the last published copy is kept",
    "emptied": "the scoring rules changed, so the points tables were emptied",
    "none": "no matchup tables are published yet",
}
SUM_TOLERANCE = Decimal("0.005")
PART_BUCKETS = ("qb", "rb", "wr", "te", "k")               # the parts of "off"
SHOWN_PROBLEMS = 3
VALUE_LENGTH = 40                                           # longest input value quoted in a text
ITEM_LENGTH = 200                                           # longest problem item: ids come from upstream unchecked
SCHEDULE_COLUMNS = ("game_id", "season", "game_type", "week", "away_team", "away_score", "home_team", "home_score",
                    "gameday", "gametime", "location")
RESULT_FACING = {"W": "L", "L": "W", "T": "T", "": ""}


@dataclass
class MatchupContext:
    """What the checks need: the staging folder, the published window and the schedule rows."""
    stage: Stage
    seasons: list[int]
    games: list[dict[str, str]]
    decimals: int
    league_active: bool


class MatchupInputError(Exception):
    """A staged file does not have the expected form."""


class Game(NamedTuple):
    """One schedule row, with team codes mapped to the current ones and an invalid date blanked."""
    game_id: str
    season: int
    week: int
    game_type: str
    date: str                  # "" when the schedule has no valid date
    raw_date: str
    time: str
    away: str
    home: str
    away_score: int | None     # both scores are None unless both are numbers
    home_score: int | None
    location: str

    @property
    def final(self) -> bool:
        return self.home_score is not None

    @property
    def season_type(self) -> str:
        return "REG" if self.game_type == "REG" else "POST"

    @property
    def order(self) -> tuple:
        return (self.season, self.date, self.week, self.game_id)

    def team_key(self, team: str) -> tuple[str, str, str]:
        return (str(self.season), str(self.week), team)


class PlayerRow(NamedTuple):
    """One staged player or team-defense row that counts in a bucket, with its league points."""
    season: str
    week: str
    season_type: str
    player_id: str
    name: str
    bucket: str
    team: str
    opponent: str
    points: Decimal

    @property
    def team_key(self) -> tuple[str, str, str]:
        return (self.season, self.week, self.team)


# ---- small helpers ---------------------------------------------------------------------------

def _one_line(text) -> str:
    return " ".join(str(text).split())


def _cut(text: str, length: int) -> str:
    return text if len(text) <= length else text[:length] + "..."


def _show(value) -> str:
    """A value as quoted in a problem text."""
    text = _one_line("" if value is None else f"{value:f}" if isinstance(value, Decimal) else value)
    return _cut(text, VALUE_LENGTH) or "blank"


def _differs(what: str, value, expected) -> str:
    return f"{what} {_show(value)}, expected {_show(expected)}"


def _decimal(text: str) -> Decimal | None:
    """A published number, exactly; blank or anything else gives None."""
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def _schedule_number(value) -> float | None:
    try:
        number = float(value or "")
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _round(value: Decimal, decimals: int) -> Decimal:
    """The pipeline's rounding rule: to 9 decimals, then half away from zero."""
    clean = value.quantize(Decimal(1).scaleb(-9), rounding=ROUND_HALF_EVEN)
    return clean.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)


def _bucket(position: str, position_group: str) -> str | None:
    if position_group == "DST":
        return "dst"
    if position == "K":
        return "k"
    return {"QB": "qb", "RB": "rb", "WR": "wr", "TE": "te"}.get(position_group)


def _valid_date(text: str, season: int) -> bool:
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        return False
    try:
        day = date.fromisoformat(text)
    except ValueError:
        return False
    return day.year in (season, season + 1)


def _duplicates(values) -> list:
    return [value for value, n in Counter(values).items() if n > 1]


# ---- shared inputs, read when a check first needs them ---------------------------------------

class _Inputs:
    """Staged files and the schedule, each loaded once. A loading error is kept and raised again for every check
    that needs the input."""

    def __init__(self, context: MatchupContext):
        self.context = context
        self._loaded: dict[str, tuple[bool, object]] = {}

    def _once(self, name: str, load: Callable[[], object]):
        if name not in self._loaded:
            try:
                self._loaded[name] = (True, load())
            except Exception as exc:
                self._loaded[name] = (False, exc)
        good, value = self._loaded[name]
        if not good:
            raise value
        return value

    def table(self, name: str) -> list[dict[str, str]]:
        """Rows of one matchup table, as published text."""
        return self._once(name, lambda: _read_rows(self.context.stage, FILES[name]))

    @property
    def schedule(self) -> list[Game]:
        return self._once("schedule", lambda: _schedule(self.context.games))

    @property
    def games_by_id(self) -> dict[str, Game]:
        def load():
            index: dict[str, Game] = {}
            for game in self.schedule:
                index.setdefault(game.game_id, game)
            return index
        return self._once("games_by_id", load)

    @property
    def player_rows(self) -> list[PlayerRow]:
        """In-scope rows of every season of the window."""
        return self._once("player_rows", lambda: [row for season in self.context.seasons
                                                  for row in _season_rows(self.context.stage, season)])

    @property
    def opponent_of(self) -> dict[tuple[str, str, str], str]:
        """(season, week, team) of every published team-game -> opponent."""
        return self._once("opponent_of", lambda: {(r["season"], r["week"], r["team"]): r["opponent"]
                                                  for r in self.table("team_games")})

    @property
    def counted_rows(self) -> list[PlayerRow]:
        return self._once("counted_rows", lambda: [r for r in self.player_rows if r.team_key in self.opponent_of])


def _read_rows(stage: Stage, relative: str) -> list[dict[str, str]]:
    with open(stage.path(relative), "r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if not header:
            raise MatchupInputError(f"{relative} is empty")
        rows = []
        for record in reader:
            if len(record) != len(header):
                raise MatchupInputError(f"{relative} has a row of the wrong length")
            rows.append(dict(zip(header, record)))
        return rows


def _season_rows(stage: Stage, season: int) -> list[PlayerRow]:
    """In-scope rows of one season: player_week for who and where, scored for the points."""
    key_columns = ("season", "week", "season_type", "player_id")
    points: dict[tuple, str] = {}
    with open(stage.path(season_file("scored", season)), "r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, [])
        at = [header.index(c) for c in key_columns]
        points_at = header.index(POINTS_COLUMN)
        for record in reader:
            points[tuple(record[i] for i in at)] = record[points_at]
    rows = []
    with open(stage.path(season_file("player_week", season)), "r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, [])
        at = [header.index(c) for c in key_columns]
        name_at, position_at, group_at, team_at, opponent_at = (
            header.index(c) for c in ("player_display_name", "position", "position_group", "team", "opponent_team"))
        for record in reader:
            bucket = _bucket(record[position_at], record[group_at])
            if bucket is None:
                continue
            key = tuple(record[i] for i in at)
            value = _decimal(points[key])
            if value is None:
                raise MatchupInputError(f"scored {season} has a row without points")
            rows.append(PlayerRow(*key, record[name_at], bucket, record[team_at], record[opponent_at], value))
    return rows


def _schedule(games: list[dict[str, str]]) -> list[Game]:
    """Schedule rows of the known game types with a season and a week."""
    out = []
    for raw in games:
        g = {k: (raw.get(k) or "").strip() for k in SCHEDULE_COLUMNS}
        season, week = _schedule_number(g["season"]), _schedule_number(g["week"])
        if season is None or week is None or g["game_type"] not in GAME_TYPES:
            continue
        away_score, home_score = _schedule_number(g["away_score"]), _schedule_number(g["home_score"])
        final = away_score is not None and home_score is not None
        out.append(Game(g["game_id"], int(season), int(week), g["game_type"],
                        g["gameday"] if _valid_date(g["gameday"], int(season)) else "", g["gameday"], g["gametime"],
                        SCHEDULE_TEAM_CODES.get(g["away_team"], g["away_team"]),
                        SCHEDULE_TEAM_CODES.get(g["home_team"], g["home_team"]),
                        int(away_score) if final else None, int(home_score) if final else None, g["location"]))
    return out


# ---- the checks: each returns (problem texts, PASS text) -------------------------------------

Finding = tuple[list[str], str]


def _check_sums(inputs: _Inputs) -> Finding:
    expected: dict[str, Decimal] = defaultdict(Decimal)     # season -> points of the counted player rows
    earned: dict[tuple, Decimal] = defaultdict(Decimal)     # (team key, bucket) -> the same
    for row in inputs.counted_rows:
        expected[row.season] += row.points
        earned[row.team_key, row.bucket] += row.points

    problems = []
    totals: dict[str, Decimal] = defaultdict(Decimal)
    for r in inputs.table("team_games"):
        team_key = (r["season"], r["week"], r["team"])
        for b in PART_BUCKETS + ("dst",):
            value, own = _decimal(r[f"ff_{b}"]), _round(earned[team_key, b], inputs.context.decimals)
            if value is not None and value != own:          # a cell without a number is reported below
                problems.append(_differs(f"{r['game_id']} {r['team']} ff_{b}", r[f"ff_{b}"], own))
        for side in ("ff", "ffa"):
            values = {b: _decimal(r[f"{side}_{b}"]) for b in BUCKETS}
            missing = [b for b in BUCKETS if values[b] is None]
            if missing:
                problems.append(f"{r['game_id']} {r['team']} ({side}_{missing[0]} is not a number)")
                continue
            if abs(values["off"] - sum(values[b] for b in PART_BUCKETS)) > SUM_TOLERANCE:
                problems.append(f"{r['game_id']} {r['team']} ({side}_off is not the sum of its parts)")
            if abs(values["total"] - values["off"] - values["dst"]) > SUM_TOLERANCE:
                problems.append(f"{r['game_id']} {r['team']} ({side}_total is not {side}_off plus {side}_dst)")
        totals[r["season"]] += _decimal(r["ff_total"]) or 0
    for season in sorted(set(totals) | set(expected)):
        if abs(totals[season] - expected[season]) > SUM_TOLERANCE:
            problems.append(_differs(f"{season} total", totals[season], expected[season]))
    return problems, f"{len(totals)} season(s): team points equal the sum of the counted player rows"


def _check_mirror(inputs: _Inputs) -> Finding:
    by_game = defaultdict(list)
    for r in inputs.table("team_games"):
        by_game[r["game_id"]].append(r)
    problems, compared = [], 0
    for game_id, rows in by_game.items():
        if len(rows) != 2:                                  # TG-KEY reports it
            continue
        compared += 1
        one, two = rows
        if (one["team"], one["opponent"]) != (two["opponent"], two["team"]):
            problems.append(f"{game_id} (team and opponent are not crossed)")
        if RESULT_FACING.get(one["result"]) != two["result"]:
            problems.append(f"{game_id} (result {_show(one['result'])} faces {_show(two['result'])})")
        for mine, theirs in ((one, two), (two, one)):
            pairs = [("points_against", "points_for")] + [(f"ffa_{b}", f"ff_{b}") for b in BUCKETS]
            problems += [f"{game_id} {mine['team']} ({column} {_show(mine[column])}, {source} of {theirs['team']} is "
                         f"{_show(theirs[source])})"
                         for column, source in pairs if mine[column] != theirs[source]]
    return problems, f"{compared} games: points allowed equal the opponent's points"


def _expected_team_game(game: Game, team: str) -> dict[str, str]:
    """The schedule's part of a team_games row."""
    at_home = team == game.home
    own, other = (game.home_score, game.away_score) if at_home else (game.away_score, game.home_score)
    return {
        "season": str(game.season), "week": str(game.week), "game_type": game.game_type,
        "season_type": game.season_type, "game_date": game.date,
        "opponent": game.away if at_home else game.home,
        "venue": "Neutral" if game.location == "Neutral" else "Home" if at_home else "Away",
        "points_for": "" if own is None else str(own), "points_against": "" if other is None else str(other),
    }


def _expected_result(points_for: str, points_against: str) -> str:
    own, other = _decimal(points_for), _decimal(points_against)
    if own is None or other is None:
        return ""
    return "W" if own > other else "L" if own < other else "T"


def _check_keys(inputs: _Inputs) -> Finding:
    table = inputs.table("team_games")
    problems = [f"{game_id} {team} (more than one row)"
                for game_id, team in _duplicates((r["game_id"], r["team"]) for r in table)]
    rows_of = Counter(r["game_id"] for r in table)
    problems += [f"{game_id} ({n} row(s), expected 2)" for game_id, n in rows_of.items() if n != 2]

    published: list[Game] = []
    for game_id in rows_of:
        game = inputs.games_by_id.get(game_id)
        if game is None:
            problems.append(f"{game_id} (not in the schedule)")
            continue
        published.append(game)
        if game.location not in ("Home", "Neutral"):
            problems.append(f"{game_id} (location {_show(game.location)} is neither Home nor Neutral)")
        if not game.date:
            problems.append(f"{game_id} (date {_show(game.raw_date)} is not valid)")

    numbers: dict[tuple[str, str], tuple[int, int]] = {}    # (game_id, team) -> (team_game_no, season_game_no)
    overall, in_season = Counter(), Counter()
    for game in sorted(published, key=lambda g: g.order):
        for team in {game.away, game.home}:
            overall[team] += 1
            in_season[team, game.season] += 1
            numbers[game.game_id, team] = (overall[team], in_season[team, game.season])

    for r in table:
        label = f"{r['game_id']} {r['team']}"
        if (r["points_for"] == "") != (r["points_against"] == ""):
            problems.append(f"{label} (only one of the two scores is present)")
        if r["result"] != _expected_result(r["points_for"], r["points_against"]):
            problems.append(f"{label} (result {_show(r['result'])} does not agree with the scores)")
        blank = [c for c in (f"{side}_{b}" for side in ("ff", "ffa") for b in BUCKETS) if not r[c].strip()]
        problems += [f"{label} ({column} is blank)" for column in blank]
        game = inputs.games_by_id.get(r["game_id"])
        if game is None:
            continue
        if r["team"] not in (game.away, game.home):
            problems.append(f"{label} (the schedule has {game.away} and {game.home})")
            continue
        expected = _expected_team_game(game, r["team"])
        expected["team_game_no"], expected["season_game_no"] = map(str, numbers[game.game_id, r["team"]])
        problems += [_differs(f"{label} {column}", r[column], value)
                     for column, value in expected.items() if r[column] != value]

    text = (f"{len(rows_of)} games with two rows each, as in the schedule; games of {len(overall)} teams numbered "
            "in order")
    unscored = sum(not game.final for game in published)
    return problems, text + (f"; {unscored} without a final score yet" if unscored else "")


def _check_join(inputs: _Inputs) -> Finding:
    games_of = defaultdict(list)
    for game in inputs.schedule:
        for team in {game.away, game.home}:
            games_of[game.team_key(team)].append(game)
    problems = []
    for row in inputs.player_rows:
        label = f"{row.season} week {row.week} {row.team} {row.player_id}"
        games = games_of.get(row.team_key, [])
        if len(games) != 1:
            problems.append(f"{label} ({len(games) or 'no'} scheduled games)")
            continue
        game = games[0]
        opponent = game.away if row.team == game.home else game.home
        if row.opponent != opponent:
            problems.append(_differs(f"{label} opponent", row.opponent, opponent))
        if row.season_type != game.season_type:
            problems.append(_differs(f"{label} season type", row.season_type, game.season_type))
    return problems, (f"{len(inputs.player_rows)} in-scope player rows, each in one scheduled game with the same "
                      "opponent")


def _check_rows(inputs: _Inputs) -> Finding:
    table = inputs.table("team_games")
    have = Counter(r["season"] for r in table)
    want: Counter = Counter()
    for r in _read_rows(inputs.context.stage, "seasons.csv"):
        want[r["season"]] += int(r["dst_rows"])
    problems = [f"{season} ({have[season]} team-games, {want[season]} team defense rows)"
                for season in sorted(set(have) | set(want)) if have[season] != want[season]]

    defense, players = set(), set()                         # (season, week, team) with such a row
    for row in inputs.player_rows:
        (defense if row.bucket == "dst" else players).add(row.team_key)
    published = {r["game_id"] for r in table}
    window = set(inputs.context.seasons)
    for game in inputs.schedule:
        if game.season not in window:
            continue
        keys = [game.team_key(game.away), game.team_key(game.home)]
        loaded = sum(key in defense and key in players for key in keys)
        started = any(key in defense or key in players for key in keys)
        if loaded < 2 if game.game_id in published else started:
            problems.append(f"{game.game_id} ({loaded} of 2 teams loaded)")
    return problems, f"{len(table)} team-games, one per team defense row; no half-loaded game"


def _check_averages(inputs: _Inputs) -> Finding:
    decimals = inputs.context.decimals
    columns = [(side, b) for b in BUCKETS for side in ("ff", "ffa")]
    games: Counter = Counter()                              # (season, team), LEAGUE included
    sums: dict[tuple[str, str], dict] = defaultdict(lambda: defaultdict(Decimal))
    for r in inputs.table("team_games"):
        if r["season_type"] != "REG":
            continue
        for key in ((r["season"], r["team"]), (r["season"], "LEAGUE")):
            games[key] += 1
            for side, b in columns:
                sums[key][side, b] += _decimal(r[f"{side}_{b}"]) or 0
    averages = {key: {c: _round(sums[key][c] / games[key], decimals) for c in columns} for key in games}
    season_teams = defaultdict(list)
    for season, team in games:
        if team != "LEAGUE":
            season_teams[season].append(team)

    table = inputs.table("team_season")
    found = [(r["season"], r["team"]) for r in table]
    present = set(found)
    problems = [f"{season} {team} (more than one row)" for season, team in _duplicates(found)]
    problems += [f"{season} {team} (no row)" for season, team in games if (season, team) not in present]
    for r in table:
        key = season, team = r["season"], r["team"]
        if key not in games:
            problems.append(f"{season} {team} (no regular-season games)")
            continue
        if r["games"] != str(games[key]):
            problems.append(_differs(f"{season} {team} games", r["games"], games[key]))
        for side, b in columns:
            label = f"{season} {b.upper()}{' allowed' if side == 'ffa' else ''} {team}"
            average = averages[key][side, b]
            if _decimal(r[f"{side}_{b}_avg"]) != average:
                problems.append(_differs(f"{label} average", r[f"{side}_{b}_avg"], average))
            rank = "" if team == "LEAGUE" else str(1 + sum(averages[season, other][side, b] > average
                                                           for other in season_teams[season]))
            if r[f"{side}_{b}_rank"] != rank:
                problems.append(_differs(f"{label} rank", r[f"{side}_{b}_rank"], rank))
    leagues = sum(team == "LEAGUE" for _, team in games)
    return problems, f"{len(games) - leagues} team-seasons and {leagues} league rows recomputed from the games"


def _expected_top(inputs: _Inputs) -> list[dict]:
    """The top scorers of every team, opponent and position, in published order."""
    groups: dict[tuple, dict[str, list[PlayerRow]]] = defaultdict(lambda: defaultdict(list))
    for row in inputs.counted_rows:
        if row.bucket != "dst":
            opponent = inputs.opponent_of[row.team_key]
            groups[row.team, opponent, row.bucket.upper()][row.player_id].append(row)
    decimals = inputs.context.decimals
    expected = []
    for (team, opponent, position), players in sorted(groups.items()):
        totals = {player_id: sum(r.points for r in rows) for player_id, rows in players.items()}
        best = sorted(totals, key=lambda player_id: (-totals[player_id], player_id))[:TOP_N]
        for rank, player_id in enumerate(best, start=1):
            rows = players[player_id]
            expected.append({
                "team": team, "opponent": opponent, "position_group": position, "rank": str(rank),
                "player_id": player_id,
                "player_display_name": max(rows, key=lambda r: (int(r.season), int(r.week))).name,
                "games": str(len(rows)), "ff_sum": _round(totals[player_id], decimals),
                "ff_avg": _round(totals[player_id] / len(rows), decimals),
            })
    return expected


def _check_top(inputs: _Inputs) -> Finding:
    key_columns = ("team", "opponent", "position_group", "rank")
    table = inputs.table("top_players_vs_opp")
    expected = {tuple(r[c] for c in key_columns): r for r in _expected_top(inputs)}
    meetings = Counter((r["team"], r["opponent"]) for r in inputs.table("team_games"))
    found = [tuple(r[c] for c in key_columns) for r in table]
    problems = [f"{' '.join(key)} (more than one row)" for key in _duplicates(found)]
    problems += [f"{' '.join(key)} (no row)" for key in expected.keys() - set(found)]
    for key, r in zip(found, table):
        label = " ".join(key)
        if r["key"] != "|".join(key):
            problems.append(_differs(f"{label} key", r["key"], "|".join(key)))
        played = _decimal(r["games"])
        if played is not None and played > meetings[key[0], key[1]]:
            problems.append(f"{label} (games {_show(r['games'])}, the teams met {meetings[key[0], key[1]]} times)")
        if r["position_group"] not in PLAYER_POSITIONS:
            problems.append(f"{label} (unknown position)")
        want = expected.get(key)
        if want is None:
            problems.append(f"{label} (row not expected)")
            continue
        problems += [_differs(f"{label} {column}", r[column], want[column])
                     for column in ("player_id", "player_display_name", "games") if r[column] != want[column]]
        problems += [_differs(f"{label} {column}", r[column], want[column])
                     for column in ("ff_sum", "ff_avg") if _decimal(r[column]) != want[column]]
    if len(found) == len(expected) and set(found) == set(expected):
        misplaced = next((key for key, want in zip(found, expected) if key != want), None)
        if misplaced:
            problems.append(f"{' '.join(misplaced)} (out of order)")
    return problems, f"{len(table)} rows recomputed from the player rows"


class _OpenGames(NamedTuple):
    listed: list[Game]          # the games upcoming.csv must hold
    unknown: list[Game]         # unscored regular-season games, not stale, with a code that is not a franchise


def _open_games(schedule: list[Game]) -> _OpenGames:
    """The open week and the next one, from the schedule alone."""
    finals = [g for g in schedule if g.final]
    anchor_week = max(((g.season, g.week) for g in finals), default=None)
    anchor_date = max((g.date for g in finals if (g.season, g.week) == anchor_week), default="")

    def stale(g: Game) -> bool:
        return anchor_week is not None and (g.season, g.week) < anchor_week and (not g.date or g.date < anchor_date)

    waiting = [g for g in schedule if not g.final and not stale(g)]
    candidates = [g for g in waiting if {g.away, g.home} <= FRANCHISES and g.away != g.home]
    weeks = sorted({(g.season, g.week) for g in candidates})[:2]
    return _OpenGames([g for g in candidates if (g.season, g.week) in weeks],
                      [g for g in waiting if g.game_type == "REG" and not {g.away, g.home} <= FRANCHISES])


def _plain_label(game: Game) -> str:
    if game.location == "Neutral":
        return f"{game.away} v {game.home} (neutral)"
    return f"{game.away} at {game.home}"


def _check_upcoming(inputs: _Inputs) -> Finding:
    table = inputs.table("upcoming")
    ids = [r["game_id"] for r in table]
    problems = [f"{game_id} (listed more than once)" for game_id in _duplicates(ids)]
    problems += [f"label {_show(label)} (used more than once)" for label in _duplicates(r["label"] for r in table)]
    weeks = {(r["season"], r["week"]) for r in table}
    if len(weeks) > 2:
        problems.append(f"{len(weeks)} different weeks, expected at most 2")

    label_uses = Counter(_plain_label(inputs.games_by_id[i]) for i in ids if i in inputs.games_by_id)
    for r in table:
        game_id = r["game_id"]
        problems += [f"{game_id} (unknown team {_show(r[side])})" for side in ("away", "home")
                     if r[side] not in FRANCHISES]
        if r["away"] == r["home"]:
            problems.append(f"{game_id} (a team cannot play itself)")
        game = inputs.games_by_id.get(game_id)
        if game is None:
            problems.append(f"{game_id} (not in the schedule)")
            continue
        if game.final:
            problems.append(f"{game_id} (has a final score)")
        if game.raw_date and not game.date:
            problems.append(f"{game_id} (date {_show(game.raw_date)} is not valid)")
        label = _plain_label(game)
        expected = {
            "season": str(game.season), "week": str(game.week), "season_type": game.season_type,
            "game_type": game.game_type, "game_date": game.date, "game_time": game.time,
            "away": game.away, "home": game.home, "neutral": "1" if game.location == "Neutral" else "0",
            "label": f"{label} (week {game.week})" if label_uses[label] > 1 else label,
        }
        problems += [_differs(f"{game_id} {column}", r[column], value)
                     for column, value in expected.items() if r[column] != value]

    order = [(not r["game_date"], r["game_date"], not r["game_time"], r["game_time"], r["game_id"]) for r in table]
    misplaced = next((r["game_id"] for r, before, own in zip(table[1:], order, order[1:]) if own < before), None)
    if misplaced:
        problems.append(f"{misplaced} (out of order)")

    listed, unknown = _open_games(inputs.schedule)
    wanted = {g.game_id for g in listed}
    problems += [f"{game_id} (missing from the list)" for game_id in wanted - set(ids)]
    problems += [f"{game_id} (not an open game of the open or the next week)" for game_id in set(ids) - wanted]
    problems += [f"{g.game_id} (unknown team {_show(code)})" for g in unknown
                 for code in (g.away, g.home) if code not in FRANCHISES]
    return problems, f"{len(table)} games"


CHECKS: dict[str, Callable[[_Inputs], Finding]] = {
    "TG-SUM": _check_sums, "TG-MIRROR": _check_mirror, "TG-KEY": _check_keys, "TG-JOIN": _check_join,
    "TG-ROWS": _check_rows, "TS-AVG": _check_averages, "PV-TOP": _check_top, "UP-KEY": _check_upcoming,
}
WITHOUT_LEAGUE = ("UP-KEY",)                                # checks that need no league points


# ---- running the checks ----------------------------------------------------------------------

def _problem_text(problems: list[str]) -> str:
    items = sorted({_one_line(p) for p in problems})
    more = f" (+{len(items) - SHOWN_PROBLEMS} more)" if len(items) > SHOWN_PROBLEMS else ""
    shown = "; ".join(_cut(item, ITEM_LENGTH) for item in items[:SHOWN_PROBLEMS])
    return f"{len(items)} problem(s): {shown}{more}"


def evaluate(context: MatchupContext) -> list[GateResult]:
    """Run the eight checks on the staged files. An error inside a check becomes a FAIL of that check."""
    inputs = _Inputs(context)
    results = []
    for gate_id, name, severity in MATCHUP_GATE_TABLE:
        if not context.league_active and gate_id not in WITHOUT_LEAGUE:
            results.append(GateResult(gate_id, name, severity, "WARN", NOT_APPLICABLE))
            continue
        try:
            problems, passed = CHECKS[gate_id](inputs)
            if problems:
                result, detail = "FAIL" if severity == "blocking" else "WARN", _problem_text(problems)
            else:
                result, detail = "PASS", _one_line(passed)
        except Exception as exc:                            # the class only: a message can hold a path
            traceback.print_exc(file=sys.stderr)
            result, detail = "FAIL", _could_not_run(exc)
        results.append(GateResult(gate_id, name, severity, result, detail))
    return results


def _could_not_run(exc: Exception) -> str:
    return f"could not run this check: {type(exc).__name__}"


def _all_failed(detail: str) -> list[GateResult]:
    return [GateResult(gate_id, name, severity, "FAIL", _one_line(detail))
            for gate_id, name, severity in MATCHUP_GATE_TABLE]


def not_run(exc: Exception) -> list[GateResult]:
    """Eight FAIL results for an error in ``evaluate`` itself; the tables were built."""
    return _all_failed(_could_not_run(exc))


def not_built(reason: str, state: str) -> list[GateResult]:
    """Eight FAIL results for tables that could not be built. ``state``: kept, emptied or none."""
    return _all_failed(f"not checked: the matchup tables could not be built ({reason}); {NOT_BUILT[state]}")


def write(stage: Stage, results: list[GateResult]) -> None:
    """checks/matchup_gates.csv in the staging folder."""
    stage.write_table(MATCHUP_GATES_FILE, MATCHUP_GATES_HEADER,
                      [[r.gate_id, r.gate, r.severity, r.result, r.detail] for r in results])
