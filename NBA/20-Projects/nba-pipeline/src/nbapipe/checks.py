"""The checks that decide whether an update may be published (TABLES.md section 4)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .settings import SPLITS

NAMES = ("Sources", "No duplicates", "One game a day", "No missing games", "Points add up",
         "Values in range", "No shrinking", "Second method")

KEYS = {
    "player_seasons": ("season", "season_type", "player_id", "team_id"),
    "player_months": ("season", "season_type", "year_month", "player_id", "team_id"),
    "player_form": ("player_id", "split"),
    "team_seasons": ("season", "season_type", "team_id"),
    "team_months": ("season", "season_type", "year_month", "team_id"),
    "team_form": ("team_id", "split"),
    "defense_by_position": ("season", "season_type", "team_id", "position"),
    "upcoming_games": ("game_id",),
    "seasons": ("season",),
    "teams": ("team_id",),
    "sources": ("season", "kind"),
    "known_gaps": ("game_id", "teams", "problem"),
}


@dataclass
class Checks:
    failures: dict[str, list[str]] = field(default_factory=lambda: {n: [] for n in NAMES})
    notes: list[str] = field(default_factory=list)      # for the log only
    alerts: list[str] = field(default_factory=list)     # someone should look, but the update goes on
    new_errors: list[str] = field(default_factory=list)  # lines for config/known_source_errors.csv

    def fail(self, name: str, message: str) -> None:
        self.failures[name].append(message)

    @property
    def passed(self) -> int:
        return sum(not f for f in self.failures.values())

    @property
    def ok(self) -> bool:
        return self.passed == len(NAMES)

    def lines(self, limit: int = 20) -> list[str]:
        def some(mark: str, texts: list[str], limit: int = limit) -> list[str]:
            more = [f"{mark}and {len(texts) - limit} more"] if len(texts) > limit else []
            return [mark + _one_line(t) for t in texts[:limit]] + more

        out = []
        for name, failures in self.failures.items():
            out += [f"{'FAIL' if failures else 'PASS'}  {name}", *some("      ", failures)]
        out += some("ALERT ", self.alerts) + some("NOTE  ", self.notes)
        if self.new_errors:
            out += ["To accept the source errors, add to config/known_source_errors.csv:",
                    *some("", self.new_errors, 2 * limit)]
        return out


def _one_line(text: str) -> str:
    """Messages quote the source, which must not be able to start a line of its own in the log."""
    return " ".join(text.split())


def check_tables(checks: Checks, columns: dict[str, list[str]], tables: dict[str, list[list[str]]]) -> None:
    """Keys are unique and every number is possible, whatever the calculation did."""
    for table, rows in tables.items():
        cols = columns[table]
        if any(len(r) != len(cols) for r in rows):
            checks.fail("Values in range", f"{table}: a row does not have {len(cols)} values")
            continue
        if table in KEYS:
            at = [cols.index(k) for k in KEYS[table]]
            twice = [k for k, n in Counter(tuple(r[i] for i in at) for r in rows).items() if n > 1]
            for k in twice[:5]:
                checks.fail("No duplicates", f"{table}: {' '.join(k)} appears more than once")
        _check_numbers(checks, table, cols, rows)
    _check_totals(checks, columns, tables)


def _check_numbers(checks: Checks, table: str, cols: list[str], rows: list[list[str]]) -> None:
    signed = ("margin_pg", "net_rtg", "plus_minus_pg", "last10_net_rtg")
    for i, c in enumerate(cols):
        if c.endswith("_pct") or c.endswith("_rate"):
            low, high = 0.0, 1.5 if c.endswith(("efg_pct", "ts_pct")) else 5.0 if c.endswith("ft_rate") else 1.0
        elif c.endswith(signed):
            low, high = -400.0, 400.0
        elif c.startswith("fp_"):
            continue                        # depends on the scoring file; the second method checks it
        elif c.endswith("_pg") or c.endswith("_rtg") or c == "pace":
            low, high = 0.0, 400.0
        elif c in ("games", "box_games", "wins", "losses", "starts", "minutes", "dd", "td"):
            low, high = 0.0, 1e6
        else:
            continue
        for r in rows:
            if r[i] == "":
                continue
            value = float(r[i])
            if not low <= value <= high:
                checks.fail("Values in range", f"{table}: {c} is {r[i]} in the row {' '.join(r[:9])}")
                break


def _check_totals(checks: Checks, columns, tables) -> None:
    """The tables agree with each other: months add up to seasons, and every player counts once."""
    def add_up(table: str, column: str, only: str | None) -> Counter:
        cols = columns[table]
        s, k, v = cols.index("season"), cols.index("season_type"), cols.index(column)
        flag = cols.index(only) if only else None
        total: Counter = Counter()
        for r in tables[table]:
            if flag is None or r[flag] == "1":
                total[r[s], r[k]] += int(r[v])
        return total

    for months, seasons, only, names in (
            ("player_months", "player_seasons", "is_total", ("games", "minutes", "starts", "dd", "td")),
            ("team_months", "team_seasons", None, ("games", "wins", "losses", "box_games"))):
        for c in names:
            if add_up(months, c, only) != add_up(seasons, c, only):
                checks.fail("Values in range", f"{c} in {months} do not add up to {seasons}")
    for table in ("player_form", "team_form"):
        cols = columns[table]
        bad = {r[cols.index("split")] for r in tables[table]} - set(SPLITS)
        if bad:
            checks.fail("Values in range", f"{table}: unknown split {bad}")


def check_shrinking(checks: Checks, columns, tables, published: dict[str, list[dict[str, str]]],
                    games_then: dict[str, dict[str, int]]) -> None:
    """Nothing published before may be missing now. `games_then` holds each season's games per team up to
    the date of the last update, so that new games cannot hide lost ones. Player lines may fall by up to
    1%, because the source sometimes removes a line it had wrongly added."""
    new = {t: [dict(zip(columns[t], r)) for r in tables[t]] for t in tables}

    old_status, status = (published.get("status") or [None])[0], new["status"][0]
    for c in ("current_season", "data_through") if old_status else ():
        if status[c] < old_status[c]:
            checks.fail("Sources", f"{c} went back from {old_status[c]} to {status[c]}")

    def counts(rows: list[dict[str, str]], column: str) -> Counter:
        total: Counter = Counter()
        for r in rows:
            if r.get("is_total", "1") == "1":
                total[r["season"]] += int(r[column])
        return total

    before: Counter = Counter()
    team_names: dict[str, str] = {}
    for r in published.get("team_seasons", []):
        if r["season"] in games_then and r["team"] != "LEAGUE":
            before[r["season"], r["team_id"]] += int(r["games"])
            team_names[r["team_id"]] = r["team"]
    lost: dict[str, list[str]] = {}
    for (season, team), games in before.items():
        now = games_then[season].get(team, 0)
        if now < games:
            lost.setdefault(season, []).append(f"{team_names[team]} {now} instead of {games}")
    for season, teams in lost.items():
        checks.fail("No shrinking", f"{season}: games are missing since the last update: {', '.join(teams[:6])}")

    for table, column, allowed in (("team_seasons", "box_games", 0), ("player_seasons", "games", 0.01)):
        now_counts = counts(new[table], column)
        for season, games in counts(published.get(table, []), column).items():
            if season in games_then and now_counts[season] < games * (1 - allowed):
                checks.fail("No shrinking",
                            f"{season}: {column} in {table} fell from {games} to {now_counts[season]}")
