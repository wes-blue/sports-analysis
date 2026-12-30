import random
import shutil
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from multiprocessing import get_context
from pathlib import Path

import openpyxl
import pytest

import fill
import marks
from cases import CASES, SORTED, T, fantasy, history_for, log_for
from nbaworkbook.sheets import data


@dataclass
class Case:
    name: str
    picks: dict         # the yellow cells that differ from the defaults
    rows: dict          # the data, in the order of the sheets
    book: openpyxl.Workbook
    marks: dict         # (sheet, cell) -> the fill and number format from the conditional formats

    def pick(self, name, default):
        return self.picks.get(name, default)

    @property
    def fantasy(self):
        return fantasy(self.picks)

    def fill(self, sheet, cell):
        return self.marks.get((sheet, cell.coordinate), {}).get("fill")


def rows_of(name: str) -> dict:
    picks = CASES[name]
    rows = T | {"GameLog": log_for(picks), "PlayerGames": history_for(picks)}
    rows["PlayerMonths"] = [r for r in T["PlayerMonths"] if r["player"] in (picks.get("TrendPick1", "LeBron James"), "Aaron Gordon")]
    rows["PlayerHistory"] = T["PlayerHistory"][:2000]        # all of it: in test_matchup_props.py
    if name in SORTED:                              # a person sorted the data sheets in another way
        rows = {q: random.Random(5).sample(t, len(t)) for q, t in rows.items()}
    return rows


def _calculate(name: str, folder: Path, rules: list) -> Path:
    data.BLOCKS, data.LEAGUE_ROWS = {}, ()          # tested in test_workbook.py; here LibreOffice would need 40 seconds for them
    fill.write(folder / "book.xlsx", rows_of(name), CASES[name], (marks.sheet(rules),))
    return fill.calculate(folder / "book.xlsx", folder)


@pytest.fixture(autouse=True, scope="module")
def marks_stay_on():
    """GitHub runs all files in one process: a file that switches the marks of the data sheets off must switch them on again."""
    before = data.BLOCKS, data.LEAGUE_ROWS
    yield
    after = data.BLOCKS, data.LEAGUE_ROWS
    data.BLOCKS, data.LEAGUE_ROWS = before
    assert after == before


@pytest.fixture(scope="session")
def books(tmp_path_factory):
    """Each case filled with data and calculated by LibreOffice, four at the same time."""
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    empty = tmp_path_factory.mktemp("empty") / "empty.xlsx"
    fill.write(empty, {})
    rules = marks.rules(empty)
    with ProcessPoolExecutor(4, mp_context=get_context("fork")) as pool:
        jobs = {name: pool.submit(_calculate, name, tmp_path_factory.mktemp(name), rules) for name in CASES}
    found = {name: fill.read_analysis(job.result()) for name, job in jobs.items()}
    return {name: Case(name, CASES[name], rows_of(name), book, marks.shown(book, rules)) for name, book in found.items()}


@pytest.fixture(params=CASES)
def case(request, books):
    return books[request.param]
