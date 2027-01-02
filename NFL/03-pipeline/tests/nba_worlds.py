"""For the tests of the tabs of nba_tabs/: the tables at several times of the year, and one new tab with its formulas."""

from __future__ import annotations

import re
from datetime import date

from nflpipe import tab_names
from nflpipe import nba_tabs, one_screens as screens, one_tables as tables, one_workbook as book
from nflpipe.export_xlsx import col_letter
from nflpipe.nba_tabs import shared
from test_nba_matchup import shown_looks
from test_one_screens import constant, equal, odd_games, until

WORLDS = ("today", "odd games", "week 1", "week 3", "playoffs", "before week 1", "no coming games")


class World:
    """``see(world, **picks)`` gives the values of the tab after a comparison of every formula with the oracle.

    ``oracle(data, columns, today)`` makes the truth; its ``tab(**picks)`` gives cell: value for every formula of the tab."""

    def __init__(self, files, rules, tab: shared.Tab, oracle) -> None:
        self.files, self.rules, self.tab, self.oracle = files, rules, tab, oracle
        self.data: dict[str, dict] = {}
        self.truth: dict[str, object] = {}
        styles = book.Styles()
        self.present = screens.Screens(book.rw.Strings(), styles, book.Looks(styles), [*book.FRONT_TABS, tab_names.SCORING, tab_names.GLOSSARY, tab_names.CHECKS], self.tables("today"))
        self.made = nba_tabs.Tabs(self.present.shop.strings, book.Styles(), self.present.calc, tabs=[tab])
        self.loaded = "today"
        self.formulas = {f"{col_letter(c)}{r}" for r, row in self.made.grids[tab.name].cells.items() for c, (v, _) in row.items() if isinstance(v, book.F) and not constant(v.text)}

    def tables(self, world: str) -> dict:
        if world not in self.data:
            latest = self.files.about["data_season"]
            cut = {"today": lambda: self.files, "week 15": lambda: until(self.files, 2026, 15), "odd games": lambda: odd_games(self.files), "week 1": lambda: until(self.files, latest, 1), "week 3": lambda: until(self.files, latest, 3),
                   "playoffs": lambda: until(self.files, latest - 1, 19), "before week 1": lambda: until(self.files, latest - 1, 22),
                   "no coming games": lambda: until(self.files, latest - 1, 22, coming=False)}[world]()
            data = self.data[world] = tables.build(cut, self.rules)
            self.truth[world] = self.oracle(data, tables.COLUMNS, date.fromisoformat(data["About"][0][3][:10]))
        return self.data[world]

    def load(self, world: str, **more) -> None:
        self.made.load(self.tables(world), **more)
        self.loaded = None if more else world

    def all_values(self, world: str, **picks) -> dict[str, dict[str, object]]:
        if self.loaded != world:
            self.load(world)
        return self.made.values({f"{self.tab.prefix}_{k}": v for k, v in picks.items()})

    def see(self, world: str, **picks) -> dict[str, object]:
        got = self.all_values(world, **picks)[self.tab.name]
        want = self.truth[world].tab(**picks)
        wrong = [f"{ref}: {got.get(ref)!r}, expected {want.get(ref)!r}" for ref in sorted(self.formulas | set(want)) if not equal(got.get(ref), want.get(ref))]
        assert not wrong, f"{world}, {picks}: {len(wrong)} cells\n" + "\n".join(wrong[:15])
        return got

    def looks(self, values: dict[str, dict[str, object]], *names: str) -> dict[str, list[str]]:
        """Cell: the conditional looks that are on, first one first. ``names``: those that the rules read."""
        shop, page = self.made.shop, self.made.pages[self.tab.name]

        def single(name: str):
            sheet, column, row = re.fullmatch(r"'(.+)'!\$([A-Z]+)\$(\d+)", shop.names[name]).groups()
            v = values[sheet][column + row]
            return str(v).upper() if isinstance(v, bool) else v
        found = shown_looks(page, {**values, "names": {n: single(n) for n in names}})
        return {ref: [shop.st.extra_dxfs[d - len(book.DXFS)] for d in on] for ref, on in found.items()}


def grey(look: str) -> bool:
    return "<i/>" in look and shared.argb(shared.GREY) in look


def good(look: str) -> bool:
    return shared.argb(shared.GOOD[0]) in look


def bad(look: str) -> bool:
    return shared.argb(shared.BAD[0]) in look
