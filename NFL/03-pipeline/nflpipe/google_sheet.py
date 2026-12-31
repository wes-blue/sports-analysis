"""Experiment: the one workbook for Google Sheets. It turns the built Excel file into one that Google Sheets can import, and writes
the refresh script (Apps Script) that takes the place of Power Query.

    python -m nflpipe.google_sheet <workbook.xlsx> --out <folder>

What Google Sheets does not have, and what stands in for it:

* tables and their column names in formulas: plain ranges such as ``PlayerGames!$A$2:$A$70979``. The refresh script makes the
  sheets longer by adding rows inside these ranges, so that the formulas follow;
* names that are formulas: every name is written out; a drop-down list gets a column on the hidden sheet ``Sheet lists``;
* highlights that read another sheet: ``INDIRECT``;
* borders in highlights: the safer step on Player Milestones gets a light fill;
* Power Query: ``google_sheet.gs``, which calculates the same tables as ``one_tables.py``.

Standard library only.
"""

from __future__ import annotations

import argparse
import html
import io
import re
import sys
import zipfile
from pathlib import Path

from . import one_workbook
from .export_xlsx import col_letter

LISTS, INFO = "Sheet lists", "Sheet info"
LOADED = ("PlayerGames", "PlayerSeasons", "TeamGames", "DefenseRanks", "Upcoming", "About")
SAFER_FILL = "FFD9D2E9"
TEXTS = [(a.replace(">", mark), c.replace(">", mark)) for mark in (">", "&gt;") for a, c in (
    ("To read the error again: Data > Queries & Connections, then point at the query with the triangle.".replace("&", "&amp;"), "To read the error again: the menu NFL > Refresh data shows it at the bottom right."),
    ("Wait until the line at the bottom of Excel no longer shows a refresh.", "Wait until the message at the bottom right says Done."),
    ("only in Excel on a computer, with internet", "in Google Sheets on a computer, with internet"),
    ("Yellow bar \"Protected View\" at the top? Click Enable Editing. On a phone: open it in the Excel app, tap Edit.", "\"View only\" at the top? Make your own copy: File > Make a copy."),
    ("Yellow bar at the top? Click Enable Editing, then Enable Content.", "The first time, Google asks for your permission: choose your account and allow it."),
    ("if Excel is still loading, wait", "if it is still loading, wait"), ("Otherwise wait until Excel has finished", "Otherwise wait until it has finished"),
    ("Data > Refresh All", "NFL > Refresh data"))]
_PARTS = re.compile(r"(\"(?:[^\"]|\"\")*\"|'(?:[^']|'')*'!)")


def _esc(text: str) -> str:
    return html.escape(text, quote=False)


def _quoted(sheet: str) -> str:
    return sheet if re.fullmatch(r"[A-Za-z_]+", sheet) else "'" + sheet.replace("'", "''") + "'"


class Book:
    """The parts of the workbook that the change needs."""

    def __init__(self, path: Path):
        with zipfile.ZipFile(path) as z:
            self.parts = {n: z.read(n) for n in z.namelist()}
        workbook = self.text("xl/workbook.xml")
        ids = {}
        for tag in re.findall(r"<Relationship [^>]*>", self.text("xl/_rels/workbook.xml.rels")):
            ids[re.search(r'Id="([^"]+)"', tag)[1]] = "xl/" + re.search(r'Target="([^"]+)"', tag)[1].removeprefix("/xl/")
        self.sheets = {html.unescape(re.search(r' name="([^"]+)"', tag)[1]): ids[re.search(r'r:id="([^"]+)"', tag)[1]]
                       for tag in re.findall(r"<sheet [^>]*>", workbook)}
        self.names = {n: html.unescape(v) for n, v in re.findall(r'<definedName name="([^"]+)"[^>]*>([^<]*)<', workbook) if not n.startswith("_xlnm")}
        self.tables = {}                             # name: (sheet, first column, header row, last row, columns)
        for sheet, part in self.sheets.items():
            rels = part.replace("worksheets/", "worksheets/_rels/") + ".rels"
            for target in re.findall(r'Target="\.\./tables/([^"]+)"', self.text(rels)) if rels in self.parts else ():
                table = self.text("xl/tables/" + target)
                name, ref = re.search(r' displayName="([^"]+)"', table)[1], re.search(r' ref="([A-Z]+)(\d+):[A-Z]+(\d+)"', table)
                columns = [html.unescape(c) for c in re.findall(r'<tableColumn [^>]*?name="([^"]+)"', table)]
                self.tables[name] = (sheet, _number(ref[1]), int(ref[2]), int(ref[3]), columns)

    def text(self, part: str) -> str:
        return self.parts[part].decode("utf-8")


def _number(letters: str) -> int:
    n = 0
    for c in letters:
        n = 26 * n + ord(c) - 64
    return n


class Rewrite:
    def __init__(self, book: Book):
        self.book, self.done = book, {}
        self.structured = re.compile(r"(?<![\w.])(" + "|".join(book.tables) + r")\[((?:[^\[\]]|\[[^\]]*\])*)\]")
        self.named = re.compile(r"(?<![\w.!$\[])(" + "|".join(sorted(map(re.escape, book.names), key=len, reverse=True)) + r")(?![\w.(!\[])")

    def _table(self, m: re.Match) -> str:
        sheet, start, header, last, columns = self.book.tables[m[1]]
        inside = m[2]
        rows = (header, header) if "[#Headers]" in inside else (header + 1, last)
        picked = [c for c in re.findall(r"\[([^\]]+)\]", inside) if not c.startswith("#")] or [inside]
        first, end = (start + columns.index(c) for c in (picked[0], picked[-1]))
        a, b = f"${col_letter(first)}${rows[0]}", f"${col_letter(end)}${rows[1]}"
        return f"{_quoted(sheet)}!{a}" + ("" if a == b else f":{b}")

    def formula(self, text: str) -> str:
        """``text`` without table columns and without names. What stands between quotation marks stays."""
        if text in self.done:
            return self.done[text]
        out = []
        for i, part in enumerate(_PARTS.split(text)):
            if i % 2 == 0:
                part = self.structured.sub(self._table, part)
                part = self.named.sub(lambda m: self.formula(self.book.names[m[1]]), part)
            out.append(part)
        self.done[text] = "".join(out)
        return self.done[text]

    def highlight(self, text: str, sheet: str) -> str:
        """A rule of a highlight: another sheet can only be read through INDIRECT."""
        own = _quoted(sheet) + "!"
        text = self.formula(text)

        def other(m: re.Match) -> str:
            return m[2] if m[1] + "!" == own else f'INDIRECT("{m[0]}")'
        return re.sub(r"('(?:[^']|'')+'|\b[A-Za-z_]+)!(\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}\$?\d+)?)", other, text)


def _cell(ref: str, formula: str | None = None, value: object = None) -> str:
    if formula:
        return f'<c r="{ref}"><f>{_esc(formula)}</f></c>'
    if isinstance(value, (int, float)):
        return f'<c r="{ref}"><v>{value}</v></c>'
    return f'<c r="{ref}" t="inlineStr"><is><t>{_esc(str(value))}</t></is></c>'


def _sheet(columns: list[list[str]]) -> bytes:
    rows = []
    for r in range(max(map(len, columns))):
        rows.append(f'<row r="{r + 1}">' + "".join(c[r] for c in columns if r < len(c)) + "</row>")
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f'<sheetData>{"".join(rows)}</sheetData></worksheet>').encode()


def _span(expression: str) -> int:
    """How many entries a list can have: the longest range in it."""
    return max((int(b) - int(a) + 1 for a, b in re.findall(r"\$[A-Z]+\$(\d+):\$[A-Z]+\$(\d+)", expression)), default=1)


def convert(path: Path) -> tuple[bytes, str]:
    """The workbook for Google Sheets, and the script."""
    book = Book(path)
    rewrite = Rewrite(book)
    lists: dict[str, tuple[str, int]] = {}                             # the formula of a list: its column on the sheet LISTS

    def choices(formula: str, sheet: str) -> str:
        """A drop-down list: a constant or a plain range as it is, everything else through the sheet LISTS."""
        if formula.startswith('"') or re.fullmatch(r"-?[\d.]+", formula):
            return formula
        text = rewrite.formula(formula)
        if re.fullmatch(r"(?:(?:'[^']+'|\w+)!)?\$?[A-Z]+\$?\d+(?::\$?[A-Z]+\$?\d+)?", text):
            return text
        text = re.sub(r"(?<![\w!$:'])(\$[A-Z]+\$\d+)", rf"{_quoted(sheet)}!\1", text) if sheet == "Trend Charts" and text.startswith("CHOOSE") else text
        if text not in lists:
            lists[text] = (col_letter(len(lists) + 1), _span(text))
        letter, n = lists[text]
        return f"'{LISTS}'!${letter}$2:${letter}${n + 1}"

    for sheet, part in book.sheets.items():
        xml = book.text(part)
        if sheet == "Checks":                                          # counts rows, and the ranges can end with empty ones
            xml = re.sub(r"\bROWS\((" + "|".join(LOADED) + r")\[(\w+)\]\)", r"COUNTA(\1[\2])", xml)
            xml = xml.replace('SUMPRODUCT(--((TeamGames[spread]="")+(TeamGames[total_line]="")&gt;0))', 'SUMPRODUCT((TeamGames[season]&lt;&gt;"")*((TeamGames[spread]="")+(TeamGames[total_line]="")&gt;0))')
        xml = re.sub(r"(<f[^>]*>)([^<]*)(</f>)", lambda m: m[1] + _esc(rewrite.formula(html.unescape(m[2]))) + m[3], xml)
        xml = re.sub(r"<cfRule.*?</cfRule>", lambda rule: re.sub(r"<formula>(.*?)</formula>", lambda m: f"<formula>{_esc(rewrite.highlight(html.unescape(m[1]), sheet))}</formula>", rule[0], flags=re.S), xml, flags=re.S)
        xml = re.sub(r"<formula([12])>(.*?)</formula\1>", lambda m: f"<formula{m[1]}>{_esc(choices(html.unescape(m[2]), sheet))}</formula{m[1]}>", xml, flags=re.S)
        xml = re.sub(r"<tableParts.*?</tableParts>|<tableParts[^>]*/>", "", xml, flags=re.S)
        for a, b in TEXTS:
            xml = xml.replace(a, b)
        book.parts[part] = xml.encode()
        rels = part.replace("worksheets/", "worksheets/_rels/") + ".rels"
        if rels in book.parts:
            book.parts[rels] = re.sub(r'<Relationship [^>]*?/relationships/(?:table|queryTable)"[^>]*?/>', "", book.text(rels)).encode()

    # The two hidden sheets
    columns = []
    for text, (letter, n) in lists.items():
        columns.append([_cell(f"{letter}1", value="List")] + [_cell(f"{letter}{k + 1}", f'IFERROR(INDEX({text},{k}),"")') for k in range(1, n + 1)])
    info = [[_cell("A1", value="Sheet")] + [_cell(f"A{i}", value=t) for i, t in enumerate(LOADED, 2)],
            [_cell("B1", value="Last row that the formulas read")] + [_cell(f"B{i}", value=book.tables[t][3]) for i, t in enumerate(LOADED, 2)],
            [_cell("C1", value="Written from")], [_cell("D1", value="Last refresh")]]
    workbook = re.sub(r"<definedNames>.*?</definedNames>", "", book.text("xl/workbook.xml"), flags=re.S)
    rels, types = book.text("xl/_rels/workbook.xml.rels"), book.text("[Content_Types].xml")
    top = max(map(int, re.findall(r'sheetId="(\d+)"', workbook)))
    for k, (name, data) in enumerate(((LISTS, columns), (INFO, info)), 1):
        file = f"sheetGoogle{k}.xml"
        book.parts["xl/worksheets/" + file] = _sheet(data)
        workbook = workbook.replace("</sheets>", f'<sheet name="{name}" sheetId="{top + k}" state="hidden" r:id="rIdGoogle{k}"/></sheets>')
        rels = rels.replace("</Relationships>", f'<Relationship Id="rIdGoogle{k}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/{file}"/></Relationships>')
        types = types.replace("</Types>", f'<Override PartName="/xl/worksheets/{file}" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
    # Power Query, its connections and the tables
    gone = re.compile(r"xl/(?:tables/|queryTables/|connections\.xml)|customXml/")
    for part in [p for p in book.parts if gone.match(p)]:
        del book.parts[part]
    rels = re.sub(r'<Relationship [^>]*?Target="(?:/?xl/)?(?:connections\.xml|\.\./customXml/[^"]*)"[^>]*?/>', "", rels)
    types = re.sub(r'<Override PartName="/(?:xl/tables/|xl/queryTables/|xl/connections\.xml|customXml/)[^>]*?/>', "", types)
    book.parts["xl/workbook.xml"], book.parts["xl/_rels/workbook.xml.rels"], book.parts["[Content_Types].xml"] = workbook.encode(), rels.encode(), types.encode()
    if "_rels/.rels" in book.parts:
        book.parts["_rels/.rels"] = re.sub(r'<Relationship [^>]*?customXml[^>]*?/>', "", book.text("_rels/.rels")).encode()
    strings = book.text("xl/sharedStrings.xml")
    for a, b in TEXTS:
        strings = strings.replace(a, b)
    book.parts["xl/sharedStrings.xml"] = strings.encode()
    styles = book.text("xl/styles.xml")
    fill = f'<fill><patternFill patternType="solid"><fgColor rgb="{SAFER_FILL}"/><bgColor rgb="{SAFER_FILL}"/></patternFill></fill>'
    styles = re.sub(r"<dxf>(?:(?!</dxf>).)*</dxf>", lambda m: m[0].replace("<border>", fill + "<border>", 1) if 'style="dashed"' in m[0] and "<fill>" not in m[0] else m[0], styles, flags=re.S)
    book.parts["xl/styles.xml"] = styles.encode()

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in book.parts.items():
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
    return out.getvalue(), script(book)


def script(book: Book) -> str:
    """``google_sheet.gs`` with the addresses of this workbook."""
    address = lambda name: book.names[name].split("!")[1].replace("$", "")
    sheet, start, header, last, columns = book.tables["tblRules"]
    fill = {"@@BASE@@": one_workbook.MAIN_BASE.removesuffix("workbook/"), "@@RULES_SHEET@@": sheet, "@@RULES_TABLE@@": f"{col_letter(start)}{header}:{col_letter(start + len(columns) - 1)}{last}",
            "@@RULES_CHOICE@@": address("Rules_Choice").split(":")[0], "@@INFO@@": INFO}
    text = (Path(__file__).parent / "google_sheet.gs").read_text(encoding="utf-8")
    for k, v in fill.items():
        assert text.count(k) == 1, k
        text = text.replace(k, v)
    return text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    options = parser.parse_args(argv)
    data, text = convert(options.workbook)
    title = options.workbook.stem.replace("NFL-Analysis-", "NFL-Analysis-Google-Sheets-")
    options.out.mkdir(parents=True, exist_ok=True)
    (options.out / f"{title}.xlsx").write_bytes(data)
    (options.out / "Refresh-script.txt").write_text(text, encoding="utf-8")
    print(f"wrote {title}.xlsx ({len(data):,} bytes) and Refresh-script.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
