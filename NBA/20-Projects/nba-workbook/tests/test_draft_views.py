"""Every number, text and mark on Draft Teams, Draft Positions, Draft History and Draft Nights against draft.py, and that each
of these sheets can be deleted."""

import re
import shutil
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import openpyxl
import pytest

import draft_cases
import fill
from draft import Draft
from draft_cases import CASES, FIVE, TODAY, VIEWS, answers, written
from nbaworkbook.sheets import SHEETS, data
from test_draft import GREEN, NOTE as GREY, ORANGE, RED, cells, same

AMBER_TEXT = "7A4A00"
DOT, NONE = "●", "–"
ONE_POSITION = "One position per player, from the NBA data. ESPN may list more: check there."
TEAMS, POSITIONS, HISTORY, NIGHTS = VIEWS


@pytest.fixture(scope="module")
def found(tmp_path_factory):
    return draft_cases.calculated(tmp_path_factory)


@pytest.fixture(params=CASES)
def case(request, found):
    return found[request.param]


def top(ws, heading: str, column: int = 2) -> int:
    """The first row below the headings of the table."""
    return next(r for r in range(1, 20) if ws.cell(r, column).value == heading) + 1


def texts(ws, last: int = 8) -> list[str]:
    return [str(c.value) for row in ws.iter_rows(max_row=last) for c in row if c.value not in (None, "")]


def clean(value) -> str:
    return " ".join(str(value or "").split())


# Draft Teams

def test_the_teams_and_their_best_players_left(case):
    x, ws = case.x, case.book[TEAMS]
    first, rows = top(ws, "Team"), x.by_team()
    assert [clean(ws.cell(first - 1, c).value) for c in range(2, 12)] == ["Team", "Name", "You have", "Taken by others", "Best left", "FPTS", "Second", "FPTS", "Third", "FPTS"]
    for r, row in enumerate(rows, start=first):
        wanted = [row["team"]["team"], row["team"]["team_name"], ", ".join(p["player"] for p in row["mine"]) or None, row["taken"] or NONE]
        for k in range(3):
            wanted += [f"{(p := row['best'][k])['player']} {p['position'] or ''}".strip(), x.value(p)] if k < len(row["best"]) else [NONE if k == 0 else None, None]
        got = [c.value for c in cells(ws, r, "B", 10)]
        for c, (value, want) in enumerate(zip(got, wanted, strict=True)):
            if c in (4, 6, 8):
                value = clean(value)
            if want is None and value == NONE:                  # nobody: a dash or nothing
                continue
            same(value, want, (row["team"]["team"], c, x.on_team(x.mine, row["team"]["team_id"])))
    assert ws.cell(first + 30, 2).value in (None, "")


def test_marks_of_the_teams(case):
    x, ws = case.x, case.book[TEAMS]
    first = top(ws, "Team")
    for r, row in enumerate(x.by_team(), start=first):
        looks = [case.fill(TEAMS, c.coordinate) for c in cells(ws, r, "B", 10)]
        base = ORANGE if row["full"] else None
        assert looks[:4] == [base] * 4, (r, looks)
        for k in range(3):
            strong = k < len(row["top"]) and row["top"][k]
            assert looks[4 + 2 * k] == base and looks[5 + 2 * k] == (GREEN if strong else base), (r, k, looks)
        colors = {case.color(TEAMS, c.coordinate) for c in cells(ws, r, "B", 4)}
        assert colors == {AMBER_TEXT if row["mine"] else None}, (r, colors)


# Draft Positions

def test_the_positions(case):
    x, ws = case.x, case.book[POSITIONS]
    first = top(ws, "Rank")
    for k, (letter, name) in enumerate(zip("GFC", ("GUARDS", "FORWARDS", "CENTERS"))):
        start = 2 + 6 * k
        assert [clean(ws.cell(first - 1, start + c).value) for c in range(5)] == ["Rank", "Player", "Team", "FPTS", "To the next"]
        assert clean(ws.cell(first - 2, start).value) == f"{name}: you have {x.have(letter)} of {x.places[k]}"
        rows = x.at_position(letter)
        for i in range(20):
            line = [ws.cell(first + i, start + c) for c in range(5)]
            looks = [case.fill(POSITIONS, c.coordinate) for c in line]
            if i >= len(rows):
                assert not any(c.value for c in line) and looks == [None] * 5, (letter, i)
                continue
            p, step = rows[i]["player"], rows[i]["step"]
            for c, want in zip(line, [x.rank[p["player_id"]], p["player"], p["team"], x.value(p), step], strict=True):
                same(c.value, want, (c.coordinate, p["player"]))
            big = step is not None and step >= 0.05 * x.value(p)
            if step is None or abs(step - 0.05 * x.value(p)) > 1e-6:
                assert looks == [None, None, ORANGE if x.on_team(x.mine, p["team_id"]) else None, None, RED if big else None], (letter, i, looks, step)


# Draft History

def test_the_seasons_of_the_best_players_left(case):
    x, ws = case.x, case.book[HISTORY]
    first = top(ws, "Rank")
    assert [clean(ws.cell(first - 1, c).value) for c in (2, 3, 4, 5, *range(7, 15), 16)] == ["Rank", "Player", "Pos", "Team", *["FPTS per game", "Games played"] * 4, "Games played"]
    assert [ws.cell(first - 2, 7 + 2 * k).value for k in range(4)] == [f"{x.newest - k - 1}-{(x.newest - k) % 100:02d}" for k in range(4)]
    for i in range(40):
        row = [ws.cell(first + i, c) for c in (2, 3, 4, 5, *range(7, 15), 16)]
        looks = [case.fill(HISTORY, c.coordinate) for c in row]
        if i >= len(x.left):
            assert not any(c.value for c in row) and not any(looks), i
            continue
        p = x.left[i]
        h = x.history(p)
        for c, want in zip(row, [x.rank[p["player_id"]], p["player"], p["position"], p["team"], *(v for season in h["seasons"] for v in season), h["all"]], strict=True):
            same(c.value, want, (c.coordinate, p["player"]))
        wanted = [None, None, None, ORANGE if x.on_team(x.mine, p["team_id"]) else None]
        for (_, share), best in zip(h["seasons"], h["best"]):
            wanted += [GREEN if best else None, RED if share != NONE and share < 0.6 else None]
        assert looks[:12] == wanted, (p["player"], h)
    assert ws.cell(first + 40, 3).value in (None, "")


def test_the_seasons_show_every_kind_of_gap(found):
    """A season without a game, one before the first, and players with one season only."""
    kinds = {(value == NONE, share if share in (NONE, 0) else "") for case in found.values() for p in case.x.left[:40] for value, share in case.x.history(p)["seasons"]}
    assert kinds == {(False, ""), (True, NONE), (True, 0)}
    shown = [case.x.history(p) for case in found.values() for p in case.x.left[:40]]
    assert {any(h["best"]) for h in shown} == {True, False}
    # A season with few games and more points than the best one
    assert any(value != NONE and value > max(v for (v, _), best in zip(h["seasons"], h["best"]) if best) for h in shown if any(h["best"]) for value, _ in h["seasons"])
    assert {case.x.newest - case.x.now for case in found.values()} == {0, -1}


# Draft Nights

def test_the_nights_of_my_players(case):
    x, ws = case.x, case.book[NIGHTS]
    first = top(ws, "No.") + 1               # the headings take two rows
    assert [ws.cell(first - 2, c).value for c in range(2, 7)] == ["No.", "Player", "Pos", "Team", "FPTS"]
    # Read again for the case that midnight passed while the workbooks were calculated
    starts = {Draft(case.x.picks, case.x.tables, day).first_week() for day in (TODAY, date.today())}
    monday, why = next(((day, why) for day, why in starts if str(ws.cell(first - 3, 8).value or "").upper() == f"WEEK OF {day:%b} {day.day}".upper()), (None, None))
    assert monday, (starts, ws.cell(first - 3, 8).value)
    following = monday + timedelta(days=7)
    assert ws.cell(first - 3, 16).value.upper() == f"WEEK OF {following:%b} {following.day}".upper()
    columns = [*range(8, 15), *range(16, 23)]
    assert [f"{ws.cell(first - 2, c).value} {ws.cell(first - 1, c).value}" for c in columns] == [f"{(day := monday + timedelta(days=d)):%a} {day.day}" for d in range(14)]
    counts, places = [0] * 14, sum(x.places[:4])
    for i in range(16):
        row = first + i
        if i >= len(x.mine):
            assert not any(ws.cell(row, c).value for c in (3, 4, 5, 6)) or str(ws.cell(row, 2).value).startswith("Players with a game"), row
            continue
        p = x.mine[i]
        nights = x.nights(p, monday)
        counts = [n + on for n, on in zip(counts, nights)]
        for c, want in zip((2, 3, 4, 5, 6), (i + 1, p["player"], p["position"] or NONE, p["team"] or NONE, x.score[p["player_id"]])):
            same(ws.cell(row, c).value, NONE if want is None else want, (p["player"], c))
        assert [ws.cell(row, c).value or "" for c in columns] == [DOT if on else "" for on in nights], p["player"]
        same(ws.cell(row, 24).value, sum(nights), p["player"])
    if not x.mine:
        return
    last = next(r for r in range(first, first + 20) if str(ws.cell(r, 2).value).startswith("Players with a game"))
    assert ws.cell(last, 2).value == f"Players with a game ({places} place{'s' * (places != 1)})"
    assert [ws.cell(last, c).value or 0 for c in columns] == counts and ws.cell(last, 24).value == sum(counts)
    wanted = [RED if n > places else GREEN if n and n >= 0.7 * places - 1e-9 else None for n in counts]
    assert [case.fill(NIGHTS, ws.cell(last, c).coordinate) for c in columns] == wanted, (counts, places)
    notes = " | ".join(texts(ws))
    assert (re.search("season (is over|has ended|ended)", notes) is not None) == (why == "after"), notes
    assert (re.search("season (starts|has not started|begins)", notes) is not None) == (why == "before"), notes


def test_the_day_that_is_no_day(found):
    """The week that an empty cell shows, and a message."""
    for name in ("wrong values", "words for numbers"):
        said = texts(found[name].book[NIGHTS])
        assert any("First week" in text and text != "First week: any day of it" for text in said), said


def test_what_the_colors_mean(case):
    book, places = case.book, sum(case.x.places[:4])
    assert any(f"Red: more than {places} play, but only {places} count." in text for text in texts(book[NIGHTS])), texts(book[NIGHTS])
    assert any("Green: the best season with at least 20% of the games." in text for text in texts(book[HISTORY])), texts(book[HISTORY])
    for ws, first, last in ((book[POSITIONS], 1, 40), (book["Draft"], 36, 50)):
        note, = (c for row in ws.iter_rows(min_row=first, max_row=last) for c in row if c.value == ONE_POSITION)
        assert note.font.color.rgb[2:] == GREY, note.coordinate


def test_with_nobody_typed_each_sheet_says_what_to_do(found):
    book = found["nothing typed"].book
    assert any(re.search("(type|enter)", text, re.I) and "Draft" in text for text in texts(book[NIGHTS]) if text != NIGHTS), texts(book[NIGHTS])
    assert any("30" in text for text in texts(book[TEAMS]))


# The owner deletes the sheets that they do not want

def references(book, name: str) -> list[str]:
    """What names a sheet, apart from what stands on it: formulas, conditional formats, lists to pick from and names."""
    pattern = re.compile(rf"'{name}'!|\b{name}!" if " " in name else rf"(?<![\w ']){name}!")
    found = []
    for ws in book:
        if ws.title != name:
            found += [f"{ws.title}!{c.coordinate}" for row in ws.iter_rows() for c in row if pattern.search(str(getattr(c.value, "text", c.value))) and str(getattr(c.value, "text", c.value)).startswith("=")]
            found += [f"{ws.title}: {area.sqref}" for area in ws.conditional_formatting for rule in area.rules if any(pattern.search(f) for f in rule.formula)]
            found += [f"{ws.title}: {rule.sqref}" for rule in ws.data_validations.dataValidation if pattern.search(rule.formula1 or "")]
    return found


@pytest.fixture(scope="module")
def shipped(tmp_path_factory):
    path = tmp_path_factory.mktemp("shipped") / "book.xlsx"
    fill.write(path, {})
    return openpyxl.load_workbook(path)


def test_nothing_refers_to_a_view(shipped):
    """So each can be deleted, in any combination. The names of the cells on a view are used on it alone."""
    formulas = {ws.title: " ".join(str(getattr(c.value, "text", c.value)) for row in ws.iter_rows() for c in row if c.value is not None) for ws in shipped}
    for view in VIEWS:
        assert not references(shipped, view), view
        for name, defined in shipped.defined_names.items():
            if f"'{view}'!" in defined.attr_text:
                assert not [sheet for sheet, text in formulas.items() if sheet != view and re.search(rf"\b{name}\b", text)], (view, name)
                assert not [other for other, d in shipped.defined_names.items() if other != name and re.search(rf"\b{name}\b", d.attr_text)], (view, name)


def without(source, target, names: tuple[str, ...]) -> None:
    """The file as Excel leaves it when a person deletes these sheets: what pointed there is #REF!."""
    gone = re.compile("|".join(rf"'{n}'![$A-Z0-9:]+" if " " in n else rf"(?<![\w ']){n}![$A-Z0-9:]+" for n in names))
    with zipfile.ZipFile(source) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    book = parts["xl/workbook.xml"].decode()
    sheets = re.findall(r'<sheet name="([^"]+)" sheetId="\d+"[^>]*? r:id="(\w+)"/>', book)
    links = dict(re.findall(r'Id="(\w+)"[^>]*?Target="([^"]+)"', parts["xl/_rels/workbook.xml.rels"].decode()))
    order = [name for name, _ in sheets]
    keep = [name for name in order if name not in names]
    for name, link in sheets:
        if name in names:
            book = re.sub(rf'<sheet name="{name}"[^>]*/>', "", book)
            part = "xl/" + links[link].removeprefix("/xl/")
            parts.pop(part), parts.pop(part.replace("worksheets/", "worksheets/_rels/") + ".rels", None)
            parts["xl/_rels/workbook.xml.rels"] = re.sub(rf'<Relationship Id="{link}"[^>]*/>'.encode(), b"", parts["xl/_rels/workbook.xml.rels"])
            parts["[Content_Types].xml"] = re.sub(rf'<Override PartName="/{part}"[^>]*/>'.encode(), b"", parts["[Content_Types].xml"])

    def local(m: re.Match) -> str:
        """Names that belong to one sheet count the sheets."""
        name = order[int(m[2])]
        return f'{m[1]}localSheetId="{keep.index(name)}"{m[3]}' if name in keep else ""
    book = re.sub(r'(<definedName [^>]*?)localSheetId="(\d+)"([^>]*>[^<]*</definedName>)', local, book)
    parts["xl/workbook.xml"] = gone.sub("#REF!", re.sub(r'activeTab="\d+"', 'activeTab="0"', book)).encode()
    for n in parts:
        if n.startswith("xl/worksheets/sheet"):
            parts[n] = re.sub(r"(<(?:f|formula\d?)(?: [^>]*)?>)([^<]*)", lambda m: m[1] + gone.sub("#REF!", m[2]), parts[n].decode()).encode()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in parts.items():
            z.writestr(n, b)


DELETED = {"Teams": (TEAMS,), "Positions and Nights": (POSITIONS, NIGHTS), "History": (HISTORY,), "all views": VIEWS, "all five": FIVE}


@pytest.fixture(scope="module")
def left(tmp_path_factory):
    """The whole workbook with a draft, and the same after some sheets were deleted, all calculated anew."""
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    folder, x = tmp_path_factory.mktemp("deleted"), answers("my turn")
    team = {f"Fantasy!B{11 + i}": p["player"] for i, p in enumerate(x.mine)}
    with pytest.MonkeyPatch.context() as off:
        off.setattr(data, "BLOCKS", {})
        off.setattr(data, "LEAGUE_ROWS", ())
        off.setattr(fill, "SHEETS", SHEETS)
        fill.write(folder / "whole.xlsx", written(x) | {"UpcomingGames": x.tables["UpcomingGames"], "PlayerForm": [r for r in x.tables["PlayerForm"] if r["split"] in ("SEASON", "LAST10")]}, x.picks | team)
    paths = {"whole": folder / "whole.xlsx"}
    for n, (name, sheets) in enumerate(DELETED.items()):
        paths[name] = folder / f"{n}.xlsx"                              # LibreOffice waits forever for a folder with a space in it
        without(paths["whole"], paths[name], sheets)
    def run(names):
        place = folder / f"with-{paths[names[0]].stem}"
        place.mkdir()
        fill.calculate(paths[names[0]], place, *(paths[n] for n in names[1:]))
        return {n: fill.read_analysis(place / "calculated" / paths[n].name) for n in names}
    with ThreadPoolExecutor(2) as pool:
        return {n: book for part in pool.map(run, [list(paths)[i::2] for i in range(2)]) for n, book in part.items()}


@pytest.mark.parametrize("deleted", DELETED)
def test_the_other_sheets_stay_the_same(left, deleted):
    whole, book = left["whole"], left[deleted]
    assert set(whole.sheetnames) - set(book.sheetnames) == set(DELETED[deleted])
    checked = 0
    for ws in book:
        if deleted == "all five" and ws.title in ("DraftCalc", "Lists"):            # hidden, and only for the sheets that are gone
            continue
        assert (ws.max_row, ws.max_column) == (whole[ws.title].max_row, whole[ws.title].max_column)
        for r, (row, before) in enumerate(zip(ws.values, whole[ws.title].values), start=1):
            if row != before:
                different = [(ws.title, r, c, was, got) for c, (got, was) in enumerate(zip(row, before), start=1)
                             if got != was and not (isinstance(was, float) and got == pytest.approx(was, abs=1e-9))]
                assert not different, different[:5]
            checked += sum(got not in (None, "") for got in row)
    assert checked > 2000
    visible = [ws for ws in book if ws.sheet_state == "visible"]
    assert not [(ws.title, value) for ws in visible for row in ws.values for value in row if isinstance(value, str) and re.match("#(REF|NAME|VALUE|N/A|DIV)", value)]
