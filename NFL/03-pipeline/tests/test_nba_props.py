"""``Props 12 Players``: every number, text and mark against ``nba_props_oracle``, which does not use the formulas, in the calculator of the
package and in LibreOffice."""

from __future__ import annotations

import random
import re
import shutil
import subprocess
import time
from datetime import date
from fractions import Fraction

import pytest

from nba_props_oracle import CHANCES, COLUMN, ENOUGH, FEW, OF, Truth
from nflpipe import tab_names
from nflpipe import nba_tabs, one_screens as screens, one_tables as tables, one_workbook as book
from nflpipe.config import load_config
from nflpipe.export_xlsx import col_letter
from nflpipe.nba_tabs import props, shared
from screens_oracle import NAMES
from test_nba_matchup import shown_looks
from test_one_screens import NFL, constant, equal, files, odd_games, rules, until  # noqa: F401 (files and rules are fixtures)

TAB = props.TAB.name
KINDS = ("player", "stat", "number", "opponent", "place")
full = lambda code: f"{code} {NAMES[code]}"


@pytest.fixture(scope="module")
def worlds(files, rules):
    latest = files.about["data_season"]
    make = {"today": lambda: files, "odd games": lambda: odd_games(files), "week 1": lambda: until(files, latest, 1), "week 3": lambda: until(files, latest, 3), "week 7": lambda: until(files, latest, 7),
            "playoffs": lambda: until(files, latest - 1, 19), "before week 1": lambda: until(files, latest - 1, 22), "no coming games": lambda: until(files, latest - 1, 22, coming=False)}
    built: dict[str, tuple] = {}

    def world(name: str):
        if name not in built:
            changed = make[name]()
            data = tables.build(changed, rules)
            built[name] = data, Truth(data, tables.COLUMNS, date.fromisoformat(data["About"][0][3][:10])), changed
        return built[name]
    return world


@pytest.fixture(scope="module")
def present(worlds):
    styles = book.Styles()
    return screens.Screens(book.rw.Strings(), styles, book.Looks(styles), [*book.FRONT_TABS, tab_names.SCORING, tab_names.GLOSSARY, tab_names.CHECKS], worlds("today")[0])


@pytest.fixture(scope="module")
def made(present):
    out = nba_tabs.Tabs(present.shop.strings, book.Styles(), present.calc, tabs=[props.TAB])
    out.world = "today"
    return out


# ---------------------------------------------------------------- lists
def any_row(truth: Truth, draw: random.Random) -> tuple:
    """A row as an owner may type it: mostly players of today, mostly a statistic that fits, a number that he may have reached exactly."""
    active = [n for n, g in truth.players.items() if g[0]["season"] >= truth.base]
    name = draw.choice(active if draw.random() < 0.85 else list(truth.players))
    games = truth.players[name]
    stat = draw.choice(OF[games[0]["position"]] if draw.random() < 0.92 else list(COLUMN))
    seen = max(0, sum(draw.choice(games[:20])[c] for c in COLUMN[stat]))
    number = draw.choice([seen, seen, seen + 0.5, round(seen * 0.8, 1), 0])
    opponent = draw.choice([None, None, None, full(draw.choice(games)["opponent"]), full(draw.choice(list(NAMES)))])
    return name, stat, number, opponent, draw.choice([None, None, None, "Home", "Away"])


def full_list(truth: Truth, seed: int, size: int = 12) -> list[tuple]:
    draw = random.Random(seed)
    return [any_row(truth, draw) for _ in range(size)]


def special(truth: Truth) -> dict[str, list[tuple]]:
    """Traded players, rookies, players who are out or gone, D/STs and kickers, two players with one name."""
    now = lambda g: [x for x in g if x["season"] == truth.season]
    row = lambda name, **more: (name, OF[truth.players[name][0]["position"]][0], round(sum(g[COLUMN[OF[g["position"]][0]][0]] for g in truth.players[name][:9]) / min(9, len(truth.players[name]))), more.get("opponent"), more.get("place"))
    pick = lambda test, n=6: sorted((name for name, g in truth.players.items() if test(g)), key=lambda name: (-len(now(truth.players[name])), name))[:n]
    traded = pick(lambda g: len({x["team"] for x in now(g)}) > 1)
    moved = pick(lambda g: len(now(g)) > 5 and len({x["team"] for x in g}) > 2)
    rookies = pick(lambda g: g[-1]["season"] == truth.season)
    few = pick(lambda g: 0 < len(g) < FEW)
    gone = pick(lambda g: g[0]["season"] < truth.base and len(g) > 30)
    out = [n for n in truth.players if truth.line(n)["missed"] >= 3 and len(truth.players[n]) > 20][:6]
    twins = pick(lambda g: False) + [n for n in truth.players if n.endswith(")")][:4]
    unit = pick(lambda g: g[0]["position"] == "DST", 3)
    kicker = pick(lambda g: g[0]["position"] == "K", 3)
    assert traded and moved and gone and len(twins) >= 2
    old = lambda n: full(next(g["opponent"] for g in truth.players[n] if g["team"] != truth.players[n][0]["team"] and g["opponent"] != truth.players[n][0]["team"]))
    left = lambda n: full(next(g["team"] for g in truth.players[n] if g["team"] != truth.players[n][0]["team"]))
    return {"traded": [*(row(n) for n in traded[:4]), *(row(n, opponent=left(n)) for n in traded[:4]), *(row(n, opponent=old(n)) for n in moved[:4])],
            "rookies and few games": [*(row(n) for n in rookies), *(row(n) for n in few)], "out, gone, twins": [*(row(n) for n in out), *(row(n, opponent=full("KC")) for n in gone[:3]), *(row(n) for n in twins[:3])],
            "units": [*(row(n) for n in unit), *(row(n) for n in kicker), *(row(n, opponent=full("DAL"), place="Home") for n in unit)]}


MISTAKES = [("Nobody Atall", "Passing yards", 20), ("Josh Allen", "Passing yards", "224.5"), ("Josh Allen", "Passing yards"), ("Josh Allen", "Dunks", 3), ("Josh Allen", "Passing yards", 220, "XYZ"),
            ("Josh Allen", "Passing yards", 220, None, "Up"), (None, "Passing yards"), ("Josh Allen", "Rushing yards", -4), ("Josh Allen", None, 20), ("Josh Allen", "Passing yards", 220, "BUF Bills"),
            ("Ja'Marr Chase", "Passing yards", 20), ("*", "Catches", 5)]
SIGNS = [("josh allen", "PASSING YARDS", 0, "kc chiefs", "home"), ("?*", "Catches", 1), ("Josh Allen", "*", 1), ("Josh Allen", "Passing yards", 220, "*"), ("Josh Allen", "Passing yards", 220, None, "*"), ("~", "~", 1, "~", "~"),
         (7, 7, 7, 7, 7), ("Josh Allen (QB)", "Passing yards", 220), (None, None, None, None, "Home"), (None, None, None, "KC Chiefs"), (None, None, 5), ("Buf D/ST", "Fantasy points", 7.5)]


def picks_of(listed: list[tuple], card=1) -> dict[str, object]:
    out = {f"nbp_{kind}{n}": None for n in range(1, 13) for kind in KINDS} | {"nbp_row": card}
    return out | {f"nbp_{kind}{n}": v for n, row in enumerate(listed, 1) for kind, v in zip(KINDS, row)}


def wrong_cells(got: dict, want: dict, formulas: set[str]) -> list[str]:
    return [f"{ref}: {got.get(ref)!r}, expected {want.get(ref)!r}" for ref in sorted(formulas | set(want)) if not equal(got.get(ref), want.get(ref))]


def formulas_of(made) -> set[str]:
    return {f"{col_letter(c)}{r}" for r, row in made.grids[TAB].cells.items() for c, (v, _) in row.items() if isinstance(v, book.F) and not constant(v.text)}


def look(made, worlds, world: str, listed: list[tuple], card=1) -> dict[str, dict[str, object]]:
    data, truth, _ = worlds(world)
    if made.world != world:
        made.load(data)
        made.world = world
    values = made.values(picks_of(listed, card))
    wrong = wrong_cells(values[TAB], truth.tab(listed, card, props.EXAMPLES), formulas_of(made))
    assert not wrong, f"{world}, row {card} of {listed}: {len(wrong)} cells\n" + "\n".join(wrong[:15])
    chart = made.pages[TAB].charts[0][2]
    cells = lambda ref: [values[f"{TAB} calc"][f"{re.search(r'!.([A-Z]+)', ref)[1]}{r}"] for r in range(3, 13)]
    row = listed[card - 1] if isinstance(card, int) and 1 <= card <= len(listed) else ()
    want = truth.chart(truth.line(*row))
    error = lambda v: None if isinstance(v, screens.ExcelError) else v
    got = list(zip(cells(chart.series[0].labels), cells(chart.series[0].values), cells(chart.series[1].values), map(error, cells(chart.series[2].values))))
    assert all(equal(a, b) for x, y in zip(got, want, strict=True) for a, b in zip(x, y)), (row, got, want)
    return values


# ---------------------------------------------------------------- 1. every number
@pytest.mark.parametrize("block", range(4))
def test_forty_full_lists(made, worlds, block):
    for seed in range(10 * block, 10 * block + 10):
        look(made, worlds, "today", full_list(worlds("today")[1], seed), seed % 12 + 1)


@pytest.mark.parametrize("world", ["odd games", "week 1", "week 3", "week 7", "playoffs", "before week 1", "no coming games"])
def test_other_times_of_the_year(made, worlds, world):
    truth = worlds(world)[1]
    seen = set()
    for seed in range(200, 205):
        values = look(made, worlds, world, full_list(truth, seed), seed % 12 + 1)[TAB]
        seen |= {values[f"H{r}"].split()[0] for r in range(6, 18)}
    assert ("Until week 5 is in the data" in values["B19"]) == (world in ("week 1", "week 3"))
    if world == "no coming games":
        assert not seen & {"Sun", "Thu", "Mon", "Sat"} and "No" in seen


def test_players_in_every_situation(made, worlds):
    truth = worlds("today")[1]
    for name, listed in special(truth).items():
        for card in range(1, len(listed) + 1):
            values = look(made, worlds, "today", listed, card)
        assert any(values[TAB][f"O{r}"] for r in range(6, 18)), name
        if name == "traded":
            assert look(made, worlds, "today", listed, 9)[TAB]["P36"].startswith("With another team than ")
        if name == "out, gone, twins":
            words = [values[TAB][f"H{r}"] for r in range(6, 18)]
            assert any(", missed " in w for w in words) and any(w.startswith("Not played since ") for w in words)


def test_a_neutral_site(made, worlds):
    truth = worlds("odd games")[1]
    game = next(u for u in truth.coming if u["neutral"] == 1)
    names = [n for n, g in truth.players.items() if g[0]["team"] in (game["away"], game["home"]) and g[0]["season"] == truth.season and g[0]["position"] in ("QB", "WR") and truth.line(n)["missed"] < 3][:10]
    assert len(names) == 10                              # players who play: a longer absence adds "missed 5" to the text of H6
    listed = [(n, "Rushing yards", 4) for n in names]
    values = look(made, worlds, "odd games", listed, 2)[TAB]
    assert " neutral, " in values["H6"] and values["Z6"] == "Neutral" and values["B31"].startswith("► ") and "at a neutral site against" in values["E23"]
    assert look(made, worlds, "odd games", [(*row, None, "Home") for row in listed], 1)[TAB]["H6"].endswith("your pick")


def test_teams_that_meet_twice(made, worlds):
    """With Home or Away the tab finds the meeting there, not only the first one."""
    truth = worlds("week 3")[1]
    pairs = [(u["away"], u["home"]) for u in truth.coming]
    a, b = next((a, h) for a, h in pairs if (h, a) in pairs[pairs.index((a, h)):])
    name = next(n for n, g in truth.players.items() if g[0]["team"] == a and g[0]["season"] == truth.season and g[0]["position"] == "RB")
    values = look(made, worlds, "week 3", [(name, "Rushing yards", 40, full(b)), (name, "Rushing yards", 40, full(b), "Away"), (name, "Rushing yards", 40, full(b), "Home")], 3)[TAB]
    first, away, home = (values[f"H{r}"] for r in (6, 7, 8))
    assert first == away and f" at {b}" in away and f" vs {b}" in home and "your pick" not in home and home.split(" vs")[0] != away.split(" at")[0]


# ---------------------------------------------------------------- 2. empty, wrong, and before the first refresh
def test_empty_lists_and_mistakes(made, worlds):
    empty = look(made, worlds, "today", [])[TAB]
    assert empty["H6"] == "◄ Start with a player" and all(empty[f"H{r}"] == "" for r in range(7, 18)) and empty["B2"] == "" and "examples" not in empty["B3"]
    for card in range(1, 13):
        look(made, worlds, "today", MISTAKES, card)
        look(made, worlds, "today", SIGNS, card)
    words = [look(made, worlds, "today", MISTAKES)[TAB][f"H{r}"] for r in range(6, 18)]
    assert words == ["Name not in the list.", "Type the number again.", "Type a number.", "Pick a statistic.", "Team not in the list.", "Pick Home or Away.", "Pick a player.", "Type the number again.",
                     "Pick a statistic.", "Same team as the player.", "Not a statistic for a wide receiver.", "Name not in the list."]
    values = look(made, worlds, "today", MISTAKES)[TAB]
    assert all(values[f"{c}{r}"] in ("", None) for r in range(6, 18) for c in "JKLMNOPQRSTU"), "a row with a mistake shows no figures"
    old = look(made, worlds, "today", [("Tom Brady", "Passing yards", 200, "KC Chiefs")])[TAB]
    assert old["H6"] == "Not played since 2022." and old["Q6"] > 0 and old["R6"] > 0, "a player who has stopped keeps his figures"
    chase = look(made, worlds, "today", MISTAKES, 11)[TAB]
    assert all(chase[f"{c}16"] == "" for c in "JKLMPRT") and chase["E25"] == "", "a statistic that does not fit gives no zero"
    for card in (None, 0, 13, "x", "*", 1.5):
        assert look(made, worlds, "today", props.EXAMPLES, card)[TAB]["E23"] == "Pick a row from 1 to 12."


def test_the_examples(made, worlds):
    given = made.values()[TAB]
    truth = worlds("today")[1]
    made.load(worlds("today")[0])
    made.world = "today"
    assert not wrong_cells(made.values()[TAB], truth.tab(props.EXAMPLES, 1, props.EXAMPLES), formulas_of(made)) and given["B3"].startswith("Rows 1 to 3 came with the workbook as examples")
    lines = [truth.line(*row) for row in props.EXAMPLES]
    assert [w["position"] for w in lines] == ["QB", "RB", "WR"] and not any(w["wrong"] for w in lines) and all(len(truth.sets(w)["now"]) >= ENOUGH for w in lines)


def test_the_date_and_no_data(made, worlds):
    data, truth, _ = worlds("today")
    later = date.fromordinal(max(u["gameday"] for u in truth.coming).toordinal() + 1)
    made.load(data, today=later)
    made.world = None
    assert made.values()[TAB]["B2"] == Truth(data, tables.COLUMNS, later).tab(props.EXAMPLES)["B2"] == "The date of a game in the list has passed. The result is not in this copy."
    made.load(data, rules={"Rules_State": 3, "Rules_Line1": "Not applied yet", "Rules_Line2": "Click Data > Refresh All"})
    assert made.values()[TAB]["B2"] == "Not applied yet. Click Data > Refresh All"
    nothing = {t: [] for t in data}
    made.load(nothing)
    values = made.values()[TAB]
    assert not wrong_cells(values, Truth(nothing, tables.COLUMNS, later).tab(props.EXAMPLES, 1, props.EXAMPLES), formulas_of(made))


def test_equal_teams_have_equal_ranks(made, worlds):
    """Sums of two statistics: the rank by the totals, as fractions, against every defense."""
    truth, ties = worlds("today")[1], 0
    for name, stat in (("Jordan Addison", "Rush + rec yards"), ("Jordan Addison", "Rush + rec touchdowns"), ("Josh Allen", "Pass + rush yards"), ("Bijan Robinson", "Rush + rec touchdowns"), ("Travis Kelce", "Rush + rec touchdowns")):
        position = truth.players[name][0]["position"]
        per = {t: Fraction(int(sum(truth.allowed[t, position, c] for c in COLUMN[stat])), len(w)) for t, w in truth.met.items()}
        teams = [t for t in NAMES if t != truth.players[name][0]["team"]]
        for i in range(0, len(teams), 12):
            part = teams[i:i + 12]
            seen = look(made, worlds, "today", [(name, stat, 5, full(t)) for t in part])[TAB]
            for r, t in enumerate(part, 6):
                assert seen[f"U{r}"] == 1 + sum(v > per[t] for v in per.values()), (name, stat, t)
        ties += len(per) - len(set(per.values()))
    assert ties > 5


# ---------------------------------------------------------------- 3. the present tab shows the same
def test_the_same_numbers_as_on_player_props(made, present, worlds):
    truth = worlds("today")[1]
    draw, compared, exact = random.Random(4), 0, 0
    names = [n for n, g in truth.players.items() if g[0]["season"] == truth.season and g[0]["position"] != "DST" and "(" not in n and len(truth.sets(truth.line(n))["now"]) > 3]
    for i, name in enumerate(draw.sample(names, 24)):
        games = truth.players[name]
        position, team = games[0]["position"], games[0]["team"]
        stat = draw.choice([s for s in OF[position] if s in screens.STATS_OF[position]])
        mine = max(0, games[draw.randrange(min(6, len(games)))][COLUMN[stat][0]])
        opponent = full(draw.choice([g["opponent"] for g in games if g["opponent"] != team])) if i % 3 == 0 else None
        old = present.values({(tab_names.PROPS_ONE, "B4"): full(team), (tab_names.PROPS_ONE, "C4"): f"{name} ({position})", (tab_names.PROPS_ONE, "E4"): stat, (tab_names.PROPS_ONE, "G4"): mine,
                              (tab_names.PROPS_ONE, "H4"): opponent or "Next opponent"})[tab_names.PROPS_ONE]
        used = "Is " not in old["B2"].split("\n")[0]     # a line that it finds odd is not counted there
        new = look(made, worlds, "today", [(name, stat, mine, opponent)])[TAB]
        w = truth.line(name, stat, mine, opponent)
        sets = truth.sets(w)
        dash = lambda v: None if v == "–" else v
        # Rows of Props 1 Player: 27 this place, 28 season, 29 home, 30 away, 31 neutral, 32 opponent, 34 last 3, 35 last 5, 36 last 10
        pairs = [(new["J6"], old["G28"]), (new["L6"], old["G35"]), (new["M6"], old["G27"]), (new["R6"], old["H32"]), (new["E25"], old["G28"]), (new["E26"], old["G36"]),
                 (new["E27"], old["G35"]), (new["E28"], old["G34"]), (new["E29"], old["G29"]), (new["E30"], old["G30"]), (new["E31"], old["G31"]), (new["E33"], old["G32"]), (new["T6"], old["D40"]), (new["E41"], old["E40"])]
        for a, b in pairs:
            assert equal(a, dash(b)), (name, stat, mine, opponent, a, b, pairs)
            compared += 1
        if used:                                         # reached = over + exactly on the number
            for cell, ref, games_ in (("O6", "C28", sets["now"]), ("P6", "C35", sets["five"]), ("S6", "D32", sets["met"])):
                count = lambda text: int(re.search(r"(\d+) of", text)[1]) if " of " in str(text) else 0
                on = sum(truth.value(g, w) == mine for g in games_)
                assert count(new[cell]) == count(old[ref]) + on, (name, stat, mine, new[cell], old[ref], on)
                exact += on > 0
                compared += 1
    print(compared, "numbers compared;", exact, "counts with a result exactly on the number")
    assert compared > 350 and exact > 10


# ---------------------------------------------------------------- 4. marks
def test_marks_grey_and_the_row_in_detail(made, worlds):
    page, st = made.pages[TAB], made.shop.st
    looks = lambda dxf: st.extra_dxfs[dxf - len(book.DXFS)]
    good, bad = (shared.argb(x[0]) for x in (shared.GOOD, shared.BAD))
    kinds = set()
    for world, seed in (("today", 1), ("today", 2), ("week 7", 3), ("week 3", 4), ("odd games", 5)):
        truth = worlds(world)[1]
        listed, card = full_list(truth, seed, 11), seed
        values = look(made, worlds, world, listed, card)
        v = values[TAB]
        ranked = len(truth.met)
        w = truth.line(*listed[card - 1])
        names = {"nbp_row": card, "nbp_cnum": '""' if w["number"] is None else w["number"], "nba_ranked": ranked}
        found = shown_looks(page, {**values, "names": names})
        fill = lambda ref: "good" if any(good in looks(d) for d in found.get(ref, [])) else "bad" if any(bad in looks(d) for d in found.get(ref, [])) else None
        grey = lambda ref: any("<i/>" in looks(d) for d in found.get(ref, []))
        first = lambda ref: looks(found[ref][0]) if ref in found else ""

        def arrow(average, number, n):
            if not isinstance(average, (int, float)) or number is None or n < ENOUGH or average == number:
                return None
            return "good" if round(average - 1.1 * number, 9) >= 0 and average > number else "bad" if round(average - 0.9 * number, 9) <= 0 and average < number else None
        for r in range(6, 18):
            w = truth.line(*(listed[r - 6] if r - 6 < len(listed) else ()))
            s = truth.sets(w)
            assert (shared.argb(shared.NAVY) in first(f"B{r}")) == (r - 5 == card) and (shared.argb(shared.WARNING) in first(f"H{r}")) == bool(w["wrong"])
            n = len(s["now"])
            assert fill(f"K{r}") == arrow(v[f"J{r}"], w["number"], n)
            for a in "OS":
                assert fill(f"{a}{r}") == {"▲": "good", "▼": "bad"}.get((v[f"{a}{r}"] or " ")[0])
            assert fill(f"U{r}") == (None if ranked < 32 or not isinstance(v[f"U{r}"], int) else "good" if v[f"U{r}"] <= 5 else "bad" if v[f"U{r}"] >= 28 else None)
            bad_row = bool(w["wrong"]) and not w["wrong"].startswith("Not played since")
            for refs, size, on in (("JKO", n, w["known"]), ("LNP", len(s["five"]), True), ("QRS", len(s["met"]), bool(w["opponent"])), ("M", len(s["place"]), w["where"] is not None)):
                for a in refs:
                    assert grey(f"{a}{r}") == (on and size < FEW and not bad_row), (world, a, r)
            if w["where"]:
                assert f'"{w["where"].lower()}" 0.0' in first(f"M{r}"), "the word and the grey are in one rule"
            kinds |= {fill(f"{a}{r}") for a in "KOSU"}
        number = truth.line(*listed[card - 1])["number"]
        for r in range(25, 39):
            n = v[f"D{r}"]
            if isinstance(n, int):
                share = v[f"H{r}"]
                assert grey(f"E{r}") == (n < FEW) and fill(f"F{r}") == arrow(v[f"E{r}"], number, n)
                assert fill(f"H{r}") == ("good" if share >= 0.6 else "bad" if share <= 0.4 else None) if isinstance(share, (int, float)) else fill(f"H{r}") is None
        for r in range(26, 36):
            assert fill(f"U{r}") == {"yes": "good", "no": "bad"}.get(v[f"U{r}"])
    assert kinds == {"good", "bad", None}


def test_the_yellow_cells_and_their_lists(made):
    page = made.pages[TAB]
    checks = "".join(page.grid.validations)
    assert len(page.grid.validations) == 61 and checks.count("<formula1>nba_players<") == checks.count("<formula1>nbp_stats<") == checks.count("<formula1>t_label<") == checks.count('type="decimal"') == 12
    column = re.search(r"\$([A-Z]+)\$3:\$[A-Z]+\$(\d+)", made.shop.names["nbp_stats"])
    listed = [made.values()[f"{TAB} calc"][f"{column[1]}{r}"] for r in range(3, int(column[2]) + 1)]
    assert listed == list(COLUMN) and {s for p in OF.values() for s in p} == set(listed) and set(CHANCES) == set(OF) == set(props.CODES6)


# ---------------------------------------------------------------- 5. LibreOffice
def _office(tmp_path, port: int, path):
    import uno
    from com.sun.star.beans import PropertyValue
    process = subprocess.Popen(["soffice", f"-env:UserInstallation={(tmp_path / 'profile').as_uri()}", "--headless", "--norestore", f"--accept=socket,host=localhost,port={port};urp;"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
    for _ in range(120):
        try:
            context = resolver.resolve(f"uno:socket,host=localhost,port={port};urp;StarOffice.ComponentContext")
            break
        except Exception:                                # not listening yet
            time.sleep(0.5)
    desktop = context.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", context)
    hidden = PropertyValue()
    hidden.Name, hidden.Value = "Hidden", True
    return process, desktop, desktop.loadComponentFromURL(path.as_uri(), "_blank", 0, (hidden,))


@pytest.mark.parametrize("world, port, seeds", [("today", 2051, range(300, 315)), ("odd games", 2052, range(320, 325)), ("week 3", 2053, range(330, 335)), ("no coming games", 2054, range(340, 343))])
def test_libreoffice_gives_the_same_values(worlds, tmp_path, monkeypatch, made, world, port, seeds):
    """The file itself, with every formula worked out again after each list; and how long one new entry takes."""
    if not shutil.which("soffice"):
        pytest.skip("LibreOffice is not installed")
    pytest.importorskip("uno")
    data, _, changed = worlds(world)
    truth = Truth(data, tables.COLUMNS, date.today())
    monkeypatch.setattr(nba_tabs, "registered", lambda: [props.TAB])
    path = tmp_path / "props.xlsx"
    book.rw.write_package(path, book.build_parts(load_config(NFL / "02-config"), changed))
    lists = [(full_list(truth, seed), seed % 12 + 1) for seed in seeds]
    if world == "today":
        lists += [([], 1), (MISTAKES, 11), (SIGNS, 1), (props.EXAMPLES, 3), *((listed, 1 + i) for i, listed in enumerate(special(truth).values()))]
    process, desktop, document = _office(tmp_path, port, path)
    try:
        document.enableAutomaticCalculation(True)
        start = time.time()
        document.calculateAll()
        everything = time.time() - start
        sheet = document.Sheets.getByName(TAB)
        boxes = {name: ref for name, (_, ref) in made.shop.boxes.items()}
        entries, cells = [], 0
        for listed, card in lists:
            for name, v in picks_of(listed, card).items():
                cell = sheet.getCellRangeByName(boxes[name])
                start = time.time()
                if isinstance(v, (int, float)):
                    cell.Value = v
                else:
                    cell.String = v or ""
                cells_now = sheet.getCellRangeByName("A1:AB43").getDataArray()       # reading makes it work out what changed
                entries.append(time.time() - start)
            got = {f"{col_letter(c + 1)}{r + 1}": v for r, row in enumerate(cells_now) for c, v in enumerate(row)}
            want = truth.tab(listed, card, props.EXAMPLES)
            wrong = wrong_cells(got, want, formulas_of(made))
            assert not wrong, f"{world}, row {card} of {listed}: {len(wrong)} cells\n" + "\n".join(wrong[:15])
            cells += len(formulas_of(made) | set(want))
        for name in (TAB, f"{TAB} calc"):                # NA() is right only where the chart has no point
            used = document.Sheets.getByName(name).createCursor()
            used.gotoEndOfUsedArea(False)
            shown = document.Sheets.getByName(name).getCellRangeByPosition(0, 0, used.RangeAddress.EndColumn, used.RangeAddress.EndRow).getDataArray()
            assert not [v for row in shown for v in row if isinstance(v, str) and v.startswith(("Err:", "#")) and v != "#N/A"]
        entries.sort()
        print(f"\n{world}: {len(lists)} lists, {cells} cells; one entry {entries[len(entries) // 2]:.3f} s in the middle, {entries[-1]:.3f} s at most; everything {everything:.2f} s")
        assert entries[-1] < 1.5
    finally:
        try:
            document.close(True)
            desktop.terminate()
        except Exception:                                # it closes the connection while it answers
            pass
        process.wait(60)
