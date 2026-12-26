"""Fills the workbook with data in Python and calculates it in LibreOffice, as Excel would after Refresh All."""

from __future__ import annotations

import csv
import json
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nbaworkbook.queries import DATES, PIPELINE, TABLES, TEXT, Query, queries  # noqa: E402
from nbaworkbook.sheets import Book  # noqa: E402

DATA = PIPELINE / "data"
RECALCULATE = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<item oor:path="/org.openoffice.Office.Calc/Formula/Load"><prop oor:name="OOXMLRecalcMode" oor:op="fuse"><value>0</value></prop></item>
</oor:items>"""


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def typed(column: str, text: str | None):
    if text in ("", None):
        return None
    if column in TEXT:
        return text
    if column in DATES:
        return date.fromisoformat(text)
    return float(text) if "." in text or "e" in text.lower() else int(text)


def tables(game_log: list[dict], pipeline: Path = PIPELINE) -> dict[str, list[dict]]:
    """Every table of the workbook, as rows of typed values."""
    data = pipeline / "data"
    raw = {name: read(data / file) for name, file in TABLES.items()}
    raw["PlayerMonths"] = [r for s in raw["Seasons"] for r in read(data / s["player_months_file"])]
    raw["Players"] = [{"player": p, "player_id": i} for p, i in sorted({(r["player"], r["player_id"]) for r in raw["PlayerSeasons"]})]
    for i, r in enumerate(raw["UpcomingGames"], start=1):
        r["game_order"] = str(i)
        r["game"] = " ".join(filter(None, [r["game_date"], r["tipoff_et"], r["away_team"], "at", r["home_team"]]))
    out = {n: [{c: typed(c, v) for c, v in r.items()} for r in rows] for n, rows in raw.items()}
    return out | {"GameLog": game_log}


# column of the workbook -> column of the source
COUNTS = {
    "min": "minutes", "pts": "points", "reb": "rebounds", "ast": "assists", "fg3m": "three_point_field_goals_made",
    "stl": "steals", "blk": "blocks", "tov": "turnovers", "oreb": "offensive_rebounds", "dreb": "defensive_rebounds",
    "pf": "fouls", "plus_minus": "plus_minus", "fgm": "field_goals_made", "fga": "field_goals_attempted",
    "fg3a": "three_point_field_goals_attempted", "ftm": "free_throws_made", "fta": "free_throws_attempted",
}


def game_log(source: list[dict[str, str]], pipeline: Path = PIPELINE) -> list[dict]:
    """What the GameLog query must return for these source rows, calculated separately from the query."""
    second_ids = {r["second_id"]: r["player_id"] for r in read(pipeline / "config" / "player_id_fixes.csv")}
    scoring = read(pipeline / "config" / "fantasy_scoring.csv")
    nba, kept = {str(i) for i in range(1, 31)}, {}
    listed = {(r["game_id"], r["athlete_id"]) for r in source}
    for r in source:
        if (r["game_id"], second_ids.get(r["athlete_id"])) in listed:       # listed under both IDs: the first counts
            continue
        if not {r["team_id"], r["opponent_team_id"]} <= nba or r["season_type"] not in ("2", "3", "5"):
            continue
        n = {k: int(float(r[c])) if r[c] not in ("", "--") else 0 for k, c in COUNTS.items()}
        if r["minutes"] == "" or r["did_not_play"].lower() == "true" or not (any(n.values()) or r["reason"]):
            continue
        key = r["game_id"], second_ids.get(r["athlete_id"], r["athlete_id"])
        if key in kept:
            continue
        own, other = typed("team_score", r["team_score"]), typed("team_score", r["opponent_team_score"])
        tens = sum(n[k] >= 10 for k in ("pts", "reb", "ast", "stl", "blk"))
        row = {
            "season": int(r["season"]), "season_type": {"2": "REG", "3": "POST", "5": "PLAYIN"}[r["season_type"]],
            "game_date": date.fromisoformat(r["game_date"]), "game_id": key[0], "player_id": key[1],
            "player": r["athlete_display_name"], "position": r["athlete_position_abbreviation"][-1:] or None,
            "team_id": r["team_id"], "team": r["team_abbreviation"], "home_away": r["home_away"].upper(),
            "opponent_id": r["opponent_team_id"], "opponent": r["opponent_team_abbreviation"],
            "result": None if None in (own, other) else "W" if own > other else "L", "team_score": own,
            "opponent_score": other, "starter": int(r["starter"].lower() == "true"), **n,
            "pra": n["pts"] + n["reb"] + n["ast"], "pr": n["pts"] + n["reb"], "pa": n["pts"] + n["ast"],
            "ra": n["reb"] + n["ast"], "sb": n["stl"] + n["blk"], "dd": int(tens >= 2), "td": int(tens >= 3),
            "fg_pct": n["fgm"] / n["fga"] if n["fga"] else None, "fg3_pct": n["fg3m"] / n["fg3a"] if n["fg3a"] else None,
            "ft_pct": n["ftm"] / n["fta"] if n["fta"] else None,
            "efg_pct": (n["fgm"] + 0.5 * n["fg3m"]) / n["fga"] if n["fga"] else None,
            "ts_pct": n["pts"] / (2 * (n["fga"] + 0.44 * n["fta"])) if n["fga"] + n["fta"] else None,
        }
        for name in list(scoring[0])[2:]:
            row[f"fp_{name}"] = sum(float(w[name] or 0) * row[w["stat"]] for w in scoring)
        kept[key] = row
    rows = sorted(kept.values(), key=lambda r: (r["game_date"], r["game_id"], r["team"], r["player"]))
    return [r | {"game_order": i} for i, r in enumerate(rows, start=1)][::-1]


def evaluate(folder: Path, source: Path, picked: str | None, found: list[Query]) -> dict:
    """The results of the queries, from the small evaluator in tests/m."""
    job = {"queries": {q.name: q.text for q in found}, "repo": str(PIPELINE), "source": str(source), "picked": picked}
    (folder / "job.json").write_text(json.dumps(job), encoding="utf-8")
    subprocess.run(["node", str(Path(__file__).parent / "m" / "evaluate.js"), str(folder)], check=True, timeout=120)
    return json.loads((folder / "results.json").read_text(encoding="utf-8"))


def write(path: Path, rows: dict[str, list[dict]], picks: dict[str, object] | None = None) -> None:
    found = queries()
    Book(path, found, {q.name: [[r.get(c) for c in q.columns] for r in rows[q.name]] for q in found}, picks)


def calculate(path: Path, folder: Path) -> Path:
    """The workbook with every formula calculated by LibreOffice."""
    profile = folder / "profile"
    (profile / "user").mkdir(parents=True, exist_ok=True)
    (profile / "user" / "registrymodifications.xcu").write_text(RECALCULATE)
    out = folder / "calculated"
    subprocess.run([shutil.which("soffice") or "soffice", f"-env:UserInstallation=file://{profile}", "--headless", "--convert-to", "xlsx",
                    "--outdir", str(out), str(path)], check=True, capture_output=True, timeout=300)
    return out / path.name
