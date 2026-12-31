"""Every number on the Trends sheet, and what its two charts draw, against a separate calculation from the published files.

The cases of all sheets (cases.py) run here too. The ones below are only for this sheet: filters, and what can be wrong with them.
"""

import random
import re
import shutil
import zipfile
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context

import openpyxl
import pytest

import fill
import games
import marks
from cases import ABBR, CASES, CENTER, NOW, PLAYER_IDS, RETIRED, SEASONS, T, TEAM_IDS, row_of, same, typed_points
from conftest import Case
from nbaworkbook.queries import OWN as MY_POINTS, PLAYER_GAMES
from nbaworkbook.sheets import data, trends
from nbaworkbook.sheets.stats import MONTHS, PLAYER_TRENDS, TEAM_TRENDS

DEFAULTS = ("LeBron James", "Stephen Curry", "Kevin Durant")
FAR = 10 ** 9
FILTERS = {"TrendWhere": ("home_away", {"Home": "HOME", "Away": "AWAY"}), "TrendAgainst": ("opponent", {n: ABBR[i] for n, i in TEAM_IDS.items()}),
           "TrendStarted": ("starter", {"Yes": 1, "No": 0}), "TrendResult": ("result", {"Won": "W", "Lost": "L"})}
TEAM_FILTERS = {**FILTERS, "TrendAgainst": ("opponent_id", TEAM_IDS)}       # "TrendStarted" is only for players
TEAMS = list(TEAM_IDS)
TEAM_FILE = {(r["game_id"], r["team_id"]): {c: fill.typed(c, v) for c, v in r.items()} for r in fill.read(fill.DATA / "team_games.csv")}
NO_BOX = next(n for n, i in TEAM_IDS.items() if any(r["minutes"] is None and r["season_type"] == "REG" and r["home_away"] == "HOME" for (_, t), r in TEAM_FILE.items() if t == i))
_neutral = [r["team_id"] for r in TEAM_FILE.values() if r["home_away"] == "NEUTRAL" and r["season_type"] == "REG" and r["season"] >= NOW - 2]
NEUTRAL = next(n for n, i in TEAM_IDS.items() if i == max(sorted(set(_neutral)), key=_neutral.count))
_late = [r["team_id"] for r in TEAM_FILE.values() if (r["minutes"] or 0) > 48 and r["season_type"] == "REG" and r["season"] >= NOW - 1]
OVERTIME = next(n for n, i in TEAM_IDS.items() if i == max(sorted(set(_late)), key=_late.count))


def _players() -> tuple[str, str]:
    """The player with the most games in ten seasons, and one who started some games last season and came off the bench in others."""
    played, starts = {}, {}
    for r in T["PlayerSeasons"]:
        if r["is_total"] == 1:
            played[r["player"]] = played.get(r["player"], 0) + r["games"]
            if r["season"] == NOW - 1 and r["season_type"] == "REG":
                starts[r["player"]] = min(r["starts"], r["games"] - r["starts"])
    now = {r["player"] for r in T["FantasyPlayers"]}
    return max(now & played.keys(), key=played.get), max(now & starts.keys(), key=starts.get)


MOST, SOMETIMES = _players()
# "order" of PlayerGames: "apart" puts thousands of rows between the games of each player
OWN = {
    "all four filters": {"TrendWhere": "Home", "TrendAgainst": "Memphis Grizzlies", "TrendStarted": "Yes", "TrendResult": "Won",
                         "TrendStat2": "Efficiency", "TrendNumber": 24.5, "TrendRolling": 5, "TrendReference": "NBA average"},
    "started, lost": {"TrendPick1": SOMETIMES, "TrendPick2": CENTER, "TrendStat": "True shooting %", "TrendStat2": "Effective field goal %",
                      "TrendStarted": "Yes", "TrendResult": "Lost", "TrendNumber": 0.6, "TrendRolling": 20, "TrendToPick": SEASONS[NOW - 1], "order": "sorted"},
    "playoffs away per 36": {"HistorySeasons": 10, "TrendPick1": MOST, "TrendPick3": "", "TrendGames": "Playoffs", "TrendWhere": "Away", "TrendPer": "36 minutes",
                             "TrendStat": "Rebounds", "TrendStat2": "Free throw %", "TrendNumber": 7, "order": "apart"},
    "off the bench": {"HistorySeasons": 10, "TrendPick1": SOMETIMES, "TrendPick2": MOST, "TrendStarted": "No", "TrendStat": "Fantasy points",
                      "TrendStat2": "Three-point %", "TrendPer": "36 minutes", "TrendFromPick": SEASONS[NOW - 9], "order": "apart",
                      "ScoringPick": MY_POINTS} | typed_points(fill.MINE),
    "counts": {"TrendPick1": CENTER, "TrendResult": "Won", "TrendStat": "Games played", "TrendStat2": "Double-doubles", "TrendNumber": 1, "TrendWhere": ""},
    "double-doubles": {"TrendPick1": CENTER, "TrendResult": "Won", "TrendStat": "Double-doubles", "TrendStat2": "Games played", "TrendNumber": 1},
    "nothing fits": {"TrendWhere": "Here", "TrendAgainst": "Nobody", "TrendNumber": "24,5", "TrendRolling": 7, "TrendStat": "Points", "order": "sorted"},
    "not loaded": {"HistorySeasons": 3, "TrendPick1": RETIRED, "TrendPick2": CENTER, "TrendAgainst": TEAMS[9], "TrendStat": "Plus/minus", "TrendRolling": ""},
    "old seasons": {"HistorySeasons": 3, "TrendFromPick": SEASONS[NOW - 8], "TrendToPick": SEASONS[NOW - 6], "TrendResult": "Won"},
    "teams with a filter": {"TrendKind": "Teams", "TrendPick1": TEAMS[4], "TrendPick2": TEAMS[5], "TrendPick3": TEAMS[6], "TrendWhere": "Home",
                            "TrendStat": "Losses", "TrendNumber": 3, "TrendReference": "NBA average"},
    "teams, overtime": {"TrendKind": "Teams", "TrendPick1": OVERTIME, "TrendPick2": TEAMS[2], "TrendPick3": "", "TrendStat": "Pace", "TrendStat2": "Net rating",
                        "TrendNumber": 100, "TrendRolling": 5, "TrendReference": "NBA average", "TrendStarted": "Yes"},
    "teams, playoffs": {"TrendKind": "Teams", "TrendPick1": "Boston Celtics", "TrendPick2": "Miami Heat", "TrendPick3": "Denver Nuggets", "TrendGames": "Playoffs",
                        "TrendWhere": "Away", "TrendResult": "Won", "TrendStat": "Offensive rebound %", "TrendStat2": "Turnover % forced", "TrendNumber": 0.3, "TrendStarted": "No", "order": "sorted"},
    # The file has no points in the paint in 2017-18, and one game of that season has no statistics at all
    "teams, not in the file": {"TrendKind": "Teams", "TrendPick1": NO_BOX, "TrendPick2": "", "TrendPick3": TEAMS[8], "TrendStat": "Points in the paint", "TrendStat2": "Margin",
                               "TrendWhere": "Home", "TrendFromPick": SEASONS[NOW - 9], "TrendToPick": SEASONS[NOW - 8], "TrendRolling": 20, "TrendReference": "NBA average", "order": "sorted"},
    "teams, a gap in the box": {"TrendKind": "Teams", "TrendPick1": NO_BOX, "TrendPick2": "", "TrendPick3": "", "TrendStat": "Points", "TrendStat2": "True shooting %",
                                "TrendToPick": SEASONS[NOW - 9], "TrendNumber": 100, "TrendRolling": 10},
    "teams, against": {"TrendKind": "Teams", "TrendPick1": TEAMS[13], "TrendPick2": TEAMS[14], "TrendPick3": TEAMS[15], "TrendAgainst": TEAMS[16], "TrendStat": "Effective field goal % allowed",
                       "TrendStat2": "Defensive rating", "TrendNumber": 50, "TrendRolling": 5, "TrendPer": "36 minutes", "order": "sorted"},
    "teams, neutral floor": {"TrendKind": "Teams", "TrendPick1": NEUTRAL, "TrendPick2": TEAMS[16], "TrendPick3": "", "TrendWhere": "Away", "TrendStat": "Wins", "TrendStat2": "Losses",
                             "TrendRolling": 20, "TrendFromPick": SEASONS[NOW - 2]},
    "teams, wins": {"TrendKind": "Teams", "TrendPick1": NEUTRAL, "TrendPick2": "", "TrendPick3": "", "TrendStat": "Wins", "TrendStat2": "Points off turnovers", "TrendRolling": "", "TrendNumber": 1},
    "teams, nothing fits": {"TrendKind": "Teams", "TrendPick1": TEAMS[0], "TrendPick2": "Nobody", "TrendPick3": "", "TrendAgainst": "Nobody", "TrendStat": "Points allowed", "TrendStat2": "Losses"},
    "teams, no first one": {"TrendKind": "Teams", "TrendPick1": "", "TrendPick2": TEAMS[1], "TrendPick3": "", "TrendResult": "Lost", "TrendStat": "Fast-break points"},
}


def _rows(name: str) -> dict:
    """The tables of a case of this file: all that this sheet reads, with the games of the players picked and of a few others."""
    picks = dict(zip(("TrendPick1", "TrendPick2", "TrendPick3"), DEFAULTS)) | OWN[name]
    ids = {PLAYER_IDS[v] for v in picks.values() if v in PLAYER_IDS}
    others = {p["player_id"] for p in T["FantasyPlayers"][:: 60 if picks.get("order") == "apart" else 120]} - ids
    rows = {n: T[n] for n in ("TeamSeasons", "Players", "Teams", "Seasons", "Status", "Scoring")}
    rows["PlayerSeasons"] = [r for r in T["PlayerSeasons"] if r["player_id"] in ids or "TrendReference" in picks]
    rows["TeamMonths"] = [r for r in T["TeamMonths"] if r["team_id"] == TEAM_IDS.get(picks["TrendPick1"])]
    rows["PlayerMonths"] = [r for r in T["PlayerMonths"] if r["player_id"] in ids]
    single = games.player_games(picks.get("HistorySeasons", 5), ids=ids | others)
    if picks.get("order") == "apart":           # the newest 9 games, those of the others, and the rest
        mine, rest = ([r for r in single if (r["player_id"] in ids) == wanted] for wanted in (True, False))
        single = mine[:9] + rest + mine[9:]
        assert len(rest) > 2000
    rows["PlayerGames"] = single
    if picks.get("TrendKind") == "Teams":       # the games of the teams picked, and of a few others
        few = {TEAM_IDS.get(v) for v in picks.values()} | {TEAM_IDS[TEAMS[i]] for i in (11, 22)}
        rows["TeamGames"] = [r for r in T["TeamGames"] if r["team_id"] in few]
    if picks.get("order") == "sorted":
        rows = {q: random.Random(7).sample(t, len(t)) for q, t in rows.items()}
    return rows


def _calculate(name: str, folder, rules: list):
    data.BLOCKS, data.LEAGUE_ROWS = {}, ()
    fill.write(folder / "book.xlsx", _rows(name), {k: v for k, v in OWN[name].items() if k != "order"}, (marks.sheet(rules),))
    return fill.calculate(folder / "book.xlsx", folder)


@pytest.fixture(scope="module")
def rules(tmp_path_factory):
    empty = tmp_path_factory.mktemp("empty") / "empty.xlsx"
    fill.write(empty, {})
    return marks.rules(empty, ("Trends",))


@pytest.fixture(scope="module")
def own(tmp_path_factory, rules):
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    with ProcessPoolExecutor(4, mp_context=get_context("fork")) as pool:
        jobs = {name: pool.submit(_calculate, name, tmp_path_factory.mktemp("own"), rules) for name in OWN}
    found = {name: fill.read_analysis(job.result()) for name, job in jobs.items()}
    return {name: Case(name, OWN[name], _rows(name), book, marks.shown(book, rules)) for name, book in found.items()}


@pytest.fixture(params=[*CASES, *OWN])
def case(request):
    return request.getfixturevalue("own" if request.param in OWN else "books")[request.param]


TEAM_COLUMNS = {"pts_pg": "team_score", "opp_pts_pg": "opponent_score", "opp_fg3m_pg": "opp.fg3m"}


def team_mean(rows, key):
    """A statistic of a team from single games, by the definitions of the pipeline and straight from the published file: the
    parts are added up first, then divided. Games without statistics count only as won or lost."""
    if key in ("wins", "losses"):
        return sum((r["team_score"] > r["opponent_score"]) == (key == "wins") for r in rows)
    pairs = [(TEAM_FILE[r["game_id"], r["team_id"]], TEAM_FILE[r["game_id"], r["opponent_id"]]) for r in rows]
    pairs = [(own, opp) for own, opp in pairs if own["minutes"] is not None]

    def total(column, side=0):
        return sum(pair[side][column] for pair in pairs)

    def share(part, whole):
        return part / whole if whole else None
    if key.endswith("_pg") and key != "margin_pg":
        column = TEAM_COLUMNS.get(key, key.removesuffix("_pg"))
        values = [pair[column.startswith("opp.")][column.removeprefix("opp.")] for pair in pairs]
        values = [v for v in values if v is not None]           # what the file does not have is not a zero
        return share(sum(values), len(values))
    possessions = sum(total("fga", i) - total("oreb", i) + total("tov", i) + 0.44 * total("fta", i) for i in (0, 1)) / 2
    points, allowed = total("team_score"), total("opponent_score")
    part, whole = {
        "margin_pg": (points - allowed, len(pairs)), "pace": (48 * possessions, total("minutes")),
        "off_rtg": (100 * points, possessions), "def_rtg": (100 * allowed, possessions), "net_rtg": (100 * (points - allowed), possessions),
        "fg_pct": (100 * total("fgm"), total("fga")), "fg3_pct": (100 * total("fg3m"), total("fg3a")), "ft_pct": (100 * total("ftm"), total("fta")),
        "efg_pct": (100 * total("fgm") + 50 * total("fg3m"), total("fga")), "opp_efg_pct": (100 * total("fgm", 1) + 50 * total("fg3m", 1), total("fga", 1)),
        "ts_pct": (100 * points, 2 * (total("fga") + 0.44 * total("fta"))), "oreb_rate": (100 * total("oreb"), total("oreb") + total("dreb", 1)),
        "tov_rate": (100 * total("tov"), possessions), "opp_tov_rate": (100 * total("tov", 1), possessions)}[key]
    return share(part, whole)


class Wanted:
    """What the yellow cells of a case ask for."""

    def __init__(self, case) -> None:
        self.case, self.teams = case, case.pick("TrendKind", "Players") == "Teams"
        self.kind = "POST" if case.pick("TrendGames", "") == "Playoffs" else "REG"
        self.names = [case.pick(f"TrendPick{i}", d) for i, d in enumerate(DEFAULTS, start=1)]
        self.ids = [(TEAM_IDS if self.teams else PLAYER_IDS).get(n) for n in self.names]
        stats = dict(TEAM_TRENDS if self.teams else PLAYER_TRENDS)
        self.stat, self.stat2 = case.pick("TrendStat", "Points"), case.pick("TrendStat2", "")
        self.key = stats[self.stat] or case.fantasy
        self.key2 = (stats[self.stat2] or case.fantasy) if self.stat2 else None
        self.reference = case.pick("TrendReference", "None")
        self.columns = TEAM_FILTERS if self.teams else FILTERS
        self.set = {n: case.pick(n, "All") for n in FILTERS if case.pick(n, "All") not in ("", "All")}
        self.ignored = self.teams and self.set.pop("TrendStarted", None) is not None
        self.filtered = bool(self.set)
        self.loaded = sorted({r["season"] for r in case.rows["PlayerGames"]})
        ends = [next((y for y, label in SEASONS.items() if label == case.pick(p, "")), None) for p in ("TrendFromPick", "TrendToPick")]
        first, last = ends if None in ends else sorted(ends)
        self.seasons = [y for y in sorted(SEASONS) if (first or 0) <= y <= (last or 9999) and (not self.filtered or self.teams or y in self.loaded)]
        self.whole = self.key in ("games", "dd", "td", "wins", "losses")

    def games(self, i, kind=None, **where):
        """The single games of a pick that fit the filters, oldest first."""
        wanted = {self.columns[n][0]: self.columns[n][1].get(v, "nothing") for n, v in self.set.items()} | where | {
            "season_type": kind or self.kind, "team_id" if self.teams else "player_id": self.ids[i]}
        found = [r | {"month": r["game_date"].month} for r in self.case.rows["TeamGames" if self.teams else "PlayerGames"]]
        return sorted((r for r in found if all(r[k] == v for k, v in wanted.items()) and r["season"] in self.seasons), key=lambda r: r["game_order"])

    def mean(self, rows, key):
        """From single games. Percentages from the totals, as the sites that show box scores do."""
        def total(column):
            return sum(r[column] for r in rows)
        if not rows:
            return None
        if self.teams:
            return team_mean(rows, key)
        if key in ("games", "dd", "td"):
            return len(rows) if key == "games" else total(key) if key in PLAYER_GAMES else None
        if key.endswith("_pct"):
            tried = {"fg_pct": "fga", "efg_pct": "fga", "fg3_pct": "fg3a", "ft_pct": "fta"}
            above = {"fg_pct": lambda: total("fgm"), "fg3_pct": lambda: total("fg3m"), "ft_pct": lambda: total("ftm"),
                     "efg_pct": lambda: total("fgm") + total("fg3m") / 2, "ts_pct": lambda: total("pts") / 2}[key]()
            below = total("fga") + 0.44 * total("fta") if key == "ts_pct" else total(tried[key])
            return 100 * above / below if below else None
        column = key.removesuffix("_pg")
        return total(column) / total("min") * 36 if self.per_36(key) else total(column) / len(rows)

    def per_36(self, key):
        return self.case.pick("TrendPer", "") == "36 minutes" and not self.teams and key.endswith("_pg") and key != "min_pg"

    def scaled(self, row, key):
        if row is None or row[key] is None:
            return None
        return row[key] / row["min_pg"] * 36 if self.per_36(key) else row[key] * (100 if key.endswith(("_pct", "_rate")) else 1)

    def value(self, i, key, tables="Seasons", **where):
        if self.filtered:
            return self.mean(self.games(i, **where), key)
        who = {"team_id": self.ids[i]} if self.teams else {"player_id": self.ids[i], "is_total": 1}
        where |= who | {"season_type": self.kind}
        found = [r for r in self.case.rows[("Team" if self.teams else "Player") + tables] if all(r[k] == v for k, v in where.items())]
        assert len(found) < 2
        return self.scaled(found[0] if found else None, key)

    def is_loaded(self, i):
        return any(r["player_id"] == self.ids[i] for r in self.case.rows["PlayerGames"]) if not self.teams else bool(self.ids[i])

    def played(self, i, season):
        """The number of games in the table."""
        if not self.filtered:
            return self.value(i, "games", season=season)
        return len(self.games(i, season=season)) if season and self.ids[i] and self.is_loaded(i) else None

    def position(self):
        rows = [r for r in T["PlayerSeasons"] if r["player_id"] == self.ids[0] and r["season_type"] == "REG" and r["is_total"] == 1]
        return max(rows, key=lambda r: r["season"])["position"]

    def average(self, season):
        """The dotted line."""
        if self.reference == "None" or self.key in ("wins", "losses"):
            return None
        if self.teams:
            row = [r for r in T["TeamSeasons"] if (r["team"], r["season"], r["season_type"]) == ("LEAGUE", season, self.kind)]
            return self.scaled(row[0], self.key) if row else None
        rows = [r for r in T["PlayerSeasons"] if (r["season"], r["season_type"], r["is_total"]) == (season, self.kind, 1) and r["min_pg"] >= 20
                and (self.reference == "NBA average" or r["position"] == self.position())]
        values = [r[self.key] for r in rows if r[self.key] is not None]
        if not values:
            return None
        mean = sum(values) / len(values)
        return self.scaled({self.key: mean, "min_pg": sum(r["min_pg"] for r in rows) / len(rows)}, self.key)

    def unit(self, key):
        return " per 36 minutes" if self.per_36(key) else " per game" if key.endswith("_pg") else ""

    def filter_text(self):
        words = {"Home": "home", "Away": "away", "Yes": "as a starter", "No": "off the bench", "Won": "won", "Lost": "lost"}
        parts = [f"against {v}" if n == "TrendAgainst" else words[v] for n, v in self.set.items() if v in self.columns[n][1]]
        return ": " + ", ".join(parts) if self.filtered and parts else ": " if self.filtered else ""

    def title(self):
        return f"{self.stat}{self.unit(self.key)}, {'playoffs' if self.kind == 'POST' else 'regular season'}{self.filter_text()}"


@pytest.fixture
def wanted(case):
    return Wanted(case)


@pytest.fixture
def ws(case):
    return case.book["Trends"]


def column(case, head, n=10):
    """A column of the Lists sheet, by its header."""
    lists = case.book["Lists"]
    c = next(c for c in range(1, lists.max_column + 1) if lists.cell(2, c).value == head)
    return [lists.cell(r, c).value for r in range(3, 3 + n)]


def helper(case, name):
    """A named value of the Lists sheet."""
    return next(row[i + 1].value for row in case.book["Lists"].iter_rows() for i, cell in enumerate(row) if cell.value == name)


def drawn(values):
    return ["#N/A" if v is None else pytest.approx(v) for v in values]


def test_seasons_and_chart(case, wanted, ws):
    top = row_of(ws, "Season by season")
    years = wanted.seasons + [None] * (10 - len(wanted.seasons))
    assert [ws.cell(top, c).value or None for c in range(4, 14)] == [SEASONS.get(y) for y in years]
    # 2017-18 is 201718. Behind the last season it repeats, so that the chart ends there.
    axis = [int(SEASONS[y].replace("-", "")) for y in wanted.seasons]
    assert column(case, "Chart seasons") == axis + [axis[-1] if axis else 0] * (10 - len(axis))
    lines = [[wanted.value(i, wanted.key, season=y) for y in years] for i in range(3)]
    lines.append([wanted.value(0, wanted.key2, season=y) if wanted.key2 else None for y in years])
    lines.append([wanted.average(y) for y in years])
    heads = ["Chart line 1", "Chart line 2", "Chart line 3", "Chart second statistic", "Chart reference"]
    for r, (line, head) in enumerate(zip(lines, heads), start=top + 1):
        for c, value in enumerate(line, start=4):
            same(ws.cell(r, c), value, (case.name, head, years[c - 4]))
        chart = column(case, head)
        if head == "Chart second statistic" and not any(v is not None for v in line):
            assert chart == [FAR] + ["#N/A"] * 9        # one point far away: no line, and an axis without numbers
        else:
            assert chart == drawn(line), head
    for i in range(3):
        for c, y in enumerate(years, start=4):
            same(ws.cell(top + 6 + i, c), wanted.played(i, y), (case.name, "games", i, y))
    if case.name == "default":
        assert len(years) == 10 and lines[2][2] is None and all(v is None for line in lines[3:] for v in line)      # Durant missed 2019-20
    if case.name in ("all four filters", "started, lost", "playoffs away per 36", "off the bench", "counts", "teams with a filter", "teams, playoffs", "teams, against", "teams, neutral floor"):
        assert sum(v is not None for line in lines[:3] for v in line) > 4, "the case tests nothing"


def test_whole_numbers_and_few_games(case, wanted, ws, rules):
    """Counts have no decimals. Under 5 games, a value and its number of games are grey."""
    top = row_of(ws, "Season by season")
    whole2 = wanted.key2 in ("games", "dd", "td", "wins", "losses")
    for r, whole in ((top + 1, wanted.whole), (top + 3, wanted.whole), (top + 4, whole2), (row_of(ws, "October"), wanted.whole)):
        assert case.marks.get(("Trends", f"D{r}"), {}).get("format") == ("0" if whole else None)
    if case.name in OWN:
        grey = {cell for r, (_, cell, formula, _) in enumerate(rules, start=1) if "<5" in formula and case.book["Marks"].cell(r, 1).value == 1}
        for c, y in enumerate(wanted.seasons, start=4):
            for r, i in ((1, 0), (2, 1), (3, 2), (4, 0), (6, 0), (7, 1), (8, 2)):
                played = wanted.played(i, y)
                assert (ws.cell(top + r, c).coordinate in grey) == (played is not None and played < 5), (case.name, r, y)
            for m, (number, _) in enumerate(MONTHS, start=row_of(ws, "October")):
                assert (ws.cell(m, c).coordinate in grey) == (wanted.filtered and len(wanted.games(0, season=y, month=number)) < 5), (case.name, number, y)


def test_names_marks_and_notes(case, wanted, ws):
    top = row_of(ws, "Season by season")
    for i, (name, pid, symbol) in enumerate(zip(wanted.names, wanted.ids, "●■▲"), start=1):
        assert (ws.cell(top + i, 2).value or "", ws.cell(top + i, 3).value or "") == ((symbol, name) if pid else ("", ""))
        assert (ws.cell(top + 5 + i, 2).value or "", ws.cell(top + 5 + i, 3).value or "") == ((symbol, "Games") if pid else ("", ""))
    assert (ws.cell(top + 4, 2).value or "", ws.cell(top + 4, 3).value) == (("– –", wanted.stat2) if wanted.key2 else ("", "no second statistic"))
    average = ("NBA average" if wanted.teams or wanted.reference == "NBA average" else
               "Average of " + {"G": "guards", "F": "forwards", "C": "centers"}[wanted.position()]) if wanted.reference != "None" and wanted.key != "losses" else None
    assert (ws.cell(top + 5, 2).value or "", ws.cell(top + 5, 3).value) == (("· · ·", average) if average else ("", "no reference line"))
    assert helper(case, "TrendChartTitle") == wanted.title() + (f"    ·    Dotted: {average}" if average else "") + (
        f"    ·    Dashed: {wanted.stat2}{wanted.unit(wanted.key2)}" if wanted.key2 and wanted.ids[0] else "")
    first, second = (ws.cell(r, 2).value or "" for r in (top + 9, top + 10))
    assert first == ("The newest season counts the games played so far.  " if NOW in wanted.seasons else "") + "Grey and slanted: fewer than 5 games.  " + (
        f"Dashed line, right-hand axis: {wanted.stat2}{wanted.unit(wanted.key2)}, {wanted.names[0]}." if wanted.key2 else "") + (
        "  Fantasy points: your own points." if case.pick("ScoringPick", "") == MY_POINTS and "Fantasy points" in (wanted.stat, wanted.stat2) else "")
    who = "players" if wanted.reference == "NBA average" else (average or "").removeprefix("Average of ")
    assert second == ("There is no NBA average of wins and losses." if wanted.key == "losses" and wanted.reference != "None" else
                      "" if not average else "Dotted line: all teams together" + (", from all their games." if wanted.filtered else ".") + " Teams have no position." * (wanted.reference == "Position average") if wanted.teams else
                      f"Dotted line: the plain average of all {who} with 20 or more minutes per game that season"
                      + (", divided by their average minutes and times 36" if wanted.per_36(wanted.key) else "") + (", from all their games." if wanted.filtered else "."))


def test_message(case, wanted, ws):
    wrong = [n for n, i in zip(wanted.names, wanted.ids) if n and not i]
    text = f"Not in the list of {'teams' if wanted.teams else 'players'}: {', '.join(wrong)}. Pick again. " if wrong else ""
    for name in ("TrendFromPick", "TrendToPick"):
        if case.pick(name, "") not in ("", *SEASONS.values()):
            text += f"The season {case.pick(name, '')} is not in the list. "
    unknown = [n.removeprefix("Trend") for n, v in wanted.set.items() if v not in wanted.columns[n][1]]
    text += f"Pick from the list: {', '.join(unknown)}. " if unknown else ""
    if case.pick("TrendPer", "") == "36 minutes" and not wanted.per_36(wanted.key):
        text += f"Per 36 minutes works only for players and statistics per game. It is ignored for {wanted.stat}. "
    if wanted.ignored:
        text += "Started works only for players. It is ignored here. "
    if wanted.filtered and not wanted.teams:
        without = [stat for stat, key in ((wanted.stat, wanted.key), (wanted.stat2, wanted.key2)) if key in ("dd", "td") and key not in PLAYER_GAMES]
        text += f"No filter works for {', '.join(without)}. " if without else ""
        missing = [n for i, n in enumerate(wanted.names) if wanted.ids[i] and not wanted.is_loaded(i)]
        text += f"No single games are loaded for {', '.join(missing)}. A filter needs them. " if missing else ""
        loaded = f"With a filter only the {{}} loaded count: {SEASONS[wanted.loaded[0]]} to {SEASONS[wanted.loaded[-1]]}. "
        text += loaded.format("seasons") + "Pick other seasons." if not wanted.seasons else ""
        text = text or loaded.format("single games") + "The Start sheet can load more."
    assert (ws["B8"].value or "").strip() == text.strip()
    assert case.name != "not loaded" or RETIRED in text
    assert case.name != "teams, nothing fits" or text == "Not in the list of teams: Nobody. Pick again. Pick from the list: Against. "
    assert case.name != "nothing fits" or "Pick from the list: Where, Against. " in text


def test_game_by_game(case, wanted, ws):
    """The second chart: a dot for each of the latest 82 games, the averages, the typed number, and the dates below."""
    fits = wanted.games(0) if wanted.ids[0] else []
    shown, n = fits[-82:], min(82, len(fits))
    rolling = case.pick("TrendRolling", 10) if case.pick("TrendRolling", 10) in (5, 10, 20) else 0
    newest_first = shown[::-1]
    places = column(case, "Shown place", 82)
    assert places == [pytest.approx(1 - (k + 0.5) / n) for k in range(n)] + [1] * (82 - n)
    dots = [None if wanted.whole or (wanted.per_36(wanted.key) and r["min"] < 10) else wanted.mean([r], wanted.key) for r in newest_first]
    assert column(case, "Shown value", 82) == drawn(dots + [None] * (82 - n))
    counted = wanted.teams and wanted.whole                     # wins or losses: the line is their number in 5, 10 or 20 games
    lines, gaps = [], 0
    for k in range(n):
        end = len(fits) - k
        window = fits[end - rolling:end] if rolling and end >= rolling and (counted or not wanted.whole) else []
        if wanted.teams and not counted and sum(wanted.mean([r], wanted.key) is not None for r in window) < rolling - 1:
            window, gaps = [], gaps + bool(window)              # two or more games without the statistic: no line
        lines.append(wanted.mean(window, wanted.key) if window else None)
    assert column(case, "Shown rolling average", 82) == drawn(lines + [None] * (82 - n))
    assert (gaps > 10) == (case.name == "teams, not in the file") and (case.name != "teams, a gap in the box" or None in dots and not gaps)
    if case.name in ("teams", "teams, overtime", "teams, neutral floor", "teams, playoffs"):
        assert lines[0] is not None and n > (20 if case.name == "teams, playoffs" else 81)
    if case.name in ("default", "center", "off the bench", "teams", "teams, overtime"):
        assert n == 82 and lines[-1] is not None                    # games before the first dot count for the line
    if case.name == "teams, overtime":
        assert {48, 53} < {r["minutes"] for r in shown} | {58}
    if case.name == "teams, not in the file":
        assert not any(dots[-20:]) and all(dots[:41]) and {r["season"] for r in shown} == {NOW - 9, NOW - 8}
    if case.name == "teams, a gap in the box":
        assert n == 82 and dots.count(None) == 1                # a game in which the winner is all that is known
    if case.name == "teams, neutral floor":
        assert {r["home_away"] for r in fits} == {"AWAY"} and any(r["home_away"] == "NEUTRAL" for r in case.rows["TeamGames"] if r["team_id"] == wanted.ids[0] and r["season_type"] == "REG")
    if case.name == "all four filters":
        assert n and wanted.games(0, "POST")                        # playoff games that must stay out

    # The average of a season stands from the first to the last of its games
    steps = list(zip(column(case, "Season average place", 20), column(case, "Season average height", 20)))
    for i, y in enumerate(wanted.seasons + [None] * (10 - len(wanted.seasons))):
        of_season = [k for k, r in enumerate(shown) if r["season"] == y]
        value = wanted.value(0, wanted.key, season=y) if of_season and not wanted.whole else None
        assert [height for _, height in steps[2 * i:2 * i + 2]] == drawn([value] * 2), (case.name, y)
        if of_season:
            assert [place for place, _ in steps[2 * i:2 * i + 2]] == [pytest.approx(of_season[0] / n), pytest.approx((of_season[-1] + 1) / n)]

    number = case.pick("TrendNumber", None)
    limit = None if not isinstance(number, (int, float)) else number * 100 if wanted.key.endswith(("_pct", "_rate")) and number <= 1 else number
    assert column(case, "Number place", 2) == [0, 1]
    assert column(case, "Number height", 2) == drawn([limit if n and not wanted.whole else None] * 2)

    top = row_of(ws, "Rolling average (games)")
    dates = [ws.cell(top + 15, c).value or None for c in range(4, 14)]
    for tenth, date in enumerate(dates):
        first = next((r for k, r in enumerate(shown) if tenth / 10 <= (k + 0.5) / n < (tenth + 1) / 10), None)
        assert (date and date.date()) == (first and first["game_date"]), (case.name, tenth)
    who, games_of = wanted.names[0], f"{'playoff' if wanted.kind == 'POST' else 'regular-season'} game{'' if n == 1 else 's'}"
    assert ws.cell(top - 1, 2).value == (
        f"Game by game: pick a first {'team' if wanted.teams else 'player'}." if not wanted.ids[0] else
        f"{who}, game by game: " + ("no single games are loaded for this player." if not wanted.is_loaded(0) else
                                    f"{wanted.stat} has no value for a single game. Pick another statistic." if wanted.whole and not wanted.teams else "no loaded game fits." if not n else
                                    f"{wanted.stat.lower()}{' per 36 minutes' if wanted.per_36(wanted.key) else ''}{f' in {rolling} games at a time' if counted and rolling else ''}, latest {n if n > 1 else ''} {games_of}".replace("  ", " ") + wanted.filter_text()))
    drawn_dots = [d for d in dots if d is not None]
    reached = sum(d >= limit - 1e-6 for d in drawn_dots) if limit is not None else 0
    texts = [ws.cell(top, c).value or "" for c in (7, 8, 10, 12)]
    assert texts == [
        "●  One game" if n and not counted else "",
        "" if case.pick("TrendRolling", 10) == "" and not counted else "Pick 5, 10 or 20 games." if not rolling else "" if not n else
        f"▬  {wanted.stat + ' in' if counted else 'Average of'} {rolling} games" if len(fits) >= rolling else f"Fewer than {rolling} games fit.",
        "· · ·  Average of the season" if n and not counted else "",
        ("– –  Type a number to compare" if n and not counted else "") if number is None else "Type your number as a number." if limit is None else
        f"– –  {limit:g} reached in {reached} of {len(drawn_dots)} games" if drawn_dots else ""]


    note = ws.cell(top + 16, 2).value or ""
    before = "The line counts a game and the" if counted else "The rolling average is that of a game and the"
    assert (f"{before} {rolling - 1} before it that fit." in note) == bool(n and rolling and len(fits) >= rolling) and bool(note) == bool(n)


def test_months(case, wanted, ws):
    top = row_of(ws, "October")
    assert ws.cell(top - 1, 2).value == (f"{wanted.names[0]} by month" if wanted.names[0] else "Month by month")
    for r, (number, label) in enumerate(MONTHS, start=top):
        assert ws.cell(r, 2).value == label
        for c in range(4, 14):
            year = wanted.seasons[c - 4] if c - 4 < len(wanted.seasons) else None
            same(ws.cell(r, c), wanted.value(0, wanted.key, "Months", season=year, month=number) if year else None, (case.name, label, year))


@pytest.fixture(scope="module")
def charts(tmp_path_factory):
    path = tmp_path_factory.mktemp("charts") / "empty.xlsx"
    fill.write(path, {})
    book = openpyxl.load_workbook(path)
    with zipfile.ZipFile(path) as z:
        sheet = f"xl/worksheets/_rels/sheet{book.sheetnames.index('Trends') + 1}.xml.rels"
        drawing = re.search(r"drawings/(drawing\d+\.xml)", z.read(sheet).decode()).group(1)
        parts = re.findall(r"charts/(chart\d+\.xml)", z.read(f"xl/drawings/_rels/{drawing}.rels").decode())
        return book, [z.read(f"xl/charts/{p}").decode() for p in sorted(parts, key=lambda p: int(re.search(r"\d+", p).group()))]


def test_the_first_chart_ends_at_the_last_season(charts):
    """Three lines and two optional ones, on an axis of days: Excel draws that from the first to the last number there is."""
    chart = charts[1][0]
    assert chart.count("<c:ser>") == 5 and chart.count("<c:valAx>") == 2 and "<c:catAx>" not in chart
    axes = re.findall(r"<c:dateAx>.*?</c:dateAx>", chart)
    assert len(axes) == 2 and all('<c:auto val="0"/><c:lblOffset val="100"/><c:baseTimeUnit val="days"/>' in a for a in axes)
    assert '<c:majorUnit val="101"/><c:majorTimeUnit val="days"/>' in axes[0]
    labels = [int(label.replace("-", "")) for _, label in sorted(SEASONS.items())]
    assert {b - a for a, b in zip(labels, labels[1:])} == {101}
    assert re.findall(r'<a:prstDash val="(\w+)"', chart) == ["sysDot", "dash"]
    assert re.findall(r'<c:symbol val="(\w+)"', chart) == ["circle", "square", "triangle", "none", "none"]
    assert f'[>={FAR // 1000}]""' in chart.replace("&quot;", '"').replace("&gt;", ">")


def test_the_second_chart_has_dots_and_three_lines(charts):
    chart = charts[1][1]
    assert chart.count("<c:ser>") == 4 and chart.count("<c:scatterChart>") == 1
    assert re.findall(r'<c:symbol val="(\w+)"', chart) == ["circle", "none", "none", "none"]
    assert '<c:max val="1"/><c:min val="0"/>' in chart


def test_without_a_filter_only_the_second_chart_reads_single_games(charts):
    """PlayerGames has about 100,000 rows, and TeamGames 24,000. A formula that adds up their rows waits for a filter."""
    found = 0
    for cell in (c for name in ("Trends", "Lists") for row in charts[0][name].iter_rows() for c in row if "Trend" in str(c.value)):
        before, *after = re.split(r"\b(?:COUNTIFS?|SUMIFS?|AVERAGEIFS?|MIN|MAX|SUMPRODUCT|LARGE|SMALL)\((?:INDEX\()?(?:Player|Team)Games\[(?!#Headers)", cell.value)
        if after:
            found += 1
            assert "TrendFiltered," in before, cell.coordinate
    assert found > 40


def test_no_player_has_more_games_than_there_is_room_for(charts):
    room = sum(str(c.value).startswith("=") for c in next(col for col in charts[0]["Lists"].iter_cols() if col[1].value == "Game row"))
    counted = {}
    for r in T["PlayerSeasons"]:
        if r["is_total"] == 1:
            counted[r["player_id"]] = counted.get(r["player_id"], 0) + r["games"]
    assert max(counted.values()) < 0.95 * room
    teams = [r["team_id"] for r in T["TeamGames"]]
    assert max(map(teams.count, TEAM_IDS.values())) < 0.95 * room


def test_single_games_of_teams_add_up_to_the_seasons():
    """Every statistic of a team, from the single games of each season, is that of team_seasons.csv."""
    groups, checked = {}, 0
    for r in T["TeamGames"]:
        groups.setdefault((r["team_id"], r["season"], r["season_type"]), []).append(r)
    for r in T["TeamSeasons"]:
        games_of = groups.pop((r["team_id"], r["season"], r["season_type"]), None)
        assert (games_of is None) == (r["team"] == "LEAGUE")
        for _, key in TEAM_TRENDS if games_of else ():
            found, scale = team_mean(games_of, key), 100 if key.endswith(("_pct", "_rate")) else 1
            assert found == (None if r[key] is None else pytest.approx(r[key] * scale, abs=0.0051)), (r["team"], r["season"], key)       # two decimals in the file
            checked += found is not None
    assert checked > 12000 and {kind for *_, kind in groups} <= {"PLAYIN", "CUP"}


def test_the_columns_of_each_statistic_of_teams():
    """TEAM_GAMES, the sums the formulas make, for every statistic and every single game of a team: exact, and nothing where the file has nothing."""
    for _, key in TEAM_TRENDS:
        if key in ("wins", "losses"):
            continue
        top, more, bottom, below, factor = trends._team_game(key)
        for r in T["TeamGames"]:
            known = r["minutes"] is not None and r[top] is not None
            above = known and r[top] + (more[0] * r[more[1]] if more else 0)
            under = known and ((r[bottom] + (below[0] * r[below[1]] if below else 0)) if bottom else 1)
            assert (above / under * factor if under else None) == pytest.approx(team_mean([r], key), abs=1e-9), (key, r["team"], r["game_date"])
