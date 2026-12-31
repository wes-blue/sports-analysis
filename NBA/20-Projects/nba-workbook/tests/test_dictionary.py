"""The Dictionary sheet explains every short name and mark on the analysis sheets, and every column of every data sheet."""

import re

import openpyxl
import pytest

from nbaworkbook.__main__ import build
from nbaworkbook.queries import PIPELINE, queries
from nbaworkbook.sheets import fantasy
from nbaworkbook.sheets.dictionary import ENTRIES, PARTS, SETS
from nbaworkbook.sheets.stats import DEFENSE_STATS, PLAYER_STATS, PLAYER_TRENDS, TEAM_STATS, TEAM_TRENDS

COLUMNS = {q.name: q.columns for q in queries()}


@pytest.fixture(scope="module")
def book(tmp_path_factory):
    path = tmp_path_factory.mktemp("dictionary") / "book.xlsx"
    build(path)
    return openpyxl.load_workbook(path)


@pytest.fixture(scope="module")
def ws(book):
    return book["Dictionary"]


@pytest.fixture(scope="module")
def middle(ws):
    """The row in which the second part begins, the one with the columns."""
    assert [r for r in range(1, ws.max_row + 1) if ws.cell(r, 2).value == PARTS[0]] == [6]
    row, = (r for r in range(1, ws.max_row + 1) if ws.cell(r, 2).value == PARTS[1])
    return row


@pytest.fixture(scope="module")
def shorts(ws, middle):
    """The first part: names, meaning, sheets."""
    return [(name.split(", "), meaning, sheets.split(", ")) for name, meaning, sheets in ws.iter_rows(min_row=7, max_row=middle - 1, min_col=2, max_col=4, values_only=True) if meaning]


@pytest.fixture(scope="module")
def lines(ws, middle):
    """Names, meaning, sheets. The sheets are read from the text, as a person reads it."""
    found = []
    for name, meaning, sheets in ws.iter_rows(min_row=middle + 1, min_col=2, max_col=4, values_only=True):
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
    assert [ws.cell(5, c).value for c in (2, 3, 4)] == ["Name", "Meaning", "Sheets"]
    assert all(short in ws["B4"].value and ", ".join(sheets) in ws["B4"].value for short, sheets in SETS.items())
    assert len(lines) < 95 and all(len(meaning) < 140 for _, meaning, _ in lines)


# The short names and marks on the analysis sheets

SHEETS = ("Player", "Matchup", "Matchup Props", "Milestones", "Tonight", "Tonight Milestones", "Props", "Trends", "Fantasy",
          "Draft", "Draft Teams", "Draft Positions", "Draft History", "Draft Nights")
# Names of statistics that say everything themselves
PLAIN = {"Points", "Rebounds", "Assists", "Steals", "Blocks", "Turnovers", "Minutes", "Games played", "Wins", "Losses", "Points scored", "Efficiency", "Fantasy points",
         "Points + rebounds + assists", "Points + rebounds", "Points + assists", "Rebounds + assists", "Steals + blocks", "Three-pointers made", "Three-pointers attempted",
         "Field goals attempted", "Free throws attempted", "Field goal %", "Three-point %", "Free throw %"}
# Bars and calls on the sheets of the draft: plain words in capitals
CAPITALS = {sheet: set(re.findall("[A-Z]+", text)) for sheet, text in {
    "Draft": "MY PICKS, TAKEN BY OTHERS, MY TEAM SO FAR, YOUR TURN, BEST PLAYERS LEFT, ANY TEAM, ONLY TEAMS YOU DON'T HAVE, FEWER THAN OF YOURS ON THE TEAM",
    "Draft Teams": "TEAM, THE THREE BEST PLAYERS LEFT, WITH, PER GAME, MISSED GAMES", "Draft Positions": "GUARDS, FORWARDS, CENTERS",
    "Draft History": "PLAYER, ALL FOUR", "Draft Nights": "MY TEAM, WEEK OF, GAMES"}.items()}
MARKS = "\u25b2\u25bc\u25ba\u25c4\u25cf\u25a0\u25a1\u25ac"


def texts_of(book) -> dict[str, set[str]]:
    """All texts of a sheet: its cells, the texts in its formulas and formats, and the lists of its yellow cells."""
    found = {}
    for name in SHEETS:
        sheet, texts = book[name], set()
        for c in (c for row in sheet.iter_rows() for c in row if c.value is not None and row[0].row > 1):
            text = str(c.value)
            if not re.fullmatch(r"[a-z0-9_]+|SEASON|LAST\d+|HOME|AWAY|REST\w+|REG|fp_.*", text):          # keys in hidden cells
                texts.update(re.findall(r'"([^"]*)"', text) if text.startswith("=") else [text])
        texts.update(t for area in sheet.conditional_formatting for rule in area.rules if rule.dxf and rule.dxf.numFmt for t in re.findall(r'"([^"]*)"', rule.dxf.numFmt.formatCode))
        found[name] = texts
    return found


def test_every_short_name_of_the_statistics_is_explained(shorts):
    names = {name for listed, *_ in shorts for name in listed}
    patterns = [name.replace("...", "") for name in names if name.startswith("... ")]
    assert {label for label, *_ in PLAYER_STATS + DEFENSE_STATS} | {text.split("  ")[0] for text, _ in fantasy.SCORING} <= names
    for label, *_ in PLAYER_TRENDS + TEAM_STATS + TEAM_TRENDS:
        assert label in names or label in PLAIN or any(label.endswith(p) for p in patterns), label
    assert {"PTS", "eFG%", "W-L", "G", "F", "C", "UTIL", "PG", "Pace", "Net rating"} <= names


def test_a_short_name_means_the_same_as_the_long_one(shorts):
    """The same statistic has the same key in the lists of the sheets."""
    long, meaning = {key: label for label, key in PLAYER_TRENDS}, {name: m for names, m, _ in shorts for name in names}
    for label, key in PLAYER_STATS + DEFENSE_STATS:
        assert re.match(re.escape(long[key]) + "(:| with|$)", meaning[label]), label
    explained = {name: m for _, entries in ENTRIES for text, m in entries for name in text.split(", ")}
    assert meaning["EFF"].split(": ")[1] == explained["eff_pg"].split(": ")[1]


def test_what_the_sheets_show_is_explained(book, shorts):
    """Every word in capitals, every mark, and on the right sheets."""
    # The values of the data that formulas look for are not shown. FPTS is replaced on Trends, and three cells are named on Fantasy
    codes = {"NBA", "ESPN", "HOME", "AWAY", "NEUTRAL", "LEAGUE", "TOT", "REG", "POST", "PLAYIN", "CUP", "SEASON", "LAST20", "LAST10", "LAST5", "B8", "D206", fantasy.COUNTS_AT}
    on = {name: {s for names, _, sheets in shorts if name in names for s in sheets} | ({"Trends"} if name == "FPTS" else set()) for listed, *_ in shorts for name in listed}
    for names, _, sheets in shorts:
        assert set(sheets) <= {*SHEETS, "Start and all sheets with a blue tab"}, names
    for sheet, texts in texts_of(book).items():
        words = {w for t in texts for w in re.findall(r"(?<![\w%+])(?:[A-Z][A-Z0-9]+%?|[A-Z](?:\+[A-Z])+|\d[A-Z]+%?|[a-z]?[A-Z]{2,}%|[A-Z]\d?[A-Z]*%)(?![\w%+])", t)}
        assert not [w for w in words - codes - CAPITALS.get(sheet, set()) if sheet not in on.get(w, ())], sheet
        assert words - codes, sheet
        for mark in MARKS:
            if any(mark in t for t in texts):
                assert any(mark in "".join(names) and sheet in sheets for names, _, sheets in shorts), (sheet, mark)


def test_the_short_names_are_short_and_plain(shorts):
    assert 50 < len(shorts) < 90 and all(len(meaning) < 140 for _, meaning, _ in shorts)
    names = [(name, sheet) for names, _, sheets in shorts for name in names for sheet in sheets if name not in MARKS + "PF"]
    assert len(names) == len(set(names))
