"""The Tonight Milestones sheet: its left part against Tonight and a separate calculation, its steps against the published games.

What must be shown comes from the calculations of test_tonight.py (who stands where) and test_milestones.py (the steps, in
whole fractions and by trying every step), never from the formulas of the sheet. Most cases have only the teams that play and
few games of the past, because a workbook with everything takes three times as long.

LIBREOFFICE_JOBS=1 calculates one workbook at a time, on a computer that has other things to do."""

from __future__ import annotations

import os
import random
import re
import shutil
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from functools import cache
from html import unescape
from itertools import groupby
from multiprocessing import get_context
from types import SimpleNamespace

import openpyxl
import pytest
from openpyxl.utils import column_index_from_string, get_column_letter, range_boundaries
from openpyxl.worksheet.formula import ArrayFormula

import fill
import marks
import test_excel_columns as ranges
import test_milestones as milestones
import test_tonight as tonight
from cases import ABBR, GREEN, NOW, SCORING, T, typed_points
from nbaworkbook.queries import OWN
from nbaworkbook.sheets import SHEETS, data
from nbaworkbook.sheets.fantasy import POOL
from nbaworkbook.sheets.style import NO_DATA

NAME, SAME = "Tonight Milestones", "Same as Sort by"
FIRST, ROWS, MARKED = tonight.FIRST, tonight.ROWS, 200       # the marks are calculated down to row 200
LEFT, STEPS = range(1, 22), range(22, 32)                    # columns A to U, and V to AE
NEEDED = (*tonight.NEEDED, NAME)
WITH_MILESTONES = ("Milestones", "Props")                    # Props knows from which season on the games are loaded
PROCESSES, JOBS = 4, int(os.environ.get("LIBREOFFICE_JOBS", 4))
SHORT = dict(zip(("PTS", "REB", "AST", "3PM", "P+R+A", "P+R", "P+A", "R+A", "STL", "BLK", "S+B", "TOV", "FPTS"), milestones.STATS))
BY = milestones.BY
SEASON, FIVE, TEN, TWENTY, VERSUS = BY
SPLITS = {"SEASON": 200, "LAST5": 5, "LAST10": 10, "LAST20": 20}
WRONG_STEPS, WRONG_BY = "Steps for: not in the list. The same as Sort by is used.", "Highlight by: not in the list. Last 10 games is used."
OVER, NO_GAMES = "If these games are over, click Data > Refresh All.", "No games in the next 7 days."
LEGEND = ("20+  7/10:  20 or more in 7 of 10 games.  Only 20+: no such game.", "the step that the average reaches")
LARGER, NO_GREEN = "  Steps of 5, or of 2 for a player whose averages are all under 15.", "No green: the average is under the first step."
NOT_LOADED = "The single games are not loaded yet. Click Data > Refresh All."
LIGHT = "Light grey: not reached in any of these games.  History, not a forecast."
BLUE, INPUT = "2F5D9B", "FFF6D6"
PICKS = ("Show", "Day", "Game", "Position", "Sort", "Min", "Long", "Team")
UNUSED = "starter result home_away team_score opponent_score min plus_minus oreb dreb pf fgm fga fg3a ftm fta dd td eff fg_pct fg3_pct ft_pct efg_pct ts_pct".split()       # by all sheets here
HISTORY = {player: list(rows) for player, rows in groupby(milestones.history(), key=lambda r: r["player_id"])}
FORM = {"PlayerForm": [r for r in T["PlayerForm"] if r["split"] in (*SPLITS, "HOME")]}


# The data of the cases

def one_day(count: int, start: int, neutral: int = 0) -> list[dict]:
    """Invented games of tomorrow."""
    return tonight.schedule({1: [(a, h, "19:30", neutral) for a, h in tonight.pairs(count, start)]})


def playing(games: list[dict]) -> dict[str, str]:
    """The teams of these games, and the opponent of each."""
    return {g[f"{own}_team_id"]: g[f"{other}_team_id"] for g in games for own, other in (("away", "home"), ("home", "away"))}


def close(games: list[dict]) -> dict[str, list[dict]]:
    """Only the players of the teams that play, and a few others."""
    teams = playing(games)
    kept = [p for p in T["FantasyPlayers"] if p["team_id"] in teams or int(p["player_id"]) % 25 == 0]
    ids = {p["player_id"] for p in kept}
    return {"UpcomingGames": games, "FantasyPlayers": kept, "PlayerForm": [r for r in FORM["PlayerForm"] if r["player_id"] in ids]}


def form_of(rows: list[dict]) -> list[dict]:
    """PlayerForm for other games than the published ones: the averages of this season and of the last 5, 10 and 20 games."""
    names, found = {p["player_id"]: p for p in T["FantasyPlayers"]}, []
    for player, mine in groupby((r for r in rows if r["season"] == NOW), key=lambda r: r["player_id"]):
        mine = list(mine)
        for split, n in SPLITS.items():
            these, row = mine[:n], dict.fromkeys(T["PlayerForm"][0])
            row |= {k: names[player][k] for k in ("player_id", "player", "position", "team_id", "team")} | {"season": NOW, "split": split, "games": len(these)}
            row |= {k: float(round(sum(Fraction(str(r[k[:-3]] or 0)) for r in these) / len(these), 2)) for k in row if k.endswith("_pg")}
            for share, made, tried in (("fg_pct", "fgm", "fga"), ("fg3_pct", "fg3m", "fg3a"), ("ft_pct", "ftm", "fta")):
                shots = sum(r[tried] for r in these)
                row[share] = round(sum(r[made] for r in these) / shots, 4) if shots else None
            found.append(row)
    return found


def past(ids: list[str], rivals: dict[str, str]) -> list[dict]:
    """PlayerGames for these players: this season, all games of 5 seasons against the opponent of the day, and a few others."""
    return [r for player in ids for r in HISTORY.get(player, ())
            if r["season"] == NOW or r["season"] > NOW - 5 and (r["opponent_id"] == rivals.get(player) or int(r["game_id"]) % 29 == 0)]


def few_games(rows: list[dict]) -> list[dict]:
    """The season is young: 1 to 21 games per player."""
    counts, out = (1, 2, 3, 4, 5, 6, 9, 10, 11, 14, 19, 20, 21), []
    for i, (_, mine) in enumerate(groupby(rows, key=lambda r: r["player_id"])):
        mine = list(mine)
        now = [r for r in mine if r["season"] == NOW]
        out += now[-counts[i % len(counts)]:] + [r for r in mine if r["season"] < NOW]
    return out


def never_met(rows: list[dict], rivals: dict[str, str]) -> list[dict]:
    """Every third player met the opponent of the day too long ago, or never: the newer games were against another team."""
    third = next(t for t in ABBR if t not in rivals.values())
    place = {player: i for i, player in enumerate(dict.fromkeys(r["player_id"] for r in rows))}
    return [r | {"opponent_id": third, "opponent": ABBR[third]} if place[r["player_id"]] % 3 == 0 and r["opponent_id"] == rivals.get(r["player_id"]) and r["season"] > NOW - 3 else r for r in rows]


def invented() -> tuple[dict[str, list[dict]], list[dict]]:
    """16 players with 1 to 50 games each, and everything that real games may not have today: see test_milestones.py."""
    players, rows = milestones.invented_games()
    # Many turnovers in two of five games: the safer step is too far to the left of the green one to be shown
    most = Counter(r["player_id"] for r in rows if r["season"] == NOW).most_common(1)[0][0]
    for i, r in enumerate(r for r in rows if r["player_id"] == most):
        r["tov"] = 14 if i % 5 in (1, 3) else 1
        r |= {f"fp_{OWN}": float(milestones.value(r, (), milestones.TENTHS)), f"fp_{SCORING}": float(milestones.value(r, (), fill.counted(milestones.PUBLISHED)))}
    first, ids = milestones.COMING[0], {r["player_id"] for r in rows}
    games = tonight.schedule({1: [(first["away_team"], first["home_team"], "19:30", 0)]})
    scoring = [r | {OWN: milestones.TENTHS.get(r["stat"], 0)} for r in T["Scoring"]]
    kept = [p for p in players if p["player_id"] in ids or int(p["player_id"]) % 25 == 0]
    return {"UpcomingGames": games, "FantasyPlayers": kept, "PlayerForm": form_of(rows), "Scoring": scoring}, rows


TENTHS = {"ScoringPick": OWN} | typed_points(dict.fromkeys(fill.STATS) | milestones.TENTHS)
ALL, GAMES = tonight.OPEN, tonight.GAMES
ORDERS = ("shuffled", "by date", "by player and points", "one player", "one who is left out")


def in_other_order(how: str, rows: list[dict], shown: list[str], left_out: list[str]) -> list[dict]:
    """PlayerGames as a person may sort it. After a sort by name, the games of a player still stand together: that is "mixed" in a case."""
    if how in ("one player", "one who is left out"):            # the games of this player stand the wrong way round
        player = shown[-1] if how == "one player" else left_out[0]
        turned = iter([r for r in rows if r["player_id"] == player][::-1])
        return [next(turned) if r["player_id"] == player else r for r in rows]
    keys = {"by date": lambda r: -r["game_order"], "by player and points": lambda r: (r["player_id"], -r["pts"], -r["game_order"])}
    return random.Random(5).sample(rows, len(rows)) if how == "shuffled" else sorted(rows, key=keys[how])


CASES = ("as it comes", "a full day, everybody", "games of a full day, everybody", "a percentage", "guards", "forwards", "centers", "games, a percentage", "games, few centers", "neutral sites",
         "games, neutral sites", "own points", "a player changed teams", "games, odd data", "games, one of another day", "one game of another day", "games of yesterday",
         "wrong picks", "nothing picked", "nobody", "no games",
         "rebounds against the opponent", "assists, few games", "threes, invented", "P+R+A, invented", "P+R, few games", "blocks, invented", "steals, never met", "true shooting, a new season",
         "points, invented", "points against the opponent, a new season", "3PM, a new season", "P+R, never met", "P+A, few games", "R+A, invented", "steals against the opponent, neutral",
         "S+B, invented", "turnovers, invented", "fantasy points, invented", "wrong in another way", "single games not loaded", *(f"sorted {how}" for how in ORDERS))
ALIKE = CASES[:21]                          # the same choices on both sheets
NO_STEPS = ("single games not loaded", *(f"sorted {how}" for how in ORDERS))         # for nobody


@cache
def settings() -> dict[str, dict]:
    """For each case: the yellow cells of the left part with the names of Tonight, "steps" and "by", the tables that differ, and
    whether a person sorted the data. "known": the case of test_tonight.py that says which messages there are. "other": the
    yellow cells of Tonight, unless they are the same. "game": the game that Milestones shows, from 0. "change": of the games."""
    there = tonight.settings()

    def like(known: str, steps: object = None, by: str | None = None, more: dict = {}, **about) -> dict:
        picks, tables, mixed = there[known]
        return {"known": known, "picks": picks, "steps": steps, "by": by, "more": FORM | tables | more, "mixed": mixed} | about

    def apart(stat: str, steps: object, by: str | None, more: dict, other: dict, picks: dict = {}, **about) -> dict:
        return {"picks": {"TonightSortPick": stat} | picks, "steps": steps, "by": by, "more": more, "other": other} | about
    small, single, neutral = close(one_day(5, 1)), close(one_day(1, 7)), close(one_day(2, 9, neutral=1))
    made, rows = invented()
    some, many = {"TonightSortPick": "PTS", "TonightPositionPick": "G", "TonightMinPick": 20}, GAMES | ALL | {"TonightTeamPick": 20, "TonightSortPick": "STL"}
    return {
        "as it comes": like("published", game=0),
        "a full day, everybody": like("full day, everybody", None, SEASON, change="all players"),
        "games of a full day, everybody": like("games, full day, everybody", "REB", TWENTY, game=2),
        "a percentage": like("full day, percentage", None, FIVE, small),
        "guards": like("guards", None, TEN, small, game=1),
        "forwards": like("forwards", None, TWENTY, small),
        "centers": like("centers", None, SEASON, small),
        "games, a percentage": like("games, percentage", "AST", VERSUS, small, game=0),
        "games, few centers": like("games, few centers", "BLK", SEASON),
        "neutral sites": like("neutral sites", None, VERSUS),
        "games, neutral sites": like("games, neutral sites", None, VERSUS),
        "own points": like("own points", None, SEASON, small, game=2),
        "a player changed teams": like("a player changed teams", None, VERSUS, game=0),
        "games, odd data": like("games, odd data", None, None, {"UpcomingGames": small["UpcomingGames"]}),
        "games, one of another day": like("games, one of another day", None, SEASON),
        "one game of another day": like("one game of another day", "P+R+A", FIVE, game=0),
        "games of yesterday": like("games of yesterday", "MIN", "Median"),
        "wrong picks": like("wrong picks", "Dunks", "Median", single),
        "nothing picked": like("nothing picked", "", "", small),
        "nobody": like("games, nobody", "PTS", TEN),
        "no games": like("no games"),
        # Each sheet with choices of its own
        "rebounds against the opponent": apart("REB", None, VERSUS, single, GAMES | some, game=0, mixed=True),
        "assists, few games": apart("AST", SAME, FIVE, small, many, GAMES | ALL, change="few games"),
        "threes, invented": apart("3PM", None, SEASON, made, some, ALL, rows=rows, game=0),
        "P+R+A, invented": apart("P+R+A", None, SEASON, made, many, GAMES | ALL, rows=rows),
        "P+R, few games": apart("P+R", None, TWENTY, small, some, ALL, change="few games", game=1),
        "blocks, invented": apart("BLK", None, TEN, made, some, GAMES | ALL | {"TonightTeamPick": 5}, rows=rows, game=0, mixed=True),
        "steals, never met": apart("STL", None, VERSUS, small, many, change="never met", game=3),
        "true shooting, a new season": apart("TS%", None, TEN, single, many, change="new season"),
        "points, invented": apart("MIN", "PTS", SEASON, made, many, ALL, rows=rows, mixed=True),
        "points against the opponent, a new season": apart("PTS", "PTS", VERSUS, single, some, GAMES | ALL, change="new season", game=0),
        "3PM, a new season": apart("FG%", "3PM", VERSUS, single, some | GAMES, change="new season"),
        "P+R, never met": apart("EFF", "P+R", VERSUS, small, some, GAMES, change="never met", mixed=True, game=4),
        "P+A, few games": apart("3P%", "P+A", TEN, small, GAMES, ALL, change="few games", game=0),
        "R+A, invented": apart("FT%", "R+A", VERSUS, made, many, ALL, rows=rows, game=0),
        "steals against the opponent, neutral": apart("TS%", "STL", VERSUS, neutral, many, GAMES, game=1),
        "S+B, invented": apart("PTS", "S+B", TWENTY, made, many, ALL, rows=rows, game=0),
        "turnovers, invented": apart("FPTS", "TOV", FIVE, made, some, GAMES | ALL | TENTHS | {"TonightTeamPick": 20}, rows=rows, game=0, known="games, own points"),
        "fantasy points, invented": apart("PTS", "FPTS", TWENTY, made, many, ALL | TENTHS, rows=rows, game=0),
        "wrong in another way": apart("MIN", 5, "Against the opponent, last 3 seasons", single, {}, GAMES),
        "single games not loaded": apart("REB", None, SEASON, single, GAMES | some, rows=[]),
        **{f"sorted {how}": apart("PTS", None, SEASON, single, {}, order=how) for how in ORDERS},
    }


class Grid:
    """The values of a sheet, which go from one process to another faster than a workbook."""

    def __init__(self, ws) -> None:
        self.title, self.values = ws.title, {(c.row, c.column): c.value for row in ws.iter_rows() for c in row if c.value not in (None, "")}

    def cell(self, row: int, col: int):
        return SimpleNamespace(value=self.values.get((row, col)), coordinate=f"{get_column_letter(col)}{row}", parent=self)

    def __getitem__(self, at: str):
        col, row, *_ = range_boundaries(at)
        return self.cell(row, col)


class Left(Grid):
    """The part that Tonight has too, as test_tonight.py reads it: without the messages of the steps, and with its name."""

    def __init__(self, grid: Grid, messages: list[str]) -> None:
        self.title = grid.title
        self.values = {at: v for at, v in grid.values.items() if at[1] <= LEFT[-1]} | {(1, 2): tonight.NAME, (2, 2): "  ".join(m for m in pieces(grid["B2"].value) if m not in messages)}


def pieces(message: str | None) -> list[str]:
    """The red line on top holds one text after the other, with two spaces between them."""
    return [m for m in re.split(r"\s{2,}", (message or "").strip()) if m]


class Case:
    """`mine` is the left part of the sheet and `other` the Tonight sheet, both as cases of test_tonight.py."""

    def __init__(self, name: str, picks: dict, steps, by, more: dict, mixed: bool = False, known: str = "", other: dict | None = None, game: int | None = None,
                 change: str = "", rows: list[dict] | None = None, order: str = "") -> None:
        self.name, self.order, self.alike = name, order, other is None
        shared = {k: v for k, v in picks.items() if not k.startswith("Tonight")}            # the scoring counts for all sheets
        there = picks if other is None else other | shared
        self.mine, self.other = (tonight.Case(name, p, more, mixed) for name, p in ((known, picks), (known if other is None else "", there)))
        rivals = playing([self.mine.game] if self.mine.game else self.mine.games)
        self.rivals = {p["player_id"]: rivals[p["team_id"]] for p in self.mine.everyone}
        shown = [p["player_id"] for _, p in self.shown]
        left_out = [p["player_id"] for p in self.mine.everyone if p["player_id"] not in shown and len(HISTORY.get(p["player_id"], ())) > 5]
        if rows is None:
            two = [p for p in HISTORY if p not in self.rivals][5::200]                      # they do not play that day
            rows = past(sorted({*shown, *(left_out if change else left_out[:3]), *two}), self.rivals)
        if change == "few games":
            rows = few_games(rows)
            form = form_of(rows)
            more = more | {"PlayerForm": form + [r for r in more["PlayerForm"] if r["player_id"] not in {f["player_id"] for f in form}]}
            self.mine, self.other = (tonight.Case(name, p, more, mixed) for name, p in ((known, picks), (known if other is None else "", there)))
        elif change == "never met":
            rows = never_met(rows, self.rivals)
        elif change == "new season":            # nobody has played yet
            rows = [r for r in rows if r["season"] < NOW]
        if order:
            rows = in_other_order(order, rows, shown, left_out)
        elif mixed:                             # one player after another in any order, as after a sort by name
            blocks = [list(block) for _, block in groupby(rows, key=lambda r: r["player_id"])]
            rows = [r for block in random.Random(3).sample(blocks, len(blocks)) for r in block]
        self.rows, self.games = rows, {}
        for r in rows:
            self.games.setdefault(r["player_id"], []).append(r)
        for mine in self.games.values():
            mine.sort(key=lambda r: r["game_order"], reverse=True)
        self.points = fill.counted(milestones.PUBLISHED if picks.get("ScoringPick") != OWN else milestones.TENTHS if picks.items() >= TENTHS.items() else fill.MINE)
        # What the two new yellow cells say
        self.steps, self.which = steps, BY.index(by) if by in BY else 2
        self.stat = steps if steps in SHORT else self.mine.stat if self.mine.stat in SHORT else "PTS"
        self.new = ([WRONG_STEPS] * (steps not in (None, "", SAME, *SHORT))
                    + [f"{self.mine.stat} has no steps. Those for PTS are shown: pick another statistic in Steps for."] * (steps not in SHORT and self.mine.stat not in SHORT)
                    + [WRONG_BY] * (by not in (None, "", *BY)) + [milestones.SORTED] * bool(order) + [NOT_LOADED] * (not self.rows))
        self.game = None if game is None else self.mine.game or next(iter(self.mine.games[game:]), None)
        self.picks = {k.replace("Tonight", "Tm"): v for k, v in picks.items()} | there | {k: v for k, v in (("TmStepsPick", steps), ("TmByPick", by)) if v is not None}
        if self.game:
            self.picks |= {"MsGamePick": self.game["game"], "MsByPick": BY[self.which]}

    @property
    def shown(self) -> list[tuple[int, dict]]:
        """The places and the players for which there is room."""
        return [row for row in self.mine.plan[:ROWS] if isinstance(row, tuple)]

    @property
    def end(self) -> int:
        """The first row below the list."""
        return FIRST + min(ROWS, len(self.mine.plan))

    @property
    def lines(self) -> list[tuple[int, dict | None]]:
        """Every row of the list, and the steps of its player."""
        return [(FIRST + i, self.line(row[1]) if isinstance(row, tuple) else None) for i, row in enumerate(self.mine.plan[:ROWS])]

    def line(self, p: dict) -> dict:
        _, parts, shown, points = SHORT[self.stat]
        mine, rival = self.games.get(p["player_id"], []), self.rivals[p["player_id"]]
        now = [r for r in mine if r["season"] == NOW]
        sets = now, now[:5], now[:10], now[:20], [r for r in mine if r["opponent_id"] == rival and r["season"] > NOW - 3]
        values = [[milestones.value(r, parts, self.points) for r in rows] for rows in sets]
        averages, w = [milestones.mean(v) for v in values], self.which
        size = 1 if not points else 5 if max((a for a in averages if a is not None), default=0) >= 15 else 2
        return {"player": p["player"], "team": p["team"], "n": len(values[w]), "games": [len(v) for v in values], "shown": shown, "averages": averages,
                **milestones.steps(values[w], averages, averages[w], size, shown)}


@cache
def cases() -> dict[str, Case]:
    return {name: Case(name, **settings()[name]) for name in CASES}


# The workbooks

SHARED: dict[str, object] = {}              # what all processes need: they begin with a copy of it


def _write(case: Case, path, more: tuple) -> None:
    data.BLOCKS, data.LEAGUE_ROWS = {}, ()
    names = (*NEEDED, *WITH_MILESTONES) if case.game else NEEDED
    fill.SHEETS = [s for s in SHEETS if s.name in names]                # in this process only
    games = [{k: v for k, v in r.items() if k not in UNUSED} for r in case.rows]
    fill.write(path, case.mine.written() | {"PlayerGames": games}, case.picks, more)


def _calculate(names: tuple, folder) -> dict:
    """Several cases in one run of LibreOffice, read in the same process."""
    paths, asked, found, used = [folder / f"{CASES.index(name)}.xlsx" for name in names], SHARED["questions"], {}, {}
    questions = marks.Sheet("Asked", "", lambda page: [page.write(i, 0, (f"={text}", 0)) for i, text in enumerate(asked)])
    for name, path in zip(names, paths):
        case = cases()[name]
        last = {NAME: case.end + 3, tonight.NAME: FIRST + min(ROWS, len(case.other.plan)) + 3, "Milestones": 999 if case.game else 0}
        used[name] = [rule for row, rule in SHARED["rules"] if row <= last[rule[0]]]                # the marks down to three rows below each list
        _write(case, path, (marks.sheet(used[name]), questions))
    with SHARED["turn"]:
        fill.calculate(paths[0], folder, *paths[1:])
    for name, path in zip(names, paths):
        book, alone, never = fill.read_analysis(folder / "calculated" / path.name), {}, set()
        for r, (sheet, cell, _, (color, _, _, drawn, text)) in enumerate(used[name], start=1):
            if book["Marks"].cell(r, 1).value == 1:             # LibreOffice applies only the first rule that is true
                alone.setdefault((sheet, cell), (color, drawn))
                never |= {(sheet, cell)} if text == milestones.NEVER else set()
        found[name] = {"sheets": {s: Grid(book[s]) for s in (NAME, tonight.NAME, "Milestones", "Lists") if s in book.sheetnames}, "marks": marks.shown(book, used[name]), "alone": alone, "never": never,
                       "asked": [book["Asked"].cell(i, 1).value for i in range(1, len(asked) + 1)], "names": {n: d.attr_text for n, d in book.defined_names.items()}}
        (folder / "calculated" / path.name).unlink()
        path.unlink()
    return found


@pytest.fixture(scope="module")
def empty(tmp_path_factory):
    """The workbook before the first refresh."""
    path = tmp_path_factory.mktemp("empty") / "empty.xlsx"
    fill.write(path, {})
    return path


@pytest.fixture(scope="module")
def formulas(empty):
    return openpyxl.load_workbook(empty)


@pytest.fixture(scope="module")
def stored(empty):
    return openpyxl.load_workbook(empty, data_only=True)


@pytest.fixture(scope="module")
def ws(formulas):
    return formulas[NAME]


@pytest.fixture(scope="module")
def printed(empty) -> str:
    """The area to print. It ends with a formula, which openpyxl does not read."""
    with zipfile.ZipFile(empty) as z:
        areas = re.findall(r'<definedName name="_xlnm\.Print_Area"[^>]*>([^<]*)<', z.read("xl/workbook.xml").decode())
    area, = (a for a in map(unescape, areas) if a.startswith(f"'{NAME}'!"))
    return area


def list_of(ws, at: str) -> str:
    """Where the list of a yellow cell comes from."""
    return next(rule.formula1.lstrip("=") for rule in ws.data_validations.dataValidation if at in rule.sqref)


@pytest.fixture(scope="module")
def found(empty, ws, printed, tmp_path_factory):
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    steps = {(col + 1, row + 1) for row, _, _ in milestones.ROWS for col in milestones.STEPS}
    rules = marks.rules(empty, (NAME, tonight.NAME), last_row=MARKED) + [r for r in marks.rules(empty, ("Milestones",), last_row=milestones.BARS[-1] + 18) if range_boundaries(r[1])[:2] in steps]
    calculated, everything, context, parts = {}, cases(), get_context("fork"), min(3 * PROCESSES, len(CASES))
    # The size of the area to print, and of the two lists that end with their last entry: only a formula can tell
    questions = [f"ROWS({printed})", f"COLUMNS({printed})", *(f"ROWS({list_of(ws, at)})" for at in ("E4", "H4"))]
    SHARED.update(rules=[(range_boundaries(rule[1])[1], rule) for rule in rules], questions=questions, turn=context.BoundedSemaphore(JOBS))
    with ProcessPoolExecutor(PROCESSES, mp_context=context) as pool:
        for job in [pool.submit(_calculate, CASES[i::parts], tmp_path_factory.mktemp(f"part{i}")) for i in range(parts)]:
            calculated |= job.result()
    for name, case in everything.items():
        case.__dict__ |= calculated[name]
        case.ws, case.sources = case.sheets[NAME], {at: list_of(ws, at) for at in ("E4", "H4")}
        for part, sheet in ((case.mine, NAME), (case.other, tonight.NAME)):         # as test_tonight.py reads a case
            part.ws = Left(case.ws, case.new) if sheet == NAME else case.sheets[sheet]
            part.marks = {(tonight.NAME, cell): look for (s, cell), look in case.marks.items() if s == sheet}
            # Below the third empty row the rules are the same, and the cells are as empty
            end = FIRST + min(ROWS, len(part.plan))
            part.marks |= {(tonight.NAME, f"{get_column_letter(c)}{r}"): look for c in LEFT for r in range(end + 4, MARKED + 1) if (look := part.marks.get((tonight.NAME, f"{get_column_letter(c)}{end + 1}")))}
    return everything


@pytest.fixture(params=CASES)
def case(request, found):
    return found[request.param]


def highlighted(look: dict) -> tuple[bool, bool]:
    """Green, and with a dashed line."""
    return look.get("fill") == GREEN, any("ashed" in line for line in look.get("drawn", ()))


# The left part

def test_the_left_part_is_what_tonight_must_show(case):
    """Against the separate calculation of test_tonight.py: the list, the marks, and the lines above it."""
    tonight.test_every_row_in_order(case.mine)
    tonight.test_marks_and_grey(case.mine)
    tonight.test_the_lines_above_the_list(case.mine)
    assert [case.ws.cell(8, c).value for c in (2, 18, 20)] == ["Who plays", f"{case.mine.stat} average", f"Opponent allows, {case.mine.stat}"]
    assert case.ws["B1"].value == NAME


@pytest.mark.parametrize("name", [name for name in CASES if name not in ALIKE])
def test_tonight_follows_its_own_yellow_cells(found, name):
    """Whatever stands in those of the other sheet. test_tonight.py has the cases with the same choices."""
    case = found[name]
    assert case.other.ws["B2"].value in (None, "") and case.other.picks != case.mine.picks
    tonight.test_every_row_in_order(case.other)
    tonight.test_marks_and_grey(case.other)
    tonight.test_the_lines_above_the_list(case.other)


@pytest.mark.parametrize("name", ALIKE)
def test_with_the_same_choices_both_sheets_show_the_same(found, name):
    """Every cell from A to U, and every mark."""
    case = found[name]
    here, there = case.ws, case.sheets[tonight.NAME]
    for r in range(1, FIRST + ROWS + 5):
        for c in LEFT:
            if (r, c) not in ((1, 2), (2, 2)):
                assert here.cell(r, c).value == there.cell(r, c).value, here.cell(r, c).coordinate
    assert [m for m in pieces(here["B2"].value) if m not in case.new] == pieces(there["B2"].value)
    looks = [{cell: look for (s, cell), look in case.marks.items() if s == sheet and range_boundaries(cell)[0] <= LEFT[-1]} for sheet in (NAME, tonight.NAME)]
    assert looks[0] == looks[1] and (looks[0] or not case.shown)


def test_the_sheets_look_the_same(formulas, ws):
    """Formats, notes, widths, heights, merged cells, what stays in view, and the rows that every page repeats."""
    there = formulas[tonight.NAME]
    for r in range(1, FIRST + ROWS + 5):
        assert ws.row_dimensions[r].height == there.row_dimensions[r].height, r
        for c in LEFT:
            one, two = ws.cell(r, c), there.cell(r, c)
            assert one._style == two._style and bool(one.value) == bool(two.value), one.coordinate
            assert (one.comment and one.comment.text) == (two.comment and two.comment.text), one.coordinate
    sizes = [{c: (d.width, d.hidden) for d in sheet.column_dimensions.values() for c in range(d.min, d.max + 1) if c <= LEFT[-1]} for sheet in (ws, there)]
    assert sizes[0] == sizes[1] and len(sizes[0]) == len(LEFT) and sizes[0][1][1]
    merged = [{str(area) for area in sheet.merged_cells.ranges if area.min_col <= LEFT[-1]} for sheet in (ws, there)]
    assert merged[0] == merged[1] and merged[0]
    assert ws.freeze_panes == there.freeze_panes == f"D{FIRST}" and ws.print_title_rows == there.print_title_rows == "$8:$9"


# The steps

def test_the_steps(case):
    """The texts of all ten cells in every row of the list, and nothing below it."""
    lines = dict(case.lines)
    for r in range(FIRST, FIRST + ROWS + 5):
        got, x = [case.ws.cell(r, c).value for c in STEPS], lines.get(r)
        if x is None or case.name in NO_STEPS:
            assert got == [None] * 10, r
            continue
        wanted = [f"{(k := x['first'] + i) * x['size']}+" + (f"  {x['reached'](k)}/{x['n']}" if x["n"] else "") if i < x["shown"] else None for i in range(10)]
        assert got == wanted, (r, x["player"], case.stat)


def test_green_dashed_and_light_grey(case):
    for r, x in case.lines[:MARKED - FIRST + 1]:
        if x is None:
            continue                            # the headings have a test of their own
        for i, c in enumerate(STEPS):
            cell, k = case.ws.cell(r, c).coordinate, x["first"] + i if i < x["shown"] and case.name not in NO_STEPS else None
            look = case.marks.get((NAME, cell), {})
            assert highlighted(look) == ((k == x["green"], k == x["safe"]) if k else (False, False)), (cell, x["player"])
            assert look.get("fill") in (None, GREEN) and (not highlighted(look)[0] or look.get("drawn")), cell       # a border too: never color alone
            never = k is not None and x["n"] > 0 and x["reached"](k) == 0
            assert ((NAME, cell) in case.never) == never and not (never and any(highlighted(look))), (cell, x["player"])
            assert case.alone.get((NAME, cell), (None, frozenset())) == (look.get("fill"), look.get("drawn", frozenset())), cell


def test_headings_keep_their_color_and_the_rows_below_are_white(case):
    """Through the ten columns, as in the left part."""
    rows = [(r, tonight.NAVY if " at " in row else tonight.TINT) for r, row in enumerate(case.mine.plan[:ROWS], start=FIRST) if isinstance(row, str)]
    for r, color in rows + [(r, tonight.WHITE) for r in range(case.end, min(case.end + 3, FIRST + ROWS))]:
        if r <= MARKED:
            cells = [case.ws.cell(r, c).coordinate for c in (*LEFT[1:], *STEPS)]
            assert {case.marks.get((NAME, cell), {}).get("fill") for cell in cells} == {color} == {case.alone[NAME, cell][0] for cell in cells}, r


def test_the_headings_of_the_steps(case):
    assert case.ws["V8"].value == f"{case.stat}: steps, and in how many games each was reached"
    assert case.ws["V9"].value == ("Against the opponent, last 3 seasons" if case.which == 4 else BY[case.which])
    assert not [c for c in STEPS[1:] for r in (8, 9) if case.ws.cell(r, c).value]


def test_the_notes_on_the_steps(case):
    """Between the yellow cells and the headings: how to read a step, the two samples, and what to know about the statistic."""
    texts = [text for r in range(5, 8) for c in STEPS if (text := case.ws.cell(r, c).value)]
    assert texts[0] == case.ws["V5"].value == LEGEND[0] + LARGER * SHORT[case.stat][3] and LEGEND[1] in texts
    assert [t for t in texts if re.fullmatch(r"\d+\+  \d+/\d+", t)] == ["20+  7/10", "15+  9/10"]
    safer, = (t for t in texts if t.startswith("safer"))
    assert "reached more often" in safer and "60%" in safer
    scoring = OWN if case.picks.get("ScoringPick") == OWN else SCORING
    begin = {"TOV": "Fewer is better. Green and dashed only say how often.  ", "FPTS": f"Scoring: {scoring.replace('_', ' ')}, picked on the Fantasy sheet.  "}.get(case.stat, "")
    note, = (t for t in texts if "Light grey" in t)
    assert [m for m in pieces(note) if m != NO_GREEN] == pieces(begin + LIGHT) and len(texts) == 6
    assert NO_GREEN in pieces(note) or begin                                        # where there is room for it


def test_the_message_line(case):
    """First what Tonight says, then what is wrong with the steps, and at the end that the games may be over."""
    left = pieces(case.sheets[tonight.NAME]["B2"].value) if case.alike else []
    assert pieces(case.ws["B2"].value) == [m for m in left if m != OVER] + case.new + [OVER] * (OVER in left)
    if case.name == "no games":
        assert left == [NO_GAMES]


def test_nothing_shows_an_error(case):
    """Neither the sheet nor its columns on Lists. Those of the charts have #N/A on purpose, where a line ends."""
    mine = {column_index_from_string(col) for n, text in case.names.items() if n.startswith(("Tm", "Tonight")) for col in re.findall(r"Lists!\$([A-Z]+)\$", text)}
    assert len(mine) > 40
    assert not [(sheet, at) for sheet in (NAME, "Lists") for at, v in case.sheets[sheet].values.items() if re.match(r"#(N/A|[A-Z/0]+[!?])", str(v)) and (sheet == NAME or at[1] in mine)]


def test_only_the_rows_of_the_list_are_printed(case):
    assert case.asked[:2] == [max(case.end - 1, FIRST), STEPS[-1] - 1]              # from B1 on. An empty list: with one empty row


def test_the_lists_of_days_and_games(case):
    """They end with the last day and the last game."""
    for at, rows, wanted in (("E4", case.asked[2], ["Next game day", *case.mine.days]), ("H4", case.asked[3], ["All", *(f"{g['away_team']} at {g['home_team']}" for g in case.mine.games)])):
        first = re.match(r"Lists!\$([A-Z]+)\$(\d+)", case.names[case.sources[at]])
        assert [case.sheets["Lists"][f"{first[1]}{int(first[2]) + i}"].value for i in range(rows)] == wanted, at


# Against Milestones

def looks_of(case: Case, sheet: str, row: int, columns) -> tuple:
    """The ten steps of a row: the text, and whether it is green, dashed and light grey."""
    cells = [case.sheets[sheet].cell(row, c) for c in columns]
    return tuple((c.value, *highlighted(case.marks.get((sheet, c.coordinate), {})), (sheet, c.coordinate) in case.never) for c in cells)


def test_milestones_shows_the_same_steps(found):
    """Read from both sheets, for the players of one game that both show, without any calculation here."""
    stats, choices, compared = set(), set(), 0
    for case in (c for c in found.values() if c.game):
        there, group = {}, list(SHORT).index(case.stat)
        for r, g, _ in milestones.ROWS:
            player, team = (case.sheets["Milestones"].cell(r + 1, c + 1).value for c in (milestones.PLAYER, milestones.TEAM))
            if g == group and player:
                there[re.sub(r" \(missed \d+\)$", "", player), team] = looks_of(case, "Milestones", r + 1, [c + 1 for c in milestones.STEPS])
        both = [(r, key) for r, row in enumerate(case.mine.plan[:MARKED - FIRST + 1], start=FIRST) if isinstance(row, tuple) and (key := (row[1]["player"], row[1]["team"])) in there]
        for r, key in both:
            assert looks_of(case, NAME, r, STEPS) == there[key], (case.name, key)
        assert both or case.name == CASES[0], case.name         # on some days nobody of the first published game may fit
        stats, choices, compared = stats | {case.stat}, choices | {case.which}, compared + len(both)
    assert stats == set(SHORT) and choices == set(range(5)) and compared > 100


def test_the_cases_show_what_they_are_for(found):
    """With invented games or after a change of the data, so that this holds at any time of the year."""
    assert set(settings()) == set(CASES) and len(CASES) == len(set(CASES)) and all((name in ALIKE) == case.alike for name, case in found.items())
    assert {c.stat for c in found.values() if c.steps in SHORT} == set(SHORT)                                       # each one picked
    assert {c.mine.stat for c in found.values() if c.steps in (None, "", SAME)} == set(tonight.STATS)               # each one from Sort by
    assert {(c.mine.by_game, c.which) for c in found.values()} == {(layout, which) for layout in (True, False) for which in range(5)}
    lines = {name: [x for _, x in case.lines if x] for name, case in found.items()}
    assert len(found["a full day, everybody"].games) > ROWS                                                         # nearly all players of the pool
    assert len(found["a full day, everybody"].mine.games) == len(found["games of a full day, everybody"].mine.games) == 15
    young = [x for name in ("assists, few games", "P+R, few games", "P+A, few games") for x in lines[name]]
    assert max(x["games"][0] for x in young) <= 21 and {x["games"][0] for x in young} >= {1, 2, 3, 4}
    assert all(any(x["n"] == 0 for x in lines[name]) for name in ("steals, never met", "P+R, never met"))
    assert {x["games"][0] for name in CASES if name.endswith("a new season") for x in lines[name]} == {0} and not any(x["n"] for x in lines["true shooting, a new season"])
    moved, star = found["a player changed teams"], tonight._star["player_id"]
    x, new = next(moved.line(p) for _, p in moved.shown if p["player_id"] == star), tonight.CODES[tonight._home]
    assert x["team"] == tonight._home and new not in {r["team_id"] for r in moved.games[star] if r["season"] == NOW}
    assert {g["neutral_site"] for g in found["steals against the opponent, neutral"].mine.games} == {1}
    everything = [x for name in CASES if name.endswith("invented") for x in lines[name]]
    assert {(bool(x["green"]), bool(x["safe"])) for x in everything if x["n"]} == {(g, s) for g in (True, False) for s in (True, False)}
    assert {x["size"] for x in everything if x["shown"] == 10} == {1, 2, 5}
    assert any(x["safe"] and x["safe"] < x["first"] for x in everything)                                            # too far to the left to be shown
    assert any(10 * x["reached"](x["safe"]) == 6 * x["n"] for x in everything if x["safe"])                         # 60% exactly
    assert any(max(a for a in x["averages"] if a is not None) == 15 and x["size"] == 5 for x in lines["points, invented"])
    assert max(x["n"] for x in everything) == 50 and any(x["reached"](x["first"] + i) == 0 for x in everything if x["n"] for i in range(x["shown"]))

    def turned(name: str) -> set[str]:
        """The players whose newest game does not come first."""
        case, orders = found[name], {}
        for r in case.rows:
            orders.setdefault(r["player_id"], []).append(r["game_order"])
        return {player for player, order in orders.items() if order != sorted(order, reverse=True)}
    here = {p["player_id"] for _, p in found["sorted one player"].shown}
    assert turned("sorted by player and points") and not turned("rebounds against the opponent")
    assert (order := [player for player, _ in groupby(r["player_id"] for r in found["rebounds against the opponent"].rows)]) != sorted(order)
    assert len(turned("sorted one player")) == len(turned("sorted one who is left out")) == 1 and turned("sorted one player") <= here and not turned("sorted one who is left out") & here


# The file as it is published

def test_before_the_first_refresh_the_stored_texts_are_right(empty, stored, tmp_path):
    """Excel shows them until editing is enabled."""
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    here, calculated = stored[NAME], fill.read_analysis(fill.calculate(empty, tmp_path))[NAME]
    assert here["B1"].value == NAME and here["B2"].value == NO_DATA
    assert here["V8"].value == "FPTS: steps, and in how many games each was reached" and here["V9"].value == TEN
    for row in here.iter_rows():
        for cell in row:
            assert (cell.value or None) == (calculated[cell.coordinate].value or None), cell.coordinate
    assert not [c.coordinate for row in here.iter_rows(min_row=FIRST) for c in row if c.value not in (None, "")]


def test_what_can_be_picked(formulas, stored, ws):
    """Yellow cells of its own at the places of Tonight, and two more above the steps."""
    there = formulas[tonight.NAME]
    where = {n: d.attr_text.replace("$", "") for n, d in formulas.defined_names.items() if n.endswith("Pick")}
    rules = [{str(rule.sqref): rule for rule in sheet.data_validations.dataValidation} for sheet in (ws, there)]
    for pick in PICKS:
        at = where[f"Tonight{pick}Pick"].split("!")[1]
        assert where[f"Tm{pick}Pick"] == f"'{NAME}'!{at}" and where[f"Tonight{pick}Pick"] == f"Tonight!{at}" and ws[at].value == there[at].value, pick
        one, two = (r[at] for r in rules)
        assert (one.type, one.operator, one.showErrorMessage, one.error) == (two.type, two.operator, two.showErrorMessage, two.error), pick
        assert one.formula1 in (two.formula1, two.formula1.replace("Tonight", "Tm")), pick
    steps, by = (where[f"Tm{pick}Pick"].split("!")[1] for pick in ("Steps", "By"))
    assert len(rules[0]) == len(PICKS) + 2 and set(rules[0]) - set(rules[1]) == {steps, by}

    def offered(at: str) -> list[str]:
        source = list_of(ws, at)
        if source.startswith('"'):
            return source.strip('"').split(",")
        area = formulas.defined_names[source].attr_text if source in formulas.defined_names else source
        return [c.value for row in stored["Lists"][area.split("!")[1].replace("$", "")] for c in row]
    assert offered(steps) == [SAME, *SHORT] and offered(by) == list(BY)
    assert [ws[at].value for at in (steps, by)] == [SAME, TEN]
    for at, label in ((steps, "Steps for"), (by, "Highlight by")):
        col, row, *_ = range_boundaries(at)
        assert row == 4 and col in STEPS and ws.cell(3, col).value == label and ws[at].fill.fgColor.rgb[2:] == INPUT
        assert rules[0][at].type == "list" and rules[0][at].showErrorMessage


def test_where_the_steps_stand(ws):
    """Ten columns right of Rank, without a gap, and only hidden ones behind them."""
    sizes = {c: d for d in ws.column_dimensions.values() for c in range(d.min, d.max + 1)}
    assert ws["U9"].value == "Rank" and len({sizes[c].width for c in STEPS}) == 1 and sizes[STEPS[0]].width >= 10 and not any(sizes[c].hidden for c in STEPS)
    assert all(sizes[c].hidden for c in range(STEPS[-1] + 1, ws.max_column + 1))
    assert {ws.cell(1, c).fill.fgColor.rgb[2:] for c in STEPS} == {tonight.NAVY}
    for r, color in ((8, tonight.NAVY), (9, BLUE)):
        head = ws.cell(r, STEPS[0])
        assert f"V{r}:AE{r}" in {str(area) for area in ws.merged_cells.ranges} and head.fill.fgColor.rgb[2:] == color, r
        assert head.alignment.horizontal == "center" and head.font.color.rgb[2:] == tonight.WHITE and head.font.b, r

    def ground(cell) -> tuple:
        return cell.fill.fill_type, cell.fill.fgColor.rgb, cell.border.bottom.style, cell.border.bottom.color.rgb
    for r in range(FIRST, FIRST + ROWS):            # every second row is tinted, as on the left
        assert {ground(ws.cell(r, c)) for c in STEPS} == {ground(ws.cell(r, LEFT[-1]))} and {ws.cell(r, c).alignment.horizontal for c in STEPS} == {"center"}, r


def test_the_samples_look_like_the_marks(formulas, ws):
    """Those of Milestones: green with a border, blue with a dashed one, and light grey."""
    cells = {c.value: c for row in ws.iter_rows(min_row=5, max_row=7, min_col=STEPS[0], max_col=STEPS[-1]) for c in row if c.value}
    there = {c.value: c for c in formulas["Milestones"][5] if c.value}
    for text in ("20+  7/10", "15+  9/10"):
        assert all(getattr(cells[text]._style, part) == getattr(there[text]._style, part) for part in ("fontId", "fillId", "borderId")), text
    assert (cells["20+  7/10"].fill.fgColor.rgb[2:], cells["20+  7/10"].border.left.style) == (GREEN, "thin") and cells["15+  9/10"].border.left.style.endswith("ashed")
    note = next(c for text, c in cells.items() if "Light grey" in text)
    assert note._style.fontId == ws["C6"]._style.fontId and note.font.i                       # as the other notes

    def looks(name: str, columns, top: int) -> set[tuple]:
        """Fill, color and weight of the text, and the four borders of the rules for the steps, which begin in row `top`."""
        dxfs = [rule.dxf for area in formulas[name].conditional_formatting for rule in area.rules if (at := range_boundaries(str(area.sqref).split()[0]))[0] in columns and at[1] == top]
        return {(d.fill and d.fill.bgColor.rgb, d.font and d.font.color and d.font.color.rgb, bool(d.font and d.font.b),
                 *(d.border and getattr(d.border, side) and (getattr(d.border, side).style, getattr(d.border, side).color and getattr(d.border, side).color.rgb) for side in ("left", "right", "top", "bottom"))) for d in dxfs}
    marked = looks("Milestones", [c + 1 for c in milestones.STEPS], milestones.ROWS[0][0] + 1)
    assert len(marked) == 3 and marked <= looks(NAME, STEPS, FIRST)


def test_the_marks_reach_the_last_row(ws):
    """The other tests calculate them down to row 200."""
    areas = [range_boundaries(str(area)) for block in ws.conditional_formatting for area in block.sqref.ranges]
    assert {bottom for _, top, _, bottom in areas if top >= FIRST} == {FIRST + ROWS - 1} and {top for _, top, _, _ in areas if top > 4} == {FIRST}
    assert all(ws.cell(FIRST + ROWS - 1, c).value for c in STEPS) and not any(ws.cell(FIRST + ROWS, c).value for c in STEPS)


def test_the_notes_have_room(case, ws):
    """Each ends before the next one begins, and in the last column at the latest: what stands behind it is hidden."""
    sizes = {c: d.width for d in ws.column_dimensions.values() for c in range(d.min, d.max + 1)}
    for r in (3, 5, 6, 7):
        filled = [c for c in STEPS if case.ws.cell(r, c).value]
        for c, after in zip(filled, [*filled[1:], STEPS[-1] + 1]):
            text = str(case.ws.cell(r, c).value)
            assert 0.9 * len(text) <= sum(sizes[k] for k in range(c, after)), (r, text)          # a letter is on average narrower than a digit


def test_one_page_wide(ws, printed):
    assert ws.page_setup.orientation == "landscape" and ws.sheet_properties.pageSetUpPr.fitToPage
    assert (ws.page_setup.fitToWidth or 1, ws.page_setup.fitToHeight) == (1, 0) and printed.startswith(f"'{NAME}'!$B$1:")


def test_its_place_and_its_names(formulas):
    names = [s.name for s in SHEETS]
    assert names.index(NAME) == names.index(tonight.NAME) + 1
    here = [n for n, d in formulas.defined_names.items() if f"'{NAME}'!" in d.attr_text]
    assert here and all(n.startswith("Tm") for n in here), here
    assert {f"Tm{pick}Pick" for pick in (*PICKS, "Steps", "By")} <= set(here)
    assert NAME in " ".join(str(c.value) for row in formulas["Start"].iter_rows() for c in row if c.value)


# How quickly it calculates

def whole_columns(formula: str) -> int:
    """How often a formula reads a column of PlayerGames from the first row to the last. INDEX takes one cell of it, unless its row is 0 or missing."""
    count = len(re.findall(r":INDEX\(PlayerGames\[[^\]]*\],ROWS\(", formula))
    for m in re.finditer(r"PlayerGames\[(?!#Headers\])[^\]]*\]", formula):
        ahead, behind = formula[:m.start()], formula[m.end():]
        count += not (ahead.endswith("ROWS(") or ahead.endswith("INDEX(") and not re.match(r"\)|,\s*0?\s*[,)]", behind))
    return count


@pytest.mark.parametrize("formula, count", [
    ("=MATCH(A1,PlayerGames[player_id],0)", 1), ("=COUNTIF(INDEX(PlayerGames[pts],B1):INDEX(PlayerGames[pts],B2),5)", 0), ("=INDEX(PlayerGames[pts],0)", 1), ("=SUM(INDEX(PlayerGames[#Data],0,3))", 1),
    ("=IF(B1>ROWS(PlayerGames[pts]),0,1)", 0), ("=MATCH(B1,PlayerGames[#Headers],0)", 0), ("=SUM(INDEX(PlayerGames[pts],B1):INDEX(PlayerGames[pts],ROWS(PlayerGames[pts])))", 1),
    ("=SUMPRODUCT((PlayerGames[a]=B1)*PlayerGames[b])", 2)])
def test_what_reads_a_whole_column(formula, count):
    assert whole_columns(formula) == count


class Needs:
    """The formulas of the workbook, the cells that each one names, also behind a name, and the yellow cells."""

    def __init__(self, book) -> None:
        self.names, self.text, self.known, self.yellow, self.places = {n: d.attr_text for n, d in book.defined_names.items()}, {}, {}, set(), {}
        for sheet in book:
            for c in (c for row in sheet.iter_rows() for c in row if c.value is not None or c.has_style):
                text, at = c.value.text if isinstance(c.value, ArrayFormula) else c.value, (sheet.title, c.column, c.row)
                if sheet.title != "Lists" and c.fill.fill_type and c.fill.fgColor.rgb == "FF" + INPUT:
                    self.yellow.add(at)
                if isinstance(text, str) and text.startswith("="):
                    self.text[at] = text
        for sheet, col, row in {*self.text, *self.yellow}:
            self.places.setdefault((sheet, col), set()).add(row)

    def areas(self, cell: tuple) -> set[tuple]:
        if cell not in self.known:
            self.known[cell] = ranges.areas(self.text[cell], cell[0], cell[2], self.names) if cell in self.text else set()
        return self.known[cell]

    def reach(self, start: list[tuple]) -> set[tuple]:
        """These cells and all that they depend on."""
        seen, areas, waiting = set(start), set(), list(start)
        while waiting:
            for area in self.areas(waiting.pop()) - areas:
                areas.add(area)
                sheet, left, top, right, bottom = area
                new = {(sheet, col, row) for col in range(left, right + 1) for row in self.places.get((sheet, col), set()).intersection(range(top, bottom + 1))} - seen
                seen |= new
                waiting += new
        return seen

    def slow(self, cell: tuple) -> int:
        """How often a cell reads a whole column of PlayerGames, also behind a name."""
        return whole_columns(re.sub(r"\b[A-Z]\w+\b(?![\[(!])", lambda m: self.names[m[0]] if "PlayerGames[" in self.names.get(m[0], "") else m[0], self.text.get(cell, "")))


@pytest.fixture(scope="module")
def needs(formulas) -> Needs:
    return Needs(formulas)


def test_a_click_searches_no_whole_column(needs):
    """PlayerGames has about 100,000 rows. A formula that reads all of them may depend on the data alone: then a click in a
    yellow cell does not calculate it again. Two of them per player, MATCH and COUNTIF, are the most that a refresh should cost."""
    slow = {cell: n for cell in needs.reach([cell for cell in needs.text if cell[0] == NAME and cell[2] <= FIRST]) if (n := needs.slow(cell))}         # all rows have the same formulas
    assert slow and {cell[0] for cell in slow} == {"Lists"}
    assert sum(slow.values()) <= 2 * POOL + 5, sum(slow.values())
    again = [needs.text[cell] for cell in slow if needs.reach([cell]) & needs.yellow]
    assert not again, (len(again), again[0])


def test_no_sheet_reads_a_yellow_cell_of_the_other(needs):
    for name, other in ((NAME, tonight.NAME), (tonight.NAME, NAME)):
        reached = needs.reach([cell for cell in needs.text if cell[0] == name and cell[2] <= FIRST]) & needs.yellow
        assert {cell[0] for cell in reached} >= {name} and not {cell for cell in reached if cell[0] == other}, name


def test_the_yellow_cells_are_found(needs):
    """Otherwise the tests above would find nothing."""
    assert [sum(cell[0] == name for cell in needs.yellow) for name in (NAME, tonight.NAME)] == [len(PICKS) + 2, len(PICKS)]
    assert sum(cell[0] == NAME for cell in needs.reach([(NAME, STEPS[0], FIRST)]) & needs.yellow) == len(PICKS) + 2


def test_all_rows_have_the_same_formulas(ws):
    """The test above follows those of the first row."""
    def of_row(r: int) -> list[str]:
        return [re.sub(rf"(?<![\d.])\d+(?![\d.])", lambda m: {str(r): "row", str(r - FIRST + 1): "place"}.get(m[0], m[0]), str(c.value)) for c in ws[r]]
    first = of_row(FIRST + 300)
    assert all(of_row(r) == first for r in range(FIRST + 100, FIRST + ROWS))


def test_an_average_just_below_a_step_reaches_it(needs):
    """An average of 25 can be 24.9999999999 in a computer. INT and >= of LibreOffice forgive that, those of Excel do not: so
    no calculation here can show a missing ROUND, only the formulas can. The other INT only counts games."""
    cells = [cell for cell in needs.reach([(NAME, c, FIRST) for c in STEPS]) if cell[0] == NAME and cell[2] == FIRST and cell[1] > STEPS[-1]]
    cut = [needs.text[cell] for cell in cells if "INT(" in needs.text[cell]]
    assert len(cut) >= 3 and not [text for text in cut if re.search(r"INT\((?!ROUND\(|\(6\*)", text)]
    assert [text for cell in cells if re.search(r"ROUND\(MAX\([^()]*\),9\)>=15", text := needs.text[cell])]


def test_the_marks_look_nothing_up_in_the_data(ws):
    """A conditional format is calculated again whenever the sheet is drawn."""
    assert not [f for area in ws.conditional_formatting for rule in area.rules for f in rule.formula if re.search(r"\w\[", f)]


def test_what_both_sheets_need_is_calculated_once(formulas):
    """A column of helper cells, or a list, that does not depend on a yellow cell serves both sheets."""
    columns = {}
    for name, d in formulas.defined_names.items():
        if re.match(r"Tm|Tonight", name) and re.fullmatch(r"Lists!\$[A-Z]+\$\d+:\$[A-Z]+\$\d+", d.attr_text):
            cells = tuple(str(c.value) for row in formulas["Lists"][d.attr_text.split("!")[1].replace("$", "")] for c in row)
            columns.setdefault(cells, []).append(name)
    assert columns and not [names for names in columns.values() if len(names) > 1]


def test_only_the_message_reads_the_clock(formulas, ws):
    """Excel calculates everything that depends on TODAY() again after every click, on every sheet."""
    assert [c.coordinate for row in ws.iter_rows() for c in row if "TODAY(" in str(c.value)] == ["B2"]
    assert not [c.coordinate for row in formulas["Lists"].iter_rows() for c in row if "TODAY(" in str(getattr(c.value, "text", c.value))]


def test_the_dictionary_explains_the_light_grey_steps(formulas):
    where, = ([str(v) for v in row if v] for row in formulas["Dictionary"].iter_rows(values_only=True) if any(str(v).lower().startswith("light grey") for v in row))
    assert "ot reached in any of these games" in " ".join(where) and where[-1].split(", ") == ["Milestones", NAME]


def test_the_words(ws):
    """No summary, and nothing on what may come."""
    texts = " ".join(c.value for row in ws.iter_rows() for c in row if isinstance(c.value, str))
    assert not re.search(r"\b(he|she|his|her|summary)\b", texts, re.I)
