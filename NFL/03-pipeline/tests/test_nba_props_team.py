"""``Props Team``: the players and every cell against ``nba_props_team_oracle``, which does not use the formulas; the guard of the typed
lines; the same numbers as on ``Props 12 Players``; the file in LibreOffice."""

from __future__ import annotations

import random
import re
import shutil
import time
from collections import defaultdict
from datetime import date

import pytest

from nba_props_team_oracle import FIRST, ROWS, TeamTruth
from nba_worlds import World, bad, good
from nflpipe import nba_tabs, one_tables as tables, one_workbook as book, palette
from nflpipe.config import load_config
from nflpipe.export_xlsx import col_letter
from nflpipe.nba_tabs import props, props_team
from screens_oracle import NAMES
from test_nba_props import _office
from test_one_screens import NFL, equal, files, rules, until  # noqa: F401 (files and rules are fixtures)

full = lambda code: f"{code} {NAMES[code]}"
TEAMS = [full(c) for c in NAMES]


class Teams(World):
    """``see`` takes ``lines={row: value}`` in place of 32 boxes."""

    def boxes(self, team="KC Chiefs", show="One team", lines={}, pick=None) -> dict[str, object]:
        return {"team": team, "show": show, "for": pick, **{f"line{r}": lines.get(r) for r in range(1, 33)}}

    def look(self, world: str, **picks) -> dict[str, object]:
        """The values of the tab, after a comparison of all cells."""
        self.all = self.all_values(world, **self.boxes(**picks))
        got, want = self.all[self.tab.name], self.truth[world].tab(**picks)
        wrong = [f"{ref}: {got.get(ref)!r}, expected {want.get(ref)!r}" for ref in sorted(self.formulas | set(want)) if not equal(got.get(ref), want.get(ref))]
        assert not wrong, f"{world}, {picks}: {len(wrong)} cells\n" + "\n".join(wrong[:15])
        return got

    def tag(self, world: str, team: str) -> str:
        self.tables(world)
        return self.truth[world].tag(team.split()[0])


@pytest.fixture(scope="module")
def nfl(files, rules):  # noqa: F811
    return Teams(files, rules, props_team.TAB, TeamTruth)


def lines_for(seed: int) -> dict[int, float]:
    draw = random.Random(seed)
    return {r: draw.choice([0, 0.5, 1, 1.5, 2, 4.5, 20, 39.5, 60, 224.5]) for r in range(1, 33) if draw.random() < 0.7}


# ---------------------------------------------------------------- 1. every cell
@pytest.mark.parametrize("show", ["One team", "Both teams"])
def test_all_teams_today(nfl, show):
    for team in TEAMS:
        nfl.look("today", team=team, show=show)
        nfl.look("today", team=team, show=show, lines=lines_for(TEAMS.index(team)), pick=nfl.tag("today", team))


@pytest.mark.parametrize("world", ["odd games", "week 1", "week 3", "playoffs", "before week 1", "no coming games"])
def test_all_teams_at_other_times(nfl, world):
    for i, team in enumerate(TEAMS):
        nfl.look(world, team=team, show="Both teams", lines=lines_for(100 + i), pick=nfl.tag(world, team) if i % 3 else None)


def test_a_week_off(nfl, files, rules):  # noqa: F811
    """After week 6 some teams have no game in week 7: the tab says so, and shows the opponent of the week after."""
    data = tables.build(until(files, files.about["data_season"], 6), rules)
    nfl.data["week 6"], nfl.truth["week 6"] = data, TeamTruth(data, tables.COLUMNS, date.fromisoformat(data["About"][0][3][:10]))
    said = [nfl.look("week 6", team=t, show="Both teams")["E3"] for t in TEAMS]
    assert 2 <= sum("No game in week 7" in s for s in said) <= 8


def test_the_day_after_a_game_that_is_not_in_the_data(nfl):
    nfl.tables("today")
    truth = nfl.truth["today"]
    day = max(u["gameday"] for u in truth.coming if u["gameday"] and u["week_no"] == 1)
    later = date.fromordinal(day.toordinal() + 1)
    nfl.load("today", today=later)
    assert nfl.made.values()[nfl.tab.name]["E4"].startswith("The date of this game has passed.")
    nfl.load("today")


# ---------------------------------------------------------------- 2. who is listed
def test_traded_players_are_with_their_new_team_only(nfl):
    nfl.tables("today")
    truth, seen, new = nfl.truth["today"], 0, 0
    listed = {code: [n for _, n in truth.chosen(code) if n] for code in NAMES}
    for name, games in truth.players.items():
        teams = [g["team"] for g in games if g["season"] == truth.season]
        if len(set(teams)) < 2:
            continue
        seen += 1
        assert all(name not in names for code, names in listed.items() if code != teams[0]), name
        new += name in listed[teams[0]]
    assert seen >= 5 and new >= 1
    name = next(n for code in NAMES for n in listed[code] if len({g["team"] for g in truth.players[n] if g["season"] == truth.season}) > 1)
    got = nfl.look("today", team=full(truth.players[name][0]["team"]))
    assert any(str(got[f"C{r}"]).startswith(name) for r in range(9, 25))


def test_main_players_are_in_order_and_a_missed_game_is_said(nfl):
    nfl.tables("week 15")
    truth = nfl.truth["week 15"]
    assert [n for _, n in truth.chosen("KC")] == ["Patrick Mahomes", "Kenneth Walker III", "Emmett Johnson", "Josh Downs", "Rashee Rice", "Xavier Worthy", "Travis Kelce", "Justin Tucker"]     # as in the approved picture
    said = [v for t in TEAMS for ref, v in nfl.look("today", team=t).items() if ref[0] == "C" and "(missed " in str(v)]
    assert said and {re.search(r"\(missed (\d+)\)", s)[1] for s in said} <= {"1", "2"}


def test_there_is_room_for_all_players_of_a_team(files, rules, nfl):  # noqa: F811
    """In three weeks in a row, any team since the first season."""
    of = tables.COLUMNS["PlayerGames"]
    used = defaultdict(set)
    for r in nfl.tables("today")["PlayerGames"]:
        g = dict(zip(of, r))
        if g["position"] != "DST":
            for w in range(g["week"], g["week"] + 4):            # one more for a week off
                used[g["season"], w, g["team"]].add(g["player_id"])
    assert max(map(len, used.values())) <= props_team.CANDIDATES - 5


# ---------------------------------------------------------------- 3. typed lines
def test_lines_count_only_with_the_text_of_now(nfl):
    """After week 15 of 2026, so that names and numbers stay as in the approved picture."""
    kc, sf = nfl.tag("week 15", "KC Chiefs"), nfl.tag("week 15", "SF 49ers")
    assert re.fullmatch(r"KC, week 16 \(list \d{4,5}\)", kc) and kc != sf
    lines = {1: 1, 2: 0.5, 14: 39.5, 20: 60, 32: 1}
    plain = nfl.look("week 15", show="Both teams")
    right = nfl.look("week 15", show="Both teams", lines=lines, pick=kc)
    assert right["G5"] == "Your lines count." and right["G9"] == "✓ 14 of 14" and right["U9"] == 1
    same = lambda got: {k: v for k, v in got.items() if k[0] in "EGHIJKLMNOP" and k != "G5" and v != ""} == {k: v for k, v in plain.items() if k[0] in "EGHIJKLMNOP" and v != ""}
    for pick, words in ((None, "do not count yet"), (sf, "another team, week"), (kc.replace("16", "15"), "another team, week"), (kc[:-2] + "x)", "another team, week")):
        got = nfl.look("week 15", show="Both teams", lines=lines, pick=pick)
        assert words in got["G5"] and same(got) and [got[f"U{r}"] for r in (9, 10, 22, 37, 49)] == [0] * 5
    changed = nfl.look("week 15", team="SF 49ers", show="Both teams", lines=lines, pick=kc)       # another team, the old text
    assert "another team" in changed["G5"] and not any(str(changed[f"G{r}"])[0] in "✓✗" for r in range(9, 25))
    one = nfl.look("week 15", lines={20: 60})              # only in the block that is not shown
    assert one["G5"] == ""
    for typed in ("60", -3):
        assert "not a number" in nfl.look("week 15", lines={1: typed, 3: 4.5}, pick=kc)["G5"]


def test_a_new_week_and_a_changed_list_change_the_text(nfl, files):  # noqa: F811
    tags = [{t: nfl.tag(w, t) for t in TEAMS} for w in ("week 1", "week 3", "today", "playoffs", "before week 1", "no coming games")]
    for a, b in zip(tags, tags[1:]):
        assert all(a[t] != b[t] for t in TEAMS)
    assert len({x for w in tags for x in w.values() if "week" in x}) == sum("week" in x for w in tags for x in w.values())
    old = nfl.tag("week 3", "KC Chiefs")
    assert "another team, week" in nfl.look("today", lines={1: 200}, pick=old)["G5"]
    # Two players of one team change places: the same team and week, another number
    truth = nfl.truth["today"]
    before, chosen = truth.tag("KC"), truth.chosen
    try:
        truth.chosen = lambda team: [chosen(team)[i] for i in (0, 2, 1, 3, 4, 5, 6, 7)] if team == "KC" else chosen(team)
        assert truth.tag("KC") != before
    finally:
        truth.chosen = chosen


# ---------------------------------------------------------------- 4. marks and colors
def test_colors(nfl):
    """After week 15 of 2026, so that names and numbers stay as in the approved picture."""
    look = lambda **picks: (nfl.look("week 15", show="Both teams", **picks), nfl.looks(nfl.all, "nbq_both", "nbq_away1", "nbq_away2", "nba_ranked"))
    fill = lambda color: palette.argb(color)
    kc = nfl.tag("week 15", "KC Chiefs")
    for team, blue in (("KC Chiefs", 1), ("SF 49ers", 0)):
        got, on = look(team=team)
        for b in (0, 1):
            assert (fill(palette.AWAY) in "".join(on.get(f"B{FIRST[b] - 2}", []))) == (b == blue)
            for i, player in enumerate((0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7)):                      # darker for every second player
                tint = palette.LIGHT[palette.AWAY_TINT] if player % 2 else palette.AWAY_TINT
                assert (fill(tint) in "".join(on.get(f"C{FIRST[b] + i}", []))) == (b == blue)
        assert not any(good(x) or bad(x) for ref, xs in on.items() if ref[0] != "P" for x in xs)       # nothing without a typed line
        assert all(got[f"P{r}"] <= 5 if good(on[f"P{r}"][0]) else got[f"P{r}"] >= 28 for r in (*range(9, 25), *range(34, 50)) if f"P{r}" in on)
    lines = {r: (0 if r % 3 == 0 else 5000 if r % 3 == 1 else None) for r in range(1, 33)}
    got, on = look(lines=lines, pick=kc)
    for r, v in lines.items():
        ref = f"{8 + r if r <= 16 else 17 + r}"
        marks = on.get("G" + ref, [])
        assert any(map(good, marks)) == got["G" + ref].startswith("✓") and any(map(bad, marks)) == got["G" + ref].startswith("✗")
        if v is not None and got["Q" + ref] >= 8:
            assert got["G" + ref][0] == ("✓" if v == 0 else "✗")
        assert "F" + ref not in on
    got, on = look(lines=lines)
    assert all(("F" + f"{8 + r if r <= 16 else 17 + r}" in on) == (v is not None) for r, v in lines.items())                     # grey: they do not count
    nfl.look("week 15")
    on = nfl.looks(nfl.all, "nbq_both", "nbq_away1", "nbq_away2", "nba_ranked")
    assert all(fill(palette.PAGE) in on[f"{c}{r}"][0] for c in "BCFGP" for r in range(32, 50)) and "B31" not in on


# ---------------------------------------------------------------- 5. the same as on Props 12 Players
def test_the_same_as_on_props_12_players(nfl):
    """Player, statistic and number from this tab, typed there: every figure is the same."""
    nfl.load("today")
    both = nba_tabs.Tabs(nfl.present.shop.strings, book.Styles(), nfl.present.calc, tabs=[props.TAB, props_team.TAB])
    name12, team = props.TAB.name, props_team.TAB.name
    compared = 0
    for t in ("KC Chiefs", "BUF Bills", "DAL Cowboys", "WAS Commanders"):
        here = both.values({"nbq_team": t, "nbq_show": "Both teams"})[team]
        stats = [(b, i, p, s) for b in (0, 1) for i, (p, s) in enumerate((p, s) for p, n in (("QB", 1), ("RB", 2), ("WR", 3), ("TE", 1), ("K", 1)) for _ in range(n) for s in ROWS[p])]
        listed, name = [], None
        for b, i, p, s in stats:
            r = FIRST[b] + i
            name = re.sub(r"  \(missed \d\)$", "", here[f"C{r}"]) if here.get(f"C{r}") else name
            if here[f"E{r}"] != "":
                listed.append((r, name, s, here[f"E{r}"]))
        for start in range(0, len(listed), 12):
            part = listed[start:start + 12]
            picks = {f"nbp_{k}{n}": None for n in range(1, 13) for k in ("player", "stat", "number", "opponent", "place")}
            for n, (_, name, s, v) in enumerate(part, 1):
                picks |= {f"nbp_player{n}": name, f"nbp_stat{n}": s, f"nbp_number{n}": v}
            there = both.values(picks)[name12]
            for n, (r, *_) in enumerate(part, 6):
                count = lambda x: (re.search(r"\d+ of \d+", str(x)) or ["none"])[0]
                pairs = [(here[f"I{r}"], there[f"J{n}"]), (here[f"J{r}"], there[f"L{n}"]), (str(here[f"K{r}"]).replace("–", ""), str(there[f"M{n}"])), (here[f"L{r}"], there[f"N{n}"]), (count(here[f"G{r}"]), count(there[f"O{n}"])),
                         (here[f"H{r}"], there[f"P{n}"]), (str(here[f"M{r}"]).replace("–", ""), str(there[f"R{n}"])), (count(here[f"N{r}"]), count(there[f"S{n}"])), (here[f"O{r}"], there[f"T{n}"]), (here[f"P{r}"], there[f"U{n}"])]
                assert all(equal(a, b) for a, b in pairs), (t, part[n - 6], pairs)
                compared += len(pairs)
    assert compared > 1000


# ---------------------------------------------------------------- 6. nothing, and mistakes
def test_mistakes(nfl):
    for team in (None, "XYZ", "KC*", "?*", 7, "kc chiefs"):
        nfl.look("today", team=team, show="Both teams", lines={1: 5, 20: 5}, pick="Choose a team first")
    for show in ("", "both TEAMS", "x"):
        nfl.look("today", show=show)


def test_an_empty_workbook(nfl):
    nfl.made.load({t: [] for t in tables.COLUMNS})
    nfl.loaded = None
    for show in ("One team", "Both teams"):
        got = nfl.made.values(({"nbq_show": show, "nbq_line1": 5}))[nfl.tab.name]
        assert got["E4"] == "No data yet. Click Data > Refresh All." and not [v for v in got.values() if isinstance(v, Exception)]
        assert not [ref for ref, v in got.items() if re.fullmatch(r"[C-P](9|1\d|2[0-4]|3[4-9]|4\d)", ref) and ref in nfl.formulas and v not in ("", None)]


# ---------------------------------------------------------------- 7. LibreOffice
@pytest.mark.parametrize("world, port, part", [("today", 2055, 0), ("today", 2056, 1), ("odd games", 2057, 0), ("week 3", 2058, 1)])
def test_libreoffice_gives_the_same_values(nfl, tmp_path, monkeypatch, world, port, part):
    if not shutil.which("soffice"):
        pytest.skip("LibreOffice is not installed")
    pytest.importorskip("uno")
    from nba_worlds import odd_games
    data = nfl.tables(world)
    changed = {"today": lambda: nfl.files, "odd games": lambda: odd_games(nfl.files), "week 3": lambda: until(nfl.files, nfl.files.about["data_season"], 3)}[world]()
    truth = TeamTruth(data, tables.COLUMNS, date.today())
    monkeypatch.setattr(nba_tabs, "registered", lambda: [props_team.TAB])
    path = tmp_path / "team.xlsx"
    book.rw.write_package(path, book.build_parts(load_config(NFL / "02-config"), changed))
    process, desktop, document = _office(tmp_path, port, path)
    try:
        document.enableAutomaticCalculation(True)
        start = time.time()
        document.calculateAll()
        everything = time.time() - start
        sheet = document.Sheets.getByName(nfl.tab.name)
        at = {name: ref for name, (_, ref) in nfl.made.shop.boxes.items()}
        now, entries = nfl.boxes(), []
        for i, team in enumerate(TEAMS[part::2]):
            picks = {"team": team, "show": "Both teams" if i % 4 else "One team", "lines": lines_for(i), "pick": truth.tag(team.split()[0]) if i % 3 else None}
            for name, v in nfl.boxes(**picks).items():
                if v == now[name]:
                    continue
                now[name] = v
                box = sheet.getCellRangeByName(at[f"nbq_{name}"])
                start = time.time()
                if isinstance(v, (int, float)):
                    box.Value = v
                else:
                    box.String = v or ""
                cells = sheet.getCellRangeByName("A1:U49").getDataArray()                   # reading makes it work out what changed
                entries.append(time.time() - start)
            got = {f"{col_letter(c + 1)}{r + 1}": v for r, row in enumerate(cells) for c, v in enumerate(row)}
            want = truth.tab(**picks)
            wrong = [f"{ref}: {got.get(ref)!r}, expected {want.get(ref)!r}" for ref in sorted(nfl.formulas | set(want)) if not equal(got.get(ref), want.get(ref))]
            assert not wrong, f"{world}, {picks}: {len(wrong)} cells\n" + "\n".join(wrong[:15])
        entries.sort()
        print(f"\n{world}: one entry {entries[len(entries) // 2]:.3f} s in the middle, {entries[-1]:.3f} s at most; everything {everything:.2f} s")
        assert entries[-1] < 1.5
    finally:
        try:
            document.close(True)
            desktop.terminate()
        except Exception:                                # it closes the connection while it answers
            pass
        process.wait(60)
