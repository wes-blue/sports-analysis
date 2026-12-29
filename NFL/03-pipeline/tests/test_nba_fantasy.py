"""``My Fantasy Team``: every cell agrees with ``nba_fantasy_oracle``, which reads the published files and tries out every lineup; and how good
the score is as a forecast."""

from __future__ import annotations

import random
import re
import shutil
import subprocess
import zipfile
from collections import defaultdict
from itertools import combinations

import pytest

import nba_fantasy_oracle as oracle
from nflpipe import tab_names
from nflpipe import nba_tabs, one_screens as screens, one_tables as tables, one_workbook as book
from nflpipe.config import load_config
from nflpipe.export_xlsx import col_letter
from nflpipe.nba_tabs import fantasy
from test_nba_matchup import shown_looks
from test_one_screens import NFL, begun, constant, equal, files, rules, until  # noqa: F401 (files and rules are fixtures)

TAB = tab_names.FANTASY
YEARS = range(2023, 2027)


def without_team(files):
    """Two players whose latest game was for a team that the workbook does not know."""
    at = {n: i for i, n in enumerate(files.names)}
    names, when = ("Bijan Robinson", "Tyler Bass"), lambda v: (v[at["season"]], v[at["week"]])
    latest = {name: max(when(v) for v in files.games if v[at["player"]] == name) for name in names}        # one of them may have missed the newest week
    games = [[*v[:at["team"]], "FA", *v[at["team"] + 1:]] if v[at["player"]] in names and when(v) == latest[v[at["player"]]] else v for v in files.games]
    return files._replace(games=games)


WORLDS = ("today", "week 1", "week 2", "week 8", "week 17", "week 18", "playoffs", "off-season", "no schedule", "no team")


@pytest.fixture(scope="module")
def worlds(files, rules):
    latest = files.about["data_season"]
    make = {"today": lambda: files, "after week 15": lambda: until(files, 2026, 15), "week 16 begun": lambda: begun(files, 2026, 15), "no team": lambda: without_team(files), "playoffs": lambda: until(files, latest - 1, 19), "off-season": lambda: until(files, latest - 1, 22),
            "no schedule": lambda: until(files, latest - 1, 22, coming=False), **{f"week {w}": lambda w=w: until(files, latest if w < 15 else latest - 1, w - 1 if w > 1 else 1) for w in (1, 2, 8, 17, 18)}}
    make["week 1"] = lambda: until(files, latest, 1)
    built: dict[str, tuple] = {}

    def world(name: str):
        if name not in built:
            changed = make[name]()
            built[name] = tables.build(changed, rules), oracle.League(changed)
        return built[name]
    return world


@pytest.fixture(scope="module")
def made(worlds):
    styles = book.Styles()
    present = screens.Screens(book.rw.Strings(), styles, book.Looks(styles), [*book.FRONT_TABS, tab_names.SCORING, tab_names.GLOSSARY, tab_names.CHECKS], worlds("today")[0])
    out = nba_tabs.Tabs(present.shop.strings, styles, present.calc, tabs=[fantasy.TAB])
    out.world, out.kept = "today", {}
    return out


def visit(made, worlds, world: str) -> None:
    """Load a world. The lists of players take long to work out, and stay the same for the next visit."""
    if made.world == world:
        return
    calc, parts = made.calc, ("given", "today", "tables", "refs")
    if made.world:
        made.kept[made.world] = {x: getattr(calc, x) for x in parts}, {k: v for k, v in calc.values.items() if k[0] in (nba_tabs.SHARED, "Lists")}
    if world in made.kept:
        for x, v in made.kept[world][0].items():
            setattr(calc, x, v)
        calc.values = dict(made.kept[world][1])
        calc.hits.clear()
    else:
        calc.refs, calc.values = {}, {}
        made.load(worlds(world)[0])
    made.world = world


def look(made, worlds, world: str, **picks) -> dict[str, dict[str, object]]:
    """The values for a choice, after a comparison of every formula of the tab with the oracle."""
    truth = worlds(world)[1]
    visit(made, worlds, world)
    picks = {f"nbf_{k}": v for k, v in picks.items()}
    values, want = made.values(picks), truth.tab(**picks)
    formulas = {f"{col_letter(c)}{r}" for r, row in made.grids[TAB].cells.items() for c, (v, _) in row.items() if isinstance(v, book.F) and not constant(v.text)}
    wrong = [f"{ref}: {values[TAB].get(ref)!r}, expected {want.get(ref)!r}" for ref in sorted(formulas | set(want)) if not equal(values[TAB].get(ref), want.get(ref))]
    assert not wrong, f"{world}, {picks}: {len(wrong)} cells\n" + "\n".join(wrong[:15])
    return values


def roster(truth, seed: int) -> dict[str, object]:
    """An invented team, chance alone: full or not, with injured players, other slots, taken players, a drop and filters."""
    draw = random.Random(seed)
    good = sorted((p for p in truth.pool if p["score"]), key=lambda p: -p["score"])[:330]
    names = [p["label"] for p in draw.sample(good if seed % 4 else truth.pool, draw.choice((5, 12, 16, 18)))]
    out: dict[str, object] = {f"my{i + 1}": n for i, n in enumerate(names)}
    out |= {f"out{i}": "x" for i in draw.sample(range(1, len(names) + 1), draw.randint(0, 2))}
    out |= {f"gone{i + 1}": p["label"] for i, p in enumerate(draw.sample(good, draw.choice((0, 40, 200))))}
    if draw.random() < 0.6:
        out["drop"] = draw.choice(names)
    if draw.random() < 0.5:
        out |= {f"slot_{k}": draw.randint(0, 3) for k in draw.sample(list(oracle.SLOTS), 4)}
    out |= {"weeks": draw.choice((1, 4, 4, 7, 10)), "pos": draw.choice(("All", "All", "RB", "D/ST", "QB")), "long": draw.choice(("No", "Yes")), "most": draw.choice((None, None, 15))}
    return out


# ---------------------------------------------------------------- 1. every number
@pytest.mark.parametrize("seed", range(20))
def test_twenty_invented_teams_today(made, worlds, seed):
    look(made, worlds, "today", **roster(worlds("today")[1], seed))


@pytest.mark.parametrize("world", WORLDS[1:])
def test_other_times_of_the_year(made, worlds, world):
    look(made, worlds, world)
    for seed in range(100, 103):
        look(made, worlds, world, **roster(worlds(world)[1], seed))


def test_every_way_to_fill_the_yellow_cells(made, worlds):
    truth = worlds("today")[1]
    see = lambda **picks: look(made, worlds, "today", **picks)[TAB]
    empty = see()
    assert empty["B5"] == "Start here: pick your first player in cell B11." and empty["G4"] == "" and empty["G13"] == ""
    one = lambda code, n: {f"my{i + 1}": p["label"] for i, p in enumerate([p for p in truth.pool if p["position"] == code and p["score"] and p["score"] > 0][:n])}
    for code in oracle.CODES:                            # a team of one position only
        see(**one(code, 18))
    odd = see(my1="Nobody At All", my2="*", my3="Josh Allen", my4="josh  allen", my5="  JOSH\xa0ALLEN ", my6="?osh Allen", my7=12, out8="x", my9="George Kittle", out9="x", gone1="Josh Allen", gone2="~", drop="Drake Maye")
    assert [odd[f"E{r}"] for r in range(11, 20)] == ["◄ name not found", "◄ name not found", "BUF Bills", "◄ typed twice", "◄ typed twice", "◄ name not found", "◄ name not found", "◄ name missing", "injured: left out"]
    assert odd["O58"].startswith("That player is not on your team") and (odd["E46"], odd["E47"]) == ("◄ also on your team", "◄ name not found")
    old = next(p["label"] for p in truth.players if p["season"] == 2020)
    assert see(my1=old)["E11"] == "◄ last game 2020: left out"
    team = roster(truth, 3)
    for more in ({"first": 17}, {"first": 18}, {"first": 3}, {"first": "x"}, {"first": 17.5}, {"weeks": 1}, {"weeks": None}, {"weeks": 0}, {"weeks": 2.5}, {"weeks": 99}, {"weeks": "x"}, {"most": "x"}, {"most": 0}):
        see(**{**team, **more})
    for slots in ({k: 0 for k in oracle.SLOTS}, {"FLEX": 0}, {"FLEX": 4}, {"RB": 0, "WR": 0, "TE": 0, "FLEX": 3}, {"QB": 2, "TE": 0}, {"RB": -1, "WR": 2.7, "K": None, "DST": "x"}):
        see(**{**team, "drop": None, **{f"slot_{k}": v for k, v in slots.items()}})


def test_the_messages_of_the_season(made, worlds):
    line = lambda world, **picks: look(made, worlds, world, my1="Josh Allen", **picks)[TAB]["B5"]
    assert line("after week 15") == "The regular season ends after week 18: 3 weeks are left."
    assert line("after week 15", weeks=3) == "" and line("week 8") == "" and line("week 18") == "The regular season ends after week 18: 1 week is left."
    for world in ("playoffs", "no schedule"):
        assert line(world) == "The regular season of 2025 is over. This tab works again when the next schedule is out."
    assert line("off-season") == "Season 2026 has not begun. The scores are from 2025."
    assert look(made, worlds, "no team", my1="Bijan Robinson")[TAB]["E11"] == "◄ on no NFL team"
    visit(made, worlds, "today")
    made.calc.given = {"Rules_State": 3, "Rules_Line1": "Not applied yet", "Rules_Line2": "Click Data > Refresh All"}
    made.world = None
    assert made.values()[TAB]["B5"] == "Not applied yet. Click Data > Refresh All"


def test_without_data(monkeypatch):
    monkeypatch.setattr(nba_tabs, "registered", lambda: [fantasy.TAB])
    parts = book.build_parts(load_config(NFL / "02-config"), None)
    number = re.search(rf'<sheet name="{TAB}" sheetId="(\d+)"', parts["xl/workbook.xml"])[1]
    sheet = parts[f"xl/worksheets/sheet{number}.xml"]
    assert re.search(r'<c r="B5"[^>]*><f>.*?</f><v>No data yet\. Click Data &gt; Refresh All\.</v>', sheet) and not re.search(r' t="e"', sheet)


# ---------------------------------------------------------------- 2. the best lineup
def test_the_oracle_against_every_set_of_players():
    """Its best total is that of the best set of players that fits, among all sets."""
    draw = random.Random(5)
    for _ in range(400):
        slots = {k: draw.randint(0, 2) for k in (*oracle.CODES, "FLEX")}
        players = [(draw.randint(1, 40), draw.choice(oracle.CODES[:5])) for _ in range(draw.randint(1, 9))]
        best = 0
        for n in range(len(players) + 1):
            for chosen in combinations(players, n):
                count = {c: sum(p == c for _, p in chosen) for c in oracle.CODES}
                over = sum(max(0, count[c] - slots[c]) for c in ("RB", "WR", "TE"))
                if over <= slots["FLEX"] and all(count[c] <= slots[c] for c in ("QB", "DST", "K")):
                    best = max(best, sum(v for v, _ in chosen))
        assert oracle.best_total(players, slots) == best


def test_a_player_who_fills_a_week_off_comes_first(made, worlds):
    """Week 8: the bye weeks of my only quarterback are worth more than a better quarterback without them."""
    truth = worlds("week 8")[1]
    off = lambda p: [w for w in range(truth.next, truth.next + 4) if (p["team"], w) not in truth.calendar]
    quarterbacks = sorted((p for p in truth.pool if p["position"] == "QB" and p["score"] and p["missed"] < 3 and p["team"] in oracle.NAMES), key=lambda p: -p["score"])
    mine = next(p for p in quarterbacks if off(p))
    seen = look(made, worlds, "week 8", my1=mine["label"], pos="QB")[TAB]
    assert "BYE" in [seen[f"{c}13"] for c in "OPQR"] and seen["M62"] == 1 and any(seen[f"{c}62"].startswith("+ ") for c in "OPQR")


def test_at_most_three_defenses_and_kickers(made, worlds):
    """Without a team every D/ST adds more than any other player. Picking the position shows them all."""
    for world in ("today", "week 8"):
        kinds = lambda **picks: [v.split(",")[0] for r in range(62, 77) if (v := look(made, worlds, world, my1="Josh Allen", **picks)[TAB][f"H{r}"])]
        every = kinds()
        assert len(every) == 15 and every.count("D/ST") == 3 and every.count("K") <= 3
        assert kinds(pos="D/ST") == ["D/ST"] * 15 and kinds(pos="K") == ["K"] * 15
        only = kinds(**{f"slot_{k}": 0 for k in ("QB", "RB", "WR", "TE", "FLEX")})             # nobody else can add points
        assert sorted(only) == ["D/ST"] * 3 + ["K"] * 3
    assert look(made, worlds, "today", my1="Josh Allen")[TAB]["O59"].startswith("At most 3 D/STs and 3 kickers: pick a position to see all.")


def test_who_has_already_played_is_not_the_cheapest(made, worlds):
    """Week 16: the starter of the Thursday game costs nothing any more, and comes last all the same."""
    truth = worlds("week 16 begun")[1]
    played = [p for p in truth.pool if p["score"] and p["score"] > 5 and truth.game(p, truth.next)[1] == 2]
    others = [p for p in truth.pool if p["score"] and p["score"] > 5 and truth.game(p, truth.next)[1] == 1]
    first = {c: next(p["label"] for p in played if p["position"] == c) for c in ("K", "WR")}
    rest = {c: next(p["label"] for p in others if p["position"] == c) for c in ("QB", "RB")}
    seen = look(made, worlds, "week 16 begun", my1=first["K"], my2=rest["QB"], my3=first["WR"], my4=rest["RB"], weeks=1)[TAB]
    assert {seen["G36"], seen["G37"]} == set(rest.values()) and seen["I4"] == seen["G36"] and seen["I5"].startswith("costs ") and seen["H36"] > 0
    assert {seen["G38"], seen["G39"]} == set(first.values()) and seen["H38"] == seen["H39"] == 0 and all(seen[f"O{r}"].startswith("Already played") == (r > 37) for r in range(36, 40))
    alone = look(made, worlds, "week 16 begun", my1=first["K"], weeks=1)[TAB]
    assert alone["I4"] == "" and alone["I5"] == "all have already played"
    later = look(made, worlds, "week 16 begun", my1=first["K"], first=truth.next + 1)[TAB]
    assert later["I4"] == first["K"] and not later["O36"].startswith("Already")


# ---------------------------------------------------------------- 3. the score as a forecast
def test_the_score_is_a_better_forecast_than_the_season_average(files):
    """Before every regular-season game of 2023 to 2026: what the score and the plain season average (last season's, if there is none yet)
    said about it. Only games that came before count. Players with 5 points a game or more in one of the two."""
    at = {n: i for i, n in enumerate(files.names)}
    games = defaultdict(list)
    for v in files.games:
        if v[at["season_type"]] == "REG":
            games[v[at["player_id"]]].append((v[at["season"]], v[at["week"]], v[at["published_points"]], v[at["position"]].replace("FB", "RB")))
    mean = lambda x: sum(x) / len(x)
    miss: dict[object, list[tuple[float, float]]] = defaultdict(list)
    for own in games.values():
        own.sort()
        by = defaultdict(list)
        for season, week, points, position in own:
            now, before = by[season], by[season - 1]
            if season in YEARS and (now or before):
                plain = mean(now or before)
                k = fantasy.OLD_GAMES if before else 0
                score = (1 - fantasy.WEIGHT) * (sum(now) + (k * mean(before) if before else 0)) / (len(now) + k) + fantasy.WEIGHT * mean(now[-fantasy.NEWEST:]) if now else plain
                if max(plain, score) >= 5:
                    for group in (position, season, "early" if week <= 6 else "late" if week >= 10 else "middle"):
                        miss[group].append((score - points, plain - points))
            now.append(points)
    size = lambda group, i: mean([abs(x[i]) for x in miss[group]])
    square = lambda group, i: mean([x[i] ** 2 for x in miss[group]]) ** 0.5
    for group, cases in miss.items():
        print(f"{group}: {len(cases)} games, misses by {size(group, 0):.2f}, season average by {size(group, 1):.2f} ({size(group, 0) / size(group, 1) - 1:+.1%}); "
              f"root mean square {square(group, 0):.2f} and {square(group, 1):.2f} ({square(group, 0) / square(group, 1) - 1:+.1%})")
        assert size(group, 0) < size(group, 1) and square(group, 0) < square(group, 1), group
    share = [len(miss[g]) * (size(g, 1) - size(g, 0)) for g in ("early", "middle", "late")]
    assert share[0] > 0.6 * sum(share), "most of the gain comes before week 7"
    # What the tab says about it
    typical = {c: size(c, 0) for c in oracle.CODES}
    note = " ".join(v for row in _notes(files) for v in row if isinstance(v, str) and v.startswith(("With the league rules", "That is only")))
    assert [int(x) for x in re.findall(r"\d+(?= (?:for a|points on))", note)] == [round(typical[c]) for c in ("QB", "TE", "K", "DST")] and round(typical["RB"]) == round(typical["WR"]) == 7
    gains = [1 - size(c, 0) / size(c, 1) for c in oracle.CODES]
    assert f"{min(gains):.0%} to {max(gains):.0%}" in note


def _notes(files):
    styles = book.Styles()
    shop = nba_tabs.shared.Shop(book.rw.Strings(), styles, {})
    page = nba_tabs.Page(shop, fantasy.TAB)
    fantasy._notes(page)
    return [[v for v, _ in row.values()] for row in page.grid.cells.values()]


# ---------------------------------------------------------------- 4. the tab itself
def test_nobody_is_on_the_team_that_ships(made):
    boxes = {n: made.grids[TAB].cells for n in made.shop.boxes if n.startswith("nbf_")}
    shipped = {}
    for name in boxes:
        letters, r = re.fullmatch(r"([A-Z]+)(\d+)", made.shop.boxes[name][1]).groups()
        value = made.grids[TAB].cells[int(r)][book._col(letters)][0]
        if value is not None:
            shipped[name[4:]] = value
    assert shipped == {**{f"slot_{k}": n for k, n in oracle.SLOTS.items()}, "weeks": 4, "pos": "All", "long": "No"}
    assert len(boxes) == 2 * oracle.MINE + oracle.TAKEN + len(oracle.SLOTS) + 6


def test_there_is_room(made, worlds):
    for world in WORLDS:
        data, truth = worlds(world)
        assert len(truth.pool) <= fantasy.POOL and len(data["Upcoming"]) <= fantasy.COMING and truth.last <= fantasy.WEEKS
    assert {n for n in made.shop.names if n.startswith("nbf_")} and len(made.shop.names) < 80


def test_no_meaning_by_color_alone(made, worlds):
    page, st = made.pages[TAB], made.shop.st
    for world, picks in (("today", roster(worlds("today")[1], 7)), ("week 2", roster(worlds("week 2")[1], 101))):
        values = look(made, worlds, world, **picks)
        calc = values[TAB + " calc"]
        names = {calc[f"A{r}"]: calc[f"C{r}"] for r in range(3, 60) if calc.get(f"A{r}")} | {n: values[TAB].get(made.shop.boxes[n][1]) or '""' for n in ("nbf_most", "nbf_drop")}
        names["nbf_dropped"] = '"' + str(names["nbf_dropped"]) + '"'
        found = shown_looks(page, {**values, "names": names})
        sheet = values[TAB]
        looks = lambda ref: "".join(st.extra_dxfs[d - len(book.DXFS)] for d in found.get(ref, [])[:1])
        green, red = (nba_tabs.shared.argb(x[0]) for x in (nba_tabs.shared.GOOD, nba_tabs.shared.BAD))
        for r in range(13, 77):
            for c in "OPQRSTUVWX":
                v = sheet.get(f"{c}{r}")
                if isinstance(v, str) and (r < 31 or r > 61):
                    assert (green in looks(f"{c}{r}")) == (v.startswith("P ") if r < 31 else v.startswith("+ ")), (r, c, v)
                    assert (red in looks(f"{c}{r}")) == (v.startswith("S ") and r < 31), (r, c, v)
        for r in range(36, 54):
            five, season, n = (sheet.get(f"{c}{r}") for c in "KJY")
            if isinstance(five, float) and isinstance(season, float):
                assert ("<i/>" in looks(f"K{r}")) == (n < 5)
                if n >= 5:
                    assert ("▲" in looks(f"K{r}")) == (five >= 1.1 * season > 0) and ("▼" in looks(f"K{r}")) == (five <= 0.9 * season)


# ---------------------------------------------------------------- 5. through LibreOffice
def cases_for_libreoffice(truth, world: str) -> list[dict[str, object]]:
    """Choices for one world; ``.work`` scripts use them too."""
    if world != "today":
        return [roster(truth, 200 + n) for n in range(4)]
    every = {f"my{i + 1}": p["label"] for i, p in enumerate([p for p in truth.pool if p["position"] == "RB" and p["score"]][:18])}
    return [{}, every, {"my1": "Nobody At All", "my2": "Josh Allen", "my3": "josh allen", "out4": "x"}, *(roster(truth, n) for n in range(20))]


def test_libreoffice_gives_the_same_values(files, worlds, tmp_path):
    """One file with an invented team, worked out again by LibreOffice."""
    if not shutil.which("soffice"):
        pytest.skip("LibreOffice is not installed")
    truth = worlds("today")[1]
    picks = {f"nbf_{k}": v for k, v in roster(truth, 7).items()}
    write_file(tmp_path / "team.xlsx", files, picks)
    subprocess.run(["soffice", f"-env:UserInstallation=file://{tmp_path}/profile", "--headless", "--convert-to", "ods", "--outdir", str(tmp_path), str(tmp_path / "team.xlsx")], check=True, capture_output=True, timeout=170)
    content = zipfile.ZipFile(tmp_path / "team.ods").read("content.xml").decode()
    sheet = re.search(rf'<table:table table:name="{TAB}".*?</table:table>', content, re.S)[0]
    assert "Err:" not in sheet and "#N/A" not in sheet and "#VALUE!" not in sheet
    want = truth.tab(**picks)
    for ref in ("G4", "I4", "O4", "G13", "O36", "G62"):
        assert str(want[ref]).replace("'", "&apos;") in sheet, ref


def write_file(path, files, picks: dict[str, object], tabs=None) -> None:
    """The workbook with other entries in the yellow cells."""
    keep, build = nba_tabs.registered, nba_tabs.build
    nba_tabs.registered = lambda: tabs or [fantasy.TAB]
    nba_tabs.build = lambda strings, st, present, *_: build(strings, st, present, picks)
    try:
        book.rw.write_package(path, book.build_parts(load_config(NFL / "02-config"), files))
    finally:
        nba_tabs.registered, nba_tabs.build = keep, build
