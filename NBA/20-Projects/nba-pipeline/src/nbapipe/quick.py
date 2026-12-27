"""A scheduled start looks here first: is an update needed at all?

Compares the files at the source with sources.csv, which lists the files of the last update. In doubt
the answer is yes, because a full update finds out for certain."""

from __future__ import annotations

import http.client
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import VERSION, publish, settings, source

TABLES = ("status", "sources", "schedule", "upcoming_games")
DAYS_AHEAD = 5          # upcoming_games.csv holds 7 days. Without new files at the source it may shrink to this.


def why_update(data_dir: Path, today: date) -> str:
    """The reason for an update, or "" when there is none."""
    published = publish.read_published(data_dir, settings.table_columns([]), TABLES)
    if len(published) < len(TABLES) or not published["status"]:
        return "the published files are not complete"
    status = published["status"][0]
    if status["pipeline_version"] != VERSION:
        return "the program has changed"
    return (_calendar(status, published["schedule"], published["upcoming_games"], today)
            or _new_files(int(status["current_season"]), published["sources"], published["schedule"], today))


def _calendar(status: dict[str, str], schedule: list[dict[str, str]], upcoming: list[dict[str, str]],
              today: date) -> str:
    """What an update would publish or report only because time has passed."""
    updated = datetime.fromisoformat(status["updated_utc"].replace("Z", "+00:00"))
    then = updated.astimezone(ZoneInfo("America/New_York")).date()
    left = [(date.fromisoformat(g["game_date"]), g["game_id"]) for g in schedule if g["final"] == "0"]
    listed = {g["game_id"] for g in upcoming}
    if any(today <= day < today + timedelta(days=DAYS_AHEAD) and game not in listed for day, game in left):
        return "upcoming_games.csv lacks games of the next days"
    if any(then <= day + timedelta(days=1) and day + timedelta(days=2) <= today for day, _ in left):
        return "a game has been without a result for two days"
    if settings.silent_too_long(today, status["data_through"]):
        return f"no new game since {status['data_through']}"
    if settings.games_should_be_left(today) and not any(day >= today for day, _ in left):
        return "the schedule has no games left"
    return ""


def _new_files(current: int, sources: list[dict[str, str]], schedule: list[dict[str, str]], today: date) -> str:
    known = {(r["kind"], int(r["season"])): r for r in sources}
    newest = settings.newest_possible_season(today)
    wanted = {*known, ("nba_schedule", newest)}
    if newest == current or any(g["season"] == str(newest) for g in schedule):     # as in run.py, _find_roster
        wanted.add(("rosters", newest))
    with ThreadPoolExecutor(8) as pool:
        reasons = pool.map(lambda key: _changed(*key, known.get(key)), sorted(wanted))
        return next(filter(None, reasons), "")


def _changed(kind: str, season: int, last: dict[str, str] | None) -> str:
    name = settings.source_name(kind, season)
    try:
        now = source.look(kind, season)
        if last is None:
            return f"{name} is new" if now else ""
        if now is None:
            return f"{name} is gone"
        if now == (last["last_modified"], int(last["bytes"])):
            return ""
        if now[1] == int(last["bytes"]):            # uploaded again, perhaps without a change
            with tempfile.TemporaryDirectory(prefix="nba-") as temp:
                if source.fetch(kind, season, Path(temp)).sha256 == last["sha256"]:
                    return ""
        return f"{name} has changed"
    except (source.SourceError, OSError, http.client.HTTPException, ValueError) as e:
        return f"{name} could not be checked ({e})"
