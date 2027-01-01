"""What all sheets share: tabs, no errors, texts before the first refresh, and the look of the data sheets."""

import re
from datetime import date

import openpyxl
import pytest

import fill
import marks
from cases import T
from nbaworkbook import FILE_NAME, VERSION
from nbaworkbook.__main__ import build
from nbaworkbook.queries import DATES, ORDER, queries
from nbaworkbook.sheets.style import NO_DATA

ANALYSIS = ("Start", "Player", "Matchup", "Matchup Props", "Milestones", "Tonight", "Tonight Milestones", "Props", "Trends", "Fantasy",
            "Draft", "Draft Teams", "Draft Positions", "Draft History", "Draft Nights", "Dictionary")


@pytest.fixture(scope="module")
def shipped(tmp_path_factory):
    path = tmp_path_factory.mktemp("shipped") / FILE_NAME
    build(path)
    return path


def test_tab_colors(shipped):
    book = openpyxl.load_workbook(shipped)
    assert book.sheetnames == [*ANALYSIS, "FantasyCalc", "DraftCalc", *ORDER, "Lists"]
    wanted = {"Start": "1D2B4F", "Player": "2F5D9B", "Matchup": "2F5D9B", "Matchup Props": "2F5D9B", "Milestones": "2F5D9B", "Tonight": "2F5D9B", "Tonight Milestones": "2F5D9B", "Props": "2F5D9B", "Trends": "2F5D9B", "Fantasy": "2F5D9B", "Draft": "2F5D9B", "Draft Nights": "2F5D9B"}
    assert {ws.title: ws.sheet_properties.tabColor.rgb[2:] for ws in book} == {n: wanted.get(n, "D00000") for n in book.sheetnames}
    assert book["Lists"].sheet_state == "hidden"


def test_start_names_the_source_the_licence_and_the_sheets(shipped):
    ws = openpyxl.load_workbook(shipped)["Start"]
    assert "Dictionary!B4" in [(c.hyperlink.location or "").replace("'", "") for row in ws.iter_rows() for c in row if c.value == "What every short name, mark and column means" and c.hyperlink]
    texts = " ".join(str(c.value) for row in ws.iter_rows() for c in row if c.value)
    links = {c.hyperlink.target for row in ws.iter_rows() for c in row if c.hyperlink and c.hyperlink.target}
    assert {"https://github.com/sportsdataverse/sportsdataverse-data", "https://creativecommons.org/licenses/by/4.0/"} <= links
    assert "github.com/sportsdataverse/sportsdataverse-data" in texts and "This project modified the data" in texts and VERSION in texts
    assert all(name in texts for name in (*ANALYSIS[1:], "Navy: this sheet", "Blue: analysis", "Red: information"))


def test_no_name_clashes_with_a_table_a_sheet_or_a_query(shipped):
    """Excel refuses to open a file in which a defined name is also the name of a table, whatever the capitals."""
    book = openpyxl.load_workbook(shipped)
    names = [n.lower() for n in [*book.defined_names, *(n for ws in book for n in ws.defined_names)]]
    taken = {n.lower() for n in [*book.sheetnames, *(t for ws in book for t in ws.tables), *(q.name for q in queries())]}
    assert len(names) > 40 and len(names) == len(set(names)) and not taken & set(names)


def test_the_number_of_seasons_to_load_is_a_number(shipped):
    book = openpyxl.load_workbook(shipped)
    sheet, cell = book.defined_names["HistorySeasons"].attr_text.replace("$", "").split("!")
    cell = book[sheet][cell]
    assert sheet == "Start" and cell.value == 5 and isinstance(cell.value, int) and cell.number_format == "General"
    assert '"3,5,10"' in [rule.formula1 for rule in book[sheet].data_validations.dataValidation if cell.coordinate in rule.sqref]


def test_every_analysis_sheet_says_up_to_which_day_it_counts(case):
    (status,), day = case.rows["Status"], max(r["last_game_date"] for r in case.rows["Seasons"])
    assert status["data_through"] == day
    for name in ANALYSIS[1:-1]:        # neither Start nor Dictionary
        assert case.book[name]["D1"].value == f"Games through {day:%b} {day.day}, {day.year}", name


def test_the_day_stands_at_the_same_place_and_has_room(shipped):
    """In the title bar, between the name of the sheet and what may follow. Before the first refresh there is no day."""
    book, stored = openpyxl.load_workbook(shipped), openpyxl.load_workbook(shipped, data_only=True)
    for name in ANALYSIS[1:-1]:        # neither Start nor Dictionary
        ws, width = book[name], {}
        for d in ws.column_dimensions.values():
            width |= {c: 0 if d.hidden else d.width for c in range(d.min, d.max + 1)}
        cell, title = ws["D1"], ws["B1"]
        assert cell.value == "=GamesThrough" and not stored[name]["D1"].value and cell.fill.fgColor.rgb == title.fill.fgColor.rgb
        # A bold letter of the title takes at most twice the width of a digit in the font of the columns, and i, l or a space at most one
        assert title.value == name and sum(1 if letter in "il " else 2 for letter in name) < width[2] + width[3], name
        after = next((c for c in range(5, ws.max_column + 1) if ws.cell(1, c).value is not None), 99)
        assert sum(width.get(c, 8) for c in range(4, after)) > len("Games through Sep 30, 2026") * cell.font.sz / 11, name


def test_no_sheet_shows_an_error(case):
    for name in ANALYSIS:
        assert not [c.coordinate for row in case.book[name].iter_rows() for c in row if str(c.value).startswith("#")], name


def test_before_the_first_refresh_the_stored_text_is_what_the_formulas_give(shipped, tmp_path):
    """The published file: Excel shows the stored text until editing is enabled."""
    stored = openpyxl.load_workbook(shipped, data_only=True)
    calculated = openpyxl.load_workbook(fill.calculate(shipped, tmp_path), data_only=True)
    for name in (*ANALYSIS, "Lists"):
        for row in stored[name].iter_rows():
            for cell in row:
                got = calculated[name][cell.coordinate].value
                assert (cell.value or None) == (got or None), (name, cell.coordinate)
    assert stored["Player"]["I4"].value == stored["Matchup"]["B5"].value == stored["Trends"]["B8"].value == stored["Matchup Props"]["N3"].value == NO_DATA


def text(value, form: str) -> str:
    """A value as its number format shows it."""
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str) or form == "General":
        return str(value)
    shown = f"{value * (100 if '%' in form else 1):{',' if ',' in form else ''}.{1 if '0.0' in form else 0}f}"
    return shown + ("%" if "%" in form else "")


def test_data_sheets_have_formats_and_room_for_every_value(shipped):
    book = openpyxl.load_workbook(shipped)
    for q in queries():
        ws = book[q.name]
        looks = {i: d for d in ws.column_dimensions.values() for i in range(d.min, d.max + 1)}     # one entry for equal neighbors
        for i, column in enumerate(q.columns, start=1):
            style, width = looks[i], looks[i].width
            wanted = ("General" if q.name == "Scoring" else "yyyy-mm-dd" if column in DATES else "0.0%_)" if column.endswith(("_pct", "_rate")) else "0.0_)" if column.endswith("_pg") else None)
            assert wanted in (None, style.number_format), (q.name, column)
            assert width >= len(column) + 3, (q.name, column)                   # the name and its filter button
            longest = max((text(r[column], style.number_format) for r in T.get(q.name, []) if r.get(column) is not None), key=len, default="")
            assert len(longest) + 1 <= width, (q.name, column, longest)
        frozen = next((c for c in ("player", "team", "team_name") if c in q.columns), None)
        assert ws.freeze_panes == ws.cell(2, q.columns.index(frozen) + 2 if frozen else 1).coordinate, q.name


def block_rows() -> dict[str, list[dict]]:
    """A few rows of each sheet with marks. The tests hide some of them, as a filter does."""
    form = [r for r in T["PlayerForm"] if r["player_id"] in list(dict.fromkeys(r["player_id"] for r in T["PlayerForm"]))[:4]]
    traded = {n: T[n][next(i for i, r in enumerate(T[n]) if i > 4 and r["team"] == "TOT") - 5:][:15] for n in ("PlayerSeasons", "PlayerMonths")}
    games = [{"game_id": g, "team_id": t, "player_id": f"{t}{n}", "player": f"{t}{n}"} for g in "ab" for t in "12" for n in range(3)]
    return {"PlayerForm": form, **traded, "PlayerHistory": T["PlayerHistory"][:60], "TeamForm": T["TeamForm"][:20], "TeamGames": T["TeamGames"][:40], "GameLog": games,
            "TeamSeasons": T["TeamSeasons"][:40], "TeamMonths": T["TeamMonths"][:40],
            "DefenseByPosition": T["DefenseByPosition"][:12], "UpcomingGames": T["UpcomingGames"][:20], "Schedule": T["Schedule"][:20]}


def wanted_marks(sheet: str, rows: list[dict], hidden: set[int]) -> dict[int, str]:
    """Row (from 0) -> what it gets: "first", "league", "line" or "repeat"."""
    found = {}
    for i, row in enumerate(rows):
        before, after = (rows[i - 1] if i else None), (rows[i + 1] if i + 1 < len(rows) else None)
        if sheet in ("TeamSeasons", "TeamMonths"):
            if row["team"] == "LEAGUE":
                found[i] = "league"
        elif sheet in ("TeamGames", "GameLog", "DefenseByPosition", "UpcomingGames", "Schedule"):
            keys = {"GameLog": ("game_id", "team_id"), "DefenseByPosition": ("team_id",)}.get(sheet, ("game_date",))
            if i - 1 not in hidden and (before is None or any(before[k] != row[k] for k in keys)):
                found[i] = "line"
        else:
            key = "team_id" if sheet == "TeamForm" else "player_id"
            if (before is None or before[key] != row[key]) and after and after[key] == row[key] and i + 1 not in hidden:
                found[i] = "first"
            elif before and before[key] == row[key] and i - 1 not in hidden:
                found[i] = "repeat"
    return found


@pytest.mark.parametrize("change", ["as published", "filtered", "sorted"])
def test_marks_of_the_data_sheets_follow_filters_and_sorting(change, tmp_path):
    rows = block_rows()
    if change == "sorted":
        rows = {n: sorted(r, key=lambda x: str(x.get("pts_pg", x.get("now_pts", x.get("team_id", x.get("game_id")))))) for n, r in rows.items()}
    hidden = {n: {i for i, x in enumerate(r) if x.get("split", "SEASON") not in ("SEASON", "ALL") or i % 4 == 2} if change == "filtered" else set() for n, r in rows.items()}
    fill.write(tmp_path / "plain.xlsx", rows)
    rules = marks.rules(tmp_path / "plain.xlsx", rows, last_row=max(map(len, rows.values())) + 3)

    def hide(page):
        marks.sheet(rules).write(page)
        for ws in page.book.wb.worksheets():
            for i in hidden.get(ws.get_name(), ()):
                ws.set_row(i + 1, None, None, {"hidden": True})
    fill.write(tmp_path / "book.xlsx", rows, more=(marks.Sheet("Marks", "", hide),))
    book = openpyxl.load_workbook(fill.calculate(tmp_path / "book.xlsx", tmp_path), data_only=True)
    columns = {q.name: q.columns for q in queries()}
    true = {(name, cell, look) for r, (name, cell, _, look) in enumerate(rules, start=1) if book["Marks"].cell(r, 1).value == 1}
    for name, listed in rows.items():
        wanted, seen = wanted_marks(name, listed, hidden[name]), {}
        for sheet, cell, (color, *_) in true:
            if sheet == name:
                seen.setdefault(int(re.search(r"\d+", cell).group()) - 2, set()).add((re.match("[A-Z]+", cell).group(), color))
        assert {i for i in seen if i not in hidden[name]} == {i for i in wanted if i not in hidden[name]}, name
        for i, kind in wanted.items():
            if i in hidden[name]:
                continue
            got = {column for column, _ in seen[i]}
            if kind != "repeat":
                assert len(got) == len(columns[name]) and {c for _, c in seen[i]} == {"B8CCE4" if kind != "line" else None}, (name, i)
            else:                                       # only names that are the same in the row above step back
                ends = next(k for k, c in enumerate(columns[name]) if c in ("last_game_date", "is_total", "games", "split"))
                same = [k for k, c in enumerate(columns[name][:ends]) if listed[i].get(c) == listed[i - 1].get(c)]
                assert got == {openpyxl.utils.get_column_letter(k + 1) for k in same}, (name, i)
        if change == "as published":
            assert wanted, name
