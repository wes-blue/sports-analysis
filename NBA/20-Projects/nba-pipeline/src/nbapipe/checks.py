"""The checks that decide whether an update may be published (TABLES.md section 4)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .settings import SPLITS

NAMES = ("Sources", "No duplicates", "One game a day", "No missing games", "Points add up",
         "Values in range", "No shrinking", "Second method")

# Which check a kind of source problem belongs to.
CHECK_OF_PROBLEM = {
    "player listed twice": "No duplicates",
    "two games on one date": "One game a day",
    "no statistics": "No missing games",
    "no player statistics": "No missing games",
    "no team statistics": "No missing games",
    "points mismatch": "Points add up",
    "incomplete team statistics": "Points add up",
    "not overtime": "Values in range",
    "missing overtime": "Values in range",
    "impossible value": "Values in range",
    "impossible player line": "Values in range",
    "impossible team line": "Values in range",
}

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
    notes: list[str] = field(default_factory=list)

    def fail(self, name: str, message: str) -> None:
        self.failures[name].append(message)

    @property
    def passed(self) -> int:
        return sum(not f for f in self.failures.values())

    @property
    def ok(self) -> bool:
        return self.passed == len(NAMES)

    def lines(self, limit: int = 20) -> list[str]:
        out = []
        for name, failures in self.failures.items():
            out.append(f"{'FAIL' if failures else 'PASS'}  {name}")
            out += [f"      {f}" for f in failures[:limit]]
            if len(failures) > limit:
                out.append(f"      and {len(failures) - limit} more")
        return out + [f"NOTE  {n}" for n in self.notes]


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
        elif c.startswith("fp_") or c.endswith(signed):
            low, high = -400.0, 400.0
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


def check_shrinking(checks: Checks, columns, tables, published: dict[str, list[dict[str, str]]]) -> None:
    """No season may have fewer games or box scores than at the last update. Player lines may fall by
    up to 1%, because the source sometimes removes a line it had wrongly added."""
    def counts(rows: list[dict[str, str]], column: str) -> Counter:
        total: Counter = Counter()
        for r in rows:
            if r.get("is_total", "1") == "1":
                total[r["season"]] += int(r[column] or 0)
        return total

    for table, column, allowed in (("seasons", "games", 0), ("team_seasons", "box_games", 0),
                                   ("player_seasons", "games", 0.01)):
        old_rows = published.get(table)
        if not old_rows:
            continue
        new = counts([dict(zip(columns[table], r)) for r in tables[table]], column)
        for season, before in counts(old_rows, column).items():
            if season in new and new[season] < before * (1 - allowed):
                checks.fail("No shrinking", f"{season}: {column} in {table} fell from {before} to {new[season]}")
