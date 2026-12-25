"""One update: find the seasons, download, clean, calculate, check and publish."""

from __future__ import annotations

import tempfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

from . import VERSION, checks as chk, clean, publish, settings, source, tables as tab

PUBLISHED, NOTHING_NEW, HELD = 0, 3, 4
SEASON_TABLES = ("player_seasons", "player_months", "team_seasons", "team_months", "defense_by_position")
ALL_ROWS = 10**9


@dataclass
class Options:
    data_dir: Path
    config_dir: Path
    today: date
    raw_dir: Path | None = None        # keep the downloads here; None = a temporary folder
    offline: bool = False              # use the files already in raw_dir
    full: bool = False                 # recalculate every season
    dry_run: bool = False


@dataclass
class Result:
    code: int
    checks: chk.Checks
    built: list[int] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    message: str = ""


@dataclass
class Built:
    """What one season contributes."""
    season: int
    tables: dict[str, list[list[str]]]
    problems: list[clean.Problem]
    no_position: int


def run(options: Options) -> Result:
    with tempfile.TemporaryDirectory(prefix="nba-") as temp:
        raw = options.raw_dir or Path(temp) / "raw"
        staged = Path(temp) / "staged"
        raw.mkdir(parents=True, exist_ok=True)
        staged.mkdir()
        return _Update(options, raw, staged).run()


def build_season(season: int, raw_dir: Path, config: settings.Config, current: bool, today: date) -> Built:
    rows = {kind: source.read(kind, season, raw_dir) for kind in settings.SOURCES}
    s = clean.clean_season(season, rows["nba_schedule"], rows["player_box"], rows["team_box"], config)
    if not s.games:
        raise source.SourceError(f"{season} has no final games")
    out = {
        "player_seasons": tab.player_rows(s, config.scoring, monthly=False),
        "player_months": tab.player_rows(s, config.scoring, monthly=True),
        "team_seasons": tab.team_rows(s, monthly=False),
        "team_months": tab.team_rows(s, monthly=True),
        "defense_by_position": tab.defense_rows(s, config.scoring),
        "seasons": [[str(season), settings.season_label(season), str(int(current)),
                     s.games[0].day.isoformat(), s.games[-1].day.isoformat(), str(len(s.games)),
                     publish.file_for("player_months", str(season)), settings.source_url("player_box", season)]],
    }
    if current:
        out["player_form"] = tab.player_form_rows(s, config.scoring)
        out["team_form"] = tab.team_form_rows(s)
        out["upcoming_games"] = tab.upcoming_rows(s.games, s.scheduled, s.teams, s.team_names, today)
        out["teams"] = [[t, *n] for t, n in s.team_names.items()]
    return Built(season, out, s.problems, sum(clean.positions_unknown(s.players).values()))


class _Update:
    def __init__(self, options: Options, raw: Path, staged: Path):
        self.o, self.raw, self.staged = options, raw, staged
        self.config = settings.load_config(options.config_dir)
        self.columns = settings.table_columns(list(self.config.scoring))
        self.published = publish.read_published(options.data_dir, self.columns)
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
        build = self._download(seasons, current)
        tables = self._calculate(seasons, build, current)

        chk.check_tables(self.checks, self.columns, tables)
        chk.check_shrinking(self.checks, self.columns, tables, self.published)
        if len(tables["teams"]) != len(settings.TEAM_IDS):
            self.checks.fail("Sources", f"{len(tables['teams'])} teams in the schedule instead of 30")

        # Written with the count the update must reach: a failed check means it is never published.
        tables["status"] = [[
            datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            next(r for r in tables["seasons"] if r[0] == str(current))[4], str(current), VERSION,
            str(len(chk.NAMES)), str(len(tables["known_gaps"])), self.config.fingerprint]]
        names = publish.write_tables(self.staged, self.columns, tables)
        if self.checks.ok:
            self._second_method(build)

        if not self.checks.ok:
            return Result(HELD, self.checks, build, message="A check failed. Nothing was published.")
        changed = publish.changed_files(self.staged, self.o.data_dir, names)
        if not changed:
            return Result(NOTHING_NEW, self.checks, build, message="Nothing new since the last update.")
        if self.o.dry_run:
            return Result(PUBLISHED, self.checks, build, changed, "Dry run: all checks pass, nothing was published.")
        publish.replace_published(self.staged, self.o.data_dir, names)
        return Result(PUBLISHED, self.checks, build, changed, f"Published data through {tables['status'][0][1]}.")

    # -- seasons and downloads -------------------------------------------------------------------

    def _fetch(self, kind: str, season: int, unless: dict[str, str] | None = None) -> bool:
        """Get one file into the raw folder. False when it is the one used last time."""
        if self.o.offline:
            path = self.raw / settings.source_name(kind, season)
            if not path.is_file():
                raise source.NotPublished(f"{path.name} is not in the raw folder")
            found: source.SourceFile | None = source.describe(kind, season, path)
        else:
            found = source.fetch(kind, season, self.raw, unless)
        if found is None:
            return False
        self.files[season, kind] = found
        return True

    def _find_current_season(self) -> int:
        """The newest season with a final game. Before its first game, a new season only
        supplies the list of upcoming games."""
        newest = settings.newest_possible_season(self.o.today)
        self.next_schedule: list[clean.Game] = []
        self.next_names: dict[str, tuple[str, str]] = {}
        try:
            self._fetch("nba_schedule", newest)
        except source.NotPublished:
            return newest - 1
        games, names = clean.clean_games(newest, source.read("nba_schedule", newest, self.raw))
        if any(g.final for g in games):
            return newest
        self.next_schedule, self.next_names = games, names
        del self.files[newest, "nba_schedule"]
        return newest - 1

    def _download(self, seasons: list[int], current: int) -> list[int]:
        """Download what changed. Returns the seasons to recalculate; the others keep their rows."""
        last: dict[int, dict[str, dict[str, str]]] = {}
        for r in self.published.get("sources", []):
            last.setdefault(int(r["season"]), {})[r["kind"]] = r
        status = (self.published.get("status") or [{}])[0]
        reuse = (not self.o.full and not self.o.offline
                 and all(t in self.published for t in SEASON_TABLES + ("seasons", "known_gaps"))
                 and status.get("pipeline_version") == VERSION
                 and status.get("settings_fingerprint") == self.config.fingerprint)
        have = {r["season"] for r in self.published.get("seasons", [])} if reuse else set()

        def known(season: int, kind: str) -> dict[str, str] | None:
            if season == current or str(season) not in have or set(last.get(season, {})) != set(settings.SOURCES):
                return None
            return last[season][kind]

        todo = [(s, k) for s in seasons for k in settings.SOURCES if (s, k) not in self.files]
        with ThreadPoolExecutor(4) as pool:
            new = dict(zip(todo, pool.map(lambda t: self._fetch(t[1], t[0], known(*t)), todo)))
            build = sorted({s for (s, _), is_new in new.items() if is_new} | {current})
            rest = [t for t, is_new in new.items() if not is_new and t[0] in build]
            list(pool.map(lambda t: self._fetch(t[1], t[0]), rest))
        self.last_sources = last
        return build

    # -- tables ----------------------------------------------------------------------------------

    def _calculate(self, seasons: list[int], build: list[int], current: int) -> dict[str, list[list[str]]]:
        with ProcessPoolExecutor() as pool:
            parts = list(pool.map(build_season, build, *zip(*[
                (self.raw, self.config, s == current, self.o.today) for s in build])))
        tables: dict[str, list[list[str]]] = {
            t: [] for t in self.columns if t not in ("status",)}
        for part in parts:
            for table, rows in part.tables.items():
                tables[table] += rows
            if part.no_position:
                self.checks.notes.append(f"{part.season}: {part.no_position} player lines without a position")
        self._known_gaps(parts, tables)
        for season in set(seasons) - set(build):
            for table in SEASON_TABLES + ("seasons", "known_gaps"):
                tables[table] += [list(r.values()) for r in self.published[table] if r["season"] == str(season)]
        self._is_current(tables["seasons"], current)
        self._one_name_per_player(tables)
        if self.next_schedule:
            tables["upcoming_games"] = tab.upcoming_rows([], self.next_schedule, [], self.next_names, self.o.today)
        for season in seasons:
            for kind in settings.SOURCES:
                f = self.files.get((season, kind))
                tables["sources"].append(f.row() if f else list(self.last_sources[season][kind].values()))
        return {t: tab.sorted_rows(t, self.columns[t], rows) for t, rows in tables.items()}

    def _known_gaps(self, parts: list[Built], tables: dict[str, list[list[str]]]) -> None:
        known = self.config.known_errors
        problems = [p for part in parts for p in part.problems]
        new = clean.new_problems(problems, known)
        gone = clean.gone_errors(problems, known, {p.season for p in parts})
        for k in gone:
            self.checks.notes.append(
                f"Fixed at the source, can leave known_source_errors.csv: {k['game_id']} {k['teams']} {k['problem']}")
        accept = len({p.game_id for p in new}) <= settings.MAX_NEW_SOURCE_ERRORS
        for p in new:
            if accept:
                self.checks.notes.append(f"New source error, published anyway: {p.text()}")
                tables["known_gaps"].append([str(p.season), p.game_id, p.game_date, p.teams, p.kind,
                                             "New, not reviewed yet"])
            else:
                self.checks.fail(chk.CHECK_OF_PROBLEM[p.kind], p.text())
        built = {str(p.season) for p in parts}
        tables["known_gaps"] += [[k[c] for c in settings.KNOWN_ERRORS] for k in known
                                 if k["season"] in built and k not in gone]

    def _is_current(self, rows: list[list[str]], current: int) -> None:
        at = self.columns["seasons"].index("is_current")
        for r in rows:
            r[at] = str(int(r[0] == str(current)))

    def _one_name_per_player(self, tables: dict[str, list[list[str]]]) -> None:
        latest: dict[str, tuple[int, str]] = {}
        cols = self.columns["player_seasons"]
        pid, name, kind = cols.index("player_id"), cols.index("player"), cols.index("season_type")
        order = {t: i for i, t in enumerate(("REG", "CUP", "PLAYIN", "POST"))}
        for r in tables["player_seasons"]:
            when = (int(r[0]), order[r[kind]])
            if r[pid] not in latest or when > latest[r[pid]][0]:
                latest[r[pid]] = (when, r[name])
        for table in ("player_seasons", "player_months", "player_form"):
            pid, name = self.columns[table].index("player_id"), self.columns[table].index("player")
            for r in tables[table]:
                r[name] = latest[r[pid]][1]

    def _second_method(self, build: list[int]) -> None:
        """Compare every row of the calculated seasons with separately written code."""
        from . import second_method
        with ProcessPoolExecutor() as pool:
            jobs = [pool.submit(second_method.verify, self.raw, self.staged, self.o.config_dir, [s], self.o.today,
                                sample=ALL_ROWS)
                    for s in build]
            for job in jobs:
                for message in job.result():
                    self.checks.fail("Second method", message)
