"""Read and write the published folder."""

from __future__ import annotations

import csv
import io
import os
import shutil
from pathlib import Path

Table = list[list[str]]
SEASON_FOLDERS = ("player_months", "player_games")      # tables with one file per season


def file_for(table: str, season: str = "") -> str:
    return f"{table}/{table}_{season}.csv" if table in SEASON_FOLDERS else f"{table}.csv"


def csv_line(values: list[str]) -> str:
    out = io.StringIO()
    csv.writer(out, lineterminator="").writerow(values)
    return out.getvalue()


def write_tables(folder: Path, columns: dict[str, list[str]], tables: dict[str, Table]) -> list[str]:
    """Write every table; returns the file names."""
    written = []
    for table, rows in tables.items():
        parts: dict[str, Table] = {}
        if table in SEASON_FOLDERS:
            for r in rows:
                parts.setdefault(r[0], []).append(r)
        else:
            parts[""] = rows
        for season, part in parts.items():
            name = file_for(table, season)
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("w", encoding="utf-8", newline="") as f:
                writer = csv.writer(f, lineterminator="\n")
                writer.writerow(columns[table])
                writer.writerows(part)
            written.append(name)
    return written


def read_published(folder: Path, columns: dict[str, list[str]], tables: tuple[str, ...]
                   ) -> dict[str, list[dict[str, str]]]:
    """These tables as published last time. A table whose columns differ from today's is left out."""
    result: dict[str, list[dict[str, str]]] = {}
    for table in tables:
        path = folder / file_for(table)
        if path.is_file():
            with path.open(encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f)
                if reader.fieldnames == columns[table]:
                    result[table] = list(reader)
    return result


def changed_files(staged: Path, folder: Path, names: list[str]) -> list[str]:
    """Files that differ from the published ones, and published seasons that are no longer produced."""
    changed = [n for n in names if not (folder / n).is_file() or _content(folder / n) != _content(staged / n)]
    return changed + _obsolete(folder, names)


def _content(path: Path) -> bytes | list[list[str]]:
    """What counts as a change. The times in status.csv and sources.csv do not; the program's version and the
    fingerprints of the source files do, because the next start compares with them (quick.py)."""
    counts = {"status.csv": ("pipeline_version",), "sources.csv": ("season", "kind", "sha256")}.get(path.name)
    if not counts:
        return path.read_bytes()
    with path.open(encoding="utf-8", newline="") as f:
        return [[r.get(c) or "" for c in counts] for r in csv.DictReader(f)]


def _obsolete(folder: Path, names: list[str]) -> list[str]:
    present = {p.relative_to(folder).as_posix() for t in SEASON_FOLDERS for p in folder.glob(file_for(t, "*"))}
    return sorted(present - set(names))


def replace_published(staged: Path, folder: Path, names: list[str]) -> None:
    """Move the new files into place, one atomic replacement per file, status.csv last."""
    for name in sorted(names, key=lambda n: n == "status.csv"):
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_suffix(".part")
        shutil.copyfile(staged / name, part)
        os.replace(part, target)
    for name in _obsolete(folder, names):
        (folder / name).unlink()
