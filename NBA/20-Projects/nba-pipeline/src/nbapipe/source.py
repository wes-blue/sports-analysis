"""Download and read the source files."""

from __future__ import annotations

import csv
import hashlib
import http.client
import shutil
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .settings import REQUIRED_COLUMNS, source_name, source_url

csv.field_size_limit(16 * 1024 * 1024)
ATTEMPTS = 4
TIMEOUT = 60


class SourceError(Exception):
    """A source file is missing or not usable."""


class NotPublished(SourceError):
    """The source has no such file (yet)."""


@dataclass(frozen=True)
class SourceFile:
    season: int
    kind: str
    url: str
    last_modified: str
    bytes: int
    sha256: str

    def row(self) -> list[str]:
        return [str(self.season), self.kind, self.url, self.last_modified, str(self.bytes), self.sha256]


def fetch(kind: str, season: int, raw_dir: Path) -> SourceFile:
    """Download one file into raw_dir. After a failure there is no file, not even one of an earlier run."""
    url = source_url(kind, season)
    target = raw_dir / source_name(kind, season)
    target.unlink(missing_ok=True)
    for attempt in range(1, ATTEMPTS + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "nba-pipeline"})
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                modified = response.headers.get("Last-Modified", "")
                length = response.headers.get("Content-Length", "")
                part = target.with_suffix(".part")
                with part.open("wb") as f:
                    shutil.copyfileobj(response, f, 1024 * 1024)
            size = part.stat().st_size
            if size == 0 or (length and int(length) != size):
                raise OSError(f"incomplete download ({size} of {length} bytes)")
            part.replace(target)
            return describe(kind, season, target, modified)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise NotPublished(f"{target.name} does not exist at the source") from e
            error: Exception = e
        except (OSError, http.client.HTTPException) as e:      # also timeouts and dropped connections
            error = e
        if attempt < ATTEMPTS:
            time.sleep(3 * attempt)
    raise SourceError(f"{target.name} could not be downloaded: {error}")


def look(kind: str, season: int) -> tuple[str, int] | None:
    """Last-Modified and size of a file, without downloading it. None: the source has no such file."""
    request = urllib.request.Request(source_url(kind, season), headers={"User-Agent": "nba-pipeline"}, method="HEAD")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.headers.get("Last-Modified", ""), int(response.headers.get("Content-Length") or 0)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def describe(kind: str, season: int, path: Path, modified: str = "") -> SourceFile:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return SourceFile(season, kind, source_url(kind, season), modified, path.stat().st_size, digest.hexdigest())


def read(kind: str, season: int, raw_dir: Path) -> list[dict[str, str]]:
    """Rows of a downloaded file, limited to the columns the pipeline uses; 'NA' becomes blank."""
    path = raw_dir / source_name(kind, season)
    try:
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, [])
            missing = [c for c in REQUIRED_COLUMNS[kind] if c not in header]
            if missing:
                raise SourceError(f"{path.name} lacks the columns {', '.join(missing)}")
            wanted = [(c, header.index(c)) for c in REQUIRED_COLUMNS[kind]]
            rows = []
            for line in reader:
                if len(line) != len(header):
                    raise SourceError(f"{path.name} line {reader.line_num} is cut off or malformed")
                rows.append({c: "" if line[i] == "NA" else line[i] for c, i in wanted})
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise SourceError(f"{path.name} cannot be read: {e}") from e
    if not rows:
        raise SourceError(f"{path.name} is empty")
    return rows
