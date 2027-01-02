"""``Draft Day`` and ``Draft Board``: every cell against ``nba_draft_oracle``, through whole drafts, with wrong names and other leagues; the
colors; and what is left when the reader deletes one of the two tabs."""

from __future__ import annotations

import random
import re

import pytest

from nba_draft_oracle import ORDER, VIEWS, Draft
from nba_worlds import World, bad, good
from nflpipe import nba_tabs, one_workbook as book, tab_names
from nflpipe.nba_tabs import draft, draft_board
from nflpipe.export_xlsx import col_letter
from test_nba_matchup import shown_looks
from test_one_screens import constant, equal, files, rules  # noqa: F401 (files and rules are fixtures)

DAY, BOARD = tab_names.DRAFT, tab_names.DRAFT_BOARD
EIGHT = {"teams": 8, "place": 8, "order": "Same every round", "slots": {"WR": 3, "FLEX": 2, "K": 0, "BENCH": 4}}
TWELVE = {"teams": 12, "place": 5, "slots": {"QB": 2, "TE": 1, "BENCH": 6}}


class Both(World):
    """The two tabs together; the entries are those of ``Draft.tabs``."""

    def __init__(self, files, rules) -> None:  # noqa: F811
        super().__init__(files, rules, draft.TAB, Draft)
        self.made = nba_tabs.Tabs(self.present.shop.strings, book.Styles(), self.present.calc, tabs=[draft.TAB, draft_board.TAB])
        self.cells = {t: {f"{col_letter(c)}{r}" for r, row in self.made.grids[t].cells.items() for c, (v, _) in row.items() if isinstance(v, book.F) and not constant(v.text)} for t in (DAY, BOARD)}

    def boxes(self, my={}, gone={}, own={}, teams=10, place=1, order="Snake", slots={}, view=VIEWS[0]) -> dict[str, object]:
        code = {"D/ST": "DST"}
        return {**{f"nbd_my{i}": v for i, v in my.items()}, **{f"nbd_gone{i}": v for i, v in gone.items()}, "nbd_teams_box": teams, "nbd_place_box": place, "nbd_order_box": order, "nbo_view": view,
                **{f"nbd_slot_{code.get(p, p)}": n for p, n in slots.items()}, **{f"nbo_{k}{i}": v for i, e in own.items() for k, v in e.items()}}

    def look(self, world: str, **picks) -> dict[str, dict[str, object]]:
        if self.loaded != world:
            self.load(world)
        self.all = self.made.values(self.boxes(**picks))
        for tab, want in zip((DAY, BOARD), self.truth[world].tabs(**picks)):
            got = self.all[tab]
            wrong = [f"{ref}: {got.get(ref)!r}, expected {want.get(ref)!r}" for ref in sorted(self.cells[tab] | set(want)) if not equal(got.get(ref), want.get(ref))]
            assert not wrong, f"{world}, {tab}, {picks}: {len(wrong)} cells\n" + "\n".join(wrong[:15])
        return self.all

    def colors(self) -> dict[str, dict[str, list[str]]]:
        shop, out = self.made.shop, {}
        names = {}
        for n in ("nbd_ok", "nbd_turn", "nbd_before", "nbd_cost"):
            sheet, column, row = re.fullmatch(r"'(.+)'!\$([A-Z]+)\$(\d+)", shop.names[n]).groups()
            v = self.all[sheet][column + row]
            names[n] = str(v).upper() if isinstance(v, bool) else f'"{v}"' if isinstance(v, str) else v
        for tab in (DAY, BOARD):
            found = shown_looks(self.made.pages[tab], {**self.all, "names": names})
            out[tab] = {ref: [shop.st.extra_dxfs[d - len(book.DXFS)] for d in on] for ref, on in found.items()}
        return out


@pytest.fixture(scope="module")
def both(files, rules):  # noqa: F811
    return Both(files, rules)


def play(truth: Draft, picks: int, seed: int, **league) -> dict:
    """A draft up to a number of picks: I take what ``Take now`` says, the others one of the best eight."""
    draw, my, gone = random.Random(seed), {}, {}
    for _ in range(picks):
        day, _ = truth.tabs(my, gone, **league)
        if day["G4"] == "YOUR PICK NOW":
            my[len(my) + 1] = day["H8"]
        else:
            gone[len(gone) + 1] = draw.choice(truth.left[:8])["name"]
    return {"my": my, "gone": gone, **league}


# ---------------------------------------------------------------- 1. every cell
@pytest.mark.parametrize("world", ["today", "odd games", "week 1", "week 3", "playoffs", "before week 1", "no coming games"])
def test_every_cell_before_the_draft(both, world):
    both.look(world)


@pytest.mark.parametrize("picks, seed, view, league", [
    (3, 1, 1, {"place": 4}), (40, 2, 2, {"place": 10}), (75, 3, 5, {"place": 4}), (130, 4, 1, {"place": 7}), (160, 5, 0, {"place": 2}), (50, 6, 7, EIGHT), (95, 7, 1, TWELVE)])
def test_every_cell_during_a_draft(both, picks, seed, view, league):
    both.tables("today")
    entries = play(both.truth["today"], picks, seed, **league)
    both.look("today", **entries, view=VIEWS[view])


def test_the_whole_draft_gives_a_full_lineup(both):
    """All 16 rounds with the first name of ``Take now``: nothing stays open, and there is one kicker and two D/STs at most."""
    both.tables("today")
    for place in (1, 6, 10):
        entries = play(both.truth["today"], 160, place, place=place)
        day = both.truth["today"].tabs(**entries)[0]
        assert len(entries["my"]) == 16 and "OPEN" not in day.values() and day["P4"] == "nothing: all slots are filled"
        positions = [day[f"D{r}"] for r in range(8, 24)]
        assert positions.count("K") == 1 and positions.count("D/ST") <= 2 and set(positions) == set(ORDER)


        assert abs(positions.count("RB") - positions.count("WR")) <= 2


@pytest.mark.parametrize("place", [1, 5, 10])
def test_a_practice_draft_with_my_own_players_only(both, place):
    """Nobody types the other teams. Every turn is the next one of my turns, the stars do not wait for me until the last rounds, and the team is balanced."""
    both.tables("today")
    truth, my = both.truth["today"], {}
    for n in range(1, 17):
        day = truth.tabs(my, place=place)[0]
        assert day["N4"] == f"{n - 1} of 16 players"
        my[n] = day["H8"]
        if n in (1, 2, 9, 16):
            assert both.look("today", my=my, place=place)[DAY]["B5"].startswith("◄ ") or place == n == 1
    values = [next(m["value"] for m in truth.men if m["name"] == name) for name in my.values()]
    assert max(values[7:]) < min(values[:3])
    team = [next(m for m in truth.men if m["name"] == name) for name in my.values()]
    assert min(m["n1"] + m["n0"] for m in team) >= 3 and min(m["pts"] for m in team) >= 5      # nobody is offered because he hardly played
    count = [truth.tabs(my, place=place)[0][f"D{r}"] for r in range(8, 24)].count
    order = [truth.tabs(my, place=place)[0][f"D{r}"] for r in range(8, 24)]
    assert set(order[:7]) == {"QB", "RB", "WR", "TE"} and min(order[:7].count("RB"), order[:7].count("WR")) >= 2      # a whole lineup first
    assert abs(count("RB") - count("WR")) <= 1 and count("QB") <= 2 and count("TE") <= 2 and count("K") == 1


# ---------------------------------------------------------------- 2. wrong and own entries
def test_wrong_names(both):
    both.tables("today")
    best = [m["name"] for m in both.truth["today"].pool({}, {"QB": 1, "RB": 2, "WR": 2, "TE": 1, "D/ST": 1, "K": 1, "FLEX": 1}, 10) if m["value"] and m["value"] > 60][:6]
    entries = {"my": {1: f"  {best[0].lower()} ", 3: "Nobody At All", 4: best[0], 5: "*"}, "gone": {1: best[1], 40: best[1].upper(), 100: best[2], 216: "Who?", 7: best[0], 9: best[3].replace(" ", "\xa0")}}
    got = both.look("today", **entries, place=3)
    assert [got[DAY][f"D{r}"] for r in (8, 10, 11, 12)][1:] == ["◄ ?", "◄ twice", "◄ ?"]
    looks = both.colors()
    red = {ref for ref, on in looks[DAY].items() if any(map(bad, on))}
    assert red & {f"{a}{r}" for a in "PQRSTU" for r in range(8, 44)} == {"P8", "Q11", "U43", "P14"}          # the same name in both lists, too


def test_own_entries(both):
    both.tables("today")
    truth = both.truth["today"]
    truth.tabs()
    first, second = truth.left[0]["name"], truth.left[1]["name"]
    absent = next(n for n, g in truth.players.items() if g[0]["season"] < truth.base - 1)                     # not in the list: a new name
    own = {1: {"name": "New Rookie", "pos": "RB", "pts": 45.5}, 2: {"name": first, "out": "x"}, 3: {"name": second, "pts": 3}, 4: {"name": "No Position", "pts": 10}, 5: {"name": "No Points", "pos": "WR"},
           6: {"name": "Twice", "pos": "QB", "pts": 20}, 8: {"name": "twice ", "pos": "QB", "pts": 30}, 9: {"name": truth.left[2]["name"]}, 10: {"name": "Gone", "out": "x"}, 12: {"name": absent, "pos": "TE", "pts": 25}}
    got = both.look("today", own=own)
    assert got[BOARD]["C9"] == "New Rookie" and got[DAY]["H8"] == "New Rookie" and first not in [got[BOARD].get(f"C{r}") for r in range(9, 49)]
    both.look("today", own=own, my={1: "new rookie"}, gone={1: second, 2: "Twice"}, view="tE")


# ---------------------------------------------------------------- 3. colors, and tabs that are gone
def test_colors_of_a_turn(both):
    both.tables("today")
    entries = play(both.truth["today"], 23, 9, place=4)
    for picks, mine in ((entries, True), ({**entries, "gone": {k: v for k, v in entries["gone"].items() if k < 21}}, False)):
        got, looks = both.look("today", **picks), both.colors()
        green = {ref for ref, on in looks[DAY].items() if any(map(good, on))}
        assert (got[DAY]["G4"] == "YOUR PICK NOW") == mine == ("G4" in green) == ("H8" in green)
        costs = {r: got[DAY][f"M{r}"] for r in range(23, 29) if got[DAY][f"I{r}"] in ("a starter", "FLEX") and got[DAY][f"M{r}"]}
        assert {ref for ref in green if ref[0] == "M"} == {f"M{max(costs, key=costs.get)}"}
        red = {ref for ref, on in looks[DAY].items() if any(map(bad, on))}
        assert {f"C{r}" for r in range(29, 41) if got[DAY][f"C{r}"] == "OPEN"} == {ref for ref in red if ref[0] == "C"}


@pytest.mark.parametrize("gone", [DAY, BOARD])
def test_either_tab_may_be_deleted(both, monkeypatch, gone):
    """Excel writes #REF! in place of every cell of a deleted tab. The other tab then shows the usual league, and no error."""
    want = both.look("today")
    monkeypatch.setattr(draft, "day" if gone == DAY else "board", lambda row, col: "NA()")
    made = nba_tabs.Tabs(both.present.shop.strings, book.Styles(), both.present.calc, tabs=[draft.TAB, draft_board.TAB])
    other = BOARD if gone == DAY else DAY
    got = made.values()[other]
    assert {k: v for k, v in got.items() if not equal(v, want[other][k])} == {}


def test_nothing_else_reads_a_draft_tab():
    """So the reader can delete both."""
    from nflpipe.config import load_config
    from test_one_screens import NFL
    parts = book.build_parts(load_config(NFL / "02-config"), None)
    sheets = {n: parts[f"xl/worksheets/sheet{i}.xml"] for n, i in re.findall(r'<sheet name="([^"]+)" sheetId="(\d+)"', parts["xl/workbook.xml"])}
    for name, xml in sheets.items():
        if not name.startswith((DAY, BOARD)):
            formulas = " ".join(["".join(x) for x in re.findall(r"<f[^>]*>([^<]*)</f>|<formula\d?>([^<]*)<", xml)])
            assert not re.search(rf"{DAY}|{BOARD}|\bnb[do]_", formulas), name
