"""Conditional formats, calculated: LibreOffice cannot tell which ones show, so a sheet of their own repeats every rule for
every cell as an ordinary formula."""

from __future__ import annotations

import re
from pathlib import Path

import openpyxl
from openpyxl.formula.translate import Translator
from openpyxl.utils import range_boundaries

from nbaworkbook.sheets.style import Page, Sheet

ANALYSIS = ("Player", "Matchup", "Trends")


def _drawn(look) -> frozenset[str]:
    """The lines a rule draws: the kinds of its border, such as "dashed", and "underline". White ones only hide others."""
    sides = [getattr(look.border, side) for side in ("left", "right", "top", "bottom")] if look.border else []
    seen = [side.style for side in sides if side and side.style and not (side.color and side.color.rgb == "FFFFFFFF")]
    return frozenset(seen + ["underline"] * bool(look.font and look.font.u))


def rules(book: Path, names=ANALYSIS, last_row: int = 200) -> list[tuple[str, str, str, tuple]]:
    """Sheet, cell, formula, look (fill, number format, slanted, lines, color of the text): in the order in which Excel lets the rules win."""
    found, loaded = [], openpyxl.load_workbook(book)
    for name in names:
        ws = loaded[name]
        listed = [(rule.priority, str(area.sqref), rule) for area in ws.conditional_formatting for rule in area.rules if rule.type == "expression"]
        for _, area, rule in sorted(listed, key=lambda r: r[0]):
            left, top, right, bottom = range_boundaries(area)
            first = ws.cell(top, left).coordinate
            look = rule.dxf.fill.bgColor.rgb[2:] if rule.dxf.fill else None, rule.dxf.numFmt.formatCode if rule.dxf.numFmt else None, bool(rule.dxf.font and rule.dxf.font.i), _drawn(rule.dxf), rule.dxf.font.color.rgb[2:] if rule.dxf.font and rule.dxf.font.color else None
            for row in range(top, min(bottom, last_row) + 1):
                for col in range(left, right + 1):
                    cell = ws.cell(row, col).coordinate
                    formula = Translator("=" + rule.formula[0].lstrip("="), first).translate_formula(cell)
                    found.append((name, cell, re.sub(r"(?<![\w!\"$])\$?[A-Z]{1,3}\$?\d+(?![\w(])", lambda m: f"'{name}'!{m.group()}", formula), look))
    return found


def sheet(found: list[tuple[str, str, str, tuple]]) -> Sheet:
    def write(page: Page) -> None:
        for r, (_, _, formula, _) in enumerate(found):
            page.write(r, 0, (f"=IF(IFERROR({formula[1:]},FALSE),1,0)", 0))
    return Sheet("Marks", "", write)


def shown(book, found) -> dict[tuple[str, str], dict]:
    """The look of every marked cell: the fill and the number format of the first rule that is true and has one,
    whether one makes it slanted, and the lines that any of them draws."""
    looks: dict[tuple[str, str], dict] = {}
    for r, (name, cell, _, (fill, form, slanted, drawn, _)) in enumerate(found, start=1):
        if book["Marks"].cell(r, 1).value == 1:
            look = looks.setdefault((name, cell), {})
            if fill:
                look.setdefault("fill", fill)
            if form:
                look.setdefault("format", form)
            if slanted:
                look["slanted"] = True
            if drawn:
                look["drawn"] = look.get("drawn", frozenset()) | drawn
    return looks
