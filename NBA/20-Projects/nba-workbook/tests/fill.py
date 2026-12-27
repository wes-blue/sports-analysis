"""Fills the workbook with data in Python and calculates it in LibreOffice, as Excel would after Refresh All."""

from __future__ import annotations

import csv
import io
import shutil
import subprocess
import sys
import zipfile
from datetime import date
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nbaworkbook.queries import DATES, PIPELINE, TABLES, TEXT, queries  # noqa: E402
from nbaworkbook.sheets import SHEETS, Book  # noqa: E402
from nbaworkbook.sheets.style import Sheet  # noqa: E402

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


def tables(pipeline: Path = PIPELINE) -> dict[str, list[dict]]:
    """Every table of the workbook but the two of single games (see games.py), as rows of typed values."""
    data = pipeline / "data"
    raw = {name: read(data / file) for name, file in TABLES.items()}
    raw["PlayerMonths"] = [r for s in raw["Seasons"] for r in read(data / s["player_months_file"])]
    raw["Players"] = [{"player": p, "player_id": i} for p, i in sorted({(r["player"], r["player_id"]) for r in raw["PlayerSeasons"]})]
    for r in raw["PlayerHistory"]:
        r["key"] = f"{r['player_id']}|{r['split']}"
    raw["FantasyPlayers"].sort(key=lambda r: r["player"])
    for i, r in enumerate(raw["UpcomingGames"], start=1):
        r["game_order"] = str(i)
        r["game"] = " ".join(filter(None, [r["game_date"], r["tipoff_et"], r["away_team"], "at", r["home_team"]]))
    return {n: [{c: typed(c, v) for c, v in r.items()} for r in rows] for n, rows in raw.items()}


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
