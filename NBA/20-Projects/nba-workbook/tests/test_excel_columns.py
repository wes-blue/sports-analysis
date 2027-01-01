"""Where Excel does not calculate as LibreOffice does, which runs the other tests: with whole columns, and in a circle.

Excel hands a whole column to a function like ROUND, which takes one value, only directly inside SUMPRODUCT or in an array
formula. Anywhere else, even in SUMPRODUCT(SMALL(ROUND(column))), the function gets the cell of the same row: no error, only
wrong numbers. Workbook 1.002.00 listed the wrong players that way.

A formula may not name a range with its own cell in it, nor one with a cell that depends on it. Even when INDEX takes another
cell from that range, Excel may see a circle, warn the person and show 0.
"""

import re
from collections import Counter, defaultdict
from graphlib import CycleError, TopologicalSorter

import openpyxl
import pytest
from openpyxl.formula.tokenizer import Token, Tokenizer
from openpyxl.utils import range_boundaries
from openpyxl.worksheet.formula import ArrayFormula

from nbaworkbook.__main__ import build
from nbaworkbook.sheets.names import ACTIVE, EVERYONE, FORMULAS

ALL = range(99)
# The arguments that may be a whole column, counted from 0
COLUMNS = {**dict.fromkeys(("SUM", "MIN", "MAX", "COUNT", "COUNTA", "AVERAGE", "AND", "OR", "ROWS", "COLUMNS", "ROW", "COLUMN", "SUMPRODUCT", "MMULT"), ALL),
           "INDEX": [0], "MATCH": [1], "SMALL": [0], "LARGE": [0], "COUNTIF": [0], "SUMIF": [0, 2], "COUNTIFS": range(0, 99, 2),
           "AVERAGEIFS": [0, *range(1, 99, 2)], "SUMIFS": [0, *range(1, 99, 2)], "_XLFN.MAXIFS": [0, *range(1, 99, 2)], "_XLFN.MINIFS": [0, *range(1, 99, 2)],
           "_XLFN.TEXTJOIN": range(2, 99)}
FREE = ("SUMPRODUCT", "MMULT")                  # each argument, with the functions in it, is calculated for the whole column
NEVER = ("IF", "IFERROR", "CHOOSE")             # but not these


class Reader:
    """Reads one formula and collects what Excel would calculate for one row only."""

    def __init__(self, formula: str, wide_names: set[str], cell: bool = True) -> None:
        self.tokens, self.at, self.names, self.faults = [t for t in Tokenizer(formula).items if t.type != Token.WSPACE], 0, wide_names, []
        if self.expression("cell")[0] and cell:
            self.faults.append("a column in one cell")

    def wide(self, text: str) -> bool:
        cells = text.replace("$", "").split("!")[-1].split(":")
        return "[" in text or len(cells) == 2 and (cells[0] != cells[1] or not re.search(r"[A-Z]\d", cells[0])) or text in self.names

    def expression(self, where: str) -> tuple[bool, str]:
        """Up to the next comma or bracket: whether it has many values, and its text. `where`: "free" calculates everything
        for the whole column, "sums" only operators, "cell" nothing."""
        wide, operators, text = False, False, ""
        while self.at < len(self.tokens):
            t = self.tokens[self.at]
            if t.type == Token.SEP or t.subtype == Token.CLOSE:
                break
            self.at += 1
            text += t.value
            if t.type == Token.ARRAY:                   # {"a","b"}: its commas are not those of the function around it
                while self.tokens[self.at - 1].value != "}":
                    text += self.tokens[self.at].value
                    self.at += 1
            elif t.subtype == Token.OPEN:
                many = self.function(t.value.split(":")[-1][:-1].upper(), where) if t.type == Token.FUNC else self.expression(where)[0]
                self.at += 1                        # the closing bracket
                wide |= many or ":" in t.value
            elif t.type in (Token.OP_IN, Token.OP_PRE, Token.OP_POST):
                operators = True
            elif t.type == Token.OPERAND and t.subtype == Token.RANGE:
                wide |= self.wide(t.value)
        if wide and operators and where == "cell":
            self.faults.append(f"calculates with a column: {text}")
        return wide, text

    def function(self, name: str, where: str) -> bool:
        takes, wide, texts, i = COLUMNS.get(name, ()), False, [], 0
        while True:
            inner = "free" if name in FREE else where if i not in takes else "sums" if where != "cell" or name == "INDEX" else "cell"
            many, text = self.expression(inner)
            texts.append(text)
            if many and i not in takes:
                wide = True
                if where != "free" or name in NEVER:
                    self.faults.append(f"{name} gets a column: {text}")
            if self.at >= len(self.tokens) or self.tokens[self.at].type != Token.SEP:
                break
            self.at, i = self.at + 1, i + 1
        return wide or name == "MMULT" or name == "INDEX" and "0" in texts[1:]


def faults(formula: str, wide_names: set[str] = frozenset(), cell: bool = True) -> list[str]:
    """`cell`: the formula stands in a cell, not behind a name, which may be a whole column."""
    return Reader(formula, wide_names, cell).faults


@pytest.mark.parametrize("formula, fine", [
    ("=SUMPRODUCT(SMALL(1E3*(T[a]<>B1)+ROUND(T[b],0),1))", False),              # what went wrong
    ("=SUMPRODUCT(MAX(LEN(T[a])))", False),
    ("=MATCH(1,(T[a]=B1)*(T[b]=B2),0)", False),
    ("=SUM(ROUND(T[a],0))", False),
    ("=ROUND(Names,0)", False),
    ("=INDEX(T[a],MATCH(T[b],T[c],0))", False),
    ("=ROUND(INDEX(T[#Data],0,2),1)", False),
    ("=SUM(T[a]*2)", False),
    ("=SUMPRODUCT(IF(T[a]=B1,T[b],0))", False),
    ("=ROUND(B:B,0)", False),
    ("=Names", False),
    ("=INDEX(T[a],0)", False),
    ('=IF(MATCH(B1,{"a","b"},0)=1,ROUND(T[a],0),0)', False),
    ('=IF(B1,1,MATCH(INDEX({"a","b"},B2),T[#Headers],0))', True),
    ("=SUMPRODUCT(ROUND(T[a],0)*(T[b]>1))", True),
    ("=SUMPRODUCT(SUMIF(T[#Headers],B1:B9,C1:C9),D1:D9)", True),
    ("=SUMPRODUCT(LARGE((T[a]=B1)*T[b],1))", True),
    ("=MATCH(1,INDEX((T[a]=B1)*(T[b]=B2),0),0)", True),
    ("=SUMIFS(T[a],T[b],ROUND(B1,0))+COUNTIFS(INDEX(Names,1):INDEX(Names,B1),1)", True),
    ("=ROUND(INDEX(Names,2),0)", True),
])
def test_the_rule_itself(formula, fine):
    assert (faults(formula, {"Names"}) == []) == fine


def test_no_function_silently_gets_one_row_of_a_column(tmp_path):
    build(tmp_path / "book.xlsx")
    book = openpyxl.load_workbook(tmp_path / "book.xlsx")
    names = {n: d.attr_text for n, d in book.defined_names.items()}
    wide = {n for n, text in names.items() if "[" in text or ":" in text and len(set(text.replace("$", "").split("!")[-1].split(":"))) == 2}
    assert set(FORMULAS) <= set(names)
    wide |= set(FORMULAS)                       # calculated as array formulas: no other cell may use them
    formulas, arrays = {f"name {n}": "=" + text for n, text in names.items() if "(" in text and n not in FORMULAS}, {}
    for ws in book:
        for c in (c for row in ws.iter_rows() for c in row):
            if isinstance(c.value, ArrayFormula):
                assert c.value.ref == c.coordinate
                arrays[f"{ws.title} {c.coordinate}"] = c.value.text
            elif isinstance(c.value, str) and c.value.startswith("="):
                formulas[f"{ws.title} {c.coordinate}"] = c.value
        formulas |= {f"format {ws.title} {area.sqref} {i}": "=" + f for area in ws.conditional_formatting for i, rule in enumerate(area.rules) for f in rule.formula}
    assert len(formulas) > 15_000
    wrong = {where: found for where, f in formulas.items() if (found := faults(f, wide, not where.startswith("name ")))}
    assert not wrong, (len(wrong), next(iter(wrong.items())))
    # INDEX with a cell as its row gives one value in an array formula, even where a column is meant: not allowed there
    finds = {where: text for where, text in arrays.items() if text in ("=NameKey", "=NearestName", "=PlaceOfName") or "TextPlaces" in text}
    sorts = [text for where, text in arrays.items() if where not in finds]
    assert all(where.startswith("Lists ") for where in finds)
    assert len(sorts) == 120 and {f for text in sorts for f in re.findall(r"([A-Z]+)\(", text)} == {"IF", "SMALL", "ROUND", "MOD"}
    # The formulas that find a name use INDEX for one place only: MAX makes one number of the row or the column of the cell
    typed = [text for text in finds.values() if "(" in text]
    assert Counter(text for text in finds.values() if "(" not in text) == {"=NameKey": ACTIVE + EVERYONE, "=NearestName": len(typed), "=PlaceOfName": len(typed)}
    found = [names[n] for n in FORMULAS] + typed
    assert {f for text in found for f in re.findall(r"([A-Z]+)\(", text)} == {
        "COLUMN", "FIND", "IF", "IFERROR", "INDEX", "ISNUMBER", "LEFT", "LEN", "LOOKUP", "MATCH", "MAX", "MID", "MOD", "ROW", "SUBSTITUTE", "SUM", "TEXTJOIN", "TRIM", "UNICODE"}
    for text in found:
        assert text.count("INDEX(") == len(re.findall(r"INDEX\((?:\w+|\w+\[player\]),(?=MAX\((?:ROW|COLUMN)\(\)\)-\d|INDEX\(TypedNearest,MAX\(ROW\(\)\)-\d)", text)), text
        assert len(text) < 8192 and len(re.findall(r"\bROW\(\)|\bCOLUMN\(\)", text)) == len(re.findall(r"MAX\((?:ROW|COLUMN)\(\)\)", text))


def areas(formula: str, sheet: str, row: int, names: dict[str, str], name: bool = False) -> set[tuple]:
    """The sheet and the corners of every range in a formula, also of those behind a name. Tables have no formulas in them."""
    found = set()
    for t in Tokenizer(formula).items:
        text = t.value.strip(":")               # INDEX(range,2):A9 names the range already
        if t.type != Token.OPERAND or t.subtype != Token.RANGE or "[" in text or "#" in text:
            continue
        if text in names:
            found |= areas("=" + names[text], sheet, row, names, True)
        elif re.fullmatch(r"(.+!)?\$?[A-Z]{1,3}\$?\d+(:\$?[A-Z]{1,3}\$?\d+)?", text):
            title, _, cells = text.rpartition("!")
            left, top, right, bottom = range_boundaries(cells)
            if name and not re.search(r"[A-Z]\$\d", cells):            # a name with a relative row counts from row 1
                top, bottom = top + row - 1, bottom + row - 1
            found.add((title.strip("'") or sheet, left, top, right, bottom))
        else:
            assert text in ("TRUE", "FALSE"), text
    return found


def circle(formulas: dict[tuple[str, int, int], str], names: dict[str, str]) -> list[tuple]:
    """A circle of cells (sheet, column, row) and ranges that need each other, or nothing."""
    rows = defaultdict(list)
    for sheet, col, row in formulas:
        rows[sheet, col].append(row)
    needs: dict[tuple, set] = {cell: areas(f, cell[0], cell[2], names) for cell, f in formulas.items()}
    for sheet, left, top, right, bottom in set().union(*needs.values()):
        needs[sheet, left, top, right, bottom] = {(sheet, col, row) for col in range(left, right + 1) for row in rows.get((sheet, col), ()) if top <= row <= bottom}
    try:
        TopologicalSorter(needs).prepare()
    except CycleError as error:
        return error.args[1]
    return []


@pytest.mark.parametrize("cells, fine", [
    ({"A1": "=1", "A2": "=A1+1", "A3": "=A2+1"}, True),
    ({"A1": "=1", "A2": "=INDEX(Runs,1)+1", "A3": "=INDEX(Runs,2)+1"}, False),          # the range holds the cell itself
    ({"A1": "=INDEX(B$1:B$3,2)", "B1": "=1", "B2": "=2", "B3": "=INDEX(A$1:A$3,1)"}, False),
    ({"A1": "=1", "B2": "=SUM(Runs)+Here", "A3": '=IF(TRUE,"B2",T[a])'}, True),
])
def test_the_rule_for_circles(cells, fine):
    formulas = {("Lists", *range_boundaries(cell)[:2]): f for cell, f in cells.items()}
    assert (circle(formulas, {"Runs": "Lists!$A$1:$A$3", "Here": "Lists!$A1"}) == []) == fine


def test_no_formula_needs_a_range_that_needs_it(tmp_path):
    build(tmp_path / "book.xlsx")
    book = openpyxl.load_workbook(tmp_path / "book.xlsx")
    formulas = {}
    for ws in book:
        for c in (c for row in ws.iter_rows() for c in row):
            text = c.value.text if isinstance(c.value, ArrayFormula) else c.value
            if isinstance(text, str) and text.startswith("="):
                formulas[ws.title, c.column, c.row] = text
    assert len(formulas) > 15_000
    assert not circle(formulas, {n: d.attr_text for n, d in book.defined_names.items()})
