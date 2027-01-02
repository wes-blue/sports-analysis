"""Every number, letter and message on the Fantasy sheet against the separate calculation in league.py."""

import csv
import random
import re
import shutil
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import date, timedelta
from multiprocessing import get_context

import openpyxl
import pytest
from openpyxl.utils import get_column_letter as letter, range_boundaries

import fill
import marks
from league import ESPN, STATS, League, rounded
from links import Links, broken_by
from nbaworkbook.queries import OWN
from nbaworkbook.sheets import data, fantasy
from nbaworkbook.sheets.style import NO_DATA

T = {name: rows for name, rows in fill.tables().items() if name in (
    "FantasyPlayers", "Schedule", "Teams", "PlayerForm", "PlayerSeasons", "Seasons", "Status", "Scoring")}
SEASON = max(r["season"] for r in T["FantasyPlayers"])
GAME_DAYS = sorted({g["game_date"] for g in T["Schedule"] if g["season_type"] == "REG"})
OPENING, CLOSING = GAME_DAYS[0], GAME_DAYS[-1]
MIDDLE = OPENING + timedelta(days=60)
_good = sorted((r for r in T["FantasyPlayers"] if r["mix_min"] and r["mix_min"] > 22 and r["team_id"]), key=lambda r: r["player_id"])
KNOWN = [r["player"] for r in _good]
CENTERS = [r["player"] for r in _good if r["position"] == "C"]
FREE = next(r["player"] for r in T["FantasyPlayers"] if r["team_id"] is None and r["mix_min"] is not None)
NEW = next(r["player"] for r in T["FantasyPlayers"] if r["mix_min"] is None)
GREEN, RED, BLUE, TINT, BAND = "BCE4C6", "F8C9C2", "2F5D9B", "B8CCE4", "DCE6F1"
START, DAYS = "Fantasy!C8", "Fantasy!C9"
OUTSIDE = {"ScoringPick": "E35", "DropPick": "H53", "AddPosition": "H54", "AddMost": "N53", "AddLong": "N54"}      # the yellow cells outside the block to copy


def team(names, where=(), out=(), first_row=11) -> dict:
    """The yellow cells of a team: names, positions and injured marks by their place in the list."""
    cells = {f"Fantasy!B{first_row + i}": name for i, name in enumerate(names) if name}
    return cells | {f"Fantasy!C{first_row + i}": p for i, p in dict(where).items()} | {f"Fantasy!D{first_row + i}": "x" for i in out}


def slots(*numbers) -> dict:
    return {f"Fantasy!C{29 + i}": n for i, n in enumerate(numbers)}


def scoring(**values) -> dict:
    """Points typed, and the choice that they count."""
    return {"ScoringPick": OWN} | {f"Fantasy!C{36 + STATS.index(k)}": v for k, v in values.items()}


def drawn(seed: int) -> dict:
    """A random team, some with two positions, and random slots, points and days."""
    rng = random.Random(seed)
    names = rng.sample(KNOWN, rng.randint(9, 16))
    where = {i: rng.choice(["G/F", "F/C", "G/F/C", "SG/SF", "C/G", "PF"]) for i in range(len(names)) if rng.random() < 0.5}
    return (team(names, where, [i for i in range(len(names)) if rng.random() < 0.08]) | slots(*(rng.randint(0, 3) for _ in range(5)))
            | {START: OPENING + timedelta(days=rng.randint(0, 150)), DAYS: rng.randint(1, 14), "DropPick": rng.choice([*names, ""]),
               "AddMost": rng.choice(["", 25, 32.5]), "AddLong": rng.choice(["Yes", "No"]), "AddPosition": rng.choice(["All", "G", "F", "C"])})


def shuffled(tables):
    return {name: random.Random(5).sample(rows, len(rows)) for name, rows in tables.items()}


def twins(tables):
    """Four players with equal scores, two of them from other figures: more points and fewer field goals. The upper row
    plays first, and in the suggestions the lower ID comes first."""
    same = {k: v for k, v in next(r for r in tables["FantasyPlayers"] if r["player"] == KNOWN[2]).items() if k.startswith("mix_") or k in ("team_id", "team", "position", "missed")}
    other = same | {"mix_pts": round(same["mix_pts"] + 0.8, 3), "mix_fgm": round(same["mix_fgm"] - 0.4, 3)}
    new = {KNOWN[1]: other, KNOWN[60]: same, KNOWN[61]: other}
    return shuffled(tables | {"FantasyPlayers": [r | new.get(r["player"], {}) for r in tables["FantasyPlayers"]]})


def next_season(tables):
    """Before a new season: its schedule and rosters are there, the form is the old one, and nobody has missed a game."""
    later = {"season": SEASON + 1}
    return tables | {"FantasyPlayers": [r | later | {"games": 0, "missed": None, "last_game_date": None} for r in tables["FantasyPlayers"]],
                     "Schedule": [g | later | {"game_date": g["game_date"] + timedelta(days=364), "final": 0} for g in tables["Schedule"]]}


TWO = {1: "G/F", 3: "F/C", 5: "G/F/C", 8: "SG/SF", 11: "c"}
CASES = {
    "today": (team(KNOWN[:13]), None),
    "no team": ({START: MIDDLE}, None),
    "3 players, 1 day": (team(["", KNOWN[3], "", KNOWN[8], KNOWN[20]]) | {START: MIDDLE, DAYS: 1, "DropPick": KNOWN[8], "ScoringPick": ""}, None),
    "16 players, 14 days": (team(KNOWN[20:36], TWO, [4]) | {START: MIDDLE, DAYS: 14, "DropPick": KNOWN[22], "AddMost": 28}, shuffled),
    "all centers": (team(CENTERS[:14]) | {START: MIDDLE, "AddPosition": "C", "AddLong": "Yes"}, None),
    "equal scores": (team([*KNOWN[:14:-1], KNOWN[2], KNOWN[1]][-14:]) | {START: MIDDLE, DAYS: 10}, twins),
    "own points": (team(KNOWN[40:54], TWO) | slots(1, 2, 0, 1, 5) | scoring(pts=0.5, reb=0, tov=-2.5, fga=-1.25, pf=-1.5, dd=5, td=10, ast=-1, stl=2) | {START: OPENING}, None),
    "own points, as at the refresh": (team(KNOWN[40:54]) | scoring(**fill.MINE) | {START: MIDDLE}, None),
    "points that do not count": (team(KNOWN[40:54]) | scoring(pts=5, reb=None, ast="x") | {"ScoringPick": "ESPN_Points", START: MIDDLE}, None),
    "no slots": (team(KNOWN[40:50]) | slots(0, 0, 0, 0, 0) | {START: MIDDLE}, None),
    "no points": (team(KNOWN[40:50]) | scoring(**dict.fromkeys(STATS, 0)) | {START: MIDDLE}, None),
    "before the season": (team(KNOWN[:5]) | {START: OPENING - timedelta(days=40)}, None),
    "just before": (team(KNOWN[:5]) | {START: OPENING - timedelta(days=9)}, None),
    "after the season": (team(KNOWN[:5]) | {START: CLOSING + timedelta(days=1)}, None),
    "the last days": (team(KNOWN[30:43]) | {START: CLOSING - timedelta(days=4), DAYS: 14}, None),
    "a new season": (team(KNOWN[:12], TWO) | {START: OPENING + timedelta(days=370)}, next_season),
    "mistakes": (team([KNOWN[5].upper(), "", "Nobody Atall", f" {KNOWN[6]}\xa0".replace(" ", "\xa0", 2), KNOWN[5], FREE, NEW, "", KNOWN[9], KNOWN[7], KNOWN[10], KNOWN[7]],
                      {0: "wing", 1: "G", 9: "guard", 10: "UTIL"}, [8]) | slots("three", "", 2.5, -1, "x")
                 | scoring(pts="1", ast=None, stl=4) | {START: "soon", DAYS: 99, "DropPick": "Nobody Atall", "AddMost": "all", "Fantasy!B57": "Jon Doe", "Fantasy!B60": KNOWN[7]}, None),
    **{f"drawn {seed}": (drawn(seed), None) for seed in range(6)},
}
_taken = League(CASES["16 players, 14 days"][0], T)
CASES["taken"] = (CASES["16 players, 14 days"][0] | {f"Fantasy!B{row}": x["name"] for row, x in zip((57, 71, 72, 101, 191, 206), _taken.adds)}, None)


@dataclass
class Case:
    name: str
    league: League
    book: openpyxl.Workbook
    marks: dict

    def __call__(self, address):
        return self.book["Fantasy"][address].value


def tables_of(name: str) -> dict:
    change = CASES[name][1]
    return change(T) if change else T


def _calculate(names, folder, rules) -> dict:
    """A few cases, one after the other in one LibreOffice."""
    data.BLOCKS, data.LEAGUE_ROWS = {}, ()
    paths = [folder / f"{i}.xlsx" for i in range(len(names))]
    for name, path in zip(names, paths):
        picks, rows = CASES[name][0], dict(tables_of(name))
        ids = {r["player_id"] for r in rows["FantasyPlayers"] if r["player"].lower() in {str(v).replace("\xa0", " ").strip().lower() for v in picks.values()}}
        for table in ("PlayerForm", "PlayerSeasons"):               # a small file: the players typed, and one more
            rows[table] = [r for r in rows[table] if r["player_id"] in ids or r["player"] == KNOWN[0] or r.get("split") == "SEASON"]
        fill.write(path, rows, picks, (marks.sheet(rules),))
    folder = fill.calculate(paths[0], folder, *paths[1:]).parent
    return {name: folder / path.name for name, path in zip(names, paths)}


@pytest.fixture(scope="module")
def books(tmp_path_factory):
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    empty = tmp_path_factory.mktemp("empty") / "empty.xlsx"
    fill.write(empty, {})
    rules, names, found = marks.rules(empty, ("Fantasy",), last_row=75), list(CASES), {}
    with ProcessPoolExecutor(4, mp_context=get_context("fork")) as pool:
        jobs = [pool.submit(_calculate, names[i::4], tmp_path_factory.mktemp("cases"), rules) for i in range(4)]
    for name, path in (pair for job in jobs for pair in job.result().items()):
        book = fill.read_analysis(path)
        found[name] = Case(name, League(CASES[name][0], tables_of(name)), book, marks.shown(book, rules))
    return found


@pytest.fixture(params=CASES)
def case(request, books):
    return books[request.param]


def same(got, wanted, where) -> None:
    if isinstance(wanted, (int, float)):
        assert isinstance(got, (int, float)) and got == pytest.approx(wanted, abs=1e-6), (where, got, wanted)
    else:
        assert (got or None) == (wanted or None), (where, got, wanted)


def line(get, row: int, first: str, wanted: list) -> None:
    start = openpyxl.utils.column_index_from_string(first)
    for c, value in enumerate(wanted, start=start):
        same(get(f"{letter(c)}{row}"), value, f"{letter(c)}{row}")


def place(where: str | None, team: str | None) -> str:
    return (f"{where}, " if where else "") + (team or "")


def check_week(get, x: League) -> None:
    """The days, the three counts per day, and every player's days: P plays, S sits."""
    shown = [d for d in range(14) if d < x.days] if x.show else []
    for d in range(14):
        c = letter(16 + d)
        day = x.dates[d]
        for top in (8, 55):
            same(get(f"{c}{top}"), f"{day:%a}" if d in shown else None, (c, top))
            same(get(f"{c}{top + 1}"), str(day.day) if d in shown else None, (c, top + 1))
    counts = {10: [], 11: [], 12: []}
    for d in shown if x.mine else []:
        c, day = letter(16 + d), x.lineups[d]
        games, plays = len(day["games"]), len(day["plays"])
        for row, n in ((10, sum(x.slots) - plays), (11, games), (12, games - plays)):
            same(get(f"{c}{row}"), n if x.teams_on.get(x.dates[d]) else "-", (c, row))
            counts[row].append(n if x.teams_on.get(x.dates[d]) else 0)
    for row, found in counts.items():
        same(get(f"H{row}"), sum(found) if found else None, row)
    for k in range(16):
        row, r = 13 + k, x.mine[k] if x.show and k < len(x.mine) else None
        if not r:
            line(get, row, "G", [None] * 23)
            continue
        on = [d for d in shown if r["i"] in x.lineups[d]["games"]]
        plays = [d for d in on if r["i"] in x.lineups[d]["plays"]]
        line(get, row, "G", [r["found"]["player"], place(r["where"], r["found"]["team"]), r["score"], len(on), len(plays), len(on) - len(plays), len(plays) * r["score"], r["found"]["missed"], x.efficiency(r["found"]["player_id"])])
        line(get, row, "P", ["P" if d in plays else "S" if d in on else None for d in range(14)])


def check_drops(get, x: League) -> None:
    for k in range(16):
        r = x.drops[k] if k < len(x.drops) else {}
        line(get, 34 + k, "G", [r.get(key) for key in ("name", "lost", "score", "season", "last10", "before", "position", "league", "missed", "eff")])
        same(get(f"R{34 + k}"), r.get("why"), k)


def check_adds(get, x: League) -> None:
    for k in range(15):
        r = x.adds[k] if k < len(x.adds) else None
        if not r:
            line(get, 57 + k, "G", [None] * 23)
            continue
        days = r["days"]
        line(get, 57 + k, "G", [r["name"], place(r["where"], r["team"]), r["added"], r["gain"], r["score"], sum(m != "" for m in days), days.count("+"), r["missed"], x.efficiency(r["id"])])
        line(get, 57 + k, "P", [*days, *[None] * (14 - len(days))])


def test_every_night_has_the_best_lineup(case):
    check_week(case, case.league)


def test_the_drops_cost_what_the_lineups_lose(case):
    check_drops(case, case.league)


def test_the_suggestions_add_the_most_points(case):
    check_adds(case, case.league)


def test_the_cases_cover_what_matters(books):
    """Otherwise a test above could pass for lack of examples."""
    seen = {name: c.league for name, c in books.items()}
    letters = [m for x in seen.values() for r in x.adds for m in r["days"]]
    assert all(letters.count(m) > 20 for m in "+PS")
    assert sum(len(day["games"]) > len(day["plays"]) for x in seen.values() for day in x.lineups) > 100
    assert any(r["score"] < 0 for r in seen["own points"].mine) and any(r["score"] >= 0 for r in seen["own points"].mine)
    assert len({r["score"] for r in seen["equal scores"].mine}) < len(seen["equal scores"].mine)
    states = {c("E34") or "" for c in books.values()}
    assert len(states) == 3 and books["own points, as at the refresh"]("E34") == "Points that count:" and "not count" in books["points that do not count"]("E34")
    assert not seen["no slots"].adds and not seen["no points"].adds and not seen["after the season"].show and seen["just before"].show_weeks
    before, after = ([r["name"] for r in League(CASES["16 players, 14 days"][0], T).adds], [r["name"] for r in seen["taken"].adds])
    assert not set(before[:6]) & set(after) and after[:9] == before[6:] and len(after) == 15


def understood(x: League, r: dict) -> str | None:
    if not r["name"]:
        return "◄ name missing" if r["typed"] or r["out"] else None
    if not r["found"]:
        return "◄ name not found"
    if not r["first"]:
        return "◄ typed twice"
    if r["out"]:
        return "injured: left out"
    if r["score"] is None:
        return "◄ no score: left out"
    if not r["found"]["team_id"]:
        return "◄ on no NBA team"
    if r["typed"] and not re.search("[GFC]", r["typed"].upper()):
        return "◄ type G, F, C or G/F"
    if (r["found"]["missed"] or 0) >= 5:
        return f"◄ missed {r['found']['missed']}: injured?"
    return place(r["where"], r["found"]["team"])


def test_column_e_says_what_was_understood(case):
    x = case.league
    for r in x.rows:
        same(case(f"E{11 + r['i']}"), understood(x, r), r["i"])
    start, days = x.cell("C8", ""), x.cell("C9", 7)
    same(case("E8"), f"{x.start:%a, %b} {x.start.day}, {x.start.year}" if start == "" or isinstance(start, date) else "◄ no date: today", "E8")
    end = x.dates[x.days - 1]
    same(case("E9"), f"until {end:%a, %b} {end.day}" if x.days == days else f"◄ 1 to 14: takes {x.days}", "E9")
    for row, default in [*((29 + i, 3) for i in range(5)), *((36 + i, ESPN[k]) for i, k in enumerate(STATS))]:
        value = x.cell(f"C{row}", default)
        wrong = None if row > 35 and not x.own else "◄ blank counts as 0" if value in ("", None) else "◄ no number: 0" if isinstance(value, str) else None
        if row < 34 and not wrong and (value < 0 or value != int(value)):
            wrong = f"◄ takes {max(0, int(value))}"
        same(case(f"E{row}"), wrong, row)
    same(case("E28"), f"{x.places} places" if x.places else None, "E28")
    for i in range(150):
        name = str(x.cell(f"B{57 + i}", "") or "").strip().lower()
        same(case(f"E{57 + i}"), None if not name else "◄ name not found" if name not in x.by_name else
             "◄ also on your team" if name in {r["name"].lower() for r in x.rows} else None, i)


def test_messages(case):
    x, day = case.league, lambda d: f"{d:%b} {d.day}"
    marked = any(str(case(f"E{row}") or "").startswith("◄") for row in range(8, 207))
    if x.show:
        wanted = "Please look at the cells marked ◄ in column E." if marked else None
    elif x.start > x.closing:
        wanted = f"The regular season ended on {day(x.closing)}."
    elif x.dates[x.days - 1] < x.opening:
        wanted = f"The season starts on {day(x.opening)}. Type a later first day."
    else:
        wanted = "No games on these days."
    same(case("B5"), wanted, "B5")
    state = "New points: click Refresh All for the other sheets.  Points that count:" if x.own and x.points != fill.counted(fill.MINE) else \
        "These points do not count now. To use them, pick My own points:" if not x.own and x.points != fill.counted(ESPN) else "Points that count:"
    same(case("E34"), state, "E34")
    same(case("E35"), x.cell("ScoringPick", "ESPN_Points") or None, "E35")
    drop, used = str(x.cell("DropPick", "")).strip(), sum(r["first"] and not r["out"] for r in x.rows)
    free = x.places - used
    same(case("P53"), None if not x.show else f"Without {x.drop['found']['player']} you lose {rounded(x.lost(x.drop['i']), 1):.1f} points in 4 weeks." if x.drop else
         "That player is not on your team. Nobody is dropped." if drop else f"{free} of {x.places} places are free." if free > 0 else
         f"Your {x.places} places are full. Pick whom to drop.", "P53")
    most = x.cell("AddMost", "")
    same(case("P54"), "Score at most: not a number. No limit." if isinstance(most, str) and most else None if not x.show else "Nobody adds points on these days." if not x.adds
         else "Only stars? Type 30 at Score at most to hide them." if most == "" else None, "P54")


def test_the_names_for_the_queries_and_the_list(case):
    """MyPoints: the typed points as numbers, also while other points count. MyPlayers: the names as typed."""
    def named(name):
        (sheet, area), = case.book.defined_names[name].destinations
        return [c.value for row in case.book[sheet][area] for c in row]
    typed = [case.league.cell(f"C{36 + i}", ESPN[s]) for i, s in enumerate(STATS)]
    assert named("MyPoints") == [v if isinstance(v, (int, float)) else 0 for v in typed]
    assert [v or None for v in named("MyPlayers")] == [case.league.cell(f"B{11 + i}") or None for i in range(16)]


def test_the_three_answers_on_top(case):
    x = case.league
    empty = [sum(x.slots) - len(x.lineups[d]["plays"]) if x.teams_on.get(x.dates[d]) else None for d in range(x.days)] if x.show and x.mine else []
    counts = [n for n in empty if n is not None]
    same(case("G4"), f"{sum(counts)} of {sum(x.slots) * len(counts)}" if counts else None, "G4")
    worst = x.dates[empty.index(max(counts))] if counts else None
    same(case("G5"), ("no games on these days" if x.mine else "type your team") if not counts else f"most: {max(counts)} on {worst:%a, %b} {worst.day}" if sum(counts) else "none on these days", "G5")
    first = x.drops[0] if x.drops else None
    same(case("I4"), first and first["name"], "I4")
    same(case("I5"), first and (f"costs {rounded(first['lost'], 1):.1f} points in 4 weeks" if first["lost"] else "costs nothing in 4 weeks"), "I5")
    same(case("P3"), "Best player to add" + (" after the drop" if x.drop else ""), "P3")
    add = x.adds[0] if x.adds else None
    same(case("P4"), add and add["name"], "P4")
    fills = add and add["days"].count("+")
    same(case("P5"), add and f"adds {rounded(add['added'], 1):.1f} points, fills {fills} empty slot{'' if fills == 1 else 's'}", "P5")


def test_marks(case):
    x, look = case.league, lambda a: case.marks.get(("Fantasy", a), {})
    for d in range(14):
        c, used = letter(16 + d), x.show and d < x.days
        for row in (8, 9, 55, 56):
            assert look(f"{c}{row}").get("fill") == (BLUE if used else None), (c, row)
        empty = case(f"{c}10")
        assert look(f"{c}10").get("fill") == (RED if isinstance(empty, (int, float)) and empty > 0 else TINT if used else None), c
        for row in [*range(13, 29), *range(57, 72)]:
            special = {"P": GREEN, "S": RED} if row < 29 else {"+": GREEN}
            banded = BAND if used and row % 2 == 0 else None
            assert look(f"{c}{row}").get("fill") == special.get(case(f"{c}{row}"), banded), (c, row)
    for row in range(34, 50):
        season, ten = case(f"J{row}"), case(f"K{row}")
        known = isinstance(season, (int, float)) and isinstance(ten, (int, float))
        more, less = (1.1, 0.9) if known and season >= 0 else (0.9, 1.1)
        up, down = known and ten >= more * season and ten > season, known and ten <= less * season and ten < season
        assert look(f"K{row}") == ({"fill": GREEN, "format": '"▲" 0.0'} if up else {"fill": RED, "format": '"▼" 0.0'} if down else {}), row


def test_no_errors_on_both_sheets(case):
    for name in ("Fantasy", "FantasyCalc"):
        assert not [c.coordinate for row in case.book[name].iter_rows() for c in row if str(c.value).startswith("#")], name


@pytest.fixture(scope="module")
def empty(tmp_path_factory):
    """The workbook before the first refresh, as shipped and calculated."""
    folder = tmp_path_factory.mktemp("shipped")
    fill.write(folder / "book.xlsx", {})
    return (openpyxl.load_workbook(folder / "book.xlsx"), openpyxl.load_workbook(fill.calculate(folder / "book.xlsx", folder), data_only=True),
            openpyxl.load_workbook(folder / "book.xlsx", data_only=True))


def test_before_the_first_refresh(empty):
    ws = empty[1]["Fantasy"]
    assert ws["B5"].value == NO_DATA
    for area in ("G10:AC12", "G13:AC28", "G34:AC49", "G57:AC71", "E8:E9", "E11:E26", "E36:E206"):
        cells = [c for row in ws[area] for c in row if c.value not in (None, "")]
        assert [c.value for c in cells] == (["Empty slots", "My players with a game", "Left on the bench"] if area == "G10:AC12" else []), area
    assert ws["E34"].value == "Points that count:" and ws["E35"].value == "ESPN_Points"
    assert not [c.coordinate for row in empty[1]["FantasyCalc"].iter_rows() for c in row if str(c.value).startswith("#")]


def test_the_yellow_cells_as_typed_have_the_right_values_in_the_shipped_file(empty):
    """Excel shows and the queries read the values in the file, until something is typed."""
    now, shipped = ({area: [[c.value or None for c in row] for row in book["FantasyCalc"][area]] for area in ("BR3:BV152", "H3:H19")} for book in empty[1:])
    assert shipped == now and now["H3:H19"][0] == [1] and sum(v is not None for row in now["BR3:BV152"] for v in row) > 20


def test_the_block_to_copy_holds_only_plain_cells(empty):
    ws = empty[0]["Fantasy"]
    block = ws[fantasy.COPY]
    assert fantasy.COPY == "B8:D206" and any(fantasy.COPY in str(c.value) for c in ws["H"])
    assert not [c.coordinate for row in block for c in row if str(c.value).startswith("=")]
    assert not [str(m) for m in ws.merged_cells.ranges if m.min_col <= 4 and m.max_row >= 8]
    yellow = {c.coordinate for row in ws.iter_rows() for c in row if c.fill.fgColor.rgb == "FFFFF6D6"}
    inside = {c.coordinate for row in block for c in row}
    assert yellow - inside == set(OUTSIDE.values()) and len(yellow & inside) == 2 + 3 * 16 + 5 + 17 + 150


def test_the_choice_of_the_scoring_stands_next_to_the_points(empty):
    book = empty[0]
    ws, start = book["Fantasy"], book["Start"]
    assert [ws[c].value for c in ("B35", "C35", "E35")] == ["Scoring", "Points", "ESPN_Points"]
    assert [v.formula1 for v in ws.data_validations.dataValidation if "E35" in v.sqref] == ["ScoringList"]
    row = next(r for r in range(1, 40) if start.cell(r, 2).value == "Fantasy scoring")
    shown = start.cell(row, 3)
    assert shown.value == "=ScoringName" and shown.hyperlink.location == "'Fantasy'!E35" and shown.fill.fgColor.rgb != "FFFFF6D6"
    assert [n for n, d in book.defined_names.items() if d.attr_text.startswith("Start!")] == ["GameLogSeason", "HistorySeasons"]
    # Who is sent to the Start sheet for a setting finds it there
    texts = [str(c.value) for s in book if s.title not in ("Lists", "FantasyCalc") for row in s.iter_rows() for c in row if c.value]
    assert not [t for t in texts if "Start" in t and re.search("scoring|own points", t)]
    # Three texts name the cell on Start and Fantasy, and one in the Dictionary
    assert sum("(E35)" in t or "Fantasy E35" in t or "cell E35" in t for t in texts) == 4


@pytest.mark.parametrize("version", ["1.002.03", "1.003.00"])
def test_the_values_of_an_old_version_can_be_pasted(tmp_path, version):
    """The block to copy, typed in an old workbook and pasted here as values: all cells, also the empty ones."""
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    old = openpyxl.load_workbook(next((fill.PIPELINE.parents[1]).glob(f"*/NBA-Analysis-{version}.xlsx")))["Fantasy"]
    picks = team(KNOWN[:12], TWO, [4]) | slots(1, 2, 1, 2, 4) | scoring(pts=0.5, ast=4) | {START: MIDDLE, DAYS: 9, "Fantasy!B57": KNOWN[30], "Fantasy!B58": KNOWN[31]}
    for cell, value in picks.items():
        if "!" in cell:
            assert old[cell.split("!")[1]].fill.fgColor.rgb == "FFFFF6D6"
            old[cell.split("!")[1]] = value
    typed, pasted = tmp_path / "typed.xlsx", tmp_path / "pasted.xlsx"
    fill.write(typed, T, picks)
    fill.write(pasted, T)
    book = openpyxl.load_workbook(pasted)
    for row in old["B8:D206"]:
        for c in row:
            book["Fantasy"][c.coordinate].value = c.value
    book["Fantasy"][OUTSIDE["ScoringPick"]] = OWN
    book.save(pasted)
    folder = fill.calculate(typed, tmp_path, pasted).parent
    got, wanted = (openpyxl.load_workbook(folder / f"{n}.xlsx", data_only=True) for n in ("pasted", "typed"))
    for sheet in ("Fantasy", "Start"):
        cells = {c.coordinate: c.value for row in wanted[sheet].iter_rows() for c in row}
        assert {k: got[sheet][k].value for k in cells} == cells and len(cells) > 100, sheet
    assert got["Fantasy"]["E35"].value == OWN and got["Fantasy"]["E34"].value.endswith("Points that count:") and got["Fantasy"]["I57"].value


def test_no_formula_breaks_when_cells_are_moved(empty):
    """Any cell and any row of three in the yellow columns, also one above or below a block. Then whole blocks: what lies inside
    of them is safe when they are. The block of my players may go to any place under Not available."""
    blocks = [*(f"{c}{row}" for row in range(8, 209) for c in "BCD"), *(f"B{row}:D{row}" for row in range(8, 209)),
              "C8:D9", "B11:D26", "C29:C33", "C36:C52", "B57:B206", *(f"B{row}:D{row + 15}" for row in range(57, 192)), "H53:J53",
              *(OUTSIDE[name] for name in OUTSIDE if name != "DropPick"), "D35", "G53", "G54"]
    moved = [(top, left, bottom, right) for left, top, right, bottom in map(range_boundaries, blocks)]
    assert not broken_by(empty[0], "Fantasy", moved)


@pytest.mark.parametrize("cell, beside", (("Fantasy!$B$12", 16), ("Fantasy!$B$57", 15), ("Fantasy!$B$206", 15)))
def test_a_typed_name_repeats_few_searches(empty, cell, beside):
    """Only the names read out of the same range are looked for again. With all 150 at once, every new name takes seconds."""
    links = Links(empty[0], ["Lists", "Fantasy", "FantasyCalc"])
    keys = {area[:5] for area in links.of(links.names["NameKeys"], "")}
    assert sum(c[0] == "Lists" and bool(keys & links.reads[c]) for c in links.after(cell)) == 3 * beside     # three cells for each name


def test_the_shipped_file_has_the_standard_points_and_nobodys_team(empty):
    ws = empty[0]["Fantasy"]
    with (fill.PIPELINE / "config" / "fantasy_scoring.csv").open(encoding="utf-8") as file:
        points = {r["stat"]: float(r["ESPN_Points"]) for r in csv.DictReader(file)}
    standard = [points[k] for k in STATS]
    assert [ws[f"C{36 + i}"].value for i in range(17)] == standard and [ws[f"C{29 + i}"].value for i in range(5)] == [3, 3, 1, 3, 3]
    assert not any(c.value for row in [*ws["B11:D26"], *ws["B57:D206"], *ws["C8:C8"]] for c in row) and ws["C9"].value == 7
    calculations = empty[0]["FantasyCalc"]
    assert calculations.sheet_state == "hidden" and calculations.sheet_properties.tabColor.rgb == "FFD00000"


def test_there_is_room_for_every_player():
    """The hidden sheet reads a fixed number of rows of FantasyPlayers."""
    busiest = max(len({r["player_id"] for r in T["PlayerSeasons"] if r["season"] == season}) for season in {r["season"] for r in T["PlayerSeasons"]})
    assert max(busiest, len(T["FantasyPlayers"])) * 1.1 < fantasy.POOL
