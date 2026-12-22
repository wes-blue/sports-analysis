"""The sheet Compare, its helper sheet Lists and the four matchup queries of the refresh workbook (roadmap 3.006, Build B).

Three independent sides meet here. ``refresh_workbook.build_parts`` writes the real formulas over filled tables; ``mini_excel``
and, when it is installed, LibreOffice calculate them; ``compare_oracle`` works out from the CSV files what must be shown. The
published file is the same workbook with empty tables and empty pickers.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import posixpath
import re
import shutil
import struct
import subprocess
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.dom import minidom
from xml.etree import ElementTree

import pytest

openpyxl = pytest.importorskip("openpyxl")

import compare_oracle as oracle  # noqa: E402
from compare_oracle import Game, Pick, World  # noqa: E402
from mini_excel import NS, Calculator, Package, letters, tokens  # noqa: E402
from nflpipe import compare_sheet, export_xlsx, matchup, refresh_workbook  # noqa: E402

PUBLISHED = Path(__file__).resolve().parents[2] / "04-data" / "matchup"
HEADERS = {"Upcoming": matchup.UPCOMING_HEADER, "TeamGames": matchup.TEAM_GAMES_HEADER, "TeamSeason": matchup.TEAM_SEASON_HEADER,
           "TopPlayersVsOpp": matchup.TOP_PLAYERS_VS_OPP_HEADER}
SHEETS = ["Start", "Compare", "Lists", "PlayerGames", "SeasonTotals", "Upcoming", "TeamGames", "TeamSeason", "TopPlayersVsOpp"]
QUERY_TABLES = SHEETS[3:]
ERRORS = {"#NULL!", "#DIV/0!", "#VALUE!", "#REF!", "#NAME?", "#NUM!", "#N/A"}
CHART_CELLS = {f"{c}{r}" for c in "MN" for r in range(3, 15)}       # the only cells that may hold #N/A
STORED = re.compile(r'(<c r="([A-Z]+[0-9]+)"(?: s="[0-9]+")?)(?: t="[a-z]+")?(><f>[^<]*</f>)<v>[^<]*</v>')


# ---------------------------------------------------------------- building and reading workbooks
def table_rows(folder: Path) -> dict[str, list[list[str]]]:
    """The CSV rows as text, checked against the header the formulas rely on."""
    out = {}
    for table, name in oracle.FILES.items():
        with open(folder / name, encoding="utf-8", newline="") as fh:
            header, *rows = csv.reader(fh)
        assert header == HEADERS[table], f"{name}: the header differs from the constant in nflpipe/matchup.py"
        out[table] = rows
    return out


def filled(out: Path, folder: Path, pick: Pick) -> Path:
    """The real workbook as it is after a refresh and a choice, without stored results, so that a program must calculate them."""
    parts = refresh_workbook.build_parts(rows=table_rows(folder), picks=compare_sheet.Picks(*pick))
    for sheet in ("Compare", "Lists"):
        part = f"xl/worksheets/sheet{refresh_workbook.SHEETS[sheet]}.xml"
        parts[part], n = STORED.subn(r"\1\3", parts[part])
        assert n == parts[part].count("<f>") and "</f><v>" not in parts[part]
    refresh_workbook.write_package(out, parts)
    return out


def with_results(out: Path, folder: Path, pick: Pick, results: dict[str, dict[str, object]]) -> Path:
    """The same workbook with calculated results stored, for people who open it in a viewer. Not used by a test."""
    parts = refresh_workbook.build_parts(rows=table_rows(folder), picks=compare_sheet.Picks(*pick))
    for sheet, values in results.items():
        def store(m, values=values):
            v = values.get(m.group(2))
            kind, text = ((' t="b"', str(int(v))) if isinstance(v, bool) else ("", repr(v)) if isinstance(v, (int, float))
                          else (' t="e"', v) if v in ERRORS else (' t="str"', compare_sheet.escape(v or "")))
            return f"{m.group(1)}{kind}{m.group(3)}<v>{text}</v>"
        part = f"xl/worksheets/sheet{refresh_workbook.SHEETS[sheet]}.xml"
        parts[part] = STORED.sub(store, parts[part])
    refresh_workbook.write_package(out, parts)
    return out


def differences(want: dict[str, object], got: dict[str, object]) -> list[str]:
    out = []
    for ref in sorted(want.keys() | got.keys(), key=lambda r: (int(re.sub(r"\D", "", r)), r)):
        a, b = want.get(ref, "no expectation"), got.get(ref, "")
        b = "" if b is None else b
        numbers = [isinstance(x, (int, float)) and not isinstance(x, bool) for x in (a, b)]
        if not (abs(a - b) < 1e-9 if all(numbers) else a == b and not any(numbers)):
            out.append(f"{ref}: expected {a!r}, found {b!r}")
    return out


def check(folder: Path, pick: Pick, compare: dict[str, object], lists: dict[str, object]) -> None:
    """Compare equals the independent calculation in every formula cell, and nothing shows an error."""
    assert differences(oracle.expected(folder, pick), compare) == []
    assert not [r for r, v in compare.items() if isinstance(v, str) and v in ERRORS]
    wrong = {r: v for r, v in lists.items() if isinstance(v, str) and v in ERRORS and not (v == "#N/A" and r in CHART_CELLS)}
    assert not wrong
    assert (lists["M2"], lists["N2"]) == (compare["C9"] or "Team A", compare["G9"] or "Team B")
    for i in range(12):                                             # the chart: one point per season, or a gap
        year = compare[f"B{29 + i}"]
        assert (lists[f"L{3 + i}"] or "") == (str(int(year)) if year not in ("", None) else "")
        for col, src in (("M", "D"), ("N", "H")):
            v = compare[f"{src}{29 + i}"]
            assert lists[f"{col}{3 + i}"] == (v if isinstance(v, (int, float)) else "#N/A")


# ---------------------------------------------------------------- the cases
def main_games() -> list[Game]:
    """2018 to 2027. SEA and SF meet 27 times; DAL and PHI never; NYJ stops in 2018, TB starts in 2027; BUF has not played in 2027."""
    teams = ["KC", "BUF", "SEA", "SF", "DAL", "PHI", "NYG"]
    games = []
    for year in range(2018, 2028):
        week = 0
        for i, one in enumerate(teams):
            for two in teams[i + 1:]:
                week += 1
                if {one, two} == {"DAL", "PHI"} or (year == 2027 and "BUF" in (one, two)):
                    continue
                away, home = (one, two) if year % 2 else (two, one)
                games.append(Game(year, week % 18 + 1, away, home, (10 + week, 13 + year % 7)))
        games += [Game(year, 18, "SF", "SEA", (24, 24)), Game(year, 20, "SEA", "SF", (3, 30), kind="DIV")][:2 if year < 2025 else 1]
    games += [Game(2023, 22, "KC", "SF", (25, 22), neutral=True, kind="SB"),
              Game(2018, 5, "NYJ", "KC"), Game(2018, 6, "BUF", "NYJ"), Game(2027, 5, "TB", "KC"),
              Game(2026, 4, "WAS", "NYG", (20, 27)), Game(2027, 9, "NYG", "WAS", None)]
    return games


MAIN_UPCOMING = [
    {"week": 10, "away": "BUF", "home": "KC", "label": "BUF at KC", "game_date": "2027-11-14", "game_time": "13:00"},
    {"week": 10, "away": "SEA", "home": "SF", "label": "SEA v SF (neutral)", "neutral": 1, "game_date": "2027-11-14", "game_time": "09:30"},
    {"week": 9, "away": "NYG", "home": "WAS", "label": "NYG at WAS", "game_date": "2027-11-08"},
    {"week": 18, "away": "DAL", "home": "PHI", "label": "DAL at PHI"},
]
WORLDS = {
    "main": dict(games=main_games(), upcoming=MAIN_UPCOMING),
    "offseason": dict(games=main_games()),
    "nothing": dict(),
    "emptied": dict(games=main_games(), upcoming=MAIN_UPCOMING, leave_out=("TeamGames", "TeamSeason", "TopPlayersVsOpp")),
    "half": dict(games=main_games(), upcoming=MAIN_UPCOMING, leave_out=("TeamSeason",)),
    "long": dict(games=[Game(y, 1, "KC", "BUF", (y % 100, 20)) for y in range(2014, 2028)]),
    "tiny": dict(games=[Game(2027, 1, "KC", "BUF", None)]),
}
CASES = {
    "an upcoming game": ("main", Pick("BUF at KC")),
    "an upcoming game at a neutral site": ("main", Pick("SEA v SF (neutral)")),
    "an upcoming game without a kickoff time, already in TeamGames without a score": ("main", Pick("NYG at WAS")),
    "an upcoming game without a date, teams that never met": ("main", Pick("DAL at PHI")),
    "the only meeting at one venue has no score": ("main", Pick("", "WAS", "NYG", "Team A")),
    "the same pair the other way round": ("main", Pick("", "NYG", "WAS", "Team B")),
    "two teams override the game": ("main", Pick("BUF at KC", "PHI", "SF", "Team B")),
    "a neutral-site meeting": ("main", Pick("", "KC", "SF", "Neutral site")),
    "two teams, home team not set": ("main", Pick("", "KC", "SF")),
    "two teams override the game, home team not set": ("main", Pick("BUF at KC", "PHI", "SF")),
    "more meetings than rows": ("main", Pick("", "SEA", "SF")),
    "never met": ("main", Pick("", "PHI", "DAL", "Team A")),
    "no row in the latest season": ("main", Pick("", "KC", "BUF")),
    "no season in common": ("main", Pick("", "NYJ", "TB")),
    "a team that is not in the data": ("main", Pick("", "KC", "ARI")),
    "the same team twice": ("main", Pick("", "KC", "KC")),
    "only team A": ("main", Pick("", "KC")),
    "only team A, with a game": ("main", Pick("BUF at KC", "PHI")),
    "only team B": ("main", Pick("", "", "KC", "Team B")),
    "nothing picked": ("main", Pick()),
    "a game that left the list": ("main", Pick("KC at DEN")),
    "a game that left the list, and two teams": ("main", Pick("KC at DEN", "KC", "DAL")),
    "no upcoming games, nothing picked": ("offseason", Pick()),
    "no upcoming games, an old pick": ("offseason", Pick("BUF at KC")),
    "no upcoming games, two teams": ("offseason", Pick("", "KC", "SEA")),
    "all tables empty": ("nothing", Pick()),
    "all tables empty, two teams": ("nothing", Pick("", "KC", "BUF")),
    "points tables empty, upcoming filled": ("emptied", Pick("BUF at KC")),
    "one points table missing": ("half", Pick("BUF at KC")),
    "fourteen seasons": ("long", Pick("", "KC", "BUF")),
    "one game on file, without a score": ("tiny", Pick("", "KC", "BUF")),
}


@pytest.fixture(scope="module")
def worlds(tmp_path_factory) -> dict[str, Path]:
    root = tmp_path_factory.mktemp("worlds")
    return {name: World(root / name, HEADERS, **spec).folder for name, spec in WORLDS.items()}


def published_cases() -> dict[str, Pick]:
    """Picks on the published files. What the data does not hold today is left out; the made-up tables cover every state."""
    games, upcoming, seasons = (oracle.read(PUBLISHED, t) for t in ("TeamGames", "Upcoming", "TeamSeason"))
    if not (games and seasons):
        pytest.skip("the published points tables are empty")
    met = Counter((g["team"], g["opponent"]) for g in games)
    most = max(met, key=lambda p: (met[p], p))
    cases = {"KC v BUF": Pick("", "KC", "BUF", "Team A"), "BUF v KC, neutral": Pick("", "BUF", "KC", "Neutral site"),
             "SEA v SF": Pick("", "SEA", "SF", "Team B"), "most meetings": Pick("", *most)}
    neutral = [(g["team"], g["opponent"]) for g in games if g["venue"] == "Neutral"]
    if neutral:
        cases["a neutral-site meeting"] = Pick("", *neutral[-1], "Team B")
    if upcoming:
        cases["first upcoming game"] = Pick(upcoming[0]["label"])
        cases["last upcoming game"] = Pick(upcoming[-1]["label"])
    return cases


@pytest.fixture(scope="module")
def empty(tmp_path_factory) -> Path:
    """The file that is published."""
    out = tmp_path_factory.mktemp("empty") / "NFL-Analysis-Refresh.xlsx"
    assert refresh_workbook.main(["--out", str(out)]) == 0
    return out


@pytest.fixture(scope="module")
def package(empty) -> Package:
    return Package(empty)


# ---------------------------------------------------------------- 1. the formulas are right (no LibreOffice needed)
@pytest.mark.parametrize("name", CASES)
def test_compare_equals_the_independent_calculation(name, worlds, tmp_path):
    world, pick = CASES[name]
    calc = Calculator(Package(filled(tmp_path / "w.xlsx", worlds[world], pick)))
    check(worlds[world], pick, calc.sheet("Compare"), calc.sheet("Lists"))


def test_the_home_box_changes_only_the_tags_and_the_boxed_rows(worlds, tmp_path):
    """An empty box is not a neutral site: it says so, boxes no row, and no number depends on the choice."""
    tags = {"Team A": ("HOME", "AWAY"), "Team B": ("AWAY", "HOME"), "Neutral site": ("NEUTRAL SITE",) * 2, "": ("HOME TEAM NOT SET",) * 2}
    assert set(tags) == {*compare_sheet.HOME_CHOICES, ""}
    boxed = {"Team A": {"B18:F18", "G19:J19"}, "Team B": {"B19:F19", "G18:J18"}, "Neutral site": set(), "": set()}
    rest = {}
    for home in tags:
        package = Package(filled(tmp_path / "w.xlsx", worlds["main"], Pick("", "KC", "SF", home)))
        calc = Calculator(package)
        cells = calc.sheet("Compare")
        assert (cells.pop("C10"), cells.pop("G10")) == tags[home]
        rest[home] = cells
        root = ElementTree.fromstring(package.parts[package.sheets["Compare"]])
        rules = {b.get("sqref"): r.find(NS + "formula").text for b in root.iter(NS + "conditionalFormatting") for r in b if r.get("dxfId") == str(compare_sheet.BOX)}
        assert set(rules) == {"B18:F18", "G18:J18", "B19:F19", "G19:J19"}      # the neutral and the head-to-head rows never have a box
        assert {ref for ref, f in rules.items() if calc.formula(f, "Compare")} == boxed[home]
    assert all(cells == rest[""] for cells in rest.values())


def test_the_made_up_tables_hold_the_states_they_are_for(worlds):
    """The cases above mean something only if the tables have these states."""
    games = oracle.read(worlds["main"], "TeamGames")
    met = Counter((g["team"], g["opponent"]) for g in games)
    assert met["SEA", "SF"] == 27 > compare_sheet.MEETING_ROWS and met["DAL", "PHI"] == 0
    assert [g["points_for"] for g in games if (g["team"], g["opponent"], g["venue"]) == ("WAS", "NYG", "Home")] == [""]
    assert [g["venue"] for g in games if (g["team"], g["opponent"]) == ("KC", "SF")].count("Neutral") == 1
    assert {g["result"] for g in games} == {"W", "L", "T", ""}
    assert {g["season"] for g in games} == {str(y) for y in range(2018, 2028)}
    assert ("2027", "BUF") not in {(s["season"], s["team"]) for s in oracle.read(worlds["main"], "TeamSeason")}
    values = {name: oracle.expected(worlds[world], pick) for name, (world, pick) in CASES.items()}
    assert values["more meetings than rows"]["B95"].startswith("3 older")
    assert values["no row in the latest season"]["B97"].startswith("C. Season 2026, the latest one")
    assert values["the only meeting at one venue has no score"]["E65"] == "-" and values["fourteen seasons"]["B29"] == 2016
    assert len({v["B11"] for v in values.values()}) == 11                  # every message of the status line


def test_compare_equals_the_independent_calculation_on_published_data(tmp_path):
    pick = published_cases()["KC v BUF"]
    calc = Calculator(Package(filled(tmp_path / "w.xlsx", PUBLISHED, pick)))
    check(PUBLISHED, pick, calc.sheet("Compare"), calc.sheet("Lists"))


def test_every_formula_cell_stores_the_value_it_has_before_the_first_refresh(package):
    """B7: what a viewer, or Excel's Protected View, shows is what a calculation gives."""
    calc = Calculator(package)
    for sheet in ("Compare", "Lists"):
        stored = {r: package.values[sheet].get(r, "nothing stored") for r in package.formulas[sheet]}
        assert differences(calc.sheet(sheet), stored) == []
        assert {r for r, v in stored.items() if v in ERRORS} == (CHART_CELLS if sheet == "Lists" else set())
    assert package.values["Compare"]["B11"].startswith("No data yet: click Data > Refresh All")
    assert not any(package.values["Compare"].get(r) for r in ("C6", "C7", "G7", "C8")), "the pickers start empty (B8)"


# ---------------------------------------------------------------- 2. the same with LibreOffice
def recalculate(files: list[Path], out: Path) -> None:
    """Convert several files in a few LibreOffice processes, each with a profile of its own."""
    lanes = [lane for lane in (files[i::3] for i in range(3)) if lane]

    def run(k: int) -> None:
        subprocess.run([shutil.which("soffice"), f"-env:UserInstallation={(out / f'profile{k}').as_uri()}", "--headless", "--convert-to", "xlsx",
                        "--outdir", str(out), *map(str, lanes[k])], check=True, capture_output=True, timeout=600)

    with ThreadPoolExecutor(len(lanes)) as pool:
        list(pool.map(run, range(len(lanes))))


def results(path: Path, formulas: dict[str, dict[str, str]]) -> dict[str, dict[str, object]]:
    """What LibreOffice stored for each of our formula cells."""
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    out = {}
    for sheet in ("Compare", "Lists"):
        cells = {f"{letters(c.column)}{c.row}": c.value for row in wb[sheet].iter_rows() for c in row if c.value is not None}
        out[sheet] = {ref: cells.get(ref) for ref in formulas[sheet]}
    wb.close()
    return out


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice (soffice) is not installed")
def test_libreoffice_gives_the_same_results(worlds, package, tmp_path):
    """The real formulas, calculated by a real spreadsheet program: every made-up case and several pairs on published data."""
    cases = {f"made up: {n}": (worlds[w], p) for n, (w, p) in CASES.items()}
    cases |= {f"published: {n}": (PUBLISHED, p) for n, p in published_cases().items()}
    source, out = tmp_path / "in", tmp_path / "out"
    out.mkdir()
    files = [filled(source / f"{i:02}.xlsx", folder, pick) for i, (folder, pick) in enumerate(cases.values())]
    recalculate(files[::-1], out)                                          # the big ones first: one lane each
    failed = {}
    for i, (name, (folder, pick)) in enumerate(cases.items()):
        got = results(out / f"{i:02}.xlsx", package.formulas)
        try:
            check(folder, pick, got["Compare"], got["Lists"])
        except AssertionError as exc:
            failed[name] = str(exc)[:1500]
    assert not failed


# ---------------------------------------------------------------- 3. what the formulas may contain (criterion 3, B5)
FUNCTIONS = {"IF", "IFERROR", "AND", "OR", "NOT", "NA", "ISNUMBER", "COUNT", "COUNTIFS", "AVERAGEIFS", "INDEX", "MATCH", "SUMPRODUCT",
             "LARGE", "MAX", "MIN"}                                         # all in Excel 2007


def every_formula(package: Package) -> dict[str, str]:
    """Cells, defined names, validations, conditional formats and chart references."""
    out = {f"{sheet}!{ref}": f for sheet, cells in package.formulas.items() for ref, f in cells.items()}
    out |= {f"name {n}": f for n, f in package.names.items()}
    for sheet, part in package.sheets.items():
        tree = ElementTree.fromstring(package.parts[part])
        for tag in ("formula", "formula1"):
            for i, node in enumerate(tree.iter(NS + tag)):
                out[f"{sheet} {tag} {i}"] = node.text
    chart = package.parts["xl/charts/chart1.xml"].decode()
    out |= {f"chart {i}": f for i, f in enumerate(re.findall(r"<c:f>([^<]*)</c:f>", chart))}
    return out


def test_every_word_of_every_formula_is_known(package):
    """A misspelled column, name or sheet is a repair message or #NAME? in Excel."""
    formulas = every_formula(package)
    assert len(formulas) > 800
    columns = 0
    for where, formula in formulas.items():
        toks = tokens(formula)
        for (kind, text), after in zip(toks, toks[1:] + [("", "")]):
            if kind == "column":
                table, column = text[:-1].split("[")
                assert column in HEADERS[table], (where, text)
                assert column in package.columns[table], (where, text)
                columns += 1
            elif kind == "cell" and "!" in text:
                assert text.split("!")[0] in ("Compare", "Lists"), (where, text)
            elif kind == "name" and after == ("op", "("):
                assert text in FUNCTIONS, (where, text)
            elif kind == "name":
                assert text in package.names, (where, text)
    assert columns > 1000


def test_formulas_are_classic_and_within_excels_limits(package):
    for where, formula in every_formula(package).items():
        assert not formula.startswith("=") and "_xl" not in formula and "{" not in re.sub(r'"[^"]*"', "", formula), where
        assert len(formula) <= 8192, where
        depth = deepest = 0
        for kind, text in tokens(formula):
            if kind == "text":
                assert len(text) - 2 <= 255, (where, "Excel's limit for a text inside a formula")
            depth += {"(": 1, ")": -1}.get(text, 0) if kind == "op" else 0
            deepest = max(deepest, depth)
        assert depth == 0 and deepest <= 64, where
    sheets = "".join(package.parts[package.sheets[s]].decode() for s in ("Compare", "Lists"))
    assert ' cm="' not in sheets and 't="array"' not in sheets and "<f>" in sheets and "<f " not in sheets
    assert "xl/metadata.xml" not in package.parts and "xl/calcChain.xml" not in package.parts


def test_every_table_the_formulas_need_is_checked_before_use(package):
    """The published header is the seed (B4), so each column exists in the file before the first refresh."""
    for table, header in HEADERS.items():
        assert list(package.columns[table]) == header
        assert all(cells == [None] for cells in package.columns[table].values()), "the published file holds no data"


# ---------------------------------------------------------------- 4. the package (criterion 4)
def test_sheets_order_active_sheet_and_calculation(package):
    book = ElementTree.fromstring(package.parts["xl/workbook.xml"])
    sheets = [s for s in book.iter(NS + "sheet")]
    assert [s.get("name") for s in sheets] == SHEETS == list(refresh_workbook.SHEETS)
    assert len({s.get("sheetId") for s in sheets}) == len(SHEETS)
    assert package.sheets["Start"].endswith("/sheet1.xml") and package.sheets["PlayerGames"].endswith("/sheet2.xml") \
        and package.sheets["SeasonTotals"].endswith("/sheet3.xml"), "the parts of version 1 keep their names (B2)"
    assert book.find(f"{NS}bookViews/{NS}workbookView").get("activeTab") == str(SHEETS.index("Compare"))
    assert book.find(NS + "calcPr").get("fullCalcOnLoad") == "1"
    selected = [n for n, part in package.sheets.items() if b'tabSelected="1"' in package.parts[part]]
    assert selected == ["Compare"], "two selected sheets would be edited together"


def test_every_query_table_is_bound_once(package):
    book = ElementTree.fromstring(package.parts["xl/workbook.xml"])
    names = [d for d in book.iter(NS + "definedName")]
    assert [d.get("name").lower() for d in names] == sorted({d.get("name").lower() for d in names}), "unique, in Excel's order"
    hidden = {d.get("name"): d for d in names if d.get("localSheetId")}
    assert sorted(hidden) == [f"ExternalData_{k}" for k in range(1, 7)]
    connections = {c.get("id"): c for c in ElementTree.fromstring(package.parts["xl/connections.xml"])}
    assert sorted(connections) == list("123456")
    for k, name in enumerate(QUERY_TABLES, start=1):
        table = ElementTree.fromstring(package.parts[f"xl/tables/table{k}.xml"])
        query = ElementTree.fromstring(package.parts[f"xl/queryTables/queryTable{k}.xml"])
        columns = [c.get("name") for c in table.iter(NS + "tableColumn")]
        assert (table.get("id"), table.get("name"), table.get("displayName")) == (str(k), name, name)
        assert table.get("ref") == table.find(NS + "autoFilter").get("ref") == f"A1:{letters(len(columns))}2"
        assert columns == [f.get("name") for f in query.iter(NS + "queryTableField")] == [
            package.values[name][f"{letters(i + 1)}1"] for i in range(len(columns))]
        assert query.get("connectionId") == str(k) and connections[str(k)].get("name") == f"Query - {name}"
        assert f"Location={name};" in connections[str(k)][0].get("connection") and connections[str(k)][0].get("command") == f"SELECT * FROM [{name}]"
        d = hidden[query.get("name")]
        assert query.get("name") == f"ExternalData_{k}" and d.get("hidden") == "1"
        assert SHEETS[int(d.get("localSheetId"))] == name, "localSheetId is the zero-based place of the sheet"
        assert d.text == f"{name}!$A$1:${letters(len(columns))}$2"
        rels = package.parts[f"xl/worksheets/_rels/{posixpath.basename(package.sheets[name])}.rels"].decode()
        assert f"../tables/table{k}.xml" in rels and f"../queryTables/queryTable{k}.xml" in package.parts[f"xl/tables/_rels/table{k}.xml.rels"].decode()


def test_every_part_is_typed_and_every_relationship_leads_somewhere(package):
    parts = package.parts
    types = ElementTree.fromstring(parts["[Content_Types].xml"])
    defaults = {t.get("Extension") for t in types if t.tag.endswith("Default")}
    overrides = [t.get("PartName") for t in types if t.tag.endswith("Override")]
    assert len(set(overrides)) == len(overrides) and all(o[1:] in parts for o in overrides)
    targets = set()
    for name, data in parts.items():
        assert name == "[Content_Types].xml" or "/" + name in overrides or name.rsplit(".", 1)[-1] in defaults, name
        if name.startswith("xl/") and not name.endswith(".rels"):
            assert "/" + name in overrides, f"{name} would have the general type application/xml"
        if name.endswith(".rels"):
            base = posixpath.dirname(posixpath.dirname(name))
            ids = []
            for r in ElementTree.fromstring(data):
                ids.append(r.get("Id"))
                target = posixpath.normpath(posixpath.join(base, r.get("Target")))
                assert target in parts, (name, target)
                targets.add(target)
            assert len(set(ids)) == len(ids), name
            source = parts.get(posixpath.join(base, posixpath.basename(name)[:-5]))
            if source is not None:
                used = set(re.findall(r'r:id="([^"]+)"', source.decode("utf-8", "replace")))
                assert used <= set(ids), (name, used)
    assert {n for n in parts if not n.endswith(".rels")} - targets == {"[Content_Types].xml"}, "a part that nothing leads to"


ORDER = ["sheetPr", "dimension", "sheetViews", "sheetFormatPr", "cols", "sheetData", "mergeCells", "conditionalFormatting", "dataValidations",
         "pageMargins", "pageSetup", "drawing", "tableParts"]               # the order the file format requires


def test_sheet_xml_is_in_the_order_excel_requires(package):
    styles = ElementTree.fromstring(package.parts["xl/styles.xml"])
    counts = {tag: len(styles.find(NS + tag)) for tag in ("fonts", "fills", "borders", "cellXfs", "dxfs")}
    for tag, n in counts.items():
        assert styles.find(NS + tag).get("count") == str(n)
    for xf in styles.find(NS + "cellXfs"):
        assert int(xf.get("fontId")) < counts["fonts"] and int(xf.get("fillId")) < counts["fills"] and int(xf.get("borderId")) < counts["borders"]
    for name, part in package.sheets.items():
        root = ElementTree.fromstring(package.parts[part])
        places = [ORDER.index(child.tag.removeprefix(NS)) for child in root]
        assert places == sorted(places), name
        last = (0, 0)
        for row in root.iter(NS + "row"):
            for c in row:
                letter, n = re.fullmatch(r"([A-Z]+)(\d+)", c.get("r")).groups()
                place = (int(n), sum((ord(x) - 64) * 26 ** i for i, x in enumerate(reversed(letter))))
                assert n == row.get("r") and place > last, (name, c.get("r"))
                last = place
                assert int(c.get("s", "0")) < counts["cellXfs"]
        priorities = [int(r.get("priority")) for r in root.iter(NS + "cfRule")]
        assert len(set(priorities)) == len(priorities)
        assert all(int(r.get("dxfId")) < counts["dxfs"] for r in root.iter(NS + "cfRule"))
        merged = [m.get("ref") for m in root.iter(NS + "mergeCell")]
        cells = [c for ref in merged for c in cells_of(ref)]
        assert len(set(cells)) == len(cells), "merged ranges must not overlap"
        for ref in merged:                                                  # only the first cell of a merged range holds something
            assert not set(cells_of(ref)[1:]) & (set(package.values[name]) | set(package.formulas[name]))


def cells_of(ref: str) -> list[str]:
    (c1, r1), (c2, r2) = (re.fullmatch(r"([A-Z])(\d+)", x).groups() for x in ref.split(":"))
    return [f"{chr(c)}{r}" for r in range(int(r1), int(r2) + 1) for c in range(ord(c1), ord(c2) + 1)]


def test_pickers_print_setup_and_formats_of_compare(package):
    root = ElementTree.fromstring(package.parts[package.sheets["Compare"]])
    lists = {v.get("sqref"): (v.get("type"), v.find(NS + "formula1").text) for v in root.iter(NS + "dataValidation")}
    assert lists == {"C6": ("list", "UpcomingLabels"), "C7": ("list", "TeamList"), "G7": ("list", "TeamList"), "C8": ("list", "HomeChoices")}
    assert package.names["UpcomingLabels"] == "Upcoming[label]"
    calc = Calculator(package)
    assert calc.reference(package.names["TeamList"], "") == sorted(matchup.FRANCHISES)
    assert calc.reference(package.names["HomeChoices"], "") == ["Team A", "Team B", "Neutral site"]
    setup = root.find(NS + "pageSetup")                                     # B17
    assert setup.get("orientation") == "landscape" and setup.get("fitToHeight") == "0" and setup.get("fitToWidth", "1") == "1"
    assert root.find(f"{NS}sheetPr/{NS}pageSetUpPr").get("fitToPage") == "1"
    ranges = Counter()
    for block in root.iter(NS + "conditionalFormatting"):
        ranges[re.sub(r"[A-Z]", "", block.get("sqref"))] += len(block)
    assert ranges == {"17:24": 8, "18:18": 2, "19:19": 2, "29:40": 8, "64:67": 7, "71:94": 1, "101:107": 6, "113:127": 2}      # 36, as in the preview
    # What each color means, as range -> condition of its first cell. Green 0, orange 1, red 2, box 3.
    dxfs = ElementTree.fromstring(package.parts["xl/styles.xml"]).find(NS + "dxfs")
    assert [d.find(f".//{NS}bgColor").get("rgb") if d.find(NS + "fill") is not None else "box" for d in dxfs] == ["FFC6EFCE", "FFFFD966", "FFFFC7CE", "box"]
    rules = {(b.get("sqref"), int(r.get("dxfId"))): r.find(NS + "formula").text for b in root.iter(NS + "conditionalFormatting") for r in b}
    assert len(rules) == 36
    wanted = {("B18:F18", 3): 'venueA="Home"', ("G18:J18", 3): 'venueA="Away"', ("B19:F19", 3): 'venueA="Away"', ("G19:J19", 3): 'venueA="Home"',
              ("D71:D94", 0): 'D71="W"'}

    def better(one: str, two: str, sign: str, first: int, last: int) -> None:
        wanted[f"{one}{first}:{one}{last}", 0] = f"AND(ISNUMBER({one}{first}),ISNUMBER({two}{first}),{one}{first}{sign}{two}{first})"

    def limit(letter: str, sign: str, first: int, last: int, color: int) -> None:
        wanted[f"{letter}{first}:{letter}{last}", color] = f"AND(ISNUMBER({letter}{first}),{letter}{first}{sign})"

    for first, last in ((17, 24), (29, 40)):
        for one, two, sign in (("D", "H", ">"), ("E", "I", "<"), ("F", "J", ">")):       # allowed: the lower number is better
            better(one, two, sign, first, last)
            better(two, one, sign, first, last)
        limit("C", "<5", first, last, 1)
        limit("G", "<5", first, last, 1)
    for one, two in ("EF", "FE", "GH", "HG", "IJ", "JI"):
        better(one, two, ">", 64, 67)
    limit("C", "<3", 64, 67, 1)
    for allows, average, rank in ("DEF", "HIJ"):
        better(allows, average, ">", 101, 107)
        limit(rank, "<=8", 101, 107, 0)
        limit(rank, ">=25", 101, 107, 2)
    limit("E", "<2", 113, 127, 1)
    limit("I", "<2", 113, 127, 1)
    assert rules == wanted
    status = package.formulas["Compare"]["B11"]
    assert "Orange = fewer than 5 games (2 for players, 3 for head-to-head rows)." in status, "the key names every orange limit"
    texts = " ".join(v for v in package.values["Compare"].values() if isinstance(v, str))
    for words in ("1 = allows the most", "2025 kickoff rule", "do not compare D/ST points", "CC BY 4.0"):       # B16, B15
        assert words in texts
    assert "2017" not in texts + " ".join(package.formulas["Compare"].values()), "the first season comes from the data (B10)"


def test_start_sheet_prints_on_one_landscape_page(package):
    root = ElementTree.fromstring(package.parts[package.sheets["Start"]])
    assert root.find(f"{NS}sheetPr/{NS}pageSetUpPr").get("fitToPage") == "1"
    setup = root.find(NS + "pageSetup")
    assert setup.get("orientation") == "landscape" and setup.get("fitToWidth", "1") == "1"
    width = float(root.find(f"{NS}cols/{NS}col").get("width"))
    # A longer line runs into the next columns and makes the page smaller; letters are on average narrower than the digit the width counts.
    assert max(len(str(v)) for v in package.values["Start"].values()) <= width * 1.15


def test_start_sheet_tells_a_visitor_what_to_do(package):
    text = " ".join(str(v) for v in package.values["Start"].values())
    for words in ("Compare", "Refresh All", "six finished tables", "https://github.com/", "https://raw.githubusercontent.com/", "Anonymous both times",
                  "To refresh one table only", "not ESPN's standard scoring", "ESPN_League", "CC BY 4.0", "Tables version 2."):
        assert words in text, words
    for name in QUERY_TABLES:
        assert name in text
    assert not re.search(r"\bD-\d|\bB\d+\b|roadmap|3\.006", text), "no decision numbers for visitors"


# ---------------------------------------------------------------- 5. the four queries (B3, B4)
W, T, N = "whole number", "text", "decimal"
INTENDED = {
    "Upcoming": {"season": W, "week": W, "season_type": T, "game_type": T, "game_id": T, "game_date": T, "game_time": T, "away": T, "home": T,
                 "neutral": W, "label": T},
    "TeamGames": {"game_id": T, "season": W, "season_type": T, "game_type": T, "week": W, "game_date": T, "team": T, "opponent": T, "venue": T,
                  "team_game_no": W, "season_game_no": W, "points_for": W, "points_against": W, "result": T,
                  "ff_qb": N, "ff_rb": N, "ff_wr": N, "ff_te": N, "ff_k": N, "ff_dst": N, "ff_off": N, "ff_total": N,
                  "ffa_qb": N, "ffa_rb": N, "ffa_wr": N, "ffa_te": N, "ffa_k": N, "ffa_dst": N, "ffa_off": N, "ffa_total": N},
    "TeamSeason": {"season": W, "team": T, "games": W,
                   "ff_qb_avg": N, "ff_qb_rank": W, "ffa_qb_avg": N, "ffa_qb_rank": W, "ff_rb_avg": N, "ff_rb_rank": W, "ffa_rb_avg": N,
                   "ffa_rb_rank": W, "ff_wr_avg": N, "ff_wr_rank": W, "ffa_wr_avg": N, "ffa_wr_rank": W, "ff_te_avg": N, "ff_te_rank": W,
                   "ffa_te_avg": N, "ffa_te_rank": W, "ff_k_avg": N, "ff_k_rank": W, "ffa_k_avg": N, "ffa_k_rank": W, "ff_dst_avg": N,
                   "ff_dst_rank": W, "ffa_dst_avg": N, "ffa_dst_rank": W, "ff_off_avg": N, "ff_off_rank": W, "ffa_off_avg": N,
                   "ffa_off_rank": W, "ff_total_avg": N, "ff_total_rank": W, "ffa_total_avg": N, "ffa_total_rank": W},
    "TopPlayersVsOpp": {"team": T, "opponent": T, "position_group": T, "rank": W, "player_id": T, "player_display_name": T, "games": W,
                        "ff_sum": N, "ff_avg": N, "key": T},
}


def test_each_of_the_86_columns_has_its_intended_type(package):
    assert sum(map(len, INTENDED.values())) == 86
    queries = {q[0]: q for q in refresh_workbook.QUERIES}
    assert list(queries) == QUERY_TABLES
    metadata = mashup(package)[2].decode("utf-8", "replace")
    codes = {W: refresh_workbook.INT, T: refresh_workbook.TEXT, N: refresh_workbook.NUM}
    for name, types in INTENDED.items():
        _, m_file, seed, whole, text = queries[name]
        assert list(types) == seed == HEADERS[name]
        assert whole == {c for c, t in types.items() if t == W} and text == {c for c, t in types.items() if t == T}
        m = refresh_workbook.read_m(m_file)
        for step, wanted in (("WholeColumns", W), ("TextColumns", T)):      # the query names every column that is not a decimal
            listed = re.search(step + r" = List\.Intersect\(\{AllColumns, \{([^}]*)\}\}\)", m).group(1)
            assert re.findall(r'"([^"]+)"', listed) == [c for c, t in types.items() if t == wanted]
        item = re.search(rf"<ItemPath>Section1/{name}</ItemPath>.*?</Item>", metadata, re.S).group(0)
        stored = re.search(r'Type="FillColumnTypes" Value="s([^"]*)"', item).group(1)
        assert list(base64.b64decode(stored)) == [codes[t] for t in types.values()]
        assert f'Type="FillTarget" Value="s{name}"' in item


@pytest.mark.parametrize("name", INTENDED)
def test_the_new_queries_follow_the_pattern_and_read_one_published_file(name):
    m = refresh_workbook.read_m(name + ".m")
    address = "https://raw.githubusercontent.com/wes-blue/sports-analysis/main/NFL/04-data/matchup/" + oracle.FILES[name]
    assert re.findall(r"https?://[^\s\"')]+", m) == [address]
    assert (PUBLISHED / oracle.FILES[name]).is_file()

    def steps(text: str) -> str:
        """The query without its comments, address and lists of columns."""
        text = "\n".join(line for line in text.splitlines() if not line.startswith("//"))
        return re.sub(r'"https://[^"]+"', "ADDRESS", re.sub(r"\{AllColumns, \{[^}]*\}\}", "COLUMNS", text)).strip()

    assert steps(m) == steps(refresh_workbook.read_m("PlayerGames.m"))


def test_the_published_files_can_be_read_with_these_types():
    for name, types in INTENDED.items():
        for row in oracle.read(PUBLISHED, name):
            for column, kind in types.items():
                if row[column] and kind != T:
                    float(row[column])
                    assert kind == N or re.fullmatch(r"-?\d+", row[column]), (name, column, row[column])


# ---------------------------------------------------------------- 6. what must not change (B1)
def mashup(package: Package) -> list[bytes]:
    """The four blocks of the Power Query package: queries, permissions, metadata, permission bindings."""
    text = package.parts["customXml/item1.xml"][2:].decode("utf-16-le")
    blob = base64.b64decode(re.search(r">([A-Za-z0-9+/=]+)</DataMashup>", text).group(1))
    pos, blocks = 4, []
    for _ in range(4):
        n = struct.unpack("<I", blob[pos:pos + 4])[0]
        blocks.append(blob[pos + 4:pos + 4 + n])
        pos += 4 + n
    assert blob[:4] == b"\0\0\0\0" and pos == len(blob)
    return blocks


def version_1_parts(package: Package) -> dict[str, bytes]:
    """The parts and pieces of the file of tables version 1 that ruling B1 names."""
    names = [f"xl/{x}{k}.xml" for k in (1, 2) for x in ("tables/table", "queryTables/queryTable")]
    names += [f"xl/{x}{n}.xml.rels" for x, ns in (("tables/_rels/table", (1, 2)), ("worksheets/_rels/sheet", (2, 3))) for n in ns]
    out = {n: package.parts[n] for n in (*names, "docProps/core.xml", "docProps/app.xml", "customXml/itemProps1.xml", "customXml/_rels/item1.xml.rels")}
    connections = re.findall(rb"<connection .*?</connection>", package.parts["xl/connections.xml"], re.S)
    out |= {f"connection {k}": connections[k - 1] for k in (1, 2)}
    for k, text in re.findall(rb'<definedName name="ExternalData_([12])" localSheetId="\d+"( hidden="1">[^<]*</definedName>)', package.parts["xl/workbook.xml"]):
        out[f"name ExternalData_{k.decode()}"] = text                       # localSheetId follows the new order of the sheets
    queries, permissions, metadata, bindings = mashup(package)
    with zipfile.ZipFile(io.BytesIO(queries)) as z:
        out |= {"query package " + n: z.read(n) for n in ("Config/Package.xml", "[Content_Types].xml")}
        section = z.read("Formulas/Section1.m")
    out |= {"permissions": permissions, "bindings": bindings}
    for name in ("PlayerGames", "SeasonTotals"):
        out[f"pq/{name}.m"] = refresh_workbook.read_m(name + ".m").encode()
        out[f"query {name}"] = re.search(rb"\r\nshared " + name.encode() + rb" = .*?\r\nin\r\n    Typed;\r\n", section, re.S).group(0)
        out[f"metadata {name}"] = re.search(rb"<Item><ItemLocation><ItemType>Formula</ItemType><ItemPath>Section1/" + name.encode() + rb"<.*?</Item>",
                                            metadata, re.S).group(0)
    return out


# SHA-256 (first 16 characters) of each piece in the file of tables version 1, the one tested in desktop Excel on 2026-11-23.
VERSION_1 = {
    "xl/tables/table1.xml": "9cd9a9d44ae5df7a",
    "xl/queryTables/queryTable1.xml": "10163dfbfa30ee2e",
    "xl/tables/table2.xml": "df2e8d4844905b31",
    "xl/queryTables/queryTable2.xml": "d49d084b5a098fb8",
    "xl/tables/_rels/table1.xml.rels": "562a0798b8be12df",
    "xl/tables/_rels/table2.xml.rels": "c60b741d7d1c1dc9",
    "xl/worksheets/_rels/sheet2.xml.rels": "c0707b6683dcfd9b",
    "xl/worksheets/_rels/sheet3.xml.rels": "fb8f68dbbc61baf3",
    "docProps/core.xml": "ccbc3b6fcaa92c06",
    "docProps/app.xml": "b6a7f45e72ec0d46",
    "customXml/itemProps1.xml": "571165153d5d4b23",
    "customXml/_rels/item1.xml.rels": "17f9862707a90963",
    "connection 1": "5c0aec412a89b316",
    "connection 2": "1e2f2bc905100454",
    "name ExternalData_1": "6cb11b23a2ab45d3",
    "name ExternalData_2": "8277cdfabd7ebd73",
    "query package Config/Package.xml": "1521dae565f884c8",
    "query package [Content_Types].xml": "9705af8ba8d42137",
    "permissions": "ee31a27d6b8904f9",
    "bindings": "e3b0c44298fc1c14",
    "pq/PlayerGames.m": "20110656b00bd42b",
    "query PlayerGames": "29454028d926815f",
    "metadata PlayerGames": "72c725d261cc9fcb",
    "pq/SeasonTotals.m": "beb863230dd93bdd",
    "query SeasonTotals": "e507c7a44171719d",
    "metadata SeasonTotals": "060a790a6ff7e570",
}


def test_the_tested_parts_of_version_1_are_byte_identical(package):
    got = {n: hashlib.sha256(data).hexdigest()[:16] for n, data in version_1_parts(package).items()}
    assert got == VERSION_1


# ---------------------------------------------------------------- 7. the file (criteria 5 and 6)
def test_two_builds_give_the_same_bytes(empty, tmp_path):
    again = tmp_path / "again.xlsx"
    refresh_workbook.build(again)
    assert again.read_bytes() == empty.read_bytes()


def test_no_personal_data_or_path_in_any_part(package):
    texts = {n: d.decode("utf-8", "replace") for n, d in package.parts.items() if n != "customXml/item1.xml"}
    queries, permissions, metadata, _ = mashup(package)
    with zipfile.ZipFile(io.BytesIO(queries)) as z:
        texts |= {n: z.read(n).decode("utf-8") for n in z.namelist()}
    texts |= {"permissions": permissions.decode("utf-8"), "metadata": metadata.decode("utf-8", "replace")}
    for name, text in texts.items():
        minidom.parseString(package.parts[name]) if name in package.parts else None
        assert not re.search(r"/home/|/Users/|/tmp/|/root|[A-Za-z]:\\|\\\\|@|file://", text), name
        for address in re.findall(r"https?://[^\s\"'<>)]+", text):
            assert re.match(r"https://(github\.com/wes-blue/sports-analysis/|raw\.githubusercontent\.com/wes-blue/sports-analysis/main/|"
                            r"github\.com/nflverse|creativecommons\.org/)|https://(github|raw\.githubusercontent)\.com/?[,.]?$|"
                            r"http://(schemas\.|www\.w3\.org/|purl\.org/)", address), (name, address)
    assert re.findall(r"<(?:dc:creator|cp:lastModifiedBy)>([^<]*)<", texts["docProps/core.xml"]) == [export_xlsx.AUTHOR] * 2
