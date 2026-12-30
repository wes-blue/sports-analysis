"""``Player Milestones``: every cell against ``nba_milestones_oracle``, which does not use the formulas; swaps and own choices; the steps at
their limits; the looks; the file in LibreOffice."""

from __future__ import annotations

import random
import re
import shutil
import time
from collections import Counter
from datetime import date
from fractions import Fraction

import pytest

from nba_milestones_oracle import BACK, BY, GROUPS, MAIN, PLACES, ROWS, Milestones, numbers
from nba_worlds import World, bad, good
from nflpipe import nba_tabs, one_tables as tables, one_workbook as book, palette
from nflpipe.config import load_config
from nflpipe.export_xlsx import col_letter
from nflpipe.nba_tabs import milestones
from screens_oracle import NAMES
from test_nba_props import _office
from test_one_screens import NFL, equal, files, rules, until  # noqa: F401 (files and rules are fixtures)

STEPS = [col_letter(10 + j) for j in range(10)]
LISTED = ("U", "V", "W", "X", "Y", "Z", "AA")
ROW = {(GROUPS[g][0], s): (n, r) for n, (r, g, s) in enumerate(ROWS, 1)}                                    # group, place: number and row


class Games(World):
    """``look`` takes ``swaps={place: name}`` and ``own={row: average}`` in place of 102 boxes."""

    def boxes(self, game=None, by="Last 5 games", vs="Last 5 seasons", swaps={}, own={}) -> dict[str, object]:
        return {"game": game, "by": by, "vs": vs, **{f"swap{s}": swaps.get(s) for s in range(1, 21)}, **{f"own{r}": own.get(r) for r in range(1, len(ROWS) + 1)}}

    def look(self, world: str, **picks) -> dict[str, object]:
        self.all = self.all_values(world, **self.boxes(**picks))
        got, want = self.all[self.tab.name], self.truth[world].tab(**picks)
        wrong = [f"{ref}: {got.get(ref)!r}, expected {want.get(ref)!r}" for ref in sorted(self.formulas | set(want)) if not equal(got.get(ref), want.get(ref))]
        assert not wrong, f"{world}, {picks}: {len(wrong)} cells\n" + "\n".join(wrong[:15])
        return got

    def games(self, world: str) -> list[dict]:
        self.tables(world)
        return self.truth[world].listed()


@pytest.fixture(scope="module")
def nfl(files, rules):  # noqa: F811
    return Games(files, rules, milestones.TAB, Milestones)


def random_picks(truth: Milestones, u: dict, seed: int) -> dict[str, object]:
    """Right and wrong swaps, and own choices, for one game."""
    draw = random.Random(seed)
    swaps, own = {}, {n: draw.choice([*BY, *BY, "Last 4 games"]) for n in range(1, len(ROWS) + 1) if draw.random() < 0.3}
    for s in range(20):
        if draw.random() < 0.5:
            of = lambda side, position: truth.order((u["away"], u["home"])[side], position)
            position = PLACES[s % 10][0]
            others = of(s // 10, position)
            swaps[s + 1] = draw.choice([*others[MAIN[position]:], *others[MAIN[position]:], *others, *of(1 - s // 10, position)[:1], "Nobody At All", "*"])
    return {"by": draw.choice(BY), "vs": draw.choice(list(BACK)), "swaps": swaps, "own": own}


# ---------------------------------------------------------------- 1. every cell
def all_games(nfl, world: str) -> set[str]:
    truth, seen, reasons = nfl.truth.get(world) or (nfl.tables(world), nfl.truth[world])[1], set(), set()
    for i, u in enumerate(truth.listed()):
        nfl.look(world, game=u["game"])
        picks = random_picks(truth, u, i)
        reasons |= set(truth.men((u["away"], u["home"]), picks["swaps"])[2].values())
        nfl.look(world, game=u["game"], **picks)
        seen |= {u["away"], u["home"]}
    assert not seen or reasons == {0, 1, 2}
    return seen


def test_all_teams_today(nfl):
    assert all_games(nfl, "today") <= set(NAMES)
    first, named = nfl.look("today"), nfl.look("today", game=nfl.games("today")[0]["game"])
    assert {ref for ref in nfl.formulas if first[ref] != named[ref]} == {"B7"} and first["B7"] == named["B7"] + "  (the next game)"


def test_all_teams_after_week_15(nfl):
    assert all_games(nfl, "week 15") == set(NAMES)


@pytest.mark.parametrize("world", ["odd games", "week 1", "week 3", "playoffs", "before week 1", "no coming games"])
def test_all_teams_at_other_times(nfl, world):
    seen = all_games(nfl, world)
    assert len(seen) == {"playoffs": len(seen), "no coming games": 0, "odd games": len(seen)}.get(world, 32)
    nfl.look(world, by="Against opponent", own={1: "This season"})


@pytest.mark.parametrize("game", [0, 5, 9])
def test_every_choice_of_the_lists(nfl, game):
    u = nfl.games("week 15")[game]
    for by in (*BY, None, "last 3 GAMES"):
        for vs in (*BACK, None):
            want = {"by": next((x for x in BY if by and x.lower() == by.lower()), "Last 5 games"), "vs": vs or "Last 5 seasons"}
            got = nfl.all_values("week 15", **nfl.boxes(game=u["game"], by=by, vs=vs))[nfl.tab.name]
            truth = nfl.truth["week 15"].tab(game=u["game"], **want)
            assert not [ref for ref in nfl.formulas if not equal(got[ref], truth.get(ref))], (by, vs)


def test_the_main_players_as_in_the_approved_picture(nfl):
    got = nfl.look("week 15", game=next(u["game"] for u in nfl.games("week 15") if (u["away"], u["home"]) == ("SF", "KC")))
    assert (got["B8"], got["I8"]) == ("SF 49ers  (away)", "KC Chiefs  (home)")
    assert [got[f"I{r}"] for r in range(10, 17)] == ["Patrick Mahomes", "Kenneth Walker III", "Emmett Johnson", "Josh Downs", "Rashee Rice", "Xavier Worthy", got["I16"]] and got["I17"] == "Travis Kelce"
    row = lambda g, s: ROW[g, s][1]
    at = lambda r: [got[f"{c}{r}"] for c in STEPS]
    assert got[f"B{row('Passing yards', 0)}"] == "Brock Purdy" and round(got[f"F{row('Passing yards', 0)}"], 1) == 299.2 and "290+  3/5" in at(row("Passing yards", 0))
    r = row("Rushing yards", 1)
    assert got[f"B{r}"] == "Christian McCaffrey" and at(r)[3:5] == ["50+  3/5", "60+  2/5"] and (got[f"AD{r}"], got[f"AE{r}"]) == (5, 4)
    assert [got[f"{c}10"] for c in LISTED] == ["Brock Purdy", "SF", "Passing yards", "290+", "3 of 5", "250+", "4 of 5"]


# ---------------------------------------------------------------- 2. swaps and own choices
def test_swaps(nfl):
    nfl.tables("week 15")
    truth = nfl.truth["week 15"]
    u = next(u for u in truth.listed() if (u["away"], u["home"]) == ("SF", "KC"))
    receivers = truth.order("KC", "WR")
    new, main = receivers[4], receivers[1]
    plain = nfl.look("week 15", game=u["game"])
    assert plain["B4"] == ""
    got = nfl.look("week 15", game=u["game"], swaps={15: new.upper()})
    assert got["B4"] == "" and got["O14"] == "✓ yes"
    for group in ("Receiving yards", "Receptions", "Touchdowns scored"):                    # in every group, and nobody else changes
        r = ROW[group, 14][1]
        assert plain[f"B{r}"] != got[f"B{r}"] == new
    differs = {ref for ref in got if got[ref] != plain[ref] and ref[0] in "BC" and ref != "B4"}
    assert differs == {f"B{ROW[g, 14][1]}" for g in ("Receiving yards", "Receptions", "Touchdowns scored")}
    assert sum(got[f"U{r}"] == new for r in range(10, 92)) == 3
    for swaps, words in (({15: main}, f"Swap for {main} does not count: a main player already, or chosen above."), ({14: new, 15: new}, f"Swap for {new} does not count: a main player already, or chosen above."),
                         ({12: new}, f"Swap for {new} does not count: not a RB of KC who played lately."), ({5: new}, "not a WR of SF who played lately."), ({5: new, 6: "x", 7: "y"}, "2 more do not count."),
                         ({5: new, 12: new}, "One more does not count.")):
        got = nfl.look("week 15", game=u["game"], swaps=swaps)
        assert words in got["B4"]
        if len(swaps) == 1:
            assert all(got[k] == plain[k] for k in nfl.formulas if k[0] in "DEFGU")
    # The game changes, the swap stays in its box: it does not count any more, and the tab says so
    other = next(x for x in truth.listed() if "KC" not in (x["away"], x["home"]))
    assert f"Swap for {new} does not count: not a WR of {other['home']}" in nfl.look("week 15", game=other["game"], swaps={15: new})["B4"]


def test_the_lists_of_the_boxes_have_the_players_of_team_and_position(nfl):
    """The names of the lists are ranges that begin and end where the position does."""
    for world in ("today", "week 3", "odd games"):
        for u in nfl.games(world)[:6]:
            truth = nfl.truth[world]
            values = nfl.all_values(world, **nfl.boxes(game=u["game"]))
            calc = nfl.made.calc
            for side in ("away", "home"):
                for position in MAIN:
                    name = f"nbk_{side}_{position.lower()}"
                    sheet, start, first, end, last = re.fullmatch(r"INDEX\('(.+?)'!([^,]+),(.+?)\):INDEX\('.+?'!([^,]+),(.+?)\)", nfl.made.shop.names[name]).groups()
                    at = lambda ref: int(values[sheet][ref.split("!")[1].replace("$", "")])
                    column, top = re.match(r"\$([A-Z]+)\$(\d+)", start).groups()
                    got = [values[sheet][f"{column}{int(top) + k - 1}"] for k in range(at(first), at(last) + 1)]
                    assert got == (truth.order(u[side], position) or [""]), (world, u["game"], name)
            assert calc is nfl.made.calc


def test_an_own_choice_changes_only_its_row(nfl):
    plain = nfl.look("week 15")
    n, r = ROW["Receiving yards", 5]
    got = nfl.look("week 15", own={n: "This season"})
    assert got["P3"] == "1 row has its own choice" and got[f"AC{r}"] == 1
    assert all(k in ("P3", f"X{9 + n}") or re.fullmatch(r"(?:AC|AD|AE|[J-S])%d|(?:[X-Z]|AA)%d" % (r, 9 + n), k) for k in nfl.formulas if got[k] != plain[k])
    assert nfl.look("week 15", own={n: "This season", 1: "Last 3 games", 2: "Last 9 games"})["P3"] == "2 rows have their own choice"


# ---------------------------------------------------------------- 3. the steps at their limits
def changed(nfl, name: str, column: str, values: list[int], world="week 15"):
    """The same tables with other numbers for one player: his latest games, the newest first."""
    data = {t: list(rows) for t, rows in nfl.tables(world).items()}
    of = tables.COLUMNS["PlayerGames"]
    rows = [i for i, r in enumerate(data["PlayerGames"]) if r[of.index("player_id")] == nfl.truth[world].players[name][0]["player_id"]]
    rows.sort(key=lambda i: (-data["PlayerGames"][i][of.index("season")], -data["PlayerGames"][i][of.index("week")]))
    for i, v in zip(rows, values, strict=False):
        row = list(data["PlayerGames"][i])
        row[of.index(column)] = v
        data["PlayerGames"][i] = row
    nfl.data["changed"], nfl.truth["changed"] = data, Milestones(data, tables.COLUMNS, date.fromisoformat(data["About"][0][3][:10]))
    nfl.loaded = None


@pytest.mark.parametrize("values, green, safer", [
    ([60, 60, 60, 60, 60], "60+  5/5", "same"),                                             # the average exactly on a step
    ([100, 100, 100, 0, 0], "60+  3/5", "same"),                                            # exactly 60%
    ([200, 100, 10, 5, 0], "60+  2/5", "10+  3/5"),                                             # safer far below green
    ([299, 0, 0, 0, 0], "50+  1/5", None), ([59, 60, 60, 60, 60], "50+  5/5", "same"),      # 59.8 is not 60, though it is shown as 59.8
    ([92, 81, 75, 64, 58], "70+  3/5", "60+  4/5"), ([90, 80, 72, 71, 12], "60+  4/5", "10+  5/5"),      # the next step that he reached more often
    ([-3, -2, 0, -5, 1], None, None), ([500, 500, 500, 500, 500], "500+  5/5", "same"), ([500, 500, 0, 0, 0, 0, 0, 0, 0, 0], "200+  2/5", None)])
def test_average_and_share_at_the_limits(nfl, values, green, safer):
    nfl.tables("week 15")
    truth = nfl.truth["week 15"]
    u = truth.listed()[0]
    name = truth.order(u["away"], "WR")[0]
    changed(nfl, name, "receiving_yards", values)
    r = ROW["Receiving yards", 3][1]
    for by in BY:
        got = nfl.look("changed", game=u["game"], by=by)
        shown = [got[f"{c}{r}"] for c in STEPS]
        if by == "Last 5 games":
            assert got[f"B{r}"] == name
            assert (shown[got[f"AD{r}"] - 1] if got[f"AD{r}"] else None) == green
            k = got[f"AE{r}"]
            assert (shown[k - 1] if k else None) == (safer if safer != "same" else None) or k == 0 and safer
            line = next(x for x in range(10, 92) if got[f"U{x}"] == name and got[f"W{x}"] == "Receiving yards")
            assert got[f"Z{line}"] == (safer.split()[0] if safer else "none") and got[f"X{line}"] == (green.split()[0] if green else "none")


def test_a_safer_step_without_a_green_one(nfl):
    """Touchdowns: the average is below 1, and 1+ is still the safer step of a player who scored in 3 of 5 games."""
    nfl.tables("week 15")
    truth = nfl.truth["week 15"]
    u = truth.listed()[0]
    name = truth.order(u["away"], "WR")[0]
    r = ROW["Touchdowns scored", 3][1]
    for values, safer in (([1, 1, 1, 0, 0], "1+"), ([1, 1, 0, 0, 0], "none"), ([2, 2, 0, 0, 0], "none")):
        changed(nfl, name, "rushing_tds", [0] * 5)
        changed(nfl, name, "receiving_tds", values, world="changed")
        got = nfl.look("changed", game=u["game"])
        line = next(x for x in range(10, 92) if got[f"U{x}"] == name and got[f"W{x}"] == "Touchdowns scored")
        assert got[f"B{r}"] == name and (got[f"X{line}"], got[f"Z{line}"]) == ("none", safer) and got[f"AE{r}"] == (safer == "1+")


def test_steps_for_any_numbers():
    """The oracle keeps the rules of the design, for wide and narrow averages."""
    draw = random.Random(3)
    for _ in range(3000):
        values = [draw.randint(-5, draw.choice([9, 60, 400])) for _ in range(draw.randint(1, 20))]
        average = Fraction(sum(values), len(values))
        averages = [average, *(Fraction(draw.randint(0, 3000), 7) for _ in range(draw.randint(0, 4)))]
        steps, shown = draw.choice([("10", 10), ("5 or 10", 10), ("1", 10), ("1", 5)])
        x = numbers(values, averages, average, steps, shown)
        if x["green"]:
            assert x["first"] <= x["green"] < x["first"] + shown - 1 and x["green"] * x["step"] <= average < (x["green"] + 1) * x["step"]
            assert not x["safe"] or x["first"] <= x["safe"] or x["green"] + 1 - x["safe"] >= shown
        assert x["first"] >= 1 and (not x["safe"] or not x["green"] or x["safe"] < x["green"] and x["reached"](x["safe"]) > x["reached"](x["green"])) and x["step"] == {"10": 10, "1": 1}.get(steps, 5 if max(averages) < 40 else 10)


def test_never_met_and_few_games(nfl):
    nfl.tables("week 15")
    truth, never, few = nfl.truth["week 15"], 0, 0
    for u in truth.listed()[:8]:
        got = nfl.look("week 15", game=u["game"], by="Against opponent", vs="This season only")
        for n, (r, g, s) in enumerate(ROWS, 1):
            if got[f"AB{r}"] and got[f"H{r}"] == "–":
                never += 1
                assert got[f"AD{r}"] == got[f"AE{r}"] == 0 and re.fullmatch(r"\d+\+", got[f"J{r}"])
                line = next(x for x in range(10, 92) if (got[f"U{x}"], got[f"W{x}"]) == (got[f"B{r}"], GROUPS[g][0]))
                assert [got[f"{c}{line}"] for c in LISTED[3:]] == ["–"] * 4
            few += 0 < got[f"AJ{r}"] < 3
    assert never > 20 and few > 20


def test_there_is_room_for_all_games(nfl):
    of = tables.COLUMNS["PlayerGames"]
    met, season = Counter(), Counter()
    for r in nfl.tables("today")["PlayerGames"]:
        g = dict(zip(of, r))
        met[g["player_id"], g["opponent"]] += g["position"] != "DST"
        season[g["player_id"], g["season"]] += 1
    assert max(met.values()) <= milestones.GAMES - 5 and max(season.values()) <= milestones.GAMES - 5


def test_nothing_stands_before_or_beside_the_table(nfl):
    for game in ("Any two teams", "XYZ", "*", 7):
        got = nfl.look("today", game=game)
        assert "not in the list any more" in got["B4"] and got["U10"] == ""


# ---------------------------------------------------------------- 4. looks
def test_looks(nfl):
    fill, dashed = palette.argb, 'style="dashed"'
    green = lambda looks: bool(looks) and fill(palette.GOOD) in looks[0]
    u = next(u for u in nfl.games("week 15") if (u["away"], u["home"]) == ("SF", "KC"))
    both = apart = 0
    for picks in ({}, {"by": "Against opponent"}, {"own": {n: BY[n % 5] for n in range(1, 83)}}):
        got = nfl.look("week 15", game=u["game"], **picks)
        on = nfl.looks(nfl.all)
        for n, (r, g, s) in enumerate(ROWS, 1):
            for j, c in enumerate(STEPS, 1):
                looks = on.get(f"{c}{r}", [])
                first = looks[0] if looks else ""
                assert green(looks) == (got[f"AD{r}"] == j) and (dashed in first) == (got[f"AE{r}"] == j) and ("<b/>" in first) == (j in (got[f"AD{r}"], got[f"AE{r}"]))
                both += green(looks) and dashed in first
                apart += green(looks) and dashed not in first and got[f"AE{r}"] > 0
            for k, c in enumerate("DEFGH", 1):
                first = (on.get(f"{c}{r}") or [""])[0]
                assert ("<b/>" in first and "<u/>" in first) == (got[f"AC{r}"] == k), (c, r)
                assert ("<i/>" in first) == (got[f"{'AF AG AH AI AJ'.split()[k - 1]}{r}"] < 3)
        for r in range(10, 92):
            line = on.get(f"U{r}", [])
            assert (fill(palette.AWAY_TINT) in "".join(line[:1]) or fill(palette.LIGHT[palette.AWAY_TINT]) in "".join(line[:1])) == (got[f"V{r}"] == "SF")
            assert ("<bottom " in "".join(on.get(f"Y{r}", [])[:1])) == (got[f"AL{r}"] == 1)
    assert both == 0 and apart > 20                      # the safer step is never the green one
    got = nfl.look("week 15", game=u["game"], swaps={1: "x", 15: nfl.truth["week 15"].order("KC", "WR")[4]})
    on = nfl.looks(nfl.all)
    assert bad(on["H10"][0]) and good(on["O14"][0]) and "H11" not in on


def test_unused_rows_are_clean(nfl):
    """No such player: nothing of the row is seen, not even its fill. The yellow box disappears, too."""
    for world in ("no coming games", "today"):
        nfl.look(world, game="XYZ")
        on = nfl.looks(nfl.all)
        for r, _, _ in ROWS:
            assert all(palette.argb(palette.PAGE) in on[f"{col_letter(c)}{r}"][0] for c in range(2, 20))
        assert all(palette.argb(palette.PAGE) in on[f"{c}{r}"][0] for c in LISTED for r in range(10, 92))


def test_links_and_boxes(nfl):
    grid = nfl.made.grids[nfl.tab.name]
    text = lambda ref: next(v for r, row in grid.cells.items() for c, (v, _) in row.items() if f"{col_letter(c)}{r}" == ref)
    jumps = [(ref, target) for ref, target, _ in grid.links if re.fullmatch(r"[A-Z]+6", ref)]
    assert len(jumps) == len(GROUPS)
    for (ref, target), (name, *_) in zip(jumps, GROUPS):
        assert text(target.split("!")[1]) == name
    assert sum(target.endswith("!B1") for _, target, _ in grid.links) == len(GROUPS)
    boxes = {n for n in nfl.made.shop.boxes if n.startswith("nbk_")}
    assert len(boxes) == 3 + 20 + len(ROWS) == 105


def test_an_empty_workbook(nfl):
    nfl.made.load({t: [] for t in tables.COLUMNS})
    nfl.loaded = None
    for by in BY:
        got = nfl.made.values({"nbk_by": by, "nbk_own3": BY[4], "nbk_swap2": "x"})[nfl.tab.name]
        assert got["B4"] == "No data yet. Click Data > Refresh All." and not [v for v in got.values() if isinstance(v, Exception)]
        assert not [ref for ref, v in got.items() if re.fullmatch(r"(?:[B-HJ-SU-Z]|AA)(?:1\d|[2-9]\d|1[0-4]\d)", ref) and ref in nfl.formulas and v not in ("", None)]


# ---------------------------------------------------------------- 5. LibreOffice
@pytest.mark.parametrize("world, port", [("today", 2081), ("week 15", 2082), ("odd games", 2083), ("week 3", 2084)])
def test_libreoffice_gives_the_same_values(nfl, tmp_path, monkeypatch, world, port):
    if not shutil.which("soffice"):
        pytest.skip("LibreOffice is not installed")
    pytest.importorskip("uno")
    from nba_worlds import odd_games
    data = nfl.tables(world)
    used = {"today": lambda: nfl.files, "week 15": lambda: until(nfl.files, 2026, 15), "odd games": lambda: odd_games(nfl.files), "week 3": lambda: until(nfl.files, nfl.files.about["data_season"], 3)}[world]()
    truth = Milestones(data, tables.COLUMNS, date.today())
    monkeypatch.setattr(nba_tabs, "registered", lambda: [milestones.TAB])
    path = tmp_path / "milestones.xlsx"
    book.rw.write_package(path, book.build_parts(load_config(NFL / "02-config"), used))
    process, desktop, document = _office(tmp_path, port, path)
    try:
        document.enableAutomaticCalculation(True)
        start = time.time()
        document.calculateAll()
        everything = time.time() - start
        sheet = document.Sheets.getByName(nfl.tab.name)
        at = {name: ref for name, (_, ref) in nfl.made.shop.boxes.items()}
        now, entries = nfl.boxes(), []
        for i, u in enumerate(truth.listed()[:16]):
            picks = {"game": u["game"], **(random_picks(truth, u, 50 + i) if i % 4 else {})}
            for name, v in nfl.boxes(**picks).items():
                if v == now[name]:
                    continue
                now[name] = v
                start = time.time()
                sheet.getCellRangeByName(at[f"nbk_{name}"]).String = v or ""
                cells = sheet.getCellRangeByName("A1:AL170").getDataArray()                 # reading makes it work out what changed
                entries.append((time.time() - start, name))
            got = {f"{col_letter(c + 1)}{r + 1}": v for r, row in enumerate(cells) for c, v in enumerate(row)}
            want = truth.tab(**picks)
            wrong = [f"{ref}: {got.get(ref)!r}, expected {want.get(ref)!r}" for ref in sorted(nfl.formulas | set(want)) if not equal(got.get(ref), want.get(ref))]
            assert not wrong, f"{world}, {picks}: {len(wrong)} cells\n" + "\n".join(wrong[:15])
        entries.sort()
        print(f"\n{world}: one entry {entries[len(entries) // 2][0]:.3f} s in the middle, {entries[-1][0]:.3f} s at most ({entries[-1][1]}); everything {everything:.2f} s")
        assert entries[-1][0] < 1.5
    finally:
        try:
            document.close(True)
            desktop.terminate()
        except Exception:                                # it closes the connection while it answers
            pass
        process.wait(60)
