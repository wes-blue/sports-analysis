"""What GameLog and PlayerGames must return, calculated from the published files separately from the queries, and the
small evaluator that runs the queries."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import fill
from nbaworkbook.queries import OWN, Query


def _plus(*values):
    return None if None in values else sum(values)


def _share(part, whole):
    return part / whole if part is not None and whole else None


def _points(r: dict, points: dict):
    return _plus(0, *(None if r[s] is None else p * r[s] for s, p in fill.counted(points).items()))


def games_file(season: dict) -> str:
    return f"player_games/player_games_{season['season']}.csv"


def _rows(data: Path, file: str, ids: set[str] | None = None, points: dict = fill.MINE) -> list[dict]:
    """The games in one published file, with the calculated columns. `ids`: of these players only."""
    out = []
    for text in fill.read(data / file):
        if ids is not None and text["player_id"] not in ids:
            continue
        r = {c: fill.typed(c, v) for c, v in text.items()}
        won = None if None in (r["team_score"], r["opponent_score"]) else r["team_score"] > r["opponent_score"]
        tens = sum((r[c] or 0) >= 10 for c in ("pts", "reb", "ast", "stl", "blk"))
        tries = None if None in (r["fga"], r["fta"]) else 2 * r["fga"] + 0.88 * r["fta"]
        r |= {"dd": int(tens >= 2), "td": int(tens >= 3)}
        mine = _points(r, points)
        out.append(r | {
            "result": {None: None, True: "W", False: "L"}[won], "pra": _plus(r["pts"], r["reb"], r["ast"]),
            "pr": _plus(r["pts"], r["reb"]), "pa": _plus(r["pts"], r["ast"]), "ra": _plus(r["reb"], r["ast"]), "sb": _plus(r["stl"], r["blk"]),
            "fg_pct": _share(r["fgm"], r["fga"]), "fg3_pct": _share(r["fg3m"], r["fg3a"]), "ft_pct": _share(r["ftm"], r["fta"]),
            "efg_pct": _share(_plus(r["fgm"], r["fg3m"] / 2), r["fga"]), "ts_pct": _share(r["pts"], tries),
            "eff": _points(r, fill.EFFICIENCY), f"fp_{OWN}": None if mine is None else round(mine, 6)})
    return out


def _newest_first(rows: list[dict], key) -> list[dict]:
    assert len({key(r) for r in rows}) == len(rows)         # no two rows share a place
    return [r | {"game_order": i} for i, r in enumerate(sorted(rows, key=key), start=1)][::-1]


def game_log(label: str | None = None, data: Path = fill.DATA, points: dict = fill.MINE) -> list[dict]:
    """GameLog for a season such as "2025-26", or for the current season."""
    seasons = fill.read(data / "seasons.csv")
    season = next((s for s in seasons if s["season_label"] == label), next(s for s in seasons if s["is_current"] == "1"))
    return _newest_first(_rows(data, games_file(season), points=points), lambda r: (r["game_date"], r["game_id"], r["team"], r["player"]))


def player_games(seasons: int = 5, data: Path = fill.DATA, ids: set[str] | None = None, points: dict = fill.MINE) -> list[dict]:
    """PlayerGames for the newest seasons, the games of a player together. `ids`: of these players only, for a small table."""
    listed = {p["player_id"] for p in fill.read(data / "fantasy_players.csv")}
    newest = sorted(fill.read(data / "seasons.csv"), key=lambda s: -int(s["season"]))[:seasons]
    rows = [r for s in newest for r in _rows(data, games_file(s), listed & ids if ids else listed, points)]
    rows = _newest_first(rows, lambda r: (r["game_date"], int(r["game_id"]), int(r["team_id"]), int(r["player_id"])))
    return sorted(rows, key=lambda r: r["player_id"])


def evaluate(folder: Path, found: list[Query], cells: dict[str, object], data: Path = fill.DATA, now: str = "2017-01-01T00:00Z",
             config: Path = fill.PIPELINE / "config") -> dict[str, dict]:
    """The results of the queries. `cells`: the named cells; {"error": "#N/A"} is an error in a cell, a list the cells of a range.
    `now`: the time in UTC, by default one before all games."""
    folder.mkdir(parents=True, exist_ok=True)
    job = {"queries": {q.name: q.text for q in found}, "data": str(data), "config": str(config), "cells": cells, "now": now}
    (folder / "job.json").write_text(json.dumps(job), encoding="utf-8")
    subprocess.run(["node", str(Path(__file__).parent / "m" / "evaluate.js"), str(folder)], check=True, timeout=120)
    return json.loads((folder / "results.json").read_text(encoding="utf-8"))
