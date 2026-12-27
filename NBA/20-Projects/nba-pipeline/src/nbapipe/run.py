"""One update: find the seasons, download, clean, calculate, check and publish.

Every update recalculates all seasons. The files are small enough, and it means that nothing in the
published folder is ever trusted or carried over."""

from __future__ import annotations

import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import VERSION, checks as chk, clean, publish, second_method, settings, source, tables as tab

PUBLISHED, NOTHING_NEW, HELD = 0, 3, 4
ALL_ROWS = 10**9
NEW_ERROR = "New, not reviewed yet"
MAX_WITHOUT_POSITION = 0.01


@dataclass
class Options:
    data_dir: Path
    config_dir: Path
    today: date
    raw_dir: Path | None = None        # keep the downloads here; None = a temporary folder
    offline: bool = False              # use the files already in raw_dir
    dry_run: bool = False
    allow_fewer: bool = False          # skip the comparison with the last update


@dataclass
class Result:
    code: int
    checks: chk.Checks
    changed: list[str] = field(default_factory=list)
    message: str = ""


@dataclass
class Built:
    """What one season contributes."""
    season: int
    tables: dict[str, list[list[str]]]
    problems: list[clean.Problem]
    lines: int                         # player lines, and how many of them have no position
    no_position: int
    games_then: dict[str, int]         # games per team up to the date of the last update
    games_left: int                    # games of the schedule from today on
    names: dict[str, str]              # player ID -> the spelling in the latest game
    team_names: dict[str, tuple[str, str]]
    history: dict[tuple[str, str], list[int]]
    players: dict[str, tab.PlayerSeason] = field(default_factory=dict)       # this season and last season only
    team_days: dict[str, list[str]] = field(default_factory=dict)


def run(options: Options) -> Result:
    with tempfile.TemporaryDirectory(prefix="nba-") as temp:
        raw = options.raw_dir or Path(temp) / "raw"
        staged = Path(temp) / "staged"
        raw.mkdir(parents=True, exist_ok=True)
        staged.mkdir()
        return _Update(options, raw, staged).run()


def build_season(season: int, raw_dir: Path, config: settings.Config, current: int, today: date,
                 last_update: str) -> Built:
    rows = {kind: source.read(kind, season, raw_dir) for kind in settings.SEASON_SOURCES}
    s = clean.clean_season(season, rows["nba_schedule"], rows["player_box"], rows["team_box"], config)
    if not s.games:
        raise source.SourceError(f"{season} has no final games")
    out = {
        "player_seasons": tab.player_rows(s, config.scoring, monthly=False),
        "player_months": tab.player_rows(s, config.scoring, monthly=True),
        "team_seasons": tab.team_rows(s, monthly=False),
        "team_months": tab.team_rows(s, monthly=True),
        "defense_by_position": tab.defense_rows(s, config.scoring),
        "player_games": tab.player_game_rows(s, config.scoring),
        "seasons": [[str(season), settings.season_label(season), str(int(season == current)),
                     s.games[0].day.isoformat(), s.games[-1].day.isoformat(), str(len(s.games)),
                     publish.file_for("player_months", str(season)), settings.source_url("player_box", season)]],
    }
    if season == current:
        out["player_form"] = tab.player_form_rows(s, config.scoring)
        out["team_form"] = tab.team_form_rows(s)
        out["upcoming_games"] = tab.upcoming_rows(s.games, s.scheduled, s.teams, s.team_names, today)
        out["schedule"] = tab.schedule_rows(season, s.games + s.scheduled, s.team_names)
        out["teams"] = [[t, *n] for t, n in s.team_names.items()]
    overdue = [clean.Problem(season, g.game_id, g.day.isoformat(),
                             " at ".join(s.team_names[t][0] for t in reversed(g.ids)), "no result",
                             "the game should be over") for g in s.scheduled if g.day <= today - timedelta(days=2)]
    built = Built(season, out, s.problems + overdue, len(s.players), sum(not p.position for p in s.players),
                  Counter(t for g in s.games if g.day.isoformat() <= last_update for t in g.ids),
                  sum(g.day >= today for g in s.scheduled), {p.player_id: p.name for p in s.players}, s.team_names,
                  tab.history_totals(s))
    if season >= current - 1:
        built.players, built.team_days = tab.player_seasons(s), tab.regular_days(s)
    return built


class _Update:
    def __init__(self, options: Options, raw: Path, staged: Path):
        self.o, self.raw, self.staged = options, raw, staged
        self.config = settings.load_config(options.config_dir)
        self.columns = settings.table_columns(list(self.config.scoring))
        self.published = publish.read_published(options.data_dir, self.columns,
                                                ("status", "team_seasons", "player_seasons"))
        status = (self.published.get("status") or [{}])[0]
        self.last_update, self.published_season = status.get("data_through", ""), status.get("current_season", "")
        self.checks = chk.Checks()
        self.files: dict[tuple[int, str], source.SourceFile] = {}

    def run(self) -> Result:
        try:
            return self._run()
        except source.SourceError as e:
            self.checks.fail("Sources", str(e))
            return Result(HELD, self.checks, message="A source file cannot be used. Nothing was published.")

    def _run(self) -> Result:
        current = self._find_current_season()
        seasons = list(range(current - settings.SEASONS_KEPT + 1, current + 1))
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda t: self._fetch(*t), [
                (k, s) for s in seasons for k in settings.SEASON_SOURCES if (s, k) not in self.files]))
        tables = self._calculate(seasons, current)

        chk.check_tables(self.checks, self.columns, tables)
        if not self.o.allow_fewer:
            chk.check_shrinking(self.checks, self.columns, tables, self.published, self.games_then)
        if len(tables["teams"]) != len(settings.TEAM_IDS):
            self.checks.fail("Sources", f"{len(tables['teams'])} teams in the schedule instead of 30")
        names = publish.write_tables(self.staged, self.columns, tables)
        if self.checks.ok:
            self._second_method(seasons)

        if not self.checks.ok:
            return Result(HELD, self.checks, message="A check failed. Nothing was published.")
        changed = publish.changed_files(self.staged, self.o.data_dir, names)
        if not changed:
            return Result(NOTHING_NEW, self.checks, message="Nothing new since the last update.")
        if self.o.dry_run:
            return Result(PUBLISHED, self.checks, changed, "Dry run: all checks pass, nothing was published.")
        publish.replace_published(self.staged, self.o.data_dir, names)
        return Result(PUBLISHED, self.checks, changed, f"Published data through {tables['status'][0][1]}.")

    # -- seasons and downloads -------------------------------------------------------------------

    def _fetch(self, kind: str, season: int) -> None:
        """Get one file into the raw folder."""
        if self.o.offline:
            path = self.raw / settings.source_name(kind, season)
            if not path.is_file():
                raise source.NotPublished(f"{path.name} is not in the raw folder")
            self.files[season, kind] = source.describe(kind, season, path)
        else:
            self.files[season, kind] = source.fetch(kind, season, self.raw)

    def _find_current_season(self) -> int:
        """The newest season with a final game. Before its first game, a new season only
        supplies the schedule, the upcoming games and the rosters."""
        newest = settings.newest_possible_season(self.o.today)
        self.next_schedule: list[clean.Game] = []
        self.next_names: dict[str, tuple[str, str]] = {}
        try:
            self._fetch("nba_schedule", newest)
            games, names, _ = clean.clean_games(newest, source.read("nba_schedule", newest, self.raw), self.config.dates)
        except source.NotPublished:
            return newest - 1
        except source.SourceError as e:
            if self.published_season == str(newest) or self.o.offline:
                raise
            # Over the summer the new schedule may be empty or half written.
            self.checks.alerts.append(f"The schedule of {settings.season_label(newest)} cannot be used yet: {e}")
            self.files.pop((newest, "nba_schedule"), None)
            (self.raw / settings.source_name("nba_schedule", newest)).unlink(missing_ok=True)
            return newest - 1
        if any(g.final for g in games):
            return newest
        self.next_schedule, self.next_names = games, names
        del self.files[newest, "nba_schedule"]
        return newest - 1

    def _find_roster(self, now: Built) -> dict[str, clean.RosterPlayer] | None:
        """Who is on which team now: from the coming season's file while the schedule holds that season,
        otherwise from this season's. Never holds the update: None when neither counts."""
        latest_team = {pid: p.team_id for pid, p in now.players.items()}
        abbr = {t: n[0] for t, n in now.team_names.items()}
        for season in (now.season + 1, now.season) if self.next_schedule else (now.season,):
            try:
                self._fetch("rosters", season)
                roster = clean.clean_roster(source.read("rosters", season, self.raw), self.config)
                problem = clean.roster_problem(roster, latest_team, abbr)
                if problem:
                    raise source.SourceError(f"{settings.source_name('rosters', season)} {problem}")
                return roster
            except source.SourceError as e:
                self.files.pop((season, "rosters"), None)
                if season == now.season:
                    self.checks.alerts.append(f"No roster file can be used: {e}. Until it is back, fantasy_players.csv has "
                                              "only players with a game this season, on the team of their latest game.")
                elif not isinstance(e, source.NotPublished):
                    self.checks.alerts.append(f"The rosters of {settings.season_label(season)} cannot be used yet: {e}")
        return None

    # -- tables ----------------------------------------------------------------------------------

    def _calculate(self, seasons: list[int], current: int) -> dict[str, list[list[str]]]:
        with ProcessPoolExecutor() as pool:
            parts = list(pool.map(build_season, seasons, *zip(*[
                (self.raw, self.config, current, self.o.today, self.last_update) for s in seasons])))
        self.games_then = {str(part.season): part.games_then for part in parts} if self.last_update else {}
        tables: dict[str, list[list[str]]] = {t: [] for t in self.columns}
        for part in parts:
            for table, rows in part.tables.items():
                tables[table] += rows
            if part.no_position > MAX_WITHOUT_POSITION * part.lines:
                self.checks.fail("Values in range", f"{part.season}: {part.no_position} of {part.lines} player "
                                 "lines have no known position. The source may have new position labels.")
            elif part.no_position:
                self.checks.notes.append(f"{part.season}: {part.no_position} player lines without a position")
        last_day = max(r[4] for r in tables["seasons"])
        self._no_recent_games(last_day)
        self._no_games_left(parts[-1])
        tables["known_gaps"] = self._known_gaps(parts, last_day)
        self._second_ids(tables["player_seasons"], str(current))
        names = {pid: name for part in parts for pid, name in part.names.items()}        # the latest season wins
        self._one_name_per_player(tables, names)
        now, before = parts[-1], parts[-2]
        abbr = {t: n[0] for t, n in now.team_names.items()}
        tables["fantasy_players"] = tab.fantasy_player_rows(
            current, now.players, before.players, None if self.next_schedule else now.team_days,
            self._find_roster(now), names, abbr)
        tables["player_history"] = tab.history_rows(
            current, {pid: name for _, pid, name, *_ in tables["fantasy_players"]},
            [part.history for part in reversed(parts)], abbr)
        if self.next_schedule:
            tables["upcoming_games"] = tab.upcoming_rows([], self.next_schedule, [], self.next_names, self.o.today)
            tables["schedule"] = tab.schedule_rows(current + 1, self.next_schedule, self.next_names)
        tables["sources"] = [f.row() for f in self.files.values()]
        # A failed check means this row is never published, so it can state that all checks passed.
        tables["status"] = [[datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), last_day, str(current),
                             VERSION, str(len(chk.NAMES)), str(len(tables["known_gaps"]))]]
        return {t: tab.sorted_rows(t, self.columns[t], rows) for t, rows in tables.items()}

    def _no_recent_games(self, last_day: str) -> None:
        today = self.o.today
        in_season = (11, 1) <= (today.month, today.day) or (today.month, today.day) <= (6, 10)
        if in_season and (today - date.fromisoformat(last_day)).days > settings.MAX_DAYS_WITHOUT_GAMES:
            self.checks.alerts.append(f"There has been no new game since {last_day}. The source may have stopped updating.")

    def _no_games_left(self, current: Built) -> None:
        today = (self.o.today.month, self.o.today.day)
        if (today >= (11, 1) or today <= settings.LAST_DAY_WITH_GAMES_LEFT) and not current.games_left:
            self.checks.alerts.append("The schedule has no games left to play, although the season is not over.")

    def _second_ids(self, player_seasons: list[list[str]], current: str) -> None:
        """A player of this season who also appears under another ID would be split into two players."""
        cols = self.columns["player_seasons"]
        season, pid, name = cols.index("season"), cols.index("player_id"), cols.index("player")
        newest: dict[str, dict[str, str]] = defaultdict(dict)          # name -> ID -> newest season
        spelling = {}
        for r in player_seasons:
            key = r[name].casefold()
            newest[key][r[pid]] = max(r[season], newest[key].get(r[pid], ""))
            spelling[key] = r[name]
        for key, ids in newest.items():
            others = [i for i in ids if i not in self.config.id_fixes]          # those listed as their own ID
            if len(others) > 1 and max(ids.values()) == current:
                old, *_, new = sorted(others, key=lambda i: (ids[i], int(i)))
                self.checks.alerts.append(
                    f"{spelling[key]} has two IDs. If it is one player, add to config/player_id_fixes.csv: "
                    f"{new},{old},{spelling[key]} (another player of that name: {new},{new},{spelling[key]})")

    def _known_gaps(self, parts: list[Built], last_day: str) -> list[list[str]]:
        """Source errors to publish as known gaps. New ones fail their check, unless there are few.
        A game without a result is never more than an alert."""
        problems = [p for part in parts for p in part.problems]
        effects = {(k["game_id"], k["teams"], k["problem"]): k["effect"] for k in self.config.known_errors}
        new = clean.new_problems(problems, self.config.known_errors)
        per_date = defaultdict(set)
        for p in new:
            if p.kind != "no result":
                per_date[p.game_date].add(p.game_id)
        too_many = sum(map(len, per_date.values())) > settings.MAX_NEW_ERRORS
        waiting = [p.game_date for p in new if p.kind == "no result" and p.game_date >= last_day]
        if waiting:
            self.checks.alerts.append(f"Games since {min(waiting)} still have no result. The source may be late.")
        rows = []
        for p in problems:
            effect = effects.get((p.game_id, p.teams, p.kind))
            if p in new:
                if p.kind == "no result" and p.game_date >= last_day:
                    continue
                check, usual_effect = settings.PROBLEMS[p.kind]
                self.checks.new_errors.append(publish.csv_line(
                    [str(p.season), p.game_id, p.game_date, p.teams, p.kind, usual_effect]))
                if too_many or len(per_date[p.game_date]) > settings.MAX_NEW_ERRORS_PER_DATE:
                    if p.kind != "no result":
                        self.checks.fail(check, p.text())
                        continue
                self.checks.alerts.append(f"New source error: {p.text()}")
                effect = NEW_ERROR
            if effect is not None:
                rows.append([str(p.season), p.game_id, p.game_date, p.teams, p.kind, effect])
        for k in clean.gone_errors(problems, self.config.known_errors, {part.season for part in parts}):
            self.checks.notes.append(
                f"Fixed at the source, can leave known_source_errors.csv: {k['game_id']} {k['teams']} {k['problem']}")
        return [list(r) for r in dict.fromkeys(map(tuple, rows))]

    def _one_name_per_player(self, tables: dict[str, list[list[str]]], names: dict[str, str]) -> None:
        for table in ("player_seasons", "player_months", "player_form", "player_games"):
            pid, name = self.columns[table].index("player_id"), self.columns[table].index("player")
            for r in tables[table]:
                r[name] = names[r[pid]]

    def _second_method(self, seasons: list[int]) -> None:
        """Compare every row with separately written code."""
        with ProcessPoolExecutor() as pool:
            jobs = [pool.submit(second_method.verify, self.raw, self.staged, self.o.config_dir, [s], self.o.today,
                                sample=ALL_ROWS) for s in seasons]
            jobs.append(pool.submit(second_method.verify_history, self.staged, seasons))      # spans all seasons
            for job in jobs:
                for message in job.result():
                    self.checks.fail("Second method", message)
