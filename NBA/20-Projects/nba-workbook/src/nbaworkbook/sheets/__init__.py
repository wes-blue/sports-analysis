"""The sheets of the workbook, written with XlsxWriter: one module per analysis sheet.

Formulas are classic ones only (AVERAGEIFS, COUNTIFS, INDEX, MATCH, LARGE), so Excel 2019 can calculate them.
They look columns up by header, so a scoring set that is added or renamed does not break them. Every formula
carries the text it shows before the first refresh.

To add a sheet: write a module with a `SHEET = Sheet(...)` (see style.py) and put it in SHEETS below.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import xlsxwriter

from .. import VERSION
from ..queries import Query
from . import data, dictionary, draft, draft_views, fantasy, lists, matchup, matchup_props, milestones, names, player, props, start, tonight, tonight_milestones, trends
from .style import Page, Sheet

SHEETS = [start.SHEET, player.SHEET, matchup.SHEET, matchup_props.SHEET, milestones.SHEET, tonight.SHEET, tonight_milestones.SHEET, props.SHEET,
          trends.SHEET, fantasy.SHEET, draft.SHEET, *draft_views.SHEETS, dictionary.SHEET, fantasy.CALCULATIONS, draft.CALCULATIONS]


class Book:
    def __init__(self, path: Path, queries: list[Query], rows: dict[str, list[list]] | None = None,
                 picks: dict[str, object] | None = None, sheets: list[Sheet] = SHEETS) -> None:
        """`rows`, `picks` and `sheets` are for the tests: data for the tables, other values for the yellow cells, and
        a sheet more."""
        self.wb = xlsxwriter.Workbook(str(path))
        self.wb.set_properties({"title": f"NBA-Analysis {VERSION}", "author": "NBA-Analysis", "company": "",
                                "comments": "Data: SportsDataverse, CC BY 4.0", "created": datetime(2026, 1, 1)})
        self.queries, self.sheets, self.picks, self.areas, self._formats = queries, sheets, picks or {}, {}, {}
        self.scoring = [c[3:-3] for q in queries if q.name == "PlayerSeasons" for c in q.columns if c.startswith("fp_")]
        pages = [Page(self, self.wb.add_worksheet(s.name)) for s in sheets]
        tables = [Page(self, self.wb.add_worksheet(q.name)) for q in queries]
        helpers = Page(self, self.wb.add_worksheet("Lists"))
        for q, page in zip(queries, tables):
            data.write(page, q, (rows or {}).get(q.name, []))
        typed = [t for s in sheets for t in s.typed]
        lists.write(helpers, [*lists.shared_columns(self.scoring), *names.columns(typed), *(c for s in sheets for c in s.columns)],
                    [*lists.shared_values(self.scoring), *(v for s in sheets for v in s.values)])
        names.write(helpers, typed)
        for sheet, page in zip(sheets, pages):
            sheet.write(page)
            page.ws.hide_gridlines(2)
            page.ws.set_tab_color(sheet.tab)
            page.ws.set_landscape()
            page.ws.fit_to_pages(1, 0)
        pages[0].ws.activate()
        self.wb.close()

    def fmt(self, **options):
        key = tuple(sorted(options.items()))
        if key not in self._formats:
            self._formats[key] = self.wb.add_format({"font_name": "Calibri", "font_size": 11, **options})
        return self._formats[key]

    def area(self, head: str) -> list:
        """The cells of a column or value on the Lists sheet, as a chart needs them."""
        return ["Lists", *self.areas[head]]
