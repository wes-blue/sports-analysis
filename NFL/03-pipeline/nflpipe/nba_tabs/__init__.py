"""The tabs that copy the look and the way of working of the NBA workbook (D-070, D-071).

``shared.py`` begins with a guide for the next builder. A module of ``MODULES`` that is in this folder becomes a tab; one that is
not is skipped. The tabs read the tables and the hidden tab ``Lists``; they change nothing there. Their names and order are in ``tab_names.py``.
"""

from __future__ import annotations

import re
from datetime import date
from importlib import import_module
from importlib.util import find_spec
from typing import NamedTuple

from .. import one_screens as screens
from .. import one_workbook as book
from ..export_xlsx import col_letter
from . import charts
from .shared import SHARED, Engine, Page, Shop, Tab, lists

MODULES = ("matchup", "props", "props_team", "milestones", "trends", "player", "fantasy", "draft", "draft_board")


def registered() -> list[Tab]:
    return [import_module(f"{__name__}.{m}").TAB for m in MODULES if find_spec(f"{__name__}.{m}")]


class Built(NamedTuple):
    sheets: dict[str, str]                               # visible tab or hidden sheet: worksheet XML; one with charts has rId1 for its drawing
    hidden: list[str]
    drawings: dict[str, tuple[str, list[str]]]           # tab: drawing XML (rId1, rId2 ... for the charts) and the chart XML
    names: dict[str, str]                                # defined name: what it refers to


class Tabs:
    """The new tabs with their formulas; ``values`` works them out for any choice in their yellow cells."""

    def __init__(self, strings, st: book.Styles, present: screens.Calculator, picks: dict[str, object] | None = None, tabs: list[Tab] | None = None) -> None:
        """``present``: the calculator of the present tabs, with tables loaded. ``picks``: other entries for yellow cells, by name."""
        self.tabs = registered() if tabs is None else tabs
        shop = self.shop = Shop(strings, st, picks or {})
        lists(shop)
        self.pages: dict[str, Page] = {}
        for tab in self.tabs:
            page = self.pages[tab.name] = Page(shop, tab)
            tab.write(page)
            page.navigation()
        both = set(shop.names) & set(present.names)
        if both:
            raise ValueError(f"names that present tabs have: {sorted(both)}")
        grids = {**{n: p.grid for n, p in self.pages.items()}, **{n: c.grid for n, c in shop.calcs.items()}}
        cells = {n: {(r, c): v for r, row in g.cells.items() for c, (v, _) in row.items() if v is not None} for n, g in grids.items()}
        for n, sheet in cells.items():
            for (r, c), v in sheet.items():
                if isinstance(v, book.F) and len(v.text) > 8000:
                    raise ValueError(f"the formula in {n}!{col_letter(c)}{r} is too long for Excel: {len(v.text)}")
        self.grids, self.present = grids, present
        self.calc = Engine({**present.cells, **cells}, {**present.names, **shop.names}, {k: f for t in self.tabs for k, f in t.functions.items()})
        self.load()

    def load(self, data: dict[str, list[list]] | None = None, rules: dict[str, object] | None = None, today: date | None = None) -> None:
        """Other tables, as ``one_screens.Screens.load``; without ``data``: what the present tabs have loaded."""
        if data is None:
            for part in ("given", "today", "tables", "refs"):
                setattr(self.calc, part, getattr(self.present, part))
            self.calc.refs = {}
            self.calc.values = dict(self.present.values)
        else:
            built = data["About"][0][3] if data["About"] else "2017-01-01"
            self.calc.load(data, rules or (screens.UP_TO_DATE if data["PlayerGames"] else screens.NO_NUMBERS), today or date.fromisoformat(built[:10]))
        self.calc.hits.clear()

    def values(self, picks: dict[str, object] | None = None) -> dict[str, dict[str, object]]:
        """Tab or hidden sheet: cell: value. ``picks``: entries for yellow cells by name, for example {"nbm_away": "KC Chiefs"}."""
        calc, changed = self.calc, {}
        for name, v in (picks or {}).items():
            tab, ref = self.shop.boxes[name]
            letters, r = re.fullmatch(r"([A-Z]+)(\d+)", ref).groups()
            key = int(r), book._col(letters)
            changed[tab, key] = calc.cells[tab].get(key)
            calc.cells[tab][key] = v
        moving = {n for n in self.grids if n != SHARED}                     # Player Lists and Lists do not depend on the yellow cells
        calc.values = {k: v for k, v in calc.values.items() if k[0] not in moving}
        calc.sorted.clear()
        calc.busy.clear()
        try:
            return {n: {f"{col_letter(c)}{r}": calc.cell(n, r, c) for c, r in sorted((c, r) for r, c in calc.cells[n])} for n in self.grids}
        finally:
            for (tab, key), v in changed.items():
                calc.cells[tab][key] = v


def build(strings, st: book.Styles, present: screens.Calculator, picks: dict[str, object] | None = None, tabs: list[Tab] | None = None) -> Built:
    made = Tabs(strings, st, present, picks, tabs)
    values = made.values()
    for n, grid in made.grids.items():
        for r, row in grid.cells.items():
            for c, (v, style) in row.items():
                if isinstance(v, book.F):
                    row[c] = (book.F(v.text, values[n][f"{col_letter(c)}{r}"]), style)
    sheets = {n: p.xml() for n, p in made.pages.items()} | {n: c.xml() for n, c in made.shop.calcs.items()}
    drawings = {n: (charts.drawing_xml(p.charts), [charts.chart_xml(c, values) for _, _, c in p.charts]) for n, p in made.pages.items() if p.charts}
    return Built(sheets, list(made.shop.calcs), drawings, made.shop.names)
