"""The three data files of the one workbook, ``04-data/workbook/``, and their check (CONTRACTS.md section 5.7).

``player_games.csv.gz`` holds raw statistics, ``games.csv`` the schedule and ``about.csv`` one row about both.
``build`` makes them from the staged season files and the schedule rows, ``check_files`` checks them, and
``run_step`` does both for the ``run`` command. Nothing here reads a clock or the network.

Only statistics that the scoring rules can use are kept, and no individual defenders, because the
workbook scores the rows itself and every extra column costs refresh time in Excel.

Each big file repeats in every row what the workbook's queries need to know about the file itself: when it last
changed (``built_no``) and its newest season or game day. So a query that reads one of them needs no second download, and
every table shows which copy of the file it was made from.

Files that cannot be built, or that fail their check, are never published: the last published copy of all three
stays and the rest of the data goes out, as with the matchup tables.
"""

from __future__ import annotations

import csv
import gzip
import io
import traceback
from collections import Counter
from collections.abc import Iterable, Iterator
from itertools import zip_longest
from pathlib import Path
from typing import NamedTuple

from .derive import SCHEDULE_TEAM_CODES
from .gates import GateResult
from .ingest import to_number
from .matchup import FRANCHISES, GAME_TYPES, LEAGUE_NAME, POINTS_COLUMN
from .publish import Stage, csv_bytes, lf_bytes, read_csv, season_file

PLAYER_GAMES = "workbook/player_games.csv.gz"
GAMES = "workbook/games.csv"
ABOUT = "workbook/about.csv"
FILES = (PLAYER_GAMES, GAMES, ABOUT)

POSITION_GROUPS = ("QB", "RB", "WR", "TE", "DST")          # kickers are in the group SPEC: they count by position
PLAYER_ID_HEADER = ["season", "week", "season_type", "player_id", "player", "position", "team", "opponent", "venue"]
POINTS_HEADER = "published_points"
# The same value in every row. All are whole numbers without a sign, because workbooks made before these columns existed
# read any column they do not know as a number.
PLAYER_FILE_HEADER = ["data_season", "built_no"]
GAMES_FILE_HEADER = ["last_day_no", "built_no"]
GAMES_HEADER = ["season", "week", "season_type", "game_type", "gameday", "gametime", "away", "home", "neutral",
                "away_score", "home_score", "away_rest", "home_rest", "away_spread", "home_spread", "total_line",
                "roof", *GAMES_FILE_HEADER]
ABOUT_HEADER = ["data_season", "data_week", "last_gameday", "built_utc", "player_rows", "game_rows",
                "player_built_no", "games_built_no"]

# A team defense's points or yards allowed that are not known yet. 0 would earn the bonus for a shutout, and the
# file has no blank numbers; no points-allowed band reaches below 0.
UNKNOWN_ALLOWED = "-1"

CHECK_FILE = "checks/workbook_gates.csv"
CHECK_HEADER = ["gate_id", "gate", "severity", "result", "detail"]
GATE_ID, GATE_NAME = "WB-DATA", "Workbook files agree with the season files and the schedule"
SHOWN = 3                                                   # problems of one kind quoted in a text
KEPT = "the last published copy of the three files is kept"
NONE_PUBLISHED = "no workbook files are published yet"
NO_LEAGUE = f"not applicable: no active league is named {LEAGUE_NAME}"

TeamWeek = tuple[int, int, str]                             # (season, week, team in current codes)


class WorkbookDataError(Exception):
    """The inputs cannot give correct files. Its messages are published: no path, no secret."""


# ---- what is kept --------------------------------------------------------------------------

def scoring_metrics(config) -> list[str]:
    """Statistics of player_games.csv.gz: those a rule can use for anyone but an individual defender."""
    metrics = [w.metric for w in config.weights if w.metric and "DL" not in (w.applies_to or "")]
    metrics += [b.metric for b in config.bands
                if b.league == LEAGUE_NAME and b.metric and "DL" not in (b.applies_to or "")]
    return list(dict.fromkeys(metrics))


def is_kept(position: str, position_group: str) -> bool:
    return position_group in POSITION_GROUPS or position == "K"


class PlayerRow(NamedTuple):
    """One kept row of player_week with its league points, all as published text."""
    identity: list[str]                                     # PLAYER_ID_HEADER without venue
    numbers: list[str]                                      # one per metric, "" when player_week has a blank
    points: str


def read_players(folder: Path, seasons: list[int], metrics: list[str]) -> Iterator[PlayerRow]:
    """The kept rows of the season files in ``folder``, season by season, joined to their points."""
    keys = ["season", "week", "season_type", "player_id"]
    for season in seasons:
        with open(folder / season_file("player_week", season), encoding="utf-8", newline="") as week_file, \
                open(folder / season_file("scored", season), encoding="utf-8", newline="") as scored_file:
            players, scores = csv.reader(week_file), csv.reader(scored_file)
            head, score_head = next(players, []), next(scores, [])
            try:
                identity = [head.index(c) for c in keys + ["player_display_name", "position", "team", "opponent_team"]]
                numbers = [head.index(m) for m in metrics]
                position, group = head.index("position"), head.index("position_group")
                score_key, points = [score_head.index(c) for c in keys], score_head.index(POINTS_COLUMN)
            except ValueError:
                raise WorkbookDataError(f"a column is missing from the season files of {season}") from None
            for player, score in zip_longest(players, scores):
                if (player is None or score is None or len(player) != len(head) or len(score) != len(score_head)
                        or [player[i] for i in identity[:4]] != [score[i] for i in score_key]):
                    raise WorkbookDataError(f"player_week and scored of {season} do not list the same rows")
                if is_kept(player[position], player[group]):
                    yield PlayerRow([player[i] for i in identity], [player[i] for i in numbers], score[points])


def number_text(metric: str, position: str, text: str) -> str:
    """A statistic as player_games.csv.gz writes it: never blank."""
    if text:
        return text
    return UNKNOWN_ALLOWED if position == "DST" and "_allowed" in metric else "0"


def player_header(metrics: list[str]) -> list[str]:
    return PLAYER_ID_HEADER + metrics + [POINTS_HEADER] + PLAYER_FILE_HEADER


# ---- schedule ------------------------------------------------------------------------------

def as_number(moment: str) -> str:
    """A date or a UTC time as digits only: 2026-12-25T15:00:00Z -> 20261225150000, 2026-12-21 -> 20261221."""
    return "".join(c for c in moment if c.isdigit())


def _team(code: str) -> str:
    code = code.strip()
    return SCHEDULE_TEAM_CODES.get(code, code)


def _negative(value: float | None) -> float | None:
    return None if value is None else -value


def game_rows(games: Iterable[dict[str, str]], first_season: int) -> list[list]:
    """games.csv without its last two columns: every scheduled game from ``first_season`` on, upcoming ones included.

    nflverse's ``spread_line`` is the number of points the home team is favored by. The two spread columns
    have the betting sign instead: the favorite is negative. A score is given only when both are known.
    """
    rows = []
    for g in games:
        season, week = to_number(g["season"]), to_number(g["week"])
        if season is None or week is None or season < first_season or g["game_type"] not in GAME_TYPES:
            continue
        away_score, home_score = to_number(g["away_score"]), to_number(g["home_score"])
        if away_score is None or home_score is None:
            away_score = home_score = None
        line = to_number(g["spread_line"])
        rows.append([int(season), int(week), "REG" if g["game_type"] == "REG" else "POST", g["game_type"],
                     g["gameday"].strip(), g["gametime"].strip(), _team(g["away_team"]), _team(g["home_team"]),
                     int(g["location"].strip() == "Neutral"), away_score, home_score,
                     to_number(g["away_rest"]), to_number(g["home_rest"]), line, _negative(line),
                     to_number(g["total_line"]), g["roof"].strip()])
    rows.sort(key=lambda r: (r[0], r[1], r[4], r[5], r[6], r[7]))
    return rows


def venues(rows: list[list]) -> dict[TeamWeek, tuple[str, str, str]]:
    """(season, week, team) -> (opponent, venue, gameday), from the rows of games.csv."""
    found: dict[TeamWeek, tuple[str, str, str]] = {}
    for r in rows:
        season, week, day, away, home, neutral = r[0], r[1], r[4], r[6], r[7], r[8]
        for team, opponent, venue in ((away, home, "Away"), (home, away, "Home")):
            if (season, week, team) in found:
                raise WorkbookDataError(f"the schedule has two games of {team} in {season} week {week}")
            found[season, week, team] = (opponent, "Neutral" if neutral else venue, day)
    return found


# ---- the files -----------------------------------------------------------------------------

def compress(data: bytes) -> bytes:
    """gzip without a time or a file name, so the same input gives the same bytes."""
    buffer = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", compresslevel=9, fileobj=buffer, mtime=0) as handle:
        handle.write(data)
    return buffer.getvalue()


def _same_text(packed: bytes | None, text: bytes) -> bool:
    """True when a published gzip file holds ``text``."""
    try:
        return packed is not None and gzip.decompress(packed) == text
    except (OSError, EOFError, ValueError):
        return False


def _previous_about(data: bytes | None) -> list[str]:
    if data is None:
        return []
    rows = list(csv.reader(io.StringIO(data.decode("utf-8", "replace"), newline="")))
    return rows[1] if len(rows) == 2 and rows[0] == ABOUT_HEADER and len(rows[1]) == len(ABOUT_HEADER) else []


def build(players: Iterable[PlayerRow], metrics: list[str], games: Iterable[dict[str, str]], first_season: int,
          now: str, published: dict[str, bytes]) -> dict[str, bytes]:
    """The bytes of the three files by relative path.

    ``published``: the files as published last (absent ones left out). Each of the two big files keeps its
    ``built_no`` until something else in that file changes, and ``built_utc`` belongs to the newer of the two. So a run
    with nothing new has nothing to publish.
    """
    schedule = game_rows(games, first_season)
    venue = venues(schedule)
    rows, last = [], (0, 0, "")
    for player in players:
        season, week = int(player.identity[0]), int(player.identity[1])
        position, team, opponent = player.identity[5:]
        scheduled, where, day = venue.get((season, week, team), ("", "", ""))
        if scheduled != opponent:
            raise WorkbookDataError(f"the schedule has no game {team} against {opponent} in {season} week {week}")
        last = max(last, (season, week, day))
        rows.append([*player.identity, where, *(number_text(m, position, v) for m, v in zip(metrics, player.numbers)),
                     player.points])
    if not rows:
        raise WorkbookDataError("the season files have no player rows")
    rows.sort(key=lambda r: (-int(r[0]), -int(r[1])))        # newest first; the season files' order within a week

    before = dict(zip(ABOUT_HEADER, _previous_about(published.get(ABOUT))))
    number = as_number(now)

    def player_text(built: str) -> bytes:
        return csv_bytes(player_header(metrics), [r + [str(last[0]), built] for r in rows])

    def games_text(built: str) -> bytes:
        return csv_bytes(GAMES_HEADER, [r + [as_number(last[2]), built] for r in schedule])

    # Another zlib version can pack the same rows into other bytes. That is no new content: keep the published file.
    old, player_built = published.get(PLAYER_GAMES), before.get("player_built_no")
    if player_built and _same_text(old, player_text(player_built)):
        packed = old
    else:
        packed, player_built = compress(player_text(number)), number
    games_built = before.get("games_built_no")
    if not games_built or games_text(games_built) != lf_bytes(published.get(GAMES, b"")):
        games_built = number
    facts = [str(last[0]), str(last[1]), last[2]]
    counts = [str(len(rows)), str(len(schedule)), player_built, games_built]
    same = before.get("built_utc") and [*before.values()] == facts + [before["built_utc"]] + counts
    about = csv_bytes(ABOUT_HEADER, [facts + [before["built_utc"] if same else now] + counts])
    return {PLAYER_GAMES: packed, GAMES: games_text(games_built), ABOUT: about}


# ---- the check -----------------------------------------------------------------------------

def _table(data: bytes, header: list[str], name: str) -> list[list[str]]:
    rows = list(csv.reader(io.StringIO(data.decode("utf-8"), newline="")))
    if not rows or rows[0] != header:
        raise WorkbookDataError(f"{name} does not have the expected columns")
    if any(len(r) != len(header) for r in rows):
        raise WorkbookDataError(f"a row of {name} has the wrong length")
    return rows[1:]


def _some(items: Iterable[str]) -> str:
    """The number of problems and the first few, in text order."""
    items = sorted(set(items))
    return f"{len(items)} ({'; '.join(items[:SHOWN])}{'; ...' if len(items) > SHOWN else ''})"


def _duplicates(keys: Iterable[tuple]) -> list[str]:
    return ["/".join(k) for k, n in Counter(keys).items() if n > 1]


def _game_problems(rows: list[list[str]], games: Iterable[dict[str, str]] | None, first_season: int) -> list[str]:
    at = GAMES_HEADER.index
    name = lambda r: f"{r[0]} week {r[1]} {r[at('away')]} at {r[at('home')]}"                       # noqa: E731
    blank, bad, teams = [], [], []
    for r in rows:
        blank += [f"{name(r)} {c}" for c in ("season", "week", "neutral", "away_rest", "home_rest")
                  if to_number(r[at(c)]) is None]
        bad += [f"{name(r)} {c}" for c in GAMES_HEADER[at("away_score"):at("total_line") + 1]
                if r[at(c)] and to_number(r[at(c)]) is None]
        if (r[at("away_score")] == "") != (r[at("home_score")] == ""):
            bad.append(f"{name(r)} has one score")
        away, home = to_number(r[at("away_spread")]), to_number(r[at("home_spread")])
        if (away is None) != (home is None) or (away is not None and away + home != 0):
            bad.append(f"{name(r)} spreads do not mirror")
        teams += [r[at(c)] or "(blank)" for c in ("away", "home") if r[at(c)] not in FRANCHISES]
    problems = []
    if games is not None:
        expected = sum(1 for g in games if g["game_type"] in GAME_TYPES and to_number(g["week"]) is not None
                       and (to_number(g["season"]) or 0) >= first_season)
        if expected != len(rows):
            problems.append(f"games.csv has {len(rows)} rows, the schedule {expected}")
    empty = [c for i, c in enumerate(GAMES_HEADER) if c not in ("away_score", "home_score")
             and not any(r[i] for r in rows)]
    if empty:
        problems.append(f"games.csv has only blanks in {', '.join(empty)}: was a schedule column renamed?")
    for label, found in (("blank numbers in games.csv", blank), ("wrong values in games.csv", bad),
                         ("unknown team codes in games.csv", teams),
                         ("duplicate games", _duplicates((r[0], r[1], r[at("away")], r[at("home")]) for r in rows))):
        if found:
            problems.append(f"{label}: {_some(found)}")
    return problems


def check_files(files: dict[str, bytes], players: Iterable[PlayerRow], metrics: list[str],
                games: Iterable[dict[str, str]] | None, first_season: int) -> tuple[list[str], str, int]:
    """(problems, summary, number of played games without a score).

    The files are compared with the season files and, during a run, with the schedule rows.
    """
    header = player_header(metrics)
    try:
        rows = _table(gzip.decompress(files[PLAYER_GAMES]), header, "player_games.csv.gz")
    except (OSError, EOFError):
        raise WorkbookDataError("player_games.csv.gz cannot be unpacked") from None
    schedule = _table(files[GAMES], GAMES_HEADER, "games.csv")
    about = _table(files[ABOUT], ABOUT_HEADER, "about.csv")
    problems = _game_problems(schedule, games, first_season)

    ids, points_at = len(PLAYER_ID_HEADER), header.index(POINTS_HEADER)
    team_at, opponent_at, venue_at = (header.index(c) for c in ("team", "opponent", "venue"))
    published = {tuple(r[:4]): r for r in rows}
    count, wrong_points, wrong_values, missing = 0, [], [], []
    for player in players:
        count += 1
        key = tuple(player.identity[:4])
        r = published.get(key)
        if r is None:
            missing.append("/".join(key))
            continue
        if r[points_at] != player.points:
            wrong_points.append(f"{'/'.join(key)} {r[points_at] or 'blank'} instead of {player.points or 'blank'}")
        if r[:venue_at] != player.identity or any(
                a != b and (b or a != number_text(m, player.identity[5], b))
                for m, a, b in zip(metrics, r[ids:points_at], player.numbers)):
            wrong_values.append("/".join(key))
    if count != len(rows):
        problems.append(f"player_games.csv.gz has {len(rows)} rows, the season files {count}")

    at = GAMES_HEADER.index
    sides = {}
    for g in schedule:
        for side, other in (("away", "home"), ("home", "away")):
            place = "Neutral" if g[at("neutral")] == "1" else side.capitalize()
            sides[g[0], g[1], g[at(side)]] = (g[at(other)], place, g)
    blank, teams, places, unscored = [], [], [], set()
    for r in rows:
        if any(to_number(v) is None for v in r[ids:]):
            blank += [f"{'/'.join(r[:4])} {c}" for c, v in zip(header[ids:], r[ids:]) if to_number(v) is None]
        teams += [r[i] or "(blank)" for i in (team_at, opponent_at) if r[i] not in FRANCHISES]
        opponent, place, g = sides.get((r[0], r[1], r[team_at]), ("", "", None))
        if (opponent, place) != (r[opponent_at], r[venue_at]):
            places.append("/".join(r[:4]))
        elif g[at("away_score")] == "":
            unscored.add((int(g[0]), int(g[1]), g[at("away")], g[at("home")]))
    for label, found in (("rows missing from player_games.csv.gz", missing),
                         ("duplicate player games", _duplicates(tuple(r[:4]) for r in rows)),
                         ("blank numbers in player_games.csv.gz", blank),
                         ("unknown team codes in player_games.csv.gz", teams),
                         ("points that differ from scored", wrong_points),
                         ("statistics that differ from player_week", wrong_values),
                         ("player games with another opponent or venue than games.csv", places)):
        if found:
            problems.append(f"{label}: {_some(found)}")
    latest = max(((int(r[0]), int(r[1])) for r in rows), default=("", ""))
    fact = dict(zip(ABOUT_HEADER, about[0])) if len(about) == 1 else {}
    if [fact.get(c) for c in ("data_season", "data_week", "player_rows", "game_rows")] != [
            str(v) for v in (*latest, len(rows), len(schedule))]:
        problems.append("about.csv does not agree with the two other files")
    # The workbook tells tables of different refreshes apart by these columns.
    in_rows = {tuple(r[points_at + 1:]) for r in rows}, {tuple(r[at(GAMES_FILE_HEADER[0]):]) for r in schedule}
    built = [fact.get("player_built_no", ""), fact.get("games_built_no", "")]
    if (in_rows != ({(str(latest[0]), built[0])}, {(as_number(fact.get("last_gameday", "")), built[1])})
            or not all(len(b) == 14 and b.isdigit() for b in built)
            or max(built) != as_number(fact.get("built_utc", ""))):
        problems.append("the columns about the files (built_no, data_season, last_day_no) do not agree with about.csv")
    summary = f"{len(rows)} player games and {len(schedule)} scheduled games"
    if unscored:
        names = "; ".join(f"{s} week {w} {a} at {h}" for s, w, a, h in sorted(unscored))
        summary += f"; {len(unscored)} game(s) with player statistics have no score in the schedule yet: {names}"
    return problems, summary, len(unscored)


def result(outcome: str, detail: str, severity: str = "advisory") -> GateResult:
    return GateResult(GATE_ID, GATE_NAME, severity, outcome, " ".join(detail.split()))


def _error_text(exc: Exception) -> str:
    """Published text: only our own messages are known to hold no machine path."""
    return str(exc) if isinstance(exc, WorkbookDataError) else type(exc).__name__


def league_active(config) -> bool:
    return any(league.name == LEAGUE_NAME for league in config.active_leagues)


# ---- used by run and check -----------------------------------------------------------------

def _read(folder: Path) -> dict[str, bytes]:
    return {f: (Path(folder) / f).read_bytes() for f in FILES if (Path(folder) / f).is_file()}


def run_step(stage: Stage, data_dir: Path, config, seasons: list[int], games: list[dict[str, str]],
             now: str) -> GateResult:
    """Build, check and stage the three files, or stage the last published copy of all three."""
    published = _read(data_dir)
    if not league_active(config):
        outcome, reason = "WARN", NO_LEAGUE
    else:
        try:
            metrics = scoring_metrics(config)
            files = build(read_players(stage.root, seasons, metrics), metrics, games, seasons[0], now, published)
            problems, summary, unscored = check_files(files, read_players(stage.root, seasons, metrics), metrics,
                                                      games, seasons[0])
        except Exception as exc:
            traceback.print_exc()
            outcome, reason = "FAIL", f"the files could not be built or checked ({_error_text(exc)})"
        else:
            if not problems:
                for relative, data in files.items():
                    stage.write(relative, data)
                return _record(stage, result("WARN" if unscored else "PASS", summary))
            outcome, reason = "FAIL", "; ".join(problems)
    if len(published) == len(FILES):                         # a part of them would not fit together
        for relative in FILES:
            stage.copy_in(Path(data_dir) / relative, relative)
        return _record(stage, result(outcome, f"{reason}; {KEPT}"))
    return _record(stage, result(outcome, f"{reason}; {NONE_PUBLISHED}"))


def _record(stage: Stage, r: GateResult) -> GateResult:
    stage.write_table(CHECK_FILE, CHECK_HEADER, [[r.gate_id, r.gate, r.severity, r.result, r.detail]])
    return r


def check_published(data_dir: Path, config, seasons: list[int]) -> GateResult:
    """The same check for the ``check`` command, without the schedule.

    It blocks, except when the last run said that it kept older files: those rightly differ from newer season files.
    """
    files = _read(data_dir)
    if not files:
        return result("WARN", NONE_PUBLISHED)
    if len(files) != len(FILES):
        return result("FAIL", f"missing: {', '.join(f for f in FILES if f not in files)}", "blocking")
    recorded = read_csv(Path(data_dir) / CHECK_FILE)
    if recorded and recorded[0].get("detail", "").endswith(KEPT):
        return result("WARN", f"the last run could not renew the files: {recorded[0]['detail']}")
    try:
        metrics = scoring_metrics(config)
        problems, summary, _ = check_files(files, read_players(Path(data_dir), seasons, metrics), metrics, None,
                                           seasons[0])
    except (WorkbookDataError, OSError, ValueError) as exc:
        return result("FAIL", f"the files could not be checked ({_error_text(exc)})", "blocking")
    if problems:
        return result("FAIL", "; ".join(problems), "blocking")
    return result("PASS", summary, "blocking")
