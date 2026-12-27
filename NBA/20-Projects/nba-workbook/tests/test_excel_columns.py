"""Where Excel does not calculate with whole columns, although LibreOffice, which runs the other tests, does.

Excel hands a whole column to a function like ROUND, which takes one value, only directly inside SUMPRODUCT or in an array
formula. Anywhere else, even in SUMPRODUCT(SMALL(ROUND(column))), the function gets the cell of the same row: no error, only
wrong numbers. Workbook 1.002.00 listed the wrong players that way.
"""

import re

import openpyxl
import pytest
from openpyxl.formula.tokenizer import Token, Tokenizer
from openpyxl.worksheet.formula import ArrayFormula

from nbaworkbook.__main__ import build

ALL = range(99)
# The arguments that may be a whole column, counted from 0
COLUMNS = {**dict.fromkeys(("SUM", "MIN", "MAX", "COUNT", "COUNTA", "AVERAGE", "AND", "OR", "ROWS", "COLUMNS", "ROW", "COLUMN", "SUMPRODUCT", "MMULT"), ALL),
           "INDEX": [0], "MATCH": [1], "SMALL": [0], "LARGE": [0], "COUNTIF": [0], "SUMIF": [0, 2], "COUNTIFS": range(0, 99, 2),
           "AVERAGEIFS": [0, *range(1, 99, 2)], "SUMIFS": [0, *range(1, 99, 2)], "_XLFN.MAXIFS": [0, *range(1, 99, 2)], "_XLFN.MINIFS": [0, *range(1, 99, 2)]}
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
            if t.subtype == Token.OPEN:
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
    formulas, arrays = {f"name {n}": "=" + text for n, text in names.items() if "(" in text}, {}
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
    assert len(arrays) == 120 and {f for text in arrays.values() for f in re.findall(r"([A-Z]+)\(", text)} == {"IF", "SMALL", "ROUND", "MOD"}
