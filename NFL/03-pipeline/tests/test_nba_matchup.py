"""The tabs of nba_tabs/: the present tabs stay as they are, the shared lists are right, and every number of ``Team Strengths`` agrees with
``nba_matchup_oracle``, which does not use the formulas."""

from __future__ import annotations

import random
import re
import subprocess
import sys
import zipfile
from datetime import date

import pytest

from nba_matchup_oracle import EVEN, FEW, League, NAMES
from nflpipe import tab_names
from nflpipe import nba_tabs, one_screens as screens, one_tables as tables, one_workbook as book
from nflpipe.config import load_config
from nflpipe.export_xlsx import col_letter
from nflpipe.nba_tabs import charts, shared
from test_one_screens import NFL, OWN, constant, equal, files, odd_games, rules, until  # noqa: F401 (files and rules are fixtures)

TAB = tab_names.STRENGTHS
full = lambda code: f"{code} {NAMES[code]}"


@pytest.fixture(scope="module")
def worlds(files, rules):
    latest = files.about["data_season"]
    make = {"today": lambda: files, "odd games": lambda: odd_games(files), "week 1": lambda: until(files, latest, 1), "week 3": lambda: until(files, latest, 3),
            "playoffs": lambda: until(files, latest - 1, 19), "before week 1": lambda: until(files, latest - 1, 22), "no coming games": lambda: until(files, latest - 1, 22, coming=False)}
    built: dict[str, tuple] = {}

    def world(name: str):
        if name not in built:
            data = tables.build(make[name](), rules)
            built[name] = data, League(data, tables.COLUMNS, date.fromisoformat(data["About"][0][3][:10]))
        return built[name]
    return world


@pytest.fixture(scope="module")
def present(worlds):
    styles = book.Styles()
    return screens.Screens(book.rw.Strings(), styles, book.Looks(styles), [*book.FRONT_TABS, tab_names.SCORING, tab_names.GLOSSARY, tab_names.CHECKS], worlds("today")[0])


@pytest.fixture(scope="module")
def made(present):
    out = nba_tabs.Tabs(present.shop.strings, book.Styles(), present.calc)
    out.world = "today"
    return out


def look(made, worlds, world: str, **picks) -> dict[str, dict[str, object]]:
    """The values of the tab for a choice, after a comparison of every formula with the oracle."""
    data, truth = worlds(world)
    if made.world != world:
        made.load(data)
        made.world = world
    values = made.values({f"nbm_{k}": v for k, v in picks.items()})
    want, formulas = truth.tab(**picks), {f"{col_letter(c)}{r}" for r, row in made.grids[TAB].cells.items() for c, (v, _) in row.items() if isinstance(v, book.F) and not constant(v.text)}
    wrong = [f"{ref}: {values[TAB].get(ref)!r}, expected {want.get(ref)!r}" for ref in sorted(formulas | set(want)) if not close(values[TAB].get(ref), want.get(ref))]
    assert not wrong, f"{world}, {picks}: {len(wrong)} cells\n" + "\n".join(wrong[:15])
    return values


def close(got, want) -> bool:
    """DefenseRanks rounds to four digits, so 1e-7 is not possible for a quotient of two of its numbers; nothing here needs that."""
    return equal(got, want)


# ---------------------------------------------------------------- 1. nothing that exists changes
def plain(xml: str, strings: list[str], added: set[str]) -> str:
    """A sheet with its texts in place of their numbers, and without the links to the tabs ``added``: in row 1, and on Home."""
    xml = re.sub(r't="s"><v>(\d+)</v>', lambda m: f't="s"><v>{strings[int(m[1])]}</v>', xml)
    gone = {ref for ref, tab in re.findall(r'<hyperlink ref="([A-Z]+\d+)" location="\'([^\']+)\'![^>]*>', xml) if tab in added}
    nav = {f"{a}1" for a in "CDEFGHIJKLMNORSTUV"}
    rows = {ref[1:] for ref in gone - nav}                                   # on Home: the button in B, the question in C to I
    xml = re.sub(r'<hyperlink ref="([A-Z]+\d+)"[^>]*>', lambda m: "" if m[1] in gone else m[0], xml)
    xml = re.sub(r'<mergeCell ref="C(\d+):I(\d+)"/>', lambda m: "" if m[1] in rows else m[0], xml)
    xml = re.sub(r'<mergeCells count="\d+">', "<mergeCells>", xml)
    xml = re.sub(r'<c r="([A-Z]+)(\d+)"[^>]*?(?:/>|>.*?</c>)', lambda m: "" if m[1] + m[2] in nav or m[2] in rows and m[1] in "BCDEFGHI" else m[0], xml, flags=re.S)
    return re.sub(r"<row [^>]*></row>", "", xml)


def test_every_present_part_is_the_same_with_and_without_the_new_tabs(files):
    config = load_config(NFL / "02-config")
    old, new = (book.build_parts(config, files, with_nba=x) for x in (False, True))
    text = lambda parts, path: parts[path] if isinstance(parts[path], str) else parts[path].decode()
    numbers = dict(re.findall(r'<sheet name="([^"]+)" sheetId="(\d+)"', text(old, "xl/workbook.xml")))
    strings = [re.findall(r"<si>(.*?)</si>", text(parts, "xl/sharedStrings.xml"), re.S) for parts in (old, new)]
    added = {t.name for t in nba_tabs.registered()}
    sheets = {f"xl/worksheets/sheet{n}.xml" for n in numbers.values()}
    # Every table, query, chart and drawing has the same bytes; every sheet the same cells, looks and formulas, apart from the links
    package = {"xl/workbook.xml", "xl/_rels/workbook.xml.rels", "xl/styles.xml", "xl/sharedStrings.xml", "[Content_Types].xml"}
    assert {p for p in old if old[p] != new[p]} <= sheets | package
    for path in sheets:
        assert plain(text(old, path), strings[0], added) == plain(text(new, path), strings[1], added), path
        assert not any(f"\'{t}\'!" in text(old, path) for t in added), "no link to a tab that is not there"
    # These numbers mean the same: old styles and formats come first, in the same order
    for tag in ("numFmts", "fonts", "fills", "borders", "cellXfs", "dxfs"):
        inside = [re.search(rf"<{tag}\b[^>]*>(.*)</{tag}>", text(parts, "xl/styles.xml"), re.S)[1] for parts in (old, new)]
        assert inside[1].startswith(inside[0]) and (len(inside[1]) > len(inside[0]) or tag in ("numFmts", "fills")), tag             # all tabs share the fills of palette.py
    # Tabs: the present ones keep their order, all stand in the order of tab_names, the hidden ones last; no tab lost its hidden state
    tabs = [re.findall(r'<sheet name="([^"]+)" sheetId="(\d+)"( state="hidden")? r:id="rId(\d+)"/>', text(parts, "xl/workbook.xml")) for parts in (old, new)]
    assert [t for t in tabs[1] if t in tabs[0]] == tabs[0]
    names = [t[0] for t in tabs[1]]
    more = [t for t in tabs[1] if t not in tabs[0]]
    assert names[:len(tab_names.ORDER)] == list(tab_names.ORDER) and {t[0] for t in more if not t[2]} == added
    assert names[-len(more) + len(added):] == [t[0] for t in more if t[2]]
    # Names: the same, on the same tabs
    defined = []
    for parts, order in zip((old, new), tabs):
        found = re.findall(r'<definedName name="([^"]+)"([^>]*)>([^<]*)</definedName>', text(parts, "xl/workbook.xml"))
        defined.append({n: (re.sub(r'localSheetId="(\d+)"', lambda m: order[int(m[1])][0], more), ref) for n, more, ref in found})
    assert defined[0].items() <= defined[1].items() and all(n.startswith("nb") for n in defined[1].keys() - defined[0].keys())
    for path in ("xl/workbook.xml", "xl/_rels/workbook.xml.rels"):
        rest = lambda parts: re.sub(r"<sheets>.*</sheets>|<definedNames>.*</definedNames>|<Relationship [^>]*>", "", text(parts, path), flags=re.S)
        assert rest(old) == rest(new)
    relations = [set(re.findall(r"<Relationship [^>]*>", text(parts, "xl/_rels/workbook.xml.rels"))) for parts in (old, new)]
    assert relations[0] < relations[1]
    assert set(re.findall(r"<Override [^>]*>", text(old, "[Content_Types].xml"))) < set(re.findall(r"<Override [^>]*>", text(new, "[Content_Types].xml")))


def test_the_option_leaves_them_out(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(book, "build", lambda *args: seen.append(args[-2:]) or 1)
    for more, want in (([], (True, True)), (["--without-nba-tabs"], (True, False)), (["--without-screens"], (False, True))):
        assert book.main(["--out", str(tmp_path / "x.xlsx"), *more]) == 0 and seen[-1] == want
    config = load_config(NFL / "02-config")
    assert re.findall(r'<sheet name="([^"]+)"', book.build_parts(config, None, with_screens=False)["xl/workbook.xml"]) == [tab_names.SCORING, tab_names.CHECKS, *book.DATA_TABS]


def test_a_workbook_without_data_asks_for_a_refresh():
    parts = book.build_parts(load_config(NFL / "02-config"), None)
    number = re.search(rf'<sheet name="{TAB}" sheetId="(\d+)"', parts["xl/workbook.xml"])[1]
    sheet = parts[f"xl/worksheets/sheet{number}.xml"]
    assert re.search(r'<c r="B5"[^>]*><f>.*?</f><v>No data yet\. Click Data &gt; Refresh All\.</v>', sheet)
    assert not re.search(r' t="e"', sheet) and not re.findall(r'<c r="[C-Q]\d+" s="\d+"><f>[^<]*</f><v>[1-9]', sheet)


# ---------------------------------------------------------------- 2. every number
def test_thirty_three_pairs_of_any_two_teams(made, worlds):
    truth = worlds("today")[1]
    draw = random.Random(70)
    teams = list(NAMES)
    draw.shuffle(teams)
    pairs = [(teams[i], teams[(i + 7) % 32]) for i in range(32)] + [("KC", "BUF")]
    for a, h in pairs:
        look(made, worlds, "today", away=full(a), home=full(h))
    assert {t for p in pairs for t in p} == set(NAMES) and truth.end == max(made.grids[TAB].cells) - 1


@pytest.mark.parametrize("world", ["week 1", "week 3", "before week 1"])
def test_first_weeks_of_the_year(made, worlds, world):
    another_time(made, worlds, world)


@pytest.mark.parametrize("world", ["odd games", "playoffs", "no coming games"])
def test_other_times_of_the_year(made, worlds, world):
    another_time(made, worlds, world)


def another_time(made, worlds, world):
    truth = worlds(world)[1]
    for u in truth.upcoming[:7]:
        look(made, worlds, world, game=u["game"])
    for a, h in (("KC", "PHI"), ("SEA", "NE"), ("ARI", "HOU"), ("DEN", "NYG")):
        look(made, worlds, world, away=full(a), home=full(h))
    if world == "odd games":
        neutral = next(u for u in truth.upcoming if u["neutral"] == 1)
        assert look(made, worlds, world, game=neutral["game"])[TAB]["H6"] == "at (neutral site)"
    if world == "week 1":                                # few games: said in words, and one team may not have played
        assert look(made, worlds, world)[TAB]["B5"].startswith("Few games: ")
    notes = [v for v in look(made, worlds, world)[TAB].values() if isinstance(v, str) and v.startswith("Until week 5 is in the data")]
    assert notes == ([f"Until week 5 is in the data, {tab_names.MATCHUP}, {tab_names.PROPS_ONE} and {tab_names.BETS} use the 2025 season. This tab uses 2026 from week 1 on."] if world in ("week 1", "week 3") else [])
    if world == "no coming games":
        assert look(made, worlds, world)[TAB]["B5"] == "No coming games in this copy. Pick two teams."


def test_every_way_to_fill_the_yellow_cells(made, worlds):
    see = lambda **picks: look(made, worlds, "today", **picks)[TAB]
    games = [u["game"] for u in worlds("today")[1].upcoming]
    next_game = see()["B6"], see()["I6"]
    assert see(game=games[5])["B5"] == "" and (see(game=games[5])["B6"], see(game=games[5])["I6"]) != next_game
    for sign in ("*", "?*", "~", "* at *", "HOU at PHI · Thu Dec 24"):
        seen = see(game=sign)
        assert seen["B5"].startswith("The game you picked is no longer listed") and (seen["B6"], seen["I6"]) == next_game
    assert see(away="KC Chiefs")["B5"].startswith("Pick the other team too") and see(home="KC Chiefs")["B6"] == next_game[0]
    assert see(away="KC Chiefs", home="KC Chiefs")["B5"] == "Pick two different teams."
    for wrong in ("Kansas", "*", "KC*", "<>"):
        assert see(away=wrong, home="KC Chiefs")["B5"] == "Pick both teams from the list."
    both = see(game=games[5], away="KC Chiefs", home="BUF Bills")
    assert (both["B6"], both["I6"], both["H8"]) == ("KC Chiefs", "BUF Bills", "Your own pick")


def test_the_date_of_the_game(made, worlds):
    data, truth = worlds("today")
    later = date.fromordinal(truth.upcoming[0]["gameday"].toordinal() + 1)
    made.load(data, today=later)
    made.world = None
    assert made.values()[TAB]["B5"] == League(data, tables.COLUMNS, later).tab()["B5"] == "The date of this game has passed. The result is not in this copy. "
    made.load(data, rules={"Rules_State": 3, "Rules_Line1": "Not applied yet", "Rules_Line2": "Click Data > Refresh All"})
    assert made.values()[TAB]["B5"] == "Not applied yet. Click Data > Refresh All"


def test_the_same_numbers_as_on_matchup(made, present, worlds):
    """Where both tabs show a number, it is the same one."""
    truth = worlds("today")[1]
    assert truth.season == 2026 and made.present is present.calc
    compared = 0
    for a, h in (("KC", "BUF"), ("GB", "CHI"), ("SF", "NO"), ("JAX", "DAL"), ("TEN", "LV"), ("HOU", "PHI")):
        new = look(made, worlds, "today", away=full(a), home=full(h))[TAB]
        for show, columns in (("This season - all games", "GI"), ("Last 5 games", "EK"), ("Away games", "D"), ("Home games", "L")):
            old = present.values({(tab_names.MATCHUP, "B4"): OWN, (tab_names.MATCHUP, "C4"): full(a), (tab_names.MATCHUP, "E4"): full(h), (tab_names.MATCHUP, "G4"): "Home team's stadium", (tab_names.MATCHUP, "H29"): show})[tab_names.MATCHUP]
            rows = {v: int(r[1:]) for r, v in old.items() if r[0] == "B" and isinstance(v, str) and int(r[1:]) < 40}
            detail = {v: int(r[1:]) for r, v in new.items() if r[0] == "H" and isinstance(v, str) and int(r[1:]) > 38}
            first = {}                                   # "Fantasy points" of each position: the row under its heading
            for name in ("Quarterbacks", "Running backs", "Wide receivers", "Tight ends", "Kickers"):
                first[name] = detail[name] + 1
            for name, r in first.items():                # what each defense gives up: the other team's column on Matchup
                line = next(n for text, n in rows.items() if text.startswith(name + " (") and n > 30)
                for column in columns:
                    there = ("H" if column in "GED" else "E") + str(line)
                    assert equal(new[f"{column}{r}"], old[there]), (a, h, show, name, new[f"{column}{r}"], old[there])
                    compared += 1
            if show != "This season - all games":
                continue
            assert (new["G13"], new["I13"]) == (old["C18"], old["D18"]) and (new["G14"], new["I14"]) == (old["C22"], old["D22"])
            assert (new["G15"], new["I15"]) == (old["C20"], old["D19"])
            points, allowed, offense, dst = (detail[x] for x in ("Points", "Points allowed", "Fantasy points, offense", "Fantasy points, D/ST"))
            for line, letters in ((18, "GI"), (22, "EK"), (20, "D"), (19, "L")):       # this season, last 5, away, home
                for letter in letters:
                    left = letter in "GED"
                    for r, pair in ((points, "EF"), (allowed, "GH")):
                        assert equal(new[f"{letter}{r}"], old[f"{pair[not left]}{line}"]), (a, h, letter, line)
                    for r, pair in ((offense, "CD"), (dst, "GH")):
                        assert equal(new[f"{letter}{r}"], old[f"{pair[not left]}{line + 51}"]), (a, h, letter, line)
                    compared += 4
    print(compared, "numbers compared")
    assert compared == 6 * (30 + 24)


# ---------------------------------------------------------------- 3. colors and marks
def shown_looks(page, values) -> dict[str, set[int]]:
    """Cell: the numbers of the conditional looks that are on, in the order in which they count."""
    calc = shared.Engine({"x": {}}, {}, {})
    out: dict[str, set[int]] = {}
    for area, formula, dxf in page.rules:
        (a, first), (b, last) = (re.fullmatch(r"([A-Z]+)(\d+)", x).groups() for x in f"{area}:{area}".split(":")[:2])
        for r in range(int(first), int(last) + 1):
            for c in range(book._col(a), book._col(b) + 1):
                move = lambda m: m[0] if m[1] else (f"${m[3]}" if m[2] else col_letter(book._col(m[3]) + c - book._col(a))) + (f"${m[5]}" if m[4] else str(int(m[5]) + r - int(first)))
                text = re.sub(r'("[^"]*"|\bnb\w+)|(\$?)\b([A-Z]{1,2})(\$?)(\d+)\b', move, formula)
                calc.cells["x"] = {(int(m[1]), book._col(m[0])): values[page.tab.name].get(m[0] + m[1]) for m in re.findall(r"\$?\b([A-Z]{1,2})\$?(\d+)\b", re.sub(r'"[^"]*"', "", text))}
                calc.names, calc.given = {}, {}
                for name in re.findall(r"\bnb\w+", text):
                    text = re.sub(rf"\b{name}\b", str(values["names"][name]), text)
                calc.values.clear()
                try:
                    on = calc.scalar(calc.compile(text, "x")())
                except screens.ExcelError:               # as in Excel: a rule with an error is off
                    on = False
                if on:
                    out.setdefault(f"{col_letter(c)}{r}", []).append(dxf)
    return out


def test_bars_endings_ranks_and_few_games(made, worlds):
    page, st = made.pages[TAB], made.shop.st
    looks = lambda dxf: st.extra_dxfs[dxf - len(book.DXFS)]
    for world, picks in (("today", {}), ("today", {"away": full("SF"), "home": full("NYJ")}), ("week 3", {"away": full("KC"), "home": full("BUF")}), ("no coming games", {})):
        values = look(made, worlds, world, **picks)
        truth = worlds(world)[1]
        single = lambda n: values[re.match(r"'(.+)'!", made.shop.names[n])[1]][re.search(r"!\$([A-Z]+)\$(\d+)", made.shop.names[n]).expand(r"\1\2")]
        found = shown_looks(page, {**values, "names": {n: single(n) for n in ("nbm_na", "nbm_nh", "nbm_pa", "nbm_ph", "nba_ranked")}})
        sheet, (teams, _, _) = values[TAB], truth.choice(**picks)
        n = [truth.table[t]["Points"][1] for t in teams] if teams else [0, 0]
        for r in range(12, 34):
            gap = sheet.get(f"R{r}")
            gap = gap if isinstance(gap, (int, float)) else 0
            for i, (left, right) in enumerate(zip("EDCB", "KLMN")):
                filled = [any("solid" in looks(d) for d in found.get(f"{a}{r}", [])) for a in (left, right)]
                need = (EVEN, 8, 15, 22)[i]
                assert filled == [gap >= need, gap <= -need], (r, i, gap)
            for a in "FJ":
                rank = sheet.get(f"{a}{r}")
                formats = [m[1] for d in found.get(f"{a}{r}", []) if (m := re.search(r"""formatCode='0"(\w\w)"'""", looks(d)))]
                if isinstance(rank, int):
                    assert f"{rank}{(formats or ['th'])[0]}" == {1: "1st", 2: "2nd", 3: "3rd", 21: "21st", 22: "22nd", 23: "23rd", 31: "31st", 32: "32nd"}.get(rank, f"{rank}th")
                else:
                    assert not formats
        marked = 0
        labels = {r: next((v for v in [made.grids[TAB].cells.get(r, {}).get(8, (None,))[0]] if isinstance(v, str)), None) for r in range(12, truth.end)}
        for r in range(41, truth.end):
            for a in "FJ":
                rank, on = sheet.get(f"{a}{r}"), [d for d in found.get(f"{a}{r}", []) if "solid" in looks(d)]
                good = [shared.argb(shared.GOOD[0]) in looks(d) for d in on]
                want = []
                if isinstance(rank, int) and single("nba_ranked") >= 32 and labels[r] not in ("Passes", "Runs", "Share of passes"):
                    swap = labels[r] == "Interceptions thrown" and r > 74
                    want = [not swap] if rank <= 5 else [swap] if rank >= 28 else []
                assert good == want, (r, a, rank)
                marked += len(want)
            for i, a in enumerate("GI"):
                grey = any("<i/>" in looks(d) for d in found.get(f"{a}{r}", []))
                assert grey == (isinstance(sheet.get(f"{a}{r}"), (int, float)) and n[i] < FEW), (r, a)
        assert (marked > 10) == bool(teams), world


# ---------------------------------------------------------------- 4. what the next tabs use
def test_the_list_of_players(made, worlds):
    look(made, worlds, "today")
    values, data = made.values(), worlds("today")[0]["PlayerGames"]
    latest, block = {}, {}
    for n, row in enumerate(data, 1):
        g = dict(zip(tables.COLUMNS["PlayerGames"], row))
        latest.setdefault(g["player_id"], g)
        block.setdefault(g["player_id"], []).append(n)
    column = lambda name: [values[shared.SHARED][f"{re.search(r'!.([A-Z]+)', made.shop.names[name])[1]}{r}"] for r in range(3, 3 + len(latest))]
    names, first, last, position, team, season = (column(f"nba_{x}") for x in ("players", "first", "last", "position", "team", "season"))
    assert len(set(names)) == len(names) == len(latest) and "Josh Johnson (RB)" in names and "Josh Allen" in names and "BUF D/ST" in names
    assert names == sorted(names, key=lambda x: x.upper()[:14].ljust(14)), "from A to Z by the first 14 signs"
    want = {(b[0], b[-1], latest[i]["player"], latest[i]["position"], latest[i]["team"], latest[i]["season"]) for i, b in block.items()}
    assert {(f, l, re.sub(r" \((QB|RB|WR|TE|K)\)$", "", n), p, t, s) for f, l, n, p, t, s in zip(first, last, names, position, team, season)} == want
    assert set(made.shop.names) >= {"nba_games", "nba_ranked", "nba_count"} and values[shared.SHARED]["C3"] == len(latest) < shared.PLAYERS


def test_the_dst_rows_stand_together(worlds):
    for world in ("today", "week 1", "playoffs"):
        at = [i for i, row in enumerate(worlds(world)[0]["PlayerGames"]) if row[5] == "DST"]
        assert at == list(range(at[0], at[-1] + 1))


def sample(page) -> None:
    """A tab with one of everything that ``matchup.py`` does not use."""
    page.title(8)
    page.heading(2, ["Player", "A", "B"], align="right", dividers=(2,))
    page.pick("nbz_player", 3, 1, "Josh Allen", "=nba_players", shared.TYPE_A_NAME)
    page.pick("nbz_number", 3, 2, 20.5, None, "Type a number.")
    page.pick("nbz_kind", 3, 3, "All", ["All", "Home"], "Pick from the list.")
    page.typed("nbz_typed", "nbz_player")
    page.value("nbz_n", "=IFERROR(MATCH(nbz_typed,nba_players,0),0)", "Place of the player in the list")
    game = lambda i, c: f'=IF(nbz_n=0,NA(),INDEX({shared.span(c, "INDEX(nba_first,nbz_n)", "INDEX(nba_last,nbz_n)")},{i}))'
    week, points, line = (page.column(h, cells) for h, cells in (("Week", [game(i, "week") for i in range(1, 9)]), ("Points", [game(i, "fantasy_points") for i in range(1, 9)]), ("Line", ["=nbz_number"] * 7 + ["=NA()"])))
    place = page.column("Place", list(range(1, 9)))
    page.write(4, 1, f'=IF(nbz_n=0,"This name is not in the list.",AVERAGE({points.area}))')
    page.few((4, 1, 4, 1), "=nbz_n<5")
    page.mark((4, 1, 4, 1), "=B5>20", True, shared.number(mark="▲"))
    bar = charts.Series("bar", "Reached", week.area, points.area, shared.BLUE, edge=shared.BLUE, numbers="0")
    page.chart(6, 1, charts.Chart("Latest games", [bar, charts.Series("line", f"={page.shop.names['nbz_player']}", week.area, line.area, "#B45309", second=True, dash="dash", marker="square")], (500, 300), "Bars", turned=True))
    page.chart(24, 1, charts.Chart(f"={page.shop.names['nbz_typed']}", [charts.Series("points", "One game", place.area, points.area, shared.BLUE, width=0, marker="circle"),
                                                                  charts.Series("points", "Line", place.area, line.area, "#B45309")], (500, 300), "Points", x_range=(0, 9), hidden=(1,)))


def test_a_new_tab_with_charts_needs_only_its_module(present, files, monkeypatch, tmp_path):
    """The way for the next builders, and through LibreOffice: the file opens with all charts and without an error."""
    if not __import__("shutil").which("soffice"):
        pytest.skip("LibreOffice is not installed")
    rest = nba_tabs.registered()
    tabs = [*rest, shared.Tab("Sample", "nbz", sample)]
    monkeypatch.setattr(nba_tabs, "registered", lambda: rest)
    before = sum(p.startswith("xl/charts/chart") for p in book.build_parts(load_config(NFL / "02-config"), files))
    monkeypatch.setattr(nba_tabs, "registered", lambda: tabs)
    parts = book.build_parts(load_config(NFL / "02-config"), files)
    assert sum(p.startswith("xl/charts/chart") for p in parts) == before + 2 and "Sample calc" in parts["xl/workbook.xml"]
    path = tmp_path / "sample.xlsx"
    book.rw.write_package(path, parts)
    subprocess.run(["soffice", f"-env:UserInstallation=file://{tmp_path}/profile", "--headless", "--convert-to", "ods", "--outdir", str(tmp_path), str(path)], check=True, capture_output=True, timeout=170)
    content = zipfile.ZipFile(tmp_path / "sample.ods").read("content.xml").decode()
    assert content.count("Object ") >= 4 and "Err:" not in content
    average = re.search(r'<c r="B5"[^>]*><f>IF\(nbz_n=0[^<]*</f><v>([\d.]+)</v>', next(p for n, p in parts.items() if "nbz_n=0" in str(p) and "AVERAGE" in str(p)))[1]
    assert 5 < float(average) < 50


@pytest.mark.parametrize("wrong", ["='Lists'!A1>2", "=INDEX(A1:A3,1)>2", "=TeamGames[week]>2"])
def test_a_conditional_format_that_excel_would_refuse(made, wrong):
    with pytest.raises(ValueError):
        made.pages[TAB].rule((0, 0, 1, 1), wrong, bold=True)
    assert sys.modules["nflpipe.nba_tabs.matchup"].TAB.prefix == "nbm"
