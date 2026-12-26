"""The tables of the one workbook, calculated in Python: a copy of the Power Query text in ``pq/one/``.

Excel calculates these tables itself on Data > Refresh All. This copy has two uses: the workbook ships filled with the same
values, and the tests compare it with the published points and with ``04-data/matchup/``. **A change in a query needs the
same change here**, step by step; the function names are the names of the queries.

Standard library only; no clock and no network.
"""

from __future__ import annotations

import csv
import gzip
import io
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Callable, NamedTuple

from .scoring import round_half_away

TEXT, WHOLE, NUMBER, DATE = "text", "whole", "number", "date"

TOTALS = ["passing_yards", "passing_tds", "passing_interceptions", "completions", "attempts", "rushing_yards", "rushing_tds",
          "carries", "receptions", "targets", "receiving_yards", "receiving_tds", "fumbles_lost_total", "fg_made", "fg_missed",
          "pat_made", "pat_missed", "dst_sacks", "dst_interceptions", "dst_fumble_recoveries"]
MEASURES = ["fantasy_points", "passing_yards", "passing_tds", "passing_interceptions", "completions", "attempts",
            "rushing_yards", "rushing_tds", "carries", "receptions", "targets", "receiving_yards", "receiving_tds", "fg_made",
            "pat_made"]
UNKNOWN = -1                                         # points or yards allowed that are not known yet, in the file
OFFENSE = ("QB", "RB", "WR", "TE", "K")
BUCKETS = ("qb", "rb", "wr", "te", "k", "off", "dst")
SETTINGS: list[tuple[str, Callable[[str, int], bool]]] = [         # (name, does a game count: player's venue, games ago)
    ("all", lambda venue, ago: True),
    ("home", lambda venue, ago: venue == "Away"),
    ("away", lambda venue, ago: venue == "Home"),
    ("last 5", lambda venue, ago: ago <= 5),
    ("last 3", lambda venue, ago: ago <= 3),
]

COLUMNS: dict[str, list[str]] = {
    "PlayerGames": ["season", "week", "season_type", "player_id", "player", "position", "team", "opponent", "venue",
                    "fantasy_points", "published_points", *TOTALS, "dst_points_allowed", "dst_yards_allowed", "rules_id",
                    "games_ago", "built_utc"],
    "PlayerSeasons": ["season", "position", "rank_at_position", "players_at_position", "player_id", "player", "team", "games",
                      "fantasy_points", "fantasy_points_avg", "best_game", *TOTALS, "rules_id", "built_utc"],
    "TeamGames": ["season", "week", "season_type", "game_type", "gameday", "team", "opponent", "venue", "games_ago",
                  "fp_games_ago", "points_for", "points_against", "margin", "result", "spread", "margin_v_spread", "beat_spread", "total_line",
                  "total_points", "over_under", "rest_days", "roof", *("fp_" + b for b in BUCKETS),
                  *("fpa_" + b for b in BUCKETS), "rules_id", "built_utc", "games_built_no"],
    "DefenseRanks": ["key", "season", "setting", "defense", "position", "games",
                     *(name for m in MEASURES for name in (m, m + "_league", m + "_rank")), "rules_id", "built_utc"],
    "Upcoming": ["week_no", "game", "kickoff", "season", "week", "season_type", "game_type", "gameday", "gametime", "away",
                 "home", "neutral", "away_spread", "home_spread", "total_line", "away_rest", "home_rest", "roof", "built_utc"],
    "About": ["data_season", "data_week", "last_gameday", "built_utc", "player_rows", "game_rows", "player_built_no",
              "games_built_no"],
}
_TEXT = {"season_type", "game_type", "player_id", "player", "position", "team", "opponent", "venue", "result", "beat_spread",
         "over_under", "roof", "key", "setting", "defense", "game", "kickoff", "gametime", "away", "home", "built_utc",
         "rules_id", "built_no", "player_built_no", "games_built_no"}
_WHOLE = {"season", "week", "games", "games_ago", "fp_games_ago", "rank_at_position", "players_at_position", "points_for",
          "points_against", "margin", "total_points", "rest_days", "week_no", "neutral", "away_score", "home_score", "away_rest", "home_rest", "data_season",
          "data_week", "player_rows", "game_rows", "last_day_no"}


def kind(column: str) -> str:
    if column in _TEXT:
        return TEXT
    if column in ("gameday", "last_gameday"):
        return DATE
    return WHOLE if column in _WHOLE or column.endswith("_rank") else NUMBER


class Rule(NamedTuple):
    """One rule in use, as ``My_Rules`` gives it. ``low`` and ``high`` are both None for a rule that counts per unit."""

    statistic: str
    low: float | None
    high: float | None
    counts_for: str                                  # ALL, K or DST
    check_no: int
    points: float


class Files(NamedTuple):
    """The three data files, typed."""

    names: list[str]                                 # header of player_games
    games: list[list]                                # its rows
    schedule: list[dict]
    about: dict


class DataError(Exception):
    """A data file cannot be used."""


def _cell(text: str, how: str):
    if text == "":
        return None
    if how == TEXT:
        return text
    if how == DATE:
        return date.fromisoformat(text)
    return int(text) if how == WHOLE else float(text)


def read_files(folder: Path) -> Files:
    """The staging queries ``Games_Raw``, ``Schedule_Raw`` and ``About_Raw``."""
    with gzip.open(folder / "player_games.csv.gz") as f:
        rows = csv.reader(io.TextIOWrapper(f, encoding="utf-8", newline=""))
        names = next(rows)
        how = [kind(n) for n in names]
        games = [[_cell(v, h) for v, h in zip(row, how, strict=True)] for row in rows]
    if any(v is None for row in games for v in row):
        raise DataError("player_games.csv.gz has an empty cell")
    tables = []
    for name in ("games.csv", "about.csv"):
        with open(folder / name, encoding="utf-8", newline="") as f:
            tables.append([{k: _cell(v, kind(k)) for k, v in row.items()}
                           for row in csv.DictReader(f)])
    schedule, about = tables
    if len(about) != 1:
        raise DataError("about.csv must have one row")
    return Files(names, games, schedule, about[0])


CHECK_WEIGHTS: list[Callable[[int], int]] = [
    lambda n: 1, lambda n: n, lambda n: n ** 2, lambda n: n ** 3, lambda n: (n + 64) ** 5 % 99_991]


def rules_id(rules: list[Rule]) -> str:
    """The check numbers that tie the scored tables to the rules. The tab My Scoring has them as a formula.

    Four sums of the points, with the weights 1, n, n**2 and n**3. Suppose two sets of rules that differ in one to four rules gave
    the same four sums: then the differences would solve a Vandermonde system with different n, whose only solution is zero. So
    they cannot, whatever the steps of the points are (down to a millionth, where the points are rounded). The fifth sum has
    irregular weights, so that a coincidence is also very unlikely when more rules differ.
    """
    return "|".join(str(sum(int(round_half_away(r.points * 1_000_000, 0)) * weight(r.check_no) for r in rules)) for weight in CHECK_WEIGHTS)


def games_scored(files: Files, rules: list[Rule]) -> list[dict]:
    names = files.names
    allowed = [i for i, n in enumerate(names) if n.endswith("_allowed") or "_allowed_" in n]
    used = [r for r in rules if r.points != 0]
    unknown = [r.statistic for r in used if r.statistic not in names]
    if unknown:
        raise DataError(f"player_games.csv.gz has no column {unknown[0]!r}")
    at = {n: i for i, n in enumerate(names)}
    plans = {}
    for group in ("K", "DST", "OTHER"):
        mine = [r for r in used if r.counts_for in ("ALL", group)]
        plans[group] = ([(at[r.statistic], r.points) for r in mine if r.low is None and r.high is None],
                        [(at[r.statistic], r.low, r.high, r.points) for r in mine if r.low is not None or r.high is not None])
    number = rules_id(used)
    out = []
    for values in files.games:
        if any(values[i] == UNKNOWN for i in allowed):                 # not known yet: blank, and no rule counts a blank
            values = [None if i in allowed and v == UNKNOWN else v for i, v in enumerate(values)]
        position = values[at["position"]]
        units, steps = plans[position if position in ("K", "DST") else "OTHER"]
        total = 0.0
        for i, points in units:
            if values[i] is not None:
                total += values[i] * points
        extra = 0.0
        for i, low, high, points in steps:
            if values[i] is not None and (low is None or values[i] >= low) and (high is None or values[i] <= high):
                extra += points
        row = dict(zip(names, values))
        row["fantasy_points"] = round_half_away(total + extra, 2)
        row["position"] = "RB" if position == "FB" else position
        row["rules_id"], row["built_utc"] = number, row["built_no"]
        out.append(row)
    return out


def _listed(table: str, rows: list[dict]) -> list[list]:
    columns = COLUMNS[table]
    return [[row[c] for c in columns] for row in rows]


def player_games(scored: list[dict]) -> list[list]:
    rows = sorted(scored, key=lambda r: (r["player_id"], -r["season"], -r["week"]))
    last, ago = None, 0
    for r in rows:
        ago = ago + 1 if r["player_id"] == last else 1
        last = r["player_id"]
        r["games_ago"] = ago
    return _listed("PlayerGames", rows)


def player_seasons(scored: list[dict]) -> list[list]:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in scored:
        if r["season_type"] == "REG":
            groups[r["season"], r["player_id"]].append(r)
    rows = []
    for (season, player_id), games in groups.items():
        total = round_half_away(sum(g["fantasy_points"] for g in games), 2)
        rows.append({"season": season, "player_id": player_id, "player": games[0]["player"], "position": games[0]["position"],
                     "team": max(games, key=lambda g: g["week"])["team"], "games": len(games), "fantasy_points": total,
                     "fantasy_points_avg": round_half_away(total / len(games), 4),
                     "best_game": max(g["fantasy_points"] for g in games), "rules_id": games[0]["rules_id"], "built_utc": games[0]["built_utc"],
                     **{t: sum(g[t] for g in games) for t in TOTALS}})
    positions: dict[tuple, list[float]] = defaultdict(list)
    for r in rows:
        positions[r["season"], r["position"]].append(r["fantasy_points"])
    for best in positions.values():
        best.sort(reverse=True)
    for r in rows:
        best = positions[r["season"], r["position"]]
        r["rank_at_position"], r["players_at_position"] = best.index(r["fantasy_points"]) + 1, len(best)
    rows.sort(key=lambda r: (-r["season"], r["position"], r["rank_at_position"], r["player_id"]))
    return _listed("PlayerSeasons", rows)


def last_day(game: dict) -> date:
    """The date of the last game with player statistics. Every row of the schedule file has it, as 20261221."""
    n = game["last_day_no"]
    return date(n // 10_000, n // 100 % 100, n % 100)


def team_games(scored: list[dict], schedule: list[dict]) -> list[list]:
    found: dict[tuple, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    number = built = None
    for r in scored:
        found[r["season"], r["week"], r["team"]][r["position"]] += r["fantasy_points"]
        number, built = r["rules_id"], r["built_utc"]
    points = {}
    for side, by in found.items():
        if "DST" in by and any(p in by for p in OFFENSE):
            row = {p.lower(): round_half_away(by[p], 2) if p in by else 0 for p in (*OFFENSE, "DST")}
            row["off"] = round_half_away(sum(row[p.lower()] for p in OFFENSE), 2)
            points[side] = row
    rows = []
    for g in schedule:
        for own, other, venue in (("away", "home", "Away"), ("home", "away", "Home")):
            mine = points.get((g["season"], g["week"], g[own]))
            theirs = points.get((g["season"], g["week"], g[other]))
            scored_, allowed, spread, line = g[own + "_score"], g[other + "_score"], g[own + "_spread"], g["total_line"]
            has_points = mine is not None and theirs is not None
            known = scored_ is not None and allowed is not None
            if not known and not has_points and (g["gameday"] is None or g["gameday"] > last_day(g)):
                continue                                               # a coming game: it is in Upcoming
            margin = scored_ - allowed if known else None
            total = scored_ + allowed if known else None
            against = margin + spread if known and spread is not None else None
            rows.append({
                **{c: g[c] for c in ("season", "week", "season_type", "game_type", "gameday", "total_line", "roof")},
                "team": g[own], "opponent": g[other], "venue": "Neutral" if g["neutral"] == 1 else venue,
                "points_for": scored_, "points_against": allowed, "margin": margin,
                "result": None if margin is None else "W" if margin > 0 else "L" if margin < 0 else "T",
                "spread": spread, "margin_v_spread": against,
                "beat_spread": None if against is None else "yes" if against > 0 else "no" if against < 0 else "push",
                "total_points": total,
                "over_under": None if total is None or line is None else "over" if total > line else "under" if total < line else "push",
                "rest_days": g[own + "_rest"], "rules_id": number, "built_utc": built, "games_built_no": g["built_no"],
                **{"fp_" + b: mine[b] if has_points else None for b in BUCKETS},
                **{"fpa_" + b: theirs[b] if has_points else None for b in BUCKETS}})
    rows.sort(key=lambda r: (r["team"], -r["season"], -r["week"]))
    last, ago, fantasy = None, 0, 0
    for r in rows:
        if r["team"] != last:
            last, ago, fantasy = r["team"], 0, 0
        ago += 1
        fantasy += r["fp_dst"] is not None
        r["games_ago"], r["fp_games_ago"] = ago, fantasy if r["fp_dst"] is not None else None
    return _listed("TeamGames", rows)


def defense_ranks(scored: list[dict]) -> list[list]:
    recent = [r for r in scored if r["season"] >= r["data_season"] - 1 and r["season_type"] == "REG"]
    if not recent:
        return []
    loaded = {(r["season"], r["week"], r["team"]) for r in recent if r["position"] == "DST"}
    recent = [r for r in recent if {(r["season"], r["week"], r["team"]), (r["season"], r["week"], r["opponent"])} <= loaded]
    number = recent[0]["rules_id"]
    games: dict[tuple, dict[int, str]] = defaultdict(dict)          # (season, defense): week: the player's venue
    sums: dict[tuple, list[float]] = {}                             # (season, defense, week, position)
    for r in recent:
        games[r["season"], r["opponent"]][r["week"]] = r["venue"]
        for position in ("DST", "ALL") if r["position"] == "DST" else (r["position"], "OFF", "ALL"):
            have = sums.setdefault((r["season"], r["opponent"], r["week"], position), [0.0] * len(MEASURES))
            for i, m in enumerate(MEASURES):
                have[i] += r[m]
    rows = []
    seasons = sorted({s for s, _ in games}, reverse=True)
    for season in seasons:
        for setting, counts in sorted(SETTINGS, key=lambda s: s[0]):
            weeks = {}
            for (s, defense), by_week in games.items():
                if s == season:
                    chosen = [w for ago, w in enumerate(sorted(by_week, reverse=True), 1) if counts(by_week[w], ago)]
                    if chosen:
                        weeks[defense] = chosen
            for position in sorted((*OFFENSE, "OFF", "DST", "ALL")):
                total = {d: [sum(col) for col in zip(*(sums.get((season, d, w, position), [0.0] * len(MEASURES)) for w in ws))]
                         for d, ws in weeks.items()}
                average = {d: [round_half_away(t / len(weeks[d]), 4) for t in ts] for d, ts in total.items()}
                n = sum(len(ws) for ws in weeks.values())
                league = [round_half_away(sum(ts[i] for ts in total.values()) / n, 4) for i in range(len(MEASURES))] if n else []
                block = []
                for d in weeks:
                    row = {"key": f"{season}|{setting}|{d}|{position}", "season": season, "setting": setting, "defense": d,
                           "position": position, "games": len(weeks[d]), "rules_id": number, "built_utc": recent[0]["built_utc"]}
                    for i, m in enumerate(MEASURES):
                        row[m], row[m + "_league"] = average[d][i], league[i]
                        row[m + "_rank"] = 1 + sum(average[o][i] > average[d][i] for o in weeks)
                    block.append(row)
                rows += sorted(block, key=lambda r: (r["fantasy_points_rank"], r["defense"]))
    return _listed("DefenseRanks", rows)


_DAYS = "Mon Tue Wed Thu Fri Sat Sun".split()
_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def day_text(d: date | None) -> str:
    return "date not set" if d is None else f"{_DAYS[d.weekday()]} {_MONTHS[d.month - 1]} {d.day}"


def upcoming(schedule: list[dict]) -> list[list]:
    rows = [dict(g) for g in schedule if (g["away_score"] is None or g["home_score"] is None)
            and (g["gameday"] is None or g["gameday"] > last_day(g))]
    weeks = sorted({(g["season"], g["week"]) for g in rows})
    for g in rows:
        g["built_utc"] = g["built_no"]
        g["week_no"] = weeks.index((g["season"], g["week"])) + 1
        teams = f"{g['away']} v {g['home']} (neutral)" if g["neutral"] == 1 else f"{g['away']} at {g['home']}"
        g["game"] = f"{teams} · {day_text(g['gameday'])}"
        clock = ""
        if g["gametime"] is not None:
            hour, minute = g["gametime"].split(":", 1)
            clock = f", {(int(hour) + 11) % 12 + 1}:{minute} {'am' if int(hour) < 12 else 'pm'}"
        g["kickoff"] = day_text(g["gameday"]) + clock
    rows.sort(key=lambda g: (g["week_no"], g["gameday"] or date.min, g["gametime"] or "", g["away"]))
    return _listed("Upcoming", rows)


def build(files: Files, rules: list[Rule]) -> dict[str, list[list]]:
    """Every loaded table: its rows in the order of ``COLUMNS``."""
    scored = games_scored(files, rules)
    return {
        "PlayerGames": player_games(scored),
        "PlayerSeasons": player_seasons(scored),
        "TeamGames": team_games(scored, files.schedule),
        "DefenseRanks": defense_ranks(scored),
        "Upcoming": upcoming(files.schedule),
        "About": _listed("About", [files.about]),
    }
