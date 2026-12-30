"""Fills the workbook with data in Python and calculates it in LibreOffice, as Excel would after Refresh All."""

from __future__ import annotations

import csv
import io
import shutil
import subprocess
import sys
import zipfile
from datetime import date
from fractions import Fraction
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nbaworkbook.queries import DATES, OWN, PIPELINE, TABLES, TEXT, queries  # noqa: E402
from nbaworkbook.sheets import SHEETS, Book  # noqa: E402
from nbaworkbook.sheets.style import Sheet  # noqa: E402

DATA = PIPELINE / "data"
SCORING = PIPELINE / "config" / "fantasy_scoring.csv"
# Points as a person may type them: half and quarter points, one below zero, an empty cell and one that holds a text
STATS = "pts reb oreb dreb ast stl blk tov fg3m fg3a fgm fga ftm fta pf dd td".split()      # as on the Fantasy sheet, from C36 down
MINE = dict(zip(STATS, (1, 1.25, 0.5, None, 1.5, 3, 3, -1.5, 0.5, 0, 0, -0.5, "one", 0, -0.25, 2.5, 5)))
EFFICIENCY = dict.fromkeys(("pts", "reb", "ast", "stl", "blk", "fgm", "ftm"), 1) | dict.fromkeys(("tov", "fga", "fta"), -1)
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


def counted(points: dict) -> dict[str, float]:
    """The points that count: only numbers, and not 0."""
    return {s: p for s, p in points.items() if isinstance(p, (int, float)) and p}


def _per_game(rows: list[dict], points: dict, games: str, decimals: int) -> float | None:
    """The points per game of the games in these rows together, added up in whole hundredths so that nothing is lost."""
    total, n = 0, sum(r[games] for r in rows)
    for r in rows:
        for stat, value in counted(points).items():
            number = r.get(stat if stat in ("dd", "td") else f"{stat}_pg")
            if number is None:
                return None
            total += round(100 * value) * (number if stat in ("dd", "td") else round(number * r[games]))
    return float(round(Fraction(total, 100 * n), decimals))


def add_points(rows: list[dict], points: dict) -> None:
    """The fantasy points with the points typed, and the efficiency. The whole league is all of its teams together."""
    games, teams = "games" if "games" in rows[0] else "box_games", {}
    for r in rows:
        if r["team"] != "LEAGUE" and games == "box_games":
            teams.setdefault((r["season"], r["season_type"], r["position"]), []).append(r)
    for r in rows:
        together = teams[r["season"], r["season_type"], r["position"]] if r["team"] == "LEAGUE" else [r]
        r[f"fp_{OWN}_pg"], r["eff_pg"] = (_per_game(together, p, games, d) for p, d in ((points, 6), (EFFICIENCY, 2)))


def add_totals(rows: list[dict], scorings: dict[str, dict]) -> None:
    """The columns of PlayerHistory that the query calculates, from the totals of each part of the seasons: efficiency, shots
    with 0.44 of the free throws, and fantasy points. In whole hundredths, so that nothing is lost."""
    for r in rows:
        for part in ("now", "past3", "past5", "past9"):
            t = {s: r[f"{part}_{s}"] for s in STATS if s != "dreb"} | {"dreb": r[f"{part}_reb"] - r[f"{part}_oreb"]}
            r[f"{part}_eff"] = sum(sign * t[s] for s, sign in EFFICIENCY.items())
            r[f"{part}_tsa"] = (100 * t["fga"] + 44 * t["fta"]) / 100
            for name, points in scorings.items():
                r[f"{part}_fp_{name}"] = sum(round(100 * p) * t[s] for s, p in counted(points).items()) / 100


def add_opponents(rows: list[dict]) -> None:
    """The columns of TeamGames that the query takes from the opponent's row, and the possessions."""
    of = {(r["game_id"], r["team_id"]): r for r in rows}
    for r in rows:
        other = of[r["game_id"], r["opponent_id"]]
        r |= {f"opp_{s}": other[s] for s in ("fg3m", "fgm", "fga", "tov", "dreb")}
        r["poss"] = None if r["minutes"] is None else sum(50 * (t["fga"] - t["oreb"] + t["tov"]) + 22 * t["fta"] for t in (r, other)) / 100


def tables(pipeline: Path = PIPELINE, points: dict = MINE) -> dict[str, list[dict]]:
    """Every table of the workbook but the two of single games (see games.py), as rows of typed values. `points`: those
    typed on the Fantasy sheet at the refresh."""
    data = pipeline / "data"
    raw = {name: read(data / file) for name, file in TABLES.items()}
    raw["PlayerMonths"] = [r for s in raw["Seasons"] for r in read(data / s["player_months_file"])]
    raw["Players"] = [{"player": p, "player_id": i} for p, i in sorted({(r["player"], r["player_id"]) for r in raw["PlayerSeasons"]})]
    for r in raw["PlayerHistory"]:
        r["key"] = f"{r['player_id']}|{r['split']}"
    for i, r in enumerate(raw["TeamGames"], start=1):
        r |= {"result": "W" if int(r["team_score"]) > int(r["opponent_score"]) else "L", "game_order": str(i)}
    raw["TeamGames"].reverse()
    raw["FantasyPlayers"].sort(key=lambda r: r["player"])
    for i, r in enumerate(raw["UpcomingGames"], start=1):
        r["game_order"] = str(i)
        r["game"] = " ".join(filter(None, [r["game_date"], r["tipoff_et"], r["away_team"], "at", r["home_team"]]))
    found = {n: [{c: typed(c, v) for c, v in r.items()} for r in rows] for n, rows in raw.items()}
    for name in ("PlayerSeasons", "PlayerMonths", "PlayerForm", "DefenseByPosition"):
        add_points(found[name], points)
    published = read(pipeline / "config" / SCORING.name)
    names = [c for c in published[0] if c not in ("stat", "meaning")]
    add_totals(found["PlayerHistory"], {n: {r["stat"]: float(r[n] or 0) for r in published} for n in names} | {OWN: points})
    add_opponents(found["TeamGames"])
    found["Scoring"] = [{c: v if c in ("stat", "meaning") else float(v or 0) for c, v in r.items()} | {OWN: counted(points).get(r["stat"], 0)} for r in published]
    return found


def write(path: Path, rows: dict[str, list[dict]], picks: dict[str, object] | None = None, more: tuple[Sheet, ...] = ()) -> None:
    found = queries()
    Book(path, found, {q.name: [[r.get(c) for c in q.columns] for r in rows.get(q.name, [])] for q in found}, picks, [*SHEETS, *more])


def calculate(path: Path, folder: Path, *more: Path) -> Path:
    """The workbook with every formula calculated by LibreOffice. `more` workbooks go to the same folder."""
    profile = folder / "profile"
    (profile / "user").mkdir(parents=True, exist_ok=True)
    (profile / "user" / "registrymodifications.xcu").write_text(RECALCULATE)
    out = folder / "calculated"
    subprocess.run([shutil.which("soffice") or "soffice", f"-env:UserInstallation=file://{profile}", "--headless", "--convert-to", "xlsx",
                    "--outdir", str(out), str(path), *map(str, more)], check=True, capture_output=True, timeout=300)
    return out / path.name


def read_analysis(path: Path) -> openpyxl.Workbook:
    """The calculated values, but not those of the data sheets, which take long to read."""
    empty = b'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData/></worksheet>'
    small = io.BytesIO()
    with zipfile.ZipFile(path) as z, zipfile.ZipFile(small, "w") as out:
        links = {n for n in z.namelist() if n.startswith("xl/worksheets/_rels/") and b"/table" in z.read(n)}
        data = {n.replace("_rels/", "").removesuffix(".rels") for n in links}
        for n in set(z.namelist()) - links:
            out.writestr(n, empty if n in data else z.read(n))
    return openpyxl.load_workbook(small, data_only=True)
