"""The Dictionary sheet explains every column of every data sheet."""

import re

import openpyxl
import pytest

from nbaworkbook.__main__ import build
from nbaworkbook.queries import PIPELINE, queries
from nbaworkbook.sheets.dictionary import ENTRIES, SETS

COLUMNS = {q.name: q.columns for q in queries()}


@pytest.fixture(scope="module")
def ws(tmp_path_factory):
    path = tmp_path_factory.mktemp("dictionary") / "book.xlsx"
    build(path)
    return openpyxl.load_workbook(path)["Dictionary"]


@pytest.fixture(scope="module")
def lines(ws):
    """Names, meaning, sheets. The sheets are read from the text, as a person reads it."""
    found = []
    for name, meaning, sheets in ws.iter_rows(min_row=6, min_col=2, max_col=4, values_only=True):
        if meaning:
            words = sheets.removeprefix("All but ").split(", ")
            on = {s for word in words for s in SETS.get(word, (word,))}
            assert on <= COLUMNS.keys(), sheets
            found.append((name.split(", "), meaning, COLUMNS.keys() - on if sheets.startswith("All but ") else on))
    return found


def test_every_column_is_found_by_its_name_and_on_the_right_sheets(lines):
    explained = [(name, sheet) for names, _, sheets in lines for name in names if "..." not in name for sheet in sheets]
    assert len(explained) == len(set(explained))
    assert set(explained) == {(c, sheet) for sheet, columns in COLUMNS.items() for c in columns}


def test_patterns_name_the_sheets_that_have_such_columns(lines):
    patterns = [(names, sheets) for names, _, sheets in lines if "..." in names[0]]
    assert len(patterns) == 6
    for names, sheets in patterns:
        forms = [re.escape(name).replace(r"\.\.\.", ".+") for name in names]
        assert sheets == {sheet for sheet, columns in COLUMNS.items() if any(re.fullmatch(f, c) for f in forms for c in columns)}, names
        assert all(any(re.fullmatch(f, c) for columns in COLUMNS.values() for c in columns) for f in forms), names


def test_no_entry_is_left_out_by_mistake():
    """An entry without a sheet is not shown."""
    known = {c for columns in COLUMNS.values() for c in columns}
    names = [name for _, entries in ENTRIES for text, _ in entries for name in text.split(", ") if "..." not in name]
    assert {n for n in names if n not in known and "{set}" not in n} == set()


def test_the_mix_is_explained_as_the_update_calculates_it(lines):
    share = float(re.search(r"^SEASON_SHARE = ([\d.]+)", (PIPELINE / "src" / "nbapipe" / "tables.py").read_text(encoding="utf-8"), re.M)[1])
    assert f"{share:.0%} season average, {1 - share:.0%} last 10 games." in next(meaning for names, meaning, _ in lines if "mix_pts" in names)


def test_it_is_short_plain_and_easy_to_search(ws, lines):
    assert "Ctrl+F" in ws["B3"].value and ws.freeze_panes == "A6"
    assert [ws.cell(5, c).value for c in (2, 3, 4)] == ["Column", "Meaning", "Sheets"]
    assert all(short in ws["B4"].value and ", ".join(sheets) in ws["B4"].value for short, sheets in SETS.items())
    assert len(lines) < 95 and all(len(meaning) < 140 for _, meaning, _ in lines)
