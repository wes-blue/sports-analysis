"""Read and write the published folder."""

from __future__ import annotations

import csv
import io
import os
import shutil
from pathlib import Path

Table = list[list[str]]


def file_for(table: str, season: str = "") -> str:
    return f"player_months/player_months_{season}.csv" if table == "player_months" else f"{table}.csv"


def csv_line(values: list[str]) -> str:
    out = io.StringIO()
    csv.writer(out, lineterminator="").writerow(values)
    return out.getvalue()


def write_tables(folder: Path, columns: dict[str, list[str]], tables: dict[str, Table]) -> list[str]:
    """Write every table; returns the file names. Player months go to one file per season."""
    written = []
    for table, rows in tables.items():
        parts: dict[str, Table] = {}
        if table == "player_months":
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


def read_published(folder: Path, columns: dict[str, list[str]]) -> dict[str, list[dict[str, str]]]:
    """The tables published last time. A table whose columns differ from today's is left out."""
    result: dict[str, list[dict[str, str]]] = {}
    for table, cols in columns.items():
        paths = sorted((folder / "player_months").glob("player_months_*.csv")) if table == "player_months" \
            else [folder / file_for(table)]
        rows: list[dict[str, str]] = []
        for path in paths:
            if not path.is_file():
                break
            with path.open(encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f)
                if reader.fieldnames != cols:
                    break
                rows += list(reader)
        else:
            if paths:
                result[table] = rows
    return result


def changed_files(staged: Path, folder: Path, names: list[str]) -> list[str]:
    """Files that differ from the published ones, and published seasons that are no longer produced.
    status.csv and sources.csv alone are not a change: they only hold times and fingerprints."""
    changed = [n for n in names if n not in ("status.csv", "sources.csv")
               and not ((folder / n).is_file() and (folder / n).read_bytes() == (staged / n).read_bytes())]
    return changed + _obsolete(folder, names)


def _obsolete(folder: Path, names: list[str]) -> list[str]:
    present = {p.relative_to(folder).as_posix() for p in folder.glob("player_months/player_months_*.csv")}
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
