"""The settings the sheets are tested with, and small helpers to look numbers up in the published files."""

from __future__ import annotations

import random
from datetime import date, datetime
from itertools import permutations

import pytest

import fill
import games
from nbaworkbook.queries import OWN
from nbaworkbook.sheets.stats import TEAM_STATS

SCORING = next(c for c in fill.read(fill.PIPELINE / "config" / "fantasy_scoring.csv")[0] if c not in ("stat", "meaning"))
FANTASY = f"fp_{SCORING}_pg"
T = fill.tables()
NOW = next(s["season"] for s in T["Seasons"] if s["is_current"])
SEASONS = {s["season"]: s["season_label"] for s in T["Seasons"]}
TEAM_IDS = {t["team_name"]: t["team_id"] for t in T["Teams"]}
ABBR = {t["team_id"]: t["team"] for t in T["Teams"]}
PLAYER_IDS = {p["player"]: p["player_id"] for p in T["Players"]}
GREEN, RED = "BCE4C6", "F8C9C2"
EDGE_KEYS = """net_rtg reb_pg off_rtg efg_pct tov_rate oreb_rate paint_pts_pg def_rtg opp_efg_pct opp_fg3m_pg opp_tov_rate
    opp_paint_pts_pg pace fastbreak_pts_pg fg3m_pg fg3a_pg ft_rate""".split()          # the lines of the first view of Matchup


def one(table, **where):
    found = [r for r in T[table] if all(r[k] == v for k, v in where.items())]
    assert len(found) < 2, (table, where)
    return found[0] if found else {}


def rank(rows, key, value, high=True):
    return 1 + sum((r[key] > value) if high else (r[key] < value) for r in rows if r["team"] != "LEAGUE" and r[key] is not None)


def clock(time: str | None) -> str:
    return f"{datetime.strptime(time, '%H:%M'):%I:%M %p}".lstrip("0").lower() if time else "not set"


def same(cell, wanted, where=""):
    got = cell.value if cell.value != "" else None
    if isinstance(wanted, (int, float)):
        assert got == pytest.approx(wanted, abs=1e-9), (cell.parent.title, cell.coordinate, where)
    else:
        assert got == (wanted or None), (cell.parent.title, cell.coordinate, where)


def row_of(ws, text, after=1, col=2):
    return next(r for r in range(after, ws.max_row + 1) if str(ws.cell(r, col).value or "").startswith(text))


def rank_mark(value, swapped=False):
    """The fill of a rank among 30 teams: the first 5 are good, the last 5 bad."""
    good = value is not None and (value >= 26 if swapped else value <= 5)
    bad = value is not None and (value <= 5 if swapped else value >= 26)
    return GREEN if good else RED if bad else None


def _player(condition):
    return next(r["player"] for r in T["PlayerSeasons"] if r["is_total"] == 1 and condition(r))


TRADED = _player(lambda r: r["team"] == "TOT")           # of the newest season that has one
_active = {r["player_id"] for r in T["PlayerForm"]}
RETIRED = _player(lambda r: r["player_id"] not in _active and r["season_type"] == "POST" and r["games"] > 5)
CENTER = _player(lambda r: r["season"] == NOW and r["position"] == "C" and r["min_pg"] > 25
                 and sum(s["player_id"] == r["player_id"] and s["season_type"] == "REG" and s["is_total"] == 1 for s in T["PlayerSeasons"]) > 4)
_last_team = {r["player_id"]: r["team_id"] for r in T["PlayerForm"]}
MOVED = next((p["player"] for p in T["FantasyPlayers"] if p["team_id"] and _last_team.get(p["player_id"], p["team_id"]) != p["team_id"]), "LeBron James")
# Two teams that are each far ahead in something, so that the longest bars show on both sides
_now = [r for r in T["TeamSeasons"] if r["season"] == NOW and r["season_type"] == "REG" and r["team"] != "LEAGUE"]
_places = {r["team_id"]: [rank(_now, key, r[key], direction > 0) for _, key, direction, judged in TEAM_STATS if judged and key in EDGE_KEYS] for r in _now}


def _reach(pair) -> int:
    gaps = [h - a for a, h in zip(*(_places.get(TEAM_IDS[name], [0]) for name in pair))]
    return min(max(gaps), -min(gaps))


FAR_APART = max(permutations(TEAM_IDS, 2), key=_reach)

FEW = _player(lambda r: r["season"] == NOW and one("PlayerForm", player_id=r["player_id"], split="SEASON")["games"] in (2, 3, 4))


def typed_points(points: dict) -> dict:
    """The yellow cells of the points on the Fantasy sheet."""
    return {f"Fantasy!C{36 + fill.STATS.index(s)}": "" if v is None else v for s, v in points.items()}


def fantasy(picks: dict) -> str:
    """The column of the scoring that counts."""
    return f"fp_{OWN}_pg" if picks.get("ScoringPick") == OWN else FANTASY


_teams = list(TEAM_IDS)
# The points in the data are those of fill.MINE. "traded": they are still typed. "retired": typed, but the published ones
# count. "center": others were typed after the refresh.
CASES = {
    "default": {},
    "traded": {"PlayerPick": TRADED, "ReachStat": "P+R+A", "ReachNumber": 12.5,
               "GamePick": T["UpcomingGames"][-1]["game"] if T["UpcomingGames"] else "", "AwayPick": _teams[3],
               "TrendStat": "Fantasy points", "TrendStat2": "Rebounds", "TrendPer": "36 minutes", "TrendReference": "NBA average",
               "TrendPick1": TRADED, "TrendPick2": "", "TrendPick3": "Nobody Atall", "TrendFromPick": SEASONS[NOW - 4], "ScoringPick": OWN} | typed_points(fill.MINE),
    "retired": {"PlayerPick": RETIRED, "PlayerGamesPick": "Playoffs", "GameLogSeason": SEASONS[NOW - 1], "GamePick": "2001-01-01 A at B",
                "TrendGames": "Playoffs", "TrendStat": "Three-point %", "TrendStat2": "Minutes", "TrendPer": "36 minutes",
                "TrendReference": "Position average", "TrendPick1": RETIRED, "TrendFromPick": SEASONS[NOW - 1], "TrendToPick": SEASONS[NOW - 6]} | typed_points(fill.MINE),
    "teams": {"PlayerPick": MOVED, "TrendKind": "Teams", "TrendPick1": _teams[1], "TrendPick2": _teams[20], "TrendPick3": "LeBron James", "TrendToPick": "1999-00",
              "TrendStat": "Offensive rebound %", "TrendStat2": "Wins", "TrendReference": "Position average", "AwayPick": FAR_APART[0], "HomePick": FAR_APART[1], "ScoringPick": "No such scoring"},
    "center": {"PlayerPick": CENTER, "TrendPick1": CENTER, "TrendStat": "Points", "TrendStat2": "Double-doubles", "TrendPer": "36 minutes",
               "TrendReference": "Position average", "TrendToPick": SEASONS[NOW - 1], "AwayPick": _teams[5], "HomePick": _teams[5],
               "ScoringPick": OWN, "ReachStat": "EFF", "ReachNumber": 15} | typed_points(fill.MINE | {"reb": 1.26}),
    "few": {"PlayerPick": FEW, "TrendStat": "Efficiency", "ReachStat": "FPTS", "ReachNumber": 7.5, "ScoringPick": OWN} | typed_points(fill.MINE),
}
COUNTS = "min pts reb ast fg3m stl blk tov oreb dreb pf plus_minus fgm fga fg3a ftm fta".split()
SORTED = ("traded", "retired", "teams", "center")


def log_for(picks) -> list[dict]:
    """Invented games of the picked player and some others, enough to test the lists."""
    rng = random.Random(3)
    pid = PLAYER_IDS[picks.get("PlayerPick", "LeBron James")]
    rows = []
    for order in range(1, 400):
        n = {k: rng.randrange(0, 30) for k in COUNTS}
        rows.append(n | {
            "season": NOW, "game_order": order, "player_id": pid if order % 11 == 5 else f"x{order % 11}",
            "game_date": date(NOW - 1, 11, 1 + order % 28), "home_away": rng.choice(["HOME", "AWAY", "NEUTRAL"]), "opponent": "BOS",
            "result": rng.choice("WL"), "pra": n["pts"] + n["reb"] + n["ast"], "fg_pct": rng.choice([None, 0.5, 0.25]),
            f"fp_{SCORING}": n["pts"] * 1.5, f"fp_{OWN}": n["pts"] * 0.75, "eff": n["pts"] - n["tov"]})
    return rows[::-1] if picks.get("PlayerPick") != RETIRED else [r for r in rows if r["player_id"] != pid]


def history_for(picks) -> list[dict]:
    """The real games of the players picked, enough for every formula that looks for one of them."""
    names = [v for k, v in ({"TrendPick1": "LeBron James"} | picks).items() if v in PLAYER_IDS]
    return games.player_games(picks.get("HistorySeasons", 5), ids={PLAYER_IDS[n] for n in names})
