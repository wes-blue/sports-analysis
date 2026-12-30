"""The checks that decide whether an update may be published (TABLES.md section 4)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .settings import GAME_STATS, HISTORY_PARTS, HISTORY_STATS, SPLITS, TEAM_GAME_STATS, TEAM_STATS

NAMES = ("Sources", "No duplicates", "One game a day", "No missing games", "Points add up",
         "Values in range", "No shrinking", "Second method")

KEYS = {
    "player_seasons": ("season", "season_type", "player_id", "team_id"),
    "player_months": ("season", "season_type", "year_month", "player_id", "team_id"),
    "player_form": ("player_id", "split"),
    "team_seasons": ("season", "season_type", "team_id"),
    "team_months": ("season", "season_type", "year_month", "team_id"),
    "team_form": ("team_id", "split"),
    "team_games": ("game_id", "team_id"),
    "defense_by_position": ("season", "season_type", "team_id", "position"),
    "player_games": ("season", "game_id", "player_id"),
    "upcoming_games": ("game_id",),
    "schedule": ("game_id",),
    "fantasy_players": ("player_id",),
    "player_history": ("player_id", "split"),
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
        elif c in GAME_STATS or c in TEAM_GAME_STATS:
            low, high = -400.0, 400.0       # a source error in a single game is published with an alert (clean.py)
        elif c.startswith(("now_", "past")):
            low, high = -400.0, 1e5         # against one opponent, a total can be a single game
        elif c.startswith("mix_"):
            low, high = 0.0, 400.0
        elif c in ("starter", "final", "neutral_site"):
            low, high = 0.0, 1.0
        elif c in ("game_no", "missed", "last_season_games"):
            low, high = 0.0, 120.0
        elif c.endswith("_score"):
            low, high = 1.0, 400.0
        else:
            continue
        wrong = {v for v in {r[i] for r in rows} if v and not low <= float(v) <= high}
        if wrong:
            row = next(r for r in rows if r[i] in wrong)
            checks.fail("Values in range", f"{table}: {c} is {row[i]} in the row {' '.join(row[:9])}")


def _check_totals(checks: Checks, columns, tables) -> None:
    """The tables agree with each other: months and single games add up to seasons, and every player counts once."""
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
    _check_games(checks, columns, tables)
    _check_team_games(checks, columns, tables)
    _check_history(checks, columns, tables)
    for table in ("player_form", "team_form"):
        cols = columns[table]
        bad = {r[cols.index("split")] for r in tables[table]} - set(SPLITS)
        if bad:
            checks.fail("Values in range", f"{table}: unknown split {bad}")


def _check_games(checks: Checks, columns, tables) -> None:
    """Every player's games add up to the player's season, and the schedule has every final game."""
    cols = columns["player_seasons"]
    key = [cols.index(c) for c in ("season", "season_type", "player_id")]
    values = [cols.index(c) for c in ("games", "minutes", "starts", "dd", "td")]
    total = cols.index("is_total")
    seasons = {tuple(r[i] for i in key): [int(r[i]) for i in values]
               for r in tables["player_seasons"] if r[total] == "1"}

    cols = columns["player_games"]
    season, kind, pid, minutes, starter = (cols.index(c) for c in ("season", "season_type", "player_id", "min", "starter"))
    tens = [cols.index(c) for c in ("pts", "reb", "ast", "stl", "blk")]
    games: dict[tuple, list[int]] = {}
    for r in tables["player_games"]:
        t = games.setdefault((r[season], r[kind], r[pid]), [0] * 5)
        over = sum(int(r[i]) >= 10 for i in tens)
        t[0] += 1
        t[1] += int(r[minutes])
        t[2] += r[starter] == "1"
        t[3] += over > 1
        t[4] += over > 2
    wrong = sorted(k for k in seasons.keys() | games.keys() if seasons.get(k) != games.get(k))
    for k in wrong[:5]:
        checks.fail("Values in range", f"player_games do not add up to player_seasons for {' '.join(k)}")

    cols = columns["schedule"]
    final = Counter(r[cols.index("season")] for r in tables["schedule"] if r[cols.index("final")] == "1")
    cols = columns["seasons"]
    for r in tables["seasons"]:
        if r[cols.index("season")] in final and int(r[cols.index("games")]) != final[r[cols.index("season")]]:
            checks.fail("Values in range", "schedule and seasons do not have the same number of final games")


def _check_team_games(checks: Checks, columns, tables) -> None:
    """Both teams of a game tell the same story, and the games of a team add up to its row of team_seasons."""
    rows = [dict(zip(columns["team_games"], r)) for r in tables["team_games"]]
    if rows != sorted(rows, key=lambda r: (r["game_date"], int(r["game_id"]), int(r["team_id"]))):
        checks.fail("Values in range", "team_games is not in order of date, game and team")

    swapped = {"team_id": "opponent_id", "team": "opponent", "team_score": "opponent_score"}
    swapped |= {b: a for a, b in swapped.items()}
    sides = {"HOME": "AWAY", "AWAY": "HOME", "NEUTRAL": "NEUTRAL"}
    games: dict[str, list[dict[str, str]]] = {}
    for r in rows:
        games.setdefault(r["game_id"], []).append(r)
        if not _possible_totals(r):
            checks.fail("Values in range", f"team_games: impossible totals for {r['team']} in game {r['game_id']}")
    groups: dict[tuple, list[tuple[dict, dict]]] = {}          # the rows of a team, each with the opponent's
    for gid, two in games.items():
        same = [c for c in two[-1] if c not in TEAM_GAME_STATS or c == "minutes"]        # the other totals are a team's own
        mirrored = {c: two[-1][swapped.get(c, c)] for c in same} | {"home_away": sides.get(two[-1]["home_away"], "?")}
        if len(two) != 2 or {c: two[0][c] for c in same} != mirrored:
            checks.fail("Values in range", f"team_games: the rows of game {gid} are not two that mirror each other")
        for own, opponent in zip(two, two[::-1]):
            for team in (own["team_id"], "0"):
                groups.setdefault((own["season"], own["season_type"], team), []).append((own, opponent))

    cols = columns["team_seasons"]
    at = [cols.index(c) for c in ("season", "season_type", "team_id")]
    seasons = {tuple(r[i] for i in at): dict(zip(cols, r)) for r in tables["team_seasons"]}
    wrong = {}
    for k in sorted(seasons.keys() | groups.keys()):
        expected, published = _season_of(groups.get(k, [])), seasons.get(k, {})
        wrong[k] = [c for c in TEAM_STATS if not _same(c, published.get(c, "missing"), expected[c])]
    for k in [k for k, names in wrong.items() if names][:5]:
        checks.fail("Values in range", f"team_games do not add up to team_seasons for {' '.join(k)}: {', '.join(wrong[k][:5])}")


def _possible_totals(r: dict[str, str]) -> bool:
    """A row of team_games has all of its totals or none. Only points in the paint and the like may be blank alone."""
    *box, paint, fastbreak, off_turnovers = [r[c] for c in TEAM_GAME_STATS]
    extras = [int(v) for v in (paint, fastbreak, off_turnovers) if v]
    if "" in box:
        return not any(box) and not extras
    minutes = int(r["minutes"])
    return (minutes >= 48 and (minutes - 48) % 5 == 0 and int(r["reb"]) == int(r["oreb"]) + int(r["dreb"])
            and all(0 <= v <= int(r["team_score"]) for v in extras))


def _season_of(games: list[tuple[dict[str, str], dict[str, str]]]) -> dict[str, float | None]:
    """The statistics of team_seasons, calculated again from rows of team_games and the opponents' rows."""
    box = [pair for pair in games if pair[0]["minutes"]]
    n = len(box)
    wins = sum(int(own["team_score"]) > int(own["opponent_score"]) for own, _ in games)

    def share(top: float, bottom: float, times: float = 1) -> float | None:
        return times * top / bottom if bottom else None

    def add_up(side: int) -> dict[str, float]:
        return {c: sum(int(pair[side][c] or 0) for pair in box) for c in ("team_score", *TEAM_GAME_STATS)}

    total, other = add_up(0), add_up(1)
    possessions = sum(t["fga"] - t["oreb"] + t["tov"] + 0.44 * t["fta"] for t in (total, other)) / 2
    scored, allowed = total["team_score"], other["team_score"]
    result = {
        "games": len(games), "wins": wins, "losses": len(games) - wins, "box_games": n,
        "pts_pg": share(scored, n), "opp_pts_pg": share(allowed, n), "margin_pg": share(scored - allowed, n),
        "pace": share(possessions, total["minutes"], 48), "off_rtg": share(scored, possessions, 100),
        "def_rtg": share(allowed, possessions, 100), "net_rtg": share(scored - allowed, possessions, 100)}
    for prefix, side, t, o in (("", 0, total, other), ("opp_", 1, other, total)):
        result |= {f"{prefix}{c}_pg": share(t[c], n) for c in ("reb", "oreb", "ast", "stl", "blk", "tov", "fg3m", "fg3a", "fta")}
        result |= {f"{prefix}{c}_pg": share(t[c], sum(pair[side][c] != "" for pair in box))
                   for c in ("paint_pts", "fastbreak_pts", "pts_off_tov")}
        result |= {f"{prefix}{c}": v for c, v in {
            "fg_pct": share(t["fgm"], t["fga"]), "fg3_pct": share(t["fg3m"], t["fg3a"]), "ft_pct": share(t["ftm"], t["fta"]),
            "efg_pct": share(t["fgm"] + 0.5 * t["fg3m"], t["fga"]),
            "ts_pct": share(t["team_score"], 2 * (t["fga"] + 0.44 * t["fta"])), "tov_rate": share(t["tov"], possessions),
            "oreb_rate": share(t["oreb"], t["oreb"] + o["dreb"]), "ft_rate": share(t["ftm"], t["fga"])}.items()}
    return result


def _same(column: str, published: str, expected: float | None) -> bool:
    """A published figure is the expected one, rounded."""
    if expected is None or published in ("", "missing"):
        return expected is None and published == ""
    return abs(float(published) - expected) <= (0.5e-4 if column.endswith(("_pct", "_rate")) else 0.5e-2) + 1e-9


def _check_history(checks: Checks, columns, tables) -> None:
    """The totals of every player of fantasy_players are those of the player's single games."""
    cols = columns["player_games"]
    season, pid, where, opponent = (cols.index(c) for c in ("season", "player_id", "home_away", "opponent_id"))
    tens = [cols.index(c) for c in ("pts", "reb", "ast", "stl", "blk")]
    stats = [cols.index(c) for c in HISTORY_STATS if c not in ("dd", "td")]
    cols = columns["fantasy_players"]
    now = {r[cols.index("player_id")]: int(r[cols.index("season")]) for r in tables["fantasy_players"]}
    abbr = {team_id: team for team_id, team, _ in tables["teams"]}
    width = 1 + len(HISTORY_STATS)
    expected: dict[tuple, list[int]] = {}
    for r in tables["player_games"]:
        if r[pid] not in now:
            continue
        ago = now[r[pid]] - int(r[season])
        over = sum(int(r[i]) >= 10 for i in tens)
        line = [1, *(int(r[i]) for i in stats), int(over > 1), int(over > 2)]
        for split in ("ALL", r[where], abbr.get(r[opponent], "?")):
            total = expected.setdefault((r[pid], split), [0] * width * len(HISTORY_PARTS))
            for part, (first, last) in enumerate(HISTORY_PARTS.values()):
                if first <= ago <= last:
                    for i, v in enumerate(line, part * width):
                        total[i] += v
    expected = {k: total for k, total in expected.items() if k[1] != "NEUTRAL"}
    history = {(r[1], r[3]): [int(v) for v in r[4:]] for r in tables["player_history"]}
    wrong = sorted(k for k in history.keys() | expected.keys() if history.get(k) != expected.get(k))
    for player, split in wrong[:5]:
        checks.fail("Values in range", f"player_history does not agree with player_games for {player} {split}")


def check_shrinking(checks: Checks, columns, tables, published: dict[str, list[dict[str, str]]],
                    games_then: dict[str, dict[str, int]]) -> None:
    """Nothing published before may be missing now. `games_then` holds each season's games per team up to
    the date of the last update, so that new games cannot hide lost ones. Player lines may fall by up to
    1%, because the source sometimes removes a line it had wrongly added."""
    new = {t: [dict(zip(columns[t], r)) for r in tables[t]] for t in ("status", "team_seasons", "player_seasons")}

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
